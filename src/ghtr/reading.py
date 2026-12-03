"""Reading (spec reading): a trained model reads a registered test version the way it trained.

The model's own view is the picture kind its training set was made of (from the plan); a version made of another kind
is refused, and there is no default kind and no size option. A read records how it was made, and scoring refuses a read
without that record.

The official read is the test as labelled (the owner's test rule, 2026-12-01): every line's picture made at read time
from its cut exactly as saved, nothing added (no end padding, no extra height; a frozen line from its frozen crop),
marked plain so it reaches the model by the plain-view sizing whatever view the model trained on. A scored headline line
on a cut the owner did not make (and not frozen) has no labelled cut: the official read refuses it by name. A read by
the model's own picture rule (its training set's end rule, its view) is a second, named read, never official.
A read of named catalogue lines (`read_lines`) uses the training run's rule as run and the set build's cut and picture
for each line, in parts (PART_SIZE); a line whose page file is missing or whose picture cannot be made is written not
read, any other error stops the read (read.json "stopped"; the name stays used).
"""
import json
from pathlib import Path

from . import loader, models, oldtest, release, sealed, testset
from .cuts import PICTURE_KIND
from .pages_layout import page_store
from .pictures import ENDS_RULES, OWNER_FIX_ENDS, line_picture
from .roots import InputRefused, existing_run, records_home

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
              "opening": opening["id"] if opening else None, "read": read, "official": read == AS_LABELLED,
              **config_fields(cfg, train_run)}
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


def config_fields(cfg, run):
    """The configuration a read ran under (its path and sha256), and the one the model was trained under (from the
    run's receipt; a soup's members' when they share one), so a read-out can say when they differ."""
    import hashlib

    run = Path(run)
    trained = None
    if (run / "receipt.json").is_file():
        trained = json.loads((run / "receipt.json").read_text(encoding="utf-8")).get("config_sha256")
    elif (run / "soup.json").is_file():
        found = set()
        for member in json.loads((run / "soup.json").read_text(encoding="utf-8"))["members"]:
            try:
                path = existing_run(cfg, "train", member["run"]) / "receipt.json"
            except InputRefused:                    # a soup of runs outside the train folder: no receipt to read
                path = None
            found.add(json.loads(path.read_text(encoding="utf-8")).get("config_sha256") if path and path.is_file()
                      else None)
        trained = found.pop() if len(found) == 1 else None
    return {"config": {"path": str(cfg.path), "sha256": hashlib.sha256(cfg.path.read_bytes()).hexdigest()},
            "train_config_sha256": trained}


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


SOUP_RULE_FROM = "the members' receipts and their training sets' plans"


def member_height(run):
    """The letter height a member trained at, from its receipt's processor: the value itself (the real model's
    receipt holds each setting as a value with its source, release 11)."""
    processor = json.loads((Path(run) / "receipt.json").read_text(encoding="utf-8")).get("processor") or {}
    height = processor.get("line_height", processor.get("height"))
    return height.get("value") if isinstance(height, dict) else height


def soup_named_rule(cfg, soup_folder):
    """A soup's picture rule for named lines: its members' (each from its receipt and its training set's plan, the plan
    sha-checked as for a run), when they all share one (picture kind, end rule, read height); refused by name otherwise.
    -> (the first member's plan, its params, the kind, the end rule, the soup record)."""
    soup = json.loads((Path(soup_folder) / "soup.json").read_text(encoding="utf-8"))
    rules = []
    for member in soup["members"]:
        folder = existing_run(cfg, "train", member["run"])
        plan, params, kind, ends = run_rule(cfg, folder)
        rules.append((member["run"], (kind, ends, member_height(folder)), plan, params))
    if len({json.dumps(rule, sort_keys=True) for _, rule, _, _ in rules}) > 1:   # rules may hold dicts (release 11)
        shown = "; ".join(f"{run}: {k}, ends {e or 'as FC1b'}, height {h}" for run, (k, e, h), _, _ in rules)
        raise ReadError(f"members read with different rules: {shown}")
    _, (kind, ends, _), plan, params = rules[0]
    return plan, params, kind, ends, soup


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


