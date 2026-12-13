"""The production desk (change production-desk, release 31; owner 2026-12-11: records/owner_words/
2026-12-11-production-desk.txt, "go, keep the old desk link. We should remember that the htr desk is not the replacement
of the experiment cards").

The whole desk by commands, around desk.py's tested functions: hints (a model reads every catalogue line's current
picture), a build into <output>/desk/<name>/ with the sha256 of every page file, the render record of the files it read,
the publish set for the one desk page (records/desk_page.toml), and a record per published version
(records/desk_versions/<NNNN>.json) that the next build compares against. Publishing itself is the agent's tool step:
exactly the files of the publish set, to the page the set names.
"""
import hashlib
import json
import os
import shutil
import tempfile
import tomllib
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path

from . import catalogue, desk, ledger, named_desk, reading, release, testset
from .owner_sources import require_words
from .roots import RunNameUsed, create_record, existing_run, latest_run, planned_run, records_home, run_folder

PAGE_RECORD = "desk_page.toml"
VERSIONS = "desk_versions"
TEMPLATE_FILES = (("desk_page", "index.html"), ("desk_page", "store.js"), ("desk_page", "desk.js"),
                  ("desk_cards.toml",), ("routes.toml",))
DeskError = desk.DeskError
# The budget of one desk (release 32): cards, all its bytes (pictures and the page's data), a picture's bytes. The
# publish set goes to the page in calls within the artifact limits (256 files and 64 MiB a call; kept under both).
DESK_BUDGET = {"cards": 1500, "bytes": 150_000_000, "picture_bytes": desk.SHEET_BYTES_MAX}
CALL_LIMIT = {"files": 250, "bytes": 60 * 1024 * 1024}
# One version of the page holds at most 512 files (the host, 2026-12-13: "manifest exceeds 512 entries"); the publish
# set removes first and refuses a call that would pass it (release 37).
PAGE_FILE_CAP = 512
DEFAULT_TITLE = desk.DEFAULT_TITLE


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def latest_catalogue(cfg):
    last = latest_run(cfg, "catalogue")
    if last is None:
        raise DeskError("catalogue: no build yet; the desk is built from the latest catalogue build")
    return last, catalogue.read_build(last)


# --- The desk's scope (release 32) ------------------------------------------------------------------------------------

def load_round(built_catalogue, path):
    """A named round file ({"cards": [{"line": <line id>, "reason": <words>}]}): every line in the catalogue, every
    item with its reason."""
    if not path:
        return []
    try:
        items = _json(path)["cards"]
    except (KeyError, TypeError, ValueError) as e:
        raise DeskError(f"round {Path(path).name}: not a lines file with cards ({e})") from None
    for item in items:
        if not isinstance(item, dict) or not str(item.get("reason") or "").strip():
            raise DeskError(f"round {Path(path).name}: {item!r} has no reason")
        if item.get("line") not in built_catalogue.lines:
            raise DeskError(f"round {Path(path).name}: line {item.get('line')!r} is not in the catalogue")
    return items


DOCUMENT_CARDS = ("doctag", "script", "document")       # document: one card per document (release 37)


def document_saves(cfg):
    """The documents with a document-level save (a document tag or script tag) in the ledger."""
    home = records_home(cfg, "ledger")
    if not home.is_dir():
        return set()
    return {r["key"].split("/", 1)[1] for r in ledger.read(home)
            if r["key"].split("/", 1)[0] in DOCUMENT_CARDS and "/" in r["key"]}


