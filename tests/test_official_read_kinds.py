"""The official read whatever the model's view, and research's follow-ups of 2026-12-01 (tests first, for 0.2.23).

- The official picture is the PLAIN picture of the cut as saved, whatever kind the version stores: a V2/n version's
  line is read officially from its T/n picture (no ends, no extra height); the version-kind-equals-view check binds
  only the own-rule read (a V2-trained model such as FC1b is read officially from plain pictures, the mismatch stated
  on its card).
- A row outside the headline on a cutter's cut is read as "cutter cut as saved (no labelled cut)", never "as
  labelled", and the read record counts such rows per set.
- A listed card that names picture_ends has left the legacy behaviour and must name its view.
- A soup's own rule is its members' rule when they agree; an own-rule read of a soup whose members differ is refused.
"""
import pytest

from test_old_test_build import NOW, _catalogue, _setup

k = pytest.mark.xfail(strict=True, reason="tests-first: official read kinds and follow-ups (0.2.23)")


def _version(sample_setup, tmp_path):
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    return cfg, testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")


@k
@pytest.mark.parametrize("stored, plain", [("T/1", "T/1"), ("T/2", "T/2"), ("V2/1", "T/1"), ("V2/2", "T/2")])
def test_the_official_picture_is_plain_whatever_kind_the_version_stores(sample_setup, tmp_path, stored, plain):
    """reading: Read the way the model trained"""
    from ghtr import pictures, reading

    cfg, version = _version(sample_setup, tmp_path)
    row = next(r for r in version.lines if r["label"] == "docU/p1/o1")            # an owner's fix
    record = {**version.record, "picture_kind": stored}
    got, rule = reading.official_picture(cfg, record, row)
    page = (sample_setup["data_root"] / "pages" / row["page"]).read_bytes()
    assert reading.plain_kind(stored) == plain
    assert got == pictures.line_picture(page, row["outline"], plain, row.get("baseline"), owner_fix=True)
    assert rule == "as labelled: the cut as saved"


@k
@pytest.mark.parametrize("version_kind, view, read, refused", [
    ("V2/2", "V2/2", "as labelled", False), ("T/2", "V2/2", "as labelled", False), ("V2/2", "T/2", "as labelled", False),
    ("V2/2", "V2/2", "own rule", False), ("T/2", "V2/2", "own rule", True)])
def test_the_kind_check_binds_only_the_own_rule_read(version_kind, view, read, refused):
    """reading: Read the way the model trained"""
    from ghtr import reading

    if refused:
        with pytest.raises(reading.ReadError, match=r"test_vX has pictures of kind T/2; the model trained on V2/2"):
            reading.check_kind("test_vX", version_kind, view, read, "the model trained on")
    else:
        reading.check_kind("test_vX", version_kind, view, read, "the model trained on")


@k
def test_a_row_outside_the_headline_on_a_cutters_cut_is_never_called_as_labelled(sample_setup, tmp_path):
    """reading: Read the way the model trained"""
    from ghtr import reading

    cfg, version = _version(sample_setup, tmp_path)
    cutter = next(r for r in version.lines if r["label"].startswith("docT/"))         # the layout's cut
    old_style = {**cutter, "set": "old-style"}
    _, rule = reading.official_picture(cfg, version.record, old_style)
    assert rule == "cutter cut as saved (no labelled cut)"
    reading.check_labelled([old_style])                                                # not refused: not headline
    assert reading.no_labelled_cut([old_style, {**cutter, "set": "foreign"}]) == {"foreign": 1, "old-style": 1}


