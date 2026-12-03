"""A named read in parts, and the suggested text on the named desk (2026-12-03).

(A) `ghtr read --lines` goes on past a line whose picture cannot be made (here: its page is missing from the page
store): that line is written to reads.jsonl as {"line_id", "label", "cut", "text": null, "not_read": <why>}, and
read.json counts "read" and "not read"; the other lines are read as before. A read where no line could be pictured is
refused (exit 2) and writes nothing.
(B) A named read goes in parts of `reading.PART_SIZE` lines (stated in read.json as "part_size"): a part's pictures are
made, read, and appended to reads.jsonl before the next part's pictures are made (at most one part's pictures held),
with a progress line per part ("part k of n"). read.json is written before the first part is read (state "reading")
and completed at the end (state "complete", the counts); a read that stops after part k keeps parts 1..k in
reads.jsonl and says state "stopped", complete false; its name stays used, and the rest is read under a new name.
(C) The named desk: a cut-fix item of the lines file may carry "suggested_text" (NFC, refused otherwise; refused on a
choice card). The card shows it in its text field, while the card record keeps it apart ("suggested_text") and "text"
stays the line's own (null for an unread line). Opening the page saves nothing; "Save text" saves one "answers"
record {text, cut} under named/<line id>, and that save, synced through the ledger, is the line's owner text on that
cut at the next catalogue build.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from test_named_desk import _desk, real_mix  # noqa: F401  (the sample shaped like the real desk)
from test_named_desk_tool import page_of  # noqa: F401  (the built page in the headless browser)
from test_read_lines_agree import _run, taller_reader  # noqa: F401  (run m1, the V2/2 model, and its catalogue)

FIVE = ["docA/p1/l01", "docA/p1/l02", "docA/p1/l03", "docA/p1/l05", "docB/p1/l01"]


def _lines_file(m, tmp_path, labels, name="named.txt"):
    path = tmp_path / name
    path.write_text("".join(m["ids"][label] + "\n" for label in labels), encoding="utf-8")
    return path


def _read_rows(folder):
    path = folder / "reads.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def _missing_page(m, label):
    """Take the line's page out of the page store (a page the store lost, or never got)."""
    from ghtr.pages_layout import page_store

    page = m["cat"].lines[m["ids"][label]]["page_names"][0]
    (page_store(m["cfg"]) / page).unlink()
    return page


# --- (A) a line whose picture cannot be made ------------------------------------------------------------------------

def test_a_line_whose_picture_cannot_be_made_is_written_not_read_and_the_rest_are_read(sample_setup, taller_reader,
                                                                                     tmp_path, capsys):
    """reading: Reads say how they were made"""
    m = taller_reader
    page = _missing_page(m, "docB/p1/l01")
    labels = ["docA/p1/l01", "docB/p1/l01", "docA/p1/l02"]
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, labels)), "--name", "rA",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder = sample_setup["output_root"] / "reads" / "rA"
    rows = _read_rows(folder)
    assert [r["label"] for r in rows] == labels
    missing = rows[1]
    line = m["cat"].lines[m["ids"]["docB/p1/l01"]]
    assert {k: missing[k] for k in ("line_id", "label", "cut", "text")} == {
        "line_id": line["id"], "label": "docB/p1/l01", "cut": line["current_cut"], "text": None}
    # corrected 2026-12-03 (research: named causes only, each in its own words); before: the page's name in it
    assert missing["not_read"] == f"page file missing: {page}"
    assert all(isinstance(r["text"], str) and "not_read" not in r for r in (rows[0], rows[2]))
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    assert record["counts"] == {"read": 2, "not read": 1} and record["lines"] == 3


def test_a_read_where_no_line_could_be_pictured_is_refused(sample_setup, taller_reader, tmp_path, capsys):
    """reading: Reads say how they were made"""
    m = taller_reader
    _missing_page(m, "docB/p1/l01")
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, ["docB/p1/l01"])),
                     "--name", "rN", "--config", str(sample_setup["config"]))
    assert code == 2 and "no line could be pictured" in out, out
    assert not (sample_setup["output_root"] / "reads" / "rN").exists()


def _empty_outline(m, label):
    """Give the line's current cut an outline with no area in the latest catalogue build (a cut collapsed to a point)."""
    folder = sorted((m["cfg"].output_root / "catalogue").iterdir())[-1]
    path = folder / "catalogue.jsonl"
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    for line in lines:
        if line["label"] == label:
            for cut in line["cuts"]:
                if cut["cut"] == line["current_cut"]:
                    cut["outline"] = [[100, 100], [100, 100], [100, 100], [100, 100]]
            line["baseline"] = None
    path.write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in lines), encoding="utf-8")


