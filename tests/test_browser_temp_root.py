"""The browser's temporary root is short and local (2026-12-03; tests first).

v0.2.48 failed its CPU acceptance on the server: the rehearsal's desk link said "the headless browser is missing
(BrowserType.launch: Target page, context or browser has been closed)", and test_rehearse_level1,
test_records_carry_version and the leftover tests failed with it. Release 9 put the browser's temporary folders (its
profile, its artifacts, Chromium's sockets) under the inherited temporary folder; the server's job temporary folder is a
long path on a network file system, where Chromium cannot start. On the Mac a 287-character temporary folder still
works, so the failure is the server's file system, and the rule must not depend on the inherited folder at all.
The rule: the browser's temporary root is a new folder made under /tmp when /tmp is a writable directory (short and
local on Linux and macOS), else under the inherited temporary folder; it is removed at the end, also when the browser
fails to start (desk.browser_temp_parent, desk.playwright_session).
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from test_desk import _build, made  # noqa: F401  (a desk built from the sample)

SHORT = pytest.mark.xfail(strict=True, reason="tests-first: a short local browser temp root (2026-12-03)")


def _long_temp(tmp_path):
    long = tmp_path / ("x" * 60) / ("y" * 60)
    long.mkdir(parents=True)
    assert len(str(long)) > 80
    return long


@SHORT
def test_the_browsers_temp_root_is_under_tmp_whatever_the_inherited_folder(tmp_path, monkeypatch):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    long = _long_temp(tmp_path)
    monkeypatch.setenv("TMPDIR", str(long))
    monkeypatch.setattr(tempfile, "tempdir", str(long))
    assert desk.browser_temp_parent() == "/tmp"
    with desk.playwright_session():
        inside = Path(os.environ["TMPDIR"])
        assert inside.parent == Path("/tmp") and inside.is_dir()
    assert not inside.exists()                                                  # removed at the end
    assert os.environ["TMPDIR"] == str(long)                                    # the inherited folder restored


@SHORT
def test_the_root_is_removed_when_the_browser_cannot_start(tmp_path, monkeypatch):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path / "no-browsers"))
    seen = []
    with pytest.raises(desk.DeskError):
        with desk.playwright_session() as p:
            seen.append(Path(os.environ["TMPDIR"]))
            desk.browser(p)
    assert seen and seen[0].parent == Path("/tmp") and not seen[0].exists()


def test_a_page_renders_under_a_long_inherited_temp_folder_and_leaves_nothing(made, tmp_path, monkeypatch):
    """desk: The page is rewritten last, with render tests

    Passes on the Mac today (its long paths work); on the server's NFS folder it is the regression pin."""
    from ghtr import desk

    long = _long_temp(tmp_path)
    monkeypatch.setenv("TMPDIR", str(long))
    monkeypatch.setattr(tempfile, "tempdir", str(long))
    built = _build(made)
    folder = made["tmp"] / "page"
    desk.write(folder, built)
    assert desk.render(folder)["problems"] == []
    assert list(long.iterdir()) == []


def test_a_rehearsal_under_a_long_temp_folder_passes_and_leaves_nothing(tmp_path):
    """rehearsal: One rehearsal command, two levels

    Passes on the Mac today; on the server's NFS folder it is the regression pin."""
    long = _long_temp(tmp_path)
    work = tmp_path / "work"
    work.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GHTR_", "VIRTUAL_ENV"))}
    env["TMPDIR"] = str(long)
    done = subprocess.run([sys.executable, "-m", "ghtr", "rehearse"], capture_output=True, text=True, env=env,
                          cwd=work, timeout=900)
    assert done.returncode == 0 and "rehearse level 1: PASS" in done.stdout, done.stdout + done.stderr
    assert list(long.iterdir()) == []
