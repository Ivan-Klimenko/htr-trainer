"""test-sets: Built from the catalogue, never from the desk; Sets inside a version; No line leaves a test silently;
Frozen versions; the newest is current; Owner changes enter only through the ledger; The teacher block outside the draw.

`testset.build(cfg, catalogue, now, home)` makes a version from a catalogue build (never from the desk); `home` is the
test registry's folder under the records root (<records root>/tests). A version holds, per line in a set: id, label,
doc, set (headline, old-style, foreign), text, cut, script, picture (the crop of the page by the current cut, the picture
the text was checked on) and its sha256; and the version record: sets, left-out lines with state and reason, the fixed
teacher draw, the catalogue's ledger head and stamp. `testset.register(home, version)` writes it once as
<home>/<name>/ and adds it to <home>/registry.json, where the newest is current and every earlier one previous.
`testset.check_registry(home)` re-hashes every registered version; `testset.check_pictures(cfg, home, name)` re-makes
every picture from its page and cut. The sealed page test and the validation / development sets come with the jobs and
the training set.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, cut_id, layout_box, stamp_for, sync_exports
NOW = datetime(2026, 1, 7, 10, 30, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json")
DOCT = "docT/p1/l01"


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


def _catalogue(sample_setup, home):
    from ghtr import catalogue

    stamp = stamp_for(home, home.parent, NOW - timedelta(minutes=30))
    return catalogue.build(_cfg(sample_setup), home, stamp, NOW)


@pytest.fixture
def ledger_home(sample_setup, tmp_path):
    return sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)


@pytest.fixture
def tests_home(sample_setup):
    return sample_setup["records_root"] / "tests"


def _version(sample_setup, ledger_home, tests_home, register=True):
    from ghtr import testset

    v = testset.build(_cfg(sample_setup), _catalogue(sample_setup, ledger_home), NOW, tests_home,
                      picture_kind="T/1")  # corrected 2026-12-02: a version made in T/1 on purpose (the build's default is now T/2)
    if register:
        testset.register(tests_home, v)
    return v


def _rows(version, set_name):
    return [r for r in version.lines if r["set"] == set_name]


def _plant(sample_setup, ledger_home, collection, fields, name, key=f"testread/{DOCT}", at="2026-01-07T09:20:00Z"):
    add_saves(sample_setup["data_root"], ledger_home, collection, [(key, at, fields)], name)


# --- Built from the catalogue ---------------------------------------------------------------------------------------

def test_test_text_and_picture_from_catalogue(sample_setup, ledger_home, tests_home):
    """test-sets: Built from the catalogue, never from the desk"""
    from ghtr.cuts import crop

    v = _version(sample_setup, ledger_home, tests_home)
    [row] = _rows(v, "headline")
    assert (row["label"], row["text"], row["cut"]) == (DOCT, "საცდელი სტრიქონი", cut_id(layout_box("l01")))
    page = (sample_setup["data_root"] / "pages" / "docT" / "p1.png").read_bytes()
    picture = (tests_home / v.name / row["picture"]).read_bytes()
    assert picture == crop(page, layout_box("l01"))


def test_known_bad_turned_picture_fails_the_picture_check(sample_setup, ledger_home, tests_home):
    """test-sets: Built from the catalogue, never from the desk
    Known-bad: a line whose stored picture is turned, while the owner checked the upright one"""
    import io

    from PIL import Image

    from ghtr import testset

    v = _version(sample_setup, ledger_home, tests_home)
    [row] = _rows(v, "headline")
    path = tests_home / v.name / row["picture"]
    turned = io.BytesIO()
    Image.open(path).rotate(180).save(turned, format="PNG")
    path.chmod(0o644)
    path.write_bytes(turned.getvalue())
    with pytest.raises(testset.TestSetError, match=f"{DOCT}: the picture is not the crop of its cut"):
        testset.check_pictures(_cfg(sample_setup), tests_home, v.name)


# --- Sets -----------------------------------------------------------------------------------------------------------

def test_version_sets(sample_setup, ledger_home, tests_home):
    """test-sets: Sets inside a version"""
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    assert v.record["sets"] == {"headline": 1, "old-style": 0, "foreign": 0}


def test_foreign_line_goes_to_the_foreign_set(sample_setup, ledger_home, tests_home):
    """test-sets: Sets inside a version"""
    _plant(sample_setup, ledger_home, "answers", {"text": "Привет, мой друг", "cut": cut_id(layout_box("l01"))}, "ru")
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    assert [(r["label"], r["script"]) for r in _rows(v, "foreign")] == [(DOCT, "Cyrillic")]
    assert _rows(v, "headline") == []


def test_old_style_line_is_kept_apart(sample_setup, ledger_home, tests_home):
    """test-sets: Sets inside a version"""
    _plant(sample_setup, ledger_home, "flags", {"flag": "old style"}, "old")
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    assert [(r["label"], r["text"]) for r in _rows(v, "old-style")] == [(DOCT, "საცდელი სტრიქონი")]


def test_known_bad_old_style_line_with_text_on_an_earlier_cut(sample_setup, ledger_home, tests_home):
    """test-sets: Sets inside a version
    Known-bad: an old-style line with text saved on an earlier cut"""
    from ghtr.cuts import crop

    _plant(sample_setup, ledger_home, "flags", {"flag": "old style"}, "old")
    _plant(sample_setup, ledger_home, "cuts", {"box": [20, 24, 620, 74]}, "recut", key=f"cutfix/{DOCT}",
           at="2026-01-07T09:25:00Z")
    v = _version(sample_setup, ledger_home, tests_home)
    [row] = _rows(v, "old-style")
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the cut the text was typed on (the layout's)
    assert (row["text"], row["cut"]) == ("საცდელი სტრიქონი", cut_id([20, 24, 620, 74]))
    assert row["note"] == "text and picture of the cut the owner checked"
    page = (sample_setup["data_root"] / "pages" / "docT" / "p1.png").read_bytes()
    # corrected 2026-12-02: the owner: 'if I fix a boxes, I control consistency with the labels by myself. If it don't need to be updated - I'll keep them untouched'; before: the crop of the layout's cut
    assert (tests_home / v.name / row["picture"]).read_bytes() == crop(page, [20, 24, 620, 74])
    assert v.record["left_out"] == []                                  # nothing asks the owner to check it


# --- Nothing leaves silently ----------------------------------------------------------------------------------------

def test_every_left_out_line_has_reason(sample_setup, tmp_path, tests_home):
    """test-sets: No line leaves a test silently"""
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS[:2])   # docT's answer is in export_3
    v = _version(sample_setup, home, tests_home, register=False)
    [left] = v.record["left_out"]
    assert (left["label"], left["state"]) == (DOCT, "unanswered") and left["reason"].endswith(".")


def test_known_bad_left_out_line_without_reason(sample_setup, tmp_path, tests_home):
    """test-sets: No line leaves a test silently
    Known-bad: a line with no state"""
    from ghtr import testset

    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS[:2])
    cat = _catalogue(sample_setup, home)
    for line in cat.lines.values():
        if line["role"] == "test":
            line["reason"] = None
    with pytest.raises(testset.TestSetError, match=f"{DOCT}: left out without a reason"):
        testset.build(_cfg(sample_setup), cat, NOW, tests_home)


def test_known_bad_headline_shrinks_without_reason(sample_setup, ledger_home, tests_home):
    """test-sets: No line leaves a test silently"""
    from ghtr import testset

    _version(sample_setup, ledger_home, tests_home)
    (sample_setup["data_root"] / "pages" / "docT" / "p1.png").unlink()
    with pytest.raises(testset.TestSetError, match=f"{DOCT} left the headline without a reason"):
        _version(sample_setup, ledger_home, tests_home)


def test_exclusion_needs_record(sample_setup, ledger_home, tests_home):
    """test-sets: Owner changes enter only through the ledger"""
    from ghtr import testset

    assert "exclude" not in testset.build.__code__.co_varnames[:testset.build.__code__.co_argcount]
    _plant(sample_setup, ledger_home, "flags", {"flag": "exclude"}, "excl")
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    assert [(x["label"], x["state"]) for x in v.record["left_out"]] == [(DOCT, "excluded")]


# --- Frozen versions, the newest current ----------------------------------------------------------------------------

def test_versions_frozen(sample_setup, ledger_home, tests_home):
    """test-sets: Frozen versions; the newest is current
    Known-bad: a registered file edited"""
    from ghtr import testset

    v1 = _version(sample_setup, ledger_home, tests_home)
    assert v1.name == "test_v1"
    testset.check_registry(tests_home)
    lines = tests_home / "test_v1" / "lines.jsonl"
    lines.chmod(0o644)
    lines.write_text(lines.read_text(encoding="utf-8").replace("საცდელი", "სადცელი"), encoding="utf-8")
    with pytest.raises(testset.TestSetError, match="test_v1: lines.jsonl differs from the registry"):
        testset.check_registry(tests_home)


def test_newest_is_current(sample_setup, ledger_home, tests_home):
    """test-sets: Frozen versions; the newest is current
    Known-bad: a registry where an older version is current"""
    from ghtr import testset

    _version(sample_setup, ledger_home, tests_home)
    _version(sample_setup, ledger_home, tests_home)
    entries = testset.check_registry(tests_home)
    assert [(e["name"], e["status"]) for e in entries] == [("test_v1", "previous"), ("test_v2", "current")]
    assert testset.current(tests_home) == "test_v2"
    registry = tests_home / "registry.json"
    data = json.loads(registry.read_text(encoding="utf-8"))
    data["versions"][0]["status"], data["versions"][1]["status"] = "current", "previous"
    registry.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(testset.TestSetError, match="test_v1 is marked current, but test_v2 is newer"):
        testset.check_registry(tests_home)


def test_newer_owner_text_makes_a_version_stale(sample_setup, ledger_home, tests_home):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    v1 = _version(sample_setup, ledger_home, tests_home)
    assert testset.stale(tests_home, v1.name, _catalogue(sample_setup, ledger_home)) == []
    _plant(sample_setup, ledger_home, "answers", {"text": "საცდელი სტრიქონი!", "cut": cut_id(layout_box("l01"))}, "new")
    assert testset.stale(tests_home, v1.name, _catalogue(sample_setup, ledger_home)) == [DOCT]


# --- The teacher block outside the draw -----------------------------------------------------------------------------

def _plant_teacher_document(sample_setup, ledger_home, n=12, answered=None):
    """docR: a teacher-test document of n lines with the teacher's texts on the first `answered` (default all)."""
    from ghtr.render import render

    data, records = sample_setup["data_root"], sample_setup["records_root"]
    boxes = [layout_box(f"l{i:02d}") for i in range(1, n + 1)]
    (data / "pages" / "docR").mkdir()
    (data / "pages" / "docR" / "p1.png").write_bytes(render({
        "renderer": "ghtr.render/1", "kind": "page", "size": [640, 40 + 60 * n], "paper": [236, 240, 232],
        "ink": [70, 70, 70], "boxes": boxes}))
    (data / "layout" / "docR").mkdir()
    (data / "layout" / "docR" / "p1.json").write_text(json.dumps(
        {"cutter": "sample-cutter/1", "lines": {f"l{i:02d}": b for i, b in enumerate(boxes, 1)}}), encoding="utf-8")
    (records / "decisions" / "D0002.json").write_text('{"id": "D0002", "decision": "docR is the teacher block"}',
                                                     encoding="utf-8")
    with (records / "split.toml").open("a", encoding="utf-8") as f:
        f.write('\n[documents.docR]\nrole = "teacher test"\nsource = "decision:D0002"\n')
    add_saves(data, ledger_home, "answers", [
        (f"testread/docR/p1/l{i:02d}", f"2026-01-07T09:{i:02d}:30Z",
         {"text": f"მასწავლებლის სტრიქონი {i}", "cut": cut_id(b)})
        for i, b in enumerate(boxes[:answered or n], 1)], "teacher")


