"""The doubles: two current cuts on one page over the same writing, listed and set aside (release 1, 2026-12-03).

`ghtr catalogue doubles --name NAME --inside R` lists, over the latest catalogue build, every pair of lines on the same
page whose current cuts overlap: the intersection over union of their outlines above 0.5 ("overlap"), or more than R of
the smaller outline's area inside the larger ("contained"; R in (0, 1], required, no default: the owner's rule will be
0.5; corrected 2026-12-03, research: before, "at least 0.9", fixed). Each pair says its numbers, how it was found, and
which line is left out, by rule:
- the line without the owner's text, when exactly one of the two has it;
- of two lines without the owner's text, by shape (added 2026-12-03, research): the larger, "a box over several
  lines", when its height (across its baseline) is more than 1.5 times the smaller's and the smaller is at least 0.6 of
  its width (along the baseline); else the smaller, "a piece of a line";
- of two lines with the owner's text, neither: listed for the owner ("both have the owner's text: for a look").
The record's "left_out" gives every left-out line once with all its reasons. A listing written before R was stated
still sets aside.
Written once under <output root>/doubles/NAME/doubles.json, naming the catalogue build.
`ghtr catalogue set-aside-doubles NAME --owner-words WORDS` records each left-out line as a line tag of kind "double"
(document_tags.toml [lines], the existing line-tag record, source owner_words:WORDS); a training set then counts those
lines out under the reason "a double: another cut on its page covers the same writing", by the line tags the set build
already reads (no change to the set build).
"""
import json
from datetime import datetime, timezone

import pytest

DOUBLES = pytest.mark.xfail(strict=True,
                            reason="tests-first: release 2 (the card's label method only; a soup reads named lines) "
                                   "(2026-12-03)")

from conftest import stamp_for, sync_exports
from test_read_lines_agree import _run

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
DOUBLE = "a double: another cut on its page covers the same writing"
PLANTED = {"l06": [20, 25, 620, 72],          # over l01 (the owner's text): IoU 0.87, 0.96 inside
           "l07": [30, 145, 600, 185],        # inside l03 (no text): IoU 0.76
           "l08": [20, 200, 300, 250],        # inside l04 (the owner's text): IoU 0.47, all of it inside
           "l09": [20, 300, 620, 332]}        # added 2026-12-03: exactly half inside l05's fix (no text): the boundary
# Added 2026-12-03 (research, D3): docB/p1, beside its one typed line l01, lines without the owner's text
SHAPES = {"l02": [20, 80, 620, 250],          # a box over three lines: over l03 (a good line), inside l06
          "l03": [20, 140, 620, 190],         # a good one-line cut
          "l04": [20, 270, 620, 320],         # a full line
          "l05": [100, 275, 250, 315],        # a word: a piece of l04
          "l06": [15, 75, 625, 300]}          # a larger box: over l02 (not 1.5 times its height), l03, l04 and l05


