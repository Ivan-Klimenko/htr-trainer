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

from . import ledger, routing
from .roots import check_input, existing_run, records_home, run_folder

OLD_CUT_FIELDS = ("for_cut_at", "box", "corners", "corners_before", "a_rect", "page", "frame", "status", "note")
DUPLICATE = "the same save twice in the old ledger"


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
        found = hashlib.sha256(path.read_bytes()).hexdigest()
        if found != row["sha256"]:
            raise ImportStopped(f"import/{row['path']}: sha256 {found} is not the one recorded when it was copied")
        for field in ("copied_from", "copied_at"):
            if not row.get(field):
                raise ImportStopped(f"import/{row['path']}: {field} is not recorded")
        out[name] = path
    return out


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


def translate(row, table, rules):
    """-> (collection, new key, fields) or (None, reason, None)."""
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
    found = entry["pattern"].match(stem)
    if not found:
        return None, f"stem of family {family} does not match its pattern", None
    rule = rules.get(entry["card"])
    if rule is None:
        return None, f"card {entry['card']} has no route", None
    parts = [found.group(p) for p in rule["parts"]]
    return collection, "/".join([entry["card"], *parts]), fields_of(row, collection)


def fields_of(row, collection):
    payload = row["payload"]
    fields = {}
    if collection in ("answers", "messages", "notes") and ("text" in payload or "label" in payload):
        fields["text"] = payload["text"] if "text" in payload else payload["label"]   # a label-store row's label
    if collection == "flags":
        fields["flag"] = payload.get("kind")
    if collection == "cuts" and payload.get("corners"):
        fields["corners"] = payload["corners"]
    old = {k: payload[k] for k in OLD_CUT_FIELDS if k in payload}
    if old:
        fields["old"] = old
    fields["imported_from"] = f"old ledger seq {row['seq']}"
    return fields


# --- The dry run ------------------------------------------------------------------------------------------------------

def typed_text(row):
    """An owner's typed text: an answer's text, or a label typed by a person into the label store."""
    payload = row["payload"]
    if row["kind"] == "answer":
        return bool((payload.get("text") or "").strip())
    if row["kind"] == "label_store":
        return str(payload.get("by", "")).startswith("human") and bool((payload.get("label") or "").strip())
    return False


def dry_run(cfg, name, now):
    """Translate the registered old ledger; write the export, the listed rows and the accounting under the output root;
    -> the accounting."""
    rows = old_rows(inputs(cfg)["owner_ledger"])
    table, rules = load_table(cfg), routing.load_rules()
    collections, listed, seen = {}, [], set()
    by_kind, texts = {}, {"in": 0, "carried": 0, "listed": 0}
    for row in rows:
        acc = by_kind.setdefault(row["kind"], {"read": 0, "carried": 0, "listed": {}})
        acc["read"] += 1
        texts["in"] += typed_text(row)
        identity = json.dumps([row["kind"], row["key"], row["at"], row["payload"]], sort_keys=True, ensure_ascii=False)
        if identity in seen:
            collection, why = None, DUPLICATE
        else:
            seen.add(identity)
            collection, why, fields = translate(row, table, rules)
        if collection is None:
            acc["listed"][why] = acc["listed"].get(why, 0) + 1
            listed.append({"seq": row["seq"], "kind": row["kind"], "key": row["key"], "reason": why})
            texts["listed"] += typed_text(row)
            continue
        collections.setdefault(collection, []).append({"key": why, "at": row["at"], "fields": fields})
        acc["carried"] += 1
        texts["carried"] += typed_text(row)
    reasons = {}
    for acc in by_kind.values():
        for why, n in acc["listed"].items():
            reasons[why] = reasons.get(why, 0) + n
    carried = sum(a["carried"] for a in by_kind.values())
    accounting = {"saves": {"in": len(rows), "carried": carried, "listed": len(listed)}, "texts": texts,
                  "listed": dict(sorted(reasons.items())), "by_kind": dict(sorted(by_kind.items())),
                  "unexplained": len(rows) - carried - len(listed) + (texts["in"] - texts["carried"] - texts["listed"]),
                  "old_ledger": {"rows": len(rows), "last_seq": rows[-1]["seq"] if rows else 0,
                                 "last_h": rows[-1]["h"] if rows else None}}
    export = {"exported_at": rows[-1]["at"] if rows else now.isoformat(), "collections": dict(sorted(collections.items()))}
    folder = run_folder(cfg, "import", name)
    files = {"export.json": json.dumps(export, ensure_ascii=False, indent=1) + "\n",
             "listed.jsonl": "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in listed),
             "accounting.json": json.dumps(accounting, ensure_ascii=False, indent=1) + "\n",
             "accounting.txt": summary(accounting)}
    for file, text in files.items():
        (folder / file).write_text(text, encoding="utf-8")
    return accounting


def summary(acc):
    """The accounting in plain words: the two count lines first, the reasons, then what is unexplained."""
    t, s = acc["texts"], acc["saves"]
    lines = [f"texts: {t['in']} in, {t['carried']} carried, {t['listed']} listed",
             f"saves: {s['in']} in, {s['carried']} carried, {s['listed']} listed"]
    lines += [f"listed: {why}: {n}" for why, n in acc["listed"].items()]
    lines.append(f"unexplained: {acc['unexplained']}")
    return "\n".join(lines) + "\n"


def apply(cfg, name):
    """Make a dry run current: sync its export into the records ledger (content identity: a repeat adds nothing)."""
    folder = existing_run(cfg, "import", name)
    return ledger.sync(records_home(cfg, "ledger"), folder / "export.json")
