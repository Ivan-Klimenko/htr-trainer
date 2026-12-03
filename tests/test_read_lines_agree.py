"""Reading named catalogue lines, and the agreement filter over two reads (2026-12-03).

(a) `ghtr read --train RUN --lines FILE --name NAME` reads the catalogue lines a file names (one line id per row) with a
named training run's model. The picture rule is the run's own, as run: its view, end rule and height taken from the
run's receipt and its training set's plan, never typed on the command line (no option exists for it). Each picture fed
to the model is the one the run's set build makes for that line's current cut. A line not in the latest catalogue build
is refused by name; a run without a receipt is refused. The read record names the run, its model's sha256, the rule
taken, the catalogue build; reads.jsonl gives per line its id, label, cut and the model's text. Written once under
<output root>/reads/NAME.
(b) `ghtr labels agree --reads A,B --name NAME [--check FILE]` keeps a line only where the two reads give the same text
after NFC ("two reads agree exactly after NFC"); it writes the kept lines as machine-label rows (the form of the
machine_labels input: line, cut, method, text, agreement, doubt, rule) under <output root>/labels-agree/NAME/, with a
report of kept and dropped lines and why, and, with a check set (line id -> class: handwriting / junk / print), the
kept and dropped count of each class.
Added 2026-12-03 (research): (a) the cut read is the one the set build would use for the line, and the model is the
run's official one (as the official read loads it); (b) `--min-agreement R` (0 < R <= 1; the default 1.0 is the exact
rule): kept where the aligned character agreement (difflib.SequenceMatcher on the NFC texts, autojunk off; matched
characters / the longer text's length) is at least R, read A's text kept with the disagreeing spans, widened to whole
words, as `doubt`; a line where one read is empty is never kept; the report gives per line the ratio and the length in
letters, and a table for R 1.0 / 0.95 / 0.9 / 0.8 by length band and by class.
"""
import json
from pathlib import Path

import pytest

from test_official_read_kinds import NOW, _catalogue, _setup


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


@pytest.fixture
def taller_reader(sample_setup, tmp_path, request):
    """The sample card trained on V2/2 pictures as run m1 (a legacy set; or, by the parameter, a card naming its end
    rule), its model the mean of the checkpoints at steps 10 and 20 (not the last checkpoint), and the catalogue build
    it is read against written as a catalogue run (the latest)."""
    from conftest import sync_exports

    from ghtr import cards, catalogue, testset, train, trainset
    from ghtr.roots import run_folder

    cfg, home = _setup(sample_setup, tmp_path)
    sync_exports(sample_setup["data_root"], home, ("export_4.json", "export_5.json"))
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    ends = getattr(request, "param", None)
    recipe, sources = 'view = "V2/2"', 'view = "made-up: the taller view"'
    if ends:
        recipe, sources = f'{recipe}\npicture_ends = "{ends}"', f'{sources}\npicture_ends = "made-up: the end padding"'
    recipe += '\nmean_steps = [10, 20]'
    sources += '\nmean_steps = "made-up: the mean the old runs read"'
    text = path.read_text(encoding="utf-8").replace('model = "tiny-sample"', f'model = "tiny-sample"\n{recipe}', 1)
    text = text.replace('choose = "lowest validation loss on real validation rows"',
                        'choose = "mean of the checkpoints at mean_steps"', 1)
    path.write_text(text.replace("[sources]\n", f"[sources]\n{sources}\n", 1), encoding="utf-8")
    cat = _catalogue(cfg, home, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home, picture_kind="V2/2")
    testset.register(tests_home, version)
    if ends:                                                  # a card naming its end rule states how it is scored
        from test_card_scoring import SCORING

        rows, _ = testset.read_version(tests_home, testset.current(tests_home))
        rule = ("the official score reads each scored test line from the owner's cut exactly as saved, nothing added "
                "(no end padding, no extra height); a frozen line from its frozen crop; it alone decides best")
        section = SCORING.format(rule=rule, scored=sum(1 for r in rows if r["set"] == "headline"), judged="official")
        section = section.replace("none: the model trains on plain pictures, as it is officially read",
                                  "the model trains on V2/2 pictures and is officially read from plain ones")
        path.write_text(path.read_text(encoding="utf-8") + section, encoding="utf-8")
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    catalogue.write(run_folder(cfg, "catalogue", "20260109T120000Z"), cat)
    ids = {x["label"]: x["id"] for x in cat.lines.values()}
    labels = ["docA/p1/l01", "docA/p1/l02", "docB/p1/l01"]                     # a cutter cut, an owner's fix, a cutter cut
    lines = tmp_path / "lines.txt"
    lines.write_text("".join(ids[label] + "\n" for label in labels), encoding="utf-8")
    return {"cfg": cfg, "cat": cat, "run": run, "ids": ids, "labels": labels, "lines": lines, "tests_home": tests_home}


