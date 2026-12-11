"""release: Sample data reaches every named limit (release 33, the test audit of 2026-12-11).

The audit planted one-line faults and five slipped through the whole suite because the sample data is too even: no line
scored on an owner's cut (M01), no value exactly on the handwriting bars (M04), seeds never differing on one side of an
interval (M09), one frozen old-test line of two (M10), no saved key with an empty part (M12). These tests use small
uneven data, each made up here, and put every named limit to the test exactly at the limit and one step past it.
"""
import re
from datetime import timedelta

import pytest

from test_score import _paired

GEO = "".join(chr(0x10D0 + i) for i in range(13))     # made-up letters (Mkhedruli by code point)


# --- M01: lines scored on the owner's cuts beside lines from fixed pictures ------------------------------------------

def _test_part(rows, sets=None):
    from ghtr import card_page

    html = card_page.where_data_goes({}, "plan.json", rows, {"sets": sets or {}}, "version.json")
    part = html[html.index("<h3>Test</h3>"):html.index("<h3>Outside")]
    counts = {}
    for label in ("Scored lines on the owner&#x27;s cuts", "Scored lines from fixed pictures"):
        cell = part[part.index(f"<td>{label}</td>"):]
        cell = cell[:cell.index("</tr>")]
        number = re.search(r'<td class="n"[^>]*>([\d,]+)</td>', cell)
        counts[label.split(" ")[-1]] = int(number.group(1).replace(",", ""))
    return counts


def test_the_card_page_counts_owner_cut_and_fixed_picture_lines_apart():
    """release: Sample data reaches every named limit"""
    rows = ([{"set": "headline", "picture_rule": "the owner's cut"} for _ in range(2)]
            + [{"set": "headline", "picture_rule": None} for _ in range(3)]
            + [{"set": "old-style", "picture_rule": None}])
    assert _test_part(rows) == {"cuts": 2, "pictures": 3}


# --- M10: 2 of 5 old-test headline lines frozen ---------------------------------------------------------------------

def test_the_old_test_headline_counts_its_lines_without_the_frozen_ones():
    """release: Sample data reaches every named limit"""
    from ghtr import oldtest

    entries = [{"label": f"docU/p1/o{i}", "set": "headline", "state": "in test",
                "cut_source": "frozen" if i < 2 else "owner fix"} for i in range(5)]
    got = oldtest.acceptance([], entries)
    assert got["headline"] == {"lines": 5, "without_frozen": 3}


# --- M12: a saved key with an empty part ----------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["read/docA//l01", "read//p1/l01", "read/docA/p1/", "doctag/", "msg/",
                                 "oldcard/qa1/", "named/"])
def test_a_key_with_an_empty_part_is_unrouted(key):
    """release: Sample data reaches every named limit"""
    from ghtr import routing

    got = routing.route(key, routing.load_rules())
    assert got["target"] == "unrouted" and "expected" in got["reason"], got


# --- M09: seeds that differ, on either side of an interval ----------------------------------------------------------

@pytest.mark.parametrize("side", ["first", "second"])
def test_the_interval_draws_the_seeds_of_either_side(side):
    """release: Sample data reaches every named limit"""
    from ghtr import scoring

    docs = {f"doc{k}": [0] * 10 for k in range(12)}
    clean, _ = _paired(docs)
    _, five = _paired({d: [5] * 10 for d in docs})                     # 5 extra errors a line of 20 characters
    _, two = _paired({d: [2] * 10 for d in docs})
    seeds, one = [clean, five], [two]                                  # the seeds differ by 25 points; one run between
    first, second = (seeds, one) if side == "first" else (one, seeds)
    got = scoring.interval(first, second, draws=2000, seed=0)
    assert got["units"] == "documents and seeds"
    assert got["low"] < 0 < got["high"] and got["high"] - got["low"] > 20, got   # fixed seeds: one value, no width


# --- The handwriting bars: kept 90 %, admitted 10 % ------------------------------------------------------------------

def _hand(sample_setup, kept, admitted):
    """20 lines on the kept side (handwriting), 50 on the other; `kept` and `admitted` of them called handwriting."""
    from ghtr import handwriting
    from test_document_tags import _cfg

    (sample_setup["records_root"] / "handwriting.toml").write_text('mixed = "keep"\nsource = "decision:D0001"\n',
                                                                   encoding="utf-8")
    labels = {**{f"h{i}": "handwritten" for i in range(20)}, **{f"n{i}": "not handwritten" for i in range(50)}}
    verdicts = {**{f"h{i}": i < kept for i in range(20)}, **{f"n{i}": i < admitted for i in range(50)}}
    return handwriting.evaluate(_cfg(sample_setup), {"name": "edge", "threshold": 0.5}, verdicts,
                                {"random": labels, "chosen": {}})


