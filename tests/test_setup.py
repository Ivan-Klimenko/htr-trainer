"""release: The repository is public, so what may enter it is checked.

`ghtr setup` makes a repository checkout ready in one command: it enables the hooks (the guard and the tests before
every commit, the guard before every push), checks the browser the desk's render tests need, and prints what is
missing. Run from an installed package (no repository), it says there are no hooks to enable.
"""
import subprocess

import pytest

NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")


@NOT_BUILT
def test_setup_enables_hooks(tmp_path, monkeypatch, capsys):
    """release: The repository is public, so what may enter it is checked"""
    from ghtr.cli import main

    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".githooks").mkdir()
    (tmp_path / ".githooks" / "pre-commit").write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["setup"]) == 0
    hooks = subprocess.run(["git", "config", "core.hooksPath"], cwd=tmp_path, capture_output=True, text=True)
    assert hooks.stdout.strip() == ".githooks"
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "hooks: enabled (.githooks)" and out[1].startswith("browser: ")


@NOT_BUILT
def test_setup_outside_a_repository(tmp_path, monkeypatch, capsys):
    """release: The repository is public, so what may enter it is checked"""
    from ghtr.cli import main

    monkeypatch.chdir(tmp_path)
    assert main(["setup"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == ("hooks: not a repository checkout (an installed package has "
                                                        "no hooks); nothing to enable")
