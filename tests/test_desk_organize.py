"""The desk, organised by task (change desk-organize, release 37; the owner, 2026-12-13: "can we organize HTR desk? The
previous version had sections with tasks and the buttons for showing exact tasks." and, to the proposal, "yes to all").

The page opens on its tasks (Read a line, Fix a cut, Document, Pick the variant, Messages), each with its open count; a
row of section buttons narrows every task; the choice is kept in the page address. A task opens one card at a time
("N of M", "‹ Tasks"); a save that finishes the card opens the next; a note stays; the end says "All done in this
task"; a "List" switch shows the task at once and "#all" the whole desk. One card per document holds the script
question and the tag, each button saving under its old key. Render walks every task and checks every count. The
page's title is the page record's; the publish set keeps within the page's 512-file cap.
"""
import json
from datetime import datetime, timezone

import pytest

from test_desk_production import _desk, _page_set, made_live  # noqa: F401
from test_full_desk_page import CAPTURE, PHONE, _built, _cards, _synced, live  # noqa: F401

TASK_KINDS = {"read": ("read", "recheck", "testread"), "cut": ("cutfix",), "document": ("document",),
              "choice": ("choice",), "messages": ("msg",)}
COUNT_FROM = "n.dataset.task === task && nav.onSide(n, side) && nav.found(n)"         # release 40: count by the side
COUNT_TO = "n.dataset.task === task && (nav.onSide(n, side) || isDone(n)) && nav.found(n)"
NEXT_FROM, NEXT_TO = "nav.finished(node);", ""
KEY_FROM, KEY_TO = 'key: (button.card || card.card) + "/" + card.about', 'key: card.kind + "/" + card.about'


def _open_page(folder, address=""):
    """The page in a phone-width browser with a recording store, at `address` (the part after #)."""
    from contextlib import contextmanager

    from ghtr import desk

    @contextmanager
    def opened():
        with desk.playwright_session() as p:
            b = desk.browser(p)
            page = b.new_context(viewport=PHONE).new_page()
            page.add_init_script(CAPTURE)
            page.goto((folder / "index.html").resolve().as_uri() + (f"#{address}" if address else ""))
            page.wait_for_function("window.__deskReady === true")
            try:
                yield page
            finally:
                b.close()
    return opened()


def _open_counts(data, section="All"):
    out = {t: 0 for t in TASK_KINDS}
    for card in data["cards"]:
        if card.get("status") == "open" and (section == "All" or card["section"] == section):
            out[card["task"]] += 1
    return out


def _shown_counts(page):
    return page.eval_on_selector_all("#home [data-task]", "els => Object.fromEntries(els.map(e => [e.dataset.task, "
                                                          "e.querySelector('.n') ? Number(e.querySelector('.n')"
                                                          ".innerText) : null]))")


def _visible_cards(page):
    return page.eval_on_selector_all(".card", "els => els.filter(e => e.offsetParent !== null)"
                                              ".map(e => e.dataset.card)")


def _order(data, task, section="All"):
    return [c["id"] for c in data["cards"] if c.get("status") == "open" and c["task"] == task
            and (section == "All" or c["section"] == section)]


def _finish(page, card):
    """Save the visible card with the button that finishes it."""
    sel = f'[data-card="{card["id"]}"]'
    if card["kind"] == "choice":
        page.click(f"{sel} button[data-choice]")
    elif card["kind"] == "document":
        page.click(f'{sel} button[data-label="Georgian"]')
    elif card["kind"] == "cutfix":
        page.click(f'{sel} button[data-label="Save cut"]')
    else:
        if not page.input_value(f'{sel} input[name="text"]'):
            page.fill(f'{sel} input[name="text"]', "a")
        page.click(f'{sel} .act button[data-label]:not([data-label="Save note"])')


# --- Home: tasks with their counts -----------------------------------------------------------------------------------

