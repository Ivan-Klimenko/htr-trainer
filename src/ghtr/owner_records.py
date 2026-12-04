"""The owner's page and line records (card A T2, the owner's decisions of 2026-12-01): page copies, turn marks and line
tags. Each is a records file, written only by its command (`ghtr records page-copy | turn-mark | line-tag add`) and
read by the training-set build.

- records/page_copies.toml, [[copies]] page, copy_of, source: the page is a copy of another page and carries no role
  of its own; its lines leave every set under "a copy of <page>". A page under several names is one page (one hash).
- records/turn_marks.toml, [[marks]] line, cut, turn, source: the owner's look at a line's cut; "right" lets a line the
  cutter turned train, "upside down" keeps it out. A mark holds only for its cut; a mark on a new cut is a new entry,
  the earlier one stays as history.
- records/document_tags.toml, [lines."<label>"] kind, source: a line that is not handwriting (a stamp, typed or
  printed), out of Georgian sets like a printed document's lines.

A source is an owner's decision (decision:<id>), a ledger record, or the owner's own words (owner_words:<name>, a file
in records/owner_words); a decision written by anyone else is refused.
"""
import hashlib
import json
import re
import tomllib

from . import release
from .owner_sources import OWNER_WORDS, OwnerSourceError, owner_words_file, pending_or_none
from .roots import create_record, latest_run, records_home, write_record
from .split import SplitError, check_source, not_the_owners

PAGE_COPIES = "page_copies.toml"
TURN_MARKS = "turn_marks.toml"
TAGS = "document_tags.toml"
TURNS = ("right", "upside down")
LINE_KINDS = ("stamp", "typed", "printed", "double")
LINE_REASONS = {"stamp": "stamp, not handwriting", "typed": "typed, not handwriting",
                "printed": "printed, not handwriting",
                "double": "a double: another cut on its page covers the same writing"}   # set aside (ghtr.doubles)
UPSIDE_DOWN = "turn marked upside down: the cutter's turn is wrong for this line, out until fixed"
STALE = "turn mark made on an earlier cut: a re-cut line needs a new look"
NOT_A_LINE = "the owner: not a line"           # a choice on the desk for named lines (named_desk.NOT_A_LINE)
TAGS_LINES = "document_tags.toml [lines]"     # the line-tag part of the document tags, fingerprinted on its own
RECORDS_FILES = "records_files"                # the plan's field: the sha256 of each records file a set was built with
DOORS = {"page-copy": "a page-copy record", "turn-mark": "a turn-mark record", "line-tag": "a line-tag record",
         "owner-words": "an owner's words record"}
PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


class RecordsError(Exception):
    pass


def copy_reason(copy_of):
    return f"a copy of {copy_of}"


# --- reading (the training-set build) ----------------------------------------------------------------------------------

