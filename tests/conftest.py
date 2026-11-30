"""Shared test helpers: the synthetic sample and a configuration file that points at a copy of it.

The sample lives in tests/fixtures/sample (synthetic pictures with their render records, hand-written desk
exports). Tests never use it in place: `sample_setup` copies it into a temporary data root and writes a configuration file
naming that data root, an output root and a model root, all under the test's temporary folder.
"""
import hashlib
import json
import math
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "tests" / "fixtures" / "sample"
SAMPLE_RECORDS = ROOT / "tests" / "fixtures" / "sample_records"

# The input registry the sample is used with: folder (relative to the data root) -> allowed uses.
SAMPLE_INPUTS = {
    "desk_export": ["read", "list"],
    "desk_stamp": ["read", "list"],
    "pages": ["read", "list"],
    "layout": ["read", "list"],
    "lines": ["train", "test", "read", "list"],
}


ROOT_NAMES = ("data_root", "output_root", "model_root", "records_root")


def write_config(path, roots, inputs):
    """roots: {root name: folder} (any subset, so a test can leave one out); inputs: {folder: [uses]}."""
    q = lambda v: json.dumps(str(v), ensure_ascii=False)   # noqa: E731  (a JSON string is a TOML basic string)
    rows = [f"{name} = {q(folder)}" for name, folder in roots.items()] + ["", "[inputs]"]
    rows += [f"{q(folder)} = {json.dumps(uses)}" for folder, uses in inputs.items()]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def sample_setup(tmp_path):
    """-> dict(config=, roots=, and each root by name), with the sample copied into the data root and the sample records
    (split, decisions) into the records root."""
    data_root = tmp_path / "data"
    shutil.copytree(SAMPLE, data_root)
    output_root = tmp_path / "out"
    model_root = tmp_path / "models"
    records_root = tmp_path / "records"
    shutil.copytree(SAMPLE_RECORDS, records_root)
    for folder in (output_root, model_root):
        folder.mkdir()
    roots = {"data_root": data_root, "output_root": output_root, "model_root": model_root, "records_root": records_root}
    config = write_config(tmp_path / "ghtr.toml", roots, SAMPLE_INPUTS)
    return {"config": config, "roots": roots, **roots}


def cut_id(outline):
    """A cut's identity, the spec's formula written here independently of the package: the four corners (a box
    [x0, y0, x1, y1] is the special case [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]), each rounded to the nearest whole
    pixel (halves up), put in clockwise order on the picture (y grows downwards) starting from the corner with the
    smallest x + y (then the smallest y); "k" + 12 hex digits of the sha256 of that list as compact JSON."""
    if len(outline) == 4 and all(isinstance(v, (int, float)) for v in outline):
        x0, y0, x1, y1 = outline
        outline = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    pts = [[math.floor(x + 0.5), math.floor(y + 0.5)] for x, y in outline]
    area = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))
    if area < 0:
        pts = pts[::-1]
    start = min(range(4), key=lambda i: (pts[i][0] + pts[i][1], pts[i][1]))
    pts = pts[start:] + pts[:start]
    return "k" + hashlib.sha256(json.dumps(pts, separators=(",", ":")).encode()).hexdigest()[:12]


def layout_box(line):
    """The sample layout's box of line "lNN" (the same on every sample page)."""
    i = int(line[1:]) - 1
    return [20, 20 + 60 * i, 620, 70 + 60 * i]


L02_FIX = [10, 40, 610, 92]           # export_1's cut fix of docA/p1/l02
L05_FIX = [20, 262, 620, 316]         # export_3's cut fix of docA/p1/l05
