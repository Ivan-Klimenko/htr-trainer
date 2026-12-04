"""The agreement filter (spec labels): machine labels from two reads of the same named catalogue lines.

A line is kept where the two reads agree: exactly after NFC (the default, R 1.0), or with `min_agreement` R in (0, 1]
where the aligned character agreement is at least R. The alignment is difflib.SequenceMatcher on the two NFC texts
(autojunk off); the agreement is the matched characters over the longer text's length. The first read's text is kept,
and the spans where the reads differ, widened to whole words, are its doubt (masked in the loss, as machine_labels rows
give them: [start, end)). A line where one read is empty, or a line a read could not picture, is never kept. The report gives each line's agreement and
length in letters (characters other than spaces, of the first read), the kept and dropped counts and why, and a table
for R 1.0 / 0.95 / 0.9 / 0.8 by length band and, with a check set (line -> class), by class.
The word rule (`agree_words`) aligns the reads over tokens (Georgian-letter runs, digit runs, single other characters);
a registered lexicon decides a 1:1 place of two Georgian words when exactly one of them is in it (count >= the floor);
every other differing place is undecided, masked as doubt or left as the first read's by the owner's choice; guarded
lines (an empty read, foreign letters, a repeat loop, the length ratio, the character agreement under A) are left
out. Every line
is tagged by its share of Georgian letters (GEORGIAN_AT_LEAST, MIXED_AT_LEAST), never removed.
"""
import difflib
import json
import re
import unicodedata
from pathlib import Path

from .reading import NAMED_LINES

THRESHOLDS = (1.0, 0.95, 0.9, 0.8)
BANDS = ("under 15", "15 to 40", "over 40")
EMPTY = "a read is empty"
NOT_READ = "a line not read (no picture)"
OTHER_CUTS = "the reads are on different cuts"
DIFFER = "the two reads differ"


class AgreeError(Exception):
    pass


def min_agreement(value):
    """R from its written form: above 0 and at most 1."""
    try:
        r = float(value)
    except (TypeError, ValueError):
        r = None
    if r is None or not 0 < r <= 1:
        raise AgreeError(f"--min-agreement {value}: give a ratio above 0 and at most 1")
    return r


def rule_of(r, names):
    if r == 1.0:
        return f"two reads agree exactly after NFC ({', '.join(names)})"
    return f"two reads agree on at least {r:g} of their aligned characters after NFC ({', '.join(names)})"


def letters(text):
    return sum(1 for ch in text if not ch.isspace())


def band(count):
    return BANDS[0] if count < 15 else BANDS[1] if count <= 40 else BANDS[2]


def _word(text, start, end):
    """[start, end) widened to the whole words it touches (an insertion: the word at that place)."""
    if start == end:
        if start > 0 and (start == len(text) or text[start].isspace()):
            start -= 1
        end = start + 1
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    return [start, end]


def compare(a, b):
    """(agreement, doubt spans in a) of two NFC texts; (0.0, []) when one is empty."""
    if not a or not b:
        return 0.0, []
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    matched = sum(block.size for block in matcher.get_matching_blocks())
    spans = []
    for tag, i1, i2, _, _ in matcher.get_opcodes():
        if tag == "equal":
            continue
        span = _word(a, i1, i2)
        if spans and span[0] <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], span[1])
        else:
            spans.append(span)
    return matched / max(len(a), len(b)), spans


def load_read(name, folder):
    path = Path(folder) / "read.json"
    record = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if record.get("kind") != NAMED_LINES:
        raise AgreeError(f"{name}: not a read of named lines")
    rows = [json.loads(x) for x in (Path(folder) / "reads.jsonl").read_text(encoding="utf-8").splitlines() if x]
    return record, rows


def _cell():
    return {"lines": 0, "letters": 0, "masked": 0}


def _add(cell, count, spans, text):
    cell["lines"] += 1
    cell["letters"] += count
    cell["masked"] += sum(letters(text[s:e]) for s, e in spans)


def check_complete(name, record):
    """A join takes complete reads only (release 17): a read whose record is not complete is refused by name."""
    state = record.get("state")
    if record.get("complete") is False or state not in (None, "complete"):
        raise AgreeError(f"{name}: the read is not complete (state {state}); a join takes complete reads only")


