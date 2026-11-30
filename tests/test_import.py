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
    assert acc["saves"] == {"in": 9, "carried": 5, "waiting": 0, "listed": 4}
    assert acc["texts"] == {"in": 5, "carried": 2, "waiting": 0, "listed": 3}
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
    assert text[:2] == ["texts: 5 in, 2 carried, 0 waiting, 3 listed", "saves: 9 in, 5 carried, 0 waiting, 4 listed"]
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


def test_label_store_rows_are_traced(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    rows = _rows(extra=[("label_store", "label:rd1__d1__d1__p01__l01", "2026-01-06T10:00:00Z",
                         {"label": "made-up text one", "by": "human:audit", "why": ""}),
                        ("label_store", "label:rd1__d1__d1__p01__l07", "2026-01-06T10:01:00Z",
                         {"label": "made-up typed label", "by": "human:check", "why": "x→y"})])
    _register(setup, rows)
    acc = importing.dry_run(_cfg(setup), "labels", NOW)
    assert acc["texts"] == {"in": 5, "carried": 2, "waiting": 0, "listed": 3}   # label rows are never owner texts
    assert acc["listed"][importing.LABEL_CARRIED] == 1                     # the owner's own answer carries it
    assert acc["listed"][importing.LABEL_NOT_SHOWN] == 1 and acc["to_confirm"] == 1
    confirm = (setup["output_root"] / "import" / "labels" / "confirm.jsonl").read_text(encoding="utf-8")
    assert json.loads(confirm)["label"] == "made-up typed label"


def _store(setup, corrections, cutfixes=()):
    folder = setup["data_root"] / "import" / "desk_store"
    for name, docs in (("corrections", corrections), ("cutfixes", cutfixes)):
        (folder / name).mkdir(parents=True, exist_ok=True)
        for stem, data in docs:
            (folder / name / f"{stem}.json").write_text(json.dumps({"stem": stem, **data}), encoding="utf-8")
    from ghtr.importing import tree_digest

    manifest = setup["data_root"] / "import" / "import.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + '\n[files.desk_store]\npath = "desk_store"\n'
                        f'sha256 = "{tree_digest(folder)}"\ncopied_from = "a made-up desk store"\n'
                        'copied_at = "2026-01-09T08:00:00Z"\n', encoding="utf-8")


def test_store_check_by_line(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    rows = _rows(extra=[("answer", "answer:rd1__d1__d1__p01__l02", "2026-01-06T09:00:00Z",
                         {"text": "made-up text two, saved again"})])
    _register(setup, rows)
    _store(setup, [("rd1__d1__d1__p01__l01", {"text": "made-up text one"}),
                   ("rd1__d1__d1__p01__l02", {"text": "made-up text two, saved again"}),   # re-saved: the latest
                   ("zz7__d1__d1__p01__l04", {"text": "made-up text four"}),               # never carried
                   ("rd1__d1__d1__p01__l09", {"text": ""})],                               # no text: not counted
           cutfixes=[("cf1__d1__d1__p01__l02", {"corners": []})])
    acc = importing.dry_run(_cfg(setup), "store", NOW)
    assert acc["store"]["corrections"] == {"store": 3, "carried": 2, "missing": ["zz7__d1__d1__p01__l04"],
                                           "saved_more_than_once": 1}
    assert acc["store"]["cutfixes"] == {"store": 1, "carried": 1, "missing": []}
    assert acc["unexplained"] == 1                                         # a store line not carried is unexplained


# --- Keying by the old catalogue's line map, the card by the document's role (c1 revision) -----------------------------

LINE_TABLE = TABLE + '''
[families.ln1]
keyed_by = "line map"
stem = '^ln1__(?P<doc>[a-z0-9]+)__'

'''


def _line_setup(setup, rows):
    folder = setup["data_root"] / "import"
    _register(setup, rows, LINE_TABLE)
    line_map = {"ln1__a1__a1__p01__l01": "aaaa000000000001|l1", "ln1__t1__t1__p01__l02": "bbbb000000000002|l2",
                "ln1__a1__a1__p01__l03": "aaaa000000000001|box|1,2,3,4"}
    roles = {"a1": "training", "t1": "test"}
    extra = []
    for name, data in (("line_map", line_map), ("roles", roles)):
        text = json.dumps(data)
        (folder / f"{name}.json").write_text(text, encoding="utf-8")
        extra += [f"[files.{name}]", f'path = "{name}.json"', f'sha256 = "{hashlib.sha256(text.encode()).hexdigest()}"',
                  'copied_from = "made-up"', 'copied_at = "2026-01-09T08:00:00Z"', ""]
    manifest = folder / "import.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n" + "\n".join(extra), encoding="utf-8")


