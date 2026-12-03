"""Two configurations over one output root (release 4, 2026-12-03; tests first).

Config A is the sample's; config B is the same file plus one more input (`objects`), the same roots. A set built and a
run trained under B read and score under B, and the read and the read-out name the configuration they ran under and
its sha256. A read-out of a run trained under A beside a run trained under B works, and says plainly that the two runs
were trained under different configurations, naming both configurations' sha256 (taken from each run's receipt). A
queue job whose step names B runs that step under B, whatever configuration the worker was started with (the step's
own --config wins over GHTR_CONFIG). A set is trained under the configuration it was built under (train refuses
otherwise, as today: "configuration: <path> changed since the training set was built").
"""
import hashlib
import json
import sys

import pytest

from test_read_lines_agree import _run
from test_train import EXPORTS, NOW, _variant

CONFIGS = pytest.mark.xfail(strict=True,
                            reason="tests-first: release 4 (two configurations over one output root) (2026-12-03)")


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def two_configs(sample_setup, tmp_path):
    """The catalogue and the T/1 test version (config A); the sample card's set built and trained under B (run_b);
    a variant of the card built and trained under A (run_a)."""
    __import__("torch")
    from datetime import timedelta

    from conftest import SAMPLE_INPUTS, stamp_for, sync_exports, write_config

    from ghtr import cards, catalogue, testset, train, trainset
    from ghtr.config import load

    a = sample_setup["config"]
    (sample_setup["data_root"] / "objects").mkdir()
    b = write_config(tmp_path / "ghtr_b.toml", sample_setup["roots"], {**SAMPLE_INPUTS, "objects": ["read"]})
    cfg_a, cfg_b = load(a), load(b)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS + ("export_5.json",))
    cat = catalogue.build(cfg_a, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg_a, cat, NOW, tests_home, picture_kind="T/1"))
    card = cards.load(cfg_b, "C0001")
    trainset.write(cfg_b, trainset.build(cfg_b, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg_b, card, tests_home)
    cards.approve(cfg_b, "C0001", words="made-up words: run the sample card", via="the test")
    out = sample_setup["output_root"] / "train"
    train.run(cfg_b, "C0001", out / "run_b")
    _variant({"cfg": cfg_a, "records": sample_setup["records_root"], "catalogue": cat, "tests_home": tests_home},
             ("steps = 20", "steps = 15"), ("checkpoints = [10, 20]", "checkpoints = [10, 15]"))
    train.run(cfg_a, "C0001", out / "run_a")
    return {**sample_setup, "a": a, "b": b, "cfg_a": cfg_a, "cfg_b": cfg_b, "out": out}


def _record(s, kind, name, file):
    return json.loads((s["output_root"] / kind / name / file).read_text(encoding="utf-8"))


@CONFIGS
def test_a_run_trained_under_b_reads_and_scores_under_b_naming_its_configuration(two_configs, capsys):
    """release: No uncommitted code runs

    The read and the read-out record the configuration they ran under, its path and sha256."""
    s = two_configs
    receipt = json.loads((s["out"] / "run_b" / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["config_sha256"] == _sha(s["b"])                               # trained under B (today)
    code, out = _run(capsys, "read", "--train", "run_b", "--test", "current", "--name", "rb", "--config", str(s["b"]))
    assert code == 0, out
    assert _record(s, "reads", "rb", "read.json")["config"] == {"path": str(s["b"]), "sha256": _sha(s["b"])}
    assert _record(s, "reads", "rb", "read.json")["train_config_sha256"] == _sha(s["b"])
    code, out = _run(capsys, "score", "--read", "B=rb", "--name", "sb", "--config", str(s["b"]))
    assert code == 0, out
    folder = s["output_root"] / "scores" / "sb"
    record = next(json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json"))
    assert record["config"] == {"path": str(s["b"]), "sha256": _sha(s["b"])}


@CONFIGS
def test_a_read_out_of_runs_trained_under_two_configurations_says_so(two_configs, capsys):
    """release: No uncommitted code runs"""
    s = two_configs
    assert _run(capsys, "read", "--train", "run_b", "--test", "current", "--name", "rb", "--config", str(s["b"]))[0] == 0
    assert _run(capsys, "read", "--train", "run_a", "--test", "current", "--name", "ra", "--config", str(s["a"]))[0] == 0
    code, out = _run(capsys, "score", "--read", "A=ra", "--read", "B=rb", "--name", "sab", "--config", str(s["a"]))
    assert code == 0, out
    text = "".join(p.read_text(encoding="utf-8") for p in (s["output_root"] / "scores" / "sab").glob("*.txt"))
    assert (f"the runs were trained under different configurations: A {_sha(s['a'])[:12]}, B {_sha(s['b'])[:12]}"
            in text), text


def test_a_set_built_under_one_configuration_is_not_trained_under_another(two_configs):
    """release: No uncommitted code runs

    Today's rule, pinned: the receipt's configuration must be the one the set was built under."""
    from ghtr import train

    s = two_configs
    with pytest.raises(train.TrainingStopped, match=r"configuration: .*ghtr_b\.toml changed since the training set "
                                                    r"was built"):
        train.run(s["cfg_b"], "C0001", s["out"] / "run_ab")          # the variant's set was built under A


@CONFIGS
def test_a_queue_step_naming_config_b_runs_under_b_whatever_the_worker_was_started_with(two_configs, tmp_path,
                                                                                         monkeypatch):
    """queue: Every GPU job goes through one queue

    The worker runs under A (and GHTR_CONFIG names A); the step's command names B and derives objects, which only B
    registers: it succeeds, so it ran under B."""
    from test_object_boxes import PAGE

    from ghtr import queue, release

    s = two_configs
    monkeypatch.setenv("GHTR_CONFIG", str(s["a"]))
    source = tmp_path / "x__p01.json"
    source.write_text(json.dumps({**PAGE, "objects": [{"id": "o1", "kind": "stamp", "outline": [[1, 1], [9, 1], [9, 9]],
                                                       "conf": 0.5}]}), encoding="utf-8")
    listing = tmp_path / "objects.jsonl"
    listing.write_text(json.dumps({"name": "docA/p1.png", "file": str(source), "cutter": "made-up", "sha256":
                                   _sha(source)}) + "\n", encoding="utf-8")
    target = s["data_root"] / "objects" / "docA" / "p1.json"
    job = {"name": "jb", "kind": "other", "version": release.stamp(), "freeze": [], "wait_for": [],
           "steps": [{"name": "objects", "command": [sys.executable, "-m", "ghtr", "objects", "derive", str(listing),
                                                     "--config", str(s["b"])], "writes": [str(target)]}]}
    queue.add(s["cfg_a"], job)
    assert queue.work_once(s["cfg_a"], "cpu") == "jb"
    record = json.loads((s["output_root"] / "queue" / "done" / "jb.json").read_text(encoding="utf-8"))
    assert record["exit"] == 0 and target.is_file()
