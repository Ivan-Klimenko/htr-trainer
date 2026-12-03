"""The catalogue (spec catalogue): one record per physical line, built from the pages, the cutter's layout, the line
registry, the split and the owner ledger, starting from a fresh desk stamp. The build is the sequence: stamp and split,
pages and layouts (pages_layout), the lines and their identities (lines_registry), the saves, cuts, texts and states
(texts), the record. A build that cannot be explained stops with BuildStopped.
"""
import functools
import json
import math
from dataclasses import dataclass, replace
from datetime import timezone
from pathlib import Path

from . import labels, ledger, named_desk, oldtest, release, routing
from .lines_registry import (cutter_changes, load_cutters, load_registry, new_lines, register_lines,
                             settle_cut, settle_pictures, stop_if_owner_lines_vanished)
from .layouts import inside_objects, read_objects
from .pages_layout import layout_names, page_reader, read_layout, read_pages
from .roots import records_home
from .split import ALIASES, check_change, from_record, load, load_aliases
from .stops import BuildStopped, CatalogueError
from .script import SHARE, script_of
from .split import TEST_ROLES
from .texts import (NOT_CHECKABLE, TEXT_SOURCES, apply_dated_sources, read_text_sources, attach, count_applied, owner_text_counts, load_flags, settle_texts, start_accounting, test_state, test_states,
                    texts_on_a_later_fix, utc_moment)

# The catalogue's public names; register_lines and load_flags live in their own modules and are reached from here.
__all__ = ["BuildStopped", "Catalogue", "CatalogueError", "build", "keep_unmatched", "load_flags", "read_build",
           "register_lines", "stand_in_stamp", "write"]

STAMP_MINUTES = 60                 # spec ledger: a build starts from a desk stamp at most 60 minutes old


def keep_unmatched(lines, unmatched):
    """Registered lines the new layout does not match stay, with their outline, needing a check."""
    for line in unmatched:
        lines[line["id"]] = line


@dataclass
class Catalogue:
    pages: dict           # page hash -> {"doc", "names"}
    lines: dict           # line id -> line record
    conflicts: list       # {"kind", "line", "ledger"}
    accounting: dict      # kind of save -> {"saved", "applied", "recorded", "not_applied"}
    record: dict          # the build record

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

def propose_tags(lines):
    """A machine check proposes, never sets, a document's script: a document whose owner texts are, by script_of, at
    least the script share in one other script."""
    by_doc = {}
    for line in lines.values():
        text = line["text"] if line["text"] is not None else (line["starting_text"] or {}).get("text")
        found = script_of(text) if text else "none"
        if found != "none":
            by_doc.setdefault(line["doc"], []).append(found)
    out = []
    for doc, found in sorted(by_doc.items()):
        top = max(set(found), key=found.count)
        if top not in ("Georgian", "mixed") and found.count(top) / len(found) >= SHARE:
            out.append({"doc": doc, "script": top, "lines": found.count(top), "of": len(found),
                        "by": "script_of on the owner's texts"})
    return out


def settle_state(line):
    """A test line's state and reason; a test line without one stops the build (the build's own check)."""
    if line["role"] not in TEST_ROLES:
        return
    state, reason = test_state(line)
    if state is None:
        raise BuildStopped(f"{line['label']}: no state")
    line["state"], line["reason"] = state, reason



LEDGER_ONLY = "not placed: no role, no page"
NAMED = "named"                    # the desk for named lines: keys name a line by its whole id


@functools.lru_cache(maxsize=1)
def _rules():
    return routing.load_rules()


def doc_of_record(r):
    """The document a ledger save names: from a line or document key only (a card-level save, a message, names no
    document), or None."""
    where = routing.route(r.get("key", ""), _rules())
    if where.get("card") == NAMED:                # a line id names no document by itself
        return None
    if where["target"] in ("line", "test line", "document") or names_a_document(where):
        return str(where.get("about", "")).split("/")[0] or None
    return None


