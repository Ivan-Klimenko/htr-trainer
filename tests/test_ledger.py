"""ledger: Every owner save is kept once, in order; The ledger is a hash chain, anchored in git.

The ledger is a folder of segments, one per sync that added something: <home>/<NNNNNN>/records.jsonl (one record per line)
and segment.json (export, sync time, first record number, count, head before and after, package version). Segments are
written once and never rewritten. The command's home is <records root>/ledger (the records root holds what only grows
and is backed up; the output root holds what can be made again); the rehearsal uses a home inside its own run folder. A
sync holds a lock file in the home; a second sync that finds it is refused and writes nothing.
A record: n, kind, collection, key, at (as the export gave it), utc (the same moment in UTC, "YYYY-MM-DDTHH:MM:SS.ffffffZ",
used for ordering), fields, source, id (the save's identity: collection, key, utc and fields, so a save seen first as
current and later in the write log is one save), prev (the previous record's hash), hash. A time must be a full date and
time with seconds and a zone (Z or an offset, which is converted); anything else is refused.
The two later ledger requirements (a fresh desk stamp, saves after a build) come with the first build, the catalogue.
"""
import json
import shutil
import socket

import pytest

KINDS = {"answers": "answer", "cuts": "cut fix", "tags": "tag", "flags": "flag", "notes": "note", "messages": "message",
         "taps": "tap"}


def export_file(folder, name, collections, exported_at="2026-01-07T10:00:00Z"):
    path = folder / name
    path.write_text(json.dumps({"exported_at": exported_at, "collections": collections}, ensure_ascii=False),
                    encoding="utf-8")
    return path


def save(key, at, **fields):
    return {"key": key, "at": at, "fields": fields}


def segment_files(home):
    return {p.relative_to(home): p.read_bytes() for p in sorted(home.rglob("*")) if p.is_file()}


@pytest.fixture
def exports(sample_setup):
    return sample_setup["data_root"] / "desk_export"


def test_sync_keeps_every_save_once(exports, tmp_path):
    """ledger: Every owner save is kept once, in order"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    added = ledger.sync(home, exports / "export_1.json")
    assert len(added) == 9
    assert {r["kind"] for r in added} == set(KINDS.values())
    assert [r["n"] for r in added] == list(range(1, 10))
    assert [r["at"] for r in added] == sorted(r["at"] for r in added)
    assert all(r["source"] == f"export_1.json:{r['collection']}" for r in added)
    assert ledger.read(home) == added


def test_overwritten_and_repeated_saves_are_kept_once(exports, tmp_path):
    """ledger: Every owner save is kept once, in order"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")
    first = segment_files(home)
    added = ledger.sync(home, exports / "export_2.json")
    assert [(r["key"], r["at"]) for r in added] == [
        ("read/docA/p1/l04", "2026-01-06T08:00:00Z"), ("read/docA/p1/l04", "2026-01-06T08:10:00Z"),
        ("script/docC", "2026-01-06T08:20:00Z"), ("read/docA/p1/l01", "2026-01-06T08:30:00Z")]
    assert [r["source"] for r in added][:1] == ["export_2.json:answers_log"]
    records = ledger.read(home)
    assert len(records) == 13 and [r["n"] for r in records] == list(range(1, 14))
    assert {p: b for p, b in segment_files(home).items() if p in first} == first      # earlier segments untouched


def test_two_saves_on_one_line_later_is_current(exports, tmp_path):
    """ledger: Every owner save is kept once, in order"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")
    ledger.sync(home, exports / "export_2.json")
    current = ledger.current(ledger.read(home))
    assert current[("answer", "read/docA/p1/l04")]["fields"]["text"] == "ერთი, ორი, სამი, ოთხი"
    assert current[("answer", "read/docA/p1/l01")]["at"] == "2026-01-06T08:30:00Z"


def test_same_export_twice_adds_nothing(exports, tmp_path):
    """ledger: Every owner save is kept once, in order"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")
    before = segment_files(home)
    assert ledger.sync(home, exports / "export_1.json") == []
    assert segment_files(home) == before