def scope_of(cfg, built_catalogue, round_items=()):
    """{"lines": {line id: [reasons]}, "out": {reason: count}, "apart": {reason: count}, "documents": [doc]}:
    (a) the lines of the current test version's documents (the documents of its rows, of the test-role lines, and of
    its held-out entries matched to a test line by id or by label), (b) the lines with an owner save of any kind,
    (c) the round's lines; teacher lines and held documents' lines stated apart; every other line counted out by
    reason. Documents: those of the desk's lines, the held ones, and those with a document-level save."""
    tests_home = records_home(cfg, "tests")
    current = testset.current(tests_home)
    lines = built_catalogue.lines
    test_docs = {x["doc"] for x in lines.values() if x["role"] in desk.TEST_ROLES}
    if current:
        rows, version = testset.read_version(tests_home, current)
        test_docs |= {lines[r["id"]]["doc"] for r in rows if r["id"] in lines}
        matched, _ = desk.resolve_left_out(lines, version.get("left_out", []))
        test_docs |= {lines[i]["doc"] for i in matched}
    rounds = {}
    for item in round_items:
        rounds.setdefault(item["line"], []).append(f"round: {item['reason']}")
    on, out, apart = {}, {}, {}
    for line_id, line in sorted(lines.items()):
        if desk.is_teacher_line(line):
            apart["teacher lines (nothing is asked of the teacher)"] = apart.get(
                "teacher lines (nothing is asked of the teacher)", 0) + 1
            continue
        if line["role"] == "held":
            apart["lines of held documents (shown by document)"] = apart.get(
                "lines of held documents (shown by document)", 0) + 1
            continue
        why = []
        if line["doc"] in test_docs:
            why.append(f"a line of a test document of {current}" if current else "a line of a test document")
        if line.get("saves"):
            why.append(desk.SAVED_REASON)
        why += rounds.get(line_id, [])
        if why:
            on[line_id] = why
            continue
        reason = f"a {line['role']} line with no owner save, not in a round"
        out[reason] = out.get(reason, 0) + 1
    all_docs = {p["doc"] for p in built_catalogue.pages.values()}
    held_docs = {x["doc"] for x in lines.values() if x["role"] == "held"}
    documents = ({lines[i]["doc"] for i in on} | held_docs | document_saves(cfg)) & all_docs
    return {"lines": on, "out": out, "apart": apart, "documents": sorted(documents)}


# --- Hints ------------------------------------------------------------------------------------------------------------

def make_hints(cfg, model_run, name, round_path=None):
    """The desk's lines (its scope, computed as the build computes it) read by a trained model or a soup ->
    <output>/desk-hints/<name>/."""
    last, built = latest_catalogue(cfg)
    scope = scope_of(cfg, built, load_round(built, round_path))
    model, _view, _says, extra = reading.model_of(cfg, model_run)
    hints = desk.make_hints(model, built, cfg, only=set(scope["lines"]))
    folder = run_folder(cfg, "desk-hints", name)
    _write_json(folder / "hints.json", hints)
    record = {"name": name, "model_sha256": model.hash(), "model": getattr(model, "name", None), **extra,
              "train_run": str(model_run), "catalogue": last.name, "lines": len(hints),
              "scope": {"lines": len(scope["lines"]), "out": scope["out"], "apart": scope["apart"],
                        "round": _sha(Path(round_path).read_bytes()) if round_path else None},
              "package": release.stamp(),
              "made_at": datetime.now(timezone.utc).isoformat()}
    _write_json(folder / "hints_record.json", record)
    return record


def hints_job(cfg, name, model_args, ghtr, config, extra=()):
    """The queue job that makes hints NAME: kind "reading", one step, its hints.json named as what it writes."""
    return {"name": f"desk-hints-{name}", "kind": "reading", "version": release.stamp(),
            "steps": [{"name": "hints", "command": [ghtr, "desk", "hints", *model_args, *extra, "--name", name,
                                                    "--config", config],
                       "writes": [str(planned_run(cfg, "desk-hints", name) / "hints.json")]}]}


# --- Build ------------------------------------------------------------------------------------------------------------

def versions(cfg):
    folder = records_home(cfg, VERSIONS)
    return sorted(folder.glob("[0-9][0-9][0-9][0-9].json")) if folder.is_dir() else []


def newest_version(cfg):
    found = versions(cfg)
    return _json(found[-1]) if found else None


def template_sha():
    root = files("ghtr")
    return _sha(b"".join(root.joinpath(*parts).read_bytes() for parts in TEMPLATE_FILES))


def package_stamp():
    return release.stamp()


def pictures_sha(pictures):
    """One hash over the desk's pictures: each served path and its bytes, in path order."""
    h = hashlib.sha256()
    for rel in sorted(pictures):
        h.update(rel.encode("utf-8") + b"\0" + _sha(pictures[rel]).encode("ascii") + b"\n")
    return h.hexdigest()