@k
def test_a_listed_card_naming_its_end_rule_must_name_its_view(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards
    from ghtr.config import load

    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\n', 1)
    path.write_text(text.replace("[sources]\n", '[sources]\npicture_ends = "made-up"\n', 1), encoding="utf-8")
    with pytest.raises(cards.CardError, match=r"C0001: names picture_ends, so it is not legacy: name the picture kind "
                                              r"\(view\)"):
        cards.load(load(sample_setup["config"]), "C0001")


@k
@pytest.mark.parametrize("member_rules, want", [(["1 body", "1 body"], "1 body"), ([None, None], None),
                                                (["1 body", None], "refused")])
def test_a_soups_own_rule_is_its_members_rule(member_rules, want):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import reading

    if want == "refused":
        with pytest.raises(reading.ReadError, match=r"soup S: its members trained with different end rules "
                                                    r"\(1 body; 5 % of the width\); an own-rule read needs one"):
            reading.soup_rule("S", member_rules)
    else:
        assert reading.soup_rule("S", member_rules) == want


# --- research 2026-12-01: the real case end to end on the tiny model (a V2/2-trained model, versions at V2/2 and T/2) --

@pytest.fixture
def taller_model(sample_setup, tmp_path):
    """The sample card trained on V2/2 pictures (view V2/2); test_v1 stored at V2/2, then test_v2 at T/2, both holding
    an owner-fix line (docU o1), a frozen line (o2) and the sample's test line on the owner's cut (export_5)."""
    from conftest import sync_exports

    from ghtr import cards, testset, train, trainset

    cfg, home = _setup(sample_setup, tmp_path)
    sync_exports(sample_setup["data_root"], home, ("export_4.json", "export_5.json"))
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace('model = "tiny-sample"', 'model = "tiny-sample"\nview = "V2/2"', 1)
    path.write_text(text.replace("[sources]\n", '[sources]\nview = "made-up: the taller view"\n', 1), encoding="utf-8")
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home, picture_kind="V2/2"))      # test_v1
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home, picture_kind="T/2"))       # test_v2
    return {"cfg": cfg, "run": run, "reads": sample_setup["output_root"] / "reads"}


def _lines(folder):
    import json

    return {r["label"]: r for r in map(json.loads, (folder / "reads.jsonl").read_text(encoding="utf-8").splitlines())}


@k
def test_a_taller_trained_model_is_read_officially_as_labelled_on_either_kind(taller_model):
    """reading: Read the way the model trained"""
    from ghtr import reading, scoring

    cfg, run, reads = taller_model["cfg"], taller_model["run"], taller_model["reads"]
    a = reading.read(cfg, run, "test_v1", reads / "on_v2_kind")                     # stored at V2/2
    b = reading.read(cfg, run, "test_v2", reads / "on_t_kind")                      # stored at T/2
    assert a["view"] == b["view"] == "V2/2" and a["official"] and b["official"]
    la, lb = _lines(reads / "on_v2_kind"), _lines(reads / "on_t_kind")
    assert set(la) == set(lb) and {"docU/p1/o1", "docU/p1/o2"} <= set(la)
    for label in la:                                                                # the same plain picture given
        assert la[label]["model_input_sha256"] == lb[label]["model_input_sha256"], label
        assert la[label]["picture_rule"].startswith("as labelled"), label
    scoring.readout(cfg, {"m": [reads / "on_v2_kind"]}, "s1", test_version="test_v1")
    scoring.readout(cfg, {"m": [reads / "on_t_kind"]}, "s2", test_version="test_v2")


@k
def test_the_own_rule_read_of_a_taller_trained_model_needs_its_kind(taller_model):
    """reading: Read the way the model trained"""
    from ghtr import reading

    cfg, run, reads = taller_model["cfg"], taller_model["run"], taller_model["reads"]
    with pytest.raises(reading.ReadError, match=r"test_v2 has pictures of kind T/2; the model trained on V2/2"):
        reading.read(cfg, run, "test_v2", reads / "own_on_t", read="own rule")
    own = reading.read(cfg, run, "test_v1", reads / "own_on_v2", read="own rule")
    reading.read(cfg, run, "test_v1", reads / "official_on_v2")
    assert own["official"] is False
    o1_own, o1_official = _lines(reads / "own_on_v2")["docU/p1/o1"], _lines(reads / "official_on_v2")["docU/p1/o1"]
    assert o1_own["picture_rule"] == "owner fix: none"
    assert o1_own["model_input_sha256"] != o1_official["model_input_sha256"]       # the taller picture, not the plain


@k
def test_the_rehearsals_reading_link_reads_a_taller_trained_model_officially(sample_setup, capsys):
    """rehearsal: One rehearsal command, two levels

    The level-1 rehearsal's model is no longer plain-on-plain only: its reading link reads a model trained on V2/2
    pictures officially, from a version stored at T/2."""
    import json

    from ghtr.cli import main

    main(["rehearse", "--config", str(sample_setup["config"])])
    capsys.readouterr()
    records = [json.loads(p.read_text(encoding="utf-8"))
               for p in (sample_setup["output_root"] / "rehearse").rglob("read.json")]
    trained = [r for r in records if not r.get("soup")]
    assert trained and all((r["view"], r["picture_kind"], r["official"]) == ("V2/2", "T/2", True) for r in trained)
