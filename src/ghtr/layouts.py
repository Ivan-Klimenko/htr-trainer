"""Layouts derived from the cutter's own page outputs (spec cuts-and-views: The cutter is applied, not trained here).

A cutter page output (format page_v1) lists each line with its id, its kind and its extent (four corners). Its layout
keeps every line's outline and kind, names the cutter version that made them and the source file with its sha256. Which
kind removes a line is not decided here: a kind without a decided rule keeps its lines.
The cutter's objects (stamp, logo, picture, postage, table) are their own input, never in a layout (release 4): one file
per page in the data root's `objects` folder, written once from a page output's own objects or from a raw detector file
(class id, 8 corner numbers in pixels, conf per row; the detector's class list required): each box its id, kind, upright
corners and conf; the lines are read past in both. Where the configuration registers that input, a catalogue line on a
page with objects gets the largest share of its current cut inside a single box of each kind (inside_objects).
"""
import hashlib
import json
from pathlib import Path

FORMAT = "page_v1"


class LayoutError(Exception):
    pass


def from_page_output(path, cutter):
    """One page's layout from the cutter's page output file."""
    path = Path(path)
    data = path.read_bytes()
    page = json.loads(data)
    if page.get("format") != FORMAT:
        raise LayoutError(f"{path.name}: not a cutter page output (format {page.get('format')})")
    lines, kinds = {}, {}
    for line in page.get("lines", []):
        if line["id"] in lines:
            raise LayoutError(f"{path.name}: line {line['id']} twice")
        lines[line["id"]] = [list(point) for point in line["extent"]]
        kinds[line["id"]] = line.get("kind")
    return {"cutter": cutter, "source": {"file": str(path), "sha256": hashlib.sha256(data).hexdigest()},
            "lines": lines, "kinds": kinds}


OBJECT_KINDS = ("stamp", "logo", "picture", "postage", "table")
ROW_CLASSES = ("row_right", "row_down", "row_left", "row_up", "print")      # read past when objects are attached


def upright(outline):
    """The upright box of an outline, as four corners (the cutter's own object box rule)."""
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def check_classes(classes):
    """The detector's class list: every name a row class or an object kind."""
    for name in classes:
        if name not in ROW_CLASSES + OBJECT_KINDS:
            raise LayoutError(f"class {name} has no meaning here")
    return list(classes)


def detector_objects(path, classes):
    """The object rows of a raw detector file (class id, x1 y1 ... x4 y4, conf), each as its upright box, numbered o1..
    in reading order (the box's centre: 20-pixel bands of y, then x); the row classes are read past."""
    found, corners_seen = [], []
    for number, text in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        values = text.split()
        if not values:
            continue
        if len(values) < 9:
            raise LayoutError(f"{Path(path).name} line {number}: not class and 8 corner numbers")
        cls = int(values[0])
        corners_seen += [abs(float(v)) for v in values[1:9]]
        if not 0 <= cls < len(classes):
            raise LayoutError(f"{Path(path).name} line {number}: class id {cls} is not in the class list")
        if classes[cls] not in OBJECT_KINDS:
            continue
        points = [[float(values[i]), float(values[i + 1])] for i in range(1, 9, 2)]
        conf = round(float(values[9]), 4) if len(values) > 9 else 1.0
        box = upright(points)
        centre = ((box[0][0] + box[2][0]) / 2, (box[0][1] + box[2][1]) / 2)
        found.append(((round(centre[1] / 20), centre[0]), {"kind": classes[cls], "corners": box, "conf": conf}))
    if corners_seen and max(corners_seen) <= 1.0:   # fractions of the page, not pixels: refused, never scaled
        raise LayoutError(f"{Path(path).name}: corners look like fractions, not pixels")
    found.sort(key=lambda x: x[0])
    return [{"id": f"o{i}", **row} for i, (_, row) in enumerate(found, 1)]


