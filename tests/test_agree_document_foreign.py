"""The word rule's document guard and the joined run (release 9, 2026-12-03).

`labels agree` takes `--reads A,B` once per pair: the pairs of one relabel (each file read by both readers) are joined
in one run, so a document's share is its share over the whole relabel and one run is registered. All pairs read the
same catalogue build, the first reads are of one model (model_sha256) and the second of another, and no line is in
two pairs; otherwise the run is refused before anything is written.

Under `--rule words`, `--document-foreign D` (D in (0, 1], optional, stated in the rule and the report): after the
line guards, for every document (the first part of a line's label) with at least DOCUMENT_LINES_AT_LEAST (10) lines of
the cutter's kind "handwritten" in the run, the share of those handwritten lines guarded "foreign letters" (printed
lines leave by the keep-out: a form's printed Russian words must not hold out a Georgian hand); at or above D every
remaining kept line of that document is guarded "document's foreign-letter share at or above D", counted. The kind
comes from the reads' catalogue build (as the turn split does); without the build in the output root the guard
refuses. The report lists every judged document at or above D with both counts (all lines; handwritten lines) and the
lines kept before. A document with fewer handwritten lines is never judged. Pairs read under different releases
(batch, workers, package) join.
"""
import json

import pytest

from test_read_lines_agree import _cut, _label, _run
from test_word_rule_language_lexicon import g, lexicon_setup  # noqa: F401  (the registered made-up lexicon)

GEO = g("gamarjoba dedas")
RUS = "привет"          # Cyrillic: the "foreign letters" guard
BUILD = "20260109T120000Z"



def _rows(doc, n, foreign, start=0):
    """n lines of document `doc` (its label is doc<doc>/p1/...), the first `foreign` read in Cyrillic by A."""
    return [(f"a:{doc}{i:02d}", RUS if i - start < foreign else GEO, GEO) for i in range(start, start + n)]


def _catalogue(setup, rows, printed=(), build=BUILD):
    """The reads' catalogue build: every planted line handwritten except `printed` (line ids)."""
    folder = setup["output_root"] / "catalogue" / build
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "build.json").write_text(json.dumps({"accounting": {}, "pages_index": {}}), encoding="utf-8")
    (folder / "conflicts.json").write_text("[]", encoding="utf-8")
    (folder / "catalogue.jsonl").write_text("".join(json.dumps(
        {"id": line, "label": _label(line), "turned": 0, "kind": "printed" if line in printed else "handwritten"})
        + "\n" for line, *_ in rows), encoding="utf-8")


def _plant(setup, name, model, rows, column, build=BUILD, release=("0.2.50", 64, None)):
    folder = setup["output_root"] / "reads" / name
    folder.mkdir(parents=True)
    package, batch, workers = release
    (folder / "read.json").write_text(json.dumps({"kind": "named lines", "train_run": f"made-up-{model}",
                                                  "model_sha256": model * 8, "catalogue_build": build,
                                                  "package": package, "batch": batch, "workers": workers,
                                                  "rule": {"picture_kind": "V2/2", "ends": None, "from": "planted"}}),
                                      encoding="utf-8")
    (folder / "reads.jsonl").write_text("".join(
        json.dumps({"line_id": line, "label": _label(line), "cut": _cut(line), "text": (a, b)[column]},
                   ensure_ascii=False) + "\n" for line, a, b in rows), encoding="utf-8")


def _pairs(setup, *parts, build2=BUILD, model_a2="A", printed=(), catalogue=True):
    """One pair of reads (A<i>, B<i>) per part; part i's first read is of model `A` (or `model_a2` for the second);
    the first pair as release 0.2.50 wrote it (batch 64, no workers), the others as 0.2.51 (batch 64, workers 6)."""
    names = []
    for i, rows in enumerate(parts, 1):
        release = ("0.2.50", 64, None) if i == 1 else ("0.2.51", 64, 6)
        _plant(setup, f"A{i}", model_a2 if i == 2 else "A", rows, 0, BUILD if i == 1 else build2, release)
        _plant(setup, f"B{i}", "B", rows, 1, BUILD if i == 1 else build2, release)
        names += ["--reads", f"A{i},B{i}"]
    if catalogue:
        _catalogue(setup, [r for rows in parts for r in rows], printed)
    return names


