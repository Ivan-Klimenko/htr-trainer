"""The real desk's faults (0.2.76 on the server, the coordinator's directive of 2026-12-12): handles on thin lines, the
illegible mark, the hints' name. The outlines are the real desk's page-pixel coordinates (no document ids)."""
import io
import json
import math

import pytest

from conftest import sample_setup  # noqa: F401
from test_desk_production import made_live  # noqa: F401
from test_full_desk_page import (live, _built, _cards, _cut_card, _hints, _page,  # noqa: F401
                                 _handle_point, _page_pixels_per_css_pixel)

DOUBT = chr(0x2047)

# The four outlines whose drags render refused (as the catalogue holds them: corners 1 and 2 from both the saved and the
# expected record, corner 0 from the saved one, corner 3 from the expected one): lines 60-156 page pixels tall, about
# 13 CSS pixels on the phone, under handles of radius 14. Then one stored turned 270 degrees (its list starts at the
# bottom-left corner) and a strongly leaning parallelogram.
OUTLINES = {
    "thin-a": [[166, 697], [1615, 684], [1616, 744], [167, 757]],
    "thin-b": [[178, 1386], [1589, 1382], [1589, 1454], [178, 1458]],
    "thin-c": [[213, 2682], [3720, 2711], [3719, 2866], [212, 2838]],
    "thin-d": [[104, 675], [1612, 731], [1610, 800], [101, 744]],
    "turned-270": [[167, 757], [166, 697], [1615, 684], [1616, 744]],
    "leaning": [[200, 600], [1500, 600], [1800, 700], [500, 700]],
}
HANDLES = ["0", "1", "2", "3", "top", "right", "bottom", "left"]


def _real_region(monkeypatch, outline):
    """Every cut fix's region is a blank page piece around `outline` (60 page pixels at the sides, 120 above and below;
    a wide one shown at half scale, as the real desk shrinks big regions), its box the outline in the stored order."""
    from PIL import Image

    from ghtr import desk

    def region(cfg, line, pages):
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        scale = 0.5 if max(xs) - min(xs) > 2500 else 1.0
        left, top, right, bottom = min(xs) - 60, min(ys) - 120, max(xs) + 60, max(ys) + 120
        out = io.BytesIO()
        Image.new("RGB", (round((right - left) * scale), round((bottom - top) * scale)), "white").save(out, "JPEG")
        return {"bytes": out.getvalue(), "frame": {"left": left, "top": top, "scale": scale},
                "corners": [list(p) for p in outline]}

    monkeypatch.setattr(desk, "cut_region", region)


def _sides(corners):
    """The sides' corner indices, worked out here (not the page's code): clockwise on the picture from the corner with
    the smallest x + y."""
    cx, cy = sum(p[0] for p in corners) / 4, sum(p[1] for p in corners) / 4
    round_ = sorted(range(4), key=lambda i: math.atan2(corners[i][1] - cy, corners[i][0] - cx))
    first = min(range(4), key=lambda j: corners[round_[j]][0] + corners[round_[j]][1])
    o = round_[first:] + round_[:first]
    return {"top": [o[0], o[1]], "right": [o[1], o[2]], "bottom": [o[2], o[3]], "left": [o[3], o[0]]}


def _moves(handle, corners):
    return [int(handle)] if handle.isdigit() else _sides(corners)[handle]


def _inward(page, card, handle):
    """A small drag towards the box's middle (CSS pixels), so no corner leaves the picture."""
    points = [_handle_point(page, card["id"], str(i)) for i in range(4)]
    mx, my = sum(p[0] for p in points) / 4, sum(p[1] for p in points) / 4
    x, y = _handle_point(page, card["id"], handle)
    dx = 0 if handle in ("top", "bottom") else (10 if mx > x else -10)
    dy = 0 if handle in ("left", "right") else (4 if my > y else -4)
    return x, y, dx, dy


def _save_and_read(page, card):
    sel = f'[data-card="{card["id"]}"]'
    before = page.evaluate("window.__saves.length")
    page.click(f'{sel} button[data-label="Save cut"]')
    page.wait_for_function("n => window.__saves.length > n", arg=before)
    return page.evaluate("window.__saves[window.__saves.length - 1]")["fields"]["corners"]


def _check(card, handle, saved, k, dx, dy):
    want = [list(p) for p in card["corners"]]
    for i in _moves(handle, card["corners"]):
        want[i] = [round(want[i][0] + dx * k), round(want[i][1] + dy * k)]
    off = [i for i in range(4) if abs(saved[i][0] - want[i][0]) > 1 or abs(saved[i][1] - want[i][1]) > 1]
    assert off == [], f"handle {handle}: saved {saved}, the drag gives {want} (corners {off} differ)"


