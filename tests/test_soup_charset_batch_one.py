"""A real soup's members may differ in character set; a named read at batch 1 (2026-12-03; tests first).

(C) On the server `ghtr soup make` refused A+B soups, "members have different character sets": A's training set had a
Latin "L", B's had none. The real model's reader never uses the character set (only the tiny CRNN's output layer is
built from it), so for the real model check_members compares the base, the model and the processor, not the character
set; the soup's record lists each member's character set. The tiny model keeps the character-set rule (pinned here,
unmarked: it holds today).
(B1) `read --lines ... --batch 1` failed on the server with the real model, "stopped after part 0 of 3 (object of type
'NoneType' has no len())", while batch 8, 32 and 64 worked. On the code side the one difference at batch 1 is the read
path's call: reading.read_in_batches gives the real model one picture at a time with batch_size=1, so real.read encodes
a single-image batch (the processor with one text and padding=True) and generates from it. The sample's tiny model reads
at batch 1 (tests/test_read_batch.py::test_the_same_lines_read_alike_at_batch_1_8_and_32), so only the real model can
show the fault: the pin is in the real_model group (not run on the Mac). The server's traceback will name the line.
"""
import json

import pytest

from test_soup_real_base import BASE_A, _member, _stand_in_average

CHARSET = pytest.mark.xfail(strict=True,
                            reason="tests-first: real soups ignore the character set; a read at batch 1 (2026-12-03)")


def _charset(folder, charset):
    path = folder / "receipt.json"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**receipt, "charset": charset}), encoding="utf-8")


@CHARSET
def test_real_members_with_different_character_sets_make_a_soup(sample_setup, monkeypatch):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    _stand_in_average(monkeypatch)
    first = _member(sample_setup, "A-s1", "1" * 64, BASE_A, 1)
    second = _member(sample_setup, "B-s1", "2" * 64, BASE_A, 1)
    _charset(first, "made-up letters with L")
    _charset(second, "made-up letters")
    record = soups.make(cfg, "soup-AB", [first, second])
    assert [(m["run"], m["charset"]) for m in record["members"]] == [("A-s1", "made-up letters with L"),
                                                                      ("B-s1", "made-up letters")]


def test_tiny_members_with_different_character_sets_are_still_refused():
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups

    found = [{"run": run, "start": "s" * 64, "model": "tiny-sample", "charset": charset, "processor": {"height": 32},
              "base": None} for run, charset in (("t1", "abc"), ("t2", "abcd"))]
    with pytest.raises(soups.SoupError, match=r"members have different character sets: t1 \(charset abc\), t2 "):
        soups.check_members(found)


@CHARSET
def test_real_members_seeing_pictures_differently_are_still_refused(sample_setup, monkeypatch):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    _stand_in_average(monkeypatch)
    first = _member(sample_setup, "A-s1", "1" * 64, BASE_A, 1)
    second = _member(sample_setup, "B-s1", "2" * 64, BASE_A, 1)
    _charset(second, "made-up letters")                          # a different set too: the processor is named
    path = second / "receipt.json"
    receipt = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**receipt, "processor": {"line_height": 48}}), encoding="utf-8")
    with pytest.raises(soups.SoupError, match=r"members see pictures differently"):
        soups.make(cfg, "soup-AB", [first, second])


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=20, minutes=10)
def test_real_named_read_path_reads_at_batch_1():
    """reading: Reads say how they were made

    The read path at batch 1 on the real model: reading.read_in_batches gives the model one picture at a time with
    batch_size=1; every picture gets a text (the server's 'NoneType has no len()' at batch 1 is the fault pinned)."""
    from test_adapter import _model

    from ghtr import reading
    from ghtr.real import sample_lines

    model = _model()
    pictures, _ = sample_lines(3)
    one = reading.read_in_batches(model, pictures, 1)
    assert len(one) == 3 and all(isinstance(t, str) for t in one)
    assert len(model.read(pictures[:1], batch_size=1)) == 1
