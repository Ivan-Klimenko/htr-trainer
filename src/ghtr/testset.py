"""Test versions (spec test-sets): built from a catalogue build, never from the desk; registered once; the newest is
current.

A version's rows are the test lines in a set: the headline (modern Georgian lines and the fixed teacher draw), the
old-style set (kept apart, with the text and the picture of the cut the owner typed it on) and the foreign set (a
document tagged as another script, or a text of Latin, Cyrillic or mixed letters). Every other test line is left out
with its state and reason. A version lives in <records root>/tests/<name>/ (lines.jsonl, version.json, pictures/),
written once, and is listed in <records root>/tests/registry.json.
"""
import hashlib
import json
import os
from dataclasses import dataclass
from datetime import timezone
from pathlib import Path

from . import oldtest, release
from .cuts import PICTURE_KIND
from .pictures import baseline_of, line_picture, owner_fix_of
from .pages_layout import page_store
from .roots import records_home, write_record
from .script import script_of
from .sealed import open_sealed, sealed_status
from .split import HELD_REASON, TEST_ROLES, load_tags
from .texts import state_flag

TEACHER_DRAW = 10

SETS = ("headline", "old-style", "foreign")
TEST_PICTURE_KIND = "T/2"        # 2026-12-02: the straightened plain picture, as the old test's owner-fix pictures were
BOX_KINDS = ("T/1", "V2/1")      # bounding-box crops: not the old test's pictures
AS_LABELLED = "as labelled: the plain picture of the cut as saved, no end padding (as the official read makes it)"
OLD_STYLE_NOTE = "text and picture of the cut the owner checked"
TEACHER_BLOCK = "This line belongs to the teacher's block outside the fixed 10-line draw."
CANDIDATE = "A test candidate is not yet in the test."


class TestSetError(Exception):
    __test__ = False      # not a test class for pytest


@dataclass
class Version:
    name: str
    lines: list           # the rows of the three sets
    record: dict          # version.json
    pictures: dict        # picture path inside the version -> PNG bytes

    @property
    def rows(self):
        """The rows of the three sets (the same list as `lines`)."""
        return self.lines


# --- The registry ---------------------------------------------------------------------------------------------------

def load_registry(home):
    path = Path(home) / "registry.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"versions": []}


def file_hashes(folder):
    folder = Path(folder)
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file()}


def unregistered(home):
    """Version folders in place but not in the registry (a register that died before its last step)."""
    home = Path(home)
    if not home.is_dir():
        return []
    names = {e["name"] for e in load_registry(home)["versions"]}
    return sorted(p.name for p in home.iterdir() if p.is_dir() and p.name.startswith("test_v") and p.name not in names)


def check_registry(home):
    """Every registered version's files as registered; the newest current, every earlier one previous (the stored
    status is a convenience this check enforces); no version folder outside the registry."""
    for name in unregistered(home):
        raise TestSetError(f"{name} is a version folder not in the registry: complete it with "
                           f"`ghtr testset complete {name}`, or remove it by the removal protocol")
    entries = load_registry(home)["versions"]
    for entry in entries:
        found = file_hashes(Path(home) / entry["name"])
        for rel in sorted(set(found) | set(entry["files"])):
            if found.get(rel) != entry["files"].get(rel):
                raise TestSetError(f"{entry['name']}: {rel} differs from the registry")
    for entry in entries[:-1]:
        if entry["status"] != "previous":
            raise TestSetError(f"{entry['name']} is marked {entry['status']}, but {entries[-1]['name']} is newer")
    if entries and entries[-1]["status"] != "current":
        raise TestSetError(f"{entries[-1]['name']} is the newest but marked {entries[-1]['status']}")
    return entries


def current(home):
    entries = check_registry(home)
    return entries[-1]["name"] if entries else None


def read_version(home, name):
    folder = Path(home) / name
    if not folder.is_dir():
        check_not_set_aside(home, name)            # a set-aside version is read by nothing
    rows = [json.loads(line) for line in (folder / "lines.jsonl").read_text(encoding="utf-8").splitlines()]
    return rows, json.loads((folder / "version.json").read_text(encoding="utf-8"))


