"""The old test's acceptance: three findings from the first real acceptance (2026-12-02).

(1) A carried old-style set stands: an old-test line the old test held in its old-style set goes to the version's
kept old-style set, never the headline, and the acceptance finds it where the old test had it.
(2) The test picture kind: `testset build` makes the straightened plain picture ("T/2"; an owner's fix without end
padding, as the old test's pictures were made) by default, and the version names it; another kind is taken only with
a stated reason, kept in the record. A version made with a bounding-box kind ("T/1") is refused by the old-test
acceptance with one named cause, never as one difference per line. With "T/2" a slanted owner fix compares within
the tolerance.
(3) The owner's later words as a line's text: an old-test entry's named text source dated later than the line's last
ledger text save is the owner's latest word: it is the line's text, and the catalogue line, the version's row and the
acceptance name the source. A dated source earlier than the last ledger text save is overtaken by the owner's later
save: not applied, listed in the build record with both moments, no stop (corrected 2026-12-02, research: the owner's
latest word is the line's text, both ways). (A text source is {"source": <name>, "at": <UTC moment>}.)
"""
import json
import shutil
from datetime import datetime, timezone

import pytest

from conftest import add_saves, stamp_for
from test_old_test_build import NOW, _catalogue, _png, _setup

SLANTED = [[12, 20], [612, 32], [612, 72], [12, 60]]       # o1's later owner fix: a slanted outline


def _entries(sample_setup):
    return json.loads((sample_setup["data_root"] / "old_test" / "entries.json").read_text(encoding="utf-8"))["entries"]


def _rewrite_entries(sample_setup, entries):
    from ghtr import oldtest

    oldtest.write_input(sample_setup["data_root"] / "old_test", entries, source="made-up old test")


def _accept(cfg, version):
    """The acceptance of a version, built and registered."""
    from ghtr import testset

    tests_home = cfg.records_root / "tests"
    testset.register(tests_home, version)
    return testset.accept_old_test(cfg)


# --- (1) a carried old-style set stands -------------------------------------------------------------------------------

def test_a_carried_old_style_line_goes_to_the_old_style_set_not_the_headline(sample_setup, tmp_path):
    """test-sets: Sets inside a version

    o3, frozen, in the old test's old-style set, with the owner's text in the ledger and no flag: its catalogue state
    is "in test"; the version keeps it in the old-style set, the acceptance finds it matching, and the version's whole
    headline is the old test's headline plus docT/p1/l01 (a sample test line the old test does not hold)."""
    from ghtr import oldtest, testset

    cfg, home = _setup(sample_setup, tmp_path)
    folder = sample_setup["data_root"] / "old_test"
    (folder / "crops" / "o3.png").write_bytes(_png(500, 40, 230))
    entries = _entries(sample_setup) + oldtest.build_input(
        [{"stem": "nplg__docU__docU__p01__l03", "doc": "docU", "set": "oldstyle", "text": "made-up old-style line",
          "image": "o3.png", "cut": "test crop (pinned)"}], folder / "crops",
        {"nplg__docU__docU__p01__l03": "docU-page|10,140,510,180"}, {"docU-page": "docU/p1.png"})
    _rewrite_entries(sample_setup, entries)
    add_saves(sample_setup["data_root"], home, "answers",
              [("testread/docU/p1/o3", "2026-01-08T10:03:00Z", {"text": "made-up old-style line"})], "u_text3")
    cat = _catalogue(cfg, home, tmp_path)
    o3 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o3")
    assert o3["state"] == "in test" and o3["old_test"]["set"] == "old-style"            # the plant holds
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    assert {r["label"]: r["set"] for r in version.rows}["docU/p1/o3"] == "old-style"
    report = _accept(cfg, version)
    assert {x["label"]: x["state"] for x in report["lines"]}["docU/p1/o3"] == "matches"
    assert version.record["sets"]["headline"] == report["headline"]["lines"] + 1


# --- (2) the test picture kind --------------------------------------------------------------------------------------

def _slanted_o1(sample_setup, tmp_path):
    """The docU setup, o1's old crop made from the page by the owner-fix rule on a slanted outline the owner saved
    later (the text stays current on it: decision 5)."""
    from ghtr import pictures

    def crop(data):
        page = (data / "pages" / "docU" / "p1.png").read_bytes()
        return pictures.line_picture(page, SLANTED, "T/2", owner_fix=True)

    cfg, home = _setup(sample_setup, tmp_path, o1_crop=crop)
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docU/p1/o1", "2026-01-08T10:05:00Z",
                                                         {"corners": SLANTED})], "u_slant")
    return cfg, home


