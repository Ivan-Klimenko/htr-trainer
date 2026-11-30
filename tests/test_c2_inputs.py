"""catalogue: Every piece of owner work is accounted for.

Three inputs of the first real build, each made by a command, never by a script:
- `ghtr pages map` writes page_map/page_map.json, old page id (md5[:16] of the page's bytes, read once and checked
  against the manifest's sha256) -> page name; an exact copy maps to its original's name; two different pictures with
  one old id stop it, both named, nothing written. It prints how many old ids in a ledger's keys the map resolves.
- `ghtr import waiting-pages RUN` writes waiting_owner_pages/pages.json {page name: owner texts} from the import run's
  waiting rows with the owner's text, on training and validation documents; test-side pages are listed, not written.
  A stem's page is found exactly (the stem's document and page token against the manifest's names) or the command
  stops naming the stem; with --whole-document-when-unfound every page of that document is held instead, listed.
- `ghtr desk stamp LIVE` writes desk_stamp/<name>.json from a read of the live desk made by a named reader: taken_at is
  the read's time; a read older than the build's stamp limit, or a collection the ledger does not know, is refused.
"""
import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from conftest import sync_exports

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _registered(sample_setup, tmp_path, extra_inputs=()):
    """The sample's pages registered where they lie (p1_copy as the exact copy of p1), extra inputs listed."""
    from ghtr import pages_layout
    from ghtr.config import load

    text = sample_setup["config"].read_text(encoding="utf-8")
    for name in extra_inputs:
        text = text.replace("[inputs]\n", f'[inputs]\n"{name}" = ["read", "list"]\n')
    sample_setup["config"].write_text(text, encoding="utf-8")
    cfg = load(sample_setup["config"])
    pages = sample_setup["data_root"] / "pages"
    lying = tmp_path / "lying"
    shutil.copytree(pages, lying)
    for p in pages.rglob("*.png"):
        p.unlink()
    entries = []
    for p in sorted(lying.rglob("*.png")):
        entry = {"doc": p.parent.name, "name": p.relative_to(lying).as_posix(), "path": str(p)}
        if p.name == "p1_copy.png":
            entry["copy_of"] = "docA/p1.png"
        entries.append(entry)
    pages_layout.register_pages(cfg, entries)
    return cfg, lying


def _old(path):
    return hashlib.md5(path.read_bytes()).hexdigest()[:16]


def test_pages_map_command(sample_setup, tmp_path, capsys):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr.cli import main

    cfg, lying = _registered(sample_setup, tmp_path, ("page_map",))
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    assert main(["pages", "map", "--ledger", str(home), "--config", str(sample_setup["config"])]) == 0
    written = json.loads((sample_setup["data_root"] / "page_map" / "page_map.json").read_text(encoding="utf-8"))
    assert written == {_old(lying / "docA" / "p1.png"): "docA/p1.png", _old(lying / "docB" / "p1.png"): "docB/p1.png",
                       _old(lying / "docT" / "p1.png"): "docT/p1.png", _old(lying / "docV" / "p1.png"): "docV/p1.png"}
    out = capsys.readouterr().out
    assert "pages map: 5 pages, 4 old ids, 1 copy folded, 0 collisions" in out
    assert "ledger keys with an old page id: 0 resolved, 0 not resolved" in out   # the sample keys by page name


def test_pages_map_stops_on_two_pictures_with_one_old_id(sample_setup, tmp_path, monkeypatch):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr import pages_layout
    from ghtr.stops import BuildStopped

    cfg, _ = _registered(sample_setup, tmp_path, ("page_map",))
    monkeypatch.setattr(pages_layout, "old_page_id", lambda data: "0123456789abcdef")
    with pytest.raises(BuildStopped, match=r"^two pictures share the old page id 0123456789abcdef: docA/p1.png, docB/p1.png"):
        pages_layout.write_page_map(cfg)
    assert not (sample_setup["data_root"] / "page_map" / "page_map.json").exists()


