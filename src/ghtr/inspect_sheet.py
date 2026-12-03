"""Inspection sheets (release 5): a seeded draw of the lines a source gives a reason, each on its page crop.

`ghtr inspect sheet --from KIND:NAME --reason R --count N --seed S --name OUT`. Sources and their reasons:
- agree:<run>: "kept", each reason a line was left out (the rule's own words, or a guard), each language tag,
  "turned <angle>" (the line's turn in the reads' catalogue build);
- doubles:<listing>: each leave-out reason; a drawn line shows both outlines of its pair (the line left out in red);
- trainset:<set>: each reason the set left a line out, recomputed by the rebuild check on its own catalogue build;
- catalogue:<build>: "empty candidate", "printed", "inside <kind> >= <share>" (the line's inside_objects).
N lines are drawn among those with the reason (random.Random(seed).sample over their ids in order; all when fewer).
Each is drawn on a crop of its page with its current outline (and its pair's, or the object box), captioned with the
reason, its numbers and its text; one JPEG sheet and listing.json, written once under <output root>/inspect/OUT. Layout
only: nothing here changes a record. An unknown reason is refused, naming the known ones.
"""
import io
import json
import random
import re

from .roots import existing_run, run_folder

KINDS = ("agree", "doubles", "trainset", "catalogue")
MARGIN = 20                                      # page pixels around the drawn outlines
TILE = 900                                       # a tile's width at most, in sheet pixels
COLOURS = ((220, 30, 30), (30, 140, 30), (30, 60, 220))
INSIDE = re.compile(r"^inside (\w+) >= ([0-9.]+)$")


class InspectError(Exception):
    pass


def outline_of(line):
    from .doubles import outline_of as current

    return current(line)


def text_of(line, machine_text=None):
    if line.get("text") is not None:
        return f"owner: {line['text']}"
    if machine_text:
        return f"machine: {machine_text}"
    readings = line.get("machine") or []
    return f"machine: {readings[-1]['text']}" if readings else "no text"


def _catalogue(cfg, build):
    from .catalogue import read_build

    return read_build(existing_run(cfg, "catalogue", build)).lines


def candidates(cfg, kind, name):
    """reason -> [{"line": catalogue line, "outlines": [...], "numbers": str, "text": str}], and the lines by id."""
    out = {}

    def add(reason, line, outlines=None, numbers="", text=None):
        out.setdefault(reason, {})
        if line["id"] not in out[reason]:
            out[reason][line["id"]] = {"line": line, "outlines": outlines or [outline_of(line)], "numbers": numbers,
                                       "text": text or text_of(line)}

    if kind == "trainset":
        from .rebuild import rebuild

        _, _, built, ts = rebuild(cfg, name)
        for line_id, reason in ts.reasons.items():
            add(reason, built.lines[line_id])
    elif kind == "catalogue":
        for line in _catalogue(cfg, name).values():
            if line.get("empty_candidate"):
                add("empty candidate", line)
            if line.get("kind") == "printed":
                add("printed", line)
            for obj_kind, share in (line.get("inside_objects") or {}).items():
                out.setdefault(f"inside {obj_kind}", {})[line["id"]] = {
                    "line": line, "outlines": [outline_of(line)], "numbers": f"{obj_kind} share {share:.2f}",
                    "text": text_of(line), "share": share}
    elif kind == "doubles":
        listing = json.loads((existing_run(cfg, "doubles", name) / "doubles.json").read_text(encoding="utf-8"))
        lines = {x["label"]: x for x in _catalogue(cfg, listing["catalogue_build"]).values()}
        for pair in listing["pairs"]:
            if not pair.get("leave_out"):
                continue
            other = next(x for x in pair["lines"] if x != pair["leave_out"])
            both = [outline_of(lines[pair["leave_out"]]), outline_of(lines[other])]   # the line left out first (red)
            add(pair["because"], lines[pair["leave_out"]], both,
                f"IoU {pair.get('iou', 0):.2f}, inside {pair.get('inside', 0):.2f}, with "
                f"{next(x for x in pair['lines'] if x != pair['leave_out'])}")
    elif kind == "agree":
        folder = existing_run(cfg, "labels-agree", name)
        report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
        kept = {r["line"]: r for r in (json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8")
                                                               .splitlines() if x)}
        lines = {x["label"]: x for x in _catalogue(cfg, report["catalogue_build"]).values()}
        for row in report["lines"]:
            line = lines.get(row["line"])
            if line is None:
                continue
            numbers = f"agreement {row.get('agreement', 0)}" if row.get("agreement") is not None else ""
            text = f"machine: {kept[row['line']]['text']}" if row["line"] in kept else text_of(line)
            add("kept" if row.get("kept") else (row.get("why") or row.get("guard") or "left out"), line, None, numbers,
                text)
            if row.get("language"):
                add(row["language"], line, None, numbers, text)
            add(f"turned {line.get('turned') or 0}", line, None, numbers, text)
    else:
        raise InspectError(f"--from {kind}:{name}: give one of {', '.join(k + ':NAME' for k in KINDS)}")
    return out


