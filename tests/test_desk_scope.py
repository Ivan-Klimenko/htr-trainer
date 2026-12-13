"""The production desk's scope (release 32, 2026-12-11; the real catalogue has 45,100 lines: a card for every line and
a hint for every line cannot be a page nor a night's GPU time).

The desk holds (a) every line of a test document of the current test version, (b) every line with an owner save in
the ledger, (c) the lines of a named round file (`--round FILE`, the named-desk lines format: {"cards": [{"line": <line
id>, "reason": <words>}]}), each card stating why it is on the desk; plus the document tag and script tag cards of the
documents of those lines, and the message box. Every other line gets no card and no hint and is counted by reason in
build.json and at the top of the page ("N catalogue lines not on the desk"). `ghtr desk hints` reads only the lines
in scope (computed the same way, `--round` alike). A build over the budget (cards, bytes, a picture's bytes) is refused
before anything is written; the publish set is split into calls within the artifact limits. A line leaving the scope
needs a recorded reason (`--scope-exits FILE`: [{"line": <line id>, "reason": <words>}]), as removals do.
"""
import json

import pytest

from test_desk_production import PlantedModel, _desk, _page_set, made_live  # noqa: F401  (the sample, by command)


@pytest.fixture
def live(sample_setup, tmp_path, monkeypatch):
    """The production desk's sample with the first export only: some training lines have no owner save."""
    return made_live(sample_setup, tmp_path, monkeypatch, ("export_1.json",))


def _lines(live):
    return live["catalogue"].lines


def _off_line(live):
    """A training line with no owner save: off the desk by default."""
    found = [x for x in _lines(live).values() if x["role"] == "training" and not x["saves"]]
    assert found, "the sample has a training line with no save"
    return found[0]


def _saved_line(live):
    found = [x for x in _lines(live).values() if x["role"] in ("training", "validation") and x["saves"]]
    assert found, "the sample has a saved non-test line"
    return found[0]


def _round(live, items, name="round.json"):
    path = live["tmp"] / name
    path.write_text(json.dumps({"cards": items}, ensure_ascii=False), encoding="utf-8")
    return path


def _hints(live, capsys, name="h1", *extra):
    code, out = _desk(live, capsys, "hints", "--train", "planted", "--name", name, *extra)
    assert code == 0, out
    return json.loads((live["out"] / "desk-hints" / name / "hints.json").read_text(encoding="utf-8"))


def _build(live, capsys, name, *extra, hints="h1"):
    if not (live["out"] / "desk-hints" / hints).exists():
        _hints(live, capsys, hints)
    return _desk(live, capsys, "build", "--hints", hints, "--name", name, *extra)


def _record(live, name):
    folder = live["out"] / "desk" / name
    return (json.loads((folder / "build.json").read_text(encoding="utf-8")),
            json.loads((folder / "desk.json").read_text(encoding="utf-8")), folder)


def _lines_on(desk_record):
    return {c["line_id"] for c in desk_record["cards"].values() if c.get("line_id")}


def test_a_training_line_without_saves_is_off_the_desk(live, capsys):
    """desk: The desk has a scope"""
    off = _off_line(live)
    code, out = _build(live, capsys, "d1")
    assert code == 0, out
    build, record, folder = _record(live, "d1")
    assert off["id"] not in _lines_on(record)
    scope = build["scope"]
    assert scope["lines"] == len(_lines_on(record)) and sum(scope["out"].values()) >= 1
    assert scope["lines"] + sum(scope["out"].values()) == len(_lines(live))
    assert any("no owner save" in reason for reason in scope["out"])
    assert f"{sum(scope['out'].values())} catalogue lines not on the desk" in (folder / "index.html").read_text(
        encoding="utf-8")
    tests_lines = [x for x in _lines(live).values() if x["role"] == "test"]
    assert {x["id"] for x in tests_lines} <= _lines_on(record)                  # (a) the test documents' lines


def test_a_line_the_owner_saved_is_on_it(live, capsys):
    """desk: The desk has a scope"""
    saved = _saved_line(live)
    assert _build(live, capsys, "d1")[0] == 0
    _, record, _ = _record(live, "d1")
    cards = [c for c in record["cards"].values() if c.get("line_id") == saved["id"]]
    assert cards and all("owner" in c["scope"] for c in cards)