def desk_sha(record):
    """The desk record's hash without what every new version changes by itself (its number, the package, the
    sections' in / out against the previous desk): two builds from the same inputs hash alike."""
    version = record["version"]
    kept = {k: v for k, v in record.items() if k not in ("version", "package", "sections")}
    text = json.dumps(kept, sort_keys=True, ensure_ascii=False).replace(f"(desk v{version})", "(desk v)")
    return _sha(text.encode("utf-8"))


def scope_exits(previous, scope, exits_path, built_catalogue):
    """The previous desk's lines that leave the scope: each needs a recorded exit ([{"line", "reason"}]). A document
    left with no desk line and no document save leaves with its two cards, by the reason of its lines' exit; ->
    (the line exits with their labels, the document exits, the card ids that may leave)."""
    exits = _json(exits_path) if exits_path else []
    before = {c["line_id"]: c["line"] for c in (previous or {}).get("desk", {}).get("cards", {}).values()
              if c.get("line_id")}
    named = {}
    for item in exits:
        if not isinstance(item, dict) or not str(item.get("reason") or "").strip():
            raise DeskError(f"scope exits: {item!r} has no reason")
        if item.get("line") not in before:
            raise DeskError(f"scope exits: line {item.get('line')!r} is not on the previous desk")
        named[item["line"]] = item["reason"]
    leaving = sorted(i for i in before if i not in scope["lines"] and i not in named)
    if leaving:
        labels = ", ".join(before[i] for i in leaving[:10])
        raise DeskError(f"{len(leaving)} lines leave the desk's scope without a recorded reason: {labels} "
                        "(--scope-exits FILE)")
    if not previous:
        return [], [], []
    cards = [i for i, c in previous["desk"]["cards"].items() if c.get("line_id") in named]
    by_doc = {}
    for line_id, reason in named.items():
        line = built_catalogue.lines.get(line_id)
        if line is not None:
            by_doc.setdefault(line["doc"], reason)
    documents, kept = [], set(scope["documents"])
    for card_id in sorted(previous["desk"]["cards"]):
        kind, _, doc = card_id.partition("/")
        if kind not in DOCUMENT_CARDS or doc in kept:
            continue
        if doc not in by_doc:
            raise DeskError(f"document {doc} leaves the desk ({card_id}) without a recorded reason: none of its "
                            "lines has a recorded exit")
        documents.append({"card": card_id, "document": doc, "reason": by_doc[doc]})
        cards.append(card_id)
    return [{"line": i, "label": before[i], "reason": r} for i, r in named.items()], documents, cards


def check_budget(made):
    """The desk within its budget: cards, a picture's bytes, all bytes (pictures and the page's data)."""
    budget = DESK_BUDGET
    if len(made.cards) > budget["cards"]:
        raise DeskError(f"the scope gives {len(made.cards)} cards, over the budget of {budget['cards']} cards")
    files = len(made.pictures) + len(desk.PAGE_FILES)       # what the page holds (release 37 review, finding 4)
    if files > PAGE_FILE_CAP:
        n = made.picture_counts or {}
        raise DeskError(f"the desk gives {files} page files ({n.get('sheets')} sheets of {n.get('line pictures')} line "
                        f"pictures, {n.get('regions')} regions and {len(desk.PAGE_FILES)} page files), over the "
                        f"page's cap of {PAGE_FILE_CAP} files")
    big = sorted((len(v), k) for k, v in made.pictures.items() if len(v) > budget["picture_bytes"])
    if big:
        raise DeskError(f"{big[-1][1]} is {big[-1][0]} bytes, over the budget of {budget['picture_bytes']} bytes a "
                        "picture")
    total = sum(len(v) for v in made.pictures.values()) + len(json.dumps(desk.page_data(made), ensure_ascii=False)
                                                               .encode("utf-8"))
    if total > budget["bytes"]:
        raise DeskError(f"the desk is {total} bytes, over the budget of {budget['bytes']} bytes")
    return total


