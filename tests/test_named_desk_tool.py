"""The desk for named lines as a tool for the owner (2026-12-02; tests first; browser group, as the desk's render tests).

(1) A cut is edited by buttons, as on the old desk: for each side "<side>: out" and "<side>: in" move that side by a
step of a quarter of the box's height (in the page's pixels, Math.round(height / 4)), the red box redrawn at once;
"back to the cutter's box" restores it; the numbers are not shown. (2) "Save cut" stays disabled until a side has moved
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

TOOL = pytest.mark.xfail(strict=True, reason="tests-first: the named desk as a tool for the owner (2026-12-02)")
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

@TOOL
def test_a_side_moves_by_a_quarter_of_the_boxs_height_and_back_restores_the_cutters_box(sample_setup, real_mix,
                                                                                        capsys, page_of):
    """desk: One card per line, one mechanic per kind of card"""
    folder, _ = _built(sample_setup, real_mix, capsys)
    card_id = f"named/{real_mix['ids']['docA/p1/l01']}"
    page = page_of(folder)
    x0, y0, x1, y1 = layout_box("l01")
    step = math.floor((y1 - y0) / 4 + 0.5)                                       # Math.round(height / 4)
    box = page.card(card_id).locator(".box")
    before = box.evaluate("e => e.style.top")
    page.button(card_id, "top: out").click()
    assert box.evaluate("e => e.style.top") != before                            # redrawn at once
    page.button(card_id, "Save cut").click()
    page.page.wait_for_function("window.__saves.length === 1")
    [save] = page.saves()
    assert (save["collection"], save["fields"]["box"]) == ("cuts", [x0, y0 - step, x1, y1])
    page.button(card_id, "back to the cutter's box").click()
    assert box.evaluate("e => e.style.top") == before
    for side in ("top", "bottom", "left", "right"):
        for way in ("out", "in"):
            assert page.button(card_id, f"{side}: {way}").count() == 1
    assert not page.card(card_id).locator("input[name=box]:visible").count()     # the numbers are not shown


@TOOL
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

@TOOL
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

@TOOL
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
