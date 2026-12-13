"""The language check of a hints set (release 39, desk-langcheck-done; the owner, 2026-12-13: "checking them with
language models and proposing the corrections and the corrected phrase meaning").

Three server-only assets, registered as inputs in the data root's `lexicons` folder, each by sha256 with its licence
and the owner's words: the lexicon (`lexicons.toml`, read by ghtr.lexicon), the character model and the confusion table
(`language.toml`). The character model came from the old project as a pickle; `convert_pickle` turns it once into a
plain SQLite table, reading the pickle with a reader that admits the old class's name (as an empty holder, never its
code) and plain containers only. Nothing else in ghtr reads a pickle.

The check, for each hints line: the hint in tokens (letter runs are words; digits, punctuation and runs holding the
illegible mark are kept apart, never checked); each word's count in the lexicon (as written, NFC, never case-mapped)
and its flag: unknown, rare (under the lexicon's floor) or known; for an unknown or rare word, the known words at most
two of the recognizer's confusion swaps away (and at most two edits), best first by the swaps' log-probability and
0.3 times the log of the word's count; and the character model's score of the line in bits per character. A name
cannot be told from an unknown word, so the flag never says "wrong". Measured in the old project: letting the lexicon
change hints did not help, so the result is shown beside the hint and never prefilled.
"""
import builtins
import hashlib
import io
import json
import math
import pickle
import re
import sqlite3
import tomllib
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from . import lexicon, script
from .owner_sources import OwnerSourceError, pending_or_none
from .roots import InputRefused, check_input, records_home

FOLDER = "lexicons"                 # the data root's input the three assets lie in
RECORDS = "language.toml"           # the model's and the table's records (the lexicon's: lexicons.toml)
KINDS = ("lexicon", "lm", "confusions")
RARE_BELOW = lexicon.FLOOR          # a word under this count is rare; a candidate is a word at or over it
SHOWN, SWAPS, EDITS, PER_FORM, COUNT_WEIGHT = 3, 2, 2, 6, 0.3
LM_FORMAT = "ghtr char-lm 1"
START = "\x02"                      # the old model's start-of-line padding
DOUBT = "⁇"
OLD_CLASS = {"CharLM"}              # the old model's class name, under whatever module the script ran as
PLAIN = {"set", "frozenset", "dict", "list", "tuple"}
TOKENS = re.compile(r"(?:[^\W\d_]|⁇)+|\d+|\S")


