"""Pages and their layouts (spec catalogue, cuts-and-views): a page is the sha256 of its picture, under every name it
is stored as; a layout gives its lines' outlines, the cutter version that made them and, optionally, their bands. A page stored under two names is one page."""
import hashlib
import json
import os
from pathlib import Path

from .roots import check_input
from .stops import BuildStopped

MANIFEST = "manifest.jsonl"     # real pages stay where they lie: the pages input lists them (doc, name, path, size, time, sha256)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def picture_format(path):
    from PIL import Image

    with Image.open(path) as image:
        return image.format


def register_pages(cfg, entries, add=False):
    """Hash each page where it lies and write the pages manifest (written once per input folder), or with add=True
    append new pages to it (a listed page is never changed); -> the rows written. The same picture under two names is
    refused unless the second names the first as its exact copy (copy_of)."""
    folder = check_input(cfg, "pages", "read")
    listed = (manifest_rows(cfg) or {}) if add else {}
    if add and not listed:
        raise BuildStopped("there is no pages manifest to add to")
    rows, by_hash = [], {r["sha256"]: r for r in sorted(listed.values(), key=lambda r: r["name"])}
    for entry in entries:
        stat = os.stat(entry["path"])
        row = {"doc": entry["doc"], "name": entry["name"], "path": str(entry["path"]), "bytes": stat.st_size,
               "mtime_ns": stat.st_mtime_ns, "sha256": _sha256(entry["path"]), "format": picture_format(entry["path"])}
        if entry["name"] in listed:
            raise BuildStopped(f"{entry['name']} is already in the pages manifest; a listed page is never changed")
        if entry.get("copy_of"):
            row["copy_of"] = entry["copy_of"]
        first = by_hash.get(row["sha256"])
        if first and row.get("copy_of") != first["name"]:
            raise BuildStopped(f"{first['name']} and {row['name']} hold the same picture; list one as an exact copy of "
                               "the other")
        by_hash.setdefault(row["sha256"], row)
        rows.append(row)
    rows.sort(key=lambda r: r["name"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / MANIFEST
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    if add:
        with path.open("a", encoding="utf-8") as f:
            f.write(text)
        return rows
    if path.exists():
        raise BuildStopped(f"{path} exists; a pages manifest is written once (add pages with --add)")
    path.write_text(text, encoding="utf-8")
    return rows


def manifest_rows(cfg):
    """The pages manifest's rows by name, or None for a folder of pictures (the packaged sample)."""
    path = check_input(cfg, "pages", "read") / MANIFEST
    if not path.is_file():
        return None
    return {r["name"]: r for r in (json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x)}


def check_unchanged(row):
    try:
        stat = os.stat(row["path"])
    except FileNotFoundError:
        raise BuildStopped(f"{row['name']}: its picture is gone from {row['path']}") from None
    if (stat.st_size, stat.st_mtime_ns) != (row["bytes"], row["mtime_ns"]):
        raise BuildStopped(f"{row['name']}: changed since it was hashed")


class _ListedPage:
    """A page listed in the manifest: its bytes, read where it lies and checked against its sha256."""

    def __init__(self, row):
        self.row = row

    def read_bytes(self):
        check_unchanged(self.row)
        data = Path(self.row["path"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != self.row["sha256"]:
            raise BuildStopped(f"{self.row['name']}: its bytes are not the hashed picture")
        return data


class PageStore:
    """The one door to page pictures: `store / name` gives something with read_bytes(), from the manifest when the pages
    input has one, else from the folder itself."""

    def __init__(self, cfg):
        self.folder, self.rows = check_input(cfg, "pages", "read"), manifest_rows(cfg)

    def __truediv__(self, name):
        if self.rows is None:
            return self.folder / name
        if name not in self.rows:
            raise BuildStopped(f"{name}: not in the pages manifest")
        return _ListedPage(self.rows[name])


PICTURE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp")


def page_names(cfg):
    """Every registered page's name: the pages manifest's names, or for a folder of pictures (the packaged sample) the
    picture files in it."""
    listed = manifest_rows(cfg)
    if listed is not None:
        return sorted(listed)
    folder = check_input(cfg, "pages", "read")
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.suffix.lower() in PICTURE_SUFFIXES)


def page_store(cfg):
    return PageStore(cfg)


def read_pages(cfg, split, aliases=None):
    """page hash -> {"doc", "names"}; the same picture in documents of different roles stops the build. A page's
    document is its folder, or the folder's alias (a title-named folder keyed by its number)."""
    from .split import document_of

    aliases = aliases or {}
    folder = check_input(cfg, "pages", "read")
    pages = {}
    listed = manifest_rows(cfg)
    if listed is not None:
        for name, row in sorted(listed.items()):
            check_unchanged(row)
            pages.setdefault(row["sha256"], {"names": []})["names"].append(name)
    for path in (sorted(folder.rglob("*.png")) if listed is None else []):
        name = path.relative_to(folder).as_posix()
        page = pages.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), {"names": []})
        page["names"].append(name)
    for page in pages.values():
        docs = sorted({document_of(n, aliases) for n in page["names"]}, key=lambda d: (split.role(d) == "training", d))
        if len({split.role(d) for d in docs}) > 1:
            names = sorted(page["names"], key=lambda n: (split.role(document_of(n, aliases)) == "training", n))
            raise BuildStopped(f"the same page is {' and '.join(names)}, in documents with different roles: "
                               f"{' and '.join(split.role(d) for d in docs)}")
        page["doc"] = docs[0]
    return pages

def read_layout(cfg, pages):
    """page hash -> {"cutter", "lines": {name: outline}, "bands": {name: [top, bottom]}} from the page's layout files
    (two names with different layouts stop the build; a layout must name its cutter version), and the pages without."""
    folder = check_input(cfg, "layout", "read")
    out, without = {}, []
    for page_hash, page in pages.items():
        found = {}
        for name in page["names"]:
            path = folder / Path(name).with_suffix(".json")
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                if not data.get("cutter"):
                    raise BuildStopped(f"{Path(name).with_suffix('.json')} names no cutter version")
                found[name] = {"cutter": data["cutter"], "lines": data["lines"], "bands": data.get("bands", {}),
                               "kinds": data.get("kinds", {})}
                if data.get("objects"):            # the cutter's object boxes (release 4), only where attached
                    found[name]["objects"] = data["objects"]
        names = sorted(found)
        for name in names[1:]:
            if found[name] != found[names[0]]:
                raise BuildStopped(f"{names[0]} and {name} have different layouts")
        if names:
            out[page_hash] = found[names[0]]
        else:
            without.append(page["names"][0])
    return out, sorted(without)


def layout_names(cfg, pages):
    """The page names that have a layout file of their own (an exact copy without one is a page name without a
    layout)."""
    folder = check_input(cfg, "layout", "read")
    return {name for page in pages.values() for name in page["names"]
            if (folder / Path(name).with_suffix(".json")).is_file()}


def page_reader(cfg):
    """line -> the bytes of its page, each page read once."""
    store, cache = PageStore(cfg), {}

    def page_bytes(line):
        if line["page"] not in cache:
            cache[line["page"]] = (store / line["page_names"][0]).read_bytes()
        return cache[line["page"]]
    return page_bytes


# --- The page map: old page ids -> page names ---------------------------------------------------------------------------

PAGE_MAP = "page_map.json"


def old_page_id(data):
    """The old catalogue's place key of a page: the first 16 hex digits of the md5 of its bytes."""
    return hashlib.md5(data).hexdigest()[:16]


def write_page_map(cfg):
    """page_map/page_map.json from the pages manifest: each original page read once through the page door (its bytes
    checked against the manifest), its old id -> its name; an exact copy folds to its original. Two pictures with one
    old id stop it, both named, and nothing is written. -> the summary."""
    rows = manifest_rows(cfg)
    if rows is None:
        raise BuildStopped("there is no pages manifest to map")
    store, out, by_id, copies = PageStore(cfg), {}, {}, 0
    for name, row in sorted(rows.items()):
        if row.get("copy_of"):
            copies += 1
            continue
        old = old_page_id((store / name).read_bytes())
        if old in by_id:
            raise BuildStopped(f"two pictures share the old page id {old}: {by_id[old]}, {name}")
        by_id[old] = name
        out[old] = name
    folder = check_input(cfg, "page_map", "read")
    path = folder / PAGE_MAP
    if path.exists():
        raise BuildStopped(f"{path.name} exists; a page map is written once")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {"pages": len(rows), "ids": len(out), "copies": copies, "map": out}