def names_a_document(where):
    """A card question whose route's first part is a document (the script card) names that document."""
    return where["target"] == "card question" and _rules()[where["card"]]["parts"][0] == "doc"


def card_level_saves(records):
    """Saves on question cards and other card-level keys, by card and set: never documents."""
    out = {}
    for r in records:
        where = routing.route(r.get("key", ""), _rules())
        if where["target"] == "card question" and not names_a_document(where):
            key = "/".join(r["key"].split("/")[:2])
            out[key] = out.get(key, 0) + 1
    return [{"key": k, "saves": n} for k, n in sorted(out.items())]


def check_documents_named(cfg, split, pages, records, aliases=None):
    """With real pages (a pages manifest), a document with a page, a layout or a machine label that the split does not
    name is refused, never trained by default, and never hidden: it is returned to be listed with its line count (the
    owner 2026-12-01: "yes, but it should't be hidden"; the packaged sample keeps "a document not listed is
    training"). A document named only by ledger saves cannot give a line: it is listed, its saves and owner texts
    counted, and the build goes on. -> (that list, the unlisted documents)."""
    from .pages_layout import manifest_rows
    from .roots import check_input

    if manifest_rows(cfg) is None:
        return [], []
    from .split import document_of

    aliases = aliases or {}
    docs = {page["doc"] for page in pages.values()}
    layout = check_input(cfg, "layout", "read")
    docs |= ({document_of(p.relative_to(layout).as_posix(), aliases) for p in layout.rglob("*.json")}
             if layout.is_dir() else set())
    docs |= {document_of(row["line"], aliases)
             for row in labels.read_labels(cfg, labels.load_methods(cfg, len(records)))}
    missing = sorted(d for d in docs if d and d not in split.rows)
    only = {}
    for r in records:
        doc = aliases.get(doc_of_record(r), doc_of_record(r))
        if doc and doc not in split.rows and doc not in missing:
            row = only.setdefault(doc, {"doc": doc, "why": LEDGER_ONLY, "saves": 0, "owner_texts": 0})
            row["saves"] += 1
            row["owner_texts"] += r["kind"] == "answer" and bool(str(r["fields"].get("text", "")).strip())
    return [only[d] for d in sorted(only)], missing


def unlisted_counts(unlisted, lines):
    """Each real document the split does not name, by name, with its line count."""
    return [{"doc": doc, "lines": sum(1 for x in lines.values() if x["doc"] == doc)} for doc in unlisted]


def load_page_map(cfg):
    """old page id (md5[:16] of the page) -> page name, from the registered page_map input, or None without it."""
    if "page_map" not in cfg.inputs:
        return None
    from .roots import check_input

    path = check_input(cfg, "page_map", "read") / "page_map.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_geometry(cfg, lines):
    """With the line_geometry input registered: each line's cutter baseline and body onto the line (from
    line_geometry/<page>.json), -> how many lines have it; None without the input (pictures T/1, V2/1)."""
    if "line_geometry" not in cfg.inputs:
        return None
    from .roots import check_input

    folder, files, found = check_input(cfg, "line_geometry", "read"), {}, 0
    for line in lines.values():
        name = line["page_names"][0].rsplit(".", 1)[0]
        if name not in files:
            path = folder / f"{name}.json"
            files[name] = json.loads(path.read_text(encoding="utf-8"))["lines"] if path.is_file() else {}
        geo = files[name].get(line["line"])
        if geo:
            line["baseline"], line["body"] = geo["baseline"], geo["body"]
            found += 1
    return found


def straight_counts(lines, geometry):
    if geometry is None:
        return {}
    made = [x for x in lines.values() if x["pictures"] is not None]          # a frozen line has no picture made here
    given = sum(1 for x in made if x["pictures"]["T"]["rule"]["frame"] == "corners as given")
    far = sorted(x["label"] for x in made if x["pictures"]["edge"]["far"])
    return {"straight_pictures": {"with geometry": len(made) - given, "corners as given": given},
            "outline_far_past_the_page": far}


