"""The named desk's hint cards (2026-12-03; tests first).

(H1) A cut-fix item of the lines file may carry `readings`, two or three {"reader", "text"} (NFC), and `differ`, the
places where they differ as [start, end) spans in the first reading. The card keeps them; the page shows the suggested
text in the field (as today) and, below it, each reading, the first labelled "main" and the others by their reader,
with the differing words marked (<mark>): the main reading's at the `differ` spans, each other reading's where its
words differ from the main reading's (difflib over the words, computed at build). Nothing of it is saved unless the
owner presses Save text. Refused: fewer than two or more than three readings, a reading not NFC, a span outside the
first reading.
`desk named build --from-agree RUN --lines FILE` fills each listed line's card from an agreement run: suggested_text is
the run's kept text (none for a line the run left out), readings are its two reads' texts (the first read "main"), and
differ the spans where they differ in the first reading (agree.compare's).
(H3) `--lexicon NAME` (a registered lexicon): the main reading's Georgian words with a count under the floor are
marked on the card, "not in the dictionary" (text only).
(H4) `--hint-v V` names the hints' version: every save of the page records `hint_v` (null when the build named none);
an answers save also records `suggestion_used` (the saved text is the suggested text unchanged; false without a
suggestion) and `edited` (the owner typed in the field). The ledger keeps these fields.
"""
import hashlib
import json

import pytest

from test_named_desk import _desk, _run, real_mix  # noqa: F401  (the sample shaped like the real desk)
from test_named_desk_tool import page_of  # noqa: F401  (the built page in the headless browser)
from test_word_rule_language_lexicon import LEXICON, LICENCE, SOURCE, _tsv, g

HINTS = pytest.mark.xfail(strict=True, reason="tests-first: named-desk hints (2026-12-03)")

MAIN, OTHER = g("deda mamas Wavida"), g("deda mamis Wavida")
DIFFER = [[5, 10]]                                                       # "mamas"


def _lines(real_mix, tmp_path, **changes):
    """One cut-fix card for the unread docA/p1/l03 with a suggestion and two readings."""
    item = {"line": real_mix["ids"]["docA/p1/l03"], "card": "cut fix", "reason": "made-up: hints",
            "suggested_text": MAIN, "readings": [{"reader": "reader-1", "text": MAIN},
                                                 {"reader": "reader-2", "text": OTHER}], "differ": DIFFER, **changes}
    path = tmp_path / "hints.json"
    path.write_text(json.dumps({"cards": [item]}, ensure_ascii=False), encoding="utf-8")
    return path


def _build(sample_setup, capsys, lines, *extra, name="h1"):
    return _run(capsys, "desk", "named", "build", "--lines", str(lines), "--name", name, *extra,
                "--config", str(sample_setup["config"]))


def _card(sample_setup, real_mix, name="h1"):
    folder, record = _desk(sample_setup, name)
    return folder, record, record["cards"][f"named/{real_mix['ids']['docA/p1/l03']}"]