def test_the_test_picture_kind_is_straightened_by_default_and_a_slanted_owner_fix_matches(sample_setup, tmp_path):
    """cuts-and-views: One outline per line, two pictures

    The version's default picture kind is "T/2", named in its record; o1's slanted owner fix compares within the
    tolerance against the old test's picture."""
    from ghtr import testset

    cfg, home = _slanted_o1(sample_setup, tmp_path)
    version = testset.build(cfg, _catalogue(cfg, home, tmp_path), NOW, sample_setup["records_root"] / "tests")
    assert version.record["picture_kind"] == "T/2"
    assert version.record["old_test_comparison"]["docU/p1/o1"]["within"] is True
    report = _accept(cfg, version)
    line = {x["label"]: x for x in report["lines"]}["docU/p1/o1"]
    assert line["picture"] == "within tolerance"


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


def _cli_ledger(sample_setup, home):
    """The setup's ledger as the records root's own, and a fresh desk stamp for the commands."""
    records = sample_setup["records_root"]
    shutil.copytree(home, records / "ledger")
    return stamp_for(records / "ledger", sample_setup["data_root"] / "desk_stamp", datetime.now(timezone.utc))


def test_another_picture_kind_needs_a_reason_and_a_box_kind_fails_the_acceptance_once(sample_setup, tmp_path,
                                                                                       capsys):
    """test-sets: Frozen versions; the newest is current

    `--picture-kind T/1` without `--picture-kind-reason` is refused by name, nothing built; with a reason the version
    records both; its acceptance is refused with one named cause (the kind), no per-line lines."""
    cfg, home = _slanted_o1(sample_setup, tmp_path)
    stamp = _cli_ledger(sample_setup, home)
    config = str(sample_setup["config"])
    code, out = _run(capsys, "testset", "build", "--stamp", stamp.name, "--picture-kind", "T/1", "--config", config)
    assert code == 2 and "--picture-kind T/1 needs --picture-kind-reason" in out, out
    assert not (sample_setup["records_root"] / "tests").exists() or not any(
        (sample_setup["records_root"] / "tests").glob("test_v*"))
    reason = "made-up: a box crop on purpose, to compare"
    code, out = _run(capsys, "testset", "build", "--stamp", stamp.name, "--picture-kind", "T/1",
                     "--picture-kind-reason", reason, "--config", config)
    assert code == 0, out
    record = json.loads(next((sample_setup["records_root"] / "tests").glob("test_v1/version.json"))
                        .read_text(encoding="utf-8"))
    assert (record["picture_kind"], record["picture_kind_reason"]) == ("T/1", reason)
    assert _run(capsys, "test", "accept", "--config", config)[0] == 1
    report = json.loads((sample_setup["output_root"] / "test-accept" / "latest.json").read_text(encoding="utf-8"))
    assert report["passed"] is False and report["lines"] == []
    assert "T/1" in report["refused"] and "not the old test's picture" in report["refused"]


def _t2_version_with_a_foreign_cutter_row(sample_setup, tmp_path):
    """The docU setup (o1 an owner fix, o2 frozen) with docT tagged Latin, so docT/p1/l01 (on the layout's cut, a
    cutter's cut) is a foreign row; a "T/2" version built from it. -> (cfg, the version)."""
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    (sample_setup["records_root"] / "document_tags.toml").write_text(
        '[documents.docT]\nscript = "Latin"\nsource = "decision:D0001"\n', encoding="utf-8")
    version = testset.build(cfg, _catalogue(cfg, home, tmp_path), NOW, sample_setup["records_root"] / "tests",
                            picture_kind="T/2")
    return cfg, version


