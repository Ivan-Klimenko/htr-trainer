"""Experiment cards (spec cards): every value a run uses, written before it, approved by the owner after seeing the
sample sheet, and checked by preflight against the training set and test version that will run.

Order: the training set is built from the card; the sheet is made from the trainer's own rows; the owner sees it and
approves (the approval holds the card's sha256 and the sheet's); preflight refuses anything that differs since.
"""
import hashlib
import io
import json
import tomllib
from dataclasses import dataclass
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import models, release, testset
from .labels import read_methods
from .loader import open_picture, read_manifest
from .roots import InputRefused, existing_run, records_home, write_record

FIELDS = ("purpose", "outcomes", "reference", "differences", "duration", "stop", "bars", "predictions", "cost", "data",
          "recipe", "evaluation", "sources")
SHEET_ROWS = 30
SHEET_FONT = "NotoSansGeorgian[wdth,wght].ttf"
INK, GREY, PAPER = (20, 20, 20), (170, 170, 170), (255, 255, 255)


class CardError(Exception):
    pass


@dataclass(frozen=True)
class Card:
    id: str
    fields: dict
    sha256: str

    @property
    def trainset(self):
        return self.fields["data"]["trainset"]

    def value(self, name):
        for part in ("data", "recipe"):
            if name in self.fields[part]:
                return self.fields[part][name]
        raise CardError(f"{self.id}: value {name!r} is not on the card")

    def optional(self, name):
        """A value the card may leave out (for example a band); None when it does."""
        return self.fields["recipe"].get(name, self.fields["data"].get(name))

    def source(self, name):
        self.value(name)
        return self.fields["sources"][name]

    def values(self):
        """Every data and recipe value but the training set's name, nested tables flattened ("weights.unconfirmed")."""
        out = {}
        for part in ("data", "recipe"):
            for name, value in self.fields[part].items():
                if name == "trainset":
                    continue
                if isinstance(value, dict):
                    out.update({f"{name}.{k}": v for k, v in value.items()})
                else:
                    out[name] = value
        return out

    def trainset_params(self):
        params = {"writer_cap": self.value("writer_cap"), "weights": self.value("weights"), "card": self.id,
                  "card_sha256": self.sha256}
        for name in ("label_method", "arbiter_masks", "picture_ends"):
            if self.optional(name) is not None:
                params[name] = self.value(name)
        if self.optional("view") is not None:            # the training set is made in the model's view
            params["picture_kind"] = self.value("view")
        if self.optional("synthetic"):
            params["synthetic"] = {**self.value("synthetic"), "seed": self.value("seed"), "package": self.id}
        return params


def load(cfg, card_id):
    path = records_home(cfg, "cards") / f"{card_id}.toml"
    if not path.is_file():
        raise CardError(f"{card_id}: no such card")
    data = path.read_bytes()
    fields = tomllib.loads(data.decode("utf-8"))
    for name in FIELDS:
        if name not in fields:
            raise CardError(f"{card_id}: missing {name}")
    if fields.get("id") != card_id:
        raise CardError(f"{card_id}: the card's id is {fields.get('id')!r}")
    for part in ("data", "recipe"):
        for name in fields[part]:
            if name not in fields["sources"]:
                raise CardError(f"{card_id}: {name} has no source")
    check_method_changes(cfg, card_id, fields)
    return Card(card_id, fields, hashlib.sha256(data).hexdigest())


def check_method_changes(cfg, card_id, fields):
    """A card adopting a labelling method lists every side change the method brings among its differences."""
    method = fields["data"].get("label_method")
    if not method:
        return
    row = read_methods(records_home(cfg, "label_methods.toml")).get(method)
    if row is None:
        raise CardError(f"{card_id}: label method {method} is not in label_methods.toml")
    for change in row.get("changes", []):
        if f"label method {method}: {change}" not in fields["differences"]:
            raise CardError(f"{card_id}: label method {method} brings {change!r}; list it in the card's differences")


# --- The sheet ------------------------------------------------------------------------------------------------------

def pick(rows, card_id, n=SHEET_ROWS):
    """All rows if there are few; otherwise n rows by a fixed hash order (the same sheet every time)."""
    if len(rows) <= n:
        return rows
    return sorted(rows, key=lambda r: hashlib.sha256(f"{card_id}:{r['id']}".encode()).hexdigest())[:n]


def greyed(row):
    return "".join(row["text"][a:b] for a, b in row.get("mask", []))


