"""`ghtr rehearse`: the whole chain on the sample, one line per link, stopping at the first link that fails
(spec rehearsal).

Every link writes only into the run's folder: a sandbox configuration gives it its own records and output roots, with a
copy of the records the chain reads; the data root is read as it is. Printed and written to
<output root>/rehearse/<run>/report.txt:
    rehearse level 1 run <YYYYMMDDTHHMMSSZ> version <version>
    <link>: PASS | <link>: FAIL <why>        one line per link, in LINKS order
    rehearse level 1: PASS | rehearse level 1: FAIL at <link>
"""
import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import cards, catalogue, ledger, oldtest, queue, release, routing, scoring, soups, testset, trainset
from .config import Config, write
from .roots import InputRefused, check_input, input_folders, planned_run, records_home, run_folder, run_name, sandbox
from .cuts import PICTURE_KIND
from .split import SplitError

SAMPLE_CARD = "C0001"         # the sample's card
SECOND_CARD = "C0002"         # a shorter run of the same card from the same start, for the soup link
LEVEL_CARDS = {1: (SAMPLE_CARD, SECOND_CARD),      # level 1: the tiny model, anywhere
               2: ("C0003", "C0004")}             # level 2: the real model on its registered base, on one GPU
LEVEL2_BASE = "qwen3vl-8b-instruct"               # the base C0003 / C0004 name
LEVEL1_VIEW = "V2/2"          # level 1: the tiny model trains on taller pictures (as FC1b's did) ...
LEVEL1_VERSION_KIND = "T/2"   # ... and is read officially, as labelled, from a version stored at the plain kind
LEVEL1_VIEW_SOURCE = "the rehearsal: a model trained on taller pictures is read officially from plain ones"
STAND_IN_WORDS = "the rehearsal approves the sample card in its own sandbox (a stand-in for the owner's words)"
LINKS = ("config", "ledger", "routing", "catalogue", "test-set", "old-test", "training-set", "card", "training",
         "reading", "scoring", "soup", "desk")


class LinkFailed(Exception):
    pass


@dataclass(frozen=True)
class Context:
    cfg: Config           # the real configuration (data root read through it)
    sandbox: Config       # records and output roots inside the run's folder
    folder: Path          # this run's output folder
    now: datetime         # when the run started (UTC)
    made: dict            # what a link made for the links after it
    level: int = 1        # 1: the tiny model; 2: the real model
    device: str = "cpu"   # the queue worker's device ("cpu", or a GPU index)

    @property
    def first(self):
        return LEVEL_CARDS[self.level][0]

    @property
    def second(self):
        return LEVEL_CARDS[self.level][1]


def check_config(ctx):
    missing = sorted(folder for folder, path in input_folders(ctx.cfg).items() if not path.is_dir())
    if missing:
        raise LinkFailed(f"registered input folders missing: {', '.join(missing)}")


def check_ledger(ctx):
    """Sync every sample export into a ledger inside this run's folder; a repeated sync adds nothing; the chain holds."""
    home = records_home(ctx.sandbox, "ledger")
    try:
        exports = sorted(check_input(ctx.cfg, "desk_export", "read").glob("*.json"))
        if not exports:
            raise LinkFailed("no desk export in desk_export")
        for export in exports:
            ledger.sync(home, export)
        if ledger.sync(home, exports[-1]):
            raise LinkFailed(f"syncing {exports[-1].name} again added records")
        ledger.check(home)
    except (InputRefused, ledger.ExportError, ledger.ChainBroken, ledger.LedgerLocked) as e:
        raise LinkFailed(str(e)) from None


def check_routing(ctx):
    """Every sample save routes (the sample has no unrouted key), and the counts add up to the records."""
    try:
        records = ledger.read(records_home(ctx.sandbox, "ledger"))
        result = routing.resolve(records, routing.load_rules())
    except (ledger.ChainBroken, routing.RulesError) as e:
        raise LinkFailed(str(e)) from None
    if sum(result.counts.values()) != len(records):
        raise LinkFailed(f"routing counts {sum(result.counts.values())} saves of {len(records)}")
    if result.unrouted:
        raise LinkFailed(f"{len(result.unrouted)} sample saves unrouted: {result.unrouted[0][1]}")


