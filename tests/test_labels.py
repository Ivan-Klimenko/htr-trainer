"""labels: Order of truth for a training label; Weak-agreement lines; Doubtful parts of machine labels; A labelling
method comes with its whole list of changes. training-set: The per-writer cap; The old never-train list.

Machine labels are a registered data input: files in the data root's `machine_labels` folder, one JSON row per reading
(line key, the cut id it was read on, method, text, agreement, doubtful spans, writer; a base label also its guard), each
file listed with its sha256 under its method in the records file `label_methods.toml` (kind "arbiter" or "base", the
agreement threshold, the side changes the method brings, its source). The catalogue attaches them to their lines and
tags weak ones; a training set uses them only when its card names the method (`label_method`), with the card's
`arbiter_masks` and a `machine` weight. The sample's agreement threshold 0.8 is a made-up sample number, named as such
in its source; the writer cap 300 is the owner's (2026-11-30, Q14).
"""
import hashlib
import json

import pytest

from conftest import SAMPLE_INPUTS, cut_id, layout_box, stamp_for, sync_exports, write_config

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
PARAMS = {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 1}, "label_method": "arbiter/1",
          "arbiter_masks": False}
L03 = "მესამე სტრიქონი აქ"


def _row(line="docB/p1/l02", text=L03, agreement=0.95, cut=None, method="arbiter/1", **extra):
    box = line.rsplit("/", 1)[1]
    return {"line": line, "cut": cut or cut_id(layout_box(box)), "method": method, "text": text,
            "agreement": agreement, "doubt": [[0, 6]], "writer": "w1", **extra}


@pytest.fixture
def labels_setup(sample_setup, tmp_path):
    """The sample with a machine_labels input and a method registry; `put(rows)` writes the labels file and lists its
    hash."""
    folder = sample_setup["data_root"] / "machine_labels"
    folder.mkdir()
    layout = sample_setup["data_root"] / "layout" / "docB" / "p1.json"   # a training line with no owner text and no flag
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["lines"]["l02"] = layout_box("l02")
    layout.write_text(json.dumps(data), encoding="utf-8")

    def put(rows, base_rows=(), threshold_source='"made-up sample number"'):
        files = {}
        for name, part in (("arbiter_1.jsonl", rows), ("base_1.jsonl", base_rows)):
            data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in part).encode("utf-8")
            (folder / name).write_bytes(data)
            files[name] = hashlib.sha256(data).hexdigest()
        (sample_setup["records_root"] / "label_methods.toml").write_text(
            '[methods."arbiter/1"]\nkind = "arbiter"\nthreshold = 0.8\n'
            f"threshold_source = {threshold_source}\n" 'changes = ["no masks on the new labels"]\n'
            f'source = "decision:D0001"\nfiles = {{ "arbiter_1.jsonl" = "{files["arbiter_1.jsonl"]}" }}\n\n'
            '[methods."base/1"]\nkind = "base"\nthreshold = 0.0\nthreshold_source = "a base label has no agreement"\n'
            'changes = []\nsource = "decision:D0001"\n'
            f'files = {{ "base_1.jsonl" = "{files["base_1.jsonl"]}" }}\n', encoding="utf-8")

    inputs = {**SAMPLE_INPUTS, "machine_labels": ["read", "list"]}
    config = write_config(tmp_path / "ghtr_labels.toml", sample_setup["roots"], inputs)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    return {**sample_setup, "config": config, "home": home, "put": put}


def _cfg(setup):
    from ghtr.config import load

    return load(setup["config"])


def _catalogue(setup):
    from datetime import datetime, timedelta, timezone

    from ghtr import catalogue

    now = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
    home = setup["home"]
    return catalogue.build(_cfg(setup), home, stamp_for(home, home.parent, now - timedelta(minutes=30)), now), now


def _build(setup, params=PARAMS):
    from ghtr import trainset

    cat, now = _catalogue(setup)
    return trainset.build(_cfg(setup), cat, "ts1", params, now)


def _by_label(ts, label):
    return [r for r in ts.rows if r["label"] == label]


