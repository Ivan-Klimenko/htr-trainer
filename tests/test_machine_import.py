"""labels: Order of truth for a training label; Doubtful parts of machine labels; A labelling method comes with its whole
list of changes.

`ghtr import machine-labels NAME --catalogue RUN` makes the last approved set's rows machine labels with their
provenance. Its inputs are carried files listed (path, sha256) in the import input's import.toml: `p2f_mix` (the rows
the approved run trained on: stem, text, mask spans; repeat copies __rN included) and `p2f_rules` (per stem the
builder's rule, its cut kind and the writer). Repeat copies fold into one row (the card's weights carry the weight).
Each row becomes a reading of method "p2f/1", kind "base", guard "kept", the mask spans as its doubtful spans, the rule
as provenance; the cut is the line's layout cut, or for a row the builder took on an owner's fixed cut, the line's
current cut when that is the owner's fix (else listed). An owner row is imported as a reading marked owner_row, never a
label: the owner's text comes from the ledger, and a training set stops when an owner row's line has no owner text. A
row whose document is not in a training role (test, validation, held, development, or not in the split) is listed,
not imported. Written once; the method entry names its source and says what the rows are.
"""
import hashlib
import json

import pytest

from conftest import cut_id, layout_box, stamp_for, sync_exports

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
MIX = [
    {"stem": "rp__docB__p1__l02", "text": "მანქანის სტრიქონი", "mask_spans": []},
    {"stem": "rp__docB__p1__l02__r1", "text": "მანქანის სტრიქონი", "mask_spans": []},
    {"stem": "rp__docA__p1__l02", "text": "სხვა სტრიქონი", "mask_spans": [[0, 4]]},
    {"stem": "rp__docA__p1__l01", "text": "გამარჯობა, ჩემო მეგობარო", "mask_spans": []},
    {"stem": "rp__docT__p1__l01", "text": "საცდელი", "mask_spans": []},
    {"stem": "rp__docB__p1__l03", "text": "მესამე", "mask_spans": []},
]
RULES = [
    {"stem": "rp__docB__p1__l02", "rule": "arbiter", "cut": "chain", "writer": "w1"},
    {"stem": "rp__docA__p1__l02", "rule": "guard:loop", "cut": "owner fix 2026-01-05", "writer": "w1"},
    {"stem": "rp__docA__p1__l01", "rule": "owner", "cut": "chain", "writer": "w1"},
    {"stem": "rp__docT__p1__l01", "rule": "arbiter", "cut": "chain", "writer": "w2"},
    {"stem": "rp__docB__p1__l03", "rule": "arbiter", "cut": "chain", "writer": "w2"},
]


def _setup(sample_setup, tmp_path, mix=MIX, rules=RULES):
    from datetime import datetime, timedelta, timezone

    from conftest import SAMPLE_INPUTS, write_config
    from ghtr import catalogue
    from ghtr.config import load

    folder = sample_setup["data_root"] / "import"
    folder.mkdir()
    rows = []
    for name, part in (("p2f_mix", mix), ("p2f_rules", rules)):
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part)
        (folder / f"{name}.jsonl").write_text(text, encoding="utf-8")
        rows += [f"[files.{name}]", f'path = "{name}.jsonl"', f'sha256 = "{hashlib.sha256(text.encode()).hexdigest()}"',
                 'copied_from = "a made-up approved run"', 'copied_at = "2026-01-09T08:00:00Z"', ""]
    (folder / "import.toml").write_text("\n".join(rows), encoding="utf-8")
    layout = sample_setup["data_root"] / "layout" / "docB" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["lines"].update({"l02": layout_box("l02"), "l03": layout_box("l03")})   # docB l02 / l03: no owner text
    layout.write_text(json.dumps(data), encoding="utf-8")
    inputs = {**SAMPLE_INPUTS, "import": ["read", "list"], "machine_labels": ["read", "list"]}
    config = write_config(tmp_path / "ghtr_mi.toml", sample_setup["roots"], inputs)
    cfg = load(config)
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    run = tmp_path / "catalogue-run"
    run.mkdir()
    catalogue.write(run, cat)
    return {**sample_setup, "config": config, "cfg": cfg, "cat": cat, "run": run, "home": home, "now": now}


