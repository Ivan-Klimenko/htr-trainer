"""Reading (spec reading): a trained model reads a registered test version the way it trained.

The model's own view is the picture kind its training set was made of (from the plan); a version made of another kind
is refused, and there is no default kind and no size option. A read records how it was made, and scoring refuses a read
without that record.
"""
import json
from pathlib import Path

from . import loader, models, release, sealed, testset
from .roots import existing_run, records_home

RECORD_FIELDS = ("model_sha256", "card", "view", "picture_kind", "read_height", "model_input_height", "test_version",
                 "package")
BOT_STATUS = "a proposal: the bot changes its model only on the owner's word"


class ReadError(Exception):
    pass


def trained_with(cfg, train_run):
    """The training run's result and the plan of the training set it trained on."""
    result = json.loads((Path(train_run) / "result.json").read_text(encoding="utf-8"))
    plan = json.loads((existing_run(cfg, "trainsets", result["inputs"]["trainset"]) / "plan.json")
                      .read_text(encoding="utf-8"))
    return result, plan


def own_view(cfg, train_run):
    """The picture kind the model trained on, from its training set's plan."""
    _, plan = trained_with(cfg, train_run)
    if not plan.get("picture_kind"):
        raise ReadError("the model's training set states no picture kind; there is no default")
    return plan["picture_kind"]


def model_of(cfg, run):
    """A training run or a soup run: (model, its view, what reads it, the record's extra fields). A soup reads in the
    view its soup.json names (its members' one view, or the view its round stated)."""
    run = Path(run)
    soup_file = run / "soup.json"
    if soup_file.is_file():
        soup = json.loads(soup_file.read_text(encoding="utf-8"))
        model = models.load(run / "model.pt")
        if model.hash() != soup["model_sha256"]:
            raise ReadError(f"{run}: the model's hash is not the one its soup recorded")
        extra = {"card": None, "soup": {"name": soup["name"], "members": [m["run"] for m in soup["members"]],
                                        "view_from": "the round's stated view" if soup.get("stated_view")
                                        else "its members"}}
        return model, soup["view"], "the soup reads in", extra
    view = own_view(cfg, run)
    result, _ = trained_with(cfg, run)
    model = models.load(run / "model.pt")
    if model.hash() != result["model_sha256"]:
        raise ReadError(f"{run}: the model's hash is not the one its run recorded")
    return model, view, "the model trained on", {"card": result["card"]}


def read(cfg, train_run, test_version, folder):
    """Read a test version ("current" or a name) with a trained model or a soup into an empty folder; -> the read
    record."""
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise ReadError(f"{folder} is not empty; a read never writes over another")
    model, view, says, extra = model_of(cfg, train_run)
    home = records_home(cfg, "tests")
    name = testset.current(home) if test_version == "current" else test_version
    rows, version = testset.read_version(home, name)
    opening = None
    if name in sealed.sealed(cfg):
        opening = sealed.opening_for(cfg, name, folder.name)
        if opening is None:
            raise ReadError(f"{name} is sealed: reading it needs an opening record naming this read (the owner's word); "
                            "no opening record naming this read")
    if version.get("picture_kind") != view:
        raise ReadError(f"{name} has pictures of kind {version.get('picture_kind')}; {says} {view}")
    pictures = [loader.open_picture(home / name, row) for row in rows]      # the trainer's own loading code
    readings = model.read(pictures) if rows else []
    inputs = [model.reader_input(picture) for picture in pictures]
    folder.mkdir(parents=True, exist_ok=True)
    heights = sorted({i["height"] for i in inputs})
    record = {"model_sha256": model.hash(), "model": model.name, **extra, "view": view,
              "picture_kind": version["picture_kind"], "read_height": model.read_height(),
              "model_input_height": heights[0] if len(heights) == 1 else heights, "test_version": name,
              "package": release.stamp(), "lines": len(rows), "train_run": str(train_run),
              "opening": opening["id"] if opening else None}
    (folder / "reads.jsonl").write_text("".join(
        json.dumps({"id": r["id"], "label": r["label"], "set": r["set"], "text": r["text"], "read": got,
                    "model_input_sha256": given["sha256"]}, ensure_ascii=False) + "\n"
        for r, got, given in zip(rows, readings, inputs)), encoding="utf-8")
    (folder / "read.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def check_read_file(folder):
    """A read's record, or a refusal naming what it does not say."""
    folder = Path(folder)
    path = folder / "read.json"
    if not path.is_file():
        raise ReadError(f"{folder.name}: no read record")
    record = json.loads(path.read_text(encoding="utf-8"))
    for field in RECORD_FIELDS:
        if field not in record:
            raise ReadError(f"{folder.name}: no {field} recorded")
    return record


def export_bot_rule(cfg, train_run, path):
    """The reading rule for the bot's own project: which model, which pictures, which letter size, which prompt."""
    result, _ = trained_with(cfg, train_run)
    model = json.loads((Path(train_run) / "model.pt.json").read_text(encoding="utf-8"))
    rule = {"model_sha256": result["model_sha256"], "model": model["model"], "picture_kind": own_view(cfg, train_run),
            "letter_height": models.SETTINGS[model["model"]]["height"], "prompt": "none (a CTC model reads no prompt)",
            "status": BOT_STATUS, "package": release.stamp()}
    Path(path).write_text(json.dumps(rule, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return Path(path)


def check_model_inputs(cfg, folder):
    """Every read row's model input is what the trainer's two functions (the loader's open_picture, the model's
    processor) make of the same picture."""
    record = check_read_file(folder)
    home = records_home(cfg, "tests")
    rows = {r["id"]: r for r in testset.read_version(home, record["test_version"])[0]}
    run = Path(record["train_run"])
    make_input = models.inputs_of_saved(run / "model.pt")
    for line in (Path(folder) / "reads.jsonl").read_text(encoding="utf-8").splitlines():
        got = json.loads(line)
        made = make_input(loader.open_picture(home / record["test_version"], rows[got["id"]]))
        if made["sha256"] != got["model_input_sha256"]:
            raise ReadError(f"{got['label']}: the model input differs from the trainer's")

