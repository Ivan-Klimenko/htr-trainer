"""The language check on hints, and a Waiting / Done switch (change desk-langcheck-done, release 39; the owner,
2026-12-13: "We had some procedure for the hints - checking them with language models and proposing the corrections and
the corrected phrase meaning, could we do the same? Also could we organize done cards the same way as waiting for the
labeling", and to the proposal: "let "use proposed" be the button, and let it looks the way you described").

The assets (lexicon, character model, confusion table) are server-only; these tests use made-up Latin words for the
logic and made-up Georgian strings written as escapes (never real archive text). The old project's character model is
re-created here from its own code (a pickle of its class), so the conversion is tested on the real shape.
"""
import hashlib
import json
import math
import pickle
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone

import pytest

from test_desk_organize import _open_page, _visible_cards
from test_desk_production import _desk, made_live  # noqa: F401
from test_full_desk_page import _built, _cards, _hints, _synced, live  # noqa: F401

WORDS = "2026-12-13-desk-langcheck-done"
LICENCE = "made-up: a licence line for a made-up word list"
LEXICON = {"planted": 50, "reading": 100, "another": 3, "plauted": 40, "xmyrn": 10, "xmym": 10, "known": 7}
TABLE = {"built": "made-up", "letters": [{"written": "n", "read": "m", "count": 6, "examples": []},
                                         {"written": "e", "read": "a", "count": 2, "examples": []}],
         "blocks": [{"written": "m", "read": "rn", "count": 4, "examples": []}]}
TEXT = ["plamted reading", "planted reading", "Zviadauri reading", "\u2047 12 ,", "xrnyrn known", "another reading"]
# made-up Georgian strings, made from code points (the guard allows no unlisted Georgian text in the repository)
AN = chr(0x10D0)                                                     # the first Mkhedruli letter
LETTERS = "".join(chr(0x10D0 + i) for i in range(6))
PROPOSED = LETTERS[:3] + " " + LETTERS[3:] + ", " + chr(0x2047)
MEANING = "made-up: a meaning in English"
BLOCK_FROM = 'const lc = langcheckBlock(card, inputs, ctx);'
ORDER_FROM = "queue.sort(newestFirst);"


# --- The old project's character model: its class name and attributes (scripts/119), to make a pickle of its shape ---

BOS = "\x02"


class CharLM:
    """Pickled as the old script did (its module __main__): order, tables, vocab and V as plain containers."""


def _old_model(lines, order):
    model = CharLM()
    seen = [defaultdict(Counter) for _ in range(order)]
    chars = set()
    for line in lines:
        padded = BOS * (order - 1) + line + "\n"
        for at in range(order - 1, len(padded)):
            chars.add(padded[at])
            for k in range(order):
                seen[k][padded[at - k:at]][padded[at]] += 1
    model.order, model.vocab, model.V = order, chars, len(chars) + 1
    model.tables = [{ctx: (dict(nxt), sum(nxt.values()), len(nxt)) for ctx, nxt in level.items()} for level in seen]
    return model


def _witten_bell(model, text):
    """The old score written out: interpolated Witten-Bell from the uniform up, the natural log of the whole line."""
    padded = BOS * (model.order - 1) + " ".join(unicodedata.normalize("NFC", text).split()) + "\n"
    total = 0.0
    for at in range(model.order - 1, len(padded)):
        p = 1 / model.V
        for k in range(model.order):
            row = model.tables[k].get(padded[at - k:at])
            if row:
                nxt, n, types = row
                p = (nxt.get(padded[at], 0) + types * p) / (n + types)
        total += math.log(p)
    return total


def _as_main(monkeypatch):
    monkeypatch.setattr(CharLM, "__module__", "__main__")
    monkeypatch.setattr(sys.modules["__main__"], "CharLM", CharLM, raising=False)


def _old_pickle(path, monkeypatch, order=4):
    """A pickle as scripts/119 wrote it: the class pickled from the script run as __main__."""
    model = _old_model(["planted reading", "another reading here", "the planted words are read", "reading planted"],
                       order)
    _as_main(monkeypatch)
    path.write_bytes(pickle.dumps(model, protocol=pickle.HIGHEST_PROTOCOL))
    return model


class _Other:
    def __reduce__(self):
        return (print, ("a global the conversion must refuse",))


# --- The assets, registered -------------------------------------------------------------------------------------------

def _inputs(live):
    config = live["cfg"].path
    text = config.read_text(encoding="utf-8")
    if '"lexicons"' not in text:
        config.write_text(text.replace("[inputs]\n", '[inputs]\n"lexicons" = ["read"]\n', 1), encoding="utf-8")
    words = live["records"] / "owner_words" / f"{WORDS}.txt"
    words.write_text("made-up: the owner's yes to the language check\n", encoding="utf-8")
    from ghtr.config import load
    live["cfg"] = load(config)                     # the configuration as read after the input was added


def _register(live, capsys, kind, name, path):
    _inputs(live)
    return _desk(live, capsys, "asset", "register", "--kind", kind, "--name", name, "--file", str(path),
                 "--licence", LICENCE, "--owner-words", WORDS)