def paired(reads):
    """Two reads of named lines of one catalogue build, of the same lines -> (names, A's record, A's rows, B's rows by
    line id)."""
    (name_a, folder_a), (name_b, folder_b) = reads
    record_a, rows_a = load_read(name_a, folder_a)
    record_b, rows_b = load_read(name_b, folder_b)
    check_complete(name_a, record_a)
    check_complete(name_b, record_b)
    if record_a.get("catalogue_build") != record_b.get("catalogue_build"):
        raise AgreeError(f"{name_a} and {name_b} read different catalogue builds ({record_a.get('catalogue_build')}, "
                         f"{record_b.get('catalogue_build')})")
    by_b = {row["line_id"]: row for row in rows_b}
    if sorted(by_b) != sorted(row["line_id"] for row in rows_a):
        raise AgreeError(f"{name_a} and {name_b} read different lines")
    return (name_a, name_b), record_a, rows_a, by_b


def is_joined(reads):
    """reads: one pair [(name, folder), (name, folder)] or several pairs [[(name, folder), (name, folder)], ...]."""
    return bool(reads) and not isinstance(reads[0][0], str)


def joined(pairs):
    """Several pairs of reads of one catalogue build joined in one run (release 9): the first reads of every pair are
    one model and the second reads another (model_sha256), and no line is in two pairs -> (the pairs' names, the first
    pair's A record, A's rows of every pair, B's rows by line id)."""
    names, rows_a, by_b, first, seen = [], [], {}, None, {}
    for pair in pairs:
        (name_a, name_b), record_a, rows, by = paired(pair)
        record_b = load_read(*pair[1])[0]
        if first is None:
            first = (name_a, name_b, record_a, record_b)
        else:
            if record_a.get("catalogue_build") != first[2].get("catalogue_build"):
                raise AgreeError(f"{name_a} and {first[0]} read different catalogue builds "
                                 f"({record_a.get('catalogue_build')}, {first[2].get('catalogue_build')})")
            if record_a.get("model_sha256") != first[2].get("model_sha256"):
                raise AgreeError(f"{name_a} is not of the same model as {first[0]} (the first reads of every pair "
                                 "are one model)")
            if record_b.get("model_sha256") != first[3].get("model_sha256"):
                raise AgreeError(f"{name_b} is not of the same model as {first[1]} (the second reads of every pair "
                                 "are one model)")
        for row in rows:
            if row["line_id"] in seen:
                raise AgreeError(f"a line in two pairs: {row['label']} ({seen[row['line_id']]} and "
                                 f"{name_a},{name_b})")
            seen[row["line_id"]] = f"{name_a},{name_b}"
        names.append([name_a, name_b])
        rows_a += rows
        by_b.update(by)
    return names, first[2], rows_a, by_b


def sides(side_a, side_b):
    """Two readers joined by line (release 15): every read of the first reader on side a, every read of the second on
    side b, of one catalogue build, each side of one model, no line twice within a side, and the two sides holding
    exactly the same lines -> ({"a": names, "b": names}, the first read's record, a's rows, b's rows by line id,
    line id -> [its a read, its b read])."""
    first_name, first = None, None
    out, rows_by, reads_of = {}, {}, {}
    for key, side in (("a", side_a), ("b", side_b)):
        model, seen, rows_of_side = None, {}, []
        for name, folder in side:
            record, rows = load_read(name, folder)
            check_complete(name, record)
            if first is None:
                first_name, first = name, record
            elif record.get("catalogue_build") != first.get("catalogue_build"):
                raise AgreeError(f"{name} and {first_name} read different catalogue builds "
                                 f"({record.get('catalogue_build')}, {first.get('catalogue_build')})")
            if model is None:
                model = (name, record.get("model_sha256"))
            elif record.get("model_sha256") != model[1]:
                raise AgreeError(f"{name} is not of the same model as {model[0]} (every read of side {key} is one "
                                 "model)")
            for row in rows:
                if row["line_id"] in seen:
                    raise AgreeError(f"a line twice in side {key}: {row['label']} ({seen[row['line_id']]} and {name})")
                seen[row["line_id"]] = name
                reads_of.setdefault(row["line_id"], [None, None])[0 if key == "a" else 1] = name
            rows_of_side += rows
        out[key] = [name for name, _ in side]
        rows_by[key] = rows_of_side
    ids_a = {r["line_id"]: r["label"] for r in rows_by["a"]}
    ids_b = {r["line_id"]: r["label"] for r in rows_by["b"]}
    only_a = sorted(ids_a[i] for i in ids_a.keys() - ids_b.keys())
    only_b = sorted(ids_b[i] for i in ids_b.keys() - ids_a.keys())
    if only_a or only_b:
        def few(labels):
            return f" ({', '.join(labels[:5])}{', ...' if len(labels) > 5 else ''})" if labels else ""
        raise AgreeError(f"the two sides hold different lines: {len(only_a)} only in side a{few(only_a)}, "
                         f"{len(only_b)} only in side b{few(only_b)}")
    return out, first, rows_by["a"], {r["line_id"]: r for r in rows_by["b"]}, reads_of


