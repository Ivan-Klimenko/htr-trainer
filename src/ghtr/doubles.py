"""The doubles (spec catalogue): two current cuts on one page over the same writing, listed and set aside.

Over the latest catalogue build, every pair of lines on the same page whose current cuts overlap is listed: the
intersection over union of their outlines above OVERLAP ("overlap"), or more than R of the smaller outline's area inside
the larger ("contained"; R stated on each listing, no default); areas and intersections are of the four-corner outlines
(convex quadrilaterals). Each pair names the line left out, by rule: the line without the owner's text when exactly one
of the two has it; of two lines without it, by shape: the larger, "a box over several lines", when its height (across
its baseline) is more than TALLER times the smaller's and the smaller is at least WIDE of its width (along the
baseline), else the smaller, "a piece of a line"; of two with it, neither (listed for the owner). Each left-out line is
listed once with all its reasons. The listing is written once, naming its catalogue build. Setting a listing aside records each left-out line as a line tag of kind "double" (the existing
line-tag record, on the owner's words), which the training-set build already counts out.
"""
import json
import math

from . import owner_records
from .cuts import clockwise, corners
from .roots import existing_run, latest_run, run_folder

OVERLAP = 0.5                           # intersection over union above this: "overlap"
TALLER = 1.5                            # the larger's height over the smaller's above this ...
WIDE = 0.6                              # ... and the smaller at least this share of its width: the larger is a box
ONE_TYPED = "the other line has the owner's text"
BOX = "a box over several lines"
PIECE = "a piece of a line"
BOTH_TYPED = "both have the owner's text: for a look"
KIND = "double"


class DoublesError(Exception):
    pass


def area(points):
    return abs(sum(points[i][0] * points[(i + 1) % len(points)][1] - points[(i + 1) % len(points)][0] * points[i][1]
                   for i in range(len(points)))) / 2 if len(points) >= 3 else 0.0


def _signed(points):
    return sum(points[i][0] * points[(i + 1) % len(points)][1] - points[(i + 1) % len(points)][0] * points[i][1]
               for i in range(len(points)))


def intersection(subject, clip):
    """The intersection polygon of two convex polygons (Sutherland-Hodgman, the clip polygon's own orientation)."""
    sign = 1 if _signed(clip) > 0 else -1
    out = [list(p) for p in subject]
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]

        def inside(p):
            return sign * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) >= 0

        def cross(p, q):
            dx, dy = q[0] - p[0], q[1] - p[1]
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = dx * ey - dy * ex
            t = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
            return [p[0] + t * dx, p[1] + t * dy]

        points, out = out, []
        for j in range(len(points)):
            p, q = points[j], points[(j + 1) % len(points)]
            if inside(q):
                if not inside(p):
                    out.append(cross(p, q))
                out.append(q)
            elif inside(p):
                out.append(cross(p, q))
        if not out:
            return []
    return out


def outline_of(line):
    entry = next((c for c in line["cuts"] if c["cut"] == line["current_cut"]), None)
    if entry is None or not entry.get("outline"):
        return None                     # a frozen line: no outline on its page
    try:
        return clockwise(corners(entry["outline"]))
    except ValueError:
        return None


def rule_of(inside):
    return {"overlap": f"intersection over union above {OVERLAP}",
            "contained": f"more than {inside:g} of the smaller outline's area inside the larger"}


def share(value):
    """--inside R: above 0 and at most 1."""
    try:
        r = float(value)
    except (TypeError, ValueError):
        r = None
    if r is None or not 0 < r <= 1:
        raise DoublesError(f"--inside {value}: give a share above 0 and at most 1")
    return r


def frame_size(outline):
    """(width along the baseline, height across it) of clockwise corners tl, tr, br, bl: the opposite sides' means."""
    tl, tr, br, bl = outline
    return (math.dist(tl, tr) + math.dist(bl, br)) / 2, (math.dist(tl, bl) + math.dist(tr, br)) / 2


def typed(line):
    return line["text"] is not None or line.get("starting_text") is not None


def left_out(a, b, outline_a, outline_b, area_a, area_b):
    """(the label left out or None, because)."""
    if typed(a) != typed(b):
        return (b if typed(a) else a)["label"], ONE_TYPED
    if typed(a):
        return None, BOTH_TYPED
    b_smaller = area_b < area_a or (area_b == area_a and b["label"] > a["label"])
    (large, large_outline), (small, small_outline) = ((a, outline_a), (b, outline_b)) if b_smaller else \
        ((b, outline_b), (a, outline_a))
    large_w, large_h = frame_size(large_outline)
    small_w, small_h = frame_size(small_outline)
    if large_h > TALLER * small_h and small_w >= WIDE * large_w:
        return large["label"], BOX
    return small["label"], PIECE


def pairs_of(lines, inside_share):
    by_page = {}
    for line in lines.values():
        outline = outline_of(line)
        if outline is not None:
            by_page.setdefault(line["page"], []).append((line, outline, area(outline)))
    pairs = []
    for page in sorted(by_page):
        found = sorted(by_page[page], key=lambda x: x[0]["label"])
        for i, (a, oa, aa) in enumerate(found):
            for b, ob, ab in found[i + 1:]:
                if not aa or not ab:
                    continue
                inter = area(intersection(oa, ob))
                if not inter:
                    continue
                iou, inside = inter / (aa + ab - inter), inter / min(aa, ab)
                how = (["overlap"] if iou > OVERLAP else []) + (["contained"] if inside > inside_share else [])
                if not how:
                    continue
                out, because = left_out(a, b, oa, ob, aa, ab)
                pairs.append({"lines": [a["label"], b["label"]], "ids": [a["id"], b["id"]],
                              "cuts": [a["current_cut"], b["current_cut"]], "iou": round(iou, 6),
                              "inside": round(inside, 6), "found_by": how, "leave_out": out, "because": because})
    return pairs


def listing(cfg, name, inside):
    """List the doubles of the latest catalogue build under <output root>/doubles/NAME (written once), "contained"
    meaning more than `inside` of the smaller outline inside the larger."""
    from .catalogue import read_build

    inside = share(inside)
    build = latest_run(cfg, "catalogue")
    if build is None:
        raise DoublesError("no catalogue build to list doubles in: build one first")
    pairs = pairs_of(read_build(build).lines, inside)
    out = {}
    for pair in pairs:
        if pair["leave_out"]:
            reasons = out.setdefault(pair["leave_out"], [])
            if pair["because"] not in reasons:
                reasons.append(pair["because"])
    folder = run_folder(cfg, "doubles", name)
    record = {"name": name, "catalogue_build": build.name, "inside": inside, "rule": rule_of(inside), "pairs": pairs,
              "left_out": dict(sorted(out.items())), "for_a_look": [p["lines"] for p in pairs if not p["leave_out"]]}
    (folder / "doubles.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def set_aside(cfg, name, words):
    """Record each line a listing leaves out as a line tag of kind "double" on the owner's words; the listing must be
    of the latest catalogue build. -> the labels tagged."""
    record = json.loads((existing_run(cfg, "doubles", name) / "doubles.json").read_text(encoding="utf-8"))
    build = latest_run(cfg, "catalogue")
    if build is None or build.name != record["catalogue_build"]:
        raise DoublesError(f"doubles {name} lists catalogue build {record['catalogue_build']}; the latest is "
                           f"{build.name if build else 'none'}: list the doubles again")
    tagged = []
    for label in sorted(record["left_out"]):             # a list (0.2.40) or {label: reasons}
        owner_records.add_line_tag(cfg, label, KIND, words)
        tagged.append(label)
    return tagged
