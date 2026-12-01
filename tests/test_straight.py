"""cuts-and-views: One outline per line, two pictures (requirement change of 2026-12-01, pending the owner's word).

The standard picture is the line straightened from its outline, as the old chain made every picture the old models
trained on and the bot reads: an affine warp of the outline's frame upright (the frame's top edge runs with the
cutter's baseline; without one, the corners as given), 5 % of the width added at each end, the page's edge pixels
repeated where the frame reaches past the page (how far is recorded; more than 20 px is flagged, kept). The taller
picture adds a quarter body above and below (body = the frame's height / 2.3, measured equal to the cutter's body) and is
stored at height max(160, round(160 x its height / the standard height)). Kinds T/2 and V2/2; T/1 and V2/1 stay for the
sample and old records. A training set is made in its card's view; a test version names its kind; the reader's own
view rule is unchanged. Line geometry (baseline and body per line) is a derived input written once beside the layouts,
from the same cutter output the layout records, its hash checked.
"""
import io
import json
import math
import random

import pytest

from conftest import cut_id


WHITE, INK, RED = (255, 255, 255), (0, 0, 0), (255, 0, 0)


def _png(image):
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def _rect(cx, cy, w, h, deg):
    """A rectangle's corners tl, tr, br, bl, turned by deg (y down) about its centre."""
    a = math.radians(deg)
    ux, uy, nx, ny = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    out = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        out.append([cx + sx * w / 2 * ux + sy * h / 2 * nx, cy + sx * w / 2 * uy + sy * h / 2 * ny])
    return out


def _slanted_page():
    """A 400 x 300 page: a dark bar slanted 6 degrees, and a red neighbour stroke inside the bar outline's bounding box
    but outside the outline itself."""
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (400, 300), WHITE)
    draw = ImageDraw.Draw(image)
    draw.polygon([tuple(p) for p in _rect(200, 150, 280, 8, 6)], fill=INK)
    draw.rectangle((70, 160, 80, 168), fill=RED)          # below the left end of the frame, inside its box
    return image


FRAME = _rect(200, 150, 300, 30, 6)


def test_a_slanted_line_comes_out_level_without_its_neighbour():
    """cuts-and-views: One outline per line, two pictures"""
    from PIL import Image

    from ghtr import pictures
    from ghtr.cuts import crop

    page = _png(_slanted_page())
    boxed = Image.open(io.BytesIO(crop(page, FRAME))).convert("RGB")
    assert any(px[0] > 200 and px[1] < 60 for px in boxed.getdata())          # the bounding box holds the neighbour
    made = pictures.make_straight(page, FRAME, baseline=None)
    t = Image.open(io.BytesIO(made["T"]["bytes"])).convert("RGB")
    assert made["T"]["kind"] == "T/2"
    assert not any(px[0] > 150 and px[1] < 100 for px in t.getdata())        # no red: the neighbour is not in it
    rows = [y for y in range(t.height) for x in range(t.width) if sum(t.getpixel((x, y))) < 200]
    assert max(rows) - min(rows) <= 12                                       # the bar is level: 8 px tall, not slanted


@pytest.mark.parametrize("past", [10, 30])
def test_an_outline_past_the_page_repeats_the_edge(past):
    """cuts-and-views: One outline per line, two pictures"""
    from PIL import Image

    from ghtr import pictures

    page = _png(_slanted_page())
    frame = [[50, -past], [350, -past], [350, 40], [50, 40]]
    made = pictures.make_straight(page, frame, baseline=None)
    assert made["edge"]["extends_px"] == past
    assert made["edge"]["far"] is (past > 20)
    t = Image.open(io.BytesIO(made["T"]["bytes"])).convert("RGB")
    assert t.size == (round(300 * 1.10), 40 + past)


def test_the_ends_and_the_taller_picture():
    """cuts-and-views: One outline per line, two pictures"""
    from PIL import Image

    from ghtr import pictures

    made = pictures.make_straight(_png(_slanted_page()), FRAME, baseline=None)
    t = Image.open(io.BytesIO(made["T"]["bytes"]))
    assert t.size == (round(300 * 1.10), 30)
    body = 30 / 2.3
    tall = 30 + 2 * body / 4
    v2 = Image.open(io.BytesIO(made["V2"]["bytes"]))
    stored = max(160, round(160 * round(tall) / 30))          # the old builder divides the rounded crop heights
    assert v2.height == stored and abs(v2.width - round(300 * 1.10 * stored / round(tall))) <= 1
    assert made["V2"]["kind"] == "V2/2"
    rule = made["T"]["rule"]
    assert rule == {"warp": "affine from the frame's tl, tr, bl", "ends": 0.05, "edge": "repeated",
                    "frame": "corners as given", "resample": "bilinear"}
    assert made["V2"]["rule"]["body"] == "frame height / 2.3 (measured equal to the cutter's body)"
    assert made["V2"]["rule"]["stored_height"] == "max(160, round(160 x V2 height / T height))"


