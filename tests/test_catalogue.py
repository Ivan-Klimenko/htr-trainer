"""catalogue: One record per physical line; A text belongs to the cut it was checked on; The owner's own cut fix counts
as a look; Every line has one role and every test line a state with a reason; Routed test lines agree with roles;
Conflicts block work, not just reports; Every piece of owner work is accounted for. ledger: Builds start from a fresh
desk; Saves after a build go to the next build.

`catalogue.build(cfg, ledger_home, stamp_path, now, previous=None)` reads the pages, the layout and the split through the
roots doors, the ledger from its home, and returns a Catalogue: `pages` (page hash -> {"doc", "names"}), `lines` (line
id -> record), `conflicts`, `accounting` and `record` (the build record). A page's identity is the sha256 of its bytes.
A cut's identity is its outline: "k" + 12 hex digits of the sha256 of its four corners (conftest.cut_id); the order of
cuts is their time, not their name, so a cut fix that arrives late from a write log renames nothing. A line's id is
"<page hash>:<the fingerprint of its first outline>", its place on the page; the layout's line name is a label. The
current cut is the latest owner cut fix by (utc, n), else the layout's. A build that cannot be explained stops with
BuildStopped, naming the document or line.
"""
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from conftest import L02_FIX, L05_FIX, cut_id, layout_box

NOW = datetime(2026, 1, 7, 10, 30, tzinfo=timezone.utc)                   # 30 minutes after stamp_3 was taken
EXPORTS = ("export_1.json", "export_2.json", "export_3.json")


def _sync(sample_setup, home, exports=EXPORTS):
    from ghtr import ledger

    for name in exports:
        ledger.sync(home, sample_setup["data_root"] / "desk_export" / name)
    return home


def _stamp_for(home, folder, taken_at):
    """A desk stamp that the ledger fully holds (what the desk would answer right after the last sync)."""
    from ghtr import ledger

    newest = {}
    for r in ledger.read(home):
        newest[r["collection"]] = max(newest.get(r["collection"], ""), r["utc"])
    path = folder / "stamp.json"
    path.write_text(json.dumps({"taken_at": taken_at.isoformat().replace("+00:00", "Z"), "newest": newest}),
                    encoding="utf-8")
    return path


def _add_save(sample_setup, home, collection, key, at, **fields):
    """Sync a one-save export (a planted save) into the ledger."""
    from ghtr import ledger

    path = sample_setup["data_root"].parent / f"planted_{key.replace('/', '_')}_{at[11:19].replace(':', '')}.json"
    path.write_text(json.dumps({"exported_at": at, "collections": {collection: [
        {"key": key, "at": at, "fields": fields}]}}, ensure_ascii=False), encoding="utf-8")
    ledger.sync(home, path)


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


@pytest.fixture
def home(sample_setup, tmp_path):
    return _sync(sample_setup, tmp_path / "ledger")


def _build(sample_setup, home, now=NOW, previous=None, stamp=None):
    """Build with a stamp the ledger fully holds, taken 30 minutes before NOW, unless a stamp is given."""
    from ghtr import catalogue

    stamp = stamp or _stamp_for(home, home.parent, NOW - timedelta(minutes=30))
    return catalogue.build(_cfg(sample_setup), home, stamp, now, previous)


def _line(cat, doc, page, line):
    found = [r for r in cat.lines.values() if r["doc"] == doc and f"{doc}/{page}.png" in r["page_names"]
             and r["line"] == line]
    assert len(found) == 1, found
    return found[0]


# --- One record per physical line -----------------------------------------------------------------------------------

def test_page_under_two_names_is_one(sample_setup, home):
    """catalogue: One record per physical line"""
    cat = _build(sample_setup, home)
    assert len(cat.pages) == 4                                           # docA (two names), docB, docT, docV
    names = sorted(sorted(p["names"]) for p in cat.pages.values())
    assert ["docA/p1.png", "docA/p1_copy.png"] in names
    assert len(cat.lines) == 9                                           # docA 5, docB 1, docT 1, docV 2
    assert len({r["id"] for r in cat.lines.values() if r["doc"] == "docA"}) == 5


