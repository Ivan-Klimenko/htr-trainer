"""A named read's batch, its parts' times, and width-ordered batches (release 7, 2026-12-03).

(B) `ghtr read --lines FILE ... --batch N` states the read's generation batch (default 8, today's; at least 1, at most
reading.BATCH_CEILING = 64); `read --test` refuses --batch (the official read's batch stays 8). The model reads each
part's pictures N at a time (a real model is also given batch_size=N). The part size follows the batch: the larger of
PART_SIZE and 8 x N, rounded up to a multiple of N (50 at N 2, 52 at N 4, 64 at N 8, 512 at N 64; corrected
2026-12-03, release 8; before: PART_SIZE rounded up, 56 at N 8). read.json records "batch" and "part_size"; the agreement
report carries each read's batch ("read_batches").
(W) Within a part the pictures go to the model in order of width, narrowest first (widest last), so a batch pads
little; the rows are written back in the lines file's order. read.json says "batched": "by width, narrowest first".
(T) read.json records each part's times: "parts_log": [{"part", "started", "ended", "lines"}] (UTC, ISO 8601), so lines
per minute can be read off.
(S) The same lines read at batch 1, 8 and 32 give the same texts. On the sample's tiny model this is no proof: trained
for 20 steps it reads every line as an empty string, so it cannot show a padding effect; the proof is the GPU check's
(the real model at batch 1, 8 and 32 on the same lines).
"""
import json
import math
from datetime import datetime

import pytest

from test_read_lines_agree import _run, taller_reader  # noqa: F401  (run m1, the V2/2 model, and its catalogue)

FIVE = ["docA/p1/l01", "docA/p1/l02", "docA/p1/l03", "docA/p1/l05", "docB/p1/l01"]


def _lines(m, tmp_path, labels=FIVE):
    path = tmp_path / "five.txt"
    path.write_text("".join(m["ids"][label] + "\n" for label in labels), encoding="utf-8")
    return path


def _read(sample_setup, capsys, lines, name, *extra):
    return _run(capsys, "read", "--train", "m1", "--lines", str(lines), "--name", name, *extra,
                "--config", str(sample_setup["config"]))


def _record(sample_setup, name):
    return json.loads((sample_setup["output_root"] / "reads" / name / "read.json").read_text(encoding="utf-8"))


def _rows(sample_setup, name):
    return [json.loads(x) for x in (sample_setup["output_root"] / "reads" / name / "reads.jsonl")
            .read_text(encoding="utf-8").splitlines()]


def _watch_reads(monkeypatch):
    """The size and picture widths of every model.read call."""
    from ghtr import models

    calls, real_load = [], models.load

    def load(path, *args, **kwargs):
        model = real_load(path, *args, **kwargs)
        real_read = model.read

        def read(pictures, *a, **k):
            calls.append([p.width for p in pictures])
            return real_read(pictures, *a, **k)

        model.read = read
        return model

    monkeypatch.setattr(models, "load", load)
    return calls


# --- (B) the batch ------------------------------------------------------------------------------------------------

# corrected 2026-12-03 (release 8, research: the part is max(PART_SIZE, 8 x batch) rounded up to the batch, so the
# width order pays over many batches; at most 512 lines at the ceiling of 64); before: default 56
@pytest.mark.parametrize("batch, part_size, sizes", [
    ("2", 50, [2, 2, 1]), ("4", 52, [4, 1]),
    pytest.param(None, 64, [5], marks=pytest.mark.xfail(strict=True, reason="tests-first: a part of at least eight "
                                                                             "batches (2026-12-03)")),
    pytest.param("64", 512, [5], marks=pytest.mark.xfail(strict=True, reason="tests-first: a part of at least eight "
                                                                              "batches (2026-12-03)"))])
def test_a_named_read_states_its_batch_and_reads_in_batches(sample_setup, taller_reader, tmp_path, capsys,
                                                            monkeypatch, batch, part_size, sizes):
    """reading: Reads say how they were made"""
    from ghtr import reading

    calls = _watch_reads(monkeypatch)
    extra = ["--batch", batch] if batch else []
    code, out = _read(sample_setup, capsys, _lines(taller_reader, tmp_path), "rb", *extra)
    assert code == 0, out
    record = _record(sample_setup, "rb")
    n = int(batch or 8)
    assert (record["batch"], record["part_size"]) == (n, part_size)
    assert part_size == math.ceil(max(reading.PART_SIZE, 8 * n) / n) * n <= 512
    assert [len(c) for c in calls] == sizes


