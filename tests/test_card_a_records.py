"""Card A's records (T2 of card A, the owner's decisions of 2026-12-01; tests first).

(1) Page copies: a page judged a copy of another page carries no role of its own. A records file
records/page_copies.toml, one row per copy:

    [[copies]]
    page = "docV/p1.png"          # the copy (a page name)
    copy_of = "docA/p1.png"       # the page it copies
    source = "decision:D0201"

A kept-out (validation) page listed as a copy of a training page leaves validation: its lines are left out under "a
copy of <page>"; the training page it copies is no longer held by the near-copy hold-out, nor stopped by the screen,
and trains. A page never has two roles. A page registered under two names (one page hash; its lines carry the first
name) is covered by a record naming either name (2026-12-02).

(2) Turn marks: the owner's look at lines the cutter turned. records/turn_marks.toml, one row per line:

    [[marks]]
    line = "docA/p1/l04"          # the line's label
    cut = "k0d77ff4ca94e"         # the cut the owner looked at (2026-12-02: a mark holds only for that cut)
    turn = "upside down"          # "right" (the cutter's turn is right: the line may train) or "upside down"
    source = "decision:D0202"

A not-upright line marked "right" trains; one marked "upside down" is refused by name with its reason, counted; an
unmarked not-upright line keeps today's rule (left out, "the cutter's writing direction is not upright: for a look").
A mark made on another cut than the line's current one does not apply (2026-12-02): a line still not upright is left
out under "turn mark made on an earlier cut: a re-cut line needs a new look"; a line re-cut upright trains as any
upright line; both are listed as stale.

(3) A stamp line: one line's text is a stamp, not handwriting, treated like the printed lines. The printed lines leave
Georgian sets by the document tags (records/document_tags.toml, kind "printed"); a stamp is one line, so the same file
and the same rules take a line-level row of kind "stamp":

    [lines."docB/p1/l01"]
    kind = "stamp"
    source = "decision:D0203"     # an owner's decision, as for any tag

The line leaves training and validation under "stamp, not handwriting".

(4) The plan records the counts of each, so card A can state them: plan["page_copies"], plan["turn_marks"],
plan["stamp_lines"].
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, cut_id, layout_box, stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")   # export_4: docV's validation texts

T2 = pytest.mark.xfail(strict=True, reason="tests-first: card A's records - page copies, turn marks, the stamp line "
                                           "(card A T2, 2026-12-01)")
T2B = pytest.mark.xfail(strict=True, reason="tests-first: turn marks bound to their cut, page copies under two names "
                                            "(card A T2, 2026-12-02)")

COPY_OF_A = "a copy of docA/p1.png"
UPSIDE_DOWN = "turn marked upside down: the cutter's turn is wrong for this line, out until fixed"
STAMP = "stamp, not handwriting"
NEAR_COPY_HELD = "looks like a kept-out page: for the owner's look"
NOT_UPRIGHT = "the cutter's writing direction is not upright: for a look"
STALE = "turn mark made on an earlier cut: a re-cut line needs a new look"
LONG = "docV/p1-long-name.png"        # docV/p1's second name: it sorts first, so docV's lines are named after it


# --- the setup --------------------------------------------------------------------------------------------------------

def _decision(sample_setup, ident, words, by=None):
    """A made-up decision record in the records root."""
    data = {"id": ident, "date": "2026-01-08", "decision": words, "words": f"made-up words for the sample: {words}"}
    if by:
        data["by"] = by
    (sample_setup["records_root"] / "decisions" / f"{ident}.json").write_text(json.dumps(data), encoding="utf-8")
    return f"decision:{ident}"


def _register(sample_setup, *names):
    text = sample_setup["config"].read_text(encoding="utf-8")
    for name in names:
        text = text.replace("[inputs]\n", f'[inputs]\n"{name}" = ["read", "list"]\n')
    sample_setup["config"].write_text(text, encoding="utf-8")


def _look_alike(sample_setup, monkeypatch, held=True):
    """docA/p1 (training) and docV/p1 (validation) planted as a near copy; with held, the pair is on the hold-out list."""
    from ghtr import real_rows

    data = sample_setup["data_root"]
    planted = {(data / "pages" / "docA" / "p1.png").read_bytes(), (data / "pages" / "docV" / "p1.png").read_bytes()}
    monkeypatch.setattr(real_rows, "dhash", lambda b: "same" if b in planted else b)
    monkeypatch.setattr(real_rows, "distance", lambda a, b: 0 if a == b == "same" else 64)
    if held:
        folder = data / "near_copy_holdout"
        folder.mkdir()
        (folder / "pairs.json").write_text(json.dumps([{"training": "docA/p1.png", "kept": "docV/p1.png",
                                                        "role": "validation", "distance": 0}]), encoding="utf-8")
        _register(sample_setup, "near_copy_holdout")


def _toml_rows(table, rows):
    """[[table]] rows of string values (a JSON string is a TOML basic string)."""
    return "".join(f"[[{table}]]\n" + "".join(f"{k} = {json.dumps(v)}\n" for k, v in row.items()) + "\n"
                   for row in rows)


def _copies(sample_setup, rows):
    (sample_setup["records_root"] / "page_copies.toml").write_text(_toml_rows("copies", rows), encoding="utf-8")


def _turned_by_the_cutter(sample_setup, lines):
    """The cutter's geometry for these lines ("docA/p1/l01", ...): each baseline runs right to left, so the cutter
    turns the line 180 degrees (as docA/p1/l04 in test_straight)."""
    data = sample_setup["data_root"]
    by_page = {}
    for label in lines:
        doc, page, line = label.split("/")
        y = 62 + 60 * (int(line[1:]) - 1)
        by_page.setdefault(f"{doc}/{page}", {})[line] = {"baseline": [[620, y], [20, y]], "body": 21.7}
    for page, geometry in by_page.items():
        path = data / "line_geometry" / f"{page}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"lines": geometry}), encoding="utf-8")
    _register(sample_setup, "line_geometry")


def _marks(sample_setup, rows):
    (sample_setup["records_root"] / "turn_marks.toml").write_text(_toml_rows("marks", rows), encoding="utf-8")


def _stamp_line(sample_setup, label, source):
    (sample_setup["records_root"] / "document_tags.toml").write_text(
        f'[lines."{label}"]\nkind = "stamp"\nsource = "{source}"\n', encoding="utf-8")


def _cutter_cut(label):
    """The cut id of the sample cutter's box of a line (the same box on every sample page)."""
    return cut_id(layout_box(label.split("/")[-1]))


