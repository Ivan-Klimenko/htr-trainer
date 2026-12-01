"""The old desk's cut marks (2026-12-02, pending the owner's yes; tests first).

The cut marks "clipped", "multi", "part" and the empty value "" are known flag values (kind "cut mark" in the package's
flags.toml, with no test-line state of their own, so the owner's exclusion and the other flags still decide first). A
cut mark saved before the line's latest owner cut fix is history: it holds nothing back (a training line trains, a
test line is scored by its text), and the build record (and a training set's plan) lists the line with the mark under
"cut mark before the owner's later fix: history". A cut mark with no owner cut fix saved after it holds the line out
for a cut fix, by name: a training or validation line is left out under "cut mark '<value>' with no owner fix since:
waits for a cut fix"; a test line takes the state "needs a cut fix" with that reason. A value truly not in the
vocabulary is still a conflict. With several marks on one line, each is judged against the line's latest owner cut
fix: an older mark before it is history even while a newer mark after it holds the line. The empty mark is named
"(empty mark)" in history entries and reasons, never as an empty string.
"""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
MARKS = ("clipped", "multi", "part", "")
HISTORY = "cut mark before the owner's later fix: history"
EMPTY = "(empty mark)"                  # the empty mark's name wherever a person reads it

CUT_MARKS = pytest.mark.xfail(strict=True, reason="tests-first: cut marks before an owner fix are history (card A, "
                                                  "2026-12-02)")


def waits(mark):
    return f"cut mark {EMPTY if mark == '' else repr(mark)} with no owner fix since: waits for a cut fix"


def _catalogue(sample_setup, tmp_path, flags=(), fixes=()):
    """flags: (key, at, value); fixes: (key, at, box), added after the sample exports. -> (cfg, catalogue)."""
    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    if flags:
        add_saves(sample_setup["data_root"], home, "flags", [(k, at, {"flag": v}) for k, at, v in flags], "marks")
    if fixes:
        add_saves(sample_setup["data_root"], home, "cuts", [(k, at, {"box": b}) for k, at, b in fixes], "fixes")
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


def _set(cfg, cat):
    from ghtr import cards, trainset

    card = cards.load(cfg, "C0001")
    return trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)


def _line(cat, label):
    [line] = [x for x in cat.lines.values() if x["label"] == label]
    return line


@CUT_MARKS
def test_cut_marks_are_known_flags_and_only_a_value_outside_the_vocabulary_is_a_conflict(sample_setup, tmp_path):
    """catalogue: Conflicts block work, not just reports"""
    from ghtr import catalogue

    table = catalogue.load_flags()
    assert all(table[mark].get("kind") == "cut mark" and not table[mark].get("state") for mark in MARKS)
    _, cat = _catalogue(sample_setup, tmp_path, flags=[("read/docA/p1/l01", "2026-01-07T09:00:00Z", "clipped"),
                                                       ("read/docB/p1/l01", "2026-01-07T09:00:00Z", ""),
                                                       ("read/docA/p1/l04", "2026-01-07T09:00:00Z", "wobbly")])
    flagged = {(c["kind"], c["line"]) for c in cat.conflicts if str(c["kind"]).startswith("unknown flag value")}
    assert flagged == {("unknown flag value 'wobbly'", "docA/p1/l04")}


