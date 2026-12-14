"""cuts-and-views: One outline per line, two pictures; The owner's cut fix wins everywhere, and fails loudly; Old-cutter
pictures are refused, with one exception; A turned cut is flagged; The cutter is applied, not trained here.
catalogue: One record per physical line (re-cutting a page).

`pictures.make(page_png, outline, band)` gives the line's standard picture T (the page cut to the outline's bounding
box) and its taller picture V2 (the outline's width, the cutter's band of the line for its height), each with the
outline it was made from and its sha256; with no band there is no V2, said so. The layout names its cutter version and
may give each line its band; the cutter versions are a records file (current, retired, and the documents the owner
checked and re-cut by hand, each with its source). A cut's orientation is the order of its corners as given
(top-left, top-right, bottom-right, bottom-left of the writing); a cut turned by more than 45 degrees is flagged and kept
off the reading cards. Line identities live in a records file (the line registry): a page cut again keeps the ids of
the lines whose boxes overlap (intersection over union at least 0.5).
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import L02_FIX, add_saves, layout_box, stamp_for, sync_exports

NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


@pytest.fixture
def home(sample_setup, tmp_path):
    return sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)


def _catalogue(sample_setup, home):
    from ghtr import catalogue

    return catalogue.build(_cfg(sample_setup), home, stamp_for(home, home.parent, NOW - timedelta(minutes=30)), NOW)


def _line(cat, label):
    [line] = [x for x in cat.lines.values() if x["label"] == label]
    return line


def _page(sample_setup, name="docA/p1.png"):
    return (sample_setup["data_root"] / "pages" / name).read_bytes()


# --- Two pictures from one outline --------------------------------------------------------------------------------------

def test_two_pictures_from_one_outline(sample_setup):
    """cuts-and-views: One outline per line, two pictures"""
    import hashlib

    from ghtr import pictures
    from ghtr.cuts import crop

    made = pictures.make(_page(sample_setup), layout_box("l02"), band=[60, 145])
    assert made["T"]["bytes"] == crop(_page(sample_setup), layout_box("l02"))
    assert made["T"]["outline"] == made["V2"]["outline"] == layout_box("l02")
    assert made["V2"]["box"] == [20, 60, 620, 145]                        # the outline's width, the band's height
    for kind in ("T", "V2"):
        assert made[kind]["sha256"] == hashlib.sha256(made[kind]["bytes"]).hexdigest()


def test_no_band_no_taller_picture(sample_setup):
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr import pictures

    made = pictures.make(_page(sample_setup), layout_box("l02"), band=None)
    assert made["V2"] is None and made["note"] == "no taller picture"


def test_catalogue_lines_carry_their_pictures(sample_setup, home):
    """cuts-and-views: One outline per line, two pictures"""
    layout = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["bands"] = {"l01": [10, 80]}
    layout.write_text(json.dumps(data), encoding="utf-8")
    cat = _catalogue(sample_setup, home)
    l01, l02 = _line(cat, "docA/p1/l01"), _line(cat, "docA/p1/l02")
    assert set(l01["pictures"]) == {"T", "V2", "decoder"} and len(l01["pictures"]["V2"]["sha256"]) == 64
    assert l02["pictures"]["V2"] is None and l02["pictures"]["note"] == "no taller picture"


# --- The owner's cut fix wins everywhere ------------------------------------------------------------------------------

def test_cut_fix_used_everywhere(sample_setup, home):
    """cuts-and-views: The owner's cut fix wins everywhere, and fails loudly"""
    from ghtr import desk, testset, trainset
    from ghtr.cuts import crop

    cfg, cat = _cfg(sample_setup), _catalogue(sample_setup, home)
    l02 = _line(cat, "docA/p1/l02")
    fixed = crop(_page(sample_setup), L02_FIX)
    assert l02["pictures"]["T"]["outline"] == L02_FIX
    ts = trainset.build(cfg, cat, "ts", {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}}, NOW)
    assert ts.pictures[next(r["picture"] for r in ts.rows if r["label"] == "docA/p1/l02")] == fixed
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    hints = {i: {"cut": x["current_cut"], "text": "x", "model_sha256": "m" * 64} for i, x in cat.lines.items()}
    built = desk.build(cfg, cat, tests_home, hints)
    card = built.cards["read/docA/p1/l02"]
    import io                                         # release 38: the line picture is a box of a sheet
    from PIL import Image
    box = card["picture"]
    shown = Image.open(io.BytesIO(built.pictures[box["sheet"]])).convert("RGB").crop(
        (box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]))
    want = Image.open(io.BytesIO(fixed)).convert("RGB")
    assert shown.size == want.size and shown.tobytes() == want.tobytes()