@pytest.mark.parametrize("name", list(OUTLINES))
def test_each_handle_moves_its_own_corners_on_real_outlines(live, capsys, monkeypatch, name):
    """desk: A dragged handle moves exactly its own corners

    Every handle, pressed at its drawn centre and dragged by a mouse, moves exactly its own corners in the saved record,
    in the card's own order; the others stay as the card had them."""
    _real_region(monkeypatch, OUTLINES[name])
    folder = _built(live, capsys, name="r-" + name, variants=False)
    card = _cut_card(_cards(folder))
    assert card["corners"] == OUTLINES[name]
    sel = f'[data-card="{card["id"]}"]'
    with _page(folder) as page:
        k = _page_pixels_per_css_pixel(page, card)
        for handle in HANDLES:
            page.click(f'{sel} button[aria-label="Undo all moves"]')
            x, y, dx, dy = _inward(page, card, handle)
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + dx / 2, y + dy / 2)
            page.mouse.move(x + dx, y + dy)
            page.mouse.up()
            _check(card, handle, _save_and_read(page, card), k, dx, dy)


@pytest.mark.parametrize("name", list(OUTLINES))
def test_render_passes_the_real_outlines(live, capsys, monkeypatch, name):
    """desk: A dragged handle moves exactly its own corners

    render drags corner 0's handle at its centre and expects corner 0, and only it, to move: the same rule as the
    page's, on the real outlines (0.2.76: 20 problems on the thin ones)."""
    from ghtr import desk

    _real_region(monkeypatch, OUTLINES[name])
    folder = _built(live, capsys, name="r-" + name, variants=False)
    result = desk.render(folder)
    assert result["problems"] == [] and result["checked"]["dragged"] >= 1, result["problems"][:3]


def test_a_touch_drag_on_a_thin_line_moves_its_own_corner(live, capsys, monkeypatch):
    """desk: A dragged handle moves exactly its own corners

    By a finger (CDP touch events): the top-left and the bottom-left handles of a 13-pixel-tall line each move their
    own corner."""
    _real_region(monkeypatch, OUTLINES["thin-a"])
    folder = _built(live, capsys, name="r-touch", variants=False)
    card = _cut_card(_cards(folder))
    sel = f'[data-card="{card["id"]}"]'
    with _page(folder, touch=True) as page:
        k = _page_pixels_per_css_pixel(page, card)
        cdp = page.context.new_cdp_session(page)
        for handle in ("0", "3"):
            page.click(f'{sel} button[aria-label="Undo all moves"]')
            x, y, dx, dy = _inward(page, card, handle)
            for kind, points in (("touchStart", [{"x": x, "y": y}]),
                                 ("touchMove", [{"x": x + dx / 2, "y": y + dy / 2}]),
                                 ("touchMove", [{"x": x + dx, "y": y + dy}]), ("touchEnd", [])):
                cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})
            _check(card, handle, _save_and_read(page, card), k, dx, dy)


def test_the_doubt_button_types_the_mark(live, capsys):
    """desk: The illegible mark is ⁇, never a silent ??

    The card says how to mark a letter that cannot be read and its ⁇ button types the mark at the cursor. A message to
    Claude is the owner's words: saved as typed, never asked about. (What "??" in a reading does: the question-marks
    tests.)"""
    from ghtr import desk

    kinds = desk.load_kinds()
    typed = [k for k, v in kinds.items() if isinstance(v, dict) and "text" in (v.get("labels") or {})
             and any(b["writes"]["collection"] == "answers" for b in v.get("buttons", []))]   # a line's reading
    assert {"read", "testread"} <= set(typed)
    for kind in typed:
        ask = kinds[kind]["ask"]
        assert DOUBT in ask and "button" in ask, (kind, ask)
    folder = _built(live, capsys, variants=False)
    with _page(folder) as page:
        field = page.locator('[data-card] input[name="text"]').first
        card_id = field.evaluate("e => e.closest('[data-card]').dataset.card")
        sel = f'[data-card="{card_id}"]'
        assert DOUBT in page.inner_text(f"{sel} .ask")
        field.fill("ab")
        field.evaluate("e => e.setSelectionRange(1, 1)")                    # the cursor between a and b
        page.click(f'{sel} button[data-insert="{DOUBT}"]')
        assert field.input_value() == "a" + DOUBT + "b"
        message = page.locator('[data-card]:has(button[data-label="Send message"])').first
        assert message.locator(f'button[data-insert="{DOUBT}"]').count() == 0     # a message is not a reading
        message.locator('input[name="text"]').fill("why??")
        message.locator('button[data-label="Send message"]').click()
        page.wait_for_function("window.__saves.length === 1")
        assert page.evaluate("window.__saves[0]")["fields"]["text"] == "why??"   # the owner's words, as typed
        assert page.locator(".marks-ask").count() == 0


