"""Real rows and their exclusions (spec training-set, labels): a line with the owner's text on its current cut
("confirmed") or only on an earlier cut ("unconfirmed", with that cut's picture); flags, document tags, the never-train
list and the language rule; the checks every row passes (Georgian only, NFC, no near-copy of a kept-out page)."""
import hashlib
import tomllib
import unicodedata
from pathlib import Path

from . import script
from .cuts import PICTURE_KIND
from .names import picture_path
from .pictures import baseline_of, line_picture, row_ends
from .pages import NEAR_COPY_BITS, dhash, distance
from . import split as split_roles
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


NEAR_COPY_HELD = "looks like a kept-out page: for the owner's look"


def near_copy_pairs(pages, role_of, pages_dir):
    """Every (training page, kept-out page, its role, distance) the screen flags."""
    kept, training = [], []
    for page in pages:
        role = role_of(page["doc"])
        name = page["names"][0]
        (training if role in split_roles.TRAINING_ROLES else kept).append(
            (name, role, dhash((pages_dir / name).read_bytes())))
    return [{"training": name, "kept": other, "role": role, "distance": distance(bits, other_bits)}
            for name, _, bits in training for other, role, other_bits in kept
            if role in KEPT_OUT and distance(bits, other_bits) <= NEAR_COPY_BITS]


def check_near_copies(catalogue, pages_dir, listed=None):
    """No page of a training document looks like a page of a document kept out of training, unless the pair is on
    the registered hold-out list; -> the training pages held out by the list."""
    return set(near_copy_screen(catalogue, pages_dir, listed)[0])


def near_copy_screen(catalogue, pages_dir, listed=None, copies=frozenset()):
    """The screen, with the pages recorded as copies (by any of their names) carrying no role: a pair whose kept-out
    page is a copy is no pair. -> ({training page held out by the list: the kept-out page it looks like}, listed
    training pages the copies release)."""
    pairs = near_copy_pairs(catalogue.pages.values(),
                            lambda doc: catalogue.record["split"].get(doc, {}).get("role", "training"), pages_dir)
    allowed = {(p["training"], p["kept"]) for p in (listed or [])}
    live = [p for p in pairs if p["kept"] not in copies]
    for p in live:
        if (p["training"], p["kept"]) not in allowed:
            raise TrainSetError(f"{p['training']} looks like {p['kept']} (a {p['role']} page)")
    held = {p["training"]: p["kept"] for p in live}
    released = {p["training"] for p in pairs if p["kept"] in copies and (p["training"], p["kept"]) in allowed}
    return held, sorted(released - set(held))


def check_language(rows, english=None):
    """A main training set holds Georgian lines only (and lines of no letters). A set with an English part (its plan's
    `english` section) may also hold that part's own rows, and no other row of another script (owner 2026-12-10)."""
    foreign = {}
    allowed = set(english.get("ids", [])) if english else set()
    found = []
    for row in rows:
        if english and row.get("label_source") == "english":
            if row["id"] not in allowed:
                raise TrainSetError(f"{row['label']}: not a row of the English part")
            found.append(row["id"])
            continue
        if row["script"] not in ("Georgian", "none"):
            foreign.setdefault(row["script"], []).append(row["label"])
    for name, labels in sorted(foreign.items()):
        raise TrainSetError(f"rows of script {name}: {len(labels)} ({', '.join(sorted(labels))})")
    if english and (len(found) != english["rows"] or set(found) != allowed):
        raise TrainSetError(f"the English part holds {len(found)} rows; its plan says {english['rows']}")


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


def owner_typed(line):
    return line["text"] is not None or line["starting_text"] is not None


def flag_exclusion(line, tags, empty_on=False):
    """The reason a line is left out whatever its label (a flag, the document's tag, an adopted empty-picture check
    on a line the owner typed no text on), or None."""
    for value, row in FLAGS.items():
        if value in flags(line) and row.get("state") == "excluded":
            return f"flag '{value}'"
    tag = tags.get(line["doc"])
    if tag and tag["script"] != "Georgian":
        return f"document tagged {tag['script']} ({tag['source']})"
    if tag and tag.get("kind") in ("typed", "printed") and "handwritten" not in flags(line):
        return f"document tagged {tag['kind']} ({tag['source']})"
    if empty_on and line.get("empty_candidate") and not owner_typed(line):
        return "empty picture (adopted check)"
    return None


def check_against_tags(rows, tags):
    """The picture side: no row labelled Georgian on a document tagged another script."""
    wrong = {}
    for row in rows:
        tag = tags.get(row["doc"])
        if row["script"] == "Georgian" and tag and tag["script"] != "Georgian":
            wrong.setdefault(tag["script"], []).append(row["label"])
    for script_name, labels in sorted(wrong.items()):
        raise TrainSetError(f"rows labelled Georgian on a document tagged {script_name}: {', '.join(sorted(labels))}")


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


def default_picture(pages_dir, ends_rule=None):
    """line, cut, outline, kind, baseline -> the picture bytes, made here (the serial path): a cutter cut's ends by
    the set's named rule, an owner's fix as saved; a legacy set (None) as FC1b's."""
    return lambda line, cut, outline, kind, baseline: line_picture(
        (pages_dir / line["page_names"][0]).read_bytes(), outline, kind, baseline,
        owner_fix=row_ends(line, cut, ends_rule)[0], ends_rule=ends_rule)


def make_row(line, weights, pages_dir, kind=PICTURE_KIND, picture_of=None, ends_rule=None):
    if line["text"] is not None:
        text, cut, weight_name = line["text"], line["current_cut"], "confirmed"
    else:
        text, cut, weight_name = line["starting_text"]["text"], line["starting_text"]["cut"], "unconfirmed"
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == cut)
    baseline = baseline_of(line, cut)
    picture = (picture_of or default_picture(pages_dir, ends_rule))(line, cut, outline, kind, baseline)
    row = {"id": line["id"], "label": line["label"], "doc": line["doc"], "text": text, "cut": cut, "baseline": baseline,
           "page": line["page_names"][0], "outline": outline,
           "picture": picture_path(line["id"]),
           "picture_sha256": hashlib.sha256(picture).hexdigest(), "label_source": "owner",
           "weight": weights[weight_name], "weight_name": weight_name, "mask": mask_of(text),
           "script": script.script_of(text)}
    if ends_rule is not None:                       # a legacy set's rows stay as FC1b's
        row["picture_ends"] = row_ends(line, cut, ends_rule)[1]
    return row, picture
