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