def _two_names(sample_setup):
    """docV/p1 registered under a second, longer name: the same bytes, one page hash."""
    import shutil

    folder = sample_setup["data_root"] / "pages" / "docV"
    shutil.copy(folder / "p1.png", folder / "p1-long-name.png")


def _build(sample_setup, tmp_path, saves=()):
    """saves: (collection, [(key, at, fields)]) added to the ledger after the sample exports."""
    from ghtr import cards, catalogue, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    for i, (collection, rows) in enumerate(saves):
        add_saves(sample_setup["data_root"], home, collection, rows, f"extra_{i}")
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    card = cards.load(cfg, "C0001")
    return cat, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)


def _labels(rows):
    return sorted(r["label"] for r in rows)


# --- (1) page copies --------------------------------------------------------------------------------------------------

@T2
def test_a_validation_page_copying_a_training_page_leaves_validation_and_the_training_page_trains(
        sample_setup, tmp_path, monkeypatch):
    """training-set: Split by document; test lines never train

    Today the pair is held: docA/p1's lines are out as a look-alike and docV/p1 validates. With docV/p1 recorded as a
    copy of docA/p1, docV/p1's two lines leave validation under "a copy of docA/p1.png" and docA/p1 trains."""
    _look_alike(sample_setup, monkeypatch)
    _copies(sample_setup, [{"page": "docV/p1.png", "copy_of": "docA/p1.png",
                            "source": _decision(sample_setup, "D0201", "docV/p1 is a copy of docA/p1")}])
    _, ts = _build(sample_setup, tmp_path)
    assert not any(r["page"] == "docV/p1.png" for r in ts.validation)
    assert ts.plan["exclusions"].get(COPY_OF_A) == 2
    assert NEAR_COPY_HELD not in ts.plan["exclusions"]                 # back from the look-alike hold
    assert {"docA/p1/l01", "docA/p1/l02", "docA/p1/l04", "docA/p1/l05"} <= set(_labels(ts.rows))
    assert not {r["page"] for r in ts.rows} & {r["page"] for r in ts.validation}     # never two roles