def _member_card(cfg, run):
    """A soup member's card, from its training result under the output root; None when it cannot be found."""
    from .roots import InputRefused

    try:
        result = json.loads((existing_run(cfg, "train", str(run)) / "result.json").read_text(encoding="utf-8"))
    except (InputRefused, OSError, ValueError):
        return None
    card = result.get("card") if isinstance(result, dict) else None
    return card if isinstance(card, str) and card else None


def model_words(cfg, hints_record, hints_name, with_hints=True):
    """How the page names the model that made a hints set, in plain words from its record (real desk, 2026-12-12): a
    soup by its name and members ("soup-P-10 (average of 10 card P models)", the card when every member's training
    result names the same one), a trained run by its name and card; else the model's name (with the hints' name when
    `with_hints`, so two hints sets of one model stay apart). Never the base model's name alone when the record says
    more."""
    soup = hints_record.get("soup")
    if soup:
        members = soup.get("members") or []
        cards = {_member_card(cfg, m) for m in members}
        card = next(iter(cards)) if len(cards) == 1 and None not in cards else None
        return f"{soup['name']} (average of {len(members)} {f'card {card} ' if card else ''}models)"
    if hints_record.get("card"):
        run = Path(str(hints_record.get("train_run") or "")).name or hints_name
        return f"{run} (a card {hints_record['card']} model)"
    name = hints_record.get("model") or hints_record["model_sha256"][:12]
    return f"{name} (hints {hints_name})" if with_hints else name


def earlier_saves(cfg, built_catalogue):
    """{key: the latest save of that key} among the ledger records the catalogue build read (notes left out): what marks
    a document, script or choice card done (release 36)."""
    home = records_home(cfg, "ledger")
    if not home.is_dir():
        return {}
    out = {}
    for r in ledger.read(home)[:built_catalogue.record["ledger_count"]]:
        if r.get("collection") != "notes" and r.get("kind") != "note":
            out[r["key"]] = r
    return out


def build(cfg, name, hints_name, removals_path=None, round_path=None, exits_path=None, variants_name=None,
          langcheck_name=None, notes_path=None):
    """-> (build record, folder), or (None, newest version) when the inputs equal the newest recorded version's.
    Inputs: the catalogue build, the current test version, the hints, the page template, the removals, the package,
    the configuration file, the pictures' bytes and the desk record (review 2026-12-11, finding 3); the second hints
    set of the variant cards (release 36)."""
    last, built_catalogue = latest_catalogue(cfg)
    hints_folder = existing_run(cfg, "desk-hints", hints_name)
    hints_bytes = (hints_folder / "hints.json").read_bytes()
    hints_record = _json(hints_folder / "hints_record.json")
    variants, variants_bytes = None, None
    if variants_name:
        if variants_name == hints_name:
            raise DeskError("--variants names the desk's own hints; the variants need a second hints set")
        variants_folder = existing_run(cfg, "desk-hints", variants_name)
        variants_bytes = (variants_folder / "hints.json").read_bytes()
        variants_record = _json(variants_folder / "hints_record.json")
        variants = {"hints": json.loads(variants_bytes), "model": variants_record.get("model"),
                    "by": model_words(cfg, variants_record, variants_name),
                    "main_by": model_words(cfg, hints_record, hints_name)}
    langcheck, langcheck_bytes = language_check_of(cfg, langcheck_name, notes_path, hints_name, hints_bytes)
    removals = _json(removals_path) if removals_path else []
    tests_home = records_home(cfg, "tests")
    previous = newest_version(cfg)
    scope = scope_of(cfg, built_catalogue, load_round(built_catalogue, round_path))
    exits, document_exits, left = scope_exits(previous, scope, exits_path, built_catalogue)
    made = desk.build(cfg, built_catalogue, tests_home, json.loads(hints_bytes),
                      previous=previous["desk"] if previous else None, removals=removals, scope=scope, left=left,
                      hint_model=model_words(cfg, hints_record, hints_name, with_hints=False), variants=variants,
                      earlier=earlier_saves(cfg, built_catalogue), langcheck=langcheck)
    total = check_budget(made)
    made.notes_report = notes_report(langcheck, made.cards)
    inputs = {"catalogue": {"run": last.name, **{k: built_catalogue.record[k] for k in ("ledger_head", "ledger_count")}},
              "test_version": testset.current(tests_home),
              "hints": {"name": hints_name, "sha256": _sha(hints_bytes)},
              "page": template_sha(),
              "removals": _sha(Path(removals_path).read_bytes()) if removals_path else None,
              "package": package_stamp(),
              "config": _sha(Path(cfg.path).read_bytes()),
              "pictures": pictures_sha(made.pictures),
              "desk": desk_sha(made.record),
              "scope": _sha(json.dumps(scope, sort_keys=True, ensure_ascii=False).encode("utf-8")),
              "round": _sha(Path(round_path).read_bytes()) if round_path else None,
              "exits": _sha(Path(exits_path).read_bytes()) if exits_path else None,
              "variants": {"name": variants_name, "sha256": _sha(variants_bytes)} if variants_name else None,
              "title": page_title(cfg),
              "langcheck": {"name": langcheck_name, "sha256": _sha(langcheck_bytes)} if langcheck_name else None,
              "notes": _sha(Path(notes_path).read_bytes()) if notes_path else None}
    if previous is not None and previous["inputs"] == inputs:
        return None, previous
    folder = planned_run(cfg, "desk", name)
    if folder.exists():
        raise RunNameUsed(f"run name already used: desk/{name}")
    folder.parent.mkdir(parents=True, exist_ok=True)
    # release 35: written into a hidden sibling and moved into place only when every file is written; a failed build
    # leaves nothing under the desk's name (its own half-written sibling goes with it)
    work = Path(tempfile.mkdtemp(prefix=f".{name}.being-built-", dir=folder.parent))
    try:
        record = _write_build(work, made, inputs, previous, name, hints_name, hints_record, hints_bytes, scope,
                              round_path, exits, document_exits, total)
        if folder.exists():
            raise RunNameUsed(f"run name already used: desk/{name}")
        work.chmod(0o755)                            # release 35 review: the mode run_folder gives, not mkdtemp's 0700
        os.rename(work, folder)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return record, folder


