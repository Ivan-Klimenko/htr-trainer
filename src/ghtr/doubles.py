"""The doubles (spec catalogue): two current cuts on one page over the same writing, listed and set aside.

Over the latest catalogue build, every pair of lines on the same page whose current cuts overlap is listed: the
intersection over union of their outlines above OVERLAP ("overlap"), or at least CONTAINED of the smaller outline's area
inside the larger ("contained"); areas and intersections are of the four-corner outlines (convex quadrilaterals). Each
pair names the line left out, by rule: the line without the owner's text when exactly one of the two has it; of two
lines without it, the smaller; of two with it, neither (listed for the owner). The listing is written once, naming its
catalogue build. Setting a listing aside records each left-out line as a line tag of kind "double" (the existing
line-tag record, on the owner's words), which the training-set build already counts out.
"""
import json

from . import owner_records
from .cuts import clockwise, corners
from .roots import existing_run, latest_run, run_folder

OVERLAP = 0.5                           # intersection over union above this: "overlap"
CONTAINED = 0.9                         # at least this share of the smaller outline inside the larger: "contained"
RULE = {"overlap": f"intersection over union above {OVERLAP}",
        "contained": f"at least {CONTAINED} of the smaller outline's area inside the larger"}
ONE_TYPED = "the other line has the owner's text"
SMALLER = "of two lines without the owner's text, the smaller"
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


def typed(line):
    return line["text"] is not None or line.get("starting_text") is not None


def left_out(a, b, area_a, area_b):
    """(the label left out or None, because)."""
    if typed(a) != typed(b):
        return (b if typed(a) else a)["label"], ONE_TYPED
    if typed(a):
        return None, BOTH_TYPED
    return (b if area_b < area_a or (area_b == area_a and b["label"] > a["label"]) else a)["label"], SMALLER


def pairs_of(lines):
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
                how = (["overlap"] if iou > OVERLAP else []) + (["contained"] if inside >= CONTAINED else [])
                if not how:
                    continue
                out, because = left_out(a, b, aa, ab)
                pairs.append({"lines": [a["label"], b["label"]], "ids": [a["id"], b["id"]],
                              "cuts": [a["current_cut"], b["current_cut"]], "iou": round(iou, 6),
                              "inside": round(inside, 6), "found_by": how, "leave_out": out, "because": because})
    return pairs


def listing(cfg, name):
    """List the doubles of the latest catalogue build under <output root>/doubles/NAME (written once)."""
    from .catalogue import read_build

    build = latest_run(cfg, "catalogue")
    if build is None:
        raise DoublesError("no catalogue build to list doubles in: build one first")
    pairs = pairs_of(read_build(build).lines)
    folder = run_folder(cfg, "doubles", name)
    record = {"name": name, "catalogue_build": build.name, "rule": RULE, "pairs": pairs,
              "left_out": sorted(p["leave_out"] for p in pairs if p["leave_out"]),
              "for_a_look": [p["lines"] for p in pairs if not p["leave_out"]]}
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
    for label in record["left_out"]:
        owner_records.add_line_tag(cfg, label, KIND, words)
        tagged.append(label)
    return tagged
