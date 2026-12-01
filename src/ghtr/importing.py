"""The one-time import of the old project's records (spec ledger, routing), step c1: the owner ledger.

Inputs are copies registered in the data root's `import` folder: `import/import.toml` lists each file with its sha256,
where it was copied from and when; a copy whose bytes differ from its record stops the import, and the old project's
own folder is never opened. The old ledger is a chain of rows (seq, kind, key, at, payload, prev, h): seq must count
up by one and each prev must be the row before's h.

The records file `old_keys.toml` translates: `[kinds]` old kind -> new collection; `[kinds_listed]` old kinds that are not
owner saves, with the reason; `[families.<prefix>]` an old key family -> its new card and a stem pattern whose named
groups (doc, page, line; or id) build the new key in the order the card's route gives; `[retired.<prefix>]` a reason. A
row nothing translates is listed with its reason, never guessed. Every row is carried or listed: per kind, read =
carried + listed; the owner's typed texts likewise.

A dry run writes, under the output root only: export.json (a new-ledger export), listed.jsonl, accounting.json and
accounting.txt (plain words: the two count lines first, the reasons, then what is unexplained). It is never current;
`apply` syncs its export into the records ledger, where save identity by content makes a later import only add. Cut
identities are resolved against the real layouts in c2: each save keeps its old cut details under fields["old"].
"""
import hashlib
import json
import re
import tomllib
from pathlib import Path

from . import ledger, release, routing
from .roots import check_input, existing_run, records_home, run_folder

OLD_CUT_FIELDS = ("for_cut_at", "box", "corners", "corners_before", "a_rect", "page", "frame", "status", "note")
DUPLICATE = "the same save twice in the old ledger"
WAIT_MAP = "not in the old catalogue's line map: waits for the page map (c2)"
WAIT_BOX = "the old line map names a box, not a line: waits for the page map (c2)"
TEST_CARDS = ("test", "teacher test")
LABEL_CARRIED = "the owner's desk answer on this line carries the same text"
LABEL_NOT_SHOWN = "typed by a person, origin not shown as the owner's (on the owner's list to confirm)"
STORE_KINDS = {"corrections": "answer", "cutfixes": "cutfix", "linetags": "tag", "cutflags": "flag"}


class ImportStopped(Exception):
    pass


# --- Inputs -----------------------------------------------------------------------------------------------------------

def inputs(cfg):
    """name -> path of every registered copy, each checked against the sha256 recorded when it was copied."""
    folder = check_input(cfg, "import", "read")
    manifest = tomllib.loads((folder / "import.toml").read_text(encoding="utf-8")).get("files", {})
    out = {}
    for name, row in sorted(manifest.items()):
        path = folder / row["path"]
        found = tree_digest(path) if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()
        if found != row["sha256"]:
            raise ImportStopped(f"import/{row['path']}: sha256 {found} is not the one recorded when it was copied")
        for field in ("copied_from", "copied_at"):
            if not row.get(field):
                raise ImportStopped(f"import/{row['path']}: {field} is not recorded")
        out[name] = path
    return out


def tree_digest(folder):
    """sha256 of a folder copy: every file's relative path and sha256, in path order."""
    h = hashlib.sha256()
    for path in sorted(p for p in Path(folder).rglob("*") if p.is_file()):
        h.update(f"{path.relative_to(folder).as_posix()}\t{hashlib.sha256(path.read_bytes()).hexdigest()}\n".encode())
    return h.hexdigest()


def old_rows(path):
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    for before, row in zip(rows, rows[1:]):
        if row["seq"] != before["seq"] + 1:
            raise ImportStopped(f"old ledger: seq {row['seq']} follows {before['seq']}")
        if row["prev"] != before["h"]:
            raise ImportStopped(f"old ledger: row {row['seq']}'s prev is not row {before['seq']}'s hash")
    return rows


# --- Translation ------------------------------------------------------------------------------------------------------

def load_table(cfg):
    path = records_home(cfg, "old_keys.toml")
    if not path.is_file():
        raise ImportStopped("there is no old_keys.toml translating the old keys")
    table = tomllib.loads(path.read_text(encoding="utf-8"))
    for prefix, row in table.get("families", {}).items():
        row["pattern"] = re.compile(row["stem"])
    return table


