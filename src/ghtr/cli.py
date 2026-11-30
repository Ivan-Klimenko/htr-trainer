"""The `ghtr` command: one function per command, chosen from the parser's table; refusals exit 2 with one line."""
import argparse
import sys
from pathlib import Path

from . import __version__, ledger, rehearse
from .config import ConfigError, from_args
from .roots import InputRefused, RunNameUsed, check_input, records_home

REFUSALS = (ConfigError, InputRefused, RunNameUsed, ledger.ExportError, ledger.ChainBroken, ledger.HeadMismatch,
            ledger.LedgerLocked)


def cmd_version(args):
    print(__version__)
    return 0


def cmd_rehearse(args):
    return rehearse.run(from_args(args.config))


def cmd_ledger_sync(args):
    cfg = from_args(args.config)
    if Path(args.export).name != args.export:
        raise InputRefused(f"desk_export: {args.export!r} is not a file name")
    path = check_input(cfg, "desk_export", "read") / args.export
    home = records_home(cfg, "ledger")
    added = ledger.sync(home, path)
    print(f"ledger sync {args.export}: {len(added)} added, {len(ledger.read(home))} records")
    return 0


def cmd_ledger_check(args):
    home = records_home(from_args(args.config), "ledger")
    found = ledger.check(home, args.expect_head)
    print(f"ledger: {len(ledger.read(home))} records, head {found}")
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
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except REFUSALS as e:
        print(f"ghtr: {e}", file=sys.stderr)
        return 2
