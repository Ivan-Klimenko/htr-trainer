"""The word rule's guards on numbers, the document guard on real foreign letters, and the set command attaching a later
method (release 20, 2026-12-04).

(R) The "foreign letters" guard does not fire on a Roman numeral standing as a number: a well-formed numeral written
with capital I, V and X only (I .. XXXIX), bounded on both sides by a digit, "/", ".", "-", a space or the line's edge
("26/IV 40", "XVIII", "15.V.40", "3/IX-41", a lone "V" between spaces). Anything with L, C, D or M ("CIVIL", "MIX",
"CD", "DIM"), an ill-formed run ("VX", "IIII"), lower case, any other Latin or Cyrillic letter, or those letters inside
a longer word ("Civil", "VIVA", "Data"), or text such as "Dr." or "No", is still foreign.
(D) The document guard counts only lines guarded for real foreign letters (after R): a document whose lines carry
Roman-numeral dates is not held for them.
(C) `ghtr trainset build --card C --catalogue BUILD`, with C's label method registered from BUILD after it was
written, attaches the method at set time: its plan names the method and the set has its machine row.
"""
import json
from datetime import datetime, timezone

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 20 (2026-12-04)")

from test_agree_document_foreign import GEO, _agree, _catalogue, _plant
from test_read_lines_agree import _label, _run
from test_word_rule_language_lexicon import g, lexicon_setup  # noqa: F401  (the registered made-up lexicon)
from test_labels_register import _register, registered_setup  # noqa: F401


def _one_pair(setup, rows):
    _plant(setup, "A1", "A", rows, 0)
    _plant(setup, "B1", "B", rows, 1)
    _catalogue(setup, rows)
    return ["--reads", "A1,B1"]


NUMERALS = [  # (line, text both readers wrote, kept?)
    ("a:r01", g("dedas") + " 26/IV 40", True),
    ("a:r02", "XVIII " + g("saukune"), True),
    ("a:r03", g("dedas") + " 15.V.40", True),
    ("a:r04", g("gamarjoba") + " V " + g("dedas"), True),          # a lone V between spaces
    ("a:r05", g("dedas") + " Civil", False),
    ("a:r06", g("dedas") + " VIVA", False),
    ("a:r07", "Data " + g("dedas"), False),
    ("a:r08", "Dr. " + g("dedas"), False),
    ("a:r09", "No " + g("dedas"), False),
    ("a:r10", g("dedas") + " при", False),            # Cyrillic
    # added 2026-12-04 (research): a numeral is a well-formed one of capital I, V, X only (1..39)
    ("a:r11", g("dedas") + " CIVIL", False),
    ("a:r12", g("dedas") + " MIX", False),
    ("a:r13", g("dedas") + " CD", False),
    ("a:r14", g("dedas") + " DIM", False),
    ("a:r15", g("dedas") + " VX", False),
    ("a:r16", g("dedas") + " IIII", False),
    ("a:r17", g("dedas") + " iv", False),                         # lower case stays foreign
    ("a:r18", g("dedas") + " XII", True),
    ("a:r19", "XXI " + g("saukune"), True),
    ("a:r20", g("dedas") + " 3/IX-41", True),
]


def test_a_roman_numeral_standing_as_a_number_is_not_foreign(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    rows = [(line, text, text) for line, text, _ in NUMERALS]
    code, out, kept, report = _agree(lexicon_setup, capsys, "numerals", _one_pair(lexicon_setup, rows))
    assert code == 0, out
    by_line = {x["line"]: x["guard"] for x in report["lines"]}
    for line, _, keep in NUMERALS:
        assert (_label(line) in kept) is keep, (line, by_line[_label(line)])
        if not keep:
            assert by_line[_label(line)] == "foreign letters", line


def test_the_document_guard_counts_only_real_foreign_letters(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    dates = [(f"a:d{i:02d}", (g("dedas") + f" {i + 1}/IV 40") if i < 4 else GEO, (g("dedas") + f" {i + 1}/IV 40")
              if i < 4 else GEO) for i in range(10)]                       # document "docd": 4 dated lines, no foreign
    real = [(f"a:f{i:02d}", (GEO + " Civil") if i < 3 else GEO, (GEO + " Civil") if i < 3 else GEO) for i in range(10)]
    code, out, kept, report = _agree(lexicon_setup, capsys, "docs", _one_pair(lexicon_setup, dates + real),
                                     "--document-foreign", "0.2")
    assert code == 0, out
    assert {_label(line) for line, *_ in dates} <= kept                     # not held for its dates
    held = [d["document"] for d in report["document_foreign"]["documents"]]
    assert held == ["docf"]                                                  # 3 of 10 real foreign: held


def test_the_set_command_attaches_a_method_registered_after_the_build(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    import hashlib

    s = registered_setup
    report = s["output_root"] / "labels-agree" / "ag1" / "report.json"
    report.write_text(json.dumps({**json.loads(report.read_text(encoding="utf-8")),
                                  "catalogue_build": "20260109T120000Z"}), encoding="utf-8")
    code, out = _register(capsys, s)
    assert code == 0, out
    cards = s["records_root"] / "cards"
    text = (cards / "C0001.toml").read_text(encoding="utf-8").replace('id = "C0001"', 'id = "C0009"')
    text = text.replace('trainset = "C0001-train"',
                        'trainset = "C0009-train"\nlabel_method = "agree/1"\narbiter_masks = false', 1)
    text = text.replace('weights = { confirmed = 6, unconfirmed = 2 }',
                        'weights = { confirmed = 6, unconfirmed = 2, machine = 1 }', 1)
    text = text.replace('differences = ["first card: nothing to compare with"]',
                        'differences = ["first card: nothing to compare with", "label method agree/1: machine labels '
                        'from the agreement run ag1: its kept lines, their doubt as given"]', 1)
    text = text.replace("[sources]\n", '[sources]\nlabel_method = "made-up: the agreement run ag1"\n'
                        'arbiter_masks = "made-up: no masks"\n', 1)
    path = cards / "C0009.toml"
    path.write_text(text, encoding="utf-8")
    legacy = s["records_root"] / "legacy_picture_rule.toml"
    legacy.write_text(legacy.read_text(encoding="utf-8").rstrip("\n") +
                      f'\nC0009 = "{hashlib.sha256(path.read_bytes()).hexdigest()}"\n', encoding="utf-8")
    code, out = _run(capsys, "trainset", "build", "--card", "C0009", "--catalogue", "20260109T120000Z",
                     "--config", str(s["config"]))
    assert code == 0, out
    assert "label methods attached at set time: agree/1" in out, out
    plan = json.loads((s["output_root"] / "trainsets" / "C0009-train" / "plan.json").read_text(encoding="utf-8"))
    assert plan["methods_attached_at_set_time"] == ["agree/1"] and plan["machine"]["rows"] >= 1
