"""Release 36, ??: a reading with two or more "?" in a row is never rewritten silently. The card asks what they are
(the coordinator's directive of 2026-12-12): letters the owner cannot read (saved as ⁇) or real question marks (saved
as typed); the record keeps the text as chosen and names the choice. A single "?" never asks."""

from conftest import sample_setup  # noqa: F401
from test_desk_production import made_live  # noqa: F401
from test_full_desk_page import live, _built, _page  # noqa: F401
from ghtr.desk import CAPTURE

DOUBT = chr(0x2047)
UNREADABLE = "?? = letters I can't read (each run saved as one " + DOUBT + ")"
AS_TYPED = "real question marks (save as typed)"
SILENT_FROM = 'if (button.writes.collection === "answers" && ASKS.test(ctx.value("text"))) {'
SILENT_TO = ('if (button.writes.collection === "answers" && ASKS.test(ctx.value("text")) && (ctx.marks = "unreadable")'
             ' && false) {')


def _reading(page):
    field = page.locator('[data-card] input[name="text"]').first
    return f'[data-card="{field.evaluate("e => e.closest(`[data-card]`).dataset.card")}"]'


def _type_and_save(page, sel, text):
    page.fill(f'{sel} input[name="text"]', text)
    page.click(f'{sel} button[data-label="Save text"]')


def test_double_question_marks_ask_and_either_choice_is_saved(live, capsys):
    """desk: The illegible mark is ⁇, never a silent ??

    "??" asks before saving, with the two choices in plain words; each saves the text as chosen with a field naming the
    choice; a single "?" saves at once and asks nothing; the cards no longer promise a conversion."""
    from ghtr import desk

    for kind in ("read", "recheck", "testread"):
        ask = desk.load_kinds()[kind]["ask"]
        assert "saved as" not in ask and DOUBT + " button types it" in ask, ask
    folder = _built(live, capsys, variants=False)
    with _page(folder) as page:
        sel = _reading(page)
        _type_and_save(page, sel, "x??y???z")
        box = page.locator(f"{sel} .marks-ask")
        box.wait_for()
        assert page.evaluate("window.__saves.length") == 0                       # nothing saved before the answer
        words = [b.inner_text() for b in box.locator("button").all()]
        assert words == [UNREADABLE, AS_TYPED], words
        box.locator('button[data-marks="unreadable"]').click()
        page.wait_for_function("window.__saves.length === 1")
        first = page.evaluate("window.__saves[0]")["fields"]
        assert first["text"] == "x" + DOUBT + "y" + DOUBT + "z" and "can't read" in first["question_marks"], first
        assert page.locator(f"{sel} .marks-ask").count() == 0
        _type_and_save(page, sel, "a??b")
        page.locator(f'{sel} .marks-ask button[data-marks="typed"]').click()
        page.wait_for_function("window.__saves.length === 2")
        second = page.evaluate("window.__saves[1]")["fields"]
        assert second["text"] == "a??b" and "question marks" in second["question_marks"], second
        _type_and_save(page, sel, "one?")
        page.wait_for_function("window.__saves.length === 3")                  # a single "?" never asks
        third = page.evaluate("window.__saves[2]")["fields"]
        assert third["text"] == "one?" and "question_marks" not in third
        assert page.locator(f"{sel} .marks-ask").count() == 0


def test_render_drives_the_question_once(live, capsys):
    """desk: The illegible mark is ⁇, never a silent ??

    render types "??" into one reading card, sees the question before any save, and saves both choices."""
    from ghtr import desk

    folder = _built(live, capsys, variants=False)
    result = desk.render(folder)
    assert result["problems"] == [] and result["checked"]["asked"] == 1, result["problems"][:3]


