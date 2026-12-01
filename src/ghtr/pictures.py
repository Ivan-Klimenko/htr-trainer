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


# --- Straightened pictures T/2 and V2/2 (requirement change of 2026-12-01) --------------------------------------------

STRAIGHT = {"T": "T/2", "V2": "V2/2"}
ENDS = 0.05                     # of the width at each end (old builder: scripts/284 crop "frame", lpad 0.05)
ENDS_RULES = ("5 % of the width", "1 body")     # a cutter cut's end padding, named on the card (the first: the default)
ENDS_VALUES = {"5 % of the width": "5 % of the frame width at each end",
               "1 body": "the frame height / 2.3 at each end"}
BODY_PER_HEIGHT = 1 / 2.3       # body = frame height / 2.3, measured equal to the cutter's body (ratio 1.000 +- 0.001)
V2_EXTRA = 0.25                 # bodies above and below for the taller picture (old builder: hpad = body / (2 h))
STORED_HEIGHT = 160             # the taller picture is stored at max(160, 160 x its height / T height) (old builder)
FAR_PX = 20                     # a frame reaching further past the page is flagged for a look, kept
T_RULE = {"warp": "affine from the frame's tl, tr, bl", "ends": ENDS, "edge": "repeated", "resample": "bilinear"}
V2_RULE = {"body": "frame height / 2.3 (measured equal to the cutter's body)", "extra": "a quarter body above and below",
           "stored_height": "max(160, round(160 x V2 height / T height))"}


def _four(outline):
    if len(outline) == 4 and all(isinstance(v, (int, float)) for v in outline):
        x0, y0, x1, y1 = outline
        return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    return [[float(x), float(y)] for x, y in outline]


def _angle(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))


def writing_frame(outline, baseline=None):
    """The outline's corners as tl, tr, br, bl of the writing: with the cutter's baseline, the clockwise cycle turned so
    its first edge runs with the baseline; without one, the corners as given."""
    points = _four(outline)
    if not baseline:
        return points
    area = sum(points[i][0] * points[(i + 1) % 4][1] - points[(i + 1) % 4][0] * points[i][1] for i in range(4))
    if area < 0:
        points = [points[0], points[3], points[2], points[1]]
    want = _angle(baseline[0], baseline[-1])
    off = lambda k: abs((_angle(points[k], points[(k + 1) % 4]) - want + 180) % 360 - 180)   # noqa: E731
    k = min(range(4), key=off)
    return points[k:] + points[:k]


def _sampled(frame, above, below, ends=ENDS):
    """The page region a picture samples: the frame with its ends and extra height, as tl, tr, bl and the size."""
    tl, tr, _, bl = frame
    width, height = math.dist(tl, tr), math.dist(tl, bl)
    ux, uy = (tr[0] - tl[0]) / width, (tr[1] - tl[1]) / width
    nx, ny = (bl[0] - tl[0]) / height, (bl[1] - tl[1]) / height
    e = ends * width
    a = [tl[0] - e * ux - above * nx, tl[1] - e * uy - above * ny]
    b = [tr[0] + e * ux - above * nx, tr[1] + e * uy - above * ny]
    c = [tl[0] - e * ux + (height + below) * nx, tl[1] - e * uy + (height + below) * ny]
    return a, b, c, width * (1 + 2 * ends), height + above + below


def _edge_extended(image, margin):
    """The page with its edge pixels repeated `margin` pixels outward on every side."""
    from PIL import Image

    w, h = image.size
    out = Image.new(image.mode, (w + 2 * margin, h + 2 * margin))
    out.paste(image, (margin, margin))
    if margin:
        out.paste(image.crop((0, 0, 1, h)).resize((margin, h)), (0, margin))
        out.paste(image.crop((w - 1, 0, w, h)).resize((margin, h)), (w + margin, margin))
        full = w + 2 * margin
        out.paste(out.crop((0, margin, full, margin + 1)).resize((full, margin)), (0, 0))
        out.paste(out.crop((0, h + margin - 1, full, h + margin)).resize((full, margin)), (0, h + margin))
    return out


