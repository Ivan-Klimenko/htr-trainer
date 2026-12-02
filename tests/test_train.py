"""training: Start receipt; One seed first; Early band and stop-both; Saved model and evaluation; The same model
evaluated by any code gives the same numbers; The environment is recorded and compared; Every model provides one
interface. cards: Sheets show the model's actual input; Proof after the run.

Level 1 runs the tiny model ("tiny-sample": a small CRNN with CTC loss, written in the package, random weights from the
seed) on one CPU thread. `ghtr.models.get(name)` gives a model's interface: processor (with named settings), target
(with its doubt rule), loss, save / load (with a hash), read. `train.receipt(cfg, card)` writes what the job actually
loads, before any model exists; `train.run(cfg, card_id, folder)` trains, logs the curve, keeps the card's checkpoints,
chooses one by validation and saves it. The guards are functions over curves and queue records. PyTorch is imported only
inside these tests: it is not installed until the owner allows the download.
"""
import json
import math
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


@pytest.fixture
def ready(sample_setup, tmp_path):
    """The sample card's training set built, its sheet made and approved, the test version current."""
    __import__("torch")                     # not installed until the owner allows it: an expected failure

    from ghtr import cards, catalogue, testset, trainset

    cfg = _cfg(sample_setup)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger",
                        EXPORTS + ("export_5.json",))   # corrected 2026-12-01: the test line is an owner cut, as in the real test
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home, picture_kind="T/1"))  # corrected 2026-12-02: a version made in T/1 on purpose (the build's default is now T/2)
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words: run the sample card", via="the test")
    return {"cfg": cfg, "card": card, "tmp": tmp_path, "catalogue": cat, "tests_home": tests_home,
            "records": sample_setup["records_root"]}


def _run(ready, name="run"):
    from ghtr import train

    return train.run(ready["cfg"], "C0001", ready["tmp"] / name)


# --- The model interface --------------------------------------------------------------------------------------------

def test_model_interface(ready):
    """training: Every model provides one interface"""
    from PIL import Image

    from ghtr import models

    model = models.get("tiny-sample", charset="აბგ", seed=1)
    assert model.processor_settings() == {"height": 32, "grey": True, "keep_aspect": True, "pad": "to the batch"}
    assert model.doubt_rule == "drop masked characters from the target"
    assert model.target("ა⁇ბ", [[1, 2]]) == model.target("აბ", [])
    image = Image.new("RGB", (120, 40), (255, 255, 255))
    assert tuple(model.processor(image).shape[-2:])[0] == 32
    path = ready["tmp"] / "m.pt"
    digest = model.save(path)
    again = models.load(path)
    assert again.hash() == digest == model.hash()
    assert again.read([image]) == model.read([image])


# --- Start receipt and environment ----------------------------------------------------------------------------------

def test_receipt_stops_on_difference(ready):
    """training: Start receipt"""
    from ghtr import train

    receipt = train.receipt(ready["cfg"], ready["card"])
    assert receipt["rows"] == {"real": 5, "synthetic": 0, "samples": 30, "repeats": {"6": 5}, "dropped_per_pass": 0}
    assert receipt["validation_rows"] == 2 and receipt["masked_rows"] == 1
    assert receipt["label_sources"] == {"owner": 5}
    assert {k: receipt["recipe"][k] for k in ("lr", "steps", "batch", "seed")} == {
        "lr": 0.003, "steps": 20, "batch": 4, "seed": 1}
    assert receipt["processor"] == {"height": 32, "grey": True, "keep_aspect": True, "pad": "to the batch"}
    assert receipt["starting_model"]["kind"] == "random init" and len(receipt["starting_model"]["sha256"]) == 64
    assert receipt["model_loaded"] is False                             # written before any model exists
    from ghtr import release
    assert receipt["set_built_by"] == receipt["package"] == release.stamp()   # here one release built and runs


def test_known_bad_wrong_starting_model(ready, monkeypatch):
    """training: Start receipt
    Known-bad: the right training set with the wrong starting model"""
    from ghtr import train

    monkeypatch.setattr(train, "starting_model_hash", lambda cfg, card: "0" * 64)
    with pytest.raises(train.TrainingStopped, match=r"^init: "):
        train.run(ready["cfg"], "C0001", ready["tmp"] / "run")
    assert not (ready["tmp"] / "run" / "model.pt").exists()


def test_environment_in_receipt(ready, monkeypatch):
    """training: The environment is recorded and compared
    Known-bad: a library upgraded between the card and the run"""
    import torch

    from ghtr import train

    receipt = train.receipt(ready["cfg"], ready["card"])
    from importlib.metadata import version

    assert receipt["environment"]["torch"] == version("torch")              # the distribution, compared with the card
    assert receipt["environment"]["torch_runtime"] == torch.__version__     # the runtime string, recorded
    assert {"python", "pillow", "ghtr"} <= set(receipt["environment"])
    monkeypatch.setattr(train, "installed_versions", lambda: {**receipt["environment"], "torch": "0.0.1"})
    with pytest.raises(train.TrainingStopped, match=r"^environment: torch 0\.0\.1"):
        train.run(ready["cfg"], "C0001", ready["tmp"] / "run")




