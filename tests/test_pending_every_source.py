"""cards: every pending source covered by its own unseen approval (release 14, 2026-12-03).

A set may rest on more than one owner's words (the label method on one file, the carried synthetic pool on another).
`check_pending(card_id, plan, approvals, card_sha256, sheet_sha256)` passes when every pending source's words are
covered by an unseen approval of this card at its current card sha256 and sheet hashes, whatever their order; each words
file is approved by its own `card approve-unseen`. An approval of another card or sheet version covers nothing; an
approval naming words no pending source rests on neither helps nor blocks.
"""
import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: every pending source covered (2026-12-03)")

CARD, SHEET = "c" * 64, {"sheet.png": "s" * 64}
TWO = {"pending_sources": [{"what": "label method m/1", "rests_on": "owner_words:w1"},
                           {"what": "carried synthetic pool pool1", "rests_on": "owner_words:w2"}]}
ONE = {"pending_sources": [{"what": "carried synthetic pool pool1", "rests_on": "owner_words:w1"}]}


def unseen(words, card=CARD, sheet=SHEET):
    return {"kind": "unseen", "owner_words": words, "card_sha256": card, "sheet_sha256": sheet}


def _check(plan, approvals):
    from ghtr import cards

    cards.check_pending("C0001", plan, approvals, CARD, SHEET)


def _refused(plan, approvals, words):
    from ghtr import cards

    with pytest.raises(cards.CardError, match=rf"^C0001: its set rests on the owner's words of {words}, pending their "
                                              r"review; the card is not approved unseen on them"):
        _check(plan, approvals)


@pytest.mark.parametrize("order", [("w1", "w2"), ("w2", "w1")])
def test_two_sources_on_different_words_pass_with_an_unseen_approval_on_each(order):
    """cards: A card before every run, approved by the owner"""
    _check(TWO, [unseen(w) for w in order])


def test_an_approval_of_an_older_card_version_covers_nothing():
    """cards: A card before every run, approved by the owner"""
    _refused(TWO, [unseen("w1"), unseen("w2", card="o" * 64)], "w2")


def test_an_approval_of_another_sheet_covers_nothing():
    """cards: A card before every run, approved by the owner"""
    _refused(TWO, [unseen("w1", sheet={"sheet.png": "o" * 64}), unseen("w2")], "w1")


def test_one_source_approved_and_one_not_is_refused_naming_the_missing_words():
    """cards: A card before every run, approved by the owner"""
    _refused(TWO, [unseen("w1")], "w2")


@pytest.mark.parametrize("approvals, ok", [
    ([unseen("w1")], True),
    ([unseen("w2")], False),
    ([{"words": "made-up seen approval", "card_sha256": CARD, "sheet_sha256": SHEET}], False),
    ([unseen("w1"), {"words": "made-up seen approval, later", "card_sha256": CARD, "sheet_sha256": SHEET}], True),
])
def test_a_single_source_as_before(approvals, ok):
    """cards: A card before every run, approved by the owner"""
    if ok:
        _check(ONE, approvals)
    else:
        _refused(ONE, approvals, "w1")


@pytest.mark.parametrize("approvals, missing", [
    ([unseen("w1"), unseen("w3"), unseen("w2")], None),           # w3: no source rests on it; it does not block
    ([unseen("w1"), unseen("w3")], "w2"),                          # ... and it does not help
])
def test_an_approval_on_words_no_source_rests_on_changes_nothing(approvals, missing):
    """cards: A card before every run, approved by the owner"""
    if missing is None:
        _check(TWO, approvals)
    else:
        _refused(TWO, approvals, missing)


def test_a_set_with_no_pending_source_needs_no_unseen_approval():
    """cards: A card before every run, approved by the owner"""
    _check({"pending_sources": []}, [{"words": "made-up seen approval", "card_sha256": CARD, "sheet_sha256": SHEET}])
