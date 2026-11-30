"""The check that no test writes outside its own temporary folder (research review 2026-11-30): the repository's
working tree is compared before and after the whole session; any new, changed or removed path is a stray write.
Shared places a test may legitimately touch (the uv and browser caches) live outside the repository."""
import subprocess
from pathlib import Path


def tree_state(root):
    """{path: status} of every changed or untracked path in the working tree (ignored files excluded)."""
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=root, capture_output=True,
                         text=True, check=True).stdout
    return {line[3:]: line[:2] for line in out.splitlines() if line}


def stray(before, after):
    """Paths whose state changed during the session."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def repository_root():
    return Path(__file__).resolve().parent.parent
