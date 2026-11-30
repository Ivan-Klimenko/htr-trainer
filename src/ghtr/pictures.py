"""A line's pictures (spec cuts-and-views): from one outline, the standard picture T (the page cut to the outline's
bounding box) and the taller picture V2 (the outline's width, the cutter's band of the line for its height), each
recording what it was made from and its sha256. A picture that cannot be made is an error, never a skip."""
import hashlib
import io
import math

from PIL import Image

from .cuts import corners, crop

KINDS = {"T": "T/1", "V2": "V2/1"}


class PictureError(Exception):
    pass


def box_of(outline):
    points = corners(outline)
    xs, ys = [x for x, _ in points], [y for _, y in points]
    return [min(xs), min(ys), max(xs), max(ys)]


def check_box(box, size):
    x0, y0, x1, y1 = box
    if x1 <= x0 or y1 <= y0:
        raise PictureError(f"an empty outline {box}")
    if x0 < 0 or y0 < 0 or x1 > size[0] or y1 > size[1]:
        raise PictureError(f"outline {box} is outside the page ({size[0]} x {size[1]})")


def entry(data, outline, box=None):
    out = {"bytes": data, "outline": outline, "sha256": hashlib.sha256(data).hexdigest()}
    if box is not None:
        out["box"] = box
    return out


def decoder_of(fmt):
    """What read the page and wrote its crops: crop bytes are promised per machine (machine roles), so the record names
    the decoder (Pillow, and libjpeg for a JPEG page) and the PNG encoder (Pillow's zlib)."""
    import PIL
    from PIL import features

    out = {"format": fmt, "pillow": PIL.__version__, "png_zlib": features.version("zlib")}
    if fmt == "JPEG":
        out["libjpeg"] = features.version("libjpeg_turbo")
    return out


def make(page_png, outline, band):
    """{"T": …, "V2": … or None, "note"?, "decoder"}; raises PictureError when the outline gives no picture on this
    page."""
    with Image.open(io.BytesIO(page_png)) as image:
        size, fmt = image.size, image.format
    check_box(box_of(outline), size)
    made = {"T": entry(crop(page_png, outline), outline), "decoder": decoder_of(fmt)}
    if band is None:
        made["V2"], made["note"] = None, "no taller picture"
        return made
    x0, _, x1, _ = box_of(outline)
    tall = [x0, band[0], x1, band[1]]
    check_box(tall, size)
    made["V2"] = entry(crop(page_png, tall), outline, tall)
    return made


def summary(made):
    """The pictures as a catalogue line records them (no bytes)."""
    out = {k: ({x: v for x, v in made[k].items() if x != "bytes"} if made[k] else None) for k in ("T", "V2")}
    if "note" in made:
        out["note"] = made["note"]
    if "decoder" in made:
        out["decoder"] = made["decoder"]
    return out


def turned(outline):
    """Degrees a cut is stored turned (0, 90, 180 or 270), from the order its corners were given in: the first two
    are the writing's top-left and top-right; a box is upright."""
    if len(outline) == 4 and all(isinstance(v, (int, float)) for v in outline):
        return 0
    (x0, y0), (x1, y1) = outline[0], outline[1]
    angle = math.degrees(math.atan2(y1 - y0, x1 - x0)) % 360
    nearest = round(angle / 90) * 90 % 360
    return 0 if min(angle, 360 - angle) <= 45 else nearest