PART_SIZE = 50                          # lines a named read pictures and reads at a time (stated in read.json)
DEFAULT_BATCH = 8                       # a named read's generation batch when none is stated (the official read's too)
BATCH_CEILING = 64                      # the largest batch a named read may state
BATCHED = "by width, narrowest first"   # the order a part's pictures go to the model in; rows keep the file's order


BATCHES_PER_PART = 8                    # a part holds at least this many batches, so the width order pays
KEEP_PICTURES = 3000                    # release 17: the pre-flight's pictures kept for every part, up to this many
                                        # (a row and its PNG bytes, about 110 KB each: about 330 MB); the rest are
                                        # made by their part


def part_size_for(batch):
    """The larger of PART_SIZE and BATCHES_PER_PART batches, rounded up to a multiple of the batch (64 at the default
    8; 512 at the ceiling)."""
    import math

    return math.ceil(max(PART_SIZE, BATCHES_PER_PART * batch) / batch) * batch


def check_batch(batch):
    """A named read's batch: at least 1, at most BATCH_CEILING."""
    if batch < 1:
        raise ReadError(f"--batch {batch}: give a batch of at least 1")
    if batch > BATCH_CEILING:
        raise ReadError(f"--batch {batch}: above the ceiling of {BATCH_CEILING}")
    return batch


def read_in_batches(model, pictures, batch):
    """The model's readings of the pictures, given to it `batch` at a time in order of width (narrowest first), and
    put back in the pictures' order; a model whose read takes a batch size is given it too."""
    import inspect

    takes_size = "batch_size" in inspect.signature(model.read).parameters
    order = sorted(range(len(pictures)), key=lambda i: pictures[i].width)     # stable: ties keep the file's order
    readings = [None] * len(pictures)
    for start in range(0, len(order), batch):
        chosen = order[start:start + batch]
        chunk = [pictures[i] for i in chosen]
        got = model.read(chunk, batch_size=batch) if takes_size else model.read(chunk)
        for i, text in zip(chosen, got):
            readings[i] = text
    return readings


def trainer_cut(line):
    """The cut the set build would use for a line (as real_rows.make_row / machine_rows.make_machine_row pick it)."""
    if line["text"] is None and line["starting_text"] is not None:
        return line["starting_text"]["cut"]
    return line["current_cut"]


def page_file_missing(pages, page):
    """Whether the page store has no file for a page: not in the pages manifest, or its listed file gone (a folder
    store: no such file)."""
    from .stops import BuildStopped

    try:
        entry = pages / page
    except BuildStopped:                            # not in the pages manifest
        return True
    path = entry if isinstance(entry, Path) else Path(entry.row["path"])
    return not path.is_file()


FROZEN_PICTURE = "frozen, as the old test read it"


def frozen_row(cfg, line):
    """(a frozen old-test line's row and picture): its registered crop, as the official read reads it (release 10)."""
    data = _frozen_crop(cfg, {"label": line["label"]})
    import hashlib

    row = {"id": line["id"], "label": line["label"], "cut": oldtest.FROZEN_CUT, "frozen_picture": FROZEN_PICTURE,
           "picture_sha256": hashlib.sha256(data).hexdigest()}
    return row, data


def named_picture(line, params, kind, ends, pages, cfg=None):
    """(the set build's row and picture, None), or (None, why) for a named cause only: a page file missing from the
    page store, or a picture that cannot be made (an outline with no area, off the page). A frozen old-test line is its
    frozen picture, never the set build's row. Any other error is the pre-flight's to name."""
    from .pictures import PictureError

    if oldtest.frozen(line):
        return frozen_row(cfg, line), None
    page = line["page_names"][0]
    if page_file_missing(pages, page):
        return None, f"page file missing: {page}"
    try:
        return trainer_row(line, params, kind, ends, pages), None
    except PictureError as e:
        return None, f"picture cannot be made: {e}"


def _pictured(cfg, lines, params, kind, ends):
    """[(line id, (got, why) of named_picture, or None and the error in words)] for lines, in this process."""
    pages = page_store(cfg)
    out = []
    for line in lines:
        try:
            out.append((line["id"], named_picture(line, params, kind, ends, pages, cfg), None))
        except Exception as e:                      # named by the pre-flight, by line, never an unnamed stop
            out.append((line["id"], None, str(e)))
    return out


