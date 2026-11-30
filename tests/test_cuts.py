"""cuts-and-views: A cut's identity is its outline.

`ghtr.cuts.cut_id(outline)` names a cut by its four corners (or a box as the special case): rounded to whole pixels,
clockwise from the corner with the smallest x + y, hashed. The same outline in another corner order, the other direction,
or as fractions of the page turned into pixels has the same name; a slanted outline is not its bounding box.
"""
import pytest

from conftest import cut_id as spec_cut_id

NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")
SLANTED = [[22, 31], [618, 18], [621, 70], [24, 84]]


@NOT_BUILT
@pytest.mark.parametrize("outline", [[20, 80, 620, 130], SLANTED, [[0, 0], [10, 0], [10, 10], [0, 10]]])
def test_cut_id_is_the_spec_formula(outline):
    """cuts-and-views: A cut's identity is its outline"""
    from ghtr.cuts import cut_id

    assert cut_id(outline) == spec_cut_id(outline)


@NOT_BUILT
def test_same_corners_in_another_order_are_one_cut():
    """cuts-and-views: A cut's identity is its outline"""
    from ghtr.cuts import cut_id

    rotations = [SLANTED[i:] + SLANTED[:i] for i in range(4)]
    assert len({cut_id(o) for o in rotations + [o[::-1] for o in rotations]}) == 1


@NOT_BUILT
def test_box_is_the_special_case():
    """cuts-and-views: A cut's identity is its outline"""
    from ghtr.cuts import cut_id

    assert cut_id([20, 80, 620, 130]) == cut_id([[620, 130], [20, 130], [20, 80], [620, 80]])


@NOT_BUILT
def test_slanted_outline_is_not_its_bounding_box():
    """cuts-and-views: A cut's identity is its outline"""
    from ghtr.cuts import cut_id

    assert cut_id(SLANTED) != cut_id([22, 18, 621, 84])


@NOT_BUILT
def test_fractions_of_the_page_give_the_same_name():
    """cuts-and-views: A cut's identity is its outline"""
    from ghtr.cuts import cut_id, from_fractions

    size = (640, 340)
    fractions = [[x / size[0], y / size[1]] for x, y in SLANTED]
    assert cut_id(from_fractions(fractions, size)) == cut_id(SLANTED)
    assert cut_id([[x + 0.4, y - 0.4] for x, y in SLANTED]) == cut_id(SLANTED)        # rounding to whole pixels
