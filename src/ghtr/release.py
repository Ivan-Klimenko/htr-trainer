"""Releases (spec release): one numbered release on both machines, every record names the code that made it, and no
uncommitted code makes a record of truth.

The stamp is one string for what the running code is: the number for a release install (its wheel's build record says
tag v<number> on a clean tree, and every installed package file still matches the record), otherwise
<number>+unreleased.<commit prefix>[.dirty][.modified]. Every record carries it under "package".

Unreleased code may run only inside a sandbox: a configuration that says why (`unreleased_code = "<why>"`) and whose
four roots each hold the marker file this package writes when it makes a sandbox (the packaged sample's machine, the
rehearsal's own roots, the tests' roots). The doors that make records of truth (a registered test version, a card
approval, an applied import, an official read-out, the best model) and the queue ask `require` first.
"""
import hashlib
import json
import shutil
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass, field
from importlib.metadata import version as installed_number
from pathlib import Path

from .config import ROOTS

RECORD = "_build.json"
MARK = ".ghtr-sandbox"


class ReleaseError(Exception):
    pass


@dataclass(frozen=True)
class Identity:
    number: str
    release: bool
    commit: str
    dirty: bool
    tag: str | None
    why: str | None                                  # why it is not a release (None for a release)
    differing: tuple = field(default=())             # installed files that differ from the build record
    stamp: str = ""


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _git(folder, *args):
    try:
        done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.strip() if done.returncode == 0 else None


def _differing(package_dir, files):
    """Installed package files that are missing, changed, or not in the record (compiled caches aside)."""
    out = []
    for name, digest in files.items():
        path = package_dir / name.split("/", 1)[1]
        if not path.is_file() or sha256(path) != digest:
            out.append(name)
    for path in package_dir.rglob("*"):
        rel = "ghtr/" + path.relative_to(package_dir).as_posix()
        if (path.is_file() and rel not in files and path.name != RECORD and "__pycache__" not in path.parts
                and path.suffix != ".pyc"):
            out.append(rel)
    return tuple(sorted(out))


def _stamp(number, commit, dirty, modified):
    return f"{number}+unreleased.{commit[:12]}" + (".dirty" if dirty else "") + (".modified" if modified else "")


def identity(package_dir=None, number=None):
    """What the code in `package_dir` (default: this package) is."""
    package_dir = Path(package_dir or Path(__file__).resolve().parent)
    number = number or installed_number("ghtr")
    record_path = package_dir / RECORD
    if record_path.is_file():
        record = json.loads(record_path.read_text(encoding="utf-8"))
        differing = _differing(package_dir, record["files"])
        commit, dirty, tag = record["commit"], record["dirty"], record["tag"]
        if differing:
            why = "installed files differ from the release"
        elif dirty:
            why = "built from uncommitted changes"
        elif tag != f"v{number}" or record["number"] != number:
            why = f"built from a commit without the tag v{number}"
        else:
            return Identity(number, True, commit, False, tag, None, (), number)
        return Identity(number, False, commit, dirty, tag, why, differing,
                        _stamp(number, commit, dirty, bool(differing)))
    commit = _git(package_dir, "rev-parse", "HEAD")
    if commit is None:
        return Identity(number, False, "unknown", False, None, "no build record and no checkout", (),
                        _stamp(number, "unknown", False, False))
    dirty = _git(package_dir, "status", "--porcelain") != ""
    why = "uncommitted changes in the checkout" if dirty else "an install from a checkout, not a release"
    return Identity(number, False, commit, dirty, None, why, (), _stamp(number, commit, dirty, False))


_CURRENT = []


def current():
    """This process's code, worked out once."""
    if not _CURRENT:
        _CURRENT.append(identity())
    return _CURRENT[0]


def stamp():
    return current().stamp


# --- sandboxes and the doors ----------------------------------------------------------------------------------------

