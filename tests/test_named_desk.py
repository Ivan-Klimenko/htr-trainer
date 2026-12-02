"""The desk for named lines (2026-12-02; docs/sketch_named_line_desk.md).

`ghtr desk named build --lines FILE --name NAME` writes <output root>/desk-named/<NAME>/ (index.html, desk.js,
desk.json, pictures/) from the records and the latest catalogue build alone; it never publishes. FILE is JSON:
{"cards": [{"line": <line id>, "card": "cut fix" | "choice", "reason": <words>, "question": <a named question>,
"candidates": [<line ids>]}]}. A line is named by its whole registry id ("<page sha256>:<cut id of its first
outline>", or "<page sha256>:<label>" for an old-test line without a layout); a save's key is "named/<line id>", which
names the line, never a cut; the cut a save was made on rides in its fields (`cut` for a text, `on_cut` for a cut fix or
a choice), so a save made before a re-cut is held and asked again. A choice card asks a named question in plain words
with named options, each option's meaning stated in desk.json; a cut fix is one option's consequence. Every card says
in one plain line what happens when the owner saves. Each card's picture is a crop of the line with page around it,
downsized for a screen, never the whole page; the folder holds nothing a card does not show, and a build over the
budget (bytes, picture bytes, files) is refused. The page keeps its saves in one small store, one record per save;
desk.json names its collections.
"""
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, cut_id, layout_box, stamp_for

SCREEN = 1600                           # a card's picture is at most this many pixels on each side


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


@pytest.fixture
def real_mix(sample_setup, tmp_path):
    """The sample shaped like the first real desk: two lines for a cut fix (docA/p1/l01, docB/p1/l01), a flagged
    validation line with candidates (docV/p1/l01: docV's two lines), a re-cut frozen test line (docU o2, a cut fix on
    a frozen line), a line the cutter turned (docA/p1/l04) and a frozen teacher line named "<page>:<label>" (docW).
    The ledger is the records root's own; a catalogue build is made by the command."""
    from ghtr import catalogue as cat_module
    from ghtr.cli import main
    from test_card_a_records import _turned_by_the_cutter
    from test_old_key_routing import _teacher_entry

    cfg, home = _teacher_entry(sample_setup, tmp_path)
    add_saves(sample_setup["data_root"], home, "cuts",
              [("cutfix/docU/p1/o2", "2026-01-08T11:00:00Z", {"box": [10, 80, 500, 120]})], "u_recut")
    _turned_by_the_cutter(sample_setup, ["docA/p1/l04"])
    data, records = sample_setup["data_root"], sample_setup["records_root"]
    # corrected 2026-12-02: docW's plain grey page looked like docA's to the near-copy screen of a training set
    # built from this fixture; a page of its own content (the frozen line has no box: the page is never cropped)
    from ghtr.render import render

    (data / "pages" / "docW" / "p01.png").write_bytes(render({
        "renderer": "ghtr.render/1", "kind": "page", "size": [640, 300], "paper": [230, 240, 236], "ink": [40, 40, 90],
        "boxes": [[30, 40, 600, 80], [30, 120, 400, 160], [200, 200, 620, 250]]}))
    shutil.copytree(home, records / "ledger")
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", str(sample_setup["config"])]) == 0
    [run] = list((sample_setup["output_root"] / "catalogue").iterdir())
    built = cat_module.read_build(run)
    ids = {x["label"]: x["id"] for x in built.lines.values()}
    assert ids["docW/p01/l03"].endswith(":docW/p01/l03")                         # the plant holds: both id forms
    assert ids["docA/p1/l01"].endswith(":" + cut_id(layout_box("l01")))
    assert built.lines[ids["docU/p1/o2"]].get("frozen_but_recut")
    assert built.lines[ids["docA/p1/l04"]]["turned"] == 180
    cards = [{"line": ids["docA/p1/l01"], "card": "cut fix", "reason": "made-up: the box misses the last word"},
             {"line": ids["docB/p1/l01"], "card": "cut fix", "reason": "made-up: the box takes the next line"},
             {"line": ids["docV/p1/l01"], "card": "choice", "question": "which candidate",
              "candidates": [ids["docV/p1/l01"], ids["docV/p1/l02"]],
              "reason": "made-up: the old line number maps to no new line one to one"},
             {"line": ids["docU/p1/o2"], "card": "choice", "question": "re-cut frozen test line",
              "reason": "made-up: you re-cut a line the old test read as a fixed picture"},
             {"line": ids["docA/p1/l04"], "card": "choice", "question": "turned line",
              "reason": "made-up: the cutter turned this line upside down"},
             {"line": ids["docW/p01/l03"], "card": "cut fix", "reason": "made-up: a frozen teacher line"}]
    lines = tmp_path / "named_lines.json"
    lines.write_text(json.dumps({"cards": cards}), encoding="utf-8")
    return {"cfg": cfg, "home": home, "ids": ids, "cards": cards, "lines": lines, "run": run.name}


