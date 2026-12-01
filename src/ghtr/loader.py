"""The trainer's loader (spec training-set): the only code that reads a training set's rows, for the trainer, the
training-set check and the start receipt alike. It reads the manifest, never the folder's file list, and opens a picture
only when a row is used."""
import json
from pathlib import Path

from PIL import Image

MANIFESTS = {"train": "rows.jsonl", "validation": "validation.jsonl", "synthetic": "synthetic.jsonl",
             "synthetic_validation": "synthetic_validation.jsonl"}


def read_manifest(folder, part):
    """The distinct rows of a part ("train", "validation", "synthetic", "synthetic_validation"), without pictures."""
    text = (Path(folder) / MANIFESTS[part]).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line]


def read_pass(folder):
    """One pass over the training rows exactly as the trainer reads it: each row `weight` times, a whole number; the
    real rows, then the synthetic ones."""
    for row in read_manifest(folder, "train") + read_manifest(folder, "synthetic"):
        if not isinstance(row["weight"], int) or isinstance(row["weight"], bool) or row["weight"] < 1:
            raise ValueError(f"{row['label']}: weight {row['weight']!r} is not a whole number of reads")
        for _ in range(row["weight"]):
            yield row


def open_picture(folder, row):
    """A row's picture, opened when the row is used."""
    with Image.open(Path(folder) / row["picture"]) as image:
        return _as_row_picture(image, row)


def picture_of_bytes(data, row):
    """A row's picture from bytes made at read time, opened as `open_picture` opens a stored one."""
    import io

    with Image.open(io.BytesIO(data)) as image:
        return _as_row_picture(image, row)


def _as_row_picture(image, row):
    picture = image.copy()
    if row.get("view"):                    # a row read in its own view (carried synthetic rows: "T")
        picture.info["ghtr_view"] = row["view"]
    return picture
