"""`ghtr rehearse`: the whole chain on the sample, one line per link, stopping at the first link that fails
(spec rehearsal).

Printed and written to <output root>/rehearse/<run>/report.txt:
    rehearse level 1 run <YYYYMMDDTHHMMSSZ> version <version>
    <link>: PASS | <link>: FAIL <why>        one line per link, in LINKS order
    rehearse level 1: PASS | rehearse level 1: FAIL at <link>
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import Config
from .roots import input_folders, run_folder

LINKS = ("config", "ledger", "routing", "catalogue", "test-set", "training-set", "card", "training", "reading",
         "scoring", "desk")


class LinkFailed(Exception):
    pass


@dataclass(frozen=True)
class Context:
    cfg: Config
    folder: Path          # this run's output folder


def check_config(ctx):
    missing = sorted(folder for folder, path in input_folders(ctx.cfg).items() if not path.is_dir())
    if missing:
        raise LinkFailed(f"registered input folders missing: {', '.join(missing)}")


LINK_CHECKS = {"config": check_config}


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
    run_name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ctx = Context(cfg=cfg, folder=run_folder(cfg, "rehearse", run_name))
    lines, failed_at = run_links(ctx)
    verdict = f"rehearse level 1: FAIL at {failed_at}" if failed_at else "rehearse level 1: PASS"
    text = "\n".join([f"rehearse level 1 run {run_name} version {__version__}", *lines, verdict]) + "\n"
    (ctx.folder / "report.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if failed_at else 0