# --- (a) reading named lines with the run's own rule -----------------------------------------------------------------

@pytest.mark.parametrize("taller_reader", [None, "1 body"], indirect=True, ids=["legacy set", "1 body"])
def test_named_lines_are_read_with_the_runs_own_set_rule(sample_setup, taller_reader, capsys, monkeypatch):
    """reading: Read the way the model trained

    The pictures fed to the model are the run's set build's pictures of those cuts (V2/2, the set's end rule; the
    owner's fix docA/p1/l02 without ends under a named rule), by hash; the record names the run, its model, the rule
    taken from its receipt and plan, and the catalogue build."""
    import hashlib

    from ghtr import loader, reading
    from ghtr.pages_layout import page_store
    from ghtr.pictures import baseline_of, ends_named
    from ghtr.real_rows import default_picture

    m = taller_reader
    seen, real = {}, loader.picture_of_bytes

    def spy(data, row):
        seen[row.get("label")] = hashlib.sha256(data).hexdigest()
        return real(data, row)

    monkeypatch.setattr(loader, "picture_of_bytes", spy)
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(m["lines"]), "--name", "r1",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    result, plan = reading.trained_with(m["cfg"], m["run"])
    make = default_picture(page_store(m["cfg"]), ends_named(plan["params"]))
    for label in m["labels"]:
        line = m["cat"].lines[m["ids"][label]]
        cut = line["current_cut"]
        outline = next(c["outline"] for c in line["cuts"] if c["cut"] == cut)
        want = make(line, cut, outline, plan["picture_kind"], baseline_of(line, cut))
        assert seen[label] == hashlib.sha256(want).hexdigest(), label
    folder = sample_setup["output_root"] / "reads" / "r1"
    record = json.loads((folder / "read.json").read_text(encoding="utf-8"))
    assert (record["kind"], record["train_run"], record["model_sha256"]) == ("named lines", "m1",
                                                                             result["model_sha256"])
    assert record["rule"]["picture_kind"] == "V2/2" and record["rule"]["ends"] == ends_named(plan["params"])
    assert record["rule"]["read_height"] == reading.model_of(m["cfg"], m["run"])[0].read_height()
    assert record["rule"]["from"] == "the run's receipt and its training set's plan"
    assert record["catalogue_build"] == "20260109T120000Z"
    rows = [json.loads(x) for x in (folder / "reads.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["label"] for r in rows] == m["labels"]
    for r in rows:
        line = m["cat"].lines[r["line_id"]]
        assert r["cut"] == line["current_cut"] and isinstance(r["text"], str)


def test_the_picture_rule_cannot_be_typed_on_the_command_line(sample_setup, taller_reader, capsys):
    """reading: No picture kind by default"""
    m = taller_reader
    for option in (["--picture-kind", "T/1"], ["--picture-ends", "1 body"], ["--read", "own rule"]):
        code, out = _run(capsys, "read", "--train", "m1", "--lines", str(m["lines"]), "--name", "r9", *option,
                         "--config", str(sample_setup["config"]))
        assert code == 2, (option, out)
    assert not (sample_setup["output_root"] / "reads" / "r9").exists()
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(m["lines"]), "--name", "r2",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out                                                          # the run's rule alone


@pytest.mark.parametrize("case, message", [
    ("unknown line", "{bad}: not a line of catalogue build 20260109T120000Z"),
    ("no receipt", "m1: no receipt; a read of named lines takes its picture rule from the run's receipt"),
    ("twice", "run name already used: reads/r1"),
])
def test_a_read_of_named_lines_is_refused_by_name(sample_setup, taller_reader, tmp_path, capsys, case, message):
    """reading: Reads say how they were made"""
    m = taller_reader
    bad = "0" * 64                                                        # a line id no catalogue build has
    lines = m["lines"]
    if case == "unknown line":
        lines = tmp_path / "bad.txt"
        lines.write_text(m["lines"].read_text(encoding="utf-8") + bad + "\n", encoding="utf-8")
    if case == "no receipt":
        (m["run"] / "receipt.json").unlink()
    if case == "twice":
        assert _run(capsys, "read", "--train", "m1", "--lines", str(lines), "--name", "r1",
                    "--config", str(sample_setup["config"]))[0] == 0
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(lines), "--name", "r1",
                     "--config", str(sample_setup["config"]))
    assert code == 2 and message.format(bad=bad) in out, out


def _spy_pictures(monkeypatch):
    import hashlib

    from ghtr import loader

    seen, real = {}, loader.picture_of_bytes

    def spy(data, row):
        seen[row.get("label")] = hashlib.sha256(data).hexdigest()
        return real(data, row)

    monkeypatch.setattr(loader, "picture_of_bytes", spy)
    return seen


@pytest.mark.parametrize("taller_reader", [None, "1 body"], indirect=True, ids=["legacy set", "1 body"])
def test_the_cut_read_is_the_one_the_set_build_would_use(sample_setup, taller_reader, tmp_path, capsys, monkeypatch):
    """reading: Read the way the model trained

    Added 2026-12-03 (research): the cut read, and its picture, are the row the set build would make for the line:
    real_rows.make_row's for a line with the owner's text (its current cut, or the cut its text was typed on), and
    machine_rows.make_machine_row's (the current cut) for a line without (docA/p1/l03), compared by cut and by the
    picture's hash. (In the sample no line's current cut differs from the trainer's choice: a text typed on an earlier
    picture keeps the current cut as its cut, so the row functions themselves are the reference.)"""
    from ghtr import reading
    from ghtr.machine_rows import make_machine_row
    from ghtr.pages_layout import page_store
    from ghtr.pictures import ends_named
    from ghtr.real_rows import make_row

    m = taller_reader
    labels = ["docA/p1/l01", "docA/p1/l02", "docA/p1/l03"]
    lines = tmp_path / "three.txt"
    lines.write_text("".join(m["ids"][label] + "\n" for label in labels), encoding="utf-8")
    seen = _spy_pictures(monkeypatch)
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(lines), "--name", "r3",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    _, plan = reading.trained_with(m["cfg"], m["run"])
    params, pages = plan["params"], page_store(m["cfg"])
    rows = {json.loads(x)["label"]: json.loads(x) for x in
            (sample_setup["output_root"] / "reads" / "r3" / "reads.jsonl").read_text(encoding="utf-8").splitlines()}
    for label in labels:
        line = m["cat"].lines[m["ids"][label]]
        if line["text"] is not None or line["starting_text"] is not None:
            row, _ = make_row(line, params["weights"], pages, plan["picture_kind"], ends_rule=ends_named(params))
        else:
            reading_ = {"method": "made-up/1", "kind": "arbiter", "text": "made-up", "writer": None, "doubt": []}
            row, _ = make_machine_row(line, reading_, {**params, "arbiter_masks": False,
                                                       "weights": {**params["weights"], "machine": 1}}, pages)
        assert rows[label]["cut"] == row["cut"], label
        assert seen[label] == row["picture_sha256"], label
    assert m["cat"].lines[m["ids"]["docA/p1/l03"]]["text"] is None              # the planted line without a text


def test_the_model_that_reads_named_lines_is_the_runs_official_model(sample_setup, taller_reader, capsys,
                                                                       monkeypatch):
    """reading: Read the way the model trained

    Added 2026-12-03 (research): the model is the run's official one (here the mean of the card's mean_steps
    checkpoints, not the last checkpoint), loaded as the official read loads it: the run's model.pt and nothing else,
    and the record's model_sha256 equals the official read's."""
    from ghtr import models, reading, testset

    m = taller_reader
    loaded, real = [], models.load

    def spy(path, *args, **kwargs):
        loaded.append(Path(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(models, "load", spy)
    code, out = _run(capsys, "read", "--train", "m1", "--lines", str(m["lines"]), "--name", "r4",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    assert loaded and set(loaded) == {m["run"] / "model.pt"}, loaded
    code, out = _run(capsys, "read", "--train", "m1", "--test", testset.current(m["tests_home"]), "--name", "off",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    result, _ = reading.trained_with(m["cfg"], m["run"])
    assert result["chosen"] == "mean of steps 10, 20"
    named, official = (json.loads((sample_setup["output_root"] / "reads" / name / "read.json").read_text(encoding="utf-8"))
                       for name in ("r4", "off"))
    assert named["model_sha256"] == official["model_sha256"] == result["model_sha256"]


# --- (b) the agreement filter -------------------------------------------------------------------------------------

# A planted check set shaped like the 14 Nov sheet: per line its class, and what the two reads gave.
CHECK = [  # (line, class, read A, read B)
    ("p:h1", "handwriting", "made-up one", "made-up one"),
    ("p:h2", "handwriting", "made-up two", "made-up two"),
    ("p:h3", "handwriting", "caf\u00e9", "cafe\u0301"),                       # the same after NFC
    ("p:h4", "handwriting", "made-up four", "made-up four"),
    ("p:h5", "handwriting", "made-up five", "made-up fife"),
    ("p:h6", "handwriting", "made-up six", "made-up sex"),
    ("p:j1", "junk", "xx", "xx"),
    ("p:j2", "junk", "ab", "ba"),
    ("p:j3", "junk", "q", "qq"),
    ("p:p1", "print", "PRINTED A", "PRINTED A"),
    ("p:p2", "print", "PRINTED B", "PRINTED B"),
    ("p:p3", "print", "PRINTED C", "PRINTED 0"),
]


def _label(line):
    return f"doc{line[2]}/p1/{line[2:]}"


def _cut(line):
    return f"k{line[2:]:0>12}"


def _planted_read(sample_setup, name, column, check=CHECK):
    folder = sample_setup["output_root"] / "reads" / name
    folder.mkdir(parents=True)
    (folder / "read.json").write_text(json.dumps({"kind": "named lines", "train_run": f"made-up-{name}",
                                                  "model_sha256": name * 8, "catalogue_build": "20260109T120000Z",
                                                  "rule": {"picture_kind": "V2/2", "ends": None,
                                                           "from": "the run's receipt and its training set's plan"}}),
                                      encoding="utf-8")
    rows = [{"line_id": line, "label": _label(line), "cut": _cut(line), "text": (a, b)[column]}
            for line, _, a, b in check]
    (folder / "reads.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                        encoding="utf-8")


def test_the_agreement_filter_keeps_lines_where_two_reads_agree_and_reports_each_class(sample_setup, tmp_path, capsys):
    """labels: Weak-agreement lines

    Kept only where the two reads give the same text after NFC; each kept line is a machine-label row; the report
    counts kept and dropped lines, why, and per class of the check set."""
    _planted_read(sample_setup, "A", 0)
    _planted_read(sample_setup, "B", 1)
    check = tmp_path / "check.json"
    check.write_text(json.dumps({_label(line): cls for line, cls, _, _ in CHECK}), encoding="utf-8")
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "ag", "--check", str(check),
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder = sample_setup["output_root"] / "labels-agree" / "ag"
    rows = [json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8").splitlines()]
    kept = ["p:h1", "p:h2", "p:h3", "p:h4", "p:j1", "p:p1", "p:p2"]
    assert sorted(r["line"] for r in rows) == sorted(_label(x) for x in kept)
    h3 = next(r for r in rows if r["line"] == _label("p:h3"))
    assert h3 == {"line": _label("p:h3"), "cut": _cut("p:h3"), "method": "ag", "text": "caf\u00e9",
                  "agreement": 1.0, "doubt": [], "rule": "two reads agree exactly after NFC (A, B)"}
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert (report["kept"], report["dropped"]) == (7, 5)
    assert report["why"] == {"the two reads differ": 5}
    assert report["by_class"] == {"handwriting": {"kept": 4, "dropped": 2}, "junk": {"kept": 1, "dropped": 2},
                                  "print": {"kept": 2, "dropped": 1}}


def test_the_agreement_filter_refuses_reads_of_different_catalogue_builds(sample_setup, tmp_path, capsys):
    """labels: Weak-agreement lines"""
    _planted_read(sample_setup, "A", 0)
    _planted_read(sample_setup, "B", 1)
    path = sample_setup["output_root"] / "reads" / "B" / "read.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**record, "catalogue_build": "20260110T000000Z"}), encoding="utf-8")
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "ag", "--config", str(sample_setup["config"]))
    assert code == 2 and "A and B read different catalogue builds (20260109T120000Z, 20260110T000000Z)" in out, out
    assert not (sample_setup["output_root"] / "labels-agree" / "ag").exists()


# Added 2026-12-03 (research): a second rule form, --min-agreement R. A planted set for it (line, class, read A, read B).
CHECK2 = [
    ("q:h1", "handwriting", "the quick made-up line of words", "the quick made-up lime of words"),   # one word differs
    ("q:h2", "handwriting", "short one", "short one"),
    ("q:h3", "handwriting", "a much longer made-up line that runs past forty letters",
     "a much longer made-up lime that runs past fourty letters"),
    ("q:h4", "handwriting", "", "made-up"),                                                         # read A empty
    ("q:h5", "handwriting", "made-up text here", "made-up test hear"),
    ("q:j1", "junk", "xq", "xz"),
    ("q:j2", "junk", "made-up junk", "made-up junk"),
    ("q:p1", "print", "PRINTED LINE ONE", "PRINTED LINE 0NE"),
    ("q:p2", "print", "same", ""),                                                                   # read B empty
]


def _agree(sample_setup, tmp_path, capsys, name, *extra, check=True):
    if not (sample_setup["output_root"] / "reads" / "A").exists():   # corrected 2026-12-03: planted once per test
        _planted_read(sample_setup, "A", 0, CHECK2)                   # (_agree runs three times in one); before: each
        _planted_read(sample_setup, "B", 1, CHECK2)                   # call planted and the second one hit the folder
    argv = ["labels", "agree", "--reads", "A,B", "--name", name, *extra]
    if check:
        path = tmp_path / "check2.json"
        path.write_text(json.dumps({_label(line): cls for line, cls, _, _ in CHECK2}), encoding="utf-8")
        argv += ["--check", str(path)]
    code, out = _run(capsys, *argv, "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder = sample_setup["output_root"] / "labels-agree" / name
    rows = {r["line"]: r for r in (json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8")
                                                          .splitlines())}
    return rows, json.loads((folder / "report.json").read_text(encoding="utf-8"))


def test_a_minimum_agreement_keeps_one_differing_word_as_doubt(sample_setup, tmp_path, capsys):
    """labels: Doubtful parts of machine labels

    Aligned by difflib.SequenceMatcher on the NFC texts (no junk heuristic); agreement = matched characters / the longer
    text's length. Kept at R 0.9 with exactly the differing word's span as doubt (spans in read A's text, widened to
    whole words, [start, end) as machine_labels rows give them); dropped at R 1.0 (the default); a line where one read
    is empty is never kept."""
    rows, report = _agree(sample_setup, tmp_path, capsys, "r90", "--min-agreement", "0.9", check=False)
    h1 = rows[_label("q:h1")]
    assert h1["text"] == "the quick made-up line of words" and h1["doubt"] == [[18, 22]]
    assert h1["text"][18:22] == "line" and h1["agreement"] == pytest.approx(30 / 31, abs=1e-4)
    assert h1["rule"] == "two reads agree on at least 0.9 of their aligned characters after NFC (A, B)"
    assert rows[_label("q:h3")]["doubt"] == [[22, 26], [42, 47]]                     # "line", "forty"
    assert rows[_label("q:p1")]["doubt"] == [[13, 16]]                               # "ONE"
    assert sorted(rows) == sorted(_label(x) for x in ("q:h1", "q:h2", "q:h3", "q:j2", "q:p1"))
    assert (report["kept"], report["dropped"]) == (5, 4)
    assert report["why"] == {"a read is empty": 2, "agreement under 0.9": 2}
    rows, report = _agree(sample_setup, tmp_path, capsys, "r100", check=False)    # the default: exact
    assert _label("q:h1") not in rows and all(r["doubt"] == [] and r["agreement"] == 1.0 for r in rows.values())
    assert sorted(rows) == sorted(_label(x) for x in ("q:h2", "q:j2"))
    rows, _ = _agree(sample_setup, tmp_path, capsys, "r01", "--min-agreement", "0.01", check=False)
    assert _label("q:h4") not in rows and _label("q:p2") not in rows               # an empty read: never kept


def test_the_agreement_report_gives_each_line_and_a_table_of_thresholds(sample_setup, tmp_path, capsys):
    """labels: Weak-agreement lines

    Per line its agreement ratio and its length in letters (read A's characters other than spaces); a table for R 1.0,
    0.95, 0.9, 0.8 of lines kept, letters kept and letters masked as doubt, by length band (under 15, 15 to 40, over 40
    letters) and in all, and with a check set by class."""
    _, report = _agree(sample_setup, tmp_path, capsys, "tab")
    per_line = {x["line"]: (x["agreement"], x["letters"]) for x in report["lines"]}
    want = {"q:h1": (30 / 31, 26), "q:h2": (1.0, 8), "q:h3": (54 / 56, 46), "q:h4": (0.0, 0), "q:h5": (15 / 17, 15),
            "q:j1": (0.5, 2), "q:j2": (1.0, 11), "q:p1": (15 / 16, 14), "q:p2": (0.0, 4)}
    assert sorted(per_line) == sorted(_label(x) for x in want)
    for line, (ratio, letters) in want.items():
        assert per_line[_label(line)] == (pytest.approx(ratio, abs=1e-4), letters), line

    def cell(lines, letters, masked):
        return {"lines": lines, "letters": letters, "masked": masked}

    assert report["table"] == {
        "1.0": {"all": cell(2, 19, 0), "under 15": cell(2, 19, 0), "15 to 40": cell(0, 0, 0), "over 40": cell(0, 0, 0)},
        "0.95": {"all": cell(4, 91, 13), "under 15": cell(2, 19, 0), "15 to 40": cell(1, 26, 4),
                 "over 40": cell(1, 46, 9)},
        "0.9": {"all": cell(5, 105, 16), "under 15": cell(3, 33, 3), "15 to 40": cell(1, 26, 4),
                "over 40": cell(1, 46, 9)},
        "0.8": {"all": cell(6, 120, 24), "under 15": cell(3, 33, 3), "15 to 40": cell(2, 41, 12),
                "over 40": cell(1, 46, 9)}}
    assert report["table_by_class"] == {
        "1.0": {"handwriting": cell(1, 8, 0), "junk": cell(1, 11, 0), "print": cell(0, 0, 0)},
        "0.95": {"handwriting": cell(3, 80, 13), "junk": cell(1, 11, 0), "print": cell(0, 0, 0)},
        "0.9": {"handwriting": cell(3, 80, 13), "junk": cell(1, 11, 0), "print": cell(1, 14, 3)},
        "0.8": {"handwriting": cell(4, 95, 21), "junk": cell(1, 11, 0), "print": cell(1, 14, 3)}}


@pytest.mark.parametrize("value", ["0", "1.5", "-0.1", "most"])
def test_a_minimum_agreement_outside_its_range_is_refused(sample_setup, capsys, value):
    """labels: Weak-agreement lines"""
    _planted_read(sample_setup, "A", 0, CHECK2)
    _planted_read(sample_setup, "B", 1, CHECK2)
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "bad", "--min-agreement", value,
                     "--config", str(sample_setup["config"]))
    assert code == 2 and f"--min-agreement {value}: give a ratio above 0 and at most 1" in out, out
    assert not (sample_setup["output_root"] / "labels-agree" / "bad").exists()
