"""cards: A card before every run, approved by the owner (the owner's words of 30 Nov: the first training unseen).

A card may be approved unseen on the owner's words: `cards.approve_unseen` binds the approval to a words file in
records/owner_words (its name and sha256), the card's and the sheet's hashes, and says "approved unseen, on the owner's
words of <name>, for review in the morning". Choices the sessions made under those words rest on them: a source
"owner_words:<name>" (pending) for a carried synthetic pool or a label method; a carried pool resting on anything else
is refused. The set's plan lists every pending source first, and preflight refuses a card whose set rests on owner's
words X unless its latest approval is unseen on X. A card approved unseen never becomes best. A queue job past its time
limit is failed, its process group stopped.
"""
import hashlib
import json
import sys
import time

import pytest

from test_cards import _ready, prepared  # noqa: F401  (the card tests' fixture)

unseen = pytest.mark.xfail(strict=True, reason="tests-first: unseen approval, pending sources, time limit (0.2.11)")
WORDS = "made-up owner words: start it without me, mark what you chose"


def _words(sample_setup, name="w1", text=WORDS):
    folder = sample_setup["records_root"] / "owner_words"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.txt").write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@unseen
def test_an_unseen_approval_is_bound_to_the_owners_words(sample_setup, prepared):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    digest = _words(sample_setup)
    _ready(prepared, approve=False)
    cfg = prepared["cfg"]
    with pytest.raises(cards.CardError, match="no owner's words w2"):
        cards.approve_unseen(cfg, "C0001", owner_words="w2", via="the sample (written by the test)")
    cards.approve_unseen(cfg, "C0001", owner_words="w1", via="the sample (written by the test)")
    approval = cards.latest_approval(cfg, "C0001")
    assert (approval["kind"], approval["owner_words"], approval["owner_words_sha256"]) == ("unseen", "w1", digest)
    assert approval["words"] == "approved unseen, on the owner's words of w1, for review in the morning"
    cards.preflight(cfg, "C0001")


@unseen
@pytest.mark.parametrize("approval, ok", [
    ({"kind": "unseen", "owner_words": "w1"}, True),
    ({"kind": "unseen", "owner_words": "w2"}, False),
    ({"words": "made-up seen approval"}, False),
])
def test_pending_sources_need_an_unseen_approval_on_the_same_words(approval, ok):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    plan = {"pending_sources": [{"what": "carried synthetic pool pool1", "rests_on": "owner_words:w1"}]}
    if ok:
        cards.check_pending("C0001", plan, approval)
        return
    with pytest.raises(cards.CardError, match=r"^C0001: its set rests on the owner's words of w1, pending their review; "
                                              r"the card is not approved unseen on them"):
        cards.check_pending("C0001", plan, approval)


@unseen
def test_a_carried_pool_rests_on_the_owners_words_and_the_plan_says_so(sample_setup, tmp_path):
    """synthetic: Every synthetic picture can be re-made"""
    from test_carried_synth import _pool, _set

    from ghtr import trainset

    _words(sample_setup)
    _pool(sample_setup)
    path = sample_setup["records_root"] / "synthetic_carried.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace('source = "decision:D0001"', 'source = "owner_words:w1"\npending = true'),
                    encoding="utf-8")
    ts = _set(sample_setup, tmp_path)
    assert list(ts.plan)[0] == "pending_sources"
    assert ts.plan["pending_sources"] == [{"what": "carried synthetic pool pool1", "rests_on": "owner_words:w1"}]
    path.write_text(text, encoding="utf-8")                                   # a session's decision as the source
    with pytest.raises(trainset.TrainSetError, match="carried synthetic pool pool1 rests on no owner's words"):
        _set(sample_setup, tmp_path / "again")


@unseen
def test_a_card_approved_unseen_never_becomes_best(sample_setup, prepared):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards, scoring

    _words(sample_setup)
    _ready(prepared, approve=False)
    cards.approve_unseen(prepared["cfg"], "C0001", owner_words="w1", via="the sample (written by the test)")
    with pytest.raises(scoring.ScoreError, match="C0001 was approved unseen; it becomes best only after the owner "
                                                 "approves it seen"):
        scoring.update_best(prepared["cfg"], "test_v1", {"name": "A", "model_sha256": "a" * 64, "rows": [],
                                                         "card": "C0001"})


@unseen
def test_a_job_past_its_time_limit_is_failed(sample_setup):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue, release
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    job = {"name": "slow", "kind": "other", "version": release.stamp(), "freeze": [], "wait_for": [],
           "time_limit_minutes": 0.02,
           "steps": [{"name": "sleep", "command": [sys.executable, "-c", "import time; time.sleep(60)"], "writes": []}]}
    queue.add(cfg, job)
    began = time.monotonic()
    assert queue.work_once(cfg, "cpu") == "slow"
    assert time.monotonic() - began < 30
    record = json.loads((sample_setup["output_root"] / "queue" / "failed" / "slow.json").read_text(encoding="utf-8"))
    assert record["reason"] == "time limit 0.02 min"
