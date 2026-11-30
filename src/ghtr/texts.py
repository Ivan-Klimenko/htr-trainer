"""Texts and states (spec catalogue): saves attached to their lines, cuts from the owner's fixes, each owner text with
the cut it belongs to (and the two-minute own-cut-fix carry), conflicts, the flag vocabulary and test-line states.
A cut is named by its outline (cuts.cut_id); the layout gives the first cut, each owner cut fix may add one, and the
current cut is the latest fix by (utc, n). An owner text belongs to the cut it was typed on, and also to a cut the owner
made within two minutes after saving it (Q4)."""
import tomllib
from datetime import datetime, timezone
from importlib.resources import files

from . import ledger
from .cuts import cut_id
from .split import TEST_ROLES
from .stops import BuildStopped

OWN_CUT_FIX_SECONDS = 120          # owner 2026-11-30, Q4: a cut fix within 2 minutes after a save is a look at the text
UNREADABLE = set("⁇ ")


def utc_moment(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def apply_cut_fixes(line):
    for save in line["saves"]:
        if save["kind"] != "cut fix":
            continue
        outline = save["fields"].get("corners") or save["fields"]["box"]
        cut = cut_id(outline)
        if cut not in {c["cut"] for c in line["cuts"]}:
            line["cuts"].append({"cut": cut, "outline": outline, "from": save["utc"], "by": f"ledger {save['n']}",
                                 "cutter": None})
        line["current_cut"] = cut

def text_entries(line):
    """Every owner text with the cut it belongs to: typed on it, or carried to a cut the owner made within the window."""
    fixes = [s for s in line["saves"] if s["kind"] == "cut fix"]
    entries = []
    for save in (s for s in line["saves"] if s["kind"] == "answer"):
        typed = {"cut": save["fields"]["cut"], "text": save["fields"]["text"], "ledger": save["n"],
                 "utc": save["utc"], "checked_by": "typed"}
        entries.append(typed)
        if str(save["fields"].get("at_kind", "")).startswith("the old ledger's recording time"):
            continue                   # a recording time is not the moment the owner acted: no own-cut-fix carry
        for fix in fixes:
            seconds = (utc_moment(fix["utc"]) - utc_moment(save["utc"])).total_seconds()
            fixed_cut = cut_id(fix["fields"].get("corners") or fix["fields"]["box"])
            if 0 <= seconds <= OWN_CUT_FIX_SECONDS and fixed_cut != typed["cut"]:
                entries.append({**typed, "cut": fixed_cut, "ledger": fix["n"], "utc": fix["utc"],
                                "checked_by": "own cut fix"})
    return sorted(entries, key=lambda e: (e["utc"], e["ledger"]))

def resolve_texts(line, conflicts):
    known = {c["cut"] for c in line["cuts"]}
    line["texts"] = []
    for entry in text_entries(line):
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

def test_state(line):
    """(state, one-sentence reason) of a test line: the first known flag in the vocabulary's order, else the text."""
    if line.get("unmatched") and line["starting_text"] is not None:
        return "needs a check", "no line of the new layout matches it."
    for value, row in FLAGS.items():
        if value in flags(line) and row.get("state"):           # a flag without a state (handwritten) sets none
            return row["state"], row["reason"]
    if line["text"] is not None and set(line["text"]) <= UNREADABLE:
        return "unreadable", "The owner could read no letter of this line on its current cut."
    if line["text"] is not None:
        return "in test", "The owner's text on the current cut is this line's label."
    if line["starting_text"] is not None:
        return "needs a check", "The owner's text was typed on an earlier picture; nobody has confirmed it on this cut."
    return "unanswered", "The owner has not typed this line yet."

def attach(routed, lines, by_key, accounting, conflicts):
    """Attach routed line saves to catalogue lines; a test card's answer on a non-test line, or the reverse, stops."""
    for target, saves_by_line in (("line", routed.lines), ("test line", routed.test_lines)):
        for about, saves in saves_by_line.items():
            line_id = by_key.get(about)
            for save in saves:
                row = accounting[save["kind"]]
                if line_id is None:
                    conflicts.append({"kind": "owner work attached to no line", "line": about, "ledger": save["n"]})
                    row["not_applied"].append({"line": about, "key": save["key"],
                                               "why": "saved, not applied: the layout has no such line"})
                    continue
                role = lines[line_id]["role"]
                if save["kind"] == "answer" and (target == "test line") != (role in TEST_ROLES):
                    raise BuildStopped(f"{about}: routed as a {target}, but its role is {role}")
                lines[line_id]["saves"].append(save)

def count_applied(lines, accounting):
    for line in lines.values():
        used = {e["ledger"] for e in line["texts"] if e["checked_by"] == "typed"}
        for save in line["saves"]:
            row = accounting[save["kind"]]
            if save["kind"] == "answer" and save["n"] not in used:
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


def settle_texts(line, conflicts):
    """The line's saves in order, its cuts from the owner's fixes, its texts per cut; unknown flag values are
    conflicts."""
    line["saves"].sort(key=lambda s: (s["utc"], s["n"]))
    apply_cut_fixes(line)
    resolve_texts(line, conflicts)
    for value in sorted(flags(line) - set(FLAGS)):
        conflicts.append({"kind": f"unknown flag value {value!r}", "line": line["label"], "ledger": None})


def test_states(lines):
    """How many test lines are in each state other than "in test"."""
    out = {}
    for line in lines.values():
        if line.get("state") not in (None, "in test"):
            out[line["state"]] = out.get(line["state"], 0) + 1
    return out
