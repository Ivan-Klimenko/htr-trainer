"""The full desk page (change full-desk-page, release 36, 2026-12-12; the directive relayed by the coordinator on the
owner's words of 2026-12-11: "adjusting labels and boxes, generating the hints, checking the data or picking the right
variant. It is the main page for working with data for me").

Every card asks in plain words, with a label on every field and the words of what each button writes beside it, and
shows its place (section → group → chip N as of vN). The hint stands beside the picture with its model ("hint by
<model>") or "being refreshed". The cut fix is a box drawn over the line's page region, dragged by its corners and
edges with mouse or touch; "Save cut" writes cuts / cutfix/<doc>/<page>/<line> / {corners, on_cut}, four corners in
whole page pixels that the catalogue's cut fix reader takes as they are. `ghtr desk build --variants H2` adds a choice
card where a second hints set reads a line not yet read differently: the readings side by side, one tap picks, the save
names the choice. Open cards come first, then done ones, with tallies at the top; a card saved on the page moves to
done and shows what was saved. The page is one column at phone width, light and dark. `desk render` drags every cut
fix's box and taps every variant with a recording store and checks each save. `ghtr desk screenshots D --out FOLDER`
takes phone-width pictures of the top and of one card of each kind.
"""
import json
from contextlib import contextmanager
from datetime import datetime, timezone

import pytest

from test_desk_production import _desk, made_live  # noqa: F401  (the sample, by command, with a planted model)

CAPTURE = """window.__saves = [];
window.deskStore = {
  log: async (s) => { window.__saves.push(JSON.parse(JSON.stringify(s))); },
  current: async (s) => {},
};"""
PHONE = {"width": 390, "height": 844}
STALE_FROM, STALE_TO = "cut.now.map(", "card.corners.map("                 # the box saves the corners it was built with
NO_CHOICE_FROM, NO_CHOICE_TO = "choice: (card, ctx) => ctx.choice,", "choice: (card, ctx) => undefined,"
NO_LABEL_FROM, NO_LABEL_TO = "row.appendChild(labelNode);", ""


@pytest.fixture
def live(sample_setup, tmp_path, monkeypatch):
    """The production desk's sample with the first export only and a round of the lines with no owner save: reading
    cards that are open (not yet read), beside the saved ones."""
    made = made_live(sample_setup, tmp_path, monkeypatch, ("export_1.json",))
    off = sorted(x["id"] for x in made["catalogue"].lines.values()
                 if not x["saves"] and x["role"] in ("training", "validation"))
    assert off, "the sample has lines with no owner save"
    made["round"] = tmp_path / "round.json"
    made["round"].write_text(json.dumps({"cards": [{"line": i, "reason": "made-up: a round to read"} for i in off]}),
                             encoding="utf-8")
    return made


def _hints(live, capsys, name, text, sha):
    if (live["out"] / "desk-hints" / name).exists():
        return
    saved = live["model"].text, live["model"].sha
    live["model"].text, live["model"].sha = text, sha
    try:
        code, out = _desk(live, capsys, "hints", "--train", "planted", "--name", name, "--round", str(live["round"]))
        assert code == 0, out
    finally:
        live["model"].text, live["model"].sha = saved


def _built(live, capsys, name="d1", variants=True):
    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    extra = []
    if variants:
        _hints(live, capsys, "h2", "another reading", "e" * 64)
        extra = ["--variants", "h2"]
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", name, "--round", str(live["round"]), *extra)
    assert code == 0, out
    return live["out"] / "desk" / name


def _cards(folder):
    from ghtr.desk import _page_data_text

    return json.loads(_page_data_text(folder))


@contextmanager
def _page(folder, scheme="light", touch=False, init=CAPTURE):
    from ghtr import desk

    with desk.playwright_session() as p:
        b = desk.browser(p)
        context = b.new_context(viewport=PHONE, color_scheme=scheme, has_touch=touch)
        page = context.new_page()
        if init:
            page.add_init_script(init)
        page.goto((folder / "index.html").resolve().as_uri() + "#view=all")   # the whole desk as one list (release 37)
        page.wait_for_function("window.__deskReady === true")
        try:
            yield page
        finally:
            b.close()


def _handle_point(page, card_id, handle):
    node = page.locator(f'[data-card="{card_id}"] [data-handle="{handle}"]')
    node.scroll_into_view_if_needed()
    box = node.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


HANDLE_AT = """([sel, x, y]) => { const r = document.querySelector(sel).getBoundingClientRect();
  return Math.abs(r.left + r.width / 2 - x) <= 1 && Math.abs(r.top + r.height / 2 - y) <= 1; }"""


def _dragged_to(page, card_id, handle, x, y):
    """Wait on the page's real state, not on time: the drawn handle's centre is where the pointer let go (1 px).
    Every drag ends here, so a lost drag fails as "the handle never got there", never as a missing save later."""
    page.wait_for_function(HANDLE_AT, arg=[f'[data-card="{card_id}"] [data-handle="{handle}"]', x, y])


def _mouse_drag(page, card_id, handle, dx, dy):
    x, y = _handle_point(page, card_id, handle)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y + dy / 2)
    page.mouse.move(x + dx, y + dy)
    page.mouse.up()
    _dragged_to(page, card_id, handle, x + dx, y + dy)