def _desk(sample_setup, name="n1"):
    folder = sample_setup["output_root"] / "desk-named" / name
    return folder, json.loads((folder / "desk.json").read_text(encoding="utf-8"))


# --- the build ------------------------------------------------------------------------------------------------------

def test_the_named_desk_is_built_from_the_records_with_one_card_per_named_line(sample_setup, real_mix, capsys):
    """desk: The desk is built by rule from the catalogue"""
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(real_mix["lines"]), "--name", "n1",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder, record = _desk(sample_setup)
    assert record["catalogue_build"] == real_mix["run"]
    by_line = {c["line_id"]: c for c in record["cards"].values()}
    assert set(by_line) == {c["line"] for c in real_mix["cards"]}
    for asked in real_mix["cards"]:
        card = by_line[asked["line"]]
        assert card["key"] == f"named/{asked['line']}"                            # the line, never a cut
        assert (card["kind"], card["reason"]) == (asked["card"], asked["reason"])
        assert card["on_save"].strip() and "\n" not in card["on_save"]           # one plain line
    assert all(c["on_save"].startswith("your cut replaces the cutter's for this line")
               for c in record["cards"].values() if c["kind"] == "cut fix")
    assert set(record["store"]["collections"]) == {"cuts", "answers", "choices", "notes"}
    assert set(record["store"]) >= {"collections", "one record per save"}


def test_choice_cards_ask_named_questions_with_stated_meanings(sample_setup, real_mix, capsys):
    """desk: One card per line, one mechanic per kind of card"""
    assert _run(capsys, "desk", "named", "build", "--lines", str(real_mix["lines"]), "--name", "n1",
                "--config", str(sample_setup["config"]))[0] == 0
    _, record = _desk(sample_setup)
    by_line = {c["line_id"]: c for c in record["cards"].values()}
    ids = real_mix["ids"]
    want = {ids["docU/p1/o2"]: ["the old fixed picture", "my cut"],
            ids["docA/p1/l04"]: ["right", "upside down", "not a line"],
            ids["docV/p1/l01"]: ["1", "2", "none"]}
    for line_id, names in want.items():
        card = by_line[line_id]
        assert card["question"] and [o["name"] for o in card["options"]] == names
        assert all(o["means"].strip() for o in card["options"])                  # each option's stored meaning
    assert any("fix the cut" in o["means"] for o in by_line[ids["docU/p1/o2"]]["options"])
    candidates = by_line[ids["docV/p1/l01"]]["candidates"]
    assert [c["line_id"] for c in candidates] == [ids["docV/p1/l01"], ids["docV/p1/l02"]]


def test_each_card_shows_a_crop_and_the_folder_holds_nothing_else(sample_setup, real_mix, capsys):
    """desk: The page is rewritten last, with render tests

    Every picture is a crop of the line with page around it (smaller than the page, at most SCREEN pixels a side),
    never the whole page; the folder holds index.html, desk.js, desk.json and exactly the pictures the cards name; the
    build prints its size."""
    from PIL import Image

    code, out = _run(capsys, "desk", "named", "build", "--lines", str(real_mix["lines"]), "--name", "n1",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder, record = _desk(sample_setup)
    shown = {c["picture"] for c in record["cards"].values()}
    # corrected 2026-12-02 (a re-cut frozen line's card shows two pictures, a group its old picture); before: only
    # each card's first picture
    shown |= {p["picture"] for c in record["cards"].values() for p in c.get("pictures", [])}
    shown |= {g["old_picture"] for g in record.get("groups", {}).values()}
    files = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert files == {"index.html", "desk.js", "desk.json"} | shown
    for card in record["cards"].values():
        with Image.open(folder / card["picture"]) as picture:
            page = card["page"]
            with Image.open(sample_setup["data_root"] / "pages" / page) as whole:
                assert picture.size != whole.size and max(picture.size) <= SCREEN, card["line_id"]
    total = sum((folder / f).stat().st_size for f in files)
    assert f"desk named n1: {len(record['cards'])} cards, {len(files)} files, {total} bytes" in out


def test_a_desk_over_its_budget_is_refused_and_nothing_is_written(sample_setup, real_mix, capsys):
    """desk: The page is rewritten last, with render tests"""
    from ghtr import desk

    assert desk.NAMED_BUDGET == {"bytes": 8_000_000, "picture_bytes": 2_000_000, "files": 200}
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(real_mix["lines"]), "--name", "n2",
                     "--budget-bytes", "1000", "--config", str(sample_setup["config"]))
    assert code == 2 and "desk named n2: " in out and "is over the budget of 1000 bytes; nothing written" in out, out
    assert not (sample_setup["output_root"] / "desk-named" / "n2").exists()


