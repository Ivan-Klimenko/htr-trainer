"""release: The repository is public, so what may enter it is checked.

`ghtr setup` makes a repository checkout ready in one command: it enables the hooks (the guard and the tests before
every commit, the guard before every push), checks the browser the desk's render tests need, and prints what is
missing. Run from an installed package (no repository), it says there are no hooks to enable.
"""
import subprocess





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


def test_setup_outside_a_repository(tmp_path, monkeypatch, capsys):
    """release: The repository is public, so what may enter it is checked"""
    from ghtr.cli import main

    monkeypatch.chdir(tmp_path)
    assert main(["setup"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == ("hooks: not a repository checkout (an installed package has "
                                                        "no hooks); nothing to enable")



def test_a_test_never_sees_gits_hook_variables():
    """release: Every requirement has a passing test

    Known-bad (2026-12-01): a suite run from a commit hook in a linked worktree; a test's own git commands inherited
    GIT_DIR / GIT_INDEX_FILE and wrote into the real repository."""
    import os

    from conftest import GIT_HOOK_VARIABLES

    assert not [name for name in GIT_HOOK_VARIABLES if name in os.environ]
