"""training-set: The plan is what the trainer reads; Split by document; Never rebuilt in place; The owner's exact work is
in the build; What changed against the reference; The old never-train list; The per-writer cap; Main model is Georgian
only. labels: Order of truth; NFC; Doubt is a mask; Hand-labelled lines are one class with one weight.

`trainset.build(cfg, catalogue, name, params, now, reference=None)` makes a training set from a catalogue build: rows
(id, label, doc, text, cut, picture and its sha256, label_source, weight, mask, script), validation rows, and the plan.
params are the card's values: writer_cap and weights {"confirmed", "unconfirmed"}; nothing has a default. A weight is
the whole number of times a row is read in one pass (a fraction is refused). A row's text is the owner's text on the
current cut (weight "confirmed") or, if only an earlier cut has one, that text with the picture of the cut it was typed
on (weight "unconfirmed"). The plan states distinct rows and samples per pass (the sum of weights), by source and by
weight, and the histogram of repeats per row. `trainset.write(cfg, ts)` writes <output root>/trainsets/
<name>/ once (rows.jsonl, validation.jsonl, plan.json, pictures/). `ghtr.loader.read_rows(folder, part)` gives the distinct rows and `ghtr.loader.read_pass(folder)`
yields one pass exactly as the trainer reads it. `trainset.check(cfg, name, catalogue)` proves the plan, the loader, the pictures, the canaries (every owner row
exactly as the owner typed and checked it) and the documents agree. Synthetic rows come with the synthetic link; machine
labels (and with them the writer cap's counted part) with the labels link.
"""
import json
import os
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, cut_id, layout_box, stamp_for, sync_exports

NOW = datetime(2026, 1, 7, 10, 30, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
PARAMS = {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}}
TRAINING = ["docA/p1/l01", "docA/p1/l02", "docA/p1/l04", "docA/p1/l05", "docB/p1/l01"]


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


def _catalogue(sample_setup, home):
    from ghtr import catalogue

    stamp = stamp_for(home, home.parent, NOW - timedelta(minutes=30))
    return catalogue.build(_cfg(sample_setup), home, stamp, NOW)


@pytest.fixture
def ledger_home(sample_setup, tmp_path):
    return sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)


def _built(sample_setup, ledger_home, name="ts1", params=PARAMS, reference=None, write=True):
    from ghtr import trainset

    ts = trainset.build(_cfg(sample_setup), _catalogue(sample_setup, ledger_home), name, params, NOW, reference)
    if write:
        trainset.write(_cfg(sample_setup), ts)
    return ts


def _folder(sample_setup, name="ts1"):
    return sample_setup["output_root"] / "trainsets" / name


def _plant(sample_setup, ledger_home, collection, key, fields, name, at="2026-01-07T09:20:00Z"):
    add_saves(sample_setup["data_root"], ledger_home, collection, [(key, at, fields)], name)


def _split_row(sample_setup, doc, role, decision="D0001"):
    with (sample_setup["records_root"] / "split.toml").open("a", encoding="utf-8") as f:
        f.write(f'\n[documents.{doc}]\nrole = "{role}"\nsource = "decision:{decision}"\n')


# --- The plan is what the trainer reads -----------------------------------------------------------------------------

