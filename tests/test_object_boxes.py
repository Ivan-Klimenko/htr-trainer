"""The cutter's object boxes and the stamp keep-out (release 4, 2026-12-03; tests first).

(O1) A layout keeps the page output's objects (each: id, kind, corners, conf) beside its lines: layout["objects"], the
corners the upright box of the object's outline (as the cutter's own box rule, obbfmt.object_box). A page output with
no objects (absent or empty) gives exactly the layout it gives today (no "objects" key).
(O2) Objects from a raw detector file (one box per row: class id, 8 corner numbers in pixels, conf; the old pred/*.txt
form) are attached to the page's EXISTING layout by `ghtr layouts attach-objects LISTING --classes ...` (the class names
the detector's own, required): only the rows of the object classes (stamp, logo, picture, postage, table) are taken, as
their upright boxes with their conf, numbered o1.. in reading order (the box's centre: 20-pixel bands of y, then x); the
row classes (row_*, print) are read past, never made into lines; the layout's lines stay byte for byte; the file, its
sha256, the cutter and the class list are recorded (objects_source); attached once. Refused without the class list,
with a class name of no meaning here, or for a page without a layout (corrected 2026-12-03, research narrowed O2;
before: rows became lines).
(O3) A catalogue line on a page whose layout has objects gets `inside_objects`: for every object kind (stamp, logo,
picture, postage, table), the largest share of the line's current-cut area inside a single box of that kind (0.0 when
none). Lines on pages without objects get no such field, and adding objects to a layout moves no line identity, cut or
fingerprint.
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

OBJECTS = pytest.mark.xfail(strict=True,
                            reason="tests-first: release 4 (the cutter's object boxes; stamp keep-out) (2026-12-03)")

KINDS = ("stamp", "logo", "picture", "postage", "table")
CLASSES = "row_right,row_down,row_left,row_up,print,stamp,logo,picture,postage,table"
PAGE = {"format": "page_v1", "key": "x__p01", "size": [400, 300], "sheets": [],
        "lines": [{"id": "l1", "kind": "handwritten", "extent": [[10, 10], [390, 12], [389, 40], [9, 38]]}]}


# --- (O1) objects kept beside the lines ---------------------------------------------------------------------------------

@OBJECTS
def test_a_layout_keeps_the_page_outputs_objects(tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr import layouts

    page = {**PAGE, "objects": [{"id": "o1", "kind": "stamp", "outline": [[50, 60], [150, 55], [160, 140], [70, 150],
                                                                           [40, 100]], "conf": 0.91}]}
    path = tmp_path / "x__p01.json"
    path.write_text(json.dumps(page), encoding="utf-8")
    layout = layouts.from_page_output(path, "made-up cutter")
    assert layout["objects"] == [{"id": "o1", "kind": "stamp", "corners": [[40, 55], [160, 55], [160, 150], [40, 150]],
                                  "conf": 0.91}]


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


# --- (O2) objects from a raw detector file, attached to the page's existing layout --------------------------------
# corrected 2026-12-03 (research narrowed O2): only the object rows are taken and attached to the page's existing
# layout; the row classes are read past, never made into lines. before: rows became lines with derived turns.

RAW = "\n".join([
    "0 10 10 390 10 390 40 10 40 0.95",          # row_right: read past
    "2 390 100 10 100 10 70 390 70 0.90",        # row_left: read past
    "4 100 200 300 200 300 230 100 230 0.70",    # print: read past
    "6 300 250 340 250 340 280 300 280 0.50",    # logo
    "5 210 240 260 245 255 290 205 285 0.60",    # stamp, a turned box: its upright box is kept
]) + "\n"


def _attach(tmp_path, capsys, sample_setup, *extra, page="docA/p1.png"):
    from test_read_lines_agree import _run

    raw = tmp_path / "pred" / "docA__p1.txt"
    raw.parent.mkdir(exist_ok=True)
    raw.write_text(RAW, encoding="utf-8")
    listing = tmp_path / "objects.jsonl"
    listing.write_text(json.dumps({"name": page, "file": str(raw), "cutter": "made-up detector s1"}) + "\n",
                       encoding="utf-8")
    return _run(capsys, "layouts", "attach-objects", str(listing), *extra, "--config", str(sample_setup["config"]))


@OBJECTS
def test_object_rows_of_a_raw_detector_file_are_attached_to_the_existing_layout(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here"""
    path = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    before = json.loads(path.read_text(encoding="utf-8"))
    code, out = _attach(tmp_path, capsys, sample_setup, "--classes", CLASSES)
    assert code == 0, out
    after = json.loads(path.read_text(encoding="utf-8"))
    assert {k: v for k, v in after.items() if k not in ("objects", "objects_source")} == before   # lines as before
    assert after["objects"] == [
        {"id": "o1", "kind": "stamp", "corners": [[205, 240], [260, 240], [260, 290], [205, 290]], "conf": 0.6},
        {"id": "o2", "kind": "logo", "corners": [[300, 250], [340, 250], [340, 280], [300, 280]], "conf": 0.5}]
    assert after["objects_source"]["classes"] == CLASSES.split(",")
    assert after["objects_source"]["file"].endswith("docA__p1.txt") and after["objects_source"]["cutter"] == \
        "made-up detector s1"
    code, out = _attach(tmp_path, capsys, sample_setup, "--classes", CLASSES)
    assert code != 0 and "docA/p1.png: objects are attached once" in out, out