def _assets(live, capsys, monkeypatch):
    """The three assets registered (lex1, lm1, conf1) through the commands, as the server will."""
    tmp = live["tmp"]
    (tmp / "words.tsv").write_text("".join(f"{w}\t{c}\n" for w, c in LEXICON.items()), encoding="utf-8")
    (tmp / "table.json").write_text(json.dumps(TABLE), encoding="utf-8")
    old = _old_pickle(tmp / "char.pkl", monkeypatch)
    code, out = _desk(live, capsys, "asset", "lm-convert", "--pickle", str(tmp / "char.pkl"),
                      "--out", str(tmp / "char.sqlite"))
    assert code == 0, out
    for kind, name, path in (("lexicon", "lex1", tmp / "words.tsv"), ("lm", "lm1", tmp / "char.sqlite"),
                             ("confusions", "conf1", tmp / "table.json")):
        code, out = _register(live, capsys, kind, name, path)
        assert code == 0, out
    return old


def _hints_texts(live, name, texts, first=()):
    """The hints set `name` rewritten so its lines read `texts` in turn, the lines `first` first (the round's: on the
    desk as open reading cards); the planted model reads one text."""
    path = live["out"] / "desk-hints" / name / "hints.json"
    hints = json.loads(path.read_text(encoding="utf-8"))
    ids = [i for i in first if i in hints] + sorted(set(hints) - set(first))
    for i, line_id in enumerate(ids):
        hints[line_id]["text"] = texts[i % len(texts)]
    path.write_text(json.dumps(hints, ensure_ascii=False, indent=1), encoding="utf-8")
    return {i: hints[i]["text"] for i in ids}


def _checked(live, capsys, monkeypatch, name="L1", hints="h1"):
    _assets(live, capsys, monkeypatch)
    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    _hints(live, capsys, "h2", "another reading", "e" * 64)
    rnd = [x["line"] for x in json.loads(live["round"].read_text(encoding="utf-8"))["cards"]]
    texts = _hints_texts(live, "h1", TEXT, rnd)
    assert [texts[i] for i in rnd[:4]] == TEXT[:4]               # the block's four cases are open reading cards
    code, out = _desk(live, capsys, "langcheck", "--hints", hints, "--variants", "h2", "--lexicon", "lex1", "--lm",
                      "lm1", "--confusions", "conf1", "--name", name)
    assert code == 0, out
    return json.loads((live["out"] / "desk-langcheck" / name / "langcheck.json").read_text(encoding="utf-8")), texts


def test_assets_register_once_with_sha256_licence_and_words(live, capsys, monkeypatch):
    """desk: Language assets are registered inputs, never pickles"""
    import tomllib

    from ghtr import langcheck, lexicon

    _assets(live, capsys, monkeypatch)
    words, record = lexicon.load(live["cfg"], "lex1")
    assert words == LEXICON and record["licence"] == LICENCE and record["source"] == f"owner_words:{WORDS}"
    listed = tomllib.loads((live["records"] / "language.toml").read_text(encoding="utf-8"))
    for kind, name, file in (("lm", "lm1", "char.sqlite"), ("confusions", "conf1", "table.json")):
        row = listed[kind][name]
        data = (live["data"] / "lexicons" / file).read_bytes()
        assert row["sha256"] == hashlib.sha256(data).hexdigest() and row["licence"] == LICENCE
        assert data == (live["tmp"] / file).read_bytes()
    assert listed["lm"]["lm1"]["converted_from"] == hashlib.sha256((live["tmp"] / "char.pkl").read_bytes()).hexdigest()
    channel, _ = langcheck.load_confusions(live["cfg"], "conf1")
    assert dict(channel["m"])["n"] == pytest.approx(math.log(6 / 7))
    again = _register(live, capsys, "lexicon", "lex1", live["tmp"] / "words.tsv")       # written once
    assert again[0] == 1 and "lex1" in again[1]
    (live["tmp"] / "bad.tsv").write_text("a word without a count\n", encoding="utf-8")
    code, out = _register(live, capsys, "lexicon", "lex2", live["tmp"] / "bad.tsv")     # checked before written
    assert code == 1 and "not word<TAB>count" in out and not (live["data"] / "lexicons" / "bad.tsv").exists()


def test_known_bad_a_changed_asset_is_refused(live, capsys, monkeypatch):
    """desk: Language assets are registered inputs, never pickles"""
    from ghtr import langcheck

    _assets(live, capsys, monkeypatch)
    path = live["data"] / "lexicons" / "table.json"
    path.write_text(json.dumps({**TABLE, "letters": TABLE["letters"][:1]}), encoding="utf-8")
    with pytest.raises(langcheck.LangcheckError, match="sha256"):
        langcheck.load_confusions(live["cfg"], "conf1")
    with pytest.raises(langcheck.LangcheckError, match="not listed"):
        langcheck.load_lm(live["cfg"], "lm-unknown")


