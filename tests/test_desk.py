"""desk: The desk is built by rule from the catalogue; One card per line, one mechanic per kind of card; Every test line
says where it stands; Hints shown openly, by the best model, on the current picture; Every owner write is logged before
it is current; Nothing is removed from the desk by description; Lines are named to the owner by their place; The page
is rewritten last, with render tests; Every card has a free note; Nothing is asked of the teacher; The agents never
type a reading of handwriting into a label.

`desk.build(cfg, catalogue, tests_home, hints, previous=None, removals=())` makes the desk's data from the catalogue,
the current test version and the hints (never by hand): one answer card and one cut card per line the owner may work
on, one card per document for its tags, one message box. The card kinds are data (desk_cards.toml): each kind's
buttons and what each writes (collection, key shape, fields), checked both ways against the routing table. A hint is
the best model's reading of the line's current cut; a hint of another cut shows "being refreshed" and its line is
listed for a refresh. `desk.verify` compares a desk export (the page's saves and the desk it showed) with the ledger
and the catalogue. `desk.render(folder)` runs the page's own JavaScript in a headless browser over every card; it
fails, never skips, without the browser. The full page (release 36, tests/test_full_desk_page.py) replaced the level-1
template in place and goes through the same build, checks, render tests and save path; the old desk is replaced only by
the full page, shown to the owner first.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import L02_FIX, L05_FIX, add_saves, cut_id, layout_box, stamp_for, sync_exports
NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


@pytest.fixture
def made(sample_setup, tmp_path):
    """The sample's catalogue and current test version, with hints by a planted best model reading."""
    from ghtr import catalogue, testset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    hints = {line_id: {"cut": line["current_cut"], "text": "მანქანის წაკითხვა", "model_sha256": "m" * 64}
             for line_id, line in cat.lines.items()}
    return {"cfg": cfg, "catalogue": cat, "tests_home": tests_home, "hints": hints, "ledger": home, "tmp": tmp_path,
            "sample": sample_setup}


def _build(made, **kwargs):
    from ghtr import desk

    return desk.build(made["cfg"], made["catalogue"], made["tests_home"], made["hints"], **kwargs)


def _card_of(built, label, kind):
    found = [c for c in built.cards.values() if c.get("line") == label and c["kind"] == kind]
    assert len(found) == 1, (label, kind, found)
    return found[0]


# --- Built by rule; one card per line; templates ----------------------------------------------------------------------

def test_desk_build_from_catalogue(made):
    """desk: The desk is built by rule from the catalogue"""
    built = _build(made)
    labels = {line["label"] for line in made["catalogue"].lines.values()}
    for label in labels:
        answer = [c for c in built.cards.values() if c.get("line") == label and c["role"] == "answer"]
        cut = [c for c in built.cards.values() if c.get("line") == label and c["role"] == "cut"]
        assert len(answer) == 1 and len(cut) == 1, label
    assert _card_of(built, "docT/p1/l01", "testread")["kind"] == "testread"
    assert {c["document"] for c in built.cards.values() if c["kind"] == "document"} == {"docA", "docB", "docT", "docV"}
    assert [c["kind"] for c in built.cards.values()].count("msg") == 1
    assert built.record["version"] == 1 and built.record["catalogue"]["ledger_head"] == \
        made["catalogue"].record["ledger_head"]


def test_one_card_per_line(made, monkeypatch):
    """desk: One card per line, one mechanic per kind of card
    Known-bad: one line on two reading cards"""
    from ghtr import desk

    real = desk.answer_kinds

    def twice(line):
        return real(line) + ["read"] if line["label"] == "docA/p1/l01" else real(line)

    monkeypatch.setattr(desk, "answer_kinds", twice)
    with pytest.raises(desk.DeskError, match=r"docA/p1/l01 is answerable on two cards: read/docA/p1/l01"):
        _build(made)


