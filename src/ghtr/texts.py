"""Texts and states (spec catalogue): saves attached to their lines, cuts from the owner's fixes, each owner text with
the cut it belongs to (and the two-minute own-cut-fix carry), conflicts, the flag vocabulary and test-line states.
A cut is named by its outline (cuts.cut_id); the layout gives the first cut, each owner cut fix may add one, and the
current cut is the latest fix by (utc, n). An owner text belongs to the cut it was typed on, and also to a cut the owner
made after saving it: within two minutes (Q4), or later at any distance in time (decision 5, 2026-12-01: "if I fix a
boxes, I control consistency with the labels by myself"). Only the owner's own cut fixes carry a text; a cutter's re-cut
never does."""
import re
import tomllib
import unicodedata
from datetime import datetime, timezone
from importlib.resources import files

from . import ledger
from .cuts import cut_id
from .oldtest import NO_OWNER_TEXT
from .split import TEST_ROLES
from .stops import BuildStopped

OWN_CUT_FIX_SECONDS = 120          # owner 2026-11-30, Q4: a cut fix within 2 minutes after a save is a look at the text
LATER_OWN_FIX = "the owner's later cut fix"     # decision 5 (2026-12-01): the owner's fix at any distance carries the text
UNREADABLE = set("⁇ ")
NFC_NOTE = ("the saved text was not NFC: normalised to NFC (canonical composition only), "
            "otherwise as saved")


