"""The one language function (spec document-tags): the script of a text, for the scorer, the label builder, the
training-set check and the test builder alike.

A script is the text's when at least 90 % of its letters are in it; otherwise the text is "mixed"; with no letters it is
"none". Roman numerals and a number sign before a number ("N 5", "No 5", "№ 5") are Georgian-document content, not
Latin. ⁇ is not a letter.
"""
import re
import unicodedata

SHARE = 0.9
ROMAN = re.compile(r"\b[IVXLCDM]+\b")
NUMBER_SIGN = re.compile(r"(?:\bNo|\bN|№)\.?\s*(?=\d)")
GEORGIAN_RANGES = ((0x10A0, 0x10FF), (0x1C90, 0x1CBF), (0x2D00, 0x2D2F))


def letter_script(ch):
    code = ord(ch)
    if any(lo <= code <= hi for lo, hi in GEORGIAN_RANGES):
        return "Georgian"
    name = unicodedata.name(ch, "")
    if name.startswith("CYRILLIC"):
        return "Cyrillic"
    if name.startswith("LATIN"):
        return "Latin"
    return "other"


def script_of(text):
    """-> "Georgian", "Cyrillic", "Latin", "mixed" or "none"."""
    text = NUMBER_SIGN.sub(" ", ROMAN.sub(" ", text))
    counts = {}
    for ch in text:
        if ch.isalpha():
            script = letter_script(ch)
            counts[script] = counts.get(script, 0) + 1
    total = sum(counts.values())
    if total == 0:
        return "none"
    script, count = max(counts.items(), key=lambda kv: kv[1])
    return script if count / total >= SHARE and script != "other" else "mixed"
