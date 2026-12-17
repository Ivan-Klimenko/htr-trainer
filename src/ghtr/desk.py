"""The owner's desk (spec desk): built by rule from the catalogue, the current test version and the hints, never by
hand; checked against routing, the teacher rule and the prefill rule; verified against an export; rendered by the
page's own JavaScript in a headless browser before anything is published.

The build writes no answer: the page reads a line's current answer from its store when it opens, and the desk shows the
saved answer from the ledger (via the catalogue). Lines are named by section → group → chip (desk version).
"""
import functools
import json
import re
import shutil
import time
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlencode

from . import ledger, oldtest, release, routing, testset
from .named_desk import NAMED_BUDGET  # noqa: F401  (the desk for named lines: its default budget)
from .names import picture_path, region_path
from .pages_layout import page_store
from .script import script_of
from .split import TEST_ROLES

TEACHER_ROLES = ("teacher test", "teacher training")
SECTIONS = {"test": "Modern test", "test candidate": "Modern test", "training": "Training lines",
            "validation": "Validation lines", "development": "Development lines", "excluded": "Excluded lines"}
HELD = "Held documents (yours to look at closely)"
OLD_STYLE = "Old-style (kept, not scored)"
OTHER_SCRIPTS = "Other scripts (kept, not scored)"
DOCUMENTS, MESSAGES = "Documents", "Messages"
MARK_ACTION = "confirm or retype the text on the new cut; that puts it back in the test"
KEPT_TEXT = "kept apart, not scored; nothing needed"
BROWSER_CHANNEL = "chromium"
NAMED_KINDS = ("cut fix", "choice")
# The desk holds data cards only (owner 2026-12-11: "the htr desk is not the replacement of the experiment cards");
# experiment cards keep their own pages (`ghtr card page`).
DATA_KINDS = ("read", "recheck", "testread", "cutfix", "doctag", "script", "document", "msg", "choice")   # choice: pick
# the variant; document (release 37): the doctag and script questions on one card, saving under their keys
PAGE_FILES = ("index.html", "store.js", "desk.js")        # with pictures/: what is published, nothing else
HINT_BATCH = 32
# The full page (release 36)
TYPED_FIELDS = ("text", "tag", "value", "note")            # the fields the owner types in: each has its label
PHONE = {"width": 390, "height": 844}                       # the page is checked and pictured at a phone's width
KIND_ORDER = ("testread", "recheck", "read", "choice", "cutfix", "document", "doctag", "script", "msg")   # in a chip
KIND_NAMES = {"testread": "test reading", "recheck": "re-check", "read": "reading", "choice": "pick the variant",
              "cutfix": "cut fix", "document": "document", "doctag": "document tag", "script": "script tag",
              "msg": "message"}
# The page's tasks (release 37, the owner 2026-12-13: "task buttons with counts on the home screen"), in this order:
# (task, words on its button, the card kinds it holds)
TASKS = (("read", "Read a line", ("read", "recheck", "testread")), ("cut", "Fix a cut", ("cutfix",)),
         ("document", "Document", ("document",)), ("choice", "Pick the variant", ("choice",)),
         ("messages", "Messages", ("msg",)))
TASK_OF = {kind: task for task, _, kinds in TASKS for kind in kinds}
MERGED = ("doctag", "script")       # a previous desk's document cards, merged into the document card (release 37)
DEFAULT_TITLE = "Georgian HTR Desk"  # the page's <title> when records/desk_page.toml names none (release 37)
# Release 38: the line pictures in sheets (the page holds at most 512 files): at most SHEET_SIZE pictures a sheet,
# stacked top to bottom, left-aligned, SHEET_GAP white pixels between two; a document card shows up to DOC_PICTURES.
SHEET_SIZE, SHEET_GAP, DOC_PICTURES = 24, 8, 3
# A sheet also closes before the next picture would take it past SHEET_BYTES (estimated from the members' own PNG
# sizes, ¾ of the budget a picture); a sheet still over SHEET_BYTES_MAX once encoded is split in two, again as needed
# (release 38 fix: real line pictures made a 24-picture sheet of 8.8 MB).
SHEET_BYTES_MAX = 8_000_000         # the desk's budget a picture (desk_production.DESK_BUDGET["picture_bytes"])
SHEET_BYTES = SHEET_BYTES_MAX * 3 // 4
SHEET_SLACK = 2                     # sheets beyond the fewest before the build packs them afresh (release 38 review)
NO_DOC_LINES = "No line of this document is on the desk."
HELD_DOC_LINES = "A held document: its lines are not on the desk; it is looked at as a whole."
SAVED_REASON = "the owner saved or flagged it"            # a scope reason that is the line's own save (desk scope)
PART_ORDER = ("open", "done", "messages")
SECTION_ORDER = (*dict.fromkeys(SECTIONS.values()), "Other lines", OLD_STYLE, OTHER_SCRIPTS, HELD, DOCUMENTS, MESSAGES)
NO_REGION = ("This line's picture is a fixed crop from the old test, with no place on its page: its cut cannot be "
             "moved here. If it is wrong, say so in the note.")
DOUBT = "\u2047"                    # the illegible mark (render's "??" question, release 36)
DRAG = (24, 18)                     # render's drag of every box: the first corner, in CSS pixels (inwards)
# Release 39 fix (the real desk, 1,333 cards in ~75 minutes): render's pointer drags, taps and walk steps go to the first
# RENDER_PER_SHAPE cards of each card shape; every other card's save is made by its own button on the page and checked
# the same way. A save is waited for SAVE_WAIT_MS (a shared server's browser is slow; 5 s missed four saves).
RENDER_PER_SHAPE = 3
SAVE_WAIT_MS = 30000
# Release 39 fix (second reader of 0a77c6e): a batch of saves in the page stops after MISSED_SAVES_STOP saves that never
# came; a save slower than SLOW_SAVE_S seconds is listed in render.json; render's one drag goes OUTWARD CSS pixels past
# a picture's edge; a read card's walk also takes its second finishing button (FINISH_ALSO) on the pointer.
MISSED_SAVES_STOP = 3
SLOW_SAVE_S = 5
OUTWARD = 12
FINISH_ALSO = {"read": "No text on this picture"}
SHAPE_JOIN = " | "


class DeskError(Exception):
    pass


@dataclass
class Desk:
    cards: dict                    # card id -> card
    counts: dict                   # "needs your action", "not yet read"
    record: dict                   # version, catalogue, sections, cards (for the next build and for verify)
    refresh: list                  # lines whose hint is of another cut
    held_out: dict                 # the current test's held-out lines by reason, with their population
    pictures: dict = field(default_factory=dict)   # picture path -> PNG bytes
    kinds: dict = field(default_factory=dict)
    tallies: dict = field(default_factory=dict)    # open, done, cut checks; open and done by kind (release 36)
    title: str = DEFAULT_TITLE                     # the page's <title> (release 37)
    picture_counts: dict = field(default_factory=dict)   # sheets, line pictures, regions (release 38)


# --- Card kinds -------------------------------------------------------------------------------------------------------

def load_kinds():
    return tomllib.loads(files("ghtr").joinpath("desk_cards.toml").read_text(encoding="utf-8"))


def button_card(kind, button):
    """The card a button's save names (its key's first part and the record's kind): its own, else its kind's."""
    return button.get("card") or kind["card"]


def check_data_kinds(kinds):
    for name, kind in kinds.items():
        cards = {kind.get("card")} | {b.get("card") for b in kind.get("buttons", []) if b.get("card")}
        if name not in DATA_KINDS or not cards <= set(DATA_KINDS):
            raise DeskError(f"card kind {name} is not a data card; the desk holds data cards only "
                            f"({', '.join(DATA_KINDS)}), experiment cards have their own pages")


def check_built_kinds(cards):
    """Every built card's kind, not only the kinds table: a data card, else the build stops before any render."""
    for card in cards.values():
        if card.get("kind") not in DATA_KINDS:
            raise DeskError(f"card {card['id']}: card kind {card.get('kind')} is not a data card; the desk holds data "
                            f"cards only ({', '.join(DATA_KINDS)})")


def check_kinds(kinds):
    for name, kind in kinds.items():
        if not str(kind.get("ask") or "").strip():
            raise DeskError(f"card kind {name} has no question (ask)")
        for button in kind["buttons"]:
            if not str(button.get("says") or "").strip():
                raise DeskError(f"button {button['label']} of {name} has no plain words (says)")
        typed = {"note"} | {f for b in kind["buttons"] for f in b["writes"]["fields"]
                            if f in TYPED_FIELDS and f not in (b["writes"].get("value") or {})}
        for name_ in sorted(typed):
            if not str((kind.get("labels") or {}).get(name_) or "").strip():
                raise DeskError(f"field {name_} of {name} has no label")
        labels = [b["label"] for b in kind["buttons"]]
        if len(labels) != len(set(labels)):
            raise DeskError(f"card kind {name} has two buttons of one label")
        if not any(b["writes"]["collection"] == "notes" for b in kind["buttons"]):
            raise DeskError(f"card kind {name} has no free note")
        if any(b.get("default") for b in kind["buttons"]):
            raise DeskError(f"card kind {name} has a button that looks pre-chosen")


def check_routes(kinds):
    """Every button's save has a route, and every route can be produced by a button (or names what writes it, as the
    import's route for the old desk's card answers does)."""
    rules = routing.load_rules()
    for name, kind in kinds.items():
        for button in kind["buttons"]:
            if button_card(kind, button) not in rules:
                raise DeskError(f"button {button['label']!r} of {name} writes {button_card(kind, button)}/…, which has "
                                "no route")
    made = {kind["card"] for kind in kinds.values()} | {button_card(k, b) for k in kinds.values() for b in k["buttons"]}
    for card, rule in rules.items():
        if card not in made and not rule.get("written_by"):
            raise DeskError(f"route {card}: no button writes it")


# --- Building ---------------------------------------------------------------------------------------------------------

def is_teacher_line(line):
    return line["role"] in TEACHER_ROLES


def answer_kinds(line):
    """The one card kind a line is answered on; none while its cut is stored turned."""
    if line.get("turned"):
        return []
    if line["role"] in TEST_ROLES:
        return ["testread"]
    if line["text"] is None and line["starting_text"] is not None:
        return ["recheck"]
    return ["read"]


def owner_text(line):
    if line["text"] is not None:
        return line["text"]
    return line["starting_text"]["text"] if line["starting_text"] else None


def section_of(line):
    """(section, group): sets kept apart first (old-style; other scripts by the scope table's group), then the role."""
    if line.get("state") == "old-style kept":
        return OLD_STYLE, line["doc"]
    text = owner_text(line)
    if text is not None and script_of(text) not in ("Georgian", "none", "mixed"):
        return OTHER_SCRIPTS, script_of(text)
    return SECTIONS.get(line["role"], "Other lines"), line["doc"]


def saved(line):
    return any(s["kind"] in ("answer", "flag") for s in line["saves"])


def desk_state(line):
    if line["text"] is None and line["starting_text"] is not None:
        return "needs a check"
    return "saved" if saved(line) else "not yet read"


def hint_of(line, hints, model=None):
    """The line's hint on its current cut, with the model's name when the hints name it; else "being refreshed"."""
    hint = hints.get(line["id"])
    if hint and hint["cut"] == line["current_cut"]:
        out = {"text": hint["text"], "model_sha256": hint["model_sha256"], "shown": True}
        if model:
            out["model"] = model
        return out
    return {"text": None, "shown": True, "status": "being refreshed"}


def refresh_queue(lines, hints):
    """The lines whose hint was made on another cut than their current one: shown "being refreshed", and queued for a
    new hint (the build's refresh list)."""
    return sorted(line["label"] for line in lines.values() if hint_of(line, hints).get("status") == "being refreshed")


def prefill_of(line, hint):
    """Never an agent's reading: the owner's earlier text, or the machine reader's hint, each with its source."""
    if line["text"] is not None:
        return None                                   # saved: the answer is shown, not a prefill
    if line["starting_text"] is not None:
        return {"text": line["starting_text"]["text"], "source": "owner", "note": "typed on an earlier picture"}
    if hint.get("text"):
        return {"text": hint["text"], "source": "machine", "model_sha256": hint["model_sha256"]}
    return None


def held_out_of(card, left):
    return f"{left['state']}: {left['reason']}" if left else None


def line_cards(line, hints, version_left, hint_model=None, region=None, variants=None, earlier=None, round_only=False,
               had_choice=False):
    """The line's cards: its one answer card (none while its cut is stored turned), its cut fix (with the page region
    to drag the box over, release 36), and a choice card when a second hints set reads it apart. A line on the desk only
    through a round (release 38) gets no cut fix, unless its cut is stored turned (then the cut fix is its only card)."""
    hint = hint_of(line, hints, hint_model)
    section, group = section_of(line)
    common = {"line": line["label"], "line_id": line["id"], "document": line["doc"], "section": section,
              "group": group, "about": line["label"], "cut": line["current_cut"],
              "picture": picture_path(line["id"])}       # flat and safe (release 35)
    kinds = answer_kinds(line)
    answer = {**common, "kind": kinds[0] if kinds else None, "role": "answer", "hint": hint, "prefill": prefill_of(line, hint),
              "desk_state": desk_state(line), "saved": "✓" if desk_state(line) == "saved" else None,
              "answer": ({"text": line["text"], "cut": line["current_cut"]} if line["text"] is not None else None),
              "mark": None, "action": None, "state": line.get("state"), "reason": line.get("reason"),
              "state_text": None}
    if line["role"] in TEST_ROLES:
        if line.get("state") == "old-style kept":
            answer["state_text"] = KEPT_TEXT
        else:
            answer["state_text"] = f"{line.get('state')}: {line.get('reason')}"
        if desk_state(line) == "needs a check":
            answer["mark"], answer["action"] = "!", MARK_ACTION
        answer["held_out"] = held_out_of(answer, version_left.get(line["id"]))
    cards = [{**answer, "id": f"{k}/{line['label']}"} for k in kinds]
    cut = {**common, "kind": "cutfix", "role": "cut", "id": f"cutfix/{line['label']}", "prefill": None, "hint": None,
           "mark": None, "action": None, "state_text": None, "region": None, "frame": None, "corners": None,
           "page_size": None, "no_region": None}
    if region is not None:                 # page_size: drags are held on the page (release 39 fix)
        cut.update(region=region_path(line["id"]), frame=region["frame"], corners=region["corners"],
                   page_size=region.get("page_size"))
    else:
        cut["no_region"] = NO_REGION
    if line.get("turned"):
        cut["mark"], cut["action"] = "!", f"the cut is stored turned {line['turned']} degrees; fix or confirm it"
    if not (round_only and kinds):
        cards.append(cut)
    # a choice card for a line not yet read; one the previous desk had stays, done, once the reading is saved (release
    # 38 review, finding 1: no card vanishes)
    if variants and kinds and (answer["desk_state"] != "saved" or had_choice):
        choice = choice_card(line, common, hints, hint_model, variants)
        if choice is not None:
            cards.append(choice)
    for card in cards:
        card["status"], card["done_what"] = status_of(card, line, earlier or {})
    return cards


READING_KINDS = ("read", "recheck", "testread")


def add_langcheck(made, line, langcheck):
    """The language check on the line's reading cards (release 39), when it checked the hint the card shows."""
    from .langcheck import card_block

    row = langcheck["lines"].get(line["id"])
    for card in made:
        hint = card.get("hint") or {}
        if card["kind"] in READING_KINDS and row and hint.get("text") and row["hint"]["text"] == hint["text"]:
            card["langcheck"] = card_block(row["hint"], langcheck["notes"].get(line["id"]))


def no_word_or_known(block):
    """What a block with no flagged word says: no word to check (only ⁇, digits, punctuation), or every word known."""
    return "no word to check" if block.get("words") == 0 else "✓ every word is known"


def saved_at(card, earlier):
    """The time of the save that made a card done (release 39: the Done side's order and time), from the catalogue's
    ledger: the card's own key, a reading card's other reading keys; a document card's script key alone (its tag
    saves do not make it done: review of release 39); None when unknown."""
    names = [card["card"]]
    if card["kind"] in READING_KINDS:
        names += list(READING_KINDS)
    if card["kind"] == "document":
        names = ["script"]
    times = [earlier[f"{n}/{card['about']}"].get("utc") for n in names if f"{n}/{card['about']}" in earlier]
    times = [t for t in times if t]
    return max(times) if times else None


