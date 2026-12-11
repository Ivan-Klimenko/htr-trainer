"""owner-words: The owner's words are checked first, by one check (release 33, the test audit of 2026-12-11).

The audit removed the check that the owner's words file exists before double-line tags are replaced (fault M06), and no
test failed: the replace with nothing to change wrote its record on no words. Every command and function that takes
the owner's words now goes through one check (`owner_sources.require_words`), before it reads or writes anything else:
a missing name, a name that is not plain, a missing file, and an empty or white-space file are refused alike, and
nothing in the records or the outputs changes.
"""
import argparse
import hashlib
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "src" / "ghtr"
REFUSED = r"rests on no owner's words"


def _tree(*roots):
    """Every file under the roots with its sha256: what a refused command must leave as it was."""
    out = {}
    for root in roots:
        for path in sorted(Path(root).rglob("*")):
            if path.is_file():
                out[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return out


@pytest.fixture
def words_setup(sample_setup):
    folder = sample_setup["records_root"] / "owner_words"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "blank.txt").write_text("  \n\t\n", encoding="utf-8")            # planted: a file with no words
    (folder / "said.txt").write_text("yes, go ahead\n", encoding="utf-8")
    return sample_setup


@pytest.mark.parametrize("name", [None, "", "nosuch", "blank", "../said", "a/said", "said.txt"])
def test_one_check_refuses_every_kind_of_missing_words(words_setup, name):
    """owner-words: The owner's words are checked first, by one check"""
    from ghtr import owner_sources
    from ghtr.config import load

    cfg = load(words_setup["config"])
    with pytest.raises(owner_sources.OwnerSourceError, match=REFUSED):
        owner_sources.require_words(cfg, name, "a made-up record")
    assert owner_sources.require_words(cfg, "said", "a made-up record") == "owner_words:said"


def _leaves(parser, path=()):
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                yield from _leaves(sub, path + (name,))
            return
    yield path, parser


def _value(action):
    if action.choices:
        return str(next(iter(action.choices)))
    return "1" if action.type in (int, float) else "x"


def _argv(path, parser, words, config):
    """The command with made-up values for everything but the owner's words and the configuration."""
    argv, chosen = list(path), set()
    for group in parser._mutually_exclusive_groups:
        if group.required:
            chosen.add(group._group_actions[0].dest)
    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if not action.option_strings:
            argv.append(_value(action))
        elif action.dest == "owner_words":
            argv += [action.option_strings[0], words]
        elif action.dest == "config":
            argv += ["--config", str(config)]
        elif (action.required or action.dest in chosen) and action.nargs != 0:
            argv += [action.option_strings[0], _value(action)]
    return argv


def _commands():
    from ghtr import cli

    return [(path, sub) for path, sub in _leaves(cli.parser())
            if any(a.dest == "owner_words" for a in sub._actions)]


def test_every_option_naming_the_owners_words_is_one_option():
    """owner-words: The owner's words are checked first, by one check"""
    from ghtr import cli

    other = sorted(" ".join(path) + " " + a.option_strings[0] for path, sub in _leaves(cli.parser())
                   for a in sub._actions if a.option_strings and "owner_words" in (a.help or "")
                   and a.dest != "owner_words")
    assert other == []                       # the central check finds the words by this one name
    assert len(_commands()) >= 14


@pytest.mark.parametrize("words", ["nosuch", "blank"])
def test_every_command_refuses_missing_words_before_anything_else(words_setup, capsys, words):
    """owner-words: The owner's words are checked first, by one check"""
    from ghtr.cli import main

    roots = (words_setup["records_root"], words_setup["output_root"])
    before = _tree(*roots)
    wrong = []
    for path, sub in _commands():
        argv = _argv(path, sub, words, words_setup["config"])
        code = main(argv)
        err = capsys.readouterr().err
        if code != 2 or not re.search(REFUSED, err) or words not in err:
            wrong.append(f"{' '.join(path)}: exit {code}: {err.strip()[-160:]}")
    assert wrong == []
    assert _tree(*roots) == before


