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


def _png(w, h, value=255):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), value).save(out, format="PNG")
    return out.getvalue()


def _setup(sample_setup, tmp_path, o2_text=True, o1_crop=None):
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
    (folder / "crops" / "o1.png").write_bytes(o1_crop(data) if o1_crop else _png(600, 40))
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
    if o2_text:                      # corrected 2026-12-01: a frozen line is scored only with the owner's text
        add_saves(data, home, "answers", [("testread/docU/p1/o2", "2026-01-08T10:01:30Z", {"text": "made-up line two"})],
                  "u_text2")
    add_saves(data, home, "answers", [("testread/docU/p1/o1", "2026-01-08T10:01:00Z", {"text": "made-up line one"})],
              "u_text")
    return load(sample_setup["config"]), home


def _catalogue(cfg, home, tmp_path):
    from ghtr import catalogue

    return catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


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
    assert "headline: old-test lines 2 (without the frozen lines: 1); the version's whole headline: " in out   # corrected 2026-12-01: both counts
    report = json.loads((sample_setup["output_root"] / "test-accept" / "latest.json").read_text(encoding="utf-8"))
    assert [x["label"] for x in report["lines"]][-2:] == ["docU/p1/o1", "docU/p1/o2"]
    assert code == (0 if report["passed"] else 1)


def _with_extra(sample_setup, tmp_path, extra_rows, extra_map, extra_pages, saves=()):
    """The setup above, plus more old-test rows and owner saves."""
    from ghtr import oldtest
    from ghtr.config import load

    cfg, home = _setup(sample_setup, tmp_path)
    folder = sample_setup["data_root"] / "old_test"
    entries = json.loads((folder / "entries.json").read_text(encoding="utf-8"))["entries"]
    for name in {r["image"] for r in extra_rows if r.get("image")}:
        (folder / "crops" / name).write_bytes(_png(400, 40, 230))
    entries += oldtest.build_input(extra_rows, folder / "crops", extra_map, extra_pages)
    oldtest.write_input(folder, entries, source="made-up old test")
    for k, (collection, key, at, fields) in enumerate(saves):
        add_saves(sample_setup["data_root"], home, collection, [(key, at, fields)], f"x{k}")
    return load(sample_setup["config"]), home


def test_an_old_test_line_on_a_page_with_a_layout_attaches_to_the_named_layout_line(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently

    "A page with a layout keeps its layout lines" never drops an old-test entry: it attaches to the layout line the line
    map names; every entry in is placed or refused by name."""
    rows = [{"stem": "nplg__docT__docT__p01__l01", "doc": "docT", "set": "main", "text": "made-up docT line",
             "image": "t1.png", "cut": "owner fix 2026-01-08"}]
    cfg, home = _with_extra(sample_setup, tmp_path, rows, {"nplg__docT__docT__p01__l01": "docT-page|l01"},
                            {"docT-page": "docT/p1.png"})
    cat = _catalogue(cfg, home, tmp_path)
    got = cat.record["old_test"]
    assert got["entries"] == got["placed"] == 3 and got["refused"] == []
    assert got["attached_to_layout_lines"] == ["docT/p1/l01"]


def test_an_old_test_line_matching_no_layout_line_stops_the_build_by_name(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import catalogue

    rows = [{"stem": "nplg__docT__docT__p01__l99", "doc": "docT", "set": "main", "text": "made-up docT line",
             "image": "t9.png", "cut": "owner fix 2026-01-08"}]
    cfg, home = _with_extra(sample_setup, tmp_path, rows, {"nplg__docT__docT__p01__l99": "docT-page|l99"},
                            {"docT-page": "docT/p1.png"})
    with pytest.raises(catalogue.CatalogueError,
                       match=r"old-test line on a page with a layout: no line matches docT/p1/l99"):
        _catalogue(cfg, home, tmp_path)


def test_an_owner_excluded_old_test_line_stays_excluded_after_a_later_cut_fix(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently

    A third line with an owner exclusion (the flag "exclude", same key convention), a text and a crop: in the catalogue
    as excluded with its reason, absent from the scored rows, counted in the acceptance summary, and still excluded
    after a later cut fix on it (decision 6: an exclusion belongs to the line)."""
    from ghtr import oldtest, testset

    rows = [{"stem": "nplg__docU__docU__p01__l03", "doc": "docU", "set": "main", "text": "made-up line three",
             "image": "o3.png", "cut": "owner fix 2026-01-08"}]
    saves = [("flags", "testread/docU/p1/o3", "2026-01-08T10:02:00Z", {"flag": "exclude"}),
             ("cuts", "cutfix/docU/p1/o3", "2026-01-08T11:00:00Z", {"box": [10, 140, 500, 178]})]
    cfg, home = _with_extra(sample_setup, tmp_path, rows, {"nplg__docU__docU__p01__l03": "docU-page|10,140,510,180"},
                            {"docU-page": "docU/p1.png"}, saves)
    cat = _catalogue(cfg, home, tmp_path)
    o3 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o3")
    assert o3["state"] == "excluded" and o3["reason"] == "The owner took this line out of the test."
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    assert "docU/p1/o3" not in {r["label"] for r in version.rows}
    entries = json.loads((sample_setup["data_root"] / "old_test" / "entries.json").read_text(encoding="utf-8"))["entries"]
    report = oldtest.acceptance(version.rows, entries, excluded={"docU/p1/o3": o3["reason"]})
    assert report["summary"].get("excluded by the owner") == 1



def test_a_frozen_line_without_an_owner_text_is_listed_and_not_scored(sample_setup, tmp_path):
    """test-sets: Owner changes enter only through the ledger

    A line's text is the owner's ledger text or a text with a named source; a frozen line with none is created, listed
    "no owner text in the ledger", reported in the acceptance and not scored."""
    from ghtr import oldtest, testset

    cfg, home = _setup(sample_setup, tmp_path, o2_text=False)
    cat = _catalogue(cfg, home, tmp_path)
    o2 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o2")
    assert o2["text"] is None and o2["state"] == "no owner text in the ledger"
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    assert "docU/p1/o2" not in {r["label"] for r in version.rows}
    entries = json.loads((sample_setup["data_root"] / "old_test" / "entries.json").read_text(encoding="utf-8"))["entries"]
    report = oldtest.acceptance(version.rows, entries, no_owner_text=["docU/p1/o2"])
    line = next(x for x in report["lines"] if x["label"] == "docU/p1/o2")
    assert line["state"] == "no owner text in the ledger" and not report["passed"]


@pytest.mark.xfail(strict=True, reason="tests-first: a re-cut frozen line is listed, not stopped (2026-12-01)")
def test_a_cut_fix_on_a_frozen_line_keeps_the_old_picture_and_is_listed_for_the_owner(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently

    Corrected 2026-12-01 (the research session, after two real old-style lines were found re-cut by the owner after
    the old test froze their pictures): the build does not stop; the line is carried as the old test read it (frozen),
    and the version names it for the owner: "the old test read a fixed picture; you later fixed this line's cut -
    which picture should the test read?"."""
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docU/p1/o2", "2026-01-08T12:00:00Z",
                                                          {"box": [10, 80, 510, 118]})], "u_frozen_fix")
    cat = _catalogue(cfg, home, tmp_path)
    o2 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o2")
    assert o2["current_cut"] == "frozen"
    assert cat.record["old_test"]["frozen_but_recut"] == ["docU/p1/o2"]
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    row = next(r for r in version.rows if r["label"] == "docU/p1/o2")
    assert row["cut"] == "frozen"
    assert version.record["for_the_owner"] == [{
        "label": "docU/p1/o2", "question": "the old test read a fixed picture; you later fixed this line's cut - "
                                           "which picture should the test read?"}]


