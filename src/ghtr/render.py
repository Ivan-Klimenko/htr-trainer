"""The package's own renderer (spec rehearsal, synthetic): a picture from a render record, the same bytes every time.

A record names its renderer ("ghtr.render/1") and kind:
- "page": size, paper and ink colours, and line boxes drawn as outlines (no letters);
- "line": size, colours, a font file of the package (with its sha256), a font size, the text, and a seed that moves the
  text by a few pixels.
"""
import hashlib
import io
import random
from importlib.resources import files

from PIL import Image, ImageDraw, ImageFont

RENDERER = "ghtr.render/1"


class RenderError(Exception):
    pass


class FontMismatch(RenderError):
    pass


def font_path(record):
    path = files("ghtr").joinpath("fonts", record["font"])
    if not path.is_file():
        raise FontMismatch(f"{record['font']}: no such font in the package")
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != record["font_sha256"]:
        raise FontMismatch(f"{record['font']}: sha256 {found} is not the record's {record['font_sha256']}")
    return path


def draw_page(record):
    image = Image.new("RGB", tuple(record["size"]), tuple(record["paper"]))
    pen = ImageDraw.Draw(image)
    for box in record["boxes"]:
        pen.rectangle(box, outline=tuple(record["ink"]), width=2)
    return image


def draw_line(record):
    font = ImageFont.truetype(str(font_path(record)), record["font_size"])
    shift = random.Random(record["seed"])
    image = Image.new("RGB", tuple(record["size"]), tuple(record["paper"]))
    ImageDraw.Draw(image).text((8 + shift.randint(0, 4), 6 + shift.randint(0, 4)), record["text"], font=font,
                               fill=tuple(record["ink"]))
    return image


DRAW = {"page": draw_page, "line": draw_line}


def render(record):
    """A render record -> PNG bytes."""
    if record.get("renderer") != RENDERER:
        raise RenderError(f"renderer {record.get('renderer')!r} is not {RENDERER}")
    if record.get("kind") not in DRAW:
        raise RenderError(f"unknown kind {record.get('kind')!r}")
    out = io.BytesIO()
    DRAW[record["kind"]](record).save(out, format="PNG", optimize=False, compress_level=6)
    return out.getvalue()