def test_templates(made):
    """desk: One card per line, one mechanic per kind of card"""
    from ghtr import desk

    kinds = desk.load_kinds()
    for name, kind in kinds.items():
        labels = [b["label"] for b in kind["buttons"]]
        assert len(labels) == len(set(labels)), name                  # one meaning per button
        assert any(b["writes"]["collection"] == "notes" for b in kind["buttons"]), name
        assert not any(b.get("default") for b in kind["buttons"]), name   # none looks pre-chosen
    desk.check_routes(kinds)


def test_known_bad_button_without_route_and_route_without_button(made, monkeypatch):
    """desk: Card kinds and their writes are data, checked against routing"""
    from ghtr import desk, routing

    kinds = desk.load_kinds()
    planted = {**kinds, "newcard": {**kinds["read"], "card": "newcard"}}
    with pytest.raises(desk.DeskError, match=r"button .* of newcard writes newcard/…, which has no route"):
        desk.check_routes(planted)
    rules = {**routing.load_rules(), "orphan": {"target": "line", "parts": ["doc", "page", "line"]}}
    monkeypatch.setattr(routing, "load_rules", lambda: rules)
    with pytest.raises(desk.DeskError, match="route orphan: no button writes it"):
        desk.check_routes(kinds)


def test_every_card_has_a_note(made, monkeypatch):
    """desk: Every card has a free note"""
    from ghtr import desk

    kinds = desk.load_kinds()
    bad = {**kinds, "read": {**kinds["read"], "buttons": [b for b in kinds["read"]["buttons"]
                                                           if b["writes"]["collection"] != "notes"]}}
    with pytest.raises(desk.DeskError, match="card kind read has no free note"):
        desk.check_kinds(bad)


# --- States, the "!" and counts ---------------------------------------------------------------------------------------

def test_every_test_line_says_where_it_stands(made):
    """desk: Every test line says where it stands"""
    built = _build(made)
    card = _card_of(built, "docT/p1/l01", "testread")
    assert (card["state"], card["reason"], card["mark"]) == ("in test", made["catalogue"].lines[card["line_id"]]["reason"],
                                                             None)
    assert built.counts == {"needs your action": 0, "not yet read": built.counts["not yet read"], "held documents": 0,
                            "held lines": 0}


def test_mark_only_where_the_owner_must_act(made):
    """desk: Every test line says where it stands"""
    from ghtr import catalogue

    add_saves(made["sample"]["data_root"], made["ledger"], "cuts", [("cutfix/docT/p1/l01", "2026-01-07T09:30:00Z",
                                                                    {"box": [20, 24, 620, 74]})], "recut")
    made["catalogue"] = catalogue.build(made["cfg"], made["ledger"], stamp_for(made["ledger"], made["tmp"],
                                                                               NOW - timedelta(minutes=10)), NOW)
    built = _build(made)
    card = _card_of(built, "docT/p1/l01", "testread")
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: "needs a check", mark "!"
    assert card["state"] == "in test" and card["mark"] is None
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: "confirm or retype the text on the new cut; that puts it back in the test"
    assert card["action"] is None
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the earlier text as a prefill to confirm
    assert card["prefill"] is None and card["answer"]["text"] == "საცდელი სტრიქონი"
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: 1
    assert built.counts["needs your action"] == 0


def test_old_style_line_needs_nothing(made):
    """desk: Every test line says where it stands"""
    add_saves(made["sample"]["data_root"], made["ledger"], "flags", [("testread/docT/p1/l01", "2026-01-07T09:30:00Z",
                                                                     {"flag": "old style"})], "old")
    from ghtr import catalogue

    made["catalogue"] = catalogue.build(made["cfg"], made["ledger"], stamp_for(made["ledger"], made["tmp"],
                                                                               NOW - timedelta(minutes=10)), NOW)
    card = _card_of(_build(made), "docT/p1/l01", "testread")
    assert (card["state_text"], card["mark"]) == ("kept apart, not scored; nothing needed", None)


