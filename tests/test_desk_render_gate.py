"""Release 39 fix: render gate keeps every card clickable (2026-12-14). The second reader of 0a77c6e: on cut cards
outside the pointer sample a hidden, pointer-events:none or covered Save button left render with no problem; the walk's
pointer steps went to the first 3 steps of a task, not to each shape; shapes missed thin, near-edge and held cards; a
batch of missed saves ran on; counts were not checked against the sample."""
import json

from test_desk_production import made_live  # noqa: F401
from test_desk_render_real import _many_cut_cards, _many_read_cards, _page_data, _put_page_data
from test_full_desk_page import _built, live  # noqa: F401

TITLE = "Render saves every card by its own button, the pointer on every card shape"


def _style(folder, css):
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace("</style></head>", css + "</style></head>", 1),
                    encoding="utf-8")


def test_known_bad_unclickable_buttons_outside_the_sample_are_named(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: on cut cards past the first RENDER_PER_SHAPE of their shape, a Save cut button hidden, made
    pointer-events:none, or covered by another element; a read card's Save text hidden on a step walked in the page;
    the Save cut of the shape's first card (by the pointer) hidden. Render names each card: the owner could not press
    that button."""
    from ghtr import desk

    folder = _built(live, capsys)
    _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE + 1)
    data = _many_cut_cards(folder, desk.RENDER_PER_SHAPE + 3)
    copies = [c["id"] for c in data["cards"] if "-copy" in c["id"] and c["kind"] == "cutfix"][-3:]
    base = copies[0].rsplit("-copy", 1)[0]                              # the first of the shape: by the pointer
    read = [c for c in data["cards"] if c.get("task") == "read" and c["status"] == "open"]
    last_read = [s for s in desk.walk_plan(read, data["kinds"]) if not s["pointer"] and s["label"] == "Save text"][-1][
        "card"]                                                          # a step walked in the page
    sel = lambda i: f'[data-card={json.dumps(i)}]'                                       # noqa: E731
    _style(folder, f'{sel(copies[0])} button[data-label="Save cut"]{{display:none}}'
                   f'{sel(copies[1])} button[data-label="Save cut"]{{pointer-events:none}}'
                   f'{sel(copies[2])} .act{{position:relative}}'
                   f'{sel(copies[2])} .act::after{{content:"";position:absolute;inset:0;z-index:9}}'
                   f'{sel(last_read)} button[data-label="Save text"]{{display:none}}'
                   f'{sel(base)} button[data-label="Save cut"]{{visibility:hidden}}')
    problems = desk.render(folder)["problems"]
    for card_id, why in zip(copies, ("hidden", "pointer-events none", "covered")):
        assert any(p.startswith(f"{card_id}: ") and "not clickable" in p and why in p for p in problems), \
            (card_id, why, problems[:8])
    assert any(last_read in p and "not clickable" in p for p in problems), problems[:8]
    assert any(p.startswith(f"{base}: the Save cut button is not clickable (hidden") for p in problems), problems[:8]


def test_every_walk_shape_gets_pointer_steps(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    The walk's pointer steps go to the first RENDER_PER_SHAPE cards of each shape within a task (kind, section, a
    prefill or none, a language check or none, a region, candidates, pictures), not to the task's first steps; the
    counts of the pointer drags, taps, documents and walk steps equal the sample, shape by shape."""
    from ghtr import desk

    folder = _built(live, capsys)
    result = desk.render(folder)
    assert not result["problems"], result["problems"][:5]
    data = _page_data(folder)
    cards = [c for c in data["cards"] if "part" in c]
    shapes, by_pointer = result["checked"]["walk shapes"], result["checked"]["walked by pointer"]
    every = desk.RENDER_PER_SHAPE
    for task in {c["task"] for c in cards if c.get("task") and c["status"] == "open" and c["task"] != "messages"}:
        open_ = [c for c in cards if c.get("task") == task and c["status"] == "open"]
        report = shapes[task]                                          # {shape and button: [by pointer, steps]}
        assert sum(n for _, n in report.values()) == len(open_), task
        assert all(p == min(n, every) for p, n in report.values()), (task, report)
        assert by_pointer[task] == sum(p for p, _ in report.values()), task
        steps = {k.rsplit(desk.SHAPE_JOIN, 1)[0] for k, (p, _) in report.items() if p}
        assert {desk.shape_key(desk.walk_shape(c)) for c in open_} <= steps, (task, report)   # each shape by pointer
        reads = {}
        for c in open_:
            if c["kind"] == "read":
                reads[desk.walk_shape(c)] = reads.get(desk.walk_shape(c), 0) + 1
        if any(n > 1 for n in reads.values()):                         # the other finishing button, by the pointer
            assert any(k.endswith("No text on this picture") and p for k, (p, _) in report.items()), report
    assert result["checked"]["walk shapes"] and "first steps" not in result["checked"]

    def per_shape(kind, shape):
        counts = {}
        for c in cards:
            if c["kind"] == kind and (kind != "cutfix" or c.get("region")):
                key = shape(c)
                counts[key] = counts.get(key, 0) + 1
        return sum(min(n, desk.RENDER_PER_SHAPE) for n in counts.values())

    assert result["checked"]["tapped"] == per_shape("choice", desk.choice_shape)
    assert result["checked"]["documents by pointer"] == per_shape("document", desk.document_shape)
    drags = result["checked"]["drag shapes"]                           # {shape: [dragged, cards]}
    assert result["checked"]["dragged"] == sum(p for p, _ in drags.values())
    assert all(p == min(n, desk.RENDER_PER_SHAPE) for p, n in drags.values())
    assert sum(n for _, n in drags.values()) == sum(1 for c in cards if c["kind"] == "cutfix" and c.get("region"))


def test_card_shapes_tell_thin_edge_held_and_language_check_apart():
    """desk: Render saves every card by its own button, the pointer on every card shape

    A cut fix's shape tells a thin box (under two handles tall as shown), a first corner near its picture's edge and
    a card with a line picture; a variant card's tells its language check and section; a document card's tells 0, 1,
    2, 3+ pictures and a held document."""
    from ghtr import desk

    frame = {"left": 0, "top": 0, "scale": 1.0}
    geometry = {"natural": [1000, 400], "content": [0, 0, 250, 100]}          # 4 picture pixels a CSS pixel
    def cut(corners, **more):                                                  # noqa: E306
        return {"id": "c", "status": "open", "corners": corners, "frame": frame, **more}
    level = cut([[100, 100], [900, 100], [900, 300], [100, 300]])
    thin = cut([[100, 100], [900, 100], [900, 140], [100, 140]])
    edge = cut([[20, 100], [900, 100], [900, 300], [20, 300]])                # 5 CSS pixels from the left edge
    pictured = cut(level["corners"], picture={"sheet": "s"})
    keys = [desk.cut_shape(c, geometry) for c in (level, thin, edge, pictured)]
    assert len(set(keys)) == 4
    choice = {"status": "open", "candidates": [{"name": "1"}, {"name": "2"}], "section": "Training lines"}
    assert len({desk.choice_shape(choice), desk.choice_shape({**choice, "langcheck": {"flagged": []}}),
                desk.choice_shape({**choice, "section": "Modern test"})}) == 3
    doc = {"status": "open", "section": "Documents"}
    keys = [desk.document_shape({**doc, "pictures": [{}] * n}) for n in range(5)]
    assert len(set(keys)) == 4 and keys[3] == keys[4]
    assert desk.document_shape({**doc, "pictures": [], "section": desk.HELD}) != keys[0]


def test_known_bad_a_batch_of_missed_saves_stops_and_slow_saves_are_listed(live, capsys, monkeypatch):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a store that never keeps a cut fix's save. The batch stops after 3 missed saves and says so; every
    save's latency is recorded, and a save over 5 s is listed in render.json."""
    from ghtr import desk

    monkeypatch.setattr(desk, "SAVE_WAIT_MS", 1500)
    folder = _built(live, capsys)
    _many_cut_cards(folder, 2 * desk.RENDER_PER_SHAPE)
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace('<script src="store.js"></script>', """<script>
(() => { const s = window.deskStore; if (!s) return; const log = s.log;
  s.log = (r) => String(r.key).startsWith("cutfix/") ? new Promise(() => {}) : log(r); })();</script>
<script src="store.js"></script>""", 1), encoding="utf-8")
    result = desk.render(folder)
    stopped = [p for p in result["problems"] if "stopped after 3 missed saves" in p]
    assert len(stopped) == 1, result["problems"][:8]
    assert sum("never reached the store" in p for p in result["problems"]) >= 3
    assert result["saves"]["count"] > 0 and "slowest" in result["saves"]


