"""A suggestion beside the owner's text on a named card (2026-12-03; tests first).

On a cut-fix card for a line WITH the owner's text and a suggested_text, the text field shows the owner's text, never
the suggestion; the suggestion is shown beside it, "Suggested: <text>", with a "use this" button that puts it into the
field only when pressed (pressing saves nothing). suggestion_used stays "the saved text equals the suggestion". A card
for a line without the owner's text keeps today's behaviour: the suggestion in the field
(tests/test_read_parts_suggested.py, tests/test_named_desk_hints.py).
"""
import json

import pytest

from test_named_desk import _desk, _run, real_mix  # noqa: F401  (the sample shaped like the real desk)
from test_named_desk_tool import page_of  # noqa: F401  (the built page in the headless browser)
from test_word_rule_language_lexicon import g

BESIDE = pytest.mark.xfail(strict=True, reason="tests-first: a suggestion beside the owner's text (2026-12-03)")

SUGGESTED = g("gamarjoba, Cemo megobrebo")         # unlike the owner's text


def _built(sample_setup, real_mix, tmp_path, capsys, page_of):
    line_id = real_mix["ids"]["docA/p1/l01"]                                   # a line with the owner's text
    lines = tmp_path / "beside.json"
    lines.write_text(json.dumps({"cards": [{"line": line_id, "card": "cut fix", "reason": "made-up: a suggestion",
                                            "suggested_text": SUGGESTED}]}, ensure_ascii=False), encoding="utf-8")
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(lines), "--name", "sb",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder, record = _desk(sample_setup, "sb")
    card = record["cards"][f"named/{line_id}"]
    assert card["text"] and card["text"] != SUGGESTED                          # the owner's own text
    page = page_of(folder)
    return page, card, page.card(card["id"])


@BESIDE
def test_the_field_shows_the_owners_text_and_the_suggestion_stands_beside_it(sample_setup, real_mix, tmp_path, capsys,
                                                                             page_of):
    """desk: The agents never type a reading of handwriting into a label"""
    page, card, shown = _built(sample_setup, real_mix, tmp_path, capsys, page_of)
    field = shown.locator('input[name="text"]')
    assert field.input_value() == card["text"]
    assert shown.locator("p.suggested").inner_text().startswith(f"Suggested: {SUGGESTED}")
    shown.locator('button[data-label="use this"]').click()
    assert field.input_value() == SUGGESTED
    assert page.saves() == []                                                   # pressing "use this" saves nothing
    page.button(card["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    assert (save["fields"]["text"], save["fields"]["suggestion_used"]) == (SUGGESTED, True)
    assert save["fields"]["edited"] is False                    # added 2026-12-03: the button alone is not typing


@BESIDE
@pytest.mark.parametrize("typed, used", [(g("gamarjoba, Cemo dao"), False), (SUGGESTED, True)])
def test_typing_after_use_this_is_an_edit(sample_setup, real_mix, tmp_path, capsys, page_of, typed, used):
    """desk: The agents never type a reading of handwriting into a label

    Added 2026-12-03 (research): typed after "use this", the save says edited; it used the suggestion only when the
    typed result equals the suggestion again."""
    page, card, shown = _built(sample_setup, real_mix, tmp_path, capsys, page_of)
    shown.locator('button[data-label="use this"]').click()
    shown.locator('input[name="text"]').fill(typed)
    page.button(card["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    assert (save["fields"]["text"], save["fields"]["edited"], save["fields"]["suggestion_used"]) == (typed, True, used)


@BESIDE
def test_saving_the_owners_text_as_it_stands_does_not_use_the_suggestion(sample_setup, real_mix, tmp_path, capsys,
                                                                         page_of):
    """desk: The agents never type a reading of handwriting into a label"""
    page, card, _ = _built(sample_setup, real_mix, tmp_path, capsys, page_of)
    page.button(card["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    assert (save["fields"]["text"], save["fields"]["suggestion_used"]) == (card["text"], False)
