"""Card A's records are written by commands, never by hand (card A T2, 2026-12-02; tests first).

The three records files of tests/test_card_a_records.py are the owner's decisions: each entry rests on the owner's
words (a file in records/owner_words, the source written as "owner_words:<name>"), and enters only through a command:

    ghtr records page-copy add PAGE --copy-of PAGE --owner-words NAME     -> records/page_copies.toml   [[copies]]
    ghtr records turn-mark add LINE --cut CUT --turn right|"upside down" --owner-words NAME
                                                                          -> records/turn_marks.toml    [[marks]]
    ghtr records line-tag add LINE --kind stamp --owner-words NAME       -> records/document_tags.toml [lines."LINE"]

Each command is a records door (refused to unreleased code outside a sandbox), refuses without the owner's words,
refuses an unknown page or line by name at write time, writes an entry once (the same entry again is refused, the
file unchanged), and leaves the file in exactly the form the training-set build reads. A page-copy add takes either
name of a page registered under two names, and the copy covers both. The commands check names against the latest
catalogue build, so each test builds one first.

Round 3 (2026-12-02): a turn mark's --cut must be one of the line's cuts in the latest build; without --cut the mark is
made on the line's current cut there, printed and recorded. A conflicting add (the same page with another --copy-of,
the same line and cut with another --turn, the same line with another --kind) is refused by name, never a second
entry. A mark on a new cut of a line is a new entry; the earlier one stays as history, and the build uses the entry
whose cut is the line's current cut. Line tags take the kinds "stamp", "typed" and "printed".
"""
import json
import tomllib
from datetime import datetime, timezone

import pytest

from conftest import cut_id, layout_box, stamp_for

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
WORDS = "card-a-words"
LONG = "docV/p1-long-name.png"

T2B = pytest.mark.xfail(strict=True, reason="tests-first: the records commands for page copies, turn marks and line "
                                            "tags (card A T2, 2026-12-02)")

COPY_OF_A = "a copy of docA/p1.png"
UPSIDE_DOWN = "turn marked upside down: the cutter's turn is wrong for this line, out until fixed"
STAMP = "stamp, not handwriting"


def _setup(sample_setup, two_names=False, geometry=()):
    """The ledger synced through the commands, a fresh stamp, a catalogue build, and the owner's words file."""
    import shutil

    from ghtr.cli import main

    data, records = sample_setup["data_root"], sample_setup["records_root"]
    if two_names:
        shutil.copy(data / "pages" / "docV" / "p1.png", data / "pages" / "docV" / "p1-long-name.png")
    if geometry:
        by_page = {}
        for label in geometry:                         # the cutter's baseline right to left: turned 180 degrees
            doc, page, line = label.split("/")
            y = 62 + 60 * (int(line[1:]) - 1)
            by_page.setdefault(f"{doc}/{page}", {})[line] = {"baseline": [[620, y], [20, y]], "body": 21.7}
        for page, lines in by_page.items():
            path = data / "line_geometry" / f"{page}.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"lines": lines}), encoding="utf-8")
        text = sample_setup["config"].read_text(encoding="utf-8")
        sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"line_geometry" = ["read", "list"]\n'),
                                          encoding="utf-8")
    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", cfg]) == 0
    (records / "owner_words").mkdir(exist_ok=True)
    (records / "owner_words" / f"{WORDS}.txt").write_text("made-up words of the owner for the sample\n",
                                                          encoding="utf-8")
    return cfg, stamp


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


def _trainset(sample_setup, stamp):
    """The training set built from the records as the commands left them."""
    from ghtr import cards, catalogue, trainset
    from ghtr.config import load

    now = datetime.now(timezone.utc)
    cfg = load(sample_setup["config"])
    cat = catalogue.build(cfg, sample_setup["records_root"] / "ledger", stamp, now)
    card = cards.load(cfg, "C0001")
    return trainset.build(cfg, cat, card.trainset, card.trainset_params(), now)


