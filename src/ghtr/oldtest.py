"""The old test carried into the new project (spec test-sets; agreed with the research session, 2026-12-01).

The old test's rows and left-out lines enter as a registered input: per line its label, set or state, text, where its
cut comes from ("owner fix": the owner's corners in the ledger; "frozen": the picture the old test used, which cannot be
re-cut) and its crop file by sha256. A crop is read only through `read_crop`, which refuses bytes that changed since
registration. A line the page's layout lacks gets a stable label of its own (o<n>). Every desk key form names the same
test line. Owner-fix pictures are compared with the old crops by `compare`, whose measure and tolerance are recorded.
"""
import hashlib
import io
import re
from pathlib import Path

FROZEN_NOTE = "no cut on the page; picture as frozen in the old test"
SETS = {"main": "headline", "oldstyle": "old-style", "foreign": "foreign"}
SIZE_TOLERANCE_PX = 1          # sizes equal within this many pixels
MEAN_TOLERANCE = 6.0           # mean absolute grey difference (0-255) at most this
SHIFT_PX = 2                   # the difference must not fall when the new picture is shifted this far in x or y
THRESHOLD_REASON = ("set by the research session 2026-12-01, observed on 123 owner-fix lines of the old test: sizes "
                    "identical, mean 0.81-4.10; the residual is the two resamplers and the old JPEG")
STEM = re.compile(r"(?:^|__)nplg__(?P<doc>[^_]+(?:_[^_]+)*?)__(?P=doc)__(?P<page>p\d+)__l(?P<n>\d+)$")


class OldTestError(Exception):
    pass


def _cut_source(cut):
    return "owner fix" if str(cut or "").startswith("owner fix") else "frozen"


def _label(stem, line_map, page_map):
    """-> (label, page name, page id, box or None) for an old stem."""
    value = line_map.get(stem)
    if value is None:
        raise OldTestError(f"{stem}: not in the line map")
    page_id, line = value.rsplit("|", 1)
    page_name = page_map.get(page_id)
    if page_name is None:
        raise OldTestError(f"{stem}: no page for the page id {page_id}")
    stem_page = page_name.rsplit(".", 1)[0]
    if re.fullmatch(r"l\d+", line):
        return f"{stem_page}/{line}", page_name, page_id, None
    m = STEM.search(stem)
    n = int(m.group("n")) if m else 0
    return f"{stem_page}/o{n}", page_name, page_id, [int(float(v)) for v in line.split(",")]


def build_input(rows, crops, line_map, page_map, left=()):
    """The old test's rows (and left-out lines, with their state and reason) -> entries, each crop by sha256."""
    crops = Path(crops)
    out = []
    for r in list(rows) + list(left):
        label, page_name, page_id, box = _label(r["stem"], line_map, page_map)
        entry = {"stem": r["stem"], "doc": r["doc"], "label": label, "page": page_name, "page_id": page_id,
                 "text": r.get("text"), "cut_source": _cut_source(r.get("cut")), "cut": r.get("cut"),
                 "no_layout_line": box is not None, "box": box}
        if r in rows:
            entry.update({"set": SETS[r["set"]], "state": "in test"})
        else:
            entry.update({"set": None, "state": r["state"], "reason": r["reason"]})
        if r.get("text_source"):
            entry["text_source"] = r["text_source"]
        if r.get("image"):
            data = (crops / r["image"]).read_bytes()
            entry["crop"] = {"path": r["image"], "sha256": hashlib.sha256(data).hexdigest()}
        out.append(entry)
    return out


