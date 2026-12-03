"""The wheel's build record (spec release): every wheel carries ghtr/_build.json with its number, the commit it was built
from, whether that commit's tree had uncommitted changes, the tag on that commit, and the sha256 of every package file
it ships. An installed copy is a release only when this record says tag v<number> on a clean tree and the installed
files still match it (`ghtr version --check`).
"""
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

PACKAGE = Path("src") / "ghtr"


def _git(root, *args):
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def _package_files(root):
    listed = _git(root, "ls-files", "-co", "--exclude-standard", "-z", "--", str(PACKAGE))
    if listed is not None:
        names = [Path(n) for n in listed.split("\0") if n]
    else:
        names = [p.relative_to(root) for p in (Path(root) / PACKAGE).rglob("*") if p.is_file()]
    return sorted(n for n in names if (Path(root) / n).is_file() and "__pycache__" not in n.parts
                  and n.suffix != ".pyc")


class BuildRecord(BuildHookInterface):
    PLUGIN_NAME = "custom"

    def initialize(self, version, build_data):
        if self.target_name != "wheel" or version != "standard":
            return
        root = Path(self.root)
        number = self.metadata.version
        commit = _git(root, "rev-parse", "HEAD")
        status = _git(root, "status", "--porcelain")
        tags = (_git(root, "tag", "--points-at", "HEAD") or "").split()
        files = {"ghtr/" + n.relative_to(PACKAGE).as_posix(): hashlib.sha256((root / n).read_bytes()).hexdigest()
                 for n in _package_files(root)}
        record = {"number": number, "commit": commit or "unknown", "dirty": status is None or status != "",
                  "tag": f"v{number}" if f"v{number}" in tags else None, "files": files}
        self._record_folder = Path(tempfile.mkdtemp(prefix="ghtr-build-record-"))
        out = self._record_folder / "_build.json"
        out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        build_data["force_include"][str(out)] = "ghtr/_build.json"

    def finalize(self, version, build_data, artifact_path):
        """The record is in the wheel now: its temporary folder goes (release 9: no leftovers in the temp folder)."""
        import shutil

        folder = getattr(self, "_record_folder", None)
        if folder is not None:
            shutil.rmtree(folder, ignore_errors=True)
