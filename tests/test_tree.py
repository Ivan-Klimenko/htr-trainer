"""GOAL.md done-point 1: the repository holds only the package, its specs, its tests and its documentation; there is no
scripts folder and no file taken from the old project.

"Taken from the old project" is checked by content: tests/data/old_project_md5.txt lists the md5 of every file version of
64 bytes or more in the old project's git history (12,095 versions, computed once on 2026-11-30; hashes only, no content).
A repository file whose md5 is on that list is refused. Files under 64 bytes are too generic to tell apart and are not
checked.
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


def copied_files(root, known):
    out = []
    for p in repo_files(root):
        if p == LIST:
            continue
        b = p.read_bytes()
        if len(b) >= MIN_BYTES and hashlib.md5(b).hexdigest() in known:
            out.append(str(p.relative_to(root)))
    return out


def test_hash_list_is_present_and_complete():
    assert len(old_md5s()) == 12095


def test_no_scripts_folder():
    assert scripts_dirs(ROOT) == []


def test_no_file_taken_from_the_old_project():
    assert copied_files(ROOT, old_md5s()) == []


def test_known_bad_planted_scripts_folder_is_found(tmp_path):
    (tmp_path / "src" / "scripts").mkdir(parents=True)
    assert scripts_dirs(tmp_path) == ["src/scripts"]


def test_known_bad_planted_copied_file_is_found(tmp_path):
    body = b"a file of the old project, at least sixty-four bytes long, copied in unchanged\n"
    (tmp_path / "copied.py").write_bytes(body)
    (tmp_path / "own.py").write_bytes(body + b"# changed by one line\n")
    assert copied_files(tmp_path, {hashlib.md5(body).hexdigest()}) == ["copied.py"]