class LangcheckError(Exception):
    pass


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _norm(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


# --- The character model: a plain table -------------------------------------------------------------------------------

class _Holder:
    """What the old model's class becomes when its pickle is read: attributes only, no code."""


class _OldModelReader(pickle.Unpickler):
    def find_class(self, module, name):
        if name in OLD_CLASS and module in ("__main__", "__mp_main__", "119_charlm"):
            return _Holder
        if module == "builtins" and name in PLAIN:
            return getattr(builtins, name)
        raise LangcheckError(f"the pickle names {module}.{name}; only the old model's class (CharLM) and plain "
                             "containers are read, nothing is converted")


def _old_tables(obj):
    """The old model's order, vocabulary size and tables, each checked for its plain shape."""
    if not isinstance(obj, _Holder):
        raise LangcheckError("the pickle does not hold the old character model")
    state = vars(obj)
    order, size, tables = state.get("order"), state.get("V"), state.get("tables")
    if not isinstance(order, int) or order < 1 or not isinstance(size, int) or size < 1:
        raise LangcheckError("the old model has no order or vocabulary size")
    if not isinstance(tables, list) or len(tables) != order:
        raise LangcheckError(f"the old model's tables are not {order} (its order)")
    for k, table in enumerate(tables):
        if not isinstance(table, dict):
            raise LangcheckError(f"the old model's table {k} is not a dict")
        for ctx, row in table.items():
            ok = (isinstance(ctx, str) and len(ctx) == k and isinstance(row, tuple) and len(row) == 3
                  and isinstance(row[0], dict) and isinstance(row[1], int) and isinstance(row[2], int)
                  and all(isinstance(c, str) and isinstance(n, int) for c, n in row[0].items()))
            if not ok:
                raise LangcheckError(f"the old model's table {k} holds a context of another shape ({ctx!r})")
    return order, size, tables


def convert_pickle(pickle_path, out_path):
    """The old project's character model (its pickle) -> a plain SQLite table at out_path (written once): contexts(ctx,
    total, types, next: JSON {character: count}) and meta(format, order, vocabulary, source_sha256, contexts)."""
    out_path = Path(out_path)
    if out_path.exists():
        raise LangcheckError(f"{out_path} exists; the conversion writes a new file")
    data = Path(pickle_path).read_bytes()
    order, size, tables = _old_tables(_OldModelReader(io.BytesIO(data)).load())
    rows = sorted((ctx, total, types, json.dumps(nxt, ensure_ascii=False, sort_keys=True))
                  for table in tables for ctx, (nxt, total, types) in table.items())
    meta = {"format": LM_FORMAT, "order": str(order), "vocabulary": str(size), "source_sha256": _sha(data),
            "contexts": str(len(rows))}
    work = out_path.with_name(f".{out_path.name}.being-written")
    work.unlink(missing_ok=True)
    try:
        db = sqlite3.connect(work)
        db.execute("create table meta (key text primary key, value text not null)")
        db.execute("create table contexts (ctx text primary key, total integer not null, types integer not null, "
                   "next text not null)")
        db.executemany("insert into meta values (?, ?)", sorted(meta.items()))
        db.executemany("insert into contexts values (?, ?, ?, ?)", rows)
        db.commit()
        db.close()
        work.rename(out_path)
    except BaseException:
        work.unlink(missing_ok=True)
        raise
    return meta


def _model_meta(path):
    try:
        db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        meta = dict(db.execute("select key, value from meta"))
        db.execute("select ctx, total, types, next from contexts limit 1").fetchall()
        db.close()
    except sqlite3.DatabaseError as e:
        raise LangcheckError(f"{Path(path).name}: not the plain character model ({e})") from None
    if meta.get("format") != LM_FORMAT or not {"order", "vocabulary", "source_sha256"} <= set(meta):
        raise LangcheckError(f"{Path(path).name}: not the plain character model (format {meta.get('format')!r})")
    return meta


class CharModel:
    """The plain table read back: the old model's interpolated Witten-Bell score, from the uniform up."""

    def __init__(self, path):
        meta = _model_meta(path)
        self.db = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
        self.order, self.size = int(meta["order"]), int(meta["vocabulary"])
        self.rows = {}

    def _row(self, ctx):
        if ctx not in self.rows:
            got = self.db.execute("select total, types, next from contexts where ctx = ?", (ctx,)).fetchone()
            self.rows[ctx] = (got[0], got[1], json.loads(got[2])) if got else None
        return self.rows[ctx]

    def logp(self, text):
        """The natural log of the line's probability, its end included (the old model's whitespace rule)."""
        padded = START * (self.order - 1) + _norm(text) + "\n"
        out = 0.0
        for at in range(self.order - 1, len(padded)):
            p = 1 / self.size
            for k in range(self.order):
                row = self._row(padded[at - k:at])
                if row is not None:
                    total, types, nxt = row
                    p = (nxt.get(padded[at], 0) + types * p) / (total + types)
            out += math.log(p)
        return out

    def bits_per_char(self, text):
        return -self.logp(text) / (len(_norm(text)) + 1) / math.log(2)


# --- The confusion table: the recognizer's swaps ------------------------------------------------------------------------

def _table_rows(table, name):
    if not isinstance(table, dict) or not isinstance(table.get("letters"), list) or \
            not isinstance(table.get("blocks"), list):
        raise LangcheckError(f"{name}: not a confusion table (letters and blocks lists)")
    for row in table["letters"] + table["blocks"]:
        if not (isinstance(row, dict) and isinstance(row.get("written"), str) and isinstance(row.get("read"), str)
                and isinstance(row.get("count"), int) and row["count"] >= 0):
            raise LangcheckError(f"{name}: a row without written, read and a count ({row!r})"[:200])
    return table["letters"] + table["blocks"]


def swaps_of(table):
    """{what the models read: [(what was written, log P(written | read))]}, best first; blocks of at most two letters
    and no space, smoothed by one per read form."""
    seen = defaultdict(Counter)
    for row in _table_rows(table, "the confusion table"):
        w, r = row["written"], row["read"]
        if w != r and len(w) <= 2 and len(r) <= 2 and " " not in w + r and row["count"] > 0:
            seen[r][w] += row["count"]
    out = {}
    for r, counts in seen.items():
        n = sum(counts.values()) + 1
        out[r] = sorted(((w, math.log(c / n)) for w, c in counts.items()), key=lambda x: (-x[1], x[0]))
    return out


def edits(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def hidden_words(word, swaps, words):
    """The known words the recognizer's swaps could have turned into `word`: every spelling at most SWAPS swaps away
    (each swap a read form of up to two letters, or none, replaced by what was written), kept when it is a known word
    at most EDITS edits away; best first. -> [{word, count, swaps: ["read→written", ...]}]."""
    best = {word: (0.0, ())}
    level = [word]
    for _ in range(SWAPS):
        nxt = []
        for spelling in level:
            score, path = best[spelling]
            for at in range(len(spelling) + 1):
                for size in (0, 1, 2):
                    read = spelling[at:at + size]
                    if len(read) < size:
                        continue
                    for written, lp in swaps.get(read, [])[:PER_FORM]:
                        new = spelling[:at] + written + spelling[at + size:]
                        if new and (new not in best or best[new][0] < score + lp):
                            if new not in best:
                                nxt.append(new)
                            best[new] = (score + lp, path + (f"{read or '∅'}→{written or '∅'}",))
        level = nxt
    found = [(w, lp, path) for w, (lp, path) in best.items()
             if w != word and words.get(w, 0) >= RARE_BELOW and edits(word, w) <= EDITS]
    found.sort(key=lambda x: (-(x[1] + COUNT_WEIGHT * math.log(words[x[0]])), x[0]))
    return [{"word": w, "count": words[w], "swaps": list(path)} for w, _, path in found[:SHOWN]]


def check_text(text, words, swaps, model):
    """One reading checked: its tokens, each word's count, flag and hidden words, and the model's score."""
    tokens = []
    for token in TOKENS.findall(unicodedata.normalize("NFC", text)):
        if DOUBT in token:
            tokens.append({"text": token, "kind": "unsure"})
        elif token.isalpha():
            count = words.get(token, 0)
            flag = "unknown" if count == 0 else "rare" if count < RARE_BELOW else "known"
            tokens.append({"text": token, "kind": "word", "count": count, "flag": flag,
                           "candidates": hidden_words(token, swaps, words) if flag != "known" else []})
        else:
            tokens.append({"text": token, "kind": "other"})
    return {"text": text, "words": tokens, "flagged": sum(t.get("flag") in ("unknown", "rare") for t in tokens),
            "lm_bits_per_char": round(model.bits_per_char(text), 4)}


def card_block(check, note=None):
    """What a card shows of a line's check (and Claude's note): the flagged words with their hidden words."""
    flagged = [{"word": t["text"], "flag": t["flag"], "count": t["count"],
                "candidates": [{"word": c["word"], "count": c["count"]} for c in t["candidates"]]}
               for t in check["words"] if t.get("flag") in ("unknown", "rare")]
    block = {"flagged": flagged, "others_known": any(t.get("flag") == "known" for t in check["words"])}
    if note:
        block.update(note)
    return block


# --- Registration and loading -------------------------------------------------------------------------------------------

def _listed(cfg, kind):
    path = records_home(cfg, lexicon.RECORDS if kind == "lexicon" else RECORDS)
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return path, data.get("lexicons" if kind == "lexicon" else kind, {})


def _checked_file(kind, name, data):
    """The file's own check before it is registered; -> fields its record adds."""
    if kind == "lexicon":
        try:
            lexicon.parse(data, name)
        except lexicon.LexiconError as e:
            raise LangcheckError(str(e)) from None
        return {}
    if kind == "confusions":
        try:
            table = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise LangcheckError(f"{name}: not JSON") from None
        _table_rows(table, name)
        return {}
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "model.sqlite"
        path.write_bytes(data)
        meta = _model_meta(path)
    return {"converted_from": meta["source_sha256"]}


def register(cfg, kind, name, file, licence, owner_words):
    """Copy an asset into the `lexicons` input and write its record once (sha256, licence, the owner's words)."""
    if kind not in KINDS:
        raise LangcheckError(f"unknown kind {kind!r} ({', '.join(KINDS)})")
    if not (licence or "").strip():
        raise LangcheckError(f"{kind} {name}: no licence")
    source = f"owner_words:{owner_words}"
    try:
        pending_or_none(cfg, f"{kind} {name}", source, words_only=True)
        folder = check_input(cfg, FOLDER, "read")
    except (OwnerSourceError, InputRefused) as e:
        raise LangcheckError(str(e)) from None
    file = Path(file)
    data = file.read_bytes()
    extra = _checked_file(kind, file.name, data)
    path, listed = _listed(cfg, kind)
    if name in listed:
        raise LangcheckError(f"{kind} {name}: already listed in {path.name} (written once)")
    target = folder / file.name
    if target.exists() and target.read_bytes() != data:
        raise LangcheckError(f"{FOLDER}/{file.name} exists with other bytes; give the file another name")
    if not target.exists():
        folder.mkdir(parents=True, exist_ok=True)
        work = target.with_name(f".{target.name}.being-copied")
        work.write_bytes(data)
        work.rename(target)
    row = {"file": file.name, "sha256": _sha(data), "licence": licence.strip(), "source": source, **extra,
           "registered_at": datetime.now(timezone.utc).isoformat()}
    table = "lexicons" if kind == "lexicon" else kind
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    entry = f"\n[{table}.{json.dumps(name)}]\n" + "".join(f"{k} = {json.dumps(v, ensure_ascii=False)}\n"
                                                         for k, v in row.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + entry, encoding="utf-8")
    return {"name": name, **row}


def _load(cfg, kind, name):
    path, listed = _listed(cfg, kind)
    if name not in listed:
        raise LangcheckError(f"{kind} {name}: not listed in {path.name}")
    row = listed[name]
    if not row.get("licence"):
        raise LangcheckError(f"{kind} {name}: no licence listed")
    try:
        pending_or_none(cfg, f"{kind} {name}", row.get("source") or "", words_only=True)
        folder = check_input(cfg, FOLDER, "read")
    except (OwnerSourceError, InputRefused) as e:
        raise LangcheckError(str(e)) from None
    file = folder / row.get("file", "")
    data = file.read_bytes()
    if _sha(data) != row.get("sha256"):
        raise LangcheckError(f"{FOLDER}/{row.get('file')}: sha256 {_sha(data)} is not the one listed under {kind} "
                             f"{name}")
    record = {"name": name, **{k: row[k] for k in ("file", "sha256", "licence", "source", "converted_from")
                               if k in row}}
    return file, data, record


def load_lexicon(cfg, name):
    try:
        return lexicon.load(cfg, name)
    except (lexicon.LexiconError, InputRefused) as e:
        raise LangcheckError(str(e)) from None


def load_lm(cfg, name):
    file, _, record = _load(cfg, "lm", name)
    return CharModel(file), record


def load_confusions(cfg, name):
    _, data, record = _load(cfg, "confusions", name)
    return swaps_of(json.loads(data.decode("utf-8"))), record


# --- The check of a hints set, and Claude's notes -----------------------------------------------------------------------

def run(cfg, hints_folder, hints_name, variants, lexicon_name, lm_name, confusions_name):
    """-> the language check of every line of the hints (variants: (name, folder) or None)."""
    words, lexicon_record = load_lexicon(cfg, lexicon_name)
    model, lm_record = load_lm(cfg, lm_name)
    swaps, confusions_record = load_confusions(cfg, confusions_name)
    hints_bytes = (Path(hints_folder) / "hints.json").read_bytes()
    hints = json.loads(hints_bytes)
    second, second_bytes = {}, None
    if variants:
        second_bytes = (Path(variants[1]) / "hints.json").read_bytes()
        second = json.loads(second_bytes)
    done = {}

    def checked(text):
        if text not in done:
            done[text] = check_text(text, words, swaps, model)
        return done[text]

    lines = {}
    for line_id in sorted(hints):
        hint = hints[line_id]
        text = hint.get("text") or ""
        row = {"cut": hint.get("cut"), "hint": checked(text)}
        other = second.get(line_id) or {}
        if (other.get("text") and text and other.get("cut") == hint.get("cut")
                and unicodedata.normalize("NFC", other["text"]) != unicodedata.normalize("NFC", text)):
            row["variant"] = checked(other["text"])
        lines[line_id] = row
    flags = Counter(t["flag"] for r in lines.values() for t in r["hint"]["words"] if "flag" in t)
    return {"inputs": {"hints": {"name": hints_name, "sha256": _sha(hints_bytes)},
                       "variants": {"name": variants[0], "sha256": _sha(second_bytes)} if variants else None,
                       "lexicon": lexicon_record, "lm": lm_record, "confusions": confusions_record},
            "rare_below": RARE_BELOW, "made_at": datetime.now(timezone.utc).isoformat(),
            "counts": {"lines": len(lines), "words": dict(sorted(flags.items())),
                       "variants": sum("variant" in r for r in lines.values())},
            "lines": lines}


def _allowed(char):
    if char == " " or char == DOUBT or char.isdigit() or unicodedata.category(char).startswith("P"):
        return True
    return script.group_of(char) in ("Georgian", "old Georgian")       # the one language function


def load_notes(path, check, check_name):
    """Claude's notes ({"notes": [{line, proposed, meaning, by}]}) checked by name -> {line id: {proposed, meaning,
    by}}."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise LangcheckError(f"{Path(path).name}: not a notes file ({e})") from None
    notes = data.get("notes") if isinstance(data, dict) else None
    if not isinstance(notes, list):
        raise LangcheckError(f"{Path(path).name}: no notes list")
    out = {}
    for i, note in enumerate(notes, 1):
        note = note if isinstance(note, dict) else {}
        where = f"note {i} (line {note.get('line')})"
        if note.get("line") not in check["lines"]:
            raise LangcheckError(f"{where}: not in the language check {check_name}")
        if note["line"] in out:
            raise LangcheckError(f"{where}: a second note for the line")
        if not str(note.get("by") or "").strip():
            raise LangcheckError(f"{where}: no by (who wrote the note)")
        proposed = note.get("proposed")
        if not isinstance(proposed, str) or not proposed.strip():
            raise LangcheckError(f"{where}: no proposed reading")
        if unicodedata.normalize("NFC", proposed) != proposed:
            raise LangcheckError(f"{where}: the proposed reading is not NFC")
        bad = [c for c in proposed if not _allowed(c)]
        if bad:
            raise LangcheckError(f"{where}: the proposed reading holds {bad[0]!r}, not Georgian (Georgian letters, "
                                 "spaces, digits, punctuation and ⁇ only)")
        if not str(note.get("meaning") or "").strip():
            raise LangcheckError(f"{where}: no meaning")
        out[note["line"]] = {"proposed": proposed, "meaning": note["meaning"].strip(), "by": note["by"].strip()}
    return out
