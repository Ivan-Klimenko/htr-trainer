"""training-set: The plan is what the trainer reads (the first real set, 2026-12-01: the stops a dry run found).

- Lines with a person's text awaiting the owner's confirmation (the ledger import's confirm list, written into the
  awaiting_owner input by `ghtr import awaiting-lines RUN`) leave training when the ledger holds no text for them,
  counted; never trained on a machine label, never a stop for the whole set.
- The near-copy screen's pairs are held out by a list written by `ghtr trainset near-copies`: a training page the list
  pairs with a kept-out page leaves training, its lines counted under "looks like a kept-out page: for the owner's
  look"; a flagged pair not on the list still stops the set.
- The set's pictures are made page by page in worker processes, with the bytes of the serial path; `ghtr trainset
  build --workers N` passes N to the catalogue build and to the set.
- A card whose steps are "one pass" states the step count, and the receipt stops a run whose steps are not
  round(samples per pass / batch).
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

holdouts = pytest.mark.xfail(strict=True, reason="tests-first: the set's hold-outs, workers, one pass (0.2.15)")
NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _catalogue(sample_setup, tmp_path, extra_inputs=()):
    from ghtr import catalogue
    from ghtr.config import load

    text = sample_setup["config"].read_text(encoding="utf-8")
    for name in extra_inputs:
        text = text.replace("[inputs]\n", f'[inputs]\n"{name}" = ["read", "list"]\n')
    sample_setup["config"].write_text(text, encoding="utf-8")
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


def _set(cfg, cat, **extra):
    from ghtr import cards, trainset

    card = cards.load(cfg, "C0001")
    return trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW, **extra)


@holdouts
def test_awaiting_lines_command_and_the_lines_leave_training(sample_setup, tmp_path, capsys):
    """training-set: The plan is what the trainer reads"""
    from ghtr.cli import main

    run = sample_setup["output_root"] / "import" / "ledger1"
    run.mkdir(parents=True)
    rows = [{"seq": 1, "key": "nplg__docA__docA__p1__l01", "label": "made-up", "by": "human:note", "why": "made-up"},
            {"seq": 2, "key": "nplg__docA__docA__p1__l03", "label": "made-up", "by": "human:note", "why": "made-up"}]
    (run / "confirm.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    cfg, cat = _catalogue(sample_setup, tmp_path, ("awaiting_owner",))
    assert main(["import", "awaiting-lines", "ledger1", "--config", str(sample_setup["config"])]) == 0
    written = json.loads((sample_setup["data_root"] / "awaiting_owner" / "lines.json").read_text(encoding="utf-8"))
    assert written == {"docA/p1/l01": 1, "docA/p1/l03": 1}
    assert "awaiting lines: 2 lines from 2 confirm rows" in capsys.readouterr().out
    ts = _set(cfg, cat)
    # docA/p1/l01 has the owner's ledger text: it trains on it; docA/p1/l03 has none: it is out, counted
    assert any(r["label"] == "docA/p1/l01" for r in ts.rows)
    assert ts.plan["exclusions"]["a person's text for this line awaits the owner's confirmation"] == 1


@holdouts
def test_near_copy_pairs_are_held_out_by_a_list_or_stop(sample_setup, tmp_path, monkeypatch, capsys):
    """training-set: Split by document; test lines never train"""
    from ghtr import real_rows, trainset
    from ghtr.cli import main

    planted = {_docA(sample_setup), _docT(sample_setup)}        # the two pages planted as a near copy
    monkeypatch.setattr(real_rows, "dhash", lambda data: "same" if data in planted else data)
    monkeypatch.setattr(real_rows, "distance", lambda a, b: 0 if a == b == "same" else 64)
    cfg, cat = _catalogue(sample_setup, tmp_path, ("near_copy_holdout",))
    with pytest.raises(trainset.TrainSetError, match=r"docA/p1\.png looks like docT/p1\.png \(a test page\)"):
        _set(cfg, cat)
    assert main(["trainset", "near-copies", "--config", str(sample_setup["config"])]) == 0
    listed = json.loads((sample_setup["data_root"] / "near_copy_holdout" / "pairs.json").read_text(encoding="utf-8"))
    assert listed == [{"training": "docA/p1.png", "kept": "docT/p1.png", "role": "test", "distance": 0}]
    ts = _set(cfg, cat)
    held = [x for x in cat.lines.values() if x["page_names"][0] == "docA/p1.png" and x["role"] == "training"]
    assert ts.plan["exclusions"]["looks like a kept-out page: for the owner's look"] == len(held)


def _docA(sample_setup):
    return (sample_setup["data_root"] / "pages" / "docA" / "p1.png").read_bytes()


def _docT(sample_setup):
    return (sample_setup["data_root"] / "pages" / "docT" / "p1.png").read_bytes()


@holdouts
@pytest.mark.parametrize("straight", [False, True])
def test_the_sets_pictures_in_workers_equal_the_serial_set(sample_setup, tmp_path, straight):
    """training-set: The plan is what the trainer reads"""
    extra = ("line_geometry",) if straight else ()
    cfg, cat = _catalogue(sample_setup, tmp_path, extra)
    serial = _set(cfg, cat)
    parallel = _set(cfg, cat, workers=3)
    assert [r["picture_sha256"] for r in parallel.rows] == [r["picture_sha256"] for r in serial.rows]
    assert parallel.pictures == serial.pictures


@holdouts
def test_trainset_build_takes_workers(sample_setup, tmp_path, capsys):
    """training-set: The plan is what the trainer reads"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp = stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["trainset", "build", "--card", "C0001", "--stamp", stamp.name, "--workers", "2", "--config", cfg]) == 0
    assert "trainset C0001-train:" in capsys.readouterr().out


@holdouts
def test_one_pass_steps_are_checked_against_the_pool(tmp_path):
    """training: Start receipt"""
    from ghtr import train

    got = {"rows": {"samples": 88396}, "recipe": {"steps": 5525, "batch": 16, "steps_rule": "one pass"}}
    train.check_one_pass(got)
    got["recipe"]["steps"] = 5524
    with pytest.raises(train.TrainingStopped, match=r"^steps 5524 is not one pass of the pool: round\(88396 / 16\) = 5525"):
        train.check_one_pass(got)
    train.check_one_pass({"rows": {"samples": 10}, "recipe": {"steps": 3, "batch": 2}})   # no rule: not checked


@holdouts
def test_two_cards_sets_come_from_one_catalogue_build(sample_setup, tmp_path, capsys):
    """training-set: The plan is what the trainer reads

    Two seeds of one family rest on one catalogue: `ghtr trainset build` with --card twice builds one catalogue and
    each card's set from it; both plans name the same catalogue build."""
    from ghtr import trainset
    from ghtr.cli import main
    from ghtr.config import load

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp = stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    assert main(["trainset", "build", "--card", "C0001", "--card", "C0002", "--stamp", stamp.name, "--config", cfg]) == 0
    loaded = load(sample_setup["config"])
    plans = [json.loads((trainset.trainset_folder_of(loaded, name) / "plan.json").read_text(encoding="utf-8"))
             for name in ("C0001-train", "C0002-train")]
    assert plans[0]["catalogue"] == plans[1]["catalogue"] and plans[0]["catalogue"]["built_at"]
