"""The check that no test writes outside its own temporary folder (research review 2026-11-30): the repository's
working tree is compared before and after the whole session; any new, changed or removed path is a stray write.
Shared places a test may legitimately touch (the uv and browser caches) live outside the repository."""
import os
import subprocess
from pathlib import Path

# git's hook variables are left out: the check reads the working tree it is given, never a repository named by a hook
GIT_SET_BY_HOOKS = ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX", "GIT_OBJECT_DIRECTORY", "GIT_COMMON_DIR",
                    "GIT_ALTERNATE_OBJECT_DIRECTORIES")


def tree_state(root):
    """{path: status} of every changed or untracked path in the working tree (ignored files excluded)."""
    env = {k: v for k, v in os.environ.items() if k not in GIT_SET_BY_HOOKS}
    out = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=root, capture_output=True,
                         text=True, check=True, env=env).stdout
    return {line[3:]: line[:2] for line in out.splitlines() if line}


def stray(before, after):
    """Paths whose state changed during the session."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def repository_root():
    return Path(__file__).resolve().parent.parent