def test_every_non_frozen_row_of_a_t2_version_is_the_official_reads_picture(sample_setup, tmp_path):
    """reading: Read the way the model trained

    In a "T/2" version every registered picture of a non-frozen row is the picture the official read makes (the plain
    kind, the cut as saved, no end padding), whatever made the cut: the owner's fix o1 and the cutter-cut foreign row
    docT/p1/l01 alike."""
    import hashlib

    from ghtr import reading

    cfg, version = _t2_version_with_a_foreign_cutter_row(sample_setup, tmp_path)
    rows = [r for r in version.rows if r["cut"] != "frozen"]
    by_label = {r["label"]: r for r in rows}
    assert by_label["docT/p1/l01"]["set"] == "foreign" and "picture_rule" not in by_label["docT/p1/l01"]   # the plant
    assert "docU/p1/o1" in by_label
    for row in rows:
        official, _ = reading.official_picture(cfg, version.record, row)
        assert hashlib.sha256(version.pictures[row["picture"]]).hexdigest() == hashlib.sha256(official).hexdigest(), \
            row["label"]


def test_the_picture_check_remakes_pictures_without_ends_and_refuses_a_padded_one_by_name(sample_setup, tmp_path):
    """test-sets: Built from the catalogue, never from the desk

    Known-bad (planted): the registered picture of the cutter-cut row replaced by the same cut with end padding; the
    version's picture check, remaking every picture as the official read does, refuses it by the line's name."""
    from ghtr import pictures, testset

    cfg, version = _t2_version_with_a_foreign_cutter_row(sample_setup, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, version)
    row = {r["label"]: r for r in version.rows}["docT/p1/l01"]
    page = (sample_setup["data_root"] / "pages" / row["page"]).read_bytes()
    padded = pictures.line_picture(page, row["outline"], "T/2", row.get("baseline"))      # the default end padding
    stored = tests_home / version.name / row["picture"]
    stored.chmod(0o644)
    stored.write_bytes(padded)
    with pytest.raises(testset.TestSetError, match=r"^docT/p1/l01: "):
        testset.check_pictures(cfg, tests_home, version.name)


# --- (3) the owner's later words as a line's text -------------------------------------------------------------------

LATER_TEXT = "made-up line one, its first word now known"


def _sourced_o1(sample_setup, tmp_path, at):
    """o1's old-test entry carries another text with a dated named source (the owner's words); its last ledger text
    save is 2026-01-08T10:01:00Z."""
    from ghtr import pictures

    def crop(data):
        page = (data / "pages" / "docU" / "p1.png").read_bytes()
        return pictures.line_picture(page, [[12, 20], [612, 20], [612, 60], [12, 60]], "T/2", owner_fix=True)

    cfg, home = _setup(sample_setup, tmp_path, o1_crop=crop)
    entries = _entries(sample_setup)
    source = {"source": "owner_words:w-later", "at": at}
    for e in entries:
        if e["label"] == "docU/p1/o1":
            e["text"], e["text_source"] = LATER_TEXT, source
    _rewrite_entries(sample_setup, entries)
    return cfg, home, source


def test_the_owners_later_words_are_the_lines_text_and_name_their_source(sample_setup, tmp_path):
    """test-sets: Owner changes enter only through the ledger"""
    from ghtr import testset

    cfg, home, source = _sourced_o1(sample_setup, tmp_path, "2026-01-08T12:00:00Z")
    cat = _catalogue(cfg, home, tmp_path)
    o1 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o1")
    assert (o1["text"], o1["text_source"]) == (LATER_TEXT, source)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    row = {r["label"]: r for r in version.rows}["docU/p1/o1"]
    assert (row["text"], row["text_source"]) == (LATER_TEXT, source)
    line = {x["label"]: x for x in _accept(cfg, version)["lines"]}["docU/p1/o1"]
    assert (line["text"], line["text_source"]) == ("same", source)


def test_owner_words_dated_before_the_last_ledger_text_are_listed_as_overtaken(sample_setup, tmp_path):
    """test-sets: Owner changes enter only through the ledger"""
    cfg, home, source = _sourced_o1(sample_setup, tmp_path, "2026-01-08T09:00:00Z")
    cat = _catalogue(cfg, home, tmp_path)
    o1 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o1")
    assert o1["text"] == "made-up line one" and not isinstance(o1.get("text_source"), dict)   # the ledger's text
    [entry] = [x for x in cat.record["text_sources_overtaken"] if x["line"] == "docU/p1/o1"]
    assert entry["source"] == source and entry["why"] == "overtaken by the owner's later save"
    assert entry["ledger_at"].startswith("2026-01-08T10:01")