def check_catalogue(ctx):
    """Build the catalogue from the run's ledger and a stand-in desk stamp; the sample has no conflict, and every save
    is accounted for."""
    try:
        home = records_home(ctx.sandbox, "ledger")
        stamp = ctx.folder / "stamp.json"
        stamp.write_text(json.dumps(catalogue.stand_in_stamp(ledger.read(home), ctx.now)), encoding="utf-8")
        built = catalogue.build(ctx.sandbox, home, stamp, ctx.now)
    except (catalogue.BuildStopped, SplitError, InputRefused, ledger.ChainBroken, ledger.ExportError) as e:
        raise LinkFailed(str(e)) from None
    (ctx.folder / "catalogue").mkdir()
    catalogue.write(ctx.folder / "catalogue", built)
    catalogue.register_lines(ctx.sandbox, built)
    ctx.made["catalogue"] = built
    if built.conflicts:
        raise LinkFailed(f"{len(built.conflicts)} conflicts in the sample: {built.conflicts[0]['kind']}")
    for kind, row in built.accounting.items():
        if row["saved"] != row["applied"] + row["recorded"] + len(row["not_applied"]):
            raise LinkFailed(f"{kind}: saves not accounted for")


def check_test_set(ctx):
    """Build a version from the run's catalogue into the run's own test registry, register it, and check its files
    and pictures; the sample's headline is not empty."""
    home = records_home(ctx.sandbox, "tests")
    try:
        kind = LEVEL1_VERSION_KIND if ctx.level == 1 else PICTURE_KIND
        version = testset.build(ctx.sandbox, ctx.made["catalogue"], ctx.now, home, picture_kind=kind)
        testset.register(home, version)
        testset.check_registry(home)
        testset.check_pictures(ctx.sandbox, home, version.name)
    except (testset.TestSetError, SplitError, InputRefused) as e:
        raise LinkFailed(str(e)) from None
    if version.record["sets"]["headline"] == 0:
        raise LinkFailed("the sample's headline is empty")


# --- The old test carried (a world of its own inside the run's folder) ------------------------------------------------

OLD_DOC, OLD_SOURCE_PAGE = "docU", "docT/p1.png"   # a made-up test document whose page (docT's bytes) has no layout
OLD_INPUTS = ("old_test", "import", "page_map")    # written by the link itself in its own data root
OLD_PAGE_ID = "rehearsal-page"
OLD_LINES = {"l01": ("made-up line one", "owner fix 2026-01-08", "box|10,20,610,60"),
             "l02": ("made-up line two", "test crop (pinned)", "10,80,510,118"),
             "l03": (None, None, "box|10,140,510,180")}       # a line the old test left out
OLD_FIX = [12, 20, 612, 60]                                     # the owner's fix of o1, in the made-up ledger


def _old_stem(line):
    return f"nplg__{OLD_DOC}__{OLD_DOC}__p01__{line}"