def write_registry(home, registry):
    write_record(Path(home) / "registry.json", (json.dumps(registry, indent=1) + "\n").encode("utf-8"))


def add_to_registry(home, name, number, registered_at, acceptance=None):
    registry = load_registry(home)
    for entry in registry["versions"]:
        entry["status"] = "previous"
    entry = {"name": name, "number": number, "status": "current", "registered_at": registered_at,
             "files": file_hashes(Path(home) / name)}
    if acceptance is not None:                    # a version built, read, then registered: the verdict it rests on
        entry["acceptance"] = acceptance
    registry["versions"].append(entry)
    write_registry(home, registry)


BUILT = "built"           # <tests home>/built/<name>/: a version written, read by its acceptance, not yet registered


def registered_names(home):
    return {e["name"] for e in load_registry(home)["versions"]}


def is_built(home, name):
    """Whether a version is built and not registered (read or scored by nothing until it is); a name whose only version
    is set aside is refused here, by name, before anything else is opened."""
    check_not_set_aside(home, name)
    return name not in registered_names(home) and (Path(home) / BUILT / str(name)).is_dir()


SET_ASIDE = "set_aside"   # <tests home>/set_aside/<name>.<built_at>/: a built version set aside, read by nothing
SET_ASIDE_BY = "the working session"


def set_aside_folders(home, name):
    folder = Path(home) / SET_ASIDE
    return sorted(p for p in folder.glob(f"{name}.*") if p.is_dir()) if folder.is_dir() else []


def check_not_set_aside(home, name):
    """A name with no registered, built or in-place version but a set-aside one is refused by name."""
    home, name = Path(home), str(name)
    if name in registered_names(home) or (home / BUILT / name).is_dir() or (home / name).is_dir():
        return
    aside = set_aside_folders(home, name)
    if aside:
        raise TestSetError(f"{name} is set aside ({aside[-1].relative_to(home).as_posix()}); nothing reads it")


def next_name(home):
    """The name a new version gets: test_v<registered count + 1>."""
    return f"test_v{len(load_registry(home)['versions']) + 1}"


def built_compact(built_at):
    from datetime import datetime

    return datetime.fromisoformat(built_at.replace("Z", "+00:00")).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


EARLIER_REPORT = "report of an earlier release: matched to this build by its file time"


def given_acceptance(name, path, record, now):
    """An acceptance report named explicitly (--acceptance): one with build fields must be this build's; one without
    (an earlier release's) must be for this version, its file time between the build and now. -> the note's words."""
    from datetime import datetime

    path = Path(path)
    said = f"{name}: --acceptance {path}"
    if not path.is_file():
        raise TestSetError(f"{said}: no such report")
    report = json.loads(path.read_text(encoding="utf-8"))
    if report.get("test_version") != name:
        raise TestSetError(f"{said}: the report is for {report.get('test_version')}, not {name}")
    if "version_built_at" in report:
        if (report["version_built_at"], report.get("version_package")) != (record["built_at"], record.get("package")):
            raise TestSetError(f"{said}: the report is for another build of {name} (built "
                               f"{report['version_built_at']}, not {record['built_at']})")
        return {"acceptance_match": "its build fields name this build", "acceptance_source": str(path)}
    moment = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
    shown = moment.strftime("%Y-%m-%dT%H:%M:%SZ")
    if moment < datetime.fromisoformat(record["built_at"].replace("Z", "+00:00")):
        raise TestSetError(f"{said}: its file time {shown} is before the build ({record['built_at']})")
    if moment > now:
        raise TestSetError(f"{said}: its file time {shown} is after now ({now.astimezone(timezone.utc).isoformat()})")
    return {"acceptance_match": EARLIER_REPORT, "acceptance_file_time": shown, "acceptance_source": str(path)}