def choice_card(line, common, hints, hint_model, variants):
    """Pick the variant (release 36): the two hints sets' readings of the line's current cut, when both are current and
    read it apart (NFC, as read)."""
    import unicodedata

    first, second = hint_of(line, hints, hint_model), hint_of(line, variants["hints"], variants.get("model"))
    texts = [h.get("text") for h in (first, second)]
    if any(t is None or not t.strip() for t in texts):
        return None
    if unicodedata.normalize("NFC", texts[0]) == unicodedata.normalize("NFC", texts[1]):
        return None
    by = [variants.get("main_by") or hint_model or "the desk's hints", variants.get("by") or "the second hints"]
    return {**common, "kind": "choice", "role": "choice", "id": f"choice/{line['label']}", "prefill": None,
            "hint": None, "mark": None, "action": None, "state_text": None,
            "candidates": [{"name": str(i + 1), "text": t, "by": b} for i, (t, b) in enumerate(zip(texts, by))]}


def owner_cut(line):
    """The line's current cut is the owner's: made from their cut fix, or checked by them ("Save cut" with the box
    unmoved: a cut fix on the current cut whose corners are that cut; the catalogue applies it as no change, the cuts
    route as any fix). -> "fixed", "checked" or None (release 36 review, finding 6)."""
    from .cuts import cut_id

    if any(c["cut"] == line["current_cut"] and str(c.get("by", "")).startswith("ledger") for c in line["cuts"]):
        return "fixed"
    for save in line.get("saves", ()):
        fields = save.get("fields") or {}
        if save.get("kind") != "cut fix" or save.get("held") or save.get("not_applied") or fields.get("unit"):
            continue
        if fields.get("on_cut") == line["current_cut"] and fields.get("corners") and \
                cut_id(fields["corners"]) == line["current_cut"]:
            return "checked"
    return None


def status_of(card, line, earlier):
    """(open | done | check | message, what was saved): an answer card is done when saved; a cut fix is open with a
    mark, done on the owner's own cut, else a check to make only if the box looks wrong; a choice is done when its key
    has a save for these candidates on this cut."""
    if card["role"] == "answer":
        return ("done", None) if card["desk_state"] == "saved" else ("open", None)
    if card["kind"] == "cutfix":
        if card.get("mark"):
            return "open", None
        mine = owner_cut(line)
        if mine == "fixed":
            return "done", "✓ your cut is this line's cut"
        return ("done", "✓ you checked this cut: it is right") if mine == "checked" else ("check", None)
    if card["kind"] == "choice":
        save = earlier.get(f"choice/{card['about']}")
        fields = (save or {}).get("fields") or {}
        texts = [c.get("text") for c in fields.get("candidates") or []]
        if save and fields.get("on_cut") == card["cut"] and texts == [c["text"] for c in card["candidates"]]:
            picked = next((c for c in card["candidates"] if c["name"] == fields.get("choice")), None)
            return "done", "✓ picked: " + (f"reading {picked['name']}: {picked['text']}" if picked else
                                           str(fields.get("choice")))
        if desk_state(line) == "saved":
            return "done", "✓ the reading was saved"
        return "open", None
    return "open", None


def document_status(card, earlier):
    """A document card is done when its script question has a save (release 37: a tag alone leaves it open)."""
    save = earlier.get(f"{'script' if card['kind'] == 'document' else card['kind']}/{card['about']}")
    if save is None:
        return "open", None
    fields = save.get("fields") or {}
    if card["kind"] == "doctag":
        return "done", f"✓ saved: {fields.get('tag')} = {fields.get('value')}"
    return "done", f"✓ saved: {fields.get('choice')}"


def place_parts(cards):
    """Each card's part of the page: open and done by status; a cut check stands with its line's answer card; the
    message box apart."""
    answer_part = {c["line_id"]: c["status"] for c in cards.values() if c.get("role") == "answer"}
    for card in cards.values():
        if card["status"] == "message":
            card["part"] = "messages"
        elif card["status"] == "check":
            card["part"] = answer_part.get(card.get("line_id"), "open")
        else:
            card["part"] = card["status"]


def tallies_of(cards):
    out = {"open": 0, "done": 0, "check": 0, "by kind": {}}
    for card in cards.values():
        if card["status"] in ("open", "done", "check"):
            out[card["status"]] += 1
            row = out["by kind"].setdefault(card["kind"], {"open": 0, "done": 0, "check": 0})
            row[card["status"]] += 1
    return out


# Release 39 fix (the real desk: two cut fixes' corners lay past their region picture, clamped at the page's edge, the
# handles out of reach): a region picture holds every corner with a margin of a handle's radius as shown on the
# narrowest card (REGION_MIN_CSS CSS pixels: a 320-pixel phone), or REGION_BOX_MARGIN of the box, the larger; past the
# page's edge it is REGION_PAD
REGION_MIN_CSS = 270
REGION_BOX_MARGIN = 0.02
REGION_PAD = (128, 128, 128)


def region_crop(page_bytes, outline):
    """The cut fix's region picture: the line with page around it (a line's height above and below, a tenth of its
    width at each side, as the named desk), widened so that every corner lies at least the margin inside it, padded
    with REGION_PAD past the page, downsized to SCREEN. -> (PNG bytes, frame {left, top, scale}): page pixel (x, y)
    lies at ((x - left) * scale, (y - top) * scale) of the picture."""
    import io
    import math

    from PIL import Image

    from .named_desk import SCREEN

    with Image.open(io.BytesIO(page_bytes)) as opened:
        page = opened.convert("RGB")
    xs = [p[0] for p in outline] if isinstance(outline[0], (list, tuple)) else [outline[0], outline[2]]
    ys = [p[1] for p in outline] if isinstance(outline[0], (list, tuple)) else [outline[1], outline[3]]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    mx, my = max(20, (x1 - x0) / 10), max(20, y1 - y0)
    left, top = max(0, int(x0 - mx)), max(0, int(y0 - my))
    right, bottom = min(page.width, int(x1 + mx) + 1), min(page.height, int(y1 + my) + 1)
    if (left, top, right, bottom) == (0, 0, page.width, page.height):       # never the whole page
        bottom = max(top + 1, bottom - 1)
    box = REGION_BOX_MARGIN * max(x1 - x0, y1 - y0)
    for _ in range(8):                         # the handle's margin grows with the picture it is shown in
        scale = min(1.0, SCREEN / max(right - left, bottom - top))
        shown = (right - left) * scale         # the picture's width in its own pixels
        need = max(page_handle() * max(1.0, shown / REGION_MIN_CSS) / scale, box) + 2 / scale
        wider = (min(left, math.floor(x0 - need)), min(top, math.floor(y0 - need)),
                 max(right, math.ceil(x1 + need) + 1), max(bottom, math.ceil(y1 + need) + 1))
        if wider == (left, top, right, bottom):
            break
        left, top, right, bottom = wider
    picture = Image.new("RGB", (right - left, bottom - top), REGION_PAD)
    inner = (max(0, left), max(0, top), min(page.width, right), min(page.height, bottom))
    if inner[0] < inner[2] and inner[1] < inner[3]:
        picture.paste(page.crop(inner), (inner[0] - left, inner[1] - top))
    scale = min(1.0, SCREEN / max(picture.size))
    if scale < 1.0:
        picture = picture.resize((max(1, round(picture.width * scale)), max(1, round(picture.height * scale))))
    out = io.BytesIO()
    picture.save(out, format="PNG")
    return out.getvalue(), {"left": left, "top": top, "scale": scale}


def cut_region(cfg, line, pages):
    """The cut fix's picture (release 36): the line with page around it (region_crop: every corner inside with a
    handle's margin, release 39 fix), as JPEG, with where it lies on the page and the current cut's four corners in page
    pixels; None for a fixed crop with no place on its page."""
    import io

    from PIL import Image

    from .cuts import corners
    from .named_desk import frame_corners

    if oldtest.frozen(line) and not (line.get("old_test") or {}).get("box"):
        return None                                   # a frozen crop with no box on its page
    outline = frame_corners(line, {"left": 0, "top": 0, "scale": 1.0})
    page = (pages / line["page_names"][0]).read_bytes()
    data, frame = region_crop(page, outline)
    with Image.open(io.BytesIO(page)) as opened:
        page_size = list(opened.size)
    with Image.open(io.BytesIO(data)) as opened:
        out = io.BytesIO()
        opened.convert("RGB").save(out, format="JPEG", quality=85)
    # the corners of the catalogue's current outline, whole page pixels (cuts.corners), as the box starts
    return {"bytes": out.getvalue(), "frame": frame, "corners": corners(frame_corners(line, frame)),
            "page_size": page_size}


def pixels_sha(image):
    """The hash of a picture's decoded pixels (RGB) with its size: what a sheet's box must hold."""
    import hashlib

    rgb = image.convert("RGB")
    return hashlib.sha256(f"{rgb.width}x{rgb.height}:".encode("ascii") + rgb.tobytes()).hexdigest()


def _fits(members, line_id, sizes):
    """One more picture still within a sheet: fewer than SHEET_SIZE, and its bytes within SHEET_BYTES (an empty sheet
    takes any picture)."""
    return not members or (len(members) < SHEET_SIZE
                           and sum(sizes.get(i, 0) for i in members) + sizes.get(line_id, 0) <= SHEET_BYTES)


def _fresh_groups(line_ids, sizes):
    groups = [[]]
    for line_id in line_ids:
        if not _fits(groups[-1], line_id, sizes):
            groups.append([])
        groups[-1].append(line_id)
    return {f"new-{n:04d}": g for n, g in enumerate(groups) if g}


def assign_sheets(line_ids, before=None, sizes=None):
    """The line ids (in the build's order) in sheet groups, each closed at SHEET_SIZE pictures or before the next
    would pass SHEET_BYTES (`sizes`: {line id: PNG bytes}): each staying line keeps its group in the previous recorded
    desk (`before`: {line id: its sheet}) unless that group must split, a new line takes the first group with room, so
    a line entering or leaving changes only its own sheet; packed afresh when that would need more than SHEET_SLACK
    sheets beyond a fresh packing (release 38 review, finding 5; release 38 fix). -> {group: [line ids]}."""
    before, sizes = before or {}, sizes or {}
    kept, new = {}, []
    for line_id in line_ids:
        if line_id in before:
            kept.setdefault(str(before[line_id]), []).append(line_id)
        else:
            new.append(line_id)
    groups = {}
    for g in sorted(kept):
        members = []
        for line_id in kept[g]:
            (members.append if _fits(members, line_id, sizes) else new.append)(line_id)
        groups[g] = members
    order = {line_id: n for n, line_id in enumerate(line_ids)}
    fresh = 0
    for line_id in sorted(new, key=order.get):
        g = next((g for g in groups if _fits(groups[g], line_id, sizes)), None)
        if g is None:
            while f"new-{fresh:04d}" in groups:
                fresh += 1
            g = f"new-{fresh:04d}"
            groups[g] = []
        groups[g].append(line_id)
    groups = {g: sorted(v, key=order.get) for g, v in groups.items() if v}
    again = _fresh_groups(line_ids, sizes)
    if len(groups) > len(again) + SHEET_SLACK:
        return again
    return {g: groups[g] for g in sorted(groups, key=lambda g: order[groups[g][0]])}


def pack_sheets(groups):
    """[[(line id, picture bytes)]] one list a sheet -> ({sheet path: PNG bytes}, {line id: box}): each sheet's
    pictures stacked top to bottom (each at its own size, left-aligned, SHEET_GAP white pixels between two), named by
    its content hash; a box is {sheet, x, y, w, h, sheet_w, sheet_h} (release 38). Each line's own picture hash is
    recorded apart, by the build (desk.json line_pictures)."""
    import hashlib
    import io

    from PIL import Image

    sheets, boxes = {}, {}
    todo = [list(g) for g in groups if g]
    while todo:
        pictures = todo.pop(0)
        part = []
        for line_id, data in pictures:
            with Image.open(io.BytesIO(data)) as opened:
                part.append((line_id, opened.convert("RGB")))
        width = max(im.width for _, im in part)
        height = sum(im.height for _, im in part) + SHEET_GAP * (len(part) - 1)
        sheet = Image.new("RGB", (width, height), (255, 255, 255))
        placed, y = [], 0
        for line_id, im in part:
            sheet.paste(im, (0, y))
            placed.append((line_id, {"x": 0, "y": y, "w": im.width, "h": im.height}))
            y += im.height + SHEET_GAP
        out = io.BytesIO()
        sheet.save(out, format="PNG")
        data = out.getvalue()
        if len(data) > SHEET_BYTES_MAX and len(pictures) > 1:      # over the budget once encoded: in two, in order
            half = len(pictures) // 2
            todo[:0] = [pictures[:half], pictures[half:]]
            continue
        rel = f"pictures/sheet-{hashlib.sha256(data).hexdigest()[:20]}.png"
        sheets[rel] = data
        for line_id, box in placed:
            boxes[line_id] = {"sheet": rel, **box, "sheet_w": width, "sheet_h": height}
    return sheets, boxes


def came_by_round(line, scope, before_by_round=()):
    """A line on the desk only through a round (release 38): its reasons other than its own save are round reasons
    only; with no such reason now, as it came on in the previous recorded desk (`before_by_round`: its line ids)."""
    if scope is None:
        return False
    others = [r for r in scope["lines"].get(line["id"], []) if r != SAVED_REASON]
    if others:
        return all(r.startswith("round: ") for r in others)
    return line["id"] in before_by_round


def round_lines_of(previous):
    """The line ids that came on through a round in a previous desk record (its cards' came_by, else their scope)."""
    out = set()
    for card in ((previous or {}).get("cards") or {}).values():
        reasons = [r for r in (card.get("scope") or "").split("; ") if r and r != SAVED_REASON]
        if card.get("came_by") == "round" or (reasons and all(r.startswith("round: ") for r in reasons)):
            out.add(card.get("line_id"))
    return out


def place_cards(cards, version):
    """Section → group → chip N (desk vN), chips counted within each section and group in a fixed order."""
    counters, chips = {}, {}
    for card in sorted(cards.values(), key=lambda c: (c["section"], c["group"], c.get("line") or c["id"], c["id"])):
        key = (card["section"], card["group"])
        unit = (*key, card.get("line") or card["id"])          # a line's cards share its chip
        if unit not in chips:
            counters[key] = counters.get(key, 0) + 1
            chips[unit] = counters[key]
        card["chip"] = chips[unit]
        card["place"] = f"{card['section']} → {card['group']} → chip {card['chip']} (desk v{version})"
        card["title"] = card.get("line") or card["about"]


def check_one_card_per_line(line, made):
    """Exactly one answer card per line, except a line whose cut is stored turned: none until the cut is fixed."""
    ids = [c["id"] for c in made if c.get("role") == "answer"]
    if len(ids) != (0 if line.get("turned") else 1):
        raise DeskError(f"{line['label']} is answerable on two cards: {', '.join(ids)}" if ids else
                        f"{line['label']} has no answer card")


def check_teacher(built, lines):
    for card in built.cards.values():
        line = lines.get(card.get("line_id"))
        if line is not None and line["role"] in TEACHER_ROLES:
            raise DeskError(f"card {card['id']} asks the teacher")


def check_prefills(built):
    for card in built.cards.values():
        prefill = card.get("prefill")
        if prefill is not None and prefill.get("source") not in ("owner", "machine"):
            raise DeskError(f"{card.get('line') or card['id']}: a prefill without its source")


def sections_against(previous, cards, removals, left=()):
    """Per section, cards in and out against the previous desk; a shrink needs a valid recorded removal, or a recorded
    exit of its line from the desk's scope (`left`: those cards)."""
    before = (previous or {}).get("cards", {})
    # release 37: a previous doctag/<doc> or script/<doc> is merged when document/<doc> is built, not a shrink
    merged = {i for i in before if i not in cards and i.partition("/")[0] in MERGED
              and f"document/{i.partition('/')[2]}" in cards}
    valid = {r["card"] for r in removals} | set(left) | merged
    sections = {}
    for card in cards.values():
        sections.setdefault(card["section"], {"cards": 0, "in": 0, "out": 0})["cards"] += 1
        if previous and card["id"] not in before:
            sections[card["section"]]["in"] += 1
    for card_id, old in before.items():
        if card_id not in cards:
            row = sections.setdefault(old["section"], {"cards": 0, "in": 0, "out": 0})
            row["out"] += 1
            if card_id in merged:
                row["merged"] = row.get("merged", 0) + 1
    for name, row in sections.items():
        unexplained = [i for i, old in before.items() if i not in cards and old["section"] == name and i not in valid]
        if unexplained:
            raise DeskError(f"{name} shrinks by {len(unexplained)} cards without a recorded reason")
    return sections