def _make_draw(sample_setup, ledger_home):
    from ghtr import testset

    return testset.make_teacher_draw(_cfg(sample_setup), _catalogue(sample_setup, ledger_home), "D0003",
                                     "made-up words for the sample: draw the teacher's ten lines")


def test_teacher_block_rule(sample_setup, ledger_home, tests_home):
    """test-sets: The teacher block outside the draw"""
    _plant_teacher_document(sample_setup, ledger_home)
    draw = _make_draw(sample_setup, ledger_home)
    records = sample_setup["records_root"]
    assert json.loads((records / "teacher_draw.json").read_text(encoding="utf-8")) == {"decision": "D0003",
                                                                                         "lines": draw}
    assert json.loads((records / "decisions" / "D0003.json").read_text(encoding="utf-8"))["lines"] == draw
    v1 = _version(sample_setup, ledger_home, tests_home)
    assert v1.record["teacher_draw"] == draw and len(draw) == 10
    assert len(_rows(v1, "headline")) == 11                            # docT's line and the 10 drawn
    block = [x for x in v1.record["left_out"] if x["state"] == "teacher block"]
    assert len(block) == 2 and all(x["reason"].endswith(".") for x in block)
    assert _version(sample_setup, ledger_home, tests_home).record["teacher_draw"] == draw


