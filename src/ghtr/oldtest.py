"""The old test carried into the new project (spec test-sets; agreed with the research session, 2026-12-01).

The old test's rows and left-out lines enter as a registered input: per line its label, set or state, text, where its
cut comes from ("owner fix": the owner's corners in the ledger; "frozen": the picture the old test used, which cannot be
re-cut) and its crop file by sha256. A crop is read only through `read_crop`, which refuses bytes that changed since
registration. A line the page's layout lacks gets a stable label of its own (o<n>). Every desk key form names the same
test line. Owner-fix pictures are compared with the old crops by `compare`, whose measure and tolerance are recorded.

The input is one folder: entries.json (the source and the entries) and crops/ (the crop files the entries name). In the
catalogue (`add_lines`) an entry naming a layout line is attached to it; an entry on a page without a layout becomes a
line of its own, cut by the owner's fix in the ledger or frozen as the old test's picture.
"""
import hashlib
import io
import json
import re
from pathlib import Path

FROZEN_NOTE = "no cut on the page; picture as frozen in the old test"
SETS = {"main": "headline", "oldstyle": "old-style", "foreign": "foreign"}
SIZE_TOLERANCE_PX = 1          # sizes equal within this many pixels
MEAN_TOLERANCE = 6.0           # mean absolute grey difference (0-255) at most this
SHIFT_PX = 2                   # the difference must not fall when the new picture is shifted this far in x or y
THRESHOLD_REASON = ("set by the research session 2026-12-01, observed on 123 owner-fix lines of the old test: sizes "
                    "identical, mean 0.81-4.10; the residual is the two resamplers and the old JPEG")
INPUT = "old_test"                 # the registered input's folder name
ENTRIES = "entries.json"
CROPS = "crops"
FROZEN_CUT = "frozen"              # the current cut of a line whose picture is the old test's crop
FROZEN_VIEW = "plain (frozen; no taller picture exists)"
NO_OWNER_TEXT = "no owner text in the ledger"     # a frozen line's state (and reason) without an owner text
NO_TEXT = "no text (owner)"                       # the acceptance's count of lines the owner flagged "no text"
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