# --- Order of truth ---------------------------------------------------------------------------------------------------

def test_label_order(labels_setup):
    """labels: Order of truth for a training label"""
    put = labels_setup["put"]
    put([_row(), _row("docA/p1/l01", text="სხვა რამ")])
    ts = _build(labels_setup)
    [l01], [l03] = _by_label(ts, "docA/p1/l01"), _by_label(ts, "docB/p1/l02")
    assert (l01["text"], l01["label_source"]) == ("გამარჯობა, ჩემო მეგობარო", "owner")   # the owner's text first
    assert (l03["text"], l03["label_source"], l03["weight_name"]) == (L03, "arbiter", "machine")
    put([], base_rows=[_row(method="base/1", guard="kept")])                # no arbiter reading: the kept base label
    # corrected 2026-12-03 (release 2, research: a training line takes only the card's method; no fallback to another
    # method's base label): the base label is taken on a card naming base/1; on the arbiter/1 card the line is out by
    # name. before: the arbiter/1 card took the kept base/1 label, and dropped it as "base label not kept by its guard"
    # corrected 2026-12-04 (release 19): a build where no line holds a reading of the card's method gives a set with no
    # machine row of it: such a set is now refused by name, nothing written (before: built, the line out by name)
    from ghtr import trainset
    with pytest.raises(trainset.TrainSetError, match=r"^label method arbiter/1 gives this set no machine row"):
        _build(labels_setup)
    [l03] = _by_label(_build(labels_setup, {**PARAMS, "label_method": "base/1"}), "docB/p1/l02")
    assert l03["label_source"] == "base"
    put([], base_rows=[_row(method="base/1", guard="dropped")])
    ts = _build(labels_setup, {**PARAMS, "label_method": "base/1"})
    assert not _by_label(ts, "docB/p1/l02") and ts.plan["exclusions"]["base label not kept by its guard"] == 1


def test_machine_label_on_another_cut(labels_setup):
    """labels: Order of truth for a training label"""
    labels_setup["put"]([_row(cut="k000000000000")])
    ts = _build(labels_setup)
    assert not _by_label(ts, "docB/p1/l02") and ts.plan["exclusions"]["machine label on another cut"] == 1


def test_owner_text_beats_weak_agreement(labels_setup):
    """labels: Order of truth for a training label"""
    labels_setup["put"]([_row("docA/p1/l01", text="სხვა რამ", agreement=0.1)])
    [l01] = _by_label(_build(labels_setup), "docA/p1/l01")
    assert (l01["text"], l01["label_source"]) == ("გამარჯობა, ჩემო მეგობარო", "owner")


def test_known_bad_machine_labels_file_changed(labels_setup):
    """labels: Order of truth for a training label"""
    from ghtr import catalogue

    labels_setup["put"]([_row()])
    path = labels_setup["data_root"] / "machine_labels" / "arbiter_1.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("0.95", "0.96"), encoding="utf-8")
    with pytest.raises(catalogue.BuildStopped, match=r"machine_labels/arbiter_1\.jsonl: sha256 [0-9a-f]{64} is not "
                                                     r"the one listed under arbiter/1"):
        _catalogue(labels_setup)


# --- Weak agreement ---------------------------------------------------------------------------------------------------

def test_weak_agreement_rule(labels_setup):
    """labels: Weak-agreement lines"""
    labels_setup["put"]([_row(agreement=0.79)])
    cat, _ = _catalogue(labels_setup)
    [line] = [x for x in cat.lines.values() if x["label"] == "docB/p1/l02"]
    assert [(m["method"], m["weak"]) for m in line["machine"]] == [("arbiter/1", True)]   # kept, tagged
    ts = _build(labels_setup)
    assert not _by_label(ts, "docB/p1/l02")
    assert ts.plan["exclusions"]["weak agreement (below 0.8)"] == 1


# --- Doubtful parts of machine labels ---------------------------------------------------------------------------------

