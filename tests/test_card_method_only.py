"""The card's label method only (release 2, 2026-12-03): what must stay as it is.

The guarded-line rule (a machine line with no reading of the card's label method is out, never falling back to another
method's base label; its pin is tests/test_labels_register.py, the GUARDED mark) must leave a card naming p2f/1 with the
rows it builds today. "Today" is captured without a stored file: the same set is built twice, once by the package and
once with today's two functions (machine_rows.readings and machine_rows.machine_outcome, copied here as they stand at
v0.2.40) planted where the set build reads them (trainset's own names), and every row must be equal: id, label, text,
mask, doubt, label source, method, weight, cut and picture hash, and the machine accounting.

The sample is shaped like the real C0007 set: training lines with p2f/1 base labels, and a validation line whose only
reading is a p2f-val/1 base label (the old run's validation lines came in as their own method; C0007-train's 380
validation rows are all p2f-val/1). Today a p2f/1 card takes that validation line by falling back to the p2f-val/1 base
label; this pin keeps it so.
"""
import hashlib
import json

import pytest

from test_machine_import import MIX, _import, _rebuild, _setup
from test_word_rule_language_lexicon import g


def today_readings(line, method):
    """machine_rows.readings at v0.2.40."""
    return [m for m in line["machine"] if (m["method"] == method or m["kind"] == "base") and not m.get("owner_row")] \
        if method else []


def today_outcome(line, method, role=None, validation_method=None):
    """machine_rows.machine_outcome at v0.2.40 (corrected 2026-12-03: it takes the role and the validation method the
    set build now passes, and ignores them, as v0.2.40 did; before: (line, method))."""
    from ghtr import script

    if line["text"] is not None or line["starting_text"] is not None:
        return None, "owner text first"
    arbiter = [m for m in today_readings(line, method) if m["method"] == method and m["kind"] == "arbiter"]
    chosen = arbiter[-1] if arbiter else [m for m in today_readings(line, method) if m["kind"] == "base"][-1]
    if chosen["cut"] != line["current_cut"]:
        return None, "machine label on another cut"
    if chosen["kind"] == "arbiter" and chosen["weak"]:
        return None, f"weak agreement (below {chosen['threshold']})"
    if chosen["kind"] == "base" and chosen.get("guard") != "kept":
        return None, "base label not kept by its guard"
    if script.script_of(chosen["text"]) not in ("Georgian", "none"):
        return None, f"main model is Georgian only: {script.script_of(chosen['text'])}"
    return chosen, None


@pytest.fixture
def p2f_with_validation(sample_setup, tmp_path, capsys):
    """p2f/1 base labels on the training lines (the machine-import sample) and a p2f-val/1 base label on a
    validation line without the owner's text (docV/p1/l03, added to docV's layout), imported as its own method; the
    catalogue rebuilt with both."""
    from ghtr.cli import main

    layout = sample_setup["data_root"] / "layout" / "docV" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["lines"]["l03"] = [30, 250, 610, 300]
    layout.write_text(json.dumps(data), encoding="utf-8")
    mix = MIX + [{"stem": "rp__docV__p1__l03", "text": g("SemoWmeba"), "mask_spans": [[0, 2]]}]
    s = _setup(sample_setup, tmp_path, mix=mix)
    assert _import(s)[0] == 0
    folder = s["data_root"] / "import"
    ids = "rp__docV__p1__l03\n"
    (folder / "p2f_val_ids.txt").write_text(ids, encoding="utf-8")
    toml = folder / "import.toml"
    toml.write_text(toml.read_text(encoding="utf-8") + '\n[files.p2f_val_ids]\npath = "p2f_val_ids.txt"\n'
                    f'sha256 = "{hashlib.sha256(ids.encode()).hexdigest()}"\ncopied_from = "made-up"\n'
                    'copied_at = "2026-01-09T08:00:00Z"\n', encoding="utf-8")
    code = main(["import", "machine-labels", "val1", "--catalogue", str(s["run"]), "--made-before",
                 "2026-01-08T00:00:00Z", "--owner-words", "w1", "--lines", "p2f_mix", "--only", "p2f_val_ids",
                 "--method", "p2f-val/1", "--file", "p2f_val_1.jsonl", "--roles", "validation",
                 "--config", str(s["config"])])
    assert code == 0, capsys.readouterr().out
    return {**s, "cat": _rebuild(s)}


def _build(s):
    from ghtr import cards, trainset

    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "p2f/1", "arbiter_masks": True,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    return trainset.build(s["cfg"], s["cat"], card.trainset, params, s["now"])


FIELDS = ("id", "label", "text", "mask", "doubt", "label_source", "method", "weight", "weight_name", "cut",
          "picture_sha256")


def _rows(ts):
    return [tuple(json.dumps(r.get(k), ensure_ascii=False, sort_keys=True) for k in FIELDS)
            for r in sorted(ts.rows + ts.validation, key=lambda r: r["id"])]


def test_a_p2f_card_builds_the_rows_it_builds_today(p2f_with_validation, monkeypatch):
    """labels: Order of truth for a training label"""
    from ghtr import trainset

    s = p2f_with_validation
    now = _build(s)
    monkeypatch.setattr(trainset, "readings", today_readings)
    monkeypatch.setattr(trainset, "machine_outcome", today_outcome)
    before = _build(s)
    assert _rows(now) == _rows(before)
    assert sorted(now.machine_out, key=lambda x: x["id"]) == sorted(before.machine_out, key=lambda x: x["id"])
    assert now.plan["machine"] == before.plan["machine"]
    sources = {r["label"]: (r["label_source"], r.get("method")) for r in now.rows + now.validation}
    assert sources["docB/p1/l02"] == ("base", "p2f/1") and sources["docB/p1/l03"] == ("base", "p2f/1")
    assert sources["docV/p1/l03"] == ("base", "p2f-val/1")           # the validation line, by its own method


def test_the_plan_states_the_validation_labels_method(p2f_with_validation):
    """training-set: The plan is what the trainer reads

    Added 2026-12-03 (research): the plan says in one line which method labelled the validation rows, and that the
    card's method did not relabel them."""
    ts = _build(p2f_with_validation)
    assert ts.plan["machine"]["validation_labels"] == "p2f-val/1, not relabelled"
