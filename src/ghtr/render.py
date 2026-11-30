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

from PIL import Image, ImageDraw, ImageFont, features

from .script import group_of

RENDERER = "ghtr.render/1"
LAYOUTS = ("basic", "raqm")      # the text layout engine: raqm applies the font's own shaping rules, basic does not
ENGINES = {"basic": ImageFont.Layout.BASIC, "raqm": ImageFont.Layout.RAQM}


def encoder_record():
    """The PNG encoder of this machine: the same picture may be a different file where the encoder differs."""
    import PIL

    return {"pillow": PIL.__version__, "png_zlib": features.version("zlib")}


def same_picture(record, data):
    """How a picture matches its record's re-render: "bytes" where the record's encoder is this machine's, "pixels"
    where only the pixels can be promised; a mismatch is refused."""
    made = render(record)
    if (record.get("encoder") or {}).get("png_zlib") == features.version("zlib"):
        if made != data:
            raise RenderError("the re-render differs in bytes, with the same encoder")
        return "bytes"
    with Image.open(io.BytesIO(made)) as a, Image.open(io.BytesIO(data)) as b:
        if (a.mode, a.size, a.tobytes()) != (b.mode, b.size, b.tobytes()):
            raise RenderError("the re-render differs in pixels")
    return "pixels"


def layout_record(engine):
    """What a render record says about its layout: the engine and the versions of the libraries that shape the text
    (byte-identity is promised per engine and versions)."""
    if engine not in LAYOUTS:
        raise RenderError(f"layout {engine!r} is not one of: {'; '.join(LAYOUTS)}")
    record = {"engine": engine, "freetype": features.version("freetype2")}
    if engine == "raqm":
        check_raqm()
        record.update(harfbuzz=features.version("harfbuzz"), raqm=features.version("raqm"))
    return record


def check_raqm():
    if not features.check("raqm"):
        raise RenderError("raqm is not available on this machine (Pillow would fall back to basic layout in silence); "
                          "lines laid out with raqm are drawn on the server")


def layout_of(record):
    """The record's layout engine; a record that names none is refused."""
    layout = record.get("layout") or {}
    if layout.get("engine") not in LAYOUTS:
        raise RenderError("the render record names no layout engine (basic or raqm)")
    if layout["engine"] == "raqm":
        check_raqm()
    return ENGINES[layout["engine"]]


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


def load_font(record, size, fonts_dir=None, engine=ImageFont.Layout.BASIC):
    font = ImageFont.truetype(str(font_path(record, fonts_dir)), size, layout_engine=engine)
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
    engine = layout_of(record)
    font = load_font(record, record["font_size"], fonts_dir, engine)
    shift = random.Random(record["seed"])
    image = Image.new("RGB", tuple(record["size"]), tuple(record["paper"]))
    pen = ImageDraw.Draw(image)
    x, y = 8 + shift.randint(0, 4), 6 + shift.randint(0, 4)
    companion = record.get("companion") or {}
    if not companion.get("chars"):
        pen.text((x, y), record["text"], font=font, fill=tuple(record["ink"]))
        return image
    other = load_font(companion, record["font_size"], fonts_dir, engine)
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
        raise RenderError(f"unknown kind {record.get('kind')!r}")      # a line names its layout engine (draw_line)
    out = io.BytesIO()
    DRAW[record["kind"]](record, fonts_dir).save(out, format="PNG", optimize=False, compress_level=6)
    return out.getvalue()