def test_known_bad_a_silent_conversion_is_caught(live, capsys):
    """desk: The illegible mark is ⁇, never a silent ??

    Known-bad: the page saves "??" as ⁇ without asking; render says so."""
    from ghtr import desk

    folder = _built(live, capsys, variants=False)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert script.count(SILENT_FROM) == 1
    (folder / "desk.js").write_text(script.replace(SILENT_FROM, SILENT_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any("saved without asking" in p for p in problems), problems[:5]


def test_an_edit_while_asked_drops_the_question_and_asks_again(live, capsys):
    """desk: The illegible mark is ⁇, never a silent ??

    Second reader (2), finding 1: the answer applies only to the text that was asked about. Text changed before the
    choice (even with no input event) makes the choice save nothing; typing drops the question at once; the next Save
    asks about the new text."""
    folder = _built(live, capsys, variants=False)
    with _page(folder) as page:
        sel = _reading(page)
        field = f'{sel} input[name="text"]'
        _type_and_save(page, sel, "a??b")
        page.locator(f"{sel} .marks-ask").wait_for()
        page.eval_on_selector(field, "e => { e.value = 'c??d'; }")             # changed with no input event
        page.click(f'{sel} .marks-ask button[data-marks="unreadable"]')
        assert page.locator(f"{sel} .marks-ask").count() == 0
        page.click(f'{sel} button[data-label="Save text"]')                   # asks again, about the new text
        page.locator(f"{sel} .marks-ask").wait_for()
        assert page.evaluate("window.__saves.length") == 0                       # the stale choice saved nothing
        page.fill(field, "e??f")                                                # typing: the question is dropped
        assert page.locator(f"{sel} .marks-ask").count() == 0
        _type_and_save(page, sel, "e??f")
        page.locator(f'{sel} .marks-ask button[data-marks="typed"]').click()
        page.wait_for_function("window.__saves.length === 1")
        assert page.evaluate("window.__saves[0]")["fields"]["text"] == "e??f"


def test_the_reading_is_saved_in_nfc(live, capsys):
    """desk: The owner's text is saved and read in NFC only

    Second reader (2), finding 3: a decomposed sequence typed into a reading is saved composed (NFC); nothing else
    changes (a compatibility character stays: never NFKC)."""
    folder = _built(live, capsys, variants=False)
    with _page(folder) as page:
        sel = _reading(page)
        _type_and_save(page, sel, "e" + chr(0x301) + "x" + chr(0xFB01))
        page.wait_for_function("window.__saves.length === 1")
        assert page.evaluate("window.__saves[0]")["fields"]["text"] == chr(0xE9) + "x" + chr(0xFB01)


def _bare(page, expression, arg=None):
    return page.evaluate(expression, arg)


def test_the_doubt_button_by_touch_keeps_the_field_and_types_as_typing(live, capsys):
    """desk: The illegible mark is ⁇, never a silent ??

    Second reader (2), finding 2: tapped by a finger (CDP touch events; no Playwright action, so no listener of its
    own on the page), the button never takes the focus from the field (no blur), types at the cursor, fires the field's
    input event, and a field never focused takes the mark at its end."""
    import time

    from ghtr import desk

    folder = _built(live, capsys, variants=False)
    with desk.playwright_session() as p:
        b = desk.browser(p)
        try:
            context = b.new_context(viewport=desk.PHONE, has_touch=True)
            page = context.new_page()
            page.add_init_script(CAPTURE)
            page.goto((folder / "index.html").resolve().as_uri() + "#view=all")   # the whole desk as one list (release 37)
            deadline = time.monotonic() + 30
            while not _bare(page, "window.__deskReady === true"):            # the page's own state, polled
                assert time.monotonic() < deadline, "the page never finished"
                time.sleep(0.05)
            _bare(page, """() => { const f = document.querySelector('[data-card] input[name="text"]');
                window.__f = f; window.__b = f.closest('[data-card]').querySelector('button[data-insert]');
                window.__blurs = 0; window.__inputs = 0;
                f.addEventListener('blur', () => window.__blurs++);
                f.addEventListener('input', () => window.__inputs++);
                f.value = 'ab'; f.setSelectionRange(0, 0); window.__b.scrollIntoView({block: 'center'}); }""")
            cdp = context.new_cdp_session(page)

            def tap_until(value):
                r = _bare(page, "() => { const r = window.__b.getBoundingClientRect(); "
                                "return [r.left + r.width / 2, r.top + r.height / 2]; }")
                cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": r[0], "y": r[1]}]})
                cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
                deadline = time.monotonic() + 30
                while _bare(page, "window.__f.value") != value:
                    assert time.monotonic() < deadline, (_bare(page, "window.__f.value"), value)
                    time.sleep(0.05)

            tap_until("ab" + DOUBT)                                            # never focused: at the end
            assert _bare(page, "document.activeElement === window.__f && window.__inputs") == 1
            _bare(page, "window.__f.setSelectionRange(1, 1)")
            tap_until("a" + DOUBT + "b" + DOUBT)                               # at the cursor
            state = _bare(page, "[window.__blurs, window.__inputs, document.activeElement === window.__f]")
            assert state == [0, 2, True], state
        finally:
            b.close()