def _bilinear(image, x, y):
    """A reference sample of a page at (x, y), edge repeated (independent of the package)."""
    w, h = image.size
    x, y = min(max(x, 0), w - 1), min(max(y, 0), h - 1)
    x0, y0 = int(math.floor(x)), int(math.floor(y))
    x1, y1 = min(x0 + 1, w - 1), min(y0 + 1, h - 1)
    fx, fy = x - x0, y - y0
    out = []
    for c in range(3):
        top = image.getpixel((x0, y0))[c] * (1 - fx) + image.getpixel((x1, y0))[c] * fx
        bottom = image.getpixel((x0, y1))[c] * (1 - fx) + image.getpixel((x1, y1))[c] * fx
        out.append(top * (1 - fy) + bottom * fy)
    return out


def test_the_same_region_as_a_reference_transform():
    """cuts-and-views: One outline per line, two pictures

    Each picture pixel (u, v), at its centre, comes from the page point tl + (u + 0.5 - ends) / width * (tr - tl) +
    (v + 0.5) / height * (bl - tl); a sample of 60 pixels agrees with a reference bilinear sample within 8 levels."""
    from PIL import Image, ImageFilter

    from ghtr import pictures

    page_image = _slanted_page().filter(ImageFilter.GaussianBlur(2))
    made = pictures.make_straight(_png(page_image), FRAME, baseline=None)
    t = Image.open(io.BytesIO(made["T"]["bytes"])).convert("RGB")
    tl, tr, _, bl = FRAME
    ends = 0.05 * 300
    rng = random.Random(7)
    worst = 0
    for _ in range(60):
        u, v = rng.randrange(t.width), rng.randrange(t.height)
        a = (u + 0.5 - ends) / 300
        b = (v + 0.5) / 30
        x = tl[0] + a * (tr[0] - tl[0]) + b * (bl[0] - tl[0]) - 0.5
        y = tl[1] + a * (tr[1] - tl[1]) + b * (bl[1] - tl[1]) - 0.5
        want = _bilinear(page_image.convert("RGB"), x, y)
        worst = max(worst, max(abs(g - w) for g, w in zip(t.getpixel((u, v)), want)))
    assert worst <= 8


def test_corners_in_another_order_give_the_same_picture_and_cut():
    """cuts-and-views: One outline per line, two pictures

    sys_s1 gives some extents starting at the bottom-right (741 lines of the old set): with the baseline running left to
    right, the frame's top edge is the one running with it; the picture is upright, turned is 0, the cut id unchanged."""
    from ghtr import pictures

    page = _png(_slanted_page())
    tl, tr, br, bl = FRAME
    baseline = [[bl[0], bl[1] - 5], [br[0], br[1] - 5]]
    given = pictures.make_straight(page, FRAME, baseline=baseline)
    other = pictures.make_straight(page, [br, bl, tl, tr], baseline=baseline)
    assert other["T"]["bytes"] == given["T"]["bytes"] and other["V2"]["bytes"] == given["V2"]["bytes"]
    assert pictures.writing_frame([br, bl, tl, tr], baseline) == pictures.writing_frame(FRAME, baseline)
    assert pictures.turned(pictures.writing_frame([br, bl, tl, tr], baseline)) == 0
    assert cut_id([br, bl, tl, tr]) == cut_id(FRAME)
    assert other["T"]["rule"]["frame"] == "corners re-ordered to the cutter's baseline"


@pytest.mark.parametrize("deg, want", [(180, 180), (90, 90)])
def test_a_baseline_not_upright_gives_a_turned_frame(deg, want):
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr import pictures

    tl, tr, br, bl = FRAME
    a = math.radians(6 + deg)
    baseline = [[200, 150], [200 + 100 * math.cos(a), 150 + 100 * math.sin(a)]]
    assert pictures.turned(pictures.writing_frame(FRAME, baseline)) == want


# --- the line geometry input ------------------------------------------------------------------------------------------

def _cutter_output(tmp_path, lines):
    path = tmp_path / "cutter" / "docA__p1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"format": "page_v1", "key": "docA__p1", "lines": lines}), encoding="utf-8")
    return path


