"""document-tags: One language function.

`ghtr.script.script_of(text)` -> "Georgian", "Cyrillic", "Latin", "mixed" or "none", one function for the scorer, the
label builder, the training-set check and the test builder. A script is a text's when at least 90 % of its letters are
in it; Roman numerals and a number sign before a number ("N 5", "№ 5", "No 5") are Georgian-document content, not
Latin; digits and punctuation alone are "none"; ⁇ is not a letter.
"""
import pytest

NOT_BUILT = pytest.mark.xfail(strict=True, reason="not built yet")

TABLE = [
    ("გამარჯობა ჩემო მეგობარო", "Georgian"),
    ("20 VIII 1892 წ.", "Georgian"),                 # known-bad of the old tagger: Roman numerals made it mixed
    ("N 5 სახლი", "Georgian"),
    ("№ 12 ქუჩა", "Georgian"),
    ("No 7 წერილი", "Georgian"),
    ("Привет, мой друг", "Cyrillic"),
    ("Hello my friend", "Latin"),
    ("Tiflis, улица Головинская", "mixed"),
    ("1892 - 1893", "none"),
    ("⁇ ⁇", "none"),
    ("", "none"),
    ("ᲒᲐᲛᲐᲠᲯᲝᲑᲐ", "Georgian"),                       # Mtavruli capitals are Georgian
    ("ⴂⴀⴋⴀⴐⴟⴍⴁⴀ", "Georgian"),                       # Nuskhuri is Georgian
]


@pytest.mark.parametrize("text, script", TABLE)
def test_language_table(text, script):
    """document-tags: One language function"""
    from ghtr.script import script_of

    assert script_of(text) == script


def _share(georgian, latin):
    return "ა" * georgian + " " + "b" * latin


@pytest.mark.parametrize("text, script", [
    (_share(89, 11), "mixed"),
    (_share(90, 10), "Georgian"),
    (_share(91, 9), "Georgian"),
    pytest.param("DIM LI MIX", "Latin", marks=NOT_BUILT),     # a well-formed numeral only; DIM is a word
    ("I am", "Latin"),
    ("XIX ს.", "Georgian"),
    pytest.param("C", "Latin", marks=NOT_BUILT),              # a lone letter counts only beside a number
    ("V 1892 წ.", "Georgian"),
])
def test_language_edges(text, script):
    """document-tags: One language function"""
    from ghtr.script import SHARE, script_of

    assert SHARE == 0.9
    assert script_of(text) == script