def _touch_drag(page, card_id, handle, dx, dy):
    x, y = _handle_point(page, card_id, handle)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx / 2, "y": y + dy / 2}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [{"x": x + dx, "y": y + dy}]})
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
    _dragged_to(page, card_id, handle, x + dx, y + dy)


CONTENT = """e => { const r = e.getBoundingClientRect(), cs = getComputedStyle(e);
  const bl = parseFloat(cs.borderLeftWidth), bt = parseFloat(cs.borderTopWidth);
  return [e.naturalWidth, r.left + bl, r.top + bt, r.width - bl - parseFloat(cs.borderRightWidth),
          r.height - bt - parseFloat(cs.borderBottomWidth)]; }"""


def _content(page, card):
    """The region picture's natural width and its content box on the screen (borders taken off): [natural, left, top,
    width, height]."""
    return page.eval_on_selector(f'[data-card="{card["id"]}"] img.region', CONTENT)


def _page_pixels_per_css_pixel(page, card):
    natural, _, _, shown, _ = _content(page, card)
    return natural / shown / card["frame"]["scale"]


def _catalogue_corners(live, card, catalogue=None):
    """The corners of the line's current outline in the catalogue (cuts.corners), never the build's own value."""
    from ghtr.cuts import corners

    line = (catalogue or live["catalogue"]).lines[card["line_id"]]
    return corners(next(c["outline"] for c in line["cuts"] if c["cut"] == line["current_cut"]))


def _drawn_right(page, card, base):
    """The drag layer lies on the picture's content box, and handle 0's centre is where the page puts the line's first
    corner: content + (corner - frame) * scale / picture pixels per CSS pixel, within 1 px."""
    natural, left, top, width, height = _content(page, card)
    sel = f'[data-card="{card["id"]}"]'
    layer = page.eval_on_selector(f"{sel} svg.drag", "e => { const r = e.getBoundingClientRect(); "
                                                     "return [r.left, r.top, r.width, r.height]; }")
    assert all(abs(a - b) <= 0.5 for a, b in zip(layer, [left, top, width, height])), (layer, [left, top, width, height])
    h = page.eval_on_selector(f'{sel} [data-handle="0"]', "e => { const r = e.getBoundingClientRect(); "
                                                          "return [r.left + r.width / 2, r.top + r.height / 2]; }")
    per_css = natural / width
    f = card["frame"]
    want = [left + (base[0][0] - f["left"]) * f["scale"] / per_css, top + (base[0][1] - f["top"]) * f["scale"] / per_css]
    assert abs(h[0] - want[0]) <= 1 and abs(h[1] - want[1]) <= 1, (h, want)


def _expected(base, k, moves):
    """The catalogue's corners after moving each named corner by (dx, dy) CSS pixels, in whole page pixels."""
    out = [list(p) for p in base]
    for i, (dx, dy) in moves.items():
        out[i] = [out[i][0] + dx * k, out[i][1] + dy * k]
    return [[round(x), round(y)] for x, y in out]


def _close(a, b, tolerance=1):
    return all(abs(p[0] - q[0]) <= tolerance and abs(p[1] - q[1]) <= tolerance for p, q in zip(a, b))


