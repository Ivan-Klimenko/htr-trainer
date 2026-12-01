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
EXPORTS = ("export_1.json", "export_2.json", "export_3.json")
t1 = pytest.mark.xfail(strict=True, reason="tests-first: card A's pictures (T1, 2026-12-01)")


def _png(w=800, h=400):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), 255).save(out, format="PNG")
    return out.getvalue()


@t1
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


@t1
def test_the_default_end_padding_is_the_old_builders():
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr import pictures

    corners = [[100, 100], [500, 100], [500, 140], [100, 140]]
    assert pictures.line_picture(_png(), corners, "T/2") == pictures.line_picture(_png(), corners, "T/2",
                                                                                  ends_rule="5 % of the width")


@t1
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
    cutter = [r for r in ts.rows if r["label"] != "docA/p1/l02" and r.get("label_source") == "owner"]
    assert cutter and all(r["picture_ends"] == "1 body" for r in cutter)
    assert ts.plan["picture_rule"] == {"ends": "1 body", "ends_value": "the frame height / 2.3 at each end",
                                       "owner_fix_ends": "none", "kind": "V2/2"}
    assert ts.validation and all(r["picture_ends"] in ("1 body", "owner fix: none") for r in ts.validation)
    assert ts.plan["validation_picture_rule"] == ts.plan["picture_rule"]       # the curve on pictures like the training's


@t1
def test_a_card_names_its_end_rule_and_the_default_is_the_old_builders(sample_setup):
    """training: Start receipt"""
    from ghtr import cards
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    card = cards.load(cfg, "C0001")                                          # names none
    assert card.trainset_params().get("picture_ends", "5 % of the width") == "5 % of the width"
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\n', 1)
    text = text.replace("[sources]\n", '[sources]\npicture_ends = "made-up: the owner\'s end padding"\n', 1)
    path.write_text(text, encoding="utf-8")
    assert cards.load(cfg, "C0001").trainset_params()["picture_ends"] == "1 body"



@t1
def test_the_sample_sheet_states_the_end_rule(sample_setup, tmp_path):
    """training: Start receipt

    The sheet as passed to the model shows the end rule its pictures were made by."""
    import json

    from ghtr import cards, catalogue, testset, trainset
    from ghtr.config import load

    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\n', 1)
    path.write_text(text.replace("[sources]\n", '[sources]\npicture_ends = "made-up: the owner\'s end padding"\n', 1),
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