def test_a_build_tag_is_not_another_version(ready):
    """training: The environment is recorded and compared

    Known-bad: a library upgraded between the card and the run
    A pinned library is compared by its distribution version (the package records: torch 2.14.1 on the Mac and on
    Linux); the runtime string with its local build tag (torch.__version__ = 2.14.1+cu130 on the server) is recorded
    beside it and never compared. Another distribution version is refused."""
    from ghtr import train

    pinned = ready["card"].value("torch")
    got = train.receipt(ready["cfg"], ready["card"])
    assert {"torch", "torch_runtime"} <= set(got["environment"])
    got["environment"].update(torch=pinned, torch_runtime=f"{pinned}+cu130")
    train.check_receipt(ready["cfg"], ready["card"], got)
    got["environment"].update(torch="9.9.9", torch_runtime="9.9.9+cu130")
    with pytest.raises(train.TrainingStopped, match=r"^environment: torch 9\.9\.9 installed \(runtime 9\.9\.9\+cu130\), "
                                                    r"the card names "):
        train.check_receipt(ready["cfg"], ready["card"], got)


def test_checkpoint_choice_never_uses_test(ready, sample_setup):
    """training: Saved model and evaluation"""
    result = _run(ready)
    curve = [json.loads(x) for x in (ready["tmp"] / "run" / "curve.jsonl").read_text().splitlines()]
    val = {c["step"]: c["validation_loss"] for c in curve if "validation_loss" in c}
    assert sorted(val) == [5, 10, 15, 20]
    assert result["chosen"] == min((10, 20), key=lambda s: (val[s], s))
    assert result["chosen_by"] == "lowest validation loss on real validation rows"
    assert "test" not in json.dumps(result["inputs"])                    # no test version among the inputs


def test_known_bad_test_lines_as_validation(ready, monkeypatch):
    """training: Saved model and evaluation"""
    from ghtr import train

    monkeypatch.setattr(train, "validation_rows", lambda cfg, card: [{"label": "docT/p1/l01", "doc": "docT"}])
    with pytest.raises(train.TrainingStopped, match=r"^validation: docT/p1/l01 is a test line"):
        train.run(ready["cfg"], "C0001", ready["tmp"] / "run")


# --- A short training -----------------------------------------------------------------------------------------------

def test_loss_is_finite_and_goes_down(ready):
    """training: Saved model and evaluation"""
    _run(ready)
    curve = [json.loads(x) for x in (ready["tmp"] / "run" / "curve.jsonl").read_text().splitlines()]
    losses = [c["loss"] for c in curve if "loss" in c]
    assert len(losses) == 20 and all(math.isfinite(x) for x in losses)
    assert sum(losses[-5:]) / 5 < sum(losses[:5]) / 5


def test_same_seed_same_numbers_on_cpu(ready):
    """training: The same model evaluated by any code gives the same numbers"""
    a, b = _run(ready, "a"), _run(ready, "b")
    assert (ready["tmp"] / "a" / "curve.jsonl").read_bytes() == (ready["tmp"] / "b" / "curve.jsonl").read_bytes()
    assert a["model_sha256"] == b["model_sha256"]


def test_same_model_same_eval(ready):
    """training: The same model evaluated by any code gives the same numbers"""
    from ghtr import models, train

    result = _run(ready)
    model = models.load(ready["tmp"] / "run" / "model.pt")
    assert model.hash() == result["model_sha256"]
    rows = train.validation_rows(ready["cfg"], ready["card"])
    assert train.evaluate(model, rows, 2) == train.evaluate(models.load(ready["tmp"] / "run" / "model.pt"), rows, 2)


# --- Guards ---------------------------------------------------------------------------------------------------------

def test_band_stops_run():
    """training: Early band and stop-both
    Known-bad: validation loss 0.55 at step 250"""
    from ghtr import train

    curve = [{"step": 250, "validation_loss": 0.55}]
    assert train.band_check(curve, {250: (0.30, 0.50)}) == "validation loss 0.55 at step 250 is outside the band 0.30–0.50"
    assert train.band_check([{"step": 250, "validation_loss": 0.40}], {250: (0.30, 0.50)}) is None


def test_pair_stops_both(sample_setup):
    """training: Early band and stop-both"""
    import sys

    from ghtr import queue, release

    cfg = _cfg(sample_setup)
    step = lambda code: [{"name": "train", "command": [sys.executable, "-c", code], "writes": []}]   # noqa: E731
    for name, code in (("P-s1", "raise SystemExit(4)"), ("P-s2", "pass")):
        queue.add(cfg, {"name": name, "kind": "other", "version": release.stamp(), "steps": step(code), "freeze": [],
                        "wait_for": [], "package": "P"})
    queue.work_once(cfg, "cpu")
    assert queue.status(cfg)["failed"] == ["P-s1", "P-s2"]
    s2 = json.loads((sample_setup["output_root"] / "queue" / "failed" / "P-s2.json").read_text())
    assert s2["reason"] == "stopped: P-s1 of package P failed"