@pytest.fixture
def doubled(sample_setup):
    """docA/p1 with three more layout lines over existing ones, the ledger synced, a catalogue build made."""
    data, records = sample_setup["data_root"], sample_setup["records_root"]
    layout = data / "layout" / "docA" / "p1.json"
    page = json.loads(layout.read_text(encoding="utf-8"))
    page["lines"].update(PLANTED)
    layout.write_text(json.dumps(page), encoding="utf-8")
    shapes = data / "layout" / "docB" / "p1.json"                   # added 2026-12-03 (D3)
    page = json.loads(shapes.read_text(encoding="utf-8"))
    page["lines"].update(SHAPES)
    shapes.write_text(json.dumps(page), encoding="utf-8")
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
    # corrected 2026-12-03 (--inside is required); before: no --inside, 0.9 fixed
    code, out = _run(capsys, "catalogue", "doubles", "--name", "d1", "--inside", "0.9", "--config", str(s["config"]))
    assert code == 0, out
    listing, pairs = _pairs(s["output_root"] / "doubles" / "d1")
    pairs = {k: v for k, v in pairs.items() if k[0].startswith("docA/")}       # docB's shapes: their own test
    [build] = [p.name for p in (s["output_root"] / "catalogue").iterdir()]
    assert listing["catalogue_build"] == build
    # corrected 2026-12-03 (R stated, strictly greater); before: "at least 0.9 of ..."
    assert listing["rule"] == {"overlap": "intersection over union above 0.5",
                               "contained": "more than 0.9 of the smaller outline's area inside the larger"}
    assert listing["inside"] == 0.9
    assert set(pairs) == {("docA/p1/l01", "docA/p1/l06"), ("docA/p1/l03", "docA/p1/l07"),
                          ("docA/p1/l04", "docA/p1/l08")}                        # nothing else on the page
    a = pairs[("docA/p1/l01", "docA/p1/l06")]
    assert a["found_by"] == ["overlap", "contained"] and a["iou"] == pytest.approx(27000 / 31200, abs=1e-3)
    assert (a["leave_out"], a["because"]) == ("docA/p1/l06", "the other line has the owner's text")
    b = pairs[("docA/p1/l03", "docA/p1/l07")]
    assert b["found_by"] == ["overlap", "contained"] and b["inside"] == pytest.approx(1.0)
    # corrected 2026-12-03 (D3: by shape); before: "of two lines without the owner's text, the smaller"
    assert (b["leave_out"], b["because"]) == ("docA/p1/l07", "a piece of a line")
    c = pairs[("docA/p1/l04", "docA/p1/l08")]
    assert c["found_by"] == ["contained"] and c["iou"] == pytest.approx(14000 / 30000, abs=1e-3)
    assert c["leave_out"] == "docA/p1/l08"
    code, out = _run(capsys, "catalogue", "doubles", "--name", "d1", "--inside", "0.9", "--config",
                     str(s["config"]))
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
    # corrected 2026-12-03 (--inside is required); before: no --inside
    assert _run(capsys, "catalogue", "doubles", "--name", "d1", "--inside", "0.9", "--config", str(s["config"]))[0] == 0
    code, out = _run(capsys, "catalogue", "set-aside-doubles", "d1", "--owner-words", "dw",
                     "--config", str(s["config"]))
    assert code == 0, out
    tags = tomllib.loads((s["records_root"] / "document_tags.toml").read_text(encoding="utf-8"))["lines"]
    # corrected 2026-12-03 (docB's planted shapes are listed too: l02, l05, l06); before: docA's three only
    out_lines = ["docA/p1/l06", "docA/p1/l07", "docA/p1/l08", "docB/p1/l02", "docB/p1/l05", "docB/p1/l06"]
    assert {k: v for k, v in tags.items() if v["kind"] == "double"} == {
        label: {"kind": "double", "source": "owner_words:dw"} for label in out_lines}
    cfg = load(s["config"])
    [build] = list((s["output_root"] / "catalogue").iterdir())
    cat = catalogue.read_build(build)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc))
    assert ts.plan["exclusions"].get(DOUBLE) == 6
    labels = {r["label"] for r in ts.rows + ts.validation}
    assert not labels & set(out_lines) and {"docA/p1/l01", "docA/p1/l04"} <= labels


@DOUBLES
@pytest.mark.parametrize("inside, listed", [("0.5", False), ("0.49", True)])
def test_contained_means_more_than_the_stated_share(doubled, capsys, inside, listed):
    """catalogue: Every piece of owner work is accounted for

    Added 2026-12-03 (research): docA/p1/l09 lies exactly half inside l05's cut: not contained at --inside 0.5
    (strictly more is needed), contained at 0.49; its IoU (0.23) never makes it an overlap."""
    s = doubled
    code, out = _run(capsys, "catalogue", "doubles", "--name", "dr", "--inside", inside, "--config", str(s["config"]))
    assert code == 0, out
    listing, pairs = _pairs(s["output_root"] / "doubles" / "dr")
    assert listing["inside"] == float(inside)
    assert listing["rule"]["contained"] == f"more than {inside} of the smaller outline's area inside the larger"
    assert (("docA/p1/l05", "docA/p1/l09") in pairs) is listed
    if listed:
        pair = pairs[("docA/p1/l05", "docA/p1/l09")]
        assert pair["found_by"] == ["contained"] and pair["inside"] == pytest.approx(0.5)
        assert pair["leave_out"] == "docA/p1/l09"


