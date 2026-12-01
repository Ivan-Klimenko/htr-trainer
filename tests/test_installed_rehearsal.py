"""rehearsal: One rehearsal command, two levels.

GOAL.md point 5, as worded: on a clean machine, installing the package and running one rehearsal command takes a small
sample through the whole chain. The sample (synthetic pictures with their render records, hand-written exports and
records) ships inside the package; `ghtr rehearse` with no arguments makes its own temporary roots from it, writes its
configuration, runs the twelve links and says where its report is. The test builds the wheel from this tree, installs it
into a fresh environment outside the repository, and runs the installed command there.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """A fresh environment outside the repository with the wheel built from this tree installed."""
    uv = shutil.which("uv")
    place = tmp_path_factory.mktemp("clean_machine")
    subprocess.run([uv, "build", "--wheel", "--out-dir", str(place / "dist"), str(ROOT)], check=True,
                   capture_output=True)
    [wheel] = list((place / "dist").glob("ghtr-*.whl"))
    subprocess.run([uv, "venv", "--quiet", str(place / "env")], check=True, cwd=place)
    subprocess.run([uv, "pip", "install", "--quiet", "--python", str(place / "env" / "bin" / "python"), str(wheel)],
                   check=True, cwd=place)
    return place


def _rehearse(installed, extra_env=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("VIRTUAL_ENV", "UV_", "GHTR_"))}
    env.update(extra_env or {})
    return subprocess.run([str(installed / "env" / "bin" / "ghtr"), "rehearse"], capture_output=True, text=True,
                          cwd=installed, env=env, timeout=900)


def test_installed_package_rehearses_with_one_command(installed):
    """rehearsal: One rehearsal command, two levels"""
    done = _rehearse(installed)
    lines = done.stdout.splitlines()
    assert done.returncode == 0, done.stdout + done.stderr
    from ghtr import rehearse                 # corrected 2026-12-01: the count follows the link list (old-test added)

    assert sum(1 for x in lines if re.match(r"^[a-z-]+: PASS$", x)) == len(rehearse.LINKS)
    assert "rehearse level 1: PASS" in lines
    assert any(x.startswith("report: ") for x in lines)


def test_installed_rehearsal_without_the_browser_fails_at_desk(installed, tmp_path):
    """rehearsal: One rehearsal command, two levels"""
    done = _rehearse(installed, {"PLAYWRIGHT_BROWSERS_PATH": str(tmp_path / "no-browsers")})
    assert done.returncode == 1
    assert "rehearse level 1: FAIL at desk" in done.stdout
    assert "playwright install chromium" in done.stdout


def test_no_numpy_warning_on_the_command_line():
    """rehearsal: One rehearsal command, two levels"""
    import sys

    done = subprocess.run([sys.executable, "-c", "import ghtr.models, torch; torch.zeros(1).sum()"],
                          capture_output=True, text=True, cwd=ROOT)
    assert "Failed to initialize NumPy" not in done.stderr
