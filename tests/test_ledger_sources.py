"""ledger: an imported record's identity is its source (research session 2026-12-01, after the real incident: a second
import by a later release re-appended 257 old cut fixes whose only difference was a field the import had learned to
write, `unit`). Tests first, 0.2.26.

- An imported save (one carrying `old_seq`) is identified by its source: collection, key and old seq. A source already
  in the ledger is never appended again, whatever fields the import adds later. Desk saves (no old seq) keep content
  identity, as today.
- A ledger already holding two records of one source (the 257 on the server) is read once: the first is read and
  counted, the later ones listed by name as "re-imported with a later field: <fields>".
- The import's dry run states "would add N records" against the current ledger, by kind; the apply refuses when the
  ledger would now take a different number."""
from datetime import timedelta

import pytest

from conftest import add_saves, stamp_for, sync_exports

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
OLD_FIX = {"box": [10, 20, 600, 60], "imported_from": "old ledger seq 9", "old_seq": 9}
WITH_UNIT = {**OLD_FIX, "unit": "corners in page-relative units of the old desk"}


def test_a_known_source_is_never_appended_again(sample_setup, tmp_path):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import ledger

    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docA/p1/l02", "2026-01-07T09:00:00Z", OLD_FIX)], "imp1")
    n = len(ledger.read(home))
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docA/p1/l02", "2026-01-07T09:00:00Z", WITH_UNIT)], "imp2")
    assert len(ledger.read(home)) == n                                   # the same source with a later field: not new


def _ledger_with_a_repeat(sample_setup, tmp_path):
    """The server's state: the same old cut fix twice, the second with the later field (written by the old sync)."""
    from ghtr import ledger

    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    add_saves(sample_setup["data_root"], home, "cuts", [("cutfix/docA/p1/l02", "2026-01-07T09:00:00Z", OLD_FIX)], "imp1")
    records = ledger.read(home)
    save = {"collection": "cuts", "kind": "cut fix", "key": "cutfix/docA/p1/l02", "at": "2026-01-07T09:00:00Z",
            "utc": "2026-01-07T09:00:00Z", "fields": WITH_UNIT, "source": "made-up: a later import"}
    planted = next(r for r in records if r["fields"].get("old_seq") == 9)
    save = {k: planted[k] for k in planted if k not in ("n", "id", "prev", "hash", "fields")} | {"fields": WITH_UNIT}
    ledger.write_segment(home, records, [save], "imp2.json")             # as the old content-identity sync did
    return home


def test_a_repeated_source_is_read_once_and_listed(sample_setup, tmp_path):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import catalogue
    from ghtr.config import load

    home = _ledger_with_a_repeat(sample_setup, tmp_path)
    cfg = load(sample_setup["config"])
    from datetime import datetime, timezone
    now = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    repeats = cat.record["repeated_sources"]
    assert [(r["source"], r["later_fields"]) for r in repeats] == [(["cuts", "cutfix/docA/p1/l02", 9], ["unit"])]
    assert repeats[0]["why"] == "re-imported with a later field: unit"
    line = next(x for x in cat.lines.values() if x["label"] == "docA/p1/l02")
    assert sum(1 for s in line["saves"] if s["kind"] == "cut fix" and s["fields"].get("old_seq") == 9) == 1


def test_the_dry_run_states_what_it_would_add_and_the_apply_checks_it(tmp_path, sample_setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from conftest import SAMPLE_INPUTS, write_config
    from test_import import NOW, _register, _rows

    from ghtr import importing
    from ghtr.config import load

    config = write_config(tmp_path / "ghtr_import.toml", sample_setup["roots"], {**SAMPLE_INPUTS, "import": ["read", "list"]})
    _register(sample_setup, _rows())
    cfg = load(config)
    acc = importing.dry_run(cfg, "first", NOW)
    assert acc["would_add"] == {"records": 5, "by_kind": {"answers": 2, "cuts": 1, "flags": 1, "messages": 1}}
    importing.apply(cfg, "first")
    acc2 = importing.dry_run(cfg, "again", NOW)
    assert acc2["would_add"] == {"records": 0, "by_kind": {}}
    text = (sample_setup["output_root"] / "import" / "again" / "accounting.txt").read_text(encoding="utf-8")
    assert "would add 0 records to the ledger" in text
    _register(sample_setup, _rows(extra=[("answer", "answer:rd1__d1__d1__p01__l07", "2026-01-06T09:00:00Z",
                                           {"text": "made-up seven"})]))
    importing.dry_run(cfg, "third", NOW)
    ledger_home = sample_setup["records_root"] / "ledger"
    add_saves(sample_setup["data_root"], ledger_home, "answers",
              [("read/d1/p01/l07", "2026-01-06T09:00:00Z", {"text": "made-up seven", "imported_from": "old ledger seq 10",
                                                            "old_seq": 10})], "racing")       # the ledger moved meanwhile
    with pytest.raises(importing.ImportStopped, match=r"the ledger changed since the dry run third: it would now add 0 "
                                                       r"records, the dry run said 1"):
        importing.apply(cfg, "third")


def test_a_dry_run_without_its_would_add_count_is_never_applied(tmp_path, sample_setup):
    """ledger: The existing owner ledger is imported once, completely

    A dry run made by a release that did not state what it would add (as the one that re-appended 257 records) is
    refused at apply: it must be run again (added 2026-12-01; the helper's first choice applied it unchecked)."""
    import json

    from conftest import SAMPLE_INPUTS, write_config
    from test_import import NOW, _register, _rows

    from ghtr import importing
    from ghtr.config import load

    config = write_config(tmp_path / "ghtr_import.toml", sample_setup["roots"], {**SAMPLE_INPUTS, "import": ["read", "list"]})
    _register(sample_setup, _rows())
    cfg = load(config)
    importing.dry_run(cfg, "old", NOW)
    path = sample_setup["output_root"] / "import" / "old" / "accounting.json"
    acc = json.loads(path.read_text(encoding="utf-8"))
    acc.pop("would_add")                                                 # as an older release wrote it
    path.chmod(0o644)
    path.write_text(json.dumps(acc), encoding="utf-8")
    with pytest.raises(importing.ImportStopped, match=r"dry run old states no would-add count: run the dry run again "
                                                       r"with this release"):
        importing.apply(cfg, "old")