def test_further_seeds_wait(sample_setup, tmp_path):
    """training: One seed first"""
    import sys

    from ghtr import queue, release

    cfg = _cfg(sample_setup)
    first_eval = tmp_path / "s1" / "first_evaluation.json"
    queue.add(cfg, {"name": "s2", "kind": "other", "version": release.stamp(), "freeze": [], "wait_for": [],
                    "wait_for_files": [str(first_eval)],
                    "steps": [{"name": "train", "command": [sys.executable, "-c", "pass"], "writes": []}]})
    assert queue.work_once(cfg, "cpu") is None
    first_eval.parent.mkdir()
    first_eval.write_text("{}", encoding="utf-8")
    assert queue.work_once(cfg, "cpu") == "s2"


# --- Sheet and proof ------------------------------------------------------------------------------------------------

def test_sheet_shows_the_processors_output(ready, sample_setup):
    """cards: Sheets show the model's actual input"""
    from ghtr import cards

    [folder] = (sample_setup["records_root"] / "sheets" / "C0001").iterdir()
    sheet = json.loads((folder / "sheet.json").read_text(encoding="utf-8"))
    assert all(entry["model_input"]["height"] == 32 for entry in sheet["training"])
    cards.check_sheet_input(ready["cfg"], ready["card"], sheet)
    sheet["training"][0]["model_input"]["sha256"] = "0" * 64                # a picture taken before the resize
    with pytest.raises(cards.CardError, match="is not the processor's output"):
        cards.check_sheet_input(ready["cfg"], ready["card"], sheet)


def test_proof_names_differences(ready):
    """cards: Proof after the run"""
    from ghtr import cards

    _run(ready)
    proof = cards.proof(ready["cfg"], "C0001", ready["tmp"] / "run")
    assert proof["differences"] == []
    receipt = ready["tmp"] / "run" / "receipt.json"
    data = json.loads(receipt.read_text(encoding="utf-8"))
    data["recipe"]["steps"] = 30
    receipt.chmod(0o644)
    receipt.write_text(json.dumps(data), encoding="utf-8")
    assert cards.proof(ready["cfg"], "C0001", ready["tmp"] / "run")["differences"] == ["steps: planned 20, ran 30"]



# --- Review notes of link 8b (htr-e8) -------------------------------------------------------------------------------


