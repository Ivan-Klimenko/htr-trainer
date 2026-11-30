"""config: One configuration file names every root; The data root is read-only; Inputs are registered.

The package reads its roots only from one configuration file, given by `--config` or the GHTR_CONFIG variable (no
default); it writes only under <output root>/<command>/<run>; every folder it reads is listed in the file's [inputs]
table with the uses allowed (train, test, read, list).
"""
import builtins
import io
import os
import re
import stat
from pathlib import Path

import pytest

from conftest import write_config

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "ghtr"

# A machine path in code: a home, user, mount or temp folder, a drive letter, or a path starting at "~/".
MACHINE_PATH = re.compile(r"""["'](?:~/|/Users/|/home/|/mnt/|/Volumes/|/private/|/tmp/|/var/|/srv/|/data/|[A-Za-z]:\\)""")


def machine_paths(folder):
    """-> list of "<file>:<line>: <text>" for every machine path in the .py files under folder."""
    out = []
    for p in sorted(Path(folder).rglob("*.py")):
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if MACHINE_PATH.search(line):
                out.append(f"{p.relative_to(folder)}:{i}: {line.strip()}")
    return out


def test_config_is_the_only_path_source():
    """config: One configuration file names every root"""
    assert SRC.is_dir(), "no package yet"
    assert machine_paths(SRC) == []


def test_known_bad_machine_path_in_code_is_found(tmp_path):
    """config: One configuration file names every root
    Known-bad: a path to a machine folder written in the code"""
    (tmp_path / "builder.py").write_text('OUT = "/home/someone/project/outputs"\n', encoding="utf-8")
    (tmp_path / "clean.py").write_text("def f(root):\n    return root / 'lines'\n", encoding="utf-8")
    assert machine_paths(tmp_path) == ['builder.py:1: OUT = "/home/someone/project/outputs"']


def test_missing_config_stops(tmp_path, monkeypatch, capsys):
    """config: One configuration file names every root"""
    from ghtr.cli import main

    opened = []
    real_open = io.open

    def spy(f, *a, **k):
        opened.append(str(f))
        return real_open(f, *a, **k)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    monkeypatch.delenv("GHTR_CONFIG", raising=False)

    assert main(["ledger", "check"]) == 2              # a command on real data: no default configuration
    assert "no configuration file given (--config or GHTR_CONFIG)" in capsys.readouterr().err

    missing = tmp_path / "nowhere.toml"
    assert main(["ledger", "check", "--config", str(missing)]) == 2
    assert f"configuration file not found: {missing}" in capsys.readouterr().err
    assert [f for f in opened if str(tmp_path) in f] == []


def test_config_from_environment(sample_setup, monkeypatch):
    """config: One configuration file names every root"""
    from ghtr.config import from_args

    monkeypatch.setenv("GHTR_CONFIG", str(sample_setup["config"]))
    cfg = from_args(None)
    assert (cfg.data_root, cfg.output_root, cfg.model_root) == (
        sample_setup["data_root"], sample_setup["output_root"], sample_setup["model_root"])