@pytest.mark.parametrize("kept, admitted, meets", [(18, 5, True), (17, 5, False), (18, 6, False)])
def test_the_handwriting_bars_at_their_limit_and_one_step_past(sample_setup, kept, admitted, meets):
    """release: Sample data reaches every named limit"""
    from ghtr import handwriting

    got = _hand(sample_setup, kept, admitted)
    assert (handwriting.KEPT_BAR, handwriting.ADMITTED_BAR) == (0.90, 0.10)
    assert got["meets_bars"] is meets, got["random"]
    not_met = [w for w in got["words"] if "bar is not met" in w]
    assert bool(not_met) is (not meets), got["words"]


# --- The backup's 7 days ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("days, moved", [(7, False), (8, True)])
def test_the_backup_moves_a_folder_only_past_seven_days(sample_setup, tmp_path, days, moved):
    """release: Sample data reaches every named limit"""
    from ghtr import backup
    from test_housekeeping import NOW, _backup_setup, _cfg

    _backup_setup(sample_setup)
    cfg, remote = _cfg(sample_setup), backup.FolderRemote(tmp_path / "drive")
    assert backup.STALE_DAYS == 7
    first = backup.run(cfg, remote, NOW - timedelta(days=days))
    old = first["date"]
    second = backup.run(cfg, remote, NOW)
    assert (old in second["moved"]) is moved, second


# --- The agreement threshold 0.8 and the language share 0.9 ----------------------------------------------------------

def _agree(monkeypatch, pairs, r):
    from ghtr import agree

    rows_a = [{"line_id": f"x{i}", "label": f"d/p1/l{i}", "text": a, "cut": "k1"} for i, (a, _) in enumerate(pairs)]
    by_b = {f"x{i}": {"line_id": f"x{i}", "label": f"d/p1/l{i}", "text": b, "cut": "k1"}
            for i, (_, b) in enumerate(pairs)}
    monkeypatch.setattr(agree, "paired", lambda reads: (("A", "B"), {"catalogue_build": "c"}, rows_a, by_b))
    monkeypatch.setattr(agree, "read_batches", lambda reads: {"A": 64, "B": 64})
    return agree.agree(None, "m/1", r=r)


def test_the_agreement_threshold_at_its_limit_and_one_step_past(monkeypatch):
    """release: Sample data reaches every named limit"""
    from ghtr import agree

    ten = GEO[:10]
    at = (ten, ten[:8] + GEO[10:12])                   # 8 of 10 characters agree: exactly 0.8
    past = (ten, ten[:7] + GEO[10:13])                # 7 of 10: one step under
    assert agree.compare(*at)[0] == 0.8 and agree.compare(*past)[0] == 0.7
    kept, report = _agree(monkeypatch, [at, past], 0.8)
    assert [x["line"] for x in kept] == ["d/p1/l0"]
    assert report["why"] == {"agreement under 0.8": 1}
    assert report["table"]["0.8"]["all"] != report["table"]["0.9"]["all"]      # the 0.8 row holds the line at 0.8
    assert 0.8 in agree.THRESHOLDS


@pytest.mark.parametrize("text, tag", [(GEO[:9] + "x", "georgian"), (GEO[:8] + "xy", "mixed"),
                                       (GEO[:5] + "xyzuv", "mixed"), (GEO[:4] + "xyzuvw", "not georgian")])
def test_the_language_shares_at_their_limit_and_one_step_past(text, tag):
    """release: Sample data reaches every named limit"""
    from ghtr import agree

    assert (agree.GEORGIAN_AT_LEAST, agree.MIXED_AT_LEAST) == (0.9, 0.5)
    assert agree.language(text)[0] == tag


# --- The doubles: overlap above 0.5, inside above the given share ----------------------------------------------------

def _line(label, box):
    x0, y0, x1, y1 = box
    return {"label": label, "id": f"id-{label}", "page": "pg", "current_cut": "k", "text": None,
            "cuts": [{"cut": "k", "outline": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]}]}


def _found(a_box, b_box, inside_share):
    from ghtr import doubles

    pairs = doubles.pairs_of({"a": _line("d/p1/l01", a_box), "b": _line("d/p1/l02", b_box)}, inside_share)
    return pairs[0]["found_by"] if pairs else []


def test_the_doubles_overlap_at_its_limit_and_one_step_past():
    """release: Sample data reaches every named limit"""
    from ghtr import doubles

    assert doubles.OVERLAP == 0.5
    assert _found((0, 0, 30, 10), (10, 0, 40, 10), 1.0) == []             # 200 / 400: exactly 0.5, not above
    assert _found((0, 0, 30, 10), (9, 0, 39, 10), 1.0) == ["overlap"]     # 210 / 390: above


def test_the_doubles_inside_share_at_its_limit_and_one_step_past():
    """release: Sample data reaches every named limit"""
    from ghtr import doubles

    assert _found((0, 0, 100, 10), (75, 0, 125, 10), 0.5) == []            # 250 of the smaller 500: exactly 0.5
    assert _found((0, 0, 100, 10), (74, 0, 124, 10), 0.5) == ["contained"]  # 260 of 500: above
    assert doubles.share("1") == 1.0 and doubles.share("0.5") == 0.5
    for bad in ("0", "1.0001", "-0.1", "x"):
        with pytest.raises(doubles.DoublesError, match="give a share above 0 and at most 1"):
            doubles.share(bad)
