"""The owner's desk (spec desk): built by rule from the catalogue, the current test version and the hints, never by
hand; checked against routing, the teacher rule and the prefill rule; verified against an export; rendered by the
page's own JavaScript in a headless browser before anything is published.

The build writes no answer: the page reads a line's current answer from its store when it opens, and the desk shows the
saved answer from the ledger (via the catalogue). Lines are named by section → group → chip (desk version).
"""
import json
import shutil
import tomllib
from contextlib import contextmanager
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path

from . import ledger, oldtest, release, routing, testset
from .named_desk import NAMED_BUDGET  # noqa: F401  (the desk for named lines: its default budget)
from .names import picture_path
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
DATA_KINDS = ("read", "recheck", "testread", "cutfix", "doctag", "script", "msg", "choice")   # choice: pick the variant
PAGE_FILES = ("index.html", "store.js", "desk.js")        # with pictures/: what is published, nothing else
HINT_BATCH = 32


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


# --- Card kinds -------------------------------------------------------------------------------------------------------

def load_kinds():
    return tomllib.loads(files("ghtr").joinpath("desk_cards.toml").read_text(encoding="utf-8"))


def check_data_kinds(kinds):
    for name, kind in kinds.items():
        if name not in DATA_KINDS or kind.get("card") not in DATA_KINDS:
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
            if kind["card"] not in rules:
                raise DeskError(f"button {button['label']!r} of {name} writes {kind['card']}/…, which has no route")
    made = {kind["card"] for kind in kinds.values()}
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


def hint_of(line, hints):
    hint = hints.get(line["id"])
    if hint and hint["cut"] == line["current_cut"]:
        return {"text": hint["text"], "model_sha256": hint["model_sha256"], "shown": True}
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


def line_cards(line, hints, version_left):
    hint = hint_of(line, hints)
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
           "mark": None, "action": None, "state_text": None}
    if line.get("turned"):
        cut["mark"], cut["action"] = "!", f"the cut is stored turned {line['turned']} degrees; fix or confirm it"
    cards.append(cut)
    return cards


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
    valid = {r["card"] for r in removals} | set(left)
    sections = {}
    for card in cards.values():
        sections.setdefault(card["section"], {"cards": 0, "in": 0, "out": 0})["cards"] += 1
        if previous and card["id"] not in before:
            sections[card["section"]]["in"] += 1
    for card_id, old in before.items():
        if card_id not in cards:
            sections.setdefault(old["section"], {"cards": 0, "in": 0, "out": 0})["out"] += 1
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


def build(cfg, catalogue, tests_home, hints, previous=None, removals=(), scope=None, left=()):
    """The desk's data. `scope` (release 32): {"lines": {line id: [reasons]}, "out": {reason: count}}; only its lines
    get cards (each card says why it is on the desk), only their documents get document cards; None: every line.
    `left`: card ids that may leave with a recorded reason (a line leaving the scope)."""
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
    for line in built_lines:
        made = line_cards(line, hints, version_left)
        check_one_card_per_line(line, made)
        for card in made:
            if scope is not None:
                card["scope"] = "; ".join(scope["lines"][line["id"]])
            cards[card["id"]] = card
        pictures[picture_path(line["id"])] = screen_png(oldtest.current_picture(line, pages,
                                                                                                         crops))
    refresh = refresh_queue({x["id"]: x for x in built_lines}, hints)
    docs = {p["doc"] for p in catalogue.pages.values()}
    if scope is not None:              # the documents of the desk's lines, the held ones, those with a document save
        docs = ({x["doc"] for x in built_lines} | set(held_docs) | set(scope.get("documents", ()))) & docs
    for doc in sorted(docs):
        for kind in ("doctag", "script"):
            cards[f"{kind}/{doc}"] = {"id": f"{kind}/{doc}", "kind": kind, "role": "document", "document": doc,
                                      "about": doc, "section": HELD if doc in held_docs else DOCUMENTS, "group": doc,
                                      "prefill": None, "mark": None}
    cards["msg/box"] = {"id": "msg/box", "kind": "msg", "role": "message", "about": "box", "section": MESSAGES,
                        "group": "the owner", "prefill": None, "mark": None}
    for card in cards.values():
        card["card"] = kinds[card["kind"]]["card"] if card["kind"] in kinds else card["kind"]
    check_built_kinds(cards)
    place_cards(cards, version)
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
                                                    "scope")}
                        for i, c in cards.items()}}
    built = Desk(cards, counts, record, refresh,
                 {"lines": held, "of": f"of the {len(test_lines)} test-document lines", "version": current,
                  **({"apart": held_apart} if held_apart else {})},
                 pictures, kinds)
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

