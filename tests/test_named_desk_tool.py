"""The desk for named lines as a tool for the owner (2026-12-02; browser group, as the desk's render tests).

(1) A cut is the line's own frame, four corners (corrected 2026-12-02, research: never an upright box; a slanted line
keeps its slant): for each side "<side>: out" and "<side>: in" move that side's two corners by a step of a quarter of the
frame's height (Math.round(height / 4) in the page's pixels), top and bottom along the frame's normal, left and right
along its baseline, the outline redrawn at once; "back to the cutter's box" restores the corners; the numbers are not
shown. The save is fields.corners, four [x, y] in the page's pixels, no box and no unit; a named cut fix carrying a box
and no corners is not applied, listed as "a cut fix without its four corners". (2) "Save cut" stays disabled until a side has moved
(an untouched box is never saved as the owner's fix); after a save the card says "saved: your box for this line; saving
again replaces it". (3) A re-cut frozen test line's choice card shows two pictures, one under the other, labelled "the
old fixed picture" and "the picture from your cut"; the second is the as-labelled picture of the owner's saved cut
(testset.labelled_picture, the official read's rule, at the test kind T/2). (4) Cards may belong to a group (the
lines file's "group": {"id", "title", "old_picture", "instruction"}, each card's "why"): the page shows one heading per
group with the old desk's picture (copied into the folder) and the instruction once, then each card with its short
line.
"""
import json
import math

import pytest

from conftest import layout_box
from test_named_desk import _desk, _run, real_mix  # noqa: F401  (the sample shaped like the real desk)

SAVED = "saved: your box for this line; saving again replaces it"
STORE = """window.__saves = [];
window.deskStore = {record: async (s) => { window.__saves.push(s); }, list: async () => window.__saves.slice()};"""


def _built(sample_setup, real_mix, capsys, lines=None, name="n1"):
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(lines or real_mix["lines"]), "--name", name,
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    return _desk(sample_setup, name)


class Page:
    """The built page open in the headless browser with a store that keeps every save."""

    def __init__(self, folder):
        from playwright.sync_api import sync_playwright

        from ghtr import desk

        self._pw = sync_playwright().start()
        self._browser = desk.browser(self._pw)
        self.page = self._browser.new_page()
        self.page.set_default_timeout(3000)                                      # a missing control fails fast
        self.page.add_init_script(STORE)
        self.page.goto((folder / "index.html").resolve().as_uri())
        self.page.wait_for_function("window.__deskReady === true")

    def card(self, card_id):
        return self.page.locator(f'.card[data-card="{card_id}"]')

    def button(self, card_id, label):
        return self.card(card_id).locator(f'button[data-label="{label}"]')

    def saves(self):
        return self.page.evaluate("window.__saves")

    def close(self):
        self._browser.close()
        self._pw.stop()


@pytest.fixture
def page_of():
    opened = []

    def open_(folder):
        opened.append(Page(folder))
        return opened[-1]
    yield open_
    for page in opened:
        page.close()


# --- (1) and (2): editing a cut by buttons ----------------------------------------------------------------------------

