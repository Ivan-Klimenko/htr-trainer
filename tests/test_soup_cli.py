"""Soups from the command line (release 1, 2026-12-03; tests first).

`ghtr soup make NAME --members RUN,RUN,... [--view V --why WORDS]` averages named training runs (under the output
root's train folder) by soups.make into <output root>/soups/NAME: soup.json names its members, their model hashes, the
start and the view. Members that differ (start, model, character set, processor), an unknown run and a used name are
refused by name, nothing written; a stated view needs its reason (--why).
`ghtr soup round NAME --test VERSION --candidates FILE` fixes a round by soups.fix_round: FILE is a JSON list of
{"name", "members", "prediction"}; the round is written once (records/soup_rounds/NAME.json, its test version by
name, "current" resolved), and refused when a candidate soup has already been read (a read whose record names that
soup), since a round is fixed before any read. `ghtr read --soup NAME --test current` reads a made soup (the existing
path).
"""
import json

import pytest

from test_read_lines_agree import _run
from test_train import _variant, ready  # noqa: F401  (the trained sample, built and approved)

SOUP = pytest.mark.xfail(strict=True,
                         reason="tests-first: release 1 (soups, label register, guarded lines, doubles) (2026-12-03)")


@pytest.fixture
def two_runs(sample_setup, ready):
    """Two training runs of the sample card under the output root's train folder (run_a; run_b with fewer steps):
    the same start, model, character set and processor."""
    from ghtr import train

    out = sample_setup["output_root"] / "train"
    a = train.run(ready["cfg"], "C0001", out / "run_a")
    _variant(ready, ("steps = 20", "steps = 15"), ("checkpoints = [10, 20]", "checkpoints = [10, 15]"))
    b = train.run(ready["cfg"], "C0001", out / "run_b")
    return {**ready, "a": a, "b": b, "out": out, "config": sample_setup["config"]}


def _cli(capsys, s, *argv):
    return _run(capsys, *argv, "--config", str(s["config"]))


@SOUP
def test_soup_make_writes_the_soup_with_its_members_hashes_start_and_view(sample_setup, two_runs, capsys):
    """soups: An average of models is the exact mean of their changes"""
    s = two_runs
    code, out = _cli(capsys, s, "soup", "make", "s1", "--members", "run_a,run_b")
    assert code == 0, out
    saved = json.loads((sample_setup["output_root"] / "soups" / "s1" / "soup.json").read_text(encoding="utf-8"))
    assert saved["members"] == [{"run": "run_a", "model_sha256": s["a"]["model_sha256"]},
                                {"run": "run_b", "model_sha256": s["b"]["model_sha256"]}]
    receipt = json.loads((s["out"] / "run_a" / "receipt.json").read_text(encoding="utf-8"))
    assert saved["start"] == receipt["starting_model"]["sha256"] and saved["view"] == "T/1"
    assert (sample_setup["output_root"] / "soups" / "s1" / "model.pt").is_file()


@SOUP
@pytest.mark.parametrize("case, message", [
    ("unknown run", "train/run_x: no such run"),
    ("members differ", "members start from different models: run_a (start"),
    ("name used", "run name already used: soups/s1"),
    ("view without why", "--view needs --why: a stated view comes with its reason"),
])
def test_soup_make_refusals_are_named_and_write_nothing(sample_setup, two_runs, capsys, case, message):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import train

    s = two_runs
    members, extra, name = "run_a,run_b", [], "s2"
    if case == "unknown run":
        members = "run_a,run_x"
    if case == "members differ":
        _variant(s, ('trainset = "C0001-train-v2"', 'trainset = "C0001-train-v3"'),
                 ("seed = 1", "seed = 2"))                                       # another start: seed 2
        train.run(s["cfg"], "C0001", s["out"] / "run_c")
        members = "run_a,run_c"
    if case == "name used":
        assert _cli(capsys, s, "soup", "make", "s1", "--members", members)[0] == 0
        name = "s1"
    if case == "view without why":
        extra = ["--view", "T/1"]
    code, out = _cli(capsys, s, "soup", "make", name, "--members", members, *extra)
    assert code == 2 and message in out, out
    if name == "s2":
        assert not (sample_setup["output_root"] / "soups" / "s2").exists()


def _candidates(tmp_path, names):
    path = tmp_path / f"candidates_{'_'.join(names)}.json"
    path.write_text(json.dumps([{"name": n, "members": ["run_a", "run_b"], "prediction": "made-up: level"}
                                for n in names]), encoding="utf-8")
    return path


@SOUP
def test_a_round_is_written_once_with_its_test_version_by_name(sample_setup, two_runs, tmp_path, capsys):
    """soups: Candidates fixed before any read"""
    from ghtr import testset

    s = two_runs
    code, out = _cli(capsys, s, "soup", "round", "R1", "--test", "current", "--candidates",
                     str(_candidates(tmp_path, ["s1"])))
    assert code == 0, out
    fixed = json.loads((sample_setup["records_root"] / "soup_rounds" / "R1.json").read_text(encoding="utf-8"))
    assert fixed["test_version"] == testset.current(s["tests_home"])
    assert [c["name"] for c in fixed["candidates"]] == ["s1"]
    code, out = _cli(capsys, s, "soup", "round", "R1", "--test", "current", "--candidates",
                     str(_candidates(tmp_path, ["s1", "s2"])))
    assert code == 2 and "round R1 is fixed; a round is written once" in out, out


@SOUP
def test_a_round_naming_a_soup_already_read_is_refused_and_a_made_soup_reads(sample_setup, two_runs, tmp_path, capsys):
    """soups: Candidates fixed before any read"""
    s = two_runs
    assert _cli(capsys, s, "soup", "make", "s1", "--members", "run_a,run_b")[0] == 0
    code, out = _cli(capsys, s, "read", "--soup", "s1", "--test", "current", "--name", "r1")
    assert code == 0, out                                                         # the existing read path
    record = json.loads((sample_setup["output_root"] / "reads" / "r1" / "read.json").read_text(encoding="utf-8"))
    assert record["soup"]["name"] == "s1" and record["view"] == "T/1"
    code, out = _cli(capsys, s, "soup", "round", "R2", "--test", "current", "--candidates",
                     str(_candidates(tmp_path, ["s1"])))
    assert code == 2 and "round R2: candidate s1 was already read (reads/r1); a round is fixed before any read" in out
    assert not (sample_setup["records_root"] / "soup_rounds" / "R2.json").exists()
