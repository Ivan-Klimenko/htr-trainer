"""A named read's pre-flight in worker processes, its first part kept (release 12, 2026-12-03).

On the server the pre-flight of `ghtr read --lines` (release 10: every line's picture made before the first model read)
took ~5 minutes for 1,500 lines on one core before every read, and part 1's pictures were then made again. Now:
`read --lines ... --workers N` (default 1, as before) makes the pre-flight's pictures in N worker processes, as the set
build makes its pictures (trainset.pictures_in_workers); read.json records "workers". The pictures the pre-flight made
for the first part are kept and read in part 1, not made again; later parts make theirs as before. Pinned on the
sample: two workers give the same pictures (hashes), model inputs and texts as one; a line whose picture cannot be
made is still named, every such line in the one refusal, nothing written; each part-1 line is pictured in the reading
process one time fewer than a later part's line.
"""
import json

import pytest

from test_read_lines_agree import _run, taller_reader  # noqa: F401  (run m1, the V2/2 model, and its catalogue)
from test_read_parts_suggested import FIVE, _lines_file, _read_rows

def _read(sample_setup, m, tmp_path, capsys, name, workers, labels=FIVE):
    return _run(capsys, "read", "--train", "m1", "--lines", str(_lines_file(m, tmp_path, labels, f"{name}.txt")),
                "--name", name, "--batch", "2", "--workers", str(workers), "--config", str(sample_setup["config"]))


def test_two_workers_make_the_same_pictures_and_texts_as_one(sample_setup, taller_reader, tmp_path, capsys):
    """reading: Reads say how they were made"""
    m = taller_reader
    rows = {}
    for workers in (1, 2):
        code, out = _read(sample_setup, m, tmp_path, capsys, f"w{workers}", workers)
        assert code == 0, out
        folder = sample_setup["output_root"] / "reads" / f"w{workers}"
        record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
        assert record["workers"] == workers and record["counts"] == {"read": 5, "not read": 0}
        rows[workers] = [{k: r[k] for k in ("label", "cut", "picture_sha256", "model_input_sha256", "text")}
                         for r in _read_rows(folder)]
    assert [r["label"] for r in rows[1]] == FIVE
    assert rows[2] == rows[1]


def test_with_two_workers_a_refusal_still_names_every_line(sample_setup, taller_reader, tmp_path, capsys):
    """reading: Reads say how they were made

    A fault the worker processes meet themselves (a page file that is not a picture), so nothing is planted in this
    process: both lines of that page are named in the one refusal, exit 2, nothing written."""
    from ghtr.pages_layout import page_store

    m = taller_reader
    page = m["cat"].lines[m["ids"]["docA/p1/l01"]]["page_names"][0]
    path = page_store(m["cfg"]) / page
    path.chmod(0o644)
    path.write_bytes(b"made-up: not a picture")
    labels = ["docA/p1/l01", "docB/p1/l01", "docA/p1/l02"]
    code, out = _read(sample_setup, m, tmp_path, capsys, "rW", 2, labels)
    assert code == 2, out
    assert "docA/p1/l01: cannot make its picture: " in out and "docA/p1/l02: cannot make its picture: " in out, out
    assert "docB/p1/l01: cannot make" not in out, out
    assert not (sample_setup["output_root"] / "reads" / "rW").exists()


@pytest.mark.parametrize("workers", [1, 2])
def test_part_one_is_not_pictured_again(sample_setup, taller_reader, tmp_path, capsys, monkeypatch, workers):
    """reading: Reads say how they were made

    Parts of 2 lines (FIVE: parts 1, 2, 3). The set build's row maker is counted in the reading process: a part-1 line
    is pictured there one time fewer than a later part's line (its part reads the pre-flight's picture), and every
    later line is pictured there by its part."""
    from collections import Counter

    from ghtr import reading

    m = taller_reader
    monkeypatch.setattr(reading, "PART_SIZE", 2)
    monkeypatch.setattr(reading, "BATCHES_PER_PART", 1)
    monkeypatch.setattr(reading, "KEEP_PICTURES", 2)     # corrected 2026-12-03 (release 17 keeps every part's pictures
    calls, real_row = Counter(), reading.trainer_row     # up to KEEP_PICTURES): the bound at one part keeps this pin

    def trainer_row(line, *args, **kwargs):
        calls[line["label"]] += 1
        return real_row(line, *args, **kwargs)

    monkeypatch.setattr(reading, "trainer_row", trainer_row)
    code, out = _read(sample_setup, m, tmp_path, capsys, f"p{workers}", workers)
    assert code == 0, out
    first, later = FIVE[:2], FIVE[2:]
    assert all(calls[label] >= 1 for label in later), calls
    assert all(calls[a] == calls[b] - 1 for a in first for b in later), calls