def _calls():
    """Every library function taking the owner's words, with made-up other arguments: the words are checked first."""
    from ghtr import cards, desk_production, doubles, english, importing_labels, label_register, owner_records
    from ghtr import synth_carried

    return {
        "doubles.replace": lambda cfg, w: doubles.replace(cfg, "d1", "d2", w),
        "doubles.set_aside": lambda cfg, w: doubles.set_aside(cfg, "d1", w),          # release 33 review
        "owner_records.add_page_copy": lambda cfg, w: owner_records.add_page_copy(cfg, "p", "q", w),
        "owner_records.add_turn_mark": lambda cfg, w: owner_records.add_turn_mark(cfg, "d/p1/l01", None, "0", w),
        "owner_records.add_line_tag": lambda cfg, w: owner_records.add_line_tag(cfg, "d/p1/l01", "printed", w),
        "owner_records.withdraw_line_tag": lambda cfg, w: owner_records.withdraw_line_tag(cfg, "d/p1/l01", w, "x"),
        "owner_records.add_text_source": lambda cfg, w: owner_records.add_text_source(cfg, "d/p1/l01", w,
                                                                                      "2026-01-01T00:00:00Z"),
        "owner_records.restate_teacher_draw": lambda cfg, w: owner_records.restate_teacher_draw(cfg, "D0001", w),
        "english.register_pool": lambda cfg, w: english.register_pool(cfg, "p", "f", w, "x"),
        "english.register_test": lambda cfg, w: english.register_test(cfg, "iam_x", "f", w),
        "synth_carried.register_pool": lambda cfg, w: synth_carried.register_pool(cfg, "p", "f", w, None, None),
        "label_register.register": lambda cfg, w: label_register.register(cfg, "run", "m/1", w, "why"),
        "importing_labels.import_labels": lambda cfg, w: importing_labels.import_labels(cfg, "n", "run",
                                                                                        "2026-01-01", w),
        "cards.add_legacy": lambda cfg, w: cards.add_legacy(cfg, "C0001", False, w),
        "cards.approve_unseen": lambda cfg, w: cards.approve_unseen(cfg, "C0001", w, "via"),
        "desk_production.set_page": lambda cfg, w: desk_production.set_page(cfg, "slug", "url", w),
    }


@pytest.mark.parametrize("words", ["nosuch", "blank", None])
def test_every_function_checks_the_words_first(words_setup, words):
    """owner-words: The owner's words are checked first, by one check"""
    from ghtr.config import load

    cfg = load(words_setup["config"])
    roots = (words_setup["records_root"], words_setup["output_root"])
    before = _tree(*roots)
    wrong = []
    for name, call in _calls().items():
        try:
            call(cfg, words)
            wrong.append(f"{name}: not refused")
        except Exception as e:                       # each module keeps its own error type
            if not re.search(REFUSED, str(e)):
                wrong.append(f"{name}: refused for another reason first: {e}")
    assert wrong == []
    assert _tree(*roots) == before


def test_the_doubles_replace_with_nothing_to_change_still_needs_the_words(words_setup):
    """owner-words: The owner's words are checked first, by one check"""
    import json

    from ghtr import doubles
    from ghtr.config import load

    cfg = load(words_setup["config"])
    for name in ("d1", "d2"):                        # two listings leaving nothing out: nothing to change, so only
        run = words_setup["output_root"] / "doubles" / name    # the words check itself can refuse (fault M06)
        run.mkdir(parents=True)
        (run / "doubles.json").write_text(json.dumps({"left_out": []}), encoding="utf-8")
    with pytest.raises(Exception, match=REFUSED):
        doubles.replace(cfg, "d1", "d2", "nosuch")
    assert doubles.replace(cfg, "d1", "d2", "said") == (0, 0)


def test_no_module_checks_the_words_file_by_itself():
    """owner-words: The owner's words are checked first, by one check"""
    found = []
    for path in sorted(SRC.glob("*.py")):
        if path.name == "owner_sources.py":
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"owner_words_file\([^)]*\)\.is_file\(\)", line):
                found.append(f"{path.name}:{i}")
    assert found == []


def test_the_doubles_set_aside_with_nothing_left_out_still_needs_the_words(words_setup):
    """owner-words: The owner's words are checked first, by one check"""
    import json

    from ghtr import doubles
    from ghtr.config import load

    cfg = load(words_setup["config"])
    run = words_setup["output_root"] / "doubles" / "d1"
    run.mkdir(parents=True)
    (run / "doubles.json").write_text(json.dumps({"catalogue_build": "none", "left_out": []}), encoding="utf-8")
    with pytest.raises(Exception, match=REFUSED):
        doubles.set_aside(cfg, "d1", "nosuch")


@pytest.mark.parametrize("planted", ["missing", "blank"])
def test_the_splits_words_files_have_the_one_check(words_setup, capsys, planted, tmp_path):
    """owner-words: The owner's words are checked first, by one check"""
    from ghtr.cli import main

    given = tmp_path / "words.txt"
    if planted == "blank":
        given.write_text(" \n", encoding="utf-8")
    before = _tree(words_setup["records_root"], words_setup["output_root"])
    code = main(["import", "split-apply", "x", "--words-file", str(given), "--via", "x",
                 "--config", str(words_setup["config"])])
    err = capsys.readouterr().err
    assert code == 2 and re.search(REFUSED, err) and "words.txt" in err, err
    assert _tree(words_setup["records_root"], words_setup["output_root"]) == before

