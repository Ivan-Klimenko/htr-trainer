"""test-sets: importing the old test (agreed with the research session, 2026-12-01; tests first, before the code).

`ghtr import old-test NAME --rows FILE --left FILE --crops-root DIR [--text-sources FILE]` reads the old test's rows
(line, set, text, cut, picture path) and its left-out lines (state and reason) once, maps each old stem to a line
through the registered line and page maps, copies every crop into the input's own folder content-addressed by sha256
(verified after the copy; the old path kept as provenance), applies a named text source to the stems it names, and
writes the old-test input once. From then on nothing is read from the source folder. All
names and texts here are made up.
"""
import hashlib
import io
import json

import pytest

imp = pytest.mark.xfail(strict=True, reason="tests-first: the old-test import (2026-12-01)")


def _png(w, h, value=255, fmt="PNG"):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), value).save(out, format=fmt)
    return out.getvalue()


def _files(sample_setup, tmp_path):
    old = tmp_path / "old_root"
    (old / "crops").mkdir(parents=True)
    (old / "crops" / "a.png").write_bytes(_png(300, 40))
    (old / "crops" / "b.jpg").write_bytes(_png(280, 44, 200, fmt="JPEG"))       # the real crops are JPEG
    rows = [{"stem": "nplg__docOA__docOA__p01__l01", "doc": "docOA", "set": "main", "text": "a b c",
             "image": "crops/a.png", "cut": "owner fix 2026-01-02"},
            {"stem": "nplg__docOB__docOB__p01__l01", "doc": "docOB", "set": "oldstyle", "text": "d e",
             "image": "crops/b.jpg", "cut": "as in test_v1"}]
    left = [{"stem": "nplg__docOC__docOC__p01__l01", "doc": "docOC", "state": "excluded", "reason": "made-up"}]
    (tmp_path / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (tmp_path / "left.jsonl").write_text("".join(json.dumps(r) + "\n" for r in left), encoding="utf-8")
    data = sample_setup["data_root"]
    (data / "import").mkdir(exist_ok=True)
    (data / "import" / "line_map.json").write_text(json.dumps({
        "nplg__docOA__docOA__p01__l01": "pa|l1", "nplg__docOB__docOB__p01__l01": "pb|10,20,300,60",
        "nplg__docOC__docOC__p01__l01": "pc|l1"}), encoding="utf-8")
    (data / "page_map").mkdir(exist_ok=True)
    (data / "page_map" / "page_map.json").write_text(json.dumps({"pa": "docOA/p01.jpg", "pb": "docOB/p01.jpg",
                                                                  "pc": "docOC/p01.jpg"}), encoding="utf-8")
    text = sample_setup["config"].read_text(encoding="utf-8")
    for name in ("old_test", "import", "page_map"):
        if f'"{name}"' not in text:
            text = text.replace("[inputs]\n", f'[inputs]\n"{name}" = ["read", "list"]\n')
    sample_setup["config"].write_text(text, encoding="utf-8")
    return old


def _run(sample_setup, tmp_path, *extra):
    from ghtr.cli import main

    return main(["import", "old-test", "v1", "--rows", str(tmp_path / "rows.jsonl"), "--left",
                 str(tmp_path / "left.jsonl"), "--crops-root", str(tmp_path / "old_root"), *extra,
                 "--config", str(sample_setup["config"])])


@imp
def test_the_import_writes_every_line_with_its_crop_by_hash_once(sample_setup, tmp_path):
    """test-sets: Built from the catalogue, never from the desk"""
    old = _files(sample_setup, tmp_path)
    assert _run(sample_setup, tmp_path) == 0
    record = json.loads((sample_setup["data_root"] / "old_test" / "entries.json").read_text(encoding="utf-8"))
    entries = {e["stem"]: e for e in record["entries"]}
    assert set(entries) == {"nplg__docOA__docOA__p01__l01", "nplg__docOB__docOB__p01__l01",
                            "nplg__docOC__docOC__p01__l01"}
    a = entries["nplg__docOA__docOA__p01__l01"]
    assert a["label"] == "docOA/p01/l1" and a["cut_source"] == "owner fix" and a["set"] == "headline"
    sha = hashlib.sha256((old / "crops" / "a.png").read_bytes()).hexdigest()
    assert a["crop"]["sha256"] == sha and a["crop"]["from"] == "crops/a.png"          # provenance: the old path
    stored = sample_setup["data_root"] / "old_test" / a["crop"]["path"]
    assert a["crop"]["path"] == f"crops/{sha}.png" and hashlib.sha256(stored.read_bytes()).hexdigest() == sha
    b = entries["nplg__docOB__docOB__p01__l01"]                                 # bytes copied unchanged, own extension
    assert b["crop"]["path"].endswith(".jpg")
    assert (sample_setup["data_root"] / "old_test" / b["crop"]["path"]).read_bytes() == (old / "crops" / "b.jpg").read_bytes()
    assert stored.read_bytes() == (old / "crops" / "a.png").read_bytes()
    assert entries["nplg__docOB__docOB__p01__l01"]["cut_source"] == "frozen"
    c = entries["nplg__docOC__docOC__p01__l01"]
    assert (c["set"], c["state"], c["reason"]) == (None, "excluded", "made-up")
    assert record["source"]["rows_sha256"] == hashlib.sha256((tmp_path / "rows.jsonl").read_bytes()).hexdigest()
    assert record["source"]["crops_root"] == str(old)
    import shutil

    from ghtr import oldtest
    from ghtr.config import load
    shutil.rmtree(old)                                                           # the source folder gone
    entries, crops = oldtest.read_input(load(sample_setup["config"]))
    assert oldtest.read_crop(next(e for e in entries if e["stem"] == a["stem"]), crops) == stored.read_bytes()
    _files(sample_setup, tmp_path)
    assert _run(sample_setup, tmp_path) == 1                                     # written once


@imp
def test_a_named_text_source_applies_to_its_stem_only_and_an_unknown_stem_is_refused(sample_setup, tmp_path, capsys):
    """test-sets: Owner changes enter only through the ledger"""
    _files(sample_setup, tmp_path)
    sources = {"nplg__docOA__docOA__p01__l01": "desk thread: made-up message 7"}
    (tmp_path / "sources.json").write_text(json.dumps(sources), encoding="utf-8")
    assert _run(sample_setup, tmp_path, "--text-sources", str(tmp_path / "sources.json")) == 0
    record = json.loads((sample_setup["data_root"] / "old_test" / "entries.json").read_text(encoding="utf-8"))
    by_stem = {e["stem"]: e for e in record["entries"]}
    assert by_stem["nplg__docOA__docOA__p01__l01"]["text_source"] == "desk thread: made-up message 7"
    assert "text_source" not in by_stem["nplg__docOB__docOB__p01__l01"]
    import shutil
    shutil.rmtree(sample_setup["data_root"] / "old_test")
    (tmp_path / "sources.json").write_text(json.dumps({"nplg__nobody__nobody__p01__l01": "made-up"}), encoding="utf-8")
    assert _run(sample_setup, tmp_path, "--text-sources", str(tmp_path / "sources.json")) == 1
    assert "names a line that is not in the old test: nplg__nobody__nobody__p01__l01" in capsys.readouterr().out


@imp
def test_a_stem_missing_from_the_line_map_is_refused_by_name(sample_setup, tmp_path, capsys):
    """test-sets: No line leaves a test silently"""
    _files(sample_setup, tmp_path)
    rows = (tmp_path / "rows.jsonl").read_text(encoding="utf-8")
    extra = {"stem": "nplg__docOX__docOX__p01__l01", "doc": "docOX", "set": "main", "text": "x", "image": "crops/a.png",
             "cut": "test crop (pinned)"}
    (tmp_path / "rows.jsonl").write_text(rows + json.dumps(extra) + "\n", encoding="utf-8")
    assert _run(sample_setup, tmp_path) == 1
    assert "nplg__docOX__docOX__p01__l01: not in the line map" in capsys.readouterr().out
    assert not (sample_setup["data_root"] / "old_test" / "entries.json").exists()
