"""Release 36, ??: a reading with two or more "?" in a row is never rewritten silently. The card asks what they are
(the coordinator's directive of 2026-12-12): letters the owner cannot read (saved as ⁇) or real question marks (saved
as typed); the record keeps the text as chosen and names the choice. A single "?" never asks."""
import pytest

from conftest import sample_setup  # noqa: F401
from test_desk_production import made_live  # noqa: F401
from test_full_desk_page import live, _built, _page  # noqa: F401

pytestmark = pytest.mark.xfail(reason="tests-first: release 36, ?? (2026-12-12)")

DOUBT = chr(0x2047)
UNREADABLE = "?? = letters I can't read (save as " + DOUBT + ")"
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
