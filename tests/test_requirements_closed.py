"""release: Every requirement has a passing test.

The closing test of the widening (task 2.3): every test's first docstring line names a requirement as "<spec folder>:
<requirement title>", and every requirement has at least one test, except those of the later steps listed in LATER
with the step they come with; an entry leaves LATER when its test arrives.
"""
import ast
import re
import subprocess
from pathlib import Path

import pytest

import stray

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "openspec" / "changes" / "initial-requirements" / "specs"
NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")
LATER = {("ledger", "The existing owner ledger is imported once, completely"): "(c) the one-time import",
         ("routing", "Old desk keys are translated by a table that is data"): "(c) the one-time import",
         ("release", "One numbered release on both machines"): "(d) the release",
         ("release", "Every record names the version"): "(d) the release",
         ("release", "No uncommitted code runs"): "(d) the release"}


def requirements():
    out = set()
    for spec in sorted(SPECS.glob("*/spec.md")):
        for block in re.split(r"(?m)^### Requirement: ", spec.read_text(encoding="utf-8"))[1:]:
            out.add((spec.parent.name, block.splitlines()[0].strip()))
    return out


def named_tests():
    out = {}
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                lines = (ast.get_docstring(node) or "").splitlines()
                spec, _, title = (lines[0] if lines else "").partition(": ")
                out.setdefault((spec, title), []).append(f"{path.name}::{node.name}")
    return out


def test_every_test_names_a_requirement():
    """release: Every requirement has a passing test"""
    known = requirements()
    wrong = sorted(name for key, names in named_tests().items() if key not in known for name in names)
    assert wrong == []


@NOT_BUILT
def test_every_requirement_has_a_test():
    """release: Every requirement has a passing test"""
    found = named_tests()
    without = sorted(f"{spec}: {title}" for spec, title in requirements() - set(LATER) if (spec, title) not in found)
    assert without == []
    marked = sorted(path.name for path in (ROOT / "tests").glob("test_*.py") if path.name != Path(__file__).name
                    and "xfail(" in path.read_text(encoding="utf-8"))
    assert marked == []                                                     # a test marked to fail does not pass


def test_later_list_only_shrinks():
    """release: Every requirement has a passing test"""
    found = named_tests()
    assert [key for key in LATER if key in found] == []                  # its test arrived: the entry leaves LATER
    assert set(LATER) <= requirements()


def test_stray_writes_are_found(tmp_path):
    """release: Every requirement has a passing test"""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    before = stray.tree_state(tmp_path)
    (tmp_path / "left_behind.txt").write_text("a test wrote here\n", encoding="utf-8")
    assert stray.stray(before, stray.tree_state(tmp_path)) == ["left_behind.txt"]