def test_an_outline_with_no_area_is_written_not_read_in_its_own_words(sample_setup, taller_reader, tmp_path, capsys):
    """reading: Reads say how they were made

    Added 2026-12-03 (research): the second named cause, a picture error (here an outline with no area), beside a
    missing page file; each cause in its own words."""
    m = taller_reader
    page = _missing_page(m, "docB/p1/l01")
    _empty_outline(m, "docA/p1/l05")
    labels = ["docA/p1/l01", "docA/p1/l05", "docB/p1/l01"]
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, labels)), "--name", "rE",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder = sample_setup["output_root"] / "reads" / "rE"
    rows = {r["label"]: r for r in _read_rows(folder)}
    assert rows["docA/p1/l05"]["not_read"].startswith("picture cannot be made: an empty outline")
    assert rows["docA/p1/l05"]["text"] is None
    assert rows["docB/p1/l01"]["not_read"] == f"page file missing: {page}"
    assert isinstance(rows["docA/p1/l01"]["text"], str)
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    assert record["counts"] == {"read": 1, "not read": 2}


@pytest.mark.xfail(strict=True, reason="tests-first: frozen lines in a named read; a named pre-flight (2026-12-03)")
def test_any_other_error_stops_the_read_and_marks_it_stopped(sample_setup, taller_reader, tmp_path, capsys,
                                                              monkeypatch):
    """reading: Reads say how they were made

    Added 2026-12-03 (research): no catch-all; an error of another kind while making a picture (a planted ValueError
    from the set build's row maker on the fourth line) stops the read.
    corrected 2026-12-03 (release 10, research: a pre-flight makes every line's picture before the first model read
    and names every line it cannot make; the read stops with that list, exit 2, nothing written); before: the read
    stopped in part 2, read.json "stopped", part 1 kept."""
    from ghtr import reading, real_rows

    m = taller_reader
    monkeypatch.setattr(reading, "PART_SIZE", 2)
    monkeypatch.setattr(reading, "BATCHES_PER_PART", 1)    # corrected 2026-12-03 (release 8): parts of 2 lines
    real_make_row = real_rows.make_row

    def make_row(line, *args, **kwargs):
        # corrected 2026-12-03: the planted line must go through make_row (owner text); before: FIVE[2], docA/p1/l03,
        # which has no text and goes through make_machine_row
        if line["label"] == FIVE[3]:
            raise ValueError("made-up: an unrelated error")
        return real_make_row(line, *args, **kwargs)

    monkeypatch.setattr(real_rows, "make_row", make_row)
    # corrected 2026-12-03 (release 7: a part is PART_SIZE rounded up to the batch): --batch 2 keeps
    # parts of 2; before: no --batch
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, FIVE)), "--name", "rV",
                     "--batch", "2",
                     "--config", str(sample_setup["config"]))
    assert code == 2 and f"{FIVE[3]}: cannot make its picture: made-up: an unrelated error" in out, out
    assert not (sample_setup["output_root"] / "reads" / "rV").exists()


# --- (B) in parts ---------------------------------------------------------------------------------------------------

def _watch(monkeypatch, folder, stop_at=None):
    """Record the order of picture making and model reads, and at each read what is already on disk; the model's read
    raises at part `stop_at`."""
    from ghtr import loader, models

    events, seen_at_read = [], []
    real_picture, real_load = loader.picture_of_bytes, models.load

    def picture(data, row):
        events.append("picture")
        return real_picture(data, row)

    def load(path, *args, **kwargs):
        model = real_load(path, *args, **kwargs)
        real_read = model.read

        def read(pictures):
            events.append(f"read {len(pictures)}")
            record = json.loads((folder / "read.json").read_text(encoding="utf-8")) if (folder / "read.json").is_file() \
                else None
            seen_at_read.append((record and record.get("state"), len(_read_rows(folder))))
            if stop_at is not None and len(seen_at_read) == stop_at:
                raise RuntimeError("made-up: the device stopped")
            return real_read(pictures)

        model.read = read
        return model

    monkeypatch.setattr(loader, "picture_of_bytes", picture)
    monkeypatch.setattr(models, "load", load)
    return events, seen_at_read


