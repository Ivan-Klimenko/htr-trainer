"""Room for rounds, and the document's pictures (change desk-round-room, release 38; the owner, 2026-12-13, "yes" to the
proposal: a first round of 200 lines beside the current cards, and pictures on the document cards).

The build packs the line pictures into sheets of at most 24 (content-hashed names, each card's box in its sheet); the
page shows exactly the box; regions stay single files; the cap counts sheets. A document card shows up to three of its
desk lines. A line on the desk only through a round gets its reading card (and a choice card) but no cut fix card.
Render compares every box's pixels with the line picture, on the sheet and as shown, and every document card's pictures.
"""
import hashlib
import io
import json
import math
import random

import pytest

from test_desk_production import _desk, made_live  # noqa: F401
from test_full_desk_page import PHONE, _built, _cards, _hints, live  # noqa: F401



NEIGHBOUR_FROM = 'img.style.top = (-p.y * k) + "px";'
DOCPICS_FROM = "for (const p of card.pictures || []) pics.appendChild(sheetPicture(p, card.title));"
WIDE = {"width": 1800, "height": 1000}


def _line_pixels(live, line):
    """The line picture the desk shows, decoded (what a sheet's box must hold)."""
    from PIL import Image

    from ghtr import desk, oldtest

    _, crops = oldtest.read_input(live["cfg"])
    data = desk.screen_png(oldtest.current_picture(line, desk.page_store(live["cfg"]), crops))
    return Image.open(io.BytesIO(data)).convert("RGB")


