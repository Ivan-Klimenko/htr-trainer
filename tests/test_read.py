"""reading: Read the way the model trained; No 160 px bridge reads; Reads say how they were made; No picture kind by
default; The reading rule handed to the bot.

`reading.read(cfg, train_run, test_version, folder)` reads a registered test version with a trained model: each picture
of the version through the model's own processor, after checking that the version's picture kind is the one the model
trained on (its own view, taken from its training set's plan, never from a list of names). The read folder holds
read.json (model, its hash, its card, its own view, the read height, the test version, the package version) and
reads.jsonl (one row per test line: id, label, set, the owner's text, the reading). `reading.check_read_file(folder)`
refuses a read without its record; scoring calls it. `reading.export_bot_rule` writes the reading rule for the bot's
own project. Averaged models (their view from their members) come with the soups link.
"""
import hashlib
import inspect
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)


@pytest.fixture
def trained(sample_setup, tmp_path):
    """The sample card trained (a 20-step tiny model) and the current test version registered."""
    from ghtr import cards, catalogue, testset, train, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words: run the sample card", via="the test")
    run = tmp_path / "train"
    train.run(cfg, "C0001", run)
    return {"cfg": cfg, "run": run, "tests_home": tests_home, "tmp": tmp_path, "output": sample_setup["output_root"],
            "catalogue": cat}


def _read(trained, name="reads"):
    from ghtr import reading

    return reading.read(trained["cfg"], trained["run"], "current", trained["tmp"] / name)


# --- Read the way the model trained ---------------------------------------------------------------------------------

def test_reader_uses_training_loader(trained):
    """reading: Read the way the model trained"""
    from PIL import Image

    from ghtr import models, testset

    record = _read(trained)
    assert (record["view"], record["read_height"]) == ("T/1", 32)
    assert record["test_version"] == "test_v1" and record["model_sha256"] == json.loads(
        (trained["run"] / "result.json").read_text())["model_sha256"]
    rows, _ = testset.read_version(trained["tests_home"], "test_v1")
    model = models.load(trained["run"] / "model.pt")
    expected = model.read([Image.open(trained["tests_home"] / "test_v1" / r["picture"]) for r in rows])
    reads = [json.loads(x) for x in (trained["tmp"] / "reads" / "reads.jsonl").read_text().splitlines()]
    assert [r["read"] for r in reads] == expected
    assert [(r["label"], r["set"], r["text"]) for r in reads] == [(r["label"], r["set"], r["text"]) for r in rows]


def test_own_view_from_training(trained):
    """reading: Read the way the model trained
    Known-bad: a model trained on V2 that is on no list"""
    from ghtr import reading

    assert reading.own_view(trained["cfg"], trained["run"]) == "T/1"   # from the training set's plan, not a list


def test_known_bad_version_of_another_picture_kind(trained):
    """reading: Read the way the model trained
    Known-bad: a V2-trained model read at 160 px"""
    from ghtr import reading, testset

    v = testset.build(trained["cfg"], trained["catalogue"], NOW, trained["tests_home"])
    v.record["picture_kind"] = "v2/1"                               # a registered version made of other pictures
    testset.register(trained["tests_home"], v)
    with pytest.raises(reading.ReadError, match="test_v2 has pictures of kind v2/1; the model trained on T/1"):
        _read(trained)


# An averaged model's view: tests/test_soups.py::test_averaged_model_view_from_its_members


# --- No 160 px reads; no default kind -------------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason="corrected for the official read as labelled (owner, 2026-12-01); needs T1b code")
def test_no_fixed_160_mode(capsys):
    """reading: No 160 px bridge reads"""
    from ghtr import reading

    assert set(inspect.signature(reading.read).parameters) == {"cfg", "train_run", "test_version", "folder", "read"}
    # corrected 2026-12-01: the read mode (official "as labelled" / "own rule"), never a size


def test_the_read_command_offers_no_size():
    """reading: No 160 px bridge reads"""
    from ghtr.cli import parser

    help_text = parser()._subparsers._group_actions[0].choices["read"].format_help()
    assert "height" not in help_text and "160" not in help_text and "size" not in help_text


def test_no_picture_kind_default(trained):
    """reading: No picture kind by default"""
    from ghtr import reading

    plan = trained["output"] / "trainsets" / "C0001-train" / "plan.json"
    data = json.loads(plan.read_text(encoding="utf-8"))
    del data["picture_kind"]
    plan.chmod(0o644)
    plan.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(reading.ReadError, match="the model's training set states no picture kind"):
        _read(trained)


# --- Reads say how they were made -----------------------------------------------------------------------------------

