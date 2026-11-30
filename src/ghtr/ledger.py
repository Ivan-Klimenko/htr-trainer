"""The owner ledger (spec ledger): every save from the desk exports, kept once, in order, as a hash chain.

A ledger home holds write-once segments, one per sync that added something: <home>/<NNNNNN>/records.jsonl (one record
per line) and segment.json. A save's identity is its collection, key, UTC time and fields, so the same save seen first as
current and later in the desk's write log is one record. Saves new to the ledger are added in (UTC time, identity) order.
"""
import hashlib
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import __version__

KINDS = {"answers": "answer", "cuts": "cut fix", "tags": "tag", "flags": "flag", "notes": "note", "messages": "message",
         "taps": "tap"}
LOG_SUFFIX = "_log"
GENESIS = "0" * 64
SEGMENT_NAME = re.compile(r"^\d{6}$")
FULL_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?(Z|[+-]\d{2}:\d{2})$")
LOCK_NAME = ".lock"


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
    """Hold the ledger's lock while the block runs; a second holder is refused."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / LOCK_NAME
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise LedgerLocked(f"ledger is locked: {path} ({path.read_text(encoding='utf-8').strip()}); "
                           "if no sync is running, remove that file by hand") from None
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"pid {os.getpid()} since {datetime.now(timezone.utc).isoformat()}\n")
    try:
        yield
    finally:
        path.unlink()


def segments(home):
    home = Path(home)
    if not home.is_dir():
        return []
    return sorted(p for p in home.iterdir() if p.is_dir() and SEGMENT_NAME.match(p.name))


def read(home):
    """Every record in chain order; stops at the first record whose number, link or hash is wrong."""
    records, prev = [], GENESIS
    for folder in segments(home):
        for line in (folder / "records.jsonl").read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            n = len(records) + 1
            body = {k: v for k, v in record.items() if k != "hash"}
            if record.get("n") != n or record.get("prev") != prev or digest(body) != record.get("hash"):
                raise ChainBroken(f"ledger chain broken at record {n} ({folder.name}/records.jsonl)")
            records.append(record)
            prev = record["hash"]
    return records


def head(records):
    return records[-1]["hash"] if records else GENESIS


def check(home, expect_head=None):
    """The ledger's head, after the chain check; with expect_head, also the head recorded in git."""
    found = head(read(home))
    if expect_head is not None and expect_head != found:
        raise HeadMismatch(f"ledger head {found} is not the recorded head {expect_head}")
    return found


def sync(home, export_path):
    """Add the export's saves the ledger does not hold yet, as one new segment; -> the new records."""
    export_path = Path(export_path)
    saves = read_export(export_path)
    with lock(home):
        records = read(home)
        held = {r["id"] for r in records}
        new = []
        for save in sorted(saves, key=lambda s: (s["utc"], identity(s))):
            if identity(save) not in held:
                held.add(identity(save))
                new.append(save)
        if not new:
            return []
        return write_segment(Path(home), records, new, export_path.name)


def write_segment(home, records, saves, export_name):
    prev, added = head(records), []
    for n, save in enumerate(saves, len(records) + 1):
        record = {"n": n, **save, "id": identity(save), "prev": prev}
        record["hash"] = digest(record)
        prev = record["hash"]
        added.append(record)
    existing = segments(home)
    folder = home / f"{int(existing[-1].name) + 1 if existing else 1:06d}"
    folder.mkdir(exist_ok=False)
    (folder / "records.jsonl").write_text("".join(canonical(r) + "\n" for r in added), encoding="utf-8")
    meta = {"export": export_name, "synced_at": datetime.now(timezone.utc).isoformat(), "first": added[0]["n"],
            "count": len(added), "head_before": head(records), "head_after": prev, "version": __version__}
    (folder / "segment.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return added


def current(records):
    """(kind, key) -> the latest save, by UTC time, then by ledger order."""
    out = {}
    for record in sorted(records, key=lambda r: (r["utc"], r["n"])):
        out[(record["kind"], record["key"])] = record
    return out
