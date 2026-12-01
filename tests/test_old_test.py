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


def test_a_test_line_the_layout_lacks_gets_a_stable_label_of_its_own(tmp_path):
    """test-sets: Built from the catalogue, never from the desk"""
    from ghtr import oldtest

    rows, crops, line_map, page_map = _rows(tmp_path)
    entries = oldtest.build_input(rows, crops, line_map, page_map)
    assert [e["label"] for e in entries] == ["docOA/p01/l2", "docOB/p01/l3", "docOC/p01/o1"]
    assert entries[2]["no_layout_line"] is True and entries[2]["box"] == [10, 20, 210, 60]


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


def test_a_frozen_line_carries_the_frozen_picture_and_says_so(tmp_path):
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest, testset

    rows, crops, line_map, page_map = _rows(tmp_path)
    entry = oldtest.build_input(rows, crops, line_map, page_map)[1]
    row, picture = testset.frozen_row(entry, oldtest.read_crop(entry, crops))
    assert row["cut"] == "frozen" and row["note"] == oldtest.FROZEN_NOTE
    assert oldtest.FROZEN_NOTE == "no cut on the page; picture as frozen in the old test"
    assert row["picture_sha256"] == entry["crop"]["sha256"] == hashlib.sha256(picture).hexdigest()


def test_owner_fix_pictures_are_compared_with_the_old_crops():
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest

    same = oldtest.compare(_png(400, 40), _png(400, 40))
    assert same["within"] and same["mean_abs"] == 0
    near = oldtest.compare(_png(401, 40), _png(400, 40))              # a pixel of resampling
    assert near["within"]
    far = oldtest.compare(_png(440, 40), _png(400, 40))
    assert not far["within"] and far["new_size"] == [440, 40] and far["old_size"] == [400, 40]


def test_a_text_that_differs_from_the_owners_last_save_needs_a_named_source():
    """test-sets: Owner changes enter only through the ledger"""
    from ghtr import oldtest

    entry = {"label": "x/p01/l1", "text": "a b"}
    assert oldtest.text_for(entry, "a b") == ("a b", "the owner's last ledger save")
    with pytest.raises(oldtest.OldTestError, match="differs from the owner's last save without a named source"):
        oldtest.text_for(entry, "a b c")
    sourced = {**entry, "text_source": "desk thread: made-up message 7"}
    assert oldtest.text_for(sourced, "a b c") == ("a b", "desk thread: made-up message 7")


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


def test_an_owner_fix_v2_picture_has_no_ends_and_a_quarter_body_above_and_below():
    """cuts-and-views: One outline per line, two pictures

    V2/2 is what the model reads: the owner's fix as saved, plus a quarter body (height / 2.3 / 4) above and below, no
    ends (the old fix script)."""
    from PIL import Image

    from ghtr import pictures

    page = _png(800, 400)
    corners = [[100, 100], [500, 100], [500, 140], [100, 140]]
    v2 = Image.open(io.BytesIO(pictures.line_picture(page, corners, "V2/2", owner_fix=True)))
    want = 400 / (40 * (1 + 2 * 0.25 / 2.3))                         # the width / height of the sampled region
    assert abs(v2.size[0] / v2.size[1] - want) <= 0.01 * want
    cutter = Image.open(io.BytesIO(pictures.line_picture(page, corners, "V2/2")))
    assert cutter.size[0] / cutter.size[1] > v2.size[0] / v2.size[1]


def test_lines_kept_out_of_the_scored_set_enter_with_their_status(tmp_path):
    """test-sets: No line leaves a test silently

    The old test's left-out lines enter the input with their state and reason; the acceptance's summary counts each
    state; a line the owner excluded never comes out as scored, even with a text and a crop."""
    from ghtr import oldtest

    rows, crops, line_map, page_map = _rows(tmp_path)
    left = [{"stem": "nplg__docOD__docOD__p01__l01", "doc": "docOD", "state": "owner excluded", "reason": "made-up",
             "text": "h i", "image": "a.png"},
            {"stem": "nplg__docOE__docOE__p01__l01", "doc": "docOE", "state": "never read", "reason": "made-up"}]
    line_map.update({"nplg__docOD__docOD__p01__l01": "aaaa000000000004|l1", "nplg__docOE__docOE__p01__l01": "aaaa000000000005|l1"})
    page_map.update({"aaaa000000000004": "docOD/p01.jpg", "aaaa000000000005": "docOE/p01.jpg"})
    entries = oldtest.build_input(rows, crops, line_map, page_map, left=left)
    excluded = next(e for e in entries if e["stem"].startswith("nplg__docOD"))
    assert excluded["state"] == "owner excluded" and excluded["set"] is None
    rows_new = [{"label": e["label"], "set": e["set"], "text": e["text"], "picture_sha256": e["crop"]["sha256"],
                 "compare": {"within": True}} for e in entries if e["set"]]
    report = oldtest.acceptance(rows_new, entries)
    assert report["summary"]["owner excluded"] == 1 and report["summary"]["never read"] == 1
    assert report["summary"]["headline"] == 2 and report["summary"]["old-style"] == 1
    scored = dict(rows_new[0], label=excluded["label"], set="headline")
    report = oldtest.acceptance(rows_new + [scored], entries)
    assert not report["passed"]
    assert next(x for x in report["lines"] if x["label"] == excluded["label"])["state"] == "excluded line came out as scored"


