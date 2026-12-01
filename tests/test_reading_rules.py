"""reading: reading follows training (T1b of card A; agreed with the research session, 2026-12-01; tests first).

A read makes each test line's picture at read time from the version's page and outline: a cutter's cut by the end
rule of the model's training set, an owner's fix without ends and with the old fix script's rounding whatever the model
(what the old test read; FC1b's training anomaly on its owner-fixed lines never leaks into how the test is read), a
frozen line as frozen. The read record states the rule per line; another rule only when asked for explicitly, marked,
never official.
"""
import pytest

from test_old_test_build import NOW, _catalogue, _setup

rr = pytest.mark.xfail(strict=True, reason="tests-first: reading follows training (T1b, 2026-12-01)")


def _version(sample_setup, tmp_path):
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    return cfg, cat, version


@rr
@pytest.mark.parametrize("set_rule", [None, "5 % of the width", "1 body"])
def test_a_read_makes_each_lines_picture_by_the_models_rule(sample_setup, tmp_path, set_rule):
    """reading: Read the way the model trained"""
    from ghtr import oldtest, pictures, reading

    cfg, cat, version = _version(sample_setup, tmp_path)
    rows = {r["label"]: r for r in version.rows}
    pages = sample_setup["data_root"] / "pages"
    o1 = rows["docU/p1/o1"]                                               # an owner fix
    got, rule = reading.picture_for(cfg, version, o1, set_rule)
    page = (pages / o1["page"]).read_bytes()
    assert got == pictures.line_picture(page, o1["outline"], version.record["picture_kind"], owner_fix=True)
    assert rule == "owner fix: none"                                      # whatever the model, FC1b included
    o2 = rows["docU/p1/o2"]                                               # frozen
    got, rule = reading.picture_for(cfg, version, o2, set_rule)
    entry = next(e for e in oldtest.read_input(cfg)[0] if e["label"] == "docU/p1/o2")
    assert got == oldtest.read_crop(entry, oldtest.read_input(cfg)[1]) and rule == "frozen"
    cutter = next(r for r in version.rows if r["label"].startswith("docT/"))
    got, rule = reading.picture_for(cfg, version, cutter, set_rule)
    want = pictures.line_picture((pages / cutter["page"]).read_bytes(), cutter["outline"],
                                 version.record["picture_kind"], cutter.get("baseline"), ends_rule=set_rule)
    assert got == want and rule == (set_rule or "5 % of the width")


@rr
@pytest.mark.parametrize("model_rule, requested, official", [
    ("1 body", None, True), ("1 body", "1 body", True), ("1 body", "5 % of the width", False),
    (None, None, True), (None, "1 body", False)])
def test_a_read_by_another_rule_is_asked_for_marked_and_never_official(model_rule, requested, official):
    """reading: Read the way the model trained"""
    from ghtr import reading

    got = reading.rule_record(model_rule, requested)
    assert got["official"] is official
    assert got["model_picture_ends"] == (model_rule or "5 % of the width")
    assert got["read_picture_ends"] == (requested or model_rule or "5 % of the width")
    if not official:
        assert got["why_not_official"] == "read with an end rule other than the model's training set's"



@pytest.fixture
def trained_on_docu(sample_setup, tmp_path):
    """The sample card trained on the tiny model; the current version holds an owner-fix line (docU o1), a frozen line
    (o2) and the sample's cutter lines."""
    from ghtr import cards, testset, train, trainset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    return {"cfg": cfg, "run": run, "reads": sample_setup["output_root"] / "reads"}


@rr
def test_a_read_writes_the_rule_per_line_and_another_rule_is_refused_by_the_official_door(trained_on_docu):
    """reading: Read the way the model trained"""
    import json

    from ghtr import reading, scoring

    cfg, run, reads = trained_on_docu["cfg"], trained_on_docu["run"], trained_on_docu["reads"]
    record = reading.read(cfg, run, "current", reads / "own")
    lines = {r["label"]: r for r in map(json.loads, (reads / "own" / "reads.jsonl").read_text(encoding="utf-8").splitlines())}
    assert lines["docU/p1/o1"]["picture_rule"] == "owner fix: none"
    assert lines["docU/p1/o2"]["picture_rule"] == "frozen"
    assert {r["picture_rule"] for k, r in lines.items() if k.startswith("docT/")} == {"5 % of the width"}
    assert record["official"] is True
    other = reading.read(cfg, run, "current", reads / "other", picture_ends="1 body")
    assert other["official"] is False and other["read_picture_ends"] == "1 body"
    with pytest.raises(scoring.ScoreError, match="not official: read with an end rule other than the model's training set's"):
        scoring.readout(cfg, {"m": [reads / "other"]}, "s1")
