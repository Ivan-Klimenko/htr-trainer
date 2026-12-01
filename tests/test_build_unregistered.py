"""test-sets: a version is built, read, then registered (research session 2026-12-01, the rule for every version
after test_v1's night; the owner's standing rule: the newest registered version is the current, official one, so a
version gains that title only after its acceptance report has been read). Tests first, 0.2.24."""
from datetime import datetime, timezone

import pytest

from conftest import stamp_for
from test_old_test_build import NOW, _catalogue, _setup



def _real_crop(data):
    """o1's crop made from its page, as the old test would hold it (corrected 2026-12-01: the default white crop never
    passes the acceptance's comparison, by design)."""
    from ghtr import pictures

    page = (data / "pages" / "docU" / "p1.png").read_bytes()
    return pictures.line_picture(page, [[12, 20], [612, 20], [612, 60], [12, 60]], "T/2", owner_fix=True)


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


def test_the_old_test_is_accepted_against_a_built_version_by_name(sample_setup, tmp_path):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path, o1_crop=_real_crop)
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home)
    testset.write_built(tests_home, version)
    assert testset.current(tests_home) is None
    report = testset.accept_old_test(cfg, version.name)
    assert report["test_version"] == version.name and report["passed"]
    with pytest.raises(testset.TestSetError, match="no test version is registered"):
        testset.accept_old_test(cfg)                                  # without a name: the current one, as before


# --- research 2026-12-01: the rule in code, not a promise -------------------------------------------------------------

def _built(sample_setup, tmp_path):
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path, o1_crop=_real_crop)
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home)
    testset.write_built(tests_home, version)
    return cfg, tests_home, version.name


def test_a_built_unregistered_version_is_read_or_scored_by_nothing(sample_setup, tmp_path):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import reading, scoring

    cfg, _, name = _built(sample_setup, tmp_path)
    message = rf"{name} is built, not registered"
    with pytest.raises(reading.ReadError, match=message):                 # checked before any model is opened
        reading.read(cfg, tmp_path / "no-model", name, tmp_path / "reads")
    with pytest.raises(scoring.ScoreError, match=message):
        scoring.readout(cfg, {}, "made-up", test_version=name)


def test_registering_needs_the_acceptance_report_and_records_its_verdict(sample_setup, tmp_path):
    """test-sets: Frozen versions; the newest is current"""
    import hashlib
    import json

    from ghtr import testset
    from ghtr.cli import main

    cfg, tests_home, name = _built(sample_setup, tmp_path)
    config = str(sample_setup["config"])
    with pytest.raises(testset.TestSetError, match=rf"{name}: no acceptance report; run ghtr test accept --version {name} "
                                                    r"first"):
        testset.register_built(cfg, tests_home, name)
    assert main(["test", "accept", "--version", name, "--config", config]) == 0
    report = sample_setup["output_root"] / "test-accept" / f"{name}.json"
    assert json.loads(report.read_text(encoding="utf-8"))["test_version"] == name
    testset.register_built(cfg, tests_home, name)
    entry = next(e for e in testset.load_registry(tests_home)["versions"] if e["name"] == name)
    assert entry["acceptance"] == {"kind": "old test", "passed": True,
                                   "report_sha256": hashlib.sha256(report.read_bytes()).hexdigest(), "despite": None}
    assert testset.current(tests_home) == name


def test_a_failed_report_registers_only_with_words_on_record(sample_setup, tmp_path):
    """test-sets: Frozen versions; the newest is current"""
    import json

    from ghtr import testset

    cfg, tests_home, name = _built(sample_setup, tmp_path)
    report = sample_setup["output_root"] / "test-accept" / f"{name}.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({"test_version": name, "passed": False}), encoding="utf-8")   # a planted failed report
    with pytest.raises(testset.TestSetError, match=rf"{name}: its acceptance report did not pass; register it only with "
                                                    r"--despite and the reason"):
        testset.register_built(cfg, tests_home, name)
    testset.register_built(cfg, tests_home, name, despite="made-up: the owner's word to use it anyway")
    entry = next(e for e in testset.load_registry(tests_home)["versions"] if e["name"] == name)
    assert entry["acceptance"]["passed"] is False
    assert entry["acceptance"]["despite"] == "made-up: the owner's word to use it anyway"


def test_without_an_old_test_the_build_check_stands_in_for_the_report(sample_setup, tmp_path):
    """test-sets: Frozen versions; the newest is current

    A version built with no old-test input (a later, new test): registering runs the plain build check (every file
    and picture of the built version matches its record) and records it as the acceptance."""
    from conftest import sync_exports

    from ghtr import catalogue, testset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json", "export_3.json"))
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home)
    testset.write_built(tests_home, version)
    testset.register_built(cfg, tests_home, version.name)
    entry = next(e for e in testset.load_registry(tests_home)["versions"] if e["name"] == version.name)
    assert entry["acceptance"]["kind"] == "build check" and entry["acceptance"]["passed"] is True


def test_the_accept_command_takes_a_version_by_name():
    """test-sets: Frozen versions; the newest is current"""
    from ghtr.cli import parser

    assert parser().parse_args(["test", "accept", "--version", "test_v9"]).version == "test_v9"
