"""A failed build set aside; the new name checked first; the acceptance names its build (2026-12-02).

A built, unregistered version keeps its name: version names are the registered count + 1, so every new build would be
refused, and only at the write. `ghtr testset set-aside NAME --reason TEXT` moves it whole into
records/tests/set_aside/<name>.<built_at as YYYYMMDDTHHMMSSZ>/ (files unchanged), with set_aside.json beside the files
(name, reason, by, when, the version record's sha256, built_at, package, and the acceptance report copied as
acceptance.json when one exists for this very build). It refuses by name, moving nothing: a registered version, a
missing one, no reason; and it is a release door. `testset build` checks the new name before any catalogue or picture
is made, and names the way out. A set-aside version is read by nothing: the version resolver refuses its name. The
acceptance report states the build it read (its built_at and package), and the command prints them.
"""
import hashlib
import json
from datetime import datetime, timezone

import pytest

from test_old_test_build import NOW, _catalogue, _setup

REASON = "made-up: the acceptance failed on the picture kind; built again after the fix"


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


@pytest.fixture
def built(sample_setup, tmp_path, capsys):
    """The docU setup with a version built and not registered (test_v1), and its acceptance report."""
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, _catalogue(cfg, home, tmp_path), NOW, tests_home)
    folder = testset.write_built(tests_home, version)
    _run(capsys, "test", "accept", "--version", version.name, "--config", str(sample_setup["config"]))
    return {"cfg": cfg, "home": home, "tests_home": tests_home, "folder": folder, "version": version}


def _hashes(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def test_set_aside_moves_an_unregistered_build_whole_with_its_note(sample_setup, built, capsys):
    """test-sets: Frozen versions; the newest is current"""
    record = json.loads((built["folder"] / "version.json").read_text(encoding="utf-8"))
    files = _hashes(built["folder"])
    version_sha = hashlib.sha256((built["folder"] / "version.json").read_bytes()).hexdigest()
    report = sample_setup["output_root"] / "test-accept" / "test_v1.json"
    assert report.is_file()                                                   # the plant holds
    code, out = _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON,
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    stamp = datetime.fromisoformat(record["built_at"]).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    aside = built["tests_home"] / "set_aside" / f"test_v1.{stamp}"
    assert not built["folder"].exists()
    moved = _hashes(aside)
    assert {k: v for k, v in moved.items() if k not in ("set_aside.json", "acceptance.json")} == files
    note = json.loads((aside / "set_aside.json").read_text(encoding="utf-8"))
    assert (note["name"], note["reason"], note["by"]) == ("test_v1", REASON, "the working session")
    assert (note["version_sha256"], note["built_at"], note["package"]) == (version_sha, record["built_at"],
                                                                          record["package"])
    assert datetime.fromisoformat(note["when"].replace("Z", "+00:00")).tzinfo is not None
    assert note["acceptance"] == "acceptance.json"
    assert (aside / "acceptance.json").read_bytes() == report.read_bytes()


def test_after_set_aside_a_new_build_takes_the_name(sample_setup, built, tmp_path, capsys):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    assert _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON,
                "--config", str(sample_setup["config"]))[0] == 0
    (tmp_path / "again").mkdir()
    again = testset.build(built["cfg"], _catalogue(built["cfg"], built["home"], tmp_path / "again"), NOW,
                          built["tests_home"])
    assert again.name == "test_v1"
    assert testset.write_built(built["tests_home"], again).is_dir()


@pytest.mark.parametrize("case, name, reason, message", [
    ("registered", "test_v1", REASON, "test_v1 is registered; only a built, unregistered version is set aside"),
    ("missing", "test_v9", REASON, "test_v9: no built version of that name"),
    ("no reason", "test_v1", "  ", "test_v1: setting a version aside needs a reason (--reason)"),
])
def test_set_aside_is_refused_by_name_and_moves_nothing(sample_setup, built, capsys, case, name, reason, message):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    if case == "registered":
        testset.register_built(built["cfg"], built["tests_home"], "test_v1", despite="made-up: registered for the test")
    before = _hashes(built["tests_home"])
    code, out = _run(capsys, "testset", "set-aside", name, "--reason", reason, "--config", str(sample_setup["config"]))
    assert code == 2 and message in out, out
    assert _hashes(built["tests_home"]) == before


def test_set_aside_is_a_release_door(sample_setup, built, tmp_path, monkeypatch, capsys):
    """release: No uncommitted code runs"""
    from ghtr import release
    from test_release import _dirty

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    config = tmp_path / "real.toml"
    config.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                      encoding="utf-8")
    code, out = _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON, "--config", str(config))
    assert code == 2 and f"ghtr: setting a test version aside refused: not a release install ({dirty.stamp}" in out
    assert built["folder"].is_dir()


def test_testset_build_checks_the_new_name_before_anything_is_made(sample_setup, built, capsys):
    """test-sets: Frozen versions; the newest is current

    With test_v1 built and not registered, `testset build` is refused at once, naming the way out: the stamp it is
    given does not even exist, and no catalogue build is made."""
    catalogue_runs = sample_setup["output_root"] / "catalogue"
    before = sorted(p.name for p in catalogue_runs.iterdir()) if catalogue_runs.is_dir() else []
    code, out = _run(capsys, "testset", "build", "--stamp", "no-such-stamp.json", "--config",
                     str(sample_setup["config"]))
    assert code == 2, out
    assert ("test_v1 is built and not registered; register it, or set it aside with a reason "
            "(ghtr testset set-aside test_v1 --reason ...)") in out
    assert (sorted(p.name for p in catalogue_runs.iterdir()) if catalogue_runs.is_dir() else []) == before