def test_a_round_file_adds_lines_with_their_reason(live, capsys):
    """desk: The desk has a scope"""
    from ghtr import desk

    off = _off_line(live)
    rnd = _round(live, [{"line": off["id"], "reason": "made-up: a round line to read"}])
    code, out = _build(live, capsys, "d1", "--round", str(rnd))
    assert code == 0, out
    _, record, folder = _record(live, "d1")
    cards = [c for c in record["cards"].values() if c.get("line_id") == off["id"]]
    assert cards and all("made-up: a round line to read" in c["scope"] for c in cards)
    result = desk.render(folder)
    assert result["problems"] == []
    assert any("made-up: a round line to read" in text for cid, text in result["shown"].items()
               if cid.endswith(off["label"]))
    for bad in ([{"line": off["id"]}], [{"line": "no-such-line", "reason": "made-up"}]):
        code, out = _build(live, capsys, "d-bad", "--round", str(_round(live, bad, "bad.json")))
        assert code != 0 and "round" in out
        assert not (live["out"] / "desk" / "d-bad").exists()


def test_known_bad_an_over_budget_scope_is_refused(live, capsys, monkeypatch):
    """desk: The desk has a scope"""
    from ghtr import desk_production

    monkeypatch.setattr(desk_production, "DESK_BUDGET", {**desk_production.DESK_BUDGET, "cards": 3})
    code, out = _build(live, capsys, "d1")
    assert code != 0 and "over the budget of 3 cards" in out
    assert not (live["out"] / "desk" / "d1").exists()
    monkeypatch.setattr(desk_production, "DESK_BUDGET", {**desk_production.DESK_BUDGET, "cards": 10_000,
                                                          "picture_bytes": 10})
    code, out = _build(live, capsys, "d2")
    assert code != 0 and "over the budget of 10 bytes a picture" in out
    monkeypatch.setattr(desk_production, "DESK_BUDGET", {**desk_production.DESK_BUDGET, "picture_bytes": 10 ** 9,
                                                          "bytes": 100})
    code, out = _build(live, capsys, "d3")
    assert code != 0 and "over the budget of 100 bytes" in out
    assert not (live["out"] / "desk" / "d2").exists() and not (live["out"] / "desk" / "d3").exists()


def test_publish_set_is_split_into_calls_within_the_artifact_limits(live, capsys, monkeypatch):
    """desk: The desk has a scope"""
    from ghtr import desk_production

    monkeypatch.setattr(desk_production, "CALL_LIMIT", {"files": 2, "bytes": 64 * 1024 * 1024})
    assert _build(live, capsys, "d1")[0] == 0
    assert _desk(live, capsys, "render", "d1")[0] == 0
    assert _page_set(live, capsys)[0] == 0
    assert _desk(live, capsys, "publish-set", "d1")[0] == 0
    publish = json.loads((live["out"] / "desk" / "d1" / "publish.json").read_text(encoding="utf-8"))
    calls = publish["calls"]
    assert all(1 <= len(call) <= 2 for call in calls)
    assert sorted(x for call in calls for x in call) == sorted(f["as"] for f in publish["files"])
    assert calls[0][0] == "index.html" or "index.html" in calls[-1]


def test_known_bad_a_line_leaving_the_scope_without_a_reason(live, capsys):
    """desk: The desk has a scope"""
    off = _off_line(live)
    rnd = _round(live, [{"line": off["id"], "reason": "made-up: a round line to read"}])
    assert _build(live, capsys, "d1", "--round", str(rnd))[0] == 0
    assert _desk(live, capsys, "render", "d1")[0] == 0
    assert _page_set(live, capsys)[0] == 0
    assert _desk(live, capsys, "publish-set", "d1")[0] == 0
    assert _desk(live, capsys, "published", "d1", "--artifact-version", "v-1")[0] == 0
    code, out = _build(live, capsys, "d2")                                       # the round is over
    assert code != 0 and "leave the desk's scope without a recorded reason" in out and off["label"] in out
    assert not (live["out"] / "desk" / "d2").exists()
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": off["id"], "reason": "made-up: the round ended unanswered"}]),
                     encoding="utf-8")
    code, out = _build(live, capsys, "d3", "--scope-exits", str(exits))
    assert code == 0, out
    build, record, _ = _record(live, "d3")
    assert off["id"] not in _lines_on(record)
    assert build["scope"]["exits"] == [{"line": off["id"], "label": off["label"],
                                        "reason": "made-up: the round ended unanswered"}]


