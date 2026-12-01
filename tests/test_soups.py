"""soups: An average of models is the exact mean of their changes; Candidates fixed before any read; Better only
against each of the top three. reading: Read the way the model trained (an averaged model's view).

`soups.make(cfg, name, members)` averages trained runs (training run names) into a soup run under the output root:
the shared start plus the mean of each member's change from it (the exact mean of their weights when they share a
start), with its members, their model hashes, the start identity and the picture view in soup.json. A soup round is
fixed in a records file before any candidate is read (`soups.fix_round`); every read-out of a candidate states N,
the distinct candidates tried on the same test lines, and says so when a candidate came late. `soups.call` makes the
"better" call only when the paired document interval against each of the top three excludes 0.
"""
import json

import pytest

from test_train import _run, _variant, ready  # noqa: F401  (the trained sample, built and approved)




def _state(path):
    import torch

    return torch.load(path, weights_only=True)["state"]


# --- The exact mean ---------------------------------------------------------------------------------------------------

def test_soup_is_mean_of_changes(ready):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups

    first = _run(ready, "run_a")
    _variant(ready, ("steps = 20", "steps = 15"), ("checkpoints = [10, 20]", "checkpoints = [10, 15]"))
    second = _run(ready, "run_b")
    record = soups.make(ready["cfg"], "soup1", [ready["tmp"] / "run_a", ready["tmp"] / "run_b"])
    a, b = _state(ready["tmp"] / "run_a" / "model.pt"), _state(ready["tmp"] / "run_b" / "model.pt")
    soup = _state(record["folder"] / "model.pt")
    for name, tensor in soup.items():
        assert (tensor - (a[name] + b[name]) / 2).abs().max().item() < 1e-6, name
    assert [m["model_sha256"] for m in record["members"]] == [first["model_sha256"], second["model_sha256"]]
    assert record["method"] == "the shared start plus the mean of the members' changes from it"
    saved = json.loads((record["folder"] / "soup.json").read_text(encoding="utf-8"))
    assert saved["members"] == record["members"] and saved["view"] == "T/1"


def test_soup_refuses_mismatched_members(ready):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups

    _run(ready, "run_a")
    _variant(ready, ("seed = 1", "seed = 2"))                               # another start: random init from seed 2
    _run(ready, "run_b")
    with pytest.raises(soups.SoupError, match=r"members start from different models: run_a \(start [0-9a-f]{12}\), "
                                              r"run_b \(start [0-9a-f]{12}\)"):
        soups.make(ready["cfg"], "soup1", [ready["tmp"] / "run_a", ready["tmp"] / "run_b"])


def test_averaged_model_view_from_its_members():
    """reading: Read the way the model trained"""
    from ghtr import soups

    assert soups.view_of(["T/1", "T/1"]) == "T/1"                          # same-view members: automatic
    with pytest.raises(soups.SoupError, match=r"members trained on different pictures: T/1, V2/1; the round states "
                                              r"the view"):
        soups.view_of(["T/1", "V2/1"])                                     # no rule decides a mixed soup's view
    assert soups.view_of(["T/1", "V2/1"], stated={"view": "V2/1", "why": "made-up reason for the test"}) == "V2/1"


# --- A round is fixed before any read ---------------------------------------------------------------------------------

def test_soup_round_fixed_before_reads(ready):
    """soups: Candidates fixed before any read"""
    from ghtr import soups

    cfg = ready["cfg"]
    soups.fix_round(cfg, "R1", "test_v1", [{"name": "A", "members": ["run_a", "run_b"], "prediction": "level"},
                                           {"name": "B", "members": ["run_a"], "prediction": "worse by 1"}])
    with pytest.raises(soups.SoupError, match=r"round R1 is fixed; a round is written once"):
        soups.fix_round(cfg, "R1", "test_v1", [])
    note = soups.read_note(cfg, "R1", "A")
    assert (note["n"], note["late"]) == (2, False)
    assert note["warning"] == "the best of 2 candidates reads lower on fresh lines"
    assert note["count_says"] == ("of 2 candidates in this project; earlier choices on these lines not yet "
                                  "imported")                              # the registry's history comes with (c)
    late = soups.read_note(cfg, "R1", "C")                                  # not in the round when it was fixed
    assert (late["n"], late["late"]) == (3, True)
    assert soups.read_note(cfg, "R1", "A")["n"] == 3                        # every later read-out counts C too


# --- The call: better than each of the top three ----------------------------------------------------------------------

def _rows(scores):
    """Made-up reads: one line per (document, correct?) pair, set "headline"."""
    rows = []
    for i, (doc, right) in enumerate(scores):
        rows.append({"id": f"l{i}", "doc": doc, "set": "headline", "text": "აბგდევ", "read": "აბგდევ" if right else
                     "აბგდეზ"})
    return rows


