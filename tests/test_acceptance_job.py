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

ROOT = Path(__file__).resolve().parent.parent
V = __import__("importlib.metadata").metadata.version("ghtr")      # the package's own number (release 33 review)
JUNIT_OK = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="0" failures="0" skipped="1" tests="4">
<testcase classname="tests.test_a" name="test_one" />
<testcase classname="tests.test_a" name="test_two" />
<testcase classname="tests.test_a" name="test_held"><skipped type="pytest.xfail" message="tests-first: made-up" /></testcase>
<testcase classname="tests.test_a" name="test_three" />
</testsuite></testsuites>
"""


def test_the_job_runs_the_suite_in_parallel_with_its_temporary_files_inside_the_project():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    job = release.accept_job("/proj", V)
    assert job["name"] == f"accept-cpu-{V}" and job["version"] == V and job["kind"] == "other"
    assert [s["name"] for s in job["steps"]] == ["base-env", "suite", "rehearse-level-1", "summary"]
    suite = " ".join(job["steps"][1]["command"])
    assert "-n 8" in suite and "no:xdist" not in suite and "--dist loadgroup" in suite
    assert f"TMPDIR=/proj/work/tmp-accept-{V} " in suite and "/tmp" not in suite.replace("/work/tmp-", "")
    assert "-o tmp_path_retention_count=1 -o tmp_path_retention_policy=failed" in suite
    assert f"du -sk /proj/work/tmp-accept-{V}" in suite and f"/proj/output/accept-cpu-{V}/scratch.kb" in suite
    assert "OMP_NUM_THREADS=1" in suite
    assert f"/proj/output/accept-cpu-{V}/suite.time" in suite and "date +%s" in suite
    assert f"/proj/accept-{V}" in suite
    summary = " ".join(job["steps"][3]["command"])
    assert "release summary" in summary and f"/proj/output/accept-cpu-{V}" in summary
    for step in job["steps"]:
        assert step["writes"] and all(w.startswith(f"/proj/output/accept-cpu-{V}") for w in step["writes"]) \
            or step["name"] == "base-env"
    every = " ".join(" ".join(st["command"]) for st in job["steps"])
    assert "/tmp" not in every.replace("/work/tmp-", "")     # the server's rule: nothing outside the project


def test_the_job_is_for_this_packages_own_number_only():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    with pytest.raises(release.ReleaseError, match="the queue's preflight would refuse"):
        release.accept_job("/proj", V + ".1")
    assert release.accept_job("/proj", "1.0.0", number="1.0.0")["version"] == "1.0.0"


def test_outside_the_project_only_when_asked():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    suite = " ".join(release.accept_job("/proj", V, tmp="/tmp")["steps"][1]["command"])
    assert f"TMPDIR=/tmp/ghtr-accept-{V} " in suite


@pytest.mark.parametrize("workers, ok", [(1, True), (8, True), (16, True), (0, False), (17, False)])
def test_the_workers_stay_within_the_servers_budget(workers, ok):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release

    if ok:
        assert f"-n {workers}" in " ".join(release.accept_job("/p", V, workers=workers)["steps"][1]["command"])
    else:
        with pytest.raises(release.ReleaseError, match="workers"):
            release.accept_job("/p", V, workers=workers)


def test_the_command_writes_the_job_once(tmp_path, capsys):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr.cli import main

    out = tmp_path / "accept.json"
    argv = ["release", "accept-job", "--version", V, "--project", "/proj", "--workers", "6", "--tmp",
            "/scratch", "--out", str(out)]
    assert main(argv) == 0
    job = json.loads(out.read_text(encoding="utf-8"))
    assert "-n 6" in " ".join(job["steps"][1]["command"]) and f"TMPDIR=/scratch/ghtr-accept-{V}" in \
        " ".join(job["steps"][1]["command"])
    assert main(argv) != 0                                # written once
    capsys.readouterr()


def _folder(tmp_path, junit, rehearsal="rehearse level 1: PASS\nold-test: PASS\n", times="1000 1125\n"):
    folder = tmp_path / "accept-cpu-9.9.9"
    folder.mkdir(parents=True)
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


def test_the_summary_names_every_skip_the_tests_not_run_here_and_the_folders_size(tmp_path):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    from ghtr import release
    from test_acceptance_summary import JUNIT

    folder = _folder(tmp_path, JUNIT)
    (folder / "suite.log").write_text("....\nnot run here: needs the real model input: 17 tests (tests/a.py::x)\n",
                                      encoding="utf-8")
    (folder / "scratch.kb").write_text("2048 /proj/work/tmp-accept-9.9.9\n", encoding="utf-8")
    text, _ = release.acceptance_summary(folder)
    assert "skipped: tests.test_a::test_real_not_run: not run here" in text
    assert "held: tests.test_a::test_real_held" in text
    assert "(real-model tests: 4 run, 2 passed, 17 not run here); no reruns" in text      # 0 / 0 before the review
    assert "temporary folder /proj/work/tmp-accept-9.9.9: 2 MB" in text
    (folder / "suite.log").write_text("....\n", encoding="utf-8")
    assert "0 not run here" in release.acceptance_summary(folder)[0]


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


def spec_test_names(text):
    """Every name of every **Test:** list in a spec's text, with its line: the list runs on over its continuation
    lines up to a blank line, the next bullet or a heading (release 33 review: the first line only was read)."""
    out, inside = [], False
    for i, line in enumerate(text.splitlines(), 1):
        if "**Test:**" in line:
            inside = True
        elif not line.strip() or line.lstrip().startswith(("- ", "#")):
            inside = False
        if inside:
            out += [(i, n) for n in re.findall(r"`(test_\w+)`", line)]
    return out


def test_a_name_on_a_continuation_line_is_read():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    text = ("- **Source:** made up.\n- **Test:** `test_one`, `test_two`,\n  `test_planted_on_line_three`.\n"
            "  `test_four`\n\n`test_not_in_a_list`\n- **Test:** `test_five`\n- next `test_not_either`\n")
    assert spec_test_names(text) == [(2, "test_one"), (2, "test_two"), (3, "test_planted_on_line_three"),
                                     (4, "test_four"), (7, "test_five")]


def test_every_test_a_spec_names_exists():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    names = set()
    for path in (ROOT / "tests").rglob("test_*.py"):
        names |= set(re.findall(r"(?m)^\s*def (test_\w+)", path.read_text(encoding="utf-8")))
    stale = []
    for spec in sorted((ROOT / "openspec" / "changes").glob("**/specs/*/spec.md")):
        stale += [f"{spec.relative_to(ROOT)}:{i} {n}" for i, n in spec_test_names(spec.read_text(encoding="utf-8"))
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


def test_the_browsers_tests_share_one_worker():
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    import conftest

    assert all((ROOT / "tests" / name).is_file() for name in conftest.BROWSER_FILES)
    assert "--dist loadgroup" in (ROOT / ".githooks" / "pre-commit").read_text(encoding="utf-8")
    planted = conftest.browser_outside_group("tests/test_x.py::test_y", started=True, grouped=False)
    assert planted and "tests/test_x.py::test_y" in planted and "BROWSER_FILES" in planted
    assert conftest.browser_outside_group("t", started=True, grouped=True) is None
    assert conftest.browser_outside_group("t", started=False, grouped=False) is None


def test_the_browsers_leftovers_in_its_own_folder_are_found(tmp_path):
    """release: Acceptance runs from the package, in parallel, with a summary by outcome"""
    import stray

    before = stray.browser_entries(tmp_path)
    (tmp_path / "ghtr-browser-abc").mkdir()                     # planted: a browser root left behind
    (tmp_path / "other").mkdir()
    assert stray.temp_leftovers(before, stray.browser_entries(tmp_path), stray.BROWSER_PREFIXES) == ["ghtr-browser-abc"]

