"""cards: A card before every run, approved by the owner; Sheets show the model's actual input; Proof after the run;
Bars are written before, and a broken bar goes to the owner; Every value the run uses is on the card.

A card is <records root>/cards/<id>.toml: purpose, outcomes, reference, differences, duration, stop, bars, predictions,
cost, [data] (the training set's name and its values), [recipe] (the trainer's values), [evaluation] (the test version)
and [sources] (a source for every data and recipe value). The order: build the training set from the card, make the
sheet (<records root>/sheets/<id>/<card sha256 prefix>/), show it, approve (<records root>/approvals/<id>.json: the
owner's words, how they came, the card's sha256 and the sheet's), then preflight. Preflight refuses a card without an
approval, a card or sheet changed since, a training set built from another version of the card, a test version that is
not current without a reason, and a computed difference from the reference card that the card does not list. The sheet
against the processor's resize and the proof after the run come with the training link.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, stamp_for, sync_exports

LATER_TRAINING = pytest.mark.xfail(strict=True, reason="later link: training (processor, receipt)")
EXPORTS = ("export_1.json", "export_2.json", "export_3.json")
NOW = datetime(2026, 1, 7, 10, 30, tzinfo=timezone.utc)
NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")
WORDS = "made-up words for the sample: yes, run it"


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


@pytest.fixture
def prepared(sample_setup, tmp_path):
    """The sample ledger, catalogue and current test version."""
    from ghtr import catalogue, testset

    cfg = _cfg(sample_setup)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    return {"cfg": cfg, "catalogue": cat, "tests_home": tests_home, "ledger": home}


def _ready(prepared, card_id="C0001", approve=True, reference=None):
    """Training set from the card, the sheet, and (optionally) the approval: the order the owner sees things in."""
    from ghtr import cards, trainset

    cfg = prepared["cfg"]
    card = cards.load(cfg, card_id)
    trainset.write(cfg, trainset.build(cfg, prepared["catalogue"], card.trainset, card.trainset_params(), NOW,
                                       reference))
    sheet = cards.make_sheet(cfg, card, prepared["tests_home"])
    if approve:
        cards.approve(cfg, card_id, words=WORDS, via="the sample (written by the test)")
    return card, sheet


# --- A card before every run ----------------------------------------------------------------------------------------

def test_card_holds_its_fields(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    card = cards.load(_cfg(sample_setup), "C0001")
    assert card.value("writer_cap") == 300 and card.value("weights") == {"confirmed": 6, "unconfirmed": 2}
    assert card.value("seed") == 1 and card.trainset == "C0001-train"
    assert card.source("writer_cap") == "owner 2026-11-30, Q14"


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


def test_job_needs_approved_card(prepared):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    _ready(prepared, approve=False)
    with pytest.raises(cards.CardError, match="C0001 has no approval record"):
        cards.preflight(prepared["cfg"], "C0001")
    cards.approve(prepared["cfg"], "C0001", words=WORDS, via="relayed by the research session")
    cards.preflight(prepared["cfg"], "C0001")


def test_known_bad_approval_without_the_owners_words(prepared):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    _ready(prepared, approve=False)
    with pytest.raises(cards.CardError, match="an approval needs the owner's own words"):
        cards.approve(prepared["cfg"], "C0001", words="", via="a message from the research session")


def test_known_bad_approval_before_the_sheet(sample_setup, prepared):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards

    with pytest.raises(cards.CardError, match="C0001: no sample sheet"):
        cards.approve(prepared["cfg"], "C0001", words=WORDS, via="the sample")


def test_known_bad_sheet_changed_after_approval(sample_setup, prepared):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards

    _ready(prepared)
    [folder] = (sample_setup["records_root"] / "sheets" / "C0001").iterdir()
    png = folder / "sheet.png"
    png.chmod(0o644)
    png.write_bytes(png.read_bytes() + b"x")
    with pytest.raises(cards.CardError, match="C0001: the sheet changed after approval"):
        cards.preflight(prepared["cfg"], "C0001")


# --- Bars before; frozen at approval --------------------------------------------------------------------------------

def test_card_frozen_at_approval(sample_setup, prepared):
    """cards: Bars are written before, and a broken bar goes to the owner"""
    from ghtr import cards

    _ready(prepared)
    _edit_card(sample_setup, "the run ends with a read-out", "the run ends with any read-out")
    with pytest.raises(cards.CardError, match="C0001 changed after its approval"):
        cards.preflight(prepared["cfg"], "C0001")


# --- Preflight ties the card to what will run -----------------------------------------------------------------------

def test_known_bad_training_set_from_another_version_of_the_card(sample_setup, prepared):
    """cards: Every value the run uses is on the card"""
    from ghtr import cards

    _ready(prepared)
    _edit_card(sample_setup, "steps = 20", "steps = 30")                  # a new card version, sheet, approval
    cards.make_sheet(prepared["cfg"], cards.load(prepared["cfg"], "C0001"), prepared["tests_home"])
    cards.approve(prepared["cfg"], "C0001", words=WORDS, via="the sample")
    with pytest.raises(cards.CardError, match="trainset C0001-train was built from card C0001 at another version"):
        cards.preflight(prepared["cfg"], "C0001")


def test_known_bad_test_version_not_current_without_a_reason(sample_setup, prepared):
    """cards: Every value the run uses is on the card"""
    from ghtr import cards, testset

    _edit_card(sample_setup, 'test = "current"', 'test = "test_v1"')
    _ready(prepared)
    cards.preflight(prepared["cfg"], "C0001")                             # test_v1 is current
    tests_home = prepared["tests_home"]
    testset.register(tests_home, testset.build(prepared["cfg"], prepared["catalogue"], NOW, tests_home))
    with pytest.raises(cards.CardError, match="C0001 evaluates on test_v1, but test_v2 is current, and the card "
                                              "does not say why"):
        cards.preflight(prepared["cfg"], "C0001")


def test_unlisted_value_stops_job(sample_setup):
    """cards: Every value the run uses is on the card"""
    from ghtr import cards

    card = cards.load(_cfg(sample_setup), "C0001")
    with pytest.raises(cards.CardError, match="C0001: value 'ema_decay' is not on the card"):
        card.value("ema_decay")


# --- Differences from the reference are computed --------------------------------------------------------------------

def _second_card(sample_setup, differences):
    text = _card_path(sample_setup).read_text(encoding="utf-8")
    text = text.replace('id = "C0001"', 'id = "C0002"').replace('reference = "none (the first card)"',
                                                                'reference = "C0001"')
    text = text.replace('trainset = "C0001-train"', 'trainset = "C0002-train"')
    text = text.replace("weights = { confirmed = 6, unconfirmed = 2 }", "weights = { confirmed = 6, unconfirmed = 1 }")
    text = text.replace('differences = ["first card: nothing to compare with"]', f"differences = {json.dumps(differences)}")
    _card_path(sample_setup, "C0002").write_text(text, encoding="utf-8")


def test_known_bad_unlisted_difference(sample_setup, prepared):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    _ready(prepared)
    _second_card(sample_setup, ["nothing else"])
    _ready(prepared, "C0002", reference="C0001-train")
    with pytest.raises(cards.CardError, match=r"C0002: a difference from C0001 is not listed: "
                                              r"weights\.unconfirmed 2 → 1"):
        cards.preflight(prepared["cfg"], "C0002")


def test_listed_differences_pass(sample_setup, prepared):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    _ready(prepared)
    _second_card(sample_setup, ["weights.unconfirmed 2 → 1"])
    _ready(prepared, "C0002", reference="C0001-train")
    cards.preflight(prepared["cfg"], "C0002")
    assert cards.differences(prepared["cfg"], cards.load(prepared["cfg"], "C0002")) == ["weights.unconfirmed 2 → 1"]


def test_training_set_differences_must_be_listed(sample_setup, prepared):
    """cards: A card before every run, approved by the owner"""
    from ghtr import catalogue, cards

    _ready(prepared)
    _second_card(sample_setup, ["weights.unconfirmed 2 → 1"])
    add_saves(sample_setup["data_root"], prepared["ledger"], "flags", [("read/docB/p1/l01", "2026-01-07T09:20:00Z",
                                                                       {"flag": "exclude"})], "excl")
    prepared["catalogue"] = catalogue.build(prepared["cfg"], prepared["ledger"],
                                            stamp_for(prepared["ledger"], prepared["ledger"].parent,
                                                      NOW - timedelta(minutes=30)), NOW)
    _ready(prepared, "C0002", reference="C0001-train")
    with pytest.raises(cards.CardError, match=r"C0002: a difference from C0001 is not listed: "
                                              r"rows removed: 1 \(flag 'exclude'\)"):
        cards.preflight(prepared["cfg"], "C0002")


def test_training_set_takes_the_cards_values(sample_setup, capsys):
    """cards: Every value the run uses is on the card"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    assert main(["trainset", "build", "--card", "C0001", "--stamp", "stamp.json", "--config", cfg]) == 0
    plan = json.loads((sample_setup["output_root"] / "trainsets" / "C0001-train" / "plan.json").read_text())
    assert plan["params"]["writer_cap"] == 300 and plan["params"]["weights"] == {"confirmed": 6, "unconfirmed": 2}
    assert plan["card"] == "C0001" and len(plan["card_sha256"]) == 64