def test_missing_fix_picture_fails(sample_setup, home):
    """cuts-and-views: The owner's cut fix wins everywhere, and fails loudly
    Known-bad: a fix on a kind of line the picture step cannot handle"""
    from ghtr import catalogue

    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docA/p1/l01", "2026-01-08T09:30:00Z",
                                                         {"box": [100, 10, 100, 60]})], "empty")   # no width
    with pytest.raises(catalogue.BuildStopped, match=r"docA/p1/l01: the picture of its cut cannot be made"):
        _catalogue(sample_setup, home)


def test_an_off_page_fix_is_named_not_a_stop(sample_setup, home):
    """cuts-and-views: The owner's cut fix wins everywhere, and fails loudly
    Known-bad: a fix with a corner off the page (release 39 fix: named in the build's conflicts, the line keeps its
    cut; the rest of the catalogue builds)"""
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docA/p1/l01", "2026-01-08T09:30:00Z",
                                                         {"box": [700, 10, 800, 60]})], "outside")
    cat = _catalogue(sample_setup, home)
    line = _line(cat, "docA/p1/l01")
    assert [c for c in cat.conflicts if c["line"] == "docA/p1/l01" and "off the page" in c["kind"]]
    assert not str(next(c for c in line["cuts"] if c["cut"] == line["current_cut"])["by"]).startswith("ledger")


# --- Old-cutter pictures ----------------------------------------------------------------------------------------------

def _retire_sample_cutter(sample_setup, hand_checked=()):
    rows = ['current = "sample-cutter/2"', 'retired = ["sample-cutter/1"]', ""]
    for doc in hand_checked:
        rows += [f"[hand_checked.{doc}]", 'source = "decision:D0001"', ""]
    (sample_setup["records_root"] / "cutters.toml").write_text("\n".join(rows), encoding="utf-8")


def test_old_cut_refused(sample_setup, home):
    """cuts-and-views: Old-cutter pictures are refused, with one exception
    Known-bad: a training row on an old-cutter picture"""
    from ghtr import trainset

    _retire_sample_cutter(sample_setup)
    cat = _catalogue(sample_setup, home)
    with pytest.raises(trainset.TrainSetError, match=r"docA/p1/l01: a training row on an old-cutter picture"):
        trainset.build(_cfg(sample_setup), cat, "ts", {"writer_cap": 300, "weights": {"confirmed": 6,
                                                                                    "unconfirmed": 2}}, NOW)


def test_owners_hand_cut_is_not_old_cutter(sample_setup, home):
    """cuts-and-views: Old-cutter pictures are refused, with one exception"""
    _retire_sample_cutter(sample_setup)
    cat = _catalogue(sample_setup, home)
    assert _line(cat, "docA/p1/l02")["old_cutter"] is False               # its current cut is the owner's fix
    assert _line(cat, "docA/p1/l01")["old_cutter"] is True


def test_hand_checked_archive_test_lines_stay(sample_setup, home):
    """cuts-and-views: Old-cutter pictures are refused, with one exception"""
    from ghtr import testset

    tests_home = sample_setup["records_root"] / "tests"
    _retire_sample_cutter(sample_setup)
    with pytest.raises(testset.TestSetError, match=r"docT/p1/l01: a test line on an old-cutter picture"):
        testset.build(_cfg(sample_setup), _catalogue(sample_setup, home), NOW, tests_home)
    _retire_sample_cutter(sample_setup, hand_checked=["docT"])
    v = testset.build(_cfg(sample_setup), _catalogue(sample_setup, home), NOW, tests_home)
    assert [r["label"] for r in v.lines] == ["docT/p1/l01"]


