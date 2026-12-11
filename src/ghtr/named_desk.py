"""The desk for named lines (spec desk, 2026-12-02): a small page asking about lines named by their registry id, built
from the records and the latest catalogue build alone, never published by the command; and the catalogue's reading of
what the owner chose on it.

A card is a cut fix (the line's current cut as an editable box, its text) or a choice (a question in plain words with
named options, each option's meaning stated here and in the build's record, applied by the catalogue by that meaning).
A save's key is "named/<line id>"; the cut a save was made on rides in its fields (`cut` for a text, `on_cut` for a cut
fix or a choice), so a save made before a re-cut is held and asked again. Each card's picture is a crop of the line with
page around it, downsized for a screen, never the whole page; a build over its budget is refused, nothing written.
A cut fix may carry a suggested text (NFC; never on a choice): the page fills the text field with it, the card keeps it
apart from the line's own text, and it becomes the owner's text only when the owner presses Save text (the save keeps
the suggestion it was shown as fields.suggested_text; the catalogue takes fields.text).
"""
import io
import json
import re
import unicodedata
from datetime import timezone
from pathlib import Path

from . import oldtest, release
from .split import TEST_ROLES

NAMED_BUDGET = {"bytes": 8_000_000, "picture_bytes": 2_000_000, "files": 200}
SCREEN = 1600                      # a card's picture is at most this many pixels on each side
CUT_FIX, CHOICE = "cut fix", "choice"
NOT_A_LINE = "the owner: not a line"
STORE = {"collections": ["cuts", "answers", "choices", "notes"],
         "one record per save": "each save is one record {collection, key, at, fields} added to the page's store; "
                                "a record is never changed or removed"}

QUESTIONS = {
    "re-cut frozen test line": {
        "question": "The old test read this line as a fixed picture, and you later re-cut it. Which picture should "
                    "the test read?",
        "options": {"the old fixed picture": "closed: the line stays as the old test read it (its fixed picture)",
                    "my cut": "the owner's cut: fix the cut; the line is an owner-fix line from the next test "
                              "version (a registered version is never changed)"}},
    "turned line": {
        "question": "The cutter turned this line. Is the picture the right way up?",
        "options": {"right": "turn mark: right, on the cut it was asked on; the line may train",
                    "upside down": "turn mark: upside down, on the cut it was asked on; out until the cut is fixed",
                    "not a line": NOT_A_LINE}},
    "which candidate": {
        "question": "Your earlier flag was on an old line number. Which of these lines did you mean?",
        "options": None},          # "1" .. "n" by the candidates, and "none"
}
NONE_MATCHED = "no line matched; the flag stays where it was, listed"


SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


class NamedDeskError(Exception):
    pass


def options_of(question, candidates=()):
    """The named options of a question with their stated meanings: [(name, means)]."""
    if question == "which candidate":
        return [(str(i), f"the owner's flag belongs to candidate {i} (flags only: a cut fix stays with the asked line)")
                for i in range(1, len(candidates) + 1)] + \
            [("none", NONE_MATCHED)]
    return list(QUESTIONS[question]["options"].items())


def on_save(card_kind, line):
    if card_kind == CHOICE:
        return "your choice is applied by its stated meaning at the next build"
    if line["role"] == "validation":
        then = "the line goes back into validation after the next build"
    elif line["role"] in TEST_ROLES:
        then = "the next test version reads the line on it"
    else:
        then = "the line takes it from the next build"
    return f"your cut replaces the cutter's for this line; {then}"


# --- The catalogue: choices by their stated meaning -------------------------------------------------------------------

def _choices(line):
    return [s for s in line["saves"] if s["kind"] == "choice"]


def prepare_choices(lines):
    """Before a re-cut frozen line's held fix is decided: its latest choice made on its frozen picture."""
    for line in lines.values():
        for save in sorted(_choices(line), key=lambda s: (s["utc"], s["n"])):
            fields = save["fields"]
            if fields.get("question") == "re-cut frozen test line" and fields.get("on_cut") == line["current_cut"] \
                    and fields.get("choice") in QUESTIONS["re-cut frozen test line"]["options"]:
                line["recut_choice"], save["recut_checked"] = fields["choice"], True


