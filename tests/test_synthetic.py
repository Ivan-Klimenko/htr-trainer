"""synthetic: Our renderer and our fonts only; One font per line; 85 / 15 font groups; Every synthetic picture can be
re-made. training-set: The synthetic draw is a named value; Synthetic validation is a fixed, named draw.

Fonts are a registered data input: `fonts/groups.toml` in the data root lists each font by id with its file (a file of
that folder, or "package:<name>" for a font shipped in the package), sha256, named instance, group ("handwriting" or
"printed"), whether it is a legacy handwriting font, its one companion font and the source of its group (the owner's
decision). The texts are a data input too (`texts/<file>`, one line of text per row). The sample's fonts are stand-ins:
two Noto fonts in three instances.

A card's `synthetic` values: count, validation count, synth_draw ("same for every seed" or "per seed"), the fonts and
texts files, the handwriting share, and the legacy share of handwriting lines with its tolerance (both card values:
the owner kept the legacy fonts at "about 58 %", no cap, 2026-11-29 A3); the run's seed and package name come with them. The training set writes synthetic rows (each with its render record) beside the real ones.
"""
import json

import pytest

building_021 = pytest.mark.xfail(strict=True, reason="tests-first: 0.2.1 (found on the server)")

from conftest import SAMPLE_INPUTS, stamp_for, sync_exports, write_config


EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
SANS = ("package:NotoSansGeorgian[wdth,wght].ttf", "dc591156f36842d38996c4a7a17fee9bb58e45da3e2cac7a31b7d33de700adb9")
SERIF = ("package:NotoSerifGeorgian[wdth,wght].ttf", "a13a90c44a612ab80f79032d3edbbc7f6757f0c6b1613dba1a92f38077cccc57")
POOL = ["იოანე ბერიძე, ძე გიორგისა", "ქ. თბილისი, 1885 წლის 12 მარტი", "მღვდელი დავით ხელაძე",
        "ნათლობა: ნინო, ასული ივანესი", "სოფელი წინამძღვრიანთკარი", "მოწმე ზაქარია ლომიძე",
        "№ 14. ელისაბედ ჩხეიძე", "XII თავი, მესამე მუხლი", "გარდაიცვალა 1902 წელს", "ქორწინება: სიმონ და მარიამ"]
SYNTH = {"count": 200, "validation": 20, "synth_draw": "same for every seed", "seed": 1, "package": "P-sample",
         "fonts": "groups.toml", "texts": "pool.txt", "handwriting": 0.85, "legacy_of_handwriting": 0.58,
         "legacy_tolerance": 0.02}
PARAMS = {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}}


def _font_rows(fid, font, instance, group, legacy, companion, source='"decision:D0006"'):
    return [f"[fonts.{fid}]", f'file = "{font[0]}"', f'sha256 = "{font[1]}"', f'instance = "{instance}"',
            f'group = "{group}"', f"legacy = {str(legacy).lower()}", f'companion = "{companion}"', f"source = {source}",
            ""]


@pytest.fixture
def synth_setup(sample_setup, tmp_path):
    """The sample with a fonts folder (three stand-in fonts and their groups, sourced to decision D0006) and a texts
    folder, both declared as read inputs."""
    data = sample_setup["data_root"]
    (data / "fonts").mkdir()
    (data / "texts").mkdir()
    rows = (_font_rows("sans-regular", SANS, "Regular", "handwriting", True, "serif-regular")
            + _font_rows("sans-light", SANS, "Light", "handwriting", False, "serif-regular")
            + _font_rows("serif-regular", SERIF, "Regular", "printed", False, "sans-regular"))
    (data / "fonts" / "groups.toml").write_text("\n".join(rows), encoding="utf-8")
    (data / "texts" / "pool.txt").write_text("\n".join(POOL) + "\n", encoding="utf-8")
    (sample_setup["records_root"] / "decisions" / "D0006.json").write_text(json.dumps(
        {"id": "D0006", "date": "2026-01-04", "decision": "the sample's font groups (stand-ins)",
         "words": "made-up words for the sample"}), encoding="utf-8")
    inputs = {**SAMPLE_INPUTS, "fonts": ["read", "list"], "texts": ["read", "list"]}
    config = write_config(tmp_path / "ghtr_synth.toml", sample_setup["roots"], inputs)
    home = sync_exports(data, tmp_path / "ledger", EXPORTS)
    return {**sample_setup, "config": config, "home": home}


def _cfg(setup):
    from ghtr.config import load

    return load(setup["config"])


def _catalogue(setup):
    from datetime import datetime, timedelta, timezone

    from ghtr import catalogue

    now = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
    home = setup["home"]
    return catalogue.build(_cfg(setup), home, stamp_for(home, home.parent, now - timedelta(minutes=30)), now), now


