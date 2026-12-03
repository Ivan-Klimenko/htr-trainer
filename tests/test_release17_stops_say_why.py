"""Stops that say why, and reads that picture every line once (release 17, 2026-12-03).

(L) A refusal is the last line of a log: main flushes what it printed before it writes the refusal, so a command whose
stdout and stderr go to one file ends that file with "ghtr: <the refusal>".
(C) `trainset build --stamp` loads and checks every card before it builds a catalogue: a card that is refused leaves no
catalogue build behind.
(S) A queue step killed by a signal is failed with the reason "ended without a result: killed by signal N (NAME)", and
the job's log ends with that line.
(P) A named read keeps every part's picture from the pre-flight, up to KEEP_PICTURES (at most that many pictures held at
once, the rest made by their part as before): no line is pictured twice in the reading process when the file fits.
(J) A join takes complete reads only: a read whose record is not complete (stopped, or still reading) is refused by
name before anything is written, in the pairs form and in the sides form.
"""
import json
import subprocess
import sys
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 17 (2026-12-03)")

from conftest import stamp_for
from test_agree_document_foreign import _agree, _plant, _rows
from test_agree_sides import _files, _tonight
from test_read_lines_agree import _run, taller_reader  # noqa: F401  (run m1, the V2/2 model, and its catalogue)
from test_read_parts_suggested import FIVE
from test_read_preflight_workers import _read
from test_word_rule_language_lexicon import lexicon_setup  # noqa: F401  (the registered made-up lexicon)
from test_written_set_check import EXPORTS


# --- (L) the refusal is the last line ----------------------------------------------------------------------------------

def test_a_refusal_is_the_last_line_of_a_log_holding_both_streams(tmp_path):
    """queue: Every GPU job goes through one queue"""
    script = ("import sys\nfrom ghtr import cli\nfrom ghtr.roots import InputRefused\n"
              "def fake(args):\n    print('a line printed before the refusal')\n"
              "    raise InputRefused('made-up refusal: the reason')\n"
              "cli.cmd_version = fake\nsys.exit(cli.main(['version']))\n")
    log = tmp_path / "both.log"
    with log.open("w", encoding="utf-8") as out:
        code = subprocess.run([sys.executable, "-c", script], stdout=out, stderr=subprocess.STDOUT).returncode
    lines = [x for x in log.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert code == 2 and lines == ["a line printed before the refusal", "ghtr: made-up refusal: the reason"]


# --- (C) the cards before the catalogue ------------------------------------------------------------------------------

def test_a_refused_card_leaves_no_catalogue_build(sample_setup, capsys):
    """training-set: The plan is what the trainer reads"""
    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert _run(capsys, "ledger", "sync", name, "--config", cfg)[0] == 0
    stamp = stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
                      datetime.now(timezone.utc))
    cards = sample_setup["records_root"] / "cards"
    text = (cards / "C0001.toml").read_text(encoding="utf-8")
    (cards / "C0007.toml").write_text(text.replace('id = "C0001"', 'id = "C0007"')
                                      .replace('trainset = "C0001-train"', 'trainset = "C0007-train"'), encoding="utf-8")
    catalogue = sample_setup["output_root"] / "catalogue"
    before = sorted(p.name for p in catalogue.iterdir()) if catalogue.is_dir() else []
    code, out = _run(capsys, "trainset", "build", "--card", "C0007", "--stamp", stamp.name, "--config", cfg)
    assert code == 2 and "C0007: names no end rule" in out, out
    assert (sorted(p.name for p in catalogue.iterdir()) if catalogue.is_dir() else []) == before
    assert "catalogue build" not in out


# --- (S) a signal death in plain words ---------------------------------------------------------------------------------