@T2
def test_a_recorded_copy_does_not_stop_the_look_alike_screen(sample_setup, tmp_path, monkeypatch):
    """training-set: Split by document; test lines never train

    Without the hold-out list, a look-alike pair stops the set today ("docA/p1.png looks like docV/p1.png"); a pair
    whose kept-out page is a recorded copy of the training page is no longer a training / kept-out pair."""
    _look_alike(sample_setup, monkeypatch, held=False)
    _copies(sample_setup, [{"page": "docV/p1.png", "copy_of": "docA/p1.png",
                            "source": _decision(sample_setup, "D0201", "docV/p1 is a copy of docA/p1")}])
    _, ts = _build(sample_setup, tmp_path)
    assert "docA/p1/l01" in _labels(ts.rows)
    assert ts.plan["exclusions"].get(COPY_OF_A) == 2


@T2
@pytest.mark.parametrize("row, message", [
    ({"page": "docV/p1.png", "copy_of": "docA/p1.png"}, r"docV/p1\.png: no source"),
    ({"page": "docV/p9.png", "copy_of": "docA/p1.png", "source": "decision:D0005"},
     r"docV/p9\.png: not a page of the catalogue"),
])
def test_a_page_copy_record_without_a_source_or_an_unknown_page_is_refused(sample_setup, tmp_path, row, message):
    """training-set: Split by document; test lines never train"""
    from ghtr.split import SplitError
    from ghtr.trainset import TrainSetError

    _copies(sample_setup, [row])
    with pytest.raises((TrainSetError, SplitError), match=message):
        _build(sample_setup, tmp_path)


@T2B
def test_a_copy_recorded_by_one_name_covers_the_pages_other_name(sample_setup, tmp_path):
    """training-set: Split by document; test lines never train

    docV/p1 is registered under two names; its lines carry the first, docV/p1-long-name.png. The copy recorded by the
    short name docV/p1.png still takes them out of validation."""
    _two_names(sample_setup)
    _copies(sample_setup, [{"page": "docV/p1.png", "copy_of": "docA/p1.png",
                            "source": _decision(sample_setup, "D0201", "docV/p1 is a copy of docA/p1")}])
    cat, ts = _build(sample_setup, tmp_path)
    names = {x["label"]: x["page_names"] for x in cat.lines.values() if x["doc"] == "docV"}
    assert names == {"docV/p1-long-name/l01": [LONG, "docV/p1.png"],
                     "docV/p1-long-name/l02": [LONG, "docV/p1.png"]}                  # the plant holds
    assert ts.validation == []
    assert ts.plan["exclusions"].get(COPY_OF_A) == 2
    assert ts.plan["page_copies"]["lines_out"] == ["docV/p1-long-name/l01", "docV/p1-long-name/l02"]


# --- (2) turn marks ---------------------------------------------------------------------------------------------------