def _old_test_world(ctx, folder):
    """The link's own roots under `folder`: the registered inputs copied (the old test's own written fresh), the
    sandbox's records with docU as a test document, the made-up old test's source files, and a ledger of the sample's
    exports plus the owner's made-up saves on the old test's lines. -> (configuration, ledger home, source folder)."""
    import shutil

    from .pictures import line_picture

    data = release.mark_sandbox(folder / "data", "the rehearsal's old-test link")
    for name, path in input_folders(ctx.cfg).items():
        if name not in OLD_INPUTS and path.is_dir():
            shutil.copytree(path, data / name)
    (data / "pages" / OLD_DOC).mkdir(parents=True)
    page = (check_input(ctx.cfg, "pages", "read") / OLD_SOURCE_PAGE).read_bytes()
    (data / "pages" / OLD_DOC / "p1.png").write_bytes(page)
    for name in OLD_INPUTS:
        (data / name).mkdir()
    (data / "import" / "line_map.json").write_text(json.dumps(
        {_old_stem(k): f"{OLD_PAGE_ID}|{v[2]}" for k, v in OLD_LINES.items()}), encoding="utf-8")
    (data / "page_map" / "page_map.json").write_text(json.dumps({OLD_PAGE_ID: f"{OLD_DOC}/p1.png"}), encoding="utf-8")
    inputs = dict(ctx.cfg.inputs) | {name: frozenset({"read", "list"}) for name in OLD_INPUTS}
    cfg = sandbox(ctx.sandbox, folder, data=data, inputs=inputs)    # its configuration: <folder>/sandbox.toml
    split = records_home(cfg, "split.toml")
    split.write_text(split.read_text(encoding="utf-8") + f'\n[documents.{OLD_DOC}]\nrole = "test"\n'
                     'source = "decision:D0001"\n', encoding="utf-8")
    source = folder / "source"
    (source / "crops").mkdir(parents=True)
    corners = [[OLD_FIX[0], OLD_FIX[1]], [OLD_FIX[2], OLD_FIX[1]], [OLD_FIX[2], OLD_FIX[3]], [OLD_FIX[0], OLD_FIX[3]]]
    (source / "crops" / "o1.png").write_bytes(line_picture(page, corners, "T/2", owner_fix=True))   # the owner-fix rule
    (source / "crops" / "o2.png").write_bytes(line_picture(page, [10, 80, 510, 118], "T/1"))         # frozen: by hash
    rows = [{"stem": _old_stem(k), "doc": OLD_DOC, "set": "main", "text": v[0], "image": f"crops/o{k[-1]}.png",
             "cut": v[1]} for k, v in OLD_LINES.items() if v[0]]
    left = [{"stem": _old_stem("l03"), "doc": OLD_DOC, "state": "never read", "reason": "made-up: never read"}]
    (source / "rows.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (source / "left.jsonl").write_text("".join(json.dumps(r) + "\n" for r in left), encoding="utf-8")
    saves = {"cuts": [{"key": f"cutfix/{OLD_DOC}/p1/o1", "at": "2026-01-08T10:00:00Z", "fields": {"box": OLD_FIX}}],
             "answers": [{"key": f"testread/{OLD_DOC}/p1/o{k[-1]}", "at": f"2026-01-08T10:0{k[-1]}:00Z",
                          "fields": {"text": v[0]}} for k, v in OLD_LINES.items() if v[0]]}
    export = source / "old_test_saves.json"
    export.write_text(json.dumps({"exported_at": "2026-01-08T10:05:00Z", "collections": saves}), encoding="utf-8")
    home = records_home(cfg, "ledger")
    for path in sorted(check_input(ctx.cfg, "desk_export", "read").glob("*.json")) + [export]:
        ledger.sync(home, path)
    return cfg, home, source


def check_old_test(ctx):
    """A made-up old test carried through the real path in roots of its own (the later links never see it): imported
    (crops copied by hash), the catalogue and a test version built with it, and the acceptance passing: the owner-fix
    line within the comparison's tolerance, the frozen line by hash, the left-out line not scored."""
    folder = ctx.folder / "old-test"
    try:
        cfg, home, source = _old_test_world(ctx, folder)
        oldtest.import_old_test(cfg, "rehearsal", source / "rows.jsonl", source / "left.jsonl", source)
        stamp = folder / "stamp.json"
        stamp.write_text(json.dumps(catalogue.stand_in_stamp(ledger.read(home), ctx.now)), encoding="utf-8")
        built = catalogue.build(cfg, home, stamp, ctx.now)
        tests = records_home(cfg, "tests")
        testset.register(tests, testset.build(cfg, built, ctx.now, tests))
        report = testset.accept_old_test(cfg)
    except (oldtest.OldTestError, catalogue.BuildStopped, testset.TestSetError, SplitError, InputRefused,
            ledger.ExportError, ledger.ChainBroken, OSError) as e:
        raise LinkFailed(str(e)) from None
    (folder / "accept.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if not report["passed"]:
        bad = next(x for x in report["lines"] if x["state"] not in ("matches", "never read"))
        raise LinkFailed(f"the acceptance fails: {bad['label']} {bad['state']}")
    if report["headline"] != {"lines": 2, "without_frozen": 1, "whole": report["headline"]["whole"]}:
        raise LinkFailed(f"the old test's headline is {report['headline']}, not 2 lines with 1 frozen")


def check_training_set(ctx):
    """Build the sample card's training set from the run's catalogue and check it through the trainer's loader."""
    try:
        card = cards.load(ctx.sandbox, ctx.first)
        ts = trainset.build(ctx.sandbox, ctx.made["catalogue"], card.trainset, card.trainset_params(), ctx.now)
        trainset.write(ctx.sandbox, ts)
        trainset.check(ctx.sandbox, ts.name, ctx.made["catalogue"])
    except (trainset.TrainSetError, cards.CardError, SplitError, InputRefused) as e:
        raise LinkFailed(str(e)) from None
    if ts.plan["rows"]["real"] == 0:
        raise LinkFailed("the sample's training set is empty")


def check_card(ctx):
    """Make the sample card's sheet, approve it in the sandbox with stand-in words, and pass preflight."""
    try:
        card = cards.load(ctx.sandbox, ctx.first)
        cards.make_sheet(ctx.sandbox, card, records_home(ctx.sandbox, "tests"))
        cards.approve(ctx.sandbox, ctx.first, STAND_IN_WORDS, via="the rehearsal")
        cards.preflight(ctx.sandbox, ctx.first)
    except (cards.CardError, testset.TestSetError, InputRefused) as e:
        raise LinkFailed(str(e)) from None


def check_training(ctx):
    """Queue the sample card's training as a real job file in the sandbox's queue, run it end to end, and check that
    the proof finds no difference between the card and the run."""
    config = write(ctx.sandbox, ctx.folder / "sandbox.toml")
    run = planned_run(ctx.sandbox, "train", "rehearsal")
    job = {"name": "rehearsal-train", "kind": "training", "card": ctx.first, "version": release.stamp(),
           "steps": [{"name": "train", "writes": [str(run / "model.pt"), str(run / "result.json")],
                      "command": [sys.executable, "-m", "ghtr", "train", "--card", ctx.first, "--name", "rehearsal",
                                  "--config", str(config)]}],
           "freeze": [str(records_home(ctx.sandbox, "cards") / f"{ctx.first}.toml")], "wait_for": []}
    try:
        queue.add(ctx.sandbox, job)
        queue.work_once(ctx.sandbox, ctx.device)
    except queue.QueueError as e:
        raise LinkFailed(str(e)) from None
    state, record = queue.find(ctx.sandbox, "rehearsal-train")
    if state != "done":
        raise LinkFailed(f"the training job ended {state}: {record.get('reason') or 'exit ' + str(record.get('exit'))}")
    differences = cards.proof(ctx.sandbox, ctx.first, run)["differences"]
    if differences:
        raise LinkFailed(f"the run differs from its card: {differences[0]}")
    ctx.made["model"] = run / "model.pt"


def check_reading(ctx):
    """Queue a reading job (it waits for the training job) that reads the current test version with the trained
    model; the read records how it was made and has one row per test line."""
    from . import reading

    config = ctx.folder / "sandbox.toml"
    reads = planned_run(ctx.sandbox, "reads", "rehearsal")
    job = {"name": "rehearsal-read", "kind": "reading", "card": ctx.first, "version": release.stamp(),
           "steps": [{"name": "read", "writes": [str(reads / "read.json"), str(reads / "reads.jsonl")],
                      "command": [sys.executable, "-m", "ghtr", "read", "--train", "rehearsal", "--test", "current",
                                  "--name", "rehearsal", "--config", str(config)]}],
           "freeze": [], "wait_for": ["rehearsal-train"]}
    try:
        queue.add(ctx.sandbox, job)
        queue.work_once(ctx.sandbox, ctx.device)
        state, record = queue.find(ctx.sandbox, "rehearsal-read")
        if state != "done":
            raise LinkFailed(f"the reading job ended {state}: {record.get('reason') or 'exit ' + str(record.get('exit'))}")
        made = reading.check_read_file(reads)
    except (queue.QueueError, reading.ReadError) as e:
        raise LinkFailed(str(e)) from None
    rows, _ = testset.read_version(records_home(ctx.sandbox, "tests"), made["test_version"])
    if made["lines"] != len(rows) or len((reads / "reads.jsonl").read_text().splitlines()) != len(rows):
        raise LinkFailed(f"the read has {made['lines']} lines, the test version {len(rows)}")
    ctx.made["reads"] = reads


def check_scoring(ctx):
    """Score the rehearsal's read: the check line reproduces the known numbers and the official score comes first."""
    from . import reading

    try:
        out = scoring.readout(ctx.sandbox, {"rehearsal": [ctx.made["reads"]]}, "rehearsal")
    except (scoring.ScoreError, testset.TestSetError, reading.ReadError) as e:
        raise LinkFailed(str(e)) from None
    lines = out["text"].splitlines()
    if not lines[0].startswith("read-out ") or not lines[1].startswith("check: ") or not any(x.startswith("official: rehearsal Georgian ") for x in lines):
        raise LinkFailed("the read-out does not start with its check line and the official score")


def queued(ctx, job):
    """Add a job to the sandbox's queue, run it, and require it done."""
    queue.add(ctx.sandbox, job)
    queue.work_once(ctx.sandbox, ctx.device)
    state, record = queue.find(ctx.sandbox, job["name"])
    if state != "done":
        raise LinkFailed(f"{job['name']} ended {state}: {record.get('reason') or 'exit ' + str(record.get('exit'))}")


def check_soup(ctx):
    """A second, shorter run of the sample card from the same start (its own card, built against C0001's set, shown
    and approved), the two averaged, a round fixed before the read, the soup read in its own view and scored."""
    from . import reading

    config = ctx.folder / "sandbox.toml"
    try:
        card = cards.load(ctx.sandbox, ctx.second)
        first = cards.load(ctx.sandbox, ctx.first)
        ts = trainset.build(ctx.sandbox, ctx.made["catalogue"], card.trainset, card.trainset_params(), ctx.now,
                            reference=first.trainset)
        trainset.write(ctx.sandbox, ts)
        cards.make_sheet(ctx.sandbox, card, records_home(ctx.sandbox, "tests"))
        cards.approve(ctx.sandbox, ctx.second, STAND_IN_WORDS, via="the rehearsal")
        run_b = planned_run(ctx.sandbox, "train", "rehearsal-b")
        queued(ctx, {"name": "rehearsal-train-b", "kind": "training", "card": ctx.second, "version": release.stamp(),
                     "steps": [{"name": "train", "writes": [str(run_b / "model.pt"), str(run_b / "result.json")],
                                "command": [sys.executable, "-m", "ghtr", "train", "--card", ctx.second, "--name",
                                            "rehearsal-b", "--config", str(config)]}],
                     "freeze": [str(records_home(ctx.sandbox, "cards") / f"{ctx.second}.toml")], "wait_for": []})
        run_a = planned_run(ctx.sandbox, "train", "rehearsal")
        soup = soups.make(ctx.sandbox, "rehearsal", [run_a, run_b])
        current = testset.current(records_home(ctx.sandbox, "tests"))
        soups.fix_round(ctx.sandbox, "rehearsal", current, [
            {"name": "rehearsal", "members": ["rehearsal", "rehearsal-b"],
             "prediction": "a few steps read no line correctly; this checks the chain"}])
        note = soups.read_note(ctx.sandbox, "rehearsal", "rehearsal")
        reads = planned_run(ctx.sandbox, "reads", "rehearsal-soup")
        queued(ctx, {"name": "rehearsal-read-soup", "kind": "reading", "card": ctx.second, "version": release.stamp(),
                     "steps": [{"name": "read", "writes": [str(reads / "read.json"), str(reads / "reads.jsonl")],
                                "command": [sys.executable, "-m", "ghtr", "read", "--soup", "rehearsal", "--test",
                                            "current", "--name", "rehearsal-soup", "--config", str(config)]}],
                     "freeze": [], "wait_for": []})
        made = reading.check_read_file(reads)
        out = scoring.readout(ctx.sandbox, {"soup": [reads]}, "rehearsal-soup")
    except (cards.CardError, trainset.TrainSetError, soups.SoupError, queue.QueueError, reading.ReadError,
            scoring.ScoreError, testset.TestSetError, InputRefused) as e:
        raise LinkFailed(str(e)) from None
    if made.get("soup", {}).get("members") != ["rehearsal", "rehearsal-b"] or made["view"] != soup["view"]:
        raise LinkFailed("the soup's read does not record its members and its own view")
    if not note["count_says"].startswith("of 1 candidates in this project"):
        raise LinkFailed(f"the round's count says {note['count_says']!r}")
    if not any(x.startswith("official: soup Georgian ") for x in out["text"].splitlines()):
        raise LinkFailed("the soup's read-out has no official score")


def check_desk(ctx):
    """Build the desk from the run's catalogue, test version and the trained model's hints; render every card in the
    headless browser; trace that every save is logged before it is current; verify the sample's last export; write the
    files that would be published (a dry run: publishing to claude.ai is the one step a clean machine cannot rehearse)."""
    from . import desk, models

    try:
        model = models.load(ctx.made["model"])
        hints = desk.make_hints(model, ctx.made["catalogue"], ctx.sandbox)
        built = desk.build(ctx.sandbox, ctx.made["catalogue"], records_home(ctx.sandbox, "tests"), hints)
        folder = ctx.folder / "desk"
        desk.write(folder, built)
        result = desk.render(folder)
        if result["problems"]:
            raise LinkFailed(f"render: {result['problems'][0]}")
        events = desk.save_trace(folder)
        for i, event in enumerate(events):
            if event["write"] == "current" and (i == 0 or events[i - 1] != {**event, "write": "log"}):
                raise LinkFailed(f"save of {event['key']} became current before it was logged")
        exports = sorted(check_input(ctx.cfg, "desk_export", "read").glob("*.json"))
        report = desk.verify(ctx.sandbox, exports[-1], built.record, records_home(ctx.sandbox, "ledger"),
                             ctx.made["catalogue"])
        if any(report.values()):
            raise LinkFailed(f"verify: {report}")
        desk.publish_files(folder, ctx.folder / "publish")
    except (desk.DeskError, models.ModelError, InputRefused) as e:
        raise LinkFailed(str(e)) from None


LINK_CHECKS = {"config": check_config, "ledger": check_ledger, "routing": check_routing, "catalogue": check_catalogue,
               "test-set": check_test_set, "old-test": check_old_test, "training-set": check_training_set, "card": check_card,
               "training": check_training, "reading": check_reading, "scoring": check_scoring,
               "soup": check_soup, "desk": check_desk}


def run_links(ctx):
    """-> (lines, the first failing link or None)."""
    lines, failed_at = [], None
    for link in LINKS:
        if failed_at:
            lines.append(f"{link}: FAIL not run")
        elif link not in LINK_CHECKS:
            lines.append(f"{link}: FAIL not built yet")
            failed_at = link
        else:
            try:
                LINK_CHECKS[link](ctx)
                lines.append(f"{link}: PASS")
            except LinkFailed as e:
                lines.append(f"{link}: FAIL {e}")
                failed_at = link
    return lines, failed_at


def taller_cards(ctx):
    """Level 1's two cards, in the run's own records copy, train on LEVEL1_VIEW pictures (the card names its view)."""
    for card_id in LEVEL_CARDS[1]:
        path = records_home(ctx.sandbox, "cards") / f"{card_id}.toml"
        text = path.read_text(encoding="utf-8")
        text = text.replace('model = "tiny-sample"', f'model = "tiny-sample"\nview = "{LEVEL1_VIEW}"', 1)
        path.write_text(text.replace("[sources]\n", f'[sources]\nview = "{LEVEL1_VIEW_SOURCE}"\n', 1), encoding="utf-8")


def run(cfg, level=1, device="cpu"):
    """Run a level (1: the tiny model; 2: the real model); print and write the report; -> exit code (0 all links
    pass, 1 otherwise)."""
    now = datetime.now(timezone.utc)
    folder = run_folder(cfg, "rehearse", run_name(now))
    ctx = Context(cfg=cfg, sandbox=sandbox(cfg, folder), folder=folder, now=now, made={}, level=level, device=device)
    if level == 1:
        taller_cards(ctx)
    lines, failed_at = run_links(ctx)
    verdict = f"rehearse level {level}: FAIL at {failed_at}" if failed_at else f"rehearse level {level}: PASS"
    text = "\n".join([f"rehearse level {level} run {run_name(now)} version {release.stamp()}"
                      + (f" device {device}" if level == 2 else ""), *lines, verdict]) + "\n"
    (ctx.folder / "report.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if failed_at else 0