def test_read_record_required(trained):
    """reading: Reads say how they were made
    Known-bad: a read file without its view"""
    from ghtr import reading

    _read(trained)
    folder = trained["tmp"] / "reads"
    assert reading.check_read_file(folder)["view"] == "T/1"
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    for field in ("model_sha256", "view", "read_height", "test_version", "package"):
        assert field in record
    del record["view"]
    (folder / "read.json").chmod(0o644)
    (folder / "read.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(reading.ReadError, match="reads: no view recorded"):
        reading.check_read_file(folder)


# --- The reading rule for the bot -----------------------------------------------------------------------------------

def test_bot_rule_export(trained):
    """reading: The reading rule handed to the bot"""
    from ghtr import reading

    path = reading.export_bot_rule(trained["cfg"], trained["run"], trained["tmp"] / "bot_rule.json")
    rule = json.loads(path.read_text(encoding="utf-8"))
    assert rule["model_sha256"] == json.loads((trained["run"] / "result.json").read_text())["model_sha256"]
    assert (rule["picture_kind"], rule["letter_height"]) == ("T/1", 32)
    assert rule["prompt"] == "none (a CTC model reads no prompt)"
    assert rule["status"] == "a proposal: the bot changes its model only on the owner's word"


# --- Command --------------------------------------------------------------------------------------------------------

def test_cli_read(trained, capsys):
    """reading: Reads say how they were made"""
    import shutil

    from ghtr.cli import main

    target = trained["output"] / "train" / "sample"
    shutil.copytree(trained["run"], target)
    capsys.readouterr()
    assert main(["read", "--train", "sample", "--test", "current", "--name", "r1",
                 "--config", str(trained["cfg"].path)]) == 0
    assert capsys.readouterr().out.strip() == "read r1: 1 lines of test_v1 by model sample (view T/1, height 32)"


@pytest.mark.xfail(strict=True, reason="corrected for the official read as labelled (owner, 2026-12-01); needs T1b code")
def test_reader_and_trainer_give_the_model_the_same_input(trained, monkeypatch):
    """reading: Read the way the model trained"""
    from ghtr import loader, models, reading, testset

    # corrected 2026-12-01 (the owner's test rule): the official read makes each picture from page and outline as
    # labelled; "the same input" is that picture, equal by hash to the version's registered plain picture, through
    # the trainer's own processor.
    calls = {"official_picture": 0, "processor": 0}
    real_official, real_processor = reading.official_picture, models.PROCESSORS["tiny-sample"]

    def spy_official(cfg, version, row):
        calls["official_picture"] += 1
        return real_official(cfg, version, row)

    def spy_processor(image):
        calls["processor"] += 1
        return real_processor(image)

    monkeypatch.setattr(reading, "official_picture", spy_official)
    monkeypatch.setitem(models.PROCESSORS, "tiny-sample", spy_processor)
    _read(trained)
    monkeypatch.undo()
    rows, _ = testset.read_version(trained["tests_home"], "test_v1")
    assert calls["official_picture"] == len(rows) and calls["processor"] >= len(rows)
    rows, version = testset.read_version(trained["tests_home"], "test_v1")   # the version record
    for row in rows:                                               # made from page and outline = registered, by hash
        made, _ = reading.official_picture(trained["cfg"], version, row)
        stored = (trained["tests_home"] / "test_v1" / row["picture"]).read_bytes()
        assert hashlib.sha256(made).hexdigest() == hashlib.sha256(stored).hexdigest()
    reads = [json.loads(x) for x in (trained["tmp"] / "reads" / "reads.jsonl").read_text().splitlines()]
    for row, got in zip(rows, reads):                              # the trainer's two functions on the same picture
        made = models.model_input("tiny-sample", loader.open_picture(trained["tests_home"] / "test_v1", row))
        assert got["model_input_sha256"] == made["sha256"]
    record = json.loads((trained["tmp"] / "reads" / "read.json").read_text())
    assert (record["picture_kind"], record["model_input_height"]) == ("T/1", 32)
    reading.check_model_inputs(trained["cfg"], trained["tmp"] / "reads")


@pytest.mark.xfail(strict=True, reason="corrected for the official read as labelled (owner, 2026-12-01); needs T1b code")
def test_known_bad_reader_that_resizes_first(trained, monkeypatch):
    """reading: Read the way the model trained"""
    from ghtr import reading

    import io

    from PIL import Image

    real_official = reading.official_picture

    def shrinking(cfg, version, row):                              # a reader resizing before the processor
        made, rule = real_official(cfg, version, row)              # corrected 2026-12-01: the official picture
        image = Image.open(io.BytesIO(made))
        out = io.BytesIO()
        image.resize((image.size[0] // 2, image.size[1] // 2)).save(out, format="PNG")
        return out.getvalue(), rule

    monkeypatch.setattr(reading, "official_picture", shrinking)
    _read(trained)
    monkeypatch.undo()
    with pytest.raises(reading.ReadError, match=r"docT/p1/l01: the model input differs from the trainer's"):
        reading.check_model_inputs(trained["cfg"], trained["tmp"] / "reads")
