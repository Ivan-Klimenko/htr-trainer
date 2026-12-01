"""cards: the scoring approach on every card (owner, 2026-12-01: "this approach also should be reflected in the card";
agreed with the research session; tests first).

A card that names its end rule (every new card) carries a [scoring] section:
- official = "as labelled", with the package's statement of the rule (each scored test line from the owner's cut
  exactly as saved, nothing added; frozen lines from their frozen crops); it alone decides best;
- separate = the other scores the card reports, each with its exact picture rule;
- view_mismatch = in words, whether the model trains on other pictures than the plain ones it is officially read from;
- test, counts (scored, owner cuts, frozen) and left_out groups (each with count and reason), equal to the registered
  version at preflight;
- judged_against = {card, score = "official"}.
The sheet shows a few test lines in both forms: as labelled (official) and with the card's rule (separate).
Legacy cards (FC1b's) are unchanged.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
ALL = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
sc = pytest.mark.xfail(strict=True, reason="tests-first: the scoring section on every card (2026-12-01)")

SCORING = '''
[scoring]
official = "as labelled"
rule = "{rule}"
separate = [{{ name = "with this model's own picture rule", picture_rule = "cutter cuts: ends of 1 body; owner cuts: no ends" }}]
view_mismatch = "none: the model trains on plain pictures, as it is officially read"
test = "current"
counts = {{ scored = {scored}, owner_cuts = {scored}, frozen = 0 }}
left_out = [{{ group = "made-up: unreadable", count = 0, reason = "made-up: no line of this kind in the sample" }}]
judged_against = {{ card = "C0001", score = "{judged}" }}
'''


def _card(sample_setup, card_id="C0097", scoring=True, official="as labelled", judged="official", scored=1,
          separate_rule=True):
    """C0001's content under a new id that names its end rule, with or without a [scoring] section."""
    from ghtr import scoring as scoring_module

    folder = sample_setup["records_root"] / "cards"
    text = (folder / "C0001.toml").read_text(encoding="utf-8").replace('id = "C0001"', f'id = "{card_id}"')
    text = text.replace('trainset = "C0001-train"', f'trainset = "{card_id}-train"\npicture_ends = "1 body"', 1)
    text = text.replace("[sources]\n", '[sources]\npicture_ends = "made-up: the card names its rule"\n', 1)
    if scoring:
        block = SCORING.format(rule=scoring_module.AS_LABELLED_RULE, scored=scored, judged=judged)
        block = block.replace('official = "as labelled"', f'official = "{official}"')
        if not separate_rule:
            block = block.replace(', picture_rule = "cutter cuts: ends of 1 body; owner cuts: no ends"', "")
        text += block
    (folder / f"{card_id}.toml").write_text(text, encoding="utf-8")
    return card_id


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


@sc
def test_the_package_states_the_as_labelled_rule_in_the_owners_terms():
    """cards: A card before every run, approved by the owner"""
    from ghtr import scoring

    assert scoring.AS_LABELLED_RULE == ("the official score reads each scored test line from the owner's cut exactly "
                                        "as saved, nothing added (no end padding, no extra height); a frozen line from "
                                        "its frozen crop; it alone decides best")


@sc
def test_a_card_naming_its_end_rule_without_a_scoring_section_is_refused(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    card_id = _card(sample_setup, scoring=False)
    with pytest.raises(cards.CardError, match=r"C0097: no \[scoring\] section; every card states how it is scored"):
        cards.load(_cfg(sample_setup), card_id)


@sc
@pytest.mark.parametrize("change, message", [
    ({"official": "with margin"}, r"C0097: the official score is the test as labelled; the card says 'with margin'"),
    ({"judged": "own rule"}, r"C0097: a card is judged on the official score; the card says 'own rule'"),
    ({"separate_rule": False}, r"C0097: the separate score 'with this model's own picture rule' names no picture_rule")])
def test_the_scoring_section_is_checked(sample_setup, change, message):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    card_id = _card(sample_setup, **change)
    with pytest.raises(cards.CardError, match=message):
        cards.load(_cfg(sample_setup), card_id)


def _built(sample_setup, tmp_path, card_id):
    from ghtr import cards, catalogue, testset, trainset

    cfg = _cfg(sample_setup)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ALL)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, card_id)
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    sheet = cards.make_sheet(cfg, card, tests_home)
    return cfg, sheet


@sc
def test_preflight_refuses_counts_that_differ_from_the_registered_version(sample_setup, tmp_path):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    card_id = _card(sample_setup, scored=2)
    cfg, _ = _built(sample_setup, tmp_path, card_id)
    cards.approve(cfg, card_id, words="made-up words", via="the test")
    with pytest.raises(cards.CardError, match=r"C0097: the card's scoring counts differ from test_v1: scored 2 on the "
                                              r"card, 1 in the version"):
        cards.preflight(cfg, card_id)


@sc
def test_the_sheet_shows_test_lines_in_both_forms(sample_setup, tmp_path):
    """cards: Sheets show the model's actual input"""
    import hashlib

    from ghtr import reading, testset

    card_id = _card(sample_setup)
    cfg, sheet = _built(sample_setup, tmp_path, card_id)
    both = sheet["test_both_forms"]
    assert both and {"label", "as_labelled_sha256", "card_rule", "card_rule_sha256"} <= set(both[0])
    rows, record = testset.read_version(sample_setup["records_root"] / "tests", "test_v1")
    row = next(r for r in rows if r["label"] == both[0]["label"])
    made, _ = reading.official_picture(cfg, record, row)
    assert both[0]["as_labelled_sha256"] == hashlib.sha256(made).hexdigest()
    assert both[0]["card_rule"] == "1 body"
    on_record = json.loads(next((sample_setup["records_root"] / "sheets" / card_id).rglob("sheet.json")).read_text())
    assert on_record["test_both_forms"] == both


def test_a_legacy_card_needs_no_scoring_section(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    assert "scoring" not in cards.load(_cfg(sample_setup), "C0001").fields
