"""release: the acceptance summary reads the suite's junit record by outcome (research session, 2026-12-01; tests
first, 0.2.24). Known-bad of the night of 2026-12-01: a summary counted a test held as an expected failure (strict
xfail) among the passed ("14 tests, 14 passed" where 13 passed and one was held)."""
import pytest

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" errors="0" failures="1" skipped="2" tests="6">
<testcase classname="tests.test_a" name="test_passes" />
<testcase classname="tests.test_a" name="test_real_passes" />
<testcase classname="tests.test_a" name="test_real_held"><skipped type="pytest.xfail" message="tests-first: made-up" /></testcase>
<testcase classname="tests.test_a" name="test_real_not_run"><skipped type="pytest.skip" message="not run here" /></testcase>
<testcase classname="tests.test_a" name="test_fails"><failure message="made-up">boom</failure></testcase>
<testcase classname="tests.test_a" name="test_real_xpassed" />
</testsuite></testsuites>
"""

sm = pytest.mark.xfail(strict=True, reason="tests-first: the acceptance summary by outcome (0.2.24)")


@sm
def test_the_summary_counts_each_outcome_apart(tmp_path):
    """release: Every requirement has a passing test"""
    from ghtr import release

    path = tmp_path / "suite.xml"
    path.write_text(JUNIT, encoding="utf-8")
    got = release.suite_summary(path, group_prefix="test_real_")
    assert got["all"] == {"tests": 6, "passed": 3, "failed": 1, "errors": 0, "xfailed": 1, "skipped": 1}
    assert got["group"] == {"tests": 4, "passed": 2, "failed": 0, "errors": 0, "xfailed": 1, "skipped": 1}
    assert got["held"] == ["tests.test_a::test_real_held"]
    line = release.summary_line(got)
    assert "1 held as expected failures" in line and "14 passed" not in line
    assert line.startswith("suite: 6 tests: 3 passed, 1 failed, 0 errors, 1 held as expected failures, 1 skipped")
    assert release.accepted(got) is False                        # any failure or error: not accepted
