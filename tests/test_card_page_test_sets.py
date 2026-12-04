"""The card page's test samples by set (release 27; the owner 2026-12-04 about 13:10 read a Russian test line on card S's
page as if it were validation and scored).

The test samples are grouped by the version's sets, each group titled by what happens to its lines: "Test · scored
(the official score)" with five headline lines, "Test · read, not scored: old-style" and "Test · read, not in the
headline: foreign" with up to three each; every test sample names its set (data-set) and still says whose picture it
is. Sample groups are set apart: a gap above each and a heading of their own. The header's title, summary and cards
are separate lines in the page's text.
"""
import re

import pytest

from test_card_page import _page, _parse
from test_cards import prepared  # noqa: F401

pytestmark = pytest.mark.xfail(reason="tests-first: release 27 (2026-12-04)")


def _row(i, set_name):
    return {"id": f"t{i:03d}", "label": f"doc/p1/l{i}", "set": set_name, "text": "x", "picture_rule": {"cut": "c"}}


def test_test_rows_group_by_set_with_fixed_titles_and_counts():
    """cards: Sheets show the model's actual input"""
    from ghtr import card_page

    rows = [_row(i, "headline") for i in range(12)] + [_row(100 + i, "old-style") for i in range(7)] \
        + [_row(200 + i, "foreign") for i in range(6)]
    groups = card_page.test_groups(rows, "C0001")
    assert [title for title, _ in groups] == ["Test · scored (the official score)",
                                              "Test · read, not scored: old-style",
                                              "Test · read, not in the headline: foreign"]
    assert [len(picked) for _, picked in groups] == [5, 3, 3]
    assert all(r["set"] == want for (_, picked), want in zip(groups, ("headline", "old-style", "foreign"))
               for r in picked)
    assert card_page.TEST_SAMPLES == {"headline": 5, "old-style": 3, "foreign": 3}


def test_a_set_without_lines_has_no_group():
    """cards: Sheets show the model's actual input"""
    from ghtr import card_page

    groups = card_page.test_groups([_row(i, "headline") for i in range(2)], "C0001")
    assert [(title, len(picked)) for title, picked in groups] == [("Test · scored (the official score)", 2)]


def test_every_test_sample_names_its_set_inside_its_titled_group(sample_setup, prepared, capsys):  # noqa: F811
    """cards: Sheets show the model's actual input"""
    from ghtr import testset

    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    home = prepared["tests_home"]
    rows = {r["id"]: r for r in testset.read_version(home, testset.current(home))[0]}
    html = (folder / "page.html").read_text(encoding="utf-8")
    tests = [img for img in _parse(folder).images if img["data-kind"] == "test"]
    assert tests
    titles = {"headline": "Test · scored (the official score)", "old-style": "Test · read, not scored: old-style",
              "foreign": "Test · read, not in the headline: foreign"}
    for img in tests:
        assert img["data-set"] == rows[img["data-row"]]["set"]
        before = html[:html.index(f'data-row="{img["data-row"]}"')]
        assert before.rindex("<h3>") == before.rindex(f"<h3>{titles[img['data-set']]}</h3>")
        assert img["data-picture"] in ("the owner's cut", "a fixed picture")


def test_sample_groups_are_set_apart():
    """cards: A card before every run, approved by the owner"""
    from ghtr import card_page_style

    rule = re.search(r"\.kind\{([^}]*)\}", card_page_style.STYLE).group(1)
    gap = re.search(r"margin-top:(\d+)px", rule)
    assert gap and int(gap.group(1)) >= 28
    assert "border-top" in rule
    heading = re.search(r"\.kind h3\{([^}]*)\}", card_page_style.STYLE).group(1)
    assert "font-weight:600" in heading and "font-size:1.05rem" in heading


def test_the_headers_parts_are_separate_lines(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    text = (folder / "page.html").read_text(encoding="utf-8")
    header = text[text.index("<header>"):text.index("</header>")]
    assert re.search(r"</div>\n<h1>", header) and re.search(r"</h1>\n<p", header)
