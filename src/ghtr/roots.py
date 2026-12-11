"""The only door to the data, output and records roots (spec config).

Every data folder a command reads is obtained from `check_input` (or `input_folders`, for checks that list the
registry); every folder a command writes into is obtained from `run_folder`, or, for records that only grow, from
`records_home`. No other module builds a path from a root; a test scans the package for that.
"""
import hashlib
import os
import shutil
import tempfile
from dataclasses import replace
from datetime import timezone
from pathlib import Path
from types import MappingProxyType

from .config import USES


class InputRefused(Exception):
    pass


class RecordChanged(Exception):
    pass


class RunNameUsed(Exception):
    pass


def check_input(cfg, folder, use):
    """The path of a registered data folder, if it is listed for this use."""
    if use not in USES:
        raise InputRefused(f"unknown use {use!r}")
    if folder not in cfg.inputs:
        raise InputRefused(f"{folder}: not registered in {cfg.path}")
    if use not in cfg.inputs[folder]:
        raise InputRefused(f"{folder}: not listed for {use} (listed: {', '.join(sorted(cfg.inputs[folder]))})")
    return cfg.data_root / folder


def input_folders(cfg):
    """Every registered data folder -> its path (for checks of the registry itself; reads go through check_input)."""
    return {folder: cfg.data_root / folder for folder in cfg.inputs}


def run_folder(cfg, command, run):
    """A new, empty folder <output root>/<command>/<run>; a run name is never reused."""
    folder = cfg.output_root / command / run
    try:
        folder.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise RunNameUsed(f"run name already used: {command}/{run}") from None
    return folder


def planned_run(cfg, command, run):
    """The folder <output root>/<command>/<run> a later run will make, for a job file to name; nothing is made."""
    return cfg.output_root / command / run


def report_folder(cfg, command):
    """<output root>/<command>, made: the folder of a command whose report is rewritten each run (latest.json)."""
    folder = cfg.output_root / command
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def records_home(cfg, name):
    """A record file or folder under the records root (for example "ledger", "split.toml"); made by its writer."""
    return cfg.records_root / name


def latest_run(cfg, command):
    """The newest run folder of a command under the output root, or None."""
    folder = cfg.output_root / command
    runs = sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []
    return runs[-1] if runs else None


def runs_of(cfg, command):
    """Every run folder of a command under the output root, by name."""
    folder = cfg.output_root / command
    return sorted(p for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


def existing_run(cfg, command, name):
    """An existing run folder of a command under the output root, for reading."""
    folder = cfg.output_root / command / name
    if not folder.is_dir():
        raise InputRefused(f"{command}/{name}: no such run")
    return folder


def run_name(moment):
    """A run's name: its UTC time to the second."""
    return moment.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


RECORDS_TO_COPY = ("split.toml", "document_tags.toml", "never_train.toml", "teacher_draw.json", "decisions", "cards",
                   "legacy_picture_rule.toml")


def sandbox(cfg, folder, data=None, inputs=None):
    """A configuration whose records and output roots are inside `folder` (the rehearsal's own), holding a copy of the
    records the chain reads; the data root stays the same and read-only, unless a link gives a data root of its own
    (`data`, a folder inside `folder`, with its registry of `inputs`)."""
    from .release import mark_sandbox

    folder = Path(folder)
    (folder / "records").mkdir(parents=True)
    (folder / "output").mkdir()
    mark_sandbox(folder, "the rehearsal's own records and output")
    for name in RECORDS_TO_COPY:
        source = cfg.records_root / name
        if source.is_dir():
            shutil.copytree(source, folder / "records" / name)
        elif source.is_file():
            shutil.copy2(source, folder / "records" / name)
    from .config import write

    inner = replace(cfg, records_root=folder / "records", output_root=folder / "output", path=folder / "sandbox.toml")
    if data is not None:
        inner = replace(inner, data_root=Path(data), inputs=MappingProxyType(dict(inputs)))
    write(inner, inner.path)                 # the sandbox's own configuration file, the same one its jobs are given
    return inner


def queue_home(cfg):
    """The queue's folder under the output root (pending, running, done, failed, held, logs)."""
    return cfg.output_root / "queue"


def write_record(path, data):
    """The one way to write under the records root: bytes to a file, or {relative path: bytes} to a new folder; written
    under a temporary name in the same folder, flushed, synced, then renamed into place."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, dict):
        temporary = Path(tempfile.mkdtemp(prefix=f".{path.name}.being-written-", dir=path.parent))
        for rel, content in data.items():
            (temporary / rel).parent.mkdir(parents=True, exist_ok=True)
            with open(temporary / rel, "wb") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
        os.rename(temporary, path)
        return path
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.being-written-", dir=path.parent)
    os.close(fd)
    try:
        with open(temporary, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path


def create_record(path, data):
    """Create a record file that must not exist yet (a lock); FileExistsError if it does."""
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    return Path(path)


BACKUP_ROOTS = {"records": "records_root", "output": "output_root", "model": "model_root", "data": "data_root"}


def backup_source(cfg, root, folder):
    """A folder the backup archives (read only): <root>/<folder> for a named root, or None when the root is unknown."""
    name = BACKUP_ROOTS.get(root)
    return Path(getattr(cfg, name)) / folder if name else None


def owning_root(cfg, path):
    """The data, output or model root a path lies under (not the root itself), or None: where a removal renames it."""
    path = Path(path).resolve()
    for name in ("data_root", "output_root", "model_root"):
        root = Path(getattr(cfg, name)).resolve()
        if path.is_relative_to(root) and path != root:
            return root
    return None


def append_record(path, data):
    """Grow a log that only grows: check that its bytes so far are the ones the last entry left (their sha256 is kept
    beside it in "<name>.sha256"), append `data`, flush, fsync, then record the new digest. A log whose earlier bytes
    changed is refused, never rewritten."""
    path = Path(path)
    seal = path.with_name(path.name + ".sha256")
    before = path.read_bytes() if path.is_file() else b""
    expected = seal.read_text(encoding="utf-8").strip() if seal.is_file() else hashlib.sha256(b"").hexdigest()
    if hashlib.sha256(before).hexdigest() != expected:
        raise RecordChanged(f"{path.name}: earlier rows changed since the last entry")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    write_record(seal, (hashlib.sha256(before + data).hexdigest() + "\n").encode("utf-8"))
    return path


def planned_run(cfg, command, name):
    """Where a run of a command will be written (not made yet)."""
    return cfg.output_root / command / name

