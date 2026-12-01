"""test-sets: a version is built, read, then registered (research session 2026-12-01, the rule for every version
after test_v1's night; the owner's standing rule: the newest registered version is the current, official one, so a
version gains that title only after its acceptance report has been read). Tests first, 0.2.24."""
from datetime import datetime, timezone

import pytest

from conftest import stamp_for
from test_old_test_build import NOW, _catalogue, _setup

bu = pytest.mark.xfail(strict=True, reason="tests-first: build, read, then register (0.2.24)")


@bu
def test_a_version_built_without_registering_is_not_current_until_registered(sample_setup, capsys):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in ("export_1.json", "export_2.json", "export_3.json"):
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["testset", "build", "--stamp", "stamp.json", "--no-register", "--config", cfg]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == (
        "testset test_v1: headline 1, old-style 0, foreign 0, left out 0 (built, not registered: read its acceptance "
        "report, then ghtr testset register test_v1)")
    home = sample_setup["records_root"] / "tests"
    assert testset.current(home) is None
    assert main(["testset", "register", "test_v1", "--config", cfg]) == 0
    assert capsys.readouterr().out.strip() == "testset test_v1: registered (current)"
    assert testset.current(home) == "test_v1"
    assert main(["testset", "check", "--config", cfg]) == 0


@bu
def test_the_old_test_is_accepted_against_a_built_version_by_name(sample_setup, tmp_path):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home)
    testset.write_built(tests_home, version)
    assert testset.current(tests_home) is None
    report = testset.accept_old_test(cfg, version.name)
    assert report["test_version"] == version.name and report["passed"]
    with pytest.raises(testset.TestSetError, match="no test version is registered"):
        testset.accept_old_test(cfg)                                  # without a name: the current one, as before
