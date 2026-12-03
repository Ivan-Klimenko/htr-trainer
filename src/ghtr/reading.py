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


PLAIN_KINDS = {"T/1": "T/1", "T/2": "T/2", "V2/1": "T/1", "V2/2": "T/2"}
NO_LABELLED_CUT = "cutter cut as saved (no labelled cut)"


def plain_kind(kind):
    """The plain kind of a picture kind: a T kind itself, a V2 kind's T of the same version."""
    if kind not in PLAIN_KINDS:
        raise ReadError(f"no plain kind for the picture kind {kind!r} (known: {', '.join(PLAIN_KINDS)})")
    return PLAIN_KINDS[kind]


def labelled(row):
    """Whether a row has a labelled cut: the owner's fix or a frozen crop."""
    return row["cut"] == oldtest.FROZEN_CUT or owner_cut(row)


def official_picture(cfg, version_record, row):
    """(PNG bytes, rule) of a test row as labelled: a frozen row's registered crop; any other row its cut as saved,
    plain (the T kind of the version's kind), nothing added (no end padding, no extra height). A cutter's cut outside
    the headline is read the same way but is not called as labelled."""
    if row["cut"] == oldtest.FROZEN_CUT:
        return _frozen_crop(cfg, row), "as labelled: frozen"
    kind = plain_kind(version_record.get("picture_kind", PICTURE_KIND))
    picture = line_picture(_page(cfg, row), row["outline"], kind, row.get("baseline"), owner_fix=True)
    return picture, "as labelled: the cut as saved" if owner_cut(row) or row["set"] == "headline" else NO_LABELLED_CUT


def no_labelled_cut(rows):
    """{set: count} of the rows outside the headline on a cutter's cut (read as saved, never called as labelled)."""
    out = {}
    for row in rows:
        if row["set"] != "headline" and not labelled(row):
            out[row["set"]] = out.get(row["set"], 0) + 1
    return dict(sorted(out.items()))


def check_kind(name, version_kind, view, read, says):
    """The version's kind must be the model's view for the own-rule read only; the official read is plain whatever
    the model trained on, so it needs only a version kind with a plain kind."""
    if (read == OWN_RULE and version_kind != view) or version_kind not in PLAIN_KINDS:
        raise ReadError(f"{name} has pictures of kind {version_kind}; {says} {view}")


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
        if row["set"] == "headline" and not labelled(row):
            raise ReadError(f"{row['label']}: no labelled cut: not part of the as-labelled score")


def soup_rule(name, member_rules):
    """A soup's own end rule: its members' rule when they all agree (None: legacy sets); members trained with
    different rules give a soup no own rule."""
    if len(set(member_rules)) > 1:
        shown = "; ".join(rule or ENDS_RULES[0] for rule in member_rules)
        raise ReadError(f"soup {name}: its members trained with different end rules ({shown}); an own-rule read "
                        "needs one")
    return member_rules[0] if member_rules else None


def model_set_rule(cfg, run):
    """The end rule of the training set a model trained on (None: a legacy set); a soup's from its members' training
    sets, as recorded when it was made."""
    soup_file = Path(run) / "soup.json"
    if soup_file.is_file():
        soup = json.loads(soup_file.read_text(encoding="utf-8"))
        return soup_rule(soup["name"], soup.get("member_picture_ends", [None] * len(soup["members"])))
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
    home = records_home(cfg, "tests")
    name = testset.current(home) if test_version == "current" else test_version
    if testset.is_built(home, name):                   # before any model is opened
        raise ReadError(f"{name} is built, not registered")
    model, view, says, extra = model_of(cfg, train_run)
    rows, version = testset.read_version(home, name)
    opening = None
    if name in sealed.sealed(cfg):
        opening = sealed.opening_for(cfg, name, folder.name)
        if opening is None:
            raise ReadError(f"{name} is sealed: reading it needs an opening record naming this read (the owner's word); "
                            "no opening record naming this read")
    check_kind(name, version.get("picture_kind"), view, read, says)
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
    else:
        record["no_labelled_cut"] = no_labelled_cut(rows)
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



NAMED_LINES = "named lines"
RULE_FROM = "the run's receipt and its training set's plan"


def read_ids(path):
    """The line ids a lines file names, one per row (blank rows skipped), each once."""
    ids, seen = [], set()
    for text in Path(path).read_text(encoding="utf-8").splitlines():
        line_id = text.strip()
        if not line_id:
            continue
        if line_id in seen:
            raise ReadError(f"{line_id}: named twice in {Path(path).name}")
        seen.add(line_id)
        ids.append(line_id)
    if not ids:
        raise ReadError(f"{Path(path).name}: names no line")
    return ids