def test_a_save_over_five_seconds_is_listed(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    A save that took 7 s reaches the store (not "never reached") and is listed among the slow saves."""
    from ghtr import desk

    from test_desk_render_real import SLOW_STORE

    folder = _built(live, capsys)
    page = folder / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace('<script src="store.js"></script>', SLOW_STORE, 1),
                    encoding="utf-8")
    result = desk.render(folder)
    assert not [p for p in result["problems"] if "never reached" in p], result["problems"][:5]
    slow = result["saves"]["over 5 s"]
    assert slow and all(s["key"].startswith("script/") and s["seconds"] > 5 for s in slow), slow
    assert json.loads((folder / "render.json").read_text(encoding="utf-8"))["saves"]["over 5 s"] == slow


def test_known_bad_a_page_that_lets_a_corner_off_its_picture(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a page whose box no longer holds a corner on its picture. Render's one outward drag past the picture's
    edge (on the first drag of the render) saves the corner off the picture: named. The handle is measured again after
    each pointer drag against the saved corner."""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    held = "return [Math.min(Math.max(p[0], f.left), right), Math.min(Math.max(p[1], f.top), bottom)];"
    assert script.count(held) == 1
    (folder / "desk.js").write_text(script.replace(held, "return p;"), encoding="utf-8")
    result = desk.render(folder)
    assert any("outward drag" in p for p in result["problems"]), result["problems"][:5]
    assert result["checked"]["outward drags"] == 1


def test_known_bad_a_document_picture_of_another_line_or_sheet(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a document card whose second picture box is another line's box, and one whose frame shows another
    sheet: named on every document card (not only the pixel sample)."""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _page_data(folder)
    docs = [c for c in data["cards"] if c["kind"] == "document" and len(c.get("pictures") or []) >= 1]
    others = [c["picture"] for c in data["cards"] if isinstance(c.get("picture"), dict)]
    first = docs[0]
    wrong = next(b for b in others if b != first["pictures"][0])
    first["pictures"][0] = dict(wrong)
    _put_page_data(folder, data)
    problems = desk.render(folder)["problems"]
    assert any(p.startswith(f"{first['id']}: document picture 1") and "line" in p for p in problems), problems[:5]


def test_known_bad_a_variant_card_with_no_candidate_button_in_the_walk(live, capsys):
    """desk: Render saves every card by its own button, the pointer on every card shape

    Known-bad: a variant card whose pick buttons are hidden, and two whose pick buttons are gone from the page (one
    walked in the page, one by the pointer): the walk names each (not clickable; no pick button), none is passed over
    as skipped."""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _many_read_cards(folder, 2 * desk.RENDER_PER_SHAPE + 2, "choice")
    plan = desk.walk_plan([c for c in data["cards"] if c.get("task") == "choice" and c["status"] == "open"],
                          data["kinds"])
    hidden, gone = [s["card"] for s in plan if not s["pointer"]][-2:]          # steps walked in the page
    by_pointer = [s["card"] for s in plan if s["pointer"]][-1]
    _style(folder, f'[data-card={json.dumps(hidden)}] button[data-choice]{{display:none}}')
    page = folder / "index.html"
    drop = f"""<script>new MutationObserver(() => document.querySelectorAll(
  '[data-card="{gone}"] button[data-choice], [data-card="{by_pointer}"] button[data-choice]').forEach((b) => b.remove()))
  .observe(document.documentElement, {{ childList: true, subtree: true }});</script>"""
    page.write_text(page.read_text(encoding="utf-8").replace('<script src="desk.js"></script>',
                                                             drop + '<script src="desk.js"></script>', 1),
                    encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(hidden in p and "not clickable" in p and "in the walk" in p for p in problems), problems[:8]
    for card_id in (gone, by_pointer):
        assert f"{card_id}: the variant card shows no pick button in the walk" in problems, problems[:8]
    assert not any(p.startswith("task choice") and "skipped" in p for p in problems)