def test_trainer_reads_the_plan(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads"""
    from collections import Counter

    from ghtr.loader import open_picture, read_manifest, read_pass

    ts = _built(sample_setup, ledger_home)
    rows = read_manifest(_folder(sample_setup), "train")
    assert len(rows) == ts.plan["rows"]["real"] == 5
    assert sorted(r["label"] for r in rows) == TRAINING
    one_pass = list(read_pass(_folder(sample_setup)))
    assert len(one_pass) == ts.plan["rows"]["samples"] == 30
    repeats = Counter(Counter(r["id"] for r in one_pass).values())
    assert {str(k): v for k, v in repeats.items()} == ts.plan["rows"]["repeats"] == {"6": 5}
    assert all(open_picture(_folder(sample_setup), r).size[0] > 0 for r in rows)


def test_plan_holds_what_the_spec_lists(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads"""
    from ghtr.script import VERSION

    plan = _built(sample_setup, ledger_home).plan
    assert plan["rows"]["by_source"] == {"owner": {"rows": 5, "samples": 30}}
    assert plan["rows"]["by_weight"] == {"confirmed": {"weight": 6, "rows": 5, "samples": 30}}
    assert plan["exclusions"] == {"flag 'no text'": 1}
    assert plan["synthetic"]["rows"] == 0
    assert plan["catalogue"]["ledger_count"] == 20 and len(plan["catalogue"]["ledger_head"]) == 64
    assert plan["catalogue"]["stamp_taken_at"] == "2026-01-07T10:00:00Z"
    assert plan["language_function"] == VERSION
    assert plan["params"] == PARAMS


def test_known_bad_duplicated_row_fails_at_the_row_count(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    rows = _folder(sample_setup) / "rows.jsonl"
    rows.chmod(0o644)
    first = rows.read_text(encoding="utf-8").splitlines()[0]
    rows.write_text(rows.read_text(encoding="utf-8") + first + "\n", encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match="row count: the loader reads 6 rows, the plan says 5"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


def test_known_bad_weight_in_the_manifest_differs_from_the_plan(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    rows = _folder(sample_setup) / "rows.jsonl"
    rows.chmod(0o644)
    lines = rows.read_text(encoding="utf-8").splitlines()
    first = json.loads(lines[0])
    first["weight"] = 7
    rows.write_text("\n".join([json.dumps(first, ensure_ascii=False)] + lines[1:]) + "\n", encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match=r"samples per pass: the loader reads 31, the plan says 30"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


def test_known_bad_fractional_weight(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    with pytest.raises(trainset.TrainSetError, match="a weight is a whole number of reads per pass: unconfirmed 0.5"):
        _built(sample_setup, ledger_home, params={**PARAMS, "weights": {"confirmed": 6, "unconfirmed": 0.5}},
               write=False)


def test_known_bad_linked_picture(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads
    Known-bad: a folder holding a file and two links to it"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    pictures = _folder(sample_setup) / "pictures"
    pictures.chmod(0o755)
    first = sorted(pictures.iterdir())[0]
    os.symlink(first, pictures / "linked.png")
    with pytest.raises(trainset.TrainSetError, match="pictures/linked.png is a link"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


# --- Split by document ----------------------------------------------------------------------------------------------

def test_no_test_document_trains(sample_setup, ledger_home):
    """training-set: Split by document; test lines never train"""
    ts = _built(sample_setup, ledger_home)
    assert not any(r["doc"] == "docT" for r in ts.rows)


def test_known_bad_near_copy_of_a_test_page(sample_setup, ledger_home):
    """training-set: Split by document; test lines never train
    Known-bad: a page of a test document stored under another name"""
    import io

    from PIL import Image, ImageEnhance

    from ghtr import trainset

    pages = sample_setup["data_root"] / "pages"
    image = ImageEnhance.Brightness(Image.open(pages / "docT" / "p1.png")).enhance(1.02)
    out = io.BytesIO()
    image.save(out, format="PNG")
    (pages / "docA" / "p9.png").write_bytes(out.getvalue())
    with pytest.raises(trainset.TrainSetError, match=r"docA/p9\.png looks like docT/p1\.png \(a test page\)"):
        _built(sample_setup, ledger_home)


def test_development_and_validation_never_train(sample_setup, ledger_home):
    """test-sets: Validation and development sets"""
    from ghtr.loader import read_manifest

    _split_row(sample_setup, "docB", "validation")
    ts = _built(sample_setup, ledger_home)
    assert [r["label"] for r in read_manifest(_folder(sample_setup), "validation")] == [
        "docB/p1/l01", "docV/p1/l01", "docV/p1/l02"]
    assert ts.plan["validation"] == {"rows": 3, "documents": ["docB", "docV"]}
    assert not any(r["doc"] == "docB" for r in ts.rows)


def test_known_bad_development_line_in_a_training_set(sample_setup, ledger_home):
    """test-sets: Validation and development sets
    Known-bad: a development line in a training set"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    _split_row(sample_setup, "docB", "development")
    with pytest.raises(trainset.TrainSetError, match="docB/p1/l01: a development line in the training rows"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


# --- Never rebuilt in place -----------------------------------------------------------------------------------------

def test_no_rebuild_in_place(sample_setup, ledger_home):
    """training-set: Never rebuilt in place"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    with pytest.raises(trainset.TrainSetError, match="trainsets/ts1 exists; a rebuild needs a new name"):
        _built(sample_setup, ledger_home)


# --- Canaries -------------------------------------------------------------------------------------------------------

def test_canaries_present(sample_setup, ledger_home):
    """training-set: The owner's exact work is in the build
    Known-bad: a build that used an older text for a canary line"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))
    rows = _folder(sample_setup) / "rows.jsonl"
    rows.chmod(0o644)
    rows.write_text(rows.read_text(encoding="utf-8").replace("გამარჯობა, ჩემო მეგობარო", "გამარჯობა ჩემო მეგობარო"),
                    encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match="canary docA/p1/l01: the text is not the owner's"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


# --- What changed against the reference -----------------------------------------------------------------------------

def test_diff_against_reference(sample_setup, ledger_home):
    """training-set: What changed against the reference"""
    _built(sample_setup, ledger_home)
    _plant(sample_setup, ledger_home, "answers", "read/docA/p1/l04", {"text": "ერთი, ორი", "cut": cut_id(layout_box("l04"))},
           "l04")
    _plant(sample_setup, ledger_home, "flags", "read/docB/p1/l01", {"flag": "exclude"}, "docb")
    _plant(sample_setup, ledger_home, "answers", "read/docA/p1/l01", {"text": "Hello my friend",
           "cut": cut_id(layout_box("l01"))}, "latin")
    diff = _built(sample_setup, ledger_home, "ts2", reference="ts1").plan["against_reference"]
    assert diff["reference"] == "ts1" and diff["added"] == []
    assert diff["changed"] == [{"label": "docA/p1/l04", "from": "ერთი, ორი, სამი, ოთხი", "to": "ერთი, ორი"}]
    assert diff["removed"] == [{"label": "docA/p1/l01", "reason": "main model is Georgian only: Latin"},
                               {"label": "docB/p1/l01", "reason": "flag 'exclude'"}]


# --- The never-train list, the writer cap, Georgian only ------------------------------------------------------------

def test_never_train_list_rule(sample_setup, ledger_home):
    """training-set: The old never-train list"""
    (sample_setup["records_root"] / "never_train.toml").write_text(
        '[documents.docB]\nreason = "kept from the retired old ruler"\nsource = "decision:D0001"\n', encoding="utf-8")
    ts = _built(sample_setup, ledger_home)
    assert ts.plan["never_train"] == {"documents": ["docB"], "reason": {"docB": "kept from the retired old ruler"},
                                      "rows_out": 0, "owner_rows_kept": 1}
    assert any(r["doc"] == "docB" for r in ts.rows)                    # the owner's text beats the list


def test_writer_cap_field(sample_setup, ledger_home):
    """training-set: The per-writer cap"""
    from ghtr import trainset

    with pytest.raises(trainset.TrainSetError, match="writer_cap is not given"):
        _built(sample_setup, ledger_home, params={"weights": PARAMS["weights"]}, write=False)
    ts = _built(sample_setup, ledger_home, params={**PARAMS, "writer_cap": 1})
    assert ts.plan["rows"]["real"] == 5 and ts.plan["writer_cap"] == {"cap": 1, "rows_out": 0, "rows_without_a_writer": 0}   # owner text never capped


# Machine rows under the cap: tests/test_labels.py::test_writer_cap_counts_machine_rows


def test_main_set_georgian_only(sample_setup, ledger_home):
    """training-set: Main model is Georgian only; languages are their own recipe
    Known-bad: an English subset in a main training set"""
    from ghtr import trainset

    ts = _built(sample_setup, ledger_home, write=False)
    english = dict(ts.rows[0], label="docE/p1/l01", text="Hello my friend", script="Latin")
    with pytest.raises(trainset.TrainSetError, match=r"rows of script Latin: 1 \(docE/p1/l01\)"):
        trainset.check_language(ts.rows + [english])


# --- Labels ---------------------------------------------------------------------------------------------------------

def test_labels_nfc_no_case_mapping(sample_setup, ledger_home):
    """labels: Labels are NFC and never case-mapped
    Known-bad: a label with ჼ normalised by NFKC"""
    from ghtr import trainset

    ts = _built(sample_setup, ledger_home, write=False)
    trainset.check_labels(ts.rows)
    bad = dict(ts.rows[0], text=ts.rows[0]["text"] + " e\u0301")          # "é" decomposed: not NFC
    with pytest.raises(trainset.TrainSetError, match=f"{bad['label']}: the label is not NFC"):
        trainset.check_labels([bad])


def test_unclear_text_masked(sample_setup, ledger_home):
    """labels: Doubt is a mask, never a guess"""
    ts = _built(sample_setup, ledger_home, write=False)
    row = [r for r in ts.rows if r["label"] == "docB/p1/l01"][0]
    assert row["text"] == "წერილი ⁇ სახლიდან" and row["mask"] == [[7, 8]]
    assert ts.plan["masked_rows"] == 1


def test_hand_labelled_weights(sample_setup, ledger_home):
    """labels: Hand-labelled lines are one class with one weight"""
    from ghtr.cuts import crop

    _plant(sample_setup, ledger_home, "cuts", "cutfix/docA/p1/l04", {"box": [20, 200, 620, 252]}, "recut")
    ts = _built(sample_setup, ledger_home)
    l04 = [r for r in ts.rows if r["label"] == "docA/p1/l04"][0]
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: (2, the layout's cut, the text unconfirmed)
    assert (l04["weight"], l04["cut"]) == (6, cut_id([20, 200, 620, 252]))
    page = (sample_setup["data_root"] / "pages" / "docA" / "p1.png").read_bytes()
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the crop of the layout's cut
    assert (_folder(sample_setup) / l04["picture"]).read_bytes() == crop(page, [20, 200, 620, 252])
    assert {r["label_source"] for r in ts.rows} == {"owner"}
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: confirmed 4 rows / 24 samples and unconfirmed 1 row / 2 samples
    assert ts.plan["rows"]["by_weight"] == {"confirmed": {"weight": 6, "rows": 5, "samples": 30}}
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: {"6": 4, "2": 1}
    assert ts.plan["rows"]["repeats"] == {"6": 5}


def test_owner_text_beats_filters(sample_setup, ledger_home):
    """labels: Order of truth for a training label
    Known-bad: a machine filter dropping a line the owner typed"""
    ts = _built(sample_setup, ledger_home, params={**PARAMS, "writer_cap": 1}, write=False)
    assert sorted(r["label"] for r in ts.rows) == TRAINING


# Synthetic rows: tests/test_synthetic.py (test_synth_draw_field, test_synth_validation_named)


# --- Command --------------------------------------------------------------------------------------------------------

def test_cli_trainset_build_and_check(sample_setup, capsys):
    """training-set: The plan is what the trainer reads"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["trainset", "build", "--card", "C0001", "--stamp", "stamp.json", "--config", cfg]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == (
        "trainset C0001-train: 5 rows, 30 samples per pass (owner 5 rows / 30 samples), 1 left out, 0 synthetic, "
        "validation 2")
    assert main(["trainset", "check", "C0001-train", "--config", cfg]) == 0
    assert "plan, loader, pictures, canaries and documents agree" in capsys.readouterr().out
    plan = json.loads((_folder(sample_setup, "C0001-train") / "plan.json").read_text(encoding="utf-8"))
    assert plan["rows"]["real"] == 5


def test_counting_a_pass_opens_no_picture(sample_setup, ledger_home, monkeypatch):
    """training-set: The plan is what the trainer reads"""
    import builtins
    import io

    from ghtr.loader import read_pass

    _built(sample_setup, ledger_home)
    opened = []
    real_open = io.open

    def spy(f, *a, **k):
        opened.append(str(f))
        return real_open(f, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    assert sum(1 for _ in read_pass(_folder(sample_setup))) == 30
    monkeypatch.undo()
    assert [f for f in opened if f.endswith(".png")] == []


def test_known_bad_validation_picture_replaced(sample_setup, ledger_home):
    """test-sets: Validation and development sets"""
    from ghtr import trainset
    from ghtr.loader import read_manifest

    _split_row(sample_setup, "docB", "validation")
    _built(sample_setup, ledger_home)
    [row] = [r for r in read_manifest(_folder(sample_setup), "validation") if r["doc"] == "docB"]
    picture = _folder(sample_setup) / row["picture"]
    picture.chmod(0o644)
    picture.write_bytes(picture.read_bytes() + b"x")
    with pytest.raises(trainset.TrainSetError, match="docB/p1/l01: the picture differs from its row"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


def test_known_bad_validation_row_of_a_development_document(sample_setup, ledger_home):
    """test-sets: Validation and development sets"""
    from ghtr import trainset

    _split_row(sample_setup, "docB", "validation")
    _built(sample_setup, ledger_home)
    split = sample_setup["records_root"] / "split.toml"
    # (turned into a test document, the catalogue itself stops first: its read-card answers meet a test role)
    split.write_text(split.read_text(encoding="utf-8").replace('role = "validation"', 'role = "development"'),
                     encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match="docB/p1/l01: a development line in the validation rows"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))


def test_no_training_row_from_a_validation_document(sample_setup, ledger_home):
    """test-sets: Validation and development sets"""
    _split_row(sample_setup, "docB", "validation")
    assert not any(r["doc"] == "docB" for r in _built(sample_setup, ledger_home).rows)     # covered by roles


def test_known_bad_manifest_changed_since_the_build(sample_setup, ledger_home):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    _built(sample_setup, ledger_home)
    rows = _folder(sample_setup) / "rows.jsonl"
    rows.chmod(0o644)
    rows.write_text(rows.read_text(encoding="utf-8") + "\n", encoding="utf-8")       # the rows read the same
    with pytest.raises(trainset.TrainSetError, match=r"rows\.jsonl differs from the plan"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, ledger_home))



def test_one_old_letter_in_a_training_line_stays(sample_setup, ledger_home):
    """training-set: Main model is Georgian only; languages are their own recipe"""
    _plant(sample_setup, ledger_home, "answers", "read/docA/p1/l01", {"text": "შჳლი და სახლი",
           "cut": cut_id(layout_box("l01"))}, "old")
    ts = _built(sample_setup, ledger_home, write=False)
    assert "docA/p1/l01" in [r["label"] for r in ts.rows]           # like a German word in a Georgian line
    assert not any("old letter" in reason for reason in ts.plan["exclusions"])


def test_old_georgian_line_is_its_own_set(sample_setup, ledger_home):
    """training-set: Main model is Georgian only; languages are their own recipe"""
    _plant(sample_setup, ledger_home, "answers", "read/docA/p1/l01", {"text": "ჱჲჳ ჴჵ",
           "cut": cut_id(layout_box("l01"))}, "oldline")
    ts = _built(sample_setup, ledger_home, write=False)
    assert ts.plan["exclusions"]["main model is Georgian only: old Georgian"] == 1