def _agree(setup, capsys, name, pairs, *extra):
    code, out = _run(capsys, "labels", "agree", *pairs, "--name", name, "--rule", "words", "--lexicon",
                     "made-up-words", "--undecided", "first", "--min-agreement", "0.8", *extra,
                     "--config", str(setup["config"]))
    folder = setup["output_root"] / "labels-agree" / name
    if code != 0:
        return code, out, None, None
    kept = {json.loads(x)["line"] for x in (folder / "agree.jsonl").read_text(encoding="utf-8").splitlines() if x}
    return code, out, kept, json.loads((folder / "report.json").read_text(encoding="utf-8"))


def _docs(setup):
    """Handwritten: x 10 lines (5 in each pair), 3 foreign; y 10 lines, 1 foreign; z 4 lines, 2 foreign. f (a form
    page): 10 handwritten lines with 1 foreign and 10 printed lines with 8 foreign."""
    x, y, z = _rows("x", 10, 3), _rows("y", 10, 1), _rows("z", 4, 2)
    f_hand, f_print = _rows("f", 10, 1), _rows("f", 10, 8, start=10)
    return _pairs(setup, x[:5] + y[:5] + z + f_hand, x[5:] + y[5:] + f_print,
                  printed={line for line, *_ in f_print})


def test_a_document_at_or_above_the_share_loses_its_kept_lines_over_the_joined_pairs(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "d02", _docs(lexicon_setup), "--document-foreign", "0.2")
    assert code == 0, out
    guard = "document's foreign-letter share at or above 0.2"
    by_line = {x["line"]: x["guard"] for x in report["lines"]}
    assert [by_line[_label(f"a:x{i:02d}")] for i in range(10)] == ["foreign letters"] * 3 + [guard] * 7
    assert not any(_label(f"a:x{i:02d}") in kept for i in range(10))
    assert {_label(f"a:y{i:02d}") for i in range(1, 10)} <= kept           # 1 of 10: stays
    assert {_label(f"a:z{i:02d}") for i in range(2, 4)} <= kept            # 4 lines: never judged
    assert {_label(f"a:f{i:02d}") for i in range(1, 10)} <= kept           # 1 of 10 handwritten: not held
    assert report["guarded"][guard] == 7 and report["guarded"]["foreign letters"] == 3 + 1 + 2 + 1 + 8
    assert report["kept"] == 9 + 2 + 9 + 2 and report["dropped"] == 44 - 22
    assert report["document_foreign"] == {
        "at_least": 0.2, "lines_at_least": 10, "kind": "handwritten",
        "documents": [{"document": "docx", "share": 0.3, "handwritten lines": 10, "handwritten foreign letters": 3,
                       "all lines": 10, "all foreign letters": 3, "kept before": 7}],
        "exempt": []}                       # corrected 2026-12-04 (release 23): the report lists exempt documents
    assert "document's foreign-letter share at least 0.2" in report["rule"]
    assert report["guards"]["order"][-1] == guard
    assert report["reads"] == [["A1", "B1"], ["A2", "B2"]]


@pytest.mark.parametrize("at_least, held", [("0.3", True), ("0.31", False)])
def test_a_document_at_exactly_the_share_is_held_and_just_under_it_is_not(lexicon_setup, capsys, at_least, held):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, f"d{at_least}", _docs(lexicon_setup),
                                     "--document-foreign", at_least)
    assert code == 0, out
    assert (_label("a:x05") in kept) is not held
    assert [d["document"] for d in report["document_foreign"]["documents"]] == (["docx"] if held else [])


def test_without_the_parameter_nothing_changes(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "dnone", _docs(lexicon_setup))
    assert code == 0, out
    assert report["kept"] == 7 + 9 + 2 + 9 + 2 and report["document_foreign"] is None
    assert "document's" not in report["rule"] and "document's" not in json.dumps(report["guards"])


