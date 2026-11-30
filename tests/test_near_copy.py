"""No old code ported with edits (research session 2026-11-30; GOAL.md points 1 and 2 cover exact copies and links).

tests/data/old_project_windows.bin holds, as hashes only, the normalised 6-line code windows of every code file version in the
old project's git history (.py .sh .js .html .swift; comments, docstrings and blank lines removed; whitespace collapsed;
identifiers and literals kept; plain text processing, never parsing, so a broken or truncated paste is normalised like a whole
file; 1 window in 2 kept by hash, see tests/codewindows.py). Computed once on 2026-11-30.

Chosen to keep ordinary idioms out:
  - a window that appears in 4 or more different old files is dropped from the set (1,174 of 33,242: job boilerplate such as
    the env / set -e header, argparse blocks, json load / dump runs); a window made only of import lines is never hashed;
  - a file FAILS when it shares at least MIN_SHARED kept windows with the set AND they are at least MIN_SHARE of its kept
    windows. With 1 window in 2 kept, 3 shared windows mean about 11 consecutive old lines.
Known-bads below: an old function pasted with part of its names changed fails; the same job written fresh passes.

Name-blind set (research session 11-30: a port that renames identifiers was invisible to the windows above):
tests/data/old_project_blind_windows.bin, the same old Python history with every identifier replaced by one placeholder
(only Python keywords kept), every string by S and every number by N, operators and call structure kept; 12-line windows
(name-blind lines collide more, so longer windows), 1 in 2 kept by hash, windows seen in 4+ old files dropped (22 of 27,325),
the same fail rule. Measured 11-30 before adopting it: 12-line windows flag 0 of 154 standard-library files and 0 of 465
installed-package files (10-line windows flagged 3 of the 154, so 12 was chosen), 0 of this repo's files; and they catch a
plain old slice, the slice with every identifier renamed, the slice with two names replaced throughout, and a renamed,
truncated port.
"""
from pathlib import Path

import codewindows as CW

ROOT = Path(__file__).resolve().parent.parent
SET = ROOT / "tests" / "data" / "old_project_windows.bin"
BLIND_SET = ROOT / "tests" / "data" / "old_project_blind_windows.bin"
SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache"}
MIN_SHARED, MIN_SHARE = 3, 0.05


def verdict(text, suffix, old, blind=False):
    hs = (CW.blind_window_hashes if blind else CW.window_hashes)(text, suffix)
    shared = sum(1 for h in hs if h in old)
    return shared, len(hs), (shared >= MIN_SHARED and shared >= MIN_SHARE * max(len(hs), 1))


def near_copies(root, old, blind_old=None):
    """files that share too many windows with the old project, by the exact-name set and (if given) the name-blind set"""
    out = []
    for p in root.rglob("*"):
        if p.is_file() and p.suffix in CW.CODE_SUFFIXES and not (set(p.relative_to(root).parts) & SKIP_DIRS):
            text = p.read_text(encoding="utf-8", errors="replace")
            for kind, sset, blind in (("windows", old, False), ("name-blind windows", blind_old, True)):
                if sset is None:
                    continue
                shared, n, bad = verdict(text, p.suffix, sset, blind)
                if bad:
                    out.append(f"{p.relative_to(root)}: {shared} of {n} {kind} shared with the old project")
    return out


def test_window_set_is_present():
    """release: Nothing is taken from the old project"""
    assert len(CW.load_set(SET)) == 32068


def test_blind_window_set_is_present():
    """release: Nothing is taken from the old project"""
    assert len(CW.load_set(BLIND_SET)) == 27303


def test_no_file_is_a_near_copy_of_old_code():
    """release: Nothing is taken from the old project"""
    assert near_copies(ROOT, CW.load_set(SET), CW.load_set(BLIND_SET)) == []