def test_home_lists_the_tasks_with_their_open_counts(live, capsys):
    """desk: The desk opens on its tasks, each with its open count"""
    folder = _built(live, capsys)
    data = _cards(folder)
    assert {c["task"] for c in data["cards"]} <= set(TASK_KINDS)
    for card in data["cards"]:
        assert card["kind"] in TASK_KINDS[card["task"]], card["id"]
    want = _open_counts(data)
    assert want["read"] and want["document"]
    with _open_page(folder) as page:
        assert page.evaluate("document.getElementById('desk').dataset.view") == "home"
        assert _visible_cards(page) == []                                   # done and open cards wait for a task
        tasks = page.eval_on_selector_all("#home [data-task]", "els => els.map(e => [e.dataset.task, e.tagName])")
        assert [t for t, _ in tasks] == list(TASK_KINDS)
        shown = _shown_counts(page)
        assert {t: n for t, n in shown.items() if t != "messages"} == {t: n for t, n in want.items() if t != "messages"}
        for task, tag in tasks:
            assert tag == ("BUTTON" if task == "messages" or want[task] else "SPAN"), (task, tag)
        done = sum(1 for c in data["cards"] if c["status"] in ("done", "check"))
        assert page.inner_text('#sides [data-side="done"] .n') == str(done)          # release 39: the switch


def test_counts_follow_a_save_and_done_shows_on_request(live, capsys):
    """desk: The desk opens on its tasks, each with its open count"""
    folder = _built(live, capsys)
    data = _cards(folder)
    want = _open_counts(data)
    with _open_page(folder) as page:
        page.click('#home [data-task="read"]')
        first = _order(data, "read")[0]
        _finish(page, next(c for c in data["cards"] if c["id"] == first))
        page.wait_for_function("id => document.querySelector(`[data-card=\"${id}\"]`).dataset.status === 'done'",
                               arg=first)
        page.click("#back")
        assert _shown_counts(page)["read"] == want["read"] - 1
        done = sum(1 for c in data["cards"] if c["status"] in ("done", "check")) + 1
        assert page.inner_text('#sides [data-side="done"] .n') == str(done)
        page.click('#sides [data-side="done"]')                                   # release 39: the Done side
        assert page.evaluate("document.getElementById('desk').dataset.side") == "done"
        for task in TASK_KINDS:                                                   # every task (release 39 review)
            want_done = [c["id"] for c in data["cards"] if c["status"] in ("done", "check") and c["task"] == task]
            want_done += [first] if task == "read" else []
            if not want_done:
                continue
            page.click(f'#home [data-task="{task}"]')
            if page.inner_text("#list-switch") == "List":
                page.click("#list-switch")
            assert sorted(_visible_cards(page)) == sorted(want_done), task
            page.click("#back")