def test_hints_read_only_in_scope_lines(live, capsys):
    """desk: The desk has a scope"""
    from ghtr import desk_production

    off = _off_line(live)
    hints = _hints(live, capsys)
    scope = desk_production.scope_of(live["cfg"], live["catalogue"])
    assert set(hints) == set(scope["lines"]) and off["id"] not in hints
    assert sum(live["model"].calls) == len(hints)
    record = json.loads((live["out"] / "desk-hints" / "h1" / "hints_record.json").read_text(encoding="utf-8"))
    assert record["lines"] == len(hints) and record["scope"]["out"] == scope["out"]
    rnd = _round(live, [{"line": off["id"], "reason": "made-up: a round line to read"}])
    hints = _hints(live, capsys, "h2", "--round", str(rnd))
    assert off["id"] in hints and len(hints) == len(scope["lines"]) + 1


# --- The second reader's findings (release 32, 2026-12-11) -------------------------------------------------------------

def _publish(live, capsys, name, *extra, version="v-1", hints="h1"):
    code, out = _build(live, capsys, name, *extra, hints=hints)
    assert code == 0, out
    assert _desk(live, capsys, "render", name)[0] == 0
    if not (live["records"] / "desk_page.toml").exists():
        assert _page_set(live, capsys)[0] == 0
    assert _desk(live, capsys, "publish-set", name)[0] == 0
    code, out = _desk(live, capsys, "published", name, "--artifact-version", version)
    assert code == 0, out


def _docv(live):
    return next(x for x in _lines(live).values() if x["label"] == "docV/p1/l01")


def test_known_bad_a_scope_exit_that_empties_a_document(live, capsys):
    """desk: The desk has a scope"""
    line = _docv(live)                                       # docV is on the desk only through this round line
    rnd = _round(live, [{"line": line["id"], "reason": "made-up: a round line to read"}])
    _publish(live, capsys, "d1", "--round", str(rnd))
    _, record, _ = _record(live, "d1")
    assert "document/docV" in set(record["cards"])          # one card per document (release 37)
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": line["id"], "reason": "made-up: the round ended"}]), encoding="utf-8")
    code, out = _build(live, capsys, "d2", "--scope-exits", str(exits))
    assert code == 0, out
    build, record, _ = _record(live, "d2")
    assert "document/docV" not in record["cards"]
    assert build["scope"]["document_exits"] == [
        {"card": "document/docV", "document": "docV", "reason": "made-up: the round ended"}]


def test_a_document_with_a_document_save_keeps_its_cards(live, capsys):
    """desk: The desk has a scope"""
    from conftest import add_saves

    line = _docv(live)
    rnd = _round(live, [{"line": line["id"], "reason": "made-up: a round line to read"}])
    _publish(live, capsys, "d1", "--round", str(rnd))
    add_saves(live["data"], live["records"] / "ledger", "tags",
              [("doctag/docV", "2026-12-11T09:00:00Z", {"tag": "script", "value": "Georgian"})], "docv_tag")
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": line["id"], "reason": "made-up: the round ended"}]), encoding="utf-8")
    code, out = _build(live, capsys, "d2", "--scope-exits", str(exits))
    assert code == 0, out
    build, record, _ = _record(live, "d2")
    assert "document/docV" in set(record["cards"]) and build["scope"]["document_exits"] == []


def _with_left_out(monkeypatch, change):
    """The current test version read with its held-out entries changed by `change(left_out, lines)`."""
    from ghtr import testset

    real = testset.read_version

    def read(home, name):
        rows, version = real(home, name)
        return rows, {**version, "left_out": change([dict(x) for x in version["left_out"]])}

    monkeypatch.setattr(testset, "read_version", read)