def test_known_bad_teacher_lines_without_a_draw(sample_setup, ledger_home, tests_home):
    """test-sets: The fixed teacher draw is a records file
    Known-bad: teacher lines and no draw"""
    from ghtr import testset

    _plant_teacher_document(sample_setup, ledger_home)
    with pytest.raises(testset.TestSetError, match="no teacher draw"):
        _version(sample_setup, ledger_home, tests_home)


def test_known_bad_draw_file_disagrees_with_its_decision(sample_setup, ledger_home, tests_home):
    """test-sets: The fixed teacher draw is a records file"""
    from ghtr import testset

    _plant_teacher_document(sample_setup, ledger_home)
    draw = _make_draw(sample_setup, ledger_home)
    path = sample_setup["records_root"] / "teacher_draw.json"
    others = [line_id for line_id in _catalogue(sample_setup, ledger_home).lines if line_id not in draw
              and "docR" in _catalogue(sample_setup, ledger_home).lines[line_id]["doc"]]
    path.write_text(json.dumps({"decision": "D0003", "lines": draw[:9] + others[:1]}), encoding="utf-8")
    with pytest.raises(testset.TestSetError, match="the teacher draw file disagrees with its decision D0003"):
        _version(sample_setup, ledger_home, tests_home)


def test_known_bad_draw_line_that_no_longer_exists(sample_setup, ledger_home, tests_home):
    """test-sets: The fixed teacher draw is a records file"""
    _plant_teacher_document(sample_setup, ledger_home)
    draw = _make_draw(sample_setup, ledger_home)
    layout = sample_setup["data_root"] / "layout" / "docR" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    gone = [name for name, box in data["lines"].items() if draw[0].endswith(cut_id(box))][0]
    del data["lines"][gone]
    layout.write_text(json.dumps(data), encoding="utf-8")
    v = _version(sample_setup, ledger_home, tests_home)
    assert v.record["teacher_draw_missing"] == [{"id": draw[0], "reason": "the line is no longer in the catalogue"}]
    assert len(_rows(v, "headline")) == 10                             # docT's line and 9 drawn, none replaced


