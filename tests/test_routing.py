"""routing: Every saved key has a route; A card-level answer becomes a proposal, not a fact; Re-check answers belong to
their line.

A key is `<card>/<rest>`. The route rules are data (the package's routes.toml), one rule per card: its target (line,
test line, document, card question) and the parts of the rest (doc/page/line, doc, or id). `routing.route(key, rules)`
-> {"target", "card", "about"} or {"target": "unrouted", "card", "reason"}. `routing.resolve(records, rules)` -> lines
and test lines with their saves, the owner's text per (line, cut) (the latest answer on that cut, by utc then n), the
card answers (document and card-question saves: recorded, never applied), the unrouted saves with their reasons, and
the count per target, which adds up to the number of records.
"""
import pytest

from conftest import L02_FIX, L05_FIX, cut_id, layout_box


# One example per rule; test_new_prefix_needs_route fails when a rule has none.
EXAMPLES = {
    "read/docA/p1/l01": {"target": "line", "card": "read", "about": "docA/p1/l01"},
    "recheck/docA/p1/l02": {"target": "line", "card": "recheck", "about": "docA/p1/l02"},
    "cutfix/docA/p1/l02": {"target": "line", "card": "cutfix", "about": "docA/p1/l02"},
    "testread/docT/p1/l01": {"target": "test line", "card": "testread", "about": "docT/p1/l01"},
    "doctag/docB": {"target": "document", "card": "doctag", "about": "docB"},
    "script/docC": {"target": "card question", "card": "script", "about": "docC"},
    "msg/001": {"target": "card question", "card": "msg", "about": "001"},
    "oldcard/qa1/q01": {"target": "card question", "card": "oldcard", "about": "qa1/q01"},
    "named/abc123:docW/p01/l03": {"target": "line", "card": "named", "about": "abc123:docW/p01/l03"},   # 2026-12-02
    "choice/docA/p1/l01": {"target": "card question", "card": "choice", "about": "docA/p1/l01"},   # release 36
}
UNROUTED = {
    "newcard/docA/p1/l01": "no route for card 'newcard'",
    "read/docA/p1": "read: expected doc/page/line, got 'docA/p1'",
    "read/docA/p1/l01/x": "read: expected doc/page/line, got 'docA/p1/l01/x'",
    "nocard": "no card in key 'nocard'",
}


@pytest.fixture
def synced(sample_setup, tmp_path):
    from ghtr import ledger

    home = tmp_path / "ledger"
    for name in ("export_1.json", "export_2.json", "export_3.json"):
        ledger.sync(home, sample_setup["data_root"] / "desk_export" / name)
    return ledger.read(home)


def _record(key, kind="answer", **fields):
    n = _record.n = getattr(_record, "n", 0) + 1
    return {"n": n, "kind": kind, "collection": "answers", "key": key, "at": "2026-01-08T09:00:00Z",
            "utc": f"2026-01-08T09:00:{n:02d}.000000Z", "fields": fields, "source": "planted"}


@pytest.mark.parametrize("key", sorted(EXAMPLES))
def test_route_examples(key):
    """routing: Every saved key has a route"""
    from ghtr import routing

    assert routing.route(key, routing.load_rules()) == EXAMPLES[key]


@pytest.mark.parametrize("key", sorted(UNROUTED))
def test_known_bad_keys_are_unrouted_with_a_reason(key):
    """routing: Every saved key has a route"""
    from ghtr import routing

    got = routing.route(key, routing.load_rules())
    assert got["target"] == "unrouted" and got["reason"] == UNROUTED[key]


def test_every_key_routes(synced):
    """routing: Every saved key has a route"""
    from ghtr import routing

    r = routing.resolve(synced, routing.load_rules())
    assert len(synced) == 18
    assert r.unrouted == []
    assert r.counts == {"line": 13, "test line": 1, "document": 1, "card question": 3, "unrouted": 0}
    assert sum(r.counts.values()) == len(synced)


def test_new_prefix_needs_route():
    """routing: Every saved key has a route"""
    from ghtr import routing

    rules = routing.load_rules()
    assert routing.untested_rules(rules, EXAMPLES) == []
    planted = {**rules, "newcard": dict(rules["read"])}
    assert routing.untested_rules(planted, EXAMPLES) == ["newcard"]


def test_known_bad_answers_of_a_new_card_are_counted_not_applied(synced):
    """routing: Every saved key has a route
    Known-bad: answers of a new card before its route exists"""
    from ghtr import routing

    planted = _record("newcard/docA/p1/l01", text="ახალი ბარათი", cut=cut_id(layout_box("l01")))
    r = routing.resolve(synced + [planted], routing.load_rules())
    assert r.unrouted == [(planted, "no route for card 'newcard'")]
    assert r.counts["unrouted"] == 1 and sum(r.counts.values()) == len(synced) + 1
    assert all(rec is not planted for recs in r.lines.values() for rec in recs)
    assert all(rec is not planted for rec in r.owner_texts.values())


def test_card_answer_is_not_applied_without_decision(synced):
    """routing: A card-level answer becomes a proposal, not a fact"""
    from ghtr import routing

    r = routing.resolve(synced, routing.load_rules())
    answers = {(a["route"]["card"], a["route"]["about"]): a["record"]["fields"] for a in r.card_answers}
    assert answers[("script", "docC")] == {"choice": "no"}
    assert answers[("doctag", "docB")] == {"tag": "script", "value": "Georgian"}
    assert ("msg", "001") in answers
    assert not hasattr(r, "documents")          # nothing about a document is decided by routing


def test_recheck_routes_to_line(synced):
    """routing: Re-check answers belong to their line"""
    from ghtr import routing

    r = routing.resolve(synced, routing.load_rules())
    assert r.owner_texts[("docA/p1/l02", cut_id(L02_FIX))]["key"] == "recheck/docA/p1/l02"
    assert r.owner_texts[("docA/p1/l02", cut_id(layout_box("l02")))]["key"] == "read/docA/p1/l02"
    assert r.owner_texts[("docA/p1/l02", cut_id(L02_FIX))]["fields"]["text"] == "დღეს ძალიან კარგი ამინდია"
    assert {rec["key"] for rec in r.lines["docA/p1/l02"]} == {
        "read/docA/p1/l02", "cutfix/docA/p1/l02", "recheck/docA/p1/l02"}


def test_latest_text_wins_only_on_its_own_cut(synced):
    """routing: Re-check answers belong to their line"""
    from ghtr import routing

    r = routing.resolve(synced, routing.load_rules())
    assert r.owner_texts[("docA/p1/l05", cut_id(layout_box("l05")))]["fields"]["text"] == "პირველ ჭრაზე"
    assert r.owner_texts[("docA/p1/l05", cut_id(L05_FIX))]["fields"]["text"] == "მეორე ჭრაზე"
    assert r.owner_texts[("docA/p1/l01", cut_id(layout_box("l01")))]["fields"]["text"] == "გამარჯობა, ჩემო მეგობარო"
    assert r.owner_texts[("docT/p1/l01", cut_id(layout_box("l01")))]["key"] == "testread/docT/p1/l01"


def test_known_bad_answer_without_cut_is_unrouted(synced):
    """routing: Re-check answers belong to their line"""
    from ghtr import routing

    planted = _record("read/docA/p1/l06", text="უჭრო")
    r = routing.resolve(synced + [planted], routing.load_rules())
    assert r.unrouted == [(planted, "read/docA/p1/l06: an answer without its cut")]
