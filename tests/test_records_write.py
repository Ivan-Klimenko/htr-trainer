"""config: Records that only grow have their own root.

Everything under the records root is written by one function, `roots.write_record(path, data)` (a temporary name in
the same folder, flush, fsync, rename), or created by `roots.create_record(path, data)` when it must not exist yet (a
lock), or grown by `roots.append_record(path, data)` for a log that only grows (it refuses when earlier bytes changed). The test runs every writer of records (ledger sync and its lock, a test version, the teacher draw, a card's sheet
and approval) with a spy on file writes and renames, and fails on any write under the records root that does not come
from those two functions.
"""
import builtins
import io
import os
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 7, 10, 30, tzinfo=timezone.utc)
DOORS = {"write_record", "create_record", "append_record"}


def _writer(stack):
    """The first package function on the stack that is not in the standard library."""
    for frame in reversed(stack[:-1]):
        if "/ghtr/" in frame.filename.replace("\\", "/"):
            return Path(frame.filename).stem, frame.name
    return None, None


def test_records_are_written_only_by_the_records_door(sample_setup, tmp_path, monkeypatch):
    """config: Records that only grow have their own root"""
    from ghtr import cards, catalogue, testset, trainset
    from ghtr.config import load

    records = str(sample_setup["records_root"])
    offences = []
    real = {"open": io.open, "rename": os.rename, "replace": os.replace, "os_open": os.open}

    def note(path, what):
        if str(path).startswith(records):
            module, function = _writer(traceback.extract_stack())
            if not (module == "roots" and function in DOORS):
                offences.append(f"{module}.{function}: {what} {path}")

    def spy_open(f, mode="r", *a, **k):
        if any(m in mode for m in "wax+"):
            note(f, f"open {mode}")
        return real["open"](f, mode, *a, **k)

    def spy_os_open(path, flags, *a, **k):
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            note(path, "os.open")
        return real["os_open"](path, flags, *a, **k)

    monkeypatch.setattr(builtins, "open", spy_open)
    monkeypatch.setattr(io, "open", spy_open)
    monkeypatch.setattr(os, "open", spy_os_open)
    monkeypatch.setattr(os, "rename", lambda a, b: (note(b, "rename"), real["rename"](a, b))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (note(b, "replace"), real["replace"](a, b))[1])

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], sample_setup["records_root"] / "ledger",
                        ("export_1.json", "export_2.json", "export_3.json"))
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    monkeypatch.undo()
    assert offences == []


def test_write_record_leaves_nothing_half_written(tmp_path, monkeypatch):
    """config: Records that only grow have their own root"""
    from ghtr import roots

    target = tmp_path / "decision.json"

    def die(a, b):
        raise OSError("planted: the rename dies")

    monkeypatch.setattr(os, "replace", die)
    with pytest.raises(OSError, match="planted"):
        roots.write_record(target, b"{}")
    monkeypatch.undo()
    assert not target.exists()
    roots.write_record(target, b"{}")
    assert target.read_bytes() == b"{}"


def test_create_record_refuses_an_existing_file(tmp_path):
    """config: Records that only grow have their own root"""
    from ghtr import roots

    roots.create_record(tmp_path / ".lock", b"host x")
    with pytest.raises(FileExistsError):
        roots.create_record(tmp_path / ".lock", b"host y")


@pytest.mark.xfail(strict=True, reason="not built yet")
def test_append_record_only_adds(tmp_path):
    """config: Records that only grow have their own root"""
    from ghtr import roots

    log = tmp_path / "log.jsonl"
    roots.append_record(log, b'{"n": 1}\n')
    roots.append_record(log, b'{"n": 2}\n')
    assert log.read_bytes() == b'{"n": 1}\n{"n": 2}\n'
    log.write_bytes(b'{"n": 9}\n{"n": 2}\n')                                # an earlier row changed on disk
    with pytest.raises(roots.RecordChanged, match=r"log\.jsonl: earlier rows changed since the last entry"):
        roots.append_record(log, b'{"n": 3}\n')
