"""cards: A card before every run, approved by the owner (the owner's words of 30 Nov: the first training unseen).

A card may be approved unseen on the owner's words: `cards.approve_unseen` binds the approval to a words file in
records/owner_words (its name and sha256), the card's and the sheet's hashes, and says "approved unseen, on the owner's
words of <name>, for review in the morning". Choices the sessions made under those words rest on them: a source
"owner_words:<name>" (pending) for a carried synthetic pool or a label method; a carried pool resting on anything else
is refused. The set's plan lists every pending source first, and preflight refuses a card whose set rests on owner's
words X unless an unseen approval on X is of its current card and sheet (release 14). A card approved unseen never
becomes best. A queue job past its time
limit is failed, its process group stopped.
"""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time

import pytest

from test_cards import _ready, prepared  # noqa: F401  (the card tests' fixture)

WORDS = "made-up owner words: start it without me, mark what you chose"


def _words(sample_setup, name="w1", text=WORDS):
    folder = sample_setup["records_root"] / "owner_words"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.txt").write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_an_unseen_approval_is_bound_to_the_owners_words(sample_setup, prepared):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    digest = _words(sample_setup)
    _ready(prepared, approve=False)
    cfg = prepared["cfg"]
    with pytest.raises(cards.CardError, match=r"no owner's words \(w2: no such file"):     # release 33: the one words check
        cards.approve_unseen(cfg, "C0001", owner_words="w2", via="the sample (written by the test)")
    cards.approve_unseen(cfg, "C0001", owner_words="w1", via="the sample (written by the test)")
    approval = cards.latest_approval(cfg, "C0001")
    assert (approval["kind"], approval["owner_words"], approval["owner_words_sha256"]) == ("unseen", "w1", digest)
    assert approval["words"] == "approved unseen, on the owner's words of w1, for review in the morning"
    cards.preflight(cfg, "C0001")


@pytest.mark.parametrize("approval, ok", [
    ({"kind": "unseen", "owner_words": "w1"}, True),
    ({"kind": "unseen", "owner_words": "w2"}, False),
    ({"words": "made-up seen approval"}, False),
])
def test_pending_sources_need_an_unseen_approval_on_the_same_words(approval, ok):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    plan = {"pending_sources": [{"what": "carried synthetic pool pool1", "rests_on": "owner_words:w1"}]}
    approval = {**approval, "card_sha256": "c", "sheet_sha256": "s"}     # release 14: the history, at its versions
    if ok:
        cards.check_pending("C0001", plan, [approval], "c", "s")
        return
    with pytest.raises(cards.CardError, match=r"^C0001: its set rests on the owner's words of w1, pending their review; "
                                              r"the card is not approved unseen on them"):
        cards.check_pending("C0001", plan, [approval], "c", "s")


def test_a_carried_pool_rests_on_the_owners_words_and_the_plan_says_so(sample_setup, tmp_path):
    """synthetic: Every synthetic picture can be re-made"""
    from test_carried_synth import _pool, _set

    from ghtr import trainset

    _words(sample_setup)
    _pool(sample_setup)
    path = sample_setup["records_root"] / "synthetic_carried.toml"
    text = path.read_text(encoding="utf-8")
    ts = _set(sample_setup, tmp_path)
    assert list(ts.plan)[0] == "pending_sources"
    assert ts.plan["pending_sources"] == [{"what": "carried synthetic pool pool1", "rests_on": "owner_words:w1"}]
    path.write_text(text.replace('source = "owner_words:w1"', 'source = "decision:D0001"'),
                    encoding="utf-8")                                         # a decision, not the owner's words
    with pytest.raises(trainset.TrainSetError, match="carried synthetic pool pool1 rests on no owner's words"):
        _set(sample_setup, tmp_path / "again")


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


