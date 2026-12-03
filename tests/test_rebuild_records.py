"""The rebuild check names the records that changed since the set was built (release 6, 2026-12-03; tests first).

The set build records in its plan, as `inputs_read`, the sha256 of every records file and optional input it reads
(null for one that is absent): document_tags.toml, never_train.toml, page_copies.toml, turn_marks.toml,
returned_lines.toml, empty_pictures.toml, and the inputs near_copy_holdout/pairs.json, awaiting_owner/lines.json and
waiting_owner_pages/pages.json (where registered). Today's plan records only page_copies.toml, turn_marks.toml and the
[lines] part of document_tags.toml (records_files, which the stale check compares); the new field is beside it, so an
older set's stale check is unchanged. Recording is the only change on the trainer's path.
`ghtr trainset check NAME --rebuild` then separates:
- rows identical: "rows identical", exit 0 (as today);
- rows differ and no recorded file changed: "rows differ under the same records", the rows listed, exit 2 (a stop);
- rows differ and some changed: "rows differ; these records changed since the set was built: <files>", the rows
  listed, exit 3 (so a chain can tell it from a stop);
- a plan without inputs_read: "this set's plan does not record its records files: the cause of a difference cannot be
  told", the rows listed, exit 2.
"""
import json

import pytest

from test_inspect_rebuild import _cli, built  # noqa: F401  (the sample's set built by the command)

RECORDS = pytest.mark.xfail(strict=True, reason="tests-first: rebuild check names changed records (2026-12-03)")

READ = {"document_tags.toml", "never_train.toml", "page_copies.toml", "turn_marks.toml", "returned_lines.toml",
        "empty_pictures.toml"}


def _plan(s):
    return s["output_root"] / "trainsets" / "C0001-train" / "plan.json"


def _make_row_changed(monkeypatch):
    from ghtr import trainset

    real = trainset.make_row

    def changed(line, *args, **kwargs):
        row, picture = real(line, *args, **kwargs)
        return ({**row, "text": row["text"] + "x"} if line["label"] == "docA/p1/l01" else row), picture

    monkeypatch.setattr(trainset, "make_row", changed)


def _tag_a_row(s, capsys):
    words = s["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "tw.txt").write_text("made-up owner words: that line is a stamp\n", encoding="utf-8")
    code, out = _cli(capsys, s, "records", "line-tag", "add", "docA/p1/l01", "--kind", "stamp", "--owner-words", "tw")
    assert code == 0, out


@RECORDS
def test_the_set_records_every_file_it_read(built):
    """training-set: The plan is what the trainer reads"""
    import hashlib

    s = built
    plan = json.loads(_plan(s).read_text(encoding="utf-8"))
    read = plan["inputs_read"]
    assert READ <= set(read)
    for name in READ:
        path = s["records_root"] / name
        assert read[name] == (hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None), name


@RECORDS
def test_rows_that_differ_under_the_same_records_stop_the_check(built, capsys, monkeypatch):
    """training-set: The plan is what the trainer reads"""
    s = built
    _make_row_changed(monkeypatch)
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 2 and "C0001-train: rows differ under the same records" in out and "docA/p1/l01: text" in out, out


@RECORDS
def test_rows_that_differ_after_a_record_changed_name_the_record(built, capsys):
    """training-set: The plan is what the trainer reads"""
    s = built
    _tag_a_row(s, capsys)                                   # a line tag added after the set was built
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 3, out
    assert "C0001-train: rows differ; these records changed since the set was built: document_tags.toml" in out, out
    assert "docA/p1/l01: only in the stored set" in out, out


@RECORDS
def test_an_old_plan_cannot_tell_the_cause(built, capsys, monkeypatch):
    """training-set: The plan is what the trainer reads"""
    s = built
    plan = json.loads(_plan(s).read_text(encoding="utf-8"))
    plan.pop("inputs_read", None)                           # a set built before release 6
    _plan(s).chmod(0o644)                                   # a written set's files are read-only
    _plan(s).write_text(json.dumps(plan), encoding="utf-8")
    _make_row_changed(monkeypatch)
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 2, out
    assert "this set's plan does not record its records files: the cause of a difference cannot be told" in out, out
    assert "docA/p1/l01: text" in out, out


def test_identical_rows_are_still_identical(built, capsys):
    """training-set: The plan is what the trainer reads"""
    s = built
    code, out = _cli(capsys, s, "trainset", "check", "C0001-train", "--rebuild")
    assert code == 0 and "C0001-train: rows identical" in out, out
