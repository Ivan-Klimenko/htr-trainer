"""ledger: The existing owner ledger is imported once, completely. routing: Old desk keys are translated by a table that
is data.

The import (c1) reads copies registered in the data root's `import` folder (`import/import.toml`: each file with its
sha256, where it was copied from and when; the import never opens the old project's folder). The old ledger is a chain
of rows (seq, kind, key, at, payload, prev, h). The records file `old_keys.toml` translates: old kinds to new
collections (or a reason they are not owner saves), and each old key family to a new card with a pattern for its stem
(or a reason it is retired). A dry run writes, under the output root only, a new-ledger export, the listed rows with their
reasons and the accounting (plain words first); `importing.apply` syncs that export into the records ledger. Cut
identities are resolved against the real layouts later (c2); here each save keeps its old cut details.
"""
import hashlib
import json
from datetime import datetime, timezone

import pytest

import stray
from conftest import SAMPLE_INPUTS, write_config

NOW = datetime(2026, 1, 9, 9, 0, tzinfo=timezone.utc)
TABLE = r'''
[kinds]
answer = "answers"
cutfix = "cuts"
flag = "flags"
msg = "messages"

[kinds_listed]
label_store = "machine labels: they come with the machine-label files, not as owner saves"

[families.rd1]
card = "read"
stem = '^rd1__(?P<doc>[a-z0-9]+)__[a-z0-9]+__(?P<page>p\d+)__(?P<line>l\d+)$'

[families.cf1]
card = "cutfix"
stem = '^cf1__(?P<doc>[a-z0-9]+)__[a-z0-9]+__(?P<page>p\d+)__(?P<line>l\d+)$'

[families.mb]
card = "msg"
stem = '^mb__(?P<id>[0-9]+)$'

[retired.xx9]
reason = "a retired card's answers (made-up)"
'''


def _rows(extra=()):
    """A made-up old ledger: nine rows (and any extra), chained by prev and h."""
    base = [("answer", "answer:rd1__d1__d1__p01__l01", "2026-01-05T09:00:00Z", {"text": "made-up text one",
                                                                              "for_cut_at": "2026-01-04T10:00:00Z"}),
            ("answer", "answer:rd1__d1__d1__p01__l02", "2026-01-05T09:01:00Z", {"text": "made-up text two"}),
            ("answer", "answer:xx9__d1__d1__p01__l03", "2026-01-05T09:02:00Z", {"text": "made-up text three"}),
            ("answer", "answer:zz7__d1__d1__p01__l04", "2026-01-05T09:03:00Z", {"text": "made-up text four"}),
            ("answer", "answer:rd1__d1__d1__p01__l01", "2026-01-05T09:00:00Z", {"text": "made-up text one",
                                                                              "for_cut_at": "2026-01-04T10:00:00Z"}),
            ("cutfix", "cutfix:cf1__d1__d1__p01__l02", "2026-01-05T09:04:00Z", {"corners": [[1, 2], [9, 2], [9, 8],
                                                                                           [1, 8]]}),
            ("msg", "msg:mb__001", "2026-01-05T09:05:00Z", {"text": "a made-up message"}),
            ("label_store", "label:rd1__d1__d1__p01__l05", "2026-01-05T09:06:00Z", {"label": "x", "by": "m"}),
            ("flag", "flag:rd1__d1__d1__p01__l03", "2026-01-05T09:07:00Z", {"kind": "no text"})]
    out, prev = [], "0" * 40
    for seq, (kind, key, at, payload) in enumerate(base + list(extra), 1):
        h = hashlib.sha1(f"{prev}{seq}{key}{at}".encode()).hexdigest()
        out.append({"seq": seq, "kind": kind, "key": key, "task": "made-up", "at": at, "source": "made-up",
                    "payload": payload, "sha": "x", "prev": prev, "h": h})
        prev = h
    return out


def _register(sample_setup, rows, table=TABLE):
    folder = sample_setup["data_root"] / "import"
    folder.mkdir(exist_ok=True)
    data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8")
    (folder / "owner_ledger.jsonl").write_bytes(data)
    (folder / "import.toml").write_text(
        '[files.owner_ledger]\npath = "owner_ledger.jsonl"\n'
        f'sha256 = "{hashlib.sha256(data).hexdigest()}"\ncopied_from = "the old project\'s ledger copy (made-up)"\n'
        'copied_at = "2026-01-09T08:00:00Z"\n', encoding="utf-8")
    (sample_setup["records_root"] / "old_keys.toml").write_text(table, encoding="utf-8")


@pytest.fixture
def setup(sample_setup, tmp_path):
    inputs = {**SAMPLE_INPUTS, "import": ["read", "list"]}
    config = write_config(tmp_path / "ghtr_import.toml", sample_setup["roots"], inputs)
    _register(sample_setup, _rows())
    return {**sample_setup, "config": config}


def _cfg(setup):
    from ghtr.config import load

    return load(setup["config"])


