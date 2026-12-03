"""A rehearsal leaves a clone clean (2026-12-03).

`ghtr rehearse` without a configuration copies its report into the current folder (ghtr-rehearse-report-<run>.txt, so
the "report:" line names a file that can still be opened). Run from a fresh clone of the repository, that file made
`git status` show the clone dirty. The repository's .gitignore names the pattern `ghtr-rehearse-report-*.txt`: after a
rehearsal run in a repository holding the working copy's .gitignore (as a clone holds it; here staged), `git status`
shows nothing else and the report is still there. The git commands run with no GIT_* variable from the calling process (a commit hook sets them).
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CLEAN = pytest.mark.xfail(strict=True, reason="tests-first: the rehearsal's report is ignored by git (2026-12-03)")


def _env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GHTR_", "VIRTUAL_ENV", "GIT_"))}
    env.update(extra)
    return env


def _git(folder, *argv):
    done = subprocess.run(["git", *argv], cwd=folder, capture_output=True, text=True, env=_env(), timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    return done.stdout


@CLEAN
def test_a_rehearsal_run_in_a_clone_leaves_it_clean(tmp_path):
    """rehearsal: One rehearsal command, two levels"""
    clone = tmp_path / "clone"
    clone.mkdir()
    shutil.copyfile(ROOT / ".gitignore", clone / ".gitignore")
    _git(clone, "init", "-q")
    _git(clone, "add", ".gitignore")                    # staged, not committed: no identity is needed
    temp = tmp_path / "temp"
    temp.mkdir()
    done = subprocess.run([sys.executable, "-m", "ghtr", "rehearse"], capture_output=True, text=True,
                          env=_env(TMPDIR=str(temp)), cwd=clone, timeout=900)
    assert done.returncode == 0, done.stdout + done.stderr
    [report] = [x[len("report: "):] for x in done.stdout.splitlines() if x.startswith("report: ")]
    assert Path(report).parent == clone and Path(report).is_file()
    assert _git(clone, "status", "--porcelain", "--untracked-files=all") == "A  .gitignore\n"   # nothing else
