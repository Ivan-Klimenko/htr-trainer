"""cuts-and-views: card A's pictures (T1 of card A; agreed with the research session, 2026-12-01; tests first).

(a) The training set's pictures of a line whose current cut is the owner's fix follow the owner-fix rule (no end
padding; the old fix script's rounding), as the catalogue's pictures already do. (b) The end padding of a cutter's cut
is a stated rule named on the card: "5 % of the width" (the old builder's; FC1b's cards, the default when a card names
none) or "1 body" (one letter-body height = the frame height / 2.3 at each end; the owner's "End padding- ok"). The
set's plan records the rule it was built with.
"""
import io
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")   # corrected: docV's validation texts


def _png(w=800, h=400):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), 255).save(out, format="PNG")
    return out.getvalue()


@pytest.mark.parametrize("rule, ends_px", [("5 % of the width", 20.0), ("1 body", 40 / 2.3)])
def test_the_end_padding_of_a_cutter_cut_follows_the_named_rule(rule, ends_px):
    """cuts-and-views: One outline per line, two pictures"""
    from PIL import Image

    from ghtr import pictures

    corners = [[100, 100], [500, 100], [500, 140], [100, 140]]                # 400 x 40
    got = Image.open(io.BytesIO(pictures.line_picture(_png(), corners, "T/2", ends_rule=rule)))
    assert got.size == (round(400 + 2 * ends_px), 40)
    assert pictures.ENDS_RULES == ("5 % of the width", "1 body")
    with pytest.raises(pictures.PictureError, match="no end padding rule 'made-up'"):
        pictures.line_picture(_png(), corners, "T/2", ends_rule="made-up")


def test_the_default_end_padding_is_the_old_builders():
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr import pictures

    corners = [[100, 100], [500, 100], [500, 140], [100, 140]]
    assert pictures.line_picture(_png(), corners, "T/2") == pictures.line_picture(_png(), corners, "T/2",
                                                                                  ends_rule="5 % of the width")


