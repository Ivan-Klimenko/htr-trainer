"""A soup of real-model runs reads named lines (release 11, 2026-12-03).

Found on the server: `read --soup NAME --lines FILE` failed in 0.2.47 at reading.soup_named_rule with "TypeError:
unhashable type: 'dict'": the members' rules were compared as a set, and a real member's read height is its receipt's
processor value, which for the real model is a value with its source ({"value": 64, "source": "card ..."},
models.processor_record), not a number. The tiny model's receipts hold plain numbers, so it never showed. The members'
rules are compared by a canonical form, a height by its value (two cards of one recipe name their sources apart):
equal rules read the named lines; different ones are refused by name, as before. Planted on the tiny soup: its
members' receipts given the real processor's shape.
"""
import json

import pytest

from test_read_lines_agree import _run
from test_soup_cli import two_runs  # noqa: F401
from test_soup_named_read import soup_lines  # noqa: F401
from test_train import ready  # noqa: F401

RULE = pytest.mark.xfail(strict=True, reason="tests-first: a soup's real-shaped rules compared by value (2026-12-03)")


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


@RULE
def test_a_soup_of_real_shaped_members_with_one_rule_reads_named_lines(sample_setup, soup_lines, capsys):
    """reading: Read the way the model trained"""
    s = soup_lines
    _real_shaped(s, "run_a", 64, "made-up: card C0001, the line height it trained at")
    _real_shaped(s, "run_b", 64, "made-up: card C0002, the line height it trained at")
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--lines", str(s["lines"]), "--name", "rr")
    assert code == 0, out
    record = json.loads((sample_setup["output_root"] / "reads" / "rr" / "read.json").read_text(encoding="utf-8"))
    assert (record["state"], record["counts"]) == ("complete", {"read": 3, "not read": 0})


@RULE
def test_a_soup_of_real_shaped_members_with_different_heights_is_refused_by_name(sample_setup, soup_lines, capsys):
    """reading: Read the way the model trained"""
    s = soup_lines
    _real_shaped(s, "run_a", 64, "made-up: card C0001, the line height it trained at")
    _real_shaped(s, "run_b", 48, "made-up: card C0002, the line height it trained at")
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--lines", str(s["lines"]), "--name", "rh")
    assert code == 2 and "members read with different rules: run_a: " in out, out
    assert "height 64;" in out and "run_b: " in out and out.rstrip().endswith("height 48"), out
    assert not (sample_setup["output_root"] / "reads" / "rh").exists()
