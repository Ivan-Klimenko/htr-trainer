"""A set built on an existing catalogue build (release 16, 2026-12-03).

`ghtr trainset build --card C --catalogue BUILD` builds the card's set on the named build of the output root as it is:
no catalogue is built or written (the catalogue folder's listing is unchanged), and a set built so is identical row for
row to one built the old way (`--stamp`) on the same build. The plan records the build and how it was given
(`catalogue_build`). Refused,
with nothing written: a build that is not there, a build that is incomplete (no catalogue.jsonl, build.json or
conflicts.json), `--catalogue` together with `--stamp` (or neither), and a card whose label method was registered from
another build: `labels register` now records the agreement run's catalogue build in the method's entry
(`catalogue_build`), and the set must be on that build. A method that records no build is not checked.
"""
import json
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: a set on a named catalogue build (2026-12-03)")

from conftest import stamp_for
from test_labels_register import _register, registered_setup  # noqa: F401  (an agreement run ready to register)
from test_read_lines_agree import _run
from test_written_set_check import EXPORTS


def _cards(sample_setup):
    """C0005 and C0006: C0001's content, each its own experiment and set name (the same values), listed with the legacy
    cards as the experiment tests list theirs."""
    from test_experiment_sets import _seed_card

    _seed_card(sample_setup, "C0005", 1, "C0005-train", experiment="E5")
    _seed_card(sample_setup, "C0006", 1, "C0006-train", experiment="E6")


def _old_way(sample_setup, capsys):
    """The ledger synced, a stamp, and C0005's set built the old way -> (the stamp's name, the build's name)."""
    _cards(sample_setup)
    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert _run(capsys, "ledger", "sync", name, "--config", cfg)[0] == 0
    stamp = stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    code, out = _run(capsys, "trainset", "build", "--card", "C0005", "--stamp", stamp.name, "--config", cfg)
    assert code == 0, out
    return stamp.name, sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir())[-1]


def _rows(sample_setup, name):
    from ghtr.trainset_folder import read_manifest

    folder = sample_setup["output_root"] / "trainsets" / name
    return {part: read_manifest(folder, part) for part in ("train", "validation", "synthetic")}


def _plan(sample_setup, name):
    return json.loads((sample_setup["output_root"] / "trainsets" / name / "plan.json").read_text(encoding="utf-8"))


def test_a_set_on_a_named_build_writes_no_catalogue_and_equals_the_old_way_row_for_row(sample_setup, capsys):
    """training-set: The plan is what the trainer reads"""
    stamp, build = _old_way(sample_setup, capsys)
    before = sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir())
    code, out = _run(capsys, "trainset", "build", "--card", "C0006", "--catalogue", build,
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    assert sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir()) == before
    assert _rows(sample_setup, "C0006-train") == _rows(sample_setup, "C0005-train")
    assert _plan(sample_setup, "C0006-train")["catalogue_build"] == {"build": build, "given": "--catalogue"}
    assert _plan(sample_setup, "C0005-train")["catalogue_build"] == {"build": build,
                                                                     "given": f"built from the stamp {stamp}"}


@pytest.mark.parametrize("case, message", [
    ("absent", "--catalogue 20990101T000000Z: no such catalogue build"),
    ("incomplete", "--catalogue 20990101T000000Z: the build is incomplete (no catalogue.jsonl)"),
    ("both", "give --stamp (a new catalogue build) or --catalogue BUILD, not both"),
    ("neither", "give --stamp (a new catalogue build) or --catalogue BUILD"),
])
def test_refusals_write_nothing(sample_setup, capsys, case, message):
    """training-set: The plan is what the trainer reads"""
    stamp, build = _old_way(sample_setup, capsys)
    if case == "incomplete":
        folder = sample_setup["output_root"] / "catalogue" / "20990101T000000Z"
        folder.mkdir()
        (folder / "build.json").write_text("{}", encoding="utf-8")
    given = {"absent": ["--catalogue", "20990101T000000Z"], "incomplete": ["--catalogue", "20990101T000000Z"],
             "both": ["--catalogue", build, "--stamp", stamp], "neither": []}[case]
    before = sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir())
    code, out = _run(capsys, "trainset", "build", "--card", "C0006", *given, "--config", str(sample_setup["config"]))
    assert code == 2 and message in out, out
    assert not (sample_setup["output_root"] / "trainsets" / "C0006-train").exists()
    assert sorted(p.name for p in (sample_setup["output_root"] / "catalogue").iterdir()) == before


def test_register_records_the_agreement_runs_build_and_a_set_on_another_build_is_refused(registered_setup, capsys):
    """labels: Weak-agreement lines"""
    from ghtr import trainset

    s = registered_setup
    report = s["output_root"] / "labels-agree" / "ag1" / "report.json"
    report.write_text(json.dumps({**json.loads(report.read_text(encoding="utf-8")),
                                  "catalogue_build": "20260109T120000Z"}), encoding="utf-8")
    code, out = _register(capsys, s)
    assert code == 0, out
    assert 'catalogue_build = "20260109T120000Z"' in (s["records_root"] / "label_methods.toml").read_text(
        encoding="utf-8")
    trainset.check_method_build(s["cfg"], {"label_method": "agree/1"}, "20260109T120000Z")        # the same build
    with pytest.raises(trainset.TrainSetError, match=r"^label method agree/1 was registered from catalogue build "
                                                     r"20260109T120000Z; the set would be on 20260110T120000Z"):
        trainset.check_method_build(s["cfg"], {"label_method": "agree/1"}, "20260110T120000Z")
    trainset.check_method_build(s["cfg"], {"label_method": "p2f/1"}, "20260110T120000Z")    # records no build
