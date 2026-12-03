"""The doubles: two current cuts on one page over the same writing, listed and set aside (release 1, 2026-12-03; tests
first).

`ghtr catalogue doubles --name NAME` lists, over the latest catalogue build, every pair of lines on the same page whose
current cuts overlap: the intersection over union of their outlines above 0.5 ("overlap"), or at least 0.9 of the
smaller outline's area inside the larger ("contained"). Each pair says its numbers, how it was found, and which line
is left out, by rule:
- the line without the owner's text, when exactly one of the two has it;
- of two lines without the owner's text, the smaller (by its outline's area);
- of two lines with the owner's text, neither: listed for the owner ("both have the owner's text: for a look").
Written once under <output root>/doubles/NAME/doubles.json, naming the catalogue build.
`ghtr catalogue set-aside-doubles NAME --owner-words WORDS` records each left-out line as a line tag of kind "double"
(document_tags.toml [lines], the existing line-tag record, source owner_words:WORDS); a training set then counts those
lines out under the reason "a double: another cut on its page covers the same writing", by the line tags the set build
already reads (no change to the set build).
"""
import json
from datetime import datetime, timezone

import pytest

from conftest import stamp_for, sync_exports
from test_read_lines_agree import _run

DOUBLES = pytest.mark.xfail(strict=True,
                            reason="tests-first: release 1 (soups, label register, guarded lines, doubles) (2026-12-03)")

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
DOUBLE = "a double: another cut on its page covers the same writing"
PLANTED = {"l06": [20, 25, 620, 72],          # over l01 (the owner's text): IoU 0.87, 0.96 inside
           "l07": [30, 145, 600, 185],        # inside l03 (no text): IoU 0.76
           "l08": [20, 200, 300, 250]}        # inside l04 (the owner's text): IoU 0.47, all of it inside


@pytest.fixture
def doubled(sample_setup):
    """docA/p1 with three more layout lines over existing ones, the ledger synced, a catalogue build made."""
    data, records = sample_setup["data_root"], sample_setup["records_root"]
    layout = data / "layout" / "docA" / "p1.json"
    page = json.loads(layout.read_text(encoding="utf-8"))
    page["lines"].update(PLANTED)
    layout.write_text(json.dumps(page), encoding="utf-8")
    sync_exports(data, records / "ledger", EXPORTS)
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    from ghtr.cli import main

    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", str(sample_setup["config"])]) == 0
    return sample_setup


def _pairs(folder):
    listing = json.loads((folder / "doubles.json").read_text(encoding="utf-8"))
    return listing, {tuple(p["lines"]): p for p in listing["pairs"]}


@DOUBLES
def test_the_doubles_are_listed_with_their_numbers_and_the_line_left_out(doubled, capsys):
    """catalogue: Every piece of owner work is accounted for"""
    s = doubled
    code, out = _run(capsys, "catalogue", "doubles", "--name", "d1", "--config", str(s["config"]))
    assert code == 0, out
    listing, pairs = _pairs(s["output_root"] / "doubles" / "d1")
    [build] = [p.name for p in (s["output_root"] / "catalogue").iterdir()]
    assert listing["catalogue_build"] == build
    assert listing["rule"] == {"overlap": "intersection over union above 0.5",
                               "contained": "at least 0.9 of the smaller outline's area inside the larger"}
    assert set(pairs) == {("docA/p1/l01", "docA/p1/l06"), ("docA/p1/l03", "docA/p1/l07"),
                          ("docA/p1/l04", "docA/p1/l08")}                        # nothing else on the page
    a = pairs[("docA/p1/l01", "docA/p1/l06")]
    assert a["found_by"] == ["overlap", "contained"] and a["iou"] == pytest.approx(27000 / 31200, abs=1e-3)
    assert (a["leave_out"], a["because"]) == ("docA/p1/l06", "the other line has the owner's text")
    b = pairs[("docA/p1/l03", "docA/p1/l07")]
    assert b["found_by"] == ["overlap", "contained"] and b["inside"] == pytest.approx(1.0)
    assert (b["leave_out"], b["because"]) == ("docA/p1/l07", "of two lines without the owner's text, the smaller")
    c = pairs[("docA/p1/l04", "docA/p1/l08")]
    assert c["found_by"] == ["contained"] and c["iou"] == pytest.approx(14000 / 30000, abs=1e-3)
    assert c["leave_out"] == "docA/p1/l08"
    code, out = _run(capsys, "catalogue", "doubles", "--name", "d1", "--config", str(s["config"]))
    assert code == 2 and "run name already used: doubles/d1" in out, out           # written once


@DOUBLES
def test_the_lines_set_aside_as_doubles_are_counted_out_of_a_training_set(doubled, capsys):
    """training-set: The plan is what the trainer reads"""
    import tomllib

    from ghtr import cards, catalogue, trainset
    from ghtr.config import load

    s = doubled
    words = s["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "dw.txt").write_text("made-up owner words: set the doubles aside\n", encoding="utf-8")
    assert _run(capsys, "catalogue", "doubles", "--name", "d1", "--config", str(s["config"]))[0] == 0
    code, out = _run(capsys, "catalogue", "set-aside-doubles", "d1", "--owner-words", "dw",
                     "--config", str(s["config"]))
    assert code == 0, out
    tags = tomllib.loads((s["records_root"] / "document_tags.toml").read_text(encoding="utf-8"))["lines"]
    out_lines = ["docA/p1/l06", "docA/p1/l07", "docA/p1/l08"]
    assert {k: v for k, v in tags.items() if v["kind"] == "double"} == {
        label: {"kind": "double", "source": "owner_words:dw"} for label in out_lines}
    cfg = load(s["config"])
    [build] = list((s["output_root"] / "catalogue").iterdir())
    cat = catalogue.read_build(build)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc))
    assert ts.plan["exclusions"].get(DOUBLE) == 3
    labels = {r["label"] for r in ts.rows + ts.validation}
    assert not labels & set(out_lines) and {"docA/p1/l01", "docA/p1/l04"} <= labels