OLD_FN = '''
def merge_rows(rows, owner, cut_at):
    out = {}
    for r in rows:
        key = (r["page"], r["line"])
        if key in owner and owner[key]["at"] >= cut_at.get(key, ""):
            out[key] = dict(r, text=owner[key]["text"], rule="owner")
        elif r.get("arbiter"):
            out[key] = dict(r, text=r["arbiter"], rule="arbiter")
        else:
            out[key] = dict(r, rule="base")
        out[key]["nfc"] = True
    counts = {}
    for v in out.values():
        counts[v["rule"]] = counts.get(v["rule"], 0) + 1
    missing = [k for k, v in out.items() if not v.get("text")]
    for k in missing:
        out[k]["rule"] = "empty"
        out[k]["text"] = ""
    order = sorted(out, key=lambda k: (k[0], k[1]))
    rows_out = [out[k] for k in order]
    return rows_out, counts
'''

PARTLY_RENAMED = OLD_FN.replace("merge_rows", "combine").replace("missing", "absent")

FRESH = '''
def choose_label(candidates):
    """the owner's text wins; then the arbiter; then the base label"""
    for source in ("owner", "arbiter", "base"):
        text = candidates.get(source)
        if text:
            return text, source
    raise ValueError("no label for this line")
'''


def test_known_bad_old_function_pasted_with_part_of_its_names_changed(tmp_path):
    """release: Nothing is taken from the old project
    Known-bad: an old function pasted with its names changed"""
    old = set(CW.window_hashes(OLD_FN, ".py"))
    (tmp_path / "labels.py").write_text("import json\n\n" + PARTLY_RENAMED)
    assert len(near_copies(tmp_path, old)) == 1


def test_known_good_the_same_job_written_fresh(tmp_path):
    """release: Nothing is taken from the old project"""
    old = set(CW.window_hashes(OLD_FN, ".py"))
    (tmp_path / "labels.py").write_text(FRESH)
    assert near_copies(tmp_path, old) == []


def test_comments_and_blank_lines_do_not_hide_a_paste(tmp_path):
    """release: Nothing is taken from the old project"""
    old = set(CW.window_hashes(OLD_FN, ".py"))
    disguised = "\n".join(l + ("   # reworded" if l.strip() else "\n") for l in OLD_FN.splitlines())
    (tmp_path / "x.py").write_text(disguised)
    assert len(near_copies(tmp_path, old)) == 1


def test_known_bad_truncated_paste_that_does_not_parse(tmp_path):
    """release: Nothing is taken from the old project

    found 11-30: a port cut mid-statement did not parse; a parsing normaliser treated it differently from the old set"""
    old = set(CW.window_hashes(OLD_FN, ".py"))
    broken = PARTLY_RENAMED[: PARTLY_RENAMED.index("order = sorted")] + "order = sorted(out, key=lambda k: (k[0],"
    (tmp_path / "x.py").write_text(broken)
    assert len(near_copies(tmp_path, old)) == 1


import keyword
import re


def _rename_all(text):
    names = {}

    def ren(m):
        w = m.group(0)
        if w in keyword.kwlist:
            return w
        names.setdefault(w, f"v{len(names)}")
        return names[w]
    return re.sub(r"(?<![\"'\w])[A-Za-z_]\w*", ren, text)


def test_known_bad_every_identifier_renamed(tmp_path):         # research session's plant 1
    """release: Nothing is taken from the old project"""
    old = set(CW.blind_window_hashes(OLD_FN, ".py"))
    (tmp_path / "x.py").write_text(_rename_all(OLD_FN))
    assert any("name-blind" in f for f in near_copies(tmp_path, set(), old))


def test_known_bad_two_names_replaced_throughout(tmp_path):     # research session's plant 2
    """release: Nothing is taken from the old project"""
    old = set(CW.blind_window_hashes(OLD_FN, ".py"))
    (tmp_path / "x.py").write_text(re.sub(r"\bout\b", "res", re.sub(r"\bkey\b", "k2", OLD_FN)))
    assert any("name-blind" in f for f in near_copies(tmp_path, set(), old))


def test_known_good_fresh_code_is_not_flagged_name_blind(tmp_path):
    """release: Nothing is taken from the old project"""
    old = set(CW.blind_window_hashes(OLD_FN, ".py"))
    (tmp_path / "x.py").write_text(FRESH)
    assert near_copies(tmp_path, set(), old) == []
