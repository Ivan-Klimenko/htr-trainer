"""The job queue (spec queue): every GPU job, and the rehearsal's job, runs from a job file through one queue.

The queue is a folder of job files by state: pending, running, done, failed, held (one <job>.json each), with one log per
job. A worker takes the oldest pending job whose awaited jobs are done, runs its preflight, then its steps in order. A
step fails the job when it exits non-zero, when it exits 0 without writing the files the job file names for it, or when
a frozen file changed during it; no later step runs. Only processes the queue started can be stopped.
"""
import hashlib
import json
import os
import signal
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, cards, testset
from .roots import queue_home, records_home

STATES = ("pending", "running", "done", "failed", "held")
KINDS = ("training", "reading", "other")


class QueueError(Exception):
    pass


def folder(cfg, state):
    path = queue_home(cfg) / state
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_path(cfg, name):
    path = queue_home(cfg) / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path / f"{name}.log"


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest() if Path(path).is_file() else None


def find(cfg, name):
    """(state, record) of a job, or (None, None)."""
    for state in STATES:
        path = folder(cfg, state) / f"{name}.json"
        if path.is_file():
            return state, json.loads(path.read_text(encoding="utf-8"))
    return None, None


def save(cfg, state, record):
    path = folder(cfg, state) / f"{record['name']}.json"
    staged = path.with_name(f".{path.name}.tmp")
    staged.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(staged, path)


def move(cfg, record, old, new):
    save(cfg, new, record)
    (folder(cfg, old) / f"{record['name']}.json").unlink()


def status(cfg):
    """state -> job names, oldest first."""
    out = {}
    for state in STATES:
        records = [json.loads(p.read_text(encoding="utf-8")) for p in folder(cfg, state).glob("*.json")]
        out[state] = [r["name"] for r in sorted(records, key=lambda r: r["added_at"])]
    return out


def add(cfg, job):
    """Add a job file to the pending jobs, with the hashes of its frozen files as they are now."""
    name = job["name"]
    if find(cfg, name)[0]:
        raise QueueError(f"job {name} is already in the queue")
    if job.get("kind") not in KINDS:
        raise QueueError(f"job {name}: kind must be one of {', '.join(KINDS)}")
    if job["kind"] == "training" and not job.get("card"):
        raise QueueError(f"job {name}: a training job names its card")
    for other in job.get("wait_for", []):
        if not find(cfg, other)[0]:
            raise QueueError(f"job {name} waits for {other}, which is not in the queue")
    record = {**job, "added_at": now(), "frozen": {f: sha256(f) for f in job.get("freeze", [])}, "steps_run": []}
    save(cfg, "pending", record)
    return name


def hold(cfg, name):
    state, record = find(cfg, name)
    if state != "pending":
        raise QueueError(f"job {name} is {state or 'not in the queue'}, not pending")
    move(cfg, record, "pending", "held")


def frozen_changes(record):
    return [{"file": f, "before": h, "after": sha256(f)} for f, h in record["frozen"].items() if sha256(f) != h]


def preflight(cfg, record):
    """-> None, or the reason the job may not start."""
    if record["version"] != __version__:
        return f"the job names version {record['version']}, the installed version is {__version__}"
    changes = frozen_changes(record)
    if changes:
        return f"frozen file changed: {changes[0]['file']}"
    try:
        testset.check_registry(records_home(cfg, "tests"))
        if record.get("card"):
            cards.preflight(cfg, record["card"])
    except (testset.TestSetError, cards.CardError) as e:
        return str(e)
    return None


def next_job(cfg):
    done = set(status(cfg)["done"])
    for name in status(cfg)["pending"]:
        _, record = find(cfg, name)
        if all(other in done for other in record.get("wait_for", [])):
            return record
    return None


def run_step(cfg, record, step, log):
    """Run one step as a child process, its pid in the running record; -> exit status."""
    with log.open("a", encoding="utf-8") as out:
        process = subprocess.Popen(step["command"], stdout=out, stderr=subprocess.STDOUT)
        record["pid"], record["step"] = process.pid, step["name"]
        save(cfg, "running", record)
        return process.wait()


def finish(cfg, record, gpu, code, reason=None):
    record.update({"exit": code, "ended_at": now(), "pid": None})
    if reason:
        record["reason"] = reason
    with log_path(cfg, record["name"]).open("a", encoding="utf-8") as log:
        log.write(f"job {record['name']} gpu {gpu} version {__version__} exit {code}\n")
    move(cfg, record, "running", "done" if code == 0 and not reason else "failed")


def work_once(cfg, gpu):
    """Run the oldest pending job that may start; -> its name, or None when nothing may start."""
    record = next_job(cfg)
    if record is None:
        return None
    log = log_path(cfg, record["name"])
    log.write_text(f"job {record['name']} gpu {gpu} version {__version__} start\n", encoding="utf-8")
    record.update({"gpu": gpu, "started_at": now()})
    move(cfg, record, "pending", "running")
    reason = preflight(cfg, record)
    if reason:
        finish(cfg, record, gpu, 1, f"preflight: {reason}")
        return record["name"]
    for step in record["steps"]:
        record["steps_run"].append(step["name"])
        code = run_step(cfg, record, step, log)
        if (queue_home(cfg) / "stops" / record["name"]).exists():
            finish(cfg, record, gpu, code or 1, "stopped by ghtr queue stop")
            return record["name"]
        if code != 0:
            finish(cfg, record, gpu, code)
            return record["name"]
        missing = [f for f in step.get("writes", []) if not Path(f).exists()]
        if missing:
            finish(cfg, record, gpu, 1, f"step {step['name']} exited 0 without writing {missing[0]}")
            return record["name"]
        changes = frozen_changes(record)
        if changes:
            record["frozen_changes"] = changes
            with log.open("a", encoding="utf-8") as out:
                out.writelines(f"frozen file changed: {c['file']} {c['before']} -> {c['after']}\n" for c in changes)
            finish(cfg, record, gpu, 1, f"frozen file changed: {changes[0]['file']}")
            return record["name"]
    finish(cfg, record, gpu, 0)
    return record["name"]


def stop(cfg, name):
    """Stop a running job's current step: only through the pid the queue recorded for it."""
    state, record = find(cfg, name)
    if state != "running" or not record.get("pid"):
        raise QueueError(f"job {name} is not running a step")
    marks = queue_home(cfg) / "stops"
    marks.mkdir(parents=True, exist_ok=True)
    (marks / name).write_text(now(), encoding="utf-8")
    os.kill(record["pid"], signal.SIGTERM)


def stop_pid(cfg, pid):
    """Stop a process by pid, only if the queue started it."""
    for name in status(cfg)["running"]:
        _, record = find(cfg, name)
        if record.get("pid") == pid:
            return stop(cfg, name)
    raise QueueError(f"pid {pid} was not started by this queue")
