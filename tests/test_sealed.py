"""test-sets: The sealed page test.

A sealed test version is listed in the records file `sealed.toml` (with its source). It is never read, scored or opened
except on the owner's word: `testset.open_sealed(cfg, name, words, via, for_run)` writes a write-once opening record
naming the one read or job it allows; a read or a queued job reaching a sealed version without such a record is refused;
the status shows each sealed version's last opening.
"""
import json
from datetime import datetime, timezone

import pytest

from test_read import _read, trained  # noqa: F401  (the sample trained, the current test version registered)

NOW = datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)


def _seal(trained):
    from ghtr import testset

    name = testset.current(trained["cfg"].records_root / "tests")
    (trained["cfg"].records_root / "sealed.toml").write_text(
        f'[versions.{name}]\nsource = "decision:D0001"\n', encoding="utf-8")
    return name


def test_sealed_test_needs_opening_record(trained):
    """test-sets: The sealed page test"""
    from ghtr import reading, testset

    name = _seal(trained)
    with pytest.raises(reading.ReadError, match=rf"{name} is sealed: reading it needs an opening record naming this "
                                                rf"read \(the owner's word\)"):
        _read(trained, "r1")
    opening = testset.open_sealed(trained["cfg"], name, "made-up words for the sample: open it once", "the test",
                                  for_run="r1", now=NOW)
    record = _read(trained, "r1")
    assert record["opening"] == opening["id"]
    with pytest.raises(reading.ReadError, match=r"no opening record naming this read"):
        _read(trained, "r2")                                              # one opening, one read


def test_known_bad_job_reaching_the_sealed_test(trained):
    """test-sets: The sealed page test
    Known-bad: a job whose inputs reach the sealed test without an opening record"""
    from ghtr import __version__, queue

    name = _seal(trained)
    job = {"name": "peek", "kind": "reading", "version": __version__, "test_version": name, "steps": [],
           "freeze": [], "wait_for": []}
    reason = queue.preflight(trained["cfg"], job)
    assert reason == f"the job reaches the sealed test {name}, and no opening record names it"


def test_status_shows_the_last_opening(trained):
    """test-sets: The sealed page test"""
    from ghtr import testset

    name = _seal(trained)
    assert testset.sealed_status(trained["cfg"]) == [f"sealed test {name}: never opened"]
    testset.open_sealed(trained["cfg"], name, "made-up words for the sample", "the test", for_run="r1", now=NOW)
    [line] = testset.sealed_status(trained["cfg"])
    assert line == f"sealed test {name}: last opened 2026-01-08T12:00:00+00:00 for r1 (1 opening)"
    folder = trained["cfg"].records_root / "openings" / name
    assert [json.loads(p.read_text())["for"] for p in sorted(folder.glob("*.json"))] == ["r1"]


def test_old_opening_history_is_imported_first(trained):
    """test-sets: The sealed page test"""
    from ghtr import sealed

    name = _seal(trained)
    sealed.import_history(trained["cfg"], name, "0" * 64, "2026-01-02T14:30:00+00:00", "a made-up old log")
    assert sealed.sealed_status(trained["cfg"]) == [f"sealed test {name}: last opened 2026-01-02T14:30:00+00:00 for "
                                                    "history (1 opening)"]
    with pytest.raises(sealed.SealedError, match=r"already has opening records"):
        sealed.import_history(trained["cfg"], name, "0" * 64, "2026-01-02T14:30:00+00:00", "again")
