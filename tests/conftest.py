"""Shared test helpers: the synthetic sample and a configuration file that points at a copy of it.

The sample lives in tests/fixtures/sample (synthetic pictures with their render records, hand-written desk
exports). Tests never use it in place: `sample_setup` copies it into a temporary data root and writes a configuration file
naming that data root, an output root and a model root, all under the test's temporary folder.
"""
import json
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