def _crop(folder, box):
    from PIL import Image

    with Image.open(folder / box["sheet"]) as sheet:
        return sheet.convert("RGB").crop((box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"]))


def _page_at(folder, viewport, address="view=all"):
    from contextlib import contextmanager

    from ghtr import desk

    @contextmanager
    def opened():
        with desk.playwright_session() as p:
            b = desk.browser(p)
            page = b.new_context(viewport=viewport).new_page()
            page.goto((folder / "index.html").resolve().as_uri() + "#" + address)
            page.wait_for_function("window.__deskReady === true")
            page.wait_for_function("[...document.images].every(i => i.complete)")
            try:
                yield page
            finally:
                b.close()
    return opened()


def _round_only(card):
    return bool(card.get("scope")) and all(r.startswith("round: ") for r in card["scope"].split("; "))


# --- Sheets ------------------------------------------------------------------------------------------------------------

def test_line_pictures_are_packed_into_sheets_named_by_content(live, capsys, monkeypatch):
    """desk: Line pictures in sheets"""
    import hashlib

    from ghtr import desk, names

    monkeypatch.setattr(desk, "SHEET_SIZE", 4)
    folder = _built(live, capsys)
    data = _cards(folder)
    files = sorted(p.relative_to(folder).as_posix() for p in (folder / "pictures").iterdir())
    sheets = [f for f in files if f.startswith("pictures/sheet-")]
    line_ids = sorted({c["line_id"] for c in data["cards"] if c.get("line_id")})
    assert len(sheets) == math.ceil(len(line_ids) / 4) and len(sheets) >= 2
    for rel in sheets:
        assert rel == f"pictures/sheet-{hashlib.sha256((folder / rel).read_bytes()).hexdigest()[:20]}.png"
    assert not any(names.picture_path(i) in files for i in line_ids)              # no single line picture files
    regions = {c["region"] for c in data["cards"] if c["kind"] == "cutfix" and c.get("region")}
    assert regions and regions <= set(files) and set(files) == set(sheets) | regions
    lines = live["catalogue"].lines
    seen = {}
    for card in data["cards"]:
        if not card.get("line_id"):
            continue
        box = card["picture"]
        assert box["sheet"] in sheets and set(box) >= {"x", "y", "w", "h", "sheet_w", "sheet_h"}
        seen.setdefault(card["line_id"], box)
        assert box == seen[card["line_id"]]                                       # one box per line, on all its cards
    per_sheet = {}
    for line_id, box in seen.items():
        per_sheet.setdefault(box["sheet"], []).append(box)
        want = _line_pixels(live, lines[line_id])
        got = _crop(folder, box)
        assert got.size == want.size and got.tobytes() == want.tobytes(), lines[line_id]["label"]
    assert max(len(v) for v in per_sheet.values()) <= 4
    from PIL import Image
    for rel, boxes in per_sheet.items():                  # a white gap between two pictures (no neighbour at any scale)
        boxes = sorted(boxes, key=lambda b: b["y"])
        with Image.open(folder / rel) as opened:
            sheet = opened.convert("RGB")
        for above, below in zip(boxes, boxes[1:]):
            assert below["y"] == above["y"] + above["h"] + desk.SHEET_GAP and desk.SHEET_GAP >= 4
            gap = sheet.crop((0, above["y"] + above["h"], sheet.width, below["y"]))
            assert set(gap.getdata()) == {(255, 255, 255)}


def test_the_page_shows_exactly_the_box(live, capsys):
    """desk: Line pictures in sheets"""
    from PIL import Image

    folder = _built(live, capsys)
    data = _cards(folder)
    card = next(c for c in data["cards"] if c["kind"] == "read" and c["picture"]["y"] > 0)
    sel = f'[data-card="{card["id"]}"] .sheetpic'
    with _page_at(folder, WIDE) as page:              # at its own size, placed on whole pixels: pixel for pixel
        page.evaluate("s => { const c = document.querySelector(s).cloneNode(true); c.id = 'shot'; Object.assign(c.style,"
                      " {position: 'fixed', left: '0px', top: '0px', zIndex: '99999', outline: 'none'}); "
                      "document.body.appendChild(c); }", sel)
        page.wait_for_function("document.querySelector('#shot img').complete")
        box = card["picture"]
        shown = Image.open(io.BytesIO(page.screenshot(clip={"x": 0, "y": 0, "width": box["w"], "height": box["h"]})))
        shown = shown.convert("RGB")
    want = _crop(folder, card["picture"])
    assert shown.size == want.size and shown.tobytes() == want.tobytes()
    with _page_at(folder, PHONE) as page:                                         # at a phone's width: the same shape
        frame = page.eval_on_selector(sel, "e => { const r = e.getBoundingClientRect(), i = e.querySelector('img')"
                                           ".getBoundingClientRect(); return [r.width, r.height, i.left - r.left, "
                                           "i.top - r.top, i.width]; }")
        ratio = page.eval_on_selector(sel, "e => [e.style.aspectRatio, e.querySelector('.sheetbox').style.paddingTop]")
    assert ratio[0] == "" and ratio[1].endswith("%")          # a ratio box, not aspect-ratio (older Safari: 0 high)
    box = card["picture"]
    k = frame[0] / box["w"]
    assert abs(frame[1] - box["h"] * k) <= 0.5 and abs(frame[2] + box["x"] * k) <= 0.5
    assert abs(frame[3] + box["y"] * k) <= 0.5 and abs(frame[4] - box["sheet_w"] * k) <= 0.5


def test_known_bad_a_page_that_shows_the_neighbour(live, capsys):
    """desk: Line pictures in sheets

    Known-bad: a page that shows the neighbour"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert NEIGHBOUR_FROM in script
    (folder / "desk.js").write_text(script.replace(NEIGHBOUR_FROM, 'img.style.top = "0px";'), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    shifted = {c["id"] for c in _cards(folder)["cards"] if c.get("picture") and c["picture"]["y"] > 0}
    named = {p.split(": ", 1)[0] for p in problems if p.endswith(": the picture shown is not its line picture")}
    assert named and named <= shifted, problems[:5]


def test_known_bad_a_sheet_box_that_is_not_the_line(live, capsys, monkeypatch):
    """desk: Line pictures in sheets

    Known-bad: a sheet box that is not the line"""
    from ghtr import desk

    packed = desk.pack_sheets

    def shifted(pictures):
        sheets, boxes = packed(pictures)
        return sheets, {i: {**b, "y": b["y"] + 1} for i, b in boxes.items()}

    monkeypatch.setattr(desk, "pack_sheets", shifted)
    folder = _built(live, capsys)
    problems = desk.render(folder)["problems"]
    assert any(p.startswith("line ") and ": its box shows another picture than its own" in p for p in problems), \
        problems[:5]


def test_the_cap_counts_sheets_and_names_the_counts(live, capsys, monkeypatch):
    """desk: Line pictures in sheets"""
    from ghtr import desk, desk_production

    monkeypatch.setattr(desk, "SHEET_SIZE", 4)
    folder = _built(live, capsys, name="d1")
    counts = json.loads((folder / "build.json").read_text(encoding="utf-8"))["pictures"]
    sheets, lines, regions = counts["sheets"], counts["line pictures"], counts["regions"]
    assert sheets == math.ceil(lines / 4) and lines + regions + 3 > sheets + regions + 3
    monkeypatch.setattr(desk_production, "PAGE_FILE_CAP", sheets + regions + 3)    # exactly what sheets need
    _built(live, capsys, name="d2")
    monkeypatch.setattr(desk_production, "PAGE_FILE_CAP", sheets + regions + 2)
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d3", "--round", str(live["round"]),
                      "--variants", "h2")
    assert code != 0 and f"{sheets} sheets of {lines} line pictures" in out and f"{regions} regions" in out, out


# --- The document card shows its document ------------------------------------------------------------------------------

def test_the_document_card_shows_up_to_three_of_its_lines(live, capsys):
    """desk: The document card shows its document"""
    from conftest import add_saves

    folder = _built(live, capsys)
    data = _cards(folder)
    boxes = {}
    for card in data["cards"]:
        if card.get("line_id"):
            boxes.setdefault(card["document"], {})[card["line"]] = card["picture"]
    docs = [c for c in data["cards"] if c["kind"] == "document"]
    assert any(len(boxes.get(c["document"], {})) > 1 for c in docs)
    for card in docs:
        lines = sorted(boxes.get(card["document"], {}))[:3]                   # the desk's own lines, in the build's order
        assert card["pictures"] == [boxes[card["document"]][x] for x in lines], card["id"]
    with _page_at(folder, PHONE) as page:
        for card in docs:
            n = page.eval_on_selector_all(f'[data-card="{card["id"]}"] .sheetpic', "els => els.length")
            assert n == len(card["pictures"])
    # a document on the desk by a document save alone, none of its lines on the desk: it says so
    line = next(x for x in live["catalogue"].lines.values() if x["label"] == "docV/p1/l01")
    add_saves(live["data"], live["records"] / "ledger", "tags",
              [("doctag/docV", "2026-12-11T09:00:00Z", {"tag": "hand", "value": "one"})], "docv_tag")
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d9")
    assert code == 0, out
    again = _cards(live["out"] / "desk" / "d9")
    assert not any(c.get("line_id") == line["id"] for c in again["cards"])
    card = next(c for c in again["cards"] if c["id"] == "document/docV")
    assert card["pictures"] == [] and card["no_pictures"] == "No line of this document is on the desk."
    with _page_at(live["out"] / "desk" / "d9", PHONE) as page:
        assert card["no_pictures"] in page.inner_text('[data-card="document/docV"]')


def test_known_bad_a_document_card_without_its_pictures(live, capsys):
    """desk: The document card shows its document

    Known-bad: a document card without its pictures"""
    from ghtr import desk

    folder = _built(live, capsys)
    script = (folder / "desk.js").read_text(encoding="utf-8")
    assert DOCPICS_FROM in script
    (folder / "desk.js").write_text(script.replace(DOCPICS_FROM, ""), encoding="utf-8")
    problems = desk.render(folder)["problems"]
    card = next(c for c in _cards(folder)["cards"] if c["kind"] == "document" and c["pictures"])
    assert f"{card['id']}: shows 0 of its {len(card['pictures'])} line pictures" in problems, problems[:5]


# --- Round lines without a cut card ------------------------------------------------------------------------------------

def test_a_round_only_line_gets_its_reading_card_and_no_cut_card(live, capsys, monkeypatch):
    """desk: Round lines without a cut card"""
    from ghtr import desk, names

    cut, asked = desk.cut_region, []
    monkeypatch.setattr(desk, "cut_region", lambda cfg, line, pages: asked.append(line["id"]) or cut(cfg, line, pages))
    folder = _built(live, capsys)
    data = _cards(folder)
    files = {p.relative_to(folder).as_posix() for p in (folder / "pictures").iterdir()}
    by_line = {}
    for card in data["cards"]:
        if card.get("line_id"):
            by_line.setdefault(card["line_id"], []).append(card)
    only = [i for i, cards in by_line.items() if any(_round_only(c) for c in cards)]
    other = [i for i in by_line if i not in only]
    assert only and other
    for line_id in only:
        kinds = {c["kind"] for c in by_line[line_id]}
        assert "cutfix" not in kinds and kinds & {"read", "recheck", "testread"}, kinds
        assert names.region_path(line_id) not in files
        assert line_id not in asked                       # its region is not even cut (release 38 review, finding 9)
    assert any("choice" in {c["kind"] for c in by_line[i]} for i in only)        # the variants differ: a choice card
    for line_id in other:
        assert "cutfix" in {c["kind"] for c in by_line[line_id]}


def _round_file(live, name, line_ids):
    path = live["tmp"] / f"{name}.json"
    path.write_text(json.dumps({"cards": [{"line": i, "reason": "made-up: a round to read"} for i in line_ids]}),
                    encoding="utf-8")
    return path


def _off_scope(catalogue):
    return sorted(x["id"] for x in catalogue.lines.values()
                  if not x["saves"] and x["role"] in ("training", "validation"))


def test_hints_wider_than_the_scope_and_a_small_round(live, capsys):
    """desk: Round lines without a cut card"""
    off = _off_scope(live["catalogue"])
    pool = _round_file(live, "pool", off)                                        # the pool read for choosing a round
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "hpool", "--round", str(pool))[0] == 0
    small = _round_file(live, "small", off[:1])
    code, out = _desk(live, capsys, "build", "--hints", "hpool", "--name", "d1", "--round", str(small))
    assert code == 0, out
    hints = json.loads((live["out"] / "desk-hints" / "hpool" / "hints.json").read_text(encoding="utf-8"))
    data = _cards(live["out"] / "desk" / "d1")
    on = {c["line_id"] for c in data["cards"] if c.get("line_id")}
    assert off[0] in on and not set(off[1:]) & on and len(hints) > len(on)
    card = next(c for c in data["cards"] if c.get("line_id") == off[0] and c["kind"] in ("read", "recheck"))
    assert card["hint"]["text"] == "planted reading"
    # a scope line the hints do not hold: shown "being refreshed" and listed for a refresh, as before
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "hnone")[0] == 0
    code, out = _desk(live, capsys, "build", "--hints", "hnone", "--name", "d2", "--round", str(small))
    assert code == 0, out
    build = json.loads((live["out"] / "desk" / "d2" / "build.json").read_text(encoding="utf-8"))
    label = live["catalogue"].lines[off[0]]["label"]
    assert label in build["refresh"]
    card = next(c for c in _cards(live["out"] / "desk" / "d2")["cards"] if c.get("line_id") == off[0]
                and c["kind"] in ("read", "recheck"))
    assert card["hint"]["status"] == "being refreshed"


def test_the_round_on_real_shaped_ids_with_wider_hints(live, capsys, monkeypatch):
    """desk: Round lines without a cut card"""
    from ghtr import desk, desk_production

    from test_real_shaped_ids import _real_shaped

    real = _real_shaped(live["catalogue"])
    last = desk_production.latest_catalogue(live["cfg"])[0]
    monkeypatch.setattr(desk_production, "latest_catalogue", lambda cfg: (last, real))
    off = _off_scope(real)
    training = [i for i in off if real.lines[i]["role"] == "training"]
    validation = [i for i in off if real.lines[i]["role"] == "validation"]
    assert training and validation
    pool = _round_file(live, "rpool", off)
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "rpool", "--round", str(pool))[0] == 0
    chosen = _round_file(live, "rchosen", training[:1] + validation[:1])
    code, out = _desk(live, capsys, "build", "--hints", "rpool", "--name", "d1", "--round", str(chosen))
    assert code == 0, out
    folder = live["out"] / "desk" / "d1"
    data = _cards(folder)
    for line_id in training[:1] + validation[:1]:
        kinds = {c["kind"] for c in data["cards"] if c.get("line_id") == line_id}
        assert kinds and "cutfix" not in kinds, kinds
    result = desk.render(folder)
    assert result["problems"] == [], result["problems"][:5]


# --- Render checks every picture ---------------------------------------------------------------------------------------

def test_render_checks_every_box_and_every_document_picture(live, capsys, monkeypatch):
    """desk: Render checks every picture"""
    from ghtr import desk

    monkeypatch.setattr(desk, "SHEET_SIZE", 4)
    folder = _built(live, capsys)
    data = _cards(folder)
    result = desk.render(folder)
    assert result["problems"] == [], result["problems"][:5]
    boxes = {(c["picture"]["sheet"], c["picture"]["y"]) for c in data["cards"] if c.get("picture")}
    assert result["checked"]["sheet boxes"] == len(boxes)
    assert result["checked"]["document pictures"] == sum(len(c["pictures"]) for c in data["cards"]
                                                         if c["kind"] == "document")
    assert result["checked"]["frames"] == sum(1 for c in data["cards"] if c.get("picture")) + \
        result["checked"]["document pictures"]


# --- The second reader's findings (release 38 review) ------------------------------------------------------------------

SQUASH_FROM = ".docpics{display:flex;flex-direction:column;gap:6px;margin:8px 0}"


def _recorded(live, capsys, name, version, *extra, round_path=True):
    """A desk built (hints h1, variants h2, the live round unless round_path is False), rendered and recorded as a
    published version."""
    from test_desk_production import _page_set

    _hints(live, capsys, "h1", "planted reading", "f" * 64)
    _hints(live, capsys, "h2", "another reading", "e" * 64)
    args = ["build", "--hints", "h1", "--name", name, "--variants", "h2", *extra]
    if round_path:
        args += ["--round", str(live["round"])]
    code, out = _desk(live, capsys, *args)
    assert code == 0, out
    code, out = _desk(live, capsys, "render", name)
    assert code == 0, out
    if not (live["records"] / "desk_page.toml").exists():
        assert _page_set(live, capsys)[0] == 0
    assert _desk(live, capsys, "publish-set", name)[0] == 0
    code, out = _desk(live, capsys, "published", name, "--artifact-version", version)
    assert code == 0, out
    return live["out"] / "desk" / name


def _save_reading(live, card, text="the owner's reading"):
    from datetime import datetime, timezone

    from test_full_desk_page import _synced

    at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    export = live["tmp"] / f"answer_{card['about'].replace('/', '_')}.json"
    export.write_text(json.dumps({"exported_at": at, "collections": {"answers": [
        {"key": f"{card['card']}/{card['about']}", "at": at, "fields": {"text": text, "cut": card["cut"]}}]}}),
        encoding="utf-8")
    _synced(live, export)
    from ghtr import desk_production
    live["catalogue"] = desk_production.latest_catalogue(live["cfg"])[1]


def _build_json(folder):
    return json.loads((folder / "build.json").read_text(encoding="utf-8"))


def test_a_saved_reading_on_a_round_line_keeps_its_choice_card_done(live, capsys):
    """desk: Round lines without a cut card

    Review finding 1: the reading of a round line with a choice card is saved; the next build keeps the choice card,
    done ("the reading was saved"), instead of refusing a shrink."""
    folder = _recorded(live, capsys, "d1", "v-1")
    data = _cards(folder)
    choice = next(c for c in data["cards"] if c["kind"] == "choice" and _round_only(c))
    reading = next(c for c in data["cards"] if c.get("line_id") == choice["line_id"] and c["role"] == "answer")
    _save_reading(live, reading)
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d2", "--variants", "h2", "--round",
                      str(live["round"]))
    assert code == 0, out
    again = {c["id"]: c for c in _cards(live["out"] / "desk" / "d2")["cards"]}
    assert again[choice["id"]]["status"] == "done" and "the reading was saved" in again[choice["id"]]["done_what"]


def test_a_round_line_keeps_no_cut_card_after_its_save_and_after_its_round(live, capsys):
    """desk: Round lines without a cut card

    Review finding 2: a round line's own save does not give it a cut card; nor does a build without the round, while
    it came on through a round (now or in the previous recorded version); the regions stay as many."""
    folder = _recorded(live, capsys, "d1", "v-1")
    data = _cards(folder)
    reading = next(c for c in data["cards"] if c["role"] == "answer" and _round_only(c))
    regions = _build_json(folder)["pictures"]["regions"]
    _save_reading(live, reading)
    second = _recorded(live, capsys, "d2", "v-2")
    kinds = {c["kind"] for c in _cards(second)["cards"] if c.get("line_id") == reading["line_id"]}
    assert "cutfix" not in kinds and _build_json(second)["pictures"]["regions"] == regions
    exits = live["tmp"] / "exits.json"                                           # the round file not given again:
    items = json.loads(live["round"].read_text(encoding="utf-8"))["cards"]       # its other lines leave, recorded
    exits.write_text(json.dumps([{"line": x["line"], "reason": "made-up: the round ended"} for x in items
                                 if x["line"] != reading["line_id"]]), encoding="utf-8")
    third = _recorded(live, capsys, "d3", "v-3", "--scope-exits", str(exits), round_path=False)
    kinds = {c["kind"] for c in _cards(third)["cards"] if c.get("line_id") == reading["line_id"]}
    assert kinds and "cutfix" not in kinds
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d4", "--variants", "h2")    # and after it
    assert code == 0, out
    kinds = {c["kind"] for c in _cards(live["out"] / "desk" / "d4")["cards"] if c.get("line_id") == reading["line_id"]}
    assert kinds and "cutfix" not in kinds


def test_known_bad_a_squashed_sheet_inside_the_card(live, capsys):
    """desk: Render checks every picture

    Review finding 3: a page rule that squashes the sheet inside the card (the image's height) is reported, by the
    phone check (the image's height) and by the pixel check on the node in place."""
    from ghtr import desk

    folder = _built(live, capsys)
    html = (folder / "index.html").read_text(encoding="utf-8")
    assert SQUASH_FROM in html
    (folder / "index.html").write_text(html.replace(SQUASH_FROM, SQUASH_FROM + "\n.card .sheetpic img{height:100% !important}"),
                                       encoding="utf-8")
    problems = desk.render(folder)["problems"]
    assert any("a picture frame is not its box's shape" in p for p in problems), problems[:5]
    assert any(p.endswith("the picture shown is not its line picture") for p in problems), problems[:5]


def test_known_bad_two_lines_swap_their_boxes(live, capsys, monkeypatch):
    """desk: Line pictures in sheets

    Review finding 4: each line's picture hash is recorded from its own picture at build (desk.json line_pictures);
    two lines whose boxes are swapped are reported by render and refused by publish-set."""
    from ghtr import desk

    packed = desk.pack_sheets

    def swapped(groups):
        sheets, boxes = packed(groups)
        a, b = sorted(boxes)[:2]
        boxes[a], boxes[b] = boxes[b], boxes[a]
        return sheets, boxes

    monkeypatch.setattr(desk, "pack_sheets", swapped)
    folder = _built(live, capsys)
    record = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    assert len(record["line_pictures"]) == len({c["line_id"] for c in _cards(folder)["cards"] if c.get("line_id")})
    problems = desk.render(folder)["problems"]
    swapped_ids = sorted(record["line_pictures"])[:2]
    for line_id in swapped_ids:
        assert any(p.startswith(f"line {line_id}: its box shows another picture") for p in problems), problems[:5]
    box = next(c["picture"] for c in _cards(folder)["cards"] if c.get("picture"))
    assert "pixels" not in box                                   # no hash beside the box: the record is the line's own


def test_a_line_leaving_changes_only_its_own_sheet(live, capsys, monkeypatch):
    """desk: Line pictures in sheets

    Review finding 5: each staying line keeps its previous sheet, so a line leaving the desk changes only the sheet it
    was on."""
    from ghtr import desk

    monkeypatch.setattr(desk, "SHEET_SIZE", 4)
    first = _recorded(live, capsys, "d1", "v-1")
    data = _cards(first)
    leaving = next(c for c in data["cards"] if c["role"] == "answer" and _round_only(c))
    before = {c["picture"]["sheet"] for c in data["cards"] if c.get("picture")}
    assert len(before) >= 3
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": leaving["line_id"], "reason": "made-up: the round ended"}]), encoding="utf-8")
    items = json.loads(live["round"].read_text(encoding="utf-8"))["cards"]
    smaller = live["tmp"] / "smaller.json"
    smaller.write_text(json.dumps({"cards": [x for x in items if x["line"] != leaving["line_id"]]}), encoding="utf-8")
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d2", "--variants", "h2", "--round",
                      str(smaller), "--scope-exits", str(exits))
    assert code == 0, out
    after = {c["picture"]["sheet"] for c in _cards(live["out"] / "desk" / "d2")["cards"] if c.get("picture")}
    assert before - after == {leaving["picture"]["sheet"]} and len(after - before) == 1


def test_a_held_document_says_its_lines_are_held(live, capsys, monkeypatch):
    """desk: The document card shows its document

    Review finding 8: a held document's card says its lines are held (not "no line of this document is on the
    desk")."""
    from ghtr import desk

    real = desk.build

    def holding(cfg, catalogue, *args, **kwargs):
        import copy
        held = copy.deepcopy(catalogue)
        doc = sorted({x["doc"] for x in held.lines.values() if x["role"] in ("training", "validation")})[0]
        for x in held.lines.values():
            if x["doc"] == doc:
                x["role"] = "held"
        return real(cfg, held, *args, **kwargs)

    monkeypatch.setattr(desk, "build", holding)
    folder = _built(live, capsys)
    cards = [c for c in _cards(folder)["cards"] if c["kind"] == "document" and c["section"] == desk.HELD]
    assert cards and all(c["no_pictures"] == desk.HELD_DOC_LINES and c["pictures"] == [] for c in cards)


# --- Release 38 fix: sheets within the picture budget (2026-12-13) -----------------------------------------------------
# Real line pictures are bigger than the fixtures': a dry real-desk build had a 24-picture sheet of 8.8 MB, over the
# budget of 8 MB a picture. Noisy pictures (PNG barely compresses noise) stand in for them.

def _noise_png(seed, w=1400, h=240):
    import io
    import random

    from PIL import Image

    out = io.BytesIO()
    Image.frombytes("RGB", (w, h), random.Random(seed).randbytes(w * h * 3)).save(out, format="PNG")
    return out.getvalue()


def test_sheets_close_at_the_byte_target_and_stay_within_the_budget(live, capsys, monkeypatch):
    """desk: Line pictures in sheets"""
    from ghtr import desk, desk_production

    assert desk.SHEET_BYTES_MAX == desk_production.DESK_BUDGET["picture_bytes"]
    assert desk.SHEET_BYTES <= desk.SHEET_BYTES_MAX * 3 // 4
    one = len(_noise_png("x"))
    assert one * desk.SHEET_SIZE > desk.SHEET_BYTES_MAX            # 24 of these would pass the budget
    monkeypatch.setattr(desk, "screen_png", lambda data: _noise_png(hashlib.sha256(data).hexdigest()))
    folder = _built(live, capsys)                                     # refused before: a sheet over the budget
    sheets = sorted((folder / "pictures").glob("sheet-*.png"))
    lines = {c["line_id"] for c in _cards(folder)["cards"] if c.get("line_id")}
    assert one * len(lines) > desk.SHEET_BYTES_MAX                     # one sheet of them all would pass it
    assert len(sheets) >= 2 and all(p.stat().st_size <= desk.SHEET_BYTES_MAX for p in sheets)
    record = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    assert set(record["sheet_groups"]) == lines
    assert desk.render(folder)["problems"] == []


def test_a_sheet_over_the_budget_after_encoding_is_split(monkeypatch):
    """desk: Line pictures in sheets"""
    from ghtr import desk

    pictures = [(f"line{i}", _noise_png(i)) for i in range(5)]
    monkeypatch.setattr(desk, "SHEET_BYTES_MAX", int(len(pictures[0][1]) * 2.5))   # the estimate said one sheet
    sheets, boxes = desk.pack_sheets([pictures])
    assert len(sheets) >= 3 and all(len(v) <= desk.SHEET_BYTES_MAX for v in sheets.values())
    assert set(boxes) == {i for i, _ in pictures} and {b["sheet"] for b in boxes.values()} == set(sheets)
    order = [i for i, _ in sorted(boxes.items(), key=lambda kv: (list(sheets).index(kv[1]["sheet"]), kv[1]["y"]))]
    assert order == [i for i, _ in pictures]                          # the build's order kept across the split


def test_sheet_assignment_by_bytes_keeps_staying_lines(monkeypatch):
    """desk: Line pictures in sheets"""
    from ghtr import desk

    monkeypatch.setattr(desk, "SHEET_BYTES", 1000)
    sizes = {f"l{i:02d}": 300 for i in range(9)}
    first = desk.assign_sheets(list(sizes), None, sizes)
    assert [len(v) for v in first.values()] == [3, 3, 3]              # closed at the byte target, not at 24
    before = {i: g for g, ids in first.items() for i in ids}
    leaving = "l04"
    ids = [i for i in sizes if i != leaving] + ["new"]
    again = desk.assign_sheets(ids, before, {**sizes, "new": 300})
    groups = {g: v for g, v in again.items()}
    kept = [v for v in groups.values() if leaving not in v and "new" not in v]
    assert sorted(map(tuple, kept)) == sorted(tuple(v) for v in first.values() if leaving not in v)
    assert any("new" in v and set(v) - {"new"} == set(first[before[leaving]]) - {leaving} for v in groups.values())
    grown = {**sizes, "l00": 900}                                     # its sheet must split: only it changes
    third = desk.assign_sheets(list(sizes), before, grown)
    assert all(sum(grown[i] for i in v) <= 1000 or len(v) == 1 for v in third.values())
    for g, members in first.items():
        if "l00" not in members:
            assert members in third.values()


# --- Release 38 fix: sheets placed by pixels (2026-12-13) --------------------------------------------------------------
# The real dry build: at a phone's width the sheet's top offset drifted 0.5-0.8 px on tall sheets. A percentage top
# resolves against the frame's laid-out height (rounded to 1/64 px) and is multiplied by y/h: a short line under a tall
# one (y/h ~ 70) drifts by most of a pixel.

def _tall_then_short():
    from PIL import Image

    calls = []

    def picture(data):
        calls.append(1)
        w, h = (1200, 1900) if len(calls) == 1 else (700, 31)
        out = io.BytesIO()
        Image.frombytes("RGB", (50, 15), random.Random(data[:64]).randbytes(50 * 15 * 3)).resize(
            (w, h), Image.NEAREST).save(out, format="PNG")
        return out.getvalue()
    return picture


def test_a_short_line_low_on_a_tall_sheet_is_placed_to_the_pixel(live, capsys, monkeypatch):
    """desk: Line pictures in sheets"""
    from ghtr import desk

    monkeypatch.setattr(desk, "screen_png", _tall_then_short())
    folder = _built(live, capsys)
    boxes = [c["picture"] for c in _cards(folder)["cards"] if isinstance(c.get("picture"), dict)]
    assert max(b["y"] for b in boxes if b["h"] == 31) >= 1800             # a short line low on a tall sheet
    with _page_at(folder, PHONE) as page:
        page.wait_for_function(desk.PLACED)
        frames = page.evaluate(desk.FRAMES)
        ratio = page.eval_on_selector(".card .sheetpic", "e => e.querySelector('img').style.top")
    assert ratio.endswith("px")                                            # placed by pixels, not percentages
    worst = 0
    for f in frames:
        x, y, w, h, sheet_w, sheet_h = f["box"]
        k = f["frame"][0] / w
        worst = max([worst] + [abs(a - b) for a, b in zip(f["img"], [-x * k, -y * k, sheet_w * k, sheet_h * k])])
    assert worst <= 0.1, worst
    assert desk.FRAME_TOLERANCE <= 0.5 < desk.SHEET_GAP                 # the shape check: under the white gap
    assert desk.render(folder)["problems"] == []
