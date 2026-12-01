"""Line identities across cuts (spec catalogue, cuts-and-views): the line registry (a records file), matching a re-cut
page's boxes to registered lines by place, cutter versions applied only by decision, and what a line's current cut gives
(old-cutter mark, turned angle, pictures).
A line's id is its place, "<page hash>:<the fingerprint of its first outline>"; the layout's line name is a label, and a
re-cut keeps the id by overlap."""
import json
import tomllib

from .cuts import cut_id
from .empty import is_empty
from .pictures import (PictureError, baseline_of, box_of, make, make_straight, owner_fix_of, summary, summary_straight,
                       turned, writing_frame)
from .roots import records_home, write_record
from .split import check_source
from .stops import BuildStopped


def load_cutters(cfg, ledger_count):
    """The cutter versions (records file): retired versions, the documents the owner checked and re-cut by hand, and
    the documents a new cutter version is applied to by decision; each with its source."""
    path = records_home(cfg, "cutters.toml")
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    decisions = records_home(cfg, "decisions")
    for group in ("hand_checked", "apply"):
        for doc, row in data.get(group, {}).items():
            check_source(doc, row.get("source"), decisions, ledger_count)
    return {"retired": set(data.get("retired", [])), "hand_checked": sorted(data.get("hand_checked", {})),
            "apply": {doc: row["cutter"] for doc, row in data.get("apply", {}).items()}}

