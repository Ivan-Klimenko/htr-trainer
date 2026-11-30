"""The catalogue (spec catalogue): one record per physical line, built from the pages, the cutter's layout, the split
and the owner ledger, starting from a fresh desk stamp.

A page is identified by the sha256 of its picture; a page stored under two names is one page. A line's id is its place:
"<page hash>:<the fingerprint of its first outline>"; the layout's line name is a label. A cut is named by its outline
(cuts.cut_id); the layout gives the first cut, each owner cut fix may add one, and the current cut is the latest fix by
(utc, n). An owner text belongs to the cut it was typed on, and also to a cut the owner made within two minutes after
saving it (Q4). A build that cannot be explained stops with BuildStopped.
"""
import hashlib
import json
import math
import tomllib
from dataclasses import dataclass
from importlib.resources import files
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, ledger, routing
from .cuts import cut_id
from .script import old_letters
from .roots import check_input, records_home
from .split import TEST_ROLES, check_change, from_record, load

OWN_CUT_FIX_SECONDS = 120          # owner 2026-11-30, Q4: a cut fix within 2 minutes after a save is a look at the text
STAMP_MINUTES = 60                 # spec ledger: a build starts from a desk stamp at most 60 minutes old
UNREADABLE = set("⁇ ")


class BuildStopped(Exception):
    pass


@dataclass
class Catalogue:
    pages: dict           # page hash -> {"doc", "names"}
    lines: dict           # line id -> line record
    conflicts: list       # {"kind", "line", "ledger"}
    accounting: dict      # kind of save -> {"saved", "applied", "recorded", "not_applied"}
    record: dict          # the build record


def utc_moment(text):
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def check_stamp(stamp, records, now):
    """The stamp is at most an hour old, and the ledger holds every collection up to the stamp's newest save."""
    taken = utc_moment(ledger.to_utc(stamp["taken_at"], "desk stamp"))
    if taken > now:
        ahead = math.ceil((taken - now).total_seconds() / 60)
        raise BuildStopped(f"desk stamp is from the future ({ahead} minutes ahead of this machine); check the clocks")
    age = int((now - taken).total_seconds() // 60)
    if age > STAMP_MINUTES:
        raise BuildStopped(f"desk stamp is {age} minutes old (at most {STAMP_MINUTES}); take a new stamp")
    held = {}
    for r in records:
        held[r["collection"]] = max(held.get(r["collection"], ""), r["utc"])
    for collection, newest in stamp["newest"].items():
        if held.get(collection, "") < ledger.to_utc(newest, f"desk stamp: {collection}"):
            raise BuildStopped(f"the ledger does not hold {collection} up to {newest}; sync and stamp again")


def read_pages(cfg, split):
    """page hash -> {"doc", "names"}; the same picture in documents of different roles stops the build."""
    folder = check_input(cfg, "pages", "read")
    pages = {}
    for path in sorted(folder.rglob("*.png")):
        name = path.relative_to(folder).as_posix()
        page = pages.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), {"names": []})
        page["names"].append(name)
    for page in pages.values():
        docs = sorted({n.split("/")[0] for n in page["names"]}, key=lambda d: (split.role(d) == "training", d))
        if len({split.role(d) for d in docs}) > 1:
            names = sorted(page["names"], key=lambda n: (split.role(n.split("/")[0]) == "training", n))
            raise BuildStopped(f"the same page is {' and '.join(names)}, in documents with different roles: "
                               f"{' and '.join(split.role(d) for d in docs)}")
        page["doc"] = docs[0]
    return pages


def read_layout(cfg, pages):
    """page hash -> {line name: outline} from the page's layout files (two names with different layouts stop the
    build), and the pages that have none."""
    folder = check_input(cfg, "layout", "read")
    out, without = {}, []
    for page_hash, page in pages.items():
        found = {}
        for name in page["names"]:
            path = folder / (name.removesuffix(".png") + ".json")
            if path.is_file():
                found[name] = json.loads(path.read_text(encoding="utf-8"))["lines"]
        names = sorted(found)
        for name in names[1:]:
            if found[name] != found[names[0]]:
                raise BuildStopped(f"{names[0]} and {name} have different layouts")
        if names:
            out[page_hash] = found[names[0]]
        else:
            without.append(page["names"][0])
    return out, sorted(without)


def new_lines(pages, layouts, split):
    """line id -> line record, and the key form "doc/page/line" of every page name -> line id."""
    lines, by_key = {}, {}
    for page_hash, layout in layouts.items():
        page = pages[page_hash]
        for name, outline in sorted(layout.items()):
            first = cut_id(outline)
            line_id = f"{page_hash}:{first}"
            label = f"{page['names'][0].removesuffix('.png')}/{name}"
            lines[line_id] = {"id": line_id, "page": page_hash, "page_names": page["names"], "doc": page["doc"],
                              "line": name, "label": label, "role": split.role(page["doc"]),
                              "cuts": [{"cut": first, "outline": outline, "from": None, "by": "layout"}],
                              "current_cut": first, "saves": [], "texts": [], "text": None, "starting_text": None}
            for page_name in page["names"]:
                by_key[f"{page_name.removesuffix('.png')}/{name}"] = line_id
    return lines, by_key


