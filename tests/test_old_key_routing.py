"""An owner answer keyed by an old stem reaches its old-test line (2026-12-02; tests first).

The old desk keyed some answers `<card>/<doc>/old/<stem>`, the line named by its old-test stem. When the registered
old-test input names that stem, the answer is routed to the entry's line, like an answer keyed by the line's place:
the line takes the owner's text, and the save is applied, not listed as not applied. Both stem forms: a modern line's
"nplg" stem, and (the real case) a teacher stem whose entry the line map gives as "old|<stem>", a frozen teacher line
on a page without a layout.
"""
import pytest

import json

from conftest import add_saves
from test_old_test_build import _catalogue, _png, _setup

ROUTED = pytest.mark.xfail(strict=True, reason="tests-first: an answer keyed by an old stem routed to its old-test line "
                                               "(2026-12-02)")
KEY = "testread/docU/old/nplg__docU__docU__p01__l02"         # o2's stem in the old-test input


@ROUTED
def test_an_answer_keyed_by_an_old_stem_reaches_its_frozen_old_test_line(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for

    docU/p1/o2 is a frozen old-test line with no answer keyed by its place; the owner's answer keyed by its old stem
    gives it the owner's text: "in test", not "no owner text in the ledger"."""
    cfg, home = _setup(sample_setup, tmp_path, o2_text=False)
    before = next(x for x in _catalogue(cfg, home, tmp_path).lines.values() if x["label"] == "docU/p1/o2")
    assert before["state"] == "no owner text in the ledger"                       # the plant holds
    add_saves(sample_setup["data_root"], home, "answers", [(KEY, "2026-01-08T10:02:00Z", {"text": "made-up line two"})],
              "u_old_key")
    (tmp_path / "again").mkdir()
    cat = _catalogue(cfg, home, tmp_path / "again")
    o2 = next(x for x in cat.lines.values() if x["label"] == "docU/p1/o2")
    assert not [x for x in cat.accounting["answer"]["not_applied"] if x["key"] == KEY]
    assert (o2["text"], o2["state"]) == ("made-up line two", "in test")


TEACHER_STEM = "teacher__docW__p01__l03"
TEACHER_KEY = f"testread/docW/old/{TEACHER_STEM}"


def _teacher_entry(sample_setup, tmp_path):
    """The docU setup plus docW: a teacher-test document whose page has no layout, and one frozen teacher line in the
    old-test input under its teacher stem (line map "old|<stem>"), with no answer keyed by its place."""
    from ghtr import oldtest

    cfg, home = _setup(sample_setup, tmp_path)
    data, records = sample_setup["data_root"], sample_setup["records_root"]
    (data / "pages" / "docW").mkdir()
    (data / "pages" / "docW" / "p01.png").write_bytes(_png(640, 300, 245))
    split = records / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + '\n[documents.docW]\nrole = "teacher test"\n'
                     'source = "decision:D0001"\n', encoding="utf-8")
    folder = data / oldtest.INPUT
    (folder / oldtest.CROPS / "w3.png").write_bytes(_png(420, 40, 235))
    entries = json.loads((folder / oldtest.ENTRIES).read_text(encoding="utf-8"))["entries"]
    entries += oldtest.build_input([{"stem": TEACHER_STEM, "doc": "docW", "set": "main", "text": "made-up teacher line",
                                     "image": "w3.png", "cut": "test crop (pinned)"}], folder / oldtest.CROPS,
                                   {TEACHER_STEM: f"old|{TEACHER_STEM}"}, {}, page_names=["docW/p01.png"])
    oldtest.write_input(folder, entries, source="made-up old test")
    return cfg, home


@ROUTED
def test_an_answer_keyed_by_a_teacher_stem_reaches_its_frozen_teacher_line(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for

    The real key form: testread/docW/old/teacher__docW__p01__l03 gives docW/p01/l03 (frozen, map form "old") the
    owner's text: "in test", not "no owner text in the ledger"."""
    cfg, home = _teacher_entry(sample_setup, tmp_path)
    before = next(x for x in _catalogue(cfg, home, tmp_path).lines.values() if x["label"] == "docW/p01/l03")
    assert before["current_cut"] == "frozen" and before["old_test"]["map_form"] == "old"     # the plant holds
    assert before["state"] == "no owner text in the ledger"
    add_saves(sample_setup["data_root"], home, "answers",
              [(TEACHER_KEY, "2026-01-08T10:02:00Z", {"text": "made-up teacher text"})], "w_old_key")
    (tmp_path / "again").mkdir()
    cat = _catalogue(cfg, home, tmp_path / "again")
    line = next(x for x in cat.lines.values() if x["label"] == "docW/p01/l03")
    assert not [x for x in cat.accounting["answer"]["not_applied"] if x["key"] == TEACHER_KEY]
    assert (line["text"], line["state"]) == ("made-up teacher text", "in test")