def is_sides(reads):
    return isinstance(reads, dict)


def flat(reads):
    """Every (name, folder) of one pair, of joined pairs, or of two sides."""
    if is_sides(reads):
        return list(reads["a"]) + list(reads["b"])
    return [read for pair in reads for read in pair] if is_joined(reads) else list(reads)


DOCUMENT_LINES_AT_LEAST = 10            # a document is judged by its share with at least this many handwritten lines
DOCUMENT_KIND = "handwritten"


def document_of(label):
    """A line's document: the first part of its label."""
    return label.split("/")[0]


def document_guard(at_least):
    return f"document's foreign-letter share at or above {at_least:g}"


def document_foreign(value):
    """D from its written form: above 0 and at most 1."""
    try:
        d = float(value)
    except (TypeError, ValueError):
        d = None
    if d is None or not 0 < d <= 1:
        raise AgreeError(f"--document-foreign {value}: give D in (0, 1]")
    return d


def kinds_of(folder):
    """line id -> the cutter's kind in a written catalogue build, or None without one."""
    if folder is None or not (Path(folder) / "catalogue.jsonl").is_file():
        return None
    out = {}
    for text in (Path(folder) / "catalogue.jsonl").read_text(encoding="utf-8").splitlines():
        if text:
            line = json.loads(text)
            out[line["id"]] = line.get("kind")
    return out


def held_documents(rows_a, by_b, kinds, at_least, exempt=None):
    """Documents with at least DOCUMENT_LINES_AT_LEAST handwritten lines whose share of handwritten lines guarded
    "foreign letters" is at or above `at_least` -> {document: counts}. A document in `exempt` (document -> the tag's
    source: the owner's decision, release 23) is never held; see exempt_documents."""
    counts = {}
    for row_a in rows_a:
        a = unicodedata.normalize("NFC", row_a["text"] or "")
        b = unicodedata.normalize("NFC", by_b[row_a["line_id"]]["text"] or "")
        foreign = guard_of(a, b) == GUARDS[1]
        hand = kinds.get(row_a["line_id"]) == DOCUMENT_KIND
        cell = counts.setdefault(document_of(row_a["label"]), [0, 0, 0, 0])   # hand, hand foreign, all, all foreign
        cell[0] += hand
        cell[1] += hand and foreign
        cell[2] += 1
        cell[3] += foreign
    return {doc: {"share": round(c[1] / c[0], 6), "handwritten lines": c[0], "handwritten foreign letters": c[1],
                  "all lines": c[2], "all foreign letters": c[3], "kept before": 0}
            for doc, c in counts.items() if c[0] >= DOCUMENT_LINES_AT_LEAST and c[1] / c[0] >= at_least
            and doc not in (exempt or {})}


def exempt_documents(rows_a, by_b, kinds, exempt):
    """The exempt documents found in the reads -> [{document, share of handwritten lines guarded "foreign letters"
    (0 without handwritten lines), source}], by document."""
    counts = {}
    for row_a in rows_a:
        doc = document_of(row_a["label"])
        if doc not in exempt or kinds.get(row_a["line_id"]) != DOCUMENT_KIND:
            continue
        a = unicodedata.normalize("NFC", row_a["text"] or "")
        b = unicodedata.normalize("NFC", by_b[row_a["line_id"]]["text"] or "")
        cell = counts.setdefault(doc, [0, 0])
        cell[0] += 1
        cell[1] += guard_of(a, b) == GUARDS[1]
    found = {document_of(r["label"]) for r in rows_a} & set(exempt)
    return [{"document": doc, "share": round(counts[doc][1] / counts[doc][0], 6) if doc in counts else 0.0,
             "source": exempt[doc]} for doc in sorted(found)]


