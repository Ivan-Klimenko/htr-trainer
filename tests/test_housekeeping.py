"""housekeeping: Drive backup as one command; Nothing is removed without a list and the owner's yes; Retired mechanisms
stay retired; Every known fault is a test; What may leave the machines.

`ghtr backup` (backup.py) archives what the records file `backup.toml` lists as allowed to leave (each kind with its
owner source; folders that never leave named with their reason) into dated folders on a remote; a remote has upload,
list and move, and no delete; stale dated folders move to `_to_remove/`, which the owner empties; every run is logged
and the status shows the backup's age. Removals (removals.py) follow list, the owner's yes, recheck, rename into
`_to_delete/`, verify; never a delete, and never while a job runs. Retired mechanisms (`retired.toml` in the package)
each carry the owner's words and the check that fails if they return. Lessons (tests/data/lessons.toml) each map to a
test, an owner decision with its test, or a process rule with its reason.
"""
import ast
import json
import re
import tomllib
from datetime import datetime, timedelta, timezone
from importlib.resources import files
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


def _all_tests():
    names = set()
    for path in (ROOT / "tests").glob("test_*.py"):
        names |= {n.name for n in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                  if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
    return names


# --- Every known fault is a test --------------------------------------------------------------------------------------

def test_every_lesson_mapped():
    """housekeeping: Every known fault is a test"""
    rows = tomllib.loads((ROOT / "tests" / "data" / "lessons.toml").read_text(encoding="utf-8"))["lessons"]
    tests = _all_tests()
    unmapped = [r["id"] for r in rows if r["kind"] in ("test", "owner decision") and r.get("test") not in tests]
    assert unmapped == []                                                   # names the rows without a test
    assert all(r.get("reason") for r in rows if r["kind"] == "process")     # a process rule says why, in one line
    assert {r["kind"] for r in rows} <= {"test", "owner decision", "process"}
    assert len({r["id"] for r in rows}) == len(rows)


# --- Retired mechanisms stay retired ----------------------------------------------------------------------------------

def test_retired_mechanisms_checked():
    """housekeeping: Retired mechanisms stay retired
    Known-bad: a training set reaching a letter-made synthetic shard"""
    rows = tomllib.loads(files("ghtr").joinpath("retired.toml").read_text(encoding="utf-8"))["mechanisms"]
    tests = _all_tests()
    assert [r["name"] for r in rows if not r.get("words") or not r.get("source")] == []
    assert [r["name"] for r in rows if r["check"] not in tests] == []       # each has a check that fails on return
    assert {"letter_made_synthetic", "glyph_mixing", "english_in_main_model"} <= {r["name"] for r in rows}


# --- The backup -------------------------------------------------------------------------------------------------------

def _backup_setup(sample_setup, never=""):
    (sample_setup["records_root"] / "backup.toml").write_text(
        '[kinds.ledger]\nfrom = "records:ledger"\nsource = "decision:D0001"\n\n'
        '[kinds.registries]\nfrom = "records:tests"\nsource = "decision:D0001"\n' + never, encoding="utf-8")
    (sample_setup["records_root"] / "ledger").mkdir(exist_ok=True)
    (sample_setup["records_root"] / "ledger" / "000001").mkdir(exist_ok=True)
    (sample_setup["records_root"] / "ledger" / "000001" / "records.jsonl").write_text("{}\n", encoding="utf-8")
    (sample_setup["records_root"] / "tests").mkdir(exist_ok=True)


def test_backup_plan_never_deletes(sample_setup, tmp_path):
    """housekeeping: Drive backup as one command"""
    from ghtr import backup

    _backup_setup(sample_setup)
    cfg, drive = _cfg(sample_setup), tmp_path / "drive"
    remote = backup.FolderRemote(drive)
    first = backup.run(cfg, remote, NOW - timedelta(days=10))
    assert sorted(first["uploaded"]) == ["2025-12-29/ledger.tar.gz", "2025-12-29/registries.tar.gz"]
    second = backup.run(cfg, remote, NOW)
    assert second["moved"] == ["2025-12-29"]                                 # stale: to the folder for removing
    assert (drive / "_to_remove" / "2025-12-29" / "ledger.tar.gz").is_file()   # moved, never deleted
    assert (drive / "2026-01-08" / "ledger.tar.gz").is_file()
    assert not hasattr(backup.FolderRemote, "delete") and not hasattr(backup.RcloneRemote, "delete")
    assert set(backup.RcloneRemote.VERBS) <= {"copyto", "moveto", "lsf"}    # the real remote cannot delete either


def test_backup_status_shows_its_age(sample_setup, tmp_path):
    """housekeeping: Drive backup as one command"""
    from ghtr import backup

    _backup_setup(sample_setup)
    cfg = _cfg(sample_setup)
    assert backup.status(cfg, NOW) == "backup: never run"
    backup.run(cfg, backup.FolderRemote(tmp_path / "drive"), NOW - timedelta(hours=30))
    assert backup.status(cfg, NOW) == "backup: 30 h old (2 archives, 2026-01-07)"


def test_backup_plan_lists_only_allowed(sample_setup, tmp_path):
    """housekeeping: What may leave the machines
    Known-bad: a backup plan listing a third-party dataset"""
    from ghtr import backup

    _backup_setup(sample_setup, '\n[kinds.photos]\nfrom = "data:pages"\nsource = "decision:D0001"\n\n'
                                '[never.pages]\nwhy = "a third-party set (made-up for the test)"\n')
    with pytest.raises(backup.BackupError, match=r"backup plan: data:pages may not leave the machines \(a third-party "
                                                 r"set \(made-up for the test\)\)"):
        backup.plan(_cfg(sample_setup))
    _backup_setup(sample_setup, '\n[kinds.everything]\nfrom = "output:"\nsource = "decision:D0001"\n')
    with pytest.raises(backup.BackupError, match=r"backup plan: kind everything is not one the owner listed"):
        backup.plan(_cfg(sample_setup))


# --- Removals ---------------------------------------------------------------------------------------------------------

def _files(sample_setup):
    folder = sample_setup["output_root"] / "old"
    folder.mkdir()
    for name in ("a.txt", "b.txt"):
        (folder / name).write_text(f"{name}\n", encoding="utf-8")
    return [folder / "a.txt", folder / "b.txt"]


def test_removal_protocol(sample_setup):
    """housekeeping: Nothing is removed without a list and the owner's yes"""
    from ghtr import removals

    cfg, paths = _cfg(sample_setup), _files(sample_setup)
    listed = removals.propose(cfg, "R1", paths, losses="two made-up files nobody reads", now=NOW)
    assert [x["bytes"] for x in listed["items"]] == [6, 6]
    with pytest.raises(removals.RemovalError, match=r"R1 has no yes from the owner"):
        removals.apply(cfg, "R1", NOW)
    removals.approve(cfg, "R1", "made-up words for the sample: yes, remove them", via="the test")
    done = removals.apply(cfg, "R1", NOW)
    assert done["moved"] == [str(p) for p in paths] and done["skipped"] == [] and done["verified"] is True
    target = sample_setup["output_root"] / "_to_delete" / "R1" / "old" / "a.txt"
    assert target.read_text(encoding="utf-8") == "a.txt\n" and not paths[0].exists()   # renamed, never deleted


def test_removal_skips_an_item_changed_after_the_list(sample_setup):
    """housekeeping: Nothing is removed without a list and the owner's yes"""
    from ghtr import removals

    cfg, paths = _cfg(sample_setup), _files(sample_setup)
    removals.propose(cfg, "R1", paths, losses="made-up", now=NOW)
    removals.approve(cfg, "R1", "made-up words: yes", via="the test")
    paths[1].write_text("changed after the list\n", encoding="utf-8")
    done = removals.apply(cfg, "R1", NOW)
    assert done["skipped"] == [{"path": str(paths[1]), "why": "changed after the list"}] and paths[1].exists()


def test_removal_waits_for_running_jobs(sample_setup):
    """housekeeping: Nothing is removed without a list and the owner's yes"""
    from ghtr import removals
    from ghtr.roots import queue_home

    cfg, paths = _cfg(sample_setup), _files(sample_setup)
    removals.propose(cfg, "R1", paths, losses="made-up", now=NOW)
    removals.approve(cfg, "R1", "made-up words: yes", via="the test")
    running = queue_home(cfg) / "running"
    running.mkdir(parents=True, exist_ok=True)
    (running / "busy.json").write_text(json.dumps({"name": "busy"}), encoding="utf-8")
    with pytest.raises(removals.RemovalError, match=r"a job is running \(busy\); data moves wait"):
        removals.apply(cfg, "R1", NOW)


def test_no_delete_in_the_backup_or_the_removals():
    """housekeeping: Nothing is removed without a list and the owner's yes"""
    for name in ("backup.py", "removals.py"):
        path = ROOT / "src" / "ghtr" / name
        if path.exists():
            text = path.read_text(encoding="utf-8")
            assert not re.search(r"\b(unlink|rmtree|rmdir|os\.remove|purge|delete)\(", text), name


# --- Three lessons without a test until now ---------------------------------------------------------------------------

def test_reference_difference_compares_label_sources(sample_setup, tmp_path):
    """training-set: What changed against the reference"""
    from ghtr import trainset_plan

    before = [{"id": "l1", "label": "doc/p/l1", "text": "ა", "label_source": "owner"}]
    after = [{"id": "l1", "label": "doc/p/l1", "text": "ა", "label_source": "arbiter"}]
    diff = trainset_plan.against(before, after, {})
    assert diff["changed"] == [{"label": "doc/p/l1", "from": "ა", "to": "ა", "source": "owner → arbiter"}]


def test_hint_of_an_earlier_cut_is_refreshed():
    """desk: Hints shown openly, by the best model, on the current picture"""
    from ghtr import desk

    line = {"label": "doc/p/l1", "id": "x", "current_cut": "knew000000000"}
    hint = desk.hint_of(line, {"x": {"cut": "kold000000000", "text": "ა", "model_sha256": "m" * 64}})
    assert hint["status"] == "being refreshed" and hint["text"] is None
    assert desk.refresh_queue({"x": line}, {"x": {"cut": "kold000000000"}}) == ["doc/p/l1"]


def test_planted_numbers_are_made_up():
    """release: The repository is public, so what may enter it is checked"""
    import importlib.util

    spec = importlib.util.spec_from_file_location("guard", ROOT / "guards" / "public_repo.py")
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    rule = dict(guard.TEXT_RULES)["a document number"]
    found = set()
    for path in [ROOT / "guards" / "public_repo.py", *(ROOT / "tests").glob("test_*.py")]:
        for line in path.read_text(encoding="utf-8").splitlines():
            if rule.search(line):
                found |= set(re.findall(r"(?<![0-9A-Za-z])\d{5,7}(?![0-9A-Za-z])", line))
    assert found and found <= guard.MADE_UP_NUMBERS                        # planted examples use made-up numbers only
