"""Layouts derived from the cutter's own page outputs (spec cuts-and-views: The cutter is applied, not trained here).

A cutter page output (format page_v1) lists each line with its id, its kind and its extent (four corners). Its layout
keeps every line's outline and kind, names the cutter version that made them and the source file with its sha256. Which
kind removes a line is not decided here: a kind without a decided rule keeps its lines.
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