def _sendable(cfg):
    """The configuration as a worker process can take it: its read-only mappings as plain ones (rebuilt there)."""
    from dataclasses import fields
    from types import MappingProxyType

    return type(cfg), {f.name: (dict(v), True) if isinstance(v, MappingProxyType) else (v, False)
                       for f in fields(cfg) for v in [getattr(cfg, f.name)]}


def _pictured_in_worker(job):
    from types import MappingProxyType

    (kind_of_cfg, values), *rest = job
    cfg = kind_of_cfg(**{k: MappingProxyType(v) if proxy else v for k, (v, proxy) in values.items()})
    return _pictured(cfg, *rest)


def preflight(cfg, name, lines, params, kind, ends, workers=1, keep=()):
    """Before any model read: every line's picture made, in `workers` processes page by page as the set build makes its
    pictures (trainset.pictures_in_workers; 1: in this process); every line whose picture cannot be made for a cause
    other than the named ones listed by label, and the read refused with the whole list, nothing written (release 10:
    no unnamed error ever stops a read). -> {line id: (got, why)} for the ids in `keep` (the first part's, read as
    made here; release 12), the rest dropped."""
    keep = set(keep)
    if workers <= 1:
        made = _pictured(cfg, lines, params, kind, ends)
    else:
        from concurrent.futures import ProcessPoolExecutor
        from multiprocessing import get_context

        by_page = {}
        for line in lines:
            by_page.setdefault((line.get("page_names") or [None])[0], []).append(line)
        made = {}
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
            sent = _sendable(cfg)
            futures = [pool.submit(_pictured_in_worker, (sent, group, params, kind, ends))
                       for group in by_page.values()]
            for future in futures:
                made.update({line_id: (got, error) for line_id, got, error in future.result()})
        made = [(line["id"], *made[line["id"]]) for line in lines]
    by_id = {line["id"]: line for line in lines}
    refused = [f"{by_id[line_id]['label']}: cannot make its picture: {error}"
               for line_id, _, error in made if error is not None]
    if refused:
        raise ReadError(f"{name}: {len(refused)} line{'s' if len(refused) != 1 else ''} whose picture cannot be "
                        "made; nothing read or written:\n  " + "\n  ".join(refused))
    return {line_id: got for line_id, got, _ in made if line_id in keep}


def _write_record(folder, record):
    temporary = folder / "read.json.part"
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    temporary.replace(folder / "read.json")


