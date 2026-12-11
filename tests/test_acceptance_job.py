"""release: Acceptance runs from the package, in parallel, with a summary by outcome (release 33, the test audit of
2026-12-11).

The server's CPU acceptance was a job file written by hand: the whole suite on one process ("-p no:xdist"), with its
temporary files on the project's network disk, 15 to 20 minutes, and a summary counting failures and errors only.
`release.accept_job` writes that job from the package: the suite with a set number of workers (default 8, at most 16,
the server's budget), one thread each, temporary files under a local folder (default /tmp), its wall time recorded;
`release.acceptance_summary` counts each outcome apart and says ACCEPTED only with no failure, no error and a passing
rehearsal. A release is built only from a checkout whose commit hook is active, and every test a spec names exists.
"""
import json
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 33 (2026-12-11)")

ROOT = Path(__file__).resolve().parent.parent
JUNIT_OK = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="0" failures="0" skipped="1" tests="4">
<testcase classname="tests.test_a" name="test_one" />
<testcase classname="tests.test_a" name="test_two" />
<testcase classname="tests.test_a" name="test_held"><skipped type="pytest.xfail" message="tests-first: made-up" /></testcase>
<testcase classname="tests.test_a" name="test_three" />
</testsuite></testsuites>
"""


def test_the_job_runs_the_suite_in_parallel_on_local_temporary_files():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    job = release.accept_job("/proj", "0.2.72")
    assert job["name"] == "accept-cpu-0.2.72" and job["version"] == "0.2.72" and job["kind"] == "other"
    assert [s["name"] for s in job["steps"]] == ["base-env", "suite", "rehearse-level-1", "summary"]
    suite = " ".join(job["steps"][1]["command"])
    assert "-n 8" in suite and "no:xdist" not in suite
    assert "TMPDIR=/tmp/ghtr-accept-0.2.72" in suite and "TMPDIR=/proj" not in suite
    assert "OMP_NUM_THREADS=1" in suite
    assert "/proj/output/accept-cpu-0.2.72/suite.time" in suite and "date +%s" in suite
    assert "/proj/accept-0.2.72" in suite
    summary = " ".join(job["steps"][3]["command"])
    assert "release summary" in summary and "/proj/output/accept-cpu-0.2.72" in summary
    for step in job["steps"]:
        assert step["writes"] and all(w.startswith("/proj/output/accept-cpu-0.2.72") for w in step["writes"]) \
            or step["name"] == "base-env"


@pytest.mark.parametrize("workers, ok", [(1, True), (8, True), (16, True), (0, False), (17, False)])
def test_the_workers_stay_within_the_servers_budget(workers, ok):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    if ok:
        assert f"-n {workers}" in " ".join(release.accept_job("/p", "1.0.0", workers=workers)["steps"][1]["command"])
    else:
        with pytest.raises(release.ReleaseError, match="workers"):
            release.accept_job("/p", "1.0.0", workers=workers)


def test_the_command_writes_the_job_once(tmp_path, capsys):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr.cli import main

    out = tmp_path / "accept.json"
    argv = ["release", "accept-job", "--version", "0.2.72", "--project", "/proj", "--workers", "6", "--tmp",
            "/scratch", "--out", str(out)]
    assert main(argv) == 0
    job = json.loads(out.read_text(encoding="utf-8"))
    assert "-n 6" in " ".join(job["steps"][1]["command"]) and "TMPDIR=/scratch/ghtr-accept-0.2.72" in \
        " ".join(job["steps"][1]["command"])
    assert main(argv) != 0                                # written once
    capsys.readouterr()


def _folder(tmp_path, junit, rehearsal="rehearse level 1: PASS\nold-test: PASS\n", times="1000 1125\n"):
    folder = tmp_path / "accept-cpu-9.9.9"
    folder.mkdir()
    (folder / "suite.xml").write_text(junit, encoding="utf-8")
    (folder / "rehearse1.log").write_text("made-up lines\n" + rehearsal, encoding="utf-8")
    if times is not None:
        (folder / "suite.time").write_text(times, encoding="utf-8")
    return folder


def test_the_summary_counts_each_outcome_and_states_the_wall_time(tmp_path):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release
    from test_acceptance_summary import JUNIT

    text, accepted = release.acceptance_summary(_folder(tmp_path, JUNIT_OK))
    assert accepted is True and text.splitlines()[0] == "CPU PART ACCEPTED"
    assert "suite: 4 tests: 3 passed, 0 failed, 0 errors, 1 held as expected failures, 0 skipped" in text
    assert "wall 125 s" in text and "rehearse level 1: PASS" in text and "old-test: PASS" in text
    text, accepted = release.acceptance_summary(_folder(tmp_path / "b", JUNIT))
    assert accepted is False and text.startswith("NOT ACCEPTED") and "1 failed" in text


def test_the_summary_refuses_a_failed_rehearsal_or_a_missing_time(tmp_path):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    text, accepted = release.acceptance_summary(_folder(tmp_path, JUNIT_OK, rehearsal="rehearse level 1: FAIL\n"))
    assert accepted is False and "NOT ACCEPTED: level 1" in text
    text, accepted = release.acceptance_summary(_folder(tmp_path / "t", JUNIT_OK, times=None))
    assert accepted is False and "no wall time" in text


def test_the_summary_command_writes_the_acceptance_file(tmp_path, capsys):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr.cli import main

    folder = _folder(tmp_path, JUNIT_OK)
    assert main(["release", "summary", "--folder", str(folder)]) == 0
    assert (folder / "acceptance.txt").read_text(encoding="utf-8").startswith("CPU PART ACCEPTED")
    assert "wall 125 s" in capsys.readouterr().out


def test_a_release_is_built_only_with_the_commit_hook_active(tmp_path):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from datetime import datetime, timezone

    from ghtr import release
    from test_release import _copy_tree, _git, _set_number

    repo = _copy_tree(tmp_path / "repo")
    _set_number(repo, "9.9.8")
    _git(repo, "config", "--unset", "core.hooksPath")
    _git(repo, "tag", "v9.9.8")
    with pytest.raises(release.ReleaseError, match="commit hook"):
        release.build(repo, tmp_path / "releases", datetime.now(timezone.utc))
    assert not (tmp_path / "releases" / "9.9.8").exists()


def test_every_test_a_spec_names_exists():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    names = set()
    for path in (ROOT / "tests").rglob("test_*.py"):
        names |= set(re.findall(r"(?m)^\s*def (test_\w+)", path.read_text(encoding="utf-8")))
    stale = []
    for spec in sorted((ROOT / "openspec" / "changes").glob("**/specs/*/spec.md")):
        for i, line in enumerate(spec.read_text(encoding="utf-8").splitlines(), 1):
            if "**Test:**" in line:
                stale += [f"{spec.relative_to(ROOT)}:{i} {n}" for n in re.findall(r"`(test_\w+)`", line)
                          if n not in names]
    assert stale == []


def test_the_hook_check_skips_in_a_copy_without_the_hook(tmp_path, monkeypatch):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    import test_public_repo
    from test_release import _copy_tree, _git

    repo = _copy_tree(tmp_path / "repo")
    _git(repo, "config", "--unset", "core.hooksPath")
    monkeypatch.setattr(test_public_repo, "ROOT", repo)
    with pytest.raises(pytest.skip.Exception, match="the commit hook is not active in this copy"):
        test_public_repo.test_hooks_run_the_guard()
    (repo / ".githooks" / "pre-commit").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")   # planted: no guard
    with pytest.raises(AssertionError):
        test_public_repo.test_hooks_run_the_guard()     # the hooks' content is checked in every copy
