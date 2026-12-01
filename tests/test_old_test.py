"""test-sets: the old test carried into the new project (agreed with the research session, 2026-12-01).

The old test's lines enter as a registered input: a manifest of its rows (label, set, text, where the cut comes from)
and of its crop files by sha256, never read from the old project's folders at run time without the hash check. A test
line's cut is the owner's fix where one exists, else the picture frozen in the old test; a frozen line says so in every
view and cannot be re-cut. Owner-fix pictures are made by the new rule (no end padding on an owner's fix) and compared
with the old crops; a difference beyond resampling tolerance is listed with both pictures, never replaced silently. A
text that differs from the owner's last ledger save enters only with a named source. All names here are made up.
"""
import hashlib
import io
import json

import pytest

ot = pytest.mark.xfail(strict=True, reason="tests-first: the old test carried (test step, 2026-12-01)")


def _png(w, h, value=255):
    from PIL import Image

    out = io.BytesIO()
    Image.new("L", (w, h), value).save(out, format="PNG")
    return out.getvalue()


def _rows(tmp_path):
    """Three made-up old-test rows: an owner fix on a layout line, a frozen crop, and a line the layout lacks."""
    crops = tmp_path / "crops"
    crops.mkdir()
    for name, size in (("a.png", (300, 40)), ("b.png", (280, 44)), ("c.png", (200, 40))):
        (crops / name).write_bytes(_png(*size))
    rows = [{"stem": "nplg__docOA__docOA__p01__l02", "doc": "docOA", "set": "main", "text": "a b c",
             "image": "a.png", "cut": "owner fix 2026-01-02"},
            {"stem": "nplg__docOB__docOB__p01__l03", "doc": "docOB", "set": "oldstyle", "text": "d e",
             "image": "b.png", "cut": "as in test_v1"},
            {"stem": "nplg__docOC__docOC__p01__l01", "doc": "docOC", "set": "main", "text": "f g",
             "image": "c.png", "cut": "owner fix 2026-01-03"}]
    line_map = {"nplg__docOA__docOA__p01__l02": "aaaa000000000001|l2",
                "nplg__docOB__docOB__p01__l03": "aaaa000000000002|l3",
                "nplg__docOC__docOC__p01__l01": "aaaa000000000003|10,20,210,60"}        # a box: no layout line
    page_map = {"aaaa000000000001": "docOA/p01.jpg", "aaaa000000000002": "docOB/p01.jpg",
                "aaaa000000000003": "docOC/p01.jpg"}
    return rows, crops, line_map, page_map


@ot
def test_old_test_rows_become_a_registered_input_by_hash(tmp_path):
    """test-sets: Built from the catalogue, never from the desk"""
    from ghtr import oldtest

    rows, crops, line_map, page_map = _rows(tmp_path)
    entries = oldtest.build_input(rows, crops, line_map, page_map)
    assert [e["cut_source"] for e in entries] == ["owner fix", "frozen", "owner fix"]
    assert [e["set"] for e in entries] == ["headline", "old-style", "headline"]
    for e, r in zip(entries, rows):
        assert e["crop"]["sha256"] == hashlib.sha256((crops / r["image"]).read_bytes()).hexdigest()
        assert e["text"] == r["text"] and e["stem"] == r["stem"]
    (crops / "b.png").write_bytes(_png(281, 44))                       # the old file changed after registration
    with pytest.raises(oldtest.OldTestError, match="b.png.*changed since registration"):
        oldtest.read_crop(entries[1], crops)


@ot
def test_a_test_line_the_layout_lacks_gets_a_stable_label_of_its_own(tmp_path):
    """test-sets: Built from the catalogue, never from the desk"""
    from ghtr import oldtest

    rows, crops, line_map, page_map = _rows(tmp_path)
    entries = oldtest.build_input(rows, crops, line_map, page_map)
    assert [e["label"] for e in entries] == ["docOA/p01/l2", "docOB/p01/l3", "docOC/p01/o1"]
    assert entries[2]["no_layout_line"] is True and entries[2]["box"] == [10, 20, 210, 60]


@ot
@pytest.mark.parametrize("key", ["testread/docOC/aaaa000000000003/o1", "cutfix/docOC/aaaa000000000003/o1",
                                 "ar1__nplg__docOC__docOC__p01__l01", "nplg__docOC__docOC__p01__l01"])