def test_a_job_past_its_time_limit_is_failed(sample_setup):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue, release
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    child_pid = sample_setup["output_root"] / "child.pid"
    code = ("import subprocess, sys, time; "
            "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
            f"open({str(child_pid)!r}, 'w').write(str(c.pid)); time.sleep(60)")
    job = {"name": "slow", "kind": "other", "version": release.stamp(), "freeze": [], "wait_for": [],
           "time_limit_minutes": 0.05, "steps": [{"name": "sleep", "command": [sys.executable, "-c", code], "writes": []}]}
    queue.add(cfg, job)
    began = time.monotonic()
    assert queue.work_once(cfg, "cpu") == "slow"
    assert time.monotonic() - began < 30
    record = json.loads((sample_setup["output_root"] / "queue" / "failed" / "slow.json").read_text(encoding="utf-8"))
    assert record["reason"] == "time limit 0.05 min"
    pid = int(child_pid.read_text())
    time.sleep(0.2)
    alive = subprocess.run(["ps", "-o", "pid=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    if alive:
        os.kill(pid, signal.SIGKILL)
    assert alive == ""                                        # the step's children are gone too


@pytest.mark.parametrize("source, ok", [("owner_words:w1", True), ("decision:IMP-by-a-session", False)])
def test_label_method_sources(sample_setup, tmp_path, source, ok):
    """labels: A labelling method comes with its whole list of changes"""
    from datetime import datetime, timedelta, timezone

    from conftest import SAMPLE_INPUTS, cut_id, layout_box, stamp_for, sync_exports, write_config
    from ghtr import catalogue, trainset
    from ghtr.config import load

    _words(sample_setup)
    (sample_setup["records_root"] / "decisions" / "IMP-by-a-session.json").write_text(json.dumps(
        {"id": "IMP-by-a-session", "date": "2026-12-01", "decision": "made-up: a session chose this",
         "by": "a made-up session"}), encoding="utf-8")
    folder = sample_setup["data_root"] / "machine_labels"
    folder.mkdir()
    layout = sample_setup["data_root"] / "layout" / "docB" / "p1.json"
    data = json.loads(layout.read_text(encoding="utf-8"))
    data["lines"]["l02"] = layout_box("l02")
    layout.write_text(json.dumps(data), encoding="utf-8")
    row = {"line": "docB/p1/l02", "cut": cut_id(layout_box("l02")), "method": "base/1", "text": "მესამე",
           "agreement": None, "doubt": [], "writer": None, "guard": "kept"}
    blob = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    (folder / "base_1.jsonl").write_bytes(blob)
    (sample_setup["records_root"] / "label_methods.toml").write_text(
        '[methods."base/1"]\nkind = "base"\nthreshold = 0.0\nthreshold_source = "made-up: a base label"\n'
        f'changes = []\nsource = "{source}"\nfiles = {{ "base_1.jsonl" = "{hashlib.sha256(blob).hexdigest()}" }}\n',
        encoding="utf-8")
    config = write_config(tmp_path / "ghtr_lm.toml", sample_setup["roots"], {**SAMPLE_INPUTS,
                                                                              "machine_labels": ["read", "list"]})
    cfg = load(config)
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    stamp = stamp_for(home, tmp_path, now - timedelta(minutes=30))
    if not ok:
        with pytest.raises(catalogue.BuildStopped, match="label method base/1 rests on no owner's words"):
            catalogue.build(cfg, home, stamp, now)
        return
    cat = catalogue.build(cfg, home, stamp, now)
    params = {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}, "label_method": "base/1",
              "arbiter_masks": False, "card": "C0001", "card_sha256": "0" * 64}
    ts = trainset.build(cfg, cat, "lm-train", params, now)
    assert {"what": "label method base/1", "rests_on": "owner_words:w1"} in ts.plan["pending_sources"]


def test_card_approve_unseen_command(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards
    from ghtr.cli import main

    digest = _words(sample_setup)
    _ready(prepared, approve=False)
    capsys.readouterr()
    assert main(["card", "approve-unseen", "C0001", "--owner-words", "w1", "--via", "the sample (written by the test)",
                 "--config", str(sample_setup["config"])]) == 0
    out = capsys.readouterr().out
    assert "card C0001: approved unseen, on the owner's words of w1, for review in the morning" in out
    assert digest[:12] in out
    assert cards.latest_approval(prepared["cfg"], "C0001")["kind"] == "unseen"
    assert main(["card", "approve-unseen", "C0001", "--owner-words", "w9", "--via", "x",
                 "--config", str(sample_setup["config"])]) == 2      # release 33: refused before the command runs
