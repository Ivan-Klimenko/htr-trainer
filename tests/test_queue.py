"""queue: Every GPU job goes through one queue; Preflight before a job starts; Files a job uses are frozen while it runs;
Only own processes are stopped; Jobs that must not share a GPU wait. rehearsal: The rehearsal runs the queued job itself.

The queue lives in <output root>/queue/ as files: pending/, running/, done/, failed/, held/ (one <job>.json each) and
logs/<job>.log. A job file names its steps (each a command and the files it must write), its kind, its version, the
card a training or reading job runs under, the files to freeze and the jobs it waits for. `queue.add(cfg, job)` adds it;
`queue.work_once(cfg, gpu)` takes the oldest pending job that is not waiting, runs preflight, then each step in order;
a step that exits non-zero, or exits 0 without writing its files, fails the job at that step. The log's first and last
lines name the job, its GPU, its version and (last) its exit. The hashes of the frozen files are taken when the job is
added; a change while it waits fails its preflight, a change during a step fails the job after that step.
"""
import json
import os
import sys
import threading
import time

import pytest

PY = sys.executable


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


def _job(name, steps, **extra):
    from ghtr import release

    return {"name": name, "kind": "other", "version": release.stamp(), "steps": steps, "freeze": [], "wait_for": [],
            **extra}


def _step(name, code, writes=()):
    return {"name": name, "command": [PY, "-c", code], "writes": list(writes)}


def _home(sample_setup):
    return sample_setup["output_root"] / "queue"


def _record(sample_setup, state, name):
    return json.loads((_home(sample_setup) / state / f"{name}.json").read_text(encoding="utf-8"))


# --- One queue ------------------------------------------------------------------------------------------------------

def test_queue_runs_job_and_records_exit(sample_setup, tmp_path):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue, release

    out = tmp_path / "made.txt"
    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("j1", [_step("make", f"open({str(out)!r}, 'w').write('x')", [str(out)])]))
    assert queue.status(cfg)["pending"] == ["j1"]
    assert queue.work_once(cfg, "cpu") == "j1"
    assert queue.status(cfg)["done"] == ["j1"] and _record(sample_setup, "done", "j1")["exit"] == 0
    log = (_home(sample_setup) / "logs" / "j1.log").read_text(encoding="utf-8").splitlines()
    assert log[0] == f"job j1 gpu cpu version {release.stamp()} start"
    assert log[-1] == f"job j1 gpu cpu version {release.stamp()} exit 0"


def test_failed_step_fails_the_job_and_the_next_starts(sample_setup):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("bad", [_step("train", "raise SystemExit(3)"), _step("read", "pass")]))
    queue.add(cfg, _job("good", [_step("only", "pass")]))
    assert queue.work_once(cfg, "cpu") == "bad"
    record = _record(sample_setup, "failed", "bad")
    assert (record["exit"], record["step"]) == (3, "train")
    assert "read" not in record["steps_run"]
    assert queue.work_once(cfg, "cpu") == "good"
    assert queue.status(cfg)["done"] == ["good"]


def test_rehearsal_runs_job_end_to_end(sample_setup, tmp_path):
    """rehearsal: The rehearsal runs the queued job itself
    Known-bad: a planted fault in a step after training"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    reads = tmp_path / "reads.jsonl"
    queue.add(cfg, _job("r30", [_step("train", "pass"),
                                _step("read", "pass", [str(reads)]),          # known-bad: exits 0, writes nothing
                                _step("score", "pass")]))
    queue.work_once(cfg, "cpu")
    record = _record(sample_setup, "failed", "r30")
    assert record["step"] == "read"
    assert record["reason"] == f"step read exited 0 without writing {reads}"
    assert record["steps_run"] == ["train", "read"]


def test_known_bad_job_added_twice(sample_setup):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("j1", [_step("only", "pass")]))
    with pytest.raises(queue.QueueError, match="job j1 is already in the queue"):
        queue.add(cfg, _job("j1", [_step("only", "pass")]))


# --- Preflight ------------------------------------------------------------------------------------------------------

def test_preflight_refuses(sample_setup):
    """queue: Preflight before a job starts"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("train1", [_step("train", "pass")], kind="training", card="C0001"))
    queue.work_once(cfg, "cpu")
    record = _record(sample_setup, "failed", "train1")
    assert record["reason"] == "preflight: C0001 has no approval record" and record["steps_run"] == []
    queue.add(cfg, _job("old", [_step("only", "pass")], version="0.0.0-other"))
    queue.work_once(cfg, "cpu")
    assert _record(sample_setup, "failed", "old")["reason"].startswith("preflight: the job names version 0.0.0-other")


