"""The word rule joins two readers by line, not by read (release 15, 2026-12-03).

Two readers may read the same lines in differently cut files (one switched to double files earlier than the other):
`labels agree --reads-a A1,A2,... --reads-b B1,B2,...` puts every read of the first reader on side a and every read of
the second on side b and joins them by line. Refused before anything is written: a read of another catalogue build, a
read of a side not of that side's one model (model_sha256), a line twice within a side, or two sides that do not hold
exactly the same lines (the first few missing on each side named). Each report line names the two reads it came from,
and so does each kept row; the named desk takes each line's readings from them. The sides go with the word rule; the
document guard works over them as over joined pairs.
"""
import json

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: two readers joined by line (2026-12-03)")

from test_agree_document_foreign import GEO, RUS, _agree, _catalogue, _plant, _rows
from test_read_lines_agree import _label, _run
from test_word_rule_language_lexicon import lexicon_setup  # noqa: F401  (the registered made-up lexicon)

OLD, NEW = ("0.2.50", 64, None), ("0.2.51", 64, 6)


def _files(doc="x", foreign=0):
    """Four files of three lines of document `doc` (12 lines, the first `foreign` read in Cyrillic by side a)."""
    rows = _rows(doc, 12, foreign)
    return [rows[0:3], rows[3:6], rows[6:9], rows[9:12]]


def _tonight(setup, files, model_a2="A", b_files=None):
    """Side a: files 1, 2, 3+4 (the first two as 0.2.50 wrote them); side b: files 1, 2+3, 4."""
    f1, f2, f3, f4 = files
    _plant(setup, "A1", "A", f1, 0, release=OLD)
    _plant(setup, "A2", model_a2, f2, 0, release=OLD)
    _plant(setup, "A34", "A", f3 + f4, 0, release=NEW)
    b_files = b_files or (("B1", f1, OLD), ("B23", f2 + f3, OLD), ("B4", f4, NEW))
    for name, rows, release in b_files:
        _plant(setup, name, "B", rows, 1, release=release)
    _catalogue(setup, f1 + f2 + f3 + f4)
    return ["--reads-a", "A1,A2,A34", "--reads-b", ",".join(name for name, _, _ in b_files)]


def test_tonights_shape_joins_by_line_and_names_each_lines_two_reads(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "sides", _tonight(lexicon_setup, _files()))
    assert code == 0, out
    assert len(kept) == 12 and report["kept"] == 12
    assert report["reads"] == {"a": ["A1", "A2", "A34"], "b": ["B1", "B23", "B4"]}
    by_line = {x["line"]: x["reads"] for x in report["lines"]}
    assert by_line[_label("a:x00")] == ["A1", "B1"]
    assert by_line[_label("a:x04")] == ["A2", "B23"]
    assert by_line[_label("a:x07")] == ["A34", "B23"]
    assert by_line[_label("a:x10")] == ["A34", "B4"]
    rows = {json.loads(x)["line"]: json.loads(x) for x in (lexicon_setup["output_root"] / "labels-agree" / "sides" /
                                                           "agree.jsonl").read_text(encoding="utf-8").splitlines()}
    assert rows[_label("a:x07")]["reads"] == ["A34", "B23"]
    assert report["read_batches"] == {n: 64 for n in ("A1", "A2", "A34", "B1", "B23", "B4")}


def test_the_document_guard_works_over_the_sides(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "sidesdoc", _tonight(lexicon_setup, _files(foreign=3)),
                                     "--document-foreign", "0.2")
    assert code == 0, out
    assert kept == set() and report["guarded"] == {"foreign letters": 3,
                                                   "document's foreign-letter share at or above 0.2": 9}
    assert report["document_foreign"]["documents"][0]["handwritten lines"] == 12


def test_sides_holding_different_lines_are_refused_naming_the_first_missing(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    f1, f2, f3, f4 = _files()
    pairs = _tonight(lexicon_setup, [f1, f2, f3, f4], b_files=(("B1", f1, OLD), ("B23", f2 + f3, OLD)))
    code, out, _, _ = _agree(lexicon_setup, capsys, "short", pairs)
    assert code == 2, out
    assert (f"the two sides hold different lines: 3 only in side a ({_label('a:x09')}, {_label('a:x10')}, "
            f"{_label('a:x11')}), 0 only in side b") in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "short").exists()


def test_a_line_twice_within_a_side_is_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    f1, f2, f3, f4 = _files()
    pairs = _tonight(lexicon_setup, [f1, f2, f3, f4],
                     b_files=(("B1", f1, OLD), ("B23", f2 + f3, OLD), ("B34", f3 + f4, NEW)))
    code, out, _, _ = _agree(lexicon_setup, capsys, "twice", pairs)
    assert code == 2 and f"a line twice in side b: {_label('a:x06')} (B23 and B34)" in out, out


def test_a_read_of_another_model_within_a_side_is_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, _, _ = _agree(lexicon_setup, capsys, "model", _tonight(lexicon_setup, _files(), model_a2="C"))
    assert code == 2 and "A2 is not of the same model as A1 (every read of side a is one model)" in out, out


def test_a_read_of_another_build_is_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    f1, f2, f3, f4 = _files()
    pairs = _tonight(lexicon_setup, [f1, f2, f3, f4])
    folder = lexicon_setup["output_root"] / "reads" / "B4"
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    (folder / "read.json").write_text(json.dumps({**record, "catalogue_build": "20260110T120000Z"}), encoding="utf-8")
    code, out, _, _ = _agree(lexicon_setup, capsys, "build", pairs)
    assert code == 2 and "B4 and A1 read different catalogue builds" in out, out


def test_the_named_desk_takes_each_lines_readings_from_its_own_two_reads(lexicon_setup, capsys):
    """desk: One card per line, one mechanic per kind of card"""
    from types import SimpleNamespace

    from ghtr import named_desk
    from ghtr.cli import from_args

    code, out, _, _ = _agree(lexicon_setup, capsys, "sidesdesk", _tonight(lexicon_setup, _files()))
    assert code == 0, out
    ids = ("a:x00", "a:x07")
    catalogue = SimpleNamespace(lines={line: {"label": _label(line)} for line in ids})
    filled = named_desk.from_agree(from_args(str(lexicon_setup["config"])), "sidesdesk",
                                   [{"line": line} for line in ids], catalogue)
    assert [r["reader"] for r in filled[0]["readings"]] == ["A1", "B1"]
    assert [r["reader"] for r in filled[1]["readings"]] == ["A34", "B23"]
    assert filled[1]["readings"][0]["text"] == GEO and RUS not in json.dumps(filled, ensure_ascii=False)


def test_the_side_form_is_whole(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _tonight(lexicon_setup, _files())
    code, out, _, _ = _agree(lexicon_setup, capsys, "half", pairs[:2])
    assert code == 2 and "--reads-a goes with --reads-b" in out, out
    code, out, _, _ = _agree(lexicon_setup, capsys, "both", ["--reads", "A1,B1"] + pairs)
    assert code == 2 and "give --reads pairs or --reads-a / --reads-b, not both" in out, out
    code, out = _run(capsys, "labels", "agree", *pairs, "--name", "chars", "--config", str(lexicon_setup["config"]))
    assert code == 2 and "--reads-a / --reads-b go with --rule words" in out, out
