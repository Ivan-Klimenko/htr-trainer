"""reading: the official read is the test as labelled (T1b of card A, rewritten 2026-12-01 after the owner's test rule:
"it should be tested as is"; "yes ... It's exactly want I wanted to say"; tests first).

The official read makes every scored line's picture from its cut exactly as saved, nothing added (no end padding, no
extra height; a frozen line from its frozen crop), whatever the model trained on: "as labelled". A read by the model's
own picture rule (its training set's end rule, the taller picture) is a second, named read in its own record, never
official; the scorer's official door accepts only as-labelled reads.
"""
import pytest

from test_old_test_build import NOW, _catalogue, _setup



def _version(sample_setup, tmp_path):
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    return cfg, cat, version


@pytest.mark.parametrize("set_rule", [None, "1 body"])
def test_the_official_picture_is_the_cut_as_saved_whatever_the_model(sample_setup, tmp_path, set_rule):
    """reading: Read the way the model trained"""
    from ghtr import oldtest, pictures, reading

    cfg, cat, version = _version(sample_setup, tmp_path)
    rows = {r["label"]: r for r in version.lines}
    pages = sample_setup["data_root"] / "pages"
    for label in ["docU/p1/o1"] + [r["label"] for r in version.lines if r["label"].startswith("docT/")][:1]:
        row = rows[label]                                            # an owner fix, and a cutter's cut
        got, rule = reading.official_picture(cfg, version.record, row)
        kind = version.record["picture_kind"]                       # corrected: the version's own plain kind
        want = pictures.line_picture((pages / row["page"]).read_bytes(), row["outline"], kind, row.get("baseline"),
                                     owner_fix=True)                 # the cut as saved: no ends, no extra height
        assert got == want and rule == "as labelled: the cut as saved"
    entry = next(e for e in oldtest.read_input(cfg)[0] if e["label"] == "docU/p1/o2")
    got, rule = reading.official_picture(cfg, version.record, rows["docU/p1/o2"])
    assert got == oldtest.read_crop(entry, oldtest.read_input(cfg)[1]) and rule == "as labelled: frozen"
    own, own_rule = reading.own_rule_picture(cfg, version.record, rows["docU/p1/o1"], set_rule)
    assert own_rule == "owner fix: none"                            # the second read keeps the earlier rule


@pytest.fixture
def trained_on_docu(sample_setup, tmp_path):
    """The sample card trained on the tiny model; the current version holds an owner-fix line (docU o1), a frozen line
    (o2) and the sample's cutter lines."""
    from ghtr import cards, testset, train, trainset

    from conftest import sync_exports

    cfg, home = _setup(sample_setup, tmp_path)
    sync_exports(sample_setup["data_root"], home, ("export_4.json",))      # corrected: validation rows for the trainer
    sync_exports(sample_setup["data_root"], home, ("export_5.json",))      # corrected 2026-12-01: the test line is an owner cut, as in the real test
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home, picture_kind="T/1"))  # corrected 2026-12-02: a version made in T/1 on purpose (the build's default is now T/2)
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    return {"cfg": cfg, "run": run, "reads": sample_setup["output_root"] / "reads"}


def test_the_official_read_is_as_labelled_and_the_own_rule_read_is_named_and_refused_officially(trained_on_docu):
    """reading: Read the way the model trained"""
    import json

    from ghtr import reading, scoring

    cfg, run, reads = trained_on_docu["cfg"], trained_on_docu["run"], trained_on_docu["reads"]
    record = reading.read(cfg, run, "current", reads / "official")
    lines = {r["label"]: r for r in map(json.loads, (reads / "official" / "reads.jsonl").read_text(encoding="utf-8").splitlines())}
    assert lines["docU/p1/o1"]["picture_rule"] == "as labelled: the cut as saved"
    assert lines["docU/p1/o2"]["picture_rule"] == "as labelled: frozen"
    assert {r["picture_rule"] for k, r in lines.items() if k.startswith("docT/")} == {"as labelled: the cut as saved"}
    assert record["official"] is True and record["read"] == "as labelled"
    own = reading.read(cfg, run, "current", reads / "own", read="own rule")
    assert own["official"] is False and own["read"] == "own rule"
    assert own["score_name"] == "with the model's own picture rule (not the test as labelled)"
    scoring.readout(cfg, {"m": [reads / "official"]}, "s1")             # the official door accepts it
    with pytest.raises(scoring.ScoreError, match="not official: the official score reads the test as labelled"):
        scoring.readout(cfg, {"m": [reads / "own"]}, "s2")



def test_the_official_read_refuses_a_scored_line_without_a_labelled_cut(sample_setup, tmp_path):
    """reading: Read the way the model trained

    The refusal test's own planted version: the shared sample as it is (exports 1-4, no export_5), whose headline
    line docT/p1/l01 sits on the layout's cut. "As labelled" exists only for an owner's cut or a frozen crop; the
    official read refuses the line by name (research, 2026-12-01); the line can be scored only under a separate,
    named score."""
    from conftest import sync_exports

    from ghtr import cards, reading, testset, train, trainset

    cfg, home = _setup(sample_setup, tmp_path)
    sync_exports(sample_setup["data_root"], home, ("export_4.json",))
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    with pytest.raises(reading.ReadError, match=r"docT/p1/l01: no labelled cut: not part of the as-labelled score"):
        reading.read(cfg, run, "current", sample_setup["output_root"] / "reads" / "official")
    assert not (sample_setup["output_root"] / "reads" / "official" / "reads.jsonl").exists()