def mark_sandbox(folder, purpose):
    """Mark a folder this package made as a sandbox (never a machine's real roots)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / MARK).write_text(f"a sandbox made by ghtr for {purpose}\n", encoding="utf-8")
    return folder


def in_sandbox(path):
    path = Path(path).resolve()
    return any((p / MARK).is_file() for p in (path, *path.parents))


def refusal(cfg=None, where=None):
    """None if the running code may make records here; else why not."""
    code = current()
    if code.release:
        return None
    if cfg is not None:
        if not getattr(cfg, "unreleased_code", None):
            return (f"not a release install ({code.stamp}: {code.why}), and this configuration does not say why "
                    "unreleased code may run here")
        real = [name for name in ROOTS if not in_sandbox(getattr(cfg, name))]
        if real:
            return f"unreleased code may not run on real records ({code.stamp}; not a sandbox: {', '.join(real)})"
    if where is not None and not in_sandbox(where):
        return f"unreleased code may not run on real records ({code.stamp}; not a sandbox: {where})"
    return None


def require(door, cfg=None, where=None):
    why = refusal(cfg, where)
    if why:
        raise ReleaseError(f"{door} refused: {why}")


# --- building a release ---------------------------------------------------------------------------------------------

INSTALL = """Install ghtr {number} (tag {tag}, commit {commit}) on this machine:

    uv venv <environment>
    uv pip install --python <environment>/bin/python --require-hashes -r requirements.txt
    uv pip install --python <environment>/bin/python --no-deps {wheel}
    <environment>/bin/ghtr version --check

The last line must print: installed files match release {number}

For an acceptance run (the suite in the release environment), also:

    uv pip install --python <environment>/bin/python --require-hashes -r dev-requirements.txt