def test_the_old_model_converts_to_a_plain_table_with_the_same_scores(live, capsys, monkeypatch):
    """desk: Language assets are registered inputs, never pickles"""
    import sqlite3

    from ghtr import langcheck

    old = _assets(live, capsys, monkeypatch)
    model, record = langcheck.load_lm(live["cfg"], "lm1")
    for text in ["planted reading", "an unseen line, with 12 marks ⁇", "  spaced   out  "]:
        assert model.logp(text) == pytest.approx(_witten_bell(old, text), rel=1e-9)
    meta = dict(sqlite3.connect(live["tmp"] / "char.sqlite").execute("select key, value from meta"))
    assert meta["order"] == "4" and int(meta["vocabulary"]) == old.V
    assert record["converted_from"] == meta["source_sha256"]


def test_known_bad_a_pickle_with_another_global_is_refused(live, capsys, monkeypatch):
    """desk: Language assets are registered inputs, never pickles"""
    lm = _old_model(["ab"], 2)
    lm.extra = _Other()
    _as_main(monkeypatch)
    path = live["tmp"] / "bad.pkl"
    path.write_bytes(pickle.dumps(lm, protocol=pickle.HIGHEST_PROTOCOL))
    code, out = _desk(live, capsys, "asset", "lm-convert", "--pickle", str(path), "--out", str(live["tmp"] / "o.sqlite"))
    assert code == 1 and "builtins.print" in out and not (live["tmp"] / "o.sqlite").exists()


# --- The language check -----------------------------------------------------------------------------------------------

def test_the_language_check_flags_words_and_finds_hidden_words(live, capsys, monkeypatch):
    """desk: The language check of a hints set"""
    check, texts = _checked(live, capsys, monkeypatch)
    assert set(check["lines"]) == set(texts)
    assert check["inputs"]["hints"]["name"] == "h1" and check["inputs"]["lexicon"]["name"] == "lex1"
    by_text = {}
    for line_id, row in check["lines"].items():
        assert row["hint"]["text"] == texts[line_id]
        by_text[row["hint"]["text"]] = row
    words = lambda t: {w["text"]: w for w in by_text[t]["hint"]["words"] if w["kind"] == "word"}   # noqa: E731
    assert {w: x["flag"] for w, x in words("planted reading").items()} == {"planted": "known", "reading": "known"}
    plamted = words("plamted reading")["plamted"]
    assert plamted["flag"] == "unknown" and plamted["count"] == 0
    assert [(c["word"], c["count"], c["swaps"]) for c in plamted["candidates"]] == [("planted", 50, ["m→n"])]
    assert words("another reading")["another"]["flag"] == "known"                # review 12: only unknown words
    assert words("another reading")["another"]["count"] == 3                      # the count kept in the file
    assert words("Zviadauri reading")["Zviadauri"]["flag"] == "unknown"                  # a name: never "wrong"
    assert words("Zviadauri reading")["Zviadauri"]["candidates"] == []
    assert all(isinstance(r["hint"]["lm_bits_per_char"], float) for r in check["lines"].values())
    differ = [r for r in check["lines"].values() if r["hint"]["text"] != "another reading"]
    assert all(r["variant"]["text"] == "another reading" for r in differ)               # the second reading, apart
    assert all("variant" not in r for r in check["lines"].values() if r["hint"]["text"] == "another reading")


def test_known_bad_a_candidate_out_of_the_channel_or_too_far(live, capsys, monkeypatch):
    """desk: The language check of a hints set"""
    check, _ = _checked(live, capsys, monkeypatch)
    row = next(r for r in check["lines"].values() if r["hint"]["text"] == "xrnyrn known")
    [word] = [w for w in row["hint"]["words"] if w["text"] == "xrnyrn"]
    got = [c["word"] for c in word["candidates"]]
    assert got == ["xmyrn"]                       # "xmym" is two swaps away but 4 edits; "plauted"-like: no swap
    plamted = next(w for r in check["lines"].values() for w in r["hint"]["words"] if w["text"] == "plamted")
    assert "plauted" not in [c["word"] for c in plamted["candidates"]]     # one edit, but not a swap the models make