# --- Hints --------------------------------------------------------------------------------------------------------------

def test_hints_shown_openly_on_the_current_picture(made):
    """desk: Hints shown openly, by the best model, on the current picture"""
    line_id = next(i for i, x in made["catalogue"].lines.items() if x["label"] == "docA/p1/l03")
    made["hints"][line_id] = dict(made["hints"][line_id], cut="k000000000000")       # made on another cut
    built = _build(made)
    fresh = _card_of(built, "docA/p1/l01", "read")
    assert fresh["hint"] == {"text": "მანქანის წაკითხვა", "model_sha256": "m" * 64, "shown": True}
    stale = _card_of(built, "docA/p1/l03", "read")
    assert stale["hint"] == {"text": None, "shown": True, "status": "being refreshed"}
    assert built.refresh == ["docA/p1/l03"]


# --- Nothing leaves silently --------------------------------------------------------------------------------------------

def test_sections_in_and_out(made):
    """desk: Nothing is removed from the desk by description"""
    first = _build(made)
    second = _build(made, previous=first.record)
    assert second.record["version"] == 2
    assert all(row["out"] == 0 for row in second.record["sections"].values())


def test_known_bad_shrink_without_a_recorded_reason(made):
    """desk: A desk never shrinks silently"""
    from ghtr import desk

    first = _build(made)
    layout = made["sample"]["data_root"] / "layout" / "docV" / "p1.json"
    layout.unlink()                                                       # docV's lines leave the catalogue
    from ghtr import catalogue

    made["catalogue"] = catalogue.build(made["cfg"], made["ledger"], stamp_for(made["ledger"], made["tmp"],
                                                                               NOW - timedelta(minutes=10)), NOW)
    with pytest.raises(desk.DeskError, match=r"Validation lines shrinks by 4 cards without a recorded reason"):
        _build(made, previous=first.record)


def test_removal_only_on_the_owners_word_for_that_card(made):
    """desk: Nothing is removed from the desk by description
    Known-bad: removing a card that holds test lines"""
    from ghtr import desk

    first = _build(made)
    card = _card_of(first, "docT/p1/l01", "testread")
    removal = {"card": card["id"], "title": card["title"], "place": card["place"], "words": "remove that card"}
    with pytest.raises(desk.DeskError, match=r"refuses to remove .*: it holds a test line \(docT/p1/l01\)"):
        _build(made, previous=first.record, removals=[removal])
    with pytest.raises(desk.DeskError, match="a removal names its card by title and place"):
        _build(made, previous=first.record, removals=[{"card": card["id"], "words": "the test cards"}])


# --- Names, teacher, labels ---------------------------------------------------------------------------------------------

def test_lines_named_by_place(made):
    """desk: Lines are named to the owner by their place"""
    built = _build(made)
    assert _card_of(built, "docT/p1/l01", "testread")["place"] == "Modern test → docT → chip 1 (desk v1)"


def test_nothing_is_asked_of_the_teacher(made, monkeypatch):
    """desk: Nothing is asked of the teacher"""
    from ghtr import desk

    line = next(x for x in made["catalogue"].lines.values() if x["label"] == "docA/p1/l01")
    line["role"] = "teacher test"
    built = _build(made)
    assert not any(c.get("line") == "docA/p1/l01" for c in built.cards.values())
    monkeypatch.setattr(desk, "is_teacher_line", lambda line: False)      # a build that forgot the rule
    with pytest.raises(desk.DeskError, match="card .* asks the teacher"):
        _build(made)                                                     # the roles check catches it


def test_prefills_have_sources(made):
    """desk: The agents never type a reading of handwriting into a label"""
    from ghtr import desk

    built = _build(made)
    assert all(c["prefill"] is None or c["prefill"]["source"] in ("owner", "machine") for c in built.cards.values())
    card = _card_of(built, "docA/p1/l01", "read")
    card["prefill"] = {"text": "აგენტის წაკითხვა"}
    with pytest.raises(desk.DeskError, match=r"docA/p1/l01: a prefill without its source"):
        desk.check_prefills(built)


