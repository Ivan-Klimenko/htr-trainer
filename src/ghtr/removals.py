"""Removals (spec housekeeping): nothing is removed without a list and the owner's yes.

A removal is: a list (every path with its size and digest, and what would be lost), the owner's yes in their words,
then — only while no job runs — each item rechecked (one that changed after the list is skipped and named), renamed
into `_to_delete/<removal>/` under its own root (never deleted here), and verified at its new place. Every step is a
write-once record under `removals/`. Emptying `_to_delete/` is the owner's.
"""
import hashlib
import json
from pathlib import Path

from .roots import create_record, owning_root, queue_home, records_home

TARGET = "_to_delete"


class RemovalError(Exception):
    pass


def digest(path):
    path = Path(path)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    h = hashlib.sha256()
    for item in sorted(p for p in path.rglob("*") if p.is_file()):
        h.update(str(item.relative_to(path)).encode("utf-8"))
        h.update(hashlib.sha256(item.read_bytes()).digest())
    return h.hexdigest()


def size(path):
    path = Path(path)
    return path.stat().st_size if path.is_file() else sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def root_of(cfg, path):
    root = owning_root(cfg, path)
    if root is None:
        raise RemovalError(f"{path} is under none of the data, output and model roots")
    return root


def record(cfg, rid, part, data):
    folder = records_home(cfg, "removals")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        create_record(folder / f"{rid}.{part}.json", (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode())
    except FileExistsError:
        raise RemovalError(f"{rid} already has its {part} record; a removal is written once") from None
    return data


def read(cfg, rid, part):
    path = records_home(cfg, "removals") / f"{rid}.{part}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def propose(cfg, rid, paths, losses, now):
    """The list the owner says yes to: each path with its size and digest, and what would be lost."""
    items = [{"path": str(p), "bytes": size(p), "sha256": digest(p), "root": str(root_of(cfg, p))} for p in paths]
    return record(cfg, rid, "list", {"removal": rid, "items": items, "losses": losses, "listed_at": now.isoformat()})


def approve(cfg, rid, words, via):
    if read(cfg, rid, "list") is None:
        raise RemovalError(f"{rid} has no list; the owner says yes to a list")
    if not words or not words.strip():
        raise RemovalError(f"{rid}: the yes needs the owner's words")
    return record(cfg, rid, "yes", {"removal": rid, "words": words, "via": via})


def running_jobs(cfg):
    folder = queue_home(cfg) / "running"
    return sorted(p.stem for p in folder.glob("*.json")) if folder.is_dir() else []


def apply(cfg, rid, now):
    """Recheck, rename into _to_delete, verify; -> the record of what was moved, skipped and verified."""
    listed = read(cfg, rid, "list")
    if listed is None:
        raise RemovalError(f"{rid} has no list")
    if read(cfg, rid, "yes") is None:
        raise RemovalError(f"{rid} has no yes from the owner")
    busy = running_jobs(cfg)
    if busy:
        raise RemovalError(f"a job is running ({', '.join(busy)}); data moves wait")
    moved, skipped, places = [], [], []
    for item in listed["items"]:
        path = Path(item["path"])
        if not path.exists() or digest(path) != item["sha256"]:
            skipped.append({"path": item["path"], "why": "changed after the list" if path.exists() else "gone"})
            continue
        root = Path(item["root"])
        target = root / TARGET / rid / path.resolve().relative_to(root)
        target.parent.mkdir(parents=True, exist_ok=True)
        path.rename(target)
        moved.append(item["path"])
        places.append((target, item["sha256"]))
    verified = all(t.exists() and digest(t) == d for t, d in places) and not any(Path(p).exists() for p in moved)
    return record(cfg, rid, "done", {"removal": rid, "moved": moved, "skipped": skipped, "verified": verified,
                                     "at": now.isoformat()})