def utc_moment(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


OLD_DESK_UNIT = "corners in page-relative units of the old desk"
SCALED = "corners scaled from the old desk's page-relative units"
PAST_THE_PAGE = 0.25      # a named value nobody decided: real fixes reach at most 0.028 of the page past it
IMPORTED_RULE = "cut assigned from the old catalogue's rule (an imported answer named no cut)"
LATER_FIX_RULE = ("cut assigned by the owner's decision 5: a text saved before the line's first cut fix belongs to "
                  "that fix")


def old_desk_units(fields):
    """A fix in the old desk's page-relative units, because the save says so: its unit, or its import from the old
    ledger (the ledger applied before the unit was written carries the import's provenance)."""
    if not fields.get("corners"):
        return False
    return fields.get("unit") == OLD_DESK_UNIT or str(fields.get("imported_from", "")).startswith("old ledger")


def fix_outline(save, line, page_size):
    fields = save["fields"]
    if not old_desk_units(fields):
        return fields.get("corners") or fields["box"], None
    if any(not -PAST_THE_PAGE <= v <= 1 + PAST_THE_PAGE for point in fields["corners"] for v in point):
        raise BuildStopped(f"{line['label']}: ledger {save['n']}: a cut fix in the old desk's units with a corner "
                           f"more than {PAST_THE_PAGE} of the page outside it")
    if page_size is None:
        raise BuildStopped(f"{line['label']}: ledger {save['n']}: the page's size is needed to scale the fix")
    w, h = page_size(line)
    outline = [[x * w, y * h] for x, y in fields["corners"]]
    return outline, SCALED                    # past the page a little: the picture repeats the edge, as for layouts


def held_why(on_cut, current):
    return f"held: saved on cut {on_cut}, the line is now on cut {current}"


NOT_A_LINE_OF_THIS_BUILD = "saved, not applied: not a line of this build"
NO_CORNERS = "a cut fix without its four corners"


OFF_PAGE = "a cut fix with a corner off the page, past where its cut's corners lay: not applied"


def off_page(outline, line, on_cut, page_size):
    """Whether an owner's fix (page pixels) puts a corner off the page further than the corners of the cut it was saved
    on already lay (release 39 fix: the desk holds drags there; a corner past it would stop the pictures)."""
    from .cuts import corners

    w, h = page_size(line)
    cut = next((c for c in line["cuts"] if c["cut"] == (on_cut or line["current_cut"])), None)
    stored = corners(cut["outline"]) if cut and cut.get("outline") else []
    xs, ys = [p[0] for p in stored], [p[1] for p in stored]
    lo = [min([0] + xs), min([0] + ys)]
    hi = [max([w] + xs), max([h] + ys)]
    return any(not lo[0] - 1 <= x <= hi[0] + 1 or not lo[1] - 1 <= y <= hi[1] + 1 for x, y in corners(outline))


def apply_cut_fixes(line, page_size=None, conflicts=None):
    fix_cuts = {}
    for save in line["saves"]:
        if save["kind"] != "cut fix":
            continue
        on_cut = save["fields"].get("on_cut")
        if on_cut is not None and on_cut != line["current_cut"]:     # a named desk's fix made on another cut: held
            save["held"] = held_why(on_cut, line["current_cut"])
            continue
        if str(save.get("key", "")).startswith("named/") and not save["fields"].get("corners"):   # box: earlier keys
            save["not_applied"] = NO_CORNERS
            continue
        outline, note = fix_outline(save, line, page_size)
        if page_size is not None and note is None and off_page(outline, line, on_cut, page_size):
            save["not_applied"] = OFF_PAGE              # a build check naming the line, never a stop
            if conflicts is not None:
                conflicts.append({"kind": "owner cut fix off the page, not applied", "line": line["label"],
                                  "ledger": save["n"]})
            continue
        cut = cut_id(outline)
        fix_cuts[save["n"]] = cut
        if cut not in {c["cut"] for c in line["cuts"]}:
            entry = {"cut": cut, "outline": outline, "from": save["utc"], "by": f"ledger {save['n']}", "cutter": None}
            if note:
                entry["note"] = note
            line["cuts"].append(entry)
        line["current_cut"] = cut
    return fix_cuts


def assign_imported_cuts(line, fix_cuts, conflicts):
    """An imported answer names no cut: the old catalogue held it for the owner's fix its for_cut_at names, else for the
    owner's latest fix saved before it, else for the line's layout cut; on a line with neither, the owner's first cut
    fix saved after it (decision 5, at any distance in time)."""
    layout_cuts = [c["cut"] for c in line["cuts"] if not str(c["by"]).startswith("ledger")]
    fixes = [s for s in line["saves"] if s["kind"] == "cut fix" and not s.get("held") and not s.get("not_applied")]
    for save in line["saves"]:
        if save["kind"] != "answer" or save["fields"].get("cut"):
            continue
        wanted = (save["fields"].get("old") or {}).get("for_cut_at")
        if wanted:
            at = ledger.to_utc(wanted, f"ledger {save['n']}: for_cut_at")
            fix = next((f for f in fixes if f["utc"] == at), None)
            if fix is None:
                conflicts.append({"kind": "owner text not placed: the fix it was typed for is not in the ledger",
                                  "line": line["label"], "ledger": save["n"]})
                continue
            cut = fix_cuts[fix["n"]]
        else:
            before = [f for f in fixes if f["utc"] <= save["utc"]]
            cut = fix_cuts[before[-1]["n"]] if before else (layout_cuts[-1] if layout_cuts else None)
            after = [f for f in fixes if f["utc"] > save["utc"]]
            if cut is None and after:                   # decision 5: the text belongs to the fix saved after it
                save["fields"] = {**save["fields"], "cut": fix_cuts[after[0]["n"]], "cut_assigned": LATER_FIX_RULE}
                continue
        if cut is None:
            conflicts.append({"kind": "owner text not placed: the line has no cut", "line": line["label"],
                              "ledger": save["n"]})
            continue
        save["fields"] = {**save["fields"], "cut": cut, "cut_assigned": IMPORTED_RULE}

def text_entries(line, fix_cuts=None):
    """Every owner text with the cut it belongs to: typed on it, or carried to a cut the owner's own fix made after it
    (within the window: "own cut fix"; later, at any distance: decision 5), the fix's cut from the one map
    apply_cut_fixes made."""
    fix_cuts = fix_cuts if fix_cuts is not None else apply_cut_fixes(dict(line, cuts=list(line.get("cuts", []))))
    fixes = [s for s in line["saves"] if s["kind"] == "cut fix" and not s.get("held") and not s.get("not_applied")]
    entries = []
    for save in (s for s in line["saves"] if s["kind"] == "answer" and "cut" in s["fields"]):   # unplaced: a conflict
        text = save["fields"]["text"]
        typed = {"cut": save["fields"]["cut"], "text": text, "ledger": save["n"], "utc": save["utc"],
                 "checked_by": "typed"}
        if isinstance(text, str) and unicodedata.normalize("NFC", text) != text:
            typed["text"] = unicodedata.normalize("NFC", text)       # NFC only (never NFKC, never a case change)
            typed["normalised"] = NFC_NOTE
        entries.append(typed)
        if str(save["fields"].get("at_kind", "")).startswith("the old ledger's recording time"):
            continue                   # a recording time is not the moment the owner acted: no own-cut-fix carry
        for fix in fixes:
            seconds = (utc_moment(fix["utc"]) - utc_moment(save["utc"])).total_seconds()
            fixed_cut = fix_cuts[fix["n"]]
            if seconds < 0 or fixed_cut == typed["cut"]:
                continue
            entries.append({**typed, "cut": fixed_cut, "ledger": fix["n"], "utc": fix["utc"],
                            "checked_by": "own cut fix" if seconds <= OWN_CUT_FIX_SECONDS else LATER_OWN_FIX})
    return sorted(entries, key=lambda e: (e["utc"], e["ledger"]))

def resolve_texts(line, conflicts, fix_cuts=None):
    known = {c["cut"] for c in line["cuts"]}
    line["texts"] = []
    for entry in text_entries(line, fix_cuts):
        if entry["cut"] not in known:
            conflicts.append({"kind": "answer on a cut the line does not have", "line": line["label"],
                              "ledger": entry["ledger"]})
            continue
        line["texts"].append(entry)
    typed = {}
    for e in (e for e in line["texts"] if e["checked_by"] == "typed"):
        same = typed.setdefault((e["cut"], e["utc"]), set())
        same.add(e["text"])
        if len(same) == 2:
            conflicts.append({"kind": "two owner texts on one cut at the same time", "line": line["label"],
                              "ledger": e["ledger"]})
    on_current = [e for e in line["texts"] if e["cut"] == line["current_cut"]]
    line["text"] = on_current[-1]["text"] if on_current else None
    if not on_current and line["texts"]:
        earlier = line["texts"][-1]
        line["starting_text"] = {"text": earlier["text"], "cut": earlier["cut"], "note": "typed on an earlier picture"}

def load_flags():
    """The flag vocabulary (flags.toml in this package): value -> {"meaning", "state", "reason"}, in order."""
    return tomllib.loads(files("ghtr").joinpath("flags.toml").read_text(encoding="utf-8"))

FLAGS = load_flags()

def flags(line):
    return {s["fields"].get("flag") for s in line["saves"] if s["kind"] == "flag"}

def state_flag(line):
    """The flag that decides a line's state: the first known flag with a state in the vocabulary's order (a flag
    without a state, handwritten, sets none), or None."""
    return next((value for value, row in FLAGS.items() if value in flags(line) and row.get("state")), None)


def test_state(line):
    """(state, one-sentence reason) of a test line: the first known flag in the vocabulary's order, else the text. The
    owner's exclusion belongs to the line and stays in force whatever happens to its cut (decision of 2026-12-01), so an
    excluding flag decides before a new layout's missing match."""
    flag = state_flag(line)
    if flag is not None and FLAGS[flag]["state"] == "excluded":
        return FLAGS[flag]["state"], FLAGS[flag]["reason"]
    if line.get("unmatched") and line["starting_text"] is not None:
        return "needs a check", "no line of the new layout matches it."
    if flag is not None:
        return FLAGS[flag]["state"], FLAGS[flag]["reason"]
    if line.get("no_owner_text"):                               # a frozen old-test line the owner never typed
        return NO_OWNER_TEXT, NO_OWNER_TEXT
    if line["text"] is not None and set(line["text"]) <= UNREADABLE:
        return "unreadable", "The owner could read no letter of this line on its current cut."
    if line["text"] is not None:
        return "in test", "The owner's text on the current cut is this line's label."
    if line["starting_text"] is not None:
        return "needs a check", "The owner's text was typed on an earlier picture; nobody has confirmed it on this cut."
    return "unanswered", "The owner has not typed this line yet."

OLD_PAGE_ID = re.compile(r"^[0-9a-f]{16}$")
TEACHER_STEM = re.compile(r"^teacher__(?P<doc>.+)__(?P<page>[^_]+(?:_[^_]+)*)__(?P<line>l\d+)$")
NOT_CHECKABLE = "not checkable in this build (no layout yet)"


def placed_key(about, page_map, old_entries=None):
    """A line key with an old page id (md5[:16] of the page) -> the key by the page's name; (key, why not placed)."""
    parts = about.split("/")
    if len(parts) == 3 and parts[1] == "teacher":               # the old desk's teacher cards: the whole stem
        m = TEACHER_STEM.match(parts[2])
        if m is None:
            return about, "saved, not applied: a teacher stem that does not parse"
        if m["doc"] != parts[0]:
            return about, f"saved, not applied: the teacher stem names another document ({m['doc']})"
        return f"{parts[0]}/{m['page']}/{m['line']}", None
    if len(parts) == 3 and parts[1] == "old":
        from .oldtest import label_of_stem

        label = label_of_stem(parts[0], parts[2], old_entries or [])
        if label is not None:                  # the old-test input names the stem: its line
            return label, None
        return about, "saved, not applied: an old-form key (old), not placed in this build"
    if len(parts) == 3 and OLD_PAGE_ID.match(parts[1]):
        name = (page_map or {}).get(parts[1])
        if name is None:
            return about, f"saved, not applied: no page for the old page id {parts[1]}"
        return f"{name.rsplit('.', 1)[0]}/{parts[2]}", None
    return about, None


def attach(routed, lines, by_key, accounting, conflicts, page_map=None, no_layout=(), old_entries=None):
    """Attach routed line saves to catalogue lines; a test card's answer on a non-test line, or the reverse, stops. A
    save keyed by an old page id goes through the page map, one keyed by an old stem through the old-test input; a save
    on a page without a layout is counted as not checkable in this build. -> how many saves were not checkable."""
    not_checkable = 0
    no_layout = {name.rsplit(".", 1)[0] for name in no_layout}
    for target, saves_by_line in (("line", routed.lines), ("test line", routed.test_lines)):
        for about, saves in saves_by_line.items():
            named = saves[0]["key"].startswith("named/")      # the desk for named lines: about is the line's id
            if named:
                for save in saves:
                    if about in lines:
                        lines[about]["saves"].append(save)
                    else:
                        accounting[save["kind"]]["not_applied"].append(
                            {"line": about, "key": save["key"], "why": NOT_A_LINE_OF_THIS_BUILD})
                continue
            about, why = placed_key(about, page_map, old_entries)
            line_id = by_key.get(about) if why is None else None
            for save in saves:
                row = accounting[save["kind"]]
                if why is not None:
                    row["not_applied"].append({"line": about, "key": save["key"], "why": why})
                    continue
                if line_id is None and about.rsplit("/", 1)[0] in no_layout:
                    row["not_applied"].append({"line": about, "key": save["key"], "why": NOT_CHECKABLE})
                    not_checkable += 1
                    continue
                if line_id is None:
                    conflicts.append({"kind": "owner work attached to no line", "line": about, "ledger": save["n"]})
                    row["not_applied"].append({"line": about, "key": save["key"],
                                               "why": "saved, not applied: the layout has no such line"})
                    continue
                role = lines[line_id]["role"]
                if save["kind"] == "answer" and (target == "test line") != (role in TEST_ROLES):
                    raise BuildStopped(f"{about}: routed as a {target}, but its role is {role}")
                lines[line_id]["saves"].append(save)
    return not_checkable


def owner_text_counts(lines, conflicts, not_checkable_answers):
    """Owner texts by what became of them: the current text on the current cut, on an owner fix, a starting text that
    needs a check, not placed, not checkable in this build."""
    out = {"current": 0, "on an owner fix": 0, "carried by the two-minute rule": 0, "needs a check": 0,
           "not placed": 0, "not checkable": not_checkable_answers}
    for line in lines.values():
        if not any(s["kind"] == "answer" for s in line["saves"]):
            continue
        if line.get("text") is not None:
            last = [e for e in line.get("texts", []) if e["cut"] == line["current_cut"]]
            if last and last[-1]["checked_by"] == "own cut fix":
                out["carried by the two-minute rule"] += 1
                continue
            cut = next((c for c in line["cuts"] if c["cut"] == line["current_cut"]), {})
            out["on an owner fix" if str(cut.get("by", "")).startswith("ledger") else "current"] += 1
        elif line.get("starting_text"):
            out["needs a check"] += 1
    out["not placed"] = sum(1 for c in conflicts if str(c.get("kind", "")).startswith("owner text not placed"))
    return out

def count_applied(lines, accounting):
    for line in lines.values():
        used = {e["ledger"] for e in line["texts"] if e["checked_by"] == "typed"}
        for save in line["saves"]:
            row = accounting[save["kind"]]
            if save.get("held") or save.get("not_applied"):     # a named desk's save held, or no rule applies it
                row["not_applied"].append({"line": line["label"], "key": save["key"],
                                           "why": save.get("held") or save["not_applied"]})
            elif save["kind"] == "answer" and save["n"] not in used:
                row["not_applied"].append({"line": line["label"], "key": save["key"],
                                           "why": "saved, not applied: an answer on a cut the line does not have"})
            else:
                row["applied"] += 1


def start_accounting(records, routed):
    """Per save kind: saved, applied, recorded on a card question, and every save not applied with why."""
    accounting = {kind: {"saved": 0, "applied": 0, "recorded": 0, "not_applied": []} for kind in ledger.KINDS.values()}
    for r in records:
        accounting[r["kind"]]["saved"] += 1
    for record, reason in routed.unrouted:
        accounting[record["kind"]]["not_applied"].append({"line": None, "key": record["key"], "why": reason})
    for answer in routed.card_answers:
        accounting[answer["record"]["kind"]]["recorded"] += 1
    return accounting


def settle_texts(line, conflicts, page_size=None):
    """The line's saves in order, its cuts from the owner's fixes, its texts per cut; unknown flag values are
    conflicts."""
    line["saves"].sort(key=lambda s: (s["utc"], s["n"]))
    fix_cuts = apply_cut_fixes(line, page_size, conflicts)
    assign_imported_cuts(line, fix_cuts, conflicts)
    resolve_texts(line, conflicts, fix_cuts)
    for value in sorted(flags(line) - set(FLAGS)):
        conflicts.append({"kind": f"unknown flag value {value!r}", "line": line["label"], "ledger": None})


def texts_on_a_later_fix(lines):
    """The lines with an owner text placed on a cut fix saved after it (decision 5): count and labels."""
    labels = sorted(x["label"] for x in lines.values() if any(
        s["kind"] == "answer" and s["fields"].get("cut_assigned") == LATER_FIX_RULE for s in x["saves"]))
    return {"count": len(labels), "lines": labels}


def test_states(lines):
    """How many test lines are in each state other than "in test"."""
    out = {}
    for line in lines.values():
        if line.get("state") not in (None, "in test"):
            out[line["state"]] = out.get(line["state"], 0) + 1
    return out


# --- The owner's dated words (2026-12-02: the owner's latest word is the line's text, both ways) -----------------------

TEXT_SOURCES = "text_sources.jsonl"      # records: the owner's dated words for a line's text (`ghtr records text-source`)
OVERTAKEN = "overtaken by the owner's later save"
DATED_WORDS = "the owner's dated words"


def read_text_sources(path):
    """The text-source records (one JSON object per line), or [] without the file."""
    import json
    from pathlib import Path

    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def last_text_save(line):
    """The UTC moment of the line's last ledger save that carries a text, or None."""
    return max((s["utc"] for s in line["saves"] if s["kind"] == "answer" and str(s["fields"].get("text", "")).strip()),
               default=None)


def apply_dated_sources(lines, records):
    """Each line's dated owner-word sources (an old-test entry's {"source", "at"} text source; the text-source records
    by line): the latest one later than the line's last ledger text save is the line's text, named as its source; one a
    later ledger save has overtaken is not applied and is listed. -> (overtaken, records naming no line)."""
    by_line, labels = {}, {x["label"]: x for x in lines.values()}
    not_placed = []
    for r in records:
        if r["line"] in labels:
            by_line.setdefault(r["line"], []).append(({"source": r["source"], "at": r["at"]}, r["text"]))
        else:
            not_placed.append({"line": r["line"], "source": r["source"], "at": r["at"],
                               "why": "names no line of this build"})
    overtaken = []
    for line in sorted(lines.values(), key=lambda x: x["label"]):
        entry = line.get("old_test") or {}
        sources = ([(entry["text_source"], entry["text"])] if isinstance(entry.get("text_source"), dict) else [])
        sources += by_line.get(line["label"], [])
        if not sources:
            continue
        last, best = last_text_save(line), None
        for source, text in sources:
            at = ledger.to_utc(source["at"], f"{line['label']}: a text source")
            if last is not None and at <= last:
                overtaken.append({"line": line["label"], "source": source, "ledger_at": last, "why": OVERTAKEN})
            elif best is None or at > best[0]:
                best = (at, source, text)
        if best is not None:
            at, source, text = best
            line["text"], line["text_source"], line["starting_text"] = text, source, None
            line["texts"] = list(line.get("texts", [])) + [
                {"cut": line["current_cut"], "text": text, "ledger": None, "utc": at, "checked_by": DATED_WORDS}]
    return overtaken, not_placed
