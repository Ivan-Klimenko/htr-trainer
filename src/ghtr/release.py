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
