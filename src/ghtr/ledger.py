"""The owner ledger (spec ledger): every save from the desk exports, kept once, in order, as a hash chain.

A ledger home holds write-once segments, one per sync that added something: <home>/<NNNNNN>/records.jsonl (one record
per line) and segment.json (metadata, checked against its records). A segment is written in a temporary folder and gets
its number only when both files are on disk. A save's identity is its collection, key, UTC time and fields, so the same save seen first as
current and later in the desk's write log is one record. Saves new to the ledger are added in (UTC time, identity) order.
"""
import hashlib
import json
import os
import re
import socket
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import release
from .roots import create_record, write_record

KINDS = {"answers": "answer", "cuts": "cut fix", "tags": "tag", "flags": "flag", "notes": "note", "messages": "message",
         "taps": "tap", "choices": "choice"}
LOG_SUFFIX = "_log"
GENESIS = "0" * 64
SEGMENT_NAME = re.compile(r"^\d{6}$")
FULL_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$")
LOCK_NAME = ".lock"
TEMP_MARK = "being-written-"           # a folder a write left unfinished (roots.write_record's temporary name)


class ExportError(Exception):
    pass


class ChainBroken(Exception):
    pass


class HeadMismatch(Exception):
    pass


class LedgerLocked(Exception):
    pass


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def to_utc(at, where):
    """A full time with a zone -> "YYYY-MM-DDTHH:MM:SS.ffffffZ"; anything else is refused."""
    if not isinstance(at, str) or not FULL_TIME.match(at):
        raise ExportError(f"{where}: time {at!r} is not a full time with a zone")
    moment = datetime.fromisoformat(at.replace("Z", "+00:00"))
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def identity(save):
    return digest({k: save[k] for k in ("collection", "key", "utc", "fields")})


def source_of(save):
    """An imported save's source (collection, key, old seq), or None for a desk save (content identity)."""
    fields = save.get("fields") or {}
    return (save["collection"], save["key"], fields["old_seq"]) if "old_seq" in fields else None


def new_saves(records, saves):
    """The saves the ledger does not hold yet, in the order a sync writes them: a desk save by its content, an imported
    save by its source (whatever fields a later import adds)."""
    held = {r["id"] for r in records}
    sources = {source_of(r) for r in records} - {None}
    new = []
    for save in sorted(saves, key=lambda s: (s["utc"], identity(s))):
        source = source_of(save)
        if identity(save) in held or (source is not None and source in sources):
            continue
        held.add(identity(save))
        if source is not None:
            sources.add(source)
        new.append(save)
    return new


def once_per_source(records):
    """(the records with each imported source read once: the first in ledger order, the repeats listed). A repeat is a
    record an earlier content-identity sync appended for a source already held."""
    first, kept, repeats = {}, [], []
    for record in records:
        source = source_of(record)
        if source is None or source not in first:
            if source is not None:
                first[source] = record
            kept.append(record)
            continue
        repeats.append(repeat_entry(first[source], record))
    return kept, repeats


def repeat_entry(first, repeat):
    """How a repeated source differs from its first record: fields it adds, drops or changes, in words."""
    a, b = first["fields"], repeat["fields"]
    later = sorted(set(b) - set(a))
    dropped = sorted(set(a) - set(b))
    changed = sorted(k for k in set(a) & set(b) if a[k] != b[k])
    why = []
    if later:
        why.append(f"re-imported with a later field: {', '.join(later)}")
    if changed:
        why.append(f"re-imported with a changed field: {', '.join(changed)}")
    if dropped:
        why.append(f"re-imported without a field: {', '.join(dropped)}")
    out = {"source": list(source_of(repeat)), "n": repeat["n"], "first_n": first["n"], "later_fields": later,
           "why": "; ".join(why) or "re-imported unchanged"}
    if changed:
        out["changed_fields"] = changed
    if dropped:
        out["dropped_fields"] = dropped
    return out


def read_export(path):
    """A desk export -> its saves (current and overwritten), each with kind, collection, key, at, utc, fields, source."""
    path = Path(path)
    collections = json.loads(path.read_text(encoding="utf-8")).get("collections")
    if not isinstance(collections, dict):
        raise ExportError(f"{path.name}: no collections")
    saves = []
    for name, entries in collections.items():
        base = name.removesuffix(LOG_SUFFIX)
        if base not in KINDS:
            raise ExportError(f"{path.name}: unknown collection {name!r}")
        for entry in entries:
            key = entry.get("key")
            if not key:
                raise ExportError(f"{path.name}: {name}: a save without a key")
            where = f"{path.name}: {name}: {key}"
            if "at" not in entry:
                raise ExportError(f"{where}: no time")
            saves.append({"kind": KINDS[base], "collection": base, "key": key, "at": entry["at"],
                          "utc": to_utc(entry["at"], where), "fields": entry.get("fields", {}),
                          "source": f"{path.name}:{name}"})
    return saves


