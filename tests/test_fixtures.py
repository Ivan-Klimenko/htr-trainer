"""rehearsal: Sample data is synthetic or hand-written.

Every picture under tests/fixtures needs a render record beside it (<picture>.render.json: renderer version, font file
and its md5, text, seed) from which the package's renderer makes the same bytes again. A picture with no record, or whose
record renders to different bytes, is refused; so is a font whose md5 differs from its record.
"""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
PICTURE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif"}
WAITS_FOR_FONT = pytest.mark.xfail(strict=True, reason="waits for the font (the owner's word on the download)")


def pictures(folder):
    return sorted(p for p in Path(folder).rglob("*") if p.is_file() and p.suffix.lower() in PICTURE_SUFFIXES)


def record_of(picture):
    return picture.with_name(picture.name + ".render.json")


def fixture_problems(folder, render=None):
    """-> list of "<picture>: <problem>". render(record: dict) -> bytes; None checks only that each record exists."""
    out = []
    for p in pictures(folder):
        rec = record_of(p)
        if not rec.exists():
            out.append(f"{p.name}: no render record")
            continue
        if render is not None and render(json.loads(rec.read_text(encoding="utf-8"))) != p.read_bytes():
            out.append(f"{p.name}: re-render differs")
    return out


@WAITS_FOR_FONT
def test_fixtures_are_synthetic():
    """rehearsal: Sample data is synthetic or hand-written"""
    from ghtr.render import render

    assert pictures(FIXTURES / "sample"), "the sample has no pictures"
    assert fixture_problems(FIXTURES, render) == []


def test_known_bad_picture_without_record_is_refused(tmp_path):
    """rehearsal: Sample data is synthetic or hand-written"""
    (tmp_path / "archive_crop.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
    assert fixture_problems(tmp_path) == ["archive_crop.png: no render record"]


@WAITS_FOR_FONT
def test_known_bad_record_that_renders_differently_is_refused(tmp_path):
    """rehearsal: Sample data is synthetic or hand-written"""
    from ghtr.render import render

    real = pictures(FIXTURES / "sample")[0]
    record = json.loads(record_of(real).read_text(encoding="utf-8"))
    planted = tmp_path / real.name
    planted.write_bytes(real.read_bytes())
    record["text"] = record["text"] + "ა"
    record_of(planted).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    assert fixture_problems(tmp_path, render) == [f"{real.name}: re-render differs"]


@WAITS_FOR_FONT
def test_known_bad_font_with_other_md5_is_refused():
    """rehearsal: Sample data is synthetic or hand-written"""
    from ghtr.render import FontMismatch, render

    real = pictures(FIXTURES / "sample")[0]
    record = json.loads(record_of(real).read_text(encoding="utf-8"))
    record["font_md5"] = "0" * 32
    with pytest.raises(FontMismatch, match=record["font"]):
        render(record)