def test_a_named_read_goes_part_by_part_holding_one_parts_pictures(sample_setup, taller_reader, tmp_path, capsys,
                                                                  monkeypatch):
    """reading: Reads say how they were made"""
    from ghtr import reading

    m = taller_reader
    monkeypatch.setattr(reading, "PART_SIZE", 2)
    monkeypatch.setattr(reading, "BATCHES_PER_PART", 1)    # corrected 2026-12-03 (release 8): parts of 2 lines
    folder = sample_setup["output_root"] / "reads" / "rP"
    events, seen_at_read = _watch(monkeypatch, folder)
    # corrected 2026-12-03 (release 7: a part is PART_SIZE rounded up to the batch): --batch 2 keeps
    # parts of 2; before: no --batch
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, FIVE)), "--name", "rP",
                     "--batch", "2",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    assert events == ["picture", "picture", "read 2", "picture", "picture", "read 2", "picture", "read 1"]
    assert seen_at_read == [("reading", 0), ("reading", 2), ("reading", 4)]      # each part appended as it is read
    assert all(f"part {k} of 3" in out for k in (1, 2, 3)), out
    assert [r["label"] for r in _read_rows(folder)] == FIVE
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    assert (record["state"], record["complete"], record["part_size"], record["parts"]) == ("complete", True, 2, 3)
    assert record["counts"] == {"read": 5, "not read": 0}


def test_a_stopped_read_keeps_its_parts_and_its_name_and_the_rest_is_read_under_a_new_name(
        sample_setup, taller_reader, tmp_path, capsys, monkeypatch):
    """reading: Reads say how they were made"""
    from ghtr import reading

    m = taller_reader
    monkeypatch.setattr(reading, "PART_SIZE", 2)
    monkeypatch.setattr(reading, "BATCHES_PER_PART", 1)    # corrected 2026-12-03 (release 8): parts of 2 lines
    folder = sample_setup["output_root"] / "reads" / "rS"
    _watch(monkeypatch, folder, stop_at=2)                                        # part 2 stops
    lines = _lines_file(m, tmp_path, FIVE)
    # corrected 2026-12-03 (release 7: a part is PART_SIZE rounded up to the batch): --batch 2 keeps
    # parts of 2; before: no --batch
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(lines), "--name", "rS", "--batch", "2",
                     "--config", str(sample_setup["config"]))
    assert code == 2 and "rS: stopped after part 1 of 3" in out, out
    assert [r["label"] for r in _read_rows(folder)] == FIVE[:2]                   # part 1 kept
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    assert (record["state"], record["complete"], record["counts"]) == ("stopped", False, {"read": 2, "not read": 0})
    monkeypatch.undo()
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(lines), "--name", "rS",
                     "--config", str(sample_setup["config"]))
    assert code == 2 and "run name already used: reads/rS" in out, out           # never rewritten
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, FIVE[2:], "rest.txt")),
                     "--name", "rS2", "--config", str(sample_setup["config"]))
    assert code == 0, out
    assert [r["label"] for r in _read_rows(sample_setup["output_root"] / "reads" / "rS2")] == FIVE[2:]


# --- (C) the suggested text on the named desk ---------------------------------------------------------------------

SUGGESTED = "made-up suggested words"


def _with_suggestions(real_mix, tmp_path, extra=(), **changes):
    """The fixture's lines file plus a cut fix for the unread docA/p1/l03 with a suggested text, and a suggested text
    on docA/p1/l01's cut fix; `changes` replaces fields of the l03 item."""
    ids = real_mix["ids"]
    cards = [dict(c) for c in real_mix["cards"]]
    next(c for c in cards if c["line"] == ids["docA/p1/l01"])["suggested_text"] = "made-up other words"
    cards.append({"line": ids["docA/p1/l03"], "card": "cut fix", "reason": "made-up: an unread line",
                  "suggested_text": SUGGESTED, **changes})
    cards += list(extra)
    path = tmp_path / "suggested.json"
    path.write_text(json.dumps({"cards": cards}, ensure_ascii=False), encoding="utf-8")
    return path


def _build(sample_setup, capsys, lines, name="s1"):
    return _run(capsys, "desk", "named", "build", "--lines", str(lines), "--name", name,
                "--config", str(sample_setup["config"]))


def test_a_suggested_text_rides_on_the_card_apart_from_the_lines_own_text(sample_setup, real_mix, tmp_path, capsys):
    """desk: The agents never type a reading of handwriting into a label"""
    code, out = _build(sample_setup, capsys, _with_suggestions(real_mix, tmp_path))
    assert code == 0, out
    _, record = _desk(sample_setup, "s1")
    by_line = {c["line_id"]: c for c in record["cards"].values()}
    unread, read = by_line[real_mix["ids"]["docA/p1/l03"]], by_line[real_mix["ids"]["docA/p1/l01"]]
    assert (unread["suggested_text"], unread["text"]) == (SUGGESTED, None)
    assert read["suggested_text"] == "made-up other words" and read["text"] not in (None, "made-up other words")
    assert all("suggested_text" not in c for c in record["cards"].values()
               if c["line_id"] not in (unread["line_id"], read["line_id"]))