def test_a_step_killed_by_a_signal_is_failed_in_plain_words(sample_setup):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue, release
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    job = {"name": "killed", "kind": "other", "version": release.stamp(), "freeze": [], "wait_for": [],
           "time_limit_minutes": 1, "steps": [{"name": "die", "command": [
               sys.executable, "-c", "import os, signal; print('working', flush=True); os.kill(os.getpid(), signal.SIGKILL)"],
               "writes": []}]}
    queue.add(cfg, job)
    assert queue.work_once(cfg, "cpu") == "killed"
    record = json.loads((sample_setup["output_root"] / "queue" / "failed" / "killed.json").read_text(encoding="utf-8"))
    assert record["reason"] == "ended without a result: killed by signal 9 (SIGKILL)"
    assert record["exit"] == -9
    log = queue.log_path(cfg, "killed").read_text(encoding="utf-8").splitlines()
    assert "ended without a result: killed by signal 9 (SIGKILL)" in log[-1]


# --- (P) every part's pictures from the pre-flight --------------------------------------------------------------------

def _counted(monkeypatch):
    from collections import Counter

    from ghtr import reading

    monkeypatch.setattr(reading, "PART_SIZE", 2)
    monkeypatch.setattr(reading, "BATCHES_PER_PART", 1)
    calls, real_row = Counter(), reading.trainer_row

    def trainer_row(line, *args, **kwargs):
        calls[line["label"]] += 1
        return real_row(line, *args, **kwargs)

    monkeypatch.setattr(reading, "trainer_row", trainer_row)
    return reading, calls


def test_every_part_reads_the_pre_flights_picture_when_the_file_fits(sample_setup, taller_reader, tmp_path, capsys,
                                                                      monkeypatch):
    """reading: Reads say how they were made

    Parts of 2 lines (FIVE: parts 1, 2, 3), one process: every line is pictured exactly once (by the pre-flight)."""
    _, calls = _counted(monkeypatch)
    code, out = _read(sample_setup, taller_reader, tmp_path, capsys, "pall", 1)
    assert code == 0, out
    assert {label: calls[label] for label in FIVE} == {label: 1 for label in FIVE}, calls


def test_past_the_bound_the_rest_are_pictured_by_their_part(sample_setup, taller_reader, tmp_path, capsys,
                                                            monkeypatch):
    """reading: Reads say how they were made

    KEEP_PICTURES = 3: the first three lines read the pre-flight's picture; the last two are pictured again by their
    part, and the texts equal a read that keeps every picture."""
    reading, calls = _counted(monkeypatch)
    monkeypatch.setattr(reading, "KEEP_PICTURES", 3)
    code, out = _read(sample_setup, taller_reader, tmp_path, capsys, "pbound", 1)
    assert code == 0, out
    assert [calls[label] for label in FIVE] == [1, 1, 1, 2, 2], calls
    record = json.loads((sample_setup["output_root"] / "reads" / "pbound" / "read.json").read_text(encoding="utf-8"))
    assert record["pictures_kept"] == {"at_most": 3, "kept": 3}


# --- (J) complete reads only -----------------------------------------------------------------------------------------

def _not_complete(setup, name, state):
    folder = setup["output_root"] / "reads" / name
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    (folder / "read.json").write_text(json.dumps({**record, "state": state, "complete": False}), encoding="utf-8")


@pytest.mark.parametrize("state", ["stopped", "reading"])
def test_a_join_refuses_a_read_that_is_not_complete_in_the_sides_form(lexicon_setup, capsys, state):
    """labels: Weak-agreement lines"""
    pairs = _tonight(lexicon_setup, _files())
    _not_complete(lexicon_setup, "B23", state)
    code, out, _, _ = _agree(lexicon_setup, capsys, f"inc{state}", pairs)
    assert code == 2 and f"B23: the read is not complete (state {state}); a join takes complete reads only" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / f"inc{state}").exists()


def test_a_join_refuses_a_read_that_is_not_complete_in_the_pairs_form(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    rows = _rows("x", 3, 0)
    for name, column in (("A1", 0), ("B1", 1)):
        _plant(lexicon_setup, name, name[0], rows, column)
    _not_complete(lexicon_setup, "A1", "stopped")
    code, out, _, _ = _agree(lexicon_setup, capsys, "incpair", ["--reads", "A1,B1"])
    assert code == 2 and "A1: the read is not complete (state stopped); a join takes complete reads only" in out, out