def _toml(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


# --- each command writes what the build reads -------------------------------------------------------------------------

@T2B
@pytest.mark.parametrize("named", ["docV/p1.png", LONG])
def test_page_copy_add_takes_either_name_and_the_build_reads_it(sample_setup, capsys, named):
    """training-set: Split by document; test lines never train

    docV/p1 is registered under two names; the copy added by either name takes both names' lines out of validation."""
    cfg, stamp = _setup(sample_setup, two_names=True)
    code, out = _run(capsys, "records", "page-copy", "add", named, "--copy-of", "docA/p1.png", "--owner-words", WORDS,
                     "--config", cfg)
    assert code == 0, out
    assert _toml(sample_setup["records_root"] / "page_copies.toml") == {"copies": [
        {"page": named, "copy_of": "docA/p1.png", "source": f"owner_words:{WORDS}"}]}
    ts = _trainset(sample_setup, stamp)
    assert ts.validation == []
    assert ts.plan["exclusions"].get(COPY_OF_A) == 2


@T2B
def test_turn_mark_add_writes_the_cut_and_the_build_reads_it(sample_setup, capsys):
    """cuts-and-views: A turned cut is flagged"""
    cfg, stamp = _setup(sample_setup, geometry=["docA/p1/l04"])
    cut = cut_id(layout_box("l04"))
    code, out = _run(capsys, "records", "turn-mark", "add", "docA/p1/l04", "--cut", cut, "--turn", "upside down",
                     "--owner-words", WORDS, "--config", cfg)
    assert code == 0, out
    assert _toml(sample_setup["records_root"] / "turn_marks.toml") == {"marks": [
        {"line": "docA/p1/l04", "cut": cut, "turn": "upside down", "source": f"owner_words:{WORDS}"}]}
    ts = _trainset(sample_setup, stamp)
    assert ts.plan["exclusions"].get(UPSIDE_DOWN) == 1
    assert ts.plan["turn_marks"]["refused"] == ["docA/p1/l04"]


@T2B
def test_line_tag_add_keeps_the_document_tags_and_the_build_reads_it(sample_setup, capsys):
    """document-tags: Who sets a document tag

    The line tag joins the document tags file; a document tag already there is kept as it was."""
    cfg, stamp = _setup(sample_setup)
    tags = sample_setup["records_root"] / "document_tags.toml"
    tags.write_text('[documents.docB]\nscript = "Georgian"\nsource = "decision:D0005"\n', encoding="utf-8")
    code, out = _run(capsys, "records", "line-tag", "add", "docB/p1/l01", "--kind", "stamp", "--owner-words", WORDS,
                     "--config", cfg)
    assert code == 0, out
    assert _toml(tags) == {"documents": {"docB": {"script": "Georgian", "source": "decision:D0005"}},
                           "lines": {"docB/p1/l01": {"kind": "stamp", "source": f"owner_words:{WORDS}"}}}
    ts = _trainset(sample_setup, stamp)
    assert "docB/p1/l01" not in {r["label"] for r in ts.rows}
    assert ts.plan["exclusions"].get(STAMP) == 1


# --- what each command refuses ----------------------------------------------------------------------------------------

COMMANDS = {
    "page-copy": (["records", "page-copy", "add", "docV/p9.png", "--copy-of", "docA/p1.png"], "page_copies.toml",
                  r"docV/p9\.png: not a page"),
    "turn-mark": (["records", "turn-mark", "add", "docA/p1/l99", "--cut", "k000000000000", "--turn", "right"],
                  "turn_marks.toml", r"docA/p1/l99: not a line"),
    "line-tag": (["records", "line-tag", "add", "docA/p1/l99", "--kind", "stamp"], "document_tags.toml",
                 r"docA/p1/l99: not a line"),
}
GOOD = {
    "page-copy": ["records", "page-copy", "add", "docV/p1.png", "--copy-of", "docA/p1.png"],
    "turn-mark": ["records", "turn-mark", "add", "docA/p1/l04", "--cut", cut_id(layout_box("l04")), "--turn", "right"],
    "line-tag": ["records", "line-tag", "add", "docB/p1/l01", "--kind", "stamp"],
}


@T2B
@pytest.mark.parametrize("command", sorted(COMMANDS))
def test_an_unknown_page_or_line_is_refused_at_write_time_by_name(sample_setup, capsys, command):
    """config: Records that only grow have their own root"""
    import re

    cfg, _ = _setup(sample_setup)
    argv, file, message = COMMANDS[command]
    code, out = _run(capsys, *argv, "--owner-words", WORDS, "--config", cfg)
    assert code == 2 and re.search(message, out), out
    assert not (sample_setup["records_root"] / file).exists()


@T2B
@pytest.mark.parametrize("command", sorted(GOOD))
def test_a_records_command_needs_the_owners_words(sample_setup, capsys, command):
    """document-tags: Who sets a document tag"""
    cfg, _ = _setup(sample_setup)
    code, out = _run(capsys, *GOOD[command], "--owner-words", "no-such-words", "--config", cfg)
    assert code == 2 and "no owner's words" in out, out
    assert not (sample_setup["records_root"] / COMMANDS[command][1]).exists()


@T2B
@pytest.mark.parametrize("command", sorted(GOOD))
def test_the_same_entry_is_written_once(sample_setup, capsys, command):
    """config: Records that only grow have their own root

    A second identical add is refused (not a silent no-op), and the file is left byte for byte as it was."""
    cfg, _ = _setup(sample_setup)
    argv = [*GOOD[command], "--owner-words", WORDS, "--config", cfg]
    assert _run(capsys, *argv)[0] == 0
    path = sample_setup["records_root"] / COMMANDS[command][1]
    before = path.read_bytes()
    code, out = _run(capsys, *argv)
    assert code == 2 and "already recorded" in out, out
    assert path.read_bytes() == before


DOORS = {"page-copy": "a page-copy record", "turn-mark": "a turn-mark record", "line-tag": "a line-tag record"}


@T2B
@pytest.mark.parametrize("command", sorted(GOOD))
def test_a_records_command_is_a_release_door(sample_setup, tmp_path, monkeypatch, capsys, command):
    """release: No uncommitted code runs

    Unreleased code with a configuration that does not say why it may run: refused at the door, nothing written."""
    from ghtr import release
    from test_release import _dirty

    cfg, _ = _setup(sample_setup)
    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    real = tmp_path / "real.toml"
    real.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                    encoding="utf-8")
    code, out = _run(capsys, *GOOD[command], "--owner-words", WORDS, "--config", str(real))
    assert code == 2 and f"ghtr: {DOORS[command]} refused: not a release install ({dirty.stamp}" in out, out
    assert not (sample_setup["records_root"] / COMMANDS[command][1]).exists()


