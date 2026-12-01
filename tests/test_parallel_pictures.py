"""catalogue: One record per physical line (the build's speed, 2026-12-01).

A build makes every line's pictures. Pages are independent: with workers > 1 the pictures are made page by page in
worker processes (each page decoded once, all its lines from it). The result is the serial build's, record by record,
in the same order, for the straightened kinds and the box kinds alike; `ghtr catalogue build --workers N` passes it.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _build(sample_setup, tmp_path, workers, straight):
    from ghtr import catalogue
    from ghtr.config import load

    if straight and "line_geometry" not in sample_setup["config"].read_text(encoding="utf-8"):
        text = sample_setup["config"].read_text(encoding="utf-8")
        sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"line_geometry" = ["read", "list"]\n'),
                                          encoding="utf-8")
    cfg = load(sample_setup["config"])
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / f"ledger{workers}", EXPORTS)
    folder = tmp_path / f"stamp{workers}"
    folder.mkdir()
    built = catalogue.build(cfg, home, stamp_for(home, folder, now - timedelta(minutes=30)), now, workers=workers)
    lines = [json.dumps(built.lines[k], ensure_ascii=False, sort_keys=True) for k in built.lines]
    return lines, {k: v for k, v in built.record.items() if k != "built_at"}, built.conflicts


@pytest.mark.parametrize("straight", [False, True])
def test_pictures_in_workers_equal_the_serial_build(sample_setup, tmp_path, straight):
    """catalogue: One record per physical line"""
    serial = _build(sample_setup, tmp_path, 1, straight)
    assert _build(sample_setup, tmp_path, 3, straight) == serial


def test_catalogue_build_takes_workers(sample_setup, tmp_path, capsys):
    """catalogue: One record per physical line"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp = stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["catalogue", "build", "--stamp", stamp.name, "--workers", "2", "--config", cfg]) == 0
    assert capsys.readouterr().out.splitlines()[0].startswith("catalogue build ")


def test_a_failing_page_in_a_worker_stops_the_build_named(sample_setup, tmp_path):
    """catalogue: One record per physical line

    A picture that cannot be made in a worker stops the whole build with its line named; no partial catalogue."""
    from ghtr.stops import BuildStopped

    path = sample_setup["data_root"] / "layout" / "docB" / "p1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["lines"]["l09"] = [20, 5000, 620, 5050]                    # far below the page: no box picture
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(BuildStopped, match=r"^docB/p1/l09: the picture of its cut cannot be made"):
        _build(sample_setup, tmp_path, 3, False)


@pytest.mark.xfail(strict=True, reason="tests-first: the build's progress and slowest pages (0.2.14)")
@pytest.mark.parametrize("workers", [1, 2])
def test_the_build_says_its_progress_and_its_slowest_pages(sample_setup, tmp_path, capsys, monkeypatch, workers):
    """catalogue: One record per physical line

    While pictures are made the build writes to its log (stderr) the pages and lines done of their totals, at most
    once per PROGRESS_SECONDS (60), and at the end the ten slowest pages with their megapixels and seconds."""
    from ghtr import lines_registry

    monkeypatch.setattr(lines_registry, "PROGRESS_SECONDS", 0)
    _build(sample_setup, tmp_path, workers, False)
    err = capsys.readouterr().err
    assert "pictures: pages 4 / 4, lines" in err
    slow = err[err.index("slowest pages:"):].splitlines()
    assert len(slow) == 1 + 4 and all(" MP, " in x and x.endswith(" s") for x in slow[1:])
