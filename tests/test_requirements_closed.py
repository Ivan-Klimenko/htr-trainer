"""release: Every requirement has a passing test.

The closing test of the widening (task 2.3): every test's first docstring line names a requirement as "<spec folder>:
<requirement title>", and every requirement has at least one test, except those of the later steps listed in LATER
with the step they come with; an entry leaves LATER when its test arrives.
"""
import ast
import re
import subprocess
from pathlib import Path



import stray

ROOT = Path(__file__).resolve().parent.parent
SPECS = ROOT / "openspec" / "changes" / "initial-requirements" / "specs"
# Left for the round after the named-desk hints (2026-12-03, research): a "maybe: X" hint where exactly one in-lexicon
# candidate fits a differing place.
BUILDING = {"test_adapter.py": "answer-position loss: waits for the GPU measurement (0.2.20)", "test_cut_marks.py": "cut marks (card A, 2026-12-02)",
            "test_own_rule_read.py": "own-rule read at read time (2026-12-02)",
            "test_desk_sections_lines.py": "release 40, desk sections and lines (2026-12-17)"}    # tests-first files of the step in progress
LATER = {("desk", "Every card shows its section"): "release 40", ("desk", "The document's lines as numbered buttons"):
         "release 40", ("desk", "The All side"): "release 40"}    # later steps' requirements, each with its step, until its test arrives


def requirements():
    """Every requirement of the baseline and of each later change (openspec/changes/<change>/specs, archived or not:
    a change's ADDED and MODIFIED requirements, by title)."""
    out = set()
    changes = ROOT / "openspec" / "changes"
    for spec in sorted(set(SPECS.glob("*/spec.md")) | set(changes.glob("*/specs/*/spec.md"))
                       | set(changes.glob("archive/*/specs/*/spec.md"))):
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


def marked_tests():
    """{(spec, title): [test names]} of the tests marked not built yet (strict xfail), by their requirement."""
    out = {}
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        if path.name == Path(__file__).name :
            continue
        text = path.read_text(encoding="utf-8")
        marks = {m for m in re.findall(r"^(\w+) = pytest\.mark\.xfail\(", text, re.M)}
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                decorated = any((isinstance(d, ast.Name) and d.id in marks) or "xfail" in ast.unparse(d)
                                for d in node.decorator_list)
                if decorated:
                    lines = (ast.get_docstring(node) or "").splitlines()
                    spec, _, title = (lines[0] if lines else "").partition(": ")
                    out.setdefault((spec, title), []).append(f"{path.name}::{node.name}")
    return out


def test_every_requirement_has_a_test():
    """release: Every requirement has a passing test"""
    found, marked = named_tests(), marked_tests()
    passing = {key: [n for n in names if n not in marked.get(key, [])] for key, names in found.items()}
    without = sorted(f"{spec}: {title}" for spec, title in requirements() - set(LATER) if not passing.get((spec, title)))
    assert without == []
    outside = sorted(name for key, names in marked.items() if key not in LATER for name in names
                     if name.split("::")[0] not in BUILDING)
    assert outside == []        # a test marked to fail: only for a pending requirement, or in the step being built


def test_later_list_only_shrinks():
    """release: Every requirement has a passing test"""
    found, marked = named_tests(), marked_tests()
    done = [key for key in LATER if [n for n in found.get(key, []) if n not in marked.get(key, [])]]
    assert done == []                                     # its test passes unmarked: the entry leaves LATER
    assert set(LATER) <= requirements()


def test_stray_writes_are_found(tmp_path):
    """release: Every requirement has a passing test
    Known-bad: a test that leaves a file in the repository"""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    before = stray.tree_state(tmp_path)
    (tmp_path / "left_behind.txt").write_text("a test wrote here\n", encoding="utf-8")
    assert stray.stray(before, stray.tree_state(tmp_path)) == ["left_behind.txt"]


def known_bad_scenarios():
    out = []
    for spec in sorted(SPECS.glob("*/spec.md")):
        for block in re.split(r"(?m)^### Requirement: ", spec.read_text(encoding="utf-8"))[1:]:
            title = block.splitlines()[0].strip()
            out += [(spec.parent.name, title, s.strip()) for s in re.findall(r"(?m)^#### Scenario: Known-bad: (.+)$",
                                                                             block)]
    return out


def docstrings():
    out = []
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                out.append([x.strip() for x in (ast.get_docstring(node) or "").splitlines()])
    return out


def test_every_known_bad_scenario_has_a_test():
    """release: Every requirement has a passing test

    Known-bad scenarios are the planted faults the requirements name: each has a test whose docstring names its
    requirement and the scenario ("Known-bad: <scenario>"), except those of the later steps in LATER."""
    docs = docstrings()
    without = [f"{spec}: {title} / {scenario}" for spec, title, scenario in known_bad_scenarios()
               if (spec, title) not in LATER
               and not any(f"Known-bad: {scenario}" in d and f"{spec}: {title}" in d for d in docs)]
    assert without == []


def test_building_list_only_holds_files_still_being_built():
    """release: Every requirement has a passing test"""
    marked_files = {name.split("::")[0] for names in marked_tests().values() for name in names}
    assert [f for f in BUILDING if f not in marked_files] == []           # a file with no marks left leaves BUILDING