# --- A turned cut -----------------------------------------------------------------------------------------------------

def test_turned_cut_flagged(sample_setup, home):
    """cuts-and-views: A turned cut is flagged
    Known-bad: an upright line stored upside down"""
    from ghtr import desk, testset

    upside_down = [[620, 72], [20, 72], [20, 22], [620, 22]]               # the writing's top-left given at the bottom-right
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docB/p1/l01", "2026-01-08T09:30:00Z",
                                                         {"corners": upside_down})], "turned")
    cat = _catalogue(sample_setup, home)
    line = _line(cat, "docB/p1/l01")
    assert line["turned"] == 180
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(_cfg(sample_setup), cat, NOW, tests_home))
    hints = {i: {"cut": x["current_cut"], "text": "x", "model_sha256": "m" * 64} for i, x in cat.lines.items()}
    built = desk.build(_cfg(sample_setup), cat, tests_home, hints)
    assert "read/docB/p1/l01" not in built.cards                          # not shown for reading
    assert built.cards["cutfix/docB/p1/l01"]["mark"] == "!"
    assert built.cards["cutfix/docB/p1/l01"]["action"] == "the cut is stored turned 180 degrees; fix or confirm it"
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docB/p1/l01", "2026-01-08T09:40:00Z",
                                                         {"box": [22, 22, 620, 72]})], "upright")   # fixed upright
    cat = _catalogue(sample_setup, home)
    hints = {i: {"cut": x["current_cut"], "text": "x", "model_sha256": "m" * 64} for i, x in cat.lines.items()}
    again = desk.build(_cfg(sample_setup), cat, tests_home, hints)
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the recheck card, its earlier text to confirm
    card = again.cards["read/docB/p1/l01"]                                # back, its text current on the upright fix
    assert card["answer"]["text"] == "წერილი ⁇ სახლიდან" and card["prefill"] is None


def test_slightly_slanted_cut_is_not_turned(sample_setup, home):
    """cuts-and-views: A turned cut is flagged"""
    slanted = [[20, 30], [620, 10], [622, 60], [22, 80]]
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docB/p1/l01", "2026-01-08T09:30:00Z",
                                                         {"corners": slanted})], "slant")
    assert _line(_catalogue(sample_setup, home), "docB/p1/l01")["turned"] == 0


# --- The cutter's version ---------------------------------------------------------------------------------------------

def test_cutter_version_recorded(sample_setup, home):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr import catalogue

    cat = _catalogue(sample_setup, home)
    assert _line(cat, "docA/p1/l01")["cutter"] == "sample-cutter/1"
    layout = sample_setup["data_root"] / "layout" / "docB" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    del data["cutter"]
    layout.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(catalogue.BuildStopped, match=r"docB/p1\.json names no cutter version"):
        _catalogue(sample_setup, home)


# --- Re-cutting a page: only by a decision, keeping identities and every owner-labelled line ----------------------------

def _recut_docA(sample_setup):
    layout = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    moved = {name: [b[0] + 3, b[1] + 3, b[2] + 3, b[3] + 3] for name, b in data["lines"].items() if name != "l05"}
    moved["l06"] = [20, 330, 620, 338]                                    # a new line the old cut did not have
    data["lines"], data["cutter"] = moved, "sample-cutter/2"
    layout.write_text(json.dumps(data), encoding="utf-8")


def _apply_cutter(sample_setup, doc, cutter="sample-cutter/2"):
    with (sample_setup["records_root"] / "cutters.toml").open("a", encoding="utf-8") as f:
        f.write(f'\n[apply.{doc}]\ncutter = "{cutter}"\nsource = "decision:D0001"\n')


def test_new_cutter_moves_nothing_without_a_decision(sample_setup, home):
    """cuts-and-views: A new cutter version is applied only by a decision"""
    from ghtr import catalogue

    first = _catalogue(sample_setup, home)
    catalogue.register_lines(_cfg(sample_setup), first)
    _recut_docA(sample_setup)
    second = _catalogue(sample_setup, home)
    assert _line(second, "docA/p1/l01")["current_cut"] == _line(first, "docA/p1/l01")["current_cut"]
    assert _line(second, "docA/p1/l01")["text"] == _line(first, "docA/p1/l01")["text"]
    assert second.record["cutter_changes"]["docA"] == {"cutter": "sample-cutter/2", "would_need_check": 2,
                                                       "applied": False}


