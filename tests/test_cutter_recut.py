"""The cutter's re-cut path, kept after decision 5's other half (regression tests, 2026-12-02).

Decision 5 carries an owner's text to the owner's own later cut fix at any distance in time; a cutter's re-cut never
carries it. On a line the cutter re-cuts (a new cutter applied by a decision, a new layout line still matching it by
place), the owner's text stays a starting text: a test line needs a check, and the desk asks to confirm or retype it
with the earlier text as prefill; a training line trains unconfirmed, at the card's unconfirmed weight, on the picture
of the cut the text was typed on. The owner's own fix keeps its two labels: "own cut fix" within 120 s of the answer,
"the owner's later cut fix" beyond.
"""
import json
from datetime import datetime, timedelta, timezone

from conftest import add_saves, cut_id, layout_box, stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _catalogue(sample_setup, home, folder):
    from ghtr import catalogue
    from ghtr.config import load

    folder.mkdir(exist_ok=True)
    return catalogue.build(load(sample_setup["config"]), home, stamp_for(home, folder, NOW - timedelta(minutes=30)), NOW)


def _line(cat, label):
    [line] = [x for x in cat.lines.values() if x["label"] == label]
    return line


def _cutter_recut(sample_setup, doc):
    """The page's layout moved by 3 pixels by a new cutter version, applied to the document by a decision: every line
    still matches its old place."""
    layout = sample_setup["data_root"] / "layout" / doc / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["lines"] = {name: [b[0] + 3, b[1] + 3, b[2] + 3, b[3] + 3] for name, b in data["lines"].items()}
    data["cutter"] = "sample-cutter/2"
    layout.write_text(json.dumps(data), encoding="utf-8")
    with (sample_setup["records_root"] / "cutters.toml").open("a", encoding="utf-8") as f:
        f.write(f'\n[apply.{doc}]\ncutter = "sample-cutter/2"\nsource = "decision:D0001"\n')


def _before_and_after(sample_setup, tmp_path, doc):
    """-> (cfg, the catalogue before, the catalogue after the cutter's re-cut of doc), the line registry kept."""
    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    before = _catalogue(sample_setup, home, tmp_path / "s1")
    catalogue.register_lines(cfg, before)
    _cutter_recut(sample_setup, doc)
    return cfg, before, _catalogue(sample_setup, home, tmp_path / "s2")


def test_a_cutter_recut_test_line_keeps_its_text_only_as_a_starting_text(sample_setup, tmp_path):
    """catalogue: A text belongs to the cut it was checked on
    Known-bad: an old text on a re-cut line

    The cutter's re-cut: docT/p1/l01 needs a check, its text a starting text."""
    _, before, after = _before_and_after(sample_setup, tmp_path, "docT")
    old, line = _line(before, "docT/p1/l01"), _line(after, "docT/p1/l01")
    assert line["id"] == old["id"] and line["current_cut"] == cut_id([23, 23, 623, 73])     # matched, re-cut
    assert old["text"] is not None and line["text"] is None
    assert line["starting_text"] == {"text": old["text"], "cut": old["current_cut"], "note": "typed on an earlier picture"}
    assert (line["state"], line["reason"]) == ("needs a check", "The owner's text was typed on an earlier picture; "
                                                                "nobody has confirmed it on this cut.")
    assert after.record["test_states"] == {"needs a check": 1}


def test_the_desk_asks_to_confirm_a_cutter_recut_test_line_with_its_earlier_text(sample_setup, tmp_path):
    """desk: Every test line says where it stands"""
    from ghtr import desk, testset

    cfg, before, after = _before_and_after(sample_setup, tmp_path, "docT")
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, before, NOW, tests_home))
    hints = {i: {"cut": x["current_cut"], "text": "x", "model_sha256": "m" * 64} for i, x in after.lines.items()}
    built = desk.build(cfg, after, tests_home, hints)
    [card] = [c for c in built.cards.values() if c.get("line") == "docT/p1/l01" and c["kind"] == "testread"]
    assert card["state"] == "needs a check" and card["mark"] == "!"
    assert card["action"] == "confirm or retype the text on the new cut; that puts it back in the test"
    assert card["prefill"] == {"text": _line(before, "docT/p1/l01")["text"], "source": "owner",
                               "note": "typed on an earlier picture"}
    assert built.counts["needs your action"] == 1


def test_a_cutter_recut_training_line_trains_unconfirmed_on_the_cut_its_text_was_typed_on(sample_setup, tmp_path):
    """labels: Hand-labelled lines are one class with one weight

    docA/p1/l01 and docA/p1/l04 (their texts on the layout cut) are re-cut by the cutter: each trains at the card's
    unconfirmed weight (2), with the picture of the cut the text was typed on; the owner's fixes (l02, l05) stay the
    current cuts and train confirmed."""
    from ghtr import cards, trainset
    from ghtr.cuts import crop

    cfg, before, after = _before_and_after(sample_setup, tmp_path, "docA")
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, after, card.trainset, card.trainset_params(), NOW)
    rows = {r["label"]: r for r in ts.rows}
    page = (sample_setup["data_root"] / "pages" / "docA" / "p1.png").read_bytes()
    for name in ("l01", "l04"):
        row = rows[f"docA/p1/{name}"]
        assert _line(after, f"docA/p1/{name}")["current_cut"] == cut_id([b + 3 for b in layout_box(name)])
        assert (row["weight"], row["weight_name"], row["cut"]) == (2, "unconfirmed", cut_id(layout_box(name)))
        assert row["text"] == _line(before, f"docA/p1/{name}")["text"]
        assert ts.pictures[row["picture"]] == crop(page, layout_box(name))
    assert {rows[f"docA/p1/{n}"]["weight_name"] for n in ("l02", "l05")} == {"confirmed"}
    assert ts.plan["rows"]["by_weight"]["unconfirmed"] == {"weight": 2, "rows": 2, "samples": 4}


def test_the_owners_own_fix_carries_a_text_under_its_two_labels(sample_setup, tmp_path):
    """catalogue: The owner's own cut fix counts as a look

    docB/p1/l01: the owner fixes the cut 60 s after the answer ("own cut fix", the two-minute window); docA/p1/l04: two
    days after ("the owner's later cut fix", decision 5). Both texts are current on the fix's cut."""
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    add_saves(sample_setup["data_root"], home, "cuts", [
        ("cutfix/docB/p1/l01", "2026-01-05T09:03:00Z", {"box": [22, 22, 620, 72]}),      # its answer: 09:02:00
        ("cutfix/docA/p1/l04", "2026-01-08T09:31:00Z", {"box": [22, 202, 620, 252]})],    # its answer: 2026-01-06
              "fixes")
    cat = _catalogue(sample_setup, home, tmp_path / "s1")
    for label, box, how in (("docB/p1/l01", [22, 22, 620, 72], "own cut fix"),
                            ("docA/p1/l04", [22, 202, 620, 252], "the owner's later cut fix")):
        line = _line(cat, label)
        assert line["current_cut"] == cut_id(box) and line["text"] is not None and line["starting_text"] is None
        entry = [e for e in line["texts"] if e["cut"] == cut_id(box)][-1]           # the latest: the current text
        assert entry["checked_by"] == how and entry["text"] == line["text"]