# --- Verify against an export -------------------------------------------------------------------------------------------

def test_desk_verify(made):
    """desk: The desk is built by rule from the catalogue"""
    from ghtr import desk

    built = _build(made)
    export = made["sample"]["data_root"] / "desk_export" / "export_4.json"
    report = desk.verify(made["cfg"], export, built.record, made["ledger"], made["catalogue"])
    assert report == {"unrouted saves": [], "not in the ledger": [], "state differs": []}
    planted = made["tmp"] / "planted.json"
    planted.write_text(json.dumps({"exported_at": "2026-01-08T10:00:00Z", "collections": {"answers": [
        {"key": "newcard/docA/p1/l01", "at": "2026-01-08T09:50:00Z", "fields": {"text": "ა", "cut": "k1"}},
        {"key": "read/docA/p1/l02", "at": "2026-01-08T09:51:00Z",
         "fields": {"text": "ახალი", "cut": cut_id(layout_box("l02"))}}]}}, ensure_ascii=False), encoding="utf-8")
    report = desk.verify(made["cfg"], planted, built.record, made["ledger"], made["catalogue"])
    assert report["unrouted saves"] == ["newcard/docA/p1/l01"]
    assert report["not in the ledger"] == ["read/docA/p1/l02 at 2026-01-08T09:51:00Z"]


def test_verify_names_state_differences_by_place(made):
    """desk: Lines are named to the owner by their place"""
    from ghtr import catalogue, desk

    built = _build(made)
    add_saves(made["sample"]["data_root"], made["ledger"], "flags", [("testread/docT/p1/l01", "2026-01-07T09:30:00Z",
                                                                     {"flag": "exclude"})], "excl")
    made["catalogue"] = catalogue.build(made["cfg"], made["ledger"], stamp_for(made["ledger"], made["tmp"],
                                                                               NOW - timedelta(minutes=10)), NOW)
    export = made["sample"]["data_root"] / "desk_export" / "export_4.json"
    report = desk.verify(made["cfg"], export, built.record, made["ledger"], made["catalogue"])
    assert report["state differs"] == ["Modern test → docT → chip 1 (desk v1): the page shows in test, "
                                       "the catalogue says excluded"]


# --- The page: render tests and the save path ----------------------------------------------------------------------------

def test_render_every_card(made):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    built = _build(made)
    folder = made["tmp"] / "page"
    desk.write(folder, built)
    result = desk.render(folder)
    assert sorted(result["rendered"]) == sorted(built.cards)
    assert result["problems"] == []


def test_a_hint_is_shown_exactly_as_read(made):
    """desk: Hints shown openly, by the best model, on the current picture"""
    from ghtr import desk

    line_id = next(i for i, x in made["catalogue"].lines.items() if x["label"] == "docA/p1/l01")
    made["hints"][line_id] = dict(made["hints"][line_id], text="ab\tcd  ef")     # a tab and two spaces, as read
    folder = made["tmp"] / "page"
    desk.write(folder, _build(made))
    result = desk.render(folder)
    assert result["problems"] == []
    assert "ab\tcd  ef" in next(text for cid, text in result["shown"].items() if cid.endswith("docA/p1/l01")
                                 and cid.startswith("read/"))


def test_known_bad_card_the_page_cannot_render(made):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    built = _build(made)
    some = next(iter(built.cards.values()))
    some["kind"] = "unknown-kind"
    folder = made["tmp"] / "page"
    desk.write(folder, built)
    result = desk.render(folder)
    assert result["problems"] == [f"{some['id']}: not rendered"]
    with pytest.raises(desk.DeskError, match="render tests failed; nothing is published"):
        desk.publish_files(folder, made["tmp"] / "publish")
    assert not (made["tmp"] / "publish").exists()