# --- the language check -----------------------------------------------------------------------------------------------

GEORGIAN_AT_LEAST = 0.9                 # share of Georgian letters for "georgian"
MIXED_AT_LEAST = 0.5                    # ... for "mixed"; under it "not georgian"
LANGUAGE_TAGS = ("georgian", "mixed", "not georgian", "no letters")
GEORGIAN_LETTERS = "\u10a0-\u10ff\u1c90-\u1cbf\u2d00-\u2d2f"   # Asomtavruli, Mkhedruli, Mtavruli, Nuskhuri
_GEORGIAN = re.compile(f"[{GEORGIAN_LETTERS}]")


def language(text):
    """(tag, share of Georgian letters among all letters, None when there are none)."""
    found = [ch for ch in text if ch.isalpha()]
    if not found:
        return "no letters", None
    share = sum(1 for ch in found if _GEORGIAN.match(ch)) / len(found)
    tag = "georgian" if share >= GEORGIAN_AT_LEAST else "mixed" if share >= MIXED_AT_LEAST else "not georgian"
    return tag, round(share, 6)


def language_report(lines):
    counts = {tag: 0 for tag in LANGUAGE_TAGS}
    for line in lines:
        counts[line["language"]] += 1
    return {"thresholds": {"georgian": GEORGIAN_AT_LEAST, "mixed": MIXED_AT_LEAST},
            "letters": "str.isalpha; Georgian: Asomtavruli, Mkhedruli, Mtavruli, Nuskhuri",
            "of": "the kept text, else the first read's", "counts": counts,
            "never": "a tag never removes a line"}


def turns_of(folder):
    """line id -> the cutter's turn (0, 90, 180, 270) in a written catalogue build, or None without one."""
    if folder is None or not (Path(folder) / "catalogue.jsonl").is_file():
        return None
    out = {}
    for text in (Path(folder) / "catalogue.jsonl").read_text(encoding="utf-8").splitlines():
        if text:
            line = json.loads(text)
            out[line["id"]] = line.get("turned") or 0
    return out


def by_turn(rows_a, kept_ids, turns, build):
    """Kept and left-out counts by each line's turn in the reads' catalogue build."""
    if turns is None:
        return f"the catalogue build {build} is not in the output root: no turn split"
    out = {}
    for row in rows_a:
        turn = turns.get(row["line_id"])
        cell = out.setdefault(str(turn) if turn is not None else "unknown", {"kept": 0, "out": 0})
        cell["kept" if row["line_id"] in kept_ids else "out"] += 1
    return dict(sorted(out.items(), key=lambda kv: (not kv[0].isdigit(), int(kv[0]) if kv[0].isdigit() else 0)))


def read_batches(reads):
    """Each read's generation batch, as its record states it (None for a read made before release 7)."""
    return {name: load_read(name, folder)[0].get("batch") for name, folder in flat(reads)}


