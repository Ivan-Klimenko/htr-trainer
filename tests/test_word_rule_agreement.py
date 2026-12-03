"""The word rule's last guard is the character agreement (release 8, 2026-12-03; tests first).

Under `--rule words` the guard "too many differences" (10 or more places, or more than 40 % of the letters) is gone; the
last guard is "character agreement under A": the aligned character ratio of the two raw NFC reads (difflib, matched /
the longer read, as the character rule computes it), before any lexicon edit, below `--min-agreement A`. A is required
under the word rule (no default, the owner's choice, like --undecided); it is written in the rule string and in the
report's guard table. The other guards stay, in order: an empty read, foreign letters, a repeat loop, the length ratio,
then the character agreement.
"""
import json

import pytest

from test_read_lines_agree import _label, _planted_read, _run
from test_word_rule_language_lexicon import g, lexicon_setup  # noqa: F401  (the registered made-up lexicon)

AGREEMENT = pytest.mark.xfail(strict=True, reason="tests-first: the word rule's character agreement (2026-12-03)")

ROWS = [  # (line, class, read A, read B)
    ("a:n1", "handwriting", g("gamarjoba"), g("gamarjeba")),         # one wrong letter of nine: agreement 0.889
    ("a:e1", "handwriting", g("dedas"), g("dedis")),                 # agreement exactly 0.8
]


def _agree(setup, capsys, name, *extra):
    if not (setup["output_root"] / "reads" / "A").exists():
        _planted_read(setup, "A", 0, ROWS)
        _planted_read(setup, "B", 1, ROWS)
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", name, "--rule", "words", "--lexicon",
                     "made-up-words", "--undecided", "mask", *extra, "--config", str(setup["config"]))
    if code != 0:
        return code, out, None, None
    folder = setup["output_root"] / "labels-agree" / name
    kept = {r["line"]: r for r in (json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8")
                                                         .splitlines())}
    return code, out, kept, json.loads((folder / "report.json").read_text(encoding="utf-8"))


@AGREEMENT
def test_one_wrong_letter_in_a_nine_letter_word_is_kept_at_0_8(lexicon_setup, capsys):
    """labels: Doubtful parts of machine labels"""
    code, out, kept, report = _agree(lexicon_setup, capsys, "w08", "--min-agreement", "0.8")
    assert code == 0, out
    row = kept[_label("a:n1")]
    assert row["text"] == g("gamarjoba") and row["doubt"] == [[0, 9]]           # undecided: masked
    assert row["rule"] == ("words by lexicon made-up-words (count >= 5), character agreement at least 0.8; undecided "
                           "places masked (A, B)")
    assert report["guards"]["order"] == ["an empty read", "foreign letters", "repeat loop", "length ratio",
                                         "character agreement under 0.8"]
    assert "too many differences" not in json.dumps(report)


@AGREEMENT
@pytest.mark.parametrize("at_least, kept_it", [("0.8", True), ("0.81", False)])
def test_a_pair_at_exactly_the_agreement_is_kept_and_just_under_it_is_guarded(lexicon_setup, capsys, at_least,
                                                                              kept_it):
    """labels: Doubtful parts of machine labels"""
    code, out, kept, report = _agree(lexicon_setup, capsys, f"we{at_least}", "--min-agreement", at_least)
    assert code == 0, out
    assert (_label("a:e1") in kept) is kept_it
    if not kept_it:
        assert report["guarded"] == {f"character agreement under {at_least}": 1}
        assert {x["line"]: x["guard"] for x in report["lines"]}[_label("a:e1")] == \
            f"character agreement under {at_least}"


@AGREEMENT
def test_the_word_rule_needs_its_agreement(lexicon_setup, capsys):
    """labels: Doubtful parts of machine labels"""
    code, out, _, _ = _agree(lexicon_setup, capsys, "wnone")
    assert code == 2 and "--rule words needs --min-agreement A: the owner's choice" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "wnone").exists()
