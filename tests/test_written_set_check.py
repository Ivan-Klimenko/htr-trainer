"""The written-set check knows the page copies and the hold list (card A T2, 2026-12-02; tests first).

`ghtr trainset check` (trainset_folder.check_folder) reads the owner's page copies (records/page_copies.toml) and the
registered near-copy hold-out list as the build does: a set built with them passes, and the check states why the
copy pages' lines and the held pages' lines are absent, with the plan's reasons and counts. A set holding a line of a
recorded copy page, or of a held page, fails the check by the line's name (planted here as a fault in the build). A
count that differs from the plan's fails by its reason with both counts; a set written before a copy record was added
is stale against the records: the check names the page and never passes it.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
COPY_OF_A = "a copy of docA/p1.png"
NEAR_COPY_HELD = "looks like a kept-out page: for the owner's look"

CHECK = pytest.mark.xfail(strict=True, reason="tests-first: the written-set check knows the page copies and the hold "
                                              "list (card A T2, 2026-12-02)")


def _look_alikes(sample_setup, monkeypatch, pairs):
    """Plant each (training page, kept-out page) as a near copy and put the pairs on the registered hold-out list."""
    from ghtr import real_rows

    pages, planted = sample_setup["data_root"] / "pages", {}
    for i, (training, kept, _) in enumerate(pairs):
        for name in (training, kept):
            planted[(pages / name).read_bytes()] = f"same{i}"
    monkeypatch.setattr(real_rows, "dhash", lambda b: planted.get(b, b))
    monkeypatch.setattr(real_rows, "distance", lambda a, b: 0 if a == b and isinstance(a, str) else 64)
    folder = sample_setup["data_root"] / "near_copy_holdout"
    folder.mkdir()
    (folder / "pairs.json").write_text(json.dumps([{"training": t, "kept": k, "role": role, "distance": 0}
                                                   for t, k, role in pairs]), encoding="utf-8")
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"near_copy_holdout" = ["read", "list"]\n'),
                                      encoding="utf-8")


def _copy_of_a(sample_setup):
    """docV/p1 (validation) recorded as a copy of docA/p1 (training), on a made-up owner's decision."""
    records = sample_setup["records_root"]
    (records / "decisions" / "D0201.json").write_text(json.dumps(
        {"id": "D0201", "date": "2026-01-08", "decision": "docV/p1 is a copy of docA/p1",
         "words": "made-up words for the sample: the same picture"}), encoding="utf-8")
    (records / "page_copies.toml").write_text(
        '[[copies]]\npage = "docV/p1.png"\ncopy_of = "docA/p1.png"\nsource = "decision:D0201"\n', encoding="utf-8")


def _written(sample_setup, tmp_path):
    """-> (cfg, catalogue, the written set's folder), built and written at function level."""
    from ghtr import cards, catalogue, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    card = cards.load(cfg, "C0001")
    return cfg, cat, trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))


@CHECK
def test_a_set_with_page_copies_and_the_hold_list_passes_its_check_and_says_why_rows_are_absent(
        sample_setup, monkeypatch, capsys):
    """training-set: The plan is what the trainer reads

    docV/p1 is a copy of docA/p1 (the pair released from the hold); docB/p1 stays held as looking like docT/p1. The
    set built and written by `ghtr trainset build` passes `ghtr trainset check`, which names the two reasons with the
    plan's counts."""
    from ghtr import trainset
    from ghtr.cli import main
    from ghtr.config import load

    _look_alikes(sample_setup, monkeypatch, [("docA/p1.png", "docV/p1.png", "validation"),
                                             ("docB/p1.png", "docT/p1.png", "test")])
    _copy_of_a(sample_setup)
    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp = stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    assert main(["trainset", "build", "--card", "C0001", "--stamp", stamp.name, "--config", cfg]) == 0
    plan = json.loads((trainset.trainset_folder_of(load(sample_setup["config"]), "C0001-train") / "plan.json")
                      .read_text(encoding="utf-8"))
    assert plan["exclusions"][COPY_OF_A] == 2 and plan["exclusions"][NEAR_COPY_HELD] == 1      # the plant holds
    capsys.readouterr()
    code = main(["trainset", "check", "C0001-train", "--config", cfg])
    out = capsys.readouterr()
    assert code == 0, out.err
    assert f"absent: {COPY_OF_A}: 2 lines (as the plan)" in out.out
    assert f"absent: {NEAR_COPY_HELD}: 1 line (as the plan)" in out.out