def test_save_under_the_second_name_reaches_the_same_line(sample_setup, home):
    """catalogue: One record per physical line"""
    _add_save(sample_setup, home, "notes", "read/docA/p1_copy/l01", "2026-01-07T09:20:00Z", note="same line")
    cat = _build(sample_setup, home)
    notes = [s["fields"]["note"] for s in _line(cat, "docA", "p1", "l01")["saves"] if s["kind"] == "note"]
    assert notes == ["same line"]


def test_known_bad_test_page_copied_into_a_training_document(sample_setup, home):
    """catalogue: One record per physical line
    catalogue: The split is a records file changed only by decisions
    Known-bad: a test page copied under a training document's name"""
    from ghtr import catalogue

    pages = sample_setup["data_root"] / "pages"
    shutil.copy(pages / "docT" / "p1.png", pages / "docA" / "p9.png")
    with pytest.raises(catalogue.BuildStopped, match=r"docT/p1\.png .*docA/p9\.png.*test.*training"):
        _build(sample_setup, home)


# --- A text belongs to the cut it was checked on --------------------------------------------------------------------

def test_text_keyed_by_cut(sample_setup, home):
    """catalogue: A text belongs to the cut it was checked on"""
    l05 = _line(_build(sample_setup, home), "docA", "p1", "l05")
    first, fixed = cut_id(layout_box("l05")), cut_id(L05_FIX)
    assert [c["cut"] for c in l05["cuts"]] == [first, fixed] and l05["current_cut"] == fixed
    assert l05["text"] == "მეორე ჭრაზე"
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the first text on the first cut only
    assert {(t["cut"], t["text"]) for t in l05["texts"]} == {(first, "პირველ ჭრაზე"), (fixed, "პირველ ჭრაზე"),
                                                            (fixed, "მეორე ჭრაზე")}


def test_an_old_text_on_a_line_the_owner_recut_is_current_on_the_fix(sample_setup, tmp_path):
    """catalogue: A text belongs to the cut it was checked on
    The owner's own re-cut (a cut fix a day after the text): the text is current on the fix (decision 5); a cutter's
    re-cut keeps it a starting text (that known-bad is in tests/test_cutter_recut.py)."""
    home = _sync(sample_setup, tmp_path / "ledger", EXPORTS[:2])
    _add_save(sample_setup, home, "cuts", "cutfix/docA/p1/l04", "2026-01-07T09:30:00Z", box=[20, 200, 620, 252])
    l04 = _line(_build(sample_setup, home), "docA", "p1", "l04")
    assert l04["current_cut"] == cut_id([20, 200, 620, 252])
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: no current text
    assert l04["text"] == "ერთი, ორი, სამი, ოთხი"
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the text a starting text on the layout cut
    assert l04["starting_text"] is None


# --- The owner's own cut fix counts as a look (Q4: within 2 minutes) -----------------------------------------------

def test_own_cut_fix_confirms_text(sample_setup, tmp_path):
    """catalogue: The owner's own cut fix counts as a look"""
    home = _sync(sample_setup, tmp_path / "ledger", EXPORTS[:2])           # l02: answer 09:01, cut fix 09:03 (120 s)
    l02 = _line(_build(sample_setup, home), "docA", "p1", "l02")
    assert l02["current_cut"] == cut_id(L02_FIX)
    assert l02["text"] == "დღეს კარგი ამინდია"
    assert {"cut": cut_id(L02_FIX), "text": "დღეს კარგი ამინდია", "checked_by": "own cut fix"} in [
        {k: t[k] for k in ("cut", "text", "checked_by")} for t in l02["texts"]]


