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


# --- No leftovers in the temporary folder (release 9) -------------------------------------------------------------------

LEFTOVER_PREFIXES = ("ghtr-rehearse-", "ghtr-build-record-", "playwright_chromiumdev_profile-", "playwright-artifacts-")


def temp_entries(folder):
    """The names in a temporary folder that a run of this package could leave behind."""
    folder = Path(folder)
    return {p.name for p in folder.iterdir() if p.name.startswith(LEFTOVER_PREFIXES)} if folder.is_dir() else set()


def temp_leftovers(before, after, prefixes=LEFTOVER_PREFIXES):
    """The leftovers a session added: new ghtr-* / playwright* names, sorted."""
    return sorted(n for n in set(after) - set(before) if n.startswith(prefixes))


BROWSER_PREFIXES = ("ghtr-browser-",)     # release 33 review: made under /tmp (desk.browser_temp_parent), not TMPDIR


def browser_entries(folder):
    """The browser's temporary roots in its folder (/tmp unless unwritable)."""
    folder = Path(folder)
    return {p.name for p in folder.iterdir() if p.name.startswith(BROWSER_PREFIXES)} if folder.is_dir() else set()
