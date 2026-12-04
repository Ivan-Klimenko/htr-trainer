"""The join judges a doubles pair (release 21, 2026-12-04).

`ghtr catalogue doubles --name NAME --inside R --judge AGREE_RUN` lists the pairs as before (geometry only finds them;
the owner's text still decides first), and chooses the line left out of a pair of two lines without the owner's text
by the agreement run:
- exactly one of the two kept by the run: the other is left out ("the agreement run kept the other");
- both kept: the unjudged shape rule's choice (corrected 2026-12-04, release 22: height against the page's median line
  height does not tell a whole line from a two-line cut);
- neither kept: the unjudged shape rule's choice stays (corrected 2026-12-04, release 23: so a later join cannot bring
  both back; every pair keeps its mark at all times).
Never both in: every pair keeps at most one line. The listing names the run and the rule; without --judge, today's
shape rule.
"""
import json

import pytest

from ghtr import doubles
from test_doubles import doubled  # noqa: F401  (pages with planted doubles, a catalogue build)
from test_read_lines_agree import _run as _cli


def _line(label, typed=False):
    return {"label": label, "text": "owner" if typed else None, "starting_text": None}


def _box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


MEDIAN = 40.0                                   # the page's median line height


def _judge(a, b, oa, ob, kept):
    return doubles.judged_left_out(a, b, oa, ob, doubles.area(oa), doubles.area(ob), kept, MEDIAN)


@pytest.mark.parametrize("kept, out", [({"p/l1"}, "p/l2"), ({"p/l2"}, "p/l1")])
def test_exactly_one_kept_stays_either_way_round(kept, out):
    """catalogue: One record per physical line"""
    a, b = _line("p/l1"), _line("p/l2")
    assert _judge(a, b, _box(0, 0, 600, 40), _box(10, 5, 300, 35), kept) == (out, doubles.JOIN_KEPT_OTHER)


# corrected 2026-12-04 (release 22, research, on the swap sheet): for two kept cuts, height against the page's median line
# height does not tell a whole line from a two-line cut; the judge decides only the one-kept case, and both kept keep
# the unjudged shape rule's choice. before: the larger stayed under 1.5 page median line heights, else the smaller
@pytest.mark.parametrize("ob, out, because", [
    (_box(10, 30, 600, 50), "p/l1", doubles.BOX),           # the shape rule: l1 is a box over the full-width l2
    (_box(100, 10, 250, 40), "p/l2", doubles.PIECE),        # the shape rule: l2 is a piece (a word) of l1
])
def test_both_kept_keep_the_unjudged_rules_choice(ob, out, because):
    """catalogue: One record per physical line"""
    a, b = _line("p/l1"), _line("p/l2")
    oa = _box(0, 0, 600, 50)
    kept = {"p/l1", "p/l2"}
    assert _judge(a, b, oa, ob, kept) == (out, because)
    assert doubles.left_out(a, b, oa, ob, doubles.area(oa), doubles.area(ob)) == (out, because)


# corrected 2026-12-04 (release 23, research): neither kept: the shape rule's choice stays, so a later join cannot
# bring both back. before: nothing more left out (None, "neither kept by the agreement run")
@pytest.mark.xfail(reason="tests-first: release 23 (2026-12-04)")
@pytest.mark.parametrize("ob, out, because", [
    (_box(10, 5, 300, 35), "p/l2", doubles.PIECE),
    (_box(-10, -5, 610, 90), "p/l2", doubles.BOX),
])
def test_neither_kept_keeps_the_shape_rules_choice(ob, out, because):
    """catalogue: One record per physical line"""
    a, b = _line("p/l1"), _line("p/l2")
    oa = _box(0, 0, 600, 40)
    assert _judge(a, b, oa, ob, set()) == (out, because)
    assert doubles.left_out(a, b, oa, ob, doubles.area(oa), doubles.area(ob)) == (out, because)


def test_the_owners_text_still_decides_first():
    """catalogue: One record per physical line"""
    a, b = _line("p/l1", typed=True), _line("p/l2")
    assert _judge(a, b, _box(0, 0, 600, 40), _box(10, 5, 300, 35), {"p/l2"}) == ("p/l2", doubles.ONE_TYPED)


def test_never_both_in_and_a_line_in_two_pairs():
    """catalogue: One record per physical line

    l1 and l2 both kept: the shape rule's choice (l1 leaves); l2 is the only kept line beside l3 (l3 leaves); every
    pair keeps at most one line."""
    l1, l2, l3 = _line("p/l1"), _line("p/l2"), _line("p/l3")
    o1, o2, o3 = _box(0, 0, 600, 50), _box(10, 30, 600, 50), _box(20, 32, 580, 48)
    kept = {"p/l1", "p/l2"}
    first = _judge(l1, l2, o1, o2, kept)
    second = _judge(l2, l3, o2, o3, kept)
    # corrected 2026-12-04 (release 22): both kept -> the shape rule's choice (l1, a box over the full-width l2)
    assert first == ("p/l1", doubles.BOX) and second == ("p/l3", doubles.JOIN_KEPT_OTHER)
    out = {first[0], second[0]}
    for pair in (("p/l1", "p/l2"), ("p/l2", "p/l3")):
        assert sum(1 for x in pair if x not in out) <= 1