def check_removals(previous, removals):
    before = (previous or {}).get("cards", {})
    for removal in removals:
        if not all(removal.get(k) for k in ("card", "title", "place", "words")):
            raise DeskError("a removal names its card by title and place, with the owner's words")
        old = before.get(removal["card"])
        if old is None:
            raise DeskError(f"refuses to remove {removal['card']}: it is not on the desk")
        if old["section"] == "Modern test":
            raise DeskError(f"refuses to remove {removal['card']}: it holds a test line ({old['line']})")
        if old.get("desk_state") == "not yet read":
            raise DeskError(f"refuses to remove {removal['card']}: it holds an open line ({old['line']})")


HELD_OUT_NO_LINE = "a held-out test line with no catalogue line"


def resolve_left_out(lines, left_out):
    """The version's held-out entries matched to catalogue lines (by id, else by label: the old test's kept-out lines
    carry their label as id) -> ({line id: entry} of the test lines the desk shows, {reason: count} of the rest, stated
    apart: no catalogue line, a teacher line, a line now of another role)."""
    by_label = {x["label"]: i for i, x in lines.items()}
    matched, apart = {}, {}
    for entry in left_out:
        line_id = entry["id"] if entry["id"] in lines else by_label.get(entry.get("label"))
        line = lines.get(line_id)
        if line is None:
            reason = HELD_OUT_NO_LINE
        elif is_teacher_line(line):
            reason = "a held-out teacher line (nothing is asked of the teacher)"
        elif line["role"] not in TEST_ROLES:
            reason = f"a held-out test line whose line is now {line['role']}"
        else:
            matched[line_id] = entry
            continue
        apart[reason] = apart.get(reason, 0) + 1
    return matched, apart


def screen_png(data):
    """A card's picture at most SCREEN pixels on its longer side (the named desk's rule), as PNG; the hints read the
    full crop."""
    import io

    from PIL import Image

    from .named_desk import SCREEN

    with Image.open(io.BytesIO(data)) as opened:
        if max(opened.size) <= SCREEN:
            return data
        scale = SCREEN / max(opened.size)
        picture = opened.convert("RGB").resize((max(1, round(opened.width * scale)),
                                                max(1, round(opened.height * scale))))
    out = io.BytesIO()
    picture.save(out, format="PNG")
    return out.getvalue()


def check_held_out(cards, version_name, version_left):
    counted = {}
    for card in cards.values():
        if card.get("held_out"):
            state = card["held_out"].split(":")[0]
            counted[state] = counted.get(state, 0) + 1
    recorded = {}
    for left in version_left.values():
        recorded[left["state"]] = recorded.get(left["state"], 0) + 1
    if counted != recorded:
        raise DeskError(f"held-out lines differ from {version_name}'s record: desk {counted}, record {recorded}")
    return counted


def build(cfg, catalogue, tests_home, hints, previous=None, removals=(), scope=None, left=(), hint_model=None,
          variants=None, earlier=None, langcheck=None):
    """The desk's data. `scope` (release 32): {"lines": {line id: [reasons]}, "out": {reason: count}}; only its lines
    get cards (each card says why it is on the desk), only their documents get document cards; None: every line.
    `left`: card ids that may leave with a recorded reason (a line leaving the scope). Release 36: `hint_model` names the
    hints' model; `variants` ({"hints", "model", "by", "main_by"}) is a second hints set whose different readings make
    choice cards; `earlier` ({key: the latest save of that key in the catalogue's ledger}) marks cards done. Release 39:
    `langcheck` ({"lines": {line id: its check}, "notes": {line id: Claude's note}}) puts the language check on the
    reading cards whose hint it checked."""
    kinds = load_kinds()
    check_data_kinds(kinds)
    check_kinds(kinds)
    check_routes(kinds)
    check_removals(previous, removals)
    version = (previous or {}).get("version", 0) + 1
    current = testset.current(tests_home)
    left_out = testset.read_version(tests_home, current)[1]["left_out"] if current else []
    version_left, held_apart = resolve_left_out(catalogue.lines, left_out)
    pages, cards, refresh, pictures = page_store(cfg), {}, [], {}
    _, crops = oldtest.read_input(cfg)
    lines = sorted(catalogue.lines.values(), key=lambda x: x["label"])
    held_docs = sorted({x["doc"] for x in lines if x["role"] == "held"})
    built_lines = [x for x in lines if not is_teacher_line(x) and x["role"] != "held"]   # held: by document only
    if scope is not None:
        built_lines = [x for x in built_lines if x["id"] in scope["lines"]]
    line_pictures, by_round = [], round_lines_of(previous)
    for line in built_lines:
        round_only = came_by_round(line, scope, by_round)
        # a round line has no cut fix, so no region (but a turned one, whose cut fix is its only card)
        region = cut_region(cfg, line, pages) if not (round_only and answer_kinds(line)) else None
        made = line_cards(line, hints, version_left, hint_model, region, variants, earlier, round_only,
                          f"choice/{line['label']}" in ((previous or {}).get("cards") or {}))
        if langcheck is not None:
            add_langcheck(made, line, langcheck)
        check_one_card_per_line(line, made)
        for card in made:
            if scope is not None:
                card["scope"] = "; ".join(scope["lines"][line["id"]])
            if round_only:
                card["came_by"] = "round"
            cards[card["id"]] = card
        line_pictures.append((line["id"], screen_png(oldtest.current_picture(line, pages, crops))))
        if region is not None and any(c["kind"] == "cutfix" for c in made):     # a round-only line has no region
            pictures[region_path(line["id"])] = region["bytes"]
    regions = len(pictures)
    import io

    from PIL import Image

    line_hashes = {}                                     # each line's own picture, hashed from its source (finding 4)
    for line_id, data in line_pictures:
        with Image.open(io.BytesIO(data)) as opened:
            line_hashes[line_id] = pixels_sha(opened)
    by_id = dict(line_pictures)
    groups = assign_sheets([i for i, _ in line_pictures], (previous or {}).get("sheet_groups"),
                           {i: len(data) for i, data in line_pictures})
    sheets, boxes = pack_sheets([[(i, by_id[i]) for i in ids] for ids in groups.values()])   # the pictures in sheets
    pictures.update(sheets)
    for card in cards.values():
        card["picture"] = boxes[card["line_id"]]
    refresh = refresh_queue({x["id"]: x for x in built_lines}, hints)
    docs = {p["doc"] for p in catalogue.pages.values()}
    if scope is not None:              # the documents of the desk's lines, the held ones, those with a document save
        docs = ({x["doc"] for x in built_lines} | set(held_docs) | set(scope.get("documents", ()))) & docs
    for doc in sorted(docs):          # one card per document (release 37): the script question and the tag together
        card = {"id": f"document/{doc}", "kind": "document", "role": "document", "document": doc, "about": doc,
                "section": HELD if doc in held_docs else DOCUMENTS, "group": doc, "prefill": None, "mark": None}
        card["status"], card["done_what"] = document_status(card, earlier or {})
        shown = [x["id"] for x in built_lines if x["doc"] == doc][:DOC_PICTURES]   # the desk's own lines of it
        card["pictures"] = [boxes[i] for i in shown]
        card["picture_lines"] = shown                 # the line each picture stands for (render checks the box)
        if not shown:
            card["no_pictures"] = HELD_DOC_LINES if doc in held_docs else NO_DOC_LINES
        tag = ((earlier or {}).get(f"doctag/{doc}") or {}).get("fields") or {}
        if tag.get("tag"):                      # the latest saved tag, beside the script state (release 37 review)
            card["tag_saved"] = f"saved tag: {tag['tag']} = {tag.get('value')}"
        cards[card["id"]] = card
    cards["msg/box"] = {"id": "msg/box", "kind": "msg", "role": "message", "about": "box", "section": MESSAGES,
                        "group": "the owner", "prefill": None, "mark": None, "status": "message", "done_what": None}
    for card in cards.values():
        card["card"] = kinds[card["kind"]]["card"] if card["kind"] in kinds else card["kind"]
        card["task"] = TASK_OF.get(card["kind"])
        card["saved_at"] = saved_at(card, earlier or {}) if card.get("status") in ("done", "check") else None
    check_built_kinds(cards)
    place_cards(cards, version)
    place_parts(cards)
    test_lines = [x for x in lines if x["role"] in TEST_ROLES]
    held = check_held_out(cards, current, version_left)
    counts = {"needs your action": sum(1 for c in cards.values() if c.get("mark") == "!"),
              "not yet read": sum(1 for c in cards.values() if c.get("desk_state") == "not yet read"),
              "held documents": len(held_docs), "held lines": sum(1 for x in lines if x["role"] == "held")}
    top = []
    if scope is not None:
        off = sum(scope["out"].values())
        counts["not on the desk"] = off
        counts["not on the desk text"] = f"{off} catalogue lines not on the desk"
        top.append(counts["not on the desk text"])
        top += [f"{n} {reason}, apart" for reason, n in sorted(scope.get("apart", {}).items())]
    top += [f"{n} held out: {reason}" for reason, n in sorted(held_apart.items())]
    if top:                                     # said at the top of the page; a desk with nothing apart has none
        counts["top"] = top
    record = {"version": version, "package": release.stamp(), "test_version": current,
              "catalogue": {k: catalogue.record[k] for k in ("ledger_head", "ledger_count")},
              "sections": sections_against(previous, cards, removals, left), "removals": list(removals),
              "cards": {i: {k: c.get(k) for k in ("section", "line", "line_id", "place", "state", "desk_state",
                                                    "scope", "came_by")}
                        for i, c in cards.items()},
              "line_pictures": line_hashes,
              "sheet_groups": {i: box["sheet"] for i, box in boxes.items()}}     # its sheet, after any split
    built = Desk(cards, counts, record, refresh,
                 {"lines": held, "of": f"of the {len(test_lines)} test-document lines", "version": current,
                  **({"apart": held_apart} if held_apart else {})},
                 pictures, kinds, tallies_of(cards),
                 picture_counts={"sheets": len(sheets), "line pictures": len(line_pictures), "regions": regions})
    check_teacher(built, catalogue.lines)
    check_prefills(built)
    return built


def make_hints(model, catalogue, cfg, batch=HINT_BATCH, only=None):
    """The best model's reading of every line's current picture: {line id: {cut, text, model_sha256}}; read in batches
    of `batch` pictures, at most one batch's pictures held at a time (release 31)."""
    pages = page_store(cfg)
    _, crops = oldtest.read_input(cfg)
    from io import BytesIO

    from PIL import Image

    out, sha = {}, model.hash()
    lines = [x for x in catalogue.lines.values() if only is None or x["id"] in only]     # only: the desk's scope
    for start in range(0, len(lines), batch):
        part = lines[start:start + batch]
        pictures = [Image.open(BytesIO(oldtest.current_picture(line, pages, crops))) for line in part]
        texts = model.read(pictures)
        if len(texts) != len(part):
            raise DeskError(f"the model gave {len(texts)} readings for {len(part)} lines")
        for line, text in zip(part, texts):
            out[line["id"]] = {"cut": line["current_cut"], "text": text, "model_sha256": sha}
    return out


# --- Verify against an export -----------------------------------------------------------------------------------------

def verify(cfg, export_path, desk_record, ledger_home, catalogue):
    """What the page holds against what the build made, the ledger holds and the catalogue now says."""
    rules = routing.load_rules()
    held = {r["id"] for r in ledger.read(ledger_home)}
    report = {"unrouted saves": [], "not in the ledger": [], "state differs": []}
    for save in ledger.read_export(export_path):
        if routing.route(save["key"], rules)["target"] == "unrouted":
            report["unrouted saves"].append(save["key"])
        elif ledger.identity(save) not in held:
            report["not in the ledger"].append(f"{save['key']} at {save['at']}")
    for card in desk_record["cards"].values():
        line = catalogue.lines.get(card.get("line_id"))
        if card.get("state") and line is not None and line.get("state") != card["state"]:
            report["state differs"].append(f"{card['place']}: the page shows {card['state']}, the catalogue says "
                                           f"{line.get('state')}")
    return report


# --- The page: write, render, trace, publish --------------------------------------------------------------------------

def page_order(card):
    """Open cards first, then done ones, then the message box; within a part by section → group → chip, a line's
    cards in a fixed order."""
    kind = KIND_ORDER.index(card["kind"]) if card["kind"] in KIND_ORDER else len(KIND_ORDER)
    part = PART_ORDER.index(card.get("part")) if card.get("part") in PART_ORDER else 0
    return part, section_rank(card["section"]), card["section"], card["group"], card.get("chip") or 0, kind, card["id"]


def section_rank(section):
    """The page's order of sections: the test first, the lines by role, the sets kept apart, documents, messages."""
    return SECTION_ORDER.index(section) if section in SECTION_ORDER else len(SECTION_ORDER)


def page_data(built):
    sections = sorted({c["section"] for c in built.cards.values() if c["section"] != MESSAGES}, key=section_rank)
    return {"cards": sorted(built.cards.values(), key=page_order), "kinds": built.kinds,
            "counts": built.counts, "held_out": built.held_out, "version": built.record["version"],
            "tallies": built.tallies, "kind_names": KIND_NAMES, "tasks": [list(t) for t in TASKS],
            "sections": sections}