def test_known_bad_save_without_time_is_refused(tmp_path):
    """ledger: Every owner save is kept once, in order"""
    from ghtr import ledger

    bad = export_file(tmp_path, "bad.json", {"answers": [save("k1", "2026-01-07T09:00:00Z", text="ა"),
                                                          {"key": "k2", "fields": {"text": "ბ"}}]})
    with pytest.raises(ledger.ExportError, match=r"bad\.json: answers: k2: no time"):
        ledger.sync(tmp_path / "ledger", bad)
    assert not (tmp_path / "ledger").exists()


def test_known_bad_unknown_collection_is_refused(tmp_path):
    """ledger: Every owner save is kept once, in order"""
    from ghtr import ledger

    bad = export_file(tmp_path, "bad.json", {"answrs": [save("k1", "2026-01-07T09:00:00Z", text="ა")]})
    with pytest.raises(ledger.ExportError, match="unknown collection 'answrs'"):
        ledger.sync(tmp_path / "ledger", bad)


def _synced_twice(exports, home):
    from ghtr import ledger

    ledger.sync(home, exports / "export_1.json")
    ledger.sync(home, exports / "export_2.json")
    return home / "000001" / "records.jsonl", home / "000002" / "records.jsonl"


def _rewrite(path, change):
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(change(lines)) + "\n", encoding="utf-8")


def test_chain_catches_tampering(exports, tmp_path):
    """ledger: The ledger is a hash chain, anchored in git
    Known-bad: one record's text edited by hand"""
    from ghtr import ledger

    cases = {
        "edited": lambda lines: [lines[0].replace("გამარჯობა", "გამარჯობათ")] + lines[1:],
        "removed": lambda lines: lines[:2] + lines[3:],
        "reordered": lambda lines: [lines[1], lines[0]] + lines[2:],
    }
    for name, change in cases.items():
        home = tmp_path / name
        first, _ = _synced_twice(exports, home)
        _rewrite(first, change)
        with pytest.raises(ledger.ChainBroken, match=r"record \d+"):
            ledger.read(home)


def test_chain_catches_a_removed_segment(exports, tmp_path):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    _synced_twice(exports, home)
    shutil.rmtree(home / "000001")
    with pytest.raises(ledger.ChainBroken):
        ledger.read(home)


def test_head_must_match_the_recorded_head(exports, tmp_path):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    _synced_twice(exports, home)
    head = ledger.check(home)
    assert ledger.check(home, expect_head=head) == head
    with pytest.raises(ledger.HeadMismatch, match=head):
        ledger.check(home, expect_head="0" * 64)


def test_known_bad_command_on_a_tampered_ledger_stops(sample_setup, capsys):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    assert main(["ledger", "sync", "export_1.json", "--config", cfg]) == 0
    records = sample_setup["records_root"] / "ledger" / "000001" / "records.jsonl"
    _rewrite(records, lambda lines: [lines[0].replace("გამარჯობა", "გამარჯობათ")] + lines[1:])
    capsys.readouterr()
    assert main(["ledger", "sync", "export_2.json", "--config", cfg]) == 2
    assert "ledger chain broken at record 1" in capsys.readouterr().err
    assert not (sample_setup["records_root"] / "ledger" / "000002").exists()


