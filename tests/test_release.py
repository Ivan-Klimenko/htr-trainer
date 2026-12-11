"""release: One numbered release on both machines; Every record names the version; No uncommitted code runs.

A release is a git tag v<number> on a clean commit and what `ghtr release build` makes from it in <out>/<number>/: the
wheel (with its build record inside: number, tag, commit, dirty, and the sha256 of every package file), the hashed
requirements (`uv export --frozen`), release.json and INSTALL.txt. Both machines install it the same way: a fresh
environment, the requirements with --require-hashes, then the wheel without dependencies.

What the code is, is one string, the stamp: the number for a release install whose files match its build record,
otherwise <number>+unreleased.<commit prefix>[.dirty|.modified]. Every record carries it under "package", and the score
table's first line names it. The queue refuses a job from unreleased code unless the configuration says why such code
may run there (`unreleased_code = "<why>"`; the tests and the packaged-sample rehearsal say so, the machines' real
configurations do not).
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
UV = shutil.which("uv")



def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _init(repo, message):
    """A new repository with everything in it as one commit (a made-up committer, no address)."""
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "tester"], ["config", "user.name", "tester"],
                 ["config", "core.hooksPath", ".githooks"],     # release 33: a release is built with the hook active
                 ["add", "-A"], ["commit", "--no-verify", "-qm", message]):
        _git(repo, *args)
    return repo


def _copy_tree(target):
    """This working tree (tracked and new files, not ignored ones) as a fresh repository with one commit."""
    files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "-z"], check=True,
                           capture_output=True, text=True).stdout.split("\0")
    for name in filter(None, files):
        source = ROOT / name
        if source.is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target / name)
    return _init(target, "copy")


def _set_number(repo, number):
    text = (repo / "pyproject.toml").read_text(encoding="utf-8")
    start = text.index('version = "')
    end = text.index('"', start + len('version = "'))
    (repo / "pyproject.toml").write_text(text[:start] + f'version = "{number}' + text[end:], encoding="utf-8")
    _git(repo, "commit", "--no-verify", "-qam", f"number {number}")


def _env():
    return {k: v for k, v in os.environ.items() if not k.startswith(("VIRTUAL_ENV", "UV_", "GHTR_"))}


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    repo = _copy_tree(tmp_path_factory.mktemp("release_repo"))
    _set_number(repo, "9.9.9")
    return repo


# --- One numbered release on both machines ---------------------------------------------------------------------------


def test_version_matches_tag(repo, tmp_path):
    """release: One numbered release on both machines

    Known-bad: a file edited on the server after install"""
    from datetime import datetime, timezone

    from ghtr import release

    _git(repo, "tag", "v9.9.9")
    folder = release.build(repo, tmp_path / "releases", datetime.now(timezone.utc))
    assert folder == tmp_path / "releases" / "9.9.9"
    record = json.loads((folder / "release.json").read_text(encoding="utf-8"))
    commit = _git(repo, "rev-parse", "v9.9.9^{commit}")
    assert (record["number"], record["tag"], record["commit"]) == ("9.9.9", "v9.9.9", commit)
    [wheel] = folder.glob("ghtr-9.9.9-*.whl")
    assert record["wheel"] == wheel.name and record["wheel_sha256"] == release.sha256(wheel)
    requirements = (folder / "requirements.txt").read_text(encoding="utf-8")
    assert "--hash=sha256:" in requirements and "torch==" in requirements and "ghtr" not in requirements
    assert record["requirements_sha256"] == release.sha256(folder / "requirements.txt")

    # installed the way INSTALL.txt says, in a fresh environment outside the repository
    env = tmp_path / "env"
    subprocess.run([UV, "venv", "--quiet", str(env)], check=True, cwd=tmp_path, env=_env())
    python = str(env / "bin" / "python")
    subprocess.run([UV, "pip", "install", "--quiet", "--python", python, "--require-hashes", "-r",
                    str(folder / "requirements.txt")], check=True, cwd=tmp_path, env=_env())
    subprocess.run([UV, "pip", "install", "--quiet", "--python", python, "--no-deps", str(wheel)], check=True,
                   cwd=tmp_path, env=_env())
    ghtr = str(env / "bin" / "ghtr")
    shown = subprocess.run([ghtr, "version"], capture_output=True, text=True, cwd=tmp_path, env=_env())
    assert shown.returncode == 0 and shown.stdout == f"ghtr 9.9.9 release v9.9.9 commit {commit}\n"
    checked = subprocess.run([ghtr, "version", "--check"], capture_output=True, text=True, cwd=tmp_path, env=_env())
    assert checked.returncode == 0 and checked.stdout == "installed files match release 9.9.9\n"

    # Known-bad: a file edited on the server after install
    [installed] = (env / "lib").glob("python*/site-packages/ghtr/scoring.py")
    installed.write_text(installed.read_text(encoding="utf-8") + "# edited after install\n", encoding="utf-8")
    checked = subprocess.run([ghtr, "version", "--check"], capture_output=True, text=True, cwd=tmp_path, env=_env())
    assert checked.returncode == 1
    assert checked.stdout == "installed files differ from release 9.9.9: ghtr/scoring.py\n"
    shown = subprocess.run([ghtr, "version"], capture_output=True, text=True, cwd=tmp_path, env=_env())
    assert shown.stdout == f"ghtr 9.9.9+unreleased.{commit[:12]}.modified (not a release install: installed files " \
                           "differ from the release)\n"



def test_release_needs_its_tag_on_a_clean_commit(tmp_path):
    """release: One numbered release on both machines"""
    from datetime import datetime, timezone

    from ghtr import release

    repo = _copy_tree(tmp_path / "repo")
    _set_number(repo, "9.9.8")
    out = tmp_path / "releases"
    with pytest.raises(release.ReleaseError, match=r"HEAD has no tag v9\.9\.8"):
        release.build(repo, out, datetime.now(timezone.utc))
    _git(repo, "tag", "v9.9.7")
    with pytest.raises(release.ReleaseError, match=r"HEAD has no tag v9\.9\.8"):
        release.build(repo, out, datetime.now(timezone.utc))
    assert not out.exists()                     # nothing written by a refused build



def test_editable_checkout_is_not_a_release(tmp_path):
    """release: One numbered release on both machines"""
    from ghtr import release

    repo = tmp_path / "repo"
    (repo / "src" / "ghtr").mkdir(parents=True)
    (repo / "src" / "ghtr" / "a.py").write_text("x = 1\n", encoding="utf-8")
    _init(repo, "one")
    commit = _git(repo, "rev-parse", "HEAD")
    found = release.identity(repo / "src" / "ghtr", number="1.2.3")
    assert (found.release, found.commit, found.dirty) == (False, commit, False)
    assert found.stamp == f"1.2.3+unreleased.{commit[:12]}"
    assert found.why == "an install from a checkout, not a release"



def test_job_refuses_other_version(sample_setup):
    """release: One numbered release on both machines"""
    from ghtr import queue, release
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    queue.add(cfg, {"name": "old", "kind": "other", "version": "0.0.1", "steps": [], "freeze": [], "wait_for": []})
    assert queue.work_once(cfg, "cpu") == "old"
    failed = json.loads((sample_setup["output_root"] / "queue" / "failed" / "old.json").read_text(encoding="utf-8"))
    assert failed["reason"] == f"preflight: the job names version 0.0.1, the installed code is {release.current().stamp}"


# --- Every record names the version ----------------------------------------------------------------------------------

RECORDS = ("build.json", "version.json", "plan.json", "receipt.json", "read.json", "readout.json", "soup.json",
           "desk.json")



def test_records_carry_version(sample_setup, capsys):
    """release: Every record names the version"""
    from ghtr import release
    from ghtr.cli import main

    assert main(["rehearse", "--config", str(sample_setup["config"])]) == 0
    stamp = release.current().stamp
    assert capsys.readouterr().out.splitlines()[0].endswith(f" version {stamp}")
    found = {}
    for path in sorted((sample_setup["output_root"] / "rehearse").rglob("*")):
        if path.name in RECORDS:
            found.setdefault(path.name, []).append(json.loads(path.read_text(encoding="utf-8")).get("package"))
        if path.name == "readout.txt":
            found.setdefault(path.name, []).append(path.read_text(encoding="utf-8").splitlines()[0])
    assert sorted(found) == sorted([*RECORDS, "readout.txt"])
    for name, values in found.items():
        if name == "readout.txt":
            assert all(line.endswith(f" package {stamp}") for line in values), values
        else:
            assert values and all(v == stamp for v in values), (name, values)



def test_score_table_without_a_version_is_refused(tmp_path):
    """release: Every record names the version

    Known-bad: a score table without a version"""
    from ghtr import scoring

    with pytest.raises(scoring.ScoreError, match="names no package version"):
        scoring.write_readout(tmp_path / "r", "official: m Georgian 90.00\n", {"test_version": "t1"})
    assert not (tmp_path / "r").exists()


# --- No uncommitted code runs ----------------------------------------------------------------------------------------

def _dirty(tmp_path):
    from ghtr import release

    repo = tmp_path / "repo"
    (repo / "src" / "ghtr").mkdir(parents=True)
    (repo / "src" / "ghtr" / "a.py").write_text("x = 1\n", encoding="utf-8")
    _init(repo, "one")
    (repo / "src" / "ghtr" / "a.py").write_text("x = 2\n", encoding="utf-8")      # a local edit, not committed
    return release.identity(repo / "src" / "ghtr", number="1.2.3"), _git(repo, "rev-parse", "HEAD")



def test_dirty_tree_refused(sample_setup, tmp_path, monkeypatch):
    """release: No uncommitted code runs

    Known-bad: a run started after a local edit"""
    from ghtr import queue, release
    from ghtr.config import load

    dirty, commit = _dirty(tmp_path)
    assert (dirty.release, dirty.dirty, dirty.stamp) == (False, True, f"1.2.3+unreleased.{commit[:12]}.dirty")
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    real = tmp_path / "real.toml"                      # a machine's real configuration: no unreleased_code line
    real.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                    encoding="utf-8")
    cfg = load(real)
    touched = tmp_path / "read-data.txt"
    queue.add(cfg, {"name": "edited", "kind": "other", "version": dirty.stamp, "freeze": [], "wait_for": [],
                    "steps": [{"name": "read", "command": ["python3", "-c", f"open({str(touched)!r}, 'w')"],
                               "writes": [str(touched)]}]})
    assert queue.work_once(cfg, "cpu") == "edited"
    failed = json.loads((sample_setup["output_root"] / "queue" / "failed" / "edited.json").read_text(encoding="utf-8"))
    assert failed["reason"] == (f"preflight: not a release install ({dirty.stamp}: uncommitted changes in the "
                                "checkout), and this configuration does not say why unreleased code may run here")
    assert not touched.exists()                         # it stopped before reading data



def test_unreleased_code_runs_only_where_the_configuration_says_why(sample_setup, tmp_path, monkeypatch):
    """release: No uncommitted code runs"""
    from ghtr import queue, release
    from ghtr.config import load

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    cfg = load(sample_setup["config"])                  # the tests' configuration says why
    assert cfg.unreleased_code == "tests on made-up data"
    made = tmp_path / "made.txt"
    queue.add(cfg, {"name": "dev", "kind": "other", "version": dirty.stamp, "freeze": [], "wait_for": [],
                    "steps": [{"name": "make", "command": ["python3", "-c", f"open({str(made)!r}, 'w')"],
                               "writes": [str(made)]}]})
    assert queue.work_once(cfg, "cpu") == "dev" and made.exists()
    log = (sample_setup["output_root"] / "queue" / "logs" / "dev.log").read_text(encoding="utf-8").splitlines()
    assert log[0] == f"job dev gpu cpu version {dirty.stamp} start"


def _real_config(sample_setup, tmp_path, keep_reason=False, records=None):
    """The sample's configuration as a machine's real one: without the reason, or pointed at records outside any
    sandbox."""
    from ghtr.config import load

    text = sample_setup["config"].read_text(encoding="utf-8")
    rows = [x for x in text.splitlines() if keep_reason or not x.startswith("unreleased_code")]
    if records is not None:
        shutil.copytree(sample_setup["records_root"], records, ignore=shutil.ignore_patterns(".ghtr-sandbox"))
        rows = [f"records_root = {json.dumps(str(records))}" if x.startswith("records_root") else x for x in rows]
    path = tmp_path / "real.toml"
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return load(path)


def test_the_reason_is_honoured_only_in_a_sandbox(sample_setup, tmp_path, monkeypatch):
    """release: No uncommitted code runs"""
    from ghtr import queue, release

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    cfg = _real_config(sample_setup, tmp_path, keep_reason=True, records=tmp_path / "real-records")
    assert cfg.unreleased_code == "tests on made-up data"
    touched = tmp_path / "touched.txt"
    queue.add(cfg, {"name": "slip", "kind": "other", "version": dirty.stamp, "freeze": [], "wait_for": [],
                    "steps": [{"name": "s", "command": ["python3", "-c", f"open({str(touched)!r}, 'w')"],
                               "writes": [str(touched)]}]})
    assert queue.work_once(cfg, "cpu") == "slip"
    failed = json.loads((sample_setup["output_root"] / "queue" / "failed" / "slip.json").read_text(encoding="utf-8"))
    assert failed["reason"] == (f"preflight: unreleased code may not run on real records ({dirty.stamp}; not a "
                                "sandbox: records_root)")
    assert not touched.exists()


DOORS = {
    "registering a test version": lambda cfg, home: __import__("ghtr.testset").testset.register(home / "tests", None),
    "a card approval": lambda cfg, home: __import__("ghtr.cards").cards.approve(cfg, "C0001", "yes", "test"),
    "applying an import": lambda cfg, home: __import__("ghtr.importing").importing.apply(cfg, "any"),
    "applying the imported split": lambda cfg, home: __import__("ghtr.importing_split").importing_split.apply_split(
        cfg, "any", "yes", "test"),
    "an official read-out": lambda cfg, home: __import__("ghtr.scoring").scoring.readout(cfg, {}, "any"),
    "the best-model record": lambda cfg, home: __import__("ghtr.scoring").scoring.update_best(cfg, "t", {}),
}


@pytest.mark.parametrize("door", sorted(DOORS))
def test_records_of_truth_need_a_release(sample_setup, tmp_path, monkeypatch, door):
    """release: No uncommitted code runs"""
    from ghtr import release

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    home = tmp_path / "real-records"
    cfg = _real_config(sample_setup, tmp_path, records=home)
    with pytest.raises(release.ReleaseError) as refused:
        DOORS[door](cfg, home)
    assert str(refused.value).startswith(f"{door} refused: ")
    assert dirty.stamp in str(refused.value)
