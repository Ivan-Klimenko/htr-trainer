"""The one language function (spec document-tags): the script of a text, for the scorer, the label builder, the
training-set check and the test builder alike.

A script is the text's when at least SHARE of its letters are in it; otherwise the text is "mixed"; with no letters it
is "none". A Roman number (well-formed, up to 3999; a single letter only when the text holds a digit) and a number sign
before a number ("N 5", "No 5", "№ 5") are Georgian-document content, not Latin. ⁇ is not a letter.
"""
import re
import unicodedata

VERSION = "script/1"
SHARE = 0.9          # a named value nobody decided yet (spec document-tags); the owner is asked to confirm it
WORD = re.compile(r"\b[IVXLCDM]+\b")
WELL_FORMED = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
NUMBER_SIGN = re.compile(r"(?:\bNo|\bN|№)\.?\s*(?=\d)")
GEORGIAN_RANGES = ((0x10A0, 0x10FF), (0x1C90, 0x1CBF), (0x2D00, 0x2D2F))
MTAVRULI = (0x1C90, 0x1CBF)              # capitals; 1C90–1CBA pair with 10D0–10FA, 1CBD–1CBF with 10FD–10FF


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


def without_numerals(text):
    """Remove Roman numbers: well-formed, and a single letter only when the text holds a digit."""
    has_digit = any(ch.isdigit() for ch in text)

    def numeral(m):
        word = m.group(0)
        return " " if WELL_FORMED.match(word) and (len(word) > 1 or has_digit) else word

    return WORD.sub(numeral, text)


OLD_LETTERS = "ჱჲჳჴჵ"     # not folded (owner 2026-11-30); a line holding one goes to the owner's check


def old_letters(text):
    """The old letters a text holds, in a fixed order, joined by "/" ("" when none)."""
    return "/".join(ch for ch in OLD_LETTERS if ch in text)


def to_mkhedruli(ch):
    """A Mtavruli capital's Mkhedruli letter (any other character unchanged)."""
    code = ord(ch)
    if MTAVRULI[0] <= code <= 0x1CBA:
        return chr(code - MTAVRULI[0] + 0x10D0)
    if 0x1CBD <= code <= MTAVRULI[1]:
        return chr(code - 0x1CBD + 0x10FD)
    return ch


def is_mtavruli(ch):
    return MTAVRULI[0] <= ord(ch) <= MTAVRULI[1]


def script_of(text):
    """-> "Georgian", "Cyrillic", "Latin", "mixed" or "none"."""
    text = NUMBER_SIGN.sub(" ", without_numerals(text))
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