def pick(found, reason):
    """The candidates of a reason, an "inside <kind> >= <share>" reason read as a threshold."""
    match = INSIDE.match(reason)
    if match and f"inside {match[1]}" in found:
        at_least = float(match[2])
        return {k: v for k, v in found[f"inside {match[1]}"].items() if v["share"] >= at_least}
    return found.get(reason)


def tile(cfg, entry, caption):
    """One line on its page crop, outlines drawn, the caption below."""
    from PIL import Image, ImageDraw

    from .pages_layout import page_store

    line = entry["line"]
    data = (page_store(cfg) / line["page_names"][0]).read_bytes()
    with Image.open(io.BytesIO(data)) as opened:
        page = opened.convert("RGB")
    points = [p for outline in entry["outlines"] if outline for p in outline]
    if not points:                                  # a frozen line has no outline on its page: the whole page
        points = [[0, 0], [page.width, page.height]]
    x0 = max(0, int(min(p[0] for p in points)) - MARGIN)
    y0 = max(0, int(min(p[1] for p in points)) - MARGIN)
    x1 = min(page.width, int(max(p[0] for p in points)) + MARGIN)
    y1 = min(page.height, int(max(p[1] for p in points)) + MARGIN)
    crop = page.crop((x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)))
    draw = ImageDraw.Draw(crop)
    for i, outline in enumerate(o for o in entry["outlines"] if o):
        draw.polygon([(p[0] - x0, p[1] - y0) for p in outline], outline=COLOURS[i % len(COLOURS)], width=2)
    if crop.width > TILE:
        crop = crop.resize((TILE, max(1, round(crop.height * TILE / crop.width))))
    out = Image.new("RGB", (max(crop.width, 400), crop.height + 28), (255, 255, 255))
    out.paste(crop, (0, 0))
    ImageDraw.Draw(out).text((4, crop.height + 6), caption.encode("ascii", "replace").decode("ascii")[:150],
                             fill=(0, 0, 0))
    return out


def sheet(cfg, source, reason, count, seed, name):
    """Draw the sheet and its listing under <output root>/inspect/NAME; -> the listing."""
    from PIL import Image

    kind, _, source_name = source.partition(":")
    found = candidates(cfg, kind, source_name)
    chosen = pick(found, reason)
    if chosen is None:
        known = sorted(found) + (["inside <kind> >= <share>"] if any(k.startswith("inside ") for k in found) else [])
        raise InspectError(f"unknown reason {reason!r} for {source} (known: {', '.join(known)})")
    ids = sorted(chosen)
    drawn_ids = random.Random(seed).sample(ids, min(count, len(ids)))
    drawn, tiles = [], []
    for line_id in drawn_ids:
        entry = chosen[line_id]
        line = entry["line"]
        caption = " | ".join(x for x in (line["label"], reason, entry["numbers"], entry["text"]) if x)
        drawn.append({"line_id": line_id, "label": line["label"], "page": line["page_names"][0],
                      "outlines": entry["outlines"], "numbers": entry["numbers"], "caption": caption})
        tiles.append(tile(cfg, entry, caption))
    folder = run_folder(cfg, "inspect", name)
    width = max((t.width for t in tiles), default=400)
    height = sum(t.height + 8 for t in tiles) or 40
    page = Image.new("RGB", (width, height), (240, 240, 240))
    y = 0
    for t in tiles:
        page.paste(t, (0, y))
        y += t.height + 8
    page.save(folder / "sheet.jpg", "JPEG", quality=85)
    listing = {"from": source, "reason": reason, "count": count, "seed": seed, "available": len(ids),
               "draw": "random.Random(seed).sample over the line ids in sorted order", "drawn": drawn}
    (folder / "listing.json").write_text(json.dumps(listing, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return listing
