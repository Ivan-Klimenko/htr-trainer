"""The teacher draw restated by a command, by line id (2026-12-02; tests first).

The imported draw file names its lines by the old test's stems ("teacher__<doc>__<page>__<line>") and points at the
split import's roles record (IMP-test_version), which holds no lines; the draw check (the draw's lines must equal its
decision's) rightly stops every test build. The check is kept as it is. The command
`ghtr records teacher-draw restate --decision ID --owner-words NAME [--source TEXT]` resolves each stem to its line:
the old-test input's entry for the stem gives the label, the latest catalogue build gives the line id. It writes a new
decision record ID with "lines" = those ids and "from_stems" = the stems, resting on the owner's words (and the source
text given), by "the working session, under the owner's words"; then a new teacher_draw.json pointing at ID with the
same ids. The old draw file is kept beside it as teacher_draw.<old decision>.json; the build reads only
teacher_draw.json. It is written once (a second restate, or an ID that exists, is refused by name), through a release
door, and refuses a missing draw file, a draw with no lines, a stem that does not resolve (by name), or missing owner's
words; a refusal writes nothing. The normal shape (a decision holding line ids) stays covered by tests/test_testset.py
(test_teacher_block_rule, test_known_bad_draw_file_disagrees_with_its_decision).
"""
import json
from datetime import datetime, timezone

import pytest

from conftest import stamp_for, sync_exports
from test_testset import EXPORTS, _make_draw, _plant_teacher_document, _version

RESTATE = pytest.mark.xfail(strict=True, reason="tests-first: the teacher draw restated by a command (2026-12-02)")
WORDS = "w-draw"
SOURCE = "a made-up rule: the teacher part stays ten rows; the old test's own draw as the evidence of which ten"


def _stem(label):
    doc, page, line = label.split("/")
    return f"teacher__{doc}__{page}__{line}"