# --- Sheets ---------------------------------------------------------------------------------------------------------

def test_sheet_from_model_input(sample_setup, prepared):
    """cards: Sheets show the model's actual input"""
    from ghtr.loader import read_manifest

    _, sheet = _ready(prepared, approve=False)
    rows = read_manifest(sample_setup["output_root"] / "trainsets" / "C0001-train", "train")
    assert [s["id"] for s in sheet["training"]] == [r["id"] for r in rows]                 # 5 rows: all of the pool
    assert all(s["picture_sha256"] == r["picture_sha256"] for s, r in zip(sheet["training"], rows))
    assert [s["label"] for s in sheet["test"]] == ["docT/p1/l01"]
    masked = [s for s in sheet["training"] if s["mask"]]
    assert [m["label"] for m in masked] == ["docB/p1/l01"] and masked[0]["greyed"] == "⁇"
    [folder] = (sample_setup["records_root"] / "sheets" / "C0001").iterdir()
    assert (folder / "sheet.png").stat().st_size > 0 and (folder / "sheet.json").is_file()


@LATER_TRAINING
def test_known_bad_sheet_drawn_before_the_processors_resize():
    """cards: Sheets show the model's actual input"""
    raise NotImplementedError("a sheet picture taken before the processor's resize is refused")


@LATER_TRAINING
def test_proof_names_differences():
    """cards: Proof after the run"""
    raise NotImplementedError("a run whose receipt differs from its card: the proof names each field")


@NOT_BUILT
def test_known_bad_sheet_on_record_differs(sample_setup, prepared):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards

    card, _ = _ready(prepared, approve=False)
    [folder] = (sample_setup["records_root"] / "sheets" / "C0001").iterdir()
    record = folder / "sheet.json"
    record.chmod(0o644)
    record.write_text(record.read_text(encoding="utf-8").replace("docT/p1/l01", "docT/p1/l99"), encoding="utf-8")
    with pytest.raises(cards.CardError, match="C0001: the sheet on record differs from the sheet this card now gives"):
        cards.make_sheet(prepared["cfg"], card, prepared["tests_home"])


@NOT_BUILT
def test_latest_approval(prepared):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    _ready(prepared, approve=False)
    assert cards.latest_approval(prepared["cfg"], "C0001") is None
    cards.approve(prepared["cfg"], "C0001", words=WORDS, via="the sample")
    assert cards.latest_approval(prepared["cfg"], "C0001")["words"] == WORDS