@T2
def test_turn_marks_let_a_right_turn_train_and_refuse_an_upside_down_one_by_name(sample_setup, tmp_path):
    """cuts-and-views: A turned cut is flagged

    Three lines the cutter turns 180 degrees: docA/p1/l01 marked "right" trains; docA/p1/l04 marked "upside down" is
    refused with its reason; docB/p1/l01, unmarked, stays out under today's reason (unchanged)."""
    _turned_by_the_cutter(sample_setup, ["docA/p1/l01", "docA/p1/l04", "docB/p1/l01"])
    source = _decision(sample_setup, "D0202", "the owner's look at the lines the cutter turned")
    _marks(sample_setup, [{"line": "docA/p1/l01", "cut": _cutter_cut("l01"), "turn": "right", "source": source},
                          {"line": "docA/p1/l04", "cut": _cutter_cut("l04"), "turn": "upside down", "source": source}])
    cat, ts = _build(sample_setup, tmp_path)
    turned = {x["label"]: x["turned"] for x in cat.lines.values() if x["turned"]}
    assert turned == {"docA/p1/l01": 180, "docA/p1/l04": 180, "docB/p1/l01": 180}      # the plant holds
    assert {x["label"]: x["current_cut"] for x in cat.lines.values() if x["turned"]}["docA/p1/l04"] == _cutter_cut("l04")
    assert "docA/p1/l01" in _labels(ts.rows)                                           # "right": trains
    assert "docA/p1/l04" not in _labels(ts.rows)
    assert ts.plan["exclusions"].get(UPSIDE_DOWN) == 1                                 # refused, with its reason
    assert "docB/p1/l01" not in _labels(ts.rows)                                       # unmarked: as today
    assert ts.plan["exclusions"][NOT_UPRIGHT] == 1


@T2
@pytest.mark.parametrize("row, message", [
    ({"line": "docA/p1/l04", "cut": "k0d77ff4ca94e", "turn": "upside down"}, r"docA/p1/l04: no source"),
    ({"line": "docA/p1/l04", "cut": "k0d77ff4ca94e", "turn": "sideways", "source": "decision:D0005"},
     r"docA/p1/l04: unknown turn 'sideways' \(right, upside down\)"),
    ({"line": "docA/p1/l04", "turn": "upside down", "source": "decision:D0005"},       # corrected 2026-12-02
     r"docA/p1/l04: a turn mark names no cut"),
])
def test_a_turn_mark_without_a_source_or_with_an_unknown_turn_is_refused(sample_setup, tmp_path, row, message):
    """cuts-and-views: A turned cut is flagged"""
    from ghtr.split import SplitError
    from ghtr.trainset import TrainSetError

    _turned_by_the_cutter(sample_setup, ["docA/p1/l04"])
    _marks(sample_setup, [row])
    with pytest.raises((TrainSetError, SplitError), match=message):
        _build(sample_setup, tmp_path)


@T2B
def test_a_turn_mark_holds_only_for_the_cut_it_was_made_on(sample_setup, tmp_path):
    """cuts-and-views: A turned cut is flagged

    Both marks were made on the cutter's cut, and both lines were re-cut by the owner afterwards. docB/p1/l01, marked
    "right", is re-cut still upside down: the mark does not carry to the new cut, the line stays out under the stale
    reason (not trained on a look at another cut). docA/p1/l04, marked "upside down", is re-cut upright: it trains,
    as any upright line. Both marks are listed as stale; none is counted as applied."""
    _turned_by_the_cutter(sample_setup, ["docA/p1/l04"])
    source = _decision(sample_setup, "D0202", "the owner's look at the lines the cutter turned")
    _marks(sample_setup, [{"line": "docB/p1/l01", "cut": _cutter_cut("l01"), "turn": "right", "source": source},
                          {"line": "docA/p1/l04", "cut": _cutter_cut("l04"), "turn": "upside down", "source": source}])
    upside_down = [[620, 72], [20, 72], [20, 22], [620, 22]]           # the writing's top-left given at the bottom-right
    cat, ts = _build(sample_setup, tmp_path, saves=[("cuts", [
        ("cutfix/docB/p1/l01", "2026-01-08T09:30:00Z", {"corners": upside_down}),
        ("cutfix/docA/p1/l04", "2026-01-08T09:31:00Z", {"box": [22, 202, 620, 252]})])])
    by_label = {x["label"]: x for x in cat.lines.values()}
    assert by_label["docB/p1/l01"]["turned"] == 180 and by_label["docA/p1/l04"]["turned"] == 0   # the plant holds
    assert by_label["docB/p1/l01"]["current_cut"] != _cutter_cut("l01")
    assert ts.plan["exclusions"].get(STALE) == 1
    assert NOT_UPRIGHT not in ts.plan["exclusions"]
    assert "docB/p1/l01" not in _labels(ts.rows) and "docA/p1/l04" in _labels(ts.rows)
    assert ts.plan["turn_marks"] == {"right": 0, "upside down": 0, "refused": [],
                                     "stale": ["docA/p1/l04", "docB/p1/l01"]}