def test_held_out_entries_keyed_by_label_or_with_no_line(live, capsys, monkeypatch):
    """desk: The desk has a scope"""
    from ghtr import desk

    off = next(x for x in _lines(live).values() if x["label"] == "docA/p1/l04")       # training, no save

    def change(left_out):
        for x in left_out:
            x["id"] = x["label"]                                        # the old test's kept-out lines: id = label
        return left_out + [{"id": "old/p9/l99", "label": "old/p9/l99", "state": "teacher", "reason": "made-up"},
                           {"id": off["id"], "label": off["label"], "state": "left the test rows",
                            "reason": "made-up: its document is training now"}]

    _with_left_out(monkeypatch, change)
    code, out = _build(live, capsys, "d1")
    assert code == 0, out
    build, record, folder = _record(live, "d1")
    assert build["held_out"]["apart"] == {desk.HELD_OUT_NO_LINE: 1,
                                          "a held-out test line whose line is now training": 1}
    assert off["id"] not in _lines_on(record)                          # never pulled onto the desk by that entry
    assert f"1 held out: {desk.HELD_OUT_NO_LINE}" in (folder / "index.html").read_text(encoding="utf-8")
    result = desk.render(folder)
    assert result["problems"] == []
    assert any("held out of the test" in text for cid, text in result["shown"].items() if "docT/p1/l01" in cid)


def test_pictures_at_screen_size_hints_on_the_full_crop(live, capsys, monkeypatch):
    """desk: The desk has a scope"""
    import io

    from PIL import Image

    from ghtr import desk_production, named_desk, reading

    sizes = []

    class Sizes(PlantedModel):
        def read(self, pictures):
            sizes.extend(max(p.size) for p in pictures)
            return super().read(pictures)

    monkeypatch.setattr(reading, "model_of", lambda cfg, run: (Sizes(), "T", "the model trained on", {"card": None}))
    monkeypatch.setattr(named_desk, "SCREEN", 50)
    assert _build(live, capsys, "d1")[0] == 0
    build, _, folder = _record(live, "d1")
    assert build["pictures"]["max_side"] == 50
    # release 38: each line picture is a box of a sheet, each region its own file
    cards = json.loads(desk_production.desk._page_data_text(folder))["cards"]
    shown = [max(c["picture"]["w"], c["picture"]["h"]) for c in cards if c.get("picture")]
    shown += [max(Image.open(io.BytesIO((folder / c["region"]).read_bytes())).size) for c in cards if c.get("region")]
    assert shown and max(shown) <= 50
    assert max(sizes) > 50                                              # the hints read the full crop


def test_publish_calls_index_last_once_and_files_removed(live, capsys, monkeypatch):
    """desk: The desk has a scope"""
    from ghtr import desk_production, names

    line = _docv(live)
    rnd = _round(live, [{"line": line["id"], "reason": "made-up: a round line to read"}])
    _publish(live, capsys, "d1", "--round", str(rnd))
    first = json.loads((live["out"] / "desk" / "d1" / "publish.json").read_text(encoding="utf-8"))
    assert first["remove"] == []
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": line["id"], "reason": "made-up: the round ended"}]), encoding="utf-8")
    monkeypatch.setattr(desk_production, "CALL_LIMIT", {"files": 2, "bytes": 64 * 1024 * 1024})
    assert _build(live, capsys, "d2", "--scope-exits", str(exits))[0] == 0
    assert _desk(live, capsys, "render", "d2")[0] == 0
    assert _desk(live, capsys, "publish-set", "d2")[0] == 0
    publish = json.loads((live["out"] / "desk" / "d2" / "publish.json").read_text(encoding="utf-8"))
    flat = [x for call in publish["calls"] for x in call]
    assert flat.count("index.html") == 1 and publish["calls"][-1][-1] == "index.html"
    # release 38: the line's picture leaves with its sheet (a line on the desk only through a round has no region)
    files = {n: json.loads((live["out"] / "desk" / n / "build.json").read_text(encoding="utf-8"))["files"]
             for n in ("d1", "d2")}
    gone = sorted(set(files["d1"]) - set(files["d2"]))
    held = json.loads(desk_production.desk._page_data_text(live["out"] / "desk" / "d1"))["cards"]
    sheet = next(c["picture"]["sheet"] for c in held if c.get("line_id") == line["id"])
    assert gone == [sheet] and names.region_path(line["id"]) not in files["d1"]       # exactly its sheet
    assert sorted(publish["remove"]) == gone and not set(gone) & set(flat)
    monkeypatch.setattr(desk_production, "CALL_LIMIT", {"files": 250, "bytes": 10})
    code, out = _desk(live, capsys, "publish-set", "d2")
    assert code != 0 and "over the 10 bytes of one publish call" in out