@CUT_MARKS
def test_a_cut_mark_before_the_owners_later_fix_is_history_and_the_line_trains(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    docA/p1/l01 marked "multi" and docB/p1/l01 marked "" before the owner fixed their cuts: both train, and both the
    build record and the plan list them as history, with their marks."""
    cfg, cat = _catalogue(sample_setup, tmp_path,
                          flags=[("read/docA/p1/l01", "2026-01-07T09:00:00Z", "multi"),
                                 ("read/docB/p1/l01", "2026-01-05T09:00:00Z", "")],
                          fixes=[("cutfix/docA/p1/l01", "2026-01-07T09:30:00Z", [22, 22, 620, 72]),
                                 ("cutfix/docB/p1/l01", "2026-01-07T09:30:00Z", [22, 22, 620, 72])])
    history = [{"line": "docA/p1/l01", "mark": "multi", "why": HISTORY},
               {"line": "docB/p1/l01", "mark": EMPTY, "why": HISTORY}]
    assert cat.record["cut_marks_history"] == history
    ts = _set(cfg, cat)
    assert {"docA/p1/l01", "docB/p1/l01"} <= {r["label"] for r in ts.rows}
    assert ts.plan["cut_marks_history"] == history


@CUT_MARKS
def test_a_cut_mark_with_no_owner_fix_since_holds_a_training_line_out_by_name(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    docA/p1/l04 marked "clipped" with no cut fix ever; docA/p1/l02 marked "part" after its owner fix (2026-01-05):
    neither trains, each counted under its mark's reason."""
    cfg, cat = _catalogue(sample_setup, tmp_path,
                          flags=[("read/docA/p1/l04", "2026-01-07T09:00:00Z", "clipped"),
                                 ("read/docA/p1/l02", "2026-01-07T09:00:00Z", "part")])
    ts = _set(cfg, cat)
    assert not {"docA/p1/l02", "docA/p1/l04"} & {r["label"] for r in ts.rows}
    assert ts.plan["exclusions"].get(waits("clipped")) == 1 and ts.plan["exclusions"].get(waits("part")) == 1
    assert "cut_marks_history" not in cat.record or cat.record["cut_marks_history"] == []


@CUT_MARKS
def test_a_test_line_with_a_cut_mark_and_no_owner_fix_since_needs_a_cut_fix(sample_setup, tmp_path):
    """catalogue: Every line has one role and every test line a state with a reason"""
    from ghtr import testset

    cfg, cat = _catalogue(sample_setup, tmp_path, flags=[("testread/docT/p1/l01", "2026-01-07T09:00:00Z", "clipped")])
    line = _line(cat, "docT/p1/l01")
    assert (line["state"], line["reason"]) == ("needs a cut fix", waits("clipped"))
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    left = {x["label"]: x for x in version.record["left_out"]}
    assert left["docT/p1/l01"]["state"] == "needs a cut fix"


@CUT_MARKS
def test_a_test_line_with_a_cut_mark_before_the_owners_later_fix_is_scored_by_its_text(sample_setup, tmp_path):
    """catalogue: Every line has one role and every test line a state with a reason"""
    _, cat = _catalogue(sample_setup, tmp_path, flags=[("testread/docT/p1/l01", "2026-01-07T09:00:00Z", "clipped")],
                        fixes=[("cutfix/docT/p1/l01", "2026-01-07T09:30:00Z", [22, 22, 620, 72])])
    line = _line(cat, "docT/p1/l01")
    assert line["state"] == "in test" and line["text"] is not None
    assert cat.record["cut_marks_history"] == [{"line": "docT/p1/l01", "mark": "clipped", "why": HISTORY}]


@CUT_MARKS
def test_each_cut_mark_is_judged_against_the_lines_latest_owner_fix(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    docA/p1/l01: "multi" saved before the owner's fix, "clipped" after it. The line is held by the newer mark, named;
    the older mark is history all the same."""
    cfg, cat = _catalogue(sample_setup, tmp_path,
                          flags=[("read/docA/p1/l01", "2026-01-07T09:00:00Z", "multi"),
                                 ("read/docA/p1/l01", "2026-01-07T10:00:00Z", "clipped")],
                          fixes=[("cutfix/docA/p1/l01", "2026-01-07T09:30:00Z", [22, 22, 620, 72])])
    ts = _set(cfg, cat)
    assert "docA/p1/l01" not in {r["label"] for r in ts.rows}
    assert ts.plan["exclusions"].get(waits("clipped")) == 1 and waits("multi") not in ts.plan["exclusions"]
    history = [{"line": "docA/p1/l01", "mark": "multi", "why": HISTORY}]
    assert cat.record["cut_marks_history"] == history and ts.plan["cut_marks_history"] == history


@CUT_MARKS
def test_the_empty_mark_is_named_in_a_reason(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    docB/p1/l01 carries the empty mark with no owner fix since: it is left out under "cut mark (empty mark) with no
    owner fix since: waits for a cut fix"."""
    cfg, cat = _catalogue(sample_setup, tmp_path, flags=[("read/docB/p1/l01", "2026-01-07T09:00:00Z", "")])
    ts = _set(cfg, cat)
    assert "docB/p1/l01" not in {r["label"] for r in ts.rows}
    assert ts.plan["exclusions"].get("cut mark (empty mark) with no owner fix since: waits for a cut fix") == 1