@DOUBLES
@pytest.mark.parametrize("argv, message", [
    ([], "the following arguments are required: --inside"),
    (["--inside", "0"], "--inside 0: give a share above 0 and at most 1"),
    (["--inside", "1.5"], "--inside 1.5: give a share above 0 and at most 1"),
])
def test_the_inside_share_is_required_and_bounded(doubled, capsys, argv, message):
    """catalogue: Every piece of owner work is accounted for"""
    s = doubled
    code, out = _run(capsys, "catalogue", "doubles", "--name", "dx", *argv, "--config", str(s["config"]))
    assert code == 2 and message in out, out
    assert not (s["output_root"] / "doubles" / "dx").exists()


@DOUBLES
def test_of_two_lines_without_text_the_shape_decides_and_each_line_is_left_out_once(doubled, capsys):
    """catalogue: Every piece of owner work is accounted for

    Added 2026-12-03 (research, D3), at the owner's 0.5: the three-line box docB/p1/l02 over the good line l03 is
    left out as "a box over several lines"; the word l05 inside the line l04 as "a piece of a line"; l02 is also the
    smaller in its pair with the larger box l06 (not 1.5 times its height), so it is left out once with both reasons;
    l06 over l03 and l04 is "a box over several lines"; the good lines l03 and l04 stay."""
    s = doubled
    code, out = _run(capsys, "catalogue", "doubles", "--name", "ds", "--inside", "0.5", "--config", str(s["config"]))
    assert code == 0, out
    listing, pairs = _pairs(s["output_root"] / "doubles" / "ds")
    box, piece = "a box over several lines", "a piece of a line"
    assert (pairs[("docB/p1/l02", "docB/p1/l03")]["leave_out"], pairs[("docB/p1/l02", "docB/p1/l03")]["because"]) \
        == ("docB/p1/l02", box)
    assert (pairs[("docB/p1/l04", "docB/p1/l05")]["leave_out"], pairs[("docB/p1/l04", "docB/p1/l05")]["because"]) \
        == ("docB/p1/l05", piece)
    assert (pairs[("docB/p1/l02", "docB/p1/l06")]["leave_out"], pairs[("docB/p1/l02", "docB/p1/l06")]["because"]) \
        == ("docB/p1/l02", piece)
    docb = {k: v for k, v in listing["left_out"].items() if k.startswith("docB/")}
    assert docb == {"docB/p1/l02": [box, piece], "docB/p1/l05": [piece], "docB/p1/l06": [box]}


def test_a_listing_written_before_the_share_was_stated_still_sets_aside(doubled, capsys):
    """catalogue: Every piece of owner work is accounted for"""
    import tomllib

    s = doubled
    words = s["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "dw.txt").write_text("made-up owner words: set the doubles aside\n", encoding="utf-8")
    [build] = [p.name for p in (s["output_root"] / "catalogue").iterdir()]
    folder = s["output_root"] / "doubles" / "old"
    folder.mkdir(parents=True)
    (folder / "doubles.json").write_text(json.dumps({                 # the 0.2.40 form: no "inside", a list
        "name": "old", "catalogue_build": build,
        "rule": {"overlap": "intersection over union above 0.5",
                 "contained": "at least 0.9 of the smaller outline's area inside the larger"},
        "pairs": [{"lines": ["docA/p1/l01", "docA/p1/l06"], "leave_out": "docA/p1/l06",
                   "because": "the other line has the owner's text"}],
        "left_out": ["docA/p1/l06"], "for_a_look": []}), encoding="utf-8")
    code, out = _run(capsys, "catalogue", "set-aside-doubles", "old", "--owner-words", "dw",
                     "--config", str(s["config"]))
    assert code == 0, out
    tags = tomllib.loads((s["records_root"] / "document_tags.toml").read_text(encoding="utf-8"))["lines"]
    assert tags == {"docA/p1/l06": {"kind": "double", "source": "owner_words:dw"}}