def test_an_owner_fix_after_the_window_still_carries_the_text(sample_setup, tmp_path):
    """catalogue: The owner's own cut fix counts as a look"""
    home = _sync(sample_setup, tmp_path / "ledger", EXPORTS[:2])
    _add_save(sample_setup, home, "answers", "read/docB/p1/l01", "2026-01-07T09:00:00Z", text="ახალი", cut=cut_id(layout_box("l01")))
    _add_save(sample_setup, home, "cuts", "cutfix/docB/p1/l01", "2026-01-07T09:02:01Z", box=[20, 22, 620, 72])
    l01 = _line(_build(sample_setup, home), "docB", "p1", "l01")
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: no current text (121 s: outside the window)
    assert l01["current_cut"] == cut_id([20, 22, 620, 72]) and l01["text"] == "ახალი"


def test_recheck_on_the_new_cut_wins(sample_setup, home):
    """catalogue: A text belongs to the cut it was checked on"""
    l02 = _line(_build(sample_setup, home), "docA", "p1", "l02")
    assert l02["text"] == "დღეს ძალიან კარგი ამინდია"


def test_line_id_is_its_place(sample_setup, home):
    """catalogue: One record per physical line"""
    cat = _build(sample_setup, home)
    l02 = _line(cat, "docA", "p1", "l02")
    page = [h for h, p in cat.pages.items() if "docA/p1.png" in p["names"]][0]
    assert l02["id"] == f"{page}:{cut_id(layout_box('l02'))}"
    assert l02["id"] == _line(cat, "docA", "p1", "l02")["id"]             # the cut fix did not change the line's id


# Re-cutting a page: tests/test_cuts_views.py::test_recut_page_keeps_line_ids


def test_late_earlier_cut_fix_renames_nothing(sample_setup, home):
    """catalogue: A text belongs to the cut it was checked on
    cuts-and-views: A cut's identity is its outline
    Known-bad: an earlier cut fix arrives late from a write log"""
    before = _line(_build(sample_setup, home), "docA", "p1", "l02")
    _add_save(sample_setup, home, "cuts_log", "cutfix/docA/p1/l02", "2026-01-05T09:02:00Z", box=[12, 40, 612, 92])
    after = _line(_build(sample_setup, home), "docA", "p1", "l02")
    keys = lambda line: {(t["cut"], t["text"]) for t in line["texts"]}        # noqa: E731
    assert keys(before) <= keys(after)
    assert after["current_cut"] == before["current_cut"] == cut_id(L02_FIX)
    assert [c["cut"] for c in after["cuts"]] == [cut_id(layout_box("l02")), cut_id([12, 40, 612, 92]), cut_id(L02_FIX)]


def test_identical_outlines_are_one_cut(sample_setup, home):
    """catalogue: A text belongs to the cut it was checked on"""
    _add_save(sample_setup, home, "cuts", "cutfix/docA/p1/l01", "2026-01-07T09:20:00Z", box=layout_box("l01"))
    l01 = _line(_build(sample_setup, home), "docA", "p1", "l01")
    assert [c["cut"] for c in l01["cuts"]] == [cut_id(layout_box("l01"))]
    assert l01["text"] == "გამარჯობა, ჩემო მეგობარო"


# --- Roles and states -----------------------------------------------------------------------------------------------

def test_one_role(sample_setup, home):
    """catalogue: Every line has one role and every test line a state with a reason
    Known-bad: a document with a training line and a test line"""
    cat = _build(sample_setup, home)
    assert {(r["doc"], r["role"]) for r in cat.lines.values()} == {("docA", "training"), ("docB", "training"),
                                                                    ("docT", "test"), ("docV", "validation")}


def test_every_test_line_has_reason(sample_setup, home):
    """catalogue: Every line has one role and every test line a state with a reason"""
    t = _line(_build(sample_setup, home), "docT", "p1", "l01")
    assert t["state"] == "in test"
    assert t["reason"].endswith(".") and len(t["reason"]) > 20
    assert all("state" not in r for r in _build(sample_setup, home).lines.values() if r["role"] == "training")


