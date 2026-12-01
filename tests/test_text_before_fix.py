"""catalogue: an owner's text saved before the owner's cut fix (card A change 8; the owner: "yes, if I fix a boxes, I
control consistency ..."; found by the real old-test import, 2026-12-01; tests first for 0.2.24).

An answer that names no cut, on a line with no layout cut and no owner fix saved before it, belongs to the owner's
first cut fix saved after it (at any distance in time). The build never crashes on a text it could not place: such a
text is a named conflict, and the line's own rule (an old-test owner fix needs its cut fix) stops the build by name.
"""
import pytest

from test_old_test_build import _catalogue, _setup

tb = pytest.mark.xfail(strict=True, reason="tests-first: a text saved before the owner's fix (0.2.24)")


@tb
def test_a_text_saved_before_the_owners_fix_belongs_to_that_fix(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    from conftest import add_saves

    cfg, home = _setup(sample_setup, tmp_path)                   # o1: fix at 10:00, text at 10:01
    add_saves(sample_setup["data_root"], home, "answers",
              [("testread/docU/p1/o1", "2026-01-08T09:50:00Z", {"text": "made-up early text"})], "u_early")
    cat = _catalogue(cfg, home, tmp_path)
    o1 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o1")
    early = next(s for s in o1["saves"] if s["kind"] == "answer" and s["fields"]["text"] == "made-up early text")
    assert early["fields"]["cut"] == o1["current_cut"]          # the fix saved after it
    assert o1["text"] == "made-up line one"                      # the latest text on the cut stays current
    assert not [c for c in cat.conflicts if c.get("line") == "docU/p1/o1"]


@tb
def test_a_text_that_cannot_be_placed_never_crashes_the_build():
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr import texts

    line = {"label": "docU/p1/o9", "cuts": [], "current_cut": None,
            "saves": [{"kind": "answer", "n": 7, "utc": "2026-01-08T09:00:00Z", "fields": {"text": "made-up"}}]}
    assert texts.text_entries(line, fix_cuts={}) == []           # not placed: a conflict elsewhere, never a KeyError



@tb
def test_a_single_text_saved_before_the_lines_only_fix_is_its_current_text(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for

    The owner's decision 5 in its plain form ("if I fix a boxes, I control consistency with the labels by myself"):
    the line's one text, saved before its one cut fix, with no later text, is the line's current text on the owner's
    cut; not a starting text; no conflict. The build record counts and names such lines."""
    cfg, home = _setup(sample_setup, tmp_path, o1_text_at="2026-01-08T09:50:00Z")      # the fix is at 10:00
    cat = _catalogue(cfg, home, tmp_path)
    o1 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o1")
    assert o1["text"] == "made-up line one" and o1["starting_text"] is None
    fix_cut = o1["current_cut"]
    assert fix_cut and fix_cut != "frozen"
    assert [t["cut"] for t in o1["texts"]] == [fix_cut]
    assert not [c for c in cat.conflicts if c.get("line") == "docU/p1/o1"]
    assert cat.record["texts_on_a_later_fix"] == {"count": 1, "lines": ["docU/p1/o1"]}