def test_the_language_check_on_real_shaped_lines(live, capsys, monkeypatch):
    """desk: The language check of a hints set

    Real-shaped ids (<page sha>:<label>, one long): a round line with a hint, a second reading and a note; a line with a
    name-like unknown word; a line with no flag; the Done side with saves across tasks and sections."""
    from ghtr import desk, desk_production

    from test_desk_round_room import _off_scope, _round_file
    from test_real_shaped_ids import _real_shaped

    real = _real_shaped(live["catalogue"])
    last = desk_production.latest_catalogue(live["cfg"])[0]
    monkeypatch.setattr(desk_production, "latest_catalogue", lambda cfg: (last, real))
    _assets(live, capsys, monkeypatch)
    off = _off_scope(real)
    rnd = _round_file(live, "rreal", off)
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "rh", "--round", str(rnd))[0] == 0
    live["model"].text = "another reading"
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "rv", "--round", str(rnd))[0] == 0
    texts = _hints_texts(live, "rh", ["plamted reading", "Zviadauri reading", "planted reading"], off)
    code, out = _desk(live, capsys, "langcheck", "--hints", "rh", "--variants", "rv", "--lexicon", "lex1", "--lm",
                      "lm1", "--confusions", "conf1", "--name", "R1")
    assert code == 0, out
    check = json.loads((live["out"] / "desk-langcheck" / "R1" / "langcheck.json").read_text(encoding="utf-8"))
    assert set(check["lines"]) == set(texts) and any("/" in i.split(":", 1)[1] for i in check["lines"])
    noted, named, clean = off[:3]
    notes = _notes(live, [{"line": noted, "proposed": PROPOSED, "meaning": MEANING, "by": "Claude (made-up)"}])
    code, out = _desk(live, capsys, "build", "--hints", "rh", "--name", "d1", "--round", str(rnd), "--variants", "rv",
                      "--langcheck", "R1", "--notes", str(notes))
    assert code == 0, out
    folder = live["out"] / "desk" / "d1"
    data = _cards(folder)
    by_line = defaultdict(dict)
    for card in data["cards"]:
        if card.get("line_id"):
            by_line[card["line_id"]][card["role"]] = card
    assert by_line[noted]["answer"]["langcheck"]["proposed"] == PROPOSED and "choice" in by_line[noted]
    [word] = by_line[named]["answer"]["langcheck"]["flagged"]
    assert word["word"] == "Zviadauri" and word["flag"] == "unknown" and word["candidates"] == []
    assert by_line[clean]["answer"]["langcheck"]["flagged"] == []
    done = [c for c in data["cards"] if c["status"] in ("done", "check")]
    assert len({c["task"] for c in done}) >= 2 and len({c["section"] for c in done}) >= 2
    assert all(c["saved_at"] for c in done if c["task"] == "read")
    result = desk.render(folder)
    assert result["problems"] == [], result["problems"][:5]


# --- Notes, and the build ---------------------------------------------------------------------------------------------

def _notes(live, notes, name="notes.json"):
    path = live["tmp"] / name
    path.write_text(json.dumps({"notes": notes}, ensure_ascii=False), encoding="utf-8")
    return path


def _with_langcheck(live, capsys, monkeypatch, name="d1", notes=True):
    check, texts = _checked(live, capsys, monkeypatch)
    line = next(i for i, t in texts.items() if t == "plamted reading")
    args = ["build", "--hints", "h1", "--name", name, "--variants", "h2", "--round", str(live["round"]),
            "--langcheck", "L1"]
    if notes:
        args += ["--notes", str(_notes(live, [{"line": line, "proposed": PROPOSED, "meaning": MEANING,
                                                "by": "Claude (made-up)"}]))]
    code, out = _desk(live, capsys, *args)
    assert code == 0, out
    return live["out"] / "desk" / name, check, texts, line


def test_notes_are_checked_and_recorded(live, capsys, monkeypatch):
    """desk: Claude's notes on a line, an input file"""
    folder, check, texts, line = _with_langcheck(live, capsys, monkeypatch)
    build = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    assert build["inputs"]["langcheck"]["name"] == "L1"
    assert build["inputs"]["notes"] == hashlib.sha256((live["tmp"] / "notes.json").read_bytes()).hexdigest()
    good = {"line": line, "proposed": PROPOSED, "meaning": MEANING, "by": "Claude"}
    bad = [({**good, "line": "made-up:line"}, "not in the language check"), ({**good, "by": ""}, "no by"),
           ({**good, "proposed": AN + chr(0x301) + chr(0x323)}, "not NFC"), ({**good, "proposed": AN + " abc"}, "not Georgian"),
           ({**good, "meaning": " "}, "no meaning")]
    for i, (note, why) in enumerate(bad):
        code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", f"bad{i}", "--round", str(live["round"]),
                          "--langcheck", "L1", "--notes", str(_notes(live, [note], f"bad{i}.json")))
        assert code == 1 and why in out, (why, out)
        assert not (live["out"] / "desk" / f"bad{i}").exists()


def test_known_bad_a_language_check_of_other_hints(live, capsys, monkeypatch):
    """desk: Claude's notes on a line, an input file"""
    _checked(live, capsys, monkeypatch)
    _hints(live, capsys, "h3", "planted reading", "d" * 64)
    code, out = _desk(live, capsys, "build", "--hints", "h3", "--name", "d1", "--round", str(live["round"]),
                      "--langcheck", "L1")
    assert code == 1 and "L1" in out and "h1" in out and "h3" in out


# --- The block on the card --------------------------------------------------------------------------------------------

def _reading_card(data, line_id):
    return next(c for c in data["cards"] if c.get("line_id") == line_id and c["role"] == "answer")


