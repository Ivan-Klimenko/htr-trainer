"""test-sets: `ghtr testset build --workers N` (the build's speed, 2026-12-02; tests first).

`ghtr trainset build` and `ghtr catalogue build` already make the catalogue's pictures page by page in N worker
processes; `ghtr testset build` takes the same option. The version built with --workers 3 is the serial one: every
picture file and lines.jsonl byte for byte, and version.json apart from the build times. Two machines of their own (the
same data root; records and output roots apart) so the two builds do not share a run name.
"""
import json
import shutil
from datetime import datetime, timezone

from conftest import SAMPLE_INPUTS, SAMPLE_RECORDS, stamp_for, write_config

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
BUILD_TIMES = ("built_at",)                   # the version's own build time; the catalogue's is compared without it


def _roots(sample_setup, tmp_path, name):
    """A configuration of its own over the sample's data root: fresh records (the sample's) and output roots."""
    folder = tmp_path / name
    records, output = folder / "records", folder / "out"
    shutil.copytree(SAMPLE_RECORDS, records)
    output.mkdir()
    (folder / "models").mkdir()
    roots = {"data_root": sample_setup["data_root"], "output_root": output, "model_root": folder / "models",
             "records_root": records}
    for root in (records, output, folder / "models"):
        (root / ".ghtr-sandbox").write_text("a sandbox made by the tests\n", encoding="utf-8")
    return write_config(folder / "ghtr.toml", roots, SAMPLE_INPUTS), records


def _build(sample_setup, tmp_path, workers):
    from ghtr.cli import main

    config, records = _roots(sample_setup, tmp_path, f"w{workers}")
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", str(config)]) == 0
    stamp = stamp_for(records / "ledger", sample_setup["data_root"] / "desk_stamp", datetime.now(timezone.utc))
    assert main(["testset", "build", "--stamp", stamp.name, "--workers", str(workers), "--config", str(config)]) == 0
    return records / "tests" / "test_v1"


def _without_times(record):
    out = {k: v for k, v in record.items() if k not in BUILD_TIMES}
    out["catalogue"] = {k: v for k, v in record["catalogue"].items() if k != "built_at"}
    if "catalogue_build" in record:                 # corrected 2026-12-03 (release 18): the build's name is a time
        out["catalogue_build"] = {k: v for k, v in record["catalogue_build"].items() if k != "build"}
    return out


def test_a_version_built_with_workers_is_the_serial_one(sample_setup, tmp_path, capsys):
    """test-sets: Frozen versions; the newest is current"""
    serial = _build(sample_setup, tmp_path, 1)
    parallel = _build(sample_setup, tmp_path, 3)
    capsys.readouterr()
    pictures = sorted(p.relative_to(serial).as_posix() for p in (serial / "pictures").rglob("*") if p.is_file())
    assert pictures and pictures == sorted(p.relative_to(parallel).as_posix()
                                           for p in (parallel / "pictures").rglob("*") if p.is_file())
    for rel in pictures + ["lines.jsonl"]:
        assert (serial / rel).read_bytes() == (parallel / rel).read_bytes(), rel
    records = [json.loads((v / "version.json").read_text(encoding="utf-8")) for v in (serial, parallel)]
    assert _without_times(records[0]) == _without_times(records[1])
