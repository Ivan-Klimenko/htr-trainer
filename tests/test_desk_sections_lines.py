"""Each card's section, the lines as numbered buttons, and an All side (change desk-sections-lines, release
40; the owner, 2026-12-17: "What can we do that I will see category inside task on the desk? For example, "read a line"
could be for train of dev or test, I cannot see it. Also I want to be able to see already labeled rows in one interface
with not yet labeled - we have this interface with buttons for row number and sign labeled/unlabeled").

The planted desk (test_full_desk_page) has Training lines docA with three done and two waiting reading cards (and docB
with one done), so one section holds both kinds of line.
"""

from test_desk_organize import _finish, _open_page, _visible_cards
from test_desk_production import _desk, made_live  # noqa: F401
from test_full_desk_page import _built, _cards, live  # noqa: F401

LABEL_FROM = 'node.appendChild(el("p", { "class": "section-label", "data-section": card.section || "" }, card.section));'
MARK_FROM = 'if (isDone(nodes[id])) b.dataset.labelled = "1";'
ALL_COUNT_FROM = 'return side === "all" ? node.dataset.status !== "message" : '
ALL_COUNT_TO = 'return side === "all" ? node.dataset.status === "open" : '


def _labelled(card):
    """A line button's mark: "1" (✓) a done card, "check" (·) a cut check nobody saved, "" a waiting one."""
    return {"done": "1", "check": "check"}.get(card["status"], "")


def _mixed(data):
    """docA's reading cards: three done and two waiting."""
    cards = sorted((c for c in data["cards"] if c.get("task") == "read" and c.get("section") == "Training lines"
                    and c.get("group") == "docA"), key=lambda c: int(c["chip"]))
    assert {c["status"] for c in cards} == {"open", "done"} and len(cards) == 5
    return cards


def _line_row(page):
    return page.eval_on_selector_all("#lines button[data-line]", "els => els.filter(e => e.offsetParent !== null)"
                                     ".map(e => [e.dataset.line, e.innerText.trim(), e.dataset.labelled || '', "
                                     "e.getAttribute('aria-current') === 'true'])")


def _line_order(data, task):
    """Section in the page's order, then the group by name, then the chip (never by status: review M2)."""
    sections = data["sections"]
    cards = [c for c in data["cards"] if c.get("task") == task and c.get("status") != "message"]
    return [c["id"] for c in sorted(cards, key=lambda c: (sections.index(c["section"]), str(c.get("group")),
                                                          int(c["chip"])))]


# --- The section on every card ------------------------------------------------------------------------------------------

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


# --- The lines as numbered buttons ---------------------------------------------------------------------------------------

def _section_lines(data, task, section):
    """The task's cards in one section, in line order (the All side's order)."""
    by_id = {c["id"]: c for c in data["cards"]}
    return [by_id[i] for i in _line_order(data, task) if by_id[i]["section"] == section]


def _strip_view(page, card_id):
    """The current button lies inside the strip's visible box; the strip scrolls inside itself."""
    return page.evaluate("""id => { const box = document.querySelector('#lines .strip');
      const b = box.querySelector('button[data-line="' + CSS.escape(id) + '"]');
      const r = b.getBoundingClientRect(), k = box.getBoundingClientRect();
      return [r.top >= k.top - 1 && r.bottom <= k.bottom + 1, getComputedStyle(box).overflowY]; }""", card_id)


def test_the_line_strip_marks_each_line_of_the_section(live, capsys):
    """desk: The lines as numbered buttons"""
    folder = _built(live, capsys)
    data = _cards(folder)
    _mixed(data)
    lines = _section_lines(data, "read", "Training lines")
    first = next(c for c in data["cards"] if c.get("task") == "read" and c["section"] == "Training lines"
                 and c["status"] == "open")                                          # the Waiting side's first card
    with _open_page(folder, "task=read&section=Training lines") as page:
        assert _visible_cards(page) == [first["id"]]
        row = _line_row(page)
        assert [r[0] for r in row] == [c["id"] for c in lines]                       # one per line, line order
        assert [r[1].replace("✓", "").strip() for r in row] == [str(i + 1) for i in range(len(lines))]
        assert [r[2] for r in row] == [_labelled(c) for c in lines]
        assert all(("✓" in r[1]) == (r[2] == "1") for r in row)
        assert [r[3] for r in row] == [c["id"] == first["id"] for c in lines]
        head = page.inner_text("#lines .lines-title")
        assert "Training lines" in head and f"{sum(c['status'] == 'done' for c in lines)} ✓ of {len(lines)}" in head
        assert _strip_view(page, first["id"]) == [True, "auto"]
        assert page.eval_on_selector("#lines", "e => !e.closest('.card')")           # outside the cards
    with _open_page(folder, "task=read&section=Modern test") as page:              # one card in its section: no strip
        assert _line_row(page) == []
    with _open_page(folder, "task=read") as page:                                  # section All: the card's own
        while _visible_cards(page) != [first["id"]]:
            page.click("#skip")
        assert [r[0] for r in _line_row(page)] == [c["id"] for c in lines]