def page_lines(line, lines):
    """The lines of the asked line's page, by label: the candidates when the save names none."""
    return [x["id"] for x in sorted(lines.values(), key=lambda x: x["label"]) if x["page"] == line["page"]]


def apply_choices(lines):
    """Every choice saved on a line by the named desk, applied by its stated meaning (or held, or listed as not
    applicable). -> {"applied", "not_applied", "asks"}."""
    from .texts import held_why

    applied, not_applied, asks, seen = [], [], [], 0
    for line in sorted(lines.values(), key=lambda x: x["label"]):
        for save in sorted(_choices(line), key=lambda s: (s["utc"], s["n"])):
            seen += 1
            fields = save["fields"]
            question, choice, on_cut = fields.get("question"), str(fields.get("choice")), fields.get("on_cut")
            entry = {"line": line["label"], "line_id": line["id"], "question": question, "choice": choice,
                     "on_cut": on_cut}
            if question == "re-cut frozen test line" and save.get("recut_checked"):
                pass                                   # checked on the frozen picture, before the fix was applied
            elif on_cut != line["current_cut"]:
                save["held"] = held_why(on_cut, line["current_cut"])
                continue
            candidates = fields.get("candidates") or page_lines(line, lines)
            known = dict(options_of(question, candidates)) if question in QUESTIONS else {}
            if choice not in known:
                save["not_applied"] = f"no rule for choice '{choice}' of the question '{question}'"
                not_applied.append({**entry, "why": save["not_applied"]})
                continue
            entry["means"] = known[choice]
            if question == "turned line" and choice in ("right", "upside down"):
                line.setdefault("turn_marks", {})[on_cut] = choice
            elif question == "turned line":
                line["not_a_line"] = True
            elif question == "which candidate" and choice != "none":
                matched = candidates[int(choice) - 1]
                entry["matched"] = matched
                if matched != line["id"] and matched in lines:
                    moved = [s for s in line["saves"] if s["kind"] == "flag"]
                    line["saves"] = [s for s in line["saves"] if s["kind"] != "flag"]
                    lines[matched]["saves"].extend(moved)
            elif question == "re-cut frozen test line" and choice == "my cut":
                asks.append(line["label"])
            elif question == "re-cut frozen test line":
                line["recut_question_closed"] = True
            applied.append(entry)
    return {"applied": applied, "not_applied": not_applied, "asks": sorted(set(asks)), "seen": seen}


# --- The page ---------------------------------------------------------------------------------------------------------

def corners_of(outline):
    """The line's frame as four [x, y] corners in the page's pixels (a box given as x0, y0, x1, y1 is its four corners;
    corners as saved stay as saved, whole numbers kept whole)."""
    if len(outline) == 4 and all(isinstance(v, (int, float)) for v in outline):
        x0, y0, x1, y1 = outline
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    return [[x, y] for x, y in outline]


def _crop(page_bytes, outline):
    """The line with page around it (a line's height above and below, a tenth of its width at each side), downsized to
    SCREEN; -> (PNG bytes, the line's box in the picture's pixels, the frame: where the picture lies on the page)."""
    from PIL import Image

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
    picture = page.crop((left, top, right, bottom))
    scale = min(1.0, SCREEN / max(picture.size))
    if scale < 1.0:
        picture = picture.resize((max(1, round(picture.width * scale)), max(1, round(picture.height * scale))))
    box = [round((x0 - left) * scale), round((y0 - top) * scale), round((x1 - left) * scale),
           round((y1 - top) * scale)]
    out = io.BytesIO()
    picture.save(out, format="PNG")
    return out.getvalue(), box, {"left": left, "top": top, "scale": scale}


def _frozen_crop(cfg, line):
    from PIL import Image

    data = oldtest.read_crop(line.get("old_test") or {}, oldtest.read_input(cfg)[1])
    with Image.open(io.BytesIO(data)) as opened:
        return data, [0, 0, opened.width, opened.height], None


