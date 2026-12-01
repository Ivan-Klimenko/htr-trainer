"""test-sets: every line-map form of the old test, and an import that leaves nothing behind on failure (agreed with the
research session, 2026-12-01; tests first). All names here are made up.

The old line map's values come in six forms: a layout line "<page id>|l<n>"; a box "<page id>|box|x0,y0,x1,y1" (or the
plain "<page id>|x0,y0,x1,y1"); a teacher line "teacher|<teacher stem>" or "old|<teacher stem>" (the page found by name
from the stem); a development key "dev|<stem>" (not used by an old test: refused by name); a whole document
"modern|<doc>" (a document entry, never a line). Anything else is refused by name.
"""
import io

import pytest

def _png(w=200, h=30):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), 255).save(out, format="PNG")
    return out.getvalue()


def _row(stem, doc, set_name="main", image="a.png", cut="owner fix 2026-01-02"):
    return {"stem": stem, "doc": doc, "set": set_name, "text": "x y", "image": image, "cut": cut}


@pytest.fixture
def crops(tmp_path):
    folder = tmp_path / "crops"
    folder.mkdir()
    (folder / "a.png").write_bytes(_png())
    return folder


PAGES = {"docOA/p01.jpg", "botX/p01.jpg", "tch_wl/p02.jpg", "docOD/p01.jpg"}
PAGE_MAP = {"pa": "docOA/p01.jpg", "pd": "docOD/p01.jpg"}


@pytest.mark.parametrize("value", ["pa|box|10,20,300,60", "pa|10,20,300,60"])
def test_a_box_line_gets_a_label_of_its_own_in_both_spellings(crops, value):
    """test-sets: Built from the catalogue, never from the desk"""
    from ghtr import oldtest

    stem = "nplg__docOA__docOA__p01__l03"
    e = oldtest.build_input([_row(stem, "docOA")], crops, {stem: value}, PAGE_MAP, page_names=PAGES)[0]
    assert (e["label"], e["no_layout_line"], e["box"], e["map_form"]) == ("docOA/p01/o3", True, [10, 20, 300, 60], "box")


@pytest.mark.parametrize("prefix", ["teacher", "old"])
def test_teacher_and_old_lines_resolve_their_page_by_name_from_the_stem(crops, prefix):
    """test-sets: The fixed teacher draw is a records file"""
    from ghtr import oldtest

    rows = [_row("teacher__botX__p01__l13", "botX"), _row("teacher__tch_wl__p02__l1", "tch_wl")]
    line_map = {r["stem"]: f"{prefix}|{r['stem']}" for r in rows}
    entries = oldtest.build_input(rows, crops, line_map, PAGE_MAP, page_names=PAGES)
    assert [(e["label"], e["page"], e["map_form"]) for e in entries] == [
        ("botX/p01/l13", "botX/p01.jpg", prefix), ("tch_wl/p02/l1", "tch_wl/p02.jpg", prefix)]


def test_a_teacher_line_whose_page_is_not_registered_is_refused_by_name(crops):
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest

    stem = "teacher__botY__p01__l2"
    with pytest.raises(oldtest.OldTestError, match=r"teacher__botY__p01__l2: no page botY/p01 among the registered pages"):
        oldtest.build_input([_row(stem, "botY")], crops, {stem: f"teacher|{stem}"}, PAGE_MAP, page_names=PAGES)


def test_a_whole_document_entry_is_never_a_line(crops):
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest

    left = [{"stem": "docOD", "doc": "docOD", "state": "excluded", "reason": "made-up: every row of this document"}]
    e = oldtest.build_input([], crops, {"docOD": "modern|docOD"}, PAGE_MAP, left=left, page_names=PAGES)[0]
    assert (e["kind"], e["label"], e["set"], e["state"], e["map_form"]) == ("document", "docOD", None, "excluded", "document")
    assert "page" not in e
    with pytest.raises(oldtest.OldTestError, match=r"docOD: a whole-document entry among the scored rows"):
        oldtest.build_input([_row("docOD", "docOD")], crops, {"docOD": "modern|docOD"}, PAGE_MAP, page_names=PAGES)