NOTES_LISTED = 10


def notes_report(langcheck, cards):
    """Release 39 review: Claude's notes given, shown on a card, and not shown (its line has no reading card with the
    hint the note was made on), the first of those by line; None without notes."""
    notes = (langcheck or {}).get("notes") or {}
    if not notes:
        return None
    cards = cards.values() if isinstance(cards, dict) else cards
    shown = {c.get("line_id") for c in cards if (c.get("langcheck") or {}).get("proposed")}
    missing = sorted(line for line in notes if line not in shown)
    return {"given": len(notes), "shown": len(notes) - len(missing), "not shown": len(missing),
            "first not shown": missing[:NOTES_LISTED]}


def language_check_of(cfg, name, notes_path, hints_name, hints_bytes):
    """Release 39: the language check `name` (made from these very hints, by name and sha256) and Claude's notes ->
    ({"lines", "notes"}, the check's bytes), or (None, None) without one."""
    from . import langcheck

    if not name:
        if notes_path:
            raise DeskError("--notes goes with --langcheck (the notes are on a language check's lines)")
        return None, None
    data = (existing_run(cfg, "desk-langcheck", name) / "langcheck.json").read_bytes()
    check = json.loads(data)
    made_from = check["inputs"]["hints"]
    if made_from != {"name": hints_name, "sha256": _sha(hints_bytes)}:
        raise DeskError(f"the language check {name} was made from hints {made_from['name']} "
                        f"({made_from['sha256'][:12]}), not from {hints_name} ({_sha(hints_bytes)[:12]}); make it again")
    try:
        notes = langcheck.load_notes(notes_path, check, name) if notes_path else {}
    except langcheck.LangcheckError as e:
        raise DeskError(str(e)) from None
    return {"lines": check["lines"], "notes": notes}, data