@OBJECTS
@pytest.mark.parametrize("extra, page, message", [
    ([], "docA/p1.png", "the following arguments are required: --classes"),
    (["--classes", "row_right,row_down,row_left,row_up,print,stamp,logo,picture,postage,sideways"], "docA/p1.png",
     "class sideways has no meaning here"),
    (["--classes", CLASSES], "docZ/p1.png", "docZ/p1.png: no layout to attach objects to"),
])
def test_attaching_objects_is_refused_without_a_meaningful_class_list_or_a_layout(sample_setup, tmp_path, capsys,
                                                                                   extra, page, message):
    """cuts-and-views: The cutter is applied, not trained here"""
    path = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    before = path.read_bytes()
    code, out = _attach(tmp_path, capsys, sample_setup, *extra, page=page)
    assert code != 0 and message in out, out
    assert path.read_bytes() == before


# --- (O3) the share of each line inside each object kind --------------------------------------------------------------

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)


def _catalogue(sample_setup, tmp_path, objects):
    from conftest import stamp_for, sync_exports

    from ghtr import catalogue
    from ghtr.config import load

    path = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if objects is not None:
        data["objects"] = objects
    path.write_text(json.dumps(data), encoding="utf-8")
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    stamp_dir = tmp_path / f"stamp_{objects is not None}"
    stamp_dir.mkdir()
    return catalogue.build(load(sample_setup["config"]), home, stamp_for(home, stamp_dir, NOW - timedelta(minutes=30)),
                           NOW)


def _box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


STAMPS = [{"id": "o1", "kind": "stamp", "corners": _box(20, 100, 320, 200), "conf": 0.9},    # half of l03
          {"id": "o2", "kind": "stamp", "corners": _box(320, 100, 500, 200), "conf": 0.8},   # 0.3 of l03 (union 0.8)
          {"id": "o3", "kind": "logo", "corners": _box(470, 190, 620, 260), "conf": 0.7}]    # a quarter of l04


@OBJECTS
def test_each_line_gets_its_share_inside_each_object_kind(sample_setup, tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    cat = _catalogue(sample_setup, tmp_path, STAMPS)
    by_label = {x["label"]: x for x in cat.lines.values()}
    l03, l04 = by_label["docA/p1/l03"]["inside_objects"], by_label["docA/p1/l04"]["inside_objects"]
    assert set(l03) == set(KINDS)
    assert l03["stamp"] == pytest.approx(0.5) and l03["logo"] == 0.0                   # the larger single box
    assert l04["logo"] == pytest.approx(0.25) and l04["stamp"] == 0.0
    assert by_label["docA/p1/l01"]["inside_objects"] == {k: 0.0 for k in KINDS}
    assert "inside_objects" not in by_label["docB/p1/l01"]                             # a page without objects


def test_objects_move_no_line_identity_cut_or_fingerprint(sample_setup, tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    without = _catalogue(sample_setup, tmp_path, None)
    assert not any("inside_objects" in x for x in without.lines.values())
    with_objects = _catalogue(sample_setup, tmp_path, STAMPS)

    def identity(cat):
        return {x["id"]: (x["label"], x["current_cut"], [c["cut"] for c in x["cuts"]], x.get("turned"))
                for x in cat.lines.values()}

    assert identity(with_objects) == identity(without)


# --- (O4) the stamp keep-out ----------------------------------------------------------------------------------------

def _stamped(s, label, share):
    _line(s, label)["inside_objects"] = {**{k: 0.0 for k in KINDS}, "stamp": share}


@OBJECTS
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


@OBJECTS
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


@OBJECTS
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