def _variant(ready, *edits):
    """A new version of the sample card (with its own training set name), built, shown and approved."""
    from ghtr import cards, trainset

    path = ready["records"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace('trainset = "C0001-train"', 'trainset = "C0001-train-v2"')
    for old, new in edits:
        assert old in text, old
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    card = cards.load(ready["cfg"], "C0001")
    trainset.write(ready["cfg"], trainset.build(ready["cfg"], ready["catalogue"], card.trainset,
                                                card.trainset_params(), NOW))
    cards.make_sheet(ready["cfg"], card, ready["tests_home"])
    cards.approve(ready["cfg"], "C0001", words="made-up words: run the variant", via="the test")
    return card


def test_validation_roles_come_from_the_build(ready):
    """training: Saved model and evaluation"""
    from ghtr import train

    split = ready["records"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8").replace('role = "validation"', 'role = "training"'),
                     encoding="utf-8")                                   # edited after the training set was built
    receipt = train.receipt(ready["cfg"], ready["card"])
    assert receipt["split"]["docV"]["role"] == "validation"              # the build's split, from the plan


def test_choice_rule_is_the_cards(ready):
    """training: Saved model and evaluation"""
    from ghtr import train

    scores = {5: 3.0, 10: 1.0, 15: 2.5, 20: 2.0}
    assert train.choose("lowest validation loss on real validation rows", scores, [10, 20]) == 10
    assert train.choose("last", scores, [10, 20]) == 20
    _variant(ready, ('choose = "lowest validation loss on real validation rows"', 'choose = "last"'))
    result = _run(ready)
    assert (result["chosen"], result["chosen_by"]) == (20, "last")


def test_known_bad_unknown_choice_rule(ready):
    """training: Saved model and evaluation"""
    from ghtr import train

    _variant(ready, ('choose = "lowest validation loss on real validation rows"', 'choose = "best-ish"'))
    with pytest.raises(train.TrainingStopped, match=r"^card: choose 'best-ish' is not a known rule"):
        _run(ready)
    assert not (ready["tmp"] / "run" / "curve.jsonl").exists()


def test_choice_names_the_rows_it_chooses_on(ready):
    """training: Saved model and evaluation"""
    from ghtr import train

    assert set(train.CHOICES) == {"lowest validation loss on real validation rows", "last", train.MEAN_RULE}
    receipt = train.receipt(ready["cfg"], ready["card"])
    assert receipt["validation"] == {"read": ["real"], "chooses": "real"}


def test_known_bad_choice_on_synthetic_validation(ready):
    """training: Saved model and evaluation"""
    from ghtr import train

    _variant(ready, ('choose = "lowest validation loss on real validation rows"', 'choose = "lowest validation loss on synthetic validation rows"'))
    with pytest.raises(train.TrainingStopped, match=r"^card: choose 'lowest validation loss on synthetic validation "
                                                    r"rows': the checkpoint is chosen on real validation rows only; "
                                                    r"synthetic validation is a logged curve"):
        _run(ready)


def test_known_bad_checkpoint_without_validation(ready):
    """training: Saved model and evaluation"""
    from ghtr import train

    # since 2026-12-01 a checkpoint off the cadence is validated by construction; a checkpoint past the last step
    # still has no validation
    _variant(ready, ("checkpoints = [10, 20]", "checkpoints = [10, 25]"))
    with pytest.raises(train.TrainingStopped, match=r"^card: checkpoint 25 has no validation at that step"):
        _run(ready)
    assert not (ready["tmp"] / "run" / "curve.jsonl").exists()


def test_band_on_the_card_stops_the_run(ready):
    """training: Early band and stop-both"""
    from ghtr import train

    receipt = train.receipt(ready["cfg"], ready["card"])
    assert receipt["band"] == "none - first seed of this family"
    _variant(ready, ("augmentation = \"none\"\n", "augmentation = \"none\"\nband = { 5 = [0.0, 0.1] }\n"),
             ('augmentation = "the sample card', 'band = "a band no run can meet (planted)"\naugmentation = "the sample card'))
    with pytest.raises(train.TrainingStopped, match=r"^band: validation loss [0-9.]+ at step 5 is outside the band "
                                                    r"0\.00–0\.10"):
        _run(ready)
    assert not (ready["tmp"] / "run" / "model.pt").exists()


def test_receipt_names_its_files_and_augmentation(ready, sample_setup):
    """training: Start receipt"""
    import hashlib

    from ghtr import train

    folder = sample_setup["output_root"] / "trainsets" / "C0001-train"
    receipt = train.receipt(ready["cfg"], ready["card"])
    assert receipt["files"] == {name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
                                for name in ("plan.json", "rows.jsonl", "validation.jsonl", "synthetic.jsonl",
                                             "synthetic_validation.jsonl", "machine_out.jsonl")}
    assert receipt["recipe"]["augmentation"] == "none"
    rows = folder / "rows.jsonl"
    rows.chmod(0o644)
    rows.write_text(rows.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(train.TrainingStopped, match=r"^files: rows\.jsonl differs from the plan"):
        _run(ready)


def test_determinism_is_an_explicit_level_one_setting(ready):
    """training: Every model provides one interface"""
    import torch

    from ghtr import models, train

    torch.use_deterministic_algorithms(False)
    models.get("tiny-sample", charset="აბ", seed=1)
    assert torch.are_deterministic_algorithms_enabled() is False         # fetching a model changes nothing global
    assert train.receipt(ready["cfg"], ready["card"])["determinism"] == (
        "level 1: deterministic algorithms, one CPU thread")


# --- The old approved recipe as card values (htr-e8, the night of 30 November) ----------------------------------------

AUG = 'augmentation = "none"\n'
AUG_SOURCE = 'augmentation = "the sample card trains on the pictures as they are"\n'


def _recipe(ready, **values):
    """The sample card with recipe values set (each with a made-up source; a value already on the card is replaced),
    built, shown and approved."""
    path = ready["records"] / "cards" / "C0001.toml"
    path.write_text("".join(line for line in path.read_text(encoding="utf-8").splitlines(keepends=True)
                            if line.split(" = ")[0] not in values), encoding="utf-8")
    lines = "".join(f"{k} = {json.dumps(v)}\n" for k, v in values.items())
    sources = "".join(f'{k} = "this test"\n' for k in values)
    return _variant(ready, (AUG, AUG + lines), (AUG_SOURCE, AUG_SOURCE + sources))


OLD = {"optimizer": "adamw", "weight_decay": 0.0, "schedule": "one cycle", "warmup_share": 0.25, "start_div": 25.0,
       "end_div": 10000.0, "clip_norm": 1.0, "vision_rate": 0.2, "sampler": "passes, last partial batch dropped"}


def test_the_old_recipe_runs_as_card_values(ready):
    """training: Start receipt

    The optimiser and its weight decay, the rate schedule with its warm-up and its start and end divisors, clipping by
    norm, the vision parameters' rate and the sampler are card values; the receipt records them; the curve records the
    rate of every step, and it is the scheduler's own sequence for those values (torch's OneCycleLR, built apart)."""
    import torch

    from ghtr import train

    card = _recipe(ready, **OLD)
    got = train.receipt(ready["cfg"], card)
    assert {k: got["recipe"][k] for k in OLD} == OLD
    _run(ready)
    rates = [p["lr"] for p in map(json.loads, (ready["tmp"] / "run" / "curve.jsonl").read_text().splitlines())
             if "lr" in p]
    probe = torch.optim.AdamW([torch.nn.Parameter(torch.zeros(1))], lr=card.value("lr"))
    reference = torch.optim.lr_scheduler.OneCycleLR(probe, max_lr=card.value("lr"), total_steps=card.value("steps"),
                                                    pct_start=0.25, div_factor=25.0, final_div_factor=10000.0)
    want = []
    for _ in range(card.value("steps")):
        want.append(probe.param_groups[0]["lr"])
        probe.step()
        reference.step()
    assert rates == pytest.approx(want, rel=1e-12)


@pytest.mark.parametrize("name, value, message", [
    ("optimizer", "sgd", "optimizer 'sgd' is not one of: adam; adamw"),
    ("schedule", "linear", "schedule 'linear' is not one of: constant; one cycle"),
    ("sampler", "random", "sampler 'random' is not one of: passes, continued; passes, last partial batch dropped")])
def test_an_unknown_recipe_value_is_refused_at_the_receipt(ready, name, value, message):
    """training: Start receipt"""
    from ghtr import train

    card = _recipe(ready, **{**OLD, name: value})
    with pytest.raises(train.TrainingStopped, match=f"^card: {message}"):
        train.check_receipt(ready["cfg"], card, train.receipt(ready["cfg"], card))


def test_vision_parameters_get_their_own_rate():
    """training: Start receipt"""
    import torch

    from ghtr import train

    net = torch.nn.ModuleDict({"visual": torch.nn.Linear(2, 2), "language_model": torch.nn.Linear(2, 2)})
    groups = train.parameter_groups(list(net.named_parameters()), lr=1e-3, vision_rate=0.2)
    assert [(g["name"], g["lr"], len(g["params"])) for g in groups] == [("language", 1e-3, 2), ("vision", 2e-4, 2)]


def test_the_last_partial_batch_of_a_pass_is_dropped(ready):
    """training: Start receipt

    The old trainer's sampler: each pass reshuffled, a pass's last partial batch dropped; the receipt says how many
    samples each pass drops, so the old step count is reproduced exactly or the difference is named."""
    from ghtr import train
    from ghtr.loader import read_pass

    card = _recipe(ready, **OLD)
    folder = train.trainset_folder(ready["cfg"], card)
    one_pass = len(list(read_pass(folder)))
    size = card.value("batch")
    drawn = train.batches(folder, size, card.value("seed"), card.value("steps"), card.value("sampler"))
    assert all(len(b) == size for b in drawn)
    per_pass = one_pass // size
    first = [r["id"] for b in drawn[:per_pass] for r in b]
    assert len(set(first)) <= one_pass and len(first) == per_pass * size
    assert train.receipt(ready["cfg"], card)["rows"]["dropped_per_pass"] == one_pass % size


def test_the_mean_of_named_checkpoints_is_a_choice_rule(ready):
    """training: Saved model and evaluation

    The old runs read the mean of the adapter at the last step and 1,000 and 2,000 steps before it: "mean of the
    checkpoints at mean_steps" chooses that mean (exactly, by the model's own mean), the result lists the steps, and a
    card naming a step that is not a saved checkpoint is refused at the receipt."""
    import torch

    from ghtr import models

    _recipe(ready, **OLD, choose="mean of the checkpoints at mean_steps", mean_steps=[10, 20])
    result = _run(ready)
    assert result["chosen"] == "mean of steps 10, 20"
    saved = models.load(ready["tmp"] / "run" / "model.pt").net.state_dict()
    a, b = (torch.load(ready["tmp"] / "run" / f"checkpoint_{s}.pt", weights_only=True) for s in (10, 20))
    for name, tensor in saved.items():
        assert torch.allclose(tensor, (a[name] + b[name]) / 2, atol=1e-7), name
    from ghtr import cards

    path = ready["records"] / "cards" / "C0001.toml"
    path.write_text(path.read_text(encoding="utf-8").replace("mean_steps = [10, 20]", "mean_steps = [10, 15]"),
                    encoding="utf-8")
    # corrected 2026-12-02 (the pre-start check: refused when the card is loaded, before any start); before: the card
    # loaded and train.check_receipt refused it with "card: mean_steps 15 is not a saved checkpoint"
    with pytest.raises(cards.CardError, match=r"^C0001: mean_steps 15 is not among the checkpoints \(10, 20\)"):
        cards.load(ready["cfg"], "C0001")


def test_a_loss_that_is_not_finite_stops_the_run(ready, monkeypatch):
    """training: Early band and stop-both

    A deterministic stop that needs no calibration: a loss that is not a finite number stops the run at that step,
    names it, and saves no model (the queue then stops the other seed of the package)."""
    from ghtr import models, train

    real = models.TinySample.loss
    calls = {"n": 0}

    def poisoned(self, *args):
        calls["n"] += 1
        loss = real(self, *args)
        return loss * float("nan") if calls["n"] == 3 and self.net.training else loss

    monkeypatch.setattr(models.TinySample, "loss", poisoned)
    with pytest.raises(train.TrainingStopped, match="^loss: not a finite number at step 3"):
        _run(ready)
    assert not (ready["tmp"] / "run" / "model.pt").exists()


def test_the_receipt_carries_the_configurations_hash(ready):
    """training: Start receipt

    The machine's configuration is written by hand by its nature: the training set's plan records its sha256, the
    receipt carries it, and a change between the set's build and the run stops the job before any model exists."""
    import hashlib

    from ghtr import train

    cfg, card = ready["cfg"], ready["card"]
    digest = hashlib.sha256(cfg.path.read_bytes()).hexdigest()
    got = train.receipt(cfg, card)
    assert got["config_sha256"] == digest
    plan = json.loads((train.trainset_folder(cfg, card) / "plan.json").read_text(encoding="utf-8"))
    assert plan["config_sha256"] == digest
    cfg.path.write_text(cfg.path.read_text(encoding="utf-8") + "# a hand change\n", encoding="utf-8")
    with pytest.raises(train.TrainingStopped, match=r"^configuration: .* changed since the training set was built"):
        train.check_receipt(cfg, card, train.receipt(cfg, card))


def test_every_checkpoint_has_its_validation_off_the_cadence(sample_setup, tmp_path):
    """training: Saved model and evaluation

    The old run saved at the end and 1,000 and 2,000 steps before it, whatever its cadence; the trainer validates at
    every checkpoint step (and at the last step) as well as at the cadence, so a checkpoint off the cadence has its
    validation by construction."""
    __import__("torch")
    from ghtr import cards, catalogue, testset, train, trainset

    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8")
    assert "checkpoints = [10, 20]" in text
    path.write_text(text.replace("checkpoints = [10, 20]", "checkpoints = [7, 20]"), encoding="utf-8")
    cfg = _cfg(sample_setup)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words: run the sample card", via="the test")
    train.run(cfg, "C0001", tmp_path / "run")
    curve = [json.loads(x) for x in (tmp_path / "run" / "curve.jsonl").read_text(encoding="utf-8").splitlines()]
    validated = {p["step"] for p in curve if "validation_loss" in p}
    assert {5, 7, 10, 15, 20} <= validated




def test_the_worst_batch_check_records_its_rows_and_verdict(ready, capsys):
    """training: Start receipt

    Before the seeds, one optimizer step on the set's largest pictures as the model receives them (the batch the
    sampler could at worst draw), its peak memory recorded against the device's total; on a CPU the peak is not
    measured and says so."""
    import torch

    from ghtr import train
    from ghtr.cli import main

    assert main(["train", "check", "--card", "C0001", "--name", "check1", "--config", str(ready["cfg"].path)]) == 0
    record = json.loads((ready["cfg"].output_root / "train-checks" / "check1" / "check.json").read_text(encoding="utf-8"))
    assert record["card"] == "C0001" and record["batch"] == ready["card"].value("batch")
    assert len(record["rows"]) == min(ready["card"].value("batch"), 5)          # the sample set has 5 real rows
    areas = [r["pixels"] for r in record["rows"]]
    assert areas == sorted(areas, reverse=True)
    if torch.cuda.is_available():                     # measured where a GPU is (corrected 2026-12-01: the server)
        assert record["verdict"] == "fits" and 0 < record["peak_gb"] <= record["total_gb"] - train.MARGIN_GB
        assert "check1: fits (peak " in capsys.readouterr().out
    else:
        assert record["verdict"] == "fits (not measured on cpu)" and record["peak_gb"] is None
        assert "check1: fits (not measured on cpu)" in capsys.readouterr().out


@pytest.mark.parametrize("peak, total, ok", [(70.0, 80.0, True), (76.5, 80.0, False)])
def test_the_worst_batch_needs_a_margin(peak, total, ok):
    """training: Start receipt"""
    from ghtr import train

    assert train.fits(peak, total) is ok
    assert train.MARGIN_GB == 4.0




def test_validation_runs_in_batches_with_the_same_loss_and_never_reads(ready, monkeypatch):
    """training: Saved model and evaluation

    The old trainer validated in batches of 16, the loss weighted by what each batch's mean is over (tokens); ours ran
    every validation row in one forward and read them all greedily at every validation, discarding the reads (the
    old-trainer table, 2026-12-01). Batched, the loss equals the one-forward loss; evaluate never reads."""
    from ghtr import models, train

    cfg, card = ready["cfg"], ready["card"]
    model = models.for_card(cfg, card, train.charset_of(cfg, card))
    rows = train.validation_rows(cfg, card)
    assert len(rows) >= 2
    whole = train.evaluate(model, rows, batch=len(rows))["validation_loss"]
    monkeypatch.setattr(type(model), "read", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read in validation")))
    batched = train.evaluate(model, rows, batch=1)["validation_loss"]
    assert abs(batched - whole) <= 1e-5


@pytest.mark.parametrize("size, want", [((3000, 196), (2400, 196)), ((900, 150), (960, 160))])
def test_v2_pictures_follow_the_old_loaders_rule(size, want):
    """cuts-and-views: One outline per line, two pictures

    The old loader read a V2 crop at h = max(160, stored height), its width scaled with it and clamped to 32-2,400
    (BICUBIC), unchanged when it already fit (loader.py:167, 174-175 of the old release)."""
    from PIL import Image

    from ghtr import real

    settings = {"view": "V2/2", "line_height": 160, "min_width": 32, "max_width": 2400}
    assert real.sized(Image.new("RGB", size, "white"), settings).size == want


def test_a_v2_picture_that_fits_is_unchanged():
    """cuts-and-views: One outline per line, two pictures"""
    from PIL import Image

    from ghtr import real

    settings = {"view": "V2/2", "line_height": 160, "min_width": 32, "max_width": 2400}
    assert real.sized(Image.new("RGB", (900, 196), "white"), settings).size == (900, 196)


def test_the_v2_rule_counts_what_it_changes():
    """training: Start receipt

    How many of the set's pictures the V2 rule squeezes (wider than the card's max width at their height) and raises
    (under the line height): recorded, because a squeeze distorts letters and the owner may one day change the rule."""
    from ghtr import train

    settings = {"view": "V2/2", "line_height": 160, "min_width": 32, "max_width": 2400}
    sizes = [(3000, 196), (900, 150), (900, 196), (2400, 160)]
    assert train.v2_rule_counts(sizes, settings) == {"pictures": 4, "squeezed": 1, "raised": 1}


def test_the_trainable_parameters_are_counted_by_group_in_the_receipt_and_the_check(ready):
    """training: Start receipt

    The receipt and the worst-batch check state the trainable tensors and parameters by group (language, vision) and
    in total, as the old trainer's log did; for the first training they must equal the old run's exactly."""
    from ghtr import cards, train

    cfg, card = ready["cfg"], ready["card"]
    folder = cfg.output_root / "train" / "counted"
    folder.mkdir(parents=True)
    got, model = train.start(cfg, card, folder)
    want = train.trainable_counts(model.named_trainable())
    assert want["total_parameters"] == sum(p.numel() for p in model.trainable())
    assert want["language"]["tensors"] + want.get("vision", {}).get("tensors", 0) == len(model.trainable())
    assert json.loads((folder / "receipt.json").read_text(encoding="utf-8"))["trainable"] == want
    record = train.check_worst_batch(cfg, cards.load(cfg, card.id), cfg.output_root / "train-checks" / "counted")
    assert record["trainable"] == want and set(record["v2_rule"]) == {"pictures", "squeezed", "raised"}


# --- 0.2.20: memory in the curve, resume (tests first, 2026-12-01) -----------------------------------------------------



class _Killed(Exception):
    pass


def _killed_after(monkeypatch, steps_done):
    """The run dies while fetching the batch after `steps_done` steps (a job killed between steps)."""
    from ghtr import train

    real = train.batches

    def dying(*args, **kwargs):
        for k, batch in enumerate(real(*args, **kwargs)):
            if k == steps_done:
                raise _Killed(f"killed after step {steps_done}")
            yield batch
    monkeypatch.setattr(train, "batches", dying)


def test_validation_points_carry_memory_and_the_cache_is_emptied_after_each(ready, monkeypatch):
    """training: Saved model and evaluation

    Each validation point records allocated, reserved and the maximum allocated since the last validation (None where
    no GPU is); the CUDA cache is emptied after every validation (it frees memory, it does not change a result)."""
    import torch

    from ghtr import train

    emptied = []
    monkeypatch.setattr(train.torch.cuda, "empty_cache", lambda: emptied.append(1))
    _run(ready)
    points = [json.loads(x) for x in (ready["tmp"] / "run" / "curve.jsonl").read_text(encoding="utf-8").splitlines()]
    validations = [p for p in points if "validation_loss" in p]
    assert validations and len(emptied) == len(validations)
    for p in validations:
        assert set(p["memory"]) == {"allocated_gb", "reserved_gb", "max_allocated_gb"}
        if not torch.cuda.is_available():
            assert set(p["memory"].values()) == {None}


@pytest.mark.parametrize("value", [None, "expandable_segments:True"])
def test_the_allocator_setting_is_stated_in_the_receipt_and_the_check(ready, monkeypatch, value):
    """training: Start receipt

    The allocator setting the job ran with is a stated value: the receipt and the worst-batch check record it (the
    environment's PYTORCH_ALLOC_CONF, or its old alias), or "default (not set)"."""
    from ghtr import cards, train

    monkeypatch.delenv("PYTORCH_ALLOC_CONF", raising=False)
    monkeypatch.delenv("PYTORCH_CUDA_ALLOC_CONF", raising=False)
    if value:
        monkeypatch.setenv("PYTORCH_ALLOC_CONF", value)
    want = value or "default (not set)"
    _run(ready)
    assert json.loads((ready["tmp"] / "run" / "receipt.json").read_text(encoding="utf-8"))["allocator"] == want
    record = train.check_worst_batch(ready["cfg"], cards.load(ready["cfg"], "C0001"), ready["tmp"] / "check")
    assert record["allocator"] == want


def test_the_receipt_states_activation_checkpointing(ready):
    """training: Start receipt"""
    _run(ready)
    receipt = json.loads((ready["tmp"] / "run" / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["activation_checkpointing"] == "not applicable (the tiny model)"


def test_resume_points_are_written_at_their_cadence_and_only_the_latest_two_kept(ready, monkeypatch):
    """training: Saved model and evaluation

    Resume points (the trainable state, the optimizer, the schedule, the sampler position and the random states) are
    written every RESUME_EVERY steps before the last, apart from the card's checkpoints; only the latest two are kept."""
    from ghtr import train

    assert train.RESUME_EVERY == 500 and train.RESUME_KEEP == 2
    monkeypatch.setattr(train, "RESUME_EVERY", 4)
    _run(ready)                                                    # 20 steps: points at 4, 8, 12, 16
    kept = sorted(p.name for p in (ready["tmp"] / "run" / "resume").iterdir() if p.suffix == ".pt")
    assert kept == ["resume_12.pt", "resume_16.pt"]


@pytest.mark.parametrize("steps_done, resumed_at", [(9, 8), (14, 12)])   # (14: after the card's checkpoint at 10)
def test_an_interrupted_run_resumed_gives_the_same_curve_and_the_same_model(ready, monkeypatch, steps_done,
                                                                            resumed_at):
    """training: Saved model and evaluation

    On the tiny model, where it can be exact: a run killed between steps and resumed from its latest resume point
    gives the same curve from there on and the same final model (hash) as the uninterrupted run."""
    import hashlib

    from ghtr import train

    monkeypatch.setattr(train, "RESUME_EVERY", 4)
    whole = _run(ready, "whole")
    with monkeypatch.context() as m:
        _killed_after(m, steps_done)
        with pytest.raises(_Killed):
            _run(ready, "cut")
    point = ready["tmp"] / "cut" / "resume" / f"resume_{resumed_at}.pt"
    point_sha256 = hashlib.sha256(point.read_bytes()).hexdigest()    # before the resume: kept points move on
    got = train.run(ready["cfg"], "C0001", ready["tmp"] / "cut", resume=True)
    read = lambda name: (ready["tmp"] / name / "curve.jsonl").read_text(encoding="utf-8")   # noqa: E731
    assert read("cut") == read("whole")
    assert got["model_sha256"] == whole["model_sha256"]
    assert [r["step"] for r in got["resumed_from"]] == [resumed_at]
    receipt = json.loads((ready["tmp"] / "cut" / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["resumed_from"] == got["resumed_from"]
    assert got["resumed_from"][0]["sha256"] == point_sha256


@pytest.mark.parametrize("field", ["card_sha256", "plan_sha256", "package", "config_sha256"])
def test_a_resume_is_refused_when_the_run_it_continues_differs(ready, monkeypatch, field):
    """training: Start receipt

    A resume continues only the same run: the card, the set's plan, the release and the configuration must be the
    interrupted run's, or it is refused by name."""
    from ghtr import train

    monkeypatch.setattr(train, "RESUME_EVERY", 4)
    with monkeypatch.context() as m:
        _killed_after(m, 9)
        with pytest.raises(_Killed):
            _run(ready, "cut")
    identity = ready["tmp"] / "cut" / "resume" / "identity.json"
    data = json.loads(identity.read_text(encoding="utf-8"))
    data[field] = "made-up: another " + field
    identity.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(train.TrainingStopped, match=rf"resume: the {field} differs"):
        train.run(ready["cfg"], "C0001", ready["tmp"] / "cut", resume=True)


def test_a_resume_needs_a_resume_point(ready):
    """training: Start receipt"""
    from ghtr import train

    (ready["tmp"] / "empty").mkdir()
    with pytest.raises(train.TrainingStopped, match="resume: no resume point"):
        train.run(ready["cfg"], "C0001", ready["tmp"] / "empty", resume=True)




def test_the_trainer_deletes_only_its_own_older_resume_points(ready, monkeypatch):
    """training: Saved model and evaluation

    Resume points are working files of the run, not records: the trainer removes only its own older ones, under the
    run's resume/ folder. A file planted anywhere else in the run folder survives a full run, a kill and a resume;
    every delete the trainer makes is of a resume point."""
    import os
    from pathlib import Path

    from ghtr import train

    monkeypatch.setattr(train, "RESUME_EVERY", 4)
    deleted = []
    real_unlink, real_remove = Path.unlink, os.remove
    monkeypatch.setattr(Path, "unlink", lambda self, *a, **k: (deleted.append(self), real_unlink(self, *a, **k))[1])
    monkeypatch.setattr(os, "remove", lambda p, *a, **k: (deleted.append(Path(p)), real_remove(p, *a, **k))[1])
    folder = ready["tmp"] / "cut"
    with monkeypatch.context() as m:
        _killed_after(m, 6)          # resumes from 4: before the first validation (5)
        with pytest.raises(_Killed):
            _run(ready, "cut")
    planted = [folder / "planted.txt", folder / "resume" / "planted.txt"]
    for p in planted:
        p.write_text("made-up: must survive", encoding="utf-8")
    train.run(ready["cfg"], "C0001", folder, resume=True)
    assert all(p.read_text(encoding="utf-8") == "made-up: must survive" for p in planted)
    assert deleted and all(p.parent == folder / "resume" and p.name.startswith("resume_") and p.suffix == ".pt"
                           for p in deleted)


def test_a_resume_keeps_the_interrupted_runs_curve_and_first_evaluation(ready, monkeypatch):
    """training: Saved model and evaluation

    The interrupted run's curve is kept as it was (curve_interrupted_<resume step>.jsonl, byte-identical) before
    curve.jsonl continues from the resume point; first_evaluation.json is never removed."""
    from ghtr import train

    monkeypatch.setattr(train, "RESUME_EVERY", 4)
    folder = ready["tmp"] / "cut"
    with monkeypatch.context() as m:
        _killed_after(m, 6)          # resumes from 4: before the first validation (5)
        with pytest.raises(_Killed):
            _run(ready, "cut")
    before = (folder / "curve.jsonl").read_bytes()
    first = (folder / "first_evaluation.json").read_bytes()
    train.run(ready["cfg"], "C0001", folder, resume=True)
    assert (folder / "curve_interrupted_4.jsonl").read_bytes() == before
    assert (folder / "first_evaluation.json").read_bytes() == first