def same_bytes(pages):
    """Groups of page names whose bytes are identical (one page under several names), each sorted: a decision made by
    a page's name (such as "a page without a layout") is visible here."""
    return sorted(sorted(page["names"]) for page in pages.values() if len(page["names"]) > 1)


def page_sizer(page_bytes):
    """line -> (width, height) of its page, each page measured once."""
    import io

    from PIL import Image

    sizes = {}

    def size(line):
        if line["page"] not in sizes:
            sizes[line["page"]] = Image.open(io.BytesIO(page_bytes(line))).size
        return sizes[line["page"]]
    return size


def build(cfg, ledger_home, stamp_path, now, previous=None, workers=1):
    """The build, as a sequence: stamp and split, pages and layouts, lines and identities, saves, each line settled."""
    all_records = ledger.read(ledger_home)
    records, repeated_sources = ledger.once_per_source(all_records)      # each imported source read once
    stamp = json.loads(Path(stamp_path).read_text(encoding="utf-8"))
    check_stamp(stamp, all_records, now)
    split = load(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), len(all_records))
    check_change(from_record(previous["split"]) if previous else None, split)
    aliases = load_aliases(records_home(cfg, ALIASES), records_home(cfg, "decisions"), len(records))
    pages = read_pages(cfg, split, aliases)
    not_placed_documents, unlisted = check_documents_named(cfg, split, pages, records, aliases)
    split = replace(split, unlisted=frozenset(unlisted))
    held_back = {d["doc"] for d in not_placed_documents}
    records_in = [r for r in records if aliases.get(doc_of_record(r), doc_of_record(r)) not in held_back]
    layouts, without_layout = read_layout(cfg, pages)
    cutters = load_cutters(cfg, len(all_records))
    lines, by_key, changes, vanished = new_lines(pages, layouts, split, load_registry(cfg), cutters, keep_unmatched)
    old_entries, _ = oldtest.read_input(cfg)
    old_test = oldtest.add_lines(old_entries, pages, layout_names(cfg, pages), lines, by_key, split) \
        if oldtest.INPUT in cfg.inputs else None
    machine = labels.attach(cfg, lines, by_key, len(all_records))
    routed = routing.resolve(records_in, routing.load_rules(),
                             (lambda key: oldtest.line_of_key(key, old_entries) is not None) if old_entries else None)
    stop_if_owner_lines_vanished(vanished, routed)
    accounting, conflicts = start_accounting(records, routed), []
    not_checkable = attach(routed, lines, by_key, accounting, conflicts, load_page_map(cfg), without_layout,
                           old_entries)
    named_desk.prepare_choices(lines)              # a re-cut frozen line's choice, before its fix is held or applied
    recut = oldtest.hold_frozen_recuts(lines, accounting)
    if old_test is not None:
        old_test["frozen_but_recut"] = recut
    for doc in not_placed_documents:
        for r in records:
            if aliases.get(doc_of_record(r), doc_of_record(r)) == doc["doc"]:
                accounting[r["kind"]]["not_applied"].append(
                    {"line": r["key"], "key": r["key"], "why": LEDGER_ONLY})
    page_bytes = page_reader(cfg)
    page_size = page_sizer(page_bytes)
    geometry = load_geometry(cfg, lines)
    refused = []                               # the first pass: every input checked before any picture is made
    for line in lines.values():
        try:
            settle_texts(line, conflicts, page_size)
            oldtest.settle_line(line)
            if not oldtest.frozen(line):           # a frozen line keeps the old test's picture: none is made here
                settle_cut(line, cutters, page_bytes, straight=geometry is not None, pictures=False)
        except BuildStopped as e:
            refused.append(str(e))
    if refused:
        raise BuildStopped(f"{len(refused)} input{'s' if len(refused) != 1 else ''} refused before any picture: "
                           + "; ".join(refused))
    overtaken, sources_not_placed = apply_dated_sources(lines, read_text_sources(records_home(cfg, TEXT_SOURCES)))
    choices = named_desk.apply_choices(lines)       # the named desk's choices, by their stated meanings
    settle_pictures({i: x for i, x in lines.items() if not oldtest.frozen(x)}, page_bytes, workers)
    for line in lines.values():
        settle_state(line)
    count_applied(lines, accounting)
    inside_objects(lines, read_objects(cfg, pages))     # only where the configuration registers `objects`
    record = {"package": release.stamp(), "built_at": now.astimezone(timezone.utc).isoformat(), "stamp": stamp,
              "ledger_head": ledger.head(all_records), "ledger_count": len(all_records),
              "added_since_previous": len(all_records) - (previous["ledger_count"] if previous else 0),
              "split": split.rows, "pages": len(pages), "pages_without_layout": without_layout,
              "pages_same_bytes": same_bytes(pages), "lines": len(lines),
              "conflicts": len(conflicts), "test_states": test_states(lines), "hand_checked": cutters["hand_checked"],
              "cutter_changes": cutter_changes(changes, lines),
              "unmatched_owner_lines": sum(1 for x in lines.values() if x["unmatched"] and x["starting_text"]),
              "lines_without_match": sorted(x["id"] for x in lines.values() if x["unmatched"]),
              "machine_labels": machine, "tag_proposals": propose_tags(lines),
              "empty_picture_candidates": sorted(x["label"] for x in lines.values() if x.get("empty_candidate")),
              "not_checkable": not_checkable, **straight_counts(lines, geometry),
              "card_level_saves": card_level_saves(records), "not_placed_documents": not_placed_documents,
              "owner_texts": owner_text_counts(lines, conflicts, sum(
                  1 for x in accounting["answer"]["not_applied"] if x["why"] == NOT_CHECKABLE))}
    record["accounting"] = accounting           # also kept on the catalogue; build.json holds it once
    record["repeated_sources"] = repeated_sources
    record["texts_on_a_later_fix"] = texts_on_a_later_fix(lines)
    if choices["seen"]:                          # only where a named desk saved a choice
        record["choices_applied"] = choices["applied"]
        record["choices_not_applied"] = choices["not_applied"]
        record["asks_for_a_new_test_version"] = choices["asks"]
    if old_test is not None:
        record["old_test"] = old_test
    if overtaken:                                # the owner's dated words a later ledger save overtook: listed
        record["text_sources_overtaken"] = overtaken
    if sources_not_placed:
        record["text_sources_not_placed"] = sources_not_placed
    if unlisted:                                 # only on real data, and only when the split misses a document
        record["unlisted_documents"] = unlisted_counts(unlisted, lines)
    return Catalogue(pages, lines, conflicts, accounting, record)


def write(folder, catalogue):
    """build.json (the build record and the accounting), catalogue.jsonl (one line per record), conflicts.json, and
    machine_without_a_line.jsonl (machine readings whose line key matches no line)."""
    folder = Path(folder)
    build_record = {**catalogue.record, "accounting": catalogue.accounting, "pages_index": catalogue.pages}
    (folder / "build.json").write_text(json.dumps(build_record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    rows = (json.dumps(catalogue.lines[k], ensure_ascii=False, sort_keys=True) + "\n" for k in sorted(catalogue.lines))
    (folder / "catalogue.jsonl").write_text("".join(rows), encoding="utf-8")
    (folder / "conflicts.json").write_text(json.dumps(catalogue.conflicts, ensure_ascii=False, indent=1) + "\n",
                                           encoding="utf-8")
    stray = catalogue.record["machine_labels"]["without_a_line"]
    (folder / "machine_without_a_line.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in stray), encoding="utf-8")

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
    accounting = build_record["accounting"]         # in the record too, as the build gives it
    pages = build_record.pop("pages_index")
    return Catalogue(pages, lines, conflicts, accounting, build_record)