def test_pages_map_checks_the_bytes_against_the_manifest(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    from PIL import Image

    from ghtr import pages_layout
    from ghtr.stops import BuildStopped

    cfg, lying = _registered(sample_setup, tmp_path, ("page_map",))
    Image.new("RGB", (30, 20), (1, 2, 3)).save(lying / "docB" / "p1.png")
    with pytest.raises(BuildStopped, match=r"docB/p1.png"):
        pages_layout.write_page_map(cfg)


def _waiting_run(tmp_path, rows):
    run = tmp_path / "import-run"
    run.mkdir()
    (run / "waiting.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return run


def _w(seq, key, owner_text=True):
    return {"seq": seq, "kind": "answer", "key": key, "reason": "made-up: waits", "owner_text": owner_text,
            "test_line": False}


def test_waiting_pages_command(sample_setup, tmp_path, capsys):
    """labels: Order of truth for a training label"""
    from ghtr.cli import main

    _registered(sample_setup, tmp_path, ("waiting_owner_pages",))
    run = _waiting_run(tmp_path, [_w(1, "nplg__docA__docA__p1__l03"), _w(2, "ar1__nplg__docA__docA__p1__l04"),
                                  _w(3, "kw1__docV__p1__l01"), _w(4, "nplg__docT__docT__p1__l01"),
                                  _w(5, "nplg__docB__docB__p1__l02", owner_text=False)])
    assert main(["import", "waiting-pages", str(run), "--config", str(sample_setup["config"])]) == 0
    written = json.loads((sample_setup["data_root"] / "waiting_owner_pages" / "pages.json").read_text(encoding="utf-8"))
    assert written == {"docA/p1.png": 2, "docV/p1.png": 1}
    out = capsys.readouterr().out
    assert "waiting pages: training 1 page (2 owner texts), validation 1 page (1 owner text) written" in out
    assert "test 1 page (1 owner text) listed, not written" in out


@pytest.mark.parametrize("whole", [False, True])
def test_waiting_pages_find_the_page_exactly(sample_setup, tmp_path, capsys, whole):
    """labels: Order of truth for a training label"""
    from ghtr.cli import main

    _registered(sample_setup, tmp_path, ("waiting_owner_pages",))
    run = _waiting_run(tmp_path, [_w(1, "nplg__docA__docA__1449-853_p1__l03")])
    args = ["import", "waiting-pages", str(run), "--config", str(sample_setup["config"])]
    target = sample_setup["data_root"] / "waiting_owner_pages" / "pages.json"
    if not whole:
        assert main(args) == 1
        assert "nplg__docA__docA__1449-853_p1__l03: no page docA/1449-853_p1 in the pages manifest" in capsys.readouterr().out
        assert not target.exists()
        return
    assert main(args + ["--whole-document-when-unfound"]) == 0
    assert json.loads(target.read_text(encoding="utf-8")) == {"docA/p1.png": 1, "docA/p1_copy.png": 1}
    assert "1 stem without its exact page: its whole document held (docA)" in capsys.readouterr().out


def test_desk_stamp_command(sample_setup, tmp_path, capsys):
    """ledger: Builds start from a fresh desk"""
    from ghtr.cli import main

    read_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    live = tmp_path / "live.json"
    live.write_text(json.dumps({"read_at": read_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "read_by": "a made-up reader",
                                "desk": "a made-up desk", "newest": {"answers": "2026-01-07T09:10:00Z"}}),
                    encoding="utf-8")
    assert main(["desk", "stamp", str(live), "--name", "stamp_live", "--config", str(sample_setup["config"])]) == 0
    stamp = json.loads((sample_setup["data_root"] / "desk_stamp" / "stamp_live.json").read_text(encoding="utf-8"))
    assert stamp["taken_at"] == read_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    assert stamp["newest"] == {"answers": "2026-01-07T09:10:00Z"}
    assert stamp["read_by"] == "a made-up reader" and stamp["desk"] == "a made-up desk"
    assert main(["desk", "stamp", str(live), "--name", "stamp_live", "--config", str(sample_setup["config"])]) == 1
    assert "stamp_live.json exists; a stamp is written once" in capsys.readouterr().out


@pytest.mark.parametrize("case", ["old", "unknown collection", "no reader"])
def test_desk_stamp_refuses(sample_setup, tmp_path, capsys, case):
    """ledger: Builds start from a fresh desk"""
    from ghtr.cli import main

    minutes = 90 if case == "old" else 5
    read_at = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    live = {"read_at": read_at, "read_by": "a made-up reader", "desk": "a made-up desk",
            "newest": {"answers": "2026-01-07T09:10:00Z"}}
    if case == "unknown collection":
        live["newest"]["corrections"] = "2026-01-07T09:10:00Z"
    if case == "no reader":
        live.pop("read_by")
    path = tmp_path / "live.json"
    path.write_text(json.dumps(live), encoding="utf-8")
    assert main(["desk", "stamp", str(path), "--name", "s", "--config", str(sample_setup["config"])]) == 1
    want = {"old": "the read is 90 minutes old (at most 60)", "unknown collection": "corrections is not a ledger collection",
            "no reader": "the read names no reader"}[case]
    assert want in capsys.readouterr().out
    assert not (sample_setup["data_root"] / "desk_stamp" / "s.json").exists()


@pytest.mark.xfail(strict=True, reason="tests-first: the stamp folder made on first use (0.2.8)")
def test_desk_stamp_makes_its_folder_the_first_time(sample_setup, tmp_path):
    """ledger: Builds start from a fresh desk

    On a new machine the desk_stamp input folder does not exist yet: the first stamp makes it (seen on the server,
    2026-12-01, where the command stopped on a missing folder)."""
    from ghtr.cli import main

    shutil.rmtree(sample_setup["data_root"] / "desk_stamp")
    read_at = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    live = tmp_path / "live.json"
    live.write_text(json.dumps({"read_at": read_at, "read_by": "a made-up reader", "desk": "a made-up desk",
                                "newest": {"answers": "2026-01-07T09:10:00Z"}}), encoding="utf-8")
    assert main(["desk", "stamp", str(live), "--name", "first", "--config", str(sample_setup["config"])]) == 0
    assert (sample_setup["data_root"] / "desk_stamp" / "first.json").is_file()
