"""release: every third-party import resolves from what the package declares (the research session, 2026-12-01).

A fresh clone's base environment (the base dependencies and the dev group, no extras) must run the suite: release
0.2.20 imported numpy in the old-test comparison, which only the 'real' extra brings, and the suite failed there. Every
third-party import in src/ghtr resolves from the base dependency list; the 'real' extra's libraries only in the model
module; the dev group's only in the testing helpers.
"""
import ast
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
IMPORT_NAME = {"pillow": "PIL", "fonttools": "fontTools"}               # distribution -> the name imported
MODEL_MODULES = {"real.py"}                                            # may import the 'real' extra
DEV_MODULES = {"testing.py"}                                           # may import the dev group


def declared():
    """-> (base import names, 'real' extra import names, dev group import names) from pyproject.toml."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def names(specs):
        out = set()
        for spec in specs:
            dist = spec.split("==")[0].split(">=")[0].split("[")[0].strip().lower()
            out.add(IMPORT_NAME.get(dist, dist.replace("-", "_")))
        return out
    return (names(project["project"]["dependencies"]), names(project["project"]["optional-dependencies"]["real"]),
            names(project["dependency-groups"]["dev"]) | {"xdist"})


def undeclared(src):
    """-> [(file name, imported module)] for every third-party import not allowed in that file."""
    base, real, dev = declared()
    out = []
    for f in sorted(Path(src).glob("*.py")):
        mods = set()
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                mods |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods.add(node.module.split(".")[0])
        allowed = base | (real if f.name in MODEL_MODULES else set()) | (dev if f.name in DEV_MODULES else set())
        out += [(f.name, m) for m in sorted(mods) if m not in sys.stdlib_module_names and m != "ghtr" and m not in allowed]
    return out


@pytest.mark.xfail(strict=True, reason="tests-first: the comparison without numpy (0.2.21)")
def test_every_third_party_import_is_declared_for_its_module():
    """release: Every requirement has a passing test"""
    assert undeclared(ROOT / "src" / "ghtr") == []


def test_an_undeclared_import_is_named(tmp_path):
    """release: Every requirement has a passing test"""
    (tmp_path / "fine.py").write_text("import json\nfrom PIL import Image\n", encoding="utf-8")
    (tmp_path / "planted.py").write_text("def f():\n    import numpy as np\n    return np\n", encoding="utf-8")
    (tmp_path / "real.py").write_text("import transformers\n", encoding="utf-8")              # allowed there
    (tmp_path / "elsewhere.py").write_text("import peft\n", encoding="utf-8")                 # the extra, outside
    assert undeclared(tmp_path) == [("elsewhere.py", "peft"), ("planted.py", "numpy")]
