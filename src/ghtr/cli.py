"""The `ghtr` command."""
import argparse
import sys

from . import __version__
from .config import ConfigError, from_args
from . import rehearse


def parser():
    p = argparse.ArgumentParser(prog="ghtr")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("version", help="print the installed package version")
    r = sub.add_parser("rehearse", help="run the whole chain on the sample, link by link")
    r.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    if args.command == "version":
        print(__version__)
        return 0
    try:
        cfg = from_args(args.config)
    except ConfigError as e:
        print(f"ghtr: {e}", file=sys.stderr)
        return 2
    return rehearse.run(cfg)