def test_a_side_moves_its_two_corners_by_a_quarter_of_the_frames_height_and_back_restores_them(sample_setup, real_mix,
                                                                                              capsys, page_of):
    """desk: One card per line, one mechanic per kind of card

    corrected 2026-12-02 (research: the cut is the line's own frame, four corners, never an upright box; before: the
    saved fix was fields.box). On the upright docA/p1/l01: "top: out" moves the two top corners away from the line by
    the step, the bottom two stay; "left: out" moves the two left corners along the baseline; the saved fix is
    fields.corners (four [x, y] in the page's pixels), no box; "back" restores the cutter's corners; the page draws the
    outline as a polygon."""
    folder, record = _built(sample_setup, real_mix, capsys)
    card_id = f"named/{real_mix['ids']['docA/p1/l01']}"
    x0, y0, x1, y1 = layout_box("l01")
    assert record["cards"][card_id]["corners"] == [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    page = page_of(folder)
    step = math.floor((y1 - y0) / 4 + 0.5)                                       # Math.round(frame height / 4)
    outline = page.card(card_id).locator("svg polygon.outline")
    assert outline.count() == 1
    before = outline.get_attribute("points")
    page.button(card_id, "top: out").click()
    assert outline.get_attribute("points") != before                             # redrawn at once
    page.button(card_id, "Save cut").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    assert save["collection"] == "cuts" and "box" not in save["fields"] and "unit" not in save["fields"]
    assert save["fields"]["corners"] == [[x0, y0 - step], [x1, y0 - step], [x1, y1], [x0, y1]]
    page.button(card_id, "back to the cutter's box").click()
    assert outline.get_attribute("points") == before
    page.button(card_id, "left: out").click()
    page.button(card_id, "Save cut").click()
    page.page.wait_for_function("window.__saves.length === 2")
    assert page.saves()[1]["fields"]["corners"] == [[x0 - step, y0], [x1, y0], [x1, y1], [x0 - step, y1]]
    for side in ("top", "bottom", "left", "right"):
        for way in ("out", "in"):
            assert page.button(card_id, f"{side}: {way}").count() == 1
    assert not page.card(card_id).locator("input[name=corners]:visible, input[name=box]:visible").count()   # no numbers


SLANTED = [[12, 20], [612, 32], [612, 72], [12, 60]]          # the sample's slanted owner fix (the 0.2.30 test)


def test_a_slanted_frame_keeps_its_angle_and_the_catalogue_reads_its_corners(sample_setup, real_mix, tmp_path,
                                                                             capsys, page_of):
    """desk: One card per line, one mechanic per kind of card

    docB/p1/l01 carries the owner's slanted fix; its card's frame is those four corners. After "top: out" and a save
    the top edge keeps its angle, the bottom corners stay, and the catalogue reads the save as an owner fix with those
    corners (straightened from them, not their bounding rectangle)."""
    import io
    import time
    from datetime import datetime, timezone

    from PIL import Image

    from conftest import add_saves, stamp_for
    from ghtr import cuts, testset
    from ghtr.cli import main
    from test_named_desk import _catalogue

    data, records = sample_setup["data_root"], sample_setup["records_root"]
    fix = ("cutfix/docB/p1/l01", "2026-01-08T11:30:00Z", {"corners": SLANTED})
    add_saves(data, real_mix["home"], "cuts", [fix], "slant_home")
    add_saves(data, records / "ledger", "cuts", [fix], "slant_records")
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    time.sleep(1.05 - time.time() % 1)                                            # a catalogue run is named by its second
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", str(sample_setup["config"])]) == 0
    line_id = real_mix["ids"]["docB/p1/l01"]
    lines = tmp_path / "slanted.json"
    lines.write_text(json.dumps({"cards": [{"line": line_id, "card": "cut fix", "reason": "made-up: slanted"}]}),
                     encoding="utf-8")
    folder, record = _built(sample_setup, real_mix, capsys, lines=lines, name="s")
    card_id = f"named/{line_id}"
    assert record["cards"][card_id]["corners"] == SLANTED                          # the plant holds
    page = page_of(folder)
    page.button(card_id, "top: out").click()
    page.button(card_id, "Save cut").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    corners = save["fields"]["corners"]
    assert "box" not in save["fields"] and corners[2:] == SLANTED[2:]             # the bottom corners stay
    angle = lambda a, b: math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))     # noqa: E731
    assert abs(angle(corners[0], corners[1]) - angle(SLANTED[0], SLANTED[1])) < 0.2   # the frame keeps its angle
    assert corners[0][1] < SLANTED[0][1] and corners[1][1] < SLANTED[1][1]       # moved out, away from the line
    cat = _catalogue(sample_setup, real_mix, ("cuts", [(save["key"], "2026-01-08T12:00:00Z", save["fields"])]),
                     tmp_path)
    line = cat.lines[line_id]
    current = next(c for c in line["cuts"] if c["cut"] == line["current_cut"])
    assert line["current_cut"] == cuts.cut_id(corners) and current["outline"] == corners
    assert current["by"].startswith("ledger")
    page_bytes = (data / "pages" / "docB" / "p1.png").read_bytes()
    straight = Image.open(io.BytesIO(testset.labelled_picture(page_bytes, current["outline"], "T/2", None)))
    rectangle_height = max(p[1] for p in corners) - min(p[1] for p in corners)
    assert straight.height < rectangle_height                                     # straightened from its corners


def test_a_named_cut_fix_with_a_box_and_no_corners_is_not_applied(sample_setup, real_mix, tmp_path):
    """catalogue: Every piece of owner work is accounted for

    The box fallback of the cut fix stays for the earlier keys only: a named/… cut fix carrying a box and no corners is
    listed by name, never applied."""
    from conftest import cut_id
    from test_named_desk import _catalogue

    line_id = real_mix["ids"]["docB/p1/l01"]
    key = f"named/{line_id}"
    cat = _catalogue(sample_setup, real_mix, ("cuts", [
        (key, "2026-01-08T12:00:00Z", {"box": [22, 22, 620, 72], "on_cut": cut_id(layout_box("l01"))})]), tmp_path)
    assert cat.lines[line_id]["current_cut"] == cut_id(layout_box("l01"))
    [entry] = [x for x in cat.accounting["cut fix"]["not_applied"] if x["key"] == key]
    assert entry["why"] == "a cut fix without its four corners"


