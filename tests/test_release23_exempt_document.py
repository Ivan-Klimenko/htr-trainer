"""A document exempt from the document guard, on the owner's decision (release 23, 2026-12-04).

A document tag may say `exempt = "document guard"` (records/document_tags.toml, [documents."<doc>"], its source an
owner's decision like any document tag). `labels agree --document-foreign D` never holds such a document, whatever its
share; its lines are still guarded line by line ("foreign letters" and the rest); the report lists each exempt document
with its share and the tag's source. Any other value of `exempt` is refused.
"""
import json

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 23 (2026-12-04)")

from test_agree_document_foreign import _agree, _docs, _pairs, _rows
from test_read_lines_agree import _label
from test_word_rule_language_lexicon import lexicon_setup  # noqa: F401  (the registered made-up lexicon)


def _exempt(setup, value="document guard", doc="docx"):
    records = setup["records_root"]
    (records / "decisions").mkdir(exist_ok=True)
    (records / "decisions" / "D0424.json").write_text(json.dumps(
        {"id": "D0424", "date": "2026-12-04", "decision": f"{doc} is exempt from the document guard",
         "words": "made-up words for the sample: yes, exempt it"}), encoding="utf-8")
    (records / "document_tags.toml").write_text(
        f'[documents.{doc}]\nscript = "Georgian"\nexempt = "{value}"\nsource = "decision:D0424"\n', encoding="utf-8")


def test_an_exempt_document_is_not_held_and_its_lines_are_still_guarded(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _docs(lexicon_setup)                           # docx: 3 of 10 handwritten lines foreign (held at 0.2)
    _exempt(lexicon_setup)
    code, out, kept, report = _agree(lexicon_setup, capsys, "exempt", pairs, "--document-foreign", "0.2")
    assert code == 0, out
    guards = {x["line"]: x["guard"] for x in report["lines"]}
    assert [guards[_label(f"a:x{i:02d}")] for i in range(3)] == ["foreign letters"] * 3      # still guarded
    assert {_label(f"a:x{i:02d}") for i in range(3, 10)} <= kept                              # not held
    assert report["document_foreign"]["documents"] == []
    assert report["document_foreign"]["exempt"] == [{"document": "docx", "share": 0.3, "source": "decision:D0424"}]


def test_without_the_tag_the_document_is_held_as_before(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "noexempt", _docs(lexicon_setup), "--document-foreign", "0.2")
    assert code == 0, out
    assert [d["document"] for d in report["document_foreign"]["documents"]] == ["docx"]
    assert report["document_foreign"]["exempt"] == []


def test_an_unknown_exemption_is_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _docs(lexicon_setup)
    _exempt(lexicon_setup, "everything")
    code, out, _, _ = _agree(lexicon_setup, capsys, "badexempt", pairs, "--document-foreign", "0.2")
    assert code == 2 and "docx: unknown exemption 'everything'" in out, out


def test_an_exempt_document_without_foreign_lines_is_listed_with_share_0_and_nothing_else_changes(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    x, y, z, w = _rows("x", 10, 3), _rows("y", 10, 1), _rows("z", 4, 2), _rows("w", 10, 0)
    pairs = _pairs(lexicon_setup, x[:5] + y[:5] + z + w[:5], x[5:] + y[5:] + w[5:])
    code, out, kept0, report0 = _agree(lexicon_setup, capsys, "plain", pairs, "--document-foreign", "0.2")
    assert code == 0, out
    _exempt(lexicon_setup, doc="docw")
    code, out, kept1, report1 = _agree(lexicon_setup, capsys, "wexempt", pairs, "--document-foreign", "0.2")
    assert code == 0, out
    assert kept1 == kept0
    assert report1["document_foreign"]["exempt"] == [{"document": "docw", "share": 0.0, "source": "decision:D0424"}]
    assert report1["document_foreign"]["documents"] == report0["document_foreign"]["documents"]
    assert [d["document"] for d in report0["document_foreign"]["documents"]] == ["docx"]
    for key in ("guarded", "kept", "dropped"):
        assert report1[key] == report0[key]
    assert [(x["line"], x["guard"]) for x in report1["lines"]] == [(x["line"], x["guard"]) for x in report0["lines"]]