def test_a_line_button_opens_that_card(live, capsys):
    """desk: The lines as numbered buttons"""
    folder = _built(live, capsys)
    data = _cards(folder)
    lines = _section_lines(data, "read", "Training lines")
    waiting = [c for c in lines if c["status"] == "open"]
    done = next(c for c in lines if c["status"] == "done")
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
        assert [r[3] for r in _line_row(page)] == [c["id"] == done["id"] for c in lines]
        assert page.evaluate("window.__saves.length") == 0                           # nothing written


def test_known_bad_a_line_strip_without_its_marks(live, capsys):
    """desk: The lines as numbered buttons

    Known-bad: a line strip without its marks"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert MARK_FROM in script
    (folder / "desk.js").write_text(script.replace(MARK_FROM, ""), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("task read: the line strip") for p in problems), problems[:5]


# --- The All side --------------------------------------------------------------------------------------------------------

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


# --- The second reader's findings (release 40 review, 2026-12-17) --------------------------------------------------------

def test_a_search_narrows_the_strip_and_a_tap_opens_the_tapped_card(live, capsys):
    """desk: The lines as numbered buttons

    Review M1: the strip holds only what the search finds, so every button opens its own card."""
    folder = _built(live, capsys)
    data = _cards(folder)
    docA = _mixed(data)
    done = next(c for c in docA if c["status"] == "done")
    with _open_page(folder, "task=read&section=Training lines") as page:
        page.fill("#search", "docA")
        row = _line_row(page)
        assert [r[0] for r in row] == [c["id"] for c in _section_lines(data, "read", "Training lines")
                                       if c.get("group") == "docA"]
        page.click(f'#lines button[data-line="{done["id"]}"]')
        assert _visible_cards(page) == [done["id"]] and "side=all" in page.evaluate("location.hash")


def test_line_order_does_not_follow_status(live, capsys):
    """desk: The All side

    Review M2: the order is section, group by name, chip; a document with an open card does not come first."""
    folder = _built(live, capsys)
    data = _cards(folder)
    docs = sorted(c["group"] for c in data["cards"] if c.get("task") == "document")
    with _open_page(folder, "side=all&task=document&list=1") as page:
        shown = _visible_cards(page)
    by_id = {c["id"]: c for c in data["cards"]}
    assert [by_id[i]["group"] for i in shown] == docs
    assert shown == _line_order(data, "document")


def test_a_cut_check_has_its_own_mark(live, capsys):
    """desk: The lines as numbered buttons

    Review L3: a cut check nobody saved is marked "·", not "✓"; the heading counts it apart."""
    folder = _built(live, capsys)
    data = _cards(folder)
    lines = _section_lines(data, "cut", "Training lines")
    assert {c["status"] for c in lines} >= {"check", "done"}
    with _open_page(folder, "side=all&task=cut&section=Training lines") as page:
        row = _line_row(page)
        head = page.inner_text("#lines .lines-title")
    assert [r[2] for r in row] == [_labelled(c) for c in lines]
    assert all(r[1].endswith("·") == (r[2] == "check") and r[1].endswith("✓") == (r[2] == "1") for r in row)
    checks = sum(c["status"] == "check" for c in lines)
    assert f"{sum(c['status'] == 'done' for c in lines)} ✓ of {len(lines)}, {checks} ·" in head


def test_render_counts_the_strips_it_checked_and_a_hidden_label_is_named(live, capsys):
    """desk: Every card shows its section

    Review L1, L2: render says how many line strips it checked (Waiting and All); a section label that is hidden or
    not at the card's top is named."""
    from ghtr import desk

    folder = _built(live, capsys)
    result = desk.render(folder)
    assert result["problems"] == [] and result["checked"]["line strips checked"] >= 2
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace(
        "</style></head>", ".section-label{display:none}</style></head>", 1), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.endswith("does not show its section") for p in problems), problems[:5]