def _import(s, capsys=None, made_before="2026-01-08T00:00:00Z"):
    from ghtr.cli import main

    words = s["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "w1.txt").write_text("made-up owner words: train it as before", encoding="utf-8")
    code = main(["import", "machine-labels", "p2f1", "--catalogue", str(s["run"]), "--made-before", made_before,
                 "--owner-words", "w1", "--config", str(s["config"])])
    return code, (capsys.readouterr().out if capsys else "")


def test_machine_labels_import(sample_setup, tmp_path, capsys):
    """labels: Order of truth for a training label"""
    import tomllib

    s = _setup(sample_setup, tmp_path)
    code, out = _import(s, capsys)
    assert code == 0
    rows = [json.loads(x) for x in (s["data_root"] / "machine_labels" / "p2f_1.jsonl").read_text(encoding="utf-8")
            .splitlines()]
    by_line = {r["line"]: r for r in rows}
    assert set(by_line) == {"docB/p1/l02", "docA/p1/l02", "docA/p1/l01", "docB/p1/l03"}
    b = by_line["docB/p1/l02"]
    assert (b["method"], b["guard"], b["rule"], b["doubt"], b["writer"]) == ("p2f/1", "kept", "arbiter", [], "w1")
    assert b["cut"] == cut_id(layout_box("l02")) and b["repeats"] == 1 and b["agreement"] is None
    fixed = by_line["docA/p1/l02"]
    line = next(x for x in s["cat"].lines.values() if x["label"] == "docA/p1/l02")
    assert fixed["cut"] == line["current_cut"] and fixed["doubt"] == [[0, 4]] and fixed["rule"] == "guard:loop"
    assert by_line["docA/p1/l01"]["owner_row"] is True
    methods = tomllib.loads((s["records_root"] / "label_methods.toml").read_text(encoding="utf-8"))["methods"]
    m = methods["p2f/1"]
    assert m["kind"] == "base" and m["files"] == {"p2f_1.jsonl": hashlib.sha256(
        (s["data_root"] / "machine_labels" / "p2f_1.jsonl").read_bytes()).hexdigest()}
    assert "per-row agreement was not kept" in m["threshold_source"]
    assert (m["source"], m["pending"]) == ("owner_words:w1", True)
    listed = [json.loads(x) for x in (s["output_root"] / "import" / "p2f1" / "listed.jsonl").read_text(encoding="utf-8")
              .splitlines()]
    assert {(x["stem"], x["why"]) for x in listed} == {("rp__docT__p1__l01", "its document's role is test")}
    assert "machine labels p2f1: 4 lines (1 owner row, 1 masked), 1 repeat folded, 1 listed" in out


def test_an_owner_row_without_ledger_text_stops_the_training_set(sample_setup, tmp_path):
    """labels: Order of truth for a training label"""
    from ghtr import cards, trainset

    rules = [dict(r, rule="owner") if r["stem"] == "rp__docB__p1__l03" else r for r in RULES]
    s = _setup(sample_setup, tmp_path, rules=rules)
    assert _import(s)[0] == 0
    cat = _rebuild(s)
    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "p2f/1", "arbiter_masks": True,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    with pytest.raises(trainset.TrainSetError, match=r"docB/p1/l03: the approved run had the owner's text here, "
                                                    r"and the ledger has none"):
        trainset.build(s["cfg"], cat, card.trainset, params, s["now"])


def _rebuild(s):
    from datetime import timedelta

    from ghtr import catalogue

    folder = s["run"].parent / "stamp2"
    folder.mkdir(exist_ok=True)
    return catalogue.build(s["cfg"], s["home"], stamp_for(s["home"], folder, s["now"] - timedelta(minutes=30)), s["now"])


def test_imported_labels_train_with_their_masks(sample_setup, tmp_path):
    """labels: Doubtful parts of machine labels"""
    from ghtr import cards, trainset

    s = _setup(sample_setup, tmp_path)
    assert _import(s)[0] == 0
    cat = _rebuild(s)
    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "p2f/1", "arbiter_masks": True,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    ts = trainset.build(s["cfg"], cat, card.trainset, params, s["now"])
    row = next(r for r in ts.rows if r["label"] == "docB/p1/l02")
    assert (row["label_source"], row["text"], row["weight"]) == ("base", "მანქანის სტრიქონი", 2)
    owner = next(r for r in ts.rows if r["label"] == "docA/p1/l01")
    assert owner["label_source"] == "owner"


def test_machine_labels_are_written_once(sample_setup, tmp_path, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    s = _setup(sample_setup, tmp_path)
    assert _import(s)[0] == 0
    capsys.readouterr()
    code, out = _import(s, capsys)
    assert code == 1 and "p2f_1.jsonl exists; machine labels are written once" in out


def test_a_changed_input_stops_the_import(sample_setup, tmp_path, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    s = _setup(sample_setup, tmp_path)
    path = s["data_root"] / "import" / "p2f_mix.jsonl"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    code, out = _import(s, capsys)
    assert code == 1 and "p2f_mix.jsonl: sha256" in out
    assert not (s["data_root"] / "machine_labels" / "p2f_1.jsonl").exists()


def test_a_row_made_on_an_owner_fix_takes_the_fix_saved_before_the_set_was_made(sample_setup, tmp_path, capsys):
    """labels: Order of truth for a training label

    A text belongs to its cut: the builder's owner-fix row belongs to the owner's latest fix saved before the set was
    made (--made-before); with none saved by then the row is listed, never moved onto a newer cut."""
    s = _setup(sample_setup, tmp_path)
    code, out = _import(s, capsys, made_before="2026-01-05T09:02:00Z")      # docA/p1/l02's fix is saved at 09:03
    assert code == 0
    listed = [json.loads(x) for x in (s["output_root"] / "import" / "p2f1" / "listed.jsonl").read_text(encoding="utf-8")
              .splitlines()]
    assert ("rp__docA__p1__l02", "no owner fix of the line saved before the set was made") in {
        (x["stem"], x["why"]) for x in listed}


def test_teacher_page_rows_are_owner_rows(sample_setup, tmp_path, capsys):
    """labels: Order of truth for a training label

    The old builder weighted teacher-page rows x6 as owner rows: imported, each is an owner row (never a label), so a
    line whose owner's text is missing from the ledger stops the training set."""
    mix = MIX + [{"stem": "teacher__docB__p1__l03", "text": "მესამე", "mask_spans": []}]
    s = _setup(sample_setup, tmp_path, mix=mix)
    assert _import(s, capsys)[0] == 0
    rows = [json.loads(x) for x in (s["data_root"] / "machine_labels" / "p2f_1.jsonl").read_text(encoding="utf-8")
            .splitlines()]
    row = next(r for r in rows if r["stem"] == "teacher__docB__p1__l03")
    assert row["owner_row"] is True and row["rule"] == "a teacher-page row (an owner row of the old builder)"


@pytest.mark.xfail(strict=True, reason="tests-first: base readings' doubt masked (0.2.16)")
def test_a_base_readings_doubt_is_masked_like_the_run_masked_it(sample_setup, tmp_path):
    """labels: Doubtful parts of machine labels

    The approved run masked its rows' doubt spans; imported as base readings, those spans are masked when the card's
    arbiter_masks is on, and the plan counts them (the dry run of 2026-12-01 found 10 masked rows where the run had 106:
    a base reading's doubt was dropped)."""
    from ghtr import cards, trainset

    mix = [dict(r, mask_spans=[[0, 2]]) if r["stem"] == "rp__docB__p1__l03" else r for r in MIX]
    s = _setup(sample_setup, tmp_path, mix=mix)
    assert _import(s)[0] == 0
    cat = _rebuild(s)
    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "p2f/1", "arbiter_masks": True,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    ts = trainset.build(s["cfg"], cat, card.trainset, params, s["now"])
    row = next(r for r in ts.rows if r["label"] == "docB/p1/l03")
    assert [0, 2] in row["mask"] and row["doubt"] == [[0, 2]]
    assert ts.plan["machine"]["rows_doubt_masked"] == 1