@pytest.mark.parametrize("planted, state", [
    (None, "unanswered"),
    (("answers", {"text": "⁇ ⁇", "cut": cut_id(layout_box("l01"))}), "unreadable"),
    (("flags", {"flag": "no text"}), "excluded"),
    (("flags", {"flag": "old style"}), "old-style kept"),
])
def test_test_line_states(sample_setup, tmp_path, planted, state):
    """catalogue: Every line has one role and every test line a state with a reason"""
    home = _sync(sample_setup, tmp_path / "ledger", EXPORTS[:2])           # export_3 holds docT's answer
    if planted:
        collection, fields = planted
        _add_save(sample_setup, home, collection, "testread/docT/p1/l01", "2026-01-07T09:00:00Z", **fields)
    t = _line(_build(sample_setup, home), "docT", "p1", "l01")
    assert t["state"] == state and t["reason"].endswith(".")


def test_a_test_line_the_owner_fixed_after_its_text_stays_in_test(sample_setup, home):
    """catalogue: Every line has one role and every test line a state with a reason"""
    _add_save(sample_setup, home, "cuts", "cutfix/docT/p1/l01", "2026-01-07T09:20:00Z", box=[20, 24, 620, 74])
    cat = _build(sample_setup, home)
    t = _line(cat, "docT", "p1", "l01")
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: "needs a check", no current text
    assert t["state"] == "in test" and t["text"] == "საცდელი სტრიქონი"
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the text a starting text
    assert t["starting_text"] is None
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: {"needs a check": 1}
    assert cat.record["test_states"] == {}


def test_known_bad_line_without_a_state_stops_the_build(sample_setup, home, monkeypatch):
    """catalogue: Every line has one role and every test line a state with a reason"""
    from ghtr import catalogue

    monkeypatch.setattr(catalogue, "test_state", lambda line: (None, None))
    with pytest.raises(catalogue.BuildStopped, match=r"docT/p1/l01: no state"):
        _build(sample_setup, home)


@pytest.mark.parametrize("key, message", [
    ("testread/docA/p1/l01", r"docA/p1/l01: routed as a test line, but its role is training"),
    ("read/docT/p1/l01", r"docT/p1/l01: routed as a line, but its role is test"),
])
def test_known_bad_routed_role_disagrees(sample_setup, home, key, message):
    """catalogue: Routed test lines agree with roles
    Known-bad: a test card's answer on a training line"""
    from ghtr import catalogue

    _add_save(sample_setup, home, "answers", key, "2026-01-07T09:20:00Z", text="ორი ბარათი", cut=cut_id(layout_box("l01")))
    with pytest.raises(catalogue.BuildStopped, match=message):
        _build(sample_setup, home)


# --- Conflicts and accounting ---------------------------------------------------------------------------------------

def test_conflicts_are_listed(sample_setup, home):
    """catalogue: Conflicts block work, not just reports
    Known-bad: a line with two different owner texts on the same cut"""
    _add_save(sample_setup, home, "cuts", "cutfix/docA/p1/l09", "2026-01-07T09:20:00Z", box=[1, 2, 3, 4])
    _add_save(sample_setup, home, "answers", "read/docB/p1/l01", "2026-01-07T09:21:00Z", text="ა", cut=cut_id([1, 1, 2, 2]))
    _add_save(sample_setup, home, "answers", "read/docA/p1/l03", "2026-01-07T09:22:00Z", text="ბ", cut=cut_id(layout_box("l03")))
    _add_save(sample_setup, home, "answers_log", "read/docA/p1/l03", "2026-01-07T09:22:00Z", text="გ", cut=cut_id(layout_box("l03")))
    cat = _build(sample_setup, home)
    assert {(c["kind"], c["line"]) for c in cat.conflicts} == {
        ("owner work attached to no line", "docA/p1/l09"),
        ("answer on a cut the line does not have", "docB/p1/l01"),
        ("two owner texts on one cut at the same time", "docA/p1/l03"),
    }


