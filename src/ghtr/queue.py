"""The job queue (spec queue): every GPU job, and the rehearsal's job, runs from a job file through one queue.

The queue is a folder of job files by state: pending, running, done, failed, held (one <job>.json each), with one log per
job. A worker claims the oldest pending job whose awaited jobs are done (one atomic rename, so two workers never take
the same job), runs its preflight, then its steps in order on its device. A step fails the job when it exits non-zero,
when it exits 0 without writing the files the job file names for it, or when a frozen file changed during it; no later
step runs, and the other jobs of its package are stopped. Only processes the queue started can be stopped, checked by
their start time; a job whose worker died is failed, never re-run; a job waiting on a failed job is held.
"""
import hashlib
import json
import os
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from . import cards, release, sealed, testset
from .roots import queue_home, records_home

STATES = ("pending", "running", "done", "failed", "held")
CLAIM_GRACE_SECONDS = 60     # a named value: a just-claimed job has no worker identity for this long at most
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


def process_started(pid):
    """When a process started, as the system says (None if there is no such process)."""
    if not pid:
        return None
    out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True)
    return out.stdout.strip() or None


def recover(cfg):
    """A running job whose worker is gone is failed with the step it died in; it is never re-run."""
    for path in folder(cfg, "running").glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            age = time.time() - path.stat().st_mtime
        except FileNotFoundError:
            continue
        if record.get("worker_pid"):
            dead = process_started(record["worker_pid"]) != record.get("worker_started")
        else:
            dead = age > CLAIM_GRACE_SECONDS          # claimed, but no worker ever wrote its identity
        if dead:
            record.update({"exit": None, "ended_at": now(), "pid": None,
                           "reason": f"the worker died during step {record.get('step')}"})
            move(cfg, record, "running", "failed")


def status(cfg):
    """state -> job names, oldest first (after failing jobs whose worker died)."""
    recover(cfg)
    where = {}                                   # job name -> (state, record); each job reported once
    for state in STATES:
        for p in folder(cfg, state).glob("*.json"):
            try:
                where[p.stem] = (state, json.loads(p.read_text(encoding="utf-8")))
            except FileNotFoundError:            # moved between the listing and the read: look it up where it is now
                now_state, record = find(cfg, p.stem)
                if now_state:
                    where[p.stem] = (now_state, record)
    out = {state: [] for state in STATES}
    for name, (state, record) in sorted(where.items(), key=lambda x: x[1][1]["added_at"]):
        out[state].append(name)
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
    if record["version"] != release.stamp():
        return f"the job names version {record['version']}, the installed code is {release.stamp()}"
    why = release.refusal(cfg)
    if why:
        return why
    version = record.get("test_version")
    if version and version in sealed.sealed(cfg) and sealed.opening_for(cfg, version, record["name"]) is None:
        return f"the job reaches the sealed test {version}, and no opening record names it"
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


def waiting(cfg, record, states):
    """-> None if the job may start, "wait" if it waits, or the reason it must be held."""
    for other in record.get("wait_for", []):
        if other in states["failed"]:
            return f"waiting on {other}, which failed"
        if other not in states["done"]:
            return "wait"
    if not all(Path(f).exists() for f in record.get("wait_for_files", [])):
        return "wait"
    return None


def claim(cfg):
    """Take the oldest pending job that may start, by one atomic rename; -> its record, or None."""
    states = status(cfg)
    for name in states["pending"]:
        path = folder(cfg, "pending") / f"{name}.json"
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue
        verdict = waiting(cfg, record, states)
        if verdict == "wait":
            continue
        if verdict:
            record["reason"] = verdict
            try:
                os.rename(path, folder(cfg, "held") / path.name)
            except FileNotFoundError:
                continue
            save(cfg, "held", record)
            continue
        try:
            os.rename(path, folder(cfg, "running") / path.name)
        except FileNotFoundError:
            continue                      # another worker took it: look again
        return record
    return None


DEVICE = "GHTR_DEVICE"     # the physical GPU (or cpu) the queue gave the running job; inherited by everything inside it


def device_for(requested):
    """One meaning of device: the physical GPU the queue gave the job. Inside a job the job's device is taken and
    another is refused; outside a job one must be given (a GPU index, or cpu)."""
    inherited = os.environ.get(DEVICE)
    if inherited:
        if requested in (None, inherited):
            return inherited
        raise QueueError(f"device {requested} asked inside a job given device {inherited}")
    if requested is None:
        raise QueueError("no device given (a GPU index, or cpu)")
    return str(requested)