def test_one_pair_still_reports_its_reads_as_before(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, _, report = _agree(lexicon_setup, capsys, "one", _pairs(lexicon_setup, _rows("x", 3, 0)))
    assert code == 0, out
    assert report["reads"] == ["A1", "B1"]                       # one pair: the old shape, so old reports compare


@pytest.mark.parametrize("value", ["0", "1.5", "x"])
def test_the_share_must_be_in_zero_one(lexicon_setup, capsys, value):
    """labels: Weak-agreement lines"""
    code, out, _, _ = _agree(lexicon_setup, capsys, f"bad{value}", _docs(lexicon_setup), "--document-foreign", value)
    assert code == 2 and f"--document-foreign {value}: give D in (0, 1]" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / f"bad{value}").exists()


def test_the_share_goes_with_the_word_rule(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _pairs(lexicon_setup, _rows("x", 3, 0))
    code, out = _run(capsys, "labels", "agree", *pairs, "--name", "chars", "--document-foreign", "0.2",
                     "--config", str(lexicon_setup["config"]))
    assert code == 2 and "--document-foreign goes with --rule words" in out, out


def test_pairs_of_different_builds_are_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _pairs(lexicon_setup, _rows("x", 3, 0), _rows("y", 3, 0), build2="20260110T120000Z")
    code, out, _, _ = _agree(lexicon_setup, capsys, "builds", pairs)
    assert code == 2 and "A2 and A1 read different catalogue builds" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "builds").exists()


def test_pairs_of_different_first_readers_are_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _pairs(lexicon_setup, _rows("x", 3, 0), _rows("y", 3, 0), model_a2="C")
    code, out, _, _ = _agree(lexicon_setup, capsys, "readers", pairs)
    assert code == 2 and "A2 is not of the same model as A1 (the first reads of every pair are one model)" in out, out


def test_a_line_in_two_pairs_is_refused(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _pairs(lexicon_setup, _rows("x", 3, 0), _rows("x", 4, 0)[2:])
    code, out, _, _ = _agree(lexicon_setup, capsys, "twice", pairs)
    assert code == 2 and f"a line in two pairs: {_label('a:x02')} (A1,B1 and A2,B2)" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "twice").exists()


def test_the_guard_refuses_without_the_reads_catalogue_build(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _pairs(lexicon_setup, _rows("x", 10, 3), catalogue=False)
    code, out, _, _ = _agree(lexicon_setup, capsys, "nobuild", pairs, "--document-foreign", "0.2")
    assert code == 2 and (f"--document-foreign needs the reads' catalogue build {BUILD} in the output root (the "
                          "cutter's kind of each line)") in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "nobuild").exists()


def test_pairs_read_under_different_releases_join(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "mixed", _pairs(lexicon_setup, _rows("x", 3, 0),
                                                                            _rows("y", 3, 0)))
    assert code == 0, out
    assert len(kept) == 6 and report["read_batches"] == {"A1": 64, "B1": 64, "A2": 64, "B2": 64}


def test_the_named_desk_takes_each_lines_readings_from_its_own_pair_of_a_joined_run(lexicon_setup, capsys):
    """desk: One card per line, one mechanic per kind of card"""
    from types import SimpleNamespace

    from ghtr import named_desk
    from ghtr.cli import from_args

    rows1, rows2 = [("a:x00", GEO, GEO)], [("a:y00", RUS, GEO)]
    code, out, _, _ = _agree(lexicon_setup, capsys, "joined", _pairs(lexicon_setup, rows1, rows2))
    assert code == 0, out
    catalogue = SimpleNamespace(lines={line: {"label": _label(line)} for line in ("a:x00", "a:y00")})
    filled = named_desk.from_agree(from_args(str(lexicon_setup["config"])), "joined",
                                   [{"line": "a:x00"}, {"line": "a:y00"}], catalogue)
    assert filled[0]["suggested_text"] == GEO and [r["reader"] for r in filled[0]["readings"]] == ["A1", "B1"]
    assert "suggested_text" not in filled[1]                                    # foreign letters: left out
    assert [(r["reader"], r["text"]) for r in filled[1]["readings"]] == [("A2", RUS), ("B2", GEO)]


def test_several_pairs_go_with_the_word_rule(lexicon_setup, capsys):
    """labels: Weak-agreement lines"""
    pairs = _pairs(lexicon_setup, _rows("x", 3, 0), _rows("y", 3, 0))
    code, out = _run(capsys, "labels", "agree", *pairs, "--name", "chars2", "--config", str(lexicon_setup["config"]))
    assert code == 2 and "several --reads pairs go with --rule words" in out, out