def agree(reads, method, r=1.0, check=None, turns=None):
    """reads: [(name, folder), (name, folder)] -> (the kept rows, the report). `check`: line label -> class; `turns`:
    line id -> turn (turns_of), or None."""
    (name_a, name_b), record_a, rows_a, by_b = paired(reads)
    batches = read_batches(reads)
    rule = rule_of(r, (name_a, name_b))
    kept, lines, why, kept_ids = [], [], {}, set()
    table = {str(t): {"all": _cell(), **{b: _cell() for b in BANDS}} for t in THRESHOLDS}
    classes = sorted(set(check.values())) if check else []
    by_class_table = {key: {c: _cell() for c in classes} for key in table}
    by_class = {c: {"kept": 0, "dropped": 0} for c in classes}
    for row_a in rows_a:
        row_b = by_b[row_a["line_id"]]
        a = unicodedata.normalize("NFC", row_a["text"] or "")
        b = unicodedata.normalize("NFC", row_b["text"] or "")
        ratio, spans = compare(a, b)
        count = letters(a)
        label = row_a["label"]
        cls = check.get(label, "not in the check set") if check else None
        if cls is not None and cls not in by_class:
            by_class[cls] = {"kept": 0, "dropped": 0}
            for key in by_class_table:
                by_class_table[key][cls] = _cell()
        same_cut = row_a["cut"] == row_b["cut"]
        for t, key in zip(THRESHOLDS, table):
            if a and b and same_cut and ratio >= t:
                _add(table[key]["all"], count, spans, a)
                _add(table[key][band(count)], count, spans, a)
                if cls is not None:
                    _add(by_class_table[key][cls], count, spans, a)
        tag, share = language(a)
        lines.append({"line": label, "agreement": round(ratio, 6), "letters": count, "class": cls,
                      "language": tag, "georgian_share": share})
        if row_a.get("not_read") or row_b.get("not_read"):
            reason = NOT_READ
        elif not a or not b:
            reason = EMPTY
        elif not same_cut:
            reason = OTHER_CUTS
        elif ratio < r:
            reason = DIFFER if r == 1.0 else f"agreement under {r:g}"
        else:
            reason = None
        lines[-1]["kept"] = reason is None
        lines[-1]["why"] = reason
        if cls is not None:
            by_class[cls]["kept" if reason is None else "dropped"] += 1
        if reason is not None:
            why[reason] = why.get(reason, 0) + 1
            continue
        kept.append({"line": label, "cut": row_a["cut"], "method": method, "text": a,
                     "agreement": 1.0 if ratio == 1.0 else round(ratio, 6), "doubt": spans, "rule": rule})
        kept_ids.add(row_a["line_id"])
    report = {"reads": [name_a, name_b], "catalogue_build": record_a.get("catalogue_build"), "rule": rule,
              "min_agreement": r, "alignment": "difflib.SequenceMatcher on the NFC texts, autojunk off; agreement = "
              "matched characters / the longer text's length; doubt = the differing spans in the first read's text, "
              "widened to whole words", "letters": "characters other than spaces, of the first read",
              "kept": len(kept), "dropped": len(rows_a) - len(kept), "why": why, "lines": lines, "table": table,
              "language": language_report(lines), "read_batches": batches,
              "by_turn": by_turn(rows_a, kept_ids, turns, record_a.get("catalogue_build"))}
    if check:
        report["by_class"] = by_class
        report["table_by_class"] = by_class_table
    return kept, report


# --- the word rule ----------------------------------------------------------------------------------------------------

TOKEN = re.compile(f"(?P<word>[{GEORGIAN_LETTERS}]+)|(?P<digits>[0-9]+)|(?P<other>\\S)")
FOREIGN = re.compile("[A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u024f\u0400-\u04ff]")   # Latin and Cyrillic letters
NUMERAL = re.compile(r"(?:(?<=^)|(?<=[0-9/.\- ]))(?:X{0,3}(?:IX|IV|V?I{0,3}))(?=$|[0-9/.\- ])")   # release 20


def foreign_in(text):
    """Whether a text holds Latin or Cyrillic letters, a Roman numeral standing as a number aside (release 20): a
    well-formed numeral of capital I, V, X only (I .. XXXIX), bounded by a digit, "/", ".", "-", a space or the edge."""
    return bool(FOREIGN.search(NUMERAL.sub(lambda m: "" if m.group() else m.group(), text)))
LOOP = re.compile(r"(.{2,}?)\1{3,}")
RATIO = (0.67, 1.5)                     # the first read's length over the second's
GUARDS = ("an empty read", "foreign letters", "repeat loop", "length ratio")   # then "character agreement under A"


def agreement_guard(at_least):
    return f"character agreement under {at_least:g}"
UNDECIDED = ("mask", "first")
WORDS_ALIGNMENT = ("tokens: a run of Georgian letters, a run of digits, or one other character that is not a space; "
                   "aligned by difflib.SequenceMatcher (autojunk off); a 1:1 place of two Georgian words is decided "
                   "by the lexicon when exactly one of them is in it; every other differing place is undecided (an "
                   "unequal block: one per token of the first read; an insertion: one, its doubt on the first read's "
                   "token before it, or after it at the line's start)")


def tokens(text):
    return [(m.group(), m.start(), m.end(), m.lastgroup) for m in TOKEN.finditer(text)]