def stem_of(key):
    """An old key "kind:stem" -> (family, stem)."""
    stem = key.split(":", 1)[1] if ":" in key else key
    return stem.split("__", 1)[0], stem


OLD_DESK_UNIT = "corners in page-relative units of the old desk"
PAST_THE_PAGE = 0.25      # a named value nobody decided: real fixes reach at most 0.028 of the page past it


def cut_fix_fields(row):
    """A cut fix of the old desk: its unit written on the save; a corner outside 0-1 stops the import."""
    corners = row["payload"].get("corners")
    if not corners:
        return {}
    if any(not -PAST_THE_PAGE <= value <= 1 + PAST_THE_PAGE for point in corners for value in point):
        raise ImportStopped(f"seq {row['seq']}: a cut fix of the old desk with a corner more than {PAST_THE_PAGE} of "
                            "the page outside it")
    return {"unit": OLD_DESK_UNIT}


DATE_ONLY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RECORDING = "the old ledger's recording time, not the moment the owner acted"
DATE_ONLY_LISTED = "dated without a time and not placeable in the old chain (listed for the owner)"


def bound_problems(rows):
    """(bounds, problems): seq -> (bound seq, bound time) for every row the old ledger dated without a time (the time
    of the last full-time row before it in the chain: the old ledger had recorded that row before this one), and
    seq -> why a date-only row cannot be placed (no full time before it; a later save on its line earlier than the
    bound, so the bound contradicts the record)."""
    bounds, problems, last = {}, {}, None
    for i, row in enumerate(rows):
        if not DATE_ONLY.match(str(row["at"])):
            last = row
            continue
        if last is None:
            problems[row["seq"]] = f"seq {row['seq']}: a date-only time with no full time before it in the old ledger"
            continue
        stem = stem_of(row["key"])[1]
        later = next((x for x in rows[i + 1:] if stem_of(x["key"])[1] == stem and not DATE_ONLY.match(str(x["at"]))
                      and x["at"] < last["at"]), None)
        if later is not None:
            problems[row["seq"]] = (f"seq {row['seq']}: a later save on this line (seq {later['seq']}) is earlier than "
                                    f"its recording bound ({last['at']})")
            continue
        bounds[row["seq"]] = (last["seq"], last["at"])
    return bounds, problems


def recording_bounds(rows):
    """The recording bounds of the date-only rows; any row that cannot be placed stops it (the dry run lists such rows
    for the owner instead of carrying them)."""
    bounds, problems = bound_problems(rows)
    if problems:
        raise ImportStopped(problems[min(problems)])
    return bounds


def label_store_reason(row, answers):
    """A label-store row is never an owner text by itself: either the owner's own desk answer on the line carries the
    same text (carried there), or nothing shows the owner behind it (listed, and on the owner's list to confirm)."""
    _, stem = stem_of(row["key"])
    label = (row["payload"].get("label") or "").strip()
    if label and label in answers.get(stem, set()):
        return LABEL_CARRIED
    if str(row["payload"].get("by", "")).startswith("human"):
        return LABEL_NOT_SHOWN
    return None


def translate(row, table, rules, line_map=None, roles=None):
    """-> (collection, new key, fields), (None, reason, None) when listed, or ("WAIT", reason, None) when the key waits
    for the page map (c2)."""
    kind = row["kind"]
    if kind in table.get("kinds_listed", {}):
        return None, table["kinds_listed"][kind], None
    collection = table.get("kinds", {}).get(kind)
    if collection is None:
        return None, f"no translation for kind {kind}", None
    family, stem = stem_of(row["key"])
    if family in table.get("retired", {}):
        return None, table["retired"][family]["reason"], None
    entry = table.get("families", {}).get(family)
    if entry is None:
        return None, f"no translation for family {family}", None
    collection = entry.get("collection", collection)          # e.g. a question card's answers are records (taps)
    if entry.get("keyed_by") == "line map":
        return keyed_by_line_map(row, stem, entry, collection, line_map or {}, roles or {})
    found = entry["pattern"].match(stem)
    if not found:
        return None, f"stem of family {family} does not match its pattern", None
    rule = rules.get(entry["card"])
    if rule is None:
        return None, f"card {entry['card']} has no route", None
    parts = [found.groupdict().get(p) or entry.get(p) for p in rule["parts"]]      # a fixed part from the table
    if not all(parts):
        return None, f"family {family}: its key gives no {rule['parts'][parts.index(None)]}", None
    return collection, "/".join([entry["card"], *parts]), fields_of(row, collection)


