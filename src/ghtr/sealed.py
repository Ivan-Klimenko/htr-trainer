"""The sealed page test (spec test-sets): a test version listed in the records file `sealed.toml` (each with its
source) is never read, scored or opened except on the owner's word. Every opening is a write-once record
(`openings/<version>/<n>.json`: the owner's words, who relayed them, when, and the one read or job it allows); a read or
a queued job reaching a sealed version without an opening that names it is refused; the status shows each sealed
version's last opening."""
import json
import tomllib

from . import ledger
from .roots import create_record, records_home
from .split import SplitError, check_source


class SealedError(Exception):
    pass


def ledger_count(cfg):
    home = records_home(cfg, "ledger")
    return len(ledger.read(home)) if home.is_dir() and any(home.iterdir()) else 0


def sealed(cfg):
    """version name -> its row; each row's source checked."""
    path = records_home(cfg, "sealed.toml")
    rows = tomllib.loads(path.read_text(encoding="utf-8")).get("versions", {}) if path.is_file() else {}
    for name, row in rows.items():
        try:
            check_source(f"sealed test {name}", row.get("source"), records_home(cfg, "decisions"), ledger_count(cfg))
        except SplitError as e:
            raise SealedError(str(e)) from None
    return rows


def openings(cfg, name):
    folder = records_home(cfg, "openings") / name
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))] if folder.is_dir() else []


def open_sealed(cfg, name, words, via, for_run, now):
    """Record one opening of a sealed version on the owner's words, for one named read or job; -> the record."""
    if name not in sealed(cfg):
        raise SealedError(f"{name} is not a sealed test")
    if not words or not words.strip():
        raise SealedError(f"opening {name} needs the owner's words")
    folder = records_home(cfg, "openings") / name
    folder.mkdir(parents=True, exist_ok=True)
    n = len(openings(cfg, name)) + 1
    record = {"id": f"{name}-{n:03d}", "version": name, "words": words, "via": via, "for": for_run,
              "at": now.isoformat()}
    create_record(folder / f"{n:03d}.json", (json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return record


def opening_for(cfg, name, run):
    """The opening that names this read or job, or None; only a sealed version needs one."""
    return next((o for o in openings(cfg, name) if o["for"] == run), None)


def sealed_status(cfg):
    """One line per sealed version: never opened, or its last opening."""
    lines = []
    for name in sorted(sealed(cfg)):
        done = openings(cfg, name)
        if not done:
            lines.append(f"sealed test {name}: never opened")
        else:
            last = done[-1]
            lines.append(f"sealed test {name}: last opened {last['at']} for {last['for']} ({len(done)} opening"
                         f"{'s' if len(done) > 1 else ''})")
    return lines


def import_history(cfg, name, log_sha256, last_change, source):
    """The old project's opening log of a sealed set, imported once as the first opening record (kind history): its
    fingerprint, where it came from and its last change, so the status does not start from "never"."""
    if name not in sealed(cfg):
        raise SealedError(f"{name} is not a sealed test")
    if openings(cfg, name):
        raise SealedError(f"{name} already has opening records; the history comes first, once")
    folder = records_home(cfg, "openings") / name
    folder.mkdir(parents=True, exist_ok=True)
    record = {"id": f"{name}-000", "version": name, "kind": "imported history", "words": f"the old opening log ({source})",
              "via": "the import", "for": "history", "at": last_change, "log_sha256": log_sha256}
    create_record(folder / "000.json", (json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return record