def test_recut_page_keeps_line_ids(sample_setup, home):
    """catalogue: One record per physical line"""
    from ghtr import catalogue

    first = _catalogue(sample_setup, home)
    catalogue.register_lines(_cfg(sample_setup), first)
    ids = {x["label"]: x["id"] for x in first.lines.values() if x["doc"] == "docA"}
    _recut_docA(sample_setup)
    _apply_cutter(sample_setup, "docA")
    second = _catalogue(sample_setup, home)
    for label in ("docA/p1/l01", "docA/p1/l02", "docA/p1/l03", "docA/p1/l04"):
        assert _line(second, label)["id"] == ids[label]                   # matched by place: same id, same history
    assert _line(second, "docA/p1/l06")["id"] not in ids.values()         # a new box is a new line
    assert _line(second, "docA/p1/l01")["starting_text"]["text"] == "გამარჯობა, ჩემო მეგობარო"
    assert _line(second, "docA/p1/l02")["text"] is not None               # an owner fix stays the current cut
    changed = [label for label in ("docA/p1/l01", "docA/p1/l04")
               if _line(first, label)["text"] and _line(second, label)["text"] is None]
    assert second.record["cutter_changes"]["docA"] == {"cutter": "sample-cutter/2", "would_need_check": 2,
                                                       "applied": True}
    assert len(changed) == 2


def test_owner_labelled_test_line_without_a_match_stays(sample_setup, home):
    """catalogue: One record per physical line
    cuts-and-views: A new cutter version is applied only by a decision
    Known-bad: an owner-labelled line with no match in the new layout"""
    from ghtr import catalogue, desk, testset

    cfg = _cfg(sample_setup)
    first = _catalogue(sample_setup, home)
    catalogue.register_lines(cfg, first)
    old_id = _line(first, "docT/p1/l01")["id"]
    layout = sample_setup["data_root"] / "layout" / "docT" / "p1.json"
    layout.write_text(json.dumps({"cutter": "sample-cutter/2", "lines": {"l02": [340, 200, 620, 300]}}),
                      encoding="utf-8")
    _apply_cutter(sample_setup, "docT")
    second = _catalogue(sample_setup, home)
    kept = second.lines[old_id]
    assert (kept["label"], kept["text"] is None, kept["starting_text"]["text"]) == ("docT/p1/l01", True,
                                                                                   "საცდელი სტრიქონი")
    assert (kept["state"], kept["reason"]) == ("needs a check", "no line of the new layout matches it.")
    assert second.record["unmatched_owner_lines"] == 1
    tests_home = sample_setup["records_root"] / "tests"
    v = testset.build(cfg, second, NOW, tests_home)
    assert ("docT/p1/l01", "needs a check") in [(x["label"], x["state"]) for x in v.record["left_out"]]
    testset.register(tests_home, v)
    hints = {i: {"cut": x["current_cut"], "text": "x", "model_sha256": "m" * 64} for i, x in second.lines.items()}
    card = desk.build(cfg, second, tests_home, hints).cards["testread/docT/p1/l01"]
    assert card["mark"] == "!" and card["held_out"] == "needs a check: no line of the new layout matches it."


def test_known_bad_owner_labelled_line_vanishes(sample_setup, home, monkeypatch):
    """catalogue: One record per physical line"""
    from ghtr import catalogue

    first = _catalogue(sample_setup, home)
    catalogue.register_lines(_cfg(sample_setup), first)
    _recut_docA(sample_setup)
    _apply_cutter(sample_setup, "docA")
    monkeypatch.setattr(catalogue, "keep_unmatched", lambda lines, unmatched: None)   # a build that drops them
    with pytest.raises(catalogue.BuildStopped, match=r"an owner-labelled line vanished: docA/p1/l05"):
        _catalogue(sample_setup, home)
