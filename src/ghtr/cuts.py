"""Cuts (spec cuts-and-views): a cut is a line's outline, four corners on its page picture, named by a fingerprint of
those corners, so the same outline always has the same name, whatever order or form it arrives in."""
import hashlib
import io
import json
import math

from PIL import Image

PICTURE_KIND = "crop/1"     # the thin chain's picture: the page cut to the outline's bounding box


def corners(outline):
    """A box [x0, y0, x1, y1] or four [x, y] corners -> four corners in whole pixels (halves up)."""
    if len(outline) == 4 and all(isinstance(v, (int, float)) for v in outline):
        x0, y0, x1, y1 = outline
        outline = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    if len(outline) != 4 or any(len(p) != 2 for p in outline):
        raise ValueError(f"an outline is a box or four corners, not {outline!r}")
    return [[math.floor(x + 0.5), math.floor(y + 0.5)] for x, y in outline]


def clockwise(points):
    """Clockwise on the picture (y grows downwards), starting from the corner with the smallest x + y, then y."""
    area = sum(points[i][0] * points[(i + 1) % 4][1] - points[(i + 1) % 4][0] * points[i][1] for i in range(4))
    if area < 0:
        points = points[::-1]
    start = min(range(4), key=lambda i: (points[i][0] + points[i][1], points[i][1]))
    return points[start:] + points[:start]


def cut_id(outline):
    """"k" + 12 hex digits of the sha256 of the ordered corners as compact JSON."""
    ordered = clockwise(corners(outline))
    return "k" + hashlib.sha256(json.dumps(ordered, separators=(",", ":")).encode("utf-8")).hexdigest()[:12]


def from_fractions(fractions, size):
    """Corners given as fractions of the page -> pixels of a page of size (width, height)."""
    width, height = size
    return [[x * width, y * height] for x, y in fractions]


def crop(page_png, outline):
    """The picture of a cut: the page cropped to the outline's bounding box, as PNG bytes (the thin chain's picture;
    the straightened T and V2 pictures come with the views)."""
    points = corners(outline)
    xs, ys = [x for x, _ in points], [y for _, y in points]
    image = Image.open(io.BytesIO(page_png)).crop((min(xs), min(ys), max(xs), max(ys)))
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=False, compress_level=6)
    return out.getvalue()