def _write_build(folder, made, inputs, previous, name, hints_name, hints_record, hints_bytes, scope, round_path, exits,
                 document_exits, total):
    made.title = inputs["title"]
    desk.write(folder, made)
    changed = (sorted(k for k in inputs if inputs[k] != previous["inputs"].get(k)) if previous
               else ["first version"])
    record = {"name": name, "desk_version": made.record["version"], "previous": previous["version"] if previous else None,
              "inputs": inputs, "changed": changed,
              "hints": {"name": hints_name, "model_sha256": hints_record["model_sha256"], "sha256": _sha(hints_bytes)},
              "sections": made.record["sections"], "counts": made.counts, "refresh": made.refresh,
              "scope": {"lines": len(scope["lines"]), "out": scope["out"], "apart": scope["apart"],
                        "documents": len(scope["documents"]),
                        "round": Path(round_path).name if round_path else None, "exits": exits,
                        "document_exits": document_exits},
              "held_out": {"apart": made.held_out.get("apart", {})},
              "notes": made.notes_report,
              "pictures": {"max_side": named_desk.SCREEN, "count": len(made.pictures), **made.picture_counts},
              "bytes": total, "budget": DESK_BUDGET,
              "files": desk.page_files(folder), "desk_json": desk.desk_json_sha(folder), "package": release.stamp(),
              "built_at": datetime.now(timezone.utc).isoformat()}
    _write_json(folder / "build.json", record)
    return record


# --- The page and the publish set -------------------------------------------------------------------------------------

def page_record(cfg):
    path = records_home(cfg, PAGE_RECORD)
    if not path.is_file():
        raise DeskError(f"no desk page: records/{PAGE_RECORD} names none (ghtr desk page set)")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def page_title(cfg):
    """The page's <title>: records/desk_page.toml's `title`, else the desk page's title on the owner's link."""
    path = records_home(cfg, PAGE_RECORD)
    title = tomllib.loads(path.read_text(encoding="utf-8")).get("title") if path.is_file() else None
    return title or DEFAULT_TITLE


def set_page(cfg, slug, url, owner_words, title=None):
    """records/desk_page.toml, written once: the one page the desk is published to."""
    require_words(cfg, owner_words, "the desk page", DeskError)
    path = records_home(cfg, PAGE_RECORD)
    if path.exists():
        raise DeskError(f"records/{PAGE_RECORD} is written once; it names {page_record(cfg)['slug']}")
    text = (f"# The one desk page (ghtr desk page set, {datetime.now(timezone.utc).isoformat()}).\n"
            f"slug = {json.dumps(slug)}\nurl = {json.dumps(url)}\nowner_words = {json.dumps(owner_words)}\n"
            + (f"title = {json.dumps(title, ensure_ascii=False)}\n" if title else ""))
    path.parent.mkdir(parents=True, exist_ok=True)
    create_record(path, text.encode("utf-8"))
    return path


def check_files(folder, name):
    """The page files and desk.json now, as built and as rendered: all three alike, every file named; -> (build
    record, render record, page files now)."""
    record = _json(folder / "build.json")
    rendered = folder / "render.json"
    if not rendered.is_file():
        raise DeskError(f"{name} is not rendered: run ghtr desk render {name} first")
    result = _json(rendered)
    cards = _json(folder / "desk.json")["cards"]
    if result["problems"] or sorted(result["rendered"]) != sorted(cards):
        raise DeskError(f"render tests failed for {name}; nothing is published")
    now = desk.page_files(folder)
    views = {"now": {**now, "desk.json": desk.desk_json_sha(folder)},
             "build": {**record["files"], "desk.json": record.get("desk_json")},
             "render": {**result.get("files", {}), "desk.json": result.get("desk_json")}}
    for rel in sorted(set().union(*views.values())):
        found = {k: v.get(rel) for k, v in views.items()}
        if len(set(found.values())) != 1:
            where = ", ".join(f"{k} {(v or 'missing')[:12]}" for k, v in found.items())
            raise DeskError(f"{rel} differs between the build, its render and the disk ({where}); "
                            "build and render again")
    wrong = desk.check_line_pictures(folder)[0]          # each box holds its own line's picture (release 38 review)
    if wrong:
        raise DeskError(f"{name}: {wrong[0]}; nothing is published")
    return record, result, now