def load_registry(cfg):
    path = records_home(cfg, "lines.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

def iou(a, b):
    a, b = box_of(a), box_of(b)
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    inter = max(0, w) * max(0, h)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union else 0.0

def match(registered, layout_lines):
    """Registered line -> new layout name by overlap (IoU >= 0.5, best first); -> (pairs, unmatched registered)."""
    pairs, used = {}, set()
    scored = sorted(((iou(r["outline"], o), r["id"], name) for r in registered for name, o in layout_lines.items()),
                    reverse=True)
    for score, line_id, name in scored:
        if score >= 0.5 and line_id not in pairs and name not in used:
            pairs[line_id] = name
            used.add(name)
    return pairs, [r for r in registered if r["id"] not in pairs]

def page_stem(name):
    """A page name without its picture suffix (.png, .jpg): the key form's first two parts."""
    return name.rsplit(".", 1)[0]


def with_kind(line, layout):
    """The line's kind from the cutter and the rule that applies to it (a kind removes nothing without a decided rule)."""
    from .layouts import kind_rule

    kind = layout.get("kinds", {}).get(line["line"])
    line["kind"] = kind
    if kind is None:
        line["kind_rule"] = None
    else:
        rule = kind_rule(kind)
        line["kind_rule"] = rule["action"] + (f": {rule['why']}" if rule["action"] != "keep" else "")
    return line


def make_line(line_id, page_hash, page, name, cuts, split, band):
    return {"id": line_id, "page": page_hash, "page_names": page["names"], "doc": page["doc"], "line": name,
            "label": f"{page_stem(page['names'][0])}/{name}", "role": split.role(page["doc"]),
            "cuts": cuts, "current_cut": cuts[-1]["cut"], "band": band, "saves": [], "texts": [], "text": None,
            "starting_text": None, "unmatched": False, "machine": []}

def layout_cut(outline, cutter, by):
    return {"cut": cut_id(outline), "outline": outline, "from": None, "by": by, "cutter": cutter}

def page_lines(page_hash, page, layout, registered, cutters, split):
    """The lines of one page: the layout's when the page is new or a new cutter is applied by decision (matched to
    the registry by place); else the registry's cuts. -> (lines, unmatched lines, the cutter change or None)."""
    lines, unmatched, change = {}, [], None
    applied = registered is None or layout["cutter"] == registered["cutter"] or \
        cutters["apply"].get(page["doc"]) == layout["cutter"]
    if registered is not None and layout["cutter"] != registered["cutter"]:
        change = {"cutter": layout["cutter"], "applied": applied}
    if registered is None:
        for name, outline in sorted(layout["lines"].items()):
            line_id = f"{page_hash}:{cut_id(outline)}"
            lines[line_id] = make_line(line_id, page_hash, page, name, [layout_cut(outline, layout["cutter"], "layout")],
                                       split, layout["bands"].get(name))
        return {i: with_kind(x, layout) for i, x in lines.items()}, unmatched, change
    history = {r["id"]: [layout_cut(o, c, "earlier cutter") for o, c in r["history"]] for r in registered["lines"]}
    if not applied:
        for r in registered["lines"]:
            cuts = history[r["id"]][:-1] + [layout_cut(r["outline"], registered["cutter"], "layout")]
            lines[r["id"]] = make_line(r["id"], page_hash, page, r["name"], cuts, split, r.get("band"))
        pairs, _ = match(registered["lines"], layout["lines"])
        for r in registered["lines"]:
            lines[r["id"]]["next_outline"] = layout["lines"].get(pairs.get(r["id"]))
        return {i: with_kind(x, layout) for i, x in lines.items()}, unmatched, change
    pairs, missing = match(registered["lines"], layout["lines"])
    names = {name: line_id for line_id, name in pairs.items()}
    for name, outline in sorted(layout["lines"].items()):
        line_id = names.get(name, f"{page_hash}:{cut_id(outline)}")
        cuts = [c for c in history.get(line_id, []) if c["cut"] != cut_id(outline)] + \
            [layout_cut(outline, layout["cutter"], "layout")]
        lines[line_id] = make_line(line_id, page_hash, page, name, cuts, split, layout["bands"].get(name))
    for r in missing:
        line = make_line(r["id"], page_hash, page, r["name"], history[r["id"]], split, r.get("band"))
        line["unmatched"] = True
        unmatched.append(line)
    return {i: with_kind(x, layout) for i, x in lines.items()}, unmatched, change

def new_lines(pages, layouts, split, registry, cutters, keep):
    """line id -> line record, the key form "doc/page/line" of every page name -> line id, and per document the
    cutter version waiting for (or applied by) a decision. `keep` places the lines a re-cut leaves without a match."""
    lines, by_key, changes = {}, {}, {}
    for page_hash, layout in layouts.items():
        page = pages[page_hash]
        made, unmatched, change = page_lines(page_hash, page, layout, registry.get(page_hash), cutters, split)
        lines.update(made)
        keep(lines, unmatched)
        if change:
            changes[page["doc"]] = change
        for line in list(made.values()) + unmatched:
            if line["id"] in lines:
                for page_name in page["names"]:
                    by_key.setdefault(f"{page_stem(page_name)}/{line['line']}", line["id"])
    vanished = [(pages[h], r) for h, registered in registry.items() if h in layouts
                for r in registered["lines"] if r["id"] not in lines]
    return lines, by_key, changes, vanished

def register_lines(cfg, catalogue):
    """Write the line registry (records file): per page its cutter and each line's id, name, outline, band and the
    history of its cutter outlines; a re-cut keeps ids by place."""
    registry = load_registry(cfg)
    for line in catalogue.lines.values():
        page = registry.setdefault(line["page"], {"cutter": None, "lines": []})
        layout_cuts = [c for c in line["cuts"] if c["by"] in ("layout", "earlier cutter")]
        if not layout_cuts:
            continue
        current = layout_cuts[-1]
        page["cutter"] = current["cutter"] if not line["unmatched"] else page["cutter"] or current["cutter"]
        row = {"id": line["id"], "name": line["line"], "outline": current["outline"], "band": line.get("band"),
               "history": [[c["outline"], c["cutter"]] for c in layout_cuts]}
        page["lines"] = [r for r in page["lines"] if r["id"] != line["id"]] + [row]
    write_record(records_home(cfg, "lines.json"), (json.dumps(registry, indent=1) + "\n").encode("utf-8"))

def stop_if_owner_lines_vanished(vanished, routed):
    """A registered line the new build does not hold stops it when the owner saved anything on it."""
    saved = set(routed.lines) | set(routed.test_lines)
    for page, r in vanished:
        keys = [f"{page_stem(name)}/{r['name']}" for name in page["names"]]
        if any(k in saved for k in keys):
            raise BuildStopped(f"an owner-labelled line vanished: {keys[0]}")

def current_entry(line):
    return next(c for c in line["cuts"] if c["cut"] == line["current_cut"])

def line_pictures(page_bytes, outline, band, straight, baseline, image=None, owner_fix=False):
    """(the pictures' summary, whether the picture looks empty) of one line's current cut; PictureError when none. An
    owner's fix is straightened as saved (no end padding)."""
    if straight:
        made = make_straight(page_bytes, outline, baseline, image=image, owner_fix=owner_fix)
        return summary_straight(made), is_empty(made["T"]["bytes"])
    made = make(page_bytes, outline, band)
    return summary(made), is_empty(made["T"]["bytes"])


def pictures_of_page(page_bytes, items):
    """A worker's part: every listed line of one page, the page decoded once -> ([(id, summary, empty) or (id, None,
    the error)], megapixels, seconds)."""
    import io
    import time

    from PIL import Image

    began = time.monotonic()
    image, megapixels = None, 0.0
    if any(item[3] for item in items):
        with Image.open(io.BytesIO(page_bytes)) as opened:
            image = opened.convert("RGB")
        megapixels = image.size[0] * image.size[1] / 1e6
    out = []
    for line_id, outline, band, straight, baseline, owner_fix in items:
        try:
            pictures, empty = line_pictures(page_bytes, outline, band, straight, baseline, image if straight else None,
                                            owner_fix)
            out.append((line_id, pictures, empty))
        except PictureError as e:
            out.append((line_id, None, str(e)))
    return out, megapixels, time.monotonic() - began


def picture_job(line, straight):
    current = current_entry(line)
    return (line["id"], current["outline"], line.get("band"), straight,
            baseline_of(line, line["current_cut"]) if straight else None, owner_fix_of(line, line["current_cut"]))


def settle_pictures(lines, page_bytes, workers):
    """Every line's pictures made page by page in `workers` processes (each page read once); applied in line order.
    A line without a picture stops the build, named."""
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    by_page = {}
    for line in lines.values():
        by_page.setdefault(line["page"], []).append(line)
    results, progress = {}, Progress(len(by_page), len(lines))

    def take(group, part):
        made, megapixels, seconds = part
        for line_id, pictures, extra in made:
            results[line_id] = (pictures, extra)
        progress.page(group[0]["page_names"][0], len(group), megapixels, seconds)

    if workers <= 1:                           # serial: the same parts, in this process
        for group in by_page.values():
            take(group, pictures_of_page(page_bytes(group[0]), [picture_job(x, x["_straight"]) for x in group]))
    else:
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
            futures = [(group, pool.submit(pictures_of_page, page_bytes(group[0]),
                                           [picture_job(x, x["_straight"]) for x in group]))
                       for group in by_page.values()]
            for group, future in futures:
                take(group, future.result())
    progress.end()
    _apply_pictures(lines, results)


PROGRESS_SECONDS = 60


class Progress:
    """The pictures' progress in the build's log (stderr): pages and lines done of their totals at most once per
    PROGRESS_SECONDS, and at the end the ten slowest pages."""

    def __init__(self, pages, lines):
        import time

        self.pages, self.lines, self.done_pages, self.done_lines, self.slow = pages, lines, 0, 0, []
        self.said, self.clock = None, time.monotonic

    def page(self, name, lines, megapixels, seconds):
        import sys

        self.done_pages += 1
        self.done_lines += lines
        self.slow = sorted(self.slow + [(seconds, megapixels, name)], reverse=True)[:10]
        now = self.clock()
        if self.said is None or now - self.said >= PROGRESS_SECONDS or self.done_pages == self.pages:
            print(f"pictures: pages {self.done_pages} / {self.pages}, lines {self.done_lines} / {self.lines}",
                  file=sys.stderr, flush=True)
            self.said = now

    def end(self):
        import sys

        print("slowest pages:", file=sys.stderr)
        for seconds, megapixels, name in self.slow:
            print(f"  {name} {megapixels:.1f} MP, {seconds:.2f} s", file=sys.stderr)
        sys.stderr.flush()


def _apply_pictures(lines, results):
    for line in lines.values():
        pictures, extra = results[line["id"]]
        if pictures is None:
            raise BuildStopped(f"{line['label']}: the picture of its cut cannot be made ({extra})")
        line["pictures"], line["empty_candidate"] = pictures, extra
        del line["_straight"]


def settle_cut(line, cutters, page_bytes, straight=False, pictures=True):
    """After the texts: an unmatched line's text on a cutter cut goes to a check; the old-cutter mark, the turned
    angle and the pictures of the current cut."""
    current = current_entry(line)
    if line["unmatched"] and line["text"] is not None and current["by"] in ("layout", "earlier cutter"):
        line["starting_text"] = {"text": line["text"], "cut": line["current_cut"], "note": "typed on an earlier picture"}
        line["text"] = None
    line["old_cutter"] = current["by"] in ("layout", "earlier cutter") and current["cutter"] in cutters["retired"]
    line["cutter"] = next((c["cutter"] for c in reversed(line["cuts"]) if c["cutter"]), None)
    baseline = baseline_of(line, line["current_cut"]) if straight else None
    line["turned"] = turned(writing_frame(current["outline"], baseline) if straight else current["outline"])
    if not pictures:                                 # made page by page in workers (settle_pictures)
        line["_straight"] = straight
        return
    try:
        line["pictures"], line["empty_candidate"] = line_pictures(page_bytes(line), current["outline"],
                                                                  line.get("band"), straight, baseline, None,
                                                                  owner_fix_of(line, line["current_cut"]))
    except PictureError as e:
        raise BuildStopped(f"{line['label']}: the picture of its cut cannot be made ({e})") from None

def cutter_changes(changes, lines):
    """Per document with a new cutter version: how many owner-labelled lines it sends (or would send) to a check."""
    out = {}
    for doc, change in changes.items():
        mine = [x for x in lines.values() if x["doc"] == doc]
        if change["applied"]:
            count = sum(1 for x in mine if x["text"] is None and x["starting_text"] and
                        next(c for c in x["cuts"] if c["cut"] == x["starting_text"]["cut"])["by"] == "earlier cutter")
            count += sum(1 for x in mine if x["unmatched"] and x["starting_text"] and
                         next(c for c in x["cuts"] if c["cut"] == x["starting_text"]["cut"])["by"] == "layout")
        else:
            count = sum(1 for x in mine if x["text"] is not None and current_entry(x)["by"] == "layout"
                        and (x.get("next_outline") is None or cut_id(x["next_outline"]) != x["current_cut"]))
        out[doc] = {"cutter": change["cutter"], "would_need_check": count, "applied": change["applied"]}
    return out