def test_arbiter_masks_field(labels_setup):
    """labels: Doubtful parts of machine labels"""
    from ghtr import trainset

    labels_setup["put"]([_row()])
    with pytest.raises(trainset.TrainSetError, match=r"arbiter_masks is not given \(a card value\)"):
        _build(labels_setup, {k: v for k, v in PARAMS.items() if k != "arbiter_masks"})
    [unmasked] = _by_label(_build(labels_setup), "docB/p1/l02")
    assert unmasked["mask"] == []
    ts = _build(labels_setup, {**PARAMS, "arbiter_masks": True})
    assert _by_label(ts, "docB/p1/l02")[0]["mask"] == [[0, 6]]
    assert ts.plan["machine"]["arbiter_masks"] is True and ts.plan["machine"]["method"] == "arbiter/1"


def test_no_machine_rows_without_the_cards_method(labels_setup):
    """labels: Order of truth for a training label"""
    labels_setup["put"]([_row()])
    ts = _build(labels_setup, {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}})
    assert not _by_label(ts, "docB/p1/l02") and ts.plan["machine"] == {"method": None, "rows": 0}


# --- A labelling method comes with its list of changes ----------------------------------------------------------------

def test_card_lists_label_method_changes(labels_setup):
    """labels: A labelling method comes with its whole list of changes
    Known-bad: a card adopting a method without its mask regime"""
    from ghtr import cards

    labels_setup["put"]([_row()])
    path = labels_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("weights = { confirmed = 6, unconfirmed = 2 }\n",
                        'weights = { confirmed = 6, unconfirmed = 2, machine = 1 }\nlabel_method = "arbiter/1"\n'
                        "arbiter_masks = false\n")
    text = text.replace("[sources]\n", '[sources]\nlabel_method = "the sample"\narbiter_masks = "owner 2026-11-30, Q13"\n')
    path.write_text(text, encoding="utf-8")
    with pytest.raises(cards.CardError, match=r"C0001: label method arbiter/1 brings 'no masks on the new labels'; "
                                              r"list it in the card's differences"):
        cards.load(_cfg(labels_setup), "C0001")
    path.write_text(text.replace('differences = ["first card: nothing to compare with"]',
                                 'differences = ["first card: nothing to compare with", '
                                 '"label method arbiter/1: no masks on the new labels"]'), encoding="utf-8")
    assert cards.load(_cfg(labels_setup), "C0001").trainset_params()["label_method"] == "arbiter/1"


# --- Machine rows and the filters -------------------------------------------------------------------------------------

def test_writer_cap_counts_machine_rows():
    """training-set: The per-writer cap"""
    from ghtr import trainset

    machine = [{"id": f"m{i}", "label": f"m{i}", "doc": "d", "writer": "w1", "label_source": "arbiter"}
               for i in range(400)]
    owner = [{"id": f"o{i}", "label": f"o{i}", "doc": "d", "writer": "w1", "label_source": "owner"} for i in range(5)]
    kept, out = trainset.cap_writers(machine + owner, 300)              # 300: the owner's cap (Q14)
    assert sum(1 for r in kept if r["label_source"] == "arbiter") == 300 and len(out) == 100
    assert all(o in kept for o in owner)                                  # owner-typed lines are never capped


def test_rows_without_a_writer_are_counted_not_capped_as_one_writer():
    """training-set: The per-writer cap

    A machine row whose writer is not known is not one writer called "unknown": the cap cannot apply to it, so it is
    kept and counted (the approved run's matched rows have no writer: 25,128 of 26,910)."""
    from ghtr import trainset

    machine = [{"id": f"m{i}", "label": f"m{i}", "doc": "d", "writer": None, "label_source": "base"} for i in range(400)]
    kept, out = trainset.cap_writers(machine, 300)
    assert len(kept) == 400 and out == []
    assert trainset.without_writer(machine) == 400


