"""ledger: waiting rows whose line the old-test input names are carried (research session 2026-12-01; the real case:
the envelope line, whose owner cut and texts waited for the page map because the old line map named a box). Tests
first, 0.2.25.

With the old-test input registered, the record import keys a row that waits for the page map (c2) to the old-test line
whose stem it names (with or without a card prefix); it is carried, counted apart, and every other waiting row still
waits. Applied after the first import, it lands as a second, appended ledger segment; the first is untouched; old seqs
and recording times kept. The catalogue places the carried texts by the text-before-fix rule."""
import hashlib
import json

import pytest

from conftest import SAMPLE_INPUTS, write_config
from test_import import LINE_TABLE, NOW, _cfg, _register, _rows



@pytest.fixture
def setup(sample_setup, tmp_path):
    """As test_import's: the sample with the import input registered."""
    config = write_config(tmp_path / "ghtr_import.toml", sample_setup["roots"], {**SAMPLE_INPUTS, "import": ["read", "list"]})
    return {**sample_setup, "config": config}


ot = pytest.mark.xfail(strict=True, reason="tests-first: waiting rows of old-test lines carried (0.2.25)")

TABLE_AR = LINE_TABLE + '''
[families.ar1]
keyed_by = "line map"
stem = '^ar1__nplg__(?P<doc>[a-z0-9]+)__'

[families.nplg]
keyed_by = "line map"
stem = '^nplg__(?P<doc>[a-z0-9]+)__'

'''
STEM = "nplg__t1__t1__p01__l04"


def _old_rows():
    """The made-up old ledger plus the envelope-like line: an early text, the owner's cut fix and a later text under the
    card-prefixed key, a note under the plain stem; and one other waiting row on a line the old test does not hold."""
    corners = [[0.1, 0.2], [0.9, 0.2], [0.9, 0.8], [0.1, 0.8]]
    return _rows(extra=[("answer", f"answer:ar1__{STEM}", "2026-01-06T09:00:00Z", {"text": "made-up early"}),
                        ("cutfix", f"cutfix:ar1__{STEM}", "2026-01-06T09:05:00Z", {"corners": corners}),
                        ("answer", f"answer:ar1__{STEM}", "2026-01-06T09:06:00Z", {"text": "made-up later"}),
                        ("answer", "answer:ar1__nplg__t1__t1__p01__l09", "2026-01-06T09:07:00Z", {"text": "made-up z"}),
                        ("msg", f"msg:{STEM}", "2026-01-06T09:08:00Z", {"text": "made-up note"})])   # a note (research)


def _files(setup):
    folder = setup["data_root"] / "import"
    _register(setup, _old_rows(), TABLE_AR)
    line_map = {f"ar1__{STEM}": "bbbb000000000002|box|1,2,3,4",       # the old line map names a box: waits (c2)
                STEM: "bbbb000000000002|box|1,2,3,4"}
    roles = {"t1": "test"}
    extra = []
    for name, data in (("line_map", line_map), ("roles", roles)):
        text = json.dumps(data)
        (folder / f"{name}.json").write_text(text, encoding="utf-8")
        extra += [f"[files.{name}]", f'path = "{name}.json"', f'sha256 = "{hashlib.sha256(text.encode()).hexdigest()}"',
                  'copied_from = "made-up"', 'copied_at = "2026-01-09T08:00:00Z"', ""]
    manifest = folder / "import.toml"
    manifest.write_text(manifest.read_text(encoding="utf-8") + "\n" + "\n".join(extra), encoding="utf-8")


def _old_test(setup):
    """Register an old-test input whose one entry is the box line (an owner fix, no layout line)."""
    from ghtr import oldtest

    entry = {"stem": STEM, "label": "t1/p01/o1", "doc": "t1", "page": "t1/p01.png", "set": "headline",
             "state": "in test", "cut_source": "owner fix", "cut": "owner fix 2026-01-06", "box": [1, 2, 3, 4],
             "map_form": "box", "no_layout_line": True, "text": "made-up later"}
    oldtest.write_input(setup["data_root"] / "old_test", [entry], source="made-up old test")
    config = setup["config"]
    text = config.read_text(encoding="utf-8")
    config.write_text(text.replace("[inputs]\n", '[inputs]\n"old_test" = ["read", "list"]\n'), encoding="utf-8")


@ot
def test_the_waiting_rows_of_an_old_test_line_are_carried_to_it(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing

    _files(setup)
    before = importing.dry_run(_cfg(setup), "before", NOW)
    assert before["saves"]["waiting"] == 5                            # the box line's four rows + the other one
    _old_test(setup)
    acc = importing.dry_run(_cfg(setup), "after", NOW)
    assert acc["saves"]["waiting"] == 1                               # the line the old test does not hold still waits
    assert acc["old_test_lines"] == {"rows": 4, "lines": 1, "labels": ["t1/p01/o1"]}
    by_seq = {e["fields"]["old_seq"]: e for c in json.loads((setup["output_root"] / "import" / "after" / "export.json")
                                                             .read_text(encoding="utf-8"))["collections"].values() for e in c}
    assert by_seq[14]["fields"].get("text") == "made-up note"           # the note carried with its old seq
    assert acc["unexplained"] == 0
    export = json.loads((setup["output_root"] / "import" / "after" / "export.json").read_text(encoding="utf-8"))
    carried = [e for c in export["collections"].values() for e in c if e["key"].endswith("/o1")]
    assert sorted(e["key"] for e in carried) == ["cutfix/t1/p01/o1", "testread/t1/p01/o1", "testread/t1/p01/o1"]
    assert sorted(e["fields"]["old_seq"] for e in carried) == [10, 11, 12]


@ot
def test_carried_rows_land_as_a_second_segment_and_the_first_is_untouched(setup):
    """ledger: The existing owner ledger is imported once, completely"""
    from ghtr import importing, ledger

    _files(setup)
    cfg = _cfg(setup)
    importing.dry_run(cfg, "first", NOW)
    importing.apply(cfg, "first")
    home = setup["records_root"] / "ledger"
    first = ledger.segments(home)
    digest = {p.name: hashlib.sha256(b"".join(f.read_bytes() for f in sorted(p.rglob("*")) if f.is_file())).hexdigest()
              for p in first}
    n_before = len(ledger.read(home))
    _old_test(setup)
    cfg = _cfg(setup)
    importing.dry_run(cfg, "second", NOW)
    importing.apply(cfg, "second")
    after = ledger.segments(home)
    assert len(after) == len(first) + 1
    for p in first:                                                    # the first segment: byte for byte as it was
        assert hashlib.sha256(b"".join(f.read_bytes() for f in sorted(p.rglob("*")) if f.is_file())).hexdigest() \
            == digest[p.name]
    added = ledger.read(home)[n_before:]
    assert len(added) == 4 and sorted(r["fields"]["old_seq"] for r in added) == [10, 11, 12, 14]