@contextmanager
def lock(home):
    """Hold the ledger's lock while the block runs; a second holder is refused. The lock names its host and process."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / LOCK_NAME
    holder = f"host {socket.gethostname()} pid {os.getpid()} since {datetime.now(timezone.utc).isoformat()}\n"
    try:
        create_record(path, holder.encode("utf-8"))
    except FileExistsError:
        raise LedgerLocked(f"ledger is locked: {path} ({path.read_text(encoding='utf-8').strip()}); "
                           "if no sync is running on that host, remove that file by hand") from None
    try:
        yield
    finally:
        path.unlink()


def segments(home):
    """The segment folders in order; a folder still being written (a temporary name) is not a segment."""
    home = Path(home)
    if not home.is_dir():
        return []
    return sorted(p for p in home.iterdir() if p.is_dir() and SEGMENT_NAME.match(p.name))


def segment_records(folder):
    path = folder / "records.jsonl"
    if not path.is_file():
        raise ChainBroken(f"ledger chain broken: {folder.name}: no records file")
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    if lines[-1] != "":
        raise ChainBroken(f"ledger chain broken: {folder.name}: line {len(lines)} is not a whole record")
    records = []
    for i, line in enumerate(lines[:-1], 1):
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            raise ChainBroken(f"ledger chain broken: {folder.name}: line {i} is not a whole record") from None
    return records


def read_segments(home):
    """[(segment folder, its records)] in chain order; stops at the first record whose number, link or hash is wrong."""
    out, n, prev = [], 0, GENESIS
    for folder in segments(home):
        records = segment_records(folder)
        for record in records:
            n += 1
            body = {k: v for k, v in record.items() if k != "hash"}
            if record.get("n") != n or record.get("prev") != prev or digest(body) != record.get("hash"):
                raise ChainBroken(f"ledger chain broken at record {n} ({folder.name}/records.jsonl)")
            prev = record["hash"]
        out.append((folder, records))
    return out


def read(home):
    """Every record in chain order, after the chain check."""
    return [record for _, records in read_segments(home) for record in records]


def unfinished(home):
    """Folders left by a sync that died before its segment was in place (never read; listed for a person)."""
    home = Path(home)
    return sorted(p.name for p in home.iterdir() if p.is_dir() and p.name.startswith(".") and TEMP_MARK in p.name) \
        if home.is_dir() else []


def head(records):
    return records[-1]["hash"] if records else GENESIS


def check_segment_meta(folder, records):
    """segment.json must describe its records: first number, count, head before and after."""
    path = folder / "segment.json"
    if not path.is_file():
        raise ChainBroken(f"ledger chain broken: {folder.name}: no segment.json")
    meta = json.loads(path.read_text(encoding="utf-8"))
    actual = {"first": records[0]["n"] if records else None, "count": len(records),
              "head_before": records[0]["prev"] if records else None, "head_after": head(records)}
    for field, value in actual.items():
        if meta.get(field) != value:
            raise ChainBroken(f"{folder.name}/segment.json disagrees with its records: {field} {meta.get(field)}, "
                              f"records {value}")


def check(home, expect_head=None):
    """The ledger's head, after the chain check and the check of every segment.json; with expect_head, also the head
    recorded in git."""
    parts = read_segments(home)
    for folder, records in parts:
        check_segment_meta(folder, records)
    found = head([record for _, records in parts for record in records])
    if expect_head is not None and expect_head != found:
        raise HeadMismatch(f"ledger head {found} is not the recorded head {expect_head}")
    return found


def sync(home, export_path):
    """Add the export's saves the ledger does not hold yet, as one new segment; -> the new records."""
    export_path = Path(export_path)
    saves = read_export(export_path)
    with lock(home):
        records = read(home)
        new = new_saves(records, saves)
        if not new:
            return []
        return write_segment(Path(home), records, new, export_path.name)


def put_in_place(final, files):
    """The last step of a sync: the finished segment, written whole under a temporary name, gets its number."""
    write_record(final, files)


def write_segment(home, records, saves, export_name):
    """Write the new records into a temporary folder in the home, then give it the next segment number."""
    prev, added = head(records), []
    for n, save in enumerate(saves, len(records) + 1):
        record = {"n": n, **save, "id": identity(save), "prev": prev}
        record["hash"] = digest(record)
        prev = record["hash"]
        added.append(record)
    existing = segments(home)
    final = home / f"{int(existing[-1].name) + 1 if existing else 1:06d}"
    meta = {"export": export_name, "synced_at": datetime.now(timezone.utc).isoformat(), "first": added[0]["n"],
            "count": len(added), "head_before": head(records), "head_after": prev, "package": release.stamp()}
    put_in_place(final, {"records.jsonl": "".join(canonical(r) + "\n" for r in added).encode("utf-8"),
                         "segment.json": (json.dumps(meta, indent=1) + "\n").encode("utf-8")})
    return added


def current(records):
    """(kind, key) -> the latest save, by UTC time, then by ledger order."""
    out = {}
    for record in sorted(records, key=lambda r: (r["utc"], r["n"])):
        out[(record["kind"], record["key"])] = record
    return out


# --- A desk stamp from a named read of the live desk ------------------------------------------------------------------

STAMP_LIMIT_MINUTES = 60          # the catalogue's limit (catalogue.STAMP_MINUTES), checked again there at build time


class StampRefused(Exception):
    pass


def make_stamp(live, now):
    """A read of the live desk (read_at, read_by, desk, newest per ledger collection) -> the stamp; taken_at is the
    read's time. A read without a reader, older than the limit, or naming a collection the ledger does not know is
    refused."""
    if not str(live.get("read_by", "")).strip():
        raise StampRefused("the read names no reader")
    if not str(live.get("desk", "")).strip():
        raise StampRefused("the read names no desk")
    read_at = to_utc(live["read_at"], "the read's time")
    age = int((now - datetime.fromisoformat(read_at.replace("Z", "+00:00"))).total_seconds() // 60)
    if age > STAMP_LIMIT_MINUTES:
        raise StampRefused(f"the read is {age} minutes old (at most {STAMP_LIMIT_MINUTES})")
    for collection, newest in live["newest"].items():
        if collection not in KINDS:
            raise StampRefused(f"{collection} is not a ledger collection")
        to_utc(newest, f"the read's newest {collection}")
    return {"taken_at": live["read_at"], "newest": dict(live["newest"]), "read_by": live["read_by"],
            "desk": live["desk"]}
