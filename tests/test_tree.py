"""GOAL.md done-point 1: the repository holds only the package, its specs, its tests and its documentation; there is no
scripts folder and no file taken from the old project.

"Taken from the old project" is checked by content: tests/data/old_project_md5.txt lists the md5 of every file version of
64 bytes or more in the old project's git history (12,095 versions, computed once on 2026-11-30; hashes only, no content).
A repository file whose md5 is on that list is refused. Files under 64 bytes are too generic to tell apart and are not
checked. One exception: a third-party file listed in SOURCES.md with its official source and a matching sha256 (the old
project may hold the same published bytes, for example a font).
"""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIST = ROOT / "tests" / "data" / "old_project_md5.txt"
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}
MIN_BYTES = 64


def old_md5s():
    return {l.strip() for l in LIST.read_text().splitlines() if l.strip() and not l.startswith("#")}


def repo_files(root):
    for p in root.rglob("*"):
        if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS):
            yield p


def scripts_dirs(root):
    return [str(p.relative_to(root)) for p in root.rglob("scripts") if p.is_dir() and not (set(p.relative_to(root).parts) & SKIP_DIRS)]


def listed_sources(root):
    """path -> sha256 for every row of the table in SOURCES.md."""
    path = Path(root) / "SOURCES.md"
    if not path.exists():
        return {}
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 7 and len(cells[4]) == 64 and all(ch in "0123456789abcdef" for ch in cells[4]):
            rows[cells[0]] = cells[4]
    return rows


def copied_files(root, known):
    out, sources = [], listed_sources(root)
    for p in repo_files(root):
        if p == LIST:
            continue
        b = p.read_bytes()
        rel = str(p.relative_to(root))
        if sources.get(rel) == hashlib.sha256(b).hexdigest():
            continue
        if len(b) >= MIN_BYTES and hashlib.md5(b).hexdigest() in known:
            out.append(rel)
    return out


def test_hash_list_is_present_and_complete():
    """release: Nothing is taken from the old project"""
    assert len(old_md5s()) == 12095


def test_no_scripts_folder():
    """release: Nothing is taken from the old project"""
    assert scripts_dirs(ROOT) == []


def test_no_file_taken_from_the_old_project():
    """release: Nothing is taken from the old project"""
    assert copied_files(ROOT, old_md5s()) == []


def test_known_bad_planted_scripts_folder_is_found(tmp_path):
    """release: Nothing is taken from the old project"""
    (tmp_path / "src" / "scripts").mkdir(parents=True)
    assert scripts_dirs(tmp_path) == ["src/scripts"]


def test_known_bad_planted_copied_file_is_found(tmp_path):
    """release: Nothing is taken from the old project"""
    body = b"a file of the old project, at least sixty-four bytes long, copied in unchanged\n"
    (tmp_path / "copied.py").write_bytes(body)
    (tmp_path / "own.py").write_bytes(body + b"# changed by one line\n")
    assert copied_files(tmp_path, {hashlib.md5(body).hexdigest()}) == ["copied.py"]


def test_known_bad_listed_source_with_other_bytes_is_found(tmp_path):
    """release: Nothing is taken from the old project"""
    body = b"a published file, at least sixty-four bytes long, that the old project also happened to hold\n"
    (tmp_path / "font.ttf").write_bytes(body)
    (tmp_path / "other.ttf").write_bytes(body)
    sha = hashlib.sha256(body).hexdigest()
    (tmp_path / "SOURCES.md").write_text(
        "| path | source | version | bytes | sha256 | licence | fetched |\n|---|---|---|---|---|---|---|\n"
        f"| font.ttf | https://example.org/font.ttf | v1 | {len(body)} | {sha} | OFL | today |\n", encoding="utf-8")
    known = {hashlib.md5(body).hexdigest()}
    assert copied_files(tmp_path, known) == ["other.ttf"]                      # listed: accepted; not listed: refused
    (tmp_path / "font.ttf").write_bytes(body + b"changed")
    known.add(hashlib.md5(body + b"changed").hexdigest())
    assert sorted(copied_files(tmp_path, known)) == ["font.ttf", "other.ttf"]  # listed, but not the listed bytes


def test_every_listed_source_is_present_with_its_hash():
    """release: Nothing is taken from the old project"""
    for rel, sha in listed_sources(ROOT).items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == sha, rel
