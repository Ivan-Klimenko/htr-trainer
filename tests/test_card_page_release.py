"""One card page per card version and release (release 26, 2026-12-04): a later release writes its own page of the same
card beside the earlier one, which stays as it was; within one release the page is written once.
"""
import pytest

from test_card_page import _page
from test_cards import _ready, prepared  # noqa: F401

pytestmark = pytest.mark.xfail(reason="tests-first: release 26 (2026-12-04)")


def test_the_page_folder_names_the_release(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import __version__, card_page

    assert card_page.release_name() == __version__
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    assert folder.name == __version__ and (folder / "page.html").is_file()
    assert str(folder / "page.html") in out


def test_a_later_release_writes_its_own_page_beside_the_earlier(sample_setup, prepared, capsys, monkeypatch):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import card_page

    _ready(prepared, approve=False)
    monkeypatch.setattr(card_page, "release_name", lambda: "0.0.1")
    code, out, old = _page(sample_setup, prepared, capsys, build=False)
    assert code == 0 and old.name == "0.0.1", out
    before = {p.name: p.read_bytes() for p in old.rglob("*") if p.is_file()}
    monkeypatch.undo()
    code, out, new = _page(sample_setup, prepared, capsys, build=False)
    assert code == 0, out
    assert new != old and new.parent == old.parent and (new / "page.html").is_file()
    assert {p.name: p.read_bytes() for p in old.rglob("*") if p.is_file()} == before


def test_the_folders_release_is_the_headers(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    html = (folder / "page.html").read_text(encoding="utf-8")
    header = html[html.index("<header>"):html.index("</header>")]
    assert f"release {folder.name}" in header