# --- round 3: the cut of a turn mark, and conflicting adds ------------------------------------------------------------

T2C = pytest.mark.xfail(strict=True, reason="tests-first: a turn mark's cut checked against the latest build, "
                                            "conflicting adds refused (card A T2, 2026-12-02)")
L04 = cut_id(layout_box("l04"))                   # docA/p1/l04's cutter cut, its current cut in the sample


@T2C
def test_a_turn_mark_on_a_cut_the_line_does_not_have_is_refused_by_name(sample_setup, capsys):
    """cuts-and-views: A turned cut is flagged"""
    import re

    cfg, _ = _setup(sample_setup)
    code, out = _run(capsys, "records", "turn-mark", "add", "docA/p1/l04", "--cut", "k000000000000", "--turn", "right",
                     "--owner-words", WORDS, "--config", cfg)
    assert code == 2 and re.search(r"docA/p1/l04: cut k000000000000 is not one of this line's cuts \(latest build "
                                   r"\S+\)", out), out
    assert not (sample_setup["records_root"] / "turn_marks.toml").exists()


@T2C
def test_a_turn_mark_without_a_cut_is_made_on_the_current_cut(sample_setup, capsys):
    """cuts-and-views: A turned cut is flagged

    --cut omitted: the line's current cut in the latest build, printed and recorded in the entry."""
    cfg, _ = _setup(sample_setup)
    code, out = _run(capsys, "records", "turn-mark", "add", "docA/p1/l04", "--turn", "upside down",
                     "--owner-words", WORDS, "--config", cfg)
    assert code == 0 and L04 in out, out
    assert _toml(sample_setup["records_root"] / "turn_marks.toml") == {"marks": [
        {"line": "docA/p1/l04", "cut": L04, "turn": "upside down", "source": f"owner_words:{WORDS}"}]}