def _register_lexicon(sample_setup):
    config = sample_setup["config"]
    config.write_text(config.read_text(encoding="utf-8").replace("[inputs]\n", '[inputs]\n"lexicons" = ["read"]\n', 1),
                      encoding="utf-8")
    folder = sample_setup["data_root"] / "lexicons"
    folder.mkdir()
    data = _tsv(LEXICON)
    (folder / "made_up_words.tsv").write_bytes(data)
    words = sample_setup["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "lexicon-words.txt").write_text("made-up: use this word list\n", encoding="utf-8")
    (sample_setup["records_root"] / "lexicons.toml").write_text(
        f'[lexicons."made-up-words"]\nfile = "made_up_words.tsv"\nsha256 = "{hashlib.sha256(data).hexdigest()}"\n'
        f'licence = "{LICENCE}"\nsource = "{SOURCE}"\n', encoding="utf-8")


# --- (H1) readings and their differing places -------------------------------------------------------------------------

@HINTS
def test_a_card_keeps_its_readings_and_marks_each_ones_differing_words(sample_setup, real_mix, tmp_path, capsys):
    """desk: One card per line, one mechanic per kind of card"""
    code, out = _build(sample_setup, capsys, _lines(real_mix, tmp_path))
    assert code == 0, out
    _, _, card = _card(sample_setup, real_mix)
    assert [r["reader"] for r in card["readings"]] == ["reader-1", "reader-2"]
    assert [r["label"] for r in card["readings"]] == ["main", "reader-2"]
    assert card["readings"][0]["marks"] == DIFFER
    assert card["readings"][1]["marks"] == [[5, 10]]                       # its own "mamis"


@HINTS
def test_the_page_shows_the_readings_marked_and_saves_nothing_until_save_text(sample_setup, real_mix, tmp_path,
                                                                             capsys, page_of):
    """desk: The page is rewritten last, with render tests"""
    assert _build(sample_setup, capsys, _lines(real_mix, tmp_path))[0] == 0
    folder, _, card = _card(sample_setup, real_mix)
    page = page_of(folder)
    shown = page.card(card["id"])
    assert shown.locator('input[name="text"]').input_value() == MAIN
    readings = shown.locator("p.reading")
    assert readings.count() == 2
    assert readings.nth(0).locator(".reader").inner_text() == "main"
    assert readings.nth(1).locator(".reader").inner_text() == "reader-2"
    assert readings.nth(0).locator("mark").all_inner_texts() == [g("mamas")]
    assert readings.nth(1).locator("mark").all_inner_texts() == [g("mamis")]
    assert page.saves() == []


@HINTS
@pytest.mark.parametrize("changes, message", [
    ({"readings": [{"reader": "reader-1", "text": MAIN}]}, "{line}: readings: give two or three"),
    ({"readings": [{"reader": "r", "text": "cafe\u0301"}, {"reader": "s", "text": MAIN}]},
     "{line}: reading r is not NFC"),
    ({"differ": [[5, 99]]}, "{line}: differ span [5, 99] is outside the first reading"),
])
def test_readings_out_of_shape_are_refused(sample_setup, real_mix, tmp_path, capsys, changes, message):
    """desk: One card per line, one mechanic per kind of card"""
    code, out = _build(sample_setup, capsys, _lines(real_mix, tmp_path, **changes))
    assert code == 2 and message.format(line=real_mix["ids"]["docA/p1/l03"]) in out, out
    assert not (sample_setup["output_root"] / "desk-named" / "h1").exists()


@HINTS
def test_a_desk_is_filled_from_an_agreement_run(sample_setup, real_mix, tmp_path, capsys):
    """desk: The desk is built by rule from the catalogue"""
    from ghtr import catalogue

    ids = real_mix["ids"]
    lines = catalogue.read_build(sample_setup["output_root"] / "catalogue" / real_mix["run"]).lines
    texts = {"docA/p1/l03": (g("deda mama"), g("deda mama")), "docB/p1/l01": (MAIN, OTHER)}
    for name, column in (("A", 0), ("B", 1)):
        folder = sample_setup["output_root"] / "reads" / name
        folder.mkdir(parents=True)
        (folder / "read.json").write_text(json.dumps({"kind": "named lines", "catalogue_build": real_mix["run"]}),
                                          encoding="utf-8")
        (folder / "reads.jsonl").write_text("".join(json.dumps({
            "line_id": ids[label], "label": label, "cut": lines[ids[label]]["current_cut"], "text": pair[column]},
            ensure_ascii=False) + "\n" for label, pair in texts.items()), encoding="utf-8")
    assert _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "ag",
                "--config", str(sample_setup["config"]))[0] == 0               # exact: l03 kept, l01 left out
    listed = tmp_path / "from_agree.json"
    listed.write_text(json.dumps({"cards": [{"line": ids[label], "card": "cut fix", "reason": "made-up: agreement"}
                                            for label in texts]}), encoding="utf-8")
    code, out = _build(sample_setup, capsys, listed, "--from-agree", "ag", name="fa")
    assert code == 0, out
    _, record = _desk(sample_setup, "fa")
    kept, left = record["cards"][f"named/{ids['docA/p1/l03']}"], record["cards"][f"named/{ids['docB/p1/l01']}"]
    assert kept["suggested_text"] == g("deda mama") and kept["differ"] == []
    assert [r["text"] for r in kept["readings"]] == [g("deda mama"), g("deda mama")]
    assert "suggested_text" not in left
    assert [r["text"] for r in left["readings"]] == [MAIN, OTHER] and left["differ"] == DIFFER
    assert [r["reader"] for r in left["readings"]] == ["A", "B"]