def _window(image, margin, box):
    """The part `box` (x0, y0, x1, y1, in the coordinates of the page edge-extended by `margin`) of that extended page,
    made without the whole copy: the page's pixels where they are, its edge pixels repeated where the box leaves it."""
    from PIL import Image

    w, h = image.size
    x0, y0, x1, y1 = box
    inner = (max(0, x0 - margin), max(0, y0 - margin), min(w, x1 - margin), min(h, y1 - margin))
    core = image.crop(inner)
    left, top = inner[0] + margin - x0, inner[1] + margin - y0
    right, bottom = x1 - (inner[2] + margin), y1 - (inner[3] + margin)
    out = Image.new(image.mode, (x1 - x0, y1 - y0))
    out.paste(core, (left, top))
    cw, ch = core.size
    if left:
        out.paste(core.crop((0, 0, 1, ch)).resize((left, ch)), (0, top))
    if right:
        out.paste(core.crop((cw - 1, 0, cw, ch)).resize((right, ch)), (left + cw, top))
    full = x1 - x0
    if top:
        out.paste(out.crop((0, top, full, top + 1)).resize((full, top)), (0, 0))
    if bottom:
        out.paste(out.crop((0, top + ch - 1, full, top + ch)).resize((full, bottom)), (0, top + ch))
    return out


def _warp(image, region):
    """The region (tl, tr, bl, width, height) warped upright, the edge repeated; -> (picture, how far it reaches past).
    Only the window the region samples (and 2 px around it, kept to the extended page) is made, never a full copy; the
    bytes equal those of warping the whole edge-extended page (tests: the 0.2.13 reference)."""
    from PIL import Image

    a, b, c, width, height = region
    d = [b[0] + c[0] - a[0], b[1] + c[1] - a[1]]
    w, h = image.size
    past = max(max(-x, x - w, -y, y - h, 0) for x, y in (a, b, c, d))
    margin = int(math.ceil(past)) + 2 if past > 0 else 0
    xs, ys = [p[0] + margin for p in (a, b, c, d)], [p[1] + margin for p in (a, b, c, d)]
    box = (max(0, math.floor(min(xs)) - 2), max(0, math.floor(min(ys)) - 2),
           min(w + 2 * margin, math.ceil(max(xs)) + 2), min(h + 2 * margin, math.ceil(max(ys)) + 2))
    full = (box[0] == 0 and box[1] == 0 and box[2] == w + 2 * margin and box[3] == h + 2 * margin)
    source = _edge_extended(image, margin) if full else _window(image, margin, box)
    ox, oy = (0, 0) if full else (box[0], box[1])
    out_w, out_h = max(1, round(width)), max(1, round(height))
    coeffs = ((b[0] - a[0]) / out_w, (c[0] - a[0]) / out_h, a[0] + margin - ox,
              (b[1] - a[1]) / out_w, (c[1] - a[1]) / out_h, a[1] + margin - oy)
    return source.transform((out_w, out_h), Image.AFFINE, coeffs, resample=Image.BILINEAR), past


def _png_bytes(image):
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=False, compress_level=6)
    return out.getvalue()


def ends_of(frame, ends_rule):
    """The end padding at each end, as a share of the frame's width, by its named rule: "5 % of the width" (the old
    builder's, the default) or "1 body" (one letter-body height, the frame height / 2.3); an unknown rule is refused."""
    if ends_rule is None or ends_rule == ENDS_RULES[0]:
        return ENDS
    if ends_rule == "1 body":
        return math.dist(frame[0], frame[3]) * BODY_PER_HEIGHT / math.dist(frame[0], frame[1])
    raise PictureError(f"no end padding rule '{ends_rule}'")


