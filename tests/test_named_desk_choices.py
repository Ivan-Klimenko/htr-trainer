"""The desk for named lines: saved choices applied by their stated meaning, the page's render check, the release door
(2026-12-02).

A choice is saved in the page's store as collection "choices", key "named/<line id>", fields {"question", "choice",
"on_cut"}. The catalogue build applies it by the stated meaning of the question's option and lists every choice it
applied (record["choices_applied"]) and every saved choice no rule can apply yet, by name
(record["choices_not_applied"]); a choice made on a cut no longer current is held as for cut fixes.
- "right" / "upside down" (turned line): the turn mark on the cut the choice was made on, with the same effect on the
  training set as a turn mark record;
- "not a line": the line leaves the sets by name, "the owner: not a line", counted;
- a candidate number ("which candidate"): the owner's flag on the asked line belongs to that candidate line;
- "none": no line matched; the flag stays where it is, listed;
- "my cut" (re-cut frozen test line): the line becomes an owner-fix line in the next test version; the registered
  version is never changed; the build's record asks for a new test version;
- "the old fixed picture": the question is closed, the line stays as the old test read it.
"""
import json

import pytest

from conftest import cut_id, layout_box
from test_named_desk import _catalogue, _desk, _run, real_mix  # noqa: F401  (the sample shaped like the real desk)


UPSIDE_DOWN = "turn marked upside down: the cutter's turn is wrong for this line, out until fixed"
NOT_A_LINE = "the owner: not a line"
NOW = "2026-01-08T12:00:00Z"
L04 = cut_id(layout_box("l04"))


def _choice(real_mix, label, question, choice, on_cut):
    return (f"named/{real_mix['ids'][label]}", NOW, {"question": question, "choice": choice, "on_cut": on_cut})


def _cut_of(real_mix, label):
    """corrected 2026-12-02: docV's layout is not the sample's common boxes; a line with no fix is on its first cut,
    the second half of its id"""
    return real_mix["ids"][label].split(":", 1)[1]


def _teacher_draw(sample_setup, real_mix):
    """corrected 2026-12-02: the fixture's teacher-test line (docW) needs a teacher draw before a test version is built"""
    records, line_id = sample_setup["records_root"], real_mix["ids"]["docW/p01/l03"]
    (records / "decisions" / "D0009.json").write_text(json.dumps({"id": "D0009", "decision": "made-up draw",
                                                                  "words": "made-up", "lines": [line_id]}))
    (records / "teacher_draw.json").write_text(json.dumps({"decision": "D0009", "lines": [line_id]}))


def _set(real_mix, cat):
    from datetime import datetime, timezone

    from ghtr import cards, trainset

    card = cards.load(real_mix["cfg"], "C0001")
    return trainset.build(real_mix["cfg"], cat, card.trainset, card.trainset_params(),
                          datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc))


def _applied(cat, label):
    return [x for x in cat.record["choices_applied"] if x["line"] == label]


@pytest.mark.parametrize("choice, trains", [("right", True), ("upside down", False)])
def test_a_turn_choice_is_the_turn_mark_on_the_cut_it_was_made_on(sample_setup, real_mix, tmp_path, choice, trains):
    """catalogue: Every piece of owner work is accounted for"""
    cat = _catalogue(sample_setup, real_mix, ("choices", [_choice(real_mix, "docA/p1/l04", "turned line", choice, L04)]),
                     tmp_path)
    [entry] = _applied(cat, "docA/p1/l04")
    assert (entry["choice"], entry["on_cut"]) == (choice, L04) and entry["means"].startswith("turn mark")
    ts = _set(real_mix, cat)
    assert ("docA/p1/l04" in {r["label"] for r in ts.rows}) is trains
    assert ts.plan["exclusions"].get(UPSIDE_DOWN, 0) == (0 if trains else 1)