def test_line_keys_come_from_the_line_map_and_the_card_from_the_role(setup):
    """routing: Old desk keys are translated by a table that is data"""
    from ghtr import importing

    _line_setup(setup, _rows(extra=[("answer", "answer:ln1__a1__a1__p01__l01", "2026-01-06T09:00:00Z", {"text": "made-up x"}),
                                    ("answer", "answer:ln1__t1__t1__p01__l02", "2026-01-06T09:01:00Z", {"text": "made-up y"})]))
    importing.dry_run(_cfg(setup), "lines", NOW)
    export = json.loads((setup["output_root"] / "import" / "lines" / "export.json").read_text(encoding="utf-8"))
    keys = [e["key"] for e in export["collections"]["answers"] if e["key"].split("/")[1] in ("a1", "t1")]
    assert keys == ["read/a1/aaaa000000000001/l1", "testread/t1/bbbb000000000002/l2"]   # test document: test card


def test_stems_outside_the_line_map_wait_for_c2(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    _line_setup(setup, _rows(extra=[("answer", "answer:ln1__t1__t1__p02__l09", "2026-01-06T09:00:00Z",
                                     {"text": "made-up z"})]))
    acc = importing.dry_run(_cfg(setup), "waiting", NOW)
    assert acc["saves"] == {"in": 10, "carried": 5, "waiting": 1, "listed": 4}
    assert acc["texts"] == {"in": 6, "carried": 2, "waiting": 1, "listed": 3}
    assert acc["waiting"] == {"not in the old catalogue's line map: waits for the page map (c2)": 1}
    assert acc["waiting_detail"] == {"stems": 1, "with_owner_text": 1, "test_lines": 1}
    assert acc["unexplained"] == 0


def test_exclusions_become_exclude_flags_and_a_family_may_fix_a_part(setup):
    """routing: Old desk keys are translated by a table that is data"""
    from ghtr import importing

    table = TABLE.replace('[kinds]\n', '[kinds]\nexclusion = "flags"\nresponse = "taps"\n') + \
        "\n[families.convention]\ncard = \"oldcard\"\ncollection = \"taps\"\nstem = '^(?P<family>convention)$'\n" \
        'item = "answer"\n'
    rows = _rows(extra=[("exclusion", "exclusion:rd1__d1__d1__p01__l02", "2026-01-06T09:00:00Z",
                         {"reason": "made-up: printed", "source": "x"}),
                        ("response", "convention", "2026-01-06T09:01:00Z", {"text": "made-up answer"})])
    _register(setup, rows, table)
    importing.dry_run(_cfg(setup), "fixed", NOW)
    export = json.loads((setup["output_root"] / "import" / "fixed" / "export.json").read_text(encoding="utf-8"))
    flags = {e["key"]: e["fields"] for e in export["collections"]["flags"]}
    assert flags["read/d1/p01/l02"]["flag"] == "exclude" and flags["read/d1/p01/l02"]["reason"] == "made-up: printed"
    assert [e["key"] for e in export["collections"]["taps"]] == ["oldcard/convention/answer"]


def test_a_box_in_the_line_map_waits(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    _line_setup(setup, _rows(extra=[("answer", "answer:ln1__a1__a1__p01__l03", "2026-01-06T09:00:00Z",
                                     {"text": "made-up w"})]))
    acc = importing.dry_run(_cfg(setup), "box", NOW)
    assert acc["waiting"] == {importing.WAIT_BOX: 1} and acc["unexplained"] == 0


dated = pytest.mark.xfail(strict=True, reason="tests-first: date-only old times (0.2.5)")
TABLE_EX = TABLE.replace('[kinds]\n', '[kinds]\nexclusion = "flags"\n')
CORNERS = [[1, 2], [9, 2], [9, 8], [1, 8]]


@dated
def test_a_date_only_row_takes_its_recording_bound(setup):
    """ledger: The existing owner ledger is imported once, completely

    A row the old ledger dated without a time takes, as its time, the time of the last full-time row before it in the
    old chain (the old ledger had recorded that row before this one): a recording bound, marked as such, never the
    moment the owner acted; the date given and where the bound comes from are kept beside it."""
    from ghtr import importing

    rows = _rows(extra=[("cutfix", "cutfix:cf1__d1__d1__p01__l03", "2026-01-06T09:00:00Z", {"corners": CORNERS}),
                        ("exclusion", "exclusion:rd1__d1__d1__p01__l03", "2026-01-06", {"reason": "made-up: printed",
                                                                                         "source": "x"})])
    _register(setup, rows, TABLE_EX)
    acc = importing.dry_run(_cfg(setup), "dated", NOW)
    export = json.loads((setup["output_root"] / "import" / "dated" / "export.json").read_text(encoding="utf-8"))
    [flag] = [e for e in export["collections"]["flags"] if e["fields"].get("reason") == "made-up: printed"]
    assert flag["at"] == "2026-01-06T09:00:00Z"
    assert flag["fields"]["at_given"] == "2026-01-06"
    assert flag["fields"]["at_from"] == ("recorded in the old ledger after seq 10 at 2026-01-06T09:00:00Z; the old "
                                         "record gave only a date")
    assert flag["fields"]["at_kind"] == "the old ledger's recording time, not the moment the owner acted"
    assert acc["date_only"] == [{"seq": 11, "bound_seq": 10, "at": "2026-01-06T09:00:00Z", "state": "carried"}]


@dated
def test_every_imported_save_keeps_its_old_seq(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    importing.dry_run(_cfg(setup), "seqs", NOW)
    export = json.loads((setup["output_root"] / "import" / "seqs" / "export.json").read_text(encoding="utf-8"))
    saves = [e for c in export["collections"].values() for e in c]
    assert saves and all(isinstance(e["fields"].get("old_seq"), int) for e in saves)


@dated
def test_a_date_only_row_without_a_bound_or_contradicted_stops(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    first = [{"seq": 1, "kind": "exclusion", "key": "exclusion:rd1__d1__d1__p01__l03", "at": "2026-01-06", "payload": {}}]
    with pytest.raises(importing.ImportStopped, match=r"^seq 1: a date-only time with no full time before it"):
        importing.recording_bounds(first)
    later = [{"seq": 10, "kind": "msg", "key": "msg:mb__002", "at": "2026-01-07T09:00:00Z", "payload": {}},
             {"seq": 11, "kind": "exclusion", "key": "exclusion:rd1__d1__d1__p01__l03", "at": "2026-01-06", "payload": {}},
             {"seq": 12, "kind": "answer", "key": "answer:rd1__d1__d1__p01__l03", "at": "2026-01-06T10:00:00Z",
              "payload": {"text": "x"}}]
    with pytest.raises(importing.ImportStopped, match=r"^seq 11: a later save on this line \(seq 12\) is earlier than "
                                                      r"its recording bound"):
        importing.recording_bounds(later)


@dated
def test_a_recording_time_never_starts_the_two_minute_carry():
    """catalogue: A text belongs to the cut it was checked on"""
    from ghtr import texts

    answer = {"kind": "answer", "n": 1, "utc": "2026-01-06T09:00:00.000Z",
              "fields": {"cut": "kaaaa", "text": "made-up", "at_kind": "the old ledger's recording time, not the moment "
                                                                      "the owner acted"}}
    fix = {"kind": "cut fix", "n": 2, "utc": "2026-01-06T09:01:00.000Z", "fields": {"corners": CORNERS}}
    entries = texts.text_entries({"saves": [answer, fix]})
    assert [e["checked_by"] for e in entries] == ["typed"]