def entry(folder, row, make_input):
    """A sheet row: what the trainer's loader opens and what the card's model is given (make_input: image -> record)."""
    picture = open_picture(folder, row)
    out = {"id": row["id"], "label": row["label"], "text": row["text"], "mask": row.get("mask", []),
           "greyed": greyed(row), "weight": row.get("weight"), "picture_sha256": row["picture_sha256"],
           "size": list(picture.size), "model_input": make_input(picture),
           "label_source": row.get("label_source"), "target": target_text(row)}
    if row.get("label_source") == "synthetic":
        out["font_id"], out["group"] = row["font_id"], row["group"]
    return out


def target_text(row):
    """The target as the doubt rule gives it to the model: masked characters dropped."""
    masked = {i for a, b in row.get("mask", []) for i in range(a, b)}
    return "".join(ch for i, ch in enumerate(row["text"]) if i not in masked)


def machine_entries(folder, card, make_input):
    """Machine-labelled training rows picked by the same sampling as the real ones, through the trainer's loader."""
    rows = [r for r in read_manifest(folder, "train") if r["label_source"] not in ("owner", "synthetic")]
    return [entry(folder, r, make_input) for r in pick(rows, card.id)]


def synthetic_entries(folder, card, make_input):
    """Synthetic rows picked by the same sampling as the real ones, read through the trainer's loader."""
    return [entry(folder, r, make_input) for r in pick(read_manifest(folder, "synthetic"), card.id)]


def check_sheet_shows(card, sheet):
    if card.optional("label_method") and not sheet.get("machine"):
        raise CardError(f"{card.id}: the card trains on machine labels, but its sheet shows none")
    if card.optional("synthetic") and not sheet["synthetic"]:
        raise CardError(f"{card.id}: the card trains on synthetic lines, but its sheet shows none")


def draw_text(pen, xy, text, mask, font):
    """The loss target: masked characters greyed."""
    x, y = xy
    masked = {i for a, b in mask for i in range(a, b)}
    for i, ch in enumerate(text):
        pen.text((x, y), ch, font=font, fill=GREY if i in masked else INK)
        x += pen.textlength(ch, font=font)


def draw_sheet(tiles):
    """Each row's picture at true size with its exact target below it, one under another; a synthetic row also
    names its font and group."""
    font = ImageFont.truetype(str(files("ghtr").joinpath("fonts", SHEET_FONT)), 22)
    width = max([image.size[0] for image, _ in tiles] + [400]) + 20
    height = sum(image.size[1] + 40 for image, _ in tiles) + 10
    sheet = Image.new("RGB", (width, height), PAPER)
    pen = ImageDraw.Draw(sheet)
    y = 10
    for image, row in tiles:
        sheet.paste(image.convert("RGB"), (10, y))
        y += image.size[1] + 4
        draw_text(pen, (10, y), row["text"], row.get("mask", []), font)
        if row.get("label_source") in ("arbiter", "base"):    # whose label it is
            pen.text((20 + pen.textlength(row["text"], font=font), y), f"  {row['label_source']} label",
                     font=font, fill=GREY)
        if row.get("label_source") == "synthetic":           # which font and group drew it
            pen.text((20 + pen.textlength(row["text"], font=font), y), f"  synthetic: {row['font_id']}, {row['group']}",
                     font=font, fill=GREY)
        y += 36
    out = io.BytesIO()
    sheet.save(out, format="PNG", optimize=False, compress_level=6)
    return out.getvalue()


def sheet_folder(cfg, card_id, card_sha256):
    return records_home(cfg, "sheets") / card_id / card_sha256[:16]