def _picture(cfg, line, pages, recut=False):
    """The card's picture, box and frame: the line's current outline cropped from its page; a frozen line by the old
    test's box, or its frozen crop when it has none (or when the card asks which picture the test reads)."""
    if recut:
        return _frozen_crop(cfg, line)
    if oldtest.frozen(line):
        entry = line.get("old_test") or {}
        if entry.get("box"):
            return _crop((pages / line["page_names"][0]).read_bytes(), entry["box"])
        from PIL import Image

        data = oldtest.read_crop(entry, oldtest.read_input(cfg)[1])
        with Image.open(io.BytesIO(data)) as opened:
            return data, [0, 0, opened.width, opened.height], None          # no page frame: not re-cut here
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == line["current_cut"])
    return _crop((pages / line["page_names"][0]).read_bytes(), outline)


SAVED_WORDS = "saved: your box for this line; saving again replaces it"
YOUR_CUT_KIND = "T/2"              # the test's kind: the picture the official read makes of the owner's cut


def frame_corners(line, frame):
    """The line's frame (four corners in the page's pixels) a card edits, or None where the picture has no place on the
    page (a frozen crop)."""
    if frame is None:
        return None
    if oldtest.frozen(line):
        return corners_of((line.get("old_test") or {})["box"])
    return corners_of(next(c["outline"] for c in line["cuts"] if c["cut"] == line["current_cut"]))


def your_cut_picture(line, pages):
    """The as-labelled picture of the owner's latest cut fix held on a frozen line (the official read's rule), the fix
    read through the catalogue's own reader (texts.fix_outline); a fix with no outline on its page stops the build."""
    from .testset import labelled_picture

    from .pictures import PictureError
    from .stops import BuildStopped
    from .texts import fix_outline

    held = (line.get("held_fixes") or [])
    if not held:
        raise NamedDeskError(f"{line['label']}: no cut fix of the owner's is held on this frozen line")
    page_bytes = (pages / line["page_names"][0]).read_bytes()

    def page_size(_line):
        from PIL import Image

        with Image.open(io.BytesIO(page_bytes)) as opened:
            return opened.size
    try:                                     # read as the catalogue reads every fix (old-desk units scaled to the page)
        outline, _ = fix_outline({"fields": held[-1]["fields"], "n": held[-1]["n"]}, line, page_size)
        return labelled_picture(page_bytes, outline, YOUR_CUT_KIND, None)
    except (PictureError, BuildStopped):
        raise NamedDeskError(f"the held fix of {line['label']} has no outline on its page") from None


