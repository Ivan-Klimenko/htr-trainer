"""Release 39 fix: drags stay on the page (2026-12-14). Region pictures now reach past the page (a neutral pad); the
page held a corner on the picture, so the owner could save a corner off the page, where the model sees repeated edge
pixels and a catalogue build without geometry stopped. The card names its page's size; a corner is held on the page,
widened only as far as the card's stored corners already lie; the pad is shaded and said; an off-page owner corner
is a build check naming the line."""
import pytest

from test_desk_organize import _open_page
from test_desk_production import made_live  # noqa: F401
from test_desk_render_real import _page_data, _put_page_data
from test_full_desk_page import _built, live  # noqa: F401

X = pytest.mark.xfail(reason="tests-first: release 39 fix, drags stay on the page (2026-12-14)")


def _padded(folder):
    """A cut fix whose region reaches past its page at the left or top, its first corner made the box's top left one
    (the card's stored corners all on the page)."""
    data = _page_data(folder)
    cards = [c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")
             and (c["frame"]["left"] < 0 or c["frame"]["top"] < 0)]
    assert cards, "no padded region in the sample"
    card = cards[0]
    xs = sorted(card["corners"], key=lambda p: (p[0], p[1]))
    tl, bl = sorted(xs[:2], key=lambda p: p[1])
    tr, br = sorted(xs[2:], key=lambda p: p[1])
    card["corners"] = [list(tl), list(tr), list(br), list(bl)]
    assert min(p[0] for p in card["corners"]) >= 0 and min(p[1] for p in card["corners"]) >= 0
    _put_page_data(folder, data)
    return card


@X
def test_the_card_names_its_page_and_shades_the_pad(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Every cut fix with a region names its page's size (the page picture's own); a region reaching past its page shades
    the part outside it and says so under the picture."""
    folder = _built(live, capsys)
    data = _page_data(folder)
    cuts = [c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")]
    for card in cuts:
        size = card.get("page_size")
        assert isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) and v > 0 for v in size), card["id"]
    card = _padded(folder)
    with _open_page(folder, "view=all") as page:
        sel = f'[data-card="{card["id"]}"]'
        assert page.locator(f"{sel} svg.drag .offpage").count() == 1
        assert "outside the page" in page.inner_text(f"{sel} figcaption")


@X
def test_known_bad_a_drag_into_the_pad_is_held_on_the_page(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: the page held a corner on its region picture only. A corner dragged up and left past the picture (into
    the pad past the page) is saved on the page's edge (0), as far as the card's stored corners lie."""
    folder = _built(live, capsys)
    card = _padded(folder)
    sel = f'[data-card="{card["id"]}"]'
    with _open_page(folder, "view=all") as page:
        handle = page.locator(f'{sel} [data-handle="0"]')
        handle.evaluate("h => h.scrollIntoView({block: 'center'})")
        box = handle.bounding_box()
        pic = page.locator(f"{sel} img.region").bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        tx, ty = max(1, pic["x"] - 20), max(1, pic["y"] - 20)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move((x + tx) / 2, (y + ty) / 2)
        page.mouse.move(tx, ty)
        page.mouse.up()
        page.click(f'{sel} button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length > 0")
        corners = page.evaluate("window.__saves[window.__saves.length - 1].fields.corners")
    f = card["frame"]
    want = [max(0, f["left"]), max(0, f["top"])]
    assert all(abs(a - b) <= 1 for a, b in zip(corners[0], want)), (corners[0], want, f)


@X
def test_known_bad_step_buttons_stay_on_the_page(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: the step buttons held a corner on the picture only. "Top: Taller" and "Start: Longer" pressed until
    nothing moves keep every corner on the page."""
    folder = _built(live, capsys)
    card = _padded(folder)
    sel = f'[data-card="{card["id"]}"]'
    with _open_page(folder, "view=all") as page:
        page.evaluate("""(sel) => { const c = document.querySelector(sel);
          for (const label of ["Top: Taller ↑", "Start: Longer ←"]) {
            const b = [...c.querySelectorAll('button')].find((x) => x.getAttribute('aria-label') === label);
            for (let i = 0; i < 400; i++) b.click(); } }""", sel)
        page.click(f'{sel} button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length > 0")
        corners = page.evaluate("window.__saves[window.__saves.length - 1].fields.corners")
    assert min(p[0] for p in corners) >= -1 and min(p[1] for p in corners) >= -1, corners


@X
def test_known_bad_an_off_page_owner_corner_is_named_not_a_stop():
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: an owner's cut fix with a corner 80 pixels past the page (further than the line's stored corners) used
    to stop the whole catalogue build in pictures. It is not applied, the line is named in the build's conflicts,
    and the line keeps its cut; a fix as far out as the stored corners already lie is applied."""
    from ghtr import texts

    stored = [[-5, 10], [300, 10], [300, 60], [-5, 60]]                 # the layout's corners: 5 px past the left
    line = {"label": "docZ/p1/l1", "current_cut": "k-layout", "saves": [],
            "cuts": [{"cut": "k-layout", "outline": stored, "by": "layout", "cutter": "c1"}]}
    off = {"n": 7, "kind": "cut fix", "utc": "2026-12-14T00:00:00+00:00", "key": "cutfix/docZ/p1/l1",
           "fields": {"corners": [[-80, 10], [300, 10], [300, 60], [-80, 60]], "on_cut": "k-layout"}}
    line["saves"] = [off]
    conflicts = []
    texts.apply_cut_fixes(line, lambda _line: (400, 300), conflicts)
    assert line["current_cut"] == "k-layout" and off.get("not_applied")
    assert [c["line"] for c in conflicts] == ["docZ/p1/l1"] and "off the page" in conflicts[0]["kind"]
    near = {**off, "n": 8, "fields": {"corners": [[-5, 12], [300, 12], [300, 60], [-5, 60]], "on_cut": "k-layout"}}
    line["saves"] = [near]
    conflicts = []
    texts.apply_cut_fixes(line, lambda _line: (400, 300), conflicts)
    assert line["current_cut"] != "k-layout" and not near.get("not_applied") and conflicts == []