def read_lines(cfg, train_run, catalogue_folder, ids, make_folder, name=None, say=print, batch=DEFAULT_BATCH,
               workers=1):
    """Read named catalogue lines with a training run's official model (its model.pt), each from the cut and picture
    its set build would make, by the run's own rule as run (receipt and plan; never one given here), in parts of
    PART_SIZE lines: a part's pictures are made, read and appended to reads.jsonl before the next part's are made.
    `make_folder()` gives the read's new folder just before the first model read (read.json, state "reading"); a line
    whose picture cannot be made for a named cause is written not read; a read where no line could be pictured is
    refused and writes nothing; any other error stops the read, read.json saying "stopped". The model reads `batch`
    pictures at a time, narrowest first (the rows keep the file's order); a part is part_size_for(batch) lines;
    each part's times are recorded (parts_log). The pre-flight makes every picture first, in `workers` processes, and
    part 1 reads the pictures it made (release 12) -> the read record."""
    from datetime import datetime, timezone

    from .catalogue import read_build

    check_batch(batch)
    part_size = part_size_for(batch)
    run = Path(train_run)
    name = name or run.name
    soup = None
    if (run / "soup.json").is_file():               # a soup: its members' shared rule
        plan, params, kind, ends, soup = soup_named_rule(cfg, run)
    else:
        plan, params, kind, ends = run_rule(cfg, run)
    build = Path(catalogue_folder).name
    lines = read_build(catalogue_folder).lines
    missing = [i for i in ids if i not in lines]
    if missing:
        raise ReadError(f"{', '.join(missing)}: not a line of catalogue build {build}")
    if workers < 1:
        raise ReadError(f"--workers {workers}: at least 1")
    kept = preflight(cfg, name, [lines[i] for i in ids], params, kind, ends, workers, ids[:KEEP_PICTURES])
    kept_count = len(kept)
    model, view, _, extra = model_of(cfg, run)
    if soup is not None:
        extra = {**extra, "soup": {**extra["soup"], "members": soup["members"]}}
        trainsets = [json.loads((existing_run(cfg, "train", m["run"]) / "result.json").read_text(encoding="utf-8"))
                     ["inputs"]["trainset"] for m in soup["members"]]
    else:
        trainsets = trained_with(cfg, run)[0]["inputs"]["trainset"]
    pages = page_store(cfg)
    parts = [ids[i:i + part_size] for i in range(0, len(ids), part_size)]
    record = {"kind": NAMED_LINES, "read": NAMED_LINES, "official": False, "train_run": run.name,
              "model_sha256": model.hash(), "model": model.name, **extra, "view": view, "picture_kind": kind,
              "read_height": model.read_height(), "model_input_height": None, "test_version": None,
              "catalogue_build": build, "trainset": trainsets,
              "rule": {"picture_kind": kind, "ends": ends, "read_height": model.read_height(),
                       "from": SOUP_RULE_FROM if soup is not None else RULE_FROM},
              "package": release.stamp(), "lines": len(ids), "batch": batch, "batched": BATCHED,
              "part_size": part_size, "parts": len(parts), "parts_log": [], "workers": workers,
              "parts_done": 0, "state": "reading", "complete": False, "counts": {"read": 0, "not read": 0},
              "pictures_kept": {"at_most": KEEP_PICTURES, "kept": kept_count}}
    folder, waiting, heights = None, [], set()
    try:
        for k, part in enumerate(parts, 1):
            started = datetime.now(timezone.utc).isoformat()
            made, out = [], []
            for line_id in part:
                line = lines[line_id]
                got, why = kept.pop(line_id) if line_id in kept else named_picture(line, params, kind, ends, pages, cfg)
                if why:
                    out.append({"line_id": line["id"], "label": line["label"], "cut": trainer_cut(line), "text": None,
                                "not_read": why})
                    continue
                row, data = got
                made.append((row, loader.picture_of_bytes(data, row)))
                out.append(None)
            if made and folder is None:
                folder = Path(make_folder())
                _write_record(folder, record)
            pictures = [picture for _, picture in made]
            readings = read_in_batches(model, pictures, batch) if pictures else []
            inputs = [model.reader_input(picture) for picture in pictures]
            heights.update(i["height"] for i in inputs)
            read_rows = iter({"line_id": r["id"], "label": r["label"], "cut": r["cut"], "text": got,
                              "picture_sha256": r["picture_sha256"], "picture_ends": r.get("picture_ends"),
                              "model_input_sha256": given["sha256"],
                              **({"picture": r["frozen_picture"]} if r.get("frozen_picture") else {})}
                             for (r, _), got, given in zip(made, readings, inputs))
            out = [x if x is not None else next(read_rows) for x in out]
            record["counts"]["read"] += len(made)
            record["counts"]["not read"] += len(part) - len(made)
            waiting += out
            if folder is not None:
                with (folder / "reads.jsonl").open("a", encoding="utf-8") as f:
                    f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in waiting))
                waiting = []
                record["parts_done"] = k
                record["parts_log"].append({"part": k, "started": started,
                                            "ended": datetime.now(timezone.utc).isoformat(), "lines": len(part)})
                _write_record(folder, record)
            say(f"{name}: part {k} of {len(parts)} read ({len(made)} lines read, {len(part) - len(made)} not read)",
                flush=True)
    except BaseException as e:
        if folder is not None:
            record.update({"state": "stopped", "complete": False, "stopped_by": f"{type(e).__name__}: {e}"})
            _write_record(folder, record)
        if isinstance(e, Exception) and not isinstance(e, ReadError):
            raise ReadError(f"{name}: stopped after part {record['parts_done']} of {len(parts)} ({e}); parts "
                            f"1..{record['parts_done']} kept; the name stays used: read the rest under a new name") \
                from e
        raise
    if folder is None:
        raise ReadError(f"{name}: no line could be pictured ({record['counts']['not read']} lines; "
                        f"{waiting[0]['not_read']} ...); nothing written")
    heights = sorted(heights)
    record.update({"state": "complete", "complete": True,
                   "model_input_height": heights[0] if len(heights) == 1 else heights})
    _write_record(folder, record)
    return record