def test_save_cut_is_disabled_until_a_side_moves_and_a_save_says_what_happened(sample_setup, real_mix, capsys,
                                                                               page_of):
    """desk: One card per line, one mechanic per kind of card"""
    folder, _ = _built(sample_setup, real_mix, capsys)
    card_id = f"named/{real_mix['ids']['docB/p1/l01']}"
    page = page_of(folder)
    save = page.button(card_id, "Save cut")
    assert save.is_disabled()                                                    # an untouched box is never saved
    page.button(card_id, "bottom: in").click()
    assert save.is_enabled()
    page.button(card_id, "back to the cutter's box").click()
    assert save.is_disabled()
    page.button(card_id, "left: out").click()
    save.click()
    page.page.wait_for_function("window.__saves.length === 1")
    assert SAVED in page.card(card_id).inner_text()


# --- (3) the re-cut frozen test line: two pictures ----------------------------------------------------------------

def test_the_recut_frozen_lines_card_shows_the_old_picture_and_the_picture_from_the_owners_cut(sample_setup,
                                                                                                real_mix, capsys,
                                                                                                page_of):
    """desk: One card per line, one mechanic per kind of card"""
    from ghtr import testset

    folder, record = _built(sample_setup, real_mix, capsys)
    card = {c["line"]: c for c in record["cards"].values()}["docU/p1/o2"]
    assert [p["label"] for p in card["pictures"]] == ["the old fixed picture", "the picture from your cut"]
    page_bytes = (sample_setup["data_root"] / "pages" / "docU" / "p1.png").read_bytes()
    want = testset.labelled_picture(page_bytes, [10, 80, 500, 120], "T/2", None)  # the owner's saved cut (fixture)
    assert (folder / card["pictures"][1]["picture"]).read_bytes() == want
    page = page_of(folder)
    figures = page.card(card["id"]).locator("figure")
    assert figures.count() == 2
    assert [figures.nth(i).locator("figcaption").inner_text() for i in range(2)] == \
        ["the old fixed picture", "the picture from your cut"]
    assert all(figures.nth(i).locator("img").evaluate("e => e.naturalWidth > 0") for i in range(2))


# --- (4) candidate groups ---------------------------------------------------------------------------------------------

def test_a_group_shows_one_heading_with_the_old_picture_and_the_instruction_then_each_cards_line(
        sample_setup, real_mix, tmp_path, capsys, page_of):
    """desk: One card per line, one mechanic per kind of card"""
    from PIL import Image

    old = tmp_path / "old_desk_picture.png"
    Image.new("RGB", (300, 40), (210, 220, 230)).save(old)
    instruction = "made-up: the old desk showed this picture; which of these lines is it?"
    group = {"id": "g1", "title": "made-up old line 11", "old_picture": str(old), "instruction": instruction}
    ids = real_mix["ids"]
    cards = [{"line": ids["docV/p1/l01"], "card": "cut fix", "reason": "made-up", "group": group,
              "why": "the best match"},
             {"line": ids["docV/p1/l02"], "card": "cut fix", "reason": "made-up", "group": group, "why": "the second"},
             {"line": ids["docA/p1/l01"], "card": "cut fix", "reason": "made-up: outside any group"}]
    lines = tmp_path / "grouped.json"
    lines.write_text(json.dumps({"cards": cards}), encoding="utf-8")
    folder, record = _built(sample_setup, real_mix, capsys, lines=lines, name="g")
    copied = record["groups"]["g1"]["old_picture"]
    assert (folder / copied).read_bytes() == old.read_bytes()                    # copied into the folder
    page = page_of(folder)
    heading = page.page.locator('.group[data-group="g1"]')
    assert heading.count() == 1
    assert heading.locator("img").evaluate("e => e.naturalWidth > 0")
    assert page.page.locator("body").inner_text().count(instruction) == 1         # the instruction once
    for label, why in (("docV/p1/l01", "the best match"), ("docV/p1/l02", "the second")):
        assert why in page.card(f"named/{ids[label]}").inner_text()


@pytest.mark.parametrize("group_id", ["../escape", "a/b", "", ".hidden"])
def test_a_group_id_that_is_not_a_plain_name_is_refused(sample_setup, real_mix, capsys, tmp_path, group_id):
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    from PIL import Image

    old = tmp_path / "old.png"
    Image.new("RGB", (30, 10), (200, 200, 200)).save(old)
    group = {"id": group_id, "title": "made-up", "old_picture": str(old), "instruction": "made-up"}
    lines = tmp_path / "grouped.json"
    lines.write_text(json.dumps({"cards": [{"line": real_mix["ids"]["docV/p1/l01"], "card": "cut fix",
                                            "reason": "made-up", "group": group, "why": "made-up"}]}), encoding="utf-8")
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(lines), "--name", "bad",
                     "--config", str(sample_setup["config"]))
    assert code != 0 and "not a plain name" in out, out
    assert not (sample_setup["output_root"] / "desk-named" / "bad").exists()
    assert not (sample_setup["output_root"] / "escape").exists()

