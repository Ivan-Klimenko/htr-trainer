"""A soup reads named lines (release 2, 2026-12-03).

`ghtr read --soup NAME --lines FILE --name N` reads named catalogue lines with a soup's own model (its model.pt, by the
loader `read --soup` uses), by the picture rule its members trained with: taken from each member's receipt and its
training set's plan (each plan sha-checked against its receipt, as for a run), and only when all members share one rule
(picture kind, end rule, read height); members with different rules are refused by name ("members read with different
rules: <run>: <rule>; ..."). read.json names the soup, its members with their model sha256s, the soup's model sha256
(the same as its official read's) and the rule "from the members' receipts and their training sets' plans"; the lines
are read in parts with "not read" rows, as for a run (read_lines). `--soup` with `--train` is refused.
"""
import json

import pytest

from test_read_lines_agree import _run
from test_soup_cli import two_runs  # noqa: F401  (run_a, run_b under the output root's train folder)
from test_train import _variant, ready  # noqa: F401

LABELS = ["docA/p1/l01", "docA/p1/l02", "docB/p1/l01"]


@pytest.fixture
def soup_lines(sample_setup, two_runs, tmp_path, capsys):
    """Soup s1 of run_a and run_b made by the command, the catalogue build written as a catalogue run, a lines file."""
    from ghtr import catalogue
    from ghtr.roots import run_folder

    s = two_runs
    assert _run(capsys, "soup", "make", "s1", "--members", "run_a,run_b", "--config", str(s["config"]))[0] == 0
    catalogue.write(run_folder(s["cfg"], "catalogue", "20260109T120000Z"), s["catalogue"])
    ids = {x["label"]: x["id"] for x in s["catalogue"].lines.values()}
    lines = tmp_path / "lines.txt"
    lines.write_text("".join(ids[label] + "\n" for label in LABELS), encoding="utf-8")
    return {**s, "ids": ids, "lines": lines}


def _cli(capsys, s, *argv):
    return _run(capsys, *argv, "--config", str(s["config"]))


def _record(sample_setup, name):
    return json.loads((sample_setup["output_root"] / "reads" / name / "read.json").read_text(encoding="utf-8"))


def test_a_soup_reads_named_lines_with_its_own_model_by_its_members_rule(sample_setup, soup_lines, capsys,
                                                                         monkeypatch):
    """reading: Read the way the model trained"""
    from pathlib import Path

    from ghtr import models, reading

    s = soup_lines
    monkeypatch.setattr(reading, "PART_SIZE", 2)
    monkeypatch.setattr(reading, "BATCHES_PER_PART", 1)    # corrected 2026-12-03 (release 8): parts of 2 lines
    loaded, real = [], models.load

    def spy(path, *args, **kwargs):
        loaded.append(Path(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(models, "load", spy)
    # corrected 2026-12-03 (release 7: a part is PART_SIZE rounded up to the batch): --batch 2 keeps
    # parts of 2; before: no --batch
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--lines", str(s["lines"]), "--name", "rs",
                     "--batch", "2")
    assert code == 0, out
    assert set(loaded) == {sample_setup["output_root"] / "soups" / "s1" / "model.pt"}
    monkeypatch.undo()
    soup = json.loads((sample_setup["output_root"] / "soups" / "s1" / "soup.json").read_text(encoding="utf-8"))
    record = _record(sample_setup, "rs")
    assert record["kind"] == "named lines" and record["catalogue_build"] == "20260109T120000Z"
    assert record["soup"]["name"] == "s1"
    assert record["soup"]["members"] == [{"run": "run_a", "model_sha256": s["a"]["model_sha256"]},
                                         {"run": "run_b", "model_sha256": s["b"]["model_sha256"]}]
    assert record["model_sha256"] == soup["model_sha256"]
    assert record["rule"]["from"] == "the members' receipts and their training sets' plans"
    assert (record["state"], record["parts"], record["counts"]) == ("complete", 2, {"read": 3, "not read": 0})
    rows = [json.loads(x) for x in (sample_setup["output_root"] / "reads" / "rs" / "reads.jsonl")
            .read_text(encoding="utf-8").splitlines()]
    assert [r["label"] for r in rows] == LABELS
    assert _cli(capsys, s, "read", "--soup", "s1", "--test", "current", "--name", "off")[0] == 0
    assert _record(sample_setup, "off")["model_sha256"] == record["model_sha256"]      # the official read's model
    assert _cli(capsys, s, "read", "--train", "run_a", "--lines", str(s["lines"]), "--name", "ra")[0] == 0
    by_run = _record(sample_setup, "ra")["rule"]
    assert {k: v for k, v in record["rule"].items() if k != "from"} == {k: v for k, v in by_run.items() if k != "from"}
    pictures = {r["label"]: r["picture_sha256"] for r in rows}
    ra_rows = [json.loads(x) for x in (sample_setup["output_root"] / "reads" / "ra" / "reads.jsonl")
               .read_text(encoding="utf-8").splitlines()]
    assert pictures == {r["label"]: r["picture_sha256"] for r in ra_rows}        # the members' pictures


def test_a_soup_whose_members_read_with_different_rules_is_refused_by_name(sample_setup, soup_lines, capsys):
    """reading: Read the way the model trained"""
    from ghtr import train

    s = soup_lines
    _variant(s, ('trainset = "C0001-train-v2"', 'trainset = "C0001-train-v3"'),
             ('model = "tiny-sample"', 'model = "tiny-sample"\nview = "V2/2"'),
             ("[sources]\n", '[sources]\nview = "made-up: the taller view"\n'))
    train.run(s["cfg"], "C0001", s["out"] / "run_v")
    code, out = _cli(capsys, s, "soup", "make", "s2", "--members", "run_a,run_v", "--view", "T/1", "--why",
                     "made-up: read in the plain view")
    assert code == 0, out
    code, out = _cli(capsys, s, "read", "--soup", "s2", "--lines", str(s["lines"]), "--name", "rv")
    assert code == 2 and "members read with different rules: run_a: T/1" in out and "run_v: V2/2" in out, out
    assert not (sample_setup["output_root"] / "reads" / "rv").exists()


def test_soup_with_train_is_refused_for_named_lines(sample_setup, soup_lines, capsys):
    """reading: Reads say how they were made"""
    s = soup_lines
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--train", "run_a", "--lines", str(s["lines"]),
                     "--name", "rx")
    assert code == 2 and "read --lines: give --train RUN or --soup SOUP, not both" in out, out
    assert not (sample_setup["output_root"] / "reads" / "rx").exists()