def guard_of(a, b, at_least=None):
    """The first guard a pair meets, in order; the last, the aligned character agreement of the two raw reads (as the
    character rule computes it, before any lexicon edit), under `at_least`."""
    if not a.strip() or not b.strip():
        return GUARDS[0]
    if foreign_in(a) or foreign_in(b):
        return GUARDS[1]
    if LOOP.search(a) or LOOP.search(b):
        return GUARDS[2]
    if not RATIO[0] <= len(a) / len(b) <= RATIO[1]:
        return GUARDS[3]
    if at_least is not None and compare(a, b)[0] < at_least:
        return agreement_guard(at_least)
    return None


def by_words(a, b, words, floor, undecided, at_least):
    """-> (guard, None) or (None, {text, doubt, words: {decided, undecided, masked}}) for two NFC reads."""
    guard = guard_of(a, b, at_least)
    if guard:
        return guard, None
    ta, tb = tokens(a), tokens(b)
    matcher = difflib.SequenceMatcher(None, [t[0] for t in ta], [t[0] for t in tb], autojunk=False)
    decided, open_places, spans, edits = 0, 0, [], []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace" and i2 - i1 == j2 - j1:
            for x, y in zip(ta[i1:i2], tb[j1:j2]):
                if x[3] == y[3] == "word" and (words.get(x[0], 0) >= floor) != (words.get(y[0], 0) >= floor):
                    decided += 1
                    if words.get(y[0], 0) >= floor:
                        edits.append((x[1], x[2], y[0]))
                else:
                    open_places += 1
                    spans.append([x[1], x[2]])
        elif tag in ("replace", "delete"):
            open_places += i2 - i1
            spans.append([ta[i1][1], ta[i2 - 1][2]])
        else:                                       # an insertion: the first read's token before it (after: at start)
            anchor = ta[i1 - 1] if i1 > 0 else ta[i1]
            open_places += 1
            spans.append([anchor[1], anchor[2]])
    text = a
    for start, end, word in sorted(edits, reverse=True):
        delta = len(word) - (end - start)
        text = text[:start] + word + text[end:]
        spans = [[s + delta, e + delta] if s >= end else [s, e + delta] if e >= end else [s, e] for s, e in spans]
    merged = []
    for s, e in sorted(spans):
        if merged and s < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    mask = undecided == "mask"
    return None, {"text": unicodedata.normalize("NFC", text), "doubt": merged if mask else [],
                  "words": {"decided": decided, "undecided": open_places, "masked": open_places if mask else 0}}


def _words_cell():
    return {"kept": 0, "guarded": {}, "decided": 0, "undecided": 0, "masked": 0}


def _words_add(cell, guard, counts):
    if guard:
        cell["guarded"][guard] = cell["guarded"].get(guard, 0) + 1
        return
    cell["kept"] += 1
    for key in ("decided", "undecided", "masked"):
        cell[key] += counts[key]