def test_every_save_is_logged_before_it_is_current(made):
    """desk: Every owner write is logged before it is current"""
    from ghtr import desk

    built = _build(made)
    folder = made["tmp"] / "page"
    desk.write(folder, built)
    events = desk.save_trace(folder)                  # every button of one card of every kind, clicked on a local copy
    # a save's kind is its button's card, else its card's kind (release 37: the document card saves as script and doctag)
    kinds = {b.get("card") or c["kind"] for c in built.cards.values() for b in built.kinds[c["kind"]]["buttons"]}
    clicked = {e["kind"] for e in events}
    assert clicked == kinds
    for i, event in enumerate(events):
        if event["write"] == "current":
            assert events[i - 1] == {**event, "write": "log"}, event


def test_render_fails_without_the_browser(made, monkeypatch):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    monkeypatch.setattr(desk, "BROWSER_CHANNEL", "no-such-browser")
    built = _build(made)
    folder = made["tmp"] / "page"
    desk.write(folder, built)
    with pytest.raises(desk.DeskError, match="the headless browser is missing"):
        desk.render(folder)


# --- The owner's own words on the old desk (htr-e8) -----------------------------------------------------------------------

def _rebuild_catalogue(made):
    from ghtr import catalogue

    made["catalogue"] = catalogue.build(made["cfg"], made["ledger"], stamp_for(made["ledger"], made["tmp"],
                                                                               NOW - timedelta(minutes=10)), NOW)


def _answer(made, key, text, line, name, at="2026-01-08T09:40:00Z", box=None):
    """An answer on the line's current cut (the layout's box, or the fix given)."""
    add_saves(made["sample"]["data_root"], made["ledger"], "answers",
              [(key, at, {"text": text, "cut": cut_id(box or layout_box(line))})], name)


def test_sections_for_the_sets_kept_apart(made, monkeypatch):
    """desk: Every test line says where it stands"""
    from ghtr import script

    add_saves(made["sample"]["data_root"], made["ledger"], "flags", [("testread/docT/p1/l01", "2026-01-08T09:30:00Z",
                                                                     {"flag": "old style"})], "old")
    _answer(made, "read/docA/p1/l01", "Привет, мой друг", "l01", "ru")
    _answer(made, "read/docA/p1/l02", "Hello my friend", "l02", "en", box=L02_FIX)
    _answer(made, "read/docA/p1/l04", "ⴂⴀⴋⴀⴐⴟⴍⴁⴀ", "l04", "nusk")
    _answer(made, "read/docB/p1/l01", "Ωμέγα", "l01", "gr")
    _answer(made, "read/docA/p1/l05", "Բարեւ", "l05", "hy", at="2026-01-08T09:41:00Z", box=L05_FIX)
    monkeypatch.setitem(script.SCOPE, "groups", script.SCOPE["groups"] + ["Armenian"])
    monkeypatch.setitem(script.SCOPE["ranges"], "Armenian", [(0x0531, 0x0587)])
    _rebuild_catalogue(made)
    built = _build(made)
    where = {}
    for card in built.cards.values():
        if card.get("line"):
            where.setdefault(card["line"], set()).add((card["section"], card["group"]))
    kept = "Other scripts (kept, not scored)"
    assert where["docT/p1/l01"] == {("Old-style (kept, not scored)", "docT")}
    assert where["docA/p1/l01"] == {(kept, "Cyrillic")} and where["docA/p1/l02"] == {(kept, "Latin")}
    assert where["docA/p1/l04"] == {(kept, "old Georgian")} and where["docB/p1/l01"] == {(kept, "other")}
    assert where["docA/p1/l05"] == {(kept, "Armenian")}                  # a new group: no code, one table change


