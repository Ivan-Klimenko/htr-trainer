"""cards: A card before every run, approved by the owner; Sheets show the model's actual input; Proof after the run;
Bars are written before, and a broken bar goes to the owner; Every value the run uses is on the card.

A card is <records root>/cards/<id>.toml: purpose, outcomes, reference, differences, duration, stop, bars, predictions,
cost, [data] (the training set's name and its values), [recipe] (the trainer's values) and [sources] (a source for every
data and recipe value). `cards.load(cfg, id)` refuses a card with a missing field or a value without a source;
`card.value(name)` refuses a value that is not on the card. An approval is <records root>/approvals/<id>.json: the
owner's words, how they came (for example relayed by the research session), and the card's sha256 at approval;
`cards.approve` writes it and `cards.preflight(cfg, id)` refuses a card without one, or changed since. The sheet and the
proof get their model-side parts (the processor's resize, the receipt) with the training link.
"""
import json

import pytest

from conftest import stamp_for, sync_exports

NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")
LATER_TRAINING = pytest.mark.xfail(strict=True, reason="later link: training (processor, receipt)")
EXPORTS = ("export_1.json", "export_2.json", "export_3.json")


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


def _card_path(sample_setup, card_id="C0001"):
    return sample_setup["records_root"] / "cards" / f"{card_id}.toml"


def _edit_card(sample_setup, old, new, card_id="C0001"):
    path = _card_path(sample_setup, card_id)
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


# --- A card before every run ----------------------------------------------------------------------------------------

@NOT_BUILT
def test_card_holds_its_fields(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    card = cards.load(_cfg(sample_setup), "C0001")
    assert card.value("writer_cap") == 300 and card.value("weights") == {"confirmed": 6, "unconfirmed": 2}
    assert card.value("seed") == 1 and card.trainset == "C0001-train"
    assert card.source("writer_cap") == "owner 2026-11-30, Q14"


@NOT_BUILT
@pytest.mark.parametrize("old, new, message", [
    ('bars = ["the run ends with a read-out of the sample test"]\n', "", "C0001: missing bars"),
    ('predictions = [', 'guesses = [', "C0001: missing predictions"),
    ('writer_cap = "owner 2026-11-30, Q14"\n', "", "C0001: writer_cap has no source"),
])
def test_known_bad_incomplete_card(sample_setup, old, new, message):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    _edit_card(sample_setup, old, new)
    with pytest.raises(cards.CardError, match=message):
        cards.load(_cfg(sample_setup), "C0001")


@NOT_BUILT
def test_job_needs_approved_card(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    cards.preflight(_cfg(sample_setup), "C0001")
    (sample_setup["records_root"] / "approvals" / "C0001.json").unlink()
    with pytest.raises(cards.CardError, match="C0001 has no approval record"):
        cards.preflight(_cfg(sample_setup), "C0001")


@NOT_BUILT
def test_known_bad_approval_without_the_owners_words(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    (sample_setup["records_root"] / "approvals" / "C0001.json").unlink()
    with pytest.raises(cards.CardError, match="an approval needs the owner's own words"):
        cards.approve(_cfg(sample_setup), "C0001", words="", via="a message from the research session")
    cards.approve(_cfg(sample_setup), "C0001", words="yes, run it", via="relayed by the research session")
    cards.preflight(_cfg(sample_setup), "C0001")


# --- Bars before; frozen at approval --------------------------------------------------------------------------------

@NOT_BUILT
def test_card_frozen_at_approval(sample_setup):
    """cards: Bars are written before, and a broken bar goes to the owner"""
    from ghtr import cards

    _edit_card(sample_setup, "the run ends with a read-out", "the run ends with any read-out")
    with pytest.raises(cards.CardError, match="C0001 changed after its approval"):
        cards.preflight(_cfg(sample_setup), "C0001")


# --- Every value is on the card -------------------------------------------------------------------------------------

@NOT_BUILT
def test_unlisted_value_stops_job(sample_setup):
    """cards: Every value the run uses is on the card"""
    from ghtr import cards

    card = cards.load(_cfg(sample_setup), "C0001")
    with pytest.raises(cards.CardError, match="C0001: value 'ema_decay' is not on the card"):
        card.value("ema_decay")


@NOT_BUILT
def test_training_set_takes_the_cards_values(sample_setup, capsys):
    """cards: Every value the run uses is on the card"""
    from datetime import datetime, timezone

    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    assert main(["trainset", "build", "--card", "C0001", "--stamp", "stamp.json", "--config", cfg]) == 0
    plan = json.loads((sample_setup["output_root"] / "trainsets" / "C0001-train" / "plan.json").read_text())
    assert plan["params"] == {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}}
    assert plan["card"] == "C0001"


# --- Sheets ---------------------------------------------------------------------------------------------------------

@NOT_BUILT
def test_sheet_from_model_input(sample_setup, tmp_path):
    """cards: Sheets show the model's actual input"""
    from datetime import datetime, timedelta, timezone

    from ghtr import cards, catalogue, testset, trainset
    from ghtr.loader import read_manifest

    cfg = _cfg(sample_setup)
    now = datetime(2026, 1, 7, 10, 30, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), now))
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, now, tests_home))
    sheet = cards.make_sheet(cfg, card, tests_home, tmp_path / "sheet")
    rows = read_manifest(sample_setup["output_root"] / "trainsets" / "C0001-train", "train")
    assert [s["id"] for s in sheet["training"]] == [r["id"] for r in rows]                 # 5 rows: all of the pool
    assert all(s["picture_sha256"] == r["picture_sha256"] for s, r in zip(sheet["training"], rows))
    assert [s["label"] for s in sheet["test"]] == ["docT/p1/l01"]
    masked = [s for s in sheet["training"] if s["mask"]]
    assert [m["label"] for m in masked] == ["docB/p1/l01"] and masked[0]["greyed"] == "⁇"
    assert (tmp_path / "sheet" / "sheet.png").stat().st_size > 0


@LATER_TRAINING
def test_known_bad_sheet_drawn_before_the_processors_resize():
    """cards: Sheets show the model's actual input"""
    raise NotImplementedError("a sheet picture taken before the processor's resize is refused")


@LATER_TRAINING
def test_proof_names_differences():
    """cards: Proof after the run"""
    raise NotImplementedError("a run whose receipt differs from its card: the proof names each field")
