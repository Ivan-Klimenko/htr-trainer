"""Reading (spec reading): a trained model reads a registered test version the way it trained.

The model's own view is the picture kind its training set was made of (from the plan); a version made of another kind
is refused, and there is no default kind and no size option. A read records how it was made, and scoring refuses a read
without that record.

The official read is the test as labelled (the owner's test rule, 2026-12-01): every line's picture made at read time
from its cut exactly as saved, nothing added (no end padding, no extra height; a frozen line from its frozen crop),
marked plain so it reaches the model by the plain-view sizing whatever view the model trained on. A scored headline line
on a cut the owner did not make (and not frozen) has no labelled cut: the official read refuses it by name. A read by
the model's own picture rule (its training set's end rule, its view) is a second, named read, never official.
"""
import json
from pathlib import Path

from . import loader, models, oldtest, release, sealed, testset
from .cuts import PICTURE_KIND
from .pages_layout import page_store
from .pictures import ENDS_RULES, OWNER_FIX_ENDS, line_picture
from .roots import existing_run, records_home

RECORD_FIELDS = ("model_sha256", "card", "view", "picture_kind", "read_height", "model_input_height", "test_version",
                 "package")
BOT_STATUS = "a proposal: the bot changes its model only on the owner's word"
OFFICIAL_VIEW = "T"                     # every official picture reaches the model in the plain view
AS_LABELLED, OWN_RULE = "as labelled", "own rule"
READS = (AS_LABELLED, OWN_RULE)
OWN_RULE_NAME = "with the model's own picture rule (not the test as labelled)"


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


def _frozen_crop(cfg, row):
    entries, crops = oldtest.read_input(cfg)
    entry = next((e for e in entries if e["label"] == row["label"]), None)
    if entry is None:
        raise ReadError(f"{row['label']}: a frozen line the old-test input does not hold")
    return oldtest.read_crop(entry, crops)


def _page(cfg, row):
    return (page_store(cfg) / row["page"]).read_bytes()


def owner_cut(row):
    """Whether a version's row is cut by the owner's fix (its picture rule: no end padding)."""
    return (row.get("picture_rule") or {}).get("ends") == 0.0


def official_picture(cfg, version_record, row):
    """(PNG bytes, rule) of a test row as labelled: a frozen row's registered crop; any other row its cut as saved at
    the version's own kind, nothing added (no end padding)."""
    if row["cut"] == oldtest.FROZEN_CUT:
        return _frozen_crop(cfg, row), "as labelled: frozen"
    kind = version_record.get("picture_kind", PICTURE_KIND)
    return (line_picture(_page(cfg, row), row["outline"], kind, row.get("baseline"), owner_fix=True),
            "as labelled: the cut as saved")


def own_rule_picture(cfg, version_record, row, set_rule):
    """(PNG bytes, rule) of a test row by the model's own picture rule, at the version's kind (the model's view): a
    frozen row as frozen; an owner's fix without ends; a cutter's cut by the training set's end rule (None: the old
    builder's 5 % of the width)."""
    if row["cut"] == oldtest.FROZEN_CUT:
        return _frozen_crop(cfg, row), "frozen"
    kind = version_record.get("picture_kind", PICTURE_KIND)
    if owner_cut(row):
        return line_picture(_page(cfg, row), row["outline"], kind, row.get("baseline"), owner_fix=True), OWNER_FIX_ENDS
    return (line_picture(_page(cfg, row), row["outline"], kind, row.get("baseline"), ends_rule=set_rule),
            set_rule or ENDS_RULES[0])


def check_labelled(rows):
    """The official read scores only labelled cuts: a headline row on a cut neither the owner's nor frozen is refused
    by name."""
    for row in rows:
        if row["set"] == "headline" and row["cut"] != oldtest.FROZEN_CUT and not owner_cut(row):
            raise ReadError(f"{row['label']}: no labelled cut: not part of the as-labelled score")


def model_set_rule(cfg, run):
    """The end rule of the training set a model trained on (None: a legacy set, or a soup)."""
    if (Path(run) / "soup.json").is_file():
        return None
    return (trained_with(cfg, run)[1].get("picture_rule") or {}).get("ends")


def read_picture(cfg, version_record, row, read, set_rule):
    """(the picture the model is given, its rule): as labelled (marked plain), or by the model's own rule."""
    if read == AS_LABELLED:
        data, rule = official_picture(cfg, version_record, row)
        picture = loader.picture_of_bytes(data, row)
        picture.info["ghtr_view"] = OFFICIAL_VIEW
        return picture, rule
    data, rule = own_rule_picture(cfg, version_record, row, set_rule)
    return loader.picture_of_bytes(data, row), rule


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


def read(cfg, train_run, test_version, folder, read=AS_LABELLED):
    """Read a test version ("current" or a name) with a trained model or a soup into an empty folder: officially as
    labelled, or (`read="own rule"`) by the model's own picture rule, a named read never official; -> the read
    record."""
    folder = Path(folder)
    if read not in READS:
        raise ReadError(f"no read {read!r} ({', '.join(READS)})")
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
    if read == AS_LABELLED:
        check_labelled(rows)
    set_rule = model_set_rule(cfg, train_run) if read == OWN_RULE else None
    made = [read_picture(cfg, version, row, read, set_rule) for row in rows]
    pictures = [picture for picture, _ in made]
    readings = model.read(pictures) if rows else []
    inputs = [model.reader_input(picture) for picture in pictures]
    folder.mkdir(parents=True, exist_ok=True)
    heights = sorted({i["height"] for i in inputs})
    record = {"model_sha256": model.hash(), "model": model.name, **extra, "view": view,
              "picture_kind": version["picture_kind"], "read_height": model.read_height(),
              "model_input_height": heights[0] if len(heights) == 1 else heights, "test_version": name,
              "package": release.stamp(), "lines": len(rows), "train_run": str(train_run),
              "opening": opening["id"] if opening else None, "read": read, "official": read == AS_LABELLED}
    if read == OWN_RULE:
        record.update({"score_name": OWN_RULE_NAME, "picture_ends": set_rule})
    (folder / "reads.jsonl").write_text("".join(
        json.dumps({"id": r["id"], "label": r["label"], "set": r["set"], "text": r["text"], "read": got,
                    "model_input_sha256": given["sha256"], "picture_rule": rule}, ensure_ascii=False) + "\n"
        for r, got, given, (_, rule) in zip(rows, readings, inputs, made)), encoding="utf-8")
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
    """Every read row's model input is what the trainer's processor makes of the picture the read should give: the
    official picture as labelled (marked plain), or the model's own rule for an own-rule read."""
    record = check_read_file(folder)
    home = records_home(cfg, "tests")
    version_rows, version = testset.read_version(home, record["test_version"])
    rows = {r["id"]: r for r in version_rows}
    run = Path(record["train_run"])
    make_input = models.inputs_of_saved(run / "model.pt")
    read, set_rule = record.get("read", AS_LABELLED), record.get("picture_ends")
    for line in (Path(folder) / "reads.jsonl").read_text(encoding="utf-8").splitlines():
        got = json.loads(line)
        made = make_input(read_picture(cfg, version, rows[got["id"]], read, set_rule)[0])
        if made["sha256"] != got["model_input_sha256"]:
            raise ReadError(f"{got['label']}: the model input differs from the trainer's")

