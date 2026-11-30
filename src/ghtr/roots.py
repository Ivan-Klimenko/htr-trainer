"""The only door to the data root and the output root (spec config).

Every data folder a command reads is obtained from `check_input` (or `input_folders`, for checks that list the
registry); every folder a command writes into is obtained from `run_folder`. No other module builds a path from the data
root or the output root; a test scans the package for that.
"""
from .config import USES


class InputRefused(Exception):
    pass


def check_input(cfg, folder, use):
    """The path of a registered data folder, if it is listed for this use."""
    if use not in USES:
        raise InputRefused(f"unknown use {use!r}")
    if folder not in cfg.inputs:
        raise InputRefused(f"{folder}: not registered in {cfg.path}")
    if use not in cfg.inputs[folder]:
        raise InputRefused(f"{folder}: not listed for {use} (listed: {', '.join(sorted(cfg.inputs[folder]))})")
    return cfg.data_root / folder


def input_folders(cfg):
    """Every registered data folder -> its path (for checks of the registry itself; reads go through check_input)."""
    return {folder: cfg.data_root / folder for folder in cfg.inputs}


def run_folder(cfg, command, run):
    """A new, empty folder <output root>/<command>/<run>; a run name is never reused."""
    folder = cfg.output_root / command / run
    folder.mkdir(parents=True, exist_ok=False)
    return folder