def make_straight(page_bytes, outline, baseline=None, image=None, owner_fix=False, ends_rule=None):
    """{"T", "V2", "edge", "decoder"}: the line straightened from its frame (T/2) and the taller picture (V2/2) stored
    at the old builder's height rule; the edge record says how far the frame reaches past the page. An owner's fixed
    cut is taken as saved, without end padding (the old fix script, scripts/509); a cutter's cut gets the ends of its
    named rule (`ends_rule`, ENDS_RULES; None is the old builder's 5 % of the width)."""
    from PIL import Image

    if image is None:                                      # a caller making many lines decodes the page once
        with Image.open(io.BytesIO(page_bytes)) as opened:
            fmt = opened.format
            image = opened.convert("RGB")
    else:
        with Image.open(io.BytesIO(page_bytes)) as opened:   # the header only, for the decoder record
            fmt = opened.format
    frame = writing_frame(outline, baseline)
    if math.dist(frame[0], frame[1]) < 1 or math.dist(frame[0], frame[3]) < 1:
        raise PictureError(f"an empty outline {outline}")
    source = "corners re-ordered to the cutter's baseline" if baseline else "corners as given"
    ends = ends_of(frame, ends_rule)                       # an unknown rule is refused even for an owner's fix
    ends = 0.0 if owner_fix else ends
    t_image, past = _warp(image, _sampled(frame, 0, 0, ends))
    height = math.dist(frame[0], frame[3])
    if owner_fix:                                          # the old fix script (509): body from the plain crop's rounded height
        extra = V2_EXTRA * t_image.height * BODY_PER_HEIGHT
    else:
        extra = V2_EXTRA * height * BODY_PER_HEIGHT
    v_image, past_v = _warp(image, _sampled(frame, extra, extra, ends))
    stored = max(STORED_HEIGHT, round(STORED_HEIGHT * v_image.height / t_image.height))
    v_image = v_image.resize((max(1, round(v_image.width * stored / v_image.height)), stored), Image.LANCZOS)
    rule = {**T_RULE, "frame": source, "ends": ends}
    if ends_rule is not None:                              # named on the card; the default keeps the old record
        rule["ends_rule"] = "owner fix: none" if owner_fix else ends_rule
    t_bytes, v_bytes = _png_bytes(t_image), _png_bytes(v_image)
    far = past                                       # the frame with its ends; V2's extra height is by design
    return {"T": {"kind": STRAIGHT["T"], "bytes": t_bytes, "sha256": hashlib.sha256(t_bytes).hexdigest(),
                  "outline": outline, "frame": frame, "size": list(t_image.size), "rule": rule},
            "V2": {"kind": STRAIGHT["V2"], "bytes": v_bytes, "sha256": hashlib.sha256(v_bytes).hexdigest(),
                   "outline": outline, "frame": frame, "size": list(v_image.size), "rule": {**rule, **V2_RULE}},
            "edge": {"extends_px": round(far, 1) if far % 1 else int(far), "far": far > FAR_PX,
                     "v2_extends_px": round(past_v, 1)},
            "decoder": decoder_of(fmt)}


def line_picture(page_bytes, outline, kind, baseline=None, image=None, owner_fix=False, ends_rule=None):
    """The picture bytes of one line in a named kind: T/1 (the bounding box), T/2 or V2/2 (straightened, a cutter
    cut's ends by `ends_rule`); `image` is the page already decoded (a caller making many lines of one page)."""
    if ends_rule is not None and ends_rule not in ENDS_RULES:
        raise PictureError(f"no end padding rule '{ends_rule}'")
    if kind == "T/1":
        return crop(page_bytes, outline)
    if kind in ("T/2", "V2/2"):
        return make_straight(page_bytes, outline, baseline, image=image, owner_fix=owner_fix,
                             ends_rule=ends_rule)["T" if kind == "T/2" else "V2"]["bytes"]
    raise PictureError(f"no picture kind {kind!r} (T/1, T/2, V2/2)")


def baseline_of(line, cut):
    """The cutter's baseline for a cut of a line: only the layout's own cut has one (an owner's fix is in writing
    order as saved)."""
    entry = next((c for c in line["cuts"] if c["cut"] == cut), None)
    return line.get("baseline") if entry is not None and entry["by"] == "layout" else None


def owner_fix_of(line, cut):
    """Whether a cut of a line is an owner's fix from the ledger (its pictures are cut as saved, without end padding)."""
    entry = next((c for c in line["cuts"] if c["cut"] == cut), None)
    return entry is not None and str(entry["by"]).startswith("ledger")


OWNER_FIX_ENDS = "owner fix: none"         # a row's end rule when its cut is the owner's fix


LEGACY_WORDS = "as FC1b: ends on every cut, owner fixes included - a known difference from the old chain"


def ends_named(params):
    """The end rule a set's card names, or None: a legacy set, made as FC1b's (5 % ends on every cut, owner fixes
    included, the unrounded body)."""
    return params.get("picture_ends")


def row_ends(line, cut, ends_rule):
    """(owner_fix, the row's "picture_ends") of a line's cut under a set's rule: an owner's fix has no ends whatever
    the named rule; a legacy set (None) pads every cut and its rows record no rule."""
    if ends_rule is None:
        return False, None
    owner_fix = owner_fix_of(line, cut)
    return owner_fix, OWNER_FIX_ENDS if owner_fix else ends_rule


def set_rule(params, kind):
    """The picture rule a set's plan records when its card names one: its end rule in plain words, the owner fix's
    none, the kind; None for a legacy set (its plan stays as FC1b's)."""
    rule = ends_named(params)
    if rule is None:
        return None
    return {"ends": rule, "ends_value": ENDS_VALUES[rule], "owner_fix_ends": "none", "kind": kind}


def summary_straight(made):
    """The straightened pictures as a catalogue line records them (no bytes)."""
    out = {k: {x: v for x, v in made[k].items() if x != "bytes"} for k in ("T", "V2")}
    out["edge"], out["decoder"] = made["edge"], made["decoder"]
    return out