def test_never_saved_is_not_yet_read_and_saved_shows_its_tick(made):
    """desk: Every test line says where it stands"""
    from ghtr import catalogue, testset

    home = sync_exports(made["sample"]["data_root"], made["tmp"] / "ledger2", EXPORTS[:2] + EXPORTS[3:])
    made["ledger"] = home
    made["catalogue"] = catalogue.build(made["cfg"], home, stamp_for(home, made["tmp"], NOW - timedelta(minutes=10)),
                                        NOW)
    testset.register(made["tests_home"], testset.build(made["cfg"], made["catalogue"], NOW, made["tests_home"]))
    built = _build(made)
    unread = _card_of(built, "docT/p1/l01", "testread")
    assert (unread["desk_state"], unread["mark"], unread["saved"]) == ("not yet read", None, None)
    assert built.counts["needs your action"] == 0 and built.counts["not yet read"] >= 1
    saved = _card_of(built, "docA/p1/l01", "read")
    assert saved["saved"] == "✓" and saved["answer"]["text"] == "გამარჯობა, ჩემო მეგობარო"


def test_held_out_lines_visible_where_they_are_held_out(made):
    """desk: Every test line says where it stands"""
    from ghtr import catalogue, testset

    home = sync_exports(made["sample"]["data_root"], made["tmp"] / "ledger2", EXPORTS[:2] + EXPORTS[3:])
    made["ledger"] = home
    made["catalogue"] = catalogue.build(made["cfg"], home, stamp_for(home, made["tmp"], NOW - timedelta(minutes=10)),
                                        NOW)
    v = testset.build(made["cfg"], made["catalogue"], NOW, made["tests_home"])
    testset.register(made["tests_home"], v)
    built = _build(made)
    card = _card_of(built, "docT/p1/l01", "testread")
    [left] = v.record["left_out"]
    assert card["held_out"] == f"{left['state']}: {left['reason']}"
    assert built.held_out == {"lines": {left["state"]: 1}, "of": "of the 1 test-document lines", "version": v.name}


def test_known_bad_held_out_counts_that_differ(made, monkeypatch):
    """desk: Every test line says where it stands"""
    from ghtr import desk

    monkeypatch.setattr(desk, "held_out_of", lambda card, left: None)     # a build that forgot to mark one
    from ghtr import catalogue, testset

    home = sync_exports(made["sample"]["data_root"], made["tmp"] / "ledger2", EXPORTS[:2] + EXPORTS[3:])
    made["ledger"] = home
    made["catalogue"] = catalogue.build(made["cfg"], home, stamp_for(home, made["tmp"], NOW - timedelta(minutes=10)),
                                        NOW)
    testset.register(made["tests_home"], testset.build(made["cfg"], made["catalogue"], NOW, made["tests_home"]))
    with pytest.raises(desk.DeskError, match=r"held-out lines differ from test_v2's record"):
        _build(made)


def test_saved_answer_survives_a_rebuild(made):
    """desk: Every owner write is logged before it is current"""
    first = _build(made)
    _answer(made, "read/docA/p1/l04", "ერთი, ორი", "l04", "l04")
    _rebuild_catalogue(made)
    second = _build(made, previous=first.record)
    card = _card_of(second, "docA/p1/l04", "read")
    assert card["answer"]["text"] == "ერთი, ორი" and card["saved"] == "✓" and card["prefill"] is None
    assert all(row["out"] == 0 for row in second.record["sections"].values())
    assert "answers" not in json.dumps(second.record.get("writes", {}))  # the build writes no answer



def test_render_shows_what_the_owner_relies_on(made):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    built = _build(made)
    folder = made["tmp"] / "page"
    desk.write(folder, built)
    result = desk.render(folder)
    assert result["problems"] == []
    saved = _card_of(built, "docA/p1/l01", "read")
    assert "✓ გამარჯობა, ჩემო მეგობარო" in result["shown"][saved["id"]]
    script = (folder / "desk.js").read_text(encoding="utf-8")
    (folder / "desk.js").write_text(script.replace('"✓ "', '""'), encoding="utf-8")       # a page that drops the tick
    assert f"{saved['id']}: does not show ✓ and the saved text" in desk.render(folder)["problems"]
