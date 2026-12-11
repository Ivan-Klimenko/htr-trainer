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