def write(folder, built):
    """The page's files: index.html with the desk's data inside and its <title> (release 37: the page record's, so the
    host's title rule leaves it as built), desk.js, the line pictures, desk.json."""
    import html
    folder = Path(folder)
    (folder / "pictures").mkdir(parents=True)
    nested = [rel for rel in built.pictures if rel.count("/") != 1 or not rel.startswith("pictures/")]
    if nested:                                       # release 35: a picture lies directly in pictures/
        raise ValueError(f"{nested[0]}: not a flat picture name under pictures/")
    for rel, data in built.pictures.items():
        (folder / rel).write_bytes(data)
    data = json.dumps(page_data(built), ensure_ascii=False).replace("<", "\\u003c")   # no "<" at all (review)
    template = files("ghtr").joinpath("desk_page", "index.html").read_text(encoding="utf-8")
    page = template.replace("__DESK_TITLE__", html.escape(built.title or DEFAULT_TITLE, quote=False))
    (folder / "index.html").write_text(page.replace("__DESK_DATA__", data), encoding="utf-8")
    for name in ("desk.js", "store.js"):        # the page's store ships with the package (release 31)
        (folder / name).write_text(files("ghtr").joinpath("desk_page", name).read_text(encoding="utf-8"),
                                   encoding="utf-8")
    (folder / "desk.json").write_text(json.dumps(built.record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def desk_json_sha(folder):
    import hashlib

    path = Path(folder) / "desk.json"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def page_files(folder):
    """{served path: sha256} of the page's files (index.html, store.js, desk.js, pictures/...), what is published."""
    import hashlib

    folder = Path(folder)
    rels = [name for name in PAGE_FILES if (folder / name).is_file()]
    if (folder / "pictures").is_dir():
        rels += sorted(p.relative_to(folder).as_posix() for p in (folder / "pictures").rglob("*") if p.is_file())
    return {rel: hashlib.sha256((folder / rel).read_bytes()).hexdigest() for rel in rels}


def browser_temp_parent():
    """Where the browser's temporary root is made: /tmp when it is a writable directory (short and local on Linux and
    macOS; a job's temporary folder may be a long path on a network file system, where Chromium cannot start), else the
    inherited temporary folder (release 10)."""
    import os
    import tempfile

    return "/tmp" if os.path.isdir("/tmp") and os.access("/tmp", os.W_OK) else tempfile.gettempdir()


@contextmanager
def playwright_session():
    """The browser library's session with its temporary folders (the browser's profile and artifacts) in a folder of
    its own, removed at the end, also when the browser fails to start (release 9: no leftovers in the temp folder)."""
    import os
    import tempfile

    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory(prefix="ghtr-browser-", dir=browser_temp_parent()) as scratch:
        saved = os.environ.get("TMPDIR")
        os.environ["TMPDIR"] = scratch                 # the library's driver takes it when it starts
        try:
            with sync_playwright() as p:
                yield p
        finally:
            if saved is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = saved


def browser(playwright):
    try:
        return playwright.chromium.launch(channel=BROWSER_CHANNEL)
    except Exception as e:                      # the browser's own error says what is missing
        raise DeskError(f"the headless browser is missing ({str(e).splitlines()[0]}); install it with: "
                        f"playwright install chromium") from None


FOUND = """els => els.map(e => ({id: e.dataset.card, text: e.innerText,
  note: !!e.querySelector('textarea.note'),
  picture: !!e.querySelector('img') && [...e.querySelectorAll('img')].every(i => i.naturalWidth > 0),
  box: !!e.querySelector('svg polygon.outline'), handles: e.querySelectorAll('svg.drag [data-handle]').length,
  kind: e.dataset.kind, status: e.dataset.status,
  part: e.closest('[data-part]') ? e.closest('[data-part]').dataset.part : null,
  pressed: e.querySelectorAll('[aria-pressed=true],[checked]').length,
  ask: e.querySelector('.ask') ? e.querySelector('.ask').innerText.trim() : '',
  place: e.querySelector('.place') ? e.querySelector('.place').innerText : '',
  section: e.firstElementChild && e.firstElementChild.classList.contains('section-label') &&
    getComputedStyle(e.firstElementChild).display !== 'none' ? e.firstElementChild.textContent.trim() : null,
  unlabelled: [...e.querySelectorAll('input, textarea, select')].filter(f => {
    const l = f.id && document.querySelector('label[for="' + f.id + '"]');
    return !(l && l.innerText.trim()); }).map(f => f.name || f.tagName.toLowerCase()),
  wordless: [...e.querySelectorAll('button[data-label]')].filter(b => {
    const d = document.getElementById(b.getAttribute('aria-describedby'));
    return !(d && d.innerText.trim()); }).map(b => b.dataset.label)}))"""
CAPTURE = """window.__saves = [];
window.__latency = [];
window.__pressed = null;
document.addEventListener("click", () => { window.__pressed = performance.now(); }, true);
window.deskStore = {
  log: async (s) => { const c = JSON.parse(JSON.stringify(s)); window.__saves.push(c);
    window.__latency.push([c.key, window.__pressed === null ? null : performance.now() - window.__pressed]); },
  current: async (s) => {},
};"""


def save_report(latency):
    """[(key, ms from the last press)] -> {"count", "slowest", "over 5 s"} (release 39 fix: every save's latency in
    render.json, a save over SLOW_SAVE_S listed)."""
    known = sorted(((k, ms / 1000) for k, ms in latency if ms is not None), key=lambda x: -x[1])
    row = lambda k, sec: {"key": k, "seconds": round(sec, 3)}                      # noqa: E731
    return {"count": len(latency), "slowest": [row(k, sec) for k, sec in known[:5]],
            "over 5 s": [row(k, sec) for k, sec in known if sec > SLOW_SAVE_S]}


def _selector(card_id):
    return f"[data-card={json.dumps(card_id)}]"


def render(folder):
    """Run the page's own JavaScript over every card in the headless browser at a phone's width; -> {"rendered",
    "problems", "shown", "checked", ...}. Every card of every kind is checked (release 36: labels, words, question,
    place, hint, drag box, part), the page must not scroll sideways, and every cut fix's box is dragged and every
    variant tapped with a recording store: each save must route and carry what the drag or tap gave."""
    folder = Path(folder)
    data = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    rendered_files = page_files(folder)                # the files this render read, for the publish set
    rendered_desk = desk_json_sha(folder)
    page_cards = json.loads(_page_data_text(folder))
    cards = {c["id"]: c for c in page_cards["cards"]}
    with playwright_session() as p:
        b = browser(p)
        page = b.new_page(viewport=PHONE)
        page.add_init_script(CAPTURE)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto((folder / "index.html").resolve().as_uri() + ALL_VIEW)   # every card shown (release 37)
        try:
            page.wait_for_function("window.__deskReady === true", timeout=30000)
        except Exception:                        # a page whose script stopped: every card unrendered, the error said
            b.close()
            return _write_render(folder, {"rendered": [], "problems": [
                f"the page's script did not finish: {'; '.join(errors) or 'no error reported'}"] + [
                f"{i}: not rendered" for i in sorted(data["cards"])], "shown": {}, "checked": {"dragged": 0, "tapped": 0,
                                                                                               "asked": 0, "every choice on": {}},
                "saves": save_report([]), "files": rendered_files, "desk_json": rendered_desk})
        page.wait_for_function("[...document.images].every(i => i.complete)")
        found = page.eval_on_selector_all(".card", FOUND)
        wide = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        tally = page.evaluate("Object.fromEntries([...document.querySelectorAll('#tally [data-tally]')]"
                              ".map(e => [e.dataset.tally, Number(e.querySelector('.n').innerText)]))")
        started = time.monotonic()
        controls = control_checks(page, page_cards["cards"], page_cards.get("kinds") or {})
        checked, acted = interact(page, cards, page_cards.get("kinds") or {})
        acted = controls + acted
        walk = checked.pop("walk seconds", 0.0)
        saves = save_report(checked.pop("save latency", []))
        seconds = {"cards": round(time.monotonic() - started - walk, 1), "walk": walk, "pictures": 0.0}
        if any(isinstance(c.get("picture"), dict) for c in cards.values()):      # sheets (release 38)
            started = time.monotonic()
            shown, more = picture_checks(b, folder, page_cards)
            checked.update(shown)
            acted += more
            seconds["pictures"] = round(time.monotonic() - started, 1)
        b.close()
    rendered = [f["id"] for f in found]
    problems = [f"{i}: not rendered" for i in sorted(set(data["cards"]) - set(rendered))]
    problems += [f"{f['id']}: no free note" for f in found if not f["note"]]
    problems += [f"{f['id']}: a button looks pre-chosen" for f in found if f["pressed"]]
    # the desk for named lines: picture and box (its "choice" is not the full page's pick-the-variant card, whose cards
    # carry their part of the page)
    named = [f for f in found if f["kind"] in NAMED_KINDS and "part" not in cards.get(f["id"], {})]
    pictured = [f for f in found if f in named or cards.get(f["id"], {}).get("picture")]
    problems += [f"{f['id']}: no picture" for f in pictured if not f["picture"]]      # release 35 review: every card
    problems += [f"{f['id']}: no box" for f in named if not f["box"]]
    for f in found:
        card = cards.get(f["id"], {})
        problems += [f"{f['id']}: {why}" for why in unseen(card, f["text"])]
        if "part" in card:                       # a card of the full page (release 36); the named desk has its own
            problems += [f"{f['id']}: {why}" for why in page_checks(card, f, page_cards.get("version"))]
    if wide[0] > wide[1]:
        problems.append(f"the page scrolls sideways at {wide[1]} px ({wide[0]} px wide)")
    if "tallies" in page_cards:                  # counted over the cards the page rendered (an unrendered one is said)
        built = {k: sum(1 for f in found if cards.get(f["id"], {}).get("status") == k) for k in ("open", "done", "check")}
        if built != {k: tally.get(k) for k in built}:
            problems.append(f"the tallies say {tally}, the build {built}")
    problems += acted + too_few(cards, checked)
    problems += [f"{x['key']}: the save took {x['seconds']} s (over {SLOW_SAVE_S} s)" for x in saves["over 5 s"]]
    if errors:
        problems.append(f"the page's script failed: {'; '.join(errors)}")
    return _write_render(folder, {"rendered": rendered, "problems": problems,
                                  "shown": {f["id"]: f["text"] for f in found}, "checked": checked,
                                  "seconds": seconds, "saves": saves, "files": rendered_files,
                                  "desk_json": rendered_desk})


# A frame's shape, offsets and sheet size at a phone's width may differ from its box by at most this many pixels: under
# the white gap between two pictures (SHEET_GAP), so no neighbour can show (release 38 fix)
FRAME_TOLERANCE = 0.5
# every shown picture frame placed by pixels for its present width (the page's ResizeObserver; release 38 fix)
PLACED = """() => [...document.querySelectorAll('.sheetpic')].every(f => !f.offsetWidth
  || f.dataset.placed === 'by percentages' || f.dataset.placed === String(f.getBoundingClientRect().width))"""
FRAMES = """() => [...document.querySelectorAll('.card .sheetpic')].map(f => {
  const r = f.getBoundingClientRect(), i = f.querySelector('img').getBoundingClientRect();
  return {card: f.closest('.card').dataset.card, box: f.dataset.box.split(',').map(Number),
          frame: [r.width, r.height], img: [i.left - r.left, i.top - r.top, i.width, i.height]}; })"""


IN_PLACE = """([sel, i]) => { const f = document.querySelectorAll(sel)[i]; if (!f) return false;
  f.scrollIntoView({block: 'center'}); f.style.left = '0px'; f.style.top = '0px';
  const r = f.getBoundingClientRect();
  f.style.left = (Math.ceil(r.left) - r.left) + 'px'; f.style.top = (Math.ceil(r.top) - r.top) + 'px';
  return true; }"""
RESTORE = """([sel, i]) => { const f = document.querySelectorAll(sel)[i]; f.style.left = ''; f.style.top = ''; }"""
# Release 39 fix: the frames that lie whole in the window, each moved by less than a pixel onto whole pixels (as
# IN_PLACE), pictured in one shot and cut out of it, then put back; the window is SHOT_HEIGHT pixels tall
SHOT_HEIGHT = 2400
# (a frame under the page's sticky bars is not whole in the window: the shot starts below them)
PLACE_SHOWN = """(items) => { const out = [], vh = window.innerHeight, vw = window.innerWidth;
  window.__stuck = window.__stuck || [...document.querySelectorAll('body *')].filter((e) =>
    ['sticky', 'fixed'].includes(getComputedStyle(e).position));
  const cover = Math.max(0, ...window.__stuck.map((e) => e.getBoundingClientRect().bottom));
  for (const [key, sel, i] of items) { const f = document.querySelectorAll(sel)[i];
    if (!f) { out.push([key, null]); continue; }
    f.style.left = '0px'; f.style.top = '0px'; const r = f.getBoundingClientRect();
    if (r.top < cover + 1 || r.bottom > vh - 1 || r.left < 0 || r.right > vw - 1) {
      f.style.left = ''; f.style.top = ''; continue; }
    f.style.left = (Math.ceil(r.left) - r.left) + 'px'; f.style.top = (Math.ceil(r.top) - r.top) + 'px';
    const q = f.getBoundingClientRect(); out.push([key, [q.left, q.top, q.width, q.height]]); }
  return out; }"""
UNPLACE = """(items) => { for (const [sel, i] of items) { const f = document.querySelectorAll(sel)[i];
  if (f) { f.style.left = ''; f.style.top = ''; } } }"""


def _shown_pixels(page, sel, i):
    """The frame's pixels as the page draws them, the node in place (release 38 review, finding 3): moved by less than
    a pixel onto whole pixels (a sub-pixel place would be resampled), pictured, and put back."""
    import io

    from PIL import Image

    if not page.evaluate(IN_PLACE, [sel, i]):
        return None
    try:
        data = page.locator(sel).nth(i).screenshot()
    finally:
        page.evaluate(RESTORE, [sel, i])
    return Image.open(io.BytesIO(data)).convert("RGB")


def _shown_frames(page, items):
    """[(key, frame selector, index)] in the page's order -> {key: the frame's pixels as drawn (or None)}: the frames
    whole in the window after scrolling the first pending one to its top are pictured in one shot (PLACE_SHOWN); a
    frame that cannot lie whole in the window is pictured alone (_shown_pixels)."""
    import io

    from PIL import Image

    pending, out = list(items), {}
    while pending:
        key, sel, i = pending[0]
        page.evaluate("([s, i]) => { const f = document.querySelectorAll(s)[i]; if (f) { f.scrollIntoView({block: "
                      "'start'}); window.scrollBy(0, -200); } }", [sel, i])
        placed = page.evaluate(PLACE_SHOWN, [list(x) for x in pending[:200]])
        boxes = {k: r for k, r in placed}
        if key not in boxes:                        # taller or wider than the window: alone, as before
            out[key] = _shown_pixels(page, sel, i)
            pending.pop(0)
            continue
        try:
            shot = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
        finally:
            page.evaluate(UNPLACE, [[s, n] for k, s, n in pending[:200] if k in boxes])
        for k, r in boxes.items():
            if r is None:
                out[k] = None
            else:
                left, top = round(r[0]), round(r[1])
                out[k] = shot.crop((left, top, left + round(r[2]), top + round(r[3])))
        pending = [x for x in pending if x[0] not in boxes]
    return out


def _sheet_crops(folder, problems):
    """box -> its pixels in the sheet (None when the sheet is no picture, said once in `problems`)."""
    from PIL import Image

    crops, opened = {}, {}

    def crop(box):
        key = (box["sheet"], box["x"], box["y"], box["w"], box["h"])
        if key not in crops:
            if box["sheet"] not in opened:
                try:
                    with Image.open(Path(folder) / box["sheet"]) as sheet:
                        opened[box["sheet"]] = sheet.convert("RGB")
                except (OSError, ValueError):
                    opened[box["sheet"]] = None
                    problems.append(f"{box['sheet']}: not a picture")
            got = opened[box["sheet"]]
            crops[key] = got.crop((box["x"], box["y"], box["x"] + box["w"], box["y"] + box["h"])) if got else None
        return crops[key]
    return crop


def check_line_pictures(folder, crop=None):
    """Each line's box against the line's own picture hash recorded at build (desk.json line_pictures, made from the
    line's picture, not by the packing; release 38 review, finding 4). -> (problems, {line id: (card, box)})."""
    folder = Path(folder)
    record = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    own = record.get("line_pictures")
    problems = []
    crop = crop or _sheet_crops(folder, problems)
    first = {}
    for card in json.loads(_page_data_text(folder))["cards"]:
        if isinstance(card.get("picture"), dict):
            first.setdefault(card["line_id"], (card, card["picture"]))
    if own is None:
        return problems, first                        # a desk from before the sheets
    for line_id in sorted(set(own) | set(first)):
        if line_id not in first or line_id not in own:
            why = "no card shows its picture" if line_id not in first else "no recorded picture"
            problems.append(f"line {line_id}: {why}")
            continue
        card, box = first[line_id]
        got = crop(box)
        if got is not None and pixels_sha(got) != own[line_id]:
            problems.append(f"line {line_id}: its box shows another picture than its own ({box['sheet']} at y "
                            f"{box['y']}, {card['line']})")
    return problems, first


def picture_checks(b, folder, page_cards):
    """Release 38: every line's box holds the line's own picture (its hash recorded at build); each box as the page
    draws it, the node in place in a wide window, equals the box pixel for pixel (no neighbour row), on one card that
    shows it and on every document card; every picture frame at a phone's width has its box's shape, offset and the
    sheet's height; every document card shows all its pictures. -> ({"sheet boxes", "document pictures", "frames"},
    problems)."""
    folder = Path(folder)
    problems = []
    crop = _sheet_crops(folder, problems)
    wrong, first = check_line_pictures(folder, crop)
    problems += wrong
    cards = [c for c in page_cards["cards"] if c.get("kind") == "document"]
    widest = max([box["w"] for _, box in first.values()] + [PHONE["width"]])
    tallest = max([box["h"] for _, box in first.values()] + [700])
    context = b.new_context(viewport={"width": widest + 200, "height": max(tallest + 200, SHOT_HEIGHT)})
    page = context.new_page()
    page.goto(folder.joinpath("index.html").resolve().as_uri() + ALL_VIEW)
    page.wait_for_function("window.__deskReady === true", timeout=30000)
    # every frame at its picture's own size, and done cards at full opacity (the page dims them a little)
    page.add_style_tag(content="main{max-width:none} .card{opacity:1 !important}")
    page.wait_for_function("[...document.images].every(i => i.complete)")
    page.wait_for_function(PLACED)

    checks = []                                     # (what a mismatch says, frame selector, index, box)
    for card, box in first.values():
        checks.append((f"{card['id']}: the picture shown is not its line picture",
                       f"{_selector(card['id'])} .sheetpic", 0, box))
    pictures, by_pixels = 0, 0
    sample = pointer_sample(cards, document_shape)                     # release 39 fix
    for card in cards:
        sel = f"{_selector(card['id'])} .sheetpic"
        n, want = page.locator(sel).count(), card.get("pictures") or []
        if n != len(want):
            problems.append(f"{card['id']}: shows {n} of its {len(want)} line pictures")
            continue
        pictures += len(want)
        if card["id"] not in sample:                 # its frames' shapes are checked below, on every card
            continue
        for i, box in enumerate(want):
            by_pixels += 1
            checks.append((f"{card['id']}: document picture {i + 1} is not its line picture", sel, i, box))
    order = page.evaluate("""(items) => items.map(([s, i]) => { const f = document.querySelectorAll(s)[i];
      return f ? f.getBoundingClientRect().top + window.scrollY : Infinity; })""", [[c[1], c[2]] for c in checks])
    ranked = sorted(range(len(checks)), key=lambda n: order[n])
    shown = _shown_frames(page, [(n, checks[n][1], checks[n][2]) for n in ranked])
    for n, (why, _sel, _i, box) in enumerate(checks):
        want = crop(box)
        if want is None:                           # a sheet that is no picture: said above, and by "no picture"
            continue
        got = shown.get(n)
        if got is None or got.size != want.size or got.tobytes() != want.tobytes():
            problems.append(why)
    context.close()
    context = b.new_context(viewport=PHONE)                   # at a phone's width: each frame keeps its box's shape
    page = context.new_page()
    page.goto(folder.joinpath("index.html").resolve().as_uri() + ALL_VIEW)
    page.wait_for_function("window.__deskReady === true", timeout=30000)
    page.wait_for_function("[...document.images].every(i => i.complete)")
    page.wait_for_function(PLACED)
    frames = page.evaluate(FRAMES)
    problems += document_pictures(page_cards, page.evaluate(DOC_FRAMES))
    context.close()
    for f in frames:
        x, y, w, h, sheet_w, sheet_h = f["box"]
        k = f["frame"][0] / w if w else 0
        want = [w * k, h * k, -x * k, -y * k, sheet_w * k, sheet_h * k]
        got = [f["frame"][0], f["frame"][1], *f["img"]]
        if not k or not f["frame"][1] or any(abs(a - b) > FRAME_TOLERANCE for a, b in zip(got[1:], want[1:])):
            problems.append(f"{f['card']}: a picture frame is not its box's shape ({[round(v, 1) for v in got]}, "
                            f"its box gives {[round(v, 1) for v in want]})")
    return {"sheet boxes": len(first), "document pictures": pictures, "document pictures by pixels": by_pixels,
            "frames": len(frames)}, problems


DOC_FRAMES = """() => Object.fromEntries([...document.querySelectorAll('.card[data-kind="document"]')].map(c =>
  [c.dataset.card, [...c.querySelectorAll('.sheetpic')].map(f => ({box: f.dataset.box.split(',').map(Number),
                                                                   src: f.querySelector('img').getAttribute('src')}))]))"""
BOX_FIELDS = ("x", "y", "w", "h", "sheet_w", "sheet_h")


def document_pictures(page_cards, shown):
    """Release 39 fix (second reader of 0a77c6e, finding 7), on every document card: each picture's box is the box of
    the line it stands for (the build names them; a build before that: a line of the card's document), and the page
    draws that box from that box's sheet. -> problems"""
    boxes, doc_of = {}, {}
    for c in page_cards["cards"]:
        if c.get("line_id") and isinstance(c.get("picture"), dict):
            boxes.setdefault(c["line_id"], c["picture"])
            doc_of[c["line_id"]] = c.get("document")
    out = []
    for card in (c for c in page_cards["cards"] if c.get("kind") == "document"):
        lines = card.get("picture_lines")
        for i, box in enumerate(card.get("pictures") or []):
            if lines is not None:
                line = lines[i] if i < len(lines) else None
                if line is None or boxes.get(line) != box or doc_of.get(line) != card.get("document"):
                    out.append(f"{card['id']}: document picture {i + 1} is not the box of its line {line}")
            elif not any(b == box and doc_of[k] == card.get("document") for k, b in boxes.items()):
                out.append(f"{card['id']}: document picture {i + 1} is no line's box of its document")
            frames = shown.get(card["id"]) or []
            if i >= len(frames):
                continue                                  # the count is said by picture_checks
            if frames[i]["src"] != box.get("sheet"):
                out.append(f"{card['id']}: document picture {i + 1} shows {frames[i]['src']}, its box is on "
                           f"{box.get('sheet')}")
            if frames[i]["box"] != [box.get(k) for k in BOX_FIELDS]:
                out.append(f"{card['id']}: document picture {i + 1} is drawn from box {frames[i]['box']}, its box is "
                           f"{[box.get(k) for k in BOX_FIELDS]}")
    return out


def _write_render(folder, result):
    (Path(folder) / "render.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n",
                                              encoding="utf-8")
    return result


def page_checks(card, found, version):
    """What the full page must show on a card (release 36)."""
    out = []
    if not found["ask"]:
        out.append("no question")
    out += [f"a field without a label ({name})" for name in found["unlabelled"]]
    out += [f"a button without its plain words ({label})" for label in found["wordless"]]
    if card.get("chip") and f"chip {card['chip']} as of v{version}" not in found["place"]:
        out.append("does not show its place")
    if card.get("section") and card.get("status") != "message" and found.get("section") != card["section"]:
        out.append("does not show its section")          # release 40
    hint = card.get("hint") or {}
    if hint.get("text") and "hint by " not in found["text"]:
        out.append("does not show who made its hint")
    if card.get("kind") == "cutfix":
        if card.get("region") and (not found["box"] or found["handles"] < 8):
            out.append("no drag box")
        if not card.get("region") and card.get("no_region") and card["no_region"] not in found["text"]:
            out.append("does not say why its cut cannot be moved")
    if card.get("status") and found["status"] != card["status"]:
        out.append(f"shown as {found['status']}, built as {card['status']}")
    if card.get("part") and found["part"] != card["part"]:
        out.append(f"shown under {found['part']}, built under {card['part']}")
    return out


def _last_save(page, before):
    try:
        page.wait_for_function("n => window.__saves.length > n", arg=before, timeout=SAVE_WAIT_MS)
    except Exception:                             # the save never reached the store: said as a problem
        return None
    return page.evaluate("window.__saves[window.__saves.length - 1]")


def _check_save(card, kinds, rules, save, button_label, skip=()):
    """A save against its card's kind: its button's collection and fields (but `skip`), a routed key under the card
    its button names (release 37), else its card's."""
    button = next(b for b in kinds[card["kind"]]["buttons"] if b["label"] == button_label)
    key_card = button.get("card") or card["card"]
    out = []
    want = set(button["writes"]["fields"]) | set(button["writes"].get("value") or {})
    if save["collection"] != button["writes"]["collection"]:
        out.append(f"the save went to {save['collection']}, its button writes {button['writes']['collection']}")
    if save["key"] != f"{key_card}/{card['about']}" or routing.route(save["key"], rules)["target"] == "unrouted":
        out.append(f"the save's key {save['key']} does not route to its card")
    missing = sorted(f for f in want if f not in save["fields"] and f not in skip)
    if missing:
        out.append(f"the save has no {', '.join(missing)}")
    return out


GEOMETRY = """(sel) => { const img = document.querySelector(sel + ' img.region');
  const svg = document.querySelector(sel + ' svg.drag');
  const h = document.querySelector(sel + ' [data-handle="0"]');
  const r = img.getBoundingClientRect(), cs = getComputedStyle(img);
  const bl = parseFloat(cs.borderLeftWidth), bt = parseFloat(cs.borderTopWidth);
  const content = [r.left + bl, r.top + bt, r.width - bl - parseFloat(cs.borderRightWidth),
                   r.height - bt - parseFloat(cs.borderBottomWidth)];
  const s = svg.getBoundingClientRect(), hb = h.getBoundingClientRect();
  return {natural: [img.naturalWidth, img.naturalHeight], content: content, layer: [s.left, s.top, s.width, s.height],
          handle: [hb.left + hb.width / 2, hb.top + hb.height / 2]}; }"""


ALL_GEOMETRY = """(sels) => { const g = __GEOMETRY__;
  return sels.map((s) => document.querySelector(s + ' [data-handle="0"]') ? g(s) : null); }""".replace(
    "__GEOMETRY__", GEOMETRY)


def corner_on_screen(card, corner, geometry):
    """Where the page draws a box corner (picture pixels of the page) on the screen, in CSS pixels."""
    content = geometry["content"]
    per_css = geometry["natural"][0] / content[2] if content[2] else 1
    frame = card["frame"]
    return [content[0] + (corner[0] - frame["left"]) * frame["scale"] / per_css,
            content[1] + (corner[1] - frame["top"]) * frame["scale"] / per_css]


def drawn_where(card, geometry):
    """Problems with where the box is drawn: the drag layer must lie exactly on the picture's content (no border), and
    the first corner's handle where the page puts that corner: content + (corner - frame) * scale / picture pixels per
    CSS pixel (release 36 review, findings 2 and 4)."""
    out = []
    content, layer = geometry["content"], geometry["layer"]
    if any(abs(a - b) > 0.5 for a, b in zip(content, layer)):
        out.append(f"the drag layer {[round(v, 1) for v in layer]} does not lie on the picture "
                   f"{[round(v, 1) for v in content]}")
    frame = card["frame"]
    want = corner_on_screen(card, card["corners"][0], geometry)
    got = geometry["handle"]
    if abs(got[0] - want[0]) > 1 or abs(got[1] - want[1]) > 1:
        out.append(f"the box's corner is drawn at {[round(v, 1) for v in got]}, the page puts it at "
                   f"{[round(v, 1) for v in want]}")
    return out, (geometry["natural"][0] / content[2] / frame["scale"] if content[2] else 0)


def inwards(corners):
    """Render's drag of a box's first corner, in CSS pixels: DRAG towards the box's middle on each axis (a turned box's
    first corner may be its right or bottom one: the real desk, 2026-12-14)."""
    mid = [sum(p[i] for p in corners) / len(corners) for i in (0, 1)]
    return [DRAG[i] if corners[0][i] <= mid[i] else -DRAG[i] for i in (0, 1)]


def on_picture(frame, natural, point):
    """A corner held on its region's picture, as the page holds it (cutBox's inside)."""
    right = frame["left"] + (natural[0] - 1) / frame["scale"]
    bottom = frame["top"] + (natural[1] - 1) / frame["scale"]
    return [min(max(point[0], frame["left"]), right), min(max(point[1], frame["top"]), bottom)]


@functools.lru_cache(maxsize=1)
def page_handle():
    """The page's handle radius on the screen, in CSS pixels (desk.js HANDLE)."""
    text = files("ghtr").joinpath("desk_page", "desk.js").read_text(encoding="utf-8")
    return int(re.search(r"const HANDLE = (\d+);", text).group(1))


def held_on_page(card, natural, point):
    """A corner as the page holds it (cutBox's inside): on its region picture, and on the page widened only as far as
    the card's stored corners already lie (release 39 fix: the picture reaches past the page, a pad)."""
    x, y = on_picture(card["frame"], natural, point)
    size = card.get("page_size")
    if not size:
        return [x, y]
    xs, ys = [p[0] for p in card["corners"]], [p[1] for p in card["corners"]]
    return [min(max(x, min(0, min(xs))), max(size[0], max(xs))), min(max(y, min(0, min(ys))), max(size[1], max(ys)))]


def cut_shape(card, geometry=None):
    """A cut fix's shape for render's pointer sample: its status, where its first corner lies on the box (left or
    right, top or bottom of the middle), whether the box is turned (taller than wide); as drawn (`geometry`), whether
    it is thin (under two handles tall) and whether its first corner lies near its picture's edge (within a handle);
    and whether the card has a line picture (release 39 fix, second reader of 0a77c6e)."""
    c = card["corners"]
    mid = [sum(p[i] for p in c) / 4 for i in (0, 1)]
    xs, ys = [p[0] for p in c], [p[1] for p in c]
    thin = edge = "unmeasured"
    if geometry and geometry["content"][2] and card.get("frame"):
        frame, natural = card["frame"], geometry["natural"]
        css = frame["scale"] * geometry["content"][2] / natural[0]          # CSS pixels per picture pixel of the page
        thin = "thin" if (max(ys) - min(ys)) * css < 2 * page_handle() else "tall"
        right, bottom = on_picture(frame, natural, [float("inf"), float("inf")])
        x, y = c[0]
        near = min(x - frame["left"], right - x, y - frame["top"], bottom - y) * css < page_handle()
        edge = "near the edge" if near else "inside"
    return (card.get("status"), "left" if c[0][0] <= mid[0] else "right", "top" if c[0][1] <= mid[1] else "bottom",
            "turned" if max(ys) - min(ys) > max(xs) - min(xs) else "level", thin, edge,
            "picture" if card.get("picture") else "no picture")


def choice_shape(card):
    return (card.get("status"), len(card.get("candidates") or []),
            any(c.get("picture") for c in card.get("candidates") or []),
            "language check" if card.get("langcheck") else "no language check", card.get("section"))


def document_shape(card):
    return (card.get("status"), min(len(card.get("pictures") or []), 3),
            "held" if card.get("section") == HELD else "not held")


def walk_shape(card):
    """A walk step's card shape within its task: kind, section, a prefill or none, a language check block or none, a
    region or none, its candidates and pictures."""
    return (card.get("kind"), card.get("section"), "prefilled" if card.get("prefill") else "empty",
            "language check" if card.get("langcheck") else "no language check",
            "region" if card.get("region") else "no region", len(card.get("candidates") or []),
            min(len(card.get("pictures") or []), 3))


def shape_key(shape):
    return SHAPE_JOIN.join(str(v) for v in shape)


def shape_counts(cards, shape, done):
    """{shape key: [cards acted on by the pointer, cards]} (`done`: the ids acted on by the pointer)."""
    out = {}
    for card in cards:
        row = out.setdefault(shape_key(shape(card)), [0, 0])
        row[0] += card["id"] in done
        row[1] += 1
    return out


def pointer_sample(cards, shape):
    """The ids of the first RENDER_PER_SHAPE cards of each shape, in the page's order."""
    seen, out = {}, set()
    for card in cards:
        key = shape(card)
        if seen.get(key, 0) < RENDER_PER_SHAPE:
            seen[key] = seen.get(key, 0) + 1
            out.add(card["id"])
    return out


# Release 39 fix (second reader of 0a77c6e): before every press, the button (or field) must be one the owner can press:
# shown, scrolled into the window, the element at its centre the button or inside it, not pointer-events:none, not
# disabled or read-only. -> null, else why not
CLICKABLE = """(b) => {
  if (!b) return "missing";
  const svg = typeof SVGElement !== "undefined" && b instanceof SVGElement;
  const cs = getComputedStyle(b);
  if (cs.display === "none" || cs.visibility !== "visible" || (!svg && b.offsetParent === null && cs.position !== "fixed"))
    return "hidden";
  let o = 1;
  for (let e = b; e && e.nodeType === 1; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity);
  if (o < 0.1) return "not visible (opacity " + o.toFixed(2) + ")";
  const inside = (r) => { const x = r.left + r.width / 2, y = r.top + r.height / 2;
    return x >= 0 && y >= 0 && x < window.innerWidth && y < window.innerHeight; };
  let r = b.getBoundingClientRect(), scrolled = false;
  if (!inside(r)) { b.scrollIntoView({ block: "center", inline: "center" }); r = b.getBoundingClientRect(); scrolled = true; }
  if (!(r.width > 0 && r.height > 0)) return "hidden (no size)";
  if (!inside(r)) return "outside the window";
  if (cs.pointerEvents === "none") return "pointer-events none";
  if (!svg && (b.matches(":disabled") || b.readOnly)) return "disabled";
  // a handle may lie under another handle of its box (a thin line): the page gives the press to the nearest centre
  const mine = (at) => !!at && (at === b || b.contains(at) || (svg && !!b.ownerSVGElement && b.ownerSVGElement.contains(at)
                                                              && !!at.closest && !!at.closest("[data-handle]")));
  // where the owner presses: the centre; a handle's centre must lie on its picture (the region picture holds every
  // corner with a handle's margin: release 39 fix)
  const press = () => {
    const x = r.left + r.width / 2, y = r.top + r.height / 2;
    const card = svg && b.dataset && b.dataset.handle !== undefined && b.closest(".card");
    const img = card && card.querySelector("img.region");
    if (!img) return [x, y];
    const p = img.getBoundingClientRect();
    return x < p.left - 1 || x > p.right + 1 || y < p.top - 1 || y > p.bottom + 1 ? null : [x, y];
  };
  let point = press();
  if (!point) return "off its picture";
  let at = document.elementFromPoint(point[0], point[1]);
  if (!mine(at) && !scrolled) {          // perhaps under a sticky bar at the window's edge: again at the centre
    b.scrollIntoView({ block: "center", inline: "center" });
    r = b.getBoundingClientRect();
    point = press();
    at = document.elementFromPoint(point[0], point[1]);
  }
  if (!mine(at)) {
    const name = at ? at.tagName.toLowerCase() + (typeof at.className === "string" && at.className
                                                  ? "." + at.className.trim().split(/\\s+/)[0] : "") : "nothing";
    return "covered by " + name;
  }
  return null;
}"""
CLICKABLE_AT = "(sel) => (" + CLICKABLE + ")(document.querySelector(sel))"


def _unclickable(page, selector):
    """Why the owner could not press the element at `selector` (None: they could)."""
    return page.evaluate(CLICKABLE_AT, selector)


# Release 39 fix (second reader of 9d4dcf1): every owner control of every card checked without pressing, and the
# controls its card must show there
CONTROLS = """([cards, scope, skip]) => {
  const clickable = __CLICKABLE__;
  const name = (e) => {
    const d = e.dataset || {};
    if (d.handle !== undefined) return (/^[0-3]$/.test(d.handle) ? "corner handle " : "side handle ") + d.handle;
    if (d.choice !== undefined) return "pick button for " + d.choice;
    if (d.label) return d.label + " button";
    if (d.insert) return d.insert + " button";
    if (e.getAttribute("aria-label")) return e.getAttribute("aria-label") + " " + e.tagName.toLowerCase();
    if (e.name) return e.name + " field";
    return (e.textContent || "").trim().slice(0, 40) + " " + e.tagName.toLowerCase();
  };
  const out = [];
  for (const c of cards) {
    const node = document.querySelector(c.sel);
    if (!node || node.offsetParent === null) continue;          // a card not shown: the card checks say so
    const row = { card: c.id, bad: [], missing: c.need.filter(([what, s]) => !node.querySelector(s)).map(([w]) => w) };
    for (const e of node.querySelectorAll(scope)) {
      if (e.matches('input[type="hidden"]') || e.closest(".marks-ask") || (skip && e.closest(skip))) continue;
      const why = clickable(e);
      if (why) row.bad.push([name(e), why]);
    }
    if (row.bad.length || row.missing.length) out.push(row);
  }
  return out;
}""".replace("__CLICKABLE__", CLICKABLE)
OWNER_CONTROLS = "button, input, textarea, select, [data-handle]"


def control_needs(card, kinds):
    """[(what, selector)]: the controls a card of the full page must show on the Waiting side: its kind's buttons (a
    pick button for each candidate), "Use proposed" with a proposal, the ⁇ button on a reading card, a cut fix's four
    corner handles on its region (a cut fix with no region: its note only)."""
    kind = kinds.get(card.get("kind")) or {}
    need = []
    for b in kind.get("buttons", []):
        if b.get("per_candidate"):
            need += [(f"pick button for {c['name']}", f"button[data-choice={json.dumps(c['name'])}]")
                     for c in card.get("candidates") or []]
        elif card.get("kind") == "cutfix" and not card.get("region") and b["writes"]["collection"] != "notes":
            continue
        else:
            need.append((f"{b['label']} button", f"button[data-label={json.dumps(b['label'])}]"))
    if (card.get("langcheck") or {}).get("proposed"):
        need.append(("Use proposed button", 'button[data-label="Use proposed"]'))
    if _reading_button(kinds, card) is not None:                   # a reading card: its text field has the ⁇ button
        need.append((f"{DOUBT} button", "button[data-insert]"))
    if card.get("region"):
        need += [(f"corner handle {i}", f'[data-handle="{i}"]') for i in range(4)]
    return need


def control_checks(page, cards, kinds):
    """Every owner control of every card of the full page, as the page first shows it (every card, the Waiting side):
    each clickable without pressing, and each control its card must show there. -> problems"""
    rows = page.evaluate(CONTROLS, [[{"id": c["id"], "sel": _selector(c["id"]), "need": control_needs(c, kinds)}
                                     for c in cards if "part" in c], OWNER_CONTROLS, ".done-view"])
    return control_problems(rows)


def control_problems(rows, where=""):
    out = []
    for row in rows:
        out += [f"{row['card']}: no {what} on the card{where}" for what in row["missing"]]
        out += [f"{row['card']}: the {what} is not clickable ({why}){where}" for what, why in row["bad"]]
    return out


def not_clickable(card_id, row):
    return [f"{card_id}: the {what} is not clickable ({why})" for what, why in row.get("unclickable") or []]


# Release 39 fix: the cards render does not act on by the pointer are saved in one call inside the page, each by its own
# button (the fields filled first; a cut fix's drawn box measured first), each save waited for SAVE_WAIT_MS; each
# button and field checked to be clickable first; the batch stops after MISSED_SAVES_STOP saves that never came
SCRIPT_SAVES = """async ([actions, wait, stopAfter]) => {
  const geometry = __GEOMETRY__, clickable = __CLICKABLE__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const out = [];
  let missed = 0;
  for (const a of actions) {
    const r = {};
    out.push(r);
    if (missed >= stopAfter) { r.stopped = true; continue; }
    if (a.geometry) {
      if (!document.querySelector(a.geometry + ' [data-handle="0"]')) { r.no_box = true; continue; }
      r.geometry = geometry(a.geometry);
    }
    const b = document.querySelector(a.click);
    r.found = !!b;
    if (!b) continue;
    const bad = [];
    for (const [s, v, what] of a.fills || []) {
      const i = document.querySelector(s), why = clickable(i);
      if (why) { bad.push([what, why]); continue; }
      i.value = v; i.dispatchEvent(new Event("input", { bubbles: true }));
    }
    const why = clickable(b);
    if (why) bad.push([a.what, why]);
    if (bad.length) { r.unclickable = bad; continue; }
    const before = window.__saves.length;
    b.click();
    const end = performance.now() + wait;
    while (window.__saves.length <= before && performance.now() < end) await sleep(10);
    r.save = window.__saves.length > before ? window.__saves[window.__saves.length - 1] : null;
    if (!r.save) missed += 1;
  }
  return out;
}""".replace("__GEOMETRY__", GEOMETRY).replace("__CLICKABLE__", CLICKABLE)


def _script_saves(page, actions, problems, what):
    """[{click, what, fills?: [[selector, value, what]], geometry?}] -> one row each: found, the save (or None), the drawn
    box's geometry (or no_box), unclickable ([[what, why]]) or stopped (the batch stopped after MISSED_SAVES_STOP
    missed saves: said once in `problems`, naming `what`)."""
    rows = page.evaluate(SCRIPT_SAVES, [actions, SAVE_WAIT_MS, MISSED_SAVES_STOP]) if actions else []
    stopped = sum(1 for r in rows if r.get("stopped"))
    if stopped:
        problems.append(f"{what}: the batch stopped after {MISSED_SAVES_STOP} missed saves; {stopped} not saved")
    return rows


def _tap(page, sel, selector, before, problems=None, what="button", card_id=None):
    """Press by the pointer -> (the save or None, found); a button the owner could not press is said in `problems`
    and not pressed."""
    button = page.query_selector(f"{sel} {selector}")
    if button is None:
        return None, False
    why = _unclickable(page, f"{sel} {selector}")
    if why:
        if problems is not None:
            problems.append(f"{card_id}: the {what} is not clickable ({why})")
        return "unclickable", True
    button.click()
    return _last_save(page, before), True


def interact(page, cards, kinds):
    """Drag cut fix boxes (the first corner, DRAG CSS pixels towards the box's middle) and save; tap variants' first
    candidate, and on the first variant card every candidate and "Neither is right"; by the pointer on the first
    RENDER_PER_SHAPE cards of each shape, every other card by its own button inside the page, each press checked to be
    clickable first. -> ({"dragged", "tapped", "every choice on", ...}, problems)."""
    rules = routing.load_rules()                   # once (release 36 review, finding 5)
    problems, dragged, tapped, every, cut_saves, choice_saves, held, outward = [], 0, 0, {}, 0, 0, 0, 0
    cards = {i: c for i, c in cards.items() if "part" in c}      # the full page's cards (the named desk has its own)
    cuts = [c for c in cards.values() if c.get("kind") == "cutfix" and c.get("region")]
    drawn = dict(zip([c["id"] for c in cuts], page.evaluate(ALL_GEOMETRY, [_selector(c["id"]) for c in cuts])))
    shape_of = {c["id"]: cut_shape(c, drawn[c["id"]]) for c in cuts}
    by_pointer = pointer_sample(cuts, lambda c: shape_of[c["id"]])
    scripted = [c for c in cuts if c["id"] not in by_pointer]     # the box as it stands, saved by the page's button
    done_by_script = dict(zip([c["id"] for c in scripted], _script_saves(page, [
        {"geometry": _selector(c["id"]), "click": f'{_selector(c["id"])} button[data-label="Save cut"]',
         "what": "Save cut button"} for c in scripted], problems, "the cut fixes saved in the page")))
    pointer_done = set()
    for card in cuts:
        sel = _selector(card["id"])
        pointer = card["id"] in by_pointer
        if pointer:
            handle = page.query_selector(f'{sel} [data-handle="0"]')
            if handle is None:
                continue                              # no drag box: page_checks says so
            handle.scroll_into_view_if_needed()
            geometry = page.evaluate(GEOMETRY, sel)
        else:
            row = done_by_script[card["id"]]
            if row.get("no_box") or row.get("stopped"):
                continue                              # no drag box: page_checks says so; a stopped batch: said once
            if row.get("unclickable"):
                problems += not_clickable(card["id"], row)
                continue
            geometry = row["geometry"]
        wrong, k = drawn_where(card, geometry)
        problems += [f"{card['id']}: {why}" for why in wrong]
        drag = inwards(card["corners"])
        if pointer:
            why = _unclickable(page, f'{sel} button[data-label="Save cut"]')
            if why:
                problems.append(f"{card['id']}: the Save cut button is not clickable ({why})")
                continue
            handle.scroll_into_view_if_needed()
            box = handle.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + drag[0] / 2, y + drag[1] / 2)
            page.mouse.move(x + drag[0], y + drag[1])
            page.mouse.up()
            before = page.evaluate("window.__saves.length")
            page.click(f'{sel} button[data-label="Save cut"]')
            save = _last_save(page, before)
            dragged += 1
            pointer_done.add(card["id"])
        else:
            save = row.get("save")
        cut_saves += 1
        if save is None:
            problems.append(f"{card['id']}: the cut fix's save never reached the store")
            continue
        problems += [f"{card['id']}: {why}" for why in _check_save(card, kinds, rules, save, "Save cut")]
        corners = save["fields"].get("corners")
        expected = [[round(p[0]), round(p[1])] for p in card["corners"]]
        if pointer:
            moved = [card["corners"][0][0] + drag[0] * k, card["corners"][0][1] + drag[1] * k]
            expected[0] = [round(v) for v in held_on_page(card, geometry["natural"], moved)]
            held += expected[0] != [round(v) for v in moved]       # a drag the picture's edge held (said in checked)
        shape = (isinstance(corners, list) and len(corners) == 4
                 and all(isinstance(p, list) and len(p) == 2 and all(isinstance(v, int) for v in p) for p in corners))
        if not shape or any(abs(a - b) > 1 for p, q in zip(corners, expected) for a, b in zip(p, q)):
            problems.append(f"{card['id']}: the drag box saved corners {corners}, the drag gives {expected}")
        if save["fields"].get("on_cut") != card["cut"]:
            problems.append(f"{card['id']}: the cut fix saved on cut {save['fields'].get('on_cut')}, the card is on "
                            f"cut {card['cut']}")
        if pointer and shape:
            problems += redrawn(page, card, corners)
            if not outward:                           # the render's one drag outwards past the picture's edge
                outward, more = _outward_drag(page, card, kinds, rules, corners)
                problems += more
    if cuts and not outward:
        problems.append("no outward drag: no cut fix dragged by the pointer had room past its picture's edge")
    per = next((b for b in (kinds.get("choice") or {}).get("buttons", []) if b.get("per_candidate")), None)
    neither = next((b for b in (kinds.get("choice") or {}).get("buttons", []) if (b["writes"].get("value") or {})
                    .get("choice")), None)
    choices = [c for c in cards.values() if c.get("kind") == "choice"]
    tap_sample = pointer_sample(choices, choice_shape)          # the first variant card is the first of its shape
    scripted = [c for c in choices if c["id"] not in tap_sample and c.get("candidates")]
    tapped_by_script = dict(zip([c["id"] for c in scripted], _script_saves(page, [
        {"click": f"{_selector(c['id'])} button[data-choice={json.dumps(c['candidates'][0]['name'])}]",
         "what": "pick button"} for c in scripted], problems, "the variant cards saved in the page")))
    for card in choices:
        sel = _selector(card["id"])
        script = card["id"] in tapped_by_script
        taps = [(c["name"], f"button[data-choice={json.dumps(c['name'])}]", per) for c in card["candidates"]]
        if not every and neither is not None:        # the first variant card: every candidate and "Neither is right"
            taps += [(neither["writes"]["value"]["choice"], f"button[data-label={json.dumps(neither['label'])}]",
                      neither)]
        else:
            taps = taps[:1]
        tapped += not script
        choice_saves += 1
        done = []
        for name, selector, button in taps:
            if script:
                row = tapped_by_script[card["id"]]
                if row.get("stopped"):
                    continue
                if row.get("unclickable"):
                    problems += not_clickable(card["id"], row)
                    continue
                save, found = row.get("save"), row["found"]
            else:
                save, found = _tap(page, sel, selector, page.evaluate("window.__saves.length"), problems,
                                   "pick button" if button is per else f"{button['label']} button", card["id"])
                if save == "unclickable":
                    continue
            if not found:
                problems.append(f"{card['id']}: no button to tap for {name}")
                continue
            if save is None:
                problems.append(f"{card['id']}: the variant tap never reached the store")
                continue
            problems += [f"{card['id']}: {why}" for why in _check_save(card, kinds, rules, save, button["label"],
                                                                         skip=("choice",))]
            if "choice" not in save["fields"]:
                problems.append(f"{card['id']}: the variant tap saved no choice")
            elif save["fields"]["choice"] != name:
                problems.append(f"{card['id']}: the variant tap saved choice {save['fields']['choice']}, the tap was "
                                f"{name}")
            else:
                done.append(name)
            if [c.get("text") for c in save["fields"].get("candidates") or []] != \
                    [c["text"] for c in card["candidates"]]:
                problems.append(f"{card['id']}: the variant tap saved other candidates")
        if len(taps) > 1:
            every = {"card": card["id"], "choices": done}
    asked, more = _ask_marks(page, cards, kinds, rules)
    documents, by_finger, also = _save_documents(page, cards, kinds, rules)
    checked = {"dragged": dragged, "drags held at the picture's edge": held, "outward drags": outward,
               "drag shapes": shape_counts(cuts, lambda c: shape_of[c["id"]], pointer_done), "cut saves": cut_saves,
               "tapped": tapped, "choice saves": choice_saves, "every choice on": every, "asked": asked,
               "documents": documents, "documents by pointer": by_finger}
    latency = page.evaluate("window.__latency")
    data = page.evaluate("JSON.parse(document.getElementById('desk-data').textContent)")
    if data.get("tasks"):                        # the tasks (release 37): counts, every task walked, on a fresh page
        started = time.monotonic()
        walked, last = walk_tasks(page.context.browser, page.url.split("#")[0], data, rules)
        latency += walked.pop("save latency", [])
        checked.update(walked)
        checked["walk seconds"] = round(time.monotonic() - started, 1)
        also += last
    checked["save latency"] = latency
    return checked, problems + more + also


def redrawn(page, card, corners):
    """After a pointer drag's save: the handle measured again, where the saved first corner puts it (finding 6)."""
    sel = _selector(card["id"])
    if page.query_selector(f'{sel} [data-handle="0"]') is None:
        return []
    geometry = page.evaluate(GEOMETRY, sel)
    want, got = corner_on_screen(card, corners[0], geometry), geometry["handle"]
    if abs(got[0] - want[0]) > 1 or abs(got[1] - want[1]) > 1:
        return [f"{card['id']}: after the drag the corner is drawn at {[round(v, 1) for v in got]}, its saved corner "
                f"puts it at {[round(v, 1) for v in want]}"]
    return []


def _outward_drag(page, card, kinds, rules, corners):
    """One drag of the first corner OUTWARD CSS pixels past its picture's top (or bottom) edge and save: the saved corner
    must be held on the picture as the page holds it (finding 6). -> (drags made, problems)"""
    sel = _selector(card["id"])
    handle = page.query_selector(f'{sel} [data-handle="0"]')
    if handle is None:
        return 0, []
    handle.evaluate("h => h.scrollIntoView({block: 'center'})")        # room above and below the picture
    geometry = page.evaluate(GEOMETRY, sel)
    x, y = geometry["handle"]
    top, bottom = geometry["content"][1], geometry["content"][1] + geometry["content"][3]
    height = page.viewport_size["height"]
    target = top - OUTWARD if top - OUTWARD > 1 else bottom + OUTWARD if bottom + OUTWARD < height - 1 else None
    if target is None:
        return 0, []
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, (y + target) / 2)
    page.mouse.move(x, target)
    page.mouse.up()
    before = page.evaluate("window.__saves.length")
    page.click(f'{sel} button[data-label="Save cut"]')
    save = _last_save(page, before)
    if save is None:
        return 1, [f"{card['id']}: the outward drag's save never reached the store"]
    out = [f"{card['id']}: {why}" for why in _check_save(card, kinds, rules, save, "Save cut")]
    per = geometry["natural"][0] / geometry["content"][2] / card["frame"]["scale"]   # page pixels per CSS pixel
    moved = [corners[0][0], corners[0][1] + (target - y) * per]
    want = [round(v) for v in held_on_page(card, geometry["natural"], moved)]
    got = (save["fields"].get("corners") or [None])[0]
    if not isinstance(got, list) or any(abs(a - b) > 1 for a, b in zip(got, want)):
        out.append(f"{card['id']}: the outward drag past the picture's edge saved corner {got}, the picture holds it "
                   f"at {want}")
    elif got:
        out += redrawn(page, card, save["fields"]["corners"])
    return 1, out