@pytest.mark.parametrize("value, message", [("65", "--batch 65: above the ceiling of 64"),
                                            ("0", "--batch 0: give a batch of at least 1")])
def test_a_batch_outside_its_bounds_is_refused(sample_setup, taller_reader, tmp_path, capsys, value, message):
    """reading: Reads say how they were made"""
    from ghtr import reading

    assert reading.BATCH_CEILING == 64
    code, out = _read(sample_setup, capsys, _lines(taller_reader, tmp_path), "rx", "--batch", value)
    assert code == 2 and message in out, out
    assert not (sample_setup["output_root"] / "reads" / "rx").exists()


def test_the_official_read_refuses_a_batch(sample_setup, taller_reader, capsys):
    """reading: Read the way the model trained"""
    code, out = _run(capsys, "read", "--train", "m1", "--test", "current", "--name", "ox", "--batch", "4",
                     "--config", str(sample_setup["config"]))
    assert code == 2 and "--batch goes with --lines: the official read's batch stays 8" in out, out
    assert not (sample_setup["output_root"] / "reads" / "ox").exists()


def test_the_agreement_report_carries_each_reads_batch(sample_setup, capsys):
    """labels: Weak-agreement lines"""
    from test_read_lines_agree import CHECK, _planted_read

    _planted_read(sample_setup, "A", 0)
    _planted_read(sample_setup, "B", 1)
    for name, batch in (("A", 8), ("B", 4)):
        path = sample_setup["output_root"] / "reads" / name / "read.json"
        path.write_text(json.dumps({**json.loads(path.read_text(encoding="utf-8")), "batch": batch}), encoding="utf-8")
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "ab", "--config", str(sample_setup["config"]))
    assert code == 0, out
    report = json.loads((sample_setup["output_root"] / "labels-agree" / "ab" / "report.json").read_text(encoding="utf-8"))
    assert report["read_batches"] == {"A": 8, "B": 4} and len(report["lines"]) == len(CHECK)


# --- (W) batches by width, rows in the file's order --------------------------------------------------------------------

def test_batches_go_by_width_and_rows_keep_the_files_order(sample_setup, taller_reader, tmp_path, capsys, monkeypatch):
    """reading: Reads say how they were made"""
    calls = _watch_reads(monkeypatch)
    code, out = _read(sample_setup, capsys, _lines(taller_reader, tmp_path), "rw", "--batch", "2")
    assert code == 0, out
    widths = [w for call in calls for w in call]
    assert widths == sorted(widths)                                          # narrowest first, widest last
    assert [r["label"] for r in _rows(sample_setup, "rw")] == FIVE            # the lines file's order
    assert _record(sample_setup, "rw")["batched"] == "by width, narrowest first"


# --- (T) each part's times ---------------------------------------------------------------------------------------------

def test_each_part_records_its_times_and_lines(sample_setup, taller_reader, tmp_path, capsys, monkeypatch):
    """reading: Reads say how they were made"""
    from ghtr import reading

    monkeypatch.setattr(reading, "PART_SIZE", 2)
    code, out = _read(sample_setup, capsys, _lines(taller_reader, tmp_path), "rt", "--batch", "2")
    assert code == 0, out
    log = _record(sample_setup, "rt")["parts_log"]
    assert [(p["part"], p["lines"]) for p in log] == [(1, 2), (2, 2), (3, 1)]
    for part in log:
        assert datetime.fromisoformat(part["started"]) <= datetime.fromisoformat(part["ended"])


# --- (S) the same texts at batch 1, 8 and 32 --------------------------------------------------------------------------

def test_the_same_lines_read_alike_at_batch_1_8_and_32(sample_setup, taller_reader, tmp_path, capsys):
    """reading: Read the way the model trained

    On the tiny model no proof (it reads every line as an empty string); the GPU check reads the real model at batch 1,
    8 and 32 on the same lines."""
    lines = _lines(taller_reader, tmp_path)
    texts = []
    for batch in ("1", "8", "32"):
        assert _read(sample_setup, capsys, lines, f"rs{batch}", "--batch", batch)[0] == 0
        texts.append([r["text"] for r in _rows(sample_setup, f"rs{batch}")])
        assert _record(sample_setup, f"rs{batch}")["batch"] == int(batch)
    assert texts[0] == texts[1] == texts[2]
