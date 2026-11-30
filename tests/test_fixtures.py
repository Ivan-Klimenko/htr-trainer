"""rehearsal: Sample data is synthetic or hand-written.

Every picture of the package's sample (src/ghtr/sample) needs a render record beside it (<picture>.render.json: renderer version, font file
and its sha256, text, seed) from which the package's renderer makes the same bytes again. A picture with no record, or whose
record renders to different bytes, is refused; so is a font whose sha256 differs from its record.
"""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "src" / "ghtr" / "sample"
PICTURE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp", ".gif"}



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
        if render is not None:
            from ghtr.render import RenderError, same_picture

            try:
                record = json.loads(rec.read_text(encoding="utf-8"))
                if render is same_picture:
                    same_picture(record, p.read_bytes())
                elif render(record) != p.read_bytes():
                    out.append(f"{p.name}: re-render differs")
            except RenderError:
                out.append(f"{p.name}: re-render differs")
    for rec in sorted(Path(folder).rglob("*.render.json")):
        if not rec.with_name(rec.name.removesuffix(".render.json")).exists():
            out.append(f"{rec.name}: no picture")
    return out


def test_fixtures_are_synthetic():
    """rehearsal: Sample data is synthetic or hand-written"""
    from ghtr.render import same_picture

    assert pictures(FIXTURES / "data"), "the sample has no pictures"
    assert fixture_problems(FIXTURES, same_picture) == []      # pixels everywhere, bytes where the encoder is this machine's


def test_known_bad_picture_without_record_is_refused(tmp_path):
    """rehearsal: Sample data is synthetic or hand-written
    Known-bad: an archive crop added as a fixture"""
    (tmp_path / "archive_crop.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
    assert fixture_problems(tmp_path) == ["archive_crop.png: no render record"]


def test_known_bad_record_that_renders_differently_is_refused(tmp_path):
    """rehearsal: Sample data is synthetic or hand-written"""
    from ghtr.render import render

    real = pictures(FIXTURES / "data")[0]
    record = json.loads(record_of(real).read_text(encoding="utf-8"))
    planted = tmp_path / real.name
    planted.write_bytes(real.read_bytes())
    if "text" in record:
        record["text"] = record["text"] + "ა"
    else:
        record["boxes"][0][0] += 1
    record_of(planted).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    assert fixture_problems(tmp_path, render) == [f"{real.name}: re-render differs"]


def test_known_bad_font_with_other_sha256_is_refused():
    """rehearsal: Sample data is synthetic or hand-written"""
    from ghtr.render import FontMismatch, render

    real = pictures(FIXTURES / "data" / "lines")[0]
    record = json.loads(record_of(real).read_text(encoding="utf-8"))
    record["font_sha256"] = "0" * 64
    with pytest.raises(FontMismatch, match=re.escape(record["font"])):
        render(record)


def test_known_bad_record_without_picture_is_refused(tmp_path):
    """rehearsal: Sample data is synthetic or hand-written"""
    (tmp_path / "page.png.render.json").write_text("{}", encoding="utf-8")
    assert fixture_problems(tmp_path) == ["page.png.render.json: no picture"]


def test_one_page_under_two_names_is_the_same_bytes():
    """catalogue: One record per physical line"""
    pages = FIXTURES / "data" / "pages" / "docA"
    assert (pages / "p1.png").read_bytes() == (pages / "p1_copy.png").read_bytes()


def test_render_records_name_their_layout_engine():
    """rehearsal: Sample data is synthetic or hand-written

    The layout engine decides how a line looks (raqm applies the font's own substitution and positioning rules; basic
    does not), so a render record names it with the shaping library versions, and byte-identity is promised per engine
    and versions. The packaged sample was made with basic layout and says so; a record without a layout is refused."""
    from PIL import features

    from ghtr.render import RenderError, render

    for p in pictures(FIXTURES / "data"):
        layout = json.loads(record_of(p).read_text(encoding="utf-8"))["layout"]
        assert layout == {"engine": "basic", "freetype": features.version("freetype2")}, p.name
    record = json.loads(record_of(pictures(FIXTURES / "data" / "lines")[0]).read_text(encoding="utf-8"))
    del record["layout"]
    with pytest.raises(RenderError, match="names no layout engine"):
        render(record)


def test_raqm_is_refused_where_missing_and_differs_where_present():
    """rehearsal: Sample data is synthetic or hand-written

    Pillow falls back to basic layout in silence when raqm is asked for and missing; the renderer refuses instead. Where
    raqm exists, the same line drawn with each engine is recorded differently, and the pictures differ."""
    from PIL import features

    from ghtr.render import RenderError, layout_record, render

    base = json.loads(record_of(pictures(FIXTURES / "data" / "lines")[0]).read_text(encoding="utf-8"))
    raqm = {**base, "layout": layout_record("raqm") if features.check("raqm") else {"engine": "raqm"}}
    if not features.check("raqm"):
        with pytest.raises(RenderError, match="raqm is not available on this machine"):
            render(raqm)
        return
    assert raqm["layout"]["engine"] == "raqm" and {"harfbuzz", "raqm", "freetype"} <= set(raqm["layout"])
    assert raqm["layout"] != base["layout"]
    assert render(raqm) != render(base)
