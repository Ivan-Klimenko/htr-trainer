"""release: the acceptance environment comes with the release (2026-12-02).

`ghtr release build` also writes dev-requirements.txt, the hashed dev group (`uv export --only-dev --frozen
--no-emit-project --no-header --no-annotate`), so the suite can run in the release environment for an acceptance;
INSTALL.txt says how after its normal steps, and release.json lists the file with its sha256.
"""
from datetime import datetime, timezone

from test_release import _copy_tree, _git, _set_number


def test_the_release_carries_the_hashed_dev_requirements_and_says_how_to_install_them(tmp_path):
    """release: One numbered release on both machines"""
    from ghtr import release

    repo = _copy_tree(tmp_path / "repo")
    _set_number(repo, "9.9.5")
    _git(repo, "tag", "v9.9.5")
    folder = release.build(repo, tmp_path / "releases", datetime.now(timezone.utc))
    dev = (folder / "dev-requirements.txt").read_text(encoding="utf-8")
    assert "--hash=sha256:" in dev and "pytest==" in dev and "pytest-xdist==" in dev
    assert "torch==" not in dev and "ghtr" not in dev                     # the dev group only, not the project
    record = __import__("json").loads((folder / "release.json").read_text(encoding="utf-8"))
    assert record["dev_requirements_sha256"] == release.sha256(folder / "dev-requirements.txt")
    lines = (folder / "INSTALL.txt").read_text(encoding="utf-8").splitlines()
    check = lines.index("    <environment>/bin/ghtr version --check")
    said = lines.index("For an acceptance run (the suite in the release environment), also:")
    assert said > check
    assert ("    uv pip install --python <environment>/bin/python --require-hashes -r dev-requirements.txt"
            in lines[said + 1:])