def test_a_set_aside_version_is_read_by_nothing(sample_setup, built, tmp_path, capsys):
    """test-sets: Frozen versions; the newest is current

    After test_v1 is set aside (and no new build takes its name): the acceptance, registering, a read and a read-out
    naming test_v1 are each refused by name."""
    from ghtr import reading, scoring, testset

    config = str(sample_setup["config"])
    assert _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON, "--config", config)[0] == 0
    said = "test_v1 is set aside"
    code, out = _run(capsys, "test", "accept", "--version", "test_v1", "--config", config)
    assert code == 2 and said in out, out
    code, out = _run(capsys, "testset", "register", "test_v1", "--config", config)
    assert code == 2 and said in out, out
    with pytest.raises((testset.TestSetError, reading.ReadError), match=said):
        reading.read(built["cfg"], tmp_path / "no-model", "test_v1", tmp_path / "read")
    with pytest.raises((testset.TestSetError, scoring.ScoreError), match=said):
        scoring.readout(built["cfg"], {}, "s1", test_version="test_v1")


def test_the_acceptance_report_names_the_build_it_read(sample_setup, built, capsys):
    """test-sets: Frozen versions; the newest is current"""
    record = built["version"].record
    code, out = _run(capsys, "test", "accept", "--version", "test_v1", "--config", str(sample_setup["config"]))
    report = json.loads((sample_setup["output_root"] / "test-accept" / "test_v1.json").read_text(encoding="utf-8"))
    assert (report["version_built_at"], report["version_package"]) == (record["built_at"], record["package"])
    summary = [x for x in out.splitlines() if x.startswith("acceptance of test_v1")]
    assert summary and record["built_at"] in summary[0] and record["package"] in summary[0], out


# --- (a) an earlier release's acceptance report, given explicitly and matched by its file time --------------------------

EARLIER = pytest.mark.xfail(strict=True, reason="tests-first: an earlier release's acceptance report matched by its file "
                                                "time (2026-12-02)")
MATCHED = "report of an earlier release: matched to this build by its file time"


def _earlier_report(path, test_version="test_v1", when=datetime(2026, 6, 1, tzinfo=timezone.utc), fields=None):
    """A planted acceptance report of an earlier release (no build fields unless given), its file time set."""
    import os

    path.write_text(json.dumps({"test_version": test_version, "passed": False, "lines": [], **(fields or {})}),
                    encoding="utf-8")
    os.utime(path, (when.timestamp(), when.timestamp()))
    return path


@EARLIER
def test_an_earlier_releases_report_given_explicitly_is_matched_by_its_file_time(sample_setup, built, tmp_path,
                                                                                    capsys):
    """test-sets: Frozen versions; the newest is current

    A report without build fields, named by --acceptance, for test_v1, whose file time lies between the build and the
    set-aside moment: copied unchanged, and the note says how it was matched, with its file time and its source."""
    report = _earlier_report(tmp_path / "earlier_report.json")
    code, out = _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON, "--acceptance", str(report),
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    [aside] = list((built["tests_home"] / "set_aside").iterdir())
    assert (aside / "acceptance.json").read_bytes() == report.read_bytes()
    note = json.loads((aside / "set_aside.json").read_text(encoding="utf-8"))
    assert note["acceptance"] == "acceptance.json" and note["acceptance_match"] == MATCHED
    assert note["acceptance_file_time"].startswith("2026-06-01T00:00:00") and note["acceptance_source"] == str(report)


def test_an_earlier_releases_report_is_never_taken_by_default(sample_setup, built, capsys):
    """test-sets: Frozen versions; the newest is current

    (Kept as it is.) Without --acceptance, an earlier release's report in the acceptance folder (no build fields) is
    not taken, whatever its file time."""
    _earlier_report(sample_setup["output_root"] / "test-accept" / "test_v1.json")
    assert _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON,
                "--config", str(sample_setup["config"]))[0] == 0
    [aside] = list((built["tests_home"] / "set_aside").iterdir())
    assert json.loads((aside / "set_aside.json").read_text(encoding="utf-8"))["acceptance"] is None
    assert not (aside / "acceptance.json").exists()


@EARLIER
@pytest.mark.parametrize("case, message", [
    ("another version", "the report is for test_v7, not test_v1"),
    ("before the build", "its file time 2026-01-01T00:00:00Z is before the build"),
    ("after now", "its file time 2030-01-01T00:00:00Z is after now"),
    ("another build", "the report is for another build of test_v1"),
    ("missing", "no such report"),
])
def test_a_given_report_that_does_not_match_this_build_is_refused(sample_setup, built, tmp_path, capsys, case,
                                                                   message):
    """test-sets: Frozen versions; the newest is current"""
    path = tmp_path / "given_report.json"
    if case == "another version":
        _earlier_report(path, test_version="test_v7")
    elif case == "before the build":
        _earlier_report(path, when=datetime(2026, 1, 1, tzinfo=timezone.utc))
    elif case == "after now":
        _earlier_report(path, when=datetime(2030, 1, 1, tzinfo=timezone.utc))
    elif case == "another build":
        _earlier_report(path, fields={"version_built_at": "2025-01-01T00:00:00+00:00", "version_package": "0.0.1"})
    code, out = _run(capsys, "testset", "set-aside", "test_v1", "--reason", REASON, "--acceptance", str(path),
                     "--config", str(sample_setup["config"]))
    assert code == 2 and message in out and out.count("test_v1:") >= 1, out
    assert built["folder"].is_dir() and not (built["tests_home"] / "set_aside").exists()