def test_owner_work_reconciled(sample_setup, home):
    """catalogue: Every piece of owner work is accounted for
    Known-bad: a cut fix whose picture was never made"""
    _add_save(sample_setup, home, "cuts", "cutfix/docA/p1/l09", "2026-01-07T09:20:00Z", box=[1, 2, 3, 4])
    cat = _build(sample_setup, home)
    for kind, row in cat.accounting.items():
        assert row["saved"] == row["applied"] + row["recorded"] + len(row["not_applied"]), kind
    assert cat.accounting["cut fix"]["not_applied"] == [
        {"line": "docA/p1/l09", "key": "cutfix/docA/p1/l09", "why": "saved, not applied: the layout has no such line"}]
    assert cat.accounting["tap"] == {"saved": 2, "applied": 0, "recorded": 2, "not_applied": []}


# --- Fresh desk, late saves -----------------------------------------------------------------------------------------

def test_stale_desk_refused(sample_setup, home):
    """ledger: Builds start from a fresh desk"""
    from ghtr import catalogue

    with pytest.raises(catalogue.BuildStopped, match="desk stamp is 61 minutes old"):
        _build(sample_setup, home, now=NOW + timedelta(minutes=31))
    rec = _build(sample_setup, home).record
    assert rec["stamp"]["taken_at"] == "2026-01-07T10:00:00Z" and len(rec["ledger_head"]) == 64


def test_known_bad_save_after_the_stamp(sample_setup, tmp_path):
    """ledger: Builds start from a fresh desk
    Known-bad: a save made after the stamp"""
    from ghtr import catalogue

    home = _sync(sample_setup, tmp_path / "ledger", EXPORTS[:2])           # stamp_3 knows export_3's saves
    stamp_3 = sample_setup["data_root"] / "desk_stamp" / "stamp_3.json"
    with pytest.raises(catalogue.BuildStopped, match="the ledger does not hold answers up to 2026-01-07T09:10:00"):
        _build(sample_setup, home, stamp=stamp_3)
    _sync(sample_setup, home, EXPORTS[2:])
    assert _build(sample_setup, home, stamp=stamp_3).record["ledger_count"] == 18


def test_late_saves_listed_in_next_build(sample_setup, tmp_path):
    """ledger: Saves after a build go to the next build"""
    from ghtr import catalogue

    home = _sync(sample_setup, tmp_path / "ledger", EXPORTS[:2])
    now = datetime.now(timezone.utc)
    first = catalogue.build(_cfg(sample_setup), home, _stamp_for(home, tmp_path, now), now)
    before = json.dumps(first.record, sort_keys=True)
    _sync(sample_setup, home, EXPORTS[2:])
    (tmp_path / "next").mkdir()
    second = catalogue.build(_cfg(sample_setup), home, _stamp_for(home, tmp_path / "next", now), now, first.record)
    assert first.record["ledger_count"] == 13 and second.record["ledger_count"] == 18
    assert second.record["added_since_previous"] == 5
    assert json.dumps(first.record, sort_keys=True) == before


# --- Command ---------------------------------------------------------------------------------------------------------

