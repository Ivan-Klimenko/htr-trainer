"""A soup of real-model runs reads named lines (release 11, 2026-12-03).

Found on the server: `read --soup NAME --lines FILE` failed in 0.2.47 at reading.soup_named_rule with "TypeError:
unhashable type: 'dict'": the members' rules were compared as a set, and a real member's read height is its receipt's
processor value, which for the real model is a value with its source ({"value": 64, "source": "card ..."},
models.processor_record), not a number. The tiny model's receipts hold plain numbers, so it never showed. The members'
rules are compared by a canonical form, a height by its value (two cards of one recipe name their sources apart):
equal rules read the named lines; different ones are refused by name, as before. Planted on the tiny soup: its
members' receipts given the real processor's shape. The last test reads with a real soup (the real_model
group).
"""
import json

import pytest

from test_read_lines_agree import _run
from test_soup_cli import two_runs  # noqa: F401
from test_soup_named_read import soup_lines  # noqa: F401
from test_train import ready  # noqa: F401


def _real_shaped(s, run, height, source):
    """The run's receipt with the real model's processor shape: each setting a value with its source."""
    path = s["out"] / run / "receipt.json"
    path.chmod(0o644)
    receipt = json.loads(path.read_text(encoding="utf-8"))
    receipt["processor"] = {"line_height": {"value": height, "source": source},
                            "decoding": {"value": "greedy", "source": source}}
    path.write_text(json.dumps(receipt), encoding="utf-8")


def _cli(capsys, s, *argv):
    return _run(capsys, *argv, "--config", str(s["config"]))


def test_a_soup_of_real_shaped_members_with_one_rule_reads_named_lines(sample_setup, soup_lines, capsys):
    """reading: Read the way the model trained"""
    s = soup_lines
    _real_shaped(s, "run_a", 64, "made-up: card C0001, the line height it trained at")
    _real_shaped(s, "run_b", 64, "made-up: card C0002, the line height it trained at")
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--lines", str(s["lines"]), "--name", "rr")
    assert code == 0, out
    record = json.loads((sample_setup["output_root"] / "reads" / "rr" / "read.json").read_text(encoding="utf-8"))
    assert (record["state"], record["counts"]) == ("complete", {"read": 3, "not read": 0})


def test_a_soup_of_real_shaped_members_with_different_heights_is_refused_by_name(sample_setup, soup_lines, capsys):
    """reading: Read the way the model trained"""
    s = soup_lines
    _real_shaped(s, "run_a", 64, "made-up: card C0001, the line height it trained at")
    _real_shaped(s, "run_b", 48, "made-up: card C0002, the line height it trained at")
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--lines", str(s["lines"]), "--name", "rh")
    assert code == 2 and "members read with different rules: run_a: " in out, out
    assert "height 64;" in out and "run_b: " in out and out.rstrip().endswith("height 48"), out
    assert not (sample_setup["output_root"] / "reads" / "rh").exists()


def _writable(folder):
    """The planted run folder made writable again (a finished run's files are read-only)."""
    for path in [folder, *folder.rglob("*")]:
        path.chmod(0o755 if path.is_dir() else 0o644)


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=60, minutes=20)
def test_a_real_soup_reads_named_lines(sample_setup, soup_lines, capsys):
    """reading: Read the way the model trained

    Added 2026-12-03 (after release 11): the read that failed on the server, end to end on the real model. The sample's
    two training runs become real members, as test_adapter's soup test makes them (the registered base, two training
    steps from seeds 1 and 2), each with the receipt a real card writes (its processor each setting a value with its
    source, models.processor_record); soups.make averages them; `read --soup --lines` reads three named catalogue lines
    with the soup: the read is complete, all three read, and its model is the soup's."""
    import shutil

    from test_adapter import _model, _moved

    from ghtr import models, real, soups

    s = soup_lines
    processor = real.settings_from_card(real.sample_card())      # models.processor_record of a real card
    folders = []
    for seed, run in ((1, "run_a"), (2, "run_b")):
        folder = s["out"] / run
        _writable(folder)
        model = _moved(_model(seed=seed))
        target = folder / "model.pt"
        target.unlink() if target.is_file() else shutil.rmtree(target)
        model.save(target)
        receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
        receipt.update({"starting_model": {"kind": "the base with a seeded LoRA init", "sha256": model.init_identity()},
                        "recipe": {**receipt["recipe"], "model": models.REAL, "seed": seed}, "processor": processor})
        (folder / "receipt.json").write_text(json.dumps(receipt), encoding="utf-8")
        result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        (folder / "result.json").write_text(json.dumps({**result, "model_sha256": model.hash()}), encoding="utf-8")
        folders.append(folder)
        del model
    soup = soups.make(s["cfg"], "r-soup", folders)
    code, out = _cli(capsys, s, "read", "--soup", "r-soup", "--lines", str(s["lines"]), "--name", "rr", "--batch", "2")
    assert code == 0, out
    folder = sample_setup["output_root"] / "reads" / "rr"
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    assert (record["state"], record["counts"]) == ("complete", {"read": 3, "not read": 0})
    assert record["model_sha256"] == soup["model_sha256"] and record["soup"]["name"] == "r-soup"
    rows = [json.loads(x) for x in (folder / "reads.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 3 and all(isinstance(r["text"], str) for r in rows)