"""


def build(repo, out, now):
    """Build the release of the tagged clean commit in `repo` into <out>/<number>/; -> that folder."""
    repo, out = Path(repo), Path(out)
    number = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    status = _git(repo, "status", "--porcelain")
    if status is None:
        raise ReleaseError(f"{repo} is not a git checkout")
    if status:
        raise ReleaseError(f"{repo} has uncommitted changes; a release is built from a clean commit")
    if (_git(repo, "config", "core.hooksPath") or "") != ".githooks":           # release 33
        raise ReleaseError(f"{repo}: the commit hook is not active (core.hooksPath is not .githooks), so the suite "
                           "and the public-repository guard did not run on its commits; run `ghtr setup` first")
    tag = f"v{number}"
    if tag not in (_git(repo, "tag", "--points-at", "HEAD") or "").split():
        raise ReleaseError(f"HEAD has no tag {tag}; tag the commit first")
    commit = _git(repo, "rev-parse", "HEAD")
    target = out / number
    if target.exists():
        raise ReleaseError(f"{target} exists; a release folder is written once")
    uv = shutil.which("uv")
    if uv is None:
        raise ReleaseError("uv is not on PATH")
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{number}.being-built-", dir=out))
    try:
        subprocess.run([uv, "build", "--quiet", "--wheel", "--out-dir", str(work), str(repo)], check=True,
                       capture_output=True, text=True)
        subprocess.run([uv, "export", "--quiet", "--frozen", "--no-dev", "--no-emit-project", "--no-header", "--no-annotate", "--all-extras",
                        "--format", "requirements-txt", "--project", str(repo), "-o",
                        str(work / "requirements.txt")], check=True, capture_output=True, text=True)
        subprocess.run([uv, "export", "--quiet", "--frozen", "--only-dev", "--no-emit-project", "--no-header",
                        "--no-annotate", "--format", "requirements-txt", "--project", str(repo), "-o",
                        str(work / "dev-requirements.txt")], check=True, capture_output=True, text=True)
        [wheel] = list(work.glob(f"ghtr-{number}-*.whl"))
        import zipfile
        with zipfile.ZipFile(wheel) as z:
            inner = json.loads(z.read(f"ghtr/{RECORD}"))
        if (inner["commit"], inner["dirty"], inner["tag"]) != (commit, False, tag):
            raise ReleaseError(f"the wheel's build record says {inner['commit']} dirty={inner['dirty']} "
                               f"tag={inner['tag']}, not {commit} clean {tag}")
        record = {"number": number, "tag": tag, "commit": commit, "wheel": wheel.name, "wheel_sha256": sha256(wheel),
                  "requirements_sha256": sha256(work / "requirements.txt"),
                  "dev_requirements_sha256": sha256(work / "dev-requirements.txt"), "files": len(inner["files"]),
                  "built_at": now.isoformat()}
        (work / "release.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
        (work / "INSTALL.txt").write_text(INSTALL.format(number=number, tag=tag, commit=commit, wheel=wheel.name),
                                          encoding="utf-8")
        work.rename(target)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        if not any(out.iterdir()):
            out.rmdir()
        raise
    return target


# --- the acceptance run (release 33) ---------------------------------------------------------------------------------

ACCEPT_WORKERS = 8          # suite workers on the server: its budget is 16 cores for everything (one thread each)
MOST_WORKERS = 16
OUTCOMES = ("tests", "passed", "failed", "errors", "xfailed", "skipped")


def accept_job(project, version, workers=ACCEPT_WORKERS, tmp=None, number=None):
    """The CPU acceptance job of release `version` (this package's own number) in the release checkout
    <project>/accept-<version>: the base environment, the suite on `workers` processes (one thread each, the browser's
    tests on one of them, temporary files under <project>/work/tmp-accept-<version> unless `tmp` is given, pytest keeping
    only a failed test's folders, the folder's size and the wall time recorded), the level-1 rehearsal, and the summary
    (acceptance.txt). -> the queue job."""
    number = number or installed_number("ghtr")
    if version != number:
        raise ReleaseError(f"--version {version} is not this package's number {number}: the queue's preflight would "
                           "refuse the job; write it with the release's own ghtr")
    if not isinstance(workers, int) or not 1 <= workers <= MOST_WORKERS:
        raise ReleaseError(f"--workers {workers}: from 1 to {MOST_WORKERS} (the server's 16 cores)")
    for option, given in (("--project", project), ("--tmp", tmp)):       # release 34 review: explicit paths only
        if given is not None and not str(given).startswith("/"):
            raise ReleaseError(f"{option} {given}: give an absolute path; every step works inside the release's "
                               "checkout, where a relative path would name a folder under the checkout")
    project, name = str(project).rstrip("/"), f"accept-cpu-{version}"
    checkout, out = f"{project}/accept-{version}", f"{project}/output/{name}"
    scratch = (f"{str(tmp).rstrip('/')}/ghtr-accept-{version}" if tmp      # outside the project: only when asked
               else f"{project}/work/tmp-accept-{version}")
    env = (f"export PATH={project}/tools:$PATH PLAYWRIGHT_BROWSERS_PATH={project}/.cache/ms-playwright "
           f"TMPDIR={scratch} UV_CACHE_DIR={project}/.cache/uv UV_PYTHON_DOWNLOADS=never CUDA_VISIBLE_DEVICES=''; "
           f"mkdir -p {scratch} {out} {out}/rehearse1; ")     # release 34: every folder a step names, made first

    def step(name, command, writes=()):
        return {"name": name, "writes": list(writes), "command": ["bash", "-c", env + command]}

    base = (f"cd {checkout} && {project}/tools/uv sync --frozen --quiet && .venv/bin/python -c \"import importlib.util "
            "as u; assert u.find_spec('numpy') is None and u.find_spec('transformers') is None; print('base lock env: "
            "no numpy, no transformers')\" && .venv/bin/ghtr setup && test \"$(git config core.hooksPath)\" = .githooks")
    suite = (f"cd {checkout} && start=$(date +%s); OMP_NUM_THREADS=1 .venv/bin/python -m pytest -n {workers} "
             f"--dist loadgroup -o tmp_path_retention_count=1 -o tmp_path_retention_policy=failed -q -rA "
             f"--junitxml={out}/suite.xml > {out}/suite.log 2>&1; echo \"$start $(date +%s)\" > {out}/suite.time; "
             f"echo \"$(du -sk {scratch} | cut -f1) {scratch}\" > {out}/scratch.kb; tail -3 {out}/suite.log; exit 0")
    rehearse = (f"cd {checkout} && OMP_NUM_THREADS=4 .venv/bin/ghtr rehearse --work {out}/rehearse1 > {out}/rehearse1.log "
                f"2>&1; tail -6 {out}/rehearse1.log; exit 0")
    summary = f"{checkout}/.venv/bin/ghtr release summary --folder {out}"
    return {"name": name, "kind": "other", "version": version, "freeze": [], "wait_for": [], "time_limit_minutes": 90,
            "steps": [step("base-env", base),
                      step("suite", suite, [f"{out}/suite.xml", f"{out}/suite.time", f"{out}/scratch.kb"]),
                      step("rehearse-level-1", rehearse, [f"{out}/rehearse1.log"]),
                      step("summary", summary, [f"{out}/acceptance.txt"])]}


def suite_summary(path, group_prefix="test_real_"):
    """The suite's junit record by outcome: {"all": counts, "group": counts of the tests named <group_prefix>...,
    "held": the tests held as expected failures}; a held test is never counted as passed."""
    import xml.etree.ElementTree as ElementTree

    counts = {"all": dict.fromkeys(OUTCOMES, 0), "group": dict.fromkeys(OUTCOMES, 0)}
    held, skipped = [], []
    for case in ElementTree.parse(path).getroot().iter("testcase"):
        if case.find("error") is not None:
            outcome = "errors"
        elif case.find("failure") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "xfailed" if case.find("skipped").get("type") == "pytest.xfail" else "skipped"
        else:
            outcome = "passed"
        if outcome == "xfailed":
            held.append(f"{case.get('classname')}::{case.get('name')}")
        if outcome == "skipped":
            skipped.append(f"{case.get('classname')}::{case.get('name')}: {case.find('skipped').get('message', '')}")
        for key in ("all", "group") if case.get("name", "").startswith(group_prefix) else ("all",):
            counts[key]["tests"] += 1
            counts[key][outcome] += 1
    return {**counts, "held": held, "skipped": skipped, "not_run": 0}


def not_run_here(log_text):
    """The count of tests the package's own plugin left out here (its "not run here: ...: N tests" line), else 0."""
    import re

    found = re.search(r"^not run here: [^:]*: (\d+) tests?\b", log_text, re.M)
    return int(found.group(1)) if found else 0