def test_cli_catalogue_build(sample_setup, capsys):
    """catalogue: One record per physical line"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    _stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
               datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["catalogue", "build", "--stamp", "stamp.json", "--config", cfg]) == 0
    printed = capsys.readouterr().out.strip().splitlines()
    out = printed[0]                                  # the summary first, then the owner texts' outcomes
    assert out.startswith("catalogue build ") and out.endswith(": 4 pages, 9 lines, 0 conflicts, 18 saves (18 new)")
    assert printed[1].startswith("owner texts: current ")
    run = out.split()[2].rstrip(":")
    folder = sample_setup["output_root"] / "catalogue" / run
    assert sorted(p.name for p in folder.iterdir()) == ["build.json", "catalogue.jsonl", "conflicts.json",
                                                               "machine_without_a_line.jsonl"]
    assert len((folder / "catalogue.jsonl").read_text(encoding="utf-8").splitlines()) == 9


# --- Review notes of link 4 (htr-e8) ---------------------------------------------------------------------------------


def test_known_bad_stamp_from_the_future(sample_setup, home):
    """ledger: Builds start from a fresh desk"""
    from ghtr import catalogue

    with pytest.raises(catalogue.BuildStopped, match="desk stamp is from the future"):
        _build(sample_setup, home, now=NOW - timedelta(minutes=31))


def test_known_bad_two_layouts_of_one_page_differ(sample_setup, home):
    """catalogue: One record per physical line"""
    from ghtr import catalogue

    layout = sample_setup["data_root"] / "layout" / "docA"
    other = json.loads((layout / "p1.json").read_text(encoding="utf-8"))
    other["lines"]["l01"] = [21, 20, 620, 70]
    (layout / "p1_copy.json").write_text(json.dumps(other), encoding="utf-8")
    with pytest.raises(catalogue.BuildStopped, match=r"docA/p1\.png and docA/p1_copy\.png have different layouts"):
        _build(sample_setup, home)


def test_same_layout_under_two_names_is_fine(sample_setup, home):
    """catalogue: One record per physical line"""
    layout = sample_setup["data_root"] / "layout" / "docA"
    shutil.copy(layout / "p1.json", layout / "p1_copy.json")
    assert len(_build(sample_setup, home).lines) == 9


def test_pages_without_a_layout_are_listed(sample_setup, home):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr.render import render

    record = {"renderer": "ghtr.render/1", "kind": "page", "size": [640, 160], "paper": [250, 245, 230],
              "ink": [70, 70, 70], "boxes": [[20, 20, 620, 70]]}
    (sample_setup["data_root"] / "pages" / "docB" / "p2.png").write_bytes(render(record))
    assert _build(sample_setup, home).record["pages_without_layout"] == ["docB/p2.png"]


def test_flag_vocabulary_is_data(sample_setup, home):
    """catalogue: Every line has one role and every test line a state with a reason"""
    from ghtr import catalogue

    table = catalogue.load_flags()
    assert {value: row.get("state") for value, row in table.items()} == {
        "no text": "excluded", "old style": "old-style kept", "exclude": "excluded", "handwritten": None}
    _add_save(sample_setup, home, "flags", "testread/docT/p1/l01", "2026-01-07T09:20:00Z", flag="exclude")
    t = _line(_build(sample_setup, home), "docT", "p1", "l01")
    assert (t["state"], t["reason"]) == ("excluded", table["exclude"]["reason"])


def test_known_bad_unknown_flag_value_is_a_conflict(sample_setup, home):
    """catalogue: Conflicts block work, not just reports"""
    _add_save(sample_setup, home, "flags", "read/docA/p1/l01", "2026-01-07T09:20:00Z", flag="blurry")
    cat = _build(sample_setup, home)
    assert ("unknown flag value 'blurry'", "docA/p1/l01") in {(c["kind"], c["line"]) for c in cat.conflicts}



def test_owner_exclusion_wins_over_every_flag(sample_setup, home):
    """catalogue: Every line has one role and every test line a state with a reason"""
    from ghtr import catalogue

    assert list(catalogue.load_flags())[0] == "exclude"
    _add_save(sample_setup, home, "flags", "testread/docT/p1/l01", "2026-01-07T09:20:00Z", flag="old style")
    _add_save(sample_setup, home, "flags", "testread/docT/p1/l01", "2026-01-07T09:21:00Z", flag="exclude")
    assert _line(_build(sample_setup, home), "docT", "p1", "l01")["state"] == "excluded"



def test_one_old_letter_in_a_modern_test_line_raises_no_mark(sample_setup, home):
    """catalogue: Every line has one role and every test line a state with a reason"""
    _add_save(sample_setup, home, "answers", "testread/docT/p1/l01", "2026-01-07T09:20:00Z", text="ჴელი და სახლი",
              cut=cut_id(layout_box("l01")))
    t = _line(_build(sample_setup, home), "docT", "p1", "l01")
    assert t["state"] == "in test"                                   # like a German word: no mark, nothing left out
