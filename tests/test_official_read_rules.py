"""Rules around the official read and the legacy cards (research session 2026-12-01; tests first).

- A legacy card (listed in records/legacy_picture_rule.toml) loads by its id; approving it is refused when its hash is
  not the listed one: a changed legacy card must name its end rule.
- A training whose set has no validation rows is refused at preflight with its reason, never crashing in the trainer.
- The official read's plain picture reaches the model by the old reader's plain-view sizing, whatever view the model
  trained on: height = the model's line height, width = round(W x height / H) clamped to the card's [min, max] width,
  BICUBIC, RGB (the old reader's plain view, stated with file and line in the day file of 2026-12-01).
"""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
ALL = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
pf = pytest.mark.xfail(strict=True, reason="tests-first: legacy approval, no-validation preflight, plain sizing (2026-12-01)")


def _ready(sample_setup, tmp_path, exports=ALL):
    from ghtr import cards, catalogue, testset, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", exports)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    return cfg, tests_home


@pf
def test_approving_a_changed_legacy_card_is_refused(sample_setup, tmp_path):
    """cards: A card before every run, approved by the owner

    Rule (agreed 2026-12-01, corrected the same day): approving a listed legacy card whose sha256 is not the listed one
    is refused when its entry is marked approved (on the server: FC1b's two cards; the sample's entries carry no
    mark)."""
    from ghtr import cards

    import re

    cfg, tests_home = _ready(sample_setup, tmp_path)
    legacy = sample_setup["records_root"] / "legacy_picture_rule.toml"       # corrected 2026-12-01: the mark, not
    text = legacy.read_text(encoding="utf-8")                                 # the approval history, decides
    text = re.sub(r'^C0001 = "([0-9a-f]{64})"$', r'C0001 = { sha256 = "\1", approved = true }', text, flags=re.M)
    assert "approved = true" in text
    legacy.write_text(text, encoding="utf-8")
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    path.write_text(path.read_text(encoding="utf-8") + "\n# made-up: an edit after the listing\n", encoding="utf-8")
    card = cards.load(cfg, "C0001")                                   # loads: listed by id
    cards.make_sheet(cfg, card, tests_home)
    with pytest.raises(cards.CardError, match=r"C0001: a changed legacy card: name picture_ends"):
        cards.approve(cfg, "C0001", words="made-up words", via="the test")


@pf
def test_a_listed_card_never_approved_may_be_edited_and_approved(sample_setup, tmp_path):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    cfg, tests_home = _ready(sample_setup, tmp_path)
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    path.write_text(path.read_text(encoding="utf-8") + "\n# made-up: an edit, never approved before\n", encoding="utf-8")
    card = cards.load(cfg, "C0001")                                   # loads only because its id is listed
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    renamed = path.read_text(encoding="utf-8").replace('id = "C0001"', 'id = "C0098"')
    (path.parent / "C0098.toml").write_text(renamed, encoding="utf-8")
    with pytest.raises(cards.CardError, match=r"C0098: names no end rule"):
        cards.load(cfg, "C0098")                                      # the same content under an unlisted id


@pf
def test_the_legacy_file_states_its_rule_in_its_header():
    """cards: A card before every run, approved by the owner"""
    from importlib.resources import files

    text = files("ghtr").joinpath("sample", "records", "legacy_picture_rule.toml").read_text(encoding="utf-8")
    assert text.startswith("# Cards listed here may omit picture_ends (they load by id); approving one whose sha256 is not "
                           "the listed one is refused when its entry is marked approved.\n")   # corrected 2026-12-01


@pf
def test_a_training_without_validation_rows_is_refused_at_preflight(sample_setup, tmp_path):
    """training: Start receipt"""
    from ghtr import cards

    cfg, _ = _ready(sample_setup, tmp_path, exports=ALL[:3])           # no docV texts: no validation rows
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    # wording corrected 2026-12-01: the trainer validates at each validation point; only a card whose choose rule is
    # the lowest validation loss (the sample's C0001; not FC1b's mean of checkpoints) also chooses by them
    with pytest.raises(cards.CardError, match=r"C0001: trainset C0001-train has no validation rows; the trainer "
                                              r"validates on them at each validation point, and this card chooses "
                                              r"its checkpoint by them"):
        cards.preflight(cfg, "C0001")


@pytest.mark.parametrize("trained_view", ["T/2", "V2/2"])
@pytest.mark.parametrize("size", [(600, 40), (90, 60), (9000, 30)])
def test_a_plain_picture_is_sized_by_the_plain_view_rule_whatever_the_model_trained_on(trained_view, size):
    """reading: Read the way the model trained"""
    from PIL import Image

    from ghtr import real

    settings = {"view": trained_view, "line_height": 160, "min_width": 32, "max_width": 2400, "stored_size": None,
                "min_pixels": None, "max_pixels": None}
    image = Image.new("RGB", size, "white")
    image.info["ghtr_view"] = "T"                                       # the official read marks every picture plain
    width = max(32, min(2400, round(size[0] * 160 / size[1])))
    got = real.sized(image, settings)
    assert got.size == (width, 160)
    assert got.tobytes() == image.resize((width, 160), Image.BICUBIC).tobytes()


@pf
def test_the_official_read_names_the_plain_sizing_and_marks_every_picture_plain():
    """reading: Read the way the model trained"""
    from ghtr import real, reading

    assert real.PLAIN_VIEW_RULE == ("the old reader's plain view: height = the model's line height, width = "
                                    "round(W x height / H) clamped to the card's width limits, BICUBIC, RGB")
    assert reading.OFFICIAL_VIEW == "T"
