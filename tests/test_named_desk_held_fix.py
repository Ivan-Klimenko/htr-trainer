"""The re-cut frozen card reads the held fix through the catalogue's own reader (2026-12-02; tests first).

A frozen line's re-cut may come from the old desk, in its page-relative units (imported from the old ledger); the
catalogue reads every fix through texts.fix_outline, which scales such corners to the page's pixels. The named desk's
second picture of a re-cut frozen line ("the picture from your cut") is made from the held fix read the same way; a
held fix with no outline on its page stops the build by name, in one line.
"""
import json
import time
from datetime import datetime, timezone

import pytest

from conftest import add_saves, stamp_for
from test_named_desk import _desk, _run, real_mix  # noqa: F401  (the sample shaped like the real desk)

HELD = pytest.mark.xfail(strict=True, reason="tests-first: a held fix read through the catalogue's own reader "
                                             "(2026-12-02)")
OLD_UNITS = [[0.02, 0.25], [0.8, 0.25], [0.8, 0.36], [0.02, 0.36]]


def _recut_desk(sample_setup, real_mix, tmp_path, capsys, fields):
    """Another held fix on the frozen docU/p1/o2 (later than the fixture's), a new catalogue build, and a named desk of
    its one re-cut card. -> (exit code, output)."""
    data, records = sample_setup["data_root"], sample_setup["records_root"]
    fix = ("cutfix/docU/p1/o2", "2026-01-08T11:30:00Z", fields)
    add_saves(data, records / "ledger", "cuts", [fix], "o2_again")
    stamp = stamp_for(records / "ledger", data / "desk_stamp", datetime.now(timezone.utc))
    time.sleep(1.05 - time.time() % 1)                                            # a catalogue run is named by its second
    code, out = _run(capsys, "catalogue", "build", "--stamp", stamp.name, "--config", str(sample_setup["config"]))
    assert code == 0, out
    lines = tmp_path / "recut.json"
    lines.write_text(json.dumps({"cards": [{"line": real_mix["ids"]["docU/p1/o2"], "card": "choice",
                                            "question": "re-cut frozen test line", "reason": "made-up"}]}),
                     encoding="utf-8")
    return _run(capsys, "desk", "named", "build", "--lines", str(lines), "--name", "r",
                "--config", str(sample_setup["config"]))


@HELD
def test_a_held_fix_in_the_old_desks_units_is_scaled_to_the_page(sample_setup, real_mix, tmp_path, capsys):
    """desk: One card per line, one mechanic per kind of card"""
    from PIL import Image

    from ghtr import testset

    code, out = _recut_desk(sample_setup, real_mix, tmp_path, capsys,
                            {"corners": OLD_UNITS, "imported_from": "old ledger seq 7 (made-up)"})
    assert code == 0, out
    folder, record = _desk(sample_setup, "r")
    [card] = record["cards"].values()
    page = (sample_setup["data_root"] / "pages" / "docU" / "p1.png").read_bytes()
    with Image.open(sample_setup["data_root"] / "pages" / "docU" / "p1.png") as opened:
        w, h = opened.size
    scaled = [[x * w, y * h] for x, y in OLD_UNITS]                                 # the catalogue's own reading
    assert (folder / card["pictures"][1]["picture"]).read_bytes() == testset.labelled_picture(page, scaled, "T/2",
                                                                                              None)


@HELD
def test_a_held_fix_with_no_outline_on_its_page_stops_the_build_by_name(sample_setup, real_mix, tmp_path, capsys):
    """desk: One card per line, one mechanic per kind of card"""
    code, out = _recut_desk(sample_setup, real_mix, tmp_path, capsys,
                            {"corners": [[0.5, 0.5]] * 4, "imported_from": "old ledger seq 8 (made-up)"})
    assert code == 2 and "the held fix of docU/p1/o2 has no outline on its page" in out, out
    assert "Traceback" not in out
    assert not (sample_setup["output_root"] / "desk-named" / "r").exists()
