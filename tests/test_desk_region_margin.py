"""Release 39 fix: region pictures hold every corner (2026-12-14). The real desk: two cut fixes whose stored corners lay
past their region picture (the crop clamped at the page's edge), their handles out of reach. A cut fix's region
picture holds every corner with a margin of at least a handle's radius at the smallest display, padded past the page
where the page ends; the drag's page coordinates stay exact."""
import io
import json

import pytest

from test_desk_production import made_live  # noqa: F401
from test_full_desk_page import _built, live  # noqa: F401

X = pytest.mark.xfail(reason="tests-first: release 39 fix, region pictures hold every corner (2026-12-14)")


def _page(width, height, marks=()):
    """A page picture: light grey with a texture, and red marks (3 x 3) at the given page pixels."""
    from PIL import Image

    page = Image.new("RGB", (width, height), (230, 230, 230))
    px = page.load()
    for y in range(0, height, 7):
        for x in range(0, width, 5):
            px[x, y] = (210, 210, 210)
    for x, y in marks:
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                px[x + dx, y + dy] = (255, 0, 0)
    out = io.BytesIO()
    page.save(out, format="PNG")
    return out.getvalue()


def _need(desk, natural_w, corners):
    """The margin each corner needs inside the region picture, in its pixels: a handle's radius at the smallest display
    (REGION_MIN_CSS wide) or 2 % of the box, the larger."""
    xs, ys = [p[0] for p in corners], [p[1] for p in corners]
    return max(desk.page_handle() * max(1.0, natural_w / desk.REGION_MIN_CSS),
               desk.REGION_BOX_MARGIN * max(max(xs) - min(xs), max(ys) - min(ys)))


def _held(desk, data, frame, corners):
    from PIL import Image

    with Image.open(io.BytesIO(data)) as opened:
        w, h = opened.size
    need = _need(desk, w, [[(x - frame["left"]) * frame["scale"], (y - frame["top"]) * frame["scale"]]
                           for x, y in corners])
    out = []
    for x, y in corners:
        px, py = (x - frame["left"]) * frame["scale"], (y - frame["top"]) * frame["scale"]
        if not (need - 0.5 <= px <= w - 1 - need + 0.5 and need - 0.5 <= py <= h - 1 - need + 0.5):
            out.append(([x, y], [round(px, 1), round(py, 1)], [w, h], round(need, 1)))
    return out


@X
def test_known_bad_a_cut_past_the_page_edge_is_held_with_a_margin():
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a cut whose bottom corners lie past the page's bottom (the old crop clamped there, the corners outside
    its picture) and one past the page's left edge. The region picture holds every corner with the margin; the part
    past the page is a neutral pad."""
    from PIL import Image

    from ghtr import desk

    page = _page(400, 300)
    for outline in ([[50, 250], [350, 250], [350, 318], [50, 318]],         # past the bottom
                    [[-12, 40], [300, 40], [300, 80], [-12, 80]]):          # past the left edge
        data, frame = desk.region_crop(page, outline)
        assert _held(desk, data, frame, outline) == [], outline
        with Image.open(io.BytesIO(data)) as opened:
            region = opened.convert("RGB")
        x, y = outline[2]
        gx = round((x - frame["left"]) * frame["scale"])
        gy = round((y - frame["top"]) * frame["scale"])
        if y > 300:
            assert region.getpixel((gx, region.height - 1)) == desk.REGION_PAD          # below the page: the pad
        if outline[0][0] < 0:
            assert region.getpixel((0, gy)) == desk.REGION_PAD                        # left of the page: the pad


@X
@pytest.mark.parametrize("width", [600, 4000])                  # the picture as cut, and downsized to SCREEN
def test_the_region_maps_page_pixels_exactly_at_both_ends(width):
    """desk: Render saves every card by its own button, the pointer on every card shape

    A page pixel (x, y) lies at ((x - left) * scale, (y - top) * scale) of the region picture, at both ends of the box,
    with and without a pad and a downsizing: the drag's corners map back to the page exactly as the page computes."""
    from PIL import Image

    from ghtr import desk

    y0, y1 = 100, 160
    for x0 in (40, -20):                                         # inside the page; past its left edge (a pad)
        x1 = width - 60
        marks = [(max(x0, 0) + 3, y0 + 3), (x1 - 3, y1 - 3)]
        data, frame = desk.region_crop(_page(width, 400, marks), [[x0, y0], [x1, y0], [x1, y1], [x0, y1]])
        with Image.open(io.BytesIO(data)) as opened:
            region = opened.convert("RGB")
        for mx, my in marks:
            want = ((mx - frame["left"]) * frame["scale"], (my - frame["top"]) * frame["scale"])
            near = [(x, y) for x in range(max(0, int(want[0]) - 3), min(region.width, int(want[0]) + 4))
                    for y in range(max(0, int(want[1]) - 3), min(region.height, int(want[1]) + 4))]
            best = max(near, key=lambda p: region.getpixel(p)[0] - region.getpixel(p)[1])
            assert abs(best[0] - want[0]) <= 1 and abs(best[1] - want[1]) <= 1, (x0, width, (mx, my), want, best)
        assert (frame["scale"] < 1.0) == (width > desk.SCREEN)                  # downsized only when wider than SCREEN


@X
def test_every_built_cut_fix_holds_its_corners(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    In a build, every cut fix with a region holds its four corners inside its region picture with the margin."""
    from ghtr import desk

    folder = _built(live, capsys)
    data = json.loads(desk._page_data_text(folder))
    cuts = [c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")]
    assert cuts
    for card in cuts:
        assert _held(desk, (folder / card["region"]).read_bytes(), card["frame"], card["corners"]) == [], card["id"]


@X
def test_known_bad_a_handle_a_few_pixels_off_its_picture(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a corner 4 picture pixels past its region picture's bottom (inside the handle's circle, its centre off
    the picture). The handle's centre must lie on its picture: named."""
    from PIL import Image

    from test_desk_render_real import _many_cut_cards, _page_data, _put_page_data

    from ghtr import desk

    folder = _built(live, capsys)
    _many_cut_cards(folder, desk.RENDER_PER_SHAPE + 2)
    data = _page_data(folder)
    card = [c for c in data["cards"] if c["kind"] == "cutfix" and "-copy" in c["id"]][-1]
    with Image.open(folder / card["region"]) as region:
        height = region.size[1]
    card["corners"][2][1] = card["frame"]["top"] + (height - 1 + 4) / card["frame"]["scale"]
    _put_page_data(folder, data)
    problems = desk.render(folder)["problems"]
    assert any(p.startswith(f"{card['id']}: the corner handle 2 is not clickable (off its picture") for p in problems), \
        problems[:8]
