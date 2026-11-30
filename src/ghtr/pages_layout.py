"""Pages and their layouts (spec catalogue, cuts-and-views): a page is the sha256 of its picture, under every name it
is stored as; a layout gives its lines' outlines, the cutter version that made them and, optionally, their bands. A page stored under two names is one page."""
import hashlib
import json

from .roots import check_input
from .stops import BuildStopped


def read_pages(cfg, split):
    """page hash -> {"doc", "names"}; the same picture in documents of different roles stops the build."""
    folder = check_input(cfg, "pages", "read")
    pages = {}
    for path in sorted(folder.rglob("*.png")):
        name = path.relative_to(folder).as_posix()
        page = pages.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), {"names": []})
        page["names"].append(name)
    for page in pages.values():
        docs = sorted({n.split("/")[0] for n in page["names"]}, key=lambda d: (split.role(d) == "training", d))
        if len({split.role(d) for d in docs}) > 1:
            names = sorted(page["names"], key=lambda n: (split.role(n.split("/")[0]) == "training", n))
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
            path = folder / (name.removesuffix(".png") + ".json")
            if path.is_file():
                data = json.loads(path.read_text(encoding="utf-8"))
                if not data.get("cutter"):
                    raise BuildStopped(f"{name.removesuffix('.png')}.json names no cutter version")
                found[name] = {"cutter": data["cutter"], "lines": data["lines"], "bands": data.get("bands", {})}
        names = sorted(found)
        for name in names[1:]:
            if found[name] != found[names[0]]:
                raise BuildStopped(f"{names[0]} and {name} have different layouts")
        if names:
            out[page_hash] = found[names[0]]
        else:
            without.append(page["names"][0])
    return out, sorted(without)


def page_reader(cfg):
    """line -> the bytes of its page, each page read once."""
    folder, cache = check_input(cfg, "pages", "read"), {}

    def page_bytes(line):
        if line["page"] not in cache:
            cache[line["page"]] = (folder / line["page_names"][0]).read_bytes()
        return cache[line["page"]]
    return page_bytes