@pytest.mark.parametrize("case, message", [
    ("unknown line", "{bad}: not a line of catalogue build {run}"),
    ("twice", "{twice}: named twice"),
    ("unknown question", "{q}: no question 'which colour' (known: re-cut frozen test line, turned line, which candidate)"),
])
def test_a_lines_file_naming_what_the_build_cannot_ask_is_refused(sample_setup, real_mix, tmp_path, capsys, case,
                                                                    message):
    """desk: The desk is built by rule from the catalogue"""
    cards = list(real_mix["cards"])
    bad = cards[0]["line"].split(":")[0] + ":k000000000000"
    if case == "unknown line":
        cards.append({"line": bad, "card": "cut fix", "reason": "made-up"})
    elif case == "twice":
        cards.append(dict(cards[0]))
    else:
        cards[-1] = {**cards[-1], "card": "choice", "question": "which colour"}
    path = tmp_path / "bad_lines.json"
    path.write_text(json.dumps({"cards": cards}), encoding="utf-8")
    code, out = _run(capsys, "desk", "named", "build", "--lines", str(path), "--name", "n3",
                     "--config", str(sample_setup["config"]))
    said = message.format(bad=bad, run=real_mix["run"], twice=cards[0]["line"], q=cards[-1]["line"])
    assert code == 2 and said in out, out
    assert not (sample_setup["output_root"] / "desk-named" / "n3").exists()


# --- saves by line id ----------------------------------------------------------------------------------------------

def _catalogue(sample_setup, real_mix, saves, tmp_path):
    from ghtr import catalogue

    add_saves(sample_setup["data_root"], real_mix["home"], saves[0], saves[1], "named_saves")
    when = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    (tmp_path / "again").mkdir(exist_ok=True)
    return catalogue.build(real_mix["cfg"], real_mix["home"], stamp_for(real_mix["home"], tmp_path / "again",
                                                                        when - timedelta(minutes=30)), when)


def test_a_named_key_routes_to_the_line_by_its_whole_id(real_mix):
    """routing: Every saved key has a route"""
    from ghtr import routing

    for label in ("docA/p1/l01", "docW/p01/l03"):                                # both id forms
        line_id = real_mix["ids"][label]
        where = routing.route(f"named/{line_id}", routing.load_rules())
        assert (where["target"], where["about"]) == ("line", line_id)


def test_a_text_saved_by_line_id_is_applied_to_that_line(sample_setup, real_mix, tmp_path):
    """routing: Every saved key has a route"""
    ids = real_mix["ids"]
    line_id = ids["docB/p1/l01"]
    cat = _catalogue(sample_setup, real_mix, ("answers", [
        (f"named/{line_id}", "2026-01-08T12:00:00Z", {"text": "made-up named text", "cut": cut_id(layout_box("l01"))})]),
        tmp_path)
    assert cat.lines[line_id]["text"] == "made-up named text"
    assert not [x for x in cat.accounting["answer"]["not_applied"] if x["key"] == f"named/{line_id}"]


def test_a_save_for_no_line_of_the_build_is_not_applied(sample_setup, real_mix, tmp_path):
    """routing: Every saved key has a route"""
    bad = real_mix["ids"]["docA/p1/l01"].split(":")[0] + ":k000000000000"
    cat = _catalogue(sample_setup, real_mix, ("answers", [
        (f"named/{bad}", "2026-01-08T12:00:00Z", {"text": "made-up", "cut": "k000000000000"})]), tmp_path)
    [entry] = [x for x in cat.accounting["answer"]["not_applied"] if x["key"] == f"named/{bad}"]
    assert entry["why"] == "saved, not applied: not a line of this build"


def test_a_cut_fix_saved_on_an_earlier_cut_is_held_and_asked_again(sample_setup, real_mix, tmp_path):
    """routing: Every saved key has a route

    docA/p1/l02's current cut is the owner's fix; a cut fix keyed by its id but made on the layout's cut (on_cut) is
    held, never applied, with both cuts named."""
    ids = real_mix["ids"]
    line_id, layout_cut = ids["docA/p1/l02"], cut_id(layout_box("l02"))
    cat = _catalogue(sample_setup, real_mix, ("cuts", [
        (f"named/{line_id}", "2026-01-08T12:00:00Z", {"box": [20, 84, 620, 136], "on_cut": layout_cut})]), tmp_path)
    line = cat.lines[line_id]
    assert line["current_cut"] != cut_id([20, 84, 620, 136])
    [entry] = [x for x in cat.accounting["cut fix"]["not_applied"] if x["key"] == f"named/{line_id}"]
    assert entry["why"] == f"held: saved on cut {layout_cut}, the line is now on cut {line['current_cut']}"