def _read(cfg, name):
    path = records_home(cfg, name)
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def fingerprints(cfg):
    """The sha256 of each of these records a build reads, by name; only those that exist (none: an empty dict)."""
    out = {}
    for name in (PAGE_COPIES, TURN_MARKS):
        path = records_home(cfg, name)
        if path.is_file():
            out[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    data = _read(cfg, TAGS)
    if data is not None and "lines" in data:
        state = {"lines": data["lines"], "withdrawn": data["withdrawn"]} if data.get("withdrawn") else data["lines"]
        text = json.dumps(state, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        out[TAGS_LINES] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return out


def _check_source(cfg, key, source, count):
    """An owner's decision, a ledger record or the owner's words; a decision someone else wrote is refused."""
    if str(source or "").startswith(OWNER_WORDS):
        try:
            pending_or_none(cfg, key, source, words_only=True)
        except OwnerSourceError as e:
            raise SplitError(str(e)) from None
        return
    check_source(key, source, records_home(cfg, "decisions"), count)


def load_page_copies(cfg, count):
    """-> the copy rows ({"page", "copy_of", "source"}), or None without the file."""
    data = _read(cfg, PAGE_COPIES)
    if data is None:
        return None
    rows = data.get("copies", [])
    for row in rows:
        page = row.get("page")
        if not page or not row.get("copy_of"):
            raise SplitError(f"{page or '(no page)'}: a page copy names a page and the page it copies")
        _check_source(cfg, page, row.get("source"), count)
    return rows


def load_turn_marks(cfg, count):
    """-> the mark rows ({"line", "cut", "turn", "source"}), or None without the file."""
    data = _read(cfg, TURN_MARKS)
    if data is None:
        return None
    rows, seen = data.get("marks", []), {}
    for row in rows:
        line = row.get("line") or "(no line)"
        _check_source(cfg, line, row.get("source"), count)
        if row.get("turn") not in TURNS:
            raise SplitError(f"{line}: unknown turn {row.get('turn')!r} ({', '.join(TURNS)})")
        if not row.get("cut"):
            raise SplitError(f"{line}: a turn mark names no cut")
        key = (line, row["cut"])
        if seen.setdefault(key, row["turn"]) != row["turn"]:
            raise SplitError(f"{line}: cut {row['cut']} is marked both {seen[key]} and {row['turn']}")
    return rows


def load_line_tags(cfg, count):
    """-> {line label: {"kind", "source"}} from the document tags' [lines] tables, or None without any."""
    data = _read(cfg, TAGS)
    if data is None or "lines" not in data:
        return None
    tags = {}
    withdrawn = data.get("withdrawn") or {}                # release 21: a withdrawn tag no longer counts
    for label, row in data["lines"].items():
        if label in withdrawn:
            _check_source(cfg, label, withdrawn[label].get("source"), count)
            continue
        if row.get("kind") not in LINE_KINDS:
            raise SplitError(f"{label}: unknown line kind {row.get('kind')!r} ({', '.join(LINE_KINDS)})")
        _check_source(cfg, label, row.get("source"), count)
        author = not_the_owners(row["source"], records_home(cfg, "decisions"))
        if author:
            raise SplitError(f"{label}: tag source {row['source']} was written by {author}; a tag needs the owner's "
                             "decision")
        tags[label] = {"kind": row["kind"], "source": row["source"]}
    return tags


def copies_by_hash(rows, pages):
    """Copy rows -> {page hash: the page it copies}, each name resolved through the catalogue's pages (every name of a
    page is that page); an unknown page, a page copied twice two ways or a copy of a copy is refused."""
    from .trainset_base import TrainSetError

    by_name = {name: h for h, page in pages.items() for name in page["names"]}
    out = {}
    for row in rows or []:
        for name in (row["page"], row["copy_of"]):
            if name not in by_name:
                raise TrainSetError(f"{name}: not a page of the catalogue (a page copy names it)")
        page, original = by_name[row["page"]], by_name[row["copy_of"]]
        if page == original:
            raise TrainSetError(f"{row['page']}: recorded as a copy of itself ({row['copy_of']})")
        if out.setdefault(page, row["copy_of"]) != row["copy_of"] and by_name[out[page]] != original:
            raise TrainSetError(f"{row['page']}: recorded as a copy of {out[page]} and of {row['copy_of']}")
    for page, original in out.items():
        if by_name[original] in out:
            raise TrainSetError(f"{original}: a copy cannot be the page another copy copies")
    return out


def marks_by_line(rows, lines):
    """Mark rows -> {line label: {cut: turn}}; a mark on a line the catalogue does not hold stops the build."""
    from .trainset_base import TrainSetError

    labels = {x["label"] for x in lines.values()}
    out = {}
    for row in rows or []:
        if row["line"] not in labels:
            raise TrainSetError(f"{row['line']}: a turn mark on a line not in the catalogue")
        out.setdefault(row["line"], {})[row["cut"]] = row["turn"]
    return out


def check_line_tags(tags, lines):
    from .trainset_base import TrainSetError

    labels = {x["label"] for x in lines.values()}
    for label in sorted(tags or {}):
        if label not in labels:
            raise TrainSetError(f"{label}: a line tag on a line not in the catalogue")


# --- writing (the commands) ---------------------------------------------------------------------------------------------

def _q(value):
    return json.dumps(value, ensure_ascii=False)      # a JSON string is a TOML basic string


def _latest(cfg):
    from .catalogue import read_build

    folder = latest_run(cfg, "catalogue")
    if folder is None:
        raise RecordsError("no catalogue build to check names against: build one first")
    return folder.name, read_build(folder)


def _words(cfg, words, what):
    if not words or not owner_words_file(cfg, words).is_file():
        raise RecordsError(f"{what} rests on no owner's words ({words}: no such file in records/owner_words)")
    return f"{OWNER_WORDS}{words}"


def _line(built, run, label):
    found = [x for x in built.lines.values() if x["label"] == label]
    if not found:
        raise RecordsError(f"{label}: not a line of the latest catalogue build ({run})")
    return found[0]


def _append(cfg, name, text, check):
    """Append an entry's text to a records file and prove the file reads back with it."""
    path = records_home(cfg, name)
    before = path.read_text(encoding="utf-8") if path.is_file() else ""
    if before and not before.endswith("\n"):
        before += "\n"
    after = before + ("\n" if before else "") + text
    try:
        check(tomllib.loads(after))
    except (tomllib.TOMLDecodeError, KeyError, IndexError):
        _broken(name)
    write_record(path, after.encode("utf-8"))
    return path


def add_page_copy(cfg, page, copy_of, words):
    """Record that `page` is a copy of `copy_of` (either name of a page under several names)."""
    release.require(DOORS["page-copy"], cfg=cfg)
    source = _words(cfg, words, f"the page copy {page}")
    run, built = _latest(cfg)
    by_name = {name: h for h, p in built.pages.items() for name in p["names"]}
    for name in (page, copy_of):
        if name not in by_name:
            raise RecordsError(f"{name}: not a page of the latest catalogue build ({run})")
    if by_name[page] == by_name[copy_of]:
        raise RecordsError(f"{page}: {copy_of} is the same page")
    for row in (_read(cfg, PAGE_COPIES) or {}).get("copies", []):
        if by_name.get(row["page"]) == by_name[page]:
            same = by_name.get(row["copy_of"]) == by_name[copy_of]
            raise RecordsError(f"{page}: already recorded as a copy of {row['copy_of']}"
                               + ("" if same else f"; a copy of {copy_of} is refused"))
    entry = {"page": page, "copy_of": copy_of, "source": source}
    _append(cfg, PAGE_COPIES, "[[copies]]\n" + "".join(f"{k} = {_q(v)}\n" for k, v in entry.items()),
            lambda data: data["copies"][-1] == entry or _broken(PAGE_COPIES))
    return entry, run


def add_turn_mark(cfg, label, cut, turn, words):
    """Record the owner's look at a line's cut (the line's current cut in the latest build when cut is None)."""
    release.require(DOORS["turn-mark"], cfg=cfg)
    source = _words(cfg, words, f"the turn mark on {label}")
    if turn not in TURNS:
        raise RecordsError(f"{label}: unknown turn {turn!r} ({', '.join(TURNS)})")
    run, built = _latest(cfg)
    line = _line(built, run, label)
    if cut is None:
        cut = line["current_cut"]
    if cut not in {c["cut"] for c in line["cuts"]}:
        raise RecordsError(f"{label}: cut {cut} is not one of this line's cuts (latest build {run})")
    for row in (_read(cfg, TURN_MARKS) or {}).get("marks", []):
        if row.get("line") == label and row.get("cut") == cut:
            raise RecordsError(f"{label}: cut {cut} is already marked {row['turn']}"
                               + (": already recorded" if row["turn"] == turn else f"; {turn} is refused"))
    entry = {"line": label, "cut": cut, "turn": turn, "source": source}
    _append(cfg, TURN_MARKS, "[[marks]]\n" + "".join(f"{k} = {_q(v)}\n" for k, v in entry.items()),
            lambda data: data["marks"][-1] == entry or _broken(TURN_MARKS))
    return entry, run, cut == line["current_cut"]


def add_line_tag(cfg, label, kind, words):
    """Record that a line is not handwriting (its kind)."""
    release.require(DOORS["line-tag"], cfg=cfg)
    source = _words(cfg, words, f"the line tag on {label}")
    if kind not in LINE_KINDS:
        raise RecordsError(f"{label}: unknown line kind {kind!r} ({', '.join(LINE_KINDS)})")
    run, built = _latest(cfg)
    _line(built, run, label)
    old = ((_read(cfg, TAGS) or {}).get("lines") or {}).get(label)
    if old:
        raise RecordsError(f"{label}: already tagged {old['kind']}"
                           + (": already recorded" if old["kind"] == kind else f"; {kind} is refused"))
    entry = {"kind": kind, "source": source}
    _append(cfg, TAGS, f"[lines.{_q(label)}]\n" + "".join(f"{k} = {_q(v)}\n" for k, v in entry.items()),
            lambda data: data["lines"][label] == entry or _broken(TAGS))
    return entry, run


def add_owner_words(cfg, name, words):
    """Write the owner's words (bytes, verbatim) as records/owner_words/<name>.txt, once."""
    release.require(DOORS["owner-words"], cfg=cfg)
    if not PLAIN_NAME.fullmatch(name or "") or ".." in name:
        raise RecordsError(f"{name}: not a plain name (letters, digits, '.', '-' and '_')")
    if not words.decode("utf-8").strip():
        raise RecordsError(f"{name}: no words")
    path = owner_words_file(cfg, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        create_record(path, words)
    except FileExistsError:
        raise RecordsError(f"{name}: the owner's words are already recorded ({path.name}); a name is written once") \
            from None
    return path


def _moment(at):
    """A full UTC moment (ISO, with its zone) -> the ledger's form; anything else is refused by what was given."""
    from . import ledger

    try:
        return ledger.to_utc(at, "--at")
    except ledger.ExportError:
        raise RecordsError(f"{at!r}: not a UTC moment (a full ISO time with its zone, e.g. 2026-12-01T09:00:00Z)") \
            from None


def add_text_source(cfg, label, owner_words, at, text_from=None, text=None, note=None, scope=None):
    """Append the owner's dated words for a line's text to records/text_sources.jsonl, once per line and moment; words
    not later than the line's last ledger text save in the latest catalogue build are refused (the owner's latest word
    is the line's text). -> the record."""
    from . import oldtest
    from .texts import TEXT_SOURCES, last_text_save

    release.require("a text source record", cfg=cfg)
    source = _words(cfg, owner_words, f"the text source for {label}")
    moment = _moment(at)
    entries, _ = oldtest.read_input(cfg)
    entry = next((e for e in entries if "page" in e and e["label"] == label), None)
    run, built = _latest(cfg)
    line = next((x for x in built.lines.values() if x["label"] == label), None)
    if entry is None and line is None:
        raise RecordsError(f"{label}: neither an old-test entry nor a catalogue line")
    if text_from == "old-test":
        if entry is None:
            raise RecordsError(f"{label}: the old-test input does not hold this line")
        text = entry["text"]
    elif text_from is not None:
        raise RecordsError(f"{label}: unknown --text-from {text_from!r} (old-test)")
    if text is None or not str(text).strip():
        raise RecordsError(f"{label}: no text given")
    path = records_home(cfg, TEXT_SOURCES)
    before = path.read_text(encoding="utf-8") if path.is_file() else ""
    for row in (json.loads(x) for x in before.splitlines() if x.strip()):
        if row["line"] == label and _moment(row["at"]) == moment:
            raise RecordsError(f"{label}: a text source at {at} is recorded")
    last = last_text_save(line) if line is not None else None
    if last is not None and moment <= last:
        raise RecordsError(f"{label}: the owner saved a text on {last}, later than these words; nothing recorded "
                           f"(latest catalogue build {run})")
    record = {"line": label, "source": source, "at": at, "text": text,
              "text_from": "old-test" if text_from == "old-test" else "given", "note": note, "scope": scope,
              "by": RESTATED_BY}
    if before and not before.endswith("\n"):
        before += "\n"
    write_record(path, (before + json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))
    return record


TEACHER_DRAW = "teacher_draw.json"
RESTATED_BY = "the working session, under the owner's words"


def restate_teacher_draw(cfg, decision_id, owner_words, source=None):
    """Restate the teacher draw by line id: each line of the current draw file (an old-test stem) -> the old-test
    input's entry label -> the line id in the latest catalogue build. Writes a new decision record holding those ids
    (and the stems they came from), keeps the old draw file beside the new one as teacher_draw.<old decision>.json and
    writes a new teacher_draw.json pointing at the new decision. The draw check itself is unchanged. Written once; a
    refusal writes nothing. -> (the new decision, the catalogue build's run)."""
    from . import oldtest

    release.require("a teacher draw restatement", cfg=cfg)
    path, decisions = records_home(cfg, TEACHER_DRAW), records_home(cfg, "decisions")
    if not path.is_file():
        raise RecordsError("no teacher draw file to restate")
    old_bytes = path.read_bytes()
    draw = json.loads(old_bytes.decode("utf-8"))
    if not draw.get("lines"):
        raise RecordsError("the teacher draw file has no lines")
    old_id = str(draw.get("decision") or "")
    current = decisions / f"{old_id}.json"
    if old_id and current.is_file() and json.loads(current.read_text(encoding="utf-8")).get("restates"):
        raise RecordsError(f"the teacher draw is already restated by {old_id}")
    if not PLAIN_NAME.fullmatch(decision_id or "") or ".." in decision_id:
        raise RecordsError(f"{decision_id}: not a plain decision id")
    if (decisions / f"{decision_id}.json").exists():
        raise RecordsError(f"{decision_id}: a decision record exists")
    kept = records_home(cfg, f"teacher_draw.{old_id}.json")
    if kept.exists():
        raise RecordsError(f"{kept.name} exists; the old draw is kept once")
    rests_on = _words(cfg, owner_words, "the teacher draw's restatement")
    entries, _ = oldtest.read_input(cfg)
    run, built = _latest(cfg)
    id_of = {x["label"]: x["id"] for x in built.lines.values()}
    by_stem = {e["stem"]: e for e in entries if "page" in e}
    ids = []
    for stem in draw["lines"]:
        entry = by_stem.get(stem)
        if entry is None:
            raise RecordsError(f"{stem}: not an entry of the old-test input")
        if entry["label"] not in id_of:
            raise RecordsError(f"{stem}: its line {entry['label']} is not in the latest catalogue build ({run})")
        ids.append(id_of[entry["label"]])
    decision = {"id": decision_id, "decision": "the teacher draw restated by line id",
                "words": owner_words_file(cfg, owner_words).read_text(encoding="utf-8"), "rests_on": rests_on,
                "source": source, "by": RESTATED_BY, "restates": old_id, "lines": ids, "from_stems": list(draw["lines"]),
                "catalogue_build": run}
    create_record(kept, old_bytes)
    create_record(decisions / f"{decision_id}.json",
                  (json.dumps(decision, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    write_record(path, (json.dumps({"decision": decision_id, "lines": ids}, indent=1) + "\n").encode("utf-8"))
    return decision, run


def _broken(name):
    raise RecordsError(f"{name}: the entry does not read back as written; nothing written")


# --- applying them to a set's lines ------------------------------------------------------------------------------------

class LineRecords:
    """The three records as one training-set build applies them, with what each did (for the plan)."""

    def __init__(self, cfg, catalogue, count):
        self.copy_rows, self.mark_rows = load_page_copies(cfg, count), load_turn_marks(cfg, count)
        self.tags = load_line_tags(cfg, count)
        self.copies = copies_by_hash(self.copy_rows, catalogue.pages)
        self.marks = marks_by_line(self.mark_rows, catalogue.lines)
        check_line_tags(self.tags, catalogue.lines)
        self.copy_names = {name for h in self.copies for name in catalogue.pages[h]["names"]}
        self.files = fingerprints(cfg)
        self.applied, self.stale, self.copied, self.stamped = {t: [] for t in TURNS}, [], [], []

    def copy_reason(self, line):
        """A line on a page recorded as a copy carries no role: out, under the page it copies."""
        if line["page"] in self.copies:
            self.copied.append(line["label"])
            return copy_reason(self.copies[line["page"]])
        return None

    def turn_reason(self, line, not_upright):
        """The mark on the line's current cut decides; a mark on another cut only does not carry (stale)."""
        if line.get("not_a_line"):                  # the owner's choice on the desk for named lines
            return NOT_A_LINE
        marks = {**line.get("turn_marks", {}), **self.marks.get(line["label"], {})}   # the desk's choices, then records
        turn = marks.get(line["current_cut"])
        if turn:
            self.applied[turn].append(line["label"])
        elif marks:
            self.stale.append(line["label"])
        if turn == "upside down":
            return UPSIDE_DOWN
        if line.get("turned") and turn != "right":
            return STALE if marks else not_upright
        return None

    def tag_reason(self, line):
        tag = (self.tags or {}).get(line["label"])
        if not tag:
            return None
        if tag["kind"] == "stamp":
            self.stamped.append(line["label"])
        return LINE_REASONS[tag["kind"]]

    def plan(self, back_from_hold):
        """The plan's sections, each only where its records exist (a set built without them keeps its plan)."""
        out = {}
        if self.copy_rows is not None:
            out["page_copies"] = {"pages": len(self.copies), "rows_out": len(self.copied),
                                  "lines_out": sorted(self.copied), "pages_back_from_hold": back_from_hold}
        if self.mark_rows is not None:
            out["turn_marks"] = {"right": len(self.applied["right"]), "upside down": len(self.applied["upside down"]),
                                 "refused": sorted(self.applied["upside down"]), "stale": sorted(self.stale)}
        if self.tags is not None:
            out["stamp_lines"] = {"rows_out": len(self.stamped), "lines": sorted(self.stamped)}
        if self.files:                              # a set built with none of them gains no field
            out[RECORDS_FILES] = dict(sorted(self.files.items()))
        return out


# --- the written set's check --------------------------------------------------------------------------------------------

def _lines(n):
    return f"{n} line{'s' if n != 1 else ''}"


def check_stale(plan, records):
    """A set is checked against the records it was built with: one that now differs, appeared or went is stale."""
    from .trainset_base import TrainSetError

    built, now = plan.get(RECORDS_FILES, {}), records.files
    for name in sorted(set(built) | set(now)):
        if built.get(name) == now.get(name):
            continue
        if name == PAGE_COPIES and now.get(name):
            pages = "; ".join(f"{row['page']}: recorded as a copy of {row['copy_of']}" for row in records.copy_rows)
            raise TrainSetError(f"{pages or 'no page'} ({name} is not the one this set was built with): the set "
                                "predates the record; build a new set")
        said = "is gone since" if name not in now else "appeared since" if name not in built else "changed since"
        raise TrainSetError(f"{name} {said} this set was built: the set predates the record; build a new set")


def check_absent(plan, parts, catalogue, records, held, awaiting=frozenset()):
    """No line of a copy page, of a held page, tagged not handwriting or marked upside down on its cut is in the set;
    the lines left out as copies and as held count as the plan says. parts: {part name: rows}; held: {training page:
    the kept-out page it looks like}. -> {reason: count} checked."""
    from .split import TRAINING_ROLES, VALIDATION_ROLES
    from .real_rows import NEAR_COPY_HELD
    from .trainset_base import TrainSetError

    for part, rows in parts.items():
        for row in rows:
            line = catalogue.lines.get(row["id"])
            if line is None:
                continue
            where = f"{row['label']}: a line of {row['page']}"
            if line["page"] in records.copies:
                raise TrainSetError(f"{where}, {copy_reason(records.copies[line['page']])}, in the {part} rows")
            kept = next((held[n] for n in line["page_names"] if n in held), None)
            if kept:
                raise TrainSetError(f"{where}, held as looking like {kept}, in the {part} rows")
            tag = (records.tags or {}).get(line["label"])
            if tag:
                raise TrainSetError(f"{where}, tagged {tag['kind']}, in the {part} rows")
            if records.marks.get(line["label"], {}).get(line["current_cut"]) == "upside down":
                raise TrainSetError(f"{where}, its cut marked upside down, in the {part} rows")
    want = {}
    for line in catalogue.lines.values():
        if line["role"] not in TRAINING_ROLES + VALIDATION_ROLES:
            continue
        if line["page"] in records.copies:
            reason = copy_reason(records.copies[line["page"]])
        elif (set(line["page_names"]) & set(held)
              and not (line["label"] in awaiting and line["text"] is None and line["starting_text"] is None)):
            reason = NEAR_COPY_HELD
        else:
            continue
        want[reason] = want.get(reason, 0) + 1
    said = plan["exclusions"]
    for reason in sorted(set(want) | {r for r in said if r.startswith("a copy of ") or r == NEAR_COPY_HELD}):
        if want.get(reason, 0) != said.get(reason, 0):
            raise TrainSetError(f"{reason}: {_lines(want.get(reason, 0))}, the plan says {said.get(reason, 0)}")
    return want


def check_words(cfg, words, what):
    """The owner's words a record rests on: -> its source string (refused without the file)."""
    return _words(cfg, words, what)


def line_tag_state(cfg):
    """-> (the [lines] tables, the [withdrawn] tables) of the document tags, as written."""
    data = _read(cfg, TAGS) or {}
    return dict(data.get("lines") or {}), dict(data.get("withdrawn") or {})


def live_line_tags(cfg):
    """The line tags that count: every [lines] tag without a [withdrawn] entry (release 21)."""
    tags, withdrawn = line_tag_state(cfg)
    return {label: row for label, row in tags.items() if label not in withdrawn}


def withdraw_line_tag(cfg, label, words, replaced_by):
    """Withdraw a line tag by a dated entry beside it (release 21): the tag stays as written; nothing is deleted."""
    from datetime import datetime, timezone

    release.require(DOORS["line-tag"], cfg=cfg)
    source = _words(cfg, words, f"withdrawing the line tag on {label}")
    tags, withdrawn = line_tag_state(cfg)
    if label not in tags:
        raise RecordsError(f"{label}: no line tag to withdraw")
    if label in withdrawn:
        raise RecordsError(f"{label}: its line tag is already withdrawn")
    entry = {"kind": tags[label]["kind"], "source": source, "replaced_by": replaced_by,
             "at": datetime.now(timezone.utc).isoformat()}
    _append(cfg, TAGS, f"[withdrawn.{_q(label)}]\n" + "".join(f"{k} = {_q(v)}\n" for k, v in entry.items()),
            lambda data: data["withdrawn"][label] == entry or _broken(TAGS))
    return entry