def agree_words(reads, method, words, lexicon_record, undecided, check=None, floor=None, turns=None,
                at_least=None, document_at_least=None, kinds=None, exempt=None):
    """The word rule: reads [(name, folder), (name, folder)] or several such pairs joined, the lexicon's words and
    record, "mask" or "first" -> (the kept rows, the report). A guarded line is out: an unread line has no base label
    to fall back to. `document_at_least` D (with `kinds`: line id -> the cutter's kind): a document whose share of
    handwritten lines guarded "foreign letters" is at or above D loses its other kept lines; a document in `exempt`
    (document -> source, the owner's decision) is never held, its lines still guarded one by one (release 23)."""
    from .lexicon import FLOOR

    floor = FLOOR if floor is None else floor
    if undecided not in UNDECIDED:
        raise AgreeError(f"--undecided {undecided}: give mask or first")
    if at_least is None:
        raise AgreeError("--rule words needs --min-agreement A: the owner's choice")
    if document_at_least is not None and kinds is None:
        raise AgreeError("the document guard needs each line's kind")
    reads_of = None
    if is_sides(reads):
        names, record_a, rows_a, by_b, reads_of = sides(reads["a"], reads["b"])
        who = f"side a {', '.join(names['a'])}; side b {', '.join(names['b'])}"
    elif is_joined(reads):
        names, record_a, rows_a, by_b = joined(reads)
        who = "; ".join(f"{a}, {b}" for a, b in names)
    else:
        (name_a, name_b), record_a, rows_a, by_b = paired(reads)
        names, who = [name_a, name_b], f"{name_a}, {name_b}"
    how = "masked" if undecided == "mask" else "as the first read"
    rule = (f"words by lexicon {lexicon_record['name']} (count >= {floor}), character agreement at least "
            f"{at_least:g}; undecided places {how} ({who})")
    held = {}
    if document_at_least is not None:
        rule += (f"; a document's foreign-letter share at least {document_at_least:g} (of its {DOCUMENT_KIND} lines, "
                 f"at least {DOCUMENT_LINES_AT_LEAST}) leaves it out")
        held = held_documents(rows_a, by_b, kinds, document_at_least, exempt)
    kept, lines, total = [], [], _words_cell()
    by_class, by_band = {}, {b: _words_cell() for b in BANDS}
    for row_a in rows_a:
        row_b = by_b[row_a["line_id"]]
        a = unicodedata.normalize("NFC", row_a["text"] or "")
        b = unicodedata.normalize("NFC", row_b["text"] or "")
        label, count = row_a["label"], letters(a)
        guard, made = by_words(a, b, words, floor, undecided, at_least)
        if guard is None and row_a["cut"] != row_b["cut"]:
            guard = OTHER_CUTS
        if guard is None and document_of(label) in held:
            held[document_of(label)]["kept before"] += 1
            guard, made = document_guard(document_at_least), None
        cls = (check or {}).get(label, "not in the check set") if check else None
        counts = made["words"] if made else None
        _words_add(total, guard, counts)
        _words_add(by_band[band(count)], guard, counts)
        if cls is not None:
            _words_add(by_class.setdefault(cls, _words_cell()), guard, counts)
        tag, share = language(made["text"] if made else a)
        lines.append({"line": label, "letters": count, "class": cls, "kept": guard is None, "guard": guard,
                      "words": counts, "language": tag, "georgian_share": share})
        if reads_of is not None:
            lines[-1]["reads"] = reads_of[row_a["line_id"]]
        if guard is None:
            kept.append({"line": label, "cut": row_a["cut"], "method": method, "text": made["text"],
                         "agreement": round(compare(a, b)[0], 6), "doubt": made["doubt"], "rule": rule,
                         "words": counts})
            if reads_of is not None:
                kept[-1]["reads"] = reads_of[row_a["line_id"]]
    order = list(GUARDS) + [agreement_guard(at_least)]
    if document_at_least is not None:
        order.append(document_guard(document_at_least))
    report = {"reads": names, "catalogue_build": record_a.get("catalogue_build"), "rule": rule,
              "undecided": undecided, "alignment": WORDS_ALIGNMENT, "lexicon": lexicon_record, "lexicon_floor": floor,
              "guards": {"order": order, "length ratio": list(RATIO),
                         "character agreement": f"the two raw NFC reads aligned by difflib, matched characters / the "
                                                f"longer read, before any lexicon edit, at least {at_least:g}",
                         "repeat loop": LOOP.pattern, "out": "a guarded line is left out: an unread line has no "
                                                             "base label to fall back to"},
              "letters": "characters other than spaces, of the first read",
              "kept": total["kept"], "dropped": len(rows_a) - total["kept"], "guarded": total["guarded"],
              "words": {k: total[k] for k in ("decided", "undecided", "masked")}, "by_band": by_band,
              "lines": lines, "language": language_report(lines), "read_batches": read_batches(reads),
              "by_turn": by_turn(rows_a, {r["line_id"] for r, line in zip(rows_a, lines) if line["kept"]}, turns,
                                 record_a.get("catalogue_build")),
              "document_foreign": None if document_at_least is None else {
                  "at_least": document_at_least, "lines_at_least": DOCUMENT_LINES_AT_LEAST, "kind": DOCUMENT_KIND,
                  "documents": [{"document": doc, **cell} for doc, cell in
                                sorted(held.items(), key=lambda kv: (-kv[1]["share"], kv[0]))],
                  "exempt": exempt_documents(rows_a, by_b, kinds, exempt or {})}}
    if check:
        report["by_class"] = by_class
    return kept, report


def write(folder, kept, report):
    folder = Path(folder)
    (folder / "agree.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
                                        encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