def _save_documents(page, cards, kinds, rules):
    """On every document card: a tag and the script tap, each saved under its own key (release 37). -> (cards, problems)"""
    problems, n, by_pointer = [], 0, 0
    docs = [c for c in cards.values() if c.get("kind") == "document"]
    sample = pointer_sample(docs, document_shape)
    buttons = (kinds.get("document") or {}).get("buttons", [])
    tag = next((b for b in buttons if b["writes"]["collection"] == "tags"), None)
    tap = next((b for b in buttons if b["writes"]["collection"] == "taps"), None)
    actions, keys = [], []
    for card in (c for c in docs if c["id"] not in sample):    # saved by the page's own buttons, in one call
        sel = _selector(card["id"])
        for button in (b for b in (tag, tap) if b is not None):
            fills = [[f'{sel} input[name="tag"]', "hand", "tag field"],
                     [f'{sel} input[name="value"]', "render", "value field"]] if button is tag else []
            actions.append({"fills": fills, "click": f"{sel} button[data-label={json.dumps(button['label'])}]",
                            "what": f"{button['label']} button"})
            keys.append((card["id"], button["label"]))
    by_script = dict(zip(keys, _script_saves(page, actions, problems, "the document cards saved in the page")))
    for card in docs:
        script = card["id"] not in sample
        by_pointer += not script
        sel = _selector(card["id"])
        n += 1
        for button in (tag, tap):
            if button is None:
                problems.append(f"{card['id']}: no button for the {'tag' if button is tag else 'script'}")
                continue
            if script:
                row = by_script[(card["id"], button["label"])]
                if row.get("stopped"):
                    continue
                if row.get("unclickable"):
                    problems += not_clickable(card["id"], row)
                    continue
                save, found = row.get("save"), row["found"]
            else:
                if button is tag:
                    fields = [(f'{sel} input[name="{f}"]', v, f"{f} field") for f, v in (("tag", "hand"),
                                                                                       ("value", "render"))]
                    bad = [(what, why) for f, _v, what in fields for why in [_unclickable(page, f)] if why]
                    if bad:
                        problems += not_clickable(card["id"], {"unclickable": bad})
                        continue
                    for f, v, _what in fields:
                        page.fill(f, v)
                save, found = _tap(page, sel, f"button[data-label={json.dumps(button['label'])}]",
                                   page.evaluate("window.__saves.length"), problems, f"{button['label']} button",
                                   card["id"])
                if save == "unclickable":
                    continue
            if not found or save is None:
                problems.append(f"{card['id']}: the {button['label']} save never reached the store")
                continue
            problems += [f"{card['id']}: {why}" for why in _check_save(card, kinds, rules, save, button["label"])]
    return n, by_pointer, problems