def run_step(cfg, record, step, log, device):
    """Run one step as a child process on the worker's device, its pid and start time recorded; -> exit status."""
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": device, DEVICE: record["gpu"]}
    with log.open("a", encoding="utf-8") as out:
        process = subprocess.Popen(step["command"], stdout=out, stderr=subprocess.STDOUT, env=env,
                                   start_new_session=True)       # its own process group: a stop ends its children
        record.update({"pid": process.pid, "pid_started": process_started(process.pid), "step": step["name"]})
        save(cfg, "running", record)
        limit = record.get("time_limit_minutes")
        if limit is None:
            return process.wait()
        left = max(0.0, record.setdefault("_deadline", time.monotonic() + float(limit) * 60) - time.monotonic())
        try:
            return process.wait(timeout=left)
        except subprocess.TimeoutExpired:                    # the time limit: the step's whole process group ends
            record["_time_limited"] = True
            os.killpg(process.pid, signal.SIGTERM)
            try:
                return process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                return process.wait()


def judge(cfg, record, step, code, log):
    """-> (exit, reason) when the step ends the job, else None."""
    if record.pop("_time_limited", False):
        return code or 1, f"time limit {record['time_limit_minutes']} min"
    if (queue_home(cfg) / "stops" / record["name"]).exists():
        return code or 1, "stopped by ghtr queue stop"
    if code is not None and code < 0:              # release 17: a signal death in plain words
        try:
            name = signal.Signals(-code).name
        except ValueError:
            name = "unknown signal"
        return code, f"ended without a result: killed by signal {-code} ({name})"
    if code != 0:
        return code, None
    missing = [f for f in step.get("writes", []) if not Path(f).exists()]
    if missing:
        return 1, f"step {step['name']} exited 0 without writing {missing[0]}"
    changes = frozen_changes(record)
    if changes:
        record["frozen_changes"] = changes
        with log.open("a", encoding="utf-8") as out:
            out.writelines(f"frozen file changed: {c['file']} {c['before']} -> {c['after']}\n" for c in changes)
        return 1, f"frozen file changed: {changes[0]['file']}"
    return None


def finish(cfg, record, gpu, code, reason=None):
    record.update({"exit": code, "ended_at": now(), "pid": None})
    if reason:
        record["reason"] = reason
    with log_path(cfg, record["name"]).open("a", encoding="utf-8") as log:
        log.write(f"job {record['name']} gpu {gpu} version {release.stamp()} exit {code}"
                  + (f": {reason}" if reason else "") + "\n")
    failed = code != 0 or bool(reason)
    move(cfg, record, "running", "failed" if failed else "done")
    if failed and record.get("package"):
        stop_package(cfg, record)


def stop_package(cfg, failed):
    """A fault in one job of a package stops the others: pending ones are failed, running ones are stopped."""
    reason = f"stopped: {failed['name']} of package {failed['package']} failed"
    for state in ("pending", "running"):
        for name in status(cfg)[state]:
            _, record = find(cfg, name)
            if record is None or record.get("package") != failed["package"]:
                continue
            if state == "pending":
                record.update({"reason": reason, "exit": None, "ended_at": now()})
                move(cfg, record, "pending", "failed")
            elif record.get("pid"):
                stop(cfg, name)


def work_once(cfg, gpu):
    """Run the oldest pending job that may start; -> its name, or None when nothing may start."""
    gpu = device_for(gpu)
    record = claim(cfg)
    if record is None:
        return None
    device = "" if gpu == "cpu" else str(gpu)
    log = log_path(cfg, record["name"])
    log.write_text(f"job {record['name']} gpu {gpu} version {release.stamp()} start\n", encoding="utf-8")
    record.update({"gpu": gpu, "device": device, "started_at": now(), "worker_pid": os.getpid(),
                   "worker_started": process_started(os.getpid())})
    save(cfg, "running", record)
    reason = preflight(cfg, record)
    if reason:
        finish(cfg, record, gpu, 1, f"preflight: {reason}")
        return record["name"]
    for step in record["steps"]:
        record["steps_run"].append(step["name"])
        code = run_step(cfg, record, step, log, device)
        ended = judge(cfg, record, step, code, log)
        if ended:
            finish(cfg, record, gpu, *ended)
            return record["name"]
    finish(cfg, record, gpu, 0)
    return record["name"]


def stop(cfg, name):
    """Stop a running job's current step: only the process the queue started, checked by its start time."""
    state, record = find(cfg, name)
    if state != "running" or not record.get("pid"):
        raise QueueError(f"job {name} is not running a step")
    if process_started(record["pid"]) != record.get("pid_started"):
        raise QueueError(f"pid {record['pid']} is not the process this queue started (its start time differs)")
    marks = queue_home(cfg) / "stops"
    marks.mkdir(parents=True, exist_ok=True)
    (marks / name).write_text(now(), encoding="utf-8")
    os.killpg(record["pid"], signal.SIGTERM)


def stop_pid(cfg, pid):
    """Stop a process by pid, only if the queue started it."""
    for name in status(cfg)["running"]:
        _, record = find(cfg, name)
        if record.get("pid") == pid:
            return stop(cfg, name)
    raise QueueError(f"pid {pid} was not started by this queue")