# --- (3) the stamp line -----------------------------------------------------------------------------------------------

@T2
@pytest.mark.parametrize("label, part", [("docB/p1/l01", "rows"), ("docV/p1/l02", "validation")])
def test_a_line_tagged_stamp_leaves_the_set_like_a_printed_line(sample_setup, tmp_path, label, part):
    """document-tags: Document tags are kept, never deleted

    A line-level tag of kind "stamp" in the document tags: the line leaves training (or validation) under "stamp, not
    handwriting"; the line stays in the catalogue (kept, never deleted)."""
    _stamp_line(sample_setup, label, _decision(sample_setup, "D0203", f"{label} is a stamp, not handwriting"))
    cat, ts = _build(sample_setup, tmp_path)
    assert label in {x["label"] for x in cat.lines.values()}
    assert label not in _labels(getattr(ts, part))
    assert ts.plan["exclusions"].get(STAMP) == 1


@T2
def test_a_stamp_tag_needs_the_owners_decision(sample_setup, tmp_path):
    """document-tags: Who sets a document tag"""
    from ghtr.split import SplitError
    from ghtr.trainset import TrainSetError

    source = _decision(sample_setup, "D0204", "a stamp found by a check", by="a machine check, not the owner")
    _stamp_line(sample_setup, "docB/p1/l01", source)
    with pytest.raises((TrainSetError, SplitError), match=r"docB/p1/l01: tag source decision:D0204 was written by "
                                                          r"a machine check, not the owner"):
        _build(sample_setup, tmp_path)


# --- (4) the counts in the plan ---------------------------------------------------------------------------------------

@T2
def test_the_plan_counts_the_copies_the_turn_marks_and_the_stamp_lines(sample_setup, tmp_path, monkeypatch):
    """training-set: The plan is what the trainer reads

    All three records at once, so card A can state: the copies' rows moved out of validation (named) and the pages
    back from the look-alike hold; the turn marks applied by kind and the lines refused; the stamp lines out."""
    _look_alike(sample_setup, monkeypatch)
    _copies(sample_setup, [{"page": "docV/p1.png", "copy_of": "docA/p1.png",
                            "source": _decision(sample_setup, "D0201", "docV/p1 is a copy of docA/p1")}])
    _turned_by_the_cutter(sample_setup, ["docA/p1/l01", "docA/p1/l04"])
    source = _decision(sample_setup, "D0202", "the owner's look at the lines the cutter turned")
    _marks(sample_setup, [{"line": "docA/p1/l01", "cut": _cutter_cut("l01"), "turn": "right", "source": source},
                          {"line": "docA/p1/l04", "cut": _cutter_cut("l04"), "turn": "upside down", "source": source}])
    _stamp_line(sample_setup, "docB/p1/l01", _decision(sample_setup, "D0203", "docB/p1/l01 is a stamp"))
    _, ts = _build(sample_setup, tmp_path)
    assert ts.plan["page_copies"] == {"pages": 1, "rows_out": 2, "lines_out": ["docV/p1/l01", "docV/p1/l02"],
                                      "pages_back_from_hold": ["docA/p1.png"]}
    assert ts.plan["turn_marks"] == {"right": 1, "upside down": 1, "refused": ["docA/p1/l04"],
                                     "stale": []}                                    # corrected 2026-12-02
    assert ts.plan["stamp_lines"] == {"rows_out": 1, "lines": ["docB/p1/l01"]}
    assert _labels(ts.rows) == ["docA/p1/l01", "docA/p1/l02", "docA/p1/l05"] and ts.validation == []