def test_the_block_shows_flags_proposal_and_use_proposed_fills_the_box(live, capsys, monkeypatch):
    """desk: The language check block on the card"""
    from ghtr import desk

    folder, check, texts, line = _with_langcheck(live, capsys, monkeypatch)
    data = _cards(folder)
    card = _reading_card(data, line)
    clean = _reading_card(data, next(i for i, t in texts.items() if t == "planted reading"))
    name = _reading_card(data, next(i for i, t in texts.items() if t == "Zviadauri reading"))
    with _open_page(folder, "view=all") as page:
        sel = f'[data-card="{card["id"]}"]'
        text = page.inner_text(f"{sel} .langcheck")
        assert "Language check (text only, not the picture)" in text
        assert "plamted" in text and "not a known word" in text and "planted (50)" in text
        assert "✓ other words are known" in text and f"Proposed: {PROPOSED}" in text and f"Meaning: {MEANING}" in text
        assert page.inner_text(f'[data-card="{clean["id"]}"] .langcheck').strip().endswith("✓ every word is known")
        assert "Proposed" not in page.inner_text(f'[data-card="{name["id"]}"] .langcheck')
        assert "wrong" not in page.inner_text(f'[data-card="{name["id"]}"] .langcheck')
        assert "rare" not in page.inner_text("body")                              # review 12: never shown
        unread = _reading_card(data, next(i for i, t in texts.items() if t == TEXT[3]))
        assert page.inner_text(f'[data-card="{unread["id"]}"] .langcheck').strip().endswith("no word to check")
        page.click(f'{sel} button[data-label="Use proposed"]')
        assert page.input_value(f'{sel} input[name="text"]') == PROPOSED
        assert page.evaluate("window.__saves.length") == 0                       # nothing saved until Save text
        page.click(f'{sel} button[data-label="Save text"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
    assert save["fields"]["text"] == PROPOSED and save["fields"]["started_from"] == "proposed"
    assert desk.render(folder)["problems"] == []


def test_known_bad_a_card_without_its_language_check(live, capsys, monkeypatch):
    """desk: The language check block on the card"""
    from ghtr import desk

    folder, check, texts, line = _with_langcheck(live, capsys, monkeypatch)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert BLOCK_FROM in script
    (folder / "desk.js").write_text(script.replace(BLOCK_FROM, "const lc = null;"), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    card = _reading_card(_cards(folder), line)
    assert any(p.startswith(card["id"]) and "language check" in p for p in problems), problems[:5]


# --- started_from -----------------------------------------------------------------------------------------------------

def test_a_reading_save_says_which_text_it_started_from(live, capsys):
    """desk: Which text a reading save started from"""
    folder = _built(live, capsys)
    data = _cards(folder)
    prefilled = [c for c in data["cards"] if c["role"] == "answer" and c["status"] == "open"
                 and (c.get("prefill") or {}).get("source") == "machine"]
    assert len(prefilled) >= 2
    with _open_page(folder, "view=all") as page:
        first, second = (f'[data-card="{c["id"]}"]' for c in prefilled[:2])
        page.click(f'{first} button[data-label="Save text"]')
        page.fill(f'{second} input[name="text"]', "")
        page.type(f'{second} input[name="text"]', "my own reading")
        page.click(f'{second} button[data-label="Save text"]')
        page.wait_for_function("window.__saves.length === 2")
        saves = page.evaluate("window.__saves")
    assert [s["fields"]["started_from"] for s in saves] == ["hint", "typed"]
    assert saves[1]["fields"]["text"] == "my own reading"


def test_an_old_save_without_started_from_stays_valid(live, capsys):
    """desk: Which text a reading save started from"""
    from ghtr import desk_production, ledger

    folder = _built(live, capsys)
    data = _cards(folder)
    a, b = [c for c in data["cards"] if c["role"] == "answer" and c["status"] == "open"][:2]
    at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    old = {"key": f"{a['card']}/{a['about']}", "at": at, "kind": a["kind"], "collection": "answers",
           "fields": {"text": "an old reading", "cut": a["cut"]}}                          # as every save before 39
    new = {"key": f"{b['card']}/{b['about']}", "at": at, "kind": b["kind"], "collection": "answers",
           "fields": {"text": "a new reading", "cut": b["cut"], "started_from": "hint"}}
    dump = live["tmp"] / "dump.json"
    dump.write_text(json.dumps({"answers": [{"id": "1", "data": old}, {"id": "2", "data": new}],
                                "answers_log": [{"id": "3", "data": old}, {"id": "4", "data": new}]}), encoding="utf-8")
    code, out = _desk(live, capsys, "export-check", str(dump), "--out", str(live["tmp"] / "export.json"))
    assert code == 0, out
    added = _synced(live, live["tmp"] / "export.json")
    assert added
    ledger.check(live["records"] / "ledger")
    texts = {r["fields"].get("text") for r in ledger.read(live["records"] / "ledger")}
    assert {"an old reading", "a new reading"} <= texts
    catalogue = desk_production.latest_catalogue(live["cfg"])[1]
    assert catalogue.lines[a["line_id"]]["text"] == "an old reading"
    assert catalogue.lines[b["line_id"]]["text"] == "a new reading"
    code, out = _desk(live, capsys, "verify", str(live["tmp"] / "export.json"), "--desk", "d1")
    assert "not in the ledger" not in out and "unrouted" not in out, out


# --- Waiting / Done ---------------------------------------------------------------------------------------------------

def _side_counts(page):
    return {side: int(page.inner_text(f'#sides [data-side="{side}"] .n')) for side in ("waiting", "done")}


def _task_counts(page):
    return page.eval_on_selector_all("#home [data-task] .n", "els => Object.fromEntries(els.map(e => "
                                                             "[e.parentElement.dataset.task, Number(e.innerText)]))")


def test_the_switch_counts_each_side_and_the_address_keeps_it(live, capsys):
    """desk: Waiting and Done"""
    folder = _built(live, capsys)
    data = _cards(folder)
    done = [c for c in data["cards"] if c["status"] in ("done", "check")]
    waiting = [c for c in data["cards"] if c["status"] == "open"]
    assert done and waiting
    with _open_page(folder) as page:
        assert page.query_selector("#show-done") is None                   # "Show done" goes
        assert _side_counts(page) == {"waiting": len(waiting), "done": len(done)}
        page.click('#sides [data-side="done"]')
        assert "side=done" in page.evaluate("location.hash")
        per_task = Counter(c["task"] for c in done)
        assert {t: n for t, n in _task_counts(page).items() if t != "messages"} == \
            {t: per_task.get(t, 0) for t in _task_counts(page) if t != "messages"}
        page.reload()
        page.wait_for_function("window.__deskReady === true")
        assert page.get_attribute('#sides [data-side="done"]', "aria-pressed") == "true"
    with _open_page(folder, "view=done") as page:                          # the old address opens the Done side
        assert page.get_attribute('#sides [data-side="done"]', "aria-pressed") == "true"


def test_done_shows_newest_first_with_time_changes_and_edit(live, capsys):
    """desk: Waiting and Done"""
    folder = _built(live, capsys)
    data = _cards(folder)
    done = [c for c in data["cards"] if c["status"] in ("done", "check") and c["task"] == "read"]
    assert len({c.get("saved_at") for c in done}) >= 2 and all(c.get("saved_at") for c in done)
    want = [c["id"] for c in sorted(done, key=lambda c: c["saved_at"], reverse=True)]
    with _open_page(folder, "side=done&task=read&list=1") as page:
        assert _visible_cards(page) == want
        card = next(c for c in done if c.get("answer"))
        sel = f'[data-card="{card["id"]}"]'
        local = page.evaluate("at => new Date(at).toLocaleString()", card["saved_at"])
        assert local in page.inner_text(f"{sel} .done-view")
        assert card["answer"]["text"] in page.inner_text(f"{sel} .done-view")
        if (card.get("hint") or {}).get("text") and card["hint"]["text"] != card["answer"]["text"]:
            assert page.query_selector(f"{sel} .done-view mark") is not None       # the letters changed, marked
        assert not page.is_visible(f"{sel} form")
        page.click(f'{sel} button[data-label="Edit"]')
        assert page.is_visible(f'{sel} input[name="text"]')
        assert page.input_value(f'{sel} input[name="text"]') == card["answer"]["text"]


def test_edit_then_save_keeps_both_records(live, capsys):
    """desk: Waiting and Done"""
    from ghtr import ledger

    folder = _built(live, capsys)
    data = _cards(folder)
    card = next(c for c in data["cards"] if c["role"] == "answer" and c["status"] == "open" and c["task"] == "read")
    sel = f'[data-card="{card["id"]}"]'
    with _open_page(folder, "view=all") as page:
        page.fill(f'{sel} input[name="text"]', "first reading")
        page.click(f'{sel} button[data-label="Save text"]')
        page.wait_for_function("window.__saves.length === 1")
        page.evaluate("location.hash = 'side=done&task=read&list=1'")
        page.wait_for_function("document.getElementById('desk').dataset.side === 'done'")
        assert _visible_cards(page)[0] == card["id"]                        # the newest save first
        page.click(f'{sel} button[data-label="Edit"]')
        page.fill(f'{sel} input[name="text"]', "second reading")
        page.click(f'{sel} button[data-label="Save text"]')
        page.wait_for_function("window.__saves.length === 2")
        saves = page.evaluate("window.__saves")
        assert "second reading" in page.inner_text(f"{sel} .done-view")
    assert [s["fields"]["text"] for s in saves] == ["first reading", "second reading"]
    export = live["tmp"] / "edit.json"
    export.write_text(json.dumps({"exported_at": saves[-1]["at"], "collections": {"answers": saves}}), encoding="utf-8")
    ledger.sync(live["records"] / "ledger", export)
    held = [r["fields"]["text"] for r in ledger.read(live["records"] / "ledger") if r["key"] == saves[0]["key"]]
    assert "first reading" in held and "second reading" in held


def test_search_narrows_both_sides(live, capsys):
    """desk: Waiting and Done"""
    folder = _built(live, capsys)
    data = _cards(folder)
    target = next(c for c in data["cards"] if c["status"] == "open" and c["task"] == "read")
    done_target = next(c for c in data["cards"] if c["status"] == "done" and c["task"] == "read")
    with _open_page(folder) as page:
        page.fill("#search", target["line"])
        want = sum(1 for c in data["cards"] if c["status"] == "open" and c["task"] == "read"
                   and target["line"] in "\n".join(c.get(k) or "" for k in ("title", "line", "place")))
        assert _task_counts(page)["read"] == want and want >= 1
        page.click('#home [data-task="read"]')
        assert page.inner_text("#position") == f"1 of {want}"
        page.click("#back")
        page.click('#sides [data-side="done"]')
        page.fill("#search", done_target["line"])
        assert _task_counts(page)["read"] >= 1
        page.fill("#search", "no card holds this text")
        assert _task_counts(page)["read"] == 0


def test_known_bad_done_in_build_order(live, capsys):
    """desk: Waiting and Done"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert ORDER_FROM in script
    (folder / "desk.js").write_text(script.replace(ORDER_FROM, ""), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("Done") and "newer save" in p for p in problems), problems[:5]


# --- The second reader's findings (release 39 review, 2026-12-13) -------------------------------------------------------

class _NoModel:
    def bits_per_char(self, text):
        return 0.0


def test_empty_marks_and_digits_in_the_table_restore_letters():
    """desk: The language check of a hints set

    Review 1: the real table writes an empty side as "∅"; a dropped or added letter is restored, and a digit the
    models read for a letter too."""
    from ghtr import langcheck

    table = {"letters": [{"written": "a", "read": "\u2205", "count": 3}, {"written": "n", "read": "3", "count": 2}],
             "blocks": [{"written": "\u2205", "read": "x", "count": 2}]}
    swaps = langcheck.swaps_of(table)
    assert "" in swaps and dict(swaps[""])["a"] and dict(swaps["x"])[""]
    assert "\u2205" not in swaps and all(w != "\u2205" for v in swaps.values() for w, _ in v)
    words = {"planted": 50}
    for word, swap in (("plnted", "∅→a"), ("pla3ted", "3→n"), ("planxted", "x→∅")):
        [token] = langcheck.check_text(word, words, swaps, _NoModel())["words"]
        assert token["kind"] == "word" and token["flag"] == "unknown", word
        assert [(c["word"], c["swaps"]) for c in token["candidates"]] == [("planted", [swap])], word


def test_the_channel_is_fitted_from_owner_readings_of_training_lines(live, capsys, monkeypatch):
    """desk: Language assets are registered inputs, never pickles

    Review 1: `desk asset channel-build` fits the recognizer's swaps from the owner's saved readings of training and
    validation lines (never test lines) against the hints' readings, and registers the table with its pairs."""
    import tomllib

    from ghtr import desk_production, langcheck
    from ghtr.split import TEST_ROLES, TRAINING_ROLES, VALIDATION_ROLES

    _inputs(live)
    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    hints = json.loads((live["out"] / "desk-hints" / "h1" / "hints.json").read_text(encoding="utf-8"))
    last, built = desk_production.latest_catalogue(live["cfg"])
    lines = built.lines
    for line_id in [i for i, x in lines.items() if x["role"] in TEST_ROLES and i in hints]:
        lines[line_id] = {**lines[line_id], "text": "plauted reading"}      # a test line with a reading: never a pair
    monkeypatch.setattr(desk_production, "latest_catalogue", lambda cfg: (last, built))
    pairs = sorted(i for i, x in lines.items() if x["role"] in TRAINING_ROLES + VALIDATION_ROLES and x["text"]
                   and "\u2047" not in x["text"] and hints.get(i, {}).get("cut") == x["current_cut"])
    tests = [i for i, x in lines.items() if x["role"] in TEST_ROLES and x["text"] and i in hints]
    assert pairs and tests
    for line_id in pairs:                                    # each hint drops the reading's first letter
        hints[line_id]["text"] = lines[line_id]["text"][1:]
    (live["out"] / "desk-hints" / "h1" / "hints.json").write_text(json.dumps(hints, ensure_ascii=False),
                                                                encoding="utf-8")
    code, out = _desk(live, capsys, "asset", "channel-build", "--hints", "h1", "--name", "ch1", "--owner-words", WORDS)
    assert code == 0, out
    listed = tomllib.loads((live["records"] / "language.toml").read_text(encoding="utf-8"))["confusions"]["ch1"]
    assert listed["pairs"] == len(pairs) and sorted(listed["lines"]) == pairs and not set(tests) & set(listed["lines"])
    assert listed["made_from"]["name"] == "h1"
    swaps, record = langcheck.load_confusions(live["cfg"], "ch1")
    assert record["sha256"] == listed["sha256"] and set(swaps) == {""}               # a dropped letter: read as none
    table = json.loads((live["data"] / "lexicons" / listed["file"]).read_text(encoding="utf-8"))
    assert table["blocks"] == []
    assert Counter((r["written"], r["read"]) for r in table["letters"] for _ in range(r["count"])) == Counter(
        (lines[i]["text"][0], "") for i in pairs)                                   # empty sides kept, as ""


def test_a_note_with_markup_keeps_the_page(live, capsys, monkeypatch):
    """desk: Claude's notes on a line, an input file

    Review 2: every "<" in the page's embedded data is escaped; a note holding "<!--<script" leaves the page whole."""
    check, texts = _checked(live, capsys, monkeypatch)
    line = next(i for i, t in texts.items() if t == "plamted reading")
    meaning = "made-up: <!--<script> and </script> in a meaning"
    notes = _notes(live, [{"line": line, "proposed": PROPOSED, "meaning": meaning, "by": "Claude"}])
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d1", "--round", str(live["round"]),
                      "--langcheck", "L1", "--notes", str(notes))
    assert code == 0, out
    folder = live["out"] / "desk" / "d1"
    html = (folder / "index.html").read_text(encoding="utf-8")
    data = html.split('<script id="desk-data" type="application/json">', 1)[1].split("</script>", 1)[0]
    assert "<" not in data and "<!--<script" not in html
    with _open_page(folder, "view=all") as page:
        assert f"Meaning: {meaning}" in page.inner_text("body")


def test_notes_of_another_type_and_unread_pickles_are_refused_by_name(live, capsys, monkeypatch):
    """desk: Claude's notes on a line, an input file

    Review 3 and 4: a note field that is not a string, and a pickle that cannot be read, are refused by name."""
    check, texts = _checked(live, capsys, monkeypatch)
    line = next(iter(texts))
    good = {"line": line, "proposed": PROPOSED, "meaning": MEANING, "by": "Claude"}
    for i, field in enumerate(("line", "by", "meaning", "proposed")):
        note = {**good, field: ["not", "a", "string"]}
        code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", f"t{i}", "--round", str(live["round"]),
                          "--langcheck", "L1", "--notes", str(_notes(live, [note], f"t{i}.json")))
        assert code == 1 and f"{field} is not a string" in out, (field, out)
    good_pickle = (live["tmp"] / "char.pkl").read_bytes()
    for i, data in enumerate((good_pickle[: len(good_pickle) // 2], b"not a pickle at all", b"")):
        path = live["tmp"] / f"bad{i}.pkl"
        path.write_bytes(data)
        out_path = live["tmp"] / f"bad{i}.sqlite"
        code, out = _desk(live, capsys, "asset", "lm-convert", "--pickle", str(path), "--out", str(out_path))
        assert code == 1 and "not a readable pickle" in out and not out_path.exists(), out


def test_notes_on_no_card_are_listed(live, capsys, monkeypatch):
    """desk: Claude's notes on a line, an input file

    Review 6: a note whose line has no card with that hint is listed by line in the build's report and build.json."""
    check, texts = _checked(live, capsys, monkeypatch)
    rnd = [x["line"] for x in json.loads(live["round"].read_text(encoding="utf-8"))["cards"]]
    notes = _notes(live, [{"line": rnd[0], "proposed": PROPOSED, "meaning": MEANING, "by": "Claude"}])
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d1", "--langcheck", "L1", "--notes",
                      str(notes))                                      # no round: its lines are off the desk
    assert code == 0, out
    build = json.loads((live["out"] / "desk" / "d1" / "build.json").read_text(encoding="utf-8"))
    assert build["notes"] == {"given": 1, "shown": 0, "not shown": 1, "first not shown": [rnd[0]]}
    assert "1 note on no card" in out and rnd[0] in out


def test_done_side_words_for_checks_documents_and_choices(live, capsys):
    """desk: Waiting and Done

    Review 7, 8, 9: a cut check says it is a check to make only if the box looks wrong; a document card's time is its
    script save's alone; a done choice card's picks wait for Edit; visiting Done moves no cut check from its line."""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _cards(folder)
    check = next(c for c in data["cards"] if c["status"] == "check")
    script = {"utc": "2026-01-05T09:00:00.000000Z", "fields": {}}
    tag = {"utc": "2026-02-01T09:00:00.000000Z", "fields": {}}
    doc = {"kind": "document", "card": "doctag", "about": "docX"}
    assert desk.saved_at(doc, {"script/docX": script, "doctag/docX": tag}) == script["utc"]
    assert desk.saved_at(doc, {"doctag/docX": tag}) is None
    choice = next(c for c in data["cards"] if c["kind"] == "choice" and c["status"] == "open")
    with _open_page(folder, "view=all") as page:
        part = page.eval_on_selector(f'[data-card="{check["id"]}"]', "e => e.closest('.part').dataset.part")
        sel = f'[data-card="{choice["id"]}"]'
        page.click(f"{sel} button[data-choice]")
        page.wait_for_function("window.__saves.length === 1")
        page.evaluate("location.hash = 'side=done&task=cut&list=1'")
        page.wait_for_function("document.getElementById('desk').dataset.side === 'done'")
        text = page.inner_text(f'[data-card="{check["id"]}"] .done-view')
        assert "a check to make only if the box looks wrong" in text and "saved before this desk" not in text
        page.evaluate("location.hash = 'side=done&task=choice&list=1'")
        page.wait_for_function("location.hash.includes('task=choice')")
        assert not page.is_visible(f"{sel} button[data-choice]")              # inert until Edit
        page.click(f'{sel} button[data-label="Edit"]')
        assert page.is_visible(f"{sel} button[data-choice]")
        page.evaluate("location.hash = 'view=all'")
        page.wait_for_function("document.getElementById('desk').dataset.view === 'all'")
        assert page.eval_on_selector(f'[data-card="{check["id"]}"]', "e => e.closest('.part').dataset.part") == part


def test_known_bad_a_hidden_save_button_is_named(live, capsys):
    """desk: Waiting and Done

    Review 10: the save trace skips only the Done side's Edit; any other hidden button is named, never skipped."""
    from ghtr import desk

    folder = _built(live, capsys)
    assert {e["kind"] for e in desk.save_trace(folder)} >= {"read"}
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace(
        "</style></head>", 'button[data-label="Save text"]{display:none}</style></head>', 1), encoding="utf-8")
    with pytest.raises(desk.DeskError, match="button 'Save text' is hidden"):
        desk.save_trace(folder)
