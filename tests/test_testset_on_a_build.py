"""A test version built on an existing catalogue build (release 18, 2026-12-03).

`ghtr testset build --catalogue BUILD` builds the next test version on the named build of the output root as it is: no
catalogue is built or written (the catalogue folder's listing is unchanged), its sets equal a version built the old way
(`--stamp`) on the same build, and the version's record names the build and how it was given (`catalogue_build`).
Refused, with nothing written: a build that is not there, an incomplete one, `--catalogue` with `--stamp`, or neither.
"""
import re
import time
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 18 (2026-12-03)")

from conftest import stamp_for
from test_read_lines_agree import _run


def _ledger_and_build(sample_setup, capsys):
    """The ledger synced, a stamp, and one catalogue build -> (config, the build's name)."""
    cfg = str(sample_setup["config"])
    for name in ("export_1.json", "export_2.json", "export_3.json"):
        assert _run(capsys, "ledger", "sync", name, "--config", cfg)[0] == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    code, out = _run(capsys, "catalogue", "build", "--stamp", "stamp.json", "--config", cfg)
    assert code == 0, out
    return cfg, sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir())[-1]


def _listing(sample_setup):
    return sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir())


def test_a_version_on_a_named_build_writes_no_catalogue_and_equals_the_old_way(sample_setup, capsys):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    cfg, build = _ledger_and_build(sample_setup, capsys)
    before = _listing(sample_setup)
    code, out = _run(capsys, "testset", "build", "--catalogue", build, "--no-register", "--config", cfg)
    assert code == 0, out
    assert _listing(sample_setup) == before
    home = sample_setup["records_root"] / "tests"
    named_rows, named = testset.read_version(home / testset.BUILT, "test_v1")
    assert named["catalogue_build"] == {"build": build, "given": "--catalogue"}
    code, out = _run(capsys, "testset", "set-aside", "test_v1", "--reason", "made-up: compared with the old way",
                     "--config", cfg)                    # one built, unregistered version at a time
    assert code == 0, out
    time.sleep(1.1)                                      # a catalogue run is named by the second
    code, out = _run(capsys, "testset", "build", "--stamp", "stamp.json", "--no-register", "--config", cfg)
    assert code == 0, out
    name = re.search(r"^testset (test_v\d+): ", out, re.M).group(1)    # the name the build gave (after the set-aside)
    old_rows, old_way = testset.read_version(home / testset.BUILT, name)
    assert old_way["catalogue_build"]["given"] == "built from the stamp stamp.json"
    assert named["sets"] == old_way["sets"] and named["left_out"] == old_way["left_out"]
    assert named_rows == old_rows


@pytest.mark.parametrize("case, message", [
    ("absent", "--catalogue 20990101T000000Z: no such catalogue build"),
    ("incomplete", "--catalogue 20990101T000000Z: the build is incomplete (no catalogue.jsonl)"),
    ("both", "give --stamp (a new catalogue build) or --catalogue BUILD, not both"),
    ("neither", "give --stamp (a new catalogue build) or --catalogue BUILD"),
])
def test_refusals_write_nothing(sample_setup, capsys, case, message):
    """test-sets: Frozen versions; the newest is current"""
    cfg, build = _ledger_and_build(sample_setup, capsys)
    if case == "incomplete":
        folder = sample_setup["output_root"] / "catalogue" / "20990101T000000Z"
        folder.mkdir()
        (folder / "build.json").write_text("{}", encoding="utf-8")
    given = {"absent": ["--catalogue", "20990101T000000Z"], "incomplete": ["--catalogue", "20990101T000000Z"],
             "both": ["--catalogue", build, "--stamp", "stamp.json"], "neither": []}[case]
    before = _listing(sample_setup)
    code, out = _run(capsys, "testset", "build", *given, "--no-register", "--config", cfg)
    assert code == 2 and message in out, out
    assert _listing(sample_setup) == before
    home = sample_setup["records_root"] / "tests"
    assert not any(home.glob("built/test_v*")) and not (home / "test_v1").exists()