def apply_cut_fixes(line):
    for save in line["saves"]:
        if save["kind"] != "cut fix":
            continue
        outline = save["fields"].get("corners") or save["fields"]["box"]
        cut = cut_id(outline)
        if cut not in {c["cut"] for c in line["cuts"]}:
            line["cuts"].append({"cut": cut, "outline": outline, "from": save["utc"], "by": f"ledger {save['n']}"})
        line["current_cut"] = cut


def text_entries(line):
    """Every owner text with the cut it belongs to: typed on it, or carried to a cut the owner made within the window."""
    fixes = [s for s in line["saves"] if s["kind"] == "cut fix"]
    entries = []
    for save in (s for s in line["saves"] if s["kind"] == "answer"):
        typed = {"cut": save["fields"]["cut"], "text": save["fields"]["text"], "ledger": save["n"],
                 "utc": save["utc"], "checked_by": "typed"}
        entries.append(typed)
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
    for value, row in FLAGS.items():
        if value in flags(line):
            return row["state"], row["reason"]
    text = line["text"] if line["text"] is not None else (line["starting_text"] or {}).get("text", "")
    if old_letters(text):
        return "needs a check", f"old letter {old_letters(text)} in a modern-set line."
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


def build(cfg, ledger_home, stamp_path, now, previous=None):
    records = ledger.read(ledger_home)
    stamp = json.loads(Path(stamp_path).read_text(encoding="utf-8"))
    check_stamp(stamp, records, now)
    split = load(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), len(records))
    check_change(from_record(previous["split"]) if previous else None, split)
    pages = read_pages(cfg, split)
    layouts, without_layout = read_layout(cfg, pages)
    lines, by_key = new_lines(pages, layouts, split)
    routed = routing.resolve(records, routing.load_rules())
    accounting = {kind: {"saved": 0, "applied": 0, "recorded": 0, "not_applied": []} for kind in ledger.KINDS.values()}
    for r in records:
        accounting[r["kind"]]["saved"] += 1
    for record, reason in routed.unrouted:
        accounting[record["kind"]]["not_applied"].append({"line": None, "key": record["key"], "why": reason})
    for answer in routed.card_answers:
        accounting[answer["record"]["kind"]]["recorded"] += 1
    conflicts = []
    attach(routed, lines, by_key, accounting, conflicts)
    test_states = {}
    for line in lines.values():
        line["saves"].sort(key=lambda s: (s["utc"], s["n"]))
        apply_cut_fixes(line)
        resolve_texts(line, conflicts)
        for value in sorted(flags(line) - set(FLAGS)):
            conflicts.append({"kind": f"unknown flag value {value!r}", "line": line["label"], "ledger": None})
        if line["role"] in TEST_ROLES:
            state, reason = test_state(line)
            if state is None:
                raise BuildStopped(f"{line['label']}: no state")
            line["state"], line["reason"] = state, reason
            if state != "in test":
                test_states[state] = test_states.get(state, 0) + 1
    count_applied(lines, accounting)
    record = {"version": __version__, "built_at": now.astimezone(timezone.utc).isoformat(), "stamp": stamp,
              "ledger_head": ledger.head(records), "ledger_count": len(records),
              "added_since_previous": len(records) - (previous["ledger_count"] if previous else 0),
              "split": split.rows, "pages": len(pages), "pages_without_layout": without_layout, "lines": len(lines), "conflicts": len(conflicts),
              "test_states": test_states}
    return Catalogue(pages, lines, conflicts, accounting, record)


def write(folder, catalogue):
    """build.json (the build record and the accounting), catalogue.jsonl (one line per record), conflicts.json."""
    folder = Path(folder)
    build_record = {**catalogue.record, "accounting": catalogue.accounting, "pages_index": catalogue.pages}
    (folder / "build.json").write_text(json.dumps(build_record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rows = (json.dumps(catalogue.lines[k], ensure_ascii=False, sort_keys=True) + "\n" for k in sorted(catalogue.lines))
    (folder / "catalogue.jsonl").write_text("".join(rows), encoding="utf-8")
    (folder / "conflicts.json").write_text(json.dumps(catalogue.conflicts, ensure_ascii=False, indent=1) + "\n",
                                           encoding="utf-8")


def stand_in_stamp(records, taken_at):
    """What the desk's stamp would be right after a sync of these records (the rehearsal's stand-in desk)."""
    newest = {}
    for r in records:
        newest[r["collection"]] = max(newest.get(r["collection"], ""), r["utc"])
    return {"taken_at": taken_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "newest": newest}


def read_build(folder):
    """A written catalogue build, read back (for checks that run after the build)."""
    folder = Path(folder)
    build_record = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    lines = {}
    for text in (folder / "catalogue.jsonl").read_text(encoding="utf-8").splitlines():
        line = json.loads(text)
        lines[line["id"]] = line
    conflicts = json.loads((folder / "conflicts.json").read_text(encoding="utf-8"))
    accounting = build_record.pop("accounting")
    pages = build_record.pop("pages_index")
    return Catalogue(pages, lines, conflicts, accounting, build_record)
