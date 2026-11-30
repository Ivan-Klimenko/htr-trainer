"""document-tags: One language function.

Only the script module says which script a character is in: no other module of the package holds a list of Georgian
code ranges or tests Unicode names for LATIN / CYRILLIC. The lesson of the two taggers that disagreed about Roman
numerals.
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src" / "ghtr"
OWNER = "script.py"
# Code ranges in any case; Unicode character-name tests in their upper-case form (bucket names like "Latin" are words,
# not a classification).
SECOND_DEFINITION = re.compile(r"0[xX](10[aA]0|10[dD]0|10[fF][fF]|1[cC]90|1[cC][bB][fF]|2[dD]00|2[dD]2[fF])\b"
                               r"|[\"']LATIN[\"']|[\"']CYRILLIC[\"']")


def second_definitions(folder):
    out = []
    for path in sorted(Path(folder).rglob("*.py")):
        if path.name == OWNER:
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if SECOND_DEFINITION.search(line):
                out.append(f"{path.name}:{i}")
    return out


def test_one_script_function_in_the_package():
    """document-tags: One language function"""
    assert second_definitions(SRC) == []


def test_known_bad_second_script_definition(tmp_path):
    """document-tags: One language function"""
    (tmp_path / "scorer.py").write_text("def georgian(ch):\n    return 0x10D0 <= ord(ch) <= 0x10FF\n", encoding="utf-8")
    (tmp_path / "names.py").write_text("ok = name.startswith('LATIN')\n", encoding="utf-8")
    assert second_definitions(tmp_path) == ["names.py:1", "scorer.py:2"]