def write_input(folder, entries, source):
    """The input's file: <folder>/entries.json with where the entries come from and the entries (crops beside it, in
    crops/)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"source": source, "entries": entries}, ensure_ascii=False, indent=1, sort_keys=True)
    (folder / ENTRIES).write_text(text + "\n", encoding="utf-8")
    return folder / ENTRIES


def read_input(cfg):
    """(entries, crops folder) of the registered old-test input, or ([], None) when it is not registered."""
    if INPUT not in cfg.inputs:
        return [], None
    from .roots import check_input

    folder = check_input(cfg, INPUT, "read")
    data = json.loads((folder / ENTRIES).read_text(encoding="utf-8"))
    return data["entries"], folder / CROPS


def _jsonl(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def _sha256(data):
    return hashlib.sha256(data).hexdigest()


def _maps(cfg):
    """(line map, page map) from the registered inputs: the import input's line_map (through its hash-checked
    manifest when it has one) and the page map."""
    from .catalogue import load_page_map
    from .roots import check_input

    folder = check_input(cfg, "import", "read")
    if (folder / "import.toml").is_file():
        from .importing import inputs

        path = inputs(cfg)["line_map"]
    else:
        path = folder / "line_map.json"
    page_map = load_page_map(cfg)
    if page_map is None:
        raise OldTestError("page_map: not registered; the old test's page ids cannot be named")
    return json.loads(path.read_text(encoding="utf-8")), page_map


def _apply_text_sources(entries, sources):
    """A named text source on the stems it names only; a stem the old test does not hold is refused."""
    by_stem = {e["stem"]: e for e in entries}
    for stem in sorted(sources):
        if stem not in by_stem:
            raise OldTestError(f"names a line that is not in the old test: {stem}")
        by_stem[stem]["text_source"] = sources[stem]


def _copy_crops(entries, crops_root, folder):
    """Each crop copied unchanged into <folder>/crops/<sha256><its extension>, the copy's sha256 checked; the entry
    names the copy and keeps the old path in "from". -> how many files were copied."""
    copied = {}
    (folder / CROPS).mkdir(parents=True, exist_ok=True)
    for e in entries:
        if not e.get("crop"):
            continue
        old = e["crop"]["path"]
        data = (Path(crops_root) / old).read_bytes()
        sha = _sha256(data)
        if sha != e["crop"]["sha256"]:
            raise OldTestError(f"{old}: the file changed while it was imported")
        name = f"{CROPS}/{sha}{Path(old).suffix}"
        if name not in copied:
            (folder / name).write_bytes(data)
            if _sha256((folder / name).read_bytes()) != sha:
                raise OldTestError(f"{name}: the copy differs from {old}")
            copied[name] = old
        e["crop"] = {"path": name, "sha256": sha, "from": old}
    return len(copied)


def import_old_test(cfg, name, rows_path, left_path, crops_root, text_sources_path=None):
    """The old test's rows and left-out lines -> the old-test input, written once: each stem named through the line
    and page maps, a named text source on its stems, every crop copied into the input by its sha256 (bytes unchanged,
    the old path kept), entries.json with where it all came from. Every check runs before anything is written.
    -> a summary {"entries", "by_set", "by_state", "crops"}."""
    from .roots import check_input

    folder = check_input(cfg, INPUT, "read")
    if (folder / ENTRIES).exists():
        raise OldTestError(f"{INPUT}/{ENTRIES} exists; the old-test input is written once")
    line_map, page_map = _maps(cfg)
    rows, left = _jsonl(rows_path), _jsonl(left_path)
    entries = build_input(rows, crops_root, line_map, page_map, left=left)
    source = {"name": name, "rows_sha256": _sha256(Path(rows_path).read_bytes()),
              "left_sha256": _sha256(Path(left_path).read_bytes()), "crops_root": str(crops_root)}
    if text_sources_path:
        _apply_text_sources(entries, json.loads(Path(text_sources_path).read_text(encoding="utf-8")))
        source["text_sources_sha256"] = _sha256(Path(text_sources_path).read_bytes())
    copied = _copy_crops(entries, crops_root, folder)
    write_input(folder, entries, source)
    by_set, by_state = {}, {}
    for e in entries:
        if e["set"]:
            by_set[e["set"]] = by_set.get(e["set"], 0) + 1
        else:
            by_state[e["state"]] = by_state.get(e["state"], 0) + 1
    return {"entries": len(entries), "by_set": by_set, "by_state": by_state, "crops": copied}


def read_crop(entry, crops):
    """The registered crop's bytes, refused when they changed since registration. An imported crop (one that keeps
    its old path in "from") is named inside the input folder, the parent of `crops`; any other, inside `crops`."""
    root = Path(crops).parent if "from" in entry["crop"] else Path(crops)
    data = (root / entry["crop"]["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["crop"]["sha256"]:
        raise OldTestError(f"{entry['crop']['path']}: the file changed since registration")
    return data


def _key_parts(key):
    """A desk key -> (form, doc, page id or page name's last part, line) in any of its forms."""
    if "/" in key:
        card, rest = key.split("/", 1)
        parts = rest.split("/")
        return ("new", parts[0], parts[1], parts[2]) if len(parts) == 3 else None
    m = STEM.search(key)
    return ("stem", m.group("doc"), m.group("page"), m.group("n")) if m else None


def _names_page(entry, doc, page):
    """A key's page part names the entry's page: its old page id, or its name (doc/page without the suffix)."""
    return entry["page_id"] == page or entry["page"].rsplit(".", 1)[0] == f"{doc}/{page}"


def line_of_key(key, entries):
    """The label of the test line a desk key names: the new form (card/doc/page id or page/line) or an old stem with
    or without a card prefix; None when no entry is named."""
    parts = _key_parts(key)
    if parts is None:
        return None
    form, doc, page, line = parts
    for e in entries:
        if form == "new" and e["doc"] == doc and _names_page(e, doc, page) and e["label"].rsplit("/", 1)[1] == line:
            return e["label"]
        if form == "stem":
            m = STEM.search(e["stem"])
            if m and m.group("doc") == doc and m.group("page") == page and int(m.group("n")) == int(line):
                return e["label"]
    return None


# --- In the catalogue ------------------------------------------------------------------------------------------------

def _new_line(entry, page_hash, role):
    """A catalogue line for an entry on a page without a layout: its place is the old box (or its label); a frozen
    entry's one cut is the old test's picture, an owner fix's cut comes from the ledger."""
    from .cuts import cut_id

    name = entry["label"].rsplit("/", 1)[1]
    line_id = f"{page_hash}:{cut_id(entry['box']) if entry.get('box') else entry['label']}"
    line = {"id": line_id, "page": page_hash, "page_names": [entry["page"]], "doc": entry["doc"], "line": name,
            "label": entry["label"], "role": role, "cuts": [], "current_cut": None, "band": None, "saves": [],
            "texts": [], "text": None, "starting_text": None, "unmatched": False, "machine": [], "kind": None,
            "kind_rule": None, "old_test": entry, "from_old_test": True}
    if entry["cut_source"] == "frozen":
        line["cuts"] = [{"cut": FROZEN_CUT, "outline": None, "from": None, "by": "the old test", "cutter": None}]
        line.update({"current_cut": FROZEN_CUT, "frozen_crop": entry["crop"], "pictures": None,
                     "empty_candidate": None, "old_cutter": False, "cutter": None, "turned": 0})
    return line


def _refusal(entry, pages_by_name, role):
    """Why an entry cannot be placed, or None."""
    from .split import TEST_ROLES

    if role not in TEST_ROLES:
        return f"its document is {role} by the split, not a test"
    if entry["page"] not in pages_by_name:
        return "its page is not among the pages"
    if entry["cut_source"] == "frozen" and not entry.get("crop"):
        return "a frozen line without its crop"
    return None


def add_lines(entries, pages, layout_names, lines, by_key, split):
    """The old test's lines in the catalogue. An entry whose label names a layout line is attached to it; an entry on a
    page with a layout that names no layout line stops the build by name; an entry on a page without a layout becomes a
    line of its own; an entry that cannot be placed is refused by name. -> the build record's part."""
    from .stops import BuildStopped, CatalogueError

    pages_by_name = {name: h for h, page in pages.items() for name in page["names"]}
    record = {"entries": len(entries), "placed": 0, "refused": [], "attached_to_layout_lines": []}
    for entry in entries:
        label, role = entry["label"], split.role(entry["doc"])
        why = _refusal(entry, pages_by_name, role)
        if why is not None:
            record["refused"].append({"label": label, "why": why})
            continue
        if label in by_key:
            lines[by_key[label]]["old_test"] = entry
            record["attached_to_layout_lines"].append(label)
        elif entry["page"] in layout_names:
            raise CatalogueError(f"old-test line on a page with a layout: no line matches {label}")
        else:
            line = _new_line(entry, pages_by_name[entry["page"]], role)
            if line["id"] in lines:
                raise BuildStopped(f"{label}: its place is already the line {lines[line['id']]['label']}")
            lines[line["id"]] = line
            by_key[label] = line["id"]
        record["placed"] += 1
    return record


def check_frozen_fixes(lines):
    """An owner's cut fix on a frozen line is a conflict that stops the build by name: the old test read a picture
    that was fixed, and no cut on the page reproduces it."""
    from .stops import CatalogueError

    for line in sorted(lines.values(), key=lambda x: x["label"]):
        if line.get("from_old_test") and line["old_test"]["cut_source"] == "frozen" and \
                any(s["kind"] == "cut fix" for s in line["saves"]):
            raise CatalogueError(f"{line['label']}: cut fix on a frozen line: the old test read a fixed picture")


def settle_line(line):
    """After the texts, for a line the old test made: an owner fix needs its cut in the ledger. A line's text is the
    owner's ledger text or a text with a named source (`text_for`); a frozen line with neither has no text and is
    marked NO_OWNER_TEXT (its state, never scored)."""
    from .stops import BuildStopped

    if not line.get("from_old_test"):
        return
    if line["current_cut"] is None:
        raise BuildStopped(f"{line['label']}: an old-test owner fix with no cut fix in the ledger")
    entry = line["old_test"]
    if line["texts"] or line["starting_text"] is not None or entry["set"] is None:
        return
    try:
        line["text"], line["text_source"] = text_for(entry, None)
    except OldTestError:
        line["no_owner_text"] = frozen(line)


def frozen(line):
    return line["current_cut"] == FROZEN_CUT


def current_picture(line, pages, crops):
    """The plain picture of a catalogue line's current cut: the crop of the page by its outline, or for a frozen line
    the old test's registered crop."""
    from .cuts import crop

    if frozen(line):
        return read_crop(line["old_test"], crops)
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == line["current_cut"])
    return crop((pages / line["page_names"][0]).read_bytes(), outline)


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


