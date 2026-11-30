"""The Drive backup as one command (spec housekeeping).

What may leave the machines is the records file `backup.toml`: each kind the owner listed (`[kinds.<kind>]`, a root and
folder as "records:ledger", "output:catalogue", "model:…", "data:…", with its owner source) and the folders that never
leave (`[never.<folder>]`, with the reason: third-party sets, the bot's photos). Each run archives every listed kind into
a dated folder on the remote, moves dated folders older than STALE_DAYS into `_to_remove/` (which only the owner
empties), and logs itself; the status shows the backup's age. A remote can upload, list and move; it has no way to
delete, and the rclone remote is built from three verbs only.
"""
import io
import json
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
from datetime import datetime
from pathlib import Path

from .roots import BACKUP_ROOTS, RecordChanged, append_record, backup_source, records_home

KINDS = ("ledger", "catalogue", "registries", "models", "label data", "line pictures")   # what the owner listed
STALE_DAYS = 7          # a named value: dated folders older than this move to _to_remove (the owner empties it)
REMOVING = "_to_remove"


class BackupError(Exception):
    pass


# --- Remotes: upload, list, move; never delete ------------------------------------------------------------------------

class FolderRemote:
    """A folder standing in for the Drive (tests, or a mounted disk)."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def upload(self, local, name):
        target = self.folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local, target)

    def folders(self):
        return sorted(p.name for p in self.folder.iterdir() if p.is_dir()) if self.folder.is_dir() else []

    def move(self, name, to):
        target = self.folder / to
        target.parent.mkdir(parents=True, exist_ok=True)
        (self.folder / name).rename(target)


class RcloneRemote:
    """The owner's private Drive through rclone (on the Mac only); built from these verbs and no others."""
    VERBS = ("copyto", "moveto", "lsf")

    def __init__(self, remote):
        self.remote = remote.rstrip("/")

    def run(self, verb, *args):
        if verb not in self.VERBS:
            raise BackupError(f"rclone verb {verb} is not one the backup may use")
        return subprocess.run(["rclone", verb, *args], capture_output=True, text=True, check=True).stdout

    def upload(self, local, name):
        self.run("copyto", str(local), f"{self.remote}/{name}")

    def folders(self):
        return sorted(x.rstrip("/") for x in self.run("lsf", "--dirs-only", self.remote).splitlines() if x)

    def move(self, name, to):
        self.run("moveto", f"{self.remote}/{name}", f"{self.remote}/{to}")


# --- The plan ---------------------------------------------------------------------------------------------------------

def plan(cfg):
    """[(kind, local folder)] of what this run archives; refuses a kind the owner did not list and any folder that
    never leaves."""
    path = records_home(cfg, "backup.toml")
    if not path.is_file():
        raise BackupError("backup plan: there is no backup.toml listing what may leave the machines")
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    never = data.get("never", {})
    out = []
    for kind, row in sorted(data.get("kinds", {}).items()):
        root, _, folder = row["from"].partition(":")
        top = folder.split("/")[0]
        if top in never:                                 # first: what never leaves, whatever it is called
            raise BackupError(f"backup plan: {row['from']} may not leave the machines ({never[top]['why']})")
        if kind not in KINDS:
            raise BackupError(f"backup plan: kind {kind} is not one the owner listed ({', '.join(KINDS)})")
        if not row.get("source"):
            raise BackupError(f"backup plan: kind {kind} has no source")
        if root not in BACKUP_ROOTS:
            raise BackupError(f"backup plan: {row['from']} names no root")
        out.append((kind, backup_source(cfg, root, folder)))
    return out


def archive(folder):
    """A gzip'd tar of a folder, its members in name order."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path in sorted(Path(folder).rglob("*")):
            if path.is_file():
                tar.add(path, arcname=str(path.relative_to(folder)))
    return buffer.getvalue()


# --- One run ----------------------------------------------------------------------------------------------------------

def run(cfg, remote, now):
    """Archive every planned kind into today's folder on the remote, move stale dated folders into _to_remove, log
    the run; -> {"date", "uploaded", "moved"}."""
    date = now.date().isoformat()
    uploaded = []
    with tempfile.TemporaryDirectory(prefix="ghtr-backup-") as staging:
        for kind, folder in plan(cfg):
            if not folder.exists():
                raise BackupError(f"backup: {kind} folder {folder} does not exist")
            local = Path(staging) / f"{kind}.tar.gz"
            local.write_bytes(archive(folder))
            remote.upload(local, f"{date}/{kind}.tar.gz")
            uploaded.append(f"{date}/{kind}.tar.gz")
    moved = []
    for name in remote.folders():
        try:
            age = (now.date() - datetime.strptime(name, "%Y-%m-%d").date()).days
        except ValueError:
            continue                                     # _to_remove and anything else not dated
        if age > STALE_DAYS:
            remote.move(name, f"{REMOVING}/{name}")
            moved.append(name)
    entry = {"at": now.isoformat(), "date": date, "uploaded": uploaded, "moved": moved}
    try:
        append_record(records_home(cfg, "backups.jsonl"), (json.dumps(entry) + "\n").encode("utf-8"))
    except RecordChanged as e:
        raise BackupError(str(e)) from None
    return entry


def status(cfg, now):
    """One line: how old the last backup is, how many archives it holds, and its date."""
    path = records_home(cfg, "backups.jsonl")
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []
    if not rows:
        return "backup: never run"
    last = rows[-1]
    hours = int((now - datetime.fromisoformat(last["at"])).total_seconds() // 3600)
    return f"backup: {hours} h old ({len(last['uploaded'])} archives, {last['date']})"
