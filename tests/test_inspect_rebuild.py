"""Inspection sheets and the training set's rebuild check (release 5, 2026-12-03; tests first).

(I) `ghtr inspect sheet --from KIND:NAME --reason R --count N --seed S --name OUT` draws N lines at random (seeded, the
seed stated) among the lines a source gives that reason, and draws each on its page crop with its current outline (a
double: both outlines of its pair; an object reason: the box), captioned with the reason, its numbers and the line's
text (the owner's, or the machine's, or none); one JPEG sheet and a JSON listing of the drawn lines, written once under
<output root>/inspect/OUT. Sources and their reasons:
- agree:<run>: "kept", each reason a line was left out, each language tag, "turned <angle>";
- doubles:<listing>: each leave-out reason;
- trainset:<set>: each reason the set left a line out (its plan's exclusions, recomputed on its own catalogue build);
- catalogue:<build>: "empty candidate", "printed", "inside <kind> >= <share>".
Asking for fewer lines than there are draws that many; asking for more draws them all (the listing says how many were
available). An unknown reason is refused, naming the known ones.
(F) `objects derive` refuses a raw detector file whose corners are all at most 1.0: fractions, not pixels.
(R) `ghtr trainset check NAME --rebuild` rebuilds the set's rows with the installed code on the set's own catalogue
build (the one its plan names by its build time) and the values its plan records, and compares every row and validation
row field by field (id, text, mask, doubt, label source, method, weight, weight name, cut, picture hash) with the stored
files; it writes nothing: "rows identical", or the differing rows (the first 10) and exit 2. A set whose catalogue build
is not in the output root is refused by name.
"""
import json
from datetime import datetime, timezone

import pytest

from conftest import stamp_for, sync_exports
from test_doubles import EXPORTS, PLANTED, SHAPES
from test_read_lines_agree import _run
from test_word_rule_language_lexicon import g

INSPECT = pytest.mark.xfail(strict=True,
                            reason="tests-first: release 5 (inspect sheet, trainset rebuild check) (2026-12-03)")

NO_TEXT = "no owner text (machine labels come with the labels link)"


@pytest.fixture
def built(sample_setup, capsys):
    """docA and docB with the doubles' planted lines (docA l03 and l05 printed by the cutter's class), the ledger
    synced, and the sample card's set built by the command (its own catalogue build)."""
    s = sample_setup
    data, records = s["data_root"], s["records_root"]
    for page, planted in (("docA", PLANTED), ("docB", SHAPES)):
        layout = data / "layout" / page / "p1.json"
        d = json.loads(layout.read_text(encoding="utf-8"))
        d["lines"].update(planted)
        if page == "docA":
            d["kinds"] = {"l03": "printed", "l05": "printed"}
        layout.write_text(json.dumps(d), encoding="utf-8")
    sync_exports(data, records / "ledger", EXPORTS)
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    code, out = _run(capsys, "trainset", "build", "--card", "C0001", "--stamp", stamp.name, "--config", str(s["config"]))
    assert code == 0, out
    [build] = [p.name for p in (s["output_root"] / "catalogue").iterdir()]
    return {**s, "build": build}


def _cli(capsys, s, *argv):
    return _run(capsys, *argv, "--config", str(s["config"]))


def _sheet(capsys, s, source, reason, count, seed, name):
    return _cli(capsys, s, "inspect", "sheet", "--from", source, "--reason", reason, "--count", str(count),
                "--seed", str(seed), "--name", name)


def _listing(s, name):
    return json.loads((s["output_root"] / "inspect" / name / "listing.json").read_text(encoding="utf-8"))


def _lines(s):
    from ghtr import catalogue

    return {x["label"]: x for x in catalogue.read_build(s["output_root"] / "catalogue" / s["build"]).lines.values()}


# --- (I) inspection sheets --------------------------------------------------------------------------------------------

@INSPECT
def test_a_sheet_of_a_sets_left_out_lines_is_drawn_seeded_and_written_once(built, capsys):
    """training-set: The plan is what the trainer reads"""
    from PIL import Image

    s = built
    code, out = _sheet(capsys, s, "trainset:C0001-train", NO_TEXT, 3, 7, "i1")
    assert code == 0, out
    with Image.open(s["output_root"] / "inspect" / "i1" / "sheet.jpg") as sheet:
        assert sheet.format == "JPEG"
    listing = _listing(s, "i1")
    assert (listing["from"], listing["reason"], listing["count"], listing["seed"]) == ("trainset:C0001-train", NO_TEXT,
                                                                                      3, 7)
    assert listing["available"] == 9 and len(listing["drawn"]) == 3                  # the plan's count of the reason
    lines = _lines(s)
    for drawn in listing["drawn"]:
        line = lines[drawn["label"]]
        assert line["text"] is None and line["role"] in ("training", "validation")
        assert drawn["line_id"] == line["id"] and NO_TEXT in drawn["caption"] and drawn["label"] in drawn["caption"]
        assert len(drawn["outlines"]) == 1
    assert _sheet(capsys, s, "trainset:C0001-train", NO_TEXT, 3, 7, "i2")[0] == 0
    assert [d["line_id"] for d in _listing(s, "i2")["drawn"]] == [d["line_id"] for d in listing["drawn"]]   # seeded
    code, out = _sheet(capsys, s, "trainset:C0001-train", NO_TEXT, 3, 7, "i1")
    assert code == 2 and "run name already used: inspect/i1" in out, out
    assert _sheet(capsys, s, "trainset:C0001-train", NO_TEXT, 50, 7, "i3")[0] == 0
    assert len(_listing(s, "i3")["drawn"]) == 9                                       # more asked than there are


