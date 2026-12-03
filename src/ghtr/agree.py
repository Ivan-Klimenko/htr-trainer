"""The agreement filter (spec labels): machine labels from two reads of the same named catalogue lines.

A line is kept where the two reads agree: exactly after NFC (the default, R 1.0), or with `min_agreement` R in (0, 1]
where the aligned character agreement is at least R. The alignment is difflib.SequenceMatcher on the two NFC texts
(autojunk off); the agreement is the matched characters over the longer text's length. The first read's text is kept,
and the spans where the reads differ, widened to whole words, are its doubt (masked in the loss, as machine_labels rows
give them: [start, end)). A line where one read is empty, or a line a read could not picture, is never kept. The report gives each line's agreement and
length in letters (characters other than spaces, of the first read), the kept and dropped counts and why, and a table
for R 1.0 / 0.95 / 0.9 / 0.8 by length band and, with a check set (line -> class), by class.
"""
import difflib
import json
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


def agree(reads, method, r=1.0, check=None):
    """reads: [(name, folder), (name, folder)] -> (the kept rows, the report). `check`: line label -> class."""
    (name_a, folder_a), (name_b, folder_b) = reads
    record_a, rows_a = load_read(name_a, folder_a)
    record_b, rows_b = load_read(name_b, folder_b)
    if record_a.get("catalogue_build") != record_b.get("catalogue_build"):
        raise AgreeError(f"{name_a} and {name_b} read different catalogue builds ({record_a.get('catalogue_build')}, "
                         f"{record_b.get('catalogue_build')})")
    by_b = {row["line_id"]: row for row in rows_b}
    if sorted(by_b) != sorted(row["line_id"] for row in rows_a):
        raise AgreeError(f"{name_a} and {name_b} read different lines")
    rule = rule_of(r, (name_a, name_b))
    kept, lines, why = [], [], {}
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
        lines.append({"line": label, "agreement": round(ratio, 6), "letters": count, "class": cls})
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
        if cls is not None:
            by_class[cls]["kept" if reason is None else "dropped"] += 1
        if reason is not None:
            why[reason] = why.get(reason, 0) + 1
            continue
        kept.append({"line": label, "cut": row_a["cut"], "method": method, "text": a,
                     "agreement": 1.0 if ratio == 1.0 else round(ratio, 6), "doubt": spans, "rule": rule})
    report = {"reads": [name_a, name_b], "catalogue_build": record_a.get("catalogue_build"), "rule": rule,
              "min_agreement": r, "alignment": "difflib.SequenceMatcher on the NFC texts, autojunk off; agreement = "
              "matched characters / the longer text's length; doubt = the differing spans in the first read's text, "
              "widened to whole words", "letters": "characters other than spaces, of the first read",
              "kept": len(kept), "dropped": len(rows_a) - len(kept), "why": why, "lines": lines, "table": table}
    if check:
        report["by_class"] = by_class
        report["table_by_class"] = by_class_table
    return kept, report


def write(folder, kept, report):
    folder = Path(folder)
    (folder / "agree.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
                                        encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
