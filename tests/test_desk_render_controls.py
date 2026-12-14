"""Release 39 fix: render checks every control (2026-12-14). The second reader of 9d4dcf1: only the pressed button was
checked for clickability. An overlay over a cut fix's picture (its handles unreachable), a second candidate or
"Neither is right" hidden, "No text on this picture" hidden on a read card walked in the page: render said nothing. A
save over 5 s was only listed; a render with no outward drag said nothing."""
import json

from PIL import Image

from test_desk_production import made_live  # noqa: F401
from test_desk_render_gate import _style
from test_desk_render_real import SLOW_STORE, _many_cut_cards, _many_read_cards, _page_data, _put_page_data
from test_full_desk_page import _built, live  # noqa: F401

TITLE = "Render saves every card by its own button, the pointer on every card shape"


def _sel(card_id):
    return f"[data-card={json.dumps(card_id)}]"


def test_known_bad_every_control_of_every_card_is_checked(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad, each on a card outside the pointer sample, none of them pressed by render: an overlay over a cut fix's
    picture (its corner handles unreachable), a corner a picture's height off its picture (its handle shows nowhere), a cut fix's step button hidden, a second candidate's pick hidden,
    "Neither is right" hidden, "No text on this picture" hidden on a read card walked in the page, the ⁇ button at
    opacity 0.05, "Use proposed" hidden, testread's "Old style" hidden. Render names each card and control."""
    from ghtr import desk

    folder = _built(live, capsys)
    _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE + 2)
    _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE + 2, "choice")
    data = _many_cut_cards(folder, desk.RENDER_PER_SHAPE + 3)
    cuts = [c["id"] for c in data["cards"] if c["kind"] == "cutfix" and "-copy" in c["id"]]
    choices = [c for c in data["cards"] if c["kind"] == "choice" and "-copy" in c["id"]]
    reads = [c for c in data["cards"] if c.get("task") == "read" and c["status"] == "open"]
    plan = desk.walk_plan(reads, data["kinds"])
    in_page = [s["card"] for s in plan if not s["pointer"] and s["label"] == "Save text"]
    testread = next(c["id"] for c in data["cards"] if c["kind"] == "testread")
    proposed = in_page[0]
    off = next(c for c in data["cards"] if c["id"] == cuts[-3])
    with Image.open(folder / off["region"]) as region:
        height = region.size[1]
    off["corners"][1][1] = off["frame"]["top"] + 2 * height / off["frame"]["scale"]   # a picture's height below it
    for c in data["cards"]:
        if c["id"] == proposed:
            c["langcheck"] = {"flagged": [], "words": 1, "others_known": False, "proposed": "abc", "meaning": "m",
                              "by": "Claude"}
    _put_page_data(folder, data)
    second = choices[-1]["candidates"][1]["name"]
    _style(folder, f'{_sel(cuts[-1])} .cutbox{{position:relative}}'
                   f'{_sel(cuts[-1])} .cutbox::after{{content:"";position:absolute;inset:0;z-index:9}}'
                   f'{_sel(cuts[-2])} button[aria-label^="Top"]{{display:none}}'
                   f'{_sel(choices[-1]["id"])} button[data-choice={json.dumps(second)}]{{display:none}}'
                   f'{_sel(choices[-2]["id"])} button[data-label="Neither is right"]{{display:none}}'
                   f'{_sel(in_page[-1])} button[data-label="No text on this picture"]{{display:none}}'
                   f'{_sel(in_page[-2])} button[data-insert]{{opacity:0.05}}'
                   f'{_sel(proposed)} button[data-label="Use proposed"]{{display:none}}'
                   f'{_sel(testread)} button[data-label="Old style"]{{display:none}}')
    problems = desk.render(folder)["problems"]

    def named(card_id, what, why):
        return any(p.startswith(f"{card_id}: the {what}") and "not clickable" in p and why in p for p in problems)

    assert named(cuts[-1], "corner handle 0", "covered"), problems[:10]
    assert named(cuts[-2], "Top", "hidden"), problems[:10]
    assert named(cuts[-3], "corner handle 1", "off its picture"), problems[:10]
    assert named(choices[-1]["id"], f"pick button for {second}", "hidden"), problems[:10]
    assert named(choices[-2]["id"], "Neither is right button", "hidden"), problems[:10]
    assert named(in_page[-1], "No text on this picture button", "hidden"), problems[:10]
    assert named(in_page[-2], "⁇ button", "opacity"), problems[:10]
    assert named(proposed, "Use proposed button", "hidden"), problems[:10]
    assert named(testread, "Old style button", "hidden"), problems[:10]


def test_known_bad_a_control_gone_and_a_hidden_edit_on_the_done_side(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a variant card whose second pick button is gone from the page (a page script removes it), and a done
    card whose Edit is hidden on the Done side: each named."""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE + 2, "choice")
    choice = [c for c in data["cards"] if c["kind"] == "choice" and "-copy" in c["id"]][-1]
    second = choice["candidates"][1]["name"]
    done = next(c["id"] for c in data["cards"] if c.get("task") and c["status"] == "done")
    _style(folder, f'{_sel(done)} .done-view button[data-label="Edit"]{{display:none}}')
    page = folder / "index.html"
    drop = f"""<script>new MutationObserver(() => document.querySelectorAll(
  '[data-card="{choice['id']}"] button[data-choice="{second}"]').forEach((b) => b.remove()))
  .observe(document.documentElement, {{ childList: true, subtree: true }});</script>"""
    page.write_text(page.read_text(encoding="utf-8").replace('<script src="desk.js"></script>',
                                                             drop + '<script src="desk.js"></script>', 1),
                    encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert f"{choice['id']}: no pick button for {second} on the card" in problems, problems[:10]
    assert any(p.startswith(f"{done}: the Edit button is not clickable (hidden") and "Done side" in p
               for p in problems), problems[:10]


def test_known_bad_a_save_over_five_seconds_is_a_problem(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a store that keeps its first document save after 7 s (on each page render opens). It reaches the
    store, and render names it as a problem (a save over 5 s), besides listing it in render.json."""
    from ghtr import desk

    folder = _built(live, capsys)
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace('<script src="store.js"></script>', SLOW_STORE, 1),
                    encoding="utf-8")
    result = desk.render(folder)
    slow = [p for p in result["problems"] if "over 5 s" in p]
    assert slow and all(p.startswith("script/") and "took" in p for p in slow), result["problems"][:5]   # one a page
    assert len(slow) == len(result["saves"]["over 5 s"])


def test_known_bad_no_outward_drag_is_a_problem(live, capsys, monkeypatch):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: no room for the outward drag on any card (OUTWARD larger than the window). With cut fixes on page
    regions, a render that made no outward drag says so."""
    from ghtr import desk

    monkeypatch.setattr(desk, "OUTWARD", 100000)
    folder = _built(live, capsys)
    result = desk.render(folder)
    assert result["checked"]["outward drags"] == 0
    assert any("no outward drag" in p for p in result["problems"]), result["problems"][:5]
