"""synthetic: Our renderer and our fonts only; One font per line; 85 / 15 font groups; Every synthetic picture can be
re-made. training-set: The synthetic draw is a named value; Synthetic validation is a fixed, named draw.

Fonts are a registered data input: `fonts/groups.toml` in the data root lists each font by id with its file (a file of
that folder, or "package:<name>" for a font shipped in the package), sha256, named instance, group ("handwriting" or
"printed"), whether it is a legacy handwriting font, its one companion font and the source of its group (the owner's
decision). The texts are a data input too (`texts/<file>`, one line of text per row). The sample's fonts are stand-ins:
two Noto fonts in three instances.

A card's `synthetic` values: count, validation count, synth_draw ("same for every seed" or "per seed"), the fonts and
texts files, the handwriting share and the legacy share of handwriting lines; the run's seed and package name come with
them. The training set writes synthetic rows (each with its render record) beside the real ones.
"""
import json

import pytest

from conftest import SAMPLE_INPUTS, stamp_for, sync_exports, write_config

NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
SANS = ("package:NotoSansGeorgian[wdth,wght].ttf", "dc591156f36842d38996c4a7a17fee9bb58e45da3e2cac7a31b7d33de700adb9")
SERIF = ("package:NotoSerifGeorgian[wdth,wght].ttf", "a13a90c44a612ab80f79032d3edbbc7f6757f0c6b1613dba1a92f38077cccc57")
POOL = ["იოანე ბერიძე, ძე გიორგისა", "ქ. თბილისი, 1885 წლის 12 მარტი", "მღვდელი დავით ხელაძე",
        "ნათლობა: ნინო, ასული ივანესი", "სოფელი წინამძღვრიანთკარი", "მოწმე ზაქარია ლომიძე",
        "№ 14. ელისაბედ ჩხეიძე", "XII თავი, მესამე მუხლი", "გარდაიცვალა 1902 წელს", "ქორწინება: სიმონ და მარიამ"]
SYNTH = {"count": 200, "validation": 20, "synth_draw": "same for every seed", "seed": 1, "package": "P-sample",
         "fonts": "groups.toml", "texts": "pool.txt", "handwriting": 0.85, "legacy_of_handwriting": 0.58}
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

@NOT_BUILT
def test_only_our_renderer(synth_setup):
    """synthetic: Our renderer and our fonts only"""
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


@NOT_BUILT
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

@NOT_BUILT
def test_one_font_per_line(synth_setup):
    """synthetic: One font per line"""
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


@NOT_BUILT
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

@NOT_BUILT
def test_synthetic_shares(synth_setup):
    """synthetic: 85 / 15 font groups"""
    from ghtr import trainset

    shares = _build(synth_setup).plan["synthetic"]["shares"]
    assert abs(shares["handwriting"] - 0.85) <= 0.01 and abs(shares["printed"] - 0.15) <= 0.01
    assert abs(shares["legacy_of_handwriting"] - 0.58) <= 0.02
    with pytest.raises(trainset.TrainSetError, match=r"synthetic shares: handwriting 70 % is not 85 % \(±1 point\)"):
        _build(synth_setup, synthetic={**SYNTH, "handwriting": 0.70})


# --- Every synthetic picture can be re-made ---------------------------------------------------------------------------

@NOT_BUILT
def test_render_is_reproducible(synth_setup):
    """synthetic: Every synthetic picture can be re-made"""
    from ghtr import render

    ts = _build(synth_setup)
    for row in ts.synthetic[:25] + ts.synthetic_validation[:5]:
        assert render.render(row["render"]) == ts.pictures[row["picture"]]
        assert set(row["render"]) >= {"renderer", "font", "font_sha256", "instance", "text", "seed", "companion"}


# --- The synthetic draw and synthetic validation ----------------------------------------------------------------------

@NOT_BUILT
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


@NOT_BUILT
def test_synth_validation_named(synth_setup):
    """training-set: Synthetic validation is a fixed, named draw"""
    first = _build(synth_setup, "v1")
    pool = synth_setup["data_root"] / "texts" / "pool.txt"
    pool.write_text("\n".join(reversed(POOL)) + "\n", encoding="utf-8")   # the same pool, reordered
    second = _build(synth_setup, "v2")
    named = first.plan["synthetic"]["validation"]
    assert named == second.plan["synthetic"]["validation"] and named["count"] == 20
    assert named["name"] == "P-sample/synthetic-validation"
    assert [r["render"] for r in first.synthetic_validation] == [r["render"] for r in second.synthetic_validation]
    assert not {r["id"] for r in first.synthetic} & {r["id"] for r in first.synthetic_validation}