def test_known_bad_training_job_without_a_card(sample_setup):
    """queue: Preflight before a job starts
    Known-bad: a training job with no approval row"""
    from ghtr import queue

    with pytest.raises(queue.QueueError, match="a training job names its card"):
        queue.add(_cfg(sample_setup), _job("t", [_step("train", "pass")], kind="training"))


# --- Frozen files ---------------------------------------------------------------------------------------------------

def test_freeze_watch_reports_change(sample_setup, tmp_path):
    """queue: Files a job uses are frozen while it runs
    Known-bad: a configuration file edited mid-run"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    frozen = tmp_path / "settings.toml"
    frozen.write_text("steps = 20\n", encoding="utf-8")
    queue.add(cfg, _job("j", [_step("edit", f"open({str(frozen)!r}, 'w').write('steps = 30\\n')"),
                              _step("after", "pass")], freeze=[str(frozen)]))
    queue.work_once(cfg, "cpu")
    record = _record(sample_setup, "failed", "j")
    assert record["reason"] == f"frozen file changed: {frozen}" and record["steps_run"] == ["edit"]
    [change] = record["frozen_changes"]
    assert change["file"] == str(frozen) and change["before"] != change["after"] and len(change["after"]) == 64
    assert f"frozen file changed: {frozen}" in (_home(sample_setup) / "logs" / "j.log").read_text(encoding="utf-8")


def test_frozen_file_changed_while_pending(sample_setup, tmp_path):
    """queue: Files a job uses are frozen while it runs"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    frozen = tmp_path / "settings.toml"
    frozen.write_text("steps = 20\n", encoding="utf-8")
    queue.add(cfg, _job("j", [_step("only", "pass")], freeze=[str(frozen)]))
    frozen.write_text("steps = 30\n", encoding="utf-8")
    queue.work_once(cfg, "cpu")
    record = _record(sample_setup, "failed", "j")
    assert record["reason"] == f"preflight: frozen file changed: {frozen}" and record["steps_run"] == []


# --- Own processes only ---------------------------------------------------------------------------------------------

def test_stop_only_own_process(sample_setup):
    """queue: Only own processes are stopped
    Known-bad: a stop by process name"""
    import os

    from ghtr import queue

    cfg = _cfg(sample_setup)
    with pytest.raises(queue.QueueError, match=f"pid {os.getpid()} was not started by this queue"):
        queue.stop_pid(cfg, os.getpid())
    queue.add(cfg, _job("long", [_step("sleep", "import time; time.sleep(30)")]))
    worker = threading.Thread(target=queue.work_once, args=(cfg, "cpu"))
    worker.start()
    for _ in range(100):
        if (_home(sample_setup) / "running" / "long.json").is_file() and _record(sample_setup, "running", "long").get("pid"):
            break
        time.sleep(0.05)
    queue.stop(cfg, "long")
    worker.join(timeout=60)                    # release 33 review: headroom under a loaded parallel suite
    assert not worker.is_alive(), "the worker did not end within 60 s of the stop"
    record = _record(sample_setup, "failed", "long")
    assert record["reason"] == "stopped by ghtr queue stop" and record["step"] == "sleep"


# --- Waiting --------------------------------------------------------------------------------------------------------

def test_job_waits_for_named_jobs(sample_setup):
    """queue: Jobs that must not share a GPU wait"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("train", [_step("only", "pass")]))
    queue.add(cfg, _job("train2", [_step("only", "pass")]))
    queue.add(cfg, _job("read", [_step("only", "pass")], wait_for=["train2"]))
    order = [queue.work_once(cfg, "cpu") for _ in range(3)]
    assert order == ["train", "train2", "read"]


def test_waiting_job_is_skipped_until_its_record_exists(sample_setup):
    """queue: Jobs that must not share a GPU wait"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("first", [_step("only", "pass")]))
    queue.add(cfg, _job("late", [_step("only", "pass")]))
    queue.add(cfg, _job("read", [_step("only", "pass")], wait_for=["late"]))
    queue.hold(cfg, "late")
    assert queue.work_once(cfg, "cpu") == "first"
    assert queue.work_once(cfg, "cpu") is None                       # read waits; late is held
    assert queue.status(cfg)["pending"] == ["read"]


