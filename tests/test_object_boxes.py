"""The cutter's object boxes and the stamp keep-out (release 4, 2026-12-03).

(O1) Objects live in their own input (corrected 2026-12-03, research; before: in the layout files): `ghtr objects
derive LISTING [--classes ...]` (rows: name, file, cutter, sha256) writes data/objects/<doc>/<page>.json once per page:
the boxes (id, kind, the upright box of the outline as the cutter's own rule obbfmt.object_box, conf), the source file
and its sha256, the cutter and the class list. Its source is a page_v1 output's own objects[] or a raw detector file;
the lines are read past in both; layouts are untouched (a page output with or without objects gives today's layout).
Refused: a page without a layout; a source whose sha256 is not the one listed; a page already written.
(O2) A raw detector file (one box per row: class id, 8 corner numbers in pixels, conf; the old pred/*.txt form) needs its
class list (the detector's own names, e.g. obbfmt.NAMES): only the object classes (stamp, logo, picture, postage, table)
are taken, numbered o1.. in reading order (the box's centre: 20-pixel bands of y, then x); a name of no meaning here is
refused.
(O3) Only where the configuration registers the `objects` input, a catalogue line on a page with an objects file gets
`inside_objects`: for every object kind, the largest share of its current-cut area inside a single box of that kind
(0.0 when none); a configuration without the input builds today's catalogue, and objects move no line identity, cut or
turn.
(O4) `[data] keep_out` gains "stamp", which needs `[data] inside_at_least = R` (no default; R in (0, 1]): a machine
line with inside_objects["stamp"] >= R is out, "inside a stamp box (\u2265 R)"; a line with the owner's text stays; logo,
picture, postage and table are not keep_out values. Both keys enter the set's identity; a card without them builds
today's rows (tests/test_keep_out_validation_method.py, test_card_method_only.py).
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from test_card_method_only import p2f_with_validation  # noqa: F401
from test_keep_out_validation_method import _build_with, _card_with, _labels, _line

OBJ = pytest.mark.xfail(strict=True,
                        reason="tests-first: release 4 (the cutter's object boxes in their own input) (2026-12-03)")

KINDS = ("stamp", "logo", "picture", "postage", "table")
CLASSES = "row_right,row_down,row_left,row_up,print,stamp,logo,picture,postage,table"
PAGE = {"format": "page_v1", "key": "x__p01", "size": [400, 300], "sheets": [],
        "lines": [{"id": "l1", "kind": "handwritten", "extent": [[10, 10], [390, 12], [389, 40], [9, 38]]}]}


def _objects_config(sample_setup, tmp_path, register=True):
    from conftest import SAMPLE_INPUTS, write_config

    inputs = {**SAMPLE_INPUTS, **({"objects": ["read"]} if register else {})}
    (sample_setup["data_root"] / "objects").mkdir(exist_ok=True)
    return write_config(tmp_path / f"ghtr_objects_{register}.toml", sample_setup["roots"], inputs)


def _derive(sample_setup, tmp_path, capsys, source, *extra, page="docA/p1.png", sha=None):
    import hashlib

    from test_read_lines_agree import _run

    config = _objects_config(sample_setup, tmp_path)
    listing = tmp_path / "objects.jsonl"
    listing.write_text(json.dumps({"name": page, "file": str(source), "cutter": "made-up detector s1",
                                   "sha256": sha or hashlib.sha256(source.read_bytes()).hexdigest()}) + "\n",
                       encoding="utf-8")
    return _run(capsys, "objects", "derive", str(listing), *extra, "--config", str(config))


def _objects_file(sample_setup, page="docA/p1"):
    path = sample_setup["data_root"] / "objects" / f"{page}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


# --- (O1) objects from a page output, into their own input --------------------------------------------------------------

@OBJ
def test_objects_are_derived_from_a_page_output_into_their_own_input(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here

    corrected 2026-12-03 (research: objects live in their own input, layouts untouched); before: the layout kept them."""
    import hashlib

    page = {**PAGE, "objects": [{"id": "o1", "kind": "stamp", "outline": [[50, 60], [150, 55], [160, 140], [70, 150],
                                                                           [40, 100]], "conf": 0.91}]}
    source = tmp_path / "x__p01.json"
    source.write_text(json.dumps(page), encoding="utf-8")
    layout = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    before = layout.read_bytes()
    code, out = _derive(sample_setup, tmp_path, capsys, source)
    assert code == 0, out
    assert layout.read_bytes() == before                                        # layouts untouched
    record = _objects_file(sample_setup)
    assert record["objects"] == [{"id": "o1", "kind": "stamp", "corners": [[40, 55], [160, 55], [160, 150], [40, 150]],
                                  "conf": 0.91}]
    assert record["source"] == {"file": str(source), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    assert (record["cutter"], record["classes"]) == ("made-up detector s1", None)


@pytest.mark.parametrize("objects", [None, []], ids=["absent", "empty"])
def test_a_page_output_without_objects_gives_todays_layout(tmp_path, objects):
    """cuts-and-views: The cutter is applied, not trained here"""
    import hashlib

    from ghtr import layouts

    page = dict(PAGE) if objects is None else {**PAGE, "objects": objects}
    path = tmp_path / "x__p01.json"
    path.write_text(json.dumps(page), encoding="utf-8")
    assert layouts.from_page_output(path, "made-up cutter") == {
        "cutter": "made-up cutter", "source": {"file": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()},
        "lines": {"l1": [[10, 10], [390, 12], [389, 40], [9, 38]]}, "kinds": {"l1": "handwritten"}}


@OBJ
def test_a_page_output_with_objects_gives_todays_layout_too(tmp_path):
    """cuts-and-views: The cutter is applied, not trained here

    added 2026-12-03 (research): the layout never holds objects; they are their own input."""
    from ghtr import layouts

    path = tmp_path / "x__p01.json"
    path.write_text(json.dumps({**PAGE, "objects": [{"id": "o1", "kind": "stamp", "outline": [[1, 1], [9, 1], [9, 9]],
                                                     "conf": 0.5}]}), encoding="utf-8")
    assert "objects" not in layouts.from_page_output(path, "made-up cutter")


# --- (O2) objects from a raw detector file, with its class list ----------------------------------------------------

RAW = "\n".join([
    "0 10 10 390 10 390 40 10 40 0.95",          # row_right: read past
    "2 390 100 10 100 10 70 390 70 0.90",        # row_left: read past
    "4 100 200 300 200 300 230 100 230 0.70",    # print: read past
    "6 300 250 340 250 340 280 300 280 0.50",    # logo
    "5 210 240 260 245 255 290 205 285 0.60",    # stamp, a turned box: its upright box is kept
]) + "\n"


def _raw(tmp_path):
    raw = tmp_path / "pred" / "docA__p1.txt"
    raw.parent.mkdir(exist_ok=True)
    raw.write_text(RAW, encoding="utf-8")
    return raw


@OBJ
def test_the_object_rows_of_a_raw_detector_file_are_derived_with_its_class_list(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here"""
    layout = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    before = layout.read_bytes()
    raw = _raw(tmp_path)
    code, out = _derive(sample_setup, tmp_path, capsys, raw, "--classes", CLASSES)
    assert code == 0, out
    assert layout.read_bytes() == before
    record = _objects_file(sample_setup)
    assert record["objects"] == [
        {"id": "o1", "kind": "stamp", "corners": [[205, 240], [260, 240], [260, 290], [205, 290]], "conf": 0.6},
        {"id": "o2", "kind": "logo", "corners": [[300, 250], [340, 250], [340, 280], [300, 280]], "conf": 0.5}]
    assert record["classes"] == CLASSES.split(",") and record["source"]["file"] == str(raw)
    code, out = _derive(sample_setup, tmp_path, capsys, raw, "--classes", CLASSES)
    assert code != 0 and "docA/p1.png: objects are written once" in out, out


@OBJ
@pytest.mark.parametrize("case, message", [
    ("no classes", "docA__p1.txt is a raw detector file: give its class list (--classes)"),
    ("unknown class", "class sideways has no meaning here"),
    ("no layout", "docZ/p1.png: no layout for this page"),
    ("sha differs", "docA/p1.png: the source's sha256 is not the one listed"),
])
def test_deriving_objects_is_refused_by_name(sample_setup, tmp_path, capsys, case, message):
    """cuts-and-views: The cutter is applied, not trained here"""
    raw = _raw(tmp_path)
    extra = [] if case == "no classes" else ["--classes", CLASSES.replace("table", "sideways")
                                             if case == "unknown class" else CLASSES]
    code, out = _derive(sample_setup, tmp_path, capsys, raw, *extra,
                        page="docZ/p1.png" if case == "no layout" else "docA/p1.png",
                        sha="0" * 64 if case == "sha differs" else None)
    assert code != 0 and message in out, out
    assert _objects_file(sample_setup) is None and _objects_file(sample_setup, "docZ/p1") is None


# --- (O3) the share of each line inside each object kind --------------------------------------------------------------

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)


def _box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


STAMPS = [{"id": "o1", "kind": "stamp", "corners": _box(20, 100, 320, 200), "conf": 0.9},    # half of l03
          {"id": "o2", "kind": "stamp", "corners": _box(320, 100, 500, 200), "conf": 0.8},   # 0.3 of l03 (union 0.8)
          {"id": "o3", "kind": "logo", "corners": _box(470, 190, 620, 260), "conf": 0.7}]    # a quarter of l04


def _plant_objects(sample_setup, objects=STAMPS):
    path = sample_setup["data_root"] / "objects" / "docA" / "p1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"objects": objects, "source": {"file": "made-up.txt", "sha256": "0" * 64},
                                "cutter": "made-up detector s1", "classes": CLASSES.split(",")}), encoding="utf-8")


def _catalogue(sample_setup, tmp_path, config, tag):
    from conftest import stamp_for, sync_exports

    from ghtr import catalogue
    from ghtr.config import load

    home = sync_exports(sample_setup["data_root"], tmp_path / f"ledger_{tag}", EXPORTS)
    stamp_dir = tmp_path / f"stamp_{tag}"
    stamp_dir.mkdir()
    return catalogue.build(load(config), home, stamp_for(home, stamp_dir, NOW - timedelta(minutes=30)), NOW)


@OBJ
def test_each_line_gets_its_share_inside_each_object_kind(sample_setup, tmp_path):
    """cuts-and-views: The cutter is applied, not trained here

    corrected 2026-12-03 (research: the objects input, read only where the configuration registers it); before: the
    layout's objects."""
    _plant_objects(sample_setup)
    cat = _catalogue(sample_setup, tmp_path, _objects_config(sample_setup, tmp_path), "with")
    by_label = {x["label"]: x for x in cat.lines.values()}
    l03, l04 = by_label["docA/p1/l03"]["inside_objects"], by_label["docA/p1/l04"]["inside_objects"]
    assert set(l03) == set(KINDS)
    assert l03["stamp"] == pytest.approx(0.5) and l03["logo"] == 0.0                   # the larger single box
    assert l04["logo"] == pytest.approx(0.25) and l04["stamp"] == 0.0
    assert by_label["docA/p1/l01"]["inside_objects"] == {k: 0.0 for k in KINDS}
    assert "inside_objects" not in by_label["docB/p1/l01"]                             # a page without objects


def _identity(cat):
    return {x["id"]: (x["label"], x["current_cut"], [c["cut"] for c in x["cuts"]], x.get("turned"))
            for x in cat.lines.values()}


def test_a_configuration_without_the_objects_input_builds_todays_catalogue(sample_setup, tmp_path):
    """cuts-and-views: The cutter is applied, not trained here

    added 2026-12-03 (research): object files present, the input not registered: no line gets inside_objects."""
    _plant_objects(sample_setup)
    plain = _catalogue(sample_setup, tmp_path, _objects_config(sample_setup, tmp_path, register=False), "plain")
    assert not any("inside_objects" in x for x in plain.lines.values())


@OBJ
def test_objects_move_no_line_identity_cut_or_fingerprint(sample_setup, tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    without = _catalogue(sample_setup, tmp_path, sample_setup["config"], "without")
    _plant_objects(sample_setup)
    with_objects = _catalogue(sample_setup, tmp_path, _objects_config(sample_setup, tmp_path), "with")
    assert any("inside_objects" in x for x in with_objects.lines.values())
    assert _identity(with_objects) == _identity(without)


# --- (O4) the stamp keep-out ----------------------------------------------------------------------------------------

def _stamped(s, label, share):
    _line(s, label)["inside_objects"] = {**{k: 0.0 for k in KINDS}, "stamp": share}


@pytest.mark.parametrize("at_least", [0.6, 0.7])
def test_a_machine_line_inside_a_stamp_box_is_kept_out(p2f_with_validation, at_least):
    """training-set: The plan is what the trainer reads

    docB/p1/l02 is 0.7 inside a stamp box: out at 0.6 and at 0.7 (at least R), in at 0.8."""
    s = p2f_with_validation
    _stamped(s, "docB/p1/l02", 0.7)
    _stamped(s, "docA/p1/l01", 0.95)                                               # the owner's text
    ts = _build_with(s, keep_out=["stamp"], inside_at_least=at_least)
    assert "docB/p1/l02" not in _labels(ts) and "docA/p1/l01" in _labels(ts)
    assert ts.plan["machine"]["out"][f"inside a stamp box (\u2265 {at_least:g})"] == 1
    assert "docB/p1/l02" in _labels(_build_with(s, keep_out=["stamp"], inside_at_least=0.8))
    assert "docB/p1/l02" in _labels(_build_with(s))                                # no keep_out: as today


@pytest.mark.parametrize("data, message", [
    ('keep_out = ["stamp"]\n', "C0001: keep_out stamp needs inside_at_least (no default)"),
    ('keep_out = ["stamp"]\ninside_at_least = 0\n', "C0001: inside_at_least 0 is not a share above 0 and at most 1"),
    ('keep_out = ["logo"]\n', "C0001: keep_out 'logo' is not one of: printed, turned, stamp"),
])
def test_the_card_refuses_a_stamp_keep_out_without_its_share_and_other_object_kinds(p2f_with_validation, data,
                                                                                    message):
    """training-set: The plan is what the trainer reads"""
    from ghtr import cards

    s = p2f_with_validation
    sources = "".join(f'{line.split(" =")[0]} = "made-up"\n' for line in data.strip().splitlines())
    _card_with(s, data, sources)
    with pytest.raises(cards.CardError, match=message.replace("(", r"\(").replace(")", r"\)")):
        cards.load(s["cfg"], "C0001")


def test_the_stamp_keep_out_and_its_share_enter_the_sets_identity(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    from ghtr import cards

    s = p2f_with_validation
    before = cards.load(s["cfg"], "C0001").set_params_sha256()
    _card_with(s, 'keep_out = ["stamp"]\ninside_at_least = 0.6\n',
               'keep_out = "made-up: the owner\'s rule"\ninside_at_least = "made-up: the owner\'s share"\n')
    card = cards.load(s["cfg"], "C0001")
    assert (card.trainset_params()["keep_out"], card.trainset_params()["inside_at_least"]) == (["stamp"], 0.6)
    assert card.set_params_sha256() != before
