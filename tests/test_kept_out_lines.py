"""The version lists the old test's kept-out lines (2026-12-02; tests first).

The old test's lines it kept out of its scored sets (its left-out list: excluded by the owner, never read, unreadable,
old-style without text, the teacher block, ...) come into the old-test input with their state and reason and, having
no crop, are refused by the catalogue's placement ("a frozen line without its crop"): no catalogue line, so the test
version never listed them, and only the acceptance accounted for them. The version's left_out now carries every such
entry (label, the old test's state and reason), its left_out_groups count them by the acceptance's own group keys,
and the acceptance checks the version's table against the input's, group for group.
"""
import json

import pytest

from test_old_test_build import NOW, _catalogue, _setup

KEPT = pytest.mark.xfail(strict=True, reason="tests-first: the version lists the old test's kept-out lines (2026-12-02)")
SCORED = ("headline", "old-style", "foreign")
PLANTED = [                                         # (line, the old test's state, its reason): one of each kind
    (3, "excluded by the owner", "made-up: the owner took this line out"),
    (4, "unanswered", "made-up: never read"),
    (5, "unreadable", "made-up: no letter readable"),
    (6, "old-style without text", "made-up: an old-style line nobody typed"),
    (7, "teacher block", "made-up: outside the teacher's ten"),
]


def _kept_out_setup(sample_setup, tmp_path):
    """The docU setup plus five kept-out lines of the old test (no crop, as the real ones)."""
    from ghtr import oldtest

    cfg, home = _setup(sample_setup, tmp_path)
    folder = sample_setup["data_root"] / "old_test"
    entries = json.loads((folder / "entries.json").read_text(encoding="utf-8"))["entries"]
    left = [{"stem": f"nplg__docU__docU__p01__l0{n}", "doc": "docU", "state": state, "reason": reason}
            for n, state, reason in PLANTED]
    line_map = {f"nplg__docU__docU__p01__l0{n}": f"docU-page|10,{60 * n},510,{60 * n + 40}" for n, _, _ in PLANTED}
    entries += oldtest.build_input([], folder / "crops", line_map, {"docU-page": "docU/p1.png"}, left=left)
    oldtest.write_input(folder, entries, source="made-up old test")
    cat = _catalogue(cfg, home, tmp_path)
    assert {x["label"] for x in cat.record["old_test"]["refused"]} == {f"docU/p1/o{n}" for n, _, _ in PLANTED}
    return cfg, cat


@KEPT
def test_the_version_lists_every_kept_out_line_of_the_old_test(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import testset

    cfg, cat = _kept_out_setup(sample_setup, tmp_path)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    left = {x["label"]: x for x in version.record["left_out"]}
    for n, state, reason in PLANTED:
        assert (left[f"docU/p1/o{n}"]["state"], left[f"docU/p1/o{n}"]["reason"]) == (state, reason)
    labels = [x["label"] for x in version.record["left_out"]] + [r["label"] for r in version.rows]
    assert len(labels) == len(set(labels))                                         # no line twice
    groups = {g["group"]: (g["count"], g["reason"]) for g in version.record["left_out_groups"]}
    assert {state: groups[state] for _, state, _ in PLANTED} == {state: (1, reason) for _, state, reason in PLANTED}


@KEPT
def test_the_versions_kept_out_groups_equal_the_acceptances(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import testset

    cfg, cat = _kept_out_setup(sample_setup, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home)
    testset.register(tests_home, version)
    report = testset.accept_old_test(cfg)
    kept = {k: n for k, n in report["summary"].items() if k not in SCORED}
    assert {g["group"]: g["count"] for g in version.record["left_out_groups"]} == kept
    assert report["left_out_check"] == "the version's left-out table equals the old test's, group for group"


@KEPT
def test_an_acceptance_fails_when_the_versions_left_out_table_differs(sample_setup, tmp_path):
    """test-sets: No line leaves a test silently

    Known-bad (planted): one kept-out line dropped from the version's record after the build; the acceptance fails,
    naming the group and the line."""
    from ghtr import testset

    cfg, cat = _kept_out_setup(sample_setup, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    version = testset.build(cfg, cat, NOW, tests_home)
    testset.register(tests_home, version)
    path = tests_home / version.name / "version.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["left_out"] = [x for x in record["left_out"] if x["label"] != "docU/p1/o5"]
    path.chmod(0o644)
    path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    report = testset.accept_old_test(cfg, version.name)
    assert report["passed"] is False
    assert report["left_out_mismatch"] == [{"group": "unreadable", "only_in_the_old_test": ["docU/p1/o5"],
                                            "only_in_the_version": []}]