def test_known_bad_wait_for_an_unknown_job(sample_setup):
    """queue: Jobs that must not share a GPU wait"""
    from ghtr import queue

    with pytest.raises(queue.QueueError, match="job read waits for nojob, which is not in the queue"):
        queue.add(_cfg(sample_setup), _job("read", [_step("only", "pass")], wait_for=["nojob"]))


# --- Review notes of link 8a (htr-e8) -------------------------------------------------------------------------------



def test_two_workers_take_a_job_once(sample_setup, tmp_path):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    marks = tmp_path / "runs.txt"
    queue.add(cfg, _job("once", [_step("mark", f"open({str(marks)!r}, 'a').write('ran;')")]))
    results, start = [], threading.Barrier(2)

    def worker(gpu):
        start.wait()
        results.append(queue.work_once(cfg, gpu))

    threads = [threading.Thread(target=worker, args=(g,)) for g in ("0", "1")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)                     # release 33 review: headroom under a loaded parallel suite
    assert not any(t.is_alive() for t in threads), "a worker did not end within 60 s"
    assert marks.read_text(encoding="utf-8") == "ran;"                 # the step ran exactly once
    assert sorted(results, key=str) == [None, "once"]


def test_known_bad_recorded_pid_now_another_process(sample_setup):
    """queue: Only own processes are stopped"""
    import subprocess

    from ghtr import queue

    cfg = _cfg(sample_setup)
    stranger = subprocess.Popen([PY, "-c", "import time; time.sleep(30)"])
    try:
        record = {**_job("ghost", [_step("sleep", "pass")]), "added_at": "2026-01-01T00:00:00+00:00",
                  "frozen": {}, "steps_run": ["sleep"], "step": "sleep", "pid": stranger.pid,
                  "pid_started": "Thu Jan  1 00:00:00 1970", "worker_pid": os.getpid(),
                  "worker_started": queue.process_started(os.getpid())}
        queue.save(cfg, "running", record)
        with pytest.raises(queue.QueueError, match=f"pid {stranger.pid} is not the process this queue started"):
            queue.stop(cfg, "ghost")
        assert stranger.poll() is None                                  # nothing was signalled
    finally:
        stranger.kill()
        stranger.wait()


def test_dead_worker_leaves_no_job_running(sample_setup):
    """queue: Every GPU job goes through one queue"""
    import subprocess

    from ghtr import queue

    cfg = _cfg(sample_setup)
    gone = subprocess.Popen([PY, "-c", "pass"])
    gone.wait()
    record = {**_job("orphan", [_step("train", "pass")]), "added_at": "2026-01-01T00:00:00+00:00", "frozen": {},
              "steps_run": ["train"], "step": "train", "pid": None, "worker_pid": gone.pid,
              "worker_started": "Thu Jan  1 00:00:00 1970"}
    queue.save(cfg, "running", record)
    assert queue.status(cfg)["failed"] == ["orphan"]
    assert _record(sample_setup, "failed", "orphan")["reason"] == "the worker died during step train"