def test_exclude_and_no_text_are_counted_apart_and_never_scored(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest, testset

    rows = [{"stem": "nplg__docU__docU__p01__l03", "doc": "docU", "set": "main", "text": "made-up line three",
             "image": "o3.png", "cut": "owner fix 2026-01-08"},
            {"stem": "nplg__docU__docU__p01__l04", "doc": "docU", "set": "main", "text": "made-up line four",
             "image": "o4.png", "cut": "owner fix 2026-01-08"}]
    saves = [("flags", "testread/docU/p1/o3", "2026-01-08T10:02:00Z", {"flag": "exclude"}),
             ("cuts", "cutfix/docU/p1/o3", "2026-01-08T09:00:00Z", {"box": [10, 140, 500, 178]}),
             ("flags", "testread/docU/p1/o4", "2026-01-08T10:03:00Z", {"flag": "no text"}),
             ("cuts", "cutfix/docU/p1/o4", "2026-01-08T09:00:00Z", {"box": [10, 200, 500, 238]})]
    cfg, home = _with_extra(sample_setup, tmp_path, rows,
                            {"nplg__docU__docU__p01__l03": "docU-page|10,140,510,180",
                             "nplg__docU__docU__p01__l04": "docU-page|10,200,510,240"}, {"docU-page": "docU/p1.png"}, saves)
    cat = _catalogue(cfg, home, tmp_path)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    scored = {r["label"] for r in version.rows}
    assert "docU/p1/o3" not in scored and "docU/p1/o4" not in scored
    entries = json.loads((sample_setup["data_root"] / "old_test" / "entries.json").read_text(encoding="utf-8"))["entries"]
    report = oldtest.acceptance(version.rows, entries, excluded={"docU/p1/o3": "exclude"}, no_text={"docU/p1/o4": "no text"})
    assert report["summary"]["excluded by the owner"] == 1 and report["summary"]["no text (owner)"] == 1


@pytest.mark.parametrize("crop_kind, want", [("made from the page by the owner-fix rule", 0), ("all white", 1)])
def test_the_acceptance_exits_0_only_when_every_line_matches(sample_setup, tmp_path, capsys, crop_kind, want):
    """test-sets: Frozen versions; the newest is current

    The planted old crop of o1 made from the real page by the owner-fix rule (so the comparison is within): the
    acceptance passes and the command exits 0; the all-white planted crop exits 1."""
    from ghtr import pictures, testset
    from ghtr.cli import main

    def real_crop(data):
        page = (data / "pages" / "docU" / "p1.png").read_bytes()
        return pictures.line_picture(page, [[12, 20], [612, 20], [612, 60], [12, 60]], "T/2", owner_fix=True)

    cfg, home = _setup(sample_setup, tmp_path, o1_crop=real_crop if want == 0 else None)
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    assert main(["test", "accept", "--config", str(sample_setup["config"])]) == want
    capsys.readouterr()


def test_pages_registered_under_two_names_are_noted_in_the_record(sample_setup, tmp_path):
    """test-sets: Built from the catalogue, never from the desk

    "A page without a layout" is decided by the page's name; where one page's bytes are registered under two names the
    build record says so, so a name-based decision is visible."""
    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    assert ["docT/p1.png", "docU/p1.png"] in cat.record["pages_same_bytes"]
