"""test-sets: the old test carried, end to end on the sample (agreed with the research session, 2026-12-01).

A made-up test page without a layout (docU/p1) gets its test lines from the registered old-test input: one line the
owner fixed (o1: its cut and text come from the ledger, its picture by the owner-fix rule) and one frozen line (o2: the
picture frozen in the old test, read in the plain view). The catalogue places the owner's saves on them; the test
version carries both, marks the frozen one in every view, and the acceptance compares every line with the old test.
"""
import io
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json")
it = pytest.mark.xfail(strict=True, reason="tests-first: the old test carried, end to end (2026-12-01)")


def _png(w, h, value=255):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), value).save(out, format="PNG")
    return out.getvalue()


def _setup(sample_setup, tmp_path):
    """docU: a test document whose page has no layout; the old-test input with two lines; the owner's saves on o1."""
    from ghtr import oldtest
    from ghtr.config import load

    data, records = sample_setup["data_root"], sample_setup["records_root"]
    (data / "pages" / "docU").mkdir()
    shutil.copy(data / "pages" / "docT" / "p1.png", data / "pages" / "docU" / "p1.png")
    split = records / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + '\n[documents.docU]\nrole = "test"\nsource = "decision:D0001"\n',
                     encoding="utf-8")
    folder = data / "old_test"
    (folder / "crops").mkdir(parents=True)
    (folder / "crops" / "o1.png").write_bytes(_png(600, 40))
    (folder / "crops" / "o2.png").write_bytes(_png(500, 38, 240))
    rows = [{"stem": "nplg__docU__docU__p01__l01", "doc": "docU", "set": "main", "text": "made-up line one",
             "image": "o1.png", "cut": "owner fix 2026-01-08"},
            {"stem": "nplg__docU__docU__p01__l02", "doc": "docU", "set": "main", "text": "made-up line two",
             "image": "o2.png", "cut": "test crop (pinned)"}]
    line_map = {"nplg__docU__docU__p01__l01": "docU-page|10,20,610,60", "nplg__docU__docU__p01__l02": "docU-page|10,80,510,118"}
    page_map = {"docU-page": "docU/p1.png"}
    oldtest.write_input(folder, oldtest.build_input(rows, folder / "crops", line_map, page_map), source="made-up old test")
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"old_test" = ["read", "list"]\n'), encoding="utf-8")
    home = sync_exports(data, tmp_path / "ledger", EXPORTS)
    add_saves(data, home, "cuts", [("cutfix/docU/p1/o1", "2026-01-08T10:00:00Z", {"box": [12, 20, 612, 60]})], "u_cut")
    add_saves(data, home, "answers", [("testread/docU/p1/o1", "2026-01-08T10:01:00Z", {"text": "made-up line one"})],
              "u_text")
    return load(sample_setup["config"]), home


def _catalogue(cfg, home, tmp_path):
    from ghtr import catalogue

    return catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


@it
def test_a_test_page_without_a_layout_gets_its_lines_from_the_old_test(sample_setup, tmp_path):
    """test-sets: Built from the catalogue, never from the desk"""
    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    by_label = {x["label"]: x for x in cat.lines.values()}
    o1, o2 = by_label["docU/p1/o1"], by_label["docU/p1/o2"]
    assert o1["role"] == o2["role"] == "test"
    assert o1["text"] == "made-up line one"                          # the owner's save, placed through the input
    assert next(c for c in o1["cuts"] if c["cut"] == o1["current_cut"])["by"].startswith("ledger")
    assert o2["current_cut"] == "frozen" and o2["frozen_crop"]["sha256"]
    assert cat.record["accounting"]["answer"]["applied"] >= 1
    assert not any(x["line"].startswith("docU/") for x in cat.record["accounting"]["answer"]["not_applied"])


@it
def test_the_test_version_carries_both_lines_and_marks_the_frozen_one(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest, testset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    rows = {r["label"]: r for r in version.rows}
    assert rows["docU/p1/o2"]["cut"] == "frozen" and rows["docU/p1/o2"]["note"] == oldtest.FROZEN_NOTE
    assert rows["docU/p1/o2"]["view"] == "plain (frozen; no taller picture exists)"
    assert rows["docU/p1/o1"]["picture_rule"]["ends"] == 0.0         # an owner's fix: no end padding
    assert version.record["frozen_lines"] == {"headline": 1}
    assert set(version.record["old_test_comparison"]) == {"docU/p1/o1"}


@it
def test_the_acceptance_command_reports_every_line_and_the_headline_with_and_without_frozen(sample_setup, tmp_path,
                                                                                         capsys):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset
    from ghtr.cli import main

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    code = main(["test", "accept", "--config", str(sample_setup["config"])])
    out = capsys.readouterr().out
    assert "docU/p1/o1" in out and "docU/p1/o2" in out
    assert "headline: 2 lines; without the frozen lines: 1" in out
    report = json.loads((sample_setup["output_root"] / "test-accept" / "latest.json").read_text(encoding="utf-8"))
    assert [x["label"] for x in report["lines"]][-2:] == ["docU/p1/o1", "docU/p1/o2"]
    assert code == (0 if report["passed"] else 1)