def test_every_desk_key_form_names_the_same_test_line(tmp_path, key):
    """test-sets: Owner changes enter only through the ledger

    The newer desk key form (a card prefix before the old stem) and the old stem itself name the same test line as the
    new keys do: a save on a line the layout lacks is placed, never skipped."""
    from ghtr import oldtest

    rows, crops, line_map, page_map = _rows(tmp_path)
    entries = oldtest.build_input(rows, crops, line_map, page_map)
    assert oldtest.line_of_key(key, entries) == "docOC/p01/o1"


@ot
def test_an_owner_fix_picture_gets_no_end_padding():
    """cuts-and-views: One outline per line, two pictures

    The old chain cut an owner's fix as saved (no ends); a cutter's cut keeps its end padding."""
    from PIL import Image

    from ghtr import pictures

    page = _png(800, 400)
    corners = [[100, 100], [500, 100], [500, 140], [100, 140]]
    own = Image.open(io.BytesIO(pictures.line_picture(page, corners, "T/2", owner_fix=True)))
    cutter = Image.open(io.BytesIO(pictures.line_picture(page, corners, "T/2")))
    assert own.size == (400, 40)
    assert cutter.size[0] > own.size[0]


@ot
def test_a_frozen_line_carries_the_frozen_picture_and_says_so(tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest, testset

    rows, crops, line_map, page_map = _rows(tmp_path)
    entry = oldtest.build_input(rows, crops, line_map, page_map)[1]
    row, picture = testset.frozen_row(entry, oldtest.read_crop(entry, crops))
    assert row["cut"] == "frozen" and row["note"] == oldtest.FROZEN_NOTE
    assert oldtest.FROZEN_NOTE == "no cut on the page; picture as frozen in the old test"
    assert row["picture_sha256"] == entry["crop"]["sha256"] == hashlib.sha256(picture).hexdigest()


@ot
def test_owner_fix_pictures_are_compared_with_the_old_crops():
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest

    same = oldtest.compare(_png(400, 40), _png(400, 40))
    assert same["within"] and same["mean_abs"] == 0
    near = oldtest.compare(_png(401, 40), _png(400, 40))              # a pixel of resampling
    assert near["within"]
    far = oldtest.compare(_png(440, 40), _png(400, 40))
    assert not far["within"] and far["new_size"] == [440, 40] and far["old_size"] == [400, 40]


@ot
def test_a_text_that_differs_from_the_owners_last_save_needs_a_named_source():
    """test-sets: Owner changes enter only through the ledger"""
    from ghtr import oldtest

    entry = {"label": "x/p01/l1", "text": "a b"}
    assert oldtest.text_for(entry, "a b") == ("a b", "the owner's last ledger save")
    with pytest.raises(oldtest.OldTestError, match="differs from the owner's last save without a named source"):
        oldtest.text_for(entry, "a b c")
    sourced = {**entry, "text_source": "desk thread: made-up message 7"}
    assert oldtest.text_for(sourced, "a b c") == ("a b", "desk thread: made-up message 7")


@ot
def test_the_acceptance_shows_every_line_and_passes_only_when_all_match():
    """test-sets: Frozen versions; the newest is current"""
    from ghtr import oldtest

    entries = [{"label": "a/p1/l1", "set": "headline", "text": "a", "cut_source": "owner fix", "crop": {"sha256": "1"}},
               {"label": "b/p1/l1", "set": "headline", "text": "b", "cut_source": "frozen", "crop": {"sha256": "2"}}]
    rows = [{"label": "a/p1/l1", "set": "headline", "text": "a", "picture_sha256": "9", "compare": {"within": True}},
            {"label": "b/p1/l1", "set": "headline", "text": "b", "picture_sha256": "2"}]
    report = oldtest.acceptance(rows, entries)
    assert report["passed"] and [x["label"] for x in report["lines"]] == ["a/p1/l1", "b/p1/l1"]
    bad = [dict(rows[0], text="a!"), rows[1]]
    report = oldtest.acceptance(bad, entries)
    assert not report["passed"] and report["lines"][0]["text"] == "differs"
    missing = oldtest.acceptance(rows[:1], entries)
    assert not missing["passed"] and missing["lines"][1]["state"] == "missing from the new test"
    json.dumps(report)                                                   # the view is a plain record
