"""The one configuration file of a machine: its data, output, model and records roots, and the registry of data folders
with the uses each is allowed (spec config). The output root holds what can be made again; the records root holds what
only grows and is backed up (the ledger).

The file is TOML, kept outside the repository, and given by `--config` or the GHTR_CONFIG variable; there is no default.
"""
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

ENV = "GHTR_CONFIG"
ROOTS = ("data_root", "output_root", "model_root", "records_root")
USES = ("train", "test", "read", "list")


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    path: Path
    data_root: Path
    output_root: Path
    model_root: Path
    records_root: Path
    inputs: MappingProxyType   # folder under the data root -> frozenset of allowed uses (read-only)
    unreleased_code: str | None = None   # why unreleased code may run here (honoured only in a sandbox: spec release)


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
    for inner, outer in [("output_root", "data_root"), ("records_root", "data_root"), ("records_root", "output_root")]:
        if _inside(roots[inner], roots[outer]):
            raise ConfigError(f"{path}: {inner.replace('_', ' ')} is inside the {outer.replace('_', ' ')}")
    why = raw.get("unreleased_code")
    if why is not None and (not isinstance(why, str) or not why.strip()):
        raise ConfigError(f"{path}: unreleased_code must say why, in words")
    return Config(path=path, inputs=_inputs(path, raw.get("inputs", {})), unreleased_code=why, **roots)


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
    return MappingProxyType(out)


def write(cfg, path):
    """Write a configuration to a file (the rehearsal hands its sandbox to the queued job this way)."""
    import json

    q = lambda v: json.dumps(str(v), ensure_ascii=False)   # noqa: E731  (a JSON string is a TOML basic string)
    rows = [f"{name} = {q(getattr(cfg, name))}" for name in ROOTS]
    rows += [f"unreleased_code = {q(cfg.unreleased_code)}"] if cfg.unreleased_code else []
    rows += ["", "[inputs]"]
    rows += [f"{q(folder)} = {json.dumps(sorted(uses))}" for folder, uses in cfg.inputs.items()]
    Path(path).write_text("\n".join(rows) + "\n", encoding="utf-8")
    return Path(path)


SAMPLE_INPUTS = {"desk_export": ["read", "list"], "desk_stamp": ["read", "list"], "pages": ["read", "list"],
                 "layout": ["read", "list"], "lines": ["train", "test", "read", "list"]}


def sample_config(folder):
    """A machine of its own for the level-1 rehearsal: the package's sample copied into new data and records roots under
    `folder`, empty output and model roots, and the configuration file naming them; -> the configuration."""
    import json
    import shutil
    from importlib.resources import as_file, files

    folder = Path(folder)
    with as_file(files("ghtr").joinpath("sample")) as sample:
        shutil.copytree(Path(sample) / "data", folder / "data")
        shutil.copytree(Path(sample) / "records", folder / "records")
    (folder / "output").mkdir()
    (folder / "models").mkdir()
    q = lambda v: json.dumps(str(v), ensure_ascii=False)   # noqa: E731
    roots = {"data_root": folder / "data", "output_root": folder / "output", "model_root": folder / "models",
             "records_root": folder / "records"}
    from .release import mark_sandbox

    for root in roots.values():
        mark_sandbox(root, "the level-1 rehearsal on the packaged sample")
    rows = [f"{name} = {q(path)}" for name, path in roots.items()]
    rows += ['unreleased_code = "the level-1 rehearsal on the packaged sample, in roots of its own"', "", "[inputs]"]
    rows += [f"{q(name)} = {json.dumps(uses)}" for name, uses in SAMPLE_INPUTS.items()]
    path = folder / "ghtr.toml"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return load(path)

