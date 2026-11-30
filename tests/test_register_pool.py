"""synthetic: Every synthetic picture can be re-made (the carried-pool exception's record, 2026-12-01).

`ghtr synthetic register-pool NAME --folder F --owner-words W --exception TEXT` writes the pool's entry in
synthetic_carried.toml through the package: the sha256 of F/pool.jsonl and the sha1 of F/drawn.txt computed, not typed;
the renderer read from the rows (one identity, or refused); retired families named; source owner_words:W (pending). A
name already listed is refused. `--supersedes OLD` adds a superseded entry for OLD (the old entry is never edited); a
superseded pool is refused as a card's source.
"""
import tomllib

import pytest

from test_carried_synth import RENDERER, _pool, _set

register = pytest.mark.xfail(strict=True, reason="tests-first: synthetic register-pool (0.2.12)")


def _register(sample_setup, name, *extra):
    from ghtr.cli import main

    return main(["synthetic", "register-pool", name, "--folder", "pool1", "--owner-words", "w1",
                 "--exception", "made-up words: carry the pool for the first run", "--retired", "letters",
                 *extra, "--config", str(sample_setup["config"])])


@register
def test_register_pool_writes_the_entry_from_the_files(sample_setup, tmp_path, capsys):
    """synthetic: Every synthetic picture can be re-made"""
    import hashlib

    _pool(sample_setup)
    records = sample_setup["records_root"] / "synthetic_carried.toml"
    hand = records.read_text(encoding="utf-8")
    records.unlink()                                                    # the command writes it, not the helper
    assert _register(sample_setup, "pool1") == 0
    entry = tomllib.loads(records.read_text(encoding="utf-8"))["pools"]["pool1"]
    folder = sample_setup["data_root"] / "synthetic_carried" / "pool1"
    assert entry["pool_sha256"] == hashlib.sha256((folder / "pool.jsonl").read_bytes()).hexdigest()
    assert entry["drawn_sha1"] == hashlib.sha1((folder / "drawn.txt").read_bytes()).hexdigest()
    assert (entry["renderer"], entry["source"], entry["pending"], entry["folder"]) == (RENDERER, "owner_words:w1",
                                                                                      True, "pool1")
    assert tomllib.loads(hand)["pools"]["pool1"]["pool_sha256"] == entry["pool_sha256"]
    capsys.readouterr()
    assert _register(sample_setup, "pool1") == 1
    assert "pool1 is already listed" in capsys.readouterr().out
    _set(sample_setup, tmp_path)                                         # a card may draw it


@register
def test_a_superseded_pool_is_refused_and_the_old_entry_is_kept(sample_setup, tmp_path):
    """synthetic: Every synthetic picture can be re-made"""
    from ghtr import trainset

    _pool(sample_setup)                                                  # pool1 by hand, as tonight
    records = sample_setup["records_root"] / "synthetic_carried.toml"
    before = tomllib.loads(records.read_text(encoding="utf-8"))["pools"]["pool1"]
    assert _register(sample_setup, "pool2", "--supersedes", "pool1") == 0
    data = tomllib.loads(records.read_text(encoding="utf-8"))
    assert data["pools"]["pool1"] == before
    assert data["superseded"]["pool1"]["by"] == "pool2"
    with pytest.raises(trainset.TrainSetError, match="carried synthetic pool pool1 is superseded by pool2"):
        _set(sample_setup, tmp_path)
    _set(sample_setup, tmp_path / "new", extra={"carried": "pool2"})