def _make_read_only(folder):
    for dp, dns, fns in os.walk(folder):
        for f in fns:
            os.chmod(Path(dp, f), stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        os.chmod(dp, stat.S_IRUSR | stat.S_IXUSR | stat.S_IRGRP | stat.S_IXGRP | stat.S_IROTH | stat.S_IXOTH)


def _make_writable(folder):
    for dp, dns, fns in os.walk(folder):
        os.chmod(dp, stat.S_IRWXU)
        for f in fns:
            os.chmod(Path(dp, f), stat.S_IRUSR | stat.S_IWUSR)


def _files(folder):
    return {p for p in Path(folder).rglob("*") if p.is_file()}


def test_no_write_under_data_root(sample_setup, tmp_path):
    """config: The data root is read-only
    Known-bad: a builder writing its output next to its input under the data root"""
    from ghtr.cli import main

    before = _files(tmp_path)
    _make_read_only(sample_setup["data_root"])
    try:
        main(["rehearse", "--config", str(sample_setup["config"])])
    finally:
        _make_writable(sample_setup["data_root"])
    new = _files(tmp_path) - before
    runs = list((sample_setup["output_root"] / "rehearse").iterdir())
    assert len(runs) == 1, runs
    assert new and all(runs[0] in p.parents for p in new), sorted(map(str, new))
    assert (runs[0] / "report.txt").exists()


def test_run_folder_inside_data_root_is_refused(sample_setup, tmp_path):
    """config: The data root is read-only"""
    from ghtr.config import ConfigError, load

    bad = write_config(tmp_path / "bad.toml", {**sample_setup["roots"], "output_root": sample_setup["data_root"] / "out"}, {})
    with pytest.raises(ConfigError, match="output root is inside the data root"):
        load(bad)


def test_unregistered_input_refused(sample_setup, tmp_path):
    """config: Inputs are registered
    Known-bad: a training set reaching a folder listed "read, list" only"""
    from ghtr.config import load
    from ghtr.roots import InputRefused, check_input

    cfg = load(write_config(tmp_path / "c.toml", sample_setup["roots"], {"lines": ["read", "list"]}))
    assert check_input(cfg, "lines", "read") == sample_setup["data_root"] / "lines"
    with pytest.raises(InputRefused, match=r"lines.*not listed for train"):
        check_input(cfg, "lines", "train")
    with pytest.raises(InputRefused, match=r"ledger.*not registered"):
        check_input(cfg, "ledger", "read")


def test_unknown_use_refused(sample_setup):
    """config: Inputs are registered"""
    from ghtr.config import load
    from ghtr.roots import InputRefused, check_input

    cfg = load(sample_setup["config"])
    with pytest.raises(InputRefused, match="unknown use 'write'"):
        check_input(cfg, "lines", "write")


# The single doors: only config (which defines the roots) and roots (which hands out folders) may name a root.
DOORS = {"config.py", "roots.py"}
ROOT_NAME = re.compile(r"\b(data_root|output_root|records_root)\b")


def root_users(folder):
    """-> list of "<file>:<line>: <root name>" for every module other than the doors that names a root."""
    out = []
    for p in sorted(Path(folder).rglob("*.py")):
        if p.name in DOORS:
            continue
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            for m in ROOT_NAME.finditer(line):
                out.append(f"{p.relative_to(folder)}:{i}: {m.group(1)}")
    return out


def test_every_read_goes_through_check_input():
    """config: Inputs are registered"""
    assert [u for u in root_users(SRC) if u.endswith("data_root")] == []


def test_every_write_goes_through_run_folder():
    """config: The data root is read-only"""
    assert [u for u in root_users(SRC) if u.endswith("output_root")] == []


def test_known_bad_module_joining_a_root_is_found(tmp_path):
    """config: Inputs are registered"""
    (tmp_path / "builder.py").write_text(
        "def lines(cfg):\n    return cfg.data_root / 'lines'\n\n\ndef out(cfg):\n    return cfg.output_root / 'x'\n",
        encoding="utf-8")
    (tmp_path / "roots.py").write_text("def check_input(cfg, f, u):\n    return cfg.data_root / f\n", encoding="utf-8")
    assert root_users(tmp_path) == ["builder.py:2: data_root", "builder.py:6: output_root"]
    (tmp_path / "ledger.py").write_text("def home(cfg):\n    return cfg.records_root / 'ledger'\n", encoding="utf-8")
    assert root_users(tmp_path)[-1] == "ledger.py:2: records_root"


def test_input_outside_data_root_refused(sample_setup, tmp_path):
    """config: Inputs are registered"""
    from ghtr.config import ConfigError, load

    for folder in ["../elsewhere", str(tmp_path)]:
        bad = write_config(tmp_path / "bad.toml", sample_setup["roots"], {folder: ["read"]})
        with pytest.raises(ConfigError, match="is not a folder under the data root"):
            load(bad)


def test_config_inputs_are_read_only(sample_setup):
    """config: Inputs are registered"""
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    with pytest.raises(TypeError):
        cfg.inputs["desk_export"] = frozenset({"train"})


def test_run_name_used_twice_is_refused(sample_setup):
    """config: The data root is read-only"""
    from ghtr.config import load
    from ghtr.roots import RunNameUsed, run_folder

    cfg = load(sample_setup["config"])
    run_folder(cfg, "rehearse", "20260101T000000Z")
    with pytest.raises(RunNameUsed, match="run name already used: rehearse/20260101T000000Z"):
        run_folder(cfg, "rehearse", "20260101T000000Z")


def test_records_root_is_read(sample_setup):
    """config: One configuration file names every root"""
    from ghtr.config import load

    assert load(sample_setup["config"]).records_root == sample_setup["records_root"]


def test_missing_root_is_named(sample_setup, tmp_path):
    """config: One configuration file names every root"""
    from ghtr.config import ConfigError, load

    roots = {k: v for k, v in sample_setup["roots"].items() if k != "records_root"}
    with pytest.raises(ConfigError, match="missing records_root"):
        load(write_config(tmp_path / "c.toml", roots, {}))


def test_records_root_outside_data_and_output_roots(sample_setup, tmp_path):
    """config: The data root is read-only
    config: Records that only grow have their own root
    Known-bad: a records root inside the output root"""
    from ghtr.config import ConfigError, load

    for root in ("data_root", "output_root"):
        bad = write_config(tmp_path / "c.toml", {**sample_setup["roots"], "records_root": sample_setup[root] / "rec"}, {})
        with pytest.raises(ConfigError, match=f"records root is inside the {root.replace('_root', '')} root"):
            load(bad)


def test_every_record_goes_through_records_home():
    """config: The data root is read-only"""
    assert [u for u in root_users(SRC) if u.endswith("records_root")] == []