def keyed_by_line_map(row, stem, entry, collection, line_map, roles):
    """A line save keyed by the old catalogue's line map (stem -> "<old page id>|<line>"); the card by its document's
    role: a test document's lines are answered on the test card. A stem outside the map waits for the page map."""
    found = entry["pattern"].match(stem)
    if not found or stem not in line_map:
        return "WAIT", WAIT_MAP, None
    doc = found.group("doc")
    parts = line_map[stem].split("|")
    if len(parts) != 2:
        return "WAIT", WAIT_BOX, None
    page, line = parts
    card = "cutfix" if collection == "cuts" else "testread" if roles.get(doc) in TEST_CARDS else "read"
    return collection, f"{card}/{doc}/{page}/{line}", fields_of(row, collection)


def collection_of(row, table):
    """The new collection an old row's kind (and its family) translates to."""
    family, _ = stem_of(row["key"])
    return table.get("families", {}).get(family, {}).get("collection", table.get("kinds", {}).get(row["kind"]))


def old_test_key(row, table, entries, roles):
    """A row waiting for the page map whose stem (with or without a card prefix) names an old-test line: -> (collection,
    its new key on that line, the line's label), or None. Cut fixes on the cut-fix card, messages in the message box
    named by the line, every other save on the line's card (a test document's: the test card)."""
    from .oldtest import line_of_key

    label = line_of_key(stem_of(row["key"])[1], entries)
    collection = collection_of(row, table)
    if label is None or collection is None or len(label.split("/")) != 3:
        return None
    doc = label.split("/")[0]
    if collection == "cuts":
        key = f"cutfix/{label}"
    elif collection == "messages":
        key = f"msg/{label.replace('/', '__')}"
    else:
        key = f"{'testread' if roles.get(doc) in TEST_CARDS else 'read'}/{label}"
    return collection, key, label


def fields_of(row, collection):
    payload = row["payload"]
    fields = {}
    if collection in ("answers", "messages", "notes") and ("text" in payload or "label" in payload):
        fields["text"] = payload["text"] if "text" in payload else payload["label"]   # a label-store row's label
    if collection == "flags":
        fields["flag"] = "exclude" if row["kind"] == "exclusion" else payload.get("kind")
        if row["kind"] == "exclusion":
            fields["reason"] = payload.get("reason")
    if collection == "cuts" and payload.get("corners"):
        fields["corners"] = payload["corners"]
        fields.update(cut_fix_fields(row))
    old = {k: payload[k] for k in OLD_CUT_FIELDS if k in payload}
    if old:
        fields["old"] = old
    fields["imported_from"] = f"old ledger seq {row['seq']}"
    return fields


# --- The dry run ------------------------------------------------------------------------------------------------------

def typed_text(row):
    """An owner's typed text: an answer's text (a label-store row is traced separately, see label_store_reason)."""
    return row["kind"] == "answer" and bool((row["payload"].get("text") or "").strip())


def old_test_entries(cfg):
    """The registered old-test input's entries, or None without it."""
    from .oldtest import INPUT, read_input

    return read_input(cfg)[0] if INPUT in cfg.inputs else None


