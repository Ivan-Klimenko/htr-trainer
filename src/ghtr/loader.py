"""The trainer's loader (spec training-set): the only code that reads a training set's rows, for the trainer, the
training-set check and the start receipt alike. It reads the manifest, never the folder's file list."""
import json
from pathlib import Path

from PIL import Image

MANIFESTS = {"train": "rows.jsonl", "validation": "validation.jsonl"}


def read_rows(folder, part):
    """The distinct rows of a part ("train" or "validation"), each with its picture opened."""
    folder = Path(folder)
    rows = [json.loads(line) for line in (folder / MANIFESTS[part]).read_text(encoding="utf-8").splitlines() if line]
    for row in rows:
        with Image.open(folder / row["picture"]) as image:
            row["image"] = image.copy()
    return rows


def read_pass(folder):
    """One pass over the training rows exactly as the trainer reads it: each row `weight` times, a whole number."""
    for row in read_rows(folder, "train"):
        if not isinstance(row["weight"], int) or row["weight"] < 1:
            raise ValueError(f"{row['label']}: weight {row['weight']!r} is not a whole number of reads")
        for _ in range(row["weight"]):
            yield row
