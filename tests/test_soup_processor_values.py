"""soups: An average of models is the exact mean of their changes (release 29: members compared by their settings'
values, not by the sentences that give each value's source).

The real model's receipt holds each processor setting as a value with its source (release 11). Two runs that read
pictures the same way but whose cards explain a value in different words (card P: "card P at 2,400 px: ...", card S:
"the old working trainer's width cap ...", both 2,400) see pictures the same way: a soup of them is made. A setting
whose value differs (2,400 against 4,000) still refuses the soup, by name, as before. The tiny model's processor (plain
values) is compared as before.
"""
import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 29 (2026-12-06)")


def _member(run, width, source, model=None):
    from ghtr import models

    return {"run": run, "model": model or models.REAL, "base": "b" * 64, "start": f"init-{run}", "charset": "c",
            "processor": {"max_width": {"value": width, "source": source},
                          "stored_size": {"value": True, "source": "the old run read V2 crops at their stored size"}}}


def test_same_values_other_sources_make_a_soup():
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups

    soups.check_members([_member("P-s1", 2400, "card P at 2,400 px: card W came out level with card S"),
                         _member("S-s1", 2400, "the old working trainer's width cap (evidence: prep_img clamp 2400)")])


def test_a_different_value_still_refuses():
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups

    with pytest.raises(soups.SoupError, match=r"members see pictures differently: P-s1 \(processor .*\), W-s1 "):
        soups.check_members([_member("P-s1", 2400, "the old working trainer's width cap"),
                             _member("W-s1", 4000, "card W: 4,000 px")])


def test_tiny_model_processor_compared_as_before():
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import soups

    a = {"run": "a", "model": "tiny", "start": "s", "charset": "c", "processor": {"height": 32}, "base": None}
    b = {**a, "run": "b", "processor": {"height": 40}}
    soups.check_members([a, {**a, "run": "a2"}])
    with pytest.raises(soups.SoupError, match=r"members see pictures differently"):
        soups.check_members([a, b])
