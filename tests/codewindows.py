"""Normalised code windows, shared by the near-copy test and the one-off step that hashed the old project's history.

A file becomes a list of lines with comments, docstrings and blank lines removed and all whitespace removed (identifiers
and literals kept). The normalisation is plain text processing, never parsing, so a broken or truncated paste is treated
exactly like a whole file. Every run of WINDOW consecutive logical lines is one window. A window is hashed (md5, first
5 bytes); only windows whose hash is divisible by SAMPLE are kept, the same on both sides, so the stored set stays small and
a paste is still found (a pasted block of n logical lines yields about (n - WINDOW + 1) / SAMPLE kept windows).
"""
import hashlib
import re

WINDOW = 6
SAMPLE = 2
CODE_SUFFIXES = {".py", ".sh", ".js", ".html", ".swift"}
_ws = re.compile(r"\s+")


_triple = re.compile(r'^[ \t]*[rRbBuUfF]{0,2}("""|\'\'\')[\s\S]*?\1[ \t]*$', re.M)


def _strip_comment(line, marks):
    """cut the line at the first comment mark that is not inside a quoted string (a small scanner; no parsing)"""
    q = None
    i = 0
    while i < len(line):
        c = line[i]
        if q:
            if c == "\\":
                i += 2
                continue
            if c == q:
                q = None
        elif c in "\"'":
            q = c
        else:
            for m in marks:
                if line.startswith(m, i):
                    return line[:i]
        i += 1
    return line


def logical_lines(text, suffix):
    """physical lines with comments, docstrings (a triple-quoted string standing alone) and blank lines removed, and all
    whitespace removed, so re-indenting, re-spacing or re-commenting a block changes nothing. Works on any text: a file
    that does not parse (a truncated or broken paste) is normalised exactly like a whole one."""
    if suffix == ".py":
        text = _triple.sub("", text)
    marks = ("#",) if suffix in (".py", ".sh") else ("//",)
    out = []
    for l in text.splitlines():
        s = _ws.sub("", _strip_comment(l, marks))
        if s:
            out.append(s)
    return out


def window_hashes(text, suffix):
    """the kept (sampled) window hashes of one file, as ints; a list, so a window repeated in a file counts each time"""
    L = logical_lines(text, suffix)
    out = []
    for i in range(len(L) - WINDOW + 1):
        h = int.from_bytes(hashlib.md5("\n".join(L[i:i + WINDOW]).encode("utf-8")).digest()[:5], "big")
        if h % SAMPLE == 0:
            out.append(h)
    return out


def load_set(path):
    b = path.read_bytes()
    return {int.from_bytes(b[i:i + 5], "big") for i in range(0, len(b), 5)}


def save_set(path, hashes):
    path.write_bytes(b"".join(h.to_bytes(5, "big") for h in sorted(hashes)))


# ---- name-blind windows (research session 11-30: a port that renames identifiers must still be found) ----
# Every identifier becomes "I" (only Python keywords kept), every string literal "S", every number "N";
# operators, brackets, keywords and call structure are kept. A word glued to a quote can only be a string prefix in valid
# Python (f, r, b, rb ...), so it belongs to the string. Name-blind windows collide more on idioms, so they are longer.
import keyword

BLIND_WINDOW = 12
BLIND_SUFFIXES = {".py"}
_KEEP = set(keyword.kwlist)          # only keywords stay: a port may rename or shadow anything else, builtins included
_tok = re.compile(r"""(?P<s>(?:[A-Za-z_]\w*)?(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'))|(?P<n>\d[\d_]*(?:\.\d*)?(?:[eE][+-]?\d+)?)|(?P<i>[A-Za-z_]\w*)|(?P<o>\S)""")


def blind_line(line):
    out = []
    for m in _tok.finditer(line):
        if m.group("s") is not None:
            out.append("S")
        elif m.group("n") is not None:
            out.append("N")
        elif m.group("i") is not None:
            out.append(m.group("i") if m.group("i") in _KEEP else "I")
        else:
            out.append(m.group("o"))
    return "".join(out)


def _blind_source_lines(text, suffix):
    """like logical_lines, but on the raw text with whitespace kept inside a line, so tokens stay apart"""
    if suffix == ".py":
        text = _triple.sub("", text)
    marks = ("#",) if suffix in (".py", ".sh") else ("//",)
    out = []
    for l in text.splitlines():
        s = _strip_comment(l, marks).strip()
        if s:
            out.append(blind_line(s))
    return out


def blind_window_hashes(text, suffix):
    if suffix not in BLIND_SUFFIXES:
        return []
    L = _blind_source_lines(text, suffix)
    out = []
    for i in range(len(L) - BLIND_WINDOW + 1):
        h = int.from_bytes(hashlib.md5(("B\n" + "\n".join(L[i:i + BLIND_WINDOW])).encode("utf-8")).digest()[:5], "big")
        if h % SAMPLE == 0:
            out.append(h)
    return out