@pytest.mark.parametrize("value, message", [("dev|rp__docOA__p01__l1", "a development-line key in an old test: {stem}"),
                                            ("weird|x", "{stem}: an unknown line map form 'weird|x'")])
def test_development_keys_and_unknown_forms_are_refused_by_name(crops, value, message):
    """test-sets: No line leaves a test silently"""
    import re

    from ghtr import oldtest

    stem = "vh2__rp__docOA__p01__l1"
    with pytest.raises(oldtest.OldTestError, match=re.escape(message.format(stem=stem))):
        oldtest.build_input([_row(stem, "docOA")], crops, {stem: value}, PAGE_MAP, page_names=PAGES)


def test_the_form_count_check_prints_its_table_and_stops_on_an_unknown_form():
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest

    good = {"s1": "pa|l1", "s2": "pa|box|1,2,3,4", "s3": "teacher|teacher__botX__p01__l1", "s4": "old|teacher__botX__p01__l2",
            "s5": "dev|rp__docOA__p01__l1", "s6": "modern|docOD"}
    counts = oldtest.map_forms(good)
    assert counts == {"layout line": 1, "box": 1, "teacher": 1, "old": 1, "dev": 1, "document": 1}
    assert "layout line" in oldtest.forms_table(counts)
    with pytest.raises(oldtest.OldTestError, match=r"the line map holds an unknown form: 1 value \(e\.g\. s7 = 'weird\|x'\)"):
        oldtest.map_forms({**good, "s7": "weird|x"})


def test_a_failure_mid_copy_leaves_nothing_under_the_inputs_name(sample_setup, tmp_path, monkeypatch, capsys):
    """test-sets: Owner changes enter only through the ledger

    The crops are copied into a temporary folder beside the input and renamed into place only together with
    entries.json; a failure in the middle of the copy leaves nothing under the input's name."""
    from test_old_test_import import _files, _run

    from ghtr import oldtest

    _files(sample_setup, tmp_path)
    copied = []
    real = oldtest._copy_crop

    def failing(src, dst):
        if copied:
            raise OSError("made-up: the disk filled during the copy")
        copied.append(src)
        return real(src, dst)
    monkeypatch.setattr(oldtest, "_copy_crop", failing)
    assert _run(sample_setup, tmp_path) == 1
    assert "the disk filled during the copy" in capsys.readouterr().out
    folder = sample_setup["data_root"] / "old_test"
    assert not (folder / "entries.json").exists() and not (folder / "crops").exists()
    assert not [p for p in folder.parent.iterdir() if p.name.startswith(".old_test")]   # no temporary folder left



@pytest.mark.xfail(strict=True, reason="tests-first: a teacher line id with a letter suffix (2026-12-01)")
def test_a_teacher_line_id_may_carry_a_letter_suffix(crops):
    """test-sets: The fixed teacher draw is a records file

    The real teacher block has a line "l49b" (a line split after the draw); its stem parses, the label keeps the
    suffix; a line id that is not l<number>[letter] stays refused."""
    from ghtr import oldtest

    good = "teacher__botX__p01__l49b"
    left = [{"stem": good, "doc": "botX", "state": "teacher", "reason": "made-up"}]
    e = oldtest.build_input([], crops, {good: f"teacher|{good}"}, PAGE_MAP, left=left, page_names=PAGES)[0]
    assert e["label"] == "botX/p01/l49b"
    bad = "teacher__botX__p01__x"
    with pytest.raises(oldtest.OldTestError, match="a teacher stem that does not parse"):
        oldtest.build_input([], crops, {bad: f"teacher|{bad}"}, PAGE_MAP,
                            left=[{"stem": bad, "doc": "botX", "state": "teacher", "reason": "made-up"}], page_names=PAGES)
