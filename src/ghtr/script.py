"""The one language function and the one scope table (spec document-tags): which characters are in scope for the model,
which named group every other letter belongs to, and the script of a text. Every other module asks this one.

In scope: the 33 modern Mkhedruli letters (Mtavruli capitals are folded to them first), digits, symbols and spaces.
Out of scope, each a named group handled by the same rules everywhere: Latin, Cyrillic, old Georgian (ჱ ჲ ჳ ჴ ჵ ჶ ჷ ჸ,
the other archaic letters ჹ ჺ ჽ ჾ ჿ, Asomtavruli, Nuskhuri) and other (every other letter, ჼ among them). Adding a group to
the model is one change: putting it in SCOPE["in_scope"] (owner 2026-11-30).

A text is Georgian when at least SHARE of its letters are in scope; else it takes the out-of-scope group holding at least
SHARE of them; else it is "mixed"; with no letters it is "none". A Roman number (well-formed, up to 3999; a single letter
only when the text holds a digit) and a number sign before a number ("N 5", "No 5", "№ 5") are Georgian-document
content, not Latin. ⁇ is not a letter.
"""
import re
import unicodedata

VERSION = "script/2"
SHARE = 0.9          # a named value nobody decided yet (spec document-tags); the owner is asked to confirm it
SCOPE = {
    "in_scope": ["Georgian"],
    "groups": ["Georgian", "Latin", "Cyrillic", "old Georgian", "other"],
    "ranges": {
        "Georgian": [(0x10D0, 0x10F0)],                               # ა … ჰ, the 33 modern letters
        "old Georgian": [(0x10A0, 0x10C5), (0x10C7, 0x10C7), (0x10CD, 0x10CD),   # Asomtavruli
                         (0x10F1, 0x10FA), (0x10FD, 0x10FF),              # ჱ ჲ ჳ ჴ ჵ ჶ ჷ ჸ ჹ ჺ, ჽ ჾ ჿ
                         (0x2D00, 0x2D25), (0x2D27, 0x2D27), (0x2D2D, 0x2D2D)],  # Nuskhuri
    },
}
# The rest of the Georgian blocks: ჻ (10FB) is punctuation (removed by the view); ჼ (10FC) is the letter of no named
# group, so "other"; 10C6, 10C8–10CC, 10CE–10CF, 1CBB–1CBC, 2D26, 2D28–2D2C, 2D2E–2D2F are unassigned (no group).
MTAVRULI = (0x1C90, 0x1CBF)              # capitals; 1C90–1CBA pair with 10D0–10FA, 1CBD–1CBF with 10FD–10FF
WORD = re.compile(r"\b[IVXLCDM]+\b")
WELL_FORMED = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
NUMBER_SIGN = re.compile(r"(?:\bNo|\bN|№)\.?\s*(?=\d)")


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


def group_of(ch):
    """A letter's group (Mtavruli folded first); None for a character that is not a letter."""
    ch = to_mkhedruli(ch)
    code = ord(ch)
    for group, ranges in SCOPE["ranges"].items():
        if any(low <= code <= high for low, high in ranges):
            return group
    if not unicodedata.category(ch).startswith("L"):
        return None
    name = unicodedata.name(ch, "")
    if name.startswith("LATIN"):
        return "Latin"
    if name.startswith("CYRILLIC"):
        return "Cyrillic"
    return "other"


def in_scope(group):
    return group in SCOPE["in_scope"]


def bucket_of(group):
    """The scoring bucket of a group: "Georgian" for every group in scope, else the group itself."""
    return "Georgian" if group is None or in_scope(group) else group


def buckets():
    """Georgian, then each out-of-scope group, in the table's order."""
    return ["Georgian"] + [g for g in SCOPE["groups"] if not in_scope(g)]


def without_numerals(text):
    """Remove Roman numbers: well-formed, and a single letter only when the text holds a digit."""
    has_digit = any(ch.isdigit() for ch in text)

    def numeral(m):
        word = m.group(0)
        return " " if WELL_FORMED.match(word) and (len(word) > 1 or has_digit) else word

    return WORD.sub(numeral, text)


def script_of(text):
    """-> "Georgian", an out-of-scope group's name, "mixed" or "none"."""
    text = NUMBER_SIGN.sub(" ", without_numerals(text))
    counts = {}
    for ch in text:
        group = group_of(ch)
        if group is not None:
            key = "Georgian" if in_scope(group) else group
            counts[key] = counts.get(key, 0) + 1
    total = sum(counts.values())
    if total == 0:
        return "none"
    group, count = max(counts.items(), key=lambda kv: kv[1])
    return group if count / total >= SHARE else "mixed"
