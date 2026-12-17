"""Each card's section, the document's lines as numbered buttons, and an All side (change desk-sections-lines, release
40; the owner, 2026-12-17: "What can we do that I will see category inside task on the desk? For example, "read a line"
could be for train of dev or test, I cannot see it. Also I want to be able to see already labeled rows in one interface
with not yet labeled - we have this interface with buttons for row number and sign labeled/unlabeled").

The planted desk (test_full_desk_page) has Training lines docA with three done and two waiting reading cards, so one
group holds both kinds of line.
"""
import pytest

from test_desk_organize import _finish, _open_page, _visible_cards
from test_desk_production import _desk, made_live  # noqa: F401
from test_full_desk_page import _built, _cards, live  # noqa: F401

X = pytest.mark.xfail(reason="tests-first: release 40, desk sections and lines (2026-12-17)", strict=True)
LABEL_FROM = 'node.appendChild(el("p", { "class": "section-label", "data-section": card.section || "" }, card.section));'
MARK_FROM = 'if (isDone(nodes[id])) b.dataset.labelled = "1";'
ALL_COUNT_FROM = 'return side === "all" ? node.dataset.status !== "message" : '
ALL_COUNT_TO = 'return side === "all" ? node.dataset.status === "open" : '


def _labelled(card):
    return card["status"] in ("done", "check")


def _group(data, task, section, group):
    """The cards of one task, section and group, in chip order."""
    cards = [c for c in data["cards"] if c.get("task") == task and c.get("section") == section and c.get("group") == group]
    return sorted(cards, key=lambda c: int(c["chip"]))


def _mixed(data):
    """docA's reading cards: three done and two waiting."""
    cards = _group(data, "read", "Training lines", "docA")
    assert {c["status"] for c in cards} == {"open", "done"} and len(cards) == 5
    return cards


def _line_row(page):
    return page.eval_on_selector_all("#lines button[data-line]", "els => els.filter(e => e.offsetParent !== null)"
                                     ".map(e => [e.dataset.line, e.innerText.trim(), e.dataset.labelled === '1', "
                                     "e.getAttribute('aria-current') === 'true'])")


def _line_order(data, task):
    sections = data["sections"]
    first = {}
    for c in data["cards"]:
        first.setdefault((c.get("section"), c.get("group")), len(first))
    cards = [c for c in data["cards"] if c.get("task") == task and c.get("status") != "message"]
    return [c["id"] for c in sorted(cards, key=lambda c: (sections.index(c["section"]),
                                                          first[(c["section"], c.get("group"))], int(c["chip"])))]


# --- The section on every card ------------------------------------------------------------------------------------------

@X
def test_every_card_shows_its_section(live, capsys):
    """desk: Every card shows its section"""
    folder = _built(live, capsys)
    data = _cards(folder)
    with _open_page(folder, "view=all") as page:
        shown = dict(page.eval_on_selector_all(".card", "els => els.map(e => [e.dataset.card, "
                                               "e.querySelector('.section-label') ? "
                                               "e.querySelector('.section-label').innerText.trim() : null])"))
        first = page.eval_on_selector_all('.card:not([data-status="message"])',
                                          "els => els.map(e => e.firstElementChild.className)")
    want = {c["id"]: c["section"] for c in data["cards"] if c.get("status") != "message"}
    assert {k: shown.get(k) for k in want} == want
    assert first and set(first) == {"section-label"}                                  # the label comes first


@X
def test_task_buttons_count_each_section(live, capsys):
    """desk: Every card shows its section"""
    folder = _built(live, capsys)
    data = _cards(folder)
    with _open_page(folder) as page:
        text = page.inner_text('#home [data-task="read"] .per-section')
        page.click('#home [data-section="Training lines"]')
        narrowed = page.query_selector('#home [data-task="read"] .per-section')
        narrowed = narrowed.inner_text() if narrowed and narrowed.is_visible() else ""
    open_read = [c for c in data["cards"] if c.get("task") == "read" and c["status"] == "open"]
    want = []
    for section in data["sections"]:
        n = sum(1 for c in open_read if c["section"] == section)
        if n:
            want.append(f"{section} {n}")
    assert text.strip() == " · ".join(want)
    assert narrowed.strip() == ""                                    # under one section the button's count says it