def finishing_button(kind):
    """The button that finishes a card of this kind: the first of the card its kind is done by, else the first that is
    not a note (a per-candidate pick taps its first candidate)."""
    buttons = kind.get("buttons", [])
    if kind.get("done_by"):
        return next(b for b in buttons if (b.get("card") or kind["card"]) == kind["done_by"])
    return next(b for b in buttons if b["writes"]["collection"] != "notes")


def _shown_counts(page):
    return page.evaluate("Object.fromEntries([...document.querySelectorAll('#home [data-task]')].map(e => "
                         "[e.dataset.task, [e.tagName, e.querySelector('.n') ? Number(e.querySelector('.n').innerText) "
                         ": null]]))")


def walk_tasks(b, url, page_cards, rules):
    """The page's tasks (release 37), on a fresh page at its home: every section tapped and every task's count checked
    against the open cards the build gives that task and section (a task with none is not a button); then each task
    walked one card at a time to its end, each card saved with its finishing button: "N of M" right at each step, the
    next card opened after each save, "All done in this task" at the end. -> ({"sections", "walked"}, problems)."""
    kinds = page_cards.get("kinds") or {}
    cards = [c for c in page_cards["cards"] if c.get("task")]
    tasks = [t[0] for t in page_cards["tasks"] if t[0] != "messages"]

    def open_of(task, section):
        return [c["id"] for c in cards if c["task"] == task and c.get("status") == "open"
                and (section == "All" or c["section"] == section)]

    problems, walked, skipped_all, by_pointer, shapes = [], {}, 0, {}, {}
    context = b.new_context(viewport=PHONE)
    page = context.new_page()
    page.add_init_script(CAPTURE)
    page.goto(url)
    page.wait_for_function("window.__deskReady === true", timeout=30000)
    problems += done_order(page, cards, tasks)
    found_all, strips = all_side(page, cards, tasks, page_cards.get("sections", []))
    problems += found_all
    sections = ["All", *page_cards.get("sections", [])]
    for section in sections:
        page.click(f"#home [data-section={json.dumps(section)}]")
        shown = _shown_counts(page)
        for task in tasks:
            want = len(open_of(task, section))
            tag, n = shown.get(task, [None, None])
            if n != want:
                problems.append(f"task {task} in section {section}: the page counts {n}, the build has {want} open "
                                "cards")
            elif tag != ("BUTTON" if want else "SPAN"):
                problems.append(f"task {task} in section {section}: shown as a {tag} with {want} open cards")
    page.click('#home [data-section="All"]')
    by_id = {c["id"]: c for c in cards}
    for task in tasks:
        order = open_of(task, "All")
        if not order:
            continue
        page.click(f'#home [data-task="{task}"]')
        steps, skipped = 0, []
        by_pointer[task], shapes[task] = 0, {}
        for step, row in _walk_rows(page, order, by_id, kinds, skipped):
            i, card_id = step["i"], step["card"]
            if row.get("stop") == "place":
                problems.append(f"task {task}: step {i + 1} shows {row['position']!r} and {row['visible'][:3]}, the "
                                f"build gives {i + 1} of {len(order)} on {card_id}")
                break
            steps += 1
            by_pointer[task] += step["pointer"]
            count = shapes[task].setdefault(shape_key(step["key"]), [0, 0])
            count[0] += step["pointer"]
            count[1] += 1
            if row.get("no_pick"):                # a variant card the owner could not pick on (finding 8)
                problems.append(f"{card_id}: the variant card shows no pick button in the walk")
            problems += [f"{card_id}: the {what} is not clickable ({why}) in the walk"
                         for what, why in row.get("unclickable") or []]
            if row.get("skipped"):                # nothing finishes it here: skipped, as the owner would
                continue
            if row.get("save") is None:
                problems.append(f"task {task}: the save on {card_id} never reached the store")
                break
            problems += [f"{card_id}: {why}" for why in _check_save(by_id[card_id], kinds, rules, row["save"],
                                                                     row["label"], skip=("choice",))]
            if row.get("stop") == "next":
                problems.append(f"task {task}: the save on {card_id} did not open the next card")
                break
        else:
            if not skipped and not page.inner_text("#end").startswith("All done in this task"):
                problems.append(f"task {task}: the end does not say \"All done in this task\"")
        walked[task] = steps
        skipped_all += len(skipped)
        page.click("#back")
    latency = page.evaluate("window.__latency")
    context.close()
    return {"sections": len(sections), "line strips checked": strips, "walked": walked, "walked by pointer": by_pointer,
            "walk shapes": shapes,
            "skipped": skipped_all, "save latency": latency}, problems