def test_not_a_line_takes_the_line_out_by_name(sample_setup, real_mix, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docA/p1/l04", "turned line", "not a line", L04)]), tmp_path)
    assert _applied(cat, "docA/p1/l04")[0]["means"] == NOT_A_LINE
    ts = _set(real_mix, cat)
    assert "docA/p1/l04" not in {r["label"] for r in ts.rows} and ts.plan["exclusions"][NOT_A_LINE] == 1


def _flagged(sample_setup, real_mix):
    """The owner's old flag on the asked line docV/p1/l01 (the old line number)."""
    from conftest import add_saves

    add_saves(sample_setup["data_root"], real_mix["home"], "flags",
              [("read/docV/p1/l01", "2026-01-08T11:30:00Z", {"flag": "no text"})], "old_flag")


def test_a_candidate_number_moves_the_owners_flag_to_that_line(sample_setup, real_mix, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr.texts import flags

    _flagged(sample_setup, real_mix)
    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docV/p1/l01", "which candidate", "2", _cut_of(real_mix, "docV/p1/l01"))]), tmp_path)
    lines = {x["label"]: x for x in cat.lines.values()}
    assert "no text" in flags(lines["docV/p1/l02"]) and "no text" not in flags(lines["docV/p1/l01"])
    assert _applied(cat, "docV/p1/l01")[0]["matched"] == real_mix["ids"]["docV/p1/l02"]


def test_none_records_that_no_line_matched_and_leaves_the_flag_listed(sample_setup, real_mix, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr.texts import flags

    _flagged(sample_setup, real_mix)
    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docV/p1/l01", "which candidate", "none", _cut_of(real_mix, "docV/p1/l01"))]), tmp_path)
    [entry] = _applied(cat, "docV/p1/l01")
    assert entry["choice"] == "none" and "no line matched" in entry["means"]
    assert "no text" in flags({x["label"]: x for x in cat.lines.values()}["docV/p1/l01"])


def test_my_cut_makes_the_frozen_line_an_owner_fix_line_in_the_next_version_only(sample_setup, real_mix, tmp_path):
    """test-sets: Frozen versions; the newest is current

    docU/p1/o2 is frozen and re-cut by the owner. A version registered before the choice keeps it frozen; after "my
    cut" the build asks for a new test version, and the next version reads o2 on the owner's cut."""
    from datetime import datetime, timezone

    from ghtr import testset

    _teacher_draw(sample_setup, real_mix)
    tests_home = sample_setup["records_root"] / "tests"
    when = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    (tmp_path / "b").mkdir()                    # corrected 2026-12-02: the helper makes only the folder inside it
    before = _catalogue(sample_setup, real_mix, ("notes", [("named/x", NOW, {"note": "made-up"})]), tmp_path / "b")
    testset.register(tests_home, testset.build(real_mix["cfg"], before, when, tests_home))
    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docU/p1/o2", "re-cut frozen test line", "my cut", "frozen")]), tmp_path)
    assert _applied(cat, "docU/p1/o2")[0]["choice"] == "my cut"
    assert cat.record["asks_for_a_new_test_version"] == ["docU/p1/o2"]
    old = {r["label"]: r for r in testset.read_version(tests_home, "test_v1")[0]}
    assert old["docU/p1/o2"]["cut"] == "frozen"                                    # the registered version unchanged
    new = {r["label"]: r for r in testset.build(real_mix["cfg"], cat, when, tests_home).rows}
    assert new["docU/p1/o2"]["cut"] != "frozen" and new["docU/p1/o2"].get("picture_rule")


def test_the_old_fixed_picture_closes_the_question(sample_setup, real_mix, tmp_path):
    """test-sets: Frozen versions; the newest is current"""
    from datetime import datetime, timezone

    from ghtr import testset

    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docU/p1/o2", "re-cut frozen test line", "the old fixed picture", "frozen")]), tmp_path)
    _teacher_draw(sample_setup, real_mix)
    assert _applied(cat, "docU/p1/o2")[0]["means"].startswith("closed")
    version = testset.build(real_mix["cfg"], cat, datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc),
                            sample_setup["records_root"] / "tests")
    assert {r["label"]: r for r in version.rows}["docU/p1/o2"]["cut"] == "frozen"
    assert not [x for x in version.record["for_the_owner"] if x["label"] == "docU/p1/o2"]


def test_a_choice_no_rule_can_apply_is_listed_by_name(sample_setup, real_mix, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docV/p1/l01", "which candidate", "7", _cut_of(real_mix, "docV/p1/l01"))]), tmp_path)
    [entry] = [x for x in cat.record["choices_not_applied"] if x["line"] == "docV/p1/l01"]
    assert entry["why"] == "no rule for choice '7' of the question 'which candidate'"


def test_a_choice_made_on_a_cut_no_longer_current_is_held(sample_setup, real_mix, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    line_id = real_mix["ids"]["docA/p1/l04"]
    cat = _catalogue(sample_setup, real_mix, ("choices", [
        _choice(real_mix, "docA/p1/l04", "turned line", "right", "k000000000000")]), tmp_path)
    [entry] = [x for x in cat.accounting["choice"]["not_applied"] if x["key"] == f"named/{line_id}"]
    assert entry["why"] == f"held: saved on cut k000000000000, the line is now on cut {L04}"
    assert not _applied(cat, "docA/p1/l04")


# --- the page in the headless browser -------------------------------------------------------------------------------

def _built(sample_setup, real_mix, capsys):
    assert _run(capsys, "desk", "named", "build", "--lines", str(real_mix["lines"]), "--name", "n1",
                "--config", str(sample_setup["config"]))[0] == 0
    return _desk(sample_setup)


def test_the_named_page_renders_every_card_with_its_picture_and_box(sample_setup, real_mix, capsys):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    folder, record = _built(sample_setup, real_mix, capsys)
    result = desk.render(folder)
    assert sorted(result["rendered"]) == sorted(record["cards"]) and result["problems"] == []
    some = sorted(record["cards"])[0]
    (folder / record["cards"][some]["picture"]).unlink()                          # known-bad: a picture missing
    assert f"{some}: no picture" in desk.render(folder)["problems"]


def test_the_named_page_saves_one_record_of_each_kind_into_its_store(sample_setup, real_mix, capsys):
    """desk: Every owner write is logged before it is current"""
    from ghtr import desk

    folder, record = _built(sample_setup, real_mix, capsys)
    events = desk.save_trace(folder)
    assert {e["collection"] for e in events} == {"cuts", "answers", "choices", "notes"}
    assert all(e["key"].startswith("named/") for e in events)
    assert all(e["write"] == "record" for e in events)                            # one record per save, one store


# --- the release door ----------------------------------------------------------------------------------------------

def test_desk_named_build_is_a_release_door(sample_setup, real_mix, tmp_path, monkeypatch, capsys):
    """release: No uncommitted code runs"""
    from ghtr import release
    from test_release import _dirty

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    config = tmp_path / "real.toml"
    config.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                      encoding="utf-8")
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(real_mix["lines"]), "--name", "n1",
                     "--config", str(config))
    assert code == 2 and f"ghtr: building a named desk refused: not a release install ({dirty.stamp}" in out, out
    assert not (sample_setup["output_root"] / "desk-named" / "n1").exists()
