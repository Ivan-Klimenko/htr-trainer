"""Frozen lines in a named read, and the named pre-flight (release 10, 2026-12-03; tests first).

The "batch 1" failure on the server was not the batch: 20 of the 144 catalogue test lines are frozen old-test lines
(current_cut "frozen", no outline), and `read --lines` died on them, "object of type 'NoneType' has no len()", before
the first model read.
(F) A frozen line in a named read is read from its frozen picture exactly as the official read reads it (the old
test's registered crop, reading.official_picture's rule); its row says "picture": "frozen, as the old test read it" and
its cut "frozen". A frozen line never enters a training set by this path (it is a test line; pinned unmarked).
(P) Before the first model read a pre-flight makes every line's picture (the pictures are not kept: each part makes
its own again, so at most one part's pictures are held) and names every line it cannot make, "<label>: cannot make its
picture: <error>"; the read stops with that list, exit 2, nothing written. The named causes (a missing page file, a
picture error) stay "not read" rows. No unnamed error ever stops a read.
"""
import hashlib
import json

import pytest

from test_read_lines_agree import _run, taller_reader  # noqa: F401  (run m1, the V2/2 model; docU/p1/o2 is frozen)

FROZEN = pytest.mark.xfail(strict=True,
                           reason="tests-first: frozen lines in a named read; a named pre-flight (2026-12-03)")


def _lines(m, tmp_path, labels):
    path = tmp_path / "named.txt"
    path.write_text("".join(m["ids"][label] + "\n" for label in labels), encoding="utf-8")
    return path


def _rows(sample_setup, name):
    return [json.loads(x) for x in (sample_setup["output_root"] / "reads" / name / "reads.jsonl")
            .read_text(encoding="utf-8").splitlines()]


@FROZEN
def test_a_frozen_line_is_read_from_its_frozen_picture(sample_setup, taller_reader, tmp_path, capsys, monkeypatch):
    """reading: Read the way the model trained"""
    from ghtr import loader, reading

    m = taller_reader
    assert m["cat"].lines[m["ids"]["docU/p1/o2"]]["current_cut"] == "frozen"
    seen, real = {}, loader.picture_of_bytes

    def spy(data, row):
        seen[row.get("label")] = hashlib.sha256(data).hexdigest()
        return real(data, row)

    monkeypatch.setattr(loader, "picture_of_bytes", spy)
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(_lines(m, tmp_path, ["docA/p1/l01",
                                                                                        "docU/p1/o2"])),
                     "--name", "rf", "--config", str(sample_setup["config"]))
    assert code == 0, out
    rows = {r["label"]: r for r in _rows(sample_setup, "rf")}
    frozen = rows["docU/p1/o2"]
    assert (frozen["cut"], frozen["picture"]) == ("frozen", "frozen, as the old test read it")
    assert isinstance(frozen["text"], str) and "not_read" not in frozen
    crop = reading._frozen_crop(m["cfg"], {"label": "docU/p1/o2"})               # the official read's frozen picture
    assert seen["docU/p1/o2"] == hashlib.sha256(crop).hexdigest()
    record = json.loads((sample_setup["output_root"] / "reads" / "rf" / "read.json").read_text(encoding="utf-8"))
    assert record["counts"] == {"read": 2, "not read": 0}


def test_a_frozen_line_never_enters_a_training_set(taller_reader):
    """training-set: Split by document; test lines never train"""
    from datetime import datetime, timezone

    from ghtr import cards, trainset

    m = taller_reader
    card = cards.load(m["cfg"], "C0001")
    ts = trainset.build(m["cfg"], m["cat"], card.trainset + "-check", card.trainset_params(),
                        datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc))
    assert not {r["label"] for r in ts.rows + ts.validation} & {"docU/p1/o1", "docU/p1/o2"}


@FROZEN
def test_the_pre_flight_names_every_line_it_cannot_make_and_writes_nothing(sample_setup, taller_reader, tmp_path,
                                                                          capsys, monkeypatch):
    """reading: Reads say how they were made"""
    from ghtr import real_rows

    m = taller_reader
    real_make_row = real_rows.make_row
    broken = {"docA/p1/l02", "docB/p1/l01"}

    def make_row(line, *args, **kwargs):
        if line["label"] in broken:
            raise ValueError(f"made-up: no picture for {line['label']}")
        return real_make_row(line, *args, **kwargs)

    monkeypatch.setattr(real_rows, "make_row", make_row)
    code, out = _run(capsys, "read", "--train", "m1", "--lines",
                     str(_lines(m, tmp_path, ["docA/p1/l01", "docA/p1/l02", "docB/p1/l01"])), "--name", "rp",
                     "--config", str(sample_setup["config"]))
    assert code == 2, out
    for label in sorted(broken):
        assert f"{label}: cannot make its picture: made-up: no picture for {label}" in out, out
    assert not (sample_setup["output_root"] / "reads" / "rp").exists()