def walk_plan(cards, kinds):
    """A task's open cards, in order -> one step each: {i, card, label, key, pointer, per, button, fill}. The pointer
    takes the first RENDER_PER_SHAPE steps of each shape and finishing button (key: walk_shape + the button's label);
    on a kind with a second finishing button (FINISH_ALSO), a card of a shape whose first card took the first button
    takes the second, by the pointer, RENDER_PER_SHAPE times a task (release 39 fix, second reader of 0a77c6e)."""
    seen, also_done, out = {}, 0, []
    for i, card in enumerate(cards):
        kind = kinds[card["kind"]]
        button, base = finishing_button(kind), walk_shape(card)
        also = FINISH_ALSO.get(card["kind"])
        if also and seen.get(base + (button["label"],)) and also_done < RENDER_PER_SHAPE:
            button = next(b for b in kind["buttons"] if b["label"] == also)
            also_done += 1
        key = base + (button["label"],)
        seen[key] = seen.get(key, 0) + 1
        out.append({"i": i, "card": card["id"], "label": button["label"], "key": key,
                    "pointer": seen[key] <= RENDER_PER_SHAPE, "per": bool(button.get("per_candidate")),
                    "sel": _selector(card["id"]), "button": f"button[data-label={json.dumps(button['label'])}]",
                    "fill": "text" in button["writes"]["fields"]})
    return out


# Release 39 fix: the walk's steps not taken by the pointer, walked inside the page (the page's own buttons, each
# checked to be clickable, the same reads of "N of M" and the shown card, the same waits), one call for each run of
# such steps.
WALK_STEPS = """async ([steps, n, skipped, wait]) => {
  const clickable = __CLICKABLE__;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f) => { const end = performance.now() + wait;
    while (performance.now() < end) { if (f()) return true; await sleep(10); } return false; };
  const out = [];
  const skip = (s, row) => { row.skipped = true; skipped.push(s.i);
                             if (s.i + 1 < n) document.getElementById("skip").click(); };
  for (const s of steps) {
    const pos = document.getElementById("position");
    const row = { position: pos && pos.offsetParent !== null ? pos.innerText : null,
                  visible: [...document.querySelectorAll(".card")].filter((e) => e.offsetParent !== null)
                    .map((e) => e.dataset.card) };
    out.push(row);
    if (row.position !== (s.i + 1) + " of " + n || row.visible.length !== 1 || row.visible[0] !== s.card) {
      row.stop = "place"; break; }
    const card = document.querySelector(s.sel);
    const button = card.querySelector(s.per ? "button[data-choice]" : s.button);
    if (!button) { if (s.per) row.no_pick = true; skip(s, row); continue; }
    const input = s.fill ? card.querySelector('input[name="text"]') : null;
    const bad = [];
    if (input) { const why = clickable(input); if (why) bad.push(["text field", why]); }
    const why = clickable(button);
    if (why) bad.push([s.per ? "pick button" : s.label + " button", why]);
    if (bad.length) { row.unclickable = bad; skip(s, row); continue; }
    if (input) { input.value = "a"; input.dispatchEvent(new Event("input", { bubbles: true })); }
    const before = window.__saves.length;
    button.click();
    if (!await until(() => window.__saves.length > before)) break;
    row.save = window.__saves[window.__saves.length - 1];
    const next = s.i + 1 < n ? s.i + 2 : (skipped.length ? skipped[0] + 1 : null);
    const moved = await until(next ? () => document.getElementById("position").innerText === next + " of " + n
                                   : () => !document.getElementById("end").hidden);
    if (!moved) { row.stop = "next"; break; }
  }
  return out;
}""".replace("__CLICKABLE__", CLICKABLE)


def _pointer_step(page, step, n, skipped):
    """One walk step by the pointer -> its row (as WALK_STEPS gives)."""
    i, card_id = step["i"], step["card"]
    row = {"position": page.inner_text("#position") if page.is_visible("#position") else None,
           "visible": page.eval_on_selector_all(".card", "els => els.filter(e => e.offsetParent !== null)"
                                                         ".map(e => e.dataset.card)")}
    if row["position"] != f"{i + 1} of {n}" or row["visible"] != [card_id]:
        return {**row, "stop": "place"}
    sel = step["sel"]
    selector = f"{sel} button[data-choice]" if step["per"] else f"{sel} {step['button']}"
    text = f'{sel} input[name="text"]'
    fill = step["fill"] and page.query_selector(text) is not None
    bad = []
    if page.query_selector(selector) is None:
        if step["per"]:
            row["no_pick"] = True
    else:
        why = _unclickable(page, text) if fill else None
        if why:
            bad.append(("text field", why))
        why = _unclickable(page, selector)
        if why:
            bad.append(("pick button" if step["per"] else f"{step['label']} button", why))
        if not bad:
            if fill:
                page.fill(text, "a")                  # the walk's own text (never "??", which asks)
            before = page.evaluate("window.__saves.length")
            page.click(selector)
            row.update(label=step["label"], save=_last_save(page, before))
            if row["save"] is None:
                return row
            # the next card; after the last, the first one skipped, else the end
            nxt = i + 2 if i + 1 < n else (skipped[0] + 1 if skipped else None)
            gone = ("t => document.getElementById('position').innerText === t" if nxt else
                    "() => !document.getElementById('end').hidden")
            try:
                page.wait_for_function(gone, arg=f"{nxt} of {n}" if nxt else None, timeout=SAVE_WAIT_MS)
            except Exception:
                row["stop"] = "next"
            return row
    if bad:
        row["unclickable"] = bad
    skipped.append(i)                                 # nothing the owner can press finishes it here: skipped
    if i + 1 < n:
        page.click("#skip")
    return {**row, "skipped": True}


def _walk_rows(page, order, by_id, kinds, skipped):
    """The walk of one task's open cards -> (step, row): the plan's pointer steps by the pointer, each run of the
    others in the page (WALK_STEPS). A row: the "N of M" shown, the cards shown, and skipped (no_pick, unclickable),
    the save and label, or a stop ("place", "next"; no save: the save never came). `skipped` gathers the steps
    skipped."""
    plan, n, j = walk_plan([by_id[c] for c in order], kinds), len(order), 0
    while j < len(plan):
        if plan[j]["pointer"]:
            row = _pointer_step(page, plan[j], n, skipped)
            yield plan[j], row
            if row.get("stop") or (not row.get("skipped") and row.get("save") is None):
                return
            j += 1
            continue
        run = []
        while j < len(plan) and not plan[j]["pointer"]:
            run.append(plan[j])
            j += 1
        rows = page.evaluate(WALK_STEPS, [run, n, list(skipped), SAVE_WAIT_MS])
        for step, row in zip(run, rows):
            if row.get("skipped"):
                skipped.append(step["i"])
            yield step, {**row, "label": step["label"]}
        if len(rows) < len(run) or rows[-1].get("stop") or (not rows[-1].get("skipped") and not rows[-1].get("save")):
            return