def word_spans(text):
    """[(start, end, word)] of the whitespace-separated words of a text."""
    import re

    return [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", text)]


def differing_words(main, other):
    """The spans, in `other`, of its words that differ from the main reading's (difflib over the words)."""
    import difflib

    a, b = word_spans(main), word_spans(other)
    matcher = difflib.SequenceMatcher(None, [w for _, _, w in a], [w for _, _, w in b], autojunk=False)
    return [[b[j][0], b[j][1]] for tag, _, _, j1, j2 in matcher.get_opcodes() if tag in ("replace", "insert")
            for j in range(j1, j2)]


def hint_fields(line_id, item):
    """A card's readings (two or three, NFC), the first labelled "main" and marked at `differ`, each other at its own
    differing words; refused by name when out of shape. -> {} without readings."""
    import unicodedata

    readings, differ = item.get("readings"), item.get("differ") or []
    if not readings:
        return {}
    if not 2 <= len(readings) <= 3:
        raise NamedDeskError(f"{line_id}: readings: give two or three")
    for r in readings:
        if not isinstance(r.get("text"), str) or unicodedata.normalize("NFC", r["text"]) != r["text"]:
            raise NamedDeskError(f"{line_id}: reading {r.get('reader')} is not NFC")
    main = readings[0]["text"]
    for start, end in differ:
        if not 0 <= start < end <= len(main):
            raise NamedDeskError(f"{line_id}: differ span [{start}, {end}] is outside the first reading")
    shown = [{"reader": r.get("reader"), "text": r["text"], "label": "main" if i == 0 else r.get("reader"),
              "marks": [list(x) for x in differ] if i == 0 else differing_words(main, r["text"])}
             for i, r in enumerate(readings)]
    return {"readings": shown, "differ": [list(x) for x in differ]}


def from_agree(cfg, run_name, items, catalogue):
    """Each listed line's suggestion, readings and differing places from an agreement run: the kept text (none for a
    line the run left out), the two reads' texts (the first "main"), and agree.compare's spans in the first."""
    from . import agree
    from .roots import existing_run

    folder = existing_run(cfg, "labels-agree", run_name)
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    kept = {r["line"]: r for r in (json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8")
                                                           .splitlines() if x)}
    given = report["reads"]
    if isinstance(given, dict):                     # two readers joined by line (release 15): each side's reads
        pairs = [[a, None] for a in given["a"]] + [[None, b] for b in given["b"]]
    else:
        pairs = given if given and not isinstance(given[0], str) else [given]
    slots = [{}, {}]                                # the first and the second reader: line id -> (read name, text)
    for pair in pairs:                              # a joined run (release 9): each line's own pair
        for slot, name in zip(slots, pair):
            if name is None:
                continue
            for x in (existing_run(cfg, "reads", name) / "reads.jsonl").read_text(encoding="utf-8").splitlines():
                if x:
                    r = json.loads(x)
                    slot[r["line_id"]] = (name, r.get("text"))
    out = []
    for item in items:
        line = catalogue.lines.get(item["line"])
        texts = [slot.get(item["line"], (None, None)) for slot in slots]
        filled = dict(item)
        if line is not None and line["label"] in kept and "suggested_text" not in item:
            filled["suggested_text"] = kept[line["label"]]["text"]
        if "readings" not in item and all(t is not None for _, t in texts):
            filled["readings"] = [{"reader": name, "text": text} for name, text in texts]
            filled["differ"] = agree.compare(texts[0][1], texts[1][1])[1]
        out.append(filled)
    return out


def dictionary_marks(text, words, floor):
    """Spans of the Georgian words of a text whose lexicon count is under the floor."""
    from .agree import TOKEN

    return [[m.start(), m.end()] for m in TOKEN.finditer(text) if m.lastgroup == "word"
            and words.get(m.group(), 0) < floor]


def build(cfg, catalogue, run, items, name, now, budget=None, lexicon=None, hint_v=None):
    """The named desk's files in memory, checked against the latest catalogue build and the budget: -> {path: bytes}.
    Refused by name: a line the build does not hold, a line named twice, a question the package does not know."""
    from importlib.resources import files

    from .pages_layout import page_store

    budget = {**NAMED_BUDGET, **(budget or {})}
    pages, cards, pictures, seen, groups = page_store(cfg), {}, {}, set(), {}
    for i, item in enumerate(items, 1):
        line_id = item["line"]
        if line_id not in catalogue.lines:
            raise NamedDeskError(f"{line_id}: not a line of catalogue build {run}")
        if line_id in seen:
            raise NamedDeskError(f"{line_id}: named twice")
        seen.add(line_id)
        line, kind = catalogue.lines[line_id], item.get("card")
        if kind not in (CUT_FIX, CHOICE):
            raise NamedDeskError(f"{line_id}: no card kind {kind!r} ({CUT_FIX}, {CHOICE})")
        suggested = item.get("suggested_text")
        if suggested is not None:
            if kind != CUT_FIX:
                raise NamedDeskError(f"{line_id}: a suggested text goes on a cut fix card only")
            if not isinstance(suggested, str) or unicodedata.normalize("NFC", suggested) != suggested:
                raise NamedDeskError(f"{line_id}: suggested_text is not NFC")
        if kind == CHOICE and item.get("question") not in QUESTIONS:
            raise NamedDeskError(f"{line_id}: no question {item.get('question')!r} (known: "
                                 f"{', '.join(QUESTIONS)})")
        recut = kind == CHOICE and item.get("question") == "re-cut frozen test line"
        data, box, frame = _picture(cfg, line, pages, recut)
        picture = f"pictures/{i:03d}.png"
        pictures[picture] = data
        card = {"id": f"named/{line_id}", "key": f"named/{line_id}", "line_id": line_id, "line": line["label"],
                "kind": kind, "reason": item.get("reason", ""), "on_save": on_save(kind, line), "picture": picture,
                "page": line["page_names"][0], "corners": frame_corners(line, frame), "frame": frame,
                "cut": line["current_cut"], "text": line.get("text")}
        if suggested is not None:                   # shown in the text field; never the line's text until saved
            card["suggested_text"] = suggested
        hints = hint_fields(line_id, item) if kind == CUT_FIX else {}
        card.update(hints)
        if lexicon is not None and (hints or suggested is not None):
            main = hints["readings"][0]["text"] if hints else suggested
            card["not_in_dictionary"] = dictionary_marks(main, lexicon["words"], lexicon["floor"])
            card["dictionary_text"] = main
        if recut:                                   # the old picture and the picture the owner's cut makes
            cut_picture = f"pictures/{i:03d}_your_cut.png"
            pictures[cut_picture] = your_cut_picture(line, pages)
            card["pictures"] = [{"label": "the old fixed picture", "picture": picture},
                                {"label": "the picture from your cut", "picture": cut_picture}]
        if item.get("group"):
            group = item["group"]
            if not SAFE_NAME.fullmatch(str(group.get("id", ""))) or ".." in str(group["id"]):
                raise NamedDeskError(f"group id {group.get('id')!r}: not a plain name (letters, digits, '.', '-', "
                                     "'_'); it names the group's picture file")      # release 35 review
            if group["id"] not in groups:
                source = Path(group["old_picture"])
                old_picture = f"pictures/group_{group['id']}{source.suffix or '.png'}"
                pictures[old_picture] = source.read_bytes()
                groups[group["id"]] = {"title": group.get("title", ""), "instruction": group.get("instruction", ""),
                                       "old_picture": old_picture}
            card.update({"group": group["id"], "why": item.get("why", "")})
        if kind == CHOICE:
            question = item["question"]
            candidates = item.get("candidates") or []
            card.update({"question_name": question, "question": QUESTIONS[question]["question"],
                         "options": [{"name": n, "means": m} for n, m in options_of(question, candidates)]})
            if question == "which candidate":
                card["candidates"] = [{"line_id": c, "line": catalogue.lines[c]["label"] if c in catalogue.lines
                                       else None} for c in candidates]
        cards[card["id"]] = card
    record = {"name": name, "kind": "the desk for named lines", "catalogue_build": run, "package": release.stamp(),
              "hint_v": hint_v, **({"lexicon": lexicon["record"]} if lexicon else {}),
              "built_at": now.astimezone(timezone.utc).isoformat(), "cards": cards, "store": STORE,
              "budget": budget, "questions": {q: options_of(q) if q != "which candidate" else "1 .. n, none"
                                              for q in QUESTIONS}, "groups": groups}
    data = json.dumps({"cards": list(cards.values()), "store": STORE, "groups": groups, "saved_words": SAVED_WORDS,
                       "hint_v": hint_v},
                      ensure_ascii=False).replace("</", "<\\/")
    template = files("ghtr").joinpath("desk_page", "named.html").read_text(encoding="utf-8")
    out = {"index.html": template.replace("__DESK_DATA__", data).encode("utf-8"),
           "desk.js": files("ghtr").joinpath("desk_page", "named.js").read_bytes(),
           "desk.json": (json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode("utf-8"), **pictures}
    total = sum(len(v) for v in out.values())
    too_big = [p for p, v in pictures.items() if len(v) > budget["picture_bytes"]]
    if total > budget["bytes"] or len(out) > budget["files"] or too_big:
        what = (f"{total} bytes in {len(out)} files is over the budget of {budget['bytes']} bytes"
                if total > budget["bytes"] else
                f"{len(out)} files is over the budget of {budget['files']} files" if len(out) > budget["files"] else
                f"{too_big[0]} is over the budget of {budget['picture_bytes']} bytes a picture")
        raise NamedDeskError(f"desk named {name}: {what}; nothing written")
    return out, record