def summary_line(got):
    a, g = got["all"], got["group"]
    return (f"suite: {a['tests']} tests: {a['passed']} passed, {a['failed']} failed, {a['errors']} errors, "
            f"{a['xfailed']} held as expected failures, {a['skipped']} skipped (real-model tests: {g['tests']} run, "
            f"{g['passed']} passed, {got.get('not_run', 0)} not run here); no reruns")


def accepted(got):
    a = got["all"]
    return a["tests"] > 0 and a["failed"] == 0 and a["errors"] == 0


def acceptance_summary(folder):
    """An acceptance folder (suite.xml, suite.time, rehearse1.log) -> (the acceptance text, accepted)."""
    folder = Path(folder)
    got = suite_summary(folder / "suite.xml")
    log = folder / "suite.log"
    got["not_run"] = not_run_here(log.read_text(encoding="utf-8", errors="replace")) if log.is_file() else 0
    lines, why = [summary_line(got)], [] if accepted(got) else ["the suite"]
    lines += [f"skipped: {name}" for name in got["skipped"]] + [f"held: {name}" for name in got["held"]]
    times = folder / "suite.time"
    try:
        start, end = (int(x) for x in times.read_text(encoding="utf-8").split())
        lines.append(f"suite wall {end - start} s")
    except (OSError, ValueError):
        why.append("no wall time (suite.time missing or unreadable)")
    try:                                                 # the NFS is nearly full: the temporary folder's size shows
        kb, place = (folder / "scratch.kb").read_text(encoding="utf-8").split(maxsplit=1)
        lines.append(f"temporary folder {place.strip()}: {int(kb) / 1024:.0f} MB")
    except (OSError, ValueError):
        lines.append("temporary folder: size not recorded")
    log = folder / "rehearse1.log"
    rehearsal = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    lines += [x for x in rehearsal if x.startswith(("old-test", "rehearse level 1"))]
    if not any(x.startswith("rehearse level 1: PASS") for x in rehearsal):
        why.append("level 1")
    head = ["CPU PART ACCEPTED"] if not why else ["NOT ACCEPTED"] + [f"NOT ACCEPTED: {w}" for w in why]
    return "\n".join(head + lines) + "\n", not why