def _geometry_setup(sample_setup, tmp_path, tamper=False):
    import hashlib

    data = sample_setup["data_root"]
    lines = [{"id": "l01", "baseline": [[20, 62], [620, 62]], "body": 21.7, "extent": [[20, 20], [620, 20], [620, 70],
                                                                                         [20, 70]]},
             {"id": "l04", "baseline": [[620, 242], [20, 242]], "body": 21.7, "extent": [[20, 200], [620, 200], [620, 250],
                                                                                           [20, 250]]}]   # l02 has an owner fix
    source = _cutter_output(tmp_path, lines)
    layout_path = data / "layout" / "docA" / "p1.json"
    layout = json.loads(layout_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    layout["source"] = {"file": str(source), "sha256": "0" * 64 if tamper else digest}
    layout_path.write_text(json.dumps(layout, indent=1), encoding="utf-8")
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"line_geometry" = ["read", "list"]\n'),
                                      encoding="utf-8")


def test_layouts_geometry_command(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr.cli import main

    _geometry_setup(sample_setup, tmp_path)
    args = ["layouts", "geometry", "--config", str(sample_setup["config"])]
    assert main(args) == 0
    written = json.loads((sample_setup["data_root"] / "line_geometry" / "docA" / "p1.json").read_text(encoding="utf-8"))
    assert written["lines"] == {"l01": {"baseline": [[20, 62], [620, 62]], "body": 21.7},
                                "l04": {"baseline": [[620, 242], [20, 242]], "body": 21.7}}
    out = capsys.readouterr().out
    assert "layouts geometry: 1 page written, 2 lines with geometry, 3 lines without (corners as given)" in out
    assert "layouts without a recorded cutter output: 3" in out
    assert main(args) == 1
    assert "docA/p1.json exists; line geometry is written once" in capsys.readouterr().out


def test_layouts_geometry_checks_the_cutter_output(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr.cli import main

    _geometry_setup(sample_setup, tmp_path, tamper=True)
    assert main(["layouts", "geometry", "--config", str(sample_setup["config"])]) == 1
    assert "docA/p1: the cutter output is not the one the layout records" in capsys.readouterr().out
    assert not (sample_setup["data_root"] / "line_geometry" / "docA" / "p1.json").exists()


# --- the chain --------------------------------------------------------------------------------------------------------

def _catalogue(sample_setup, tmp_path):
    from datetime import datetime, timedelta, timezone

    from conftest import stamp_for, sync_exports
    from ghtr import catalogue
    from ghtr.config import load

    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now), now


def test_with_line_geometry_the_catalogue_makes_straight_pictures(sample_setup, tmp_path):
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr.cli import main

    _geometry_setup(sample_setup, tmp_path)
    assert main(["layouts", "geometry", "--config", str(sample_setup["config"])]) == 0
    _, cat, _ = _catalogue(sample_setup, tmp_path)
    by_label = {x["label"]: x for x in cat.lines.values()}
    assert by_label["docA/p1/l01"]["pictures"]["T"]["kind"] == "T/2"
    assert by_label["docA/p1/l01"]["pictures"]["T"]["rule"]["frame"] == "corners re-ordered to the cutter's baseline"
    assert by_label["docB/p1/l01"]["pictures"]["T"]["rule"]["frame"] == "corners as given"
    assert by_label["docA/p1/l04"]["turned"] == 180                  # its baseline runs right to left
    assert by_label["docA/p1/l02"]["pictures"]["T"]["rule"]["frame"] == "corners as given"   # the owner's fix
    assert cat.record["straight_pictures"] == {"with geometry": 2, "corners as given": len(cat.lines) - 2}


def test_lines_not_upright_leave_training_counted(sample_setup, tmp_path):
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr import cards, trainset
    from ghtr.cli import main

    _geometry_setup(sample_setup, tmp_path)
    assert main(["layouts", "geometry", "--config", str(sample_setup["config"])]) == 0
    cfg, cat, now = _catalogue(sample_setup, tmp_path)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), now)
    assert ts.plan["exclusions"]["the cutter's writing direction is not upright: for a look"] == 1
    assert not any(r["label"] == "docA/p1/l04" for r in ts.rows)


