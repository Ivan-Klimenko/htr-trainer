"""Real rows and their exclusions (spec training-set, labels): a line with the owner's text on its current cut
("confirmed") or only on an earlier cut ("unconfirmed", with that cut's picture); flags, document tags, the never-train
list and the language rule; the checks every row passes (Georgian only, NFC, no near-copy of a kept-out page)."""
import hashlib
import tomllib
import unicodedata
from pathlib import Path

from . import script
from .cuts import crop
from .pages import NEAR_COPY_BITS, dhash, distance
from .split import check_source
from .texts import FLAGS, flags
from .trainset_base import TrainSetError

KEPT_OUT = ("test", "test candidate", "development", "validation", "teacher test")


NO_TEXT = "no owner text (machine labels come with the labels link)"


def load_never_train(path, decisions_dir, ledger_count):
    """The old never-train list (records file): document -> reason; each row needs its source."""
    if not Path(path).is_file():
        return {}
    with Path(path).open("rb") as f:
        documents = tomllib.load(f).get("documents", {})
    for doc, row in documents.items():
        check_source(doc, row.get("source"), decisions_dir, ledger_count)
    return {doc: row["reason"] for doc, row in documents.items()}


def check_near_copies(catalogue, pages_dir):
    """No page of a training document looks like a page of a document kept out of training."""
    kept, training = [], []
    for page in catalogue.pages.values():
        role = catalogue.record["split"].get(page["doc"], {}).get("role", "training")
        name = page["names"][0]
        (training if role == "training" else kept).append((name, role, dhash((pages_dir / name).read_bytes())))
    for name, _, bits in training:
        for other, role, other_bits in kept:
            if role in KEPT_OUT and distance(bits, other_bits) <= NEAR_COPY_BITS:
                raise TrainSetError(f"{name} looks like {other} (a {role} page)")


def check_language(rows):
    """A main training set holds Georgian lines only (and lines of no letters)."""
    foreign = {}
    for row in rows:
        if row["script"] not in ("Georgian", "none"):
            foreign.setdefault(row["script"], []).append(row["label"])
    for name, labels in sorted(foreign.items()):
        raise TrainSetError(f"rows of script {name}: {len(labels)} ({', '.join(sorted(labels))})")


def check_labels(rows):
    for row in rows:
        if unicodedata.normalize("NFC", row["text"]) != row["text"]:
            raise TrainSetError(f"{row['label']}: the label is not NFC")


def mask_of(text):
    """The spans of ⁇ (doubt), merged when adjacent: masked in the loss, never guessed."""
    spans = []
    for i, ch in enumerate(text):
        if ch == "⁇":
            if spans and spans[-1][1] == i:
                spans[-1][1] = i + 1
            else:
                spans.append([i, i + 1])
    return spans


def owner_text_on(line, cut):
    on_cut = [e for e in line["texts"] if e["cut"] == cut]
    return on_cut[-1]["text"] if on_cut else None


def flag_exclusion(line, tags):
    """The reason a line is left out whatever its label (a flag or the document's tag), or None."""
    for value, row in FLAGS.items():
        if value in flags(line) and row["state"] == "excluded":
            return f"flag '{value}'"
    tag = tags.get(line["doc"])
    if tag and tag["script"] != "Georgian":
        return f"document tagged {tag['script']} ({tag['source']})"
    return None


def exclusion(line, tags):
    """The reason a training or validation line is left out, or None."""
    why = flag_exclusion(line, tags)
    if why:
        return why
    if line["text"] is None and line["starting_text"] is None:
        return NO_TEXT
    text = line["text"] if line["text"] is not None else line["starting_text"]["text"]
    if script.script_of(text) not in ("Georgian", "none"):
        return f"main model is Georgian only: {script.script_of(text)}"
    return None


def make_row(line, weights, pages_dir):
    if line["text"] is not None:
        text, cut, weight_name = line["text"], line["current_cut"], "confirmed"
    else:
        text, cut, weight_name = line["starting_text"]["text"], line["starting_text"]["cut"], "unconfirmed"
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == cut)
    picture = crop((pages_dir / line["page_names"][0]).read_bytes(), outline)
    row = {"id": line["id"], "label": line["label"], "doc": line["doc"], "text": text, "cut": cut,
           "page": line["page_names"][0], "outline": outline,
           "picture": f"pictures/{line['id'].replace(':', '_')}.png",
           "picture_sha256": hashlib.sha256(picture).hexdigest(), "label_source": "owner",
           "weight": weights[weight_name], "weight_name": weight_name, "mask": mask_of(text),
           "script": script.script_of(text)}
    return row, picture