def done_order(page, cards, tasks):
    """Release 39: each task on the Done side, as a list, holds its done cards newest save first (the build's order
    among equal times; a cut check stands beside its line's card and is not in this order: review of release 39);
    the page is put back on the Waiting side."""
    problems = []
    page.click('#sides [data-side="done"]')
    for task in tasks:
        done = [c for c in cards if c["task"] == task and c.get("status") in ("done", "check")]
        if not done:
            continue
        page.click(f'#home [data-task="{task}"]')
        if page.inner_text("#list-switch") == "List":
            page.click("#list-switch")
        shown = page.eval_on_selector_all(".card", "els => els.filter(e => e.offsetParent !== null)"
                                                   ".map(e => e.dataset.card)")
        problems += control_problems(page.evaluate(CONTROLS, [
            [{"id": c["id"], "sel": _selector(c["id"]), "need": [("Edit button", '.done-view button[data-label="Edit"]')]}
             for c in done], ".done-view button", None]), " on the Done side")
        times = {c["id"]: c.get("saved_at") or "" for c in done if c["status"] == "done"}
        shown = [card_id for card_id in shown if card_id in times]
        for i, card_id in enumerate(shown[:-1]):      # (a card the page cannot render is named by the card checks)
            if times.get(card_id, "") < times.get(shown[i + 1], ""):
                problems.append(f"Done, task {task}: {card_id} is listed before a newer save ({shown[i + 1]})")
                break
        page.click("#back")
    page.click('#sides [data-side="waiting"]')
    return problems


def line_order(cards, sections):
    """Release 40: the All side's order, the page's: section in the page's order, then the group (document) by name,
    then the chip (as place_cards numbers chips; never by status, review M2)."""
    rank = {s: i for i, s in enumerate(sections)}
    return sorted(cards, key=lambda c: (rank.get(c.get("section"), len(rank)), str(c.get("group")),
                                        int(c.get("chip") or 0)))


def strip_marks(card):
    """The mark a line button carries: "1" (✓) a done card, "check" (·) a cut check nobody saved, "" waiting."""
    return {"done": "1", "check": "check"}.get(card.get("status"), "")


LINE_ROW = """() => [...document.querySelectorAll('#lines button[data-line]')].filter(e => e.offsetParent !== null)
  .map(e => [e.dataset.line, e.firstChild.textContent.trim(), e.dataset.labelled || '',
             e.innerText.includes('\u2713') ? '1' : e.innerText.includes('\u00b7') ? 'check' : '',
             e.getAttribute('aria-current') === 'true'])"""
SHOWN = """() => [...document.querySelectorAll('.card')].filter(e => e.offsetParent !== null).map(e => e.dataset.card)"""


def _go(page, address, card_id=None):
    """The view a page address names, by the address (the browser's own way back and forward); waits for its first
    card, or for the home screen."""
    page.evaluate("h => { location.hash = h; }", address)
    if card_id is None:
        page.wait_for_selector("#home:not([hidden])", timeout=10000)
    else:
        page.wait_for_function(f"() => JSON.stringify(({SHOWN})()) === {json.dumps(json.dumps([card_id]))}",
                               timeout=10000)


def all_side(page, cards, tasks, sections):
    """Release 40: on the All side each task counts all its cards; in each task the first section with two or more of
    its cards shows one numbered line button per card, in line order, "✓" on each labelled one, the shown card as the
    current one, and a labelled line's button opens it with its saved view. The page is put back on the Waiting side's
    home. -> (problems, the number of line strips checked)."""
    problems = []
    rendered = set(page.evaluate("[...document.querySelectorAll('.card')].map(e => e.dataset.card)"))
    cards = [c for c in cards if c["id"] in rendered]      # a card the page cannot render is named by the card checks
    page.click('#sides [data-side="all"]')
    shown = _shown_counts(page)
    for task in tasks:
        want = sum(1 for c in cards if c["task"] == task and c.get("status") != "message")
        n = shown.get(task, [None, None])[1]
        if n != want:
            problems.append(f"All, task {task}: the page counts {n}, the build has {want} cards")
    strips = 0
    for task in tasks:
        mine = line_order([c for c in cards if c["task"] == task and c.get("status") != "message"], sections)
        for section in sections:
            here = [c for c in mine if c["section"] == section]
            if len(here) < 2:
                continue
            strips += 1
            for side, first in (("all", here[0]), ("waiting", next((c for c in cards if c["task"] == task and
                                                                     c["section"] == section and
                                                                     c.get("status") == "open"), None))):
                if first is None:
                    continue
                address = ("side=all&" if side == "all" else "") + urlencode({"task": task, "section": section})
                try:
                    _go(page, address, first["id"])
                except Exception:
                    problems.append(f"task {task}: the {side} side in section {section} does not open on {first['id']}")
                    break
                want = [[c["id"], str(i + 1), strip_marks(c), strip_marks(c), c["id"] == first["id"]]
                        for i, c in enumerate(here)]
                got = page.evaluate(LINE_ROW)
                if got != want:
                    bad = next(i for i, (a, b) in enumerate(zip(got + [None] * len(want), want)) if a != b)
                    problems.append(f"task {task}: the line strip on {first['id']} ({side}) shows {got[bad:bad + 3]}, "
                                    f"the build gives {want[bad:bad + 3]}")
                    break
                done = next((c for c in here if c.get("status") == "done" and c["id"] != first["id"]), None)
                if done:                          # a labelled line opens, on the All side when not on this one
                    page.click(f'#lines button[data-line={json.dumps(done["id"])}]')
                    sel = _selector(done["id"])
                    if (page.evaluate(SHOWN) != [done["id"]] or not page.is_visible(f"{sel} .done-view")
                            or "side=all" not in page.evaluate("location.hash")):
                        problems.append(f"task {task}: the line button of {done['id']} ({side}) does not open it on "
                                        "the All side with its saved text")
            break
    if not strips and any(len([c for c in cards if c["task"] == t and c["section"] == s]) > 1
                          for t in tasks for s in sections):
        problems.append("no line strip was checked")
    _go(page, "")
    return problems, strips


def _reading_button(kinds, card):
    """The button that saves a card's reading (to "answers", with its text), or None."""
    kind = kinds.get(card.get("kind")) or {}
    return next((b for b in kind.get("buttons", []) if b["writes"]["collection"] == "answers"
                 and "text" in b["writes"]["fields"]), None)


def _ask_marks(page, cards, kinds, rules):
    """On one reading card: type "a??b" and save; the card must ask before any save, and each choice must save the text
    as chosen with question_marks naming it (release 36, ??). -> (cards asked, problems)."""
    for card in cards.values():
        button, sel = _reading_button(kinds, card), _selector(card["id"])
        if button is None or page.query_selector(f'{sel} input[name="text"]') is None:
            continue
        problems = []
        for choice, want in (("typed", "a??b"), ("unreadable", "a" + DOUBT + "b")):
            before = page.evaluate("window.__saves.length")
            press = f"{sel} button[data-label={json.dumps(button['label'])}]"
            bad = [(what, why) for what, at in (("text field", f'{sel} input[name="text"]'),
                                                (f"{button['label']} button", press))
                   for why in [_unclickable(page, at)] if why]
            if bad:
                return 1, problems + not_clickable(card["id"], {"unclickable": bad})
            page.fill(f'{sel} input[name="text"]', "a??b")
            page.click(press)
            try:
                page.wait_for_selector(f'{sel} .marks-ask button[data-marks="{choice}"]', timeout=SAVE_WAIT_MS)
                asked = True
            except Exception:
                asked = False
            if page.evaluate("window.__saves.length") > before:
                return 1, problems + [f"{card['id']}: the reading's ?? was saved without asking"]
            if not asked:
                return 1, problems + [f"{card['id']}: the reading's ?? neither asked nor saved"]
            why = _unclickable(page, f'{sel} .marks-ask button[data-marks="{choice}"]')
            if why:
                return 1, problems + [f"{card['id']}: the ?? answer {choice} button is not clickable ({why})"]
            page.click(f'{sel} .marks-ask button[data-marks="{choice}"]')
            save = _last_save(page, before)
            if save is None:
                problems.append(f"{card['id']}: the ?? answer {choice} never reached the store")
                continue
            problems += [f"{card['id']}: {why}" for why in _check_save(card, kinds, rules, save, button["label"])]
            if save["fields"].get("text") != want or not save["fields"].get("question_marks"):
                problems.append(f"{card['id']}: the ?? answer {choice} saved {save['fields'].get('text')!r} "
                                f"(question_marks {save['fields'].get('question_marks')!r}), it gives {want!r}")
        return 1, problems
    return 0, []


def too_few(cards, checked):
    """A build with cut fixes on page regions or variant cards that render did not act on (finding 5)."""
    out = []
    regions = sum(1 for c in cards.values() if "part" in c and c.get("kind") == "cutfix" and c.get("region"))
    choices = sum(1 for c in cards.values() if "part" in c and c.get("kind") == "choice")
    if regions and not checked.get("dragged"):
        out.append(f"{regions} cut fix cards have a page region, none was dragged")
    if choices and not checked.get("tapped"):
        out.append(f"{choices} variant cards, none was tapped")
    if choices and not (checked.get("every choice on") or {}).get("choices"):
        out.append("no variant card had every candidate and \"Neither is right\" tapped")
    kinds = load_kinds()
    readings = sum(1 for c in cards.values() if "part" in c and _reading_button(kinds, c) is not None)
    if readings and not checked.get("asked"):
        out.append(f"{readings} reading cards, none was asked about \"??\"")
    return out


ALL_VIEW = "#view=all"                # the page's whole desk as one list (release 37), for checks over every card


def _page_data_text(folder):
    html = (Path(folder) / "index.html").read_text(encoding="utf-8")
    start = html.index('<script id="desk-data" type="application/json">') + len(
        '<script id="desk-data" type="application/json">')
    return html[start:html.index("</script>", start)].replace("<\\/", "</")


def unseen(card, text):
    """What the owner relies on that the rendered card does not show."""
    out = []
    if card.get("saved") and card.get("answer") and f"✓ {card['answer']['text']}" not in text:
        out.append("does not show ✓ and the saved text")
    if card.get("no_pictures") and card["no_pictures"] not in text:
        out.append("does not say that none of its lines is on the desk")
    if card.get("tag_saved") and card["tag_saved"] not in text:
        out.append("does not show its saved tag")
    if card.get("held_out") and card["held_out"] not in text:
        out.append("does not show its held-out reason")
    if card.get("mark") and f"{card['mark']} {card['action']}" not in text:
        out.append("does not show its mark and action")
    lc = card.get("langcheck")
    if lc:                                      # release 39: the language check block, its words and the proposal
        want = ["Language check (text only, not the picture)"] + [w["word"] for w in lc["flagged"]]
        want += [f"Proposed: {lc['proposed']}"] if lc.get("proposed") else []
        want += [no_word_or_known(lc)] if not lc["flagged"] else []
        missing = [w for w in want if w not in text]
        if missing:
            out.append(f"does not show its language check ({missing[0]})")
    hint = card.get("hint") or {}
    if hint.get("status") and hint["status"] not in text:
        out.append("does not show that its hint is being refreshed")
    elif hint.get("text") and hint["text"] not in text:
        out.append("does not show its hint")
    if card.get("desk_state") == "not yet read" and "not yet read" not in text:
        out.append("does not show that it is not yet read")
    return out


RECORDER = """window.__events = [];
window.deskStore = {
  log: async (s) => { window.__events.push({write: "log", kind: s.kind, collection: s.collection, key: s.key}); },
  current: async (s) => { window.__events.push({write: "current", kind: s.kind, collection: s.collection, key: s.key}); },
  record: async (s) => { window.__events.push({write: "record", kind: s.kind, collection: s.collection, key: s.key}); },
};"""


def save_trace(folder):
    """Click every button of one card of every kind on a local copy of the page, with a store that records writes."""
    with playwright_session() as p:
        b = browser(p)
        page = b.new_page()
        page.add_init_script(RECORDER)
        page.goto((Path(folder) / "index.html").resolve().as_uri() + ALL_VIEW)
        page.wait_for_function("window.__deskReady === true")
        kinds_seen = set()
        for card in page.query_selector_all(".card"):
            kind = card.get_attribute("data-kind")
            if kind in kinds_seen:
                continue
            kinds_seen.add(kind)
            waiting = []
            for button in card.query_selector_all("button"):
                label = button.get_attribute("data-label") or button.inner_text()
                if label == "Edit":                     # release 39: Edit shows on the Done side only
                    continue
                if not button.is_visible():             # any other hidden button is a fault, named (review of 39)
                    raise DeskError(f"save trace: the {kind} card's button {label!r} is hidden")
                if button.is_disabled():                # Save cut waits for a move (the desk for named lines)
                    waiting.append(button)
                    continue
                button.click()
                page.wait_for_timeout(20)
            for button in waiting:
                moves = [b for b in card.query_selector_all("button") if (b.get_attribute("data-label") or "")
                         .endswith(": out")]
                if moves:
                    moves[0].click()
                if button.is_enabled():
                    button.click()
                    page.wait_for_timeout(20)
        events = page.evaluate("window.__events")
        b.close()
    return events


CONNECTED = """window.claude = { use: async (n) => n === "db" ? { collection: () => ({
  add: async () => ({ id: "1" }), doc: () => ({ set: async () => {} }) }) } : null };"""


def _shoot(page, path, **kwargs):
    page.screenshot(path=str(path), **kwargs)


def screenshots(folder, out):
    """Phone-width pictures of the page (release 36), light and dark, at twice the pixels: the top of the page and one
    card of each kind (an open one first, a cut fix with its box first), with the store shown connected as on the
    published page. Written into a hidden sibling of `out` and renamed into place at the end, so a failure leaves no
    folder under its name; `out` must be new and outside the desk's folder (release 36 review, finding 7). -> the list
    (screenshots.json)."""
    import os
    import tempfile

    folder, out = Path(folder).resolve(), Path(out).resolve()
    if out == folder or folder in out.parents:
        raise DeskError(f"{out} is inside the desk's folder {folder}; screenshots go outside it (the desk folder holds "
                        "what is published)")
    if out.exists():
        raise DeskError(f"{out} exists; screenshots go to a new folder")
    cards = json.loads(_page_data_text(folder))["cards"]
    chosen = {}
    for card in sorted(cards, key=lambda c: (c.get("status") != "open", not c.get("region"))):
        chosen.setdefault(card["kind"], card)
    out.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{out.name}.being-made-", dir=out.parent))
    try:
        listed = []
        with playwright_session() as p:
            b = browser(p)
            for scheme in ("light", "dark"):
                context = b.new_context(viewport=PHONE, device_scale_factor=2, color_scheme=scheme)
                page = context.new_page()
                page.add_init_script(CONNECTED)
                page.goto((folder / "index.html").as_uri())
                page.wait_for_function("window.__deskReady === true")
                page.wait_for_timeout(100)
                if json.loads(_page_data_text(folder)).get("tasks"):          # the home screen (release 37)
                    name = f"home-{scheme}.png"
                    _shoot(page, work / name)
                    listed.append({"file": name, "theme": scheme, "what": "the home screen: tasks and sections"})
                    page.evaluate(f"location.hash = {json.dumps(ALL_VIEW)}")
                    page.wait_for_function("document.getElementById('desk').dataset.view === 'all'")
                page.wait_for_function("[...document.images].every(i => i.complete)")
                page.wait_for_function(PLACED)
                page.wait_for_timeout(100)
                name = f"top-{scheme}.png"
                _shoot(page, work / name)
                listed.append({"file": name, "theme": scheme, "what": "the top of the page"})
                for kind, card in sorted(chosen.items()):
                    box = page.eval_on_selector(_selector(card["id"]), "e => { const r = e.getBoundingClientRect(); "
                                                "return [r.top + window.scrollY, r.height]; }")
                    name = f"{kind}-{scheme}.png"
                    _shoot(page, work / name, full_page=True,
                           clip={"x": 0, "y": max(0, box[0] - 8), "width": PHONE["width"], "height": box[1] + 16})
                    listed.append({"file": name, "theme": scheme, "what": f"a {KIND_NAMES.get(kind, kind)} card",
                                   "card": card["id"], "place": card.get("place")})
                context.close()
            b.close()
        (work / "screenshots.json").write_text(json.dumps(listed, ensure_ascii=False, indent=1) + "\n",
                                               encoding="utf-8")
        if out.exists():
            raise DeskError(f"{out} exists; screenshots go to a new folder")
        work.chmod(0o755)
        os.rename(work, out)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)       # its own half-made folder only
        raise
    return listed


def publish_files(folder, out):
    """The files that would be published, only after every card rendered without a problem."""
    folder = Path(folder)
    result_path = folder / "render.json"
    data = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    result = json.loads(result_path.read_text(encoding="utf-8")) if result_path.is_file() else None
    if not result or result["problems"] or sorted(result["rendered"]) != sorted(data["cards"]):
        raise DeskError("render tests failed; nothing is published")
    shutil.copytree(folder, out)
    return Path(out)