@CHECK
def test_known_bad_a_copy_pages_line_in_the_written_set_fails_the_check_by_name(sample_setup, tmp_path, monkeypatch):
    """training-set: Split by document; test lines never train

    Known-bad: the build planted to ignore the copy record writes docV/p1's lines into validation while its plan
    states the copy; the check finds them, by name."""
    from ghtr import owner_records, trainset

    _copy_of_a(sample_setup)
    with monkeypatch.context() as fault:
        fault.setattr(owner_records.LineRecords, "copy_reason", lambda self, line: None)
        cfg, cat, folder = _written(sample_setup, tmp_path)
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    assert plan["page_copies"]["pages"] == 1                                    # the plan states the copy
    assert any(r["page"] == "docV/p1.png" for r in trainset.read_manifest(folder, "validation"))   # the plant holds
    with pytest.raises(trainset.TrainSetError, match=r"docV/p1/l01: .*a copy of docA/p1\.png.*validation"):
        trainset.check_folder(cfg, folder, cat)


@CHECK
def test_known_bad_a_held_pages_line_in_the_written_set_fails_the_check_by_name(sample_setup, tmp_path, monkeypatch):
    """training-set: Split by document; test lines never train

    Known-bad: with docB/p1 held as looking like docT/p1, a build planted to hold nothing writes docB/p1/l01 into the
    rows; the check knows the hold list and names the line (today it stops on the pair itself, not knowing the
    list)."""
    from ghtr import trainset

    _look_alikes(sample_setup, monkeypatch, [("docB/p1.png", "docT/p1.png", "test")])
    with monkeypatch.context() as fault:
        fault.setattr(trainset, "near_copy_screen", lambda *args, **kw: (set(), []))
        cfg, cat, folder = _written(sample_setup, tmp_path)
    assert any(r["label"] == "docB/p1/l01" for r in trainset.read_manifest(folder, "train"))   # the plant holds
    with pytest.raises(trainset.TrainSetError, match=r"docB/p1/l01: .*held.*docT/p1\.png.*training"):
        trainset.check_folder(cfg, folder, cat)


@CHECK
def test_known_bad_a_count_that_differs_from_the_plan_fails_the_check_by_reason(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    Known-bad: nothing misplaced, but the plan says 3 lines out as "a copy of docA/p1.png" where the records give 2
    (the plan edited after the set was written): the check names the reason and both counts."""
    from ghtr import trainset

    _copy_of_a(sample_setup)
    cfg, cat, folder = _written(sample_setup, tmp_path)
    path = folder / "plan.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    assert plan["exclusions"][COPY_OF_A] == 2                                   # the plant holds
    plan["exclusions"][COPY_OF_A] = 3
    path.chmod(0o644)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    path.chmod(0o444)
    with pytest.raises(trainset.TrainSetError, match=r"a copy of docA/p1\.png: 2 lines, the plan says 3"):
        trainset.check_folder(cfg, folder, cat)


@CHECK
def test_a_set_built_before_a_copy_record_is_reported_stale_never_passed(sample_setup, tmp_path):
    """training-set: Split by document; test lines never train

    The set is written with docV/p1 in validation; afterwards docV/p1 is recorded as a copy of docA/p1. The check
    does not pass the set: it names the page and says the set predates the record."""
    from ghtr import trainset

    cfg, cat, folder = _written(sample_setup, tmp_path)
    assert any(r["page"] == "docV/p1.png" for r in trainset.read_manifest(folder, "validation"))   # the plant holds
    trainset.check_folder(cfg, folder, cat)                                     # passes before the record
    _copy_of_a(sample_setup)
    with pytest.raises(trainset.TrainSetError, match=r"docV/p1\.png: .*the set predates the record"):
        trainset.check_folder(cfg, folder, cat)
