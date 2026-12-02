"""The owner's dated words as a line's text, recorded by a command (2026-12-02).

`ghtr records text-source add --line LABEL --owner-words NAME --at <UTC moment> (--text-from old-test | --text TEXT)
[--note TEXT] [--scope TEXT]` appends one record to records/text_sources.jsonl: {"line", "source":
"owner_words:NAME", "at", "text", "text_from", "note", "scope", "by"}. It refuses by name, writing nothing: no such
owner's words file; a line that is neither an old-test entry nor a catalogue line; a second record for the same line
and moment; --text-from old-test on a line the old-test input does not hold; a malformed moment; and it is a release
door. The owner's latest word is the line's text, both ways (corrected 2026-12-02, research): the command refuses by
name, writing nothing, words not later than the line's last ledger text save in the latest catalogue build; the
catalogue build reads the records as dated sources {"source", "at"}, beside the old-test input (whose undated text
source stays as it is, provenance): a source later than the line's last ledger text save is the line's text, named on
the catalogue line, the version's row and the acceptance line; a source a later ledger save has overtaken is not
applied and is listed in the build record as "overtaken by the owner's later save", with both moments; no stop.
"""
import json
import shutil
from datetime import datetime, timezone

import pytest

from conftest import add_saves, stamp_for
from test_old_test_build import NOW, _catalogue, _setup

WORDS = "w-text"
OLD_TEXT = "made-up line one"                 # the old test's text for docU/p1/o1
LEDGER_TEXT = "⁇ade-up line one"              # the owner's later ledger save: a doubt mark for the first letter
UNDATED = "desk thread: made-up message 7"    # the old-test input's own (undated) source for o1
BY = "the working session, under the owner's words"


@pytest.fixture
def real(sample_setup, tmp_path):
    """The real shape on the docU setup: o1's old-test entry has the old test's text with an undated named source; the
    ledger's last text save for o1 (2026-01-08 10:02) differs by a doubt mark at the start. The records root holds the
    ledger, a fresh stamp and a catalogue build by the command, and the owner's words file."""
    from ghtr import oldtest
    from ghtr.cli import main

    def crop(data):
        from ghtr import pictures

        page = (data / "pages" / "docU" / "p1.png").read_bytes()
        return pictures.line_picture(page, [[12, 20], [612, 20], [612, 60], [12, 60]], "T/2", owner_fix=True)

    cfg, home = _setup(sample_setup, tmp_path, o1_crop=crop)
    data, records = sample_setup["data_root"], sample_setup["records_root"]
    entries = json.loads((data / "old_test" / "entries.json").read_text(encoding="utf-8"))["entries"]
    for e in entries:
        if e["label"] == "docU/p1/o1":
            e["text_source"] = UNDATED
    oldtest.write_input(data / "old_test", entries, source="made-up old test")
    add_saves(data, home, "answers", [("testread/docU/p1/o1", "2026-01-08T10:02:00Z", {"text": LEDGER_TEXT})],
              "u_doubt")
    shutil.copytree(home, records / "ledger")
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", str(sample_setup["config"])]) == 0
    (records / "owner_words").mkdir(exist_ok=True)
    (records / "owner_words" / f"{WORDS}.txt").write_text("made-up words of the owner: the old test's text is right\n",
                                                          encoding="utf-8")
    return {"cfg": cfg, "home": home, "path": records / "text_sources.jsonl"}


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


def _add(capsys, sample_setup, *extra, line="docU/p1/o1", at="2026-01-08T12:00:00Z", words=WORDS, config=None):
    return _run(capsys, "records", "text-source", "add", "--line", line, "--owner-words", words, "--at", at, *extra,
                "--config", str(config or sample_setup["config"]))