def make_sheet(cfg, card, tests_home):
    """The sheet for this version of the card: training rows from the trainer's manifest (and the extra-weight rows),
    the current test version's lines; written once into <records root>/sheets/<id>/<card sha prefix>/."""
    try:
        ts_folder = existing_run(cfg, "trainsets", card.trainset)
    except InputRefused:
        raise CardError(f"{card.id}: trainset {card.trainset} does not exist; build it from the card first") from None
    rows = read_manifest(ts_folder, "train")
    training = pick(rows, card.id)
    lowest = min((r["weight"] for r in rows), default=0)
    extra = pick([r for r in rows if r["weight"] > lowest and r not in training], card.id)
    current = testset.current(tests_home)
    test_rows = pick(testset.read_version(tests_home, current)[0], card.id) if current else []
    make_input = models.input_maker(cfg, card)
    plan = json.loads((ts_folder / "plan.json").read_text(encoding="utf-8"))
    sheet = {"card": card.id, "card_sha256": card.sha256, "trainset": card.trainset, "test_version": current,
             "picture_rule": plan.get("picture_rule"),
             "training": [entry(ts_folder, r, make_input) for r in training],
             "extra_weight": [entry(ts_folder, r, make_input) for r in extra],
             "test": [entry(Path(tests_home) / current, r, make_input) for r in test_rows],
             "synthetic": synthetic_entries(ts_folder, card, make_input),
             "machine": machine_entries(ts_folder, card, make_input)}
    check_sheet_shows(card, sheet)
    synthetic = {r["id"]: r for r in read_manifest(ts_folder, "synthetic")}
    tiles = [(open_picture(ts_folder, r), r) for r in training + extra]
    tiles += [(open_picture(ts_folder, synthetic[s["id"]]), synthetic[s["id"]]) for s in sheet["synthetic"]]
    shown, train_rows = {r["id"] for r in training + extra}, {r["id"]: r for r in rows}
    tiles += [(open_picture(ts_folder, train_rows[m["id"]]), train_rows[m["id"]]) for m in sheet["machine"]
              if m["id"] not in shown]
    tiles += [(open_picture(Path(tests_home) / current, r), r) for r in test_rows]
    folder = sheet_folder(cfg, card.id, card.sha256)
    files = {"sheet.json": (json.dumps(sheet, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
             "sheet.png": draw_sheet(tiles)}
    if folder.exists():
        if any((folder / name).read_bytes() != data for name, data in files.items()):
            raise CardError(f"{card.id}: the sheet on record differs from the sheet this card now gives")
        return sheet
    write_record(folder, files)
    for name in files:
        (folder / name).chmod(0o444)
    return sheet


def sheet_hashes(folder):
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in ("sheet.json", "sheet.png")}


# --- Approval and preflight -----------------------------------------------------------------------------------------

def approvals_path(cfg, card_id):
    return records_home(cfg, "approvals") / f"{card_id}.json"


def approve(cfg, card_id, words, via):
    """Record the owner's approval of this version of the card and of the sheet they were shown."""
    release.require("a card approval", cfg=cfg)
    card = load(cfg, card_id)
    folder = sheet_folder(cfg, card_id, card.sha256)
    if not (folder / "sheet.png").is_file():
        raise CardError(f"{card_id}: no sample sheet; make it and show it before the approval")
    if not words or not words.strip():
        raise CardError("an approval needs the owner's own words; a relay is recorded in 'via', never instead of them")
    path = approvals_path(cfg, card_id)
    history = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"card": card_id, "approvals": []}
    history["approvals"].append({"card_sha256": card.sha256, "sheet_sha256": sheet_hashes(folder), "words": words,
                                 "via": via, "at": datetime.now(timezone.utc).isoformat()})
    write_record(path, (json.dumps(history, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def approve_unseen(cfg, card_id, owner_words, via):
    """Record an approval made unseen on the owner's words (a file in records/owner_words): bound to that file's
    sha256 and to the card and the sheet as they are; reviewed by the owner later."""
    import hashlib

    from .owner_sources import owner_words_file

    release.require("a card approval", cfg=cfg)
    card = load(cfg, card_id)
    folder = sheet_folder(cfg, card_id, card.sha256)
    if not (folder / "sheet.png").is_file():
        raise CardError(f"{card_id}: no sample sheet; make it before the approval")
    path = owner_words_file(cfg, owner_words)
    if not path.is_file():
        raise CardError(f"{card_id}: no owner's words {owner_words} in records/owner_words")
    history_path = approvals_path(cfg, card_id)
    history = (json.loads(history_path.read_text(encoding="utf-8")) if history_path.is_file()
               else {"card": card_id, "approvals": []})
    history["approvals"].append({"kind": "unseen", "owner_words": owner_words,
                                 "owner_words_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                 "words": f"approved unseen, on the owner's words of {owner_words}, for review in the "
                                          "morning",
                                 "card_sha256": card.sha256, "sheet_sha256": sheet_hashes(folder), "via": via,
                                 "at": datetime.now(timezone.utc).isoformat()})
    write_record(history_path, (json.dumps(history, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


def check_pending(card_id, plan, approval):
    """A set resting on the owner's words X runs only under a card approved unseen on X."""
    for source in plan.get("pending_sources", []):
        words = source["rests_on"].split(":", 1)[1]
        if approval.get("kind") != "unseen" or approval.get("owner_words") != words:
            raise CardError(f"{card_id}: its set rests on the owner's words of {words}, pending their review; the card "
                            "is not approved unseen on them")


def approved_unseen(cfg, card_id):
    approval = latest_approval(cfg, card_id)
    return bool(approval) and approval.get("kind") == "unseen"


def latest_approval(cfg, card_id):
    """The latest approval of this card, or None."""
    path = approvals_path(cfg, card_id)
    approvals = json.loads(path.read_text(encoding="utf-8"))["approvals"] if path.is_file() else []
    return approvals[-1] if approvals else None


def differences(cfg, card):
    """The differences from the reference card, computed: values, then the training set's rows."""
    reference = card.fields["reference"]
    if not (records_home(cfg, "cards") / f"{reference}.toml").is_file():
        return []
    before, after = load(cfg, reference).values(), card.values()
    out = [f"{k} {before.get(k, 'none')} → {after.get(k, 'none')}" for k in sorted(before.keys() | after.keys())
           if before.get(k) != after.get(k)]
    plan = json.loads((existing_run(cfg, "trainsets", card.trainset) / "plan.json").read_text(encoding="utf-8"))
    against = plan.get("against_reference")
    if against is None:
        raise CardError(f"{card.id}: trainset {card.trainset} was not built against {reference}'s training set")
    if against["added"]:
        out.append(f"rows added: {len(against['added'])}")
    reasons = {}
    for row in against["removed"]:
        reasons[row["reason"]] = reasons.get(row["reason"], 0) + 1
    out += [f"rows removed: {n} ({reason})" for reason, n in sorted(reasons.items())]
    if against["changed"]:
        out.append(f"rows changed: {len(against['changed'])}")
    return out


def preflight(cfg, card_id):
    """A job may run under this card only if every check holds; -> the card."""
    card = load(cfg, card_id)
    approval = latest_approval(cfg, card_id)
    if approval is None:
        raise CardError(f"{card_id} has no approval record")
    if approval["card_sha256"] != card.sha256:
        raise CardError(f"{card_id} changed after its approval")
    folder = sheet_folder(cfg, card_id, card.sha256)
    if not (folder / "sheet.png").is_file():
        raise CardError(f"{card_id}: no sample sheet")
    if sheet_hashes(folder) != approval["sheet_sha256"]:
        raise CardError(f"{card_id}: the sheet changed after approval")
    try:
        plan = json.loads((existing_run(cfg, "trainsets", card.trainset) / "plan.json").read_text(encoding="utf-8"))
    except InputRefused:
        raise CardError(f"{card_id}: trainset {card.trainset} does not exist") from None
    if plan.get("card") != card_id or plan.get("card_sha256") != card.sha256:
        raise CardError(f"trainset {card.trainset} was built from card {card_id} at another version")
    check_pending(card_id, plan, approval)
    evaluation = card.fields["evaluation"]
    current = testset.current(records_home(cfg, "tests"))
    if evaluation["test"] not in ("current", current) and not evaluation.get("why"):
        raise CardError(f"{card_id} evaluates on {evaluation['test']}, but {current} is current, and the card does not "
                        "say why")
    listed = set(card.fields["differences"])
    for difference in differences(cfg, card):
        if difference not in listed:
            raise CardError(f"{card_id}: a difference from {card.fields['reference']} is not listed: {difference}")
    return card


def check_sheet_input(cfg, card, sheet):
    """Every training row on the sheet shows what the model is given: its picture through the model's processor."""
    folder = existing_run(cfg, "trainsets", card.trainset)
    rows = {r["id"]: r for r in read_manifest(folder, "train") + read_manifest(folder, "synthetic")}
    check_sheet_shows(card, sheet)
    make_input = models.input_maker(cfg, card)
    for item in sheet["training"] + sheet["extra_weight"] + sheet.get("synthetic", []) + sheet.get("machine", []):
        made = make_input(open_picture(folder, rows[item["id"]]))
        if item["model_input"] != made:
            raise CardError(f"{item['label']}: the sheet picture is not the processor's output")


def proof(cfg, card_id, run_folder):
    """Every card value as planned and as run (from the run's receipt), and each difference named."""
    card = load(cfg, card_id)
    receipt = json.loads((Path(run_folder) / "receipt.json").read_text(encoding="utf-8"))
    fields, differences = [], []
    for name, planned in card.fields["recipe"].items():
        ran = receipt["recipe"].get(name)
        fields.append({"field": name, "planned": planned, "ran": ran})
        if ran != planned:
            differences.append(f"{name}: planned {planned}, ran {ran}")
    if receipt["card_sha256"] != card.sha256:
        differences.append("card: the run's card is another version")
    plan = json.loads((existing_run(cfg, "trainsets", card.trainset) / "plan.json").read_text(encoding="utf-8"))
    if receipt["rows"]["samples"] != plan["rows"]["samples"]:
        differences.append(f"samples per pass: planned {plan['rows']['samples']}, ran {receipt['rows']['samples']}")
    return {"card": card_id, "fields": fields, "differences": differences}