@pytest.fixture
def real(sample_setup):
    """The real records' shape, on the sample: docR (a teacher-test document of 12 lines) with its teacher lines in a
    registered old-test input (teacher stems); a catalogue build by the command; a draw of 10 written by stems,
    pointing at the import's roles record (which holds no lines). -> dict(home, ids (the drawn lines), stems)."""
    from ghtr import oldtest
    from ghtr.cli import main

    data, records = sample_setup["data_root"], sample_setup["records_root"]
    home = sync_exports(data, records / "ledger", EXPORTS)
    _plant_teacher_document(sample_setup, home)
    ids = _make_draw(sample_setup, home)                                  # the drawn lines, by id (D0003)
    rows = [{"stem": _stem(f"docR/p1/l{i:02d}"), "doc": "docR", "set": "main", "text": f"made-up teacher line {i}",
             "cut": "owner fix 2026-01-07"} for i in range(1, 13)]
    folder = data / oldtest.INPUT
    (folder / oldtest.CROPS).mkdir(parents=True)
    oldtest.write_input(folder, oldtest.build_input(rows, folder / oldtest.CROPS,
                                                    {r["stem"]: f"teacher|{r['stem']}" for r in rows}, {},
                                                    page_names=["docR/p1.png"]), source="made-up old test")
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", f'[inputs]\n"{oldtest.INPUT}" = ["read", "list"]\n'),
                                      encoding="utf-8")
    stamp = stamp_for(home, data / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", str(sample_setup["config"])]) == 0
    [run] = list((sample_setup["output_root"] / "catalogue").iterdir())
    built = json.loads((run / "build.json").read_text(encoding="utf-8"))
    assert built["old_test"]["placed"] == 12                              # the plant holds: every stem is a line
    label_of = {x["id"]: x["label"] for x in (json.loads(t) for t in
                                              (run / "catalogue.jsonl").read_text(encoding="utf-8").splitlines())}
    stems = [_stem(label_of[i]) for i in ids]
    (records / "decisions" / "IMP-test_version.json").write_text(json.dumps(
        {"id": "IMP-test_version", "decision": "roles imported from the old project's test_version",
         "words": "each document of this record is test (old record test_v0.jsonl)", "by": "the import, not the owner",
         "pending": False, "approved": {"words": "made-up words: approve the lists", "via": "test"}}), encoding="utf-8")
    (records / "teacher_draw.json").write_text(json.dumps({"decision": "IMP-test_version", "lines": stems}),
                                               encoding="utf-8")
    (records / "owner_words").mkdir(exist_ok=True)
    (records / "owner_words" / f"{WORDS}.txt").write_text("made-up words of the owner: the teacher part stays ten\n",
                                                          encoding="utf-8")
    return {"home": home, "ids": ids, "stems": stems, "tests_home": records / "tests"}


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


def _restate(capsys, sample_setup, decision, words=WORDS, config=None):
    return _run(capsys, "records", "teacher-draw", "restate", "--decision", decision, "--owner-words", words,
                "--source", SOURCE, "--config", str(config or sample_setup["config"]))


@RESTATE
def test_a_restated_draw_is_by_line_id_and_its_lines_are_placed(sample_setup, real, capsys):
    """test-sets: The fixed teacher draw is a records file"""
    from ghtr import testset

    records = sample_setup["records_root"]
    old = (records / "teacher_draw.json").read_bytes()
    with pytest.raises(testset.TestSetError, match="the teacher draw file disagrees with its decision IMP-test_version"):
        _version(sample_setup, real["home"], real["tests_home"])            # the check is kept: the real shape stops
    code, out = _restate(capsys, sample_setup, "D0301")
    assert code == 0, out
    decision = json.loads((records / "decisions" / "D0301.json").read_text(encoding="utf-8"))
    assert decision["id"] == "D0301" and decision["lines"] == real["ids"] and decision["from_stems"] == real["stems"]
    assert decision["rests_on"] == f"owner_words:{WORDS}" and decision["source"] == SOURCE
    assert decision["by"] == "the working session, under the owner's words"
    assert decision["restates"] == "IMP-test_version"
    draw = json.loads((records / "teacher_draw.json").read_text(encoding="utf-8"))
    assert (draw["decision"], draw["lines"]) == ("D0301", real["ids"])
    assert (records / "teacher_draw.IMP-test_version.json").read_bytes() == old     # the old file kept beside it
    version = _version(sample_setup, real["home"], real["tests_home"])
    assert version.record["teacher_draw"] == real["ids"] and version.record["teacher_draw_missing"] == []
    headline = {r["id"] for r in version.lines if r["set"] == "headline"}
    assert set(real["ids"]) <= headline                                  # placed, not left out as "teacher block"
    block = [x for x in version.record["left_out"] if x["state"] == "teacher block"]
    assert len(block) == 2 and not {x["id"] for x in block} & set(real["ids"])


@RESTATE
@pytest.mark.parametrize("case, message", [
    ("twice", "the teacher draw is already restated by D0301"),
    ("existing id", "D0003: a decision record exists"),
    ("no draw", "no teacher draw file to restate"),
    ("no lines", "the teacher draw file has no lines"),
    ("unknown stem", "teacher__docR__p1__l99: not an entry of the old-test input"),
    ("no words", "no owner's words"),
])
def test_a_restate_is_refused_by_name(sample_setup, real, capsys, case, message):
    """test-sets: The fixed teacher draw is a records file"""
    records = sample_setup["records_root"]
    path = records / "teacher_draw.json"
    if case == "twice":
        assert _restate(capsys, sample_setup, "D0301")[0] == 0
    if case == "no draw":
        path.unlink()
    if case == "no lines":
        path.write_text(json.dumps({"decision": "IMP-test_version", "lines": []}), encoding="utf-8")
    if case == "unknown stem":
        path.write_text(json.dumps({"decision": "IMP-test_version",
                                    "lines": real["stems"][:9] + ["teacher__docR__p1__l99"]}), encoding="utf-8")
    before = sorted(p.name for p in records.iterdir()), path.read_bytes() if path.exists() else None
    decisions = sorted(p.name for p in (records / "decisions").iterdir())
    decision = {"twice": "D0302", "existing id": "D0003"}.get(case, "D0301")
    code, out = _restate(capsys, sample_setup, decision, words="no-such-words" if case == "no words" else WORDS)
    assert code == 2 and message in out, out
    assert (sorted(p.name for p in records.iterdir()), path.read_bytes() if path.exists() else None) == before
    assert sorted(p.name for p in (records / "decisions").iterdir()) == decisions


@RESTATE
def test_a_restate_is_a_release_door(sample_setup, real, tmp_path, monkeypatch, capsys):
    """release: No uncommitted code runs"""
    from ghtr import release
    from test_release import _dirty

    before = (sample_setup["records_root"] / "teacher_draw.json").read_bytes()
    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    config = tmp_path / "real.toml"
    config.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                      encoding="utf-8")
    code, out = _restate(capsys, sample_setup, "D0301", config=config)
    assert code == 2 and f"ghtr: a teacher draw restatement refused: not a release install ({dirty.stamp}" in out, out
    assert (sample_setup["records_root"] / "teacher_draw.json").read_bytes() == before
    assert not (sample_setup["records_root"] / "decisions" / "D0301.json").exists()
