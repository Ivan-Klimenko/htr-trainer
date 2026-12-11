"""release: Every folder the acceptance job names exists before its step runs (release 34, 2026-12-11).

The 0.2.72 server acceptance came back "NOT ACCEPTED: level 1": the job never made the rehearsal's `--work` folder, so
`ghtr rehearse` failed at once (FileNotFoundError) while the suite passed. These tests run every step of the job in a
made-up project whose programs are stand-ins: each records its call and refuses a folder it is given that does not
exist (`--work`, `--folder`, the junit file's folder, the temporary folder).
"""
import json
import os
import subprocess
from importlib.metadata import version

import pytest

V = version("ghtr")
STAND_IN = r"""#!/bin/bash
# A stand-in: records its call; refuses a folder it is given that does not exist.
echo "$(basename "$0") $*" >> "$STAND_IN_LOG"
[ -d "$TMPDIR" ] || echo "MISSING TMPDIR $TMPDIR ($(basename "$0") $*)" >> "$STAND_IN_LOG"
prev=""
for a in "$@"; do
  case "$prev" in --work|--folder) [ -d "$a" ] || echo "MISSING $prev $a" >> "$STAND_IN_LOG";; esac
  case "$a" in --junitxml=*) d=$(dirname "${a#--junitxml=}"); [ -d "$d" ] || echo "MISSING junit folder $d" >> "$STAND_IN_LOG";; esac
  prev="$a"
done
exit 0
"""


def _stand_in(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(STAND_IN, encoding="utf-8")
    path.chmod(0o755)


def test_every_step_of_the_job_finds_its_folders(tmp_path):
    """release: Every folder the acceptance job names exists before its step runs"""
    from ghtr import release

    project = tmp_path / "project"
    checkout = project / f"accept-{V}"                    # made by hand before the job: the release's checkout
    for name in ("tools/uv", f"accept-{V}/.venv/bin/python", f"accept-{V}/.venv/bin/ghtr"):
        _stand_in(project / name)
    for args in (["init", "-q"], ["config", "core.hooksPath", ".githooks"]):
        subprocess.run(["git", "-C", str(checkout), *args], check=True, capture_output=True)
    log = tmp_path / "calls.log"
    job = release.accept_job(str(project), V, workers=2)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GHTR_", "VIRTUAL_ENV"))}
    for step in job["steps"]:
        run = subprocess.run(step["command"], env={**env, "STAND_IN_LOG": str(log)}, capture_output=True, text=True)
        assert run.returncode == 0, (step["name"], run.stdout[-400:], run.stderr[-400:])
        assert "No such file or directory" not in run.stderr, (step["name"], run.stderr[-400:])
    calls = log.read_text(encoding="utf-8").splitlines()
    assert [c for c in calls if c.startswith("MISSING")] == []
    ran = [c.split(" ", 2)[:2] for c in calls]
    assert ran == [["uv", "sync"], ["python", "-c"], ["ghtr", "setup"], ["python", "-m"], ["ghtr", "rehearse"],
                   ["ghtr", "release"]], json.dumps(calls, indent=1)


def test_rehearse_makes_its_work_folder(tmp_path, monkeypatch):
    """release: Every folder the acceptance job names exists before its step runs"""
    from ghtr import config
    from ghtr.cli import main

    class Reached(Exception):
        pass

    def reached(*args, **kwargs):
        raise Reached

    monkeypatch.delenv("GHTR_CONFIG", raising=False)
    monkeypatch.setattr(config, "sample_config", reached)   # stop once the machine's folder is made
    work = tmp_path / "rehearse1"
    with pytest.raises(Reached):
        main(["rehearse", "--work", str(work)])
    assert work.is_dir() and list(work.iterdir()) == []      # made; the machine inside it removed again


def test_rehearse_makes_only_the_last_folder(tmp_path, monkeypatch):
    """release: Every folder the acceptance job names exists before its step runs"""
    from ghtr import config
    from ghtr.cli import main

    monkeypatch.delenv("GHTR_CONFIG", raising=False)
    monkeypatch.setattr(config, "sample_config", lambda *a, **k: pytest.fail("the machine was made"))
    planted = tmp_path / "mistyped-project" / "output" / "rehearse1"       # a parent nothing made: fails loudly
    with pytest.raises(FileNotFoundError):
        main(["rehearse", "--work", str(planted)])
    assert not (tmp_path / "mistyped-project").exists()


@pytest.mark.parametrize("option, value", [("project", "proj"), ("project", "./proj"), ("tmp", "scratch")])
def test_the_job_refuses_a_relative_path(option, value):
    """release: Every folder the acceptance job names exists before its step runs"""
    from ghtr import release

    given = {"project": "/proj", "tmp": None, option: value}
    with pytest.raises(release.ReleaseError, match="give an absolute path"):
        release.accept_job(given["project"], V, tmp=given["tmp"])


def test_the_command_refuses_a_relative_project(tmp_path, capsys):
    """release: Every folder the acceptance job names exists before its step runs"""
    from ghtr.cli import main

    out = tmp_path / "job.json"
    assert main(["release", "accept-job", "--version", V, "--project", "proj", "--out", str(out)]) == 2
    assert "give an absolute path" in capsys.readouterr().err and not out.exists()
