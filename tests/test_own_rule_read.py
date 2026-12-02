"""The own-rule read makes its pictures at read time (2026-12-02; tests first).

The own-rule read no longer needs the version to store the model's kind: like the official read, it makes each
non-frozen line's picture at read time from the version row's page and outline, at the model's own view kind and end
rule (an owner's fix with no ends, the owner-fix rounding; a cutter's cut by the training set's end rule). A frozen
line has no taller picture: it is read from its frozen plain crop, marked "frozen: plain only", and the read record
counts such lines (frozen_plain_only). The kind check refuses only what cannot be made (a model view no picture rule
makes); a T/2 version read own-rule by a V2/2 model is not refused. The official read is unchanged.
"""
import hashlib
import json

import pytest

from test_official_read_kinds import _lines, taller_model  # noqa: F401  (a V2/2 model; test_v1 at V2/2, test_v2 at T/2)
from test_old_test_build import NOW, _catalogue, _setup

OWN = pytest.mark.xfail(strict=True, reason="tests-first: own-rule read makes its pictures at read time (2026-12-02)")


@pytest.fixture
def v22_model_t2_version(sample_setup, tmp_path):
    """The sample card trained on V2/2 pictures (view V2/2) and a registered version stored at T/2 only (test_v1),
    holding a cutter-cut line (docT/p1/l01, no export_5), an owner fix (docU o1) and a frozen line (o2)."""
    from conftest import sync_exports

    from ghtr import cards, testset, train, trainset

    cfg, home = _setup(sample_setup, tmp_path)
    sync_exports(sample_setup["data_root"], home, ("export_4.json",))
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace('model = "tiny-sample"', 'model = "tiny-sample"\nview = "V2/2"', 1)
    path.write_text(text.replace("[sources]\n", '[sources]\nview = "made-up: the taller view"\n', 1), encoding="utf-8")
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home, picture_kind="T/2"))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    return {"cfg": cfg, "run": run, "reads": sample_setup["output_root"] / "reads", "tests_home": tests_home}


def _spy(monkeypatch):
    """The bytes each read row's picture is made from, by label."""
    from ghtr import loader

    seen, real = {}, loader.picture_of_bytes

    def spy(data, row):
        seen[row["label"]] = hashlib.sha256(data).hexdigest()
        return real(data, row)

    monkeypatch.setattr(loader, "picture_of_bytes", spy)
    return seen


@OWN
def test_the_own_rule_read_makes_each_picture_at_the_models_view(v22_model_t2_version, monkeypatch):
    """reading: Read the way the model trained

    test_v1 stores T/2 pictures; the model trained on V2/2. The own-rule read runs, and each non-frozen line's picture
    is made at V2/2 from the row's page and outline: the owner's fix with no ends, the cutter's cut by the training
    set's end rule."""
    from ghtr import oldtest, pictures, reading, testset

    m = v22_model_t2_version
    seen = _spy(monkeypatch)
    reading.read(m["cfg"], m["run"], "test_v1", m["reads"] / "own", read="own rule")
    rows = {r["label"]: r for r in testset.read_version(m["tests_home"], "test_v1")[0]}
    pages = m["cfg"].data_root / "pages"
    set_rule = reading.model_set_rule(m["cfg"], m["run"])
    cutter, owner = rows["docT/p1/l01"], rows["docU/p1/o1"]
    assert not reading.owner_cut(cutter) and reading.owner_cut(owner)                  # the plant holds
    want = {"docT/p1/l01": pictures.line_picture((pages / cutter["page"]).read_bytes(), cutter["outline"], "V2/2",
                                                 cutter.get("baseline"), ends_rule=set_rule),
            "docU/p1/o1": pictures.line_picture((pages / owner["page"]).read_bytes(), owner["outline"], "V2/2",
                                                owner.get("baseline"), owner_fix=True)}
    for label, data in want.items():
        assert seen[label] == hashlib.sha256(data).hexdigest(), label
    entry = next(e for e in oldtest.read_input(m["cfg"])[0] if e["label"] == "docU/p1/o2")
    assert seen["docU/p1/o2"] == hashlib.sha256(oldtest.read_crop(entry, oldtest.read_input(m["cfg"])[1])).hexdigest()
    reading.check_model_inputs(m["cfg"], m["reads"] / "own")


@OWN
def test_a_frozen_line_is_read_plain_only_and_counted(v22_model_t2_version):
    """reading: Read the way the model trained"""
    from ghtr import reading

    m = v22_model_t2_version
    record = reading.read(m["cfg"], m["run"], "test_v1", m["reads"] / "own", read="own rule")
    assert _lines(m["reads"] / "own")["docU/p1/o2"]["picture_rule"] == "frozen: plain only"
    assert record["frozen_plain_only"] == 1
    assert json.loads((m["reads"] / "own" / "read.json").read_text(encoding="utf-8"))["frozen_plain_only"] == 1


@OWN
def test_the_kind_check_refuses_only_what_cannot_be_made():
    """reading: Read the way the model trained"""
    from ghtr import reading

    for version_kind, view in (("T/2", "V2/2"), ("T/1", "V2/2"), ("V2/2", "T/2"), ("T/2", "T/1")):
        reading.check_kind("test_vX", version_kind, view, reading.OWN_RULE, "the model trained on")
    with pytest.raises(reading.ReadError, match=r"test_vX: the model trained on V3/1, a picture kind no picture rule "
                                                r"makes"):
        reading.check_kind("test_vX", "T/2", "V3/1", reading.OWN_RULE, "the model trained on")


def test_the_official_read_still_gives_the_stored_plain_pictures(taller_model, monkeypatch):  # noqa: F811
    """reading: Read the way the model trained

    (Kept as it is.) The official read of test_v2 (stored at T/2) by the V2/2 model gives each non-frozen line the
    version's stored picture."""
    from ghtr import reading, testset

    m = taller_model
    seen = _spy(monkeypatch)
    reading.read(m["cfg"], m["run"], "test_v2", m["reads"] / "official")
    tests_home = m["cfg"].records_root / "tests"
    for row in testset.read_version(tests_home, "test_v2")[0]:
        if row["cut"] != "frozen":
            stored = (tests_home / "test_v2" / row["picture"]).read_bytes()
            assert seen[row["label"]] == hashlib.sha256(stored).hexdigest(), row["label"]