def test_job_waiting_on_a_failed_job_is_held(sample_setup):
    """queue: Jobs that must not share a GPU wait"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("train", [_step("only", "raise SystemExit(2)")]))
    queue.add(cfg, _job("read", [_step("only", "pass")], wait_for=["train"]))
    assert queue.work_once(cfg, "cpu") == "train"
    assert queue.work_once(cfg, "cpu") is None
    assert queue.status(cfg)["held"] == ["read"]
    assert _record(sample_setup, "held", "read")["reason"] == "waiting on train, which failed"


@pytest.mark.parametrize("gpu, seen", [("1", "1"), ("cpu", "")])
def test_step_gets_the_workers_device(sample_setup, tmp_path, gpu, seen):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    out = tmp_path / "device.txt"
    queue.add(cfg, _job("dev", [_step("show", "import os; open(%r, 'w').write(os.environ['CUDA_VISIBLE_DEVICES'])"
                                      % str(out), [str(out)])]))
    queue.work_once(cfg, gpu)
    assert out.read_text(encoding="utf-8") == seen
    assert _record(sample_setup, "done", "dev")["device"] == seen


def test_the_device_is_the_physical_gpu_and_is_inherited(sample_setup, tmp_path, monkeypatch):
    """queue: Every GPU job goes through one queue

    The device is the physical GPU the queue gave the job, set once for its steps (GHTR_DEVICE and
    CUDA_VISIBLE_DEVICES) and recorded. Inside a job a worker or a rehearsal takes the job's device; asking for another
    is refused with both named; outside a job a device must be given."""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    out = tmp_path / "env.txt"
    queue.add(cfg, _job("dev", [_step("show", "import os; open(%r, 'w').write(os.environ['GHTR_DEVICE'] + '|' + "
                                              "os.environ['CUDA_VISIBLE_DEVICES'])" % str(out), [str(out)])]))
    queue.work_once(cfg, "1")
    assert out.read_text(encoding="utf-8") == "1|1"
    assert _record(sample_setup, "done", "dev")["device"] == "1"
    monkeypatch.setenv("GHTR_DEVICE", "1")
    assert queue.device_for(None) == "1" and queue.device_for("1") == "1"
    with pytest.raises(queue.QueueError, match="device 0 asked inside a job given device 1"):
        queue.device_for("0")
    queue.add(cfg, _job("inner", [_step("only", "pass")]))
    with pytest.raises(queue.QueueError, match="device 0 asked inside a job given device 1"):
        queue.work_once(cfg, "0")
    monkeypatch.delenv("GHTR_DEVICE")
    assert queue.device_for("0") == "0"
    with pytest.raises(queue.QueueError, match="no device given"):
        queue.device_for(None)


# --- The last two races (htr-e8; built with link 8b) ----------------------------------------------------------------


def test_fresh_claim_without_worker_is_not_dead(sample_setup):
    """queue: Every GPU job goes through one queue"""
    from ghtr import queue

    cfg = _cfg(sample_setup)
    record = {**_job("fresh", [_step("train", "pass")]), "added_at": "2026-01-01T00:00:00+00:00", "frozen": {},
              "steps_run": []}
    queue.save(cfg, "running", record)
    assert queue.status(cfg)["running"] == ["fresh"]                    # just claimed: no worker identity yet
    path = _home(sample_setup) / "running" / "fresh.json"
    old = time.time() - queue.CLAIM_GRACE_SECONDS - 1
    os.utime(path, (old, old))
    assert queue.status(cfg)["failed"] == ["fresh"]
    assert _record(sample_setup, "failed", "fresh")["reason"] == "the worker died during step None"


def test_stop_ends_the_steps_children_too(sample_setup, tmp_path):
    """queue: Only own processes are stopped"""
    import signal
    import subprocess

    from ghtr import queue

    cfg = _cfg(sample_setup)
    child_pid = tmp_path / "child.pid"
    code = ("import subprocess, sys, time; "
            f"c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']); "
            f"open({str(child_pid)!r}, 'w').write(str(c.pid)); time.sleep(60)")
    queue.add(cfg, _job("family", [_step("parent", code)]))
    worker = threading.Thread(target=queue.work_once, args=(cfg, "cpu"))
    worker.start()
    for _ in range(400):                       # the child's pid file and the queue's record of the step, both
        state, record = queue.find(cfg, "family")
        if child_pid.exists() and child_pid.read_text() and state == "running" and record.get("pid"):
            break
        time.sleep(0.05)
    queue.stop(cfg, "family")
    worker.join(timeout=60)                    # release 33 review: headroom under a loaded parallel suite
    assert not worker.is_alive(), "the worker did not end within 60 s of the stop"
    pid = int(child_pid.read_text())
    time.sleep(0.2)
    alive = subprocess.run(["ps", "-o", "pid=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    if alive:
        os.kill(pid, signal.SIGKILL)
    assert alive == ""



def test_a_record_moved_during_a_listing_is_reported_once_where_it_is(sample_setup, monkeypatch):
    """queue: Every GPU job goes through one queue

    A worker may move a record (running -> done) between the listing and the read; the job is looked up once more and
    reported exactly once, in the state where it now is."""
    import pathlib

    from ghtr import queue

    cfg = _cfg(sample_setup)
    queue.add(cfg, _job("moving", [_step("only", "pass")]))
    record = _record(sample_setup, "pending", "moving")
    queue.move(cfg, record, "pending", "running")
    real = pathlib.Path.read_text
    moved = {"done": False}

    def read_text(self, *args, **kwargs):
        if self.name == "moving.json" and self.parent.name == "running" and not moved["done"]:
            moved["done"] = True
            queue.move(cfg, json.loads(real(self, *args, **kwargs)), "running", "done")
            raise FileNotFoundError(str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "read_text", read_text)
    got = queue.status(cfg)
    assert moved["done"]
    assert sum(names.count("moving") for names in got.values()) == 1 and got["done"] == ["moving"]