def test_never_train_removes_machine_rows(labels_setup):
    """training-set: The old never-train list"""
    labels_setup["put"]([_row()])
    (labels_setup["records_root"] / "never_train.toml").write_text(
        '[documents.docB]\nreason = "kept from the retired old ruler"\nsource = "decision:D0001"\n', encoding="utf-8")
    ts = _build(labels_setup)
    assert not _by_label(ts, "docB/p1/l02")
    assert ts.plan["never_train"]["rows_out"] == 1 and ts.plan["never_train"]["owner_rows_kept"] == 1


# --- Every number has its source --------------------------------------------------------------------------------------

def test_threshold_needs_a_source(labels_setup):
    """labels: Weak-agreement lines"""
    from ghtr import catalogue

    labels_setup["put"]([_row()], threshold_source='""')
    with pytest.raises(catalogue.BuildStopped, match=r"label method arbiter/1: its threshold has no source"):
        _catalogue(labels_setup)


# --- Lines left out are kept, counted and listed ----------------------------------------------------------------------

def test_machine_accounting_sums(labels_setup):
    """labels: Weak-agreement lines"""
    from ghtr import trainset

    labels_setup["put"]([_row(), _row("docA/p1/l01", text="სხვა რამ")])
    ts = _build(labels_setup)
    machine = ts.plan["machine"]
    assert machine["lines_with_readings"] == 2 and machine["rows"] == 1
    assert machine["out"] == {"owner text first": 1}
    assert machine["rows"] + sum(machine["out"].values()) == machine["lines_with_readings"]
    assert [(x["label"], x["reason"]) for x in ts.machine_out] == [("docA/p1/l01", "owner text first")]
    labels_setup["put"]([_row(agreement=0.5)])
    ts = _build(labels_setup)
    assert ts.plan["machine"]["out"] == {"weak agreement (below 0.8)": 1}
    trainset.write(_cfg(labels_setup), ts)
    listed = (labels_setup["output_root"] / "trainsets" / "ts1" / "machine_out.jsonl").read_text(encoding="utf-8")
    assert json.loads(listed.splitlines()[0])["reason"] == "weak agreement (below 0.8)"


def test_known_bad_line_lost_without_a_reason(labels_setup, monkeypatch):
    """labels: Weak-agreement lines"""
    from ghtr import trainset

    labels_setup["put"]([_row(), _row("docA/p1/l01", text="სხვა რამ")])
    real = trainset.machine_outcome
    monkeypatch.setattr(trainset, "machine_outcome",
                        lambda line, *a: (None, None) if line["label"] == "docB/p1/l02" else real(line, *a))
    with pytest.raises(trainset.TrainSetError, match=r"machine labels: 2 lines with readings, 1 accounted for"):
        _build(labels_setup)


# --- The card: sheet and job start ------------------------------------------------------------------------------------

def _machine_card(setup, masks):
    """The sample card using arbiter/1, with its change listed."""
    path = setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("weights = { confirmed = 6, unconfirmed = 2 }\n",
                        'weights = { confirmed = 6, unconfirmed = 2, machine = 1 }\nlabel_method = "arbiter/1"\n'
                        f"arbiter_masks = {str(masks).lower()}\n")
    text = text.replace('differences = ["first card: nothing to compare with"]',
                        'differences = ["first card: nothing to compare with", '
                        '"label method arbiter/1: no masks on the new labels"]')
    text = text.replace("[sources]\n", '[sources]\nlabel_method = "the sample"\narbiter_masks = "the sample"\n')
    path.write_text(text, encoding="utf-8")


def _card_ready(setup, masks, approve=True):
    from ghtr import cards, testset, trainset

    setup["put"]([_row()])
    _machine_card(setup, masks)
    cfg = _cfg(setup)
    cat, now = _catalogue(setup)
    tests_home = setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, now, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), now))
    sheet = cards.make_sheet(cfg, card, tests_home)
    if approve:
        cards.approve(cfg, "C0001", words="made-up words for the sample: yes, run it", via="the test")
    return cfg, card, sheet, tests_home