def test_the_comparison_records_its_measure_and_tolerance():
    """test-sets: No line leaves a test silently"""
    from ghtr import oldtest

    got = oldtest.compare(_png(400, 40, 200), _png(400, 40, 190))
    assert set(got) >= {"new_size", "old_size", "max_abs", "mean_abs", "tolerance", "within"}
    assert got["max_abs"] == 10 and got["mean_abs"] == 10
    assert set(got["tolerance"]) >= {"size_px", "mean_abs", "shift_px", "reason"}   # corrected 2026-12-01: the shift check
    json.dumps(got)


def test_the_comparison_has_a_shift_check_and_the_set_threshold():
    """test-sets: No line leaves a test silently

    Threshold set by the research session from the 123 owner-fix lines of the old test (sizes identical, mean
    0.81-4.10; the residual is the two resamplers and the old JPEG): sizes within 1 px, mean absolute difference <= 6,
    and the difference must not fall when the new picture is shifted by 2 px in x or y (a shifted crop on a pale page
    is caught)."""
    import numpy as np
    from PIL import Image

    from ghtr import oldtest

    assert (oldtest.SIZE_TOLERANCE_PX, oldtest.MEAN_TOLERANCE, oldtest.SHIFT_PX) == (1, 6.0, 2)
    assert "123 owner-fix lines" in oldtest.THRESHOLD_REASON
    rng = np.random.default_rng(0)
    ink = (rng.random((40, 400)) < 0.02) * 60                        # pale writing: sparse faint strokes
    base = (230 - ink).astype(np.uint8)

    def png(a):
        out = io.BytesIO()
        Image.fromarray(a).save(out, format="PNG")
        return out.getvalue()

    same = oldtest.compare(png(base), png(base))
    assert same["within"] and same["shift_check"] == "passes"
    shifted = np.roll(base, 2, axis=1)                                # the same writing cut 2 px further along
    got = oldtest.compare(png(shifted), png(base))
    assert got["mean_abs"] <= 6                                       # a pale page hides it from the mean
    assert got["shift_check"] == "fails: the difference falls when shifted" and not got["within"]
    assert oldtest.compare(png(base[:, :398]), png(base))["within"] is False   # 2 px narrower: outside 1 px


@pytest.mark.xfail(strict=True, reason="tests-first: an owner fix's taller picture by the old fix script's rounding (2026-12-01)")
def test_an_owner_fix_v2_height_follows_the_old_fix_scripts_rounding():
    """cuts-and-views: One outline per line, two pictures

    The old fix script (scripts/509) took the body from the plain crop's rounded height: body = round(h) / 2.3, the
    taller crop round(h + 2 x 0.25 x body) high, stored at max(160, round(160 x taller / plain)). A cut 30.8 px high
    straddles the rounding: the old rule stores 196 px, the unrounded body would give 191."""
    from PIL import Image

    from ghtr import pictures

    h = 30.8
    t_h = round(h)
    v_h = round(h + 2 * 0.25 * t_h / 2.3)
    want = max(160, round(160 * v_h / t_h))
    assert (t_h, v_h, want) == (31, 38, 196)                          # the planted case straddles as intended
    page = _png(800, 400)
    corners = [[100, 100], [500, 100], [500, 100 + h], [100, 100 + h]]
    v2 = Image.open(io.BytesIO(pictures.line_picture(page, corners, "V2/2", owner_fix=True)))
    assert v2.size[1] == want