def calls_of(folder, files_now):
    """The publish set in calls within the artifact limits: the pictures first, the page's scripts, index.html in the
    last call (the page changes only after what it shows is there)."""
    order = sorted(r for r in files_now if r.startswith("pictures/")) + [r for r in ("store.js", "desk.js")
                                                                          if r in files_now] + ["index.html"]
    calls, size = [[]], 0
    for rel in order:
        n = (Path(folder) / rel).stat().st_size
        if n > CALL_LIMIT["bytes"]:
            raise DeskError(f"{rel} is {n} bytes, over the {CALL_LIMIT['bytes']} bytes of one publish call")
        if calls[-1] and (len(calls[-1]) >= CALL_LIMIT["files"] or size + n > CALL_LIMIT["bytes"]):
            calls.append([])
            size = 0
        calls[-1].append(rel)
        size += n
    return calls


def removals_by_call(before, now, remove, calls):
    """The files removed, call by call (a list beside `calls`): with the last call, index.html's, so the page changes
    only after what it shows is there; when the old and new files together would pass PAGE_FILE_CAP, as many as the cap
    needs go with the first call (release 37 review, finding 3)."""
    per_call = [[] for _ in calls]
    early = max(0, len(set(before) | set(now)) - PAGE_FILE_CAP)
    per_call[0] += list(remove[:early])
    per_call[-1] += list(remove[early:])
    return per_call


def check_cap(before, per_call, calls):
    """The page's files after each call (the newest recorded version's, less that call's removals, plus the calls so
    far) within PAGE_FILE_CAP, else refused with the counts (release 37)."""
    held = set(before)
    for k, (call, gone) in enumerate(zip(calls, per_call), 1):
        held = (held - set(gone)) | set(call)
        if len(held) > PAGE_FILE_CAP:
            raise DeskError(f"publish-set refuses: the page would hold {len(held)} files after call {k} of "
                            f"{len(calls)} ({len(before)} there now, {sum(map(len, per_call))} removed), over the cap "
                            f"of {PAGE_FILE_CAP} files of one version")


def publish_set(cfg, name):
    """publish.json: the page and every page file (served path, absolute path, sha256), only when render passed for
    exactly the files on disk, which are the build's (desk.json included in the check, not published)."""
    folder = existing_run(cfg, "desk", name)
    page = page_record(cfg)
    record, _, now = check_files(folder, name)
    before = set((newest_version(cfg) or {}).get("files", {}))
    remove, calls = sorted(before - set(now)), calls_of(folder, now)
    per_call = removals_by_call(before, now, remove, calls)
    check_cap(before, per_call, calls)
    out = {"slug": page["slug"], "url": page["url"], "desk": name, "desk_version": record["desk_version"],
           "desk_json": record["desk_json"],
           "files": [{"as": rel, "path": str(folder / rel), "sha256": sha} for rel, sha in sorted(now.items())],
           "calls": calls, "call_limit": CALL_LIMIT, "remove": remove, "remove_per_call": per_call,
           "cap": PAGE_FILE_CAP}
    _write_json(folder / "publish.json", out)
    return out


def published(cfg, name, artifact_version):
    """records/desk_versions/<NNNN>.json, written once, after the publish set's files went to the page; the files are
    checked again (now, build, render, publish set), the page against records/desk_page.toml, and an artifact version
    is recorded once."""
    folder = existing_run(cfg, "desk", name)
    if not (folder / "publish.json").is_file():
        raise DeskError(f"{name} has no publish set: run ghtr desk publish-set {name} first")
    publish = _json(folder / "publish.json")
    record, _, now = check_files(folder, name)
    listed = {f["as"]: f["sha256"] for f in publish["files"]}
    if listed != now:
        differ = sorted(set(listed) ^ set(now) | {k for k in set(listed) & set(now) if listed[k] != now[k]})
        raise DeskError(f"the publish set is not the files on disk ({', '.join(differ)}); run publish-set again")
    page = page_record(cfg)
    if publish["slug"] != page["slug"]:
        raise DeskError(f"the publish set names page {publish['slug']}, the desk page is {page['slug']}")
    version = record["desk_version"]
    newest = newest_version(cfg)
    n = newest["version"] if newest else 0
    if version <= n:
        raise DeskError(f"desk v{version} is recorded already; a version is written once")
    if version != n + 1:
        raise DeskError(f"desk v{version} does not follow the newest recorded version v{n}")
    for path in versions(cfg):
        if _json(path)["artifact_version"] == artifact_version:
            raise DeskError(f"artifact version {artifact_version} is recorded already ({path.name})")
    out = {"version": version, "slug": publish["slug"], "url": publish["url"], "artifact_version": artifact_version,
           "build": name, "inputs": record["inputs"], "files": record["files"], "desk_json": record["desk_json"],
           "hints": record["hints"], "sections": record["sections"], "changed": record["changed"],
           "previous": record["previous"], "package": release.stamp(),
           "recorded_at": datetime.now(timezone.utc).isoformat(), "desk": _json(folder / "desk.json")}
    path = records_home(cfg, VERSIONS) / f"{version:04d}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        create_record(path, (json.dumps(out, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    except FileExistsError:
        raise DeskError(f"desk v{version} is recorded already; a version is written once") from None
    return path