def _synced(live, export):
    """The export's saves in the ledger and a new catalogue build over them (the desk reads saves through it)."""
    import time

    from ghtr import ledger
    from ghtr.cli import main

    from conftest import stamp_for

    home = live["records"] / "ledger"
    added = ledger.sync(home, export)
    time.sleep(1.1)                                   # a catalogue build is named by its second
    stamp = stamp_for(home, live["data"] / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", live["config"]]) == 0
    return added


def _cut_card(data):
    return next(c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region"))


# --- Every card asks in plain words, with labelled fields ---------------------------------------------------------------

def test_every_kind_has_its_question_field_labels_and_button_words():
    """desk: Every card asks in plain words, with a label on every field"""
    from ghtr import desk

    kinds = desk.load_kinds()
    assert set(kinds) == set(desk.DATA_KINDS)                     # pick the variant is a kind of its own (choice)
    for name, kind in kinds.items():
        assert kind["ask"].strip(), name
        for button in kind["buttons"]:
            assert button["says"].strip(), (name, button["label"])
            for field in button["writes"]["fields"]:
                if field in desk.TYPED_FIELDS:
                    assert kind["labels"][field].strip(), (name, field)
    desk.check_kinds(kinds)
    for planted, words in (("ask", "has no question"), ("says", "has no plain words"), ("labels", "has no label")):
        bad = json.loads(json.dumps(kinds))
        if planted == "ask":
            del bad["read"]["ask"]
        elif planted == "says":
            del bad["read"]["buttons"][0]["says"]
        else:
            del bad["read"]["labels"]["text"]
        with pytest.raises(desk.DeskError, match=words):
            desk.check_kinds(bad)


def test_the_page_labels_every_field_and_says_what_each_button_writes(live, capsys):
    """desk: Every card asks in plain words, with a label on every field"""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _cards(folder)
    result = desk.render(folder)
    assert result["problems"] == []
    kinds = desk.load_kinds()
    with _page(folder) as page:
        for kind in {c["kind"] for c in data["cards"]}:
            card = next(c for c in data["cards"] if c["kind"] == kind)
            sel = f'[data-card="{card["id"]}"]'
            assert page.inner_text(f"{sel} .ask") == kinds[kind]["ask"]
            fields = page.eval_on_selector_all(
                f"{sel} input, {sel} textarea",
                "els => els.map(e => { const l = e.id && document.querySelector('label[for=\"' + e.id + '\"]');"
                " return [e.name, l ? l.innerText : null]; })")
            assert fields and all(label for _, label in fields), fields
            for button in kinds[kind]["buttons"]:
                if button.get("per_candidate"):
                    continue
                words = page.eval_on_selector(
                    f'{sel} button[data-label="{button["label"]}"]',
                    "b => { const d = document.getElementById(b.getAttribute('aria-describedby')); "
                    "return d ? d.innerText : null; }")
                assert words == button["says"], (kind, button["label"])
            if card.get("chip"):
                assert f"chip {card['chip']} as of v{data['version']}" in page.inner_text(f"{sel} .place")


def test_known_bad_a_card_with_no_label(live, capsys):
    """desk: Every card asks in plain words, with a label on every field

    Known-bad: a card with no label"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert NO_LABEL_FROM in script
    (folder / "desk.js").write_text(script.replace(NO_LABEL_FROM, NO_LABEL_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    read = next(c for c in _cards(folder)["cards"] if c["kind"] == "read")
    assert f"{read['id']}: a field without a label (text)" in problems, problems[:5]


# --- The hint stands beside the picture -------------------------------------------------------------------------------

def test_the_hint_says_its_model_or_being_refreshed_and_fills_the_field(live, capsys):
    """desk: The hint stands beside the picture, with its model or its refresh"""
    from ghtr import desk

    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    hints_file = live["out"] / "desk-hints" / "h1" / "hints.json"
    hints = json.loads(hints_file.read_text(encoding="utf-8"))
    open_line = json.loads(live["round"].read_text(encoding="utf-8"))["cards"][0]["line"]
    stale = sorted(i for i in hints if i != open_line)[0]
    hints[stale] = dict(hints[stale], cut="kmadeupcut000")            # a hint of another cut: being refreshed
    hints_file.chmod(0o644)
    hints_file.write_text(json.dumps(hints), encoding="utf-8")
    folder = _built(live, capsys, variants=False)
    data = _cards(folder)
    assert desk.render(folder)["problems"] == []
    label = live["catalogue"].lines[open_line]["label"]
    fresh = next(c for c in data["cards"] if c.get("line_id") == open_line and c.get("role") == "answer")
    refreshed = next(c for c in data["cards"] if c.get("line_id") == stale and c.get("role") == "answer")
    assert fresh["hint"]["model"] == "planted" and fresh["desk_state"] == "not yet read"
    with _page(folder) as page:
        hint = page.inner_text(f'[data-card="{fresh["id"]}"] .hint')
        assert "hint by planted" in hint and "planted reading" in hint
        assert page.input_value(f'[data-card="{fresh["id"]}"] input[name="text"]') == "planted reading"
        assert "filled in from the hint by planted" in page.inner_text(f'[data-card="{fresh["id"]}"] .prefill')
        assert "being refreshed" in page.inner_text(f'[data-card="{refreshed["id"]}"] .hint')
    assert label in fresh["title"]


# --- The cut fix is a box dragged over the page ------------------------------------------------------------------------

def test_a_mouse_drag_saves_the_dragged_corners(live, capsys):
    """desk: The cut fix is a box dragged over the line's page"""
    from ghtr import routing

    folder = _built(live, capsys)
    card = _cut_card(_cards(folder))
    assert card["region"].startswith("pictures/region-") and len(card["corners"]) == 4
    base = _catalogue_corners(live, card)
    assert card["corners"] == base                                        # the box starts on the catalogue's cut
    with _page(folder) as page:
        k = _page_pixels_per_css_pixel(page, card)
        _mouse_drag(page, card["id"], "0", 0, 0)                          # scrolled into view
        _drawn_right(page, card, base)
        _mouse_drag(page, card["id"], "0", 24, 18)                        # the top-left corner
        page.click(f'[data-card="{card["id"]}"] button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
        assert save["collection"] == "cuts" and save["key"] == f"cutfix/{card['about']}"
        assert routing.route(save["key"], routing.load_rules())["target"] == "line"
        assert set(save["fields"]) == {"corners", "on_cut"} and save["fields"]["on_cut"] == card["cut"]
        assert all(isinstance(v, int) for p in save["fields"]["corners"] for v in p)
        assert _close(save["fields"]["corners"], _expected(base, k, {0: (24, 18)})), (save, card["corners"])
        _mouse_drag(page, card["id"], "top", 0, 12)                       # the top edge: both top corners move
        page.click(f'[data-card="{card["id"]}"] button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 2")
        second = page.evaluate("window.__saves")[1]["fields"]["corners"]
        assert _close(second, _expected(base, k, {0: (24, 30), 1: (0, 12)})), (second, card["corners"])


def test_a_touch_drag_saves_the_dragged_corners(live, capsys):
    """desk: The cut fix is a box dragged over the line's page"""
    folder = _built(live, capsys)
    card = _cut_card(_cards(folder))
    base = _catalogue_corners(live, card)
    with _page(folder, touch=True) as page:
        k = _page_pixels_per_css_pixel(page, card)
        _touch_drag(page, card["id"], "2", -20, -6)                       # the bottom-right corner, by a finger
        # Save is pressed as a click, not page.tap: a synthetic tap only becomes a click if Chrome's gesture timer
        # sees touchend within the long-press time (500 ms on Linux), and Playwright's own non-passive window
        # listeners make touchend wait for the page's main thread, so on a loaded machine the tap turns into a long
        # press and no click comes (0.2.75 on the server). The page's Save has only a click handler, so the click
        # runs the same code a finger's tap does; the finger's part of this test is the drag.
        page.click(f'[data-card="{card["id"]}"] button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
    assert _close(save["fields"]["corners"], _expected(base, k, {2: (-20, -6)})), (save, card["corners"])


def test_the_saved_corners_become_the_line_cut_through_the_ledger(live, capsys):
    """desk: The cut fix is a box dragged over the line's page"""
    from ghtr import catalogue
    from ghtr.cuts import cut_id

    folder = _built(live, capsys)
    card = _cut_card(_cards(folder))
    with _page(folder) as page:
        _mouse_drag(page, card["id"], "1", -16, 8)                       # inwards: a corner stays on the page
        page.click(f'[data-card="{card["id"]}"] button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
    export = live["tmp"] / "drag_export.json"
    export.write_text(json.dumps({"exported_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                                  "collections": {"cuts": [{k: save[k] for k in ("key", "at", "fields")}]}}),
                      encoding="utf-8")
    assert len(_synced(live, export)) == 1
    newest = sorted((live["out"] / "catalogue").iterdir())[-1]
    line = catalogue.read_build(newest).lines[card["line_id"]]
    assert line["current_cut"] == cut_id(save["fields"]["corners"])
    current = next(c for c in line["cuts"] if c["cut"] == line["current_cut"])
    assert current["outline"] == save["fields"]["corners"]               # read as saved: page pixels, no unit
    assert str(current["by"]).startswith("ledger")


def test_known_bad_a_drag_that_saves_stale_corners(live, capsys):
    """desk: Render drags every box and taps every variant

    Known-bad: a drag that saves stale corners"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert STALE_FROM in script
    (folder / "desk.js").write_text(script.replace(STALE_FROM, STALE_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    cut = _cut_card(_cards(folder))
    assert any(p.startswith(f"{cut['id']}: the drag box saved corners") for p in problems), problems[:5]


def test_a_cut_with_no_place_on_its_page_says_so(live, capsys, monkeypatch):
    """desk: The cut fix is a box dragged over the line's page"""
    from ghtr import desk

    def no_place(cfg, line, pages):
        return None                                       # a fixed crop of the old test with no box on its page

    monkeypatch.setattr(desk, "cut_region", no_place)
    folder = _built(live, capsys)
    data = _cards(folder)
    cut = next(c for c in data["cards"] if c["kind"] == "cutfix")
    assert cut["region"] is None and cut["no_region"]
    assert desk.render(folder)["problems"] == []
    with _page(folder) as page:
        sel = f'[data-card="{cut["id"]}"]'
        assert cut["no_region"] in page.inner_text(sel)
        assert page.query_selector(f'{sel} button[data-label="Save cut"]') is None
        assert page.query_selector(f'{sel} textarea.note') is not None


# --- Pick the variant ----------------------------------------------------------------------------------------------------

def test_variants_side_by_side_one_tap_picks(live, capsys):
    """desk: Pick the variant: candidates side by side, one tap"""
    from ghtr import desk, routing

    without = _built(live, capsys, name="d0", variants=False)          # no second reading: no variant cards
    assert not [c for c in _cards(without)["cards"] if c["kind"] == "choice"]
    folder = _built(live, capsys)
    data = _cards(folder)
    choices = [c for c in data["cards"] if c["kind"] == "choice"]
    open_lines = {c["line_id"] for c in data["cards"] if c.get("role") == "answer" and c["desk_state"] != "saved"}
    assert {c["line_id"] for c in choices} == open_lines                 # every open line the readers read apart
    card = choices[0]
    assert [x["text"] for x in card["candidates"]] == ["planted reading", "another reading"]
    assert all("planted" in x["by"] for x in card["candidates"])
    result = desk.render(folder)
    assert result["problems"] == [] and result["checked"]["choice saves"] == len(choices)   # (release 39 fix: by
    assert 0 < result["checked"]["tapped"] <= len(choices)                       # the pointer on a sample)
    with _page(folder) as page:
        sel = f'[data-card="{card["id"]}"]'
        shown = page.eval_on_selector_all(f"{sel} .candidate", "els => els.map(e => e.innerText)")
        assert len(shown) == 2 and "planted reading" in shown[0] and "another reading" in shown[1]
        page.click(f'{sel} button[data-choice="2"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
        assert page.get_attribute(f'{sel} button[data-choice="2"]', "aria-pressed") == "true"
    assert save["collection"] == "choices" and save["key"] == f"choice/{card['about']}"
    assert routing.route(save["key"], routing.load_rules())["target"] == "card question"
    assert save["fields"]["choice"] == "2" and save["fields"]["on_cut"] == card["cut"]
    assert [x["text"] for x in save["fields"]["candidates"]] == ["planted reading", "another reading"]


def test_known_bad_a_variant_tap_that_saves_no_choice(live, capsys):
    """desk: Render drags every box and taps every variant

    Known-bad: a variant tap that saves no choice"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert NO_CHOICE_FROM in script
    (folder / "desk.js").write_text(script.replace(NO_CHOICE_FROM, NO_CHOICE_TO), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    card = next(c for c in _cards(folder)["cards"] if c["kind"] == "choice")
    assert f"{card['id']}: the variant tap saved no choice" in problems, problems[:5]


def test_the_choice_route_both_ways():
    """desk: Pick the variant: candidates side by side, one tap"""
    from ghtr import desk, routing

    rules = routing.load_rules()
    assert routing.route("choice/docA/p1/l01", rules) == {"target": "card question", "card": "choice",
                                                          "about": "docA/p1/l01"}
    kinds = desk.load_kinds()
    desk.check_routes(kinds)                                   # every button routes; every route has a button
    assert {b["writes"]["collection"] for b in kinds["choice"]["buttons"]} == {"choices", "notes"}
    import tomllib
    from importlib.resources import files

    table = tomllib.loads(files("ghtr").joinpath("routes.toml").read_text(encoding="utf-8"))
    del table["choice"]
    from unittest import mock

    with mock.patch.object(routing, "load_rules", return_value=table):
        with pytest.raises(desk.DeskError, match="choice"):
            desk.check_routes(kinds)


# --- Open and done -------------------------------------------------------------------------------------------------------

def test_open_cards_first_then_done_with_tallies(live, capsys):
    """desk: Open and done, with tallies at the top"""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _cards(folder)
    assert desk.render(folder)["problems"] == []
    statuses = {c["id"]: c["status"] for c in data["cards"]}
    assert {"open", "done"} <= set(statuses.values())
    with _page(folder) as page:
        order = page.eval_on_selector_all(".card", "els => els.map(e => [e.dataset.card, e.closest('[data-part]')"
                                                   ".dataset.part])")
        parts = [part for _, part in order]
        assert parts.index("done") > max(i for i, p in enumerate(parts) if p == "open")   # open first
        tally = {k: int(page.inner_text(f'#tally [data-tally="{k}"] .n')) for k in ("open", "done")}
        assert tally == {"open": sum(1 for s in statuses.values() if s == "open"),
                         "done": sum(1 for s in statuses.values() if s == "done")}
        by_id = {c["id"]: c for c in data["cards"]}
        places = [(desk.section_rank(by_id[cid]["section"]), by_id[cid]["group"], by_id[cid]["chip"])
                  for cid, part in order if part == "open"]
        assert places == sorted(places)                   # by section (the test first, documents last) → group → chip
        card = next(c for c in data["cards"] if c["kind"] == "read" and c["status"] == "open")
        sel = f'[data-card="{card["id"]}"]'
        page.fill(f'{sel} input[name="text"]', "the owner's text")
        page.click(f'{sel} button[data-label="Save text"]')
        page.wait_for_function("s => document.querySelector(s).closest('[data-part]').dataset.part === 'done'",
                               arg=sel)
        assert "✓ the owner's text" in page.inner_text(sel)
        after = {k: int(page.inner_text(f'#tally [data-tally="{k}"] .n')) for k in ("open", "done")}
        assert after == {"open": tally["open"] - 1, "done": tally["done"] + 1}
        assert page.inner_text("#store-state")                             # the store's banner is where it was


def test_a_saved_document_or_pick_is_built_done(live, capsys):
    """desk: Open and done, with tallies at the top"""
    folder = _built(live, capsys, name="d1")
    data = _cards(folder)
    script = next(c for c in data["cards"] if c["kind"] == "document")     # one card per document (release 37)
    pick = next(c for c in data["cards"] if c["kind"] == "choice")
    assert script["status"] == "open" and pick["status"] == "open"
    at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    export = live["tmp"] / "saves_export.json"
    export.write_text(json.dumps({"exported_at": at, "collections": {
        "taps": [{"key": f"script/{script['about']}", "at": at, "fields": {"choice": "yes"}}],
        "choices": [{"key": f"choice/{pick['about']}", "at": at,
                     "fields": {"choice": "1", "candidates": pick["candidates"], "on_cut": pick["cut"]}}]}}),
        encoding="utf-8")
    _synced(live, export)
    again = _cards(_built(live, capsys, name="d2"))
    built = {c["id"]: c for c in again["cards"]}
    assert built[script["id"]]["status"] == "done" and "yes" in built[script["id"]]["done_what"]
    assert built[pick["id"]]["status"] == "done" and "planted reading" in built[pick["id"]]["done_what"]


# --- Phone first, light and dark ------------------------------------------------------------------------------------------

def test_one_column_no_sideways_scroll_light_and_dark(live, capsys):
    """desk: The page is phone first, light and dark"""
    from ghtr import desk

    folder = _built(live, capsys)
    assert desk.render(folder)["problems"] == []
    colours = {}
    for scheme in ("light", "dark"):
        with _page(folder, scheme=scheme) as page:
            wide = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
            assert wide[0] <= wide[1], (scheme, wide)
            lefts = page.eval_on_selector_all(".card", "els => [...new Set(els.map(e => "
                                                       "Math.round(e.getBoundingClientRect().left)))]")
            assert len(lefts) == 1                                                  # one column
            colours[scheme] = page.evaluate("getComputedStyle(document.body).backgroundColor")
    assert colours["light"] != colours["dark"]

    def light(rgb):
        r, g, b = (int(v) for v in rgb[rgb.index("(") + 1:rgb.index(")")].split(",")[:3])
        return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255

    assert light(colours["light"]) > 0.7 and light(colours["dark"]) < 0.3


def test_known_bad_a_page_that_scrolls_sideways_on_a_phone(live, capsys):
    """desk: The page is phone first, light and dark

    Known-bad: a page wider than the phone"""
    from ghtr import desk

    folder = _built(live, capsys)
    html = (folder / "index.html").read_text(encoding="utf-8")
    (folder / "index.html").write_text(html.replace("</head>", "<style>.card{min-width:900px}</style></head>"),
                                       encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("the page scrolls sideways at 390 px") for p in problems), problems[:5]


# --- Render drags every box and taps every variant --------------------------------------------------------------------

def test_render_drags_every_box_and_taps_every_variant(live, capsys):
    """desk: Render drags every box and taps every variant"""
    from ghtr import desk

    folder = _built(live, capsys)
    data = _cards(folder)
    result = desk.render(folder)
    assert result["problems"] == []
    assert {k: result["checked"][k] for k in ("cut saves", "choice saves")} == {     # every card's save checked;
        "cut saves": sum(1 for c in data["cards"] if c["kind"] == "cutfix" and c["region"]),   # the pointer on a
        "choice saves": sum(1 for c in data["cards"] if c["kind"] == "choice")}                # sample (release 39 fix)
    assert result["checked"]["dragged"] > 0 and result["checked"]["tapped"] > 0


def test_known_bad_a_cut_fix_with_no_drag_box(live, capsys):
    """desk: Render drags every box and taps every variant

    Known-bad: a cut fix card with no drag box"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert "if (card.region) node.appendChild(cutBox(card, ctx));" in script
    (folder / "desk.js").write_text(script.replace("if (card.region) node.appendChild(cutBox(card, ctx));", ""),
                                    encoding="utf-8")
    problems = desk.render(folder)["problems"]
    cut = _cut_card(_cards(folder))
    assert f"{cut['id']}: no drag box" in problems, problems[:5]


def test_the_full_page_on_real_shaped_ids(live, capsys, monkeypatch):
    """desk: Render drags every box and taps every variant"""
    from ghtr import desk, desk_production

    from test_real_shaped_ids import _real_shaped

    real = _real_shaped(live["catalogue"])
    old_to_new = {old: next(i for i, x in real.lines.items() if x["label"] == line["label"])
                  for old, line in live["catalogue"].lines.items()}
    items = json.loads(live["round"].read_text(encoding="utf-8"))["cards"]
    live["round"].write_text(json.dumps({"cards": [dict(x, line=old_to_new[x["line"]]) for x in items]}),
                             encoding="utf-8")
    last = desk_production.latest_catalogue(live["cfg"])[0]
    monkeypatch.setattr(desk_production, "latest_catalogue", lambda cfg: (last, real))
    folder = _built(live, capsys)
    data = _cards(folder)
    assert any("/" in (c.get("line_id") or "").split(":", 1)[-1] for c in data["cards"])
    assert all(c["region"].count("/") == 1 for c in data["cards"] if c["kind"] == "cutfix" and c["region"])
    result = desk.render(folder)
    assert result["problems"] == []
    assert result["checked"]["dragged"] > 0 and result["checked"]["tapped"] > 0


# --- Screenshots -----------------------------------------------------------------------------------------------------------

def test_screenshots_of_the_top_and_one_card_of_each_kind(live, capsys):
    """desk: Screenshots of the page for the owner"""
    from PIL import Image

    folder = _built(live, capsys)
    kinds = {c["kind"] for c in _cards(folder)["cards"]}
    out = live["tmp"] / "shots"
    code, text = _desk(live, capsys, "screenshots", "d1", "--out", str(out))
    assert code == 0, text
    listed = json.loads((out / "screenshots.json").read_text(encoding="utf-8"))
    names = {x["file"] for x in listed}
    for scheme in ("light", "dark"):
        assert f"top-{scheme}.png" in names
        for kind in kinds:
            assert f"{kind}-{scheme}.png" in names, kind
    for name in names:
        with Image.open(out / name) as shot:
            assert shot.width == PHONE["width"] * 2, (name, shot.size)              # phone width, at twice the pixels
    code, text = _desk(live, capsys, "screenshots", "d1", "--out", str(out))        # never over an existing folder
    assert code != 0 and "exists" in text


# --- The second reader's findings (release 36 review) ----------------------------------------------------------------

def _shrunk(monkeypatch, offset=(6, 4)):
    """Regions shown smaller than the page (the screen limit at 320 px, so scale < 1) and cut `offset` picture pixels
    further in at the left and top (where every corner stays on the picture), so left and top are not 0."""
    from PIL import Image
    import io

    from ghtr import desk, named_desk

    monkeypatch.setattr(named_desk, "SCREEN", 320)
    made = desk.cut_region

    def offset_region(cfg, line, pages):
        region = made(cfg, line, pages)
        if region is None:
            return None
        f = dict(region["frame"])
        dx = max(0, min(offset[0], int((min(p[0] for p in region["corners"]) - f["left"]) * f["scale"]) - 3))
        dy = max(0, min(offset[1], int((min(p[1] for p in region["corners"]) - f["top"]) * f["scale"]) - 3))
        with Image.open(io.BytesIO(region["bytes"])) as opened:
            cut = opened.crop((dx, dy, opened.width, opened.height))
            out = io.BytesIO()
            cut.save(out, format="JPEG", quality=85)
        f["left"], f["top"] = f["left"] + dx / f["scale"], f["top"] + dy / f["scale"]
        return {**region, "bytes": out.getvalue(), "frame": f}

    monkeypatch.setattr(desk, "cut_region", offset_region)


def _offset_card(data):
    cards = [c for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")]
    found = [c for c in cards if c["frame"]["scale"] < 0.9 and c["frame"]["left"] != 0 and c["frame"]["top"] != 0]
    # (left / top below 0: a region padded past the page's edge, release 39 fix; the offset still counts)
    assert found, [c["frame"] for c in cards]
    return found[0]


def test_a_shrunk_offset_region_drags_in_page_pixels(live, capsys, monkeypatch):
    """desk: The cut fix is a box dragged over the line's page

    Review finding 1 and 2: a region shown at scale < 1 with a left and top offset; the expected corners come from
    the catalogue, the handle's place from the picture's content box."""
    from ghtr import desk

    _shrunk(monkeypatch)
    folder = _built(live, capsys)
    card = _offset_card(_cards(folder))
    base = _catalogue_corners(live, card)
    assert card["corners"] == base
    with _page(folder) as page:
        k = _page_pixels_per_css_pixel(page, card)
        _mouse_drag(page, card["id"], "0", 0, 0)
        _drawn_right(page, card, base)
        _mouse_drag(page, card["id"], "0", 20, 10)
        page.click(f'[data-card="{card["id"]}"] button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
    assert k > 1.3                                                         # the scale counts: page pixels per CSS px
    assert _close(save["fields"]["corners"], _expected(base, k, {0: (20, 10)})), (save, base, k)
    assert desk.render(folder)["problems"] == []


@pytest.mark.parametrize("planted", ["scale", "offset", "border"])
def test_known_bad_render_catches_a_dropped_scale_offset_or_a_border(live, capsys, monkeypatch, planted):
    """desk: Render drags every box and taps every variant

    Known-bad (review findings 1, 2, 4): the page drops the region's scale from the drag, or its offset from the
    drawing, or the region picture gets a border the drag layer spans."""
    from ghtr import desk

    _shrunk(monkeypatch)
    folder = _built(live, capsys)
    card = _offset_card(_cards(folder))
    if planted == "border":
        html = (folder / "index.html").read_text(encoding="utf-8")
        (folder / "index.html").write_text(html.replace("</head>", "<style>.stage img.region{border:1px solid red}"
                                                                   "</style></head>"), encoding="utf-8")
        words = "the drag layer"
    else:
        old, new = {"scale": ("k: perCss() / f.scale", "k: perCss()"),
                    "offset": ("(p[0] - f.left) * f.scale, (p[1] - f.top) * f.scale", "p[0] * f.scale, p[1] * f.scale")}[
            planted]
        script = (folder / "desk.js").read_text(encoding="utf-8")
        assert old in script
        (folder / "desk.js").write_text(script.replace(old, new), encoding="utf-8")
        words = {"scale": "the drag box saved corners", "offset": "the box's corner is drawn at"}[planted]
    problems = desk.render(folder)["problems"]
    assert any(p.startswith(f"{card['id']}: {words}") for p in problems), problems[:5]


def test_a_failed_save_goes_back_to_open_and_says_not_saved(live, capsys):
    """desk: Open and done, with tallies at the top

    Review finding 3: a save the store refuses never looks kept, also on a card that was done; a pick is pressed only
    once kept."""
    failing = """window.__saves = []; window.__fail = false;
window.deskStore = {
  log: async (s) => { if (window.__fail) throw {code: "denied"}; window.__saves.push(JSON.parse(JSON.stringify(s))); },
  current: async (s) => {},
};"""
    folder = _built(live, capsys)
    data = _cards(folder)
    read = next(c for c in data["cards"] if c["kind"] == "read" and c["status"] == "open")
    pick = next(c for c in data["cards"] if c["kind"] == "choice")
    part = "s => document.querySelector(s).closest('[data-part]').dataset.part"
    with _page(folder, init=failing) as page:
        sel = f'[data-card="{read["id"]}"]'
        page.fill(f'{sel} input[name="text"]', "first")
        page.click(f'{sel} button[data-label="Save text"]')
        page.wait_for_function(f"s => ({part})(s) === 'done'", arg=sel)
        page.evaluate("window.__fail = true")
        page.fill(f'{sel} input[name="text"]', "second")
        page.click(f'{sel} button[data-label="Save text"]')
        page.wait_for_function(f"s => ({part})(s) === 'open'", arg=sel)
        assert page.get_attribute(sel, "data-status") == "open"
        said = page.inner_text(f"{sel} .saved-now")
        assert said.startswith("NOT SAVED") and "saved:" not in said and "✓" not in said
        psel = f'[data-card="{pick["id"]}"]'
        page.evaluate("window.__fail = false")
        page.click(f'{psel} button[data-choice="1"]')
        page.wait_for_function(f"s => ({part})(s) === 'done'", arg=psel)
        page.evaluate("window.__fail = true")
        page.click(f'{psel} button[data-choice="2"]')
        page.wait_for_function(f"s => ({part})(s) === 'open'", arg=psel)
        assert page.get_attribute(f'{psel} button[data-choice="2"]', "aria-pressed") == "false"
        assert page.inner_text(f"{psel} .saved-now").startswith("NOT SAVED")
        tally = {k: int(page.inner_text(f'#tally [data-tally="{k}"] .n')) for k in ("open", "done")}
        shown = {k: page.eval_on_selector_all(f'.card[data-status="{k}"]', "els => els.length") for k in ("open", "done")}
        assert tally == shown


def test_render_reports_its_counts_and_taps_every_choice_once(live, capsys, monkeypatch):
    """desk: Render drags every box and taps every variant

    Review finding 5: the counts are said; a build with boxes or variants that render did not act on is a problem;
    every candidate and "Neither is right" are tapped on one card; the routing rules are read once."""
    from ghtr import desk, routing

    folder = _built(live, capsys)
    loads, real = [], routing.load_rules
    monkeypatch.setattr(routing, "load_rules", lambda: loads.append(1) or real())
    result = desk.render(folder)
    assert result["problems"] == [] and len(loads) == 1
    assert result["checked"]["every choice on"]["choices"] == ["1", "2", "neither"]
    monkeypatch.setattr(routing, "load_rules", real)
    code, out = _desk(live, capsys, "render", "d1")
    assert code == 0 and f"{result['checked']['dragged']} boxes dragged" in out
    assert f"{result['checked']['tapped']} variants tapped" in out
    monkeypatch.setattr(desk, "interact", lambda page, cards, kinds: ({"dragged": 0, "tapped": 0,
                                                                       "every choice on": {}}, []))
    problems = desk.render(folder)["problems"]
    assert any("none was dragged" in p for p in problems) and any("none was tapped" in p for p in problems)
    assert any("Neither is right" in p for p in problems)


def test_an_unmoved_save_cut_marks_the_cut_checked(live, capsys):
    """desk: Open and done, with tallies at the top

    Review finding 6: "Save cut" with the box unmoved is the owner's check of the cut (the cuts route, as any fix);
    the next build shows the card done."""
    folder = _built(live, capsys)
    card = _cut_card(_cards(folder))
    assert card["status"] == "check"
    with _page(folder) as page:
        page.click(f'[data-card="{card["id"]}"] button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
    assert save["fields"]["corners"] == _catalogue_corners(live, card)
    export = live["tmp"] / "check_export.json"
    export.write_text(json.dumps({"exported_at": save["at"], "collections": {
        "cuts": [{k: save[k] for k in ("key", "at", "fields")}]}}), encoding="utf-8")
    assert len(_synced(live, export)) == 1
    again = {c["id"]: c for c in _cards(_built(live, capsys, name="d2"))["cards"]}
    assert again[card["id"]]["cut"] == card["cut"]                              # the cut did not change
    assert again[card["id"]]["status"] == "done" and "checked" in again[card["id"]]["done_what"]


def test_screenshots_never_inside_the_desk_and_nothing_left_on_a_crash(live, capsys, monkeypatch):
    """desk: Screenshots of the page for the owner

    Review finding 7: --out inside the desk's folder is refused; a failure halfway leaves no folder under the name
    and no half-made sibling."""
    from ghtr import desk

    folder = _built(live, capsys)
    before = sorted(p.name for p in folder.iterdir())
    code, out = _desk(live, capsys, "screenshots", "d1", "--out", str(folder / "shots"))
    assert code != 0 and "inside the desk" in out
    assert sorted(p.name for p in folder.iterdir()) == before
    shots, calls, real = live["tmp"] / "shots", [], desk._shoot

    def third_fails(page, path, **kwargs):
        calls.append(path)
        if len(calls) == 3:
            raise OSError("planted: the disk filled up")
        real(page, path, **kwargs)

    monkeypatch.setattr(desk, "_shoot", third_fails)
    with pytest.raises(OSError, match="planted"):
        desk.screenshots(folder, shots)
    assert not shots.exists() and not [p for p in live["tmp"].iterdir() if p.name.startswith(".shots.")]
    monkeypatch.setattr(desk, "_shoot", real)
    assert desk.screenshots(folder, shots) and (shots / "screenshots.json").is_file()


def test_steps_move_the_right_sides_of_a_reordered_outline(live, capsys, monkeypatch):
    """desk: The cut fix is a box dragged over the line's page

    Review finding 8: an outline stored from another corner (here bottom-right first) is ordered on the picture before
    the step buttons act; the save keeps the card's own order."""
    from ghtr import desk

    made = desk.cut_region

    def turned_list(cfg, line, pages):
        region = made(cfg, line, pages)
        return None if region is None else {**region, "corners": region["corners"][2:] + region["corners"][:2]}

    monkeypatch.setattr(desk, "cut_region", turned_list)
    folder = _built(live, capsys)
    card = _cut_card(_cards(folder))
    corners = card["corners"]
    top = sorted(range(4), key=lambda i: corners[i][1])[:2]
    with _page(folder) as page:
        sel = f'[data-card="{card["id"]}"]'
        page.click(f'{sel} button[aria-label="Top: Shorter ↓"]')
        page.click(f'{sel} button[data-label="Save cut"]')
        page.wait_for_function("window.__saves.length === 1")
        [save] = page.evaluate("window.__saves")
    saved = save["fields"]["corners"]
    moved = [i for i in range(4) if saved[i] != corners[i]]
    assert sorted(moved) == sorted(top), (corners, saved)
    assert all(saved[i][1] > corners[i][1] and saved[i][0] == corners[i][0] for i in top)
