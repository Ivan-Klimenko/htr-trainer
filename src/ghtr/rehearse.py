"""`ghtr rehearse`: the whole chain on the sample, one line per link, stopping at the first link that fails
(spec rehearsal).

Printed and written to <output root>/rehearse/<run>/report.txt:
    rehearse level 1 run <YYYYMMDDTHHMMSSZ> version <version>
    <link>: PASS | <link>: FAIL <why>        one line per link, in LINKS order
    rehearse level 1: PASS | rehearse level 1: FAIL at <link>
"""
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, catalogue, ledger, routing, testset, trainset
from .config import Config
from .roots import InputRefused, check_input, input_folders, run_folder, run_name
from .split import SplitError

LINKS = ("config", "ledger", "routing", "catalogue", "test-set", "training-set", "card", "training", "reading",
         "scoring", "desk")


class LinkFailed(Exception):
    pass


@dataclass(frozen=True)
class Context:
    cfg: Config
    folder: Path          # this run's output folder
    now: datetime         # when the run started (UTC)
    made: dict            # what a link made for the links after it


def check_config(ctx):
    missing = sorted(folder for folder, path in input_folders(ctx.cfg).items() if not path.is_dir())
    if missing:
        raise LinkFailed(f"registered input folders missing: {', '.join(missing)}")


def check_ledger(ctx):
    """Sync every sample export into a ledger inside this run's folder; a repeated sync adds nothing; the chain holds."""
    home = ctx.folder / "ledger"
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
        records = ledger.read(ctx.folder / "ledger")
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
        records = ledger.read(ctx.folder / "ledger")
        stamp = ctx.folder / "stamp.json"
        stamp.write_text(json.dumps(catalogue.stand_in_stamp(records, ctx.now)), encoding="utf-8")
        built = catalogue.build(ctx.cfg, ctx.folder / "ledger", stamp, ctx.now)
    except (catalogue.BuildStopped, SplitError, InputRefused, ledger.ChainBroken, ledger.ExportError) as e:
        raise LinkFailed(str(e)) from None
    (ctx.folder / "catalogue").mkdir()
    catalogue.write(ctx.folder / "catalogue", built)
    ctx.made["catalogue"] = built
    if built.conflicts:
        raise LinkFailed(f"{len(built.conflicts)} conflicts in the sample: {built.conflicts[0]['kind']}")
    for kind, row in built.accounting.items():
        if row["saved"] != row["applied"] + row["recorded"] + len(row["not_applied"]):
            raise LinkFailed(f"{kind}: saves not accounted for")


def check_test_set(ctx):
    """Build a version from the run's catalogue into the run's own test registry, register it, and check its files
    and pictures; the sample's headline is not empty."""
    home = ctx.folder / "tests"
    try:
        version = testset.build(ctx.cfg, ctx.made["catalogue"], ctx.now, home)
        testset.register(home, version)
        testset.check_registry(home)
        testset.check_pictures(ctx.cfg, home, version.name)
    except (testset.TestSetError, SplitError, InputRefused) as e:
        raise LinkFailed(str(e)) from None
    if version.record["sets"]["headline"] == 0:
        raise LinkFailed("the sample's headline is empty")


SAMPLE_CARD = {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}}   # the sample card's values


def check_training_set(ctx):
    """Build a training set from the run's catalogue into the run folder and check it through the trainer's loader."""
    folder = ctx.folder / "trainset"
    try:
        ts = trainset.build(ctx.cfg, ctx.made["catalogue"], "rehearsal", SAMPLE_CARD, ctx.now)
        folder.mkdir()
        trainset.write_into(folder, ts)
        trainset.check_folder(ctx.cfg, folder, ctx.made["catalogue"])
    except (trainset.TrainSetError, SplitError, InputRefused) as e:
        raise LinkFailed(str(e)) from None
    if ts.plan["rows"]["real"] == 0:
        raise LinkFailed("the sample's training set is empty")
    ctx.made["trainset"] = folder


LINK_CHECKS = {"config": check_config, "ledger": check_ledger, "routing": check_routing, "catalogue": check_catalogue,
               "test-set": check_test_set, "training-set": check_training_set}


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


def run(cfg):
    """Run level 1; print and write the report; -> exit code (0 all links pass, 1 otherwise)."""
    now = datetime.now(timezone.utc)
    ctx = Context(cfg=cfg, folder=run_folder(cfg, "rehearse", run_name(now)), now=now, made={})
    lines, failed_at = run_links(ctx)
    verdict = f"rehearse level 1: FAIL at {failed_at}" if failed_at else "rehearse level 1: PASS"
    text = "\n".join([f"rehearse level 1 run {run_name(now)} version {__version__}", *lines, verdict]) + "\n"
    (ctx.folder / "report.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if failed_at else 0
