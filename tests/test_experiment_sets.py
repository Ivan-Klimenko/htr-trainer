"""training-set: one training set per experiment, shared by its seeds (card A T4; the owner's decision of 2026-12-01:
"Make this change now and start the train", on "What is the set for seed 2 if we have the same trains with different
seed?"). Tests first.

An experiment's seeds are cards that name the same experiment (`experiment` in [data], with its source) and the same
training set. The set is built once, for the experiment; each seed's start receipt names it and its plan's sha256, the
same for every seed. Two seeds of one experiment naming different sets are refused at preflight by name. All names here
are made up.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
ALL = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _seed_card(sample_setup, card_id, seed, trainset, experiment="X1"):
    """C0001's content as one seed of a made-up experiment, listed with the legacy cards so it loads without the
    picture rule (what is pinned here is the experiment, not the picture rule)."""
    folder = sample_setup["records_root"] / "cards"
    text = (folder / "C0001.toml").read_text(encoding="utf-8").replace('id = "C0001"', f'id = "{card_id}"')
    text = text.replace('trainset = "C0001-train"', f'trainset = "{trainset}"\nexperiment = "{experiment}"', 1)
    text = text.replace("seed = 1\n", f"seed = {seed}\n", 1)
    text = text.replace("[sources]\n", '[sources]\nexperiment = "made-up: the experiment its seeds share"\n', 1)
    path = folder / f"{card_id}.toml"
    path.write_text(text, encoding="utf-8")
    legacy = sample_setup["records_root"] / "legacy_picture_rule.toml"
    legacy.write_text(legacy.read_text(encoding="utf-8").rstrip("\n") +
                      f'\n{card_id} = "{hashlib.sha256(path.read_bytes()).hexdigest()}"\n', encoding="utf-8")
    return card_id


def _prepared(sample_setup, tmp_path):
    from ghtr import catalogue, testset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ALL)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    return cfg, cat, tests_home


def _sheet_and_approve(cfg, tests_home, card_id):
    from ghtr import cards

    cards.make_sheet(cfg, cards.load(cfg, card_id), tests_home)
    cards.approve(cfg, card_id, words="made-up words: run this seed", via="the test")


def test_the_seeds_of_one_experiment_train_on_one_set_named_in_both_receipts(sample_setup, tmp_path):
    """training: Start receipt"""
    from ghtr import cards, train, trainset

    _seed_card(sample_setup, "C0091", 1, "X1-train")
    _seed_card(sample_setup, "C0092", 2, "X1-train")
    cfg, cat, tests_home = _prepared(sample_setup, tmp_path)
    first = cards.load(cfg, "C0091")
    trainset.write(cfg, trainset.build(cfg, cat, first.trainset, first.trainset_params(), NOW))   # built once
    for card_id in ("C0091", "C0092"):
        _sheet_and_approve(cfg, tests_home, card_id)
        cards.preflight(cfg, card_id)                     # the second seed trains on the experiment's set
    receipts = []
    for card_id, run in (("C0091", "s1"), ("C0092", "s2")):
        folder = sample_setup["output_root"] / "train" / run
        train.run(cfg, card_id, folder)
        receipts.append(json.loads((folder / "receipt.json").read_text(encoding="utf-8")))
    assert [r["trainset"] for r in receipts] == ["X1-train", "X1-train"]
    assert receipts[0]["files"]["plan.json"] == receipts[1]["files"]["plan.json"]   # the same plan, by its sha256
    assert sorted(p.name for p in (sample_setup["output_root"] / "trainsets").iterdir()) == ["X1-train"]


def test_one_build_for_an_experiments_seeds_writes_one_set(sample_setup, tmp_path, capsys):
    """training-set: Never rebuilt in place

    `ghtr trainset build --card <seed 1> --card <seed 2>` builds the experiment's set once and names it for both
    seeds; it never tries a second set under the same name."""
    from ghtr.cli import main

    _seed_card(sample_setup, "C0091", 1, "X1-train")
    _seed_card(sample_setup, "C0092", 2, "X1-train")
    cfg = str(sample_setup["config"])
    for name in ALL:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["trainset", "build", "--card", "C0091", "--card", "C0092", "--stamp", "stamp.json",
                 "--config", cfg]) == 0
    assert sorted(p.name for p in (sample_setup["output_root"] / "trainsets").iterdir()) == ["X1-train"]
    plan = json.loads((sample_setup["output_root"] / "trainsets" / "X1-train" / "plan.json").read_text(encoding="utf-8"))
    assert plan["experiment"] == "X1"


def test_two_seeds_of_one_experiment_naming_different_sets_are_refused_at_preflight(sample_setup, tmp_path):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards, trainset

    _seed_card(sample_setup, "C0091", 1, "X1-train")
    _seed_card(sample_setup, "C0092", 2, "X1-other")
    cfg, cat, tests_home = _prepared(sample_setup, tmp_path)
    for card_id in ("C0091", "C0092"):
        card = cards.load(cfg, card_id)
        trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
        _sheet_and_approve(cfg, tests_home, card_id)
    with pytest.raises(cards.CardError, match=r"C0092: experiment X1 trains on one set; its seeds name X1-train "
                                              r"\(C0091\) and X1-other \(C0092\)"):
        cards.preflight(cfg, "C0092")


def test_the_seeds_of_one_experiment_may_differ_only_in_the_seed(sample_setup, tmp_path):
    """cards: A card before every run, approved by the owner

    The seed cards of one experiment differ only in their id and their seed (their training set is the shared one): a
    second seed whose recipe or data differs in any other value is refused at preflight, every differing name listed.
    The set's plan records the experiment's cards."""
    from ghtr import cards, trainset

    _seed_card(sample_setup, "C0091", 1, "X1-train")
    _seed_card(sample_setup, "C0092", 2, "X1-train")
    path = sample_setup["records_root"] / "cards" / "C0092.toml"
    path.write_text(path.read_text(encoding="utf-8").replace("lr = 0.003\n", "lr = 0.004\n", 1), encoding="utf-8")
    legacy = sample_setup["records_root"] / "legacy_picture_rule.toml"          # listed as it now is
    text = "\n".join(x for x in legacy.read_text(encoding="utf-8").splitlines() if not x.startswith("C0092 = "))
    legacy.write_text(text + f'\nC0092 = "{hashlib.sha256(path.read_bytes()).hexdigest()}"\n', encoding="utf-8")
    cfg, cat, tests_home = _prepared(sample_setup, tmp_path)
    first = cards.load(cfg, "C0091")
    ts = trainset.build(cfg, cat, first.trainset, first.trainset_params(), NOW)
    assert ts.plan["experiment"] == "X1" and ts.plan["experiment_cards"] == ["C0091", "C0092"]
    trainset.write(cfg, ts)
    for card_id in ("C0091", "C0092"):
        _sheet_and_approve(cfg, tests_home, card_id)
    cards.preflight(cfg, "C0091")
    with pytest.raises(cards.CardError, match=r"C0092: experiment X1's seeds must differ only in the seed; lr differs"):
        cards.preflight(cfg, "C0092")