def page_data(built):
    return {"cards": sorted(built.cards.values(), key=lambda c: c["place"]), "kinds": built.kinds,
            "counts": built.counts, "held_out": built.held_out, "version": built.record["version"]}


def write(folder, built):
    """The page's files: index.html with the desk's data inside, desk.js, the line pictures, desk.json."""
    folder = Path(folder)
    (folder / "pictures").mkdir(parents=True)
    nested = [rel for rel in built.pictures if rel.count("/") != 1 or not rel.startswith("pictures/")]
    if nested:                                       # release 35: a picture lies directly in pictures/
        raise ValueError(f"{nested[0]}: not a flat picture name under pictures/")
    for rel, data in built.pictures.items():
        (folder / rel).write_bytes(data)
    data = json.dumps(page_data(built), ensure_ascii=False).replace("</", "<\\/")
    template = files("ghtr").joinpath("desk_page", "index.html").read_text(encoding="utf-8")
    (folder / "index.html").write_text(template.replace("__DESK_DATA__", data), encoding="utf-8")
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


def render(folder):
    """Run the page's own JavaScript over every card in the headless browser; -> {"rendered", "problems"}."""
    folder = Path(folder)
    data = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    rendered_files = page_files(folder)                # the files this render read, for the publish set
    rendered_desk = desk_json_sha(folder)
    with playwright_session() as p:
        b = browser(p)
        page = b.new_page()
        page.goto((folder / "index.html").resolve().as_uri())
        page.wait_for_function("window.__deskReady === true")
        found = page.eval_on_selector_all(".card", "els => els.map(e => ({id: e.dataset.card, text: e.innerText, "
                                          "note: !!e.querySelector('textarea.note'), "
                                          "picture: !!(e.querySelector('img') && e.querySelector('img').naturalWidth), "
                                          "box: !!e.querySelector('svg polygon.outline'), kind: e.dataset.kind, "
                                          "pressed: e.querySelectorAll('[aria-pressed=true],[checked]').length}))")
        b.close()
    rendered = [f["id"] for f in found]
    problems = [f"{i}: not rendered" for i in sorted(set(data["cards"]) - set(rendered))]
    problems += [f"{f['id']}: no free note" for f in found if not f["note"]]
    problems += [f"{f['id']}: a button looks pre-chosen" for f in found if f["pressed"]]
    named = [f for f in found if f["kind"] in NAMED_KINDS]           # the desk for named lines: picture and box
    cards = {c["id"]: c for c in json.loads(_page_data_text(folder))["cards"]}
    pictured = [f for f in found if f["kind"] in NAMED_KINDS or cards.get(f["id"], {}).get("picture")]
    problems += [f"{f['id']}: no picture" for f in pictured if not f["picture"]]      # release 35 review: every card
    problems += [f"{f['id']}: no box" for f in named if not f["box"]]
    for f in found:
        problems += [f"{f['id']}: {why}" for why in unseen(cards.get(f["id"], {}), f["text"])]
    result = {"rendered": rendered, "problems": problems, "shown": {f["id"]: f["text"] for f in found},
              "files": rendered_files, "desk_json": rendered_desk}
    (folder / "render.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return result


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
    if card.get("held_out") and card["held_out"] not in text:
        out.append("does not show its held-out reason")
    if card.get("mark") and f"{card['mark']} {card['action']}" not in text:
        out.append("does not show its mark and action")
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
        page.goto((Path(folder) / "index.html").resolve().as_uri())
        page.wait_for_function("window.__deskReady === true")
        kinds_seen = set()
        for card in page.query_selector_all(".card"):
            kind = card.get_attribute("data-kind")
            if kind in kinds_seen:
                continue
            kinds_seen.add(kind)
            waiting = []
            for button in card.query_selector_all("button"):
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