CONFLICTS = {
    "page-copy": (["records", "page-copy", "add", "docV/p1.png", "--copy-of", "docB/p1.png"], "page_copies.toml",
                  r"docV/p1\.png: already recorded as a copy of docA/p1\.png"),
    "turn-mark": (["records", "turn-mark", "add", "docA/p1/l04", "--cut", L04, "--turn", "upside down"],
                  "turn_marks.toml", rf"docA/p1/l04: cut {L04} is already marked right"),
    "line-tag": (["records", "line-tag", "add", "docB/p1/l01", "--kind", "printed"], "document_tags.toml",
                 r"docB/p1/l01: already tagged stamp"),
}


@T2C
@pytest.mark.parametrize("command", sorted(CONFLICTS))
def test_a_conflicting_add_is_refused_by_name(sample_setup, capsys, command):
    """config: Records that only grow have their own root

    After an add (GOOD), the same page, line and cut, or line with another value: refused by name, the file unchanged
    (never a second entry)."""
    import re

    cfg, _ = _setup(sample_setup)
    assert _run(capsys, *GOOD[command], "--owner-words", WORDS, "--config", cfg)[0] == 0
    argv, file, message = CONFLICTS[command]
    path = sample_setup["records_root"] / file
    before = path.read_bytes()
    code, out = _run(capsys, *argv, "--owner-words", WORDS, "--config", cfg)
    assert code == 2 and re.search(message, out), out
    assert path.read_bytes() == before


@T2C
def test_a_mark_on_a_new_cut_is_a_new_entry_and_the_build_uses_the_current_one(sample_setup, capsys):
    """cuts-and-views: A turned cut is flagged

    docA/p1/l04 marked "upside down" on the cutter's cut; the owner re-cuts it, still turned; a new build; the mark
    "right" on the new cut (--cut omitted) is a second entry, the first stays as history. The build applies the
    entry on the current cut: the line trains, and the earlier entry is history, not stale."""
    from conftest import add_saves, stamp_for as stamp_again
    from ghtr.cli import main

    cfg, _ = _setup(sample_setup, geometry=["docA/p1/l04"])
    assert _run(capsys, "records", "turn-mark", "add", "docA/p1/l04", "--cut", L04, "--turn", "upside down",
                "--owner-words", WORDS, "--config", cfg)[0] == 0
    data, home = sample_setup["data_root"], sample_setup["records_root"] / "ledger"
    still_turned = [[620, 252], [20, 252], [20, 202], [620, 202]]       # the writing's top-left at the bottom-right
    add_saves(data, home, "cuts", [("cutfix/docA/p1/l04", "2026-01-08T09:31:00Z", {"corners": still_turned})], "recut")
    stamp = stamp_again(home, data / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", cfg]) == 0
    new_cut = cut_id(still_turned)
    code, out = _run(capsys, "records", "turn-mark", "add", "docA/p1/l04", "--turn", "right", "--owner-words", WORDS,
                     "--config", cfg)
    assert code == 0 and new_cut in out, out
    assert _toml(sample_setup["records_root"] / "turn_marks.toml") == {"marks": [
        {"line": "docA/p1/l04", "cut": L04, "turn": "upside down", "source": f"owner_words:{WORDS}"},
        {"line": "docA/p1/l04", "cut": new_cut, "turn": "right", "source": f"owner_words:{WORDS}"}]}
    ts = _trainset(sample_setup, stamp)
    assert "docA/p1/l04" in {r["label"] for r in ts.rows}
    assert ts.plan["turn_marks"] == {"right": 1, "upside down": 0, "refused": [], "stale": []}
