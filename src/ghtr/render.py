"""The package's own renderer (spec rehearsal, synthetic): a picture from a render record, the same bytes every time.

A record names its renderer ("ghtr.render/1") and kind:
- "page": size, paper and ink colours, and line boxes drawn as outlines (no letters);
- "line": size, colours, a font file (with its sha256) and optionally its named instance, a font size, the text, and a
  seed that moves the text by a few pixels; a synthetic line also names its companion font and the characters the
  companion draws (spec synthetic: one font per line, so never a letter).
A font is looked up among the package's fonts, then in the fonts folder the caller gives (the data root's fonts input).
"""
import hashlib
import io
import random
from importlib.resources import files

from PIL import Image, ImageDraw, ImageFont

from .script import group_of

RENDERER = "ghtr.render/1"


class RenderError(Exception):
    pass


class FontMismatch(RenderError):
    pass


def font_path(record, fonts_dir=None):
    path = files("ghtr").joinpath("fonts", record["font"])
    if not path.is_file() and fonts_dir is not None:
        path = fonts_dir / record["font"]
    if not path.is_file():
        raise FontMismatch(f"{record['font']}: no such font in the package" + ("" if fonts_dir is None else
                                                                                 " or the fonts folder"))
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != record["font_sha256"]:
        raise FontMismatch(f"{record['font']}: sha256 {found} is not the record's {record['font_sha256']}")
    return path


def load_font(record, size, fonts_dir=None):
    font = ImageFont.truetype(str(font_path(record, fonts_dir)), size)
    if record.get("instance"):
        font.set_variation_by_name(record["instance"])
    return font


def check_one_font(record):
    """Every letter of a line comes from its own font; the companion draws only what is not a letter."""
    letters = [ch for ch in record.get("companion", {}).get("chars", "") if group_of(ch) in ("Georgian", "old Georgian")]
    if letters:
        raise RenderError(f"a line drawing letters from two fonts: the companion draws {letters[0]!r}")


def runs(text, companion_chars):
    """The text in runs of one font: (own font?, run)."""
    out = []
    for ch in text:
        own = ch not in companion_chars
        if out and out[-1][0] == own:
            out[-1] = (own, out[-1][1] + ch)
        else:
            out.append((own, ch))
    return out


def draw_page(record, fonts_dir=None):
    image = Image.new("RGB", tuple(record["size"]), tuple(record["paper"]))
    pen = ImageDraw.Draw(image)
    for box in record["boxes"]:
        pen.rectangle(box, outline=tuple(record["ink"]), width=2)
    return image


def draw_line(record, fonts_dir=None):
    check_one_font(record)
    font = load_font(record, record["font_size"], fonts_dir)
    shift = random.Random(record["seed"])
    image = Image.new("RGB", tuple(record["size"]), tuple(record["paper"]))
    pen = ImageDraw.Draw(image)
    x, y = 8 + shift.randint(0, 4), 6 + shift.randint(0, 4)
    companion = record.get("companion") or {}
    if not companion.get("chars"):
        pen.text((x, y), record["text"], font=font, fill=tuple(record["ink"]))
        return image
    other = load_font(companion, record["font_size"], fonts_dir)
    for own, run in runs(record["text"], set(companion["chars"])):
        use = font if own else other
        pen.text((x, y), run, font=use, fill=tuple(record["ink"]))
        x += use.getlength(run)
    return image


DRAW = {"page": draw_page, "line": draw_line}


def render(record, fonts_dir=None):
    """A render record -> PNG bytes."""
    if record.get("renderer") != RENDERER:
        raise RenderError(f"renderer {record.get('renderer')!r} is not {RENDERER}")
    if record.get("kind") not in DRAW:
        raise RenderError(f"unknown kind {record.get('kind')!r}")
    out = io.BytesIO()
    DRAW[record["kind"]](record, fonts_dir).save(out, format="PNG", optimize=False, compress_level=6)
    return out.getvalue()