@pytest.mark.parametrize("kind", ["T/2", "V2/2"])
def test_training_rows_and_test_versions_are_made_in_the_named_kind(sample_setup, tmp_path, kind):
    """cuts-and-views: One outline per line, two pictures"""
    import hashlib

    from ghtr import cards, pictures, testset, trainset
    from ghtr.cli import main

    _geometry_setup(sample_setup, tmp_path)
    assert main(["layouts", "geometry", "--config", str(sample_setup["config"])]) == 0
    cfg, cat, now = _catalogue(sample_setup, tmp_path)
    card = cards.load(cfg, "C0001")
    params = {**card.trainset_params(), "picture_kind": kind}
    ts = trainset.build(cfg, cat, card.trainset, params, now)
    assert ts.plan["picture_kind"] == kind
    row = next(r for r in ts.rows if r["label"] == "docA/p1/l01")
    line = next(x for x in cat.lines.values() if x["label"] == "docA/p1/l01")
    page = (sample_setup["data_root"] / "pages" / "docA" / "p1.png").read_bytes()
    want = pictures.line_picture(page, row["outline"], kind, line.get("baseline"))
    assert row["picture_sha256"] == hashlib.sha256(want).hexdigest()
    version = testset.build(cfg, cat, now, sample_setup["records_root"] / "tests", picture_kind=kind)
    assert version.record["picture_kind"] == kind


def test_the_model_side_knows_the_straight_views():
    """cuts-and-views: One outline per line, two pictures"""
    from ghtr import adapter

    assert adapter.BY_VIEW["T/2"] == adapter.BY_VIEW["T/1"]
    assert adapter.BY_VIEW["V2/2"] == adapter.BY_VIEW["V2/1"]


# --- the faster path gives the same bytes (2026-12-01: decode once, no full-page copies) ------------------------------

def _reference_warp(image, region):
    """The 0.2.13 algorithm, kept here as the reference: the whole page edge-extended, then the affine warp."""
    from PIL import Image

    a, b, c, width, height = region
    d = [b[0] + c[0] - a[0], b[1] + c[1] - a[1]]
    w, h = image.size
    past = max(max(-x, x - w, -y, y - h, 0) for x, y in (a, b, c, d))
    margin = int(math.ceil(past)) + 2 if past > 0 else 0
    source = Image.new(image.mode, (w + 2 * margin, h + 2 * margin))
    source.paste(image, (margin, margin))
    if margin:
        source.paste(image.crop((0, 0, 1, h)).resize((margin, h)), (0, margin))
        source.paste(image.crop((w - 1, 0, w, h)).resize((margin, h)), (w + margin, margin))
        full = w + 2 * margin
        source.paste(source.crop((0, margin, full, margin + 1)).resize((full, margin)), (0, 0))
        source.paste(source.crop((0, h + margin - 1, full, h + margin)).resize((full, margin)), (0, h + margin))
    out_w, out_h = max(1, round(width)), max(1, round(height))
    coeffs = ((b[0] - a[0]) / out_w, (c[0] - a[0]) / out_h, a[0] + margin,
              (b[1] - a[1]) / out_w, (c[1] - a[1]) / out_h, a[1] + margin)
    return source.transform((out_w, out_h), Image.AFFINE, coeffs, resample=Image.BILINEAR)


@pytest.mark.xfail(strict=True, reason="tests-first: decode once, crop before the warp (0.2.14)")
@pytest.mark.parametrize("frame", [
    FRAME,                                                          # slanted, inside
    [[50, -12], [350, -12], [350, 40], [50, 40]],                   # past the top
    [[-20, 200], [380, 205], [379, 260], [-21, 255]],               # past the left, slightly slanted
    [[100, 260], [420, 262], [420, 310], [100, 308]],               # past the right and the bottom
    [[20, 20], [380, 20], [380, 60], [20, 60]],                     # upright, inside
])
def test_the_fast_path_gives_the_reference_bytes(frame):
    """cuts-and-views: One outline per line, two pictures"""
    from PIL import Image, ImageFilter

    from ghtr import pictures

    image = _slanted_page().filter(ImageFilter.GaussianBlur(1))
    page = _png(image)
    made = pictures.make_straight(page, frame, baseline=None)
    decoded = pictures.make_straight(page, frame, baseline=None, image=Image.open(io.BytesIO(page)).convert("RGB"))
    t_ref = _reference_warp(image.convert("RGB"), pictures._sampled(pictures.writing_frame(frame), 0, 0))
    assert made["T"]["bytes"] == _png(t_ref) == decoded["T"]["bytes"]
    height = math.dist(frame[0], frame[3])
    extra = pictures.V2_EXTRA * height * pictures.BODY_PER_HEIGHT
    v_ref = _reference_warp(image.convert("RGB"), pictures._sampled(pictures.writing_frame(frame), extra, extra))
    stored = max(pictures.STORED_HEIGHT, round(pictures.STORED_HEIGHT * v_ref.height / t_ref.height))
    v_ref = v_ref.resize((max(1, round(v_ref.width * stored / v_ref.height)), stored), Image.LANCZOS)
    assert made["V2"]["bytes"] == _png(v_ref) == decoded["V2"]["bytes"]
