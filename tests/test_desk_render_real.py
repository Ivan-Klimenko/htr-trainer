"""Release 39 fix: the real desk's render (2026-12-14). The real build desk-2026-12-13f rendered with 10 problems and
took ~75 minutes: six cut fixes whose first corner lies near its picture's edge (render dragged it outwards, the page
held it on the picture), saves that never reached the store, and the time."""
import json

import pytest

from test_desk_production import made_live  # noqa: F401
from test_full_desk_page import _built, live  # noqa: F401

MARK = '<script id="desk-data" type="application/json">'


def _page_data(folder):
    from ghtr import desk

    return json.loads(desk._page_data_text(folder))


def _put_page_data(folder, data):
    page = folder / "index.html"
    html = page.read_text(encoding="utf-8")
    start = html.index(MARK) + len(MARK)
    end = html.index("</script>", start)
    text = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page.write_text(html[:start] + text + html[end:], encoding="utf-8")


def _edge_card(folder, nth=0, beyond=-1):
    """A cut fix whose first corner is its box's top right one, a pixel inside its picture's right edge (as the real
    desk's six cards: a box saved to the edge of its picture), or `beyond` pixels past it."""
    from PIL import Image

    data = _page_data(folder)
    card = [c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")][nth]
    with Image.open(folder / card["region"]) as im:
        width = im.size[0]
    f = card["frame"]
    bound = f["left"] + (width - 1) / f["scale"]
    right = int(bound) + beyond
    xs = sorted(card["corners"], key=lambda p: (p[0], p[1]))
    left_pair, right_pair = sorted(xs[:2], key=lambda p: p[1]), sorted(xs[2:], key=lambda p: p[1])
    tl, bl = left_pair
    tr, br = right_pair
    card["corners"] = [[right, tr[1]], [right, br[1]], list(bl), list(tl)]    # first: the top right, at the edge
    _put_page_data(folder, data)
    return card, bound


def test_the_drag_goes_inwards_and_expects_the_pages_own_hold(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    The real desk (2026-12-13f): six cut fixes whose first corner lay near the right edge of its picture; render
    dragged every first corner right, the page held it on the picture (as it must: a corner stays on the page), and
    render said the saved corner was wrong. Render drags the first corner towards the box's middle and expects what
    the page shows."""
    from ghtr import desk

    folder = _built(live, capsys)
    card, bound = _edge_card(folder)
    result = desk.render(folder)
    assert not [p for p in result["problems"] if "drag box saved corners" in p], result["problems"][:5]
    assert not result["problems"], result["problems"][:5]
    assert result["checked"]["drags held at the picture's edge"] == 0          # the inward drag moves it whole
    cuts = [c for c in _page_data(folder)["cards"] if c["kind"] == "cutfix" and c.get("region")]
    assert result["checked"]["dragged"] == len(cuts)


def test_the_page_keeps_a_corner_on_its_picture(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    The page's side of the same cards: a corner dragged past the picture's edge is saved at the edge, never off the
    page (what the owner sees is what is saved)."""
    from test_desk_organize import _open_page

    folder = _built(live, capsys)
    card, bound = _edge_card(folder)
    sel = f'[data-card="{card["id"]}"]'
    with _open_page(folder, "view=all") as page:
        page.evaluate("window.__saves = window.__saves || []")
        handle = page.locator(f'{sel} [data-handle="0"]')
        handle.scroll_into_view_if_needed()
        box = handle.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 30, y)
        page.mouse.move(x + 60, y)
        page.mouse.up()
        page.click(f'{sel} button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length > 0")
        corners = page.evaluate("window.__saves[window.__saves.length - 1].fields.corners")
    assert abs(corners[0][0] - bound) <= 1 and corners[0][1] == card["corners"][0][1]


SLOW_STORE = """<script>(() => { const s = window.deskStore; if (!s) return; const log = s.log; let slow = true;
  s.log = async (r) => { if (slow && String(r.key).startsWith("script/")) { slow = false;
    await new Promise((z) => setTimeout(z, 7000)); } return log(r); }; })();</script>
<script src="store.js"></script>"""


def test_a_slow_save_still_reaches_the_store(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    The real desk on the shared server: four saves "never reached the store" in render, while the same page on a
    quiet machine kept all 1,921 saves (and those four cards save at once alone). A save that reaches the store
    within 30 seconds is a save, not one that never came (a save over 5 s is named apart)."""
    from ghtr import desk

    folder = _built(live, capsys)
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace('<script src="store.js"></script>', SLOW_STORE, 1),
                    encoding="utf-8")
    result = desk.render(folder)
    assert not [p for p in result["problems"] if "never reached the store" in p], result["problems"][:5]


def _many_cut_cards(folder, n):
    """N more cut fix cards of one shape (copies of an open one, each its own id and line)."""
    data = _page_data(folder)
    base = next(c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region"))
    for i in range(n):
        copy = json.loads(json.dumps(base))
        copy["id"], copy["about"] = f"{base['id']}-copy{i}", f"{base['about']}-copy{i}"
        data["cards"].append(copy)
    _put_page_data(folder, data)
    return data


def _many_read_cards(folder, n, kind="read"):
    """N more open cards of one shape (copies of an open card of `kind`, each its own id and line), beside it."""
    data = _page_data(folder)
    base = next(c for c in data["cards"] if c["kind"] == kind and c["status"] == "open")
    at = data["cards"].index(base)
    for i in range(n):
        copy = json.loads(json.dumps(base))
        copy["id"], copy["about"] = f"{base['id']}-copy{i}", f"{base['about']}-copy{i}"
        data["cards"].insert(at + 1 + i, copy)
    _put_page_data(folder, data)
    return data


def test_render_acts_by_pointer_on_a_sample_and_checks_every_save(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    The real desk took ~75 minutes for 1,333 cards. The pointer drags, taps and walk steps go to the first cards of
    each shape (RENDER_PER_SHAPE of each, every shape); every other card's save is still made and checked, by the
    page's own button; every sheet box is pixel-checked once on a line card, and the document cards' pictures on the
    first cards of each picture count (every frame's shape is still checked); render.json says each phase's seconds."""
    from ghtr import desk

    folder = _built(live, capsys)
    _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE)
    _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE, "choice")
    data = _many_cut_cards(folder, 2 * desk.RENDER_PER_SHAPE)
    result = desk.render(folder)
    assert not result["problems"], result["problems"][:5]
    cuts = [c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")]
    drags = result["checked"]["drag shapes"]
    by_pointer = sum(min(n, desk.RENDER_PER_SHAPE) for _, n in drags.values())
    assert result["checked"]["dragged"] == by_pointer < len(cuts)
    assert result["checked"]["cut saves"] == len(cuts)
    assert all(p <= desk.RENDER_PER_SHAPE for shapes in result["checked"]["walk shapes"].values()
               for p, _ in shapes.values())
    assert result["checked"]["walked"].get("cut", 0) == sum(1 for c in cuts if c["status"] == "open")
    walked, pointer = result["checked"]["walked"], result["checked"]["walked by pointer"]
    assert walked["read"] > pointer["read"]                                     # steps by the page's own buttons
    choices = [c for c in data["cards"] if c["kind"] == "choice"]
    assert result["checked"]["choice saves"] == len(choices) > result["checked"]["tapped"]
    assert set(result["seconds"]) >= {"cards", "pictures", "walk"}


def test_every_card_shape_gets_the_pointer():
    """desk: Render saves every card by its own button, the pointer on every card shape

    The pointer sample holds the first cards of every shape: a turned box beside level ones, a box whose first corner
    is its bottom right one, a done card beside open ones (the six real cards were turned round lines)."""
    from ghtr import desk

    def cut(i, corners, status="open"):
        return {"id": f"c{i}", "status": status, "corners": corners}

    level = [[0, 0], [100, 0], [100, 10], [0, 10]]
    cards = [cut(i, level) for i in range(2 * desk.RENDER_PER_SHAPE)]
    cards += [cut(90, [[20, 0], [30, 0], [30, 100], [20, 100]]),             # turned, first corner top left
              cut(91, [[100, 10], [0, 10], [0, 0], [100, 0]]),               # level, first corner bottom right
              cut(92, level, "done")]
    sample = desk.pointer_sample(cards, desk.cut_shape)
    assert {"c90", "c91", "c92"} <= sample
    assert len(sample) == desk.RENDER_PER_SHAPE + 3


def test_known_bad_a_wrong_step_late_in_a_task_is_named(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    The steps past the pointer sample of their shape are walked inside the page with the same reads: a page that
    says the wrong "N of M" after one of them is named at that step."""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE + 1)
    read = [c for c in data["cards"] if c.get("task") == "read" and c["status"] == "open"]
    first = next(s for s in desk.walk_plan(read, data["kinds"]) if not s["pointer"])     # the first step in the page
    script = (folder / "desk.js").read_text(encoding="utf-8")
    jump = first["i"]
    said = '(nav.index + 1) + " of " + nav.queue.length'
    assert script.count(said) == 1
    (folder / "desk.js").write_text(script.replace(
        said, f'(nav.index + (nav.index === {jump + 1} ? 2 : 1)) + " of " + nav.queue.length'), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert f"task read: the save on {read[jump]['id']} did not open the next card" in problems, problems[:5]