def test_draw_is_made_among_lines_in_test(sample_setup, ledger_home, tests_home):
    """test-sets: The fixed teacher draw is a records file"""
    _plant_teacher_document(sample_setup, ledger_home, n=12, answered=8)
    draw = _make_draw(sample_setup, ledger_home)
    decision = json.loads((sample_setup["records_root"] / "decisions" / "D0003.json").read_text(encoding="utf-8"))
    assert len(draw) == 8
    assert decision["note"] == "only 8 teacher-test lines were in test when the draw was made; all 8 are drawn"
    v = _version(sample_setup, ledger_home, tests_home)
    assert len(_rows(v, "headline")) == 9


# --- A crash between the version folder and the registry ------------------------------------------------------------

def test_unregistered_version_folder_is_listed_and_completed(sample_setup, ledger_home, tests_home, monkeypatch):
    """test-sets: Frozen versions; the newest is current
    Known-bad: a crash between the version folder and the registry"""
    from ghtr import testset

    def die(*args, **kwargs):
        raise OSError("planted: the registry write dies after the version folder is in place")

    v = testset.build(_cfg(sample_setup), _catalogue(sample_setup, ledger_home), NOW, tests_home)
    monkeypatch.setattr(testset, "write_registry", die)
    with pytest.raises(OSError, match="planted"):
        testset.register(tests_home, v)
    monkeypatch.undo()
    assert testset.unregistered(tests_home) == ["test_v1"]
    with pytest.raises(testset.TestSetError, match=r"test_v1 is a version folder not in the registry: "
                                                    r"complete it with `ghtr testset complete test_v1`"):
        testset.check_registry(tests_home)
    testset.complete(tests_home, "test_v1")
    assert [(e["name"], e["status"]) for e in testset.check_registry(tests_home)] == [("test_v1", "current")]