def test_cli_sync_and_check(sample_setup, capsys):
    """ledger: Every owner save is kept once, in order"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    assert main(["ledger", "sync", "export_1.json", "--config", cfg]) == 0
    assert main(["ledger", "sync", "export_2.json", "--config", cfg]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out == ["ledger sync export_1.json: 9 added, 9 records", "ledger sync export_2.json: 4 added, 13 records"]
    assert main(["ledger", "check", "--config", cfg]) == 0
    line = capsys.readouterr().out.strip()
    assert line.startswith("ledger: 13 records, head ") and len(line.split()[-1]) == 64


def test_cli_sync_reads_through_the_registry(sample_setup, tmp_path, capsys):
    """config: Inputs are registered"""
    from conftest import write_config
    from ghtr.cli import main

    cfg = write_config(tmp_path / "list_only.toml", sample_setup["roots"], {"desk_export": ["list"]})
    assert main(["ledger", "sync", "export_1.json", "--config", str(cfg)]) == 2
    assert "desk_export: not listed for read" in capsys.readouterr().err


def test_offset_times_are_ordered_in_utc(tmp_path):
    """ledger: Save times are full moments, ordered in UTC
    Known-bad: a +03:00 time that sorts wrongly as text"""
    from ghtr import ledger

    # As text "11:30+03:00" sorts after "09:00Z"; in UTC it is 08:30, the earlier save.
    e = export_file(tmp_path, "e.json", {"answers": [save("k1", "2026-01-07T09:00:00Z", text="ა"),
                                                      save("k2", "2026-01-07T11:30:00+03:00", text="ბ")]})
    added = ledger.sync(tmp_path / "ledger", e)
    assert [(r["key"], r["at"], r["utc"]) for r in added] == [
        ("k2", "2026-01-07T11:30:00+03:00", "2026-01-07T08:30:00.000000Z"),
        ("k1", "2026-01-07T09:00:00Z", "2026-01-07T09:00:00.000000Z")]


def test_known_bad_incomplete_times_are_refused(tmp_path):
    """ledger: Save times are full moments, ordered in UTC"""
    from ghtr import ledger

    for at in ["2026-01-07T09:00Z", "2026-01-07", "2026-01-07T09:00:00", "07.01.2026 09:00:00"]:
        e = export_file(tmp_path, "e.json", {"answers": [save("k1", at, text="ა")]})
        with pytest.raises(ledger.ExportError, match=f"e\\.json: answers: k1: time {at!r} is not a full time with a zone"):
            ledger.sync(tmp_path / "ledger", e)
        assert not (tmp_path / "ledger").exists()


def test_known_bad_second_sync_finds_the_lock(exports, tmp_path):
    """ledger: Every owner save is kept once, in order
    ledger: One sync at a time
    Known-bad: a sync while another holds the lock"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")
    before = segment_files(home)
    with ledger.lock(home):
        with pytest.raises(ledger.LedgerLocked, match="ledger is locked"):
            ledger.sync(home, exports / "export_2.json")
    assert segment_files(home) == before
    assert len(ledger.sync(home, exports / "export_2.json")) == 4      # the lock is gone once its holder ends


def test_known_bad_empty_segment_folder(exports, tmp_path):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")
    (home / "000002").mkdir()
    with pytest.raises(ledger.ChainBroken, match="000002: no records file"):
        ledger.read(home)


def test_known_bad_records_file_cut_mid_line(exports, tmp_path):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")
    records = home / "000001" / "records.jsonl"
    records.write_bytes(records.read_bytes()[:-40])
    with pytest.raises(ledger.ChainBroken, match=r"000001: line 9 is not a whole record"):
        ledger.read(home)


def test_unfinished_segment_is_never_read(exports, tmp_path, monkeypatch):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    ledger.sync(home, exports / "export_1.json")

    def die(*args, **kwargs):
        raise OSError("planted: the sync dies before its segment is in place")

    monkeypatch.setattr(ledger, "put_in_place", die)
    with pytest.raises(OSError, match="planted"):
        ledger.sync(home, exports / "export_2.json")
    monkeypatch.undo()
    assert len(ledger.read(home)) == 9                      # the half-written segment is not a segment
    assert len(ledger.sync(home, exports / "export_2.json")) == 4


def test_known_bad_segment_meta_that_disagrees(exports, tmp_path):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    _synced_twice(exports, home)
    meta_path = home / "000002" / "segment.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["count"] = 3
    meta_path.write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(ledger.ChainBroken, match=r"000002/segment.json disagrees with its records: count 3, records 4"):
        ledger.check(home)


def test_lock_names_its_host(exports, tmp_path):
    """ledger: One sync at a time"""
    from ghtr import ledger

    home = tmp_path / "ledger"
    with ledger.lock(home):
        assert socket.gethostname() in (home / ".lock").read_text(encoding="utf-8")
        with pytest.raises(ledger.LedgerLocked, match=f"host {socket.gethostname()}"):
            ledger.sync(home, exports / "export_1.json")


def test_check_lists_unfinished_segment_folders(sample_setup, capsys):
    """ledger: The ledger is a hash chain, anchored in git"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    assert main(["ledger", "sync", "export_1.json", "--config", cfg]) == 0
    (sample_setup["records_root"] / "ledger" / ".segment-being-written-abc").mkdir()
    capsys.readouterr()
    assert main(["ledger", "check", "--config", cfg]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("ledger: 9 records, head ")
    assert out[1:] == ["1 unfinished segment folder from an interrupted sync: .segment-being-written-abc"]