def test_an_owner_fixed_line_in_the_training_set_uses_the_owner_fix_rule(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    The sample's docA/p1/l02 carries the owner's cut fix; its row's picture in a V2/2 set equals the owner-fix rule's
    picture of that cut, and a cutter-cut row's picture follows the card's end rule."""
    import hashlib

    from ghtr import cards, catalogue, pictures, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    card = cards.load(cfg, "C0001")
    params = {**card.trainset_params(), "picture_kind": "V2/2", "picture_ends": "1 body"}
    ts = trainset.build(cfg, cat, card.trainset, params, NOW)
    assert ts.plan["picture_rule"]["ends"] == "1 body"
    by_label = {r["label"]: r for r in ts.rows}
    line = next(x for x in cat.lines.values() if x["label"] == "docA/p1/l02")
    cut = next(c for c in line["cuts"] if c["cut"] == line["current_cut"])
    assert cut["by"].startswith("ledger")
    page = (sample_setup["data_root"] / "pages" / line["page_names"][0]).read_bytes()
    want = pictures.line_picture(page, cut["outline"], "V2/2", owner_fix=True)
    assert by_label["docA/p1/l02"]["picture_sha256"] == hashlib.sha256(want).hexdigest()
    assert by_label["docA/p1/l02"]["picture_ends"] == "owner fix: none"           # per row: the rule and its value
    owner_fixed = {x["label"] for x in cat.lines.values() if pictures.owner_fix_of(x, x["current_cut"])}   # corrected:
    cutter = [r for r in ts.rows if r["label"] not in owner_fixed and r.get("label_source") == "owner"]   # l05 too
    assert cutter and all(r["picture_ends"] == "1 body" for r in cutter)
    assert all(by_label[x]["picture_ends"] == "owner fix: none" for x in owner_fixed if x in by_label)
    assert ts.plan["picture_rule"] == {"ends": "1 body", "ends_value": "the frame height / 2.3 at each end",
                                       "owner_fix_ends": "none", "kind": "V2/2"}
    assert ts.validation and all(r["picture_ends"] in ("1 body", "owner fix: none") for r in ts.validation)
    assert ts.plan["validation_picture_rule"] == ts.plan["picture_rule"]       # the curve on pictures like the training's


def test_a_card_names_its_end_rule_and_the_default_is_the_old_builders(sample_setup):
    """training: Start receipt"""
    from ghtr import cards
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    card = cards.load(cfg, "C0001")                                          # names none
    assert card.trainset_params().get("picture_ends", "5 % of the width") == "5 % of the width"
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\nview = "T/1"\n', 1)
    text = text.replace("[sources]\n", '[sources]\npicture_ends = "made-up: the owner\'s end padding"\nview = "made-up: corrected 2026-12-01, a card naming its rule names its view"\n', 1)
    path.write_text(text + _scoring_section(), encoding="utf-8")   # corrected 2026-12-01: a card naming its rule scores
    assert cards.load(cfg, "C0001").trainset_params()["picture_ends"] == "1 body"



def test_the_sample_sheet_states_the_end_rule(sample_setup, tmp_path):
    """training: Start receipt

    The sheet as passed to the model shows the end rule its pictures were made by."""
    import json

    from ghtr import cards, catalogue, testset, trainset
    from ghtr.config import load

    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\nview = "T/1"\n', 1)
    path.write_text(text.replace("[sources]\n", '[sources]\npicture_ends = "made-up: the owner\'s end padding"\nview = "made-up: corrected 2026-12-01, a card naming its rule names its view"\n', 1)
                    + _scoring_section(),                         # corrected 2026-12-01: a card naming its rule scores
                    encoding="utf-8")
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    sheet = next((sample_setup["records_root"] / "sheets").rglob("sheet.json"))
    assert json.loads(sheet.read_text(encoding="utf-8"))["picture_rule"]["ends"] == "1 body"



def _scoring_section():
    """A minimal [scoring] section (the rule sentence as pinned in test_card_scoring)."""
    from test_card_scoring import SCORING

    rule = ("the official score reads each scored test line from the owner's cut exactly as saved, nothing added (no end "
            "padding, no extra height); a frozen line from its frozen crop; it alone decides best")
    return SCORING.format(rule=rule, scored=1, judged="official")

LEGACY_WORDS = "as FC1b: ends on every cut, owner fixes included - a known difference from the old chain"


def test_a_set_whose_card_names_no_end_rule_rebuilds_exactly_as_fc1b(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    No rule named: every cut padded 5 % of the width, owner fixes included, the unrounded body (FC1b's pictures), and
    the plan says so in words."""
    import hashlib

    from ghtr import cards, catalogue, pictures, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, {**card.trainset_params(), "picture_kind": "V2/2"}, NOW)
    assert "picture_rule" not in ts.plan and "validation_picture_rule" not in ts.plan   # the plan (and its hash) as FC1b's
    assert ts.picture_note == {"ends": LEGACY_WORDS}           # the words live beside the plan, outside its hash
    line = next(x for x in cat.lines.values() if x["label"] == "docA/p1/l02")
    cut = next(c for c in line["cuts"] if c["cut"] == line["current_cut"])
    page = (sample_setup["data_root"] / "pages" / line["page_names"][0]).read_bytes()
    fc1b = pictures.line_picture(page, cut["outline"], "V2/2")          # FC1b's call: no owner-fix rule
    row = next(r for r in ts.rows if r["label"] == "docA/p1/l02")
    assert row["picture_sha256"] == hashlib.sha256(fc1b).hexdigest() and "picture_ends" not in row   # rows as FC1b's


def test_a_card_not_listed_as_legacy_must_name_its_end_rule(sample_setup):
    """training: Start receipt

    Only the cards listed in records/legacy_picture_rule.toml (by id and sha256: the sample's, FC1b's) may omit
    picture_ends; any other card is refused at load."""
    from ghtr import cards
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    folder = sample_setup["records_root"] / "cards"
    text = (folder / "C0001.toml").read_text(encoding="utf-8").replace('id = "C0001"', 'id = "C0099"')
    (folder / "C0099.toml").write_text(text, encoding="utf-8")
    with pytest.raises(cards.CardError, match="C0099: names no end rule \\(picture_ends\\); only a listed legacy card may omit it"):
        cards.load(cfg, "C0099")
    assert cards.load(cfg, "C0001").id == "C0001"                     # listed, by its hash


def test_a_legacy_sheet_carries_no_picture_rule_field(sample_setup, tmp_path):
    """training: Start receipt"""
    import json

    from ghtr import cards, catalogue, testset, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    sheet = next((sample_setup["records_root"] / "sheets").rglob("sheet.json"))
    assert "picture_rule" not in json.loads(sheet.read_text(encoding="utf-8"))