def read_crop(entry, crops):
    """The registered crop's bytes, refused when they changed since registration."""
    data = (Path(crops) / entry["crop"]["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["crop"]["sha256"]:
        raise OldTestError(f"{entry['crop']['path']}: the file changed since registration")
    return data


def _key_parts(key):
    """A desk key -> (doc, page id or page, line) in any of its forms."""
    if "/" in key:
        card, rest = key.split("/", 1)
        parts = rest.split("/")
        return ("new", parts[0], parts[1], parts[2]) if len(parts) == 3 else None
    m = STEM.search(key)
    return ("stem", m.group("doc"), m.group("page"), m.group("n")) if m else None


def line_of_key(key, entries):
    """The label of the test line a desk key names: the new form (card/doc/page id/line) or an old stem with or
    without a card prefix; None when no entry is named."""
    parts = _key_parts(key)
    if parts is None:
        return None
    form, doc, page, line = parts
    for e in entries:
        if form == "new" and e["doc"] == doc and e["page_id"] == page and e["label"].rsplit("/", 1)[1] == line:
            return e["label"]
        if form == "stem":
            m = STEM.search(e["stem"])
            if m and m.group("doc") == doc and m.group("page") == page and int(m.group("n")) == int(line):
                return e["label"]
    return None


def _shifted(a, dx, dy):
    """The picture moved by (dx, dy), the edge repeated."""
    import numpy as np

    out = np.roll(a, (dy, dx), axis=(0, 1))
    if dy > 0:
        out[:dy] = out[dy:dy + 1]
    elif dy < 0:
        out[dy:] = out[dy - 1:dy]
    if dx > 0:
        out[:, :dx] = out[:, dx:dx + 1]
    elif dx < 0:
        out[:, dx:] = out[:, dx - 1:dx]
    return out


def compare(new_png, old_png):
    """Two pictures of one line: the sizes, the max and mean absolute grey difference (the new picture resized to the
    old one's size), the shift check (the difference must not fall when the new picture is shifted by SHIFT_PX in x or
    y), the threshold as numbers with its reason, and whether they are the same crop within it."""
    import numpy as np
    from PIL import Image

    new, old = Image.open(io.BytesIO(new_png)).convert("L"), Image.open(io.BytesIO(old_png)).convert("L")
    size_ok = abs(new.width - old.width) <= SIZE_TOLERANCE_PX and abs(new.height - old.height) <= SIZE_TOLERANCE_PX
    a = np.asarray(new.resize(old.size, Image.BILINEAR), dtype=np.float64)
    b = np.asarray(old, dtype=np.float64)
    diff = np.abs(a - b)
    mean_abs, max_abs = round(float(diff.mean()), 3), round(float(diff.max()), 3)
    shifts = {f"{dx},{dy}": round(float(np.abs(_shifted(a, dx, dy) - b).mean()), 3)
              for dx, dy in ((SHIFT_PX, 0), (-SHIFT_PX, 0), (0, SHIFT_PX), (0, -SHIFT_PX))}
    shift_check = "passes" if min(shifts.values()) >= mean_abs else "fails: the difference falls when shifted"
    return {"new_size": list(new.size), "old_size": list(old.size), "max_abs": max_abs, "mean_abs": mean_abs,
            "shifted_mean_abs": shifts, "shift_check": shift_check,
            "tolerance": {"size_px": SIZE_TOLERANCE_PX, "mean_abs": MEAN_TOLERANCE, "shift_px": SHIFT_PX,
                          "reason": THRESHOLD_REASON},
            "within": bool(size_ok and mean_abs <= MEAN_TOLERANCE and shift_check == "passes")}


def text_for(entry, owner_last):
    """-> (text, source): the old test's text when it equals the owner's last ledger save, else only with a source."""
    if entry["text"] == owner_last:
        return entry["text"], "the owner's last ledger save"
    if entry.get("text_source"):
        return entry["text"], entry["text_source"]
    raise OldTestError(f"{entry['label']}: the old test's text differs from the owner's last save without a named "
                       "source")


def acceptance(rows, entries):
    """Every old-test line against the new test's rows: present, the same text, the same picture (frozen: by hash;
    owner fix: within the comparison's tolerance). -> {"passed", "lines", "summary"}."""
    by_label = {r["label"]: r for r in rows}
    lines, passed = [], True
    summary = {}
    for e in entries:
        key = e["set"] or e["state"]
        summary[key] = summary.get(key, 0) + 1
        r = by_label.get(e["label"])
        if e["set"] is None:
            state = "excluded line came out as scored" if r is not None else e["state"]
            passed &= r is None
            lines.append({"label": e["label"], "state": state, "reason": e.get("reason")})
            continue
        if r is None:
            passed = False
            lines.append({"label": e["label"], "state": "missing from the new test"})
            continue
        text = "same" if r["text"] == e["text"] else "differs"
        if e["cut_source"] == "frozen":
            picture = "same" if r.get("picture_sha256") == e["crop"]["sha256"] else "differs"
        else:
            picture = "within tolerance" if r.get("compare", {}).get("within") else "differs"
        ok = text == "same" and picture != "differs" and r["set"] == e["set"]
        passed &= ok
        lines.append({"label": e["label"], "state": "matches" if ok else "differs", "text": text, "picture": picture,
                      "cut_source": e["cut_source"]})
    return {"passed": bool(passed), "lines": lines, "summary": summary}
