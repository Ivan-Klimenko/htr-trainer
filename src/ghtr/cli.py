"""The `ghtr` command: one function per command, chosen from the parser's table; refusals exit 2 with one line."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, catalogue, ledger, rehearse
from .config import ConfigError, from_args
from .roots import InputRefused, RunNameUsed, check_input, latest_run, records_home, run_folder, run_name
from .split import SplitError

REFUSALS = (ConfigError, InputRefused, RunNameUsed, ledger.ExportError, ledger.ChainBroken, ledger.HeadMismatch,
            ledger.LedgerLocked, catalogue.BuildStopped, SplitError)


def file_in(cfg, folder, name):
    """A plain file name inside a registered input folder, read through the registry."""
    if Path(name).name != name:
        raise InputRefused(f"{folder}: {name!r} is not a file name")
    return check_input(cfg, folder, "read") / name


def cmd_version(args):
    print(__version__)
    return 0


def cmd_rehearse(args):
    return rehearse.run(from_args(args.config))


def cmd_ledger_sync(args):
    cfg = from_args(args.config)
    path = file_in(cfg, "desk_export", args.export)
    home = records_home(cfg, "ledger")
    added = ledger.sync(home, path)
    print(f"ledger sync {args.export}: {len(added)} added, {len(ledger.read(home))} records")
    return 0


def cmd_ledger_check(args):
    home = records_home(from_args(args.config), "ledger")
    found = ledger.check(home, args.expect_head)
    print(f"ledger: {len(ledger.read(home))} records, head {found}")
    left = ledger.unfinished(home)
    if left:
        print(f"{len(left)} unfinished segment folder{'s' if len(left) > 1 else ''} from an interrupted sync: "
              f"{', '.join(left)}")
    return 0


def cmd_catalogue_build(args):
    cfg = from_args(args.config)
    stamp = file_in(cfg, "desk_stamp", args.stamp)
    last = latest_run(cfg, "catalogue")
    previous = json.loads((last / "build.json").read_text(encoding="utf-8")) if last else None
    now = datetime.now(timezone.utc)
    built = catalogue.build(cfg, records_home(cfg, "ledger"), stamp, now, previous)
    run = run_name(now)
    catalogue.write(run_folder(cfg, "catalogue", run), built)
    r = built.record
    print(f"catalogue build {run}: {r['pages']} pages, {r['lines']} lines, {r['conflicts']} conflicts, "
          f"{r['ledger_count']} saves ({r['added_since_previous']} new)")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="ghtr")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print the installed package version").set_defaults(run=cmd_version)
    r = sub.add_parser("rehearse", help="run the whole chain on the sample, link by link")
    r.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    r.set_defaults(run=cmd_rehearse)
    lg = sub.add_parser("ledger", help="the owner ledger").add_subparsers(dest="ledger_command", required=True)
    s = lg.add_parser("sync", help="add a desk export's new saves to the ledger")
    s.add_argument("export", help="a file name in the registered desk_export folder")
    s.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    s.set_defaults(run=cmd_ledger_sync)
    c = lg.add_parser("check", help="check the chain and print its head")
    c.add_argument("--expect-head", help="the head recorded in git; a different head fails")
    c.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    c.set_defaults(run=cmd_ledger_check)
    cat = sub.add_parser("catalogue", help="the catalogue of lines").add_subparsers(dest="catalogue_command",
                                                                                    required=True)
    b = cat.add_parser("build", help="build the catalogue from the pages, layout, split and ledger")
    b.add_argument("--stamp", required=True, help="a desk stamp file name in the registered desk_stamp folder")
    b.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    b.set_defaults(run=cmd_catalogue_build)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except REFUSALS as e:
        print(f"ghtr: {e}", file=sys.stderr)
        return 2