def test_known_bad_a_task_count_that_counts_done_cards(live, capsys):
    """desk: The desk opens on its tasks, each with its open count

    Known-bad: a task count that counts done cards"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert COUNT_FROM in script
    (folder / "desk.js").write_text(script.replace(COUNT_FROM, COUNT_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("task cut in section All: the page counts") for p in problems), problems[:5]


# --- The section filter ------------------------------------------------------------------------------------------------

def test_a_section_narrows_every_task_and_a_reload_keeps_it(live, capsys):
    """desk: A section filter narrows every task"""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _cards(folder)
    sections = sorted({c["section"] for c in data["cards"] if c["section"] != desk.MESSAGES}, key=desk.section_rank)
    with _open_page(folder) as page:
        shown = page.eval_on_selector_all("#home [data-section]", "els => els.map(e => e.dataset.section)")
        assert shown == ["All", *sections]
        section = next(s for s in sections if _open_counts(data, s)["read"] >= 1)
        page.click(f'#home [data-section="{section}"]')
        assert {t: n for t, n in _shown_counts(page).items() if t != "messages"} == {
            t: n for t, n in _open_counts(data, section).items() if t != "messages"}
        page.click('#home [data-task="read"]')
        order = _order(data, "read", section)
        assert _visible_cards(page) == order[:1]
        address = page.evaluate("location.hash")
        assert "task=read" in address and "section=" in address
        page.reload()
        page.wait_for_function("window.__deskReady === true")
        assert page.evaluate("location.hash") == address
        assert _visible_cards(page) == order[:1]
        assert page.inner_text("#position") == f"1 of {len(order)}"
        assert page.evaluate("window.__saves.length") == 0                   # the filter writes nothing


# --- One card at a time -----------------------------------------------------------------------------------------------

def test_one_card_at_a_time_save_opens_the_next(live, capsys):
    """desk: One card at a time"""
    folder = _built(live, capsys)
    data = _cards(folder)
    by_id = {c["id"]: c for c in data["cards"]}
    order = _order(data, "read")
    assert len(order) >= 2
    with _open_page(folder) as page:
        page.click('#home [data-task="read"]')
        for i in range(2):
            assert page.inner_text("#position") == f"{i + 1} of {len(order)}"
            assert _visible_cards(page) == [order[i]]
            _finish(page, by_id[order[i]])
            page.wait_for_function("t => document.getElementById('position').innerText === t",
                                   arg=f"{i + 2} of {len(order)}")
        assert _visible_cards(page) == [order[2]] if len(order) > 2 else True


def test_a_note_stays_and_the_end_says_all_done(live, capsys):
    """desk: One card at a time"""
    folder = _built(live, capsys)
    data = _cards(folder)
    by_id = {c["id"]: c for c in data["cards"]}
    order = _order(data, "document")
    with _open_page(folder) as page:
        page.click('#home [data-task="document"]')
        sel = f'[data-card="{order[0]}"]'
        page.fill(f"{sel} textarea.note", "a note")
        page.click(f'{sel} button[data-label="Save note"]')
        page.wait_for_function("() => window.__saves.length === 1")
        page.fill(f'{sel} input[name="tag"]', "hand")
        page.fill(f'{sel} input[name="value"]', "one")
        page.click(f'{sel} button[data-label="Save tag"]')
        page.wait_for_function("() => window.__saves.length === 2")
        assert _visible_cards(page) == [order[0]] and page.inner_text("#position") == f"1 of {len(order)}"
        for i, card_id in enumerate(order):
            _finish(page, by_id[card_id])
            if i + 1 < len(order):
                page.wait_for_function("t => document.getElementById('position').innerText === t",
                                       arg=f"{i + 2} of {len(order)}")
        page.wait_for_selector("#end", state="visible")
        assert page.inner_text("#end").startswith("All done in this task")
        assert _visible_cards(page) == []
        page.click("#back")
        assert page.evaluate("document.getElementById('desk').dataset.view") == "home"
        assert _shown_counts(page)["document"] == 0


def test_a_skipped_card_comes_back_before_the_end(live, capsys):
    """desk: One card at a time"""
    folder = _built(live, capsys)
    data = _cards(folder)
    by_id = {c["id"]: c for c in data["cards"]}
    order = _order(data, "document")
    assert len(order) >= 2
    with _open_page(folder, "task=document&section=All") as page:
        page.click("#skip")                                                  # nothing saved, the next card
        assert _visible_cards(page) == [order[1]] and page.evaluate("window.__saves.length") == 0
        for i, card_id in enumerate(order[1:], 2):
            assert page.inner_text("#position") == f"{i} of {len(order)}"
            _finish(page, by_id[card_id])
            if i < len(order):
                page.wait_for_function("t => document.getElementById('position').innerText === t",
                                       arg=f"{i + 1} of {len(order)}")
        page.wait_for_function("t => document.getElementById('position').innerText === t", arg=f"1 of {len(order)}")
        assert _visible_cards(page) == [order[0]] and page.is_hidden("#end")     # the skipped card before the end
        _finish(page, by_id[order[0]])
        page.wait_for_selector("#end", state="visible")


def test_the_list_switch_shows_the_task_at_once(live, capsys):
    """desk: One card at a time"""
    folder = _built(live, capsys)
    data = _cards(folder)
    order = _order(data, "read")
    with _open_page(folder) as page:
        page.click('#home [data-task="read"]')
        page.click("#list-switch")
        assert _visible_cards(page) == order
        assert "list=1" in page.evaluate("location.hash")
        page.click("#list-switch")
        assert _visible_cards(page) == order[:1]
    with _open_page(folder, "view=all") as page:                      # the whole desk as one list
        assert sorted(_visible_cards(page)) == sorted(c["id"] for c in data["cards"])


def test_known_bad_a_save_that_does_not_open_the_next_card(live, capsys):
    """desk: One card at a time

    Known-bad: a save that does not open the next card"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert NEXT_FROM in script
    (folder / "desk.js").write_text(script.replace(NEXT_FROM, NEXT_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("task read: the save on ") and "did not open the next card" in p for p in problems), \
        problems[:5]


# --- One card per document --------------------------------------------------------------------------------------------

def test_one_document_card_saves_both_keys_as_before(live, capsys):
    """desk: One card per document"""
    folder = _built(live, capsys)
    data = _cards(folder)
    kinds = [c["kind"] for c in data["cards"]]
    assert "doctag" not in kinds and "script" not in kinds
    docs = [c for c in data["cards"] if c["kind"] == "document"]
    assert docs and len(docs) == len({c["document"] for c in docs})            # one card per document
    card = docs[0]
    doc, sel = card["about"], f'[data-card="{card["id"]}"]'
    with _open_page(folder, "view=all") as page:
        page.fill(f"{sel} input[name='tag']", "hand")
        page.fill(f"{sel} input[name='value']", "one")
        page.click(f'{sel} button[data-label="Save tag"]')
        page.fill(f"{sel} textarea.note", "a note")
        page.click(f'{sel} button[data-label="Save note"]')
        page.wait_for_function("() => window.__saves.length === 2")
        assert page.eval_on_selector(sel, "e => e.dataset.status") == "open"      # a tag does not finish it
        page.click(f'{sel} button[data-label="Georgian"]')
        page.wait_for_function("() => window.__saves.length === 3")
        saves = page.evaluate("window.__saves")
        assert page.eval_on_selector(sel, "e => e.dataset.status") == "done"
    assert [(s["collection"], s["key"], s["kind"]) for s in saves] == [
        ("tags", f"doctag/{doc}", "doctag"), ("notes", f"doctag/{doc}", "doctag"), ("taps", f"script/{doc}", "script")]
    assert saves[0]["fields"] == {"tag": "hand", "value": "one"} and saves[2]["fields"] == {"choice": "yes"}


def test_a_document_is_done_when_its_script_is_known(live, capsys):
    """desk: One card per document"""
    folder = _built(live, capsys, name="d1")
    docs = [c for c in _cards(folder)["cards"] if c["kind"] == "document" and c["status"] == "open"]
    assert len(docs) >= 2
    tapped, tagged = docs[0], docs[1]
    at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    export = live["tmp"] / "doc_export.json"
    export.write_text(json.dumps({"exported_at": at, "collections": {
        "taps": [{"key": f"script/{tapped['about']}", "at": at, "fields": {"choice": "no"}}],
        "tags": [{"key": f"doctag/{tagged['about']}", "at": at, "fields": {"tag": "hand", "value": "one"}}]}}),
        encoding="utf-8")
    _synced(live, export)
    built = {c["id"]: c for c in _cards(_built(live, capsys, name="d2"))["cards"]}
    assert built[tapped["id"]]["status"] == "done" and "no" in built[tapped["id"]]["done_what"]
    assert built[tagged["id"]]["status"] == "open"                         # a tag alone leaves it open


def test_a_desk_over_the_old_document_cards_counts_them_merged():
    """desk: One card per document"""
    from ghtr import desk

    previous = {"cards": {"doctag/docA": {"section": desk.DOCUMENTS}, "script/docA": {"section": desk.DOCUMENTS}}}
    now = {"document/docA": {"id": "document/docA", "section": desk.DOCUMENTS}}
    sections = desk.sections_against(previous, now, [])
    assert sections[desk.DOCUMENTS] == {"cards": 1, "in": 1, "out": 2, "merged": 2}
    with pytest.raises(desk.DeskError, match="shrinks by 2 cards"):           # planted: the document card is missing
        desk.sections_against(previous, {"document/docB": {"id": "document/docB", "section": desk.DOCUMENTS}}, [])


def test_known_bad_a_document_save_under_a_new_key(live, capsys):
    """desk: One card per document

    Known-bad: a document save under a new key"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert KEY_FROM in script
    (folder / "desk.js").write_text(script.replace(KEY_FROM, KEY_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    doc = next(c for c in _cards(folder)["cards"] if c["kind"] == "document")
    assert f"{doc['id']}: the save's key document/{doc['about']} does not route to its card" in problems, problems[:5]


# --- Render walks the tasks --------------------------------------------------------------------------------------------

def test_render_walks_every_task_and_checks_every_count(live, capsys):
    """desk: Render walks the tasks"""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _cards(folder)
    result = desk.render(folder)
    assert result["problems"] == []
    want = {t: n for t, n in _open_counts(data).items() if n and t != "messages"}
    assert result["checked"]["walked"] == want
    sections = {c["section"] for c in data["cards"] if c["section"] != desk.MESSAGES}
    assert result["checked"]["sections"] == len(sections) + 1
    assert result["checked"]["documents"] == sum(1 for c in data["cards"] if c["kind"] == "document")


def test_screenshots_add_the_home_screen(live, capsys):
    """desk: Render walks the tasks"""
    folder = _built(live, capsys)
    out = live["tmp"] / "shots"
    code, text = _desk(live, capsys, "screenshots", folder.name, "--out", str(out))
    assert code == 0, text
    names = {x["file"] for x in json.loads((out / "screenshots.json").read_text(encoding="utf-8"))}
    assert {"home-light.png", "home-dark.png", "document-light.png"} <= names


# --- Technical: the title and the file cap -------------------------------------------------------------------------------

def test_the_page_title_is_the_page_record_s(live, capsys):
    """desk: The page's title is the page's own"""
    from ghtr import desk_production

    folder = _built(live, capsys, name="d1")
    assert f"<title>{desk_production.DEFAULT_TITLE}</title>" in (folder / "index.html").read_text(encoding="utf-8")
    assert desk_production.DEFAULT_TITLE == "Georgian HTR Desk"
    from test_desk_production import SLUG, URL, WORDS
    code, out = _desk(live, capsys, "page", "set", "--slug", SLUG, "--url", URL, "--owner-words", WORDS,
                      "--title", "A made-up title")
    assert code == 0, out
    again = _built(live, capsys, name="d2")
    html = (again / "index.html").read_text(encoding="utf-8")
    assert "<title>A made-up title</title>" in html and html.count("<title>") == 1
    assert json.loads((again / "build.json").read_text(encoding="utf-8"))["inputs"]["title"] == "A made-up title"


def test_the_publish_set_names_the_cap_and_refuses_past_it(live, capsys, monkeypatch):
    """desk: The publish set keeps within the page's file cap"""
    from ghtr import desk_production

    folder = _built(live, capsys, name="d1")
    assert _desk(live, capsys, "render", "d1")[0] == 0
    assert _page_set(live, capsys)[0] == 0
    assert _desk(live, capsys, "publish-set", "d1")[0] == 0
    publish = json.loads((folder / "publish.json").read_text(encoding="utf-8"))
    assert publish["cap"] == desk_production.PAGE_FILE_CAP == 512
    assert publish["remove_per_call"] == [[] for _ in publish["calls"]]          # nothing recorded before: none
    files = len(publish["files"])
    monkeypatch.setattr(desk_production, "PAGE_FILE_CAP", files - 1)          # planted: a cap the page passes
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code != 0 and f"{files} files after call {len(publish['calls'])}" in out and f"cap of {files - 1}" in out


# --- The second reader's findings (release 37 review) ------------------------------------------------------------------

def _plant_open_cuts(monkeypatch):
    """Two open cut fixes on one document and role (the second after the first in the page's order): the first with
    its page region, the second with no place on its page (only its note can be saved)."""
    from ghtr import desk

    made, planted = desk.line_cards, []

    def planting(line, *args, **kwargs):
        cards = made(line, *args, **kwargs)
        for card in cards:
            if card["kind"] != "cutfix" or card["status"] != "check" or not card.get("region"):
                continue
            if not planted:
                planted.append((line["doc"], line["role"]))
            elif len(planted) == 1 and planted[0] == (line["doc"], line["role"]):
                planted.append((line["doc"], line["role"]))
                card.update(region=None, frame=None, corners=None, no_region=desk.NO_REGION)
            else:
                continue
            card.update(mark="!", action="made-up: look at this cut", status="open", done_what=None)
        return cards

    monkeypatch.setattr(desk, "line_cards", planting)
    return planted


def test_skip_wraps_past_the_last_card_and_a_cut_with_no_place_is_no_dead_end(live, capsys, monkeypatch):
    """desk: One card at a time

    Review finding 1 and 5: Skip on the last card wraps to the first still-open card other than this one and stays
    enabled while one exists; Skip and ‹ pass over cards done on this visit; the Fix a cut walk saves the box (Save cut
    → next) and render's walk reports the cut with no place as skipped."""
    from ghtr import desk

    planted = _plant_open_cuts(monkeypatch)
    folder = _built(live, capsys)
    assert len(planted) == 2
    data = _cards(folder)
    order = _order(data, "cut")
    by_id = {c["id"]: c for c in data["cards"]}
    assert len(order) == 2 and by_id[order[0]]["region"] and not by_id[order[1]]["region"]
    with _open_page(folder, "task=cut&section=All") as page:
        page.click("#skip")                                       # to the last card: the cut with no place
        assert _visible_cards(page) == [order[1]]
        assert page.is_enabled("#skip")                          # another card is still open
        page.click("#skip")                                       # past the last card: back to the first open one
        assert _visible_cards(page) == [order[0]] and page.inner_text("#position") == f"1 of {len(order)}"
        page.click(f'[data-card="{order[0]}"] button[data-label="Save cut"]')        # the box saved → the next card
        page.wait_for_function("t => document.getElementById('position').innerText === t", arg=f"2 of {len(order)}")
        save = page.evaluate("window.__saves")[-1]
        assert (save["collection"], save["key"]) == ("cuts", f"cutfix/{by_id[order[0]]['about']}")
        assert page.is_disabled("#skip") and page.is_disabled("#prev")      # ‹ passes over the card saved here
        assert page.is_hidden("#end")
    result = desk.render(folder)
    assert result["problems"] == []
    assert result["checked"]["skipped"] == 1 and result["checked"]["walked"]["cut"] == 2


def test_the_list_shows_only_the_still_open_cards(live, capsys):
    """desk: One card at a time

    Review finding 6: the List switch shows the task's cards still open, not one saved on this visit."""
    folder = _built(live, capsys)
    data = _cards(folder)
    order = _order(data, "read")
    with _open_page(folder, "task=read&section=All") as page:
        _finish(page, next(c for c in data["cards"] if c["id"] == order[0]))
        page.wait_for_function("t => document.getElementById('position').innerText === t", arg=f"2 of {len(order)}")
        page.click("#list-switch")
        assert _visible_cards(page) == order[1:]


def test_a_document_card_shows_its_saved_tag(live, capsys):
    """desk: One card per document

    Review finding 7: the latest saved doctag/<doc> tag is a line on the document card, beside the script state."""
    from ghtr import desk

    folder = _built(live, capsys, name="d1")
    doc = next(c for c in _cards(folder)["cards"] if c["kind"] == "document" and c["status"] == "open")
    at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    export = live["tmp"] / "tag_export.json"
    export.write_text(json.dumps({"exported_at": at, "collections": {
        "tags": [{"key": f"doctag/{doc['about']}", "at": at, "fields": {"tag": "hand", "value": "one"}}]}}),
        encoding="utf-8")
    _synced(live, export)
    again = _built(live, capsys, name="d2")
    card = next(c for c in _cards(again)["cards"] if c["id"] == doc["id"])
    assert card["tag_saved"] == "saved tag: hand = one" and card["status"] == "open"
    with _open_page(again, "view=all") as page:
        assert "saved tag: hand = one" in page.inner_text(f'[data-card="{doc["id"]}"]')
    assert desk.render(again)["problems"] == []
    script = (again / "desk.js").read_text(encoding="utf-8")                      # planted: the line not shown
    assert TAG_FROM in script
    (again / "desk.js").write_text(script.replace(TAG_FROM, ""), encoding="utf-8")
    assert f"{doc['id']}: does not show its saved tag" in desk.render(again)["problems"]


TAG_FROM = 'if (card.tag_saved) node.appendChild(el("p", { "class": "tag-saved" }, card.tag_saved));'


def test_steps_move_the_focus_and_the_position_is_announced(live, capsys):
    """desk: One card at a time

    Review finding 8: ‹ is a fingertip wide (44 px), a step moves the focus to the new card's heading, and the position
    is announced (aria-live)."""
    folder = _built(live, capsys)
    order = _order(_cards(folder), "read")
    with _open_page(folder, "task=read&section=All") as page:
        assert page.eval_on_selector("#prev", "e => e.getBoundingClientRect().width") >= 44
        assert page.get_attribute("#position", "aria-live") == "polite"
        page.click("#skip")
        assert page.evaluate("document.activeElement.closest('.card') && "
                             "document.activeElement.closest('.card').dataset.card") == order[1]
        assert page.evaluate("document.activeElement.tagName") == "H3"


def _published_before(live, files):
    """A recorded page version holding `files` (desk_versions/0001.json, only what publish-set reads)."""
    home = live["records"] / "desk_versions"
    home.mkdir(parents=True, exist_ok=True)
    (home / "0001.json").write_text(json.dumps({"version": 1, "files": {f: "0" * 64 for f in files}}),
                                    encoding="utf-8")


def _held_after_each_call(publish, before):
    held, out = set(before), []
    for call, gone in zip(publish["calls"], publish["remove_per_call"]):
        held = (held - set(gone)) | set(call)
        out.append(len(held))
    return held, out


def test_the_publish_set_removes_with_the_last_call_when_the_cap_allows(live, capsys, monkeypatch):
    """desk: The publish set keeps within the page's file cap

    Review finding 3: the page changes only after what it shows is there: the files removed go with the last call
    (index.html's) when the old and new files together fit the cap."""
    from ghtr import desk_production

    monkeypatch.setattr(desk_production, "CALL_LIMIT", {**desk_production.CALL_LIMIT, "files": 5})
    folder = _built(live, capsys, name="d1")
    assert _desk(live, capsys, "render", "d1")[0] == 0
    assert _page_set(live, capsys)[0] == 0
    gone = [f"pictures/old-{i:03d}.png" for i in range(10)]
    _published_before(live, gone + ["index.html", "store.js", "desk.js"])
    assert _desk(live, capsys, "publish-set", "d1")[0] == 0
    publish = json.loads((folder / "publish.json").read_text(encoding="utf-8"))
    assert len(publish["calls"]) >= 2 and publish["calls"][-1][-1] == "index.html"
    assert publish["remove"] == sorted(gone)
    assert publish["remove_per_call"] == [[] for _ in publish["calls"][:-1]] + [sorted(gone)]
    held, _ = _held_after_each_call(publish, gone + ["index.html", "store.js", "desk.js"])
    assert held == {f["as"] for f in publish["files"]}


def test_the_publish_set_removes_first_only_what_the_cap_needs(live, capsys, monkeypatch):
    """desk: The publish set keeps within the page's file cap

    Review findings 2 and 3: a recorded version of 510 files the new build mostly drops: every dropped file is
    removed, as many with the first call as the cap needs and the rest with the last; the page never holds more than
    512 files after a call. Without the removal (planted) it would pass the cap and is refused."""
    from ghtr import desk_production

    monkeypatch.setattr(desk_production, "CALL_LIMIT", {**desk_production.CALL_LIMIT, "files": 8})
    folder = _built(live, capsys, name="d1")
    assert _desk(live, capsys, "render", "d1")[0] == 0
    assert _page_set(live, capsys)[0] == 0
    now = sorted(f.relative_to(folder).as_posix() for f in folder.rglob("*") if f.is_file()
                 and f.relative_to(folder).as_posix() in desk_production.desk.page_files(folder))
    kept = now[:5]
    gone = [f"pictures/old-{i:03d}.png" for i in range(510 - len(kept))]
    before = gone + kept
    _published_before(live, before)
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code == 0, out
    publish = json.loads((folder / "publish.json").read_text(encoding="utf-8"))
    assert publish["remove"] == sorted(gone)
    first = len(set(before) | set(now)) - desk_production.PAGE_FILE_CAP
    assert first > 0 and len(publish["remove_per_call"][0]) == first
    assert sorted(sum(publish["remove_per_call"], [])) == sorted(gone)
    assert all(not r for r in publish["remove_per_call"][1:-1])
    held, sizes = _held_after_each_call(publish, before)
    assert max(sizes) <= desk_production.PAGE_FILE_CAP and held == set(now)
    monkeypatch.setattr(desk_production, "PAGE_FILE_CAP", len(set(before) | set(now)) - len(gone) - 1)
    code, out = _desk(live, capsys, "publish-set", "d1")             # no removal can make it fit: refused, counted
    assert code != 0 and "files after call" in out and "cap of" in out


def test_a_desk_with_more_files_than_the_page_holds_is_refused_at_build(live, capsys, monkeypatch):
    """desk: The publish set keeps within the page's file cap

    Review finding 4: the build refuses a desk whose page files (its pictures and the three page files) pass the cap,
    before any render, naming the counts."""
    from ghtr import desk_production

    monkeypatch.setattr(desk_production, "PAGE_FILE_CAP", 5)
    from test_full_desk_page import _hints
    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d1", "--round", str(live["round"]))
    assert code != 0 and "page files" in out and "cap of 5 files" in out
    assert not (live["out"] / "desk" / "d1").exists()