@X
def test_known_bad_a_card_without_its_section(live, capsys):
    """desk: Every card shows its section

    Known-bad: a card without its section"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert LABEL_FROM in script
    (folder / "desk.js").write_text(script.replace(LABEL_FROM, ""), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.endswith("does not show its section") for p in problems), problems[:5]


# --- The document's lines as numbered buttons -----------------------------------------------------------------------------

@X
def test_the_line_row_marks_each_line_of_the_document(live, capsys):
    """desk: The document's lines as numbered buttons"""
    folder = _built(live, capsys)
    data = _cards(folder)
    group = _mixed(data)
    waiting = [c for c in group if c["status"] == "open"]
    with _open_page(folder, "task=read&section=Training lines") as page:
        assert _visible_cards(page) == [waiting[0]["id"]]
        row = _line_row(page)
        assert [r[0] for r in row] == [c["id"] for c in group]                       # one per line, chip order
        assert [r[1].replace("✓", "").strip() for r in row] == [str(c["chip"]) for c in group]
        assert [r[2] for r in row] == [_labelled(c) for c in group]
        assert all(("✓" in r[1]) == r[2] for r in row)
        assert [r[3] for r in row] == [c["id"] == waiting[0]["id"] for c in group]
        assert page.eval_on_selector("#lines", "e => !e.closest('.card')")           # outside the cards
    with _open_page(folder, "task=read&section=Modern test") as page:              # one card in its group: no row
        assert _line_row(page) == []


@X
def test_a_line_button_opens_that_card(live, capsys):
    """desk: The document's lines as numbered buttons"""
    folder = _built(live, capsys)
    data = _cards(folder)
    group = _mixed(data)
    waiting = [c for c in group if c["status"] == "open"]
    done = next(c for c in group if c["status"] == "done")
    with _open_page(folder, "task=read&section=Training lines") as page:
        page.click(f'#lines button[data-line="{waiting[1]["id"]}"]')                # on this side: opens in place
        assert _visible_cards(page) == [waiting[1]["id"]]
        assert "side=all" not in page.evaluate("location.hash")
        page.click(f'#lines button[data-line="{done["id"]}"]')                       # labelled: opens on the All side
        assert _visible_cards(page) == [done["id"]]
        assert "side=all" in page.evaluate("location.hash")
        sel = f'[data-card="{done["id"]}"]'
        assert page.is_visible(f"{sel} .done-view") and not page.is_visible(f"{sel} form")
        assert page.is_visible(f'{sel} button[data-label="Edit"]')
        assert [r[3] for r in _line_row(page)] == [c["id"] == done["id"] for c in group]
        assert page.evaluate("window.__saves.length") == 0                           # nothing written


@X
def test_known_bad_a_line_row_without_its_marks(live, capsys):
    """desk: The document's lines as numbered buttons

    Known-bad: a line row without its marks"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert MARK_FROM in script
    (folder / "desk.js").write_text(script.replace(MARK_FROM, ""), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("task read: the line row") for p in problems), problems[:5]


# --- The All side --------------------------------------------------------------------------------------------------------

@X
def test_the_all_side_counts_and_lists_every_card(live, capsys):
    """desk: The All side"""
    folder = _built(live, capsys)
    data = _cards(folder)
    cards = [c for c in data["cards"] if c.get("status") != "message"]
    with _open_page(folder) as page:
        page.click('#sides [data-side="all"]')
        assert "side=all" in page.evaluate("location.hash")
        assert int(page.inner_text('#sides [data-side="all"] .n')) == len(cards)
        counts = page.eval_on_selector_all("#home [data-task] .n", "els => Object.fromEntries(els.map(e => "
                                           "[e.parentElement.dataset.task, Number(e.innerText)]))")
        for task in counts:
            if task != "messages":
                assert counts[task] == sum(1 for c in cards if c["task"] == task), task
        page.reload()
        page.wait_for_function("window.__deskReady === true")
        assert page.get_attribute('#sides [data-side="all"]', "aria-pressed") == "true"
    with _open_page(folder, "side=all&task=read&list=1") as page:
        assert _visible_cards(page) == _line_order(data, "read")
        group = _mixed(data)
        for c in group:
            sel = f'[data-card="{c["id"]}"]'
            if c["status"] == "done":
                assert page.is_visible(f"{sel} .done-view") and not page.is_visible(f"{sel} form")
            else:
                assert page.is_visible(f'{sel} input[name="text"]') and not page.is_visible(f"{sel} .done-view")


@X
def test_a_save_on_the_all_side_opens_the_next_waiting(live, capsys):
    """desk: The All side"""
    folder = _built(live, capsys)
    data = _cards(folder)
    order = _line_order(data, "read")
    by_id = {c["id"]: c for c in data["cards"]}
    waiting = [i for i in order if by_id[i]["status"] == "open"]
    assert len(waiting) >= 2
    with _open_page(folder, "side=all&task=read") as page:
        assert page.evaluate("document.getElementById('desk').dataset.side") == "all"
        assert _visible_cards(page) == [order[0]]
        while _visible_cards(page) != [waiting[0]]:
            page.click("#skip")
        _finish(page, by_id[waiting[0]])
        page.wait_for_function("window.__saves.length >= 1")
        assert _visible_cards(page) == [waiting[1]]


@X
def test_known_bad_an_all_side_that_counts_waiting_only(live, capsys):
    """desk: The All side

    Known-bad: an All side that counts waiting cards only"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert ALL_COUNT_FROM in script
    (folder / "desk.js").write_text(script.replace(ALL_COUNT_FROM, ALL_COUNT_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("All, task ") and "the page counts" in p for p in problems), problems[:5]