def test_sheet_shows_machine_rows(labels_setup):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards
    from ghtr.loader import read_manifest

    _, _, sheet, _ = _card_ready(labels_setup, masks=True, approve=False)
    rows = [r for r in read_manifest(labels_setup["output_root"] / "trainsets" / "C0001-train", "train")
            if r["label_source"] != "owner"]
    assert [s["id"] for s in sheet["machine"]] == [r["id"] for r in cards.pick(rows, "C0001")]   # same sampling
    [item] = sheet["machine"]
    assert (item["label_source"], item["text"]) == ("arbiter", L03)
    assert item["greyed"] == L03[:6] and item["target"] == L03[6:]       # the masked span, as the model gets it


def test_known_bad_sheet_without_machine_rows(labels_setup, monkeypatch):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards

    monkeypatch.setattr(cards, "machine_entries", lambda *a, **k: [])
    with pytest.raises(cards.CardError, match=r"C0001: the card trains on machine labels, but its sheet shows none"):
        _card_ready(labels_setup, masks=False, approve=False)


@pytest.mark.parametrize("masks, planted, message", [
    (True, lambda doubt, text, on: [], r"^labels: the card masks doubtful spans, but 0 of 1 machine rows with doubtful "
                                       r"spans reach the model masked"),
    (False, lambda doubt, text, on: list(doubt), r"^labels: the card leaves doubtful spans unmasked, but 1 machine "
                                                 r"rows reach the model masked"),
])
def test_known_bad_masks_differ_from_the_card(labels_setup, monkeypatch, tmp_path, masks, planted, message):
    """labels: Doubtful parts of machine labels
    Known-bad: masks reaching the model differ from the card"""
    __import__("torch")
    from ghtr import train, trainset

    monkeypatch.setattr(trainset, "machine_mask", planted)                # the set disagrees with its card
    if masks:      # since 2026-12-01 the set build itself counts the readings with doubt and stops first
        with pytest.raises(trainset.TrainSetError, match=r"^masks: 1 entered row's reading carries doubt, 0 rows"):
            _card_ready(labels_setup, masks)
        return
    cfg, _, _, _ = _card_ready(labels_setup, masks)
    with pytest.raises(train.TrainingStopped, match=message):
        train.run(cfg, "C0001", tmp_path / "run")
    assert not (tmp_path / "run" / "curve.jsonl").exists()


def test_receipt_states_the_labels(labels_setup):
    """labels: Doubtful parts of machine labels"""
    __import__("torch")
    from ghtr import cards, train

    cfg, _, _, _ = _card_ready(labels_setup, masks=True)
    receipt = train.receipt(cfg, cards.load(cfg, "C0001"))
    assert receipt["labels"] == {"method": "arbiter/1", "arbiter_masks": True, "machine_rows": 1,
                                 "rows_with_doubt": 1, "rows_doubt_masked": 1}


# --- Readings that match no line are listed, not only counted ---------------------------------------------------------

def test_readings_without_a_line_are_listed(labels_setup, tmp_path):
    """labels: Order of truth for a training label"""
    from ghtr import catalogue

    stray = _row("docZ/p9/l01", cut="k111111111111")
    labels_setup["put"]([_row(), stray])
    cat, _ = _catalogue(labels_setup)
    assert cat.record["machine_labels"]["without_a_line"] == [
        {"line": "docZ/p9/l01", "method": "arbiter/1", "cut": "k111111111111"}]
    folder = tmp_path / "built"
    folder.mkdir()
    catalogue.write(folder, cat)
    listed = [json.loads(x) for x in (folder / "machine_without_a_line.jsonl").read_text(encoding="utf-8").splitlines()]
    assert listed == cat.record["machine_labels"]["without_a_line"]


def test_cli_says_readings_without_a_line_first(labels_setup, capsys):
    """labels: Order of truth for a training label"""
    from datetime import datetime, timezone

    from ghtr.cli import main

    labels_setup["put"]([_row(), _row("docZ/p9/l01", cut="k111111111111")])
    cfg = str(labels_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp = stamp_for(labels_setup["records_root"] / "ledger", labels_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", cfg]) == 0
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith("1 machine reading matches no catalogue line: listed in ")
    assert first.endswith("machine_without_a_line.jsonl")