def _build(setup, name="ts1", synthetic=SYNTH, write=False):
    from ghtr import trainset

    cat, now = _catalogue(setup)
    ts = trainset.build(_cfg(setup), cat, name, {**PARAMS, "synthetic": synthetic}, now)
    if write:
        trainset.write(_cfg(setup), ts)
    return ts


def _fonts(setup):
    from ghtr import synth

    return synth.load_fonts(_cfg(setup), 0)


# --- Our renderer and our fonts only ----------------------------------------------------------------------------------

def test_only_our_renderer(synth_setup):
    """synthetic: Our renderer and our fonts only
    Known-bad: a shard made from a letters dataset"""
    from ghtr import trainset

    _build(synth_setup, write=True)
    folder = synth_setup["output_root"] / "trainsets" / "ts1"
    manifest = folder / "synthetic.jsonl"
    rows = [json.loads(x) for x in manifest.read_text(encoding="utf-8").splitlines()]
    rows[3]["render"]["renderer"] = "letters/1"                           # a shard made from a letters dataset
    manifest.chmod(0o644)
    manifest.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows),
                        encoding="utf-8")
    cat, _ = _catalogue(synth_setup)
    with pytest.raises(trainset.TrainSetError, match=rf"synthetic row {rows[3]['id']}: not drawn by ghtr\.render/1"):
        trainset.check(_cfg(synth_setup), "ts1", cat)


def test_font_groups_are_sourced_data(synth_setup):
    """synthetic: Our renderer and our fonts only"""
    from ghtr import synth

    groups = synth_setup["data_root"] / "fonts" / "groups.toml"
    text = groups.read_text(encoding="utf-8")
    assert set(_fonts(synth_setup)) == {"sans-regular", "sans-light", "serif-regular"}
    groups.write_text(text.replace(SERIF[1], "0" * 64), encoding="utf-8")
    with pytest.raises(synth.SynthError, match=r"font serif-regular: sha256 [0-9a-f]{64} is not the groups file's"):
        _fonts(synth_setup)
    groups.write_text(text.replace('source = "decision:D0006"', 'source = ""', 1), encoding="utf-8")
    with pytest.raises(synth.SynthError, match=r"font sans-regular: its group has no source"):
        _fonts(synth_setup)


# --- One font per line ------------------------------------------------------------------------------------------------

def test_one_font_per_line(synth_setup):
    """synthetic: One font per line
    Known-bad: a line drawing letters from two fonts"""
    from ghtr import render, synth

    fonts = _fonts(synth_setup)
    ts = _build(synth_setup)
    georgian = set(chr(c) for c in range(0x10D0, 0x10FB))
    for row in ts.synthetic + ts.synthetic_validation:
        record = row["render"]
        assert record["font"] == fonts[row["font_id"]]["file"].removeprefix("package:")
        assert not set(record["companion"]["chars"]) & georgian            # every letter from the line's own font
    bad = synth.line_record("ქალაქი", "sans-light", fonts, seed=5)
    bad["companion"]["chars"] = "ა"
    with pytest.raises(render.RenderError, match=r"a line drawing letters from two fonts: the companion draws 'ა'"):
        render.render(bad)


def test_companion_only_for_missing(synth_setup):
    """synthetic: One font per line"""
    from ghtr import synth

    fonts = _fonts(synth_setup)
    legacy = synth.line_record("XII თავი, № 5.", "sans-regular", fonts, seed=1)
    assert (legacy["companion"]["font"], legacy["companion"]["chars"]) == ("NotoSerifGeorgian[wdth,wght].ttf", "XII")
    plain = synth.line_record("XII თავი, № 5.", "sans-light", fonts, seed=1)
    assert plain["companion"]["chars"] == ""                               # it has every character itself
    with pytest.raises(synth.SynthError, match=r"no font of the line draws 'Ⅻ' \(sans-light, serif-regular\)"):
        synth.line_record("Ⅻ თავი", "sans-light", fonts, seed=1)


# --- 85 / 15 ----------------------------------------------------------------------------------------------------------

def test_synthetic_shares(synth_setup):
    """synthetic: 85 / 15 font groups
    Known-bad: a 70 / 30 pool"""
    from ghtr import trainset

    shares = _build(synth_setup).plan["synthetic"]["shares"]
    assert abs(shares["handwriting"] - 0.85) <= 0.01 and abs(shares["printed"] - 0.15) <= 0.01
    assert abs(shares["legacy_of_handwriting"] - 0.58) <= 0.02            # the card's value, within the card's tolerance
    with pytest.raises(trainset.TrainSetError, match=r"synthetic shares: handwriting 70 % is not 85 % \(±1 point\)"):
        _build(synth_setup, synthetic={**SYNTH, "handwriting": 0.70})
    with pytest.raises(trainset.TrainSetError, match=r"legacy_tolerance is not given \(a card value\)"):
        _build(synth_setup, synthetic={k: v for k, v in SYNTH.items() if k != "legacy_tolerance"})


