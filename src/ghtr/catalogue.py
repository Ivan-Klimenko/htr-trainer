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
from .pictures import PictureError, box_of, make, summary, turned
from .roots import check_input, records_home, write_record
from .split import TEST_ROLES, check_change, check_source, from_record, load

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
    """page hash -> {"cutter", "lines": {name: outline}, "bands": {name: [top, bottom]}} from the page's layout files
    (two names with different layouts stop the build; a layout must name its cutter version), and the pages without."""
    folder = check_input(cfg, "layout", "read")
    out, without = {}, []
    for page_hash, page in pages.items():
        found = {}
        for name in page["names"]:
            path = folder / (name.removesuffix(".png") + ".json")
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                if not data.get("cutter"):
                    raise BuildStopped(f"{name.removesuffix('.png')}.json names no cutter version")
                found[name] = {"cutter": data["cutter"], "lines": data["lines"], "bands": data.get("bands", {})}
        names = sorted(found)
        for name in names[1:]:
            if found[name] != found[names[0]]:
                raise BuildStopped(f"{names[0]} and {name} have different layouts")
        if names:
            out[page_hash] = found[names[0]]
        else:
            without.append(page["names"][0])
    return out, sorted(without)


def load_cutters(cfg, ledger_count):
    """The cutter versions (records file): retired versions, the documents the owner checked and re-cut by hand, and
    the documents a new cutter version is applied to by decision; each with its source."""
    path = records_home(cfg, "cutters.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    decisions = records_home(cfg, "decisions")
    for group in ("hand_checked", "apply"):
        for doc, row in data.get(group, {}).items():
            check_source(doc, row.get("source"), decisions, ledger_count)
    return {"retired": set(data.get("retired", [])), "hand_checked": sorted(data.get("hand_checked", {})),
            "apply": {doc: row["cutter"] for doc, row in data.get("apply", {}).items()}}


def load_registry(cfg):
    path = records_home(cfg, "lines.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def iou(a, b):
    a, b = box_of(a), box_of(b)
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    inter = max(0, w) * max(0, h)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0


def match(registered, layout_lines):
    """Registered line -> new layout name by overlap (IoU >= 0.5, best first); -> (pairs, unmatched registered)."""
    pairs, used = {}, set()
    scored = sorted(((iou(r["outline"], o), r["id"], name) for r in registered for name, o in layout_lines.items()),
                    reverse=True)
    for score, line_id, name in scored:
        if score >= 0.5 and line_id not in pairs and name not in used:
            pairs[line_id] = name
            used.add(name)
    return pairs, [r for r in registered if r["id"] not in pairs]


def make_line(line_id, page_hash, page, name, cuts, split, band):
    return {"id": line_id, "page": page_hash, "page_names": page["names"], "doc": page["doc"], "line": name,
            "label": f"{page['names'][0].removesuffix('.png')}/{name}", "role": split.role(page["doc"]),
            "cuts": cuts, "current_cut": cuts[-1]["cut"], "band": band, "saves": [], "texts": [], "text": None,
            "starting_text": None, "unmatched": False}


def layout_cut(outline, cutter, by):
    return {"cut": cut_id(outline), "outline": outline, "from": None, "by": by, "cutter": cutter}


def keep_unmatched(lines, unmatched):
    """Registered lines the new layout does not match stay, with their outline, needing a check."""
    for line in unmatched:
        lines[line["id"]] = line


def page_lines(page_hash, page, layout, registered, cutters, split):
    """The lines of one page: the layout's when the page is new or a new cutter is applied by decision (matched to
    the registry by place); else the registry's cuts. -> (lines, unmatched lines, the cutter change or None)."""
    lines, unmatched, change = {}, [], None
    applied = registered is None or layout["cutter"] == registered["cutter"] or \
        cutters["apply"].get(page["doc"]) == layout["cutter"]
    if registered is not None and layout["cutter"] != registered["cutter"]:
        change = {"cutter": layout["cutter"], "applied": applied}
    if registered is None:
        for name, outline in sorted(layout["lines"].items()):
            line_id = f"{page_hash}:{cut_id(outline)}"
            lines[line_id] = make_line(line_id, page_hash, page, name, [layout_cut(outline, layout["cutter"], "layout")],
                                       split, layout["bands"].get(name))
        return lines, unmatched, change
    history = {r["id"]: [layout_cut(o, c, "earlier cutter") for o, c in r["history"]] for r in registered["lines"]}
    if not applied:
        for r in registered["lines"]:
            cuts = history[r["id"]][:-1] + [layout_cut(r["outline"], registered["cutter"], "layout")]
            lines[r["id"]] = make_line(r["id"], page_hash, page, r["name"], cuts, split, r.get("band"))
        pairs, _ = match(registered["lines"], layout["lines"])
        for r in registered["lines"]:
            lines[r["id"]]["next_outline"] = layout["lines"].get(pairs.get(r["id"]))
        return lines, unmatched, change
    pairs, missing = match(registered["lines"], layout["lines"])
    names = {name: line_id for line_id, name in pairs.items()}
    for name, outline in sorted(layout["lines"].items()):
        line_id = names.get(name, f"{page_hash}:{cut_id(outline)}")
        cuts = [c for c in history.get(line_id, []) if c["cut"] != cut_id(outline)] + \
            [layout_cut(outline, layout["cutter"], "layout")]
        lines[line_id] = make_line(line_id, page_hash, page, name, cuts, split, layout["bands"].get(name))
    for r in missing:
        line = make_line(r["id"], page_hash, page, r["name"], history[r["id"]], split, r.get("band"))
        line["unmatched"] = True
        unmatched.append(line)
    return lines, unmatched, change


def new_lines(pages, layouts, split, registry, cutters):
    """line id -> line record, the key form "doc/page/line" of every page name -> line id, and per document the
    cutter version waiting for (or applied by) a decision."""
    lines, by_key, changes = {}, {}, {}
    for page_hash, layout in layouts.items():
        page = pages[page_hash]
        made, unmatched, change = page_lines(page_hash, page, layout, registry.get(page_hash), cutters, split)
        lines.update(made)
        keep_unmatched(lines, unmatched)
        if change:
            changes[page["doc"]] = change
        for line in list(made.values()) + unmatched:
            if line["id"] in lines:
                for page_name in page["names"]:
                    by_key.setdefault(f"{page_name.removesuffix('.png')}/{line['line']}", line["id"])
    vanished = [(pages[h], r) for h, registered in registry.items() if h in layouts
                for r in registered["lines"] if r["id"] not in lines]
    return lines, by_key, changes, vanished


def register_lines(cfg, catalogue):
    """Write the line registry (records file): per page its cutter and each line's id, name, outline, band and the
    history of its cutter outlines; a re-cut keeps ids by place."""
    registry = load_registry(cfg)
    for line in catalogue.lines.values():
        page = registry.setdefault(line["page"], {"cutter": None, "lines": []})
        layout_cuts = [c for c in line["cuts"] if c["by"] in ("layout", "earlier cutter")]
        if not layout_cuts:
            continue
        current = layout_cuts[-1]
        page["cutter"] = current["cutter"] if not line["unmatched"] else page["cutter"] or current["cutter"]
        row = {"id": line["id"], "name": line["line"], "outline": current["outline"], "band": line.get("band"),
               "history": [[c["outline"], c["cutter"]] for c in layout_cuts]}
        page["lines"] = [r for r in page["lines"] if r["id"] != line["id"]] + [row]
    write_record(records_home(cfg, "lines.json"), (json.dumps(registry, indent=1) + "\n").encode("utf-8"))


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
        if value in flags(line):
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


def stop_if_owner_lines_vanished(vanished, routed):
    """A registered line the new build does not hold stops it when the owner saved anything on it."""
    saved = set(routed.lines) | set(routed.test_lines)
    for page, r in vanished:
        keys = [f"{name.removesuffix('.png')}/{r['name']}" for name in page["names"]]
        if any(k in saved for k in keys):
            raise BuildStopped(f"an owner-labelled line vanished: {keys[0]}")


def current_entry(line):
    return next(c for c in line["cuts"] if c["cut"] == line["current_cut"])


def settle_cut(line, cutters, page_bytes):
    """After the texts: an unmatched line's text on a cutter cut goes to a check; the old-cutter mark, the turned
    angle and the pictures of the current cut."""
    current = current_entry(line)
    if line["unmatched"] and line["text"] is not None and current["by"] in ("layout", "earlier cutter"):
        line["starting_text"] = {"text": line["text"], "cut": line["current_cut"], "note": "typed on an earlier picture"}
        line["text"] = None
    line["old_cutter"] = current["by"] in ("layout", "earlier cutter") and current["cutter"] in cutters["retired"]
    line["cutter"] = next((c["cutter"] for c in reversed(line["cuts"]) if c["cutter"]), None)
    line["turned"] = turned(current["outline"])
    try:
        line["pictures"] = summary(make(page_bytes(line), current["outline"], line.get("band")))
    except PictureError as e:
        raise BuildStopped(f"{line['label']}: the picture of its cut cannot be made ({e})") from None


def cutter_changes(changes, lines):
    """Per document with a new cutter version: how many owner-labelled lines it sends (or would send) to a check."""
    out = {}
    for doc, change in changes.items():
        mine = [x for x in lines.values() if x["doc"] == doc]
        if change["applied"]:
            count = sum(1 for x in mine if x["text"] is None and x["starting_text"] and
                        next(c for c in x["cuts"] if c["cut"] == x["starting_text"]["cut"])["by"] == "earlier cutter")
            count += sum(1 for x in mine if x["unmatched"] and x["starting_text"] and
                         next(c for c in x["cuts"] if c["cut"] == x["starting_text"]["cut"])["by"] == "layout")
        else:
            count = sum(1 for x in mine if x["text"] is not None and current_entry(x)["by"] == "layout"
                        and (x.get("next_outline") is None or cut_id(x["next_outline"]) != x["current_cut"]))
        out[doc] = {"cutter": change["cutter"], "would_need_check": count, "applied": change["applied"]}
    return out


def build(cfg, ledger_home, stamp_path, now, previous=None):
    records = ledger.read(ledger_home)
    stamp = json.loads(Path(stamp_path).read_text(encoding="utf-8"))
    check_stamp(stamp, records, now)
    split = load(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), len(records))
    check_change(from_record(previous["split"]) if previous else None, split)
    pages = read_pages(cfg, split)
    page_folder, page_cache = check_input(cfg, "pages", "read"), {}

    def page_bytes(line):
        if line["page"] not in page_cache:
            page_cache[line["page"]] = (page_folder / line["page_names"][0]).read_bytes()
        return page_cache[line["page"]]

    layouts, without_layout = read_layout(cfg, pages)
    cutters = load_cutters(cfg, len(records))
    lines, by_key, changes, vanished = new_lines(pages, layouts, split, load_registry(cfg), cutters)
    routed = routing.resolve(records, routing.load_rules())
    stop_if_owner_lines_vanished(vanished, routed)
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
        settle_cut(line, cutters, page_bytes)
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
              "test_states": test_states, "hand_checked": cutters["hand_checked"],
              "cutter_changes": cutter_changes(changes, lines),
              "unmatched_owner_lines": sum(1 for x in lines.values() if x["unmatched"] and x["starting_text"]),
              "lines_without_match": sorted(x["id"] for x in lines.values() if x["unmatched"])}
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