def page_output_objects(path):
    """A page output's own objects, each as its upright box (its lines read past)."""
    page = json.loads(Path(path).read_text(encoding="utf-8"))
    if page.get("format") != FORMAT:
        raise LayoutError(f"{Path(path).name}: not a cutter page output (format {page.get('format')})")
    return [{"id": o.get("id"), "kind": o.get("kind"), "corners": upright(o.get("outline") or o.get("extent")),
             "conf": o.get("conf")} for o in page.get("objects") or []]


def objects_record(page, path, sha, cutter, classes=None):
    """One page's objects record from its source: a raw detector file (.txt, its class list required) or a page output;
    the source's sha256 must be the one listed."""
    path = Path(path)
    found = hashlib.sha256(path.read_bytes()).hexdigest()
    if found != sha:
        raise LayoutError(f"{page}: the source's sha256 is not the one listed")
    if path.suffix == ".txt":
        if not classes:
            raise LayoutError(f"{path.name} is a raw detector file: give its class list (--classes)")
        objects = detector_objects(path, check_classes(classes))
    else:
        objects = page_output_objects(path)
    return {"objects": objects, "source": {"file": str(path), "sha256": found}, "cutter": cutter,
            "classes": list(classes) if classes else None}


def read_objects(cfg, pages):
    """page hash -> its objects, from the registered `objects` input (one file per page name); {} when the
    configuration does not register it."""
    from .roots import check_input

    if "objects" not in cfg.inputs:
        return {}
    folder = check_input(cfg, "objects", "read")
    out = {}
    for page_hash, page in pages.items():
        for name in page["names"]:
            path = folder / Path(name).with_suffix(".json")
            if path.is_file():
                out[page_hash] = json.loads(path.read_text(encoding="utf-8"))["objects"]
                break
    return out


def inside_objects(lines, objects_by_page):
    """Each line on a page whose layout has objects: for every object kind, the largest share of its current cut's area
    inside a single box of that kind (0.0 when none)."""
    from .cuts import clockwise, corners
    from .doubles import area, intersection, outline_of

    for line in lines.values():
        objects = objects_by_page.get(line["page"])
        if not objects:
            continue
        outline = outline_of(line)
        whole = area(outline) if outline else 0.0
        shares = {kind: 0.0 for kind in OBJECT_KINDS}
        for obj in objects:
            if not whole or obj.get("kind") not in shares:
                continue
            inside = area(intersection(outline, clockwise(corners(obj["corners"])))) / whole
            shares[obj["kind"]] = max(shares[obj["kind"]], round(inside, 6))
        line["inside_objects"] = shares


NOT_USED = "another cut of this page, not used"
KIND_RULES = {"handwritten": {"action": "keep", "why": "the lines the cutter reads as handwriting"}}   # decided rules


def kind_rule(kind):
    """What a line kind does: a decided rule, or keep the line flagged (a kind removes nothing without a decided rule)."""
    return KIND_RULES.get(kind) or {"action": "keep, flagged", "why": f"no decided rule for the kind {kind}"}


def root_of_stem(stem, roots):
    """A chain row's stem -> (cut root, page key, line id); a stem whose prefix has no cut root stops the import."""
    prefix, _, rest = stem.partition("__")
    if prefix not in roots:
        raise LayoutError(f"{stem}: the stem prefix {prefix} has no cut root")
    page_key, _, line = rest.rpartition("__")
    return prefix, page_key, line


def layout_for_page(name, named, outputs, cutters):
    """One page's layout: the output of the one root the rows name for it; two named roots, or a named root without an
    output, is a conflict listed for the page; the other roots' outputs are listed as not used."""
    named = sorted(named)
    if len(named) != 1:
        return {"layout": None, "conflict": f"{name}: the rows name two cut roots for one page ({', '.join(named)})",
                "not_used": []}
    root = named[0]
    if root not in outputs:
        return {"layout": None, "conflict": f"{name}: the named root {root} has no output for this page", "not_used": []}
    not_used = [{"root": r, "file": str(f), "why": NOT_USED} for r, f in sorted(outputs.items()) if r != root]
    return {"layout": from_page_output(outputs[root], cutters[root]), "conflict": None, "not_used": not_used}