def _model(right_share, docs=20, per_doc=10, seed=0):
    import random

    rng = random.Random(seed)
    return _rows([(f"d{d}", rng.random() < right_share) for d in range(docs) for _ in range(per_doc)])


def test_soup_call_rule():
    """soups: Better only against each of the top three"""
    from ghtr import soups

    top = {"m1": [_model(0.6, seed=1)], "m2": [_model(0.6, seed=2)], "m3": [_model(0.6, seed=3)]}
    clear = soups.call([_model(0.98, seed=4)], top)
    assert clear["call"] == "better" and set(clear["against"]) == {"m1", "m2", "m3"}
    close = soups.call([_model(0.6, seed=1)], top)                         # the same as m1: an interval across 0
    assert close["call"] == "level"
    mixed = soups.call([_model(0.98, seed=4)], {**top, "m3": [_model(0.98, seed=4)]})
    assert mixed["call"] == "level" and mixed["against"]["m3"]["verdict"] == "no difference shown"


def test_veto_set_never_chooses_when_wide():
    """soups: Better only against each of the top three"""
    from ghtr import soups

    top = {"m1": [_model(0.6, seed=1)], "m2": [_model(0.6, seed=2)], "m3": [_model(0.6, seed=3)]}
    veto = {"candidate": [_model(0.9, docs=3, per_doc=2, seed=5)], "best": [_model(0.6, docs=3, per_doc=2, seed=6)]}
    out = soups.call([_model(0.6, seed=1)], top, veto=veto)
    assert out["call"] == "level"                                           # better on the veto set gains nothing
    assert out["veto"]["used_to_choose"] is False
    assert "wider than the differences it would decide" in out["veto"]["why"]


def test_veto_set_vetoes():
    """soups: Better only against each of the top three"""
    from ghtr import soups

    top = {"m1": [_model(0.6, seed=1)], "m2": [_model(0.6, seed=2)], "m3": [_model(0.6, seed=3)]}
    veto = {"candidate": [_model(0.2, docs=12, per_doc=8, seed=7)], "best": [_model(0.95, docs=12, per_doc=8, seed=8)]}
    out = soups.call([_model(0.98, seed=4)], top, veto=veto)
    assert out["call"] == "better, vetoed" and out["best"] is False         # never becomes the best model
    assert set(out["veto"]) == {"verdict", "lines", "used_to_choose", "why"}  # its verdict and count, never its lines
    assert out["veto"]["verdict"] == "worse" and out["veto"]["lines"] == 96
    assert "l0" not in json.dumps(out["veto"])


# --- Reading a soup ---------------------------------------------------------------------------------------------------

def _soup(ready):
    from ghtr import soups

    _run(ready, "run_a")
    _variant(ready, ("steps = 20", "steps = 15"), ("checkpoints = [10, 20]", "checkpoints = [10, 15]"))
    _run(ready, "run_b")
    return soups.make(ready["cfg"], "soup1", [ready["tmp"] / "run_a", ready["tmp"] / "run_b"])


def test_read_a_soup(ready):
    """reading: Read the way the model trained"""
    from ghtr import reading

    soup = _soup(ready)
    record = reading.read(ready["cfg"], soup["folder"], "current", ready["tmp"] / "soup_read")
    assert (record["view"], record["model_sha256"]) == ("T/1", soup["model_sha256"])
    assert record["soup"] == {"name": "soup1", "members": ["run_a", "run_b"], "view_from": "its members"}
    assert reading.check_read_file(ready["tmp"] / "soup_read")["view"] == "T/1"


def test_soup_reads_in_its_own_view_only(ready):
    """reading: Read the way the model trained"""
    from ghtr import reading

    soup = _soup(ready)
    path = soup["folder"] / "soup.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["view"] = "V2/1"                                                   # a soup read in another view
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(reading.ReadError, match=r"test_v1 has pictures of kind T/1; the soup reads in V2/1"):
        reading.read(ready["cfg"], soup["folder"], "current", ready["tmp"] / "soup_read", read="own rule")
    # corrected 2026-12-01: the kind check binds only the own-rule read; the official read is as labelled (plain)
    # whatever the soup's view
    reading.read(ready["cfg"], soup["folder"], "current", ready["tmp"] / "soup_official")


def test_soup_read_out_names_its_members(ready):
    """reading: Read the way the model trained"""
    from ghtr import reading, scoring

    soup = _soup(ready)
    reading.read(ready["cfg"], soup["folder"], "current", ready["tmp"] / "soup_read")
    out = scoring.readout(ready["cfg"], {"soup": [ready["tmp"] / "soup_read"]}, "soup-readout")
    assert "soup is the soup soup1 of run_a, run_b, view T/1 (from its members)" in out["text"]