def test_known_bad_completing_a_changed_folder(sample_setup, ledger_home, tests_home, monkeypatch):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import testset

    v = testset.build(_cfg(sample_setup), _catalogue(sample_setup, ledger_home), NOW, tests_home)
    monkeypatch.setattr(testset, "write_registry", lambda *a, **k: (_ for _ in ()).throw(OSError("planted")))
    with pytest.raises(OSError):
        testset.register(tests_home, v)
    monkeypatch.undo()
    lines = tests_home / "test_v1" / "lines.jsonl"
    lines.chmod(0o644)
    lines.write_text(lines.read_text(encoding="utf-8").replace("საცდელი", "სადცელი"), encoding="utf-8")
    with pytest.raises(testset.TestSetError, match="test_v1: lines.jsonl does not match its version record"):
        testset.complete(tests_home, "test_v1")


# --- The tag decides, never the letters alone -----------------------------------------------------------------------

@pytest.mark.parametrize("text, set_name, script", [
    ("1892 - 1893", "headline", "none"),
    ("Hello my friend", "foreign", "Latin"),
    ("Привет, мой друг", "foreign", "Cyrillic"),
    ("ტფილისი, улица Головинская", "foreign", "mixed"),
    ("20 VIII 1892 წ.", "headline", "Georgian"),
])
def test_set_follows_the_text_script(sample_setup, ledger_home, tests_home, text, set_name, script):
    """test-sets: Sets inside a version"""
    _plant(sample_setup, ledger_home, "answers", {"text": text, "cut": cut_id(layout_box("l01"))}, "script")
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    [row] = v.lines
    assert (row["set"], row["script"]) == (set_name, script)


def test_document_tag_decides_the_set(sample_setup, ledger_home, tests_home):
    """test-sets: Sets inside a version"""
    records = sample_setup["records_root"]
    (records / "decisions" / "D0004.json").write_text('{"id": "D0004", "decision": "docT is a Russian document"}',
                                                      encoding="utf-8")
    (records / "document_tags.toml").write_text('[documents.docT]\nscript = "Cyrillic"\nsource = "decision:D0004"\n',
                                               encoding="utf-8")
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    [row] = v.lines
    assert (row["set"], row["script"]) == ("foreign", "Georgian")
    assert row["why"] == "document tagged Cyrillic (decision:D0004)"


# --- Command --------------------------------------------------------------------------------------------------------

def test_cli_testset_build_and_check(sample_setup, capsys):
    """test-sets: Frozen versions; the newest is current"""
    from ghtr.cli import main

    cfg = str(sample_setup["config"])
    for name in EXPORTS:
        assert main(["ledger", "sync", name, "--config", cfg]) == 0
    stamp_for(sample_setup["records_root"] / "ledger", sample_setup["data_root"] / "desk_stamp",
              datetime.now(timezone.utc))
    capsys.readouterr()
    assert main(["testset", "build", "--stamp", "stamp.json", "--config", cfg]) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == (
        "testset test_v1: headline 1, old-style 0, foreign 0, left out 0 (current)")
    assert main(["testset", "check", "--config", cfg]) == 0
    assert capsys.readouterr().out.strip() == "testset registry: 1 version, current test_v1, all files and pictures match"



def test_old_georgian_line_goes_to_the_foreign_set(sample_setup, ledger_home, tests_home):
    """test-sets: Sets inside a version"""
    _plant(sample_setup, ledger_home, "answers", {"text": "ⴂⴀⴋⴀⴐⴟⴍⴁⴀ", "cut": cut_id(layout_box("l01"))}, "nusk")
    v = _version(sample_setup, ledger_home, tests_home, register=False)
    assert [(r["set"], r["script"]) for r in v.lines] == [("foreign", "old Georgian")]