@INSPECT
def test_a_sheet_of_doubles_draws_both_outlines_of_each_pair(built, capsys):
    """catalogue: Every piece of owner work is accounted for"""
    s = built
    assert _cli(capsys, s, "catalogue", "doubles", "--name", "d1", "--inside", "0.9")[0] == 0
    code, out = _sheet(capsys, s, "doubles:d1", "a piece of a line", 5, 1, "id")
    assert code == 0, out
    listing = _listing(s, "id")
    assert listing["available"] == 3
    assert sorted(d["label"] for d in listing["drawn"]) == ["docA/p1/l07", "docB/p1/l02", "docB/p1/l05"]
    assert all(len(d["outlines"]) == 2 and "a piece of a line" in d["caption"] for d in listing["drawn"])


@INSPECT
def test_a_sheet_of_a_catalogue_build_by_the_cutters_class(built, capsys):
    """catalogue: Every piece of owner work is accounted for"""
    s = built
    code, out = _sheet(capsys, s, f"catalogue:{s['build']}", "printed", 1, 3, "ic")
    assert code == 0, out
    listing = _listing(s, "ic")
    assert listing["available"] == 2 and listing["drawn"][0]["label"] in ("docA/p1/l03", "docA/p1/l05")


@INSPECT
def test_a_sheet_of_an_agreement_run_by_kept_left_out_and_turn(built, capsys):
    """labels: Weak-agreement lines"""
    s = built
    lines = _lines(s)
    texts = {"docA/p1/l03": (g("deda"), g("deda")), "docB/p1/l02": (g("mama"), g("mama")),
             "docB/p1/l05": (g("saxli"), g("saxlo"))}
    for name, column in (("A", 0), ("B", 1)):
        folder = s["output_root"] / "reads" / name
        folder.mkdir(parents=True)
        (folder / "read.json").write_text(json.dumps({"kind": "named lines", "catalogue_build": s["build"]}),
                                          encoding="utf-8")
        (folder / "reads.jsonl").write_text("".join(json.dumps({
            "line_id": lines[label]["id"], "label": label, "cut": lines[label]["current_cut"], "text": pair[column]},
            ensure_ascii=False) + "\n" for label, pair in texts.items()), encoding="utf-8")
    assert _cli(capsys, s, "labels", "agree", "--reads", "A,B", "--name", "ag")[0] == 0
    for reason, available in (("kept", 2), ("the two reads differ", 1), ("turned 0", 3), ("georgian", 3)):
        code, out = _sheet(capsys, s, "agree:ag", reason, 5, 2, f"ia_{reason.replace(' ', '_')}")
        assert code == 0, out
        assert _listing(s, f"ia_{reason.replace(' ', '_')}")["available"] == available, reason


@INSPECT
def test_an_unknown_reason_is_refused_naming_the_known_ones(built, capsys):
    """training-set: The plan is what the trainer reads"""
    s = built
    code, out = _sheet(capsys, s, "trainset:C0001-train", "sideways", 3, 7, "ix")
    assert code == 2 and "unknown reason 'sideways' for trainset:C0001-train (known: " in out, out
    assert NO_TEXT in out and "flag 'no text'" in out
    assert not (s["output_root"] / "inspect" / "ix").exists()


# --- (R) the rebuild check ------------------------------------------------------------------------------------------

def _tree(root):
    return sorted((str(p.relative_to(root)), p.stat().st_size) for p in root.rglob("*") if p.is_file())


@INSPECT
def test_a_rebuilt_set_with_the_same_code_and_inputs_is_identical_and_nothing_is_written(built, capsys):
    """training-set: The plan is what the trainer reads"""
    s = built
    before = _tree(s["output_root"])
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 0 and "C0001-train: rows identical" in out, out
    assert _tree(s["output_root"]) == before


@INSPECT
def test_a_rebuilt_set_that_differs_names_its_rows(built, capsys, monkeypatch):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    s = built
    real = trainset.make_row

    def changed(line, *args, **kwargs):
        row, picture = real(line, *args, **kwargs)
        return ({**row, "text": row["text"] + "x"} if line["label"] == "docA/p1/l01" else row), picture

    monkeypatch.setattr(trainset, "make_row", changed)                     # the installed code, changed
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 2 and "C0001-train: 1 row differs" in out and "docA/p1/l01: text" in out, out


@INSPECT
def test_a_set_whose_catalogue_build_is_gone_is_refused(built, capsys):
    """training-set: The plan is what the trainer reads"""
    import shutil

    s = built
    shutil.rmtree(s["output_root"] / "catalogue" / s["build"])
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 2 and "C0001-train: its catalogue build (built at " in out and "is not in the output root" in out, out


# --- (F) a raw detector file in fractions -------------------------------------------------------------------------

@INSPECT
def test_a_raw_detector_file_in_fractions_is_refused(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here

    Added 2026-12-03: every corner value at most 1.0 means the boxes are fractions of the page, not pixels; refused by
    name, nothing written (a file in pixels passes: tests/test_object_boxes.py)."""
    from test_object_boxes import CLASSES, _derive, _objects_file

    raw = tmp_path / "pred" / "docA__p1.txt"
    raw.parent.mkdir()
    raw.write_text("5 0.10 0.20 0.30 0.20 0.30 0.40 0.10 0.40 0.90\n"
                   "6 0.50 0.50 0.60 0.50 0.60 0.55 0.50 0.55 0.80\n", encoding="utf-8")
    code, out = _derive(sample_setup, tmp_path, capsys, raw, "--classes", CLASSES)
    assert code != 0 and "docA__p1.txt: corners look like fractions, not pixels" in out, out
    assert _objects_file(sample_setup) is None