# --- replace-doubles: one pile with its history -----------------------------------------------------------------------

def _two_listings(s, capsys):
    """Listing d1 set aside on the owner's words dw; listing d2 = d1 with docB/p1/l02 no longer left out and
    docB/p1/l03 left out instead (written by hand as a judged listing would differ)."""
    import json

    from test_doubles import _run
    words = s["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "dw.txt").write_text("made-up owner words: set the doubles aside\n", encoding="utf-8")
    (words / "dw2.txt").write_text("made-up owner words: let the join judge the doubles\n", encoding="utf-8")
    assert _run(capsys, "catalogue", "doubles", "--name", "d1", "--inside", "0.9", "--config", str(s["config"]))[0] == 0
    assert _run(capsys, "catalogue", "set-aside-doubles", "d1", "--owner-words", "dw",
                "--config", str(s["config"]))[0] == 0
    d1 = json.loads((s["output_root"] / "doubles" / "d1" / "doubles.json").read_text(encoding="utf-8"))
    left = dict(d1["left_out"])
    left.pop("docB/p1/l02")
    left["docB/p1/l03"] = ["a piece of a line"]
    folder = s["output_root"] / "doubles" / "d2"
    folder.mkdir()
    (folder / "doubles.json").write_text(json.dumps({**d1, "name": "d2", "left_out": dict(sorted(left.items()))}),
                                         encoding="utf-8")
    return _run


def test_replace_doubles_withdraws_old_tags_and_adds_new_ones_once(doubled, capsys):
    """catalogue: One record per physical line"""
    import tomllib

    s = doubled
    _run = _two_listings(s, capsys)
    code, out = _run(capsys, "catalogue", "replace-doubles", "d1", "d2", "--owner-words", "dw2",
                     "--config", str(s["config"]))
    assert code == 0, out
    data = tomllib.loads((s["records_root"] / "document_tags.toml").read_text(encoding="utf-8"))
    assert data["lines"]["docB/p1/l02"] == {"kind": "double", "source": "owner_words:dw"}         # kept, as written
    assert data["withdrawn"]["docB/p1/l02"]["source"] == "owner_words:dw2"                       # beside it
    assert data["withdrawn"]["docB/p1/l02"]["replaced_by"] == "d2"
    assert data["lines"]["docB/p1/l03"] == {"kind": "double", "source": "owner_words:dw2"}
    assert "withdrawn 1, tagged 1" in out, out
    from ghtr import owner_records
    from ghtr.config import load
    live = owner_records.live_line_tags(load(s["config"]))
    assert "docB/p1/l02" not in live and live["docB/p1/l03"]["kind"] == "double"                 # the latest state


def test_a_second_replace_changes_nothing(doubled, capsys):
    """catalogue: One record per physical line"""
    s = doubled
    _run = _two_listings(s, capsys)
    argv = ["catalogue", "replace-doubles", "d1", "d2", "--owner-words", "dw2", "--config", str(s["config"])]
    assert _run(capsys, *argv)[0] == 0
    before = (s["records_root"] / "document_tags.toml").read_bytes()
    code, out = _run(capsys, *argv)
    assert code == 0 and "withdrawn 0, tagged 0" in out, out
    assert (s["records_root"] / "document_tags.toml").read_bytes() == before


def test_replace_doubles_needs_the_owners_words(doubled, capsys):
    """catalogue: One record per physical line"""
    s = doubled
    _run = _two_listings(s, capsys)
    code, out = _run(capsys, "catalogue", "replace-doubles", "d1", "d2", "--config", str(s["config"]))
    assert code == 2 and "--owner-words" in out, out


def test_the_listing_names_its_judge_and_an_absent_run_is_refused(doubled, capsys):
    """catalogue: One record per physical line"""
    s = doubled
    code, out = _cli(capsys, "catalogue", "doubles", "--name", "dn", "--inside", "0.5", "--judge", "nosuch",
                     "--config", str(s["config"]))
    assert code == 2 and "labels-agree/nosuch: no such run" in out, out
    run = s["output_root"] / "labels-agree" / "aj"
    run.mkdir(parents=True)
    (run / "agree.jsonl").write_text("", encoding="utf-8")
    (run / "report.json").write_text(json.dumps({"rule": "made-up", "kept": 0}), encoding="utf-8")
    code, out = _cli(capsys, "catalogue", "doubles", "--name", "dj", "--inside", "0.5", "--judge", "aj",
                     "--config", str(s["config"]))
    assert code == 0, out
    record = json.loads((s["output_root"] / "doubles" / "dj" / "doubles.json").read_text(encoding="utf-8"))
    assert record["judge"] == "aj" and "judged by agreement run aj" in json.dumps(record["rule"])