def _records(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_a_later_owner_words_record_makes_the_old_tests_text_the_lines_text(sample_setup, real, tmp_path, capsys):
    """test-sets: Owner changes enter only through the ledger"""
    from ghtr import testset

    before = next(x for x in _catalogue(real["cfg"], real["home"], tmp_path).lines.values()
                  if x["label"] == "docU/p1/o1")
    assert before["text"] == LEDGER_TEXT                                   # the plant holds: the ledger text wins today
    code, out = _add(capsys, sample_setup, "--text-from", "old-test", "--note", "made-up: the first letter is known",
                     "--scope", "made-up: this line only")
    assert code == 0, out
    assert _records(real["path"]) == [{"line": "docU/p1/o1", "source": f"owner_words:{WORDS}",
                                       "at": "2026-01-08T12:00:00Z", "text": OLD_TEXT, "text_from": "old-test",
                                       "note": "made-up: the first letter is known",
                                       "scope": "made-up: this line only", "by": BY}]
    source = {"source": f"owner_words:{WORDS}", "at": "2026-01-08T12:00:00Z"}
    (tmp_path / "again").mkdir()
    cat = _catalogue(real["cfg"], real["home"], tmp_path / "again")
    o1 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o1")
    assert (o1["text"], o1["text_source"]) == (OLD_TEXT, source)
    assert o1["old_test"]["text_source"] == UNDATED                       # the old test's own source, untouched
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(real["cfg"], cat, NOW, tests_home)
    row = {r["label"]: r for r in version.rows}["docU/p1/o1"]
    assert (row["text"], row["text_source"]) == (OLD_TEXT, source)
    testset.register(tests_home, version)
    line = {x["label"]: x for x in testset.accept_old_test(real["cfg"])["lines"]}["docU/p1/o1"]
    assert (line["text"], line["text_source"]) == ("same", source)


def test_words_older_than_the_last_ledger_text_are_refused_at_write_time(sample_setup, real, capsys):
    """test-sets: Owner changes enter only through the ledger

    The line's last ledger text save is 2026-01-08 10:02 in the latest catalogue build; words dated 10:00 are not the
    owner's latest word: refused by name, nothing written."""
    code, out = _add(capsys, sample_setup, "--text-from", "old-test", at="2026-01-08T10:00:00Z")
    assert code == 2, out
    assert "docU/p1/o1: the owner saved a text on 2026-01-08T10:02" in out
    assert "later than these words; nothing recorded" in out
    assert not real["path"].exists()


def test_words_a_later_ledger_save_overtakes_are_listed_not_applied(sample_setup, real, tmp_path, capsys):
    """test-sets: Owner changes enter only through the ledger

    Words recorded validly (12:00), then the owner saves a text again (13:00): the build applies the ledger's text and
    lists the words as overtaken, with both moments; no stop."""
    assert _add(capsys, sample_setup, "--text-from", "old-test")[0] == 0
    add_saves(sample_setup["data_root"], real["home"], "answers",
              [("testread/docU/p1/o1", "2026-01-08T13:00:00Z", {"text": "made-up line one, typed again"})], "u_again")
    cat = _catalogue(real["cfg"], real["home"], tmp_path)
    o1 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o1")
    assert o1["text"] == "made-up line one, typed again" and not isinstance(o1.get("text_source"), dict)
    [entry] = [x for x in cat.record["text_sources_overtaken"] if x["line"] == "docU/p1/o1"]
    assert entry["source"] == {"source": f"owner_words:{WORDS}", "at": "2026-01-08T12:00:00Z"}
    assert entry["why"] == "overtaken by the owner's later save" and entry["ledger_at"].startswith("2026-01-08T13:00")


def test_a_text_given_in_words_is_recorded_as_given(sample_setup, real, capsys):
    """test-sets: Owner changes enter only through the ledger"""
    code, out = _add(capsys, sample_setup, "--text", "made-up given text", line="docA/p1/l01")
    assert code == 0, out
    [record] = _records(real["path"])
    assert (record["line"], record["text"], record["text_from"]) == ("docA/p1/l01", "made-up given text", "given")


@pytest.mark.parametrize("case, extra, kw, message", [
    ("no words", ["--text-from", "old-test"], {"words": "no-such-words"}, "no owner's words"),
    ("unknown line", ["--text-from", "old-test"], {"line": "docU/p1/o9"},
     "docU/p1/o9: neither an old-test entry nor a catalogue line"),
    ("twice", ["--text-from", "old-test"], {}, "docU/p1/o1: a text source at 2026-01-08T12:00:00Z is recorded"),
    ("not in the old test", ["--text-from", "old-test"], {"line": "docA/p1/l01"},
     "docA/p1/l01: the old-test input does not hold this line"),
    ("bad moment", ["--text-from", "old-test"], {"at": "yesterday"}, "'yesterday': not a UTC moment"),
])
def test_a_text_source_record_is_refused_by_name(sample_setup, real, capsys, case, extra, kw, message):
    """test-sets: Owner changes enter only through the ledger"""
    if case == "twice":
        assert _add(capsys, sample_setup, *extra)[0] == 0
    before = real["path"].read_bytes() if real["path"].exists() else None
    code, out = _add(capsys, sample_setup, *extra, **kw)
    assert code == 2 and message in out, out
    assert (real["path"].read_bytes() if real["path"].exists() else None) == before


def test_a_text_source_record_is_a_release_door(sample_setup, real, tmp_path, monkeypatch, capsys):
    """release: No uncommitted code runs"""
    from ghtr import release
    from test_release import _dirty

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    config = tmp_path / "real.toml"
    config.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                      encoding="utf-8")
    code, out = _add(capsys, sample_setup, "--text-from", "old-test", config=config)
    assert code == 2 and f"ghtr: a text source record refused: not a release install ({dirty.stamp}" in out, out
    assert not real["path"].exists()
