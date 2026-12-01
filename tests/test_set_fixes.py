"""training-set: The plan is what the trainer reads (the dry run of 2026-12-01, second pass).

- The roles that train, validate and test are one list in the split module; the set reads it (teacher training trains;
  a new training-class role added to that list enters the set without touching the builder).
- On a page holding an unplaced owner text, a line carrying a placed person's text trains on it; a line without one is
  held out.
- The set counts the entered machine rows whose reading carries doubt and stops when the masked rows differ from it.
- The machine-labels import takes a named lines file, an optional list of the ids to use, a method and a role class
  (validation), so the old run's validation lines come in as their own method.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

fixes = pytest.mark.xfail(strict=True, reason="tests-first: the set's second dry-run fixes (0.2.16)")
NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _build(sample_setup, tmp_path, extra_inputs=(), split_rows=""):
    from ghtr import catalogue
    from ghtr.config import load

    text = sample_setup["config"].read_text(encoding="utf-8")
    for name in extra_inputs:
        text = text.replace("[inputs]\n", f'[inputs]\n"{name}" = ["read", "list"]\n')
    sample_setup["config"].write_text(text, encoding="utf-8")
    if split_rows:
        split = sample_setup["records_root"] / "split.toml"
        split.write_text(split.read_text(encoding="utf-8") + split_rows, encoding="utf-8")
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


def _set(cfg, cat):
    from ghtr import cards, trainset

    card = cards.load(cfg, "C0001")
    return trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)


@fixes
def test_teacher_training_lines_train(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads"""
    cfg, cat = _build(sample_setup, tmp_path, split_rows='\n[documents.docA]\nrole = "teacher training"\n'
                                                         'source = "decision:D0001"\n')
    ts = _set(cfg, cat)
    assert any(r["label"] == "docA/p1/l01" for r in ts.rows)


@fixes
def test_the_roles_are_one_list(monkeypatch, sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads"""
    from ghtr import split

    assert "teacher training" in split.TRAINING_ROLES and "validation" in split.VALIDATION_ROLES
    monkeypatch.setattr(split, "TRAINING_ROLES", split.TRAINING_ROLES + ("made-up training",))
    monkeypatch.setattr(split, "ROLES", split.ROLES + ("made-up training",))
    cfg, cat = _build(sample_setup, tmp_path, split_rows='\n[documents.docA]\nrole = "made-up training"\n'
                                                         'source = "decision:D0001"\n')
    ts = _set(cfg, cat)
    assert any(r["label"] == "docA/p1/l01" for r in ts.rows)


@fixes
def test_a_waiting_page_keeps_its_lines_with_a_placed_owner_text(sample_setup, tmp_path):
    """labels: Order of truth for a training label"""
    data = sample_setup["data_root"]
    (data / "waiting_owner_pages").mkdir()
    (data / "waiting_owner_pages" / "pages.json").write_text(json.dumps({"docA/p1.png": 1}), encoding="utf-8")
    cfg, cat = _build(sample_setup, tmp_path, ("waiting_owner_pages",))
    ts = _set(cfg, cat)
    owner = [x for x in cat.lines.values() if x["page_names"][0] == "docA/p1.png" and x["text"] is not None]
    assert owner and all(any(r["label"] == x["label"] for r in ts.rows) for x in owner)
    others = [x for x in cat.lines.values() if x["page_names"][0] == "docA/p1.png" and x["text"] is None
              and x["role"] == "training"]
    assert ts.plan["exclusions"].get("page holds owner text not yet placed", 0) == len(others)


@fixes
def test_masked_rows_must_equal_the_readings_with_doubt(monkeypatch, sample_setup, tmp_path):
    """labels: Doubtful parts of machine labels"""
    from test_machine_import import MIX, _import, _rebuild, _setup

    from ghtr import cards, machine_rows, trainset

    mix = [dict(r, mask_spans=[[0, 2]]) if r["stem"] == "rp__docB__p1__l03" else r for r in MIX]
    s = _setup(sample_setup, tmp_path, mix=mix)
    assert _import(s)[0] == 0
    cat = _rebuild(s)
    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "p2f/1", "arbiter_masks": True,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    ts = trainset.build(s["cfg"], cat, card.trainset, params, s["now"])
    assert ts.plan["machine"]["readings_with_doubt"] == ts.plan["machine"]["rows_doubt_masked"] == 1
    monkeypatch.setattr(machine_rows, "doubt_of", lambda reading: [])          # tonight's fault, planted
    with pytest.raises(trainset.TrainSetError, match=r"masks: 1 entered row's reading carries doubt, 0 rows are "
                                                     r"masked by it"):
        trainset.build(s["cfg"], cat, card.trainset, params, s["now"])


@fixes
def test_the_validation_lines_import_as_their_own_method(sample_setup, tmp_path, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    import tomllib

    from test_machine_import import MIX, _setup

    from ghtr.cli import main

    s = _setup(sample_setup, tmp_path, mix=MIX + [{"stem": "rp__docV__p1__l01", "label": "შემოწმება",
                                                   "mask_spans": [[0, 2]]},
                                                  {"stem": "rp__docV__p1__l02", "label": "მეორე", "mask_spans": []}])
    folder = s["data_root"] / "import"
    ids = "rp__docV__p1__l01\n"
    (folder / "p2f_val_ids.txt").write_text(ids, encoding="utf-8")
    toml = folder / "import.toml"
    toml.write_text(toml.read_text(encoding="utf-8") + '\n[files.p2f_val_ids]\npath = "p2f_val_ids.txt"\n'
                    f'sha256 = "{hashlib.sha256(ids.encode()).hexdigest()}"\ncopied_from = "made-up"\n'
                    'copied_at = "2026-01-09T08:00:00Z"\n', encoding="utf-8")
    words = s["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "w1.txt").write_text("made-up owner words", encoding="utf-8")
    code = main(["import", "machine-labels", "val1", "--catalogue", str(s["run"]), "--made-before",
                 "2026-01-08T00:00:00Z", "--owner-words", "w1", "--lines", "p2f_mix", "--only", "p2f_val_ids",
                 "--method", "p2f-val/1", "--file", "p2f_val_1.jsonl", "--roles", "validation",
                 "--config", str(s["config"])])
    assert code == 0, capsys.readouterr().out
    rows = [json.loads(x) for x in (s["data_root"] / "machine_labels" / "p2f_val_1.jsonl").read_text(encoding="utf-8")
            .splitlines()]
    assert [(r["line"], r["method"], r["doubt"]) for r in rows] == [("docV/p1/l01", "p2f-val/1", [[0, 2]])]
    methods = tomllib.loads((s["records_root"] / "label_methods.toml").read_text(encoding="utf-8"))["methods"]
    assert methods["p2f-val/1"]["source"] == "owner_words:w1"