# --- Every synthetic picture can be re-made ---------------------------------------------------------------------------

def test_render_is_reproducible(synth_setup):
    """synthetic: Every synthetic picture can be re-made"""
    from ghtr import render

    ts = _build(synth_setup)
    for row in ts.synthetic[:25] + ts.synthetic_validation[:5]:
        assert render.render(row["render"]) == ts.pictures[row["picture"]]
        assert set(row["render"]) >= {"renderer", "font", "font_sha256", "instance", "text", "seed", "companion"}


# --- The synthetic draw and synthetic validation ----------------------------------------------------------------------

def test_synth_draw_field(synth_setup):
    """training-set: The synthetic draw is a named value"""
    from ghtr import trainset

    one, two = _build(synth_setup, "s1"), _build(synth_setup, "s2", {**SYNTH, "seed": 2})
    assert one.plan["synthetic"]["draw"] == {"synth_draw": "same for every seed",
                                            "identity": two.plan["synthetic"]["draw"]["identity"]}
    own = _build(synth_setup, "s3", {**SYNTH, "seed": 2, "synth_draw": "per seed"})
    assert own.plan["synthetic"]["draw"]["identity"] != one.plan["synthetic"]["draw"]["identity"]
    with pytest.raises(trainset.TrainSetError, match=r"synth_draw is not given \(a card value\)"):
        _build(synth_setup, "s4", {k: v for k, v in SYNTH.items() if k != "synth_draw"})


def test_synth_validation_named(synth_setup):
    """training-set: Synthetic validation is a fixed, named draw
    Known-bad: a pool reordered between two runs"""
    first = _build(synth_setup, "v1")
    pool = synth_setup["data_root"] / "texts" / "pool.txt"
    pool.write_text("\n".join(reversed(POOL)) + "\n", encoding="utf-8")   # the same pool, reordered
    second = _build(synth_setup, "v2")
    named = first.plan["synthetic"]["validation"]
    assert named == second.plan["synthetic"]["validation"] and named["count"] == 20
    assert named["name"] == "P-sample/synthetic-validation"
    assert [r["render"] for r in first.synthetic_validation] == [r["render"] for r in second.synthetic_validation]
    assert not {r["id"] for r in first.synthetic} & {r["id"] for r in first.synthetic_validation}


# --- Synthetic text takes the one language path; the plan counts its characters by scope group ----------------------

FOREIGN_WORD = "ქალაქ თბილისის მახლობლად მდებარე დიდი სოფელი Gori"
OLD_LETTER = "ღმერთმან ჰქმნა ცაჲ და ქუეყანაჲ"


def test_synthetic_text_takes_the_language_path(synth_setup):
    """training-set: Main model is Georgian only; languages are their own recipe"""
    from ghtr import script, trainset

    assert script.script_of(FOREIGN_WORD) == "Georgian" and script.script_of(OLD_LETTER) == "Georgian"
    pool = synth_setup["data_root"] / "texts" / "pool.txt"
    pool.write_text("\n".join(POOL + [FOREIGN_WORD, OLD_LETTER]) + "\n", encoding="utf-8")
    ts = _build(synth_setup)
    kept = [r for r in ts.synthetic if r["render"]["text"] == FOREIGN_WORD]
    assert kept and all(r["text"] == FOREIGN_WORD and r["script"] == "Georgian" for r in kept)   # kept as written
    chars = ts.plan["synthetic"]["characters"]
    rows = ts.synthetic
    for group in ("Latin", "old Georgian"):
        expected = sum(1 for r in rows for ch in r["text"] if script.group_of(ch) == group)
        assert chars[group] == expected and expected > 0
    assert set(chars) == set(script.SCOPE["groups"])
    pool.write_text("\n".join(POOL + ["Paris and London"]) + "\n", encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match=r"rows of script Latin: \d+ \(synthetic:"):
        _build(synth_setup)


# --- The sheet shows synthetic rows as the model gets them ------------------------------------------------------------

SYNTH_CARD = ('''synthetic = { count = 200, validation = 20, synth_draw = "same for every seed", fonts = "groups.toml", '''
              '''texts = "pool.txt", handwriting = 0.85, legacy_of_handwriting = 0.58, legacy_tolerance = 0.02 }\n''')
SYNTH_SOURCE = ('synthetic = "owner 2026-11-29 [S26] (85 / 15); register synth_legacy_share_kept, owner 2026-11-29 A3 '
                '(about 58 %, no cap; tolerance chosen on this card); the sample\'s stand-in fonts and texts"\n')