def run_rule(cfg, train_run):
    """A training run's picture rule as run, from its receipt and the plan of the set it trained on (the plan's sha256
    must be the receipt's): (plan, the set's params, its picture kind, its end rule)."""
    import hashlib

    from .pictures import ends_named

    run = Path(train_run)
    if (run / "soup.json").is_file():
        raise ReadError(f"{run.name}: a soup has no receipt; a read of named lines takes its picture rule from the "
                        "run's receipt")
    if not (run / "receipt.json").is_file():
        raise ReadError(f"{run.name}: no receipt; a read of named lines takes its picture rule from the run's receipt")
    receipt = json.loads((run / "receipt.json").read_text(encoding="utf-8"))
    result, _ = trained_with(cfg, run)
    if receipt.get("trainset") != result["inputs"]["trainset"]:
        raise ReadError(f"{run.name}: its receipt names training set {receipt.get('trainset')}, its result "
                        f"{result['inputs']['trainset']}")
    plan_path = existing_run(cfg, "trainsets", receipt["trainset"]) / "plan.json"
    found = hashlib.sha256(plan_path.read_bytes()).hexdigest()
    if found != receipt["files"]["plan.json"]:
        raise ReadError(f"{run.name}: the plan of training set {receipt['trainset']} is not the one its receipt "
                        "recorded")
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    if not plan.get("picture_kind"):
        raise ReadError("the model's training set states no picture kind; there is no default")
    return plan, plan["params"], plan["picture_kind"], ends_named(plan["params"])


def trainer_row(line, params, kind, ends, pages):
    """(the row the set build would make for the line, its picture): real_rows.make_row's for a line with the owner's
    text, machine_rows.make_machine_row's (the current cut) for a line without."""
    from .machine_rows import make_machine_row
    from .real_rows import make_row, owner_typed

    if owner_typed(line):
        return make_row(line, params["weights"], pages, kind, ends_rule=ends)
    stand_in = {"method": None, "kind": NAMED_LINES, "text": "", "writer": None, "doubt": []}
    return make_machine_row(line, stand_in, {**params, "picture_kind": kind, "arbiter_masks": False,
                                             "weights": {"machine": 0}}, pages)


def read_lines(cfg, train_run, catalogue_folder, ids, make_folder):
    """Read named catalogue lines with a training run's official model (its model.pt), each from the cut and picture
    its set build would make, by the run's own rule as run (receipt and plan; never one given here); `make_folder()`
    gives the read's new folder once all is read -> the read record."""
    from .catalogue import read_build

    run = Path(train_run)
    plan, params, kind, ends = run_rule(cfg, run)
    build = Path(catalogue_folder).name
    lines = read_build(catalogue_folder).lines
    missing = [i for i in ids if i not in lines]
    if missing:
        raise ReadError(f"{', '.join(missing)}: not a line of catalogue build {build}")
    model, view, _, extra = model_of(cfg, run)
    pages = page_store(cfg)
    rows, pictures = [], []
    for line_id in ids:
        row, data = trainer_row(lines[line_id], params, kind, ends, pages)
        rows.append(row)
        pictures.append(loader.picture_of_bytes(data, row))
    readings = model.read(pictures)
    inputs = [model.reader_input(picture) for picture in pictures]
    heights = sorted({i["height"] for i in inputs})
    folder = Path(make_folder())
    result, _ = trained_with(cfg, run)
    record = {"kind": NAMED_LINES, "read": NAMED_LINES, "official": False, "train_run": run.name,
              "model_sha256": model.hash(), "model": model.name, **extra, "view": view, "picture_kind": kind,
              "read_height": model.read_height(), "model_input_height": heights[0] if len(heights) == 1 else heights,
              "test_version": None, "catalogue_build": build, "trainset": result["inputs"]["trainset"],
              "rule": {"picture_kind": kind, "ends": ends, "read_height": model.read_height(), "from": RULE_FROM},
              "package": release.stamp(), "lines": len(rows)}
    (folder / "reads.jsonl").write_text("".join(
        json.dumps({"line_id": r["id"], "label": r["label"], "cut": r["cut"], "text": got,
                    "picture_sha256": r["picture_sha256"], "picture_ends": r.get("picture_ends"),
                    "model_input_sha256": given["sha256"]}, ensure_ascii=False) + "\n"
        for r, got, given in zip(rows, readings, inputs)), encoding="utf-8")
    (folder / "read.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record