def test_import_is_complete(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    acc = importing.dry_run(_cfg(setup), "first", NOW)
    assert acc["saves"] == {"in": 9, "carried": 5, "listed": 4}
    assert acc["texts"] == {"in": 5, "carried": 2, "listed": 3}
    assert acc["listed"] == {"a retired card's answers (made-up)": 1, "no translation for family zz7": 1,
                             "the same save twice in the old ledger": 1,
                             "machine labels: they come with the machine-label files, not as owner saves": 1}
    assert acc["unexplained"] == 0
    for kind, row in acc["by_kind"].items():
        assert row["read"] == row["carried"] + sum(row["listed"].values()), kind


def test_owner_summary_comes_first(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    importing.dry_run(_cfg(setup), "first", NOW)
    text = (setup["output_root"] / "import" / "first" / "accounting.txt").read_text(encoding="utf-8").splitlines()
    assert text[:2] == ["texts: 5 in, 2 carried, 3 listed", "saves: 9 in, 5 carried, 4 listed"]
    assert text[-1] == "unexplained: 0"


def test_old_key_translation(setup):
    """routing: Old desk keys are translated by a table that is data"""
    from ghtr import importing

    importing.dry_run(_cfg(setup), "first", NOW)
    export = json.loads((setup["output_root"] / "import" / "first" / "export.json").read_text(encoding="utf-8"))
    keys = {c: [e["key"] for e in entries] for c, entries in export["collections"].items()}
    assert keys == {"answers": ["read/d1/p01/l01", "read/d1/p01/l02"], "cuts": ["cutfix/d1/p01/l02"],
                    "flags": ["read/d1/p01/l03"], "messages": ["msg/001"]}
    first = export["collections"]["answers"][0]
    assert first["fields"]["text"] == "made-up text one" and first["fields"]["old"]["for_cut_at"]


def test_untranslated_old_keys_listed(setup):
    """routing: Old desk keys are translated by a table that is data

    Known-bad: an old key family with no translation"""
    from ghtr import importing

    importing.dry_run(_cfg(setup), "first", NOW)
    listed = [json.loads(x) for x in (setup["output_root"] / "import" / "first" / "listed.jsonl")
              .read_text(encoding="utf-8").splitlines()]
    gap = [x for x in listed if x["reason"] == "no translation for family zz7"]
    assert [x["seq"] for x in gap] == [4]                                  # listed, never guessed


def test_dry_run_changes_nothing_current_and_apply_syncs(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing, ledger

    cfg = _cfg(setup)
    importing.dry_run(cfg, "first", NOW)
    home = setup["records_root"] / "ledger"
    assert not home.exists() or not ledger.read(home)                      # a dry run is never current
    importing.apply(cfg, "first")
    assert len(ledger.read(home)) == 5


def test_rerun_is_byte_identical_and_a_later_export_only_adds(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing, ledger

    cfg = _cfg(setup)
    importing.dry_run(cfg, "a", NOW)
    importing.dry_run(cfg, "b", NOW)
    out = setup["output_root"] / "import"
    for name in ("export.json", "listed.jsonl", "accounting.json", "accounting.txt"):
        assert (out / "a" / name).read_bytes() == (out / "b" / name).read_bytes(), name
    importing.apply(cfg, "a")
    _register(setup, _rows(extra=[("answer", "answer:rd1__d1__d1__p01__l06", "2026-01-06T09:00:00Z",
                                   {"text": "made-up text six"})]))
    importing.dry_run(cfg, "c", NOW)
    importing.apply(cfg, "c")
    importing.apply(cfg, "c")                                              # twice: nothing more
    assert len(ledger.read(setup["records_root"] / "ledger")) == 6


def test_known_bad_import_input_changed(setup):
    """ledger: The existing owner ledger is imported once, completely

    Known-bad: one old record missing from the new chain"""
    from ghtr import importing

    path = setup["data_root"] / "import" / "owner_ledger.jsonl"
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    path.write_text("".join(json.dumps(r) + "\n" for r in rows[:3] + rows[4:]), encoding="utf-8")
    with pytest.raises(importing.ImportStopped, match=r"import/owner_ledger\.jsonl: sha256 [0-9a-f]{64} is not the one "
                                                      r"recorded when it was copied"):
        importing.dry_run(_cfg(setup), "first", NOW)
    _register(setup, _rows()[:3] + _rows()[4:])                            # registered as is: the chain has a hole
    with pytest.raises(importing.ImportStopped, match=r"old ledger: seq 5 follows 3"):
        importing.dry_run(_cfg(setup), "first", NOW)


def test_import_writes_nothing_under_the_repository(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    root = stray.repository_root()
    before = stray.tree_state(root)
    importing.dry_run(_cfg(setup), "first", NOW)
    importing.apply(_cfg(setup), "first")
    assert stray.stray(before, stray.tree_state(root)) == []


def test_labels_typed_by_a_person_are_owner_texts(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    rows = _rows(extra=[("label_store", "label:rd1__d1__d1__p01__l07", "2026-01-06T10:00:00Z",
                         {"label": "made-up typed label", "by": "human:audit", "why": ""})])
    _register(setup, rows, TABLE.replace('[kinds_listed]\nlabel_store = "machine labels: they come with the machine-label '
                                         'files, not as owner saves"\n', '[kinds_listed]\n').replace(
        'msg = "messages"\n', 'msg = "messages"\nlabel_store = "answers"\n'))
    acc = importing.dry_run(_cfg(setup), "labels", NOW)
    assert acc["texts"] == {"in": 6, "carried": 3, "listed": 3}            # the person-typed label is an owner text
    export = json.loads((setup["output_root"] / "import" / "labels" / "export.json").read_text(encoding="utf-8"))
    assert "made-up typed label" in [e["fields"].get("text") for e in export["collections"]["answers"]]
