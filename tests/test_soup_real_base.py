"""A real soup's members share the base, not the LoRA initialisation (release 8, 2026-12-03; tests first).

Found on the server: `ghtr soup make soup-A-4 --members A-s1,A-s2,A-s3,A-s4` was refused, "members start from
different models: ...", because soups.member takes receipt["starting_model"]["sha256"], which for the real model is the
identity of the base AND the seed's LoRA initialisation (adapter.start_identity). A real soup is the concatenated
adapter, exactly the mean of the members' changes whatever their initialisations, so for the real model the members
must share the base (its sha256 as each member's saved model record states it, model.pt/model.json "base"), the
model, the character set and the processor; their starts may differ. The soup's record states the base and each
member's initialisation. Members on different bases are refused by name. The tiny model keeps the start rule
(tests/test_soups.py::test_soup_refuses_mismatched_members). The checks are tested on planted real-model-shaped runs
(no GPU): the averaging itself (real.save_soup) is stood in for.
"""
import json

import pytest

REAL_BASE = pytest.mark.xfail(strict=True,
                              reason="tests-first: a real soup's members share the base, not the LoRA init (2026-12-03)")

BASE_A, BASE_B = "a" * 64, "b" * 64


def _member(sample_setup, run, start, base_sha, seed):
    """A real-model-shaped training run under the output root's train folder, on the planted set "T1"."""
    from ghtr import models

    out = sample_setup["output_root"]
    folder = out / "train" / run
    (folder / "model.pt").mkdir(parents=True)
    (folder / "receipt.json").write_text(json.dumps({
        "trainset": "T1", "starting_model": {"kind": "made-up: the base with a seeded LoRA init", "sha256": start},
        "recipe": {"model": models.REAL, "seed": seed}, "charset": "made-up charset",
        "processor": {"line_height": 64}}), encoding="utf-8")
    (folder / "result.json").write_text(json.dumps({"model_sha256": f"{run:0<64}"[:64]}), encoding="utf-8")
    (folder / "model.pt" / "model.json").write_text(json.dumps({
        "model": models.REAL, "seed": seed, "base": {"name": "made-up-base", "sha256": base_sha}, "settings": {}}),
        encoding="utf-8")
    plan = out / "trainsets" / "T1" / "plan.json"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(json.dumps({"picture_kind": "V2/2", "picture_rule": None}), encoding="utf-8")
    return folder


def _stand_in_average(monkeypatch):
    """real.save_soup stood in for: the checks are what is tested here, not the concatenated adapter."""
    from ghtr import real

    def save_soup(path, members):
        path.mkdir(parents=True, exist_ok=True)
        (path / "stand-in").write_text(json.dumps([str(m) for m in members]), encoding="utf-8")
        return "f" * 64

    monkeypatch.setattr(real, "save_soup", save_soup)


@REAL_BASE
def test_real_members_with_different_inits_on_one_base_make_a_soup(sample_setup, monkeypatch):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    _stand_in_average(monkeypatch)
    first = _member(sample_setup, "A-s1", "1" * 64, BASE_A, 1)
    second = _member(sample_setup, "A-s2", "2" * 64, BASE_A, 2)
    record = soups.make(cfg, "soup-A", [first, second])
    assert record["base_sha256"] == BASE_A
    assert [(m["run"], m["init"]) for m in record["members"]] == [("A-s1", "1" * 64), ("A-s2", "2" * 64)]
    assert record["view"] == "V2/2"


@REAL_BASE
def test_real_members_on_different_bases_are_refused_by_name(sample_setup, monkeypatch):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    _stand_in_average(monkeypatch)
    first = _member(sample_setup, "A-s1", "1" * 64, BASE_A, 1)
    second = _member(sample_setup, "B-s1", "2" * 64, BASE_B, 1)
    with pytest.raises(soups.SoupError, match=r"members train on different bases: A-s1 \(base aaaaaaaaaaaa\), "
                                              r"B-s1 \(base bbbbbbbbbbbb\)"):
        soups.make(cfg, "soup-AB", [first, second])
    assert not (sample_setup["output_root"] / "soups" / "soup-AB").exists()
