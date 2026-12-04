"""Keep out machine labels without a letter (release 28; the owner 2026-12-04 about 13:50, "3. yes" to "Keep lines with
no letter out of training?", words file 2026-12-04-five-questions).

A card key value `[data] keep_out = [..., "no letter"]` takes out a machine line whose chosen reading has no letter at
all (only digits, punctuation, signs or spaces: "30/8/56", "№ 189", "-"), training and validation alike, reason
"no letter in the machine label"; it is counted in plan["machine"]["out"] and the exclusions like the other keep-outs.
A line with the owner's text is never taken out by it (the owner's text beats it). Without the value the set is as
today. A letter is any character Unicode calls alphabetic (Georgian, Latin, Cyrillic, ...).
"""
import pytest

from test_card_method_only import p2f_with_validation  # noqa: F401
from test_keep_out_validation_method import _build_with, _labels, _line

pytestmark = pytest.mark.xfail(reason="tests-first: release 28 (2026-12-04)")

NO_LETTER = "no letter in the machine label"


def _plant(s, label, method, text):
    line = _line(s, label)
    hits = [m for m in line["machine"] if m["method"] == method]
    assert hits, (label, method)
    for m in hits:
        m["text"] = text


def test_machine_lines_without_a_letter_are_kept_out_training_and_validation(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    s = p2f_with_validation
    _plant(s, "docB/p1/l02", "p2f/1", "30/8/56")
    _plant(s, "docV/p1/l03", "p2f-val/1", "№ 189")
    assert {"docB/p1/l02", "docV/p1/l03"} <= _labels(_build_with(s))                  # without the value: as today
    ts = _build_with(s, keep_out=["no letter"])
    assert "docB/p1/l02" not in _labels(ts) and "docV/p1/l03" not in _labels(ts)
    assert ts.plan["machine"]["out"][NO_LETTER] == 2 and ts.plan["exclusions"][NO_LETTER] == 2
    assert {x["label"] for x in ts.machine_out if x["reason"] == NO_LETTER} == {"docB/p1/l02", "docV/p1/l03"}


def test_a_machine_line_with_any_letter_stays(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    s = p2f_with_validation
    _plant(s, "docB/p1/l02", "p2f/1", "30 მესამე 56")
    _plant(s, "docV/p1/l03", "p2f-val/1", "№ 189 მესამე")
    ts = _build_with(s, keep_out=["no letter"])
    assert {"docB/p1/l02", "docV/p1/l03"} <= _labels(ts)
    assert NO_LETTER not in ts.plan["exclusions"]


def test_the_owners_text_is_never_taken_out_by_it(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    s = p2f_with_validation
    line = _line(s, "docA/p1/l01")
    assert line["text"] is not None or line["starting_text"] is not None                # a line with the owner's text
    line["text"] = "30/8/56"
    assert "docA/p1/l01" in _labels(_build_with(s, keep_out=["no letter"]))


def test_the_card_takes_the_value(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    from ghtr import cards

    assert "no letter" in cards.KEEP_OUT
