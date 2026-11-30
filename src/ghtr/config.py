"""The one configuration file of a machine: its data root, output root and model root, and the registry of data folders
with the uses each is allowed (spec config).

The file is TOML, kept outside the repository, and given by `--config` or the GHTR_CONFIG variable; there is no default.
"""
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ENV = "GHTR_CONFIG"
ROOTS = ("data_root", "output_root", "model_root")
USES = ("train", "test", "read", "list")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    path: Path
    data_root: Path
    output_root: Path
    model_root: Path
    inputs: dict          # folder under the data root -> frozenset of allowed uses


def from_args(config_arg):
    """The configuration named by `--config`, else by GHTR_CONFIG."""
    given = config_arg or os.environ.get(ENV)
    if not given:
        raise ConfigError(f"no configuration file given (--config or {ENV})")
    return load(Path(given))


def load(path):
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"configuration file not found: {path}")
    with path.open("rb") as f:
        raw = tomllib.load(f)
    missing = [name for name in ROOTS if name not in raw]
    if missing:
        raise ConfigError(f"{path}: missing {', '.join(missing)}")
    roots = {name: Path(raw[name]) for name in ROOTS}
    if _inside(roots["output_root"], roots["data_root"]):
        raise ConfigError(f"{path}: output root is inside the data root")
    return Config(path=path, inputs=_inputs(path, raw.get("inputs", {})), **roots)


def _inside(folder, root):
    folder, root = folder.resolve(), root.resolve()
    return folder == root or root in folder.parents


def _inputs(path, table):
    out = {}
    for folder, uses in table.items():
        parts = Path(folder).parts
        if Path(folder).is_absolute() or ".." in parts or not parts:
            raise ConfigError(f"{path}: input {folder!r} is not a folder under the data root")
        unknown = sorted(set(uses) - set(USES))
        if unknown:
            raise ConfigError(f"{path}: input {folder!r}: unknown use {', '.join(map(repr, unknown))}")
        out[folder] = frozenset(uses)
    return out