def dry_run(cfg, name, now):
    """Translate the registered old ledger; write the export, the listed rows and the accounting under the output root;
    -> the accounting."""
    found_inputs = inputs(cfg)
    rows = old_rows(found_inputs["owner_ledger"])
    line_map = json.loads(found_inputs["line_map"].read_text(encoding="utf-8")) if "line_map" in found_inputs else {}
    roles = json.loads(found_inputs["roles"].read_text(encoding="utf-8")) if "roles" in found_inputs else {}
    table, rules = load_table(cfg), routing.load_rules()
    old_entries = old_test_entries(cfg)
    carried_old = []                                  # (seq, label) of waiting rows carried to old-test lines
    collections, listed, seen, confirm = {}, [], set(), []
    answers = {}
    for row in rows:
        if typed_text(row):
            answers.setdefault(stem_of(row["key"])[1], set()).add(row["payload"]["text"].strip())
    by_kind, texts = {}, {"in": 0, "carried": 0, "waiting": 0, "listed": 0}
    waiting, waiting_rows = {}, []
    (bounds, unplaceable), date_only = bound_problems(rows), []
    for row in rows:
        if row["seq"] in unplaceable:            # listed for the owner, never carried at a guessed place
            why = DATE_ONLY_LISTED
            acc = by_kind.setdefault(row["kind"], {"read": 0, "carried": 0, "listed": {}})
            acc["read"] += 1
            texts["in"] += typed_text(row)
            acc["listed"][why] = acc["listed"].get(why, 0) + 1
            listed.append({"seq": row["seq"], "kind": row["kind"], "key": row["key"], "reason": why,
                           "detail": unplaceable[row["seq"]]})
            texts["listed"] += typed_text(row)
            date_only.append({"seq": row["seq"], "state": "listed for the owner", "why": unplaceable[row["seq"]]})
            continue
        dated = row["seq"] in bounds
        if dated:
            bound_seq, bound_at = bounds[row["seq"]]
            given = row["at"]
            row = {**row, "at": bound_at}
        acc = by_kind.setdefault(row["kind"], {"read": 0, "carried": 0, "listed": {}})
        acc["read"] += 1
        texts["in"] += typed_text(row)
        identity = json.dumps([row["kind"], row["key"], row["at"], row["payload"]], sort_keys=True, ensure_ascii=False)
        traced = label_store_reason(row, answers) if row["kind"] == "label_store" else None
        if identity in seen:
            collection, why = None, DUPLICATE
        elif traced:
            seen.add(identity)
            collection, why = None, traced
            if traced == LABEL_NOT_SHOWN:
                confirm.append({"seq": row["seq"], "key": row["key"], "label": row["payload"].get("label"),
                                "by": row["payload"].get("by"), "why": row["payload"].get("why")})
        else:
            seen.add(identity)
            collection, why, fields = translate(row, table, rules, line_map, roles)
        if collection == "WAIT" and old_entries:      # a box line the old test holds: carried to its line
            found = old_test_key(row, table, old_entries, roles)
            if found is not None:
                collection, why, label = found
                fields = fields_of(row, collection)
                carried_old.append((row["seq"], label))
        if dated and collection in (None, "WAIT"):
            date_only.append({"seq": row["seq"], "bound_seq": bound_seq, "at": bound_at,
                              "state": "waiting" if collection == "WAIT" else "listed"})
        if collection == "WAIT":
            waiting[why] = waiting.get(why, 0) + 1
            stem = stem_of(row["key"])[1]
            waiting_rows.append({"seq": row["seq"], "kind": row["kind"], "key": row["key"], "reason": why,
                                 "owner_text": typed_text(row), "test_line": any(
                                     roles.get(t) in TEST_CARDS for t in stem.split("__"))})
            texts["waiting"] += typed_text(row)
            acc["waiting"] = acc.get("waiting", 0) + 1
            continue
        if collection is None:
            acc["listed"][why] = acc["listed"].get(why, 0) + 1
            listed.append({"seq": row["seq"], "kind": row["kind"], "key": row["key"], "reason": why})
            texts["listed"] += typed_text(row)
            continue
        fields = {**fields, "old_seq": row["seq"]}
        if dated:
            fields.update(at_given=given, at_from=f"recorded in the old ledger after seq {bound_seq} at {bound_at}; the "
                                                  "old record gave only a date", at_kind=RECORDING)
            date_only.append({"seq": row["seq"], "bound_seq": bound_seq, "at": bound_at, "state": "carried"})
        collections.setdefault(collection, []).append({"key": why, "at": row["at"], "fields": fields})
        acc["carried"] += 1
        texts["carried"] += typed_text(row)
    reasons = {}
    for acc in by_kind.values():
        for why, n in acc["listed"].items():
            reasons[why] = reasons.get(why, 0) + n
    carried = sum(a["carried"] for a in by_kind.values())
    accounting = {"saves": {"in": len(rows), "carried": carried, "waiting": len(waiting_rows), "listed": len(listed)},
                  "texts": texts, "listed": dict(sorted(reasons.items())), "by_kind": dict(sorted(by_kind.items())),
                  "waiting": dict(sorted(waiting.items())),
                  "waiting_detail": {"stems": len({w["key"] for w in waiting_rows}),
                                     "with_owner_text": sum(w["owner_text"] for w in waiting_rows),
                                     "test_lines": sum(w["test_line"] for w in waiting_rows)},
                  "date_only": date_only,
                  "unexplained": len(rows) - carried - len(waiting_rows) - len(listed)
                  + (texts["in"] - texts["carried"] - texts["waiting"] - texts["listed"]),
                  "old_ledger": {"rows": len(rows), "last_seq": rows[-1]["seq"] if rows else 0,
                                 "last_h": rows[-1]["h"] if rows else None},
                  "to_confirm": len(confirm),
                  "store": store_check(found_inputs.get("desk_store"), rows, listed, waiting_rows)}
    if old_entries is not None:
        labels = sorted({label for _, label in carried_old})
        accounting["old_test_lines"] = {"rows": len(carried_old), "lines": len(labels), "labels": labels}
    accounting["unexplained"] += sum(len(x["missing"]) for x in accounting["store"].values())
    export = {"exported_at": rows[-1]["at"] if rows else now.isoformat(), "collections": dict(sorted(collections.items()))}
    folder = run_folder(cfg, "import", name)
    (folder / "export.json").write_text(json.dumps(export, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    accounting["would_add"] = would_add(cfg, folder / "export.json")
    files = {"listed.jsonl": "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in listed),
             "accounting.json": json.dumps(accounting, ensure_ascii=False, indent=1) + "\n",
             "accounting.txt": summary(accounting),
             "confirm.jsonl": "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in confirm),
             "waiting.jsonl": "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in waiting_rows)}
    for file, text in files.items():
        (folder / file).write_text(text, encoding="utf-8")
    return accounting


def store_check(folder, rows, listed, waiting_rows=()):
    """The desk's own store of the same day, line by line: every line with a current owner text has a carried answer
    with that text on its stem; every cut fix, line tag and flag has a carried row of its kind. The ledger may hold
    more lines (history), never fewer."""
    if folder is None:
        return {}
    not_carried = {x["seq"] for x in listed} | {x["seq"] for x in waiting_rows}
    waits = {stem_of(x["key"])[1] for x in waiting_rows}
    carried, latest = set(), {}
    for row in sorted(rows, key=lambda r: (r["at"], r["seq"])):
        if row["seq"] not in not_carried:
            stem = stem_of(row["key"])[1]
            carried.add((row["kind"], stem))
            if typed_text(row):
                latest.setdefault(stem, []).append(row["payload"]["text"].strip())
    out = {}
    for collection, kind in STORE_KINDS.items():
        docs = sorted(Path(folder, collection).glob("*.json")) if Path(folder, collection).is_dir() else []
        lines, missing, resaved, waiting = 0, [], 0, 0
        for doc in docs:
            data = json.loads(doc.read_text(encoding="utf-8"))
            stem = data.get("stem") or doc.stem
            if kind == "answer":
                text = (data.get("text") or "").strip()
                if not text:
                    continue
                lines += 1
                if stem in waits and not latest.get(stem):
                    waiting += 1                                  # its save waits for the page map (c2)
                    continue
                texts = latest.get(stem, [])
                resaved += len(texts) > 1
                if not texts or texts[-1] != text:            # the store's current text is the latest carried one
                    missing.append(stem)
            else:
                lines += 1
                if stem in waits and (kind, stem) not in carried:
                    waiting += 1
                elif (kind, stem) not in carried:
                    missing.append(stem)
        out[collection] = {"store": lines, "carried": lines - len(missing) - waiting, "missing": sorted(missing)}
        if waiting:
            out[collection]["waiting"] = waiting
        if kind == "answer":
            out[collection]["saved_more_than_once"] = resaved
    return out


def summary(acc):
    """The accounting in plain words: the two count lines first, the reasons, then what is unexplained."""
    t, s = acc["texts"], acc["saves"]
    lines = [f"texts: {t['in']} in, {t['carried']} carried, {t['waiting']} waiting, {t['listed']} listed",
             f"saves: {s['in']} in, {s['carried']} carried, {s['waiting']} waiting, {s['listed']} listed"]
    lines += [f"waiting: {why}: {n}" for why, n in acc["waiting"].items()]
    if acc["waiting_detail"]["stems"]:
        d = acc["waiting_detail"]
        lines.append(f"waiting lines: {d['stems']}, of which with your text {d['with_owner_text']}, test lines "
                     f"{d['test_lines']}")
    if acc.get("old_test_lines", {}).get("rows"):
        o = acc["old_test_lines"]
        lines.append(f"old-test lines: {o['rows']} rows that waited for the page map carried to {o['lines']} old-test "
                     f"line{'s' if o['lines'] != 1 else ''} ({', '.join(o['labels'])})")
    lines += [f"listed: {why}: {n}" for why, n in acc["listed"].items()]
    lines.append(f"to confirm (typed by a person, origin not shown as the owner's): {acc['to_confirm']}")
    for name, row in acc["store"].items():
        lines.append(f"desk store {name}: {row['store']} lines = {row['carried']} carried + {row.get('waiting', 0)} "
                     f"waiting, missing {len(row['missing'])}" + (f": {', '.join(row['missing'])}" if row["missing"] else ""))
    for d in acc.get("date_only", []):
        if "bound_seq" in d:
            lines.append(f"date only: seq {d['seq']} {d['state']}, its time the old ledger's recording bound (after "
                         f"seq {d['bound_seq']}, {d['at']}), not the moment the owner acted")
        else:
            lines.append(f"date only: {d['why']}; {d['state']}")
    if "would_add" in acc:
        w = acc["would_add"]
        kinds = ", ".join(f"{kind} {n}" for kind, n in w["by_kind"].items())
        lines.append(f"would add {w['records']} records to the ledger" + (f": {kinds}" if kinds else ""))
    lines.append(f"unexplained: {acc['unexplained']}")
    return "\n".join(lines) + "\n"


APPLIED = "applied.json"      # written in the dry run's folder when it is applied (a repeat apply adds nothing)


def would_add(cfg, export_path):
    """What syncing the export would add to the current records ledger, by the sync's own rule (an imported save by
    its source): {"records", "by_kind": {collection: n}}."""
    home = records_home(cfg, "ledger")
    records = ledger.read(home) if home.is_dir() else []
    by_kind = {}
    for save in ledger.new_saves(records, ledger.read_export(export_path)):
        by_kind[save["collection"]] = by_kind.get(save["collection"], 0) + 1
    return {"records": sum(by_kind.values()), "by_kind": dict(sorted(by_kind.items()))}


def apply(cfg, name):
    """Make a dry run current: sync its export into the records ledger (an imported save by its source: a repeat adds
    nothing), refused when the ledger would now take another number of records than the dry run said."""
    release.require("applying an import", cfg=cfg)
    folder = existing_run(cfg, "import", name)
    said = json.loads((folder / "accounting.json").read_text(encoding="utf-8")).get("would_add", {}).get("records")
    now = would_add(cfg, folder / "export.json")["records"]
    if (folder / APPLIED).is_file() and now == 0:      # this dry run applied before: a repeat adds nothing
        return []
    if said is None:                                  # a dry run that never stated what it would add: run it again
        raise ImportStopped(f"dry run {name} states no would-add count: run the dry run again with this release")
    if now != said:
        raise ImportStopped(f"the ledger changed since the dry run {name}: it would now add {now} records, the dry run "
                            f"said {said}")
    added = ledger.sync(records_home(cfg, "ledger"), folder / "export.json")
    (folder / APPLIED).write_text(json.dumps({"added": len(added), "head_after": added[-1]["hash"] if added else None},
                                             indent=1) + "\n", encoding="utf-8")
    return added



# --- Lines whose person-typed text awaits the owner's confirmation ---------------------------------------------------

def write_awaiting_lines(cfg, run):
    """The ledger import run's confirm list -> awaiting_owner/lines.json {line: rows} (line ids as the page's layout
    names them: l03 is l3 on a page whose layout says l3); written once. -> (lines, rows)."""
    path = existing_run(cfg, "import", run) / "confirm.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    lines, layouts = {}, check_input(cfg, "layout", "read")
    for r in rows:
        doc, page = page_of_stem(r["key"])
        line = r["key"].split("__")[-1]
        path = layouts / doc / f"{page}.json"
        if path.is_file() and re.fullmatch(r"l\d+", line):         # the line id as the page's own layout names it
            same = [n for n in json.loads(path.read_text(encoding="utf-8"))["lines"]
                    if re.fullmatch(r"l\d+", n) and int(n[1:]) == int(line[1:])]
            line = same[0] if len(same) == 1 else line
        key = f"{doc}/{page}/{line}"
        lines[key] = lines.get(key, 0) + 1
    folder = check_input(cfg, "awaiting_owner", "read")
    target = folder / "lines.json"
    if target.exists():
        raise ImportStopped(f"{target.name} exists; the awaiting lines are written once")
    folder.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(lines, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return len(lines), len(rows)


# --- Pages holding owner text still waiting (c2) ----------------------------------------------------------------------

WAITING_PAGES = "pages.json"


def page_of_stem(stem):
    """An old desk stem -> (document, page token): prefix__[inner__]doc[__doc]__token__line."""
    parts = stem.split("__")
    if len(parts) < 4:
        raise ImportStopped(f"{stem}: not an old desk stem (prefix__doc__page__line)")
    return parts[-3], parts[-2]


def waiting_pages(rows, names, role, whole_document=False):
    """Waiting rows with the owner's text -> pages of training and validation documents {page name: owner texts}; test
    side pages listed; a stem's page found exactly among the manifest's names, else it stops naming the stem, or with
    whole_document holds every page of its document. -> (written, listed by role, unfound documents)."""
    by_stem = {}
    for name in names:
        by_stem.setdefault(name.rsplit(".", 1)[0], []).append(name)
    pages, unfound, problems = {}, {}, []
    for row in rows:
        if not row.get("owner_text"):
            continue
        doc, token = page_of_stem(row["key"])
        found = by_stem.get(f"{doc}/{token}")
        if found is None:
            if not whole_document:
                problems.append(f"{row['key']}: no page {doc}/{token} in the pages manifest")
                continue
            unfound.setdefault(doc, 0)
            unfound[doc] += 1
            found = sorted(n for n in names if n.split("/")[0] == doc)
            if not found:
                problems.append(f"{row['key']}: no page of the document {doc} in the pages manifest")
                continue
        for name in sorted(found):
            pages.setdefault(name, 0)
            pages[name] += 1
    if problems:
        raise ImportStopped("; ".join(problems))
    written, listed = {}, {}
    for name, count in sorted(pages.items()):
        r = role(name.split("/")[0])
        if r in ("training", "validation"):
            written[name] = count
        listed.setdefault(r, {"pages": 0, "texts": 0})
        listed[r]["pages"] += 1
        listed[r]["texts"] += count
    return written, listed, unfound


def write_waiting_pages(cfg, run, whole_document=False):
    """The waiting rows of an import run -> waiting_owner_pages/pages.json (written once). -> (listed, unfound, roles)."""
    from .pages_layout import manifest_rows
    from .split import load as load_split

    rows = [json.loads(x) for x in (Path(run) / "waiting.jsonl").read_text(encoding="utf-8").splitlines() if x]
    names = manifest_rows(cfg)
    if names is None:
        raise ImportStopped("there is no pages manifest")
    home = records_home(cfg, "ledger")
    count = len(ledger.read(home)) if home.is_dir() else 0
    split = load_split(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), count)
    written, listed, unfound = waiting_pages(rows, sorted(names), split.role, whole_document)
    folder = check_input(cfg, "waiting_owner_pages", "read")
    path = folder / WAITING_PAGES
    if path.exists():
        raise ImportStopped(f"{path.name} exists; the waiting pages are written once")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(written, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    roles = {doc: split.role(doc) for doc in unfound}
    return listed, unfound, roles