@pytest.fixture
def synth_card(synth_setup):
    """Card C0002: the sample card with synthetic lines; the ledger, catalogue and current test version."""
    from ghtr import testset

    cards_dir = synth_setup["records_root"] / "cards"
    text = (cards_dir / "C0001.toml").read_text(encoding="utf-8")
    text = text.replace('id = "C0001"', 'id = "C0002"').replace('trainset = "C0001-train"', 'trainset = "C0002-train"')
    text = text.replace("weights = { confirmed = 6, unconfirmed = 2 }\n",
                        "weights = { confirmed = 6, unconfirmed = 2 }\n" + SYNTH_CARD)
    text = text.replace("[sources]\n", "[sources]\n" + SYNTH_SOURCE)
    (cards_dir / "C0002.toml").write_text(text, encoding="utf-8")
    cat, now = _catalogue(synth_setup)
    tests_home = synth_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(_cfg(synth_setup), cat, now, tests_home))
    return {**synth_setup, "catalogue": cat, "now": now, "tests_home": tests_home}


def _card_set(setup):
    from ghtr import cards, trainset

    cfg = _cfg(setup)
    card = cards.load(cfg, "C0002")
    trainset.write(cfg, trainset.build(cfg, setup["catalogue"], card.trainset, card.trainset_params(), setup["now"]))
    return cfg, card


def test_sheet_shows_synthetic_rows(synth_card):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards, models
    from ghtr.loader import open_picture, read_manifest

    cfg, card = _card_set(synth_card)
    sheet = cards.make_sheet(cfg, card, synth_card["tests_home"])
    folder = synth_card["output_root"] / "trainsets" / "C0002-train"
    rows = read_manifest(folder, "synthetic")                             # through the trainer's loader
    assert [s["id"] for s in sheet["synthetic"]] == [r["id"] for r in cards.pick(rows, "C0002")]   # same sampling
    by_id = {r["id"]: r for r in rows}
    for item in sheet["synthetic"]:
        row = by_id[item["id"]]
        assert (item["font_id"], item["group"]) == (row["font_id"], row["group"])
        assert item["model_input"] == models.model_input("tiny-sample", open_picture(folder, row))
    cards.check_sheet_input(cfg, card, sheet)


def test_known_bad_sheet_without_synthetic_rows(synth_card, monkeypatch):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards

    cfg, card = _card_set(synth_card)
    monkeypatch.setattr(cards, "synthetic_entries", lambda *a, **k: [])   # a sheet that leaves them out
    with pytest.raises(cards.CardError, match=r"C0002: the card trains on synthetic lines, but its sheet shows none"):
        cards.make_sheet(cfg, card, synth_card["tests_home"])


# --- The synthetic validation curve: logged when the card asks, never part of the choice -----------------------------

def test_synthetic_validation_curve_when_asked(synth_card):
    """training: Saved model and evaluation"""
    __import__("torch")
    from ghtr import cards, train

    path = synth_card["records_root"] / "cards" / "C0002.toml"
    text = path.read_text(encoding="utf-8")
    text = text.replace('augmentation = "none"\n', 'augmentation = "none"\ncurves = ["synthetic validation"]\n')
    text = text.replace("[sources]\n", '[sources]\ncurves = "research session review 2026-11-30: a logged curve"\n')
    path.write_text(text, encoding="utf-8")
    cfg, card = _card_set(synth_card)
    cards.make_sheet(cfg, card, synth_card["tests_home"])
    cards.approve(cfg, "C0002", words="made-up words for the sample: yes, run it", via="the test")
    folder = synth_card["output_root"] / "run_c0002"
    result = train.run(cfg, "C0002", folder)
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["validation"] == {"read": ["real", "synthetic"], "chooses": "real"}
    curve = [json.loads(x) for x in (folder / "curve.jsonl").read_text(encoding="utf-8").splitlines()]
    real = {c["step"]: c["validation_loss"] for c in curve if "validation_loss" in c}
    synthetic = {c["step"]: c["synthetic_validation_loss"] for c in curve if "synthetic_validation_loss" in c}
    assert sorted(real) == sorted(synthetic) == [5, 10, 15, 20]
    assert result["chosen"] == min((10, 20), key=lambda s: (real[s], s))   # chosen on the real rows


@building_021
def test_the_card_names_the_synthetic_layout():
    """synthetic: Every synthetic picture can be re-made"""
    from ghtr import synth

    values = {name: None for name in synth.NEEDED if name != "layout"} | {"synth_draw": synth.DRAWS[0]}
    with pytest.raises(synth.SynthError, match="layout is not given"):
        synth.check_values(values)
    with pytest.raises(synth.SynthError, match="layout 'fancy' is not one of: basic; raqm"):
        synth.check_values({**values, "layout": "fancy"})
    synth.check_values({**values, "layout": "basic"})