@pytest.mark.parametrize("change, message", [
    ({"suggested_text": "cafe\u0301"}, "{line}: suggested_text is not NFC"),
    ({"card": "choice", "question": "turned line"}, "{line}: a suggested text goes on a cut fix card only"),
])
def test_a_suggested_text_not_nfc_or_on_a_choice_card_is_refused(sample_setup, real_mix, tmp_path, capsys, change,
                                                                  message):
    """desk: One card per line, one mechanic per kind of card"""
    code, out = _build(sample_setup, capsys, _with_suggestions(real_mix, tmp_path, **change))
    assert code == 2 and message.format(line=real_mix["ids"]["docA/p1/l03"]) in out, out
    assert not (sample_setup["output_root"] / "desk-named" / "s1").exists()


def test_the_page_shows_the_suggestion_saves_nothing_on_opening_and_saves_the_text_on_save_text(
        sample_setup, real_mix, tmp_path, capsys, page_of):
    """desk: The page is rewritten last, with render tests

    The text field holds the suggestion; the card's own text line still says there is no text; opening the page saves
    nothing; "Save text" saves one answers record {text, cut} under named/<line id>."""
    assert _build(sample_setup, capsys, _with_suggestions(real_mix, tmp_path))[0] == 0
    folder, record = _desk(sample_setup, "s1")
    line_id = real_mix["ids"]["docA/p1/l03"]
    card = record["cards"][f"named/{line_id}"]
    page = page_of(folder)
    shown = page.card(card["id"])
    assert shown.locator('input[name="text"]').input_value() == SUGGESTED
    assert shown.locator("p.text").inner_text() == "no text yet"
    assert page.saves() == []                                                     # opening saves nothing
    page.button(card["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    # corrected 2026-12-03 (research: the save carries the suggestion it was shown); before: {text, cut} only
    # corrected 2026-12-03 (the hints: every save also records hint_v; a text save suggestion_used and edited);
    # before: exactly these three fields
    assert (save["collection"], save["key"]) == ("answers", f"named/{line_id}")
    assert {k: save["fields"][k] for k in ("text", "cut", "suggested_text")} == {
        "text": SUGGESTED, "cut": card["cut"], "suggested_text": SUGGESTED}
    plain = record["cards"][f"named/{real_mix['ids']['docB/p1/l01']}"]           # a cut fix with no suggestion
    page.button(plain["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length === 2")
    assert "suggested_text" not in page.saves()[1]["fields"]


@pytest.mark.parametrize("typed", [None, "made-up owner words"], ids=["as suggested", "edited"])
def test_a_text_saved_from_the_page_is_the_lines_owner_text_on_that_cut_at_the_next_build(
        sample_setup, real_mix, tmp_path, capsys, page_of, typed):
    """catalogue: Every piece of owner work is accounted for

    End to end: the page's own save record, synced through the ledger as a desk export, is the unread line's owner text
    on the cut it was saved on at the next catalogue build (the texts' attach path), and is applied, not listed.
    Added 2026-12-03 (research): the save carries the suggestion it was shown; the catalogue takes fields.text (as
    suggested, or as the owner edited it) and ignores suggested_text."""
    from conftest import add_saves, stamp_for

    from ghtr import catalogue

    assert _build(sample_setup, capsys, _with_suggestions(real_mix, tmp_path))[0] == 0
    folder, record = _desk(sample_setup, "s1")
    line_id = real_mix["ids"]["docA/p1/l03"]
    card = record["cards"][f"named/{line_id}"]
    page = page_of(folder)
    if typed:
        page.card(card["id"]).locator('input[name="text"]').fill(typed)
    page.button(card["id"], "Save text").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    assert save["fields"]["suggested_text"] == SUGGESTED
    add_saves(sample_setup["data_root"], real_mix["home"], save["collection"],
              [(save["key"], save["at"], save["fields"])], "page_saves")
    now = datetime.now(timezone.utc) + timedelta(minutes=1)
    (tmp_path / "again").mkdir()
    cat = catalogue.build(real_mix["cfg"], real_mix["home"], stamp_for(real_mix["home"], tmp_path / "again", now), now)
    line, owner = cat.lines[line_id], typed or SUGGESTED
    assert line["text"] == owner and line["current_cut"] == card["cut"]
    assert [(t["text"], t["cut"]) for t in line["texts"]] == [(owner, card["cut"])]
    assert all("suggested_text" not in t for t in line["texts"])
    assert not [x for x in cat.accounting["answer"]["not_applied"] if x["key"] == f"named/{line_id}"]