def live_files(path):
    """{served path: sha256} of the live page: a JSON file of that shape, or a folder of the live files."""
    path = Path(path)
    if path.is_dir():
        return {p.relative_to(path).as_posix(): _sha(p.read_bytes()) for p in sorted(path.rglob("*")) if p.is_file()}
    found = _json(path)
    if not isinstance(found, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in found.items()):
        raise DeskError(f"{path.name}: not a JSON object of served path -> sha256")
    return found


def verify(cfg, export_path, name, live_index=None, live=None):
    """desk.verify for the build's desk, and the live page against the build: its whole file set (`live`: a JSON
    {served path: sha256} or a folder; every extra, missing or differing file named), or its index.html alone."""
    folder = existing_run(cfg, "desk", name)
    _, built_catalogue = latest_catalogue(cfg)
    report = desk.verify(cfg, export_path, _json(folder / "desk.json"), records_home(cfg, "ledger"), built_catalogue)
    report["live page"] = []
    built = _json(folder / "build.json")["files"]
    lead = f"the live page is not desk {name}'s build"
    if live is not None:
        found = live_files(live)
        for rel in sorted(set(built) | set(found)):
            if rel not in found:
                report["live page"].append(f"{lead}: {rel} is missing")
            elif rel not in built:
                report["live page"].append(f"{lead}: {rel} is extra")
            elif found[rel] != built[rel]:
                report["live page"].append(f"{lead}: {rel} differs")
    if live_index is not None and _sha(Path(live_index).read_bytes()) != built["index.html"]:
        report["live page"].append(f"{lead}: its index.html differs")
    return report


# --- The page's store, read back ---------------------------------------------------------------------------------------

def export_from_dump(dump_path, out_path, now=None):
    """The page's database as the agent reads it ({collection: [{id, data}]}) -> the export `ledger sync` reads: the
    package's collections (ledger.KINDS and their _log) kept, every other collection dropped and counted by name."""
    dump = _json(dump_path)
    if not isinstance(dump, dict):
        raise DeskError(f"{Path(dump_path).name}: not a JSON object of collection -> documents")
    kept, dropped, collections = {}, {}, {}
    for collection, docs in sorted(dump.items()):
        if collection.removesuffix(ledger.LOG_SUFFIX) not in ledger.KINDS:
            dropped[collection] = len(docs)
            continue
        entries = []
        for doc in docs:
            data = doc.get("data") if isinstance(doc, dict) else None
            if not isinstance(data, dict) or not data.get("key"):
                raise DeskError(f"{collection}: document {doc.get('id') if isinstance(doc, dict) else doc!r} has no "
                                "data with a key")
            entries.append(data)
        collections[collection] = entries
        kept[collection] = len(entries)
    out_path = Path(out_path)
    if out_path.exists():
        raise DeskError(f"{out_path} exists; an export is written once")
    at = (now or datetime.now(timezone.utc)).isoformat().replace("+00:00", "Z")
    out_path.write_text(json.dumps({"exported_at": at, "collections": collections}, ensure_ascii=False, indent=1)
                        + "\n", encoding="utf-8")
    return kept, dropped