def _record(live, extra):
    """The hints record of h1 with `extra` fields (as reading.model_of writes them for a soup or a trained run)."""
    path = live["out"] / "desk-hints" / "h1" / "hints_record.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    path.chmod(0o644)
    path.write_text(json.dumps({**record, **extra}), encoding="utf-8")


def _hint_words(folder):
    data = _cards(folder)
    card = next(c for c in data["cards"] if c.get("role") == "answer" and (c.get("hint") or {}).get("text"))
    with _page(folder) as page:
        sel = f'[data-card="{card["id"]}"]'
        hint = page.inner_text(f"{sel} .hint")
        prefill = page.inner_text(f"{sel} .prefill") if card.get("prefill") else ""
    return hint, prefill


def test_the_hint_names_the_soup_and_its_members(live, capsys):
    """desk: The hint names the hints' own model in plain words

    A soup's hints name the soup and its members, with their card when all share one (read from the members' training
    results), never the base model."""
    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    members = [f"p-s{i}" for i in range(1, 11)]
    for run in members:
        folder = live["out"] / "train" / run
        folder.mkdir(parents=True)
        (folder / "result.json").write_text(json.dumps({"card": "P"}), encoding="utf-8")
    _record(live, {"model": "base-model-name", "card": None, "train_run": "/runs/soups/soup-P-10",
                   "soup": {"name": "soup-P-10", "members": members, "view_from": "its members"}})
    hint, prefill = _hint_words(_built(live, capsys, variants=False))
    words = "soup-P-10 (average of 10 card P models)"
    assert f"hint by {words}" in hint and "base-model-name" not in hint, hint
    assert not prefill or words in prefill, prefill


def test_the_hint_names_a_training_run_and_its_card(live, capsys):
    """desk: The hint names the hints' own model in plain words

    A trained run's hints name the run and its card; a soup whose members cannot be found names how many it averages."""
    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    _record(live, {"model": "base-model-name", "card": "P", "train_run": "/runs/train/p-s1"})
    hint, _ = _hint_words(_built(live, capsys, name="d-run", variants=False))
    assert "hint by p-s1 (a card P model)" in hint, hint
    _record(live, {"card": None, "soup": {"name": "soup-X", "members": ["gone-1", "gone-2"]}})
    hint, _ = _hint_words(_built(live, capsys, name="d-soup", variants=False))
    assert "hint by soup-X (average of 2 models)" in hint, hint


def test_a_member_result_that_is_not_a_record_names_no_card(tmp_path):
    """desk: The hint names the hints' own model in plain words

    Second reader (2), finding 5: a member's result.json that is a list, or names no card as text, falls back softly
    to "average of N models" (never an AttributeError)."""
    from types import SimpleNamespace

    from ghtr import desk_production

    for run, body in (("m-list", []), ("m-number", {"card": 5}), ("m-card", {"card": "P"})):
        (tmp_path / "train" / run).mkdir(parents=True)
        (tmp_path / "train" / run / "result.json").write_text(json.dumps(body), encoding="utf-8")
    cfg = SimpleNamespace(output_root=tmp_path)
    record = {"model_sha256": "f" * 64, "soup": {"name": "soup-Y", "members": ["m-list", "m-number", "m-card"]}}
    assert desk_production.model_words(cfg, record, "h") == "soup-Y (average of 3 models)"


def test_the_catalogue_reads_owner_text_in_nfc_and_says_so():
    """desk: The owner's text is saved and read in NFC only

    Second reader (2), finding 3: an owner text saved decomposed (by any client) is read composed, NFC only, and the
    entry says it was normalised; a compatibility character and the Georgian letter U+10FC stay as saved (never
    NFKC)."""
    from ghtr import texts

    saved = "e" + chr(0x301) + chr(0xFB01) + chr(0x10FC)
    answer = {"kind": "answer", "n": 1, "utc": "2026-12-12T09:00:00.000Z", "fields": {"cut": "kaaaa", "text": saved}}
    line = {"label": "l01", "cuts": [{"cut": "kaaaa"}], "current_cut": "kaaaa", "saves": [answer]}
    conflicts = []
    texts.resolve_texts(line, conflicts, fix_cuts={})
    assert conflicts == [] and line["text"] == chr(0xE9) + chr(0xFB01) + chr(0x10FC)
    assert line["texts"][0]["normalised"] == texts.NFC_NOTE and "NFC" in texts.NFC_NOTE
    plain = dict(answer, fields={"cut": "kaaaa", "text": "already composed"})
    assert "normalised" not in texts.text_entries({"saves": [plain]}, fix_cuts={})[0]