@pytest.mark.xfail(reason="tests-first: release 38, the second reader's findings (2026-12-13)")
def test_a_leaving_line_with_a_cut_card_takes_its_region(live, capsys, monkeypatch):
    """desk: The desk has a scope

    Release 38 review, finding 6: a line with a cut fix card (here: on the desk before round lines lost theirs) leaves;
    the publish set removes exactly its sheet and its region."""
    from ghtr import desk, desk_production, names

    line = _docv(live)
    rnd = _round(live, [{"line": line["id"], "reason": "made-up: a round line to read"}])
    monkeypatch.setattr(desk, "came_by_round", lambda *a, **k: False)          # the cut card a desk v2 gave it
    _publish(live, capsys, "d1", "--round", str(rnd))
    monkeypatch.undo()
    held = json.loads(desk_production.desk._page_data_text(live["out"] / "desk" / "d1"))["cards"]
    assert any(c["kind"] == "cutfix" and c.get("line_id") == line["id"] and c.get("region") for c in held)
    sheet = next(c["picture"]["sheet"] for c in held if c.get("line_id") == line["id"])
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": line["id"], "reason": "made-up: the round ended"}]), encoding="utf-8")
    assert _build(live, capsys, "d2", "--scope-exits", str(exits))[0] == 0
    assert _desk(live, capsys, "render", "d2")[0] == 0
    assert _desk(live, capsys, "publish-set", "d2")[0] == 0
    publish = json.loads((live["out"] / "desk" / "d2" / "publish.json").read_text(encoding="utf-8"))
    assert publish["remove"] == sorted([sheet, names.region_path(line["id"])])


def test_teacher_and_held_lines_stated_apart_from_the_count(live):
    """desk: The desk has a scope"""
    import copy

    from ghtr import desk_production

    cat = copy.deepcopy(live["catalogue"])
    a, b = (x for x in cat.lines.values() if x["role"] == "training" and not x["saves"])
    a["role"], b["role"] = "teacher training", "held"
    scope = desk_production.scope_of(live["cfg"], cat)
    assert scope["apart"] == {"teacher lines (nothing is asked of the teacher)": 1,
                              "lines of held documents (shown by document)": 1}
    assert len(scope["lines"]) + sum(scope["out"].values()) + sum(scope["apart"].values()) == len(cat.lines)
    assert all("teacher" not in r and "held" not in r for r in scope["out"])


def test_the_first_scoped_build_has_nothing_to_compare(live, capsys):
    """desk: The desk has a scope"""
    assert not (live["records"] / "desk_versions").exists()
    exits = live["tmp"] / "exits.json"
    exits.write_text(json.dumps([{"line": _docv(live)["id"], "reason": "made-up"}]), encoding="utf-8")
    code, out = _build(live, capsys, "d0", "--scope-exits", str(exits))
    assert code != 0 and "is not on the previous desk" in out
    code, out = _build(live, capsys, "d1")
    assert code == 0 and "desk v1" in out, out
    build, _, _ = _record(live, "d1")
    assert build["previous"] is None and build["changed"] == ["first version"] and build["scope"]["exits"] == []


def test_test_candidates_held_out_flag_and_cut_fix_lines_are_on_it(live, capsys):
    """desk: The desk has a scope"""
    import copy

    from ghtr import desk_production

    flagged = next(x for x in _lines(live).values() if x["label"] == "docA/p1/l03")
    assert [s["kind"] for s in flagged["saves"]] == ["flag"]
    held_out = next(x for x in _lines(live).values() if x["label"] == "docT/p1/l01")   # left out: unanswered
    assert _build(live, capsys, "d1")[0] == 0
    _, record, _ = _record(live, "d1")
    assert {flagged["id"], held_out["id"]} <= _lines_on(record)
    cat = copy.deepcopy(live["catalogue"])                     # a test candidate (its document becomes a test one)
    a = next(x for x in cat.lines.values() if x["role"] == "training" and not x["saves"])
    a["role"] = "test candidate"
    assert a["id"] in desk_production.scope_of(live["cfg"], cat)["lines"]
    cat = copy.deepcopy(live["catalogue"])                     # a line whose only save is a cut fix
    b = next(x for x in cat.lines.values() if x["role"] == "training" and not x["saves"])
    b["saves"] = [{"kind": "cut fix", "key": f"cutfix/{b['label']}"}]
    assert desk_production.scope_of(live["cfg"], cat)["lines"][b["id"]] == ["the owner saved or flagged it"]
