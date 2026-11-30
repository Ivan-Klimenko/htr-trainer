"""GOAL.md done-point 2: nothing in this repository imports, calls or reads any file of the old project.

The scan reads every file in the repository (except .git, .venv, caches, and the hash list in tests/data). It refuses:
  - the old project's folder names (today's and the archive name it will get),
  - an import of the old package,
  - a path into the old scripts folder, or an old numbered-script file name.
The patterns are assembled from pieces, so this file does not match itself.
GOAL.md (copied unchanged from the owner-approved page) and DECISIONS.md quote the owner's naming decision, which names
the old folder's future archive name; that one name is allowed in those two files and nothing else is.
"""
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}
SKIP_FILES = {Path("tests/data/old_project_md5.txt"), Path("tests/data/old_project_windows.bin")}

OLD = "georgian" + "-ocr"
ARCHIVE = "georgian" + "-htr" + "-old"
PATTERNS = {
    "old project folder": re.compile(re.escape(OLD)),
    "old project archive folder": re.compile(re.escape(ARCHIVE)),
    "old package import": re.compile(r"\b(?:import|from)\s+" + "cv" + "kit" + r"\b|\b" + "cv" + r"kit\."),
    "old scripts folder path": re.compile("scr" + r"ipts/[\w.+-]+\.(?:py|sh|js|swift)\b"),
    "old numbered script name": re.compile(r"\b\d{1,3}[a-z]?_[A-Za-z0-9_]+\.(?:py|sh)\b"),
}
ALLOWED = {Path("GOAL.md"): {"old project archive folder"}, Path("DECISIONS.md"): {"old project archive folder"}}   # both quote the owner's naming decision


def repo_files(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS]
        for f in fns:
            p = Path(dp, f)
            rel = p.relative_to(root)
            if rel not in SKIP_FILES:
                yield rel, p


def findings(root):
    out = []
    for rel, p in repo_files(root):
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            text = p.read_bytes().decode("latin-1")
        for name, rx in PATTERNS.items():
            if name in ALLOWED.get(rel, set()):
                continue
            m = rx.search(text)
            if m:
                out.append(f"{rel}: {name}: {m.group(0)!r}")
    return out


def test_repository_has_no_link_to_the_old_project():
    """release: No link to the old project"""
    assert findings(ROOT) == []


def test_known_bad_planted_old_path_is_found(tmp_path):
    """release: No link to the old project
    Known-bad: a planted old path"""
    (tmp_path / "config.toml").write_text(f'data_root = "/Users/x/Work/pet/{OLD}/data"\n')
    assert any("old project folder" in f for f in findings(tmp_path))


def test_known_bad_planted_import_and_script_call_are_found(tmp_path):
    """release: No link to the old project"""
    (tmp_path / "a.py").write_text("from " + "cv" + "kit.htr import score\n")
    (tmp_path / "job.sh").write_text("python " + "scr" + "ipts/" + "524" + "_gate.py all\n")
    got = findings(tmp_path)
    assert any("old package import" in f for f in got)
    assert any("old scripts folder path" in f for f in got)
    assert any("old numbered script name" in f for f in got)


def test_the_archive_name_is_allowed_only_in_goal_and_decisions(tmp_path):
    """release: No link to the old project"""
    (tmp_path / "GOAL.md").write_text(f"the old folder becomes ~/Work/pet/{ARCHIVE}\n")
    (tmp_path / "notes.md").write_text(f"see ~/Work/pet/{ARCHIVE}/docs\n")
    got = findings(tmp_path)
    assert got == [f"notes.md: old project archive folder: {ARCHIVE!r}"]