# --- (H3) words not in the dictionary --------------------------------------------------------------------------------

@HINTS
def test_words_of_the_main_reading_not_in_the_lexicon_are_marked(sample_setup, real_mix, tmp_path, capsys, page_of):
    """desk: One card per line, one mechanic per kind of card"""
    _register_lexicon(sample_setup)
    code, out = _build(sample_setup, capsys, _lines(real_mix, tmp_path), "--lexicon", "made-up-words")
    assert code == 0, out
    folder, _, card = _card(sample_setup, real_mix)
    assert card["not_in_dictionary"] == [[5, 10], [11, 17]]                 # "mamas", "Wavida"; "deda" is in it
    marked = page_of(folder).card(card["id"]).locator("mark.not-in-dictionary")
    assert marked.all_inner_texts() == [g("mamas"), g("Wavida")]
    assert marked.first.get_attribute("title") == "not in the dictionary"


# --- (H4) the hints' version and whether the suggestion was used ------------------------------------------------------

def _save_text(page, card, typed=None):
    if typed is not None:
        page.card(card["id"]).locator('input[name="text"]').fill(typed)
    page.button(card["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length >= 1")
    return page.saves()[-1]


@HINTS
@pytest.mark.parametrize("typed, used, edited", [(None, True, False), (g("deda mama Wavida"), False, True)])
def test_a_save_records_the_hints_version_and_whether_the_suggestion_was_used(sample_setup, real_mix, tmp_path,
                                                                             capsys, page_of, typed, used, edited):
    """desk: Every owner write is logged before it is current"""
    from conftest import add_saves

    from ghtr import ledger

    assert _build(sample_setup, capsys, _lines(real_mix, tmp_path), "--hint-v", "h4")[0] == 0
    folder, record, card = _card(sample_setup, real_mix)
    assert record["hint_v"] == "h4"
    save = _save_text(page_of(folder), card, typed)
    assert (save["fields"]["hint_v"], save["fields"]["suggestion_used"], save["fields"]["edited"]) == ("h4", used,
                                                                                                        edited)
    add_saves(sample_setup["data_root"], real_mix["home"], save["collection"], [(save["key"], save["at"],
                                                                                save["fields"])], "hint_saves")
    stored = [r for r in ledger.read(real_mix["home"]) if r["key"] == save["key"]][-1]
    assert (stored["fields"]["hint_v"], stored["fields"]["suggestion_used"]) == ("h4", used)   # the ledger keeps them


@HINTS
def test_a_desk_built_without_a_hints_version_records_none(sample_setup, real_mix, tmp_path, capsys, page_of):
    """desk: Every owner write is logged before it is current"""
    assert _build(sample_setup, capsys, _lines(real_mix, tmp_path, suggested_text=None, readings=None,
                                               differ=None))[0] == 0
    folder, _, card = _card(sample_setup, real_mix)
    save = _save_text(page_of(folder), card, g("deda"))
    assert save["fields"]["hint_v"] is None and save["fields"]["suggestion_used"] is False