EXCLUDED = "excluded by the owner"
SCORED_BY_MISTAKE = "excluded line came out as scored"


def _kept_out(label, excluded, no_text, no_owner_text):
    """(summary key, state, reason) of a line the owner kept out of the score or that has no owner text, or None."""
    if label in excluded:
        return EXCLUDED, EXCLUDED, excluded[label]
    if label in no_text:
        return NO_TEXT, NO_TEXT, no_text[label]
    if label in no_owner_text:
        return NO_OWNER_TEXT, NO_OWNER_TEXT, NO_OWNER_TEXT
    return None


def acceptance(rows, entries, excluded=None, no_text=None, no_owner_text=()):
    """Every old-test line against the new test's rows: present, the same text, the same picture (frozen: by hash;
    owner fix: within the comparison's tolerance). Lines the owner excluded (`excluded`, flag "exclude") or marked
    without text (`no_text`, flag "no text"), each label -> reason, are counted apart and must not be scored; a line
    with no owner text in the ledger (`no_owner_text`, labels) is reported as such and fails the acceptance.
    -> {"passed", "lines", "summary", "headline"}; the headline counts its lines with and without the frozen ones."""
    excluded, no_text, no_owner_text = excluded or {}, no_text or {}, set(no_owner_text)
    by_label = {r["label"]: r for r in rows}
    lines, passed = [], True
    summary, headline = {}, {"lines": 0, "without_frozen": 0}
    for e in entries:
        kept = _kept_out(e["label"], excluded, no_text, no_owner_text)
        key = kept[0] if kept else (e["set"] or e["state"])
        summary[key] = summary.get(key, 0) + 1
        r = by_label.get(e["label"])
        if e["set"] == "headline" and not (kept and kept[0] in (EXCLUDED, NO_TEXT)):
            headline["lines"] += 1
            headline["without_frozen"] += e["cut_source"] != "frozen"
        if kept or e["set"] is None:
            state, reason = (kept[1], kept[2]) if kept else (e["state"], e.get("reason"))
            state = SCORED_BY_MISTAKE if r is not None else state
            passed &= r is None and not (kept and kept[0] == NO_OWNER_TEXT)
            lines.append({"label": e["label"], "state": state, "reason": reason})
            continue
        if r is None:
            passed = False
            lines.append({"label": e["label"], "state": "missing from the new test"})
            continue
        text = "same" if r["text"] == e["text"] else "differs"
        if e["cut_source"] == "frozen":
            picture = "same" if r.get("picture_sha256") == e["crop"]["sha256"] else "differs"
        else:
            picture = "within tolerance" if (r.get("compare") or {}).get("within") else "differs"
        ok = text == "same" and picture != "differs" and r["set"] == e["set"]
        passed &= ok
        lines.append({"label": e["label"], "state": "matches" if ok else "differs", "text": text, "picture": picture,
                      "cut_source": e["cut_source"]})
    return {"passed": bool(passed), "lines": lines, "summary": summary, "headline": headline}
