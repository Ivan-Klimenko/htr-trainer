"""No leftovers in the temporary folder (release 9, 2026-12-03).

The Mac's temporary folder held ~55 GB of suite leftovers: ghtr-rehearse-* (the rehearsal's machine, made by
`ghtr rehearse` without a configuration), ghtr-build-record-* (the wheel's build record, made by hatch_build.py and never
removed), and playwright_chromiumdev_profile-* / playwright-artifacts-* (a browser's profile and artifacts, left when the
process that drove it ended, seen after the installed rehearsal). Measured with TMPDIR pointed at a fresh folder: one
whole suite run left 3 ghtr-build-record-*, 2 ghtr-rehearse-*, 2 playwright_chromiumdev_profile-* and 2
playwright-artifacts-*; test_installed_rehearsal.py alone left 1, 2, 1 and 1.
(T1) The rehearsal's machine and the build record are made under a temporary directory removed when they end, also on
failure: after a passing and a failing `ghtr rehearse` (no configuration) and after a wheel build, nothing named
ghtr-rehearse-* or ghtr-build-record-* is left in the temporary folder. The rehearsal's report is the printed text.
(T2) A rehearsal that drives the browser leaves no playwright* folder.
(T3) The suite itself checks: the session's controller lists the temporary folder's ghtr-* and playwright* entries when
it starts and when it ends, and a new one fails the session, named (as the stray-write check does for the repository).
The helper is stray.temp_leftovers(before, after).
Each test points TMPDIR at its own folder and reads only that folder; nothing in the real temporary folder is touched.
(W) `ghtr trainset check NAME --rebuild --workers N` (default 1) makes the rebuild's pictures in N workers.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_inspect_rebuild import _cli, built  # noqa: F401  (the sample's set built by the command)

ROOT = Path(__file__).resolve().parent.parent
LEFTOVER = ("ghtr-rehearse-", "ghtr-build-record-", "playwright_chromiumdev_profile-", "playwright-artifacts-")


def _leftovers(folder):
    return sorted(p.name for p in Path(folder).iterdir() if p.name.startswith(LEFTOVER))


def _env(tmp, **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GHTR_", "VIRTUAL_ENV"))}
    env.update({"TMPDIR": str(tmp), **extra})
    return env


def _rehearse(tmp, **extra):
    """corrected 2026-12-03: run from a working folder of its own beside the temporary one (the report is copied
    there); before: from the temporary folder itself."""
    work = tmp.parent / "work"
    work.mkdir(exist_ok=True)
    return subprocess.run([sys.executable, "-m", "ghtr", "rehearse"], capture_output=True, text=True,
                          env=_env(tmp, **extra), cwd=work, timeout=900)


# --- (T1) the rehearsal's machine and the build record ------------------------------------------------------------

def test_a_passing_rehearsal_leaves_no_machine_and_no_browser_folder(tmp_path):
    """rehearsal: One rehearsal command, two levels

    (T1) and (T2): the rehearsal drives the browser at its desk link."""
    temp = tmp_path / "temp"
    temp.mkdir()
    done = _rehearse(temp)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "rehearse level 1: PASS" in done.stdout
    assert _leftovers(temp) == []
    # added 2026-12-03 (research): the report is copied out first, into the current folder, and the line names it
    [report] = [x[len("report: "):] for x in done.stdout.splitlines() if x.startswith("report: ")]
    assert Path(report).parent == tmp_path / "work" and Path(report).name.startswith("ghtr-rehearse-report-")
    assert "rehearse level 1: PASS" in Path(report).read_text(encoding="utf-8")


def test_a_failing_rehearsal_leaves_no_machine(tmp_path):
    """rehearsal: One rehearsal command, two levels"""
    temp = tmp_path / "temp"
    temp.mkdir()
    done = _rehearse(temp, PLAYWRIGHT_BROWSERS_PATH=str(tmp_path / "no-browsers"))
    assert done.returncode == 1 and "rehearse level 1: FAIL at desk" in done.stdout, done.stdout
    assert _leftovers(temp) == []


def test_a_wheel_build_leaves_no_build_record_folder(tmp_path):
    """release: Every record names the version"""
    import shutil
    import zipfile

    temp = tmp_path / "temp"
    temp.mkdir()
    done = subprocess.run([shutil.which("uv"), "build", "--wheel", "--out-dir", str(tmp_path / "dist"), str(ROOT)],
                          capture_output=True, text=True, env=_env(temp), timeout=600)
    assert done.returncode == 0, done.stdout + done.stderr
    [wheel] = list((tmp_path / "dist").glob("ghtr-*.whl"))
    with zipfile.ZipFile(wheel) as z:
        assert "ghtr/_build.json" in z.namelist()                  # the record still ships in the wheel
    assert _leftovers(temp) == []


# --- (T3) the session's own check -----------------------------------------------------------------------------------

def test_new_leftovers_are_named_by_the_sessions_check():
    """release: The repository is public, so what may enter it is checked"""
    import stray

    before = {"ghtr-rehearse-old", "unrelated-folder"}
    after = before | {"ghtr-rehearse-new1", "playwright-artifacts-x2", "playwright_chromiumdev_profile-y3",
                      "ghtr-build-record-z4", "something-else"}
    assert stray.temp_leftovers(before, after) == ["ghtr-build-record-z4", "ghtr-rehearse-new1",
                                                   "playwright-artifacts-x2", "playwright_chromiumdev_profile-y3"]
    assert stray.temp_leftovers(after, after) == []


def test_the_session_hook_uses_the_check():
    """release: The repository is public, so what may enter it is checked"""
    text = (ROOT / "tests" / "conftest.py").read_text(encoding="utf-8")
    assert "stray.temp_leftovers(" in text and "leftovers in the temporary folder" in text


# --- (W) the rebuild's workers -----------------------------------------------------------------------------------------

def test_the_rebuild_check_makes_its_pictures_in_workers(built, capsys, monkeypatch):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    asked, real = [], trainset.pictures_in_workers

    def spy(catalogue, params, pages_dir, workers):
        asked.append(workers)
        return real(catalogue, params, pages_dir, workers)

    monkeypatch.setattr(trainset, "pictures_in_workers", spy)
    code, out = _cli(capsys, built, "trainset", "check", "C0001-train", "--rebuild", "--workers", "2")
    assert code == 0 and "C0001-train: rows identical" in out, out
    assert asked == [2]