def set_aside(cfg, home, name, reason, now, acceptance=None):
    """Move a built, unregistered version whole (files unchanged) into set_aside/<name>.<built_at>/, with a note
    (set_aside.json) and its acceptance report: the acceptance folder's when it names this very build, or one given
    explicitly (`given_acceptance`). Nothing is moved on a refusal."""
    import shutil

    from .roots import report_folder

    home = Path(home)
    release.require("setting a test version aside", cfg=cfg)
    if name in registered_names(home):
        raise TestSetError(f"{name} is registered; only a built, unregistered version is set aside")
    source = home / BUILT / name
    if not source.is_dir():
        raise TestSetError(f"{name}: no built version of that name")
    if not (reason or "").strip():
        raise TestSetError(f"{name}: setting a version aside needs a reason (--reason)")
    data = (source / "version.json").read_bytes()
    record = json.loads(data.decode("utf-8"))
    target = home / SET_ASIDE / f"{name}.{built_compact(record['built_at'])}"
    if target.exists():
        raise TestSetError(f"{target.relative_to(home).as_posix()} exists; a version is set aside once")
    matched = {}
    if acceptance is not None:                    # named explicitly: matched or refused, never the folder's
        matched = given_acceptance(name, acceptance, record, now)
        report_path, for_this = Path(acceptance), True
    else:
        report_path = report_folder(cfg, "test-accept") / f"{name}.json"
        report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.is_file() else {}
        for_this = report.get("test_version") == name and report.get("version_built_at") == record["built_at"]
    note = {"name": name, "reason": reason, "by": SET_ASIDE_BY,
            "when": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "version_sha256": hashlib.sha256(data).hexdigest(), "built_at": record["built_at"],
            "package": record.get("package"), "acceptance": "acceptance.json" if for_this else None,
            "moved_from": f"{BUILT}/{name}", **matched}
    target.parent.mkdir(parents=True, exist_ok=True)
    os.rename(source, target)
    if for_this:
        shutil.copyfile(report_path, target / "acceptance.json")
    write_record(target / "set_aside.json", (json.dumps(note, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    return target


def version_files(version):
    """The files of a version folder: lines.jsonl, version.json (with the lines' sha256) and the pictures."""
    rows = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in version.lines).encode("utf-8")
    record = {**version.record, "lines_sha256": hashlib.sha256(rows).hexdigest()}
    return record, {"lines.jsonl": rows,
                    "version.json": (json.dumps(record, ensure_ascii=False, indent=1) + "\n").encode(),
                    **version.pictures}


def write_version(folder, files):
    write_record(folder, files)
    for path in Path(folder).rglob("*"):
        if path.is_file():
            path.chmod(0o444)


def check_new_name(home, name):
    if (Path(home) / BUILT / name).exists() and name not in registered_names(home):
        raise TestSetError(f"{name} is built and not registered; register it, or set it aside with a reason "
                           f"(ghtr testset set-aside {name} --reason ...)")
    if (Path(home) / name).exists() or (Path(home) / BUILT / name).exists() or name in registered_names(home):
        raise TestSetError(f"{name} is already built or registered")


def register(home, version):
    """Write the version once (a temporary folder renamed into place, files read-only) and make it current."""
    home = Path(home)
    release.require("registering a test version", where=home)
    home.mkdir(parents=True, exist_ok=True)
    if (home / version.name).exists() or version.name in registered_names(home):
        raise TestSetError(f"{version.name} is already registered")
    record, files = version_files(version)
    write_version(home / version.name, files)
    add_to_registry(home, version.name, record["number"], record["built_at"])
    return version.name


def write_built(home, version):
    """Write a version once into <home>/built/<name>/, not registered and not current: it is read (its acceptance
    report) before `register_built` moves it into place, files unchanged."""
    home = Path(home)
    release.require("writing a built test version", where=home)
    check_new_name(home, version.name)
    write_version(home / BUILT / version.name, version_files(version)[1])
    return home / BUILT / version.name


def acceptance_of(cfg, home, name, despite):
    """What registering a built version rests on: its old-test acceptance report (which must exist, and pass unless
    the owner's words say why it is registered anyway), or without an old-test input the plain build check."""
    from .roots import report_folder

    if oldtest.INPUT not in cfg.inputs:
        check_built(cfg, home, name)
        return {"kind": "build check", "passed": True, "report_sha256": None, "despite": despite}
    path = report_folder(cfg, "test-accept") / f"{name}.json"
    if not path.is_file():
        raise TestSetError(f"{name}: no acceptance report; run ghtr test accept --version {name} first")
    data = path.read_bytes()
    report = json.loads(data.decode("utf-8"))
    if report.get("test_version") != name:
        raise TestSetError(f"{name}: the acceptance report is for {report.get('test_version')}")
    if not report.get("passed") and not despite:
        raise TestSetError(f"{name}: its acceptance report did not pass; register it only with --despite and the "
                           "reason")
    return {"kind": "old test", "passed": bool(report.get("passed")), "report_sha256": hashlib.sha256(data).hexdigest(),
            "despite": despite}


def check_built(cfg, home, name):
    """The plain build check of a built version: its lines as its record says, every picture as its row says and as
    its cut makes it."""
    folder = Path(home) / BUILT / name
    record = json.loads((folder / "version.json").read_text(encoding="utf-8"))
    if hashlib.sha256((folder / "lines.jsonl").read_bytes()).hexdigest() != record.get("lines_sha256"):
        raise TestSetError(f"{name}: lines.jsonl does not match its version record")
    rows, _ = read_version(Path(home) / BUILT, name)
    for row in rows:
        if hashlib.sha256((folder / row["picture"]).read_bytes()).hexdigest() != row["picture_sha256"]:
            raise TestSetError(f"{name}: {row['picture']} does not match its row")
    check_pictures(cfg, Path(home) / BUILT, name)


def register_built(cfg, home, name, despite=None):
    """Register a built version (moved into place, files unchanged) and make it current, recording the acceptance it
    rests on."""
    home = Path(home)
    if not is_built(home, name):
        raise TestSetError(f"{name} is not a built version waiting to be registered")
    acceptance = acceptance_of(cfg, home, name, despite)
    release.require("registering a test version", where=home)
    if (home / name).exists():
        raise TestSetError(f"{name} is already registered")
    record = json.loads((home / BUILT / name / "version.json").read_text(encoding="utf-8"))
    os.rename(home / BUILT / name, home / name)
    add_to_registry(home, name, record["number"], record["built_at"], acceptance)
    return name


def complete(home, name):
    """Register a version folder a crash left outside the registry, after proving it matches its own record."""
    if name not in unregistered(home):
        raise TestSetError(f"{name} is not an unregistered version folder")
    folder = Path(home) / name
    record = json.loads((folder / "version.json").read_text(encoding="utf-8"))
    if hashlib.sha256((folder / "lines.jsonl").read_bytes()).hexdigest() != record.get("lines_sha256"):
        raise TestSetError(f"{name}: lines.jsonl does not match its version record")
    rows, _ = read_version(home, name)
    for row in rows:
        if hashlib.sha256((folder / row["picture"]).read_bytes()).hexdigest() != row["picture_sha256"]:
            raise TestSetError(f"{name}: {row['picture']} does not match its version record")
    add_to_registry(home, name, record["number"], record["built_at"])


def check_pictures(cfg, home, name):
    """Every picture of a version is the crop of its page by its cut."""
    pages = page_store(cfg)
    rows, record = read_version(home, name)
    kind = record.get("picture_kind", PICTURE_KIND)
    for row in rows:
        if row["cut"] == oldtest.FROZEN_CUT:            # the old test's picture: checked by its hash, never re-cut
            continue
        page = (pages / row["page"]).read_bytes()
        if record.get("pictures") == AS_LABELLED:     # made as the official read makes them
            made = labelled_picture(page, row["outline"], kind, row.get("baseline"))
        else:                                         # an earlier version: its own rule
            owner_fix = (row.get("picture_rule") or {}).get("ends") == 0.0
            made = line_picture(page, row["outline"], kind, row.get("baseline"), owner_fix=owner_fix)
        if (Path(home) / name / row["picture"]).read_bytes() != made:
            raise TestSetError(f"{row['label']}: the picture is not the crop of its cut")


def stale(home, name, catalogue):
    """The lines whose owner text changed since the version was built (make a new version before a read-out)."""
    rows, _ = read_version(home, name)
    out = []
    for row in rows:
        line = catalogue.lines.get(row["id"])
        if line is not None and owner_text(line)[0] != row["text"]:
            out.append(row["label"])
    return sorted(out)


# --- The teacher draw -----------------------------------------------------------------------------------------------

def make_teacher_draw(cfg, catalogue, decision_id, words):
    """Fix the teacher draw by a decision: among the teacher-test lines in test now, the 10 with the smallest
    sha256("teacher-draw:" + id), or all of them if fewer.
    Writes the decision record and teacher_draw.json; refuses when a draw exists."""
    path = records_home(cfg, "teacher_draw.json")
    if path.exists():
        raise TestSetError(f"a teacher draw exists ({path.name}); a new draw needs its own decision and a new file")
    teacher = [line_id for line_id, line in catalogue.lines.items()
               if line["role"] == "teacher test" and line.get("state") == "in test"]
    draw = sorted(teacher, key=lambda i: hashlib.sha256(f"teacher-draw:{i}".encode()).hexdigest())[:TEACHER_DRAW]
    decision = {"id": decision_id, "decision": "the fixed 10-line teacher draw", "words": words, "lines": draw}
    if len(teacher) < TEACHER_DRAW:
        decision["note"] = (f"only {len(teacher)} teacher-test lines were in test when the draw was made; "
                            f"all {len(teacher)} are drawn")
    write_record(records_home(cfg, "decisions") / f"{decision_id}.json",
                 (json.dumps(decision, indent=1) + "\n").encode("utf-8"))
    write_record(path, (json.dumps({"decision": decision_id, "lines": draw}, indent=1) + "\n").encode("utf-8"))
    return draw


def read_teacher_draw(cfg, catalogue):
    """The fixed draw from its records file, checked against its decision; None when there is none."""
    path = records_home(cfg, "teacher_draw.json")
    if not path.is_file():
        if any(line["role"] == "teacher test" for line in catalogue.lines.values()):
            raise TestSetError("teacher-test lines but no teacher draw; make one with a decision")
        return []
    draw = json.loads(path.read_text(encoding="utf-8"))
    decision = json.loads((records_home(cfg, "decisions") / f"{draw['decision']}.json").read_text(encoding="utf-8"))
    if sorted(decision.get("lines", [])) != sorted(draw["lines"]):
        raise TestSetError(f"the teacher draw file disagrees with its decision {draw['decision']}")
    return draw["lines"]


# --- Building a version ---------------------------------------------------------------------------------------------

def owner_text(line):
    """(text, cut): the text on the current cut, else the text typed on an earlier cut with that cut."""
    if line["text"] is not None:
        return line["text"], line["current_cut"]
    if line["starting_text"] is not None:
        return line["starting_text"]["text"], line["starting_text"]["cut"]
    return None, None


def outline_of(line, cut):
    return next(c["outline"] for c in line["cuts"] if c["cut"] == cut)


OWNER_FIX_RULE = {"ends": 0.0, "cut": "the owner's fix, as saved (no end padding)"}


def labelled_picture(page_bytes, outline, kind, baseline):
    """A test picture as labelled: the plain kind of the version's kind, the cut as saved, no end padding (the owner-fix
    rule's rounding), whatever made the cut: the picture the official read makes."""
    from .reading import plain_kind

    return line_picture(page_bytes, outline, plain_kind(kind), baseline, owner_fix=True)


def make_row(line, set_name, text, cut, pages, why=None, kind=PICTURE_KIND, crops=None):
    """A row and its picture: the plain picture of its cut as saved (labelled_picture), or for a frozen line the old
    test's picture, read in the plain view."""
    if cut == oldtest.FROZEN_CUT:
        return frozen_line_row(line, set_name, text, crops, why)
    page_name = line["page_names"][0]
    outline = outline_of(line, cut)
    baseline = baseline_of(line, cut)
    owner_fix = owner_fix_of(line, cut)
    picture = labelled_picture((pages / page_name).read_bytes(), outline, kind, baseline)
    row = {"id": line["id"], "label": line["label"], "doc": line["doc"], "set": set_name, "text": text, "cut": cut,
           "script": script_of(text), "page": page_name, "outline": outline,
           "picture": f"pictures/{line['id'].replace(':', '_')}.png",
           "picture_sha256": hashlib.sha256(picture).hexdigest()}
    if baseline is not None:
        row["baseline"] = baseline
    if owner_fix:
        row["picture_rule"] = dict(OWNER_FIX_RULE)
    if set_name == "old-style":
        row["note"] = OLD_STYLE_NOTE
    if why:
        row["why"] = why
    return row, picture


def frozen_row(entry, crop_bytes):
    """A test line whose picture is the one frozen in the old test: no cut on the page, never re-cut."""
    from .oldtest import FROZEN_NOTE

    row = {"id": entry["label"], "label": entry["label"], "doc": entry["doc"], "set": entry["set"],
           "text": entry["text"], "cut": "frozen", "script": script_of(entry["text"]), "page": entry["page"],
           "picture": f"pictures/{entry['label'].replace('/', '_')}.png", "note": FROZEN_NOTE,
           "picture_sha256": hashlib.sha256(crop_bytes).hexdigest()}
    return row, crop_bytes


def frozen_line_row(line, set_name, text, crops, why=None):
    """A catalogue line frozen in the old test: its registered crop (refused when the file changed), its text and set
    from the catalogue."""
    if crops is None:
        raise TestSetError(f"{line['label']}: a frozen line, but the old-test input is not registered")
    row, picture = frozen_row(line["old_test"], oldtest.read_crop(line["old_test"], crops))
    row.update({"id": line["id"], "set": set_name, "text": text, "script": script_of(text),
                "view": oldtest.FROZEN_VIEW})
    if why:
        row["why"] = why
    return row, picture


def left(line, state, reason):
    return {"id": line["id"], "label": line["label"], "state": state, "reason": reason}


def place(line, draw, tags, pages, kind=PICTURE_KIND, crops=None):
    """-> ("row", row, picture) or ("left", entry, None) for one test line; `crops`: the old test's crops (frozen
    lines)."""
    if not line.get("reason"):
        raise TestSetError(f"{line['label']}: left out without a reason")
    if line["role"] == "test candidate":
        return "left", left(line, "test candidate", CANDIDATE), None
    if line["state"] == "old-style kept":
        text, cut = owner_text(line)
        if text is None:
            return "left", left(line, "old-style kept", "This old-style line has no owner text yet."), None
        return ("row", *make_row(line, "old-style", text, cut, pages, kind=kind, crops=crops))
    if line["state"] != "in test":
        entry, flag = left(line, line["state"], line["reason"]), state_flag(line)
        if flag is not None:
            entry["flag"] = flag                       # the owner's flag behind the state ("exclude", "no text", ...)
        return "left", entry, None
    if line["role"] == "teacher test" and line["id"] not in draw:
        return "left", left(line, "teacher block", TEACHER_BLOCK), None
    tag = tags.get(line["doc"])
    if tag and tag["script"] != "Georgian":
        why = f"document tagged {tag['script']} ({tag['source']})"
        return ("row", *make_row(line, "foreign", line["text"], line["current_cut"], pages, why, kind=kind,
                                 crops=crops))
    set_name = "headline" if script_of(line["text"]) in ("Georgian", "none") else "foreign"
    old_set, why = (line.get("old_test") or {}).get("set"), None
    if old_set in SETS and old_set != set_name:                         # the old test carried: its set stands
        set_name, why = old_set, f"set as in the old test (by its letters: {set_name})"
    return ("row", *make_row(line, set_name, line["text"], line["current_cut"], pages, why, kind=kind, crops=crops))


OLD_TEST_KEPT_OUT = "the old test's left-out list"


def old_test_kept_out(entries, rows, left_out):
    """The old test's lines it kept out of its scored sets (their state and reason from the old-test input) that no
    catalogue line carries into this version (having no crop, the catalogue does not place them): each listed once,
    by its label; a line already a row or already left out keeps that entry."""
    placed = {r["label"] for r in rows} | {x["label"] for x in left_out}
    return [{"id": e["label"], "label": e["label"], "state": e["state"], "reason": e.get("reason"),
             "from": OLD_TEST_KEPT_OUT} for e in entries if e.get("set") is None and e["label"] not in placed]


def kept_out_mismatch(entries, left_out):
    """The old test's kept-out lines (by their state) against the version's left-out table for those lines, group for
    group: -> [{"group", "only_in_the_old_test", "only_in_the_version"}] where they differ."""
    old, mine = {}, {}
    for e in entries:
        if e.get("set") is None:
            old.setdefault(e["state"], set()).add(e["label"])
    labels = set().union(*old.values()) if old else set()
    for x in left_out:
        if x["label"] in labels:
            mine.setdefault(x["state"], set()).add(x["label"])
    return [{"group": g, "only_in_the_old_test": sorted(old.get(g, set()) - mine.get(g, set())),
             "only_in_the_version": sorted(mine.get(g, set()) - old.get(g, set()))}
            for g in sorted(set(old) | set(mine)) if old.get(g, set()) != mine.get(g, set())]


LEFT_OUT_SAME = "the version's left-out table equals the old test's, group for group"


def check_headline(previous, rows, left_out, catalogue):
    """A line of the previous headline must still be in a set, or left out with a reason, or have left the test rows
    by its document's role."""
    if previous is None:
        return
    placed = {r["id"] for r in rows} | {x["id"] for x in left_out}
    for row in previous["rows"]:
        if row["set"] != "headline" or row["id"] in placed:
            continue
        line = catalogue.lines.get(row["id"])
        if line is None or line["role"] in TEST_ROLES:
            raise TestSetError(f"{row['label']} left the headline without a reason")
        left_out.append({"id": row["id"], "label": row["label"], "state": "left the test rows",
                         "reason": f"Its document is now {line['role']} by the split."})


def latest(home):
    entries = load_registry(home)["versions"]
    if not entries:
        return None
    rows, record = read_version(home, entries[-1]["name"])
    return {"rows": rows, "record": record}


def left_out_groups(left_out):
    """The version's lines left out, by group (their state) and reason, each with its count."""
    counts = {}
    for x in left_out:
        counts[(x["state"], x["reason"])] = counts.get((x["state"], x["reason"]), 0) + 1
    return [{"group": group, "count": n, "reason": reason} for (group, reason), n in sorted(counts.items())]


def frozen_counts(rows):
    """Frozen rows by set (only the sets that have one)."""
    out = {}
    for r in rows:
        if r["cut"] == oldtest.FROZEN_CUT:
            out[r["set"]] = out.get(r["set"], 0) + 1
    return out


def build(cfg, catalogue, now, home, picture_kind=TEST_PICTURE_KIND, picture_kind_reason=None):
    """A new version from a catalogue build; not registered until `register`. Its pictures are made as labelled, in the
    straightened plain kind unless another is named (with its reason)."""
    previous = latest(home)
    pages = page_store(cfg)
    tags = load_tags(records_home(cfg, "document_tags.toml"), records_home(cfg, "decisions"),
                     catalogue.record["ledger_count"])
    draw = read_teacher_draw(cfg, catalogue)
    old_entries, crops = oldtest.read_input(cfg)
    rows, left_out, pictures, comparison = [], [], {}, {}
    test_lines = sorted((x for x in catalogue.lines.values() if x["role"] in TEST_ROLES), key=lambda x: x["label"])
    hand_checked = set(catalogue.record.get("hand_checked", []))
    for line in test_lines:
        if line.get("old_cutter") and line["doc"] not in hand_checked:
            raise TestSetError(f"{line['label']}: a test line on an old-cutter picture")
        kind, item, picture = place(line, draw, tags, pages, picture_kind, crops)
        if kind == "row":
            if isinstance(line.get("text_source"), dict):     # the owner's dated words are the line's text
                item["text_source"] = line["text_source"]
            rows.append(item)
            pictures[item["picture"]] = picture
            entry = line.get("old_test")
            if item.get("picture_rule") and entry and entry.get("crop"):         # an owner's fix
                comparison[line["label"]] = oldtest.compare(picture, oldtest.read_crop(entry, crops))
        else:
            left_out.append(item)
    check_headline(previous, rows, left_out, catalogue)
    left_out += old_test_kept_out(old_entries, rows, left_out)
    held = [x for x in catalogue.lines.values() if x["role"] == "held"]
    number = len(load_registry(home)["versions"]) + 1
    record = {"name": f"test_v{number}", "number": number, "built_at": now.astimezone(timezone.utc).isoformat(),
              "package": release.stamp(), "previous": previous["record"]["name"] if previous else None,
              "catalogue": {k: catalogue.record[k] for k in ("ledger_head", "ledger_count", "built_at")},
              "sets": {s: sum(1 for r in rows if r["set"] == s) for s in SETS}, "left_out": left_out,
              "left_out_groups": left_out_groups(left_out),
              "frozen_lines": frozen_counts(rows), "old_test_comparison": comparison,
              "no_owner_text": sorted(x["label"] for x in left_out if x["state"] == oldtest.NO_OWNER_TEXT),
              "for_the_owner": [{"label": x["label"], "question": oldtest.RECUT_QUESTION} for x in test_lines
                                if x.get("frozen_but_recut") and not x.get("recut_question_closed")],
              "teacher_draw": draw, "picture_kind": picture_kind, "pictures": AS_LABELLED,
              "held": {"documents": len({x["doc"] for x in held}), "lines": len(held), "reason": HELD_REASON},
              "teacher_draw_missing": [{"id": i, "reason": "the line is no longer in the catalogue"}
                                       for i in draw if i not in catalogue.lines]}
    if picture_kind_reason:
        record["picture_kind_reason"] = picture_kind_reason
    return Version(record["name"], rows, record, pictures)


# --- The old test's acceptance ---------------------------------------------------------------------------------------

def accept_old_test(cfg, name=None):
    """Every old-test line against a test version (`oldtest.acceptance`): the one named, built or registered, else the
    current one; with the version's comparisons, the owner's exclusions by their flag and its lines without an owner
    text; registers nothing. -> the report, with the test version's name and its whole headline count."""
    from .roots import InputRefused

    tests_home = records_home(cfg, "tests")
    if name is None:
        name = current(tests_home)
        if name is None:
            raise TestSetError("no test version is registered")
    home = Path(tests_home) / BUILT if is_built(tests_home, name) else tests_home
    if not (Path(home) / name / "version.json").is_file():
        raise TestSetError(f"{name}: no such test version, built or registered")
    if oldtest.INPUT not in cfg.inputs:
        raise InputRefused(f"{oldtest.INPUT}: not registered in {cfg.path}")
    entries, _ = oldtest.read_input(cfg)
    rows, record = read_version(home, name)
    kind = record.get("picture_kind", PICTURE_KIND)
    if kind in BOX_KINDS:                           # one named cause, never one difference per line
        return {"test_version": name, "version_built_at": record["built_at"], "version_package": record.get("package"),
                "passed": False, "lines": [], "summary": {},
                "headline": {"lines": 0, "without_frozen": 0, "whole": record["sets"]["headline"]},
                "refused": f"{name} has pictures of kind {kind}, a bounding-box crop: not the old test's picture "
                           f"(the old test's pictures are straightened); build the version in {TEST_PICTURE_KIND}"}
    compared = record.get("old_test_comparison", {})
    rows = [dict(r, compare=compared[r["label"]]) if r["label"] in compared else r for r in rows]
    by_flag = {flag: {x["label"]: x["reason"] for x in record["left_out"] if x.get("flag") == flag}
               for flag in ("exclude", "no text")}
    report = {"test_version": name, "version_built_at": record["built_at"], "version_package": record.get("package"),
              **oldtest.acceptance(rows, entries, by_flag["exclude"], by_flag["no text"],
                                   record.get("no_owner_text", []))}
    report["headline"]["whole"] = record["sets"]["headline"]
    mismatch = kept_out_mismatch(entries, record["left_out"])
    report["left_out_check"] = LEFT_OUT_SAME if not mismatch else "the version's left-out table differs from the old test's"
    if mismatch:                                  # a group whose lines differ fails the acceptance, by name
        report["left_out_mismatch"] = mismatch
        report["passed"] = False
    return report


# The sealed page test is reached from here too (spec test-sets).
SEALED = (open_sealed, sealed_status)
