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
PAGE_SECTIONS = ("What it is", "What differs from the reference card", "How the data were made",
                 "All the data and where each part goes", "How it is scored", "Settings", "Stops, time and cost",
                 "Known limits", "Samples as the model receives them")   # the card page's sections, in order (release 24)
PAGE_SAMPLES = 5                                   # the card page's samples of each kind (the agreed page: four to six)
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

    def set_params_sha256(self):
        """The sha256 of the values this card gives its set's builder (trainset_params, without the card's own id and
        hash or the training seed): what a set's plan records and preflight compares."""
        from .trainset_plan import set_params_digest

        return set_params_digest(self.trainset_params())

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
        for name in ("label_method", "arbiter_masks", "picture_ends", "experiment", "keep_out",
                     "validation_label_method", "inside_at_least"):
            if self.optional(name) is not None:
                params[name] = self.value(name)
        if self.optional("view") is not None:            # the training set is made in the model's view
            params["picture_kind"] = self.value("view")
        if self.optional("synthetic"):
            params["synthetic"] = {**self.value("synthetic"), "seed": self.value("seed"), "package": self.id}
        if self.optional("english"):                      # the card's English part (owner 2026-12-10)
            value = self.value("english")
            if not isinstance(value, dict) or set(value) != {"pool", "share"} or not isinstance(value["pool"], str):
                raise CardError(f"{self.id}: english is a table of exactly pool (a name) and share: {value!r}")
            params["english"] = dict(value)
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
    check_keep_out(cfg, card_id, fields)
    check_mean_steps(card_id, fields)
    sha = hashlib.sha256(data).hexdigest()
    if names_no_end_rule(fields):
        check_legacy(cfg, card_id)
    else:
        if card_view(fields) is None and card_id in legacy_cards(cfg):
            raise CardError(f"{card_id}: names picture_ends, so it is not legacy: name the picture kind (view)")
        if card_view(fields) is None:
            raise CardError(f"{card_id}: names no picture kind (view); only a listed legacy card may omit it")
        check_scoring(card_id, fields)
    return Card(card_id, fields, sha)


LEGACY_FILE = "legacy_picture_rule.toml"


T_VIEWS = ("T", "T/1", "T/2")           # plain pictures: what the official read gives the model


def check_scoring(card_id, fields):
    """A card naming its end rule states how it is scored ([scoring]): officially as labelled, in the package's words,
    judged on the official score; every separate score with its picture rule; whether the model trains on other
    pictures than the plain ones it is officially read from, in words that match its view."""
    from .scoring import AS_LABELLED_RULE

    section = fields.get("scoring")
    if section is None:
        raise CardError(f"{card_id}: no [scoring] section; every card states how it is scored")
    if section.get("official") != "as labelled":
        raise CardError(f"{card_id}: the official score is the test as labelled; the card says "
                        f"'{section.get('official')}'")
    if section.get("rule") != AS_LABELLED_RULE:
        raise CardError(f"{card_id}: the scoring rule is not the package's statement of the official score")
    judged = (section.get("judged_against") or {}).get("score")
    if judged != "official":
        raise CardError(f"{card_id}: a card is judged on the official score; the card says '{judged}'")
    for score in section.get("separate", []):
        if not score.get("picture_rule"):
            raise CardError(f"{card_id}: the separate score '{score.get('name')}' names no picture_rule")
    check_view_mismatch(card_id, fields, str(section.get("view_mismatch", "")))


def card_view(fields):
    """The picture kind a card names (`view`), or None."""
    return fields["recipe"].get("view", fields["data"].get("view"))


def check_view_mismatch(card_id, fields, words):
    """The card's words on its view against the plain official pictures: a T view must say none; any other must name
    the view and plain."""
    view = card_view(fields)
    if view in T_VIEWS:
        if not words.startswith("none"):
            raise CardError(f"{card_id}: the model trains on the plain pictures it is officially read from; "
                            "view_mismatch must say none")
    elif view not in words or "plain" not in words:
        raise CardError(f"{card_id}: the model trains on {view} pictures and is officially read from plain ones; "
                        f"view_mismatch must name {view} and plain")


def check_scoring_counts(card, current, tests_home):
    """A card with [scoring]: its scored count equals the registered version's scored (headline) lines."""
    section = card.fields.get("scoring")
    if section is None:
        return
    name = current if section.get("test", "current") == "current" else section["test"]
    rows, record = testset.read_version(tests_home, name)
    in_version = sum(1 for r in rows if r["set"] == "headline")
    on_card = (section.get("counts") or {}).get("scored")
    if on_card != in_version:
        raise CardError(f"{card.id}: the card's scoring counts differ from {name}: scored {on_card} on the card, "
                        f"{in_version} in the version")
    card_groups, version_groups = groups_of(section.get("left_out", [])), groups_of(record.get("left_out_groups", []))
    if card_groups != version_groups:
        only_card = [g for g in card_groups if g not in version_groups]
        only_version = [g for g in version_groups if g not in card_groups]
        raise CardError(f"{card.id}: the card's left-out groups differ from {name}: on the card only "
                        f"{only_card or 'none'}; in the version only {only_version or 'none'}")


def groups_of(table):
    """Left-out groups as (group, count, reason), sorted; a group of no lines states nothing and is left aside."""
    return sorted((g["group"], g["count"], g["reason"]) for g in table if g["count"])


def names_no_end_rule(fields):
    return "picture_ends" not in fields["recipe"] and "picture_ends" not in fields["data"]


def legacy_cards(cfg):
    """The legacy records file: card id -> {"sha256", "approved"}; an entry is the sha256 alone (not marked) or
    { sha256 = "...", approved = true }."""
    path = records_home(cfg, LEGACY_FILE)
    listed = tomllib.loads(path.read_text(encoding="utf-8")).get("cards", {}) if path.is_file() else {}
    return {card_id: entry if isinstance(entry, dict) else {"sha256": entry, "approved": False}
            for card_id, entry in listed.items()}


LEGACY_DOOR = "a legacy card record"


def add_legacy(cfg, card_id, approved, owner_words, now=None):
    """Append a card naming no end rule to the legacy records file: its id and the sha256 of its file as it is now (a
    plain entry, or { sha256, approved = true }), with a comment naming the owner's words it rests on. The file is
    append-only: a listed id is refused, even when its card changed since. -> the entry."""
    from datetime import datetime, timezone

    from . import release
    from .owner_sources import owner_words_file
    from .roots import write_record

    release.require(LEGACY_DOOR, cfg=cfg)
    path = records_home(cfg, "cards") / f"{card_id}.toml"
    if not path.is_file():
        raise CardError(f"{card_id}: no such card")
    data = path.read_bytes()
    fields = tomllib.loads(data.decode("utf-8"))
    if not names_no_end_rule({"recipe": fields.get("recipe", {}), "data": fields.get("data", {})}):
        raise CardError(f"{card_id}: names picture_ends, so it is not a legacy card")
    listed = legacy_cards(cfg)
    if card_id in listed:
        raise CardError(f"{card_id}: already listed (sha256 {listed[card_id]['sha256'][:12]}...); the legacy list is "
                        "append-only")
    if not owner_words or not owner_words_file(cfg, owner_words).is_file():
        raise CardError(f"{card_id}: rests on no owner's words ({owner_words}: no such file in records/owner_words)")
    sha = hashlib.sha256(data).hexdigest()
    entry = {"sha256": sha, "approved": True} if approved else sha
    value = f'{{ sha256 = "{sha}", approved = true }}' if approved else f'"{sha}"'
    target = records_home(cfg, LEGACY_FILE)
    before = target.read_text(encoding="utf-8") if target.is_file() else "[cards]\n"
    if not before.endswith("\n"):
        before += "\n"
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%d")
    after = before + f"# {card_id}: owner_words:{owner_words}, added {moment}\n{json.dumps(card_id)} = {value}\n"
    if tomllib.loads(after).get("cards", {}).get(card_id) != entry:
        raise CardError(f"{card_id}: the entry does not read back under [cards]; nothing written")
    write_record(target, after.encode("utf-8"))
    return {"sha256": sha, "approved": bool(approved)}


def check_legacy_approval(cfg, card):
    """Approving a listed legacy card whose sha256 is not the listed one is refused when its entry is marked approved:
    a legacy card approved before the rule, then changed, must name its end rule."""
    if not names_no_end_rule(card.fields):
        return
    entry = legacy_cards(cfg).get(card.id)
    if entry and entry.get("approved") and entry.get("sha256") != card.sha256:
        raise CardError(f"{card.id}: a changed legacy card: name picture_ends")


def check_legacy(cfg, card_id):
    """A card naming no end rule (picture_ends) loads only when the legacy records file lists its id: its set is made
    as FC1b's."""
    if card_id not in legacy_cards(cfg):
        raise CardError(f"{card_id}: names no end rule (picture_ends); only a listed legacy card may omit it")


KEEP_OUT = ("printed", "turned", "stamp", "no letter")   # machine lines the set leaves out by the cutter's class, turn (release 3)
                                                # or a stamp box (release 4, with inside_at_least)


def check_keep_out(cfg, card_id, fields):
    """keep_out values from KEEP_OUT; a validation label method listed in label_methods.toml."""
    for value in fields["data"].get("keep_out", []):
        if value not in KEEP_OUT:
            raise CardError(f"{card_id}: keep_out {value!r} is not one of: {', '.join(KEEP_OUT)}")
    share = fields["data"].get("inside_at_least")
    if "stamp" in fields["data"].get("keep_out", []) and share is None:
        raise CardError(f"{card_id}: keep_out stamp needs inside_at_least (no default)")
    if share is not None and (isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 < share <= 1):
        raise CardError(f"{card_id}: inside_at_least {share} is not a share above 0 and at most 1")
    method = fields["data"].get("validation_label_method")
    if method and read_methods(records_home(cfg, "label_methods.toml")).get(method) is None:
        raise CardError(f"{card_id}: validation label method {method} is not in label_methods.toml")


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
    if row.get("label_source") == "english":
        out["origin"] = row["origin"]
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
    rows = [r for r in read_manifest(folder, "synthetic") if r.get("label_source") != "english"]
    return [entry(folder, r, make_input) for r in pick(rows, card.id)]


def english_entries(folder, card, make_input):
    """The English part's rows picked by the same sampling, read through the trainer's loader."""
    rows = [r for r in read_manifest(folder, "synthetic") if r.get("label_source") == "english"]
    return [entry(folder, r, make_input) for r in pick(rows, card.id)]


def check_sheet_shows(card, sheet):
    if card.optional("label_method") and not sheet.get("machine"):
        raise CardError(f"{card.id}: the card trains on machine labels, but its sheet shows none")
    if card.optional("synthetic") and not sheet["synthetic"]:
        raise CardError(f"{card.id}: the card trains on synthetic lines, but its sheet shows none")
    if card.optional("english") and not sheet.get("english"):
        raise CardError(f"{card.id}: the card trains on English lines, but its sheet shows none")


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
        if row.get("label_source") == "english":             # which English source it comes from
            pen.text((20 + pen.textlength(row["text"], font=font), y), f"  English: {row['origin']}",
                     font=font, fill=GREY)
        if row.get("label_source") == "synthetic":           # which font and group drew it
            pen.text((20 + pen.textlength(row["text"], font=font), y), f"  synthetic: {row['font_id']}, {row['group']}",
                     font=font, fill=GREY)
        if row.get("caption"):                                # which form of a test line this tile is
            pen.text((20 + pen.textlength(row["text"], font=font), y), f"  {row['caption']}", font=font, fill=GREY)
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
             "training": [entry(ts_folder, r, make_input) for r in training],
             "extra_weight": [entry(ts_folder, r, make_input) for r in extra],
             "test": [entry(Path(tests_home) / current, r, make_input) for r in test_rows],
             "synthetic": synthetic_entries(ts_folder, card, make_input),
             "machine": machine_entries(ts_folder, card, make_input)}
    if card.optional("english"):                     # only a card with an English part: other sheets stay as they were
        sheet["english"] = english_entries(ts_folder, card, make_input)
    if plan.get("picture_rule"):                     # a named rule only: a legacy sheet stays as it was
        sheet["picture_rule"] = plan["picture_rule"]
        version_record = testset.read_version(tests_home, current)[1] if current else {}
        both = both_forms(cfg, version_record, test_rows, plan["picture_rule"]["ends"])
        sheet["test_both_forms"] = [b for b, _ in both]
    check_sheet_shows(card, sheet)
    synthetic = {r["id"]: r for r in read_manifest(ts_folder, "synthetic")}
    tiles = [(open_picture(ts_folder, r), r) for r in training + extra]
    tiles += [(open_picture(ts_folder, synthetic[s["id"]]), synthetic[s["id"]]) for s in sheet["synthetic"]]
    tiles += [(open_picture(ts_folder, synthetic[s["id"]]), synthetic[s["id"]]) for s in sheet.get("english", [])]
    shown, train_rows = {r["id"] for r in training + extra}, {r["id"]: r for r in rows}
    tiles += [(open_picture(ts_folder, train_rows[m["id"]]), train_rows[m["id"]]) for m in sheet["machine"]
              if m["id"] not in shown]
    if "test_both_forms" in sheet:                   # two captioned tiles per shown test line
        tiles += [tile for _, pair in both for tile in pair]
        sheet["layout"] = layout(tiles, len(tiles) - 2 * len(both), training, extra, sheet)
    else:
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


AS_LABELLED_CAPTION = "as labelled (official)"


def both_forms(cfg, version_record, test_rows, rule):
    """Each shown test line in its two forms: as labelled (the official read's picture) and with the card's end rule
    (the separate score's). -> [(the sheet's record, (tile, tile))]."""
    from . import reading

    out = []
    for row in test_rows:
        official, _ = reading.official_picture(cfg, version_record, row)
        own, _ = reading.own_rule_picture(cfg, version_record, row, rule)
        record = {"label": row["label"], "as_labelled_sha256": hashlib.sha256(official).hexdigest(), "card_rule": rule,
                  "card_rule_sha256": hashlib.sha256(own).hexdigest()}
        tiles = ((Image.open(io.BytesIO(official)), {**row, "caption": AS_LABELLED_CAPTION}),
                 (Image.open(io.BytesIO(own)), {**row, "caption": f"with the card's rule: {rule}"}))
        out.append((record, tiles))
    return out


def layout(tiles, before_test, training, extra, sheet):
    """Every tile of the sheet in order: its part, its line and its caption."""
    parts = (["training"] * len(training) + ["extra weight"] * len(extra) + ["synthetic"] * len(sheet["synthetic"])
             + ["English"] * len(sheet.get("english", [])))
    parts += ["machine"] * (before_test - len(parts)) + ["test"] * (len(tiles) - before_test)
    return [{"part": part, "label": row.get("label", row.get("id")), "caption": row.get("caption", part)}
            for part, (_, row) in zip(parts, tiles)]


def sheet_hashes(folder):
    return {name: hashlib.sha256((folder / name).read_bytes()).hexdigest() for name in ("sheet.json", "sheet.png")}


# --- Approval and preflight -----------------------------------------------------------------------------------------

def approvals_path(cfg, card_id):
    return records_home(cfg, "approvals") / f"{card_id}.json"


def approve(cfg, card_id, words, via):
    """Record the owner's approval of this version of the card and of the sheet they were shown."""
    release.require("a card approval", cfg=cfg)
    card = load(cfg, card_id)
    check_legacy_approval(cfg, card)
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
    check_legacy_approval(cfg, card)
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


def check_pending(card_id, plan, approvals, card_sha256, sheet_sha256):
    """A set resting on the owner's words X runs only under a card approved unseen on X: every pending source's words
    covered by an unseen approval of this card at its current card sha256 and sheet hashes (release 14: a set may rest
    on several words files, each approved by its own `card approve-unseen`; an approval on other words changes
    nothing)."""
    covered = {a.get("owner_words") for a in approvals
               if a.get("kind") == "unseen" and a.get("card_sha256") == card_sha256
               and a.get("sheet_sha256") == sheet_sha256}
    for source in plan.get("pending_sources", []):
        words = source["rests_on"].split(":", 1)[1]
        if words not in covered:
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


VALIDATION_CHOICE = "lowest validation loss on real validation rows"     # the choose rule that picks by validation


def check_validation_rows(card, plan):
    """A training validates at each validation point (and the lowest-validation-loss rule chooses by it): a set without
    validation rows is refused here, never left to crash in the trainer."""
    if plan.get("validation", {}).get("rows", 0) > 0:
        return
    why = f"{card.id}: trainset {card.trainset} has no validation rows; the trainer validates on them at each " \
          "validation point"
    if card.value("choose") == VALIDATION_CHOICE:
        why += ", and this card chooses its checkpoint by them"
    raise CardError(why)


# --- One training set per experiment, shared by its seeds (owner 2026-12-01) ------------------------------------------

SEED_VALUES = ("seed",)          # what the seeds of one experiment may differ in (beside their id)


def experiment_cards(cfg, name):
    """The cards (ids, sorted) that name the experiment `name`: its seeds."""
    folder = records_home(cfg, "cards")
    out = []
    for path in sorted(folder.glob("*.toml")) if folder.is_dir() else []:
        fields = tomllib.loads(path.read_text(encoding="utf-8"))
        if name in (fields.get("data", {}).get("experiment"), fields.get("recipe", {}).get("experiment")):
            out.append(fields.get("id", path.stem))
    return sorted(out)


def check_experiment(cfg, card, plan):
    """A seed of an experiment: its seeds name one training set, and differ from the seed the set was built for only in
    the seed."""
    name = card.optional("experiment")
    if name is None:
        return
    seeds = {seed: load(cfg, seed) for seed in experiment_cards(cfg, name)}
    named = {seed: other.trainset for seed, other in seeds.items()}
    if len(set(named.values())) > 1:
        listed = [f"{named[seed]} ({seed})" for seed in sorted(named)]
        raise CardError(f"{card.id}: experiment {name} trains on one set; its seeds name "
                        f"{', '.join(listed[:-1])} and {listed[-1]}")
    builder = plan.get("card")
    if builder in seeds and builder != card.id:
        differ = differing_values(seeds[builder], card)
        if differ:
            raise CardError(f"{card.id}: experiment {name}'s seeds must differ only in the seed; {', '.join(differ)} "
                            f"differ{'s' if len(differ) == 1 else ''}")


def differing_values(first, other):
    """The data and recipe values (flattened, sorted) two seed cards differ in, beside the seed."""
    a, b = first.values(), other.values()
    return sorted(k for k in set(a) | set(b) if k not in SEED_VALUES and a.get(k) != b.get(k))


def seed_of_the_set(cfg, card, plan):
    """Whether the card is a later seed of the experiment the set was built for (by a seed card unchanged since)."""
    name = card.optional("experiment")
    builder = plan.get("card")
    if name is None or plan.get("experiment") != name or builder not in experiment_cards(cfg, name):
        return False
    return load(cfg, builder).sha256 == plan.get("card_sha256")


MEAN_CHOICE = "mean of the checkpoints at mean_steps"


def check_mean_steps(card_id, fields):
    """A card whose checkpoint is the mean of named steps names only saved checkpoints (refused at load, not only when
    the trainer starts)."""
    recipe = fields["recipe"]
    if recipe.get("choose") != MEAN_CHOICE or "mean_steps" not in recipe or "checkpoints" not in recipe:
        return
    for step in recipe["mean_steps"]:
        if step not in recipe["checkpoints"]:
            raise CardError(f"{card_id}: mean_steps {step} is not among the checkpoints "
                            f"({', '.join(str(s) for s in recipe['checkpoints'])})")


def built_from(cfg, card, plan):
    """Whether a set was built from this card: by its set values when the plan records their hash (a card finished
    after its build keeps its set), by the whole card when it does not (a legacy set), or as a later seed of the
    experiment the set was built for."""
    if "set_params_sha256" in plan:
        same_card = plan.get("card") == card.id or (card.optional("experiment") is not None
                                                     and plan.get("experiment") == card.optional("experiment"))
        return same_card and card.set_params_sha256() == plan["set_params_sha256"]
    return (plan.get("card") == card.id and plan.get("card_sha256") == card.sha256) or seed_of_the_set(cfg, card, plan)


def fractions_of(card_id, name, rule):
    """'fractions a / b / ...' -> [a, b, ...] (each in (0, 1]); anything else is refused by name."""
    words = str(rule or "").split(None, 1)
    try:
        if len(words) != 2 or words[0] != "fractions":
            raise ValueError
        values = [float(x) for x in words[1].split("/")]
    except ValueError:
        raise CardError(f"{card_id}: {name} {rule!r} is not 'fractions a / b / ...'") from None
    if not values or any(not 0 < v <= 1 for v in values):
        raise CardError(f"{card_id}: {name} {rule!r}: every fraction is in (0, 1]")
    return values


def finish(cfg, card_id):
    """Fill a one-pass card's steps (round(samples per pass / batch) of its built set), checkpoints (by its
    checkpoint_rule) and mean steps (by its mean_rule, if any), each with its source line, once; refused, writing
    nothing, when the card's set values no longer match its set. -> the values written."""
    release.require("finishing a card", cfg=cfg)
    card = load(cfg, card_id)
    recipe = card.fields["recipe"]
    if recipe.get("steps_rule") != "one pass":
        raise CardError(f"{card_id}: finishing needs steps_rule 'one pass'")
    if "steps" in recipe or "checkpoints" in recipe:
        raise CardError(f"{card_id}: the card already states its steps or checkpoints")
    try:
        plan = json.loads((existing_run(cfg, "trainsets", card.trainset) / "plan.json").read_text(encoding="utf-8"))
    except InputRefused:
        raise CardError(f"{card_id}: its set {card.trainset} is not built") from None
    if plan.get("set_params_sha256") != card.set_params_sha256():
        raise CardError(f"{card_id}: its set values no longer match set {card.trainset}; nothing written")
    samples, batch = plan["rows"]["samples"], card.value("batch")
    steps = round(samples / batch)
    values = {"steps": (steps, f"card finish: one pass of set {card.trainset}: round({samples} / {batch}) = {steps}")}
    rule = recipe.get("checkpoint_rule")
    values["checkpoints"] = ([round(f * steps) for f in fractions_of(card_id, "checkpoint_rule", rule)],
                             f"card finish: checkpoint_rule '{rule}' of {steps} steps")
    if recipe.get("mean_rule"):
        values["mean_steps"] = ([round(f * steps) for f in fractions_of(card_id, "mean_rule", recipe["mean_rule"])],
                                f"card finish: mean_rule '{recipe['mean_rule']}' of {steps} steps")
    path = records_home(cfg, "cards") / f"{card_id}.toml"
    text = finished_text(path.read_text(encoding="utf-8"), values)
    fields = tomllib.loads(text)
    if any(fields["recipe"].get(k) != v for k, (v, _) in values.items()):
        raise CardError(f"{card_id}: the finished card does not read back; nothing written")
    check_mean_steps(card_id, fields)
    write_record(path, text.encode("utf-8"))
    return {k: v for k, (v, _) in values.items()}


def finished_text(text, values):
    """The card's text with the values written after steps_rule in [recipe] and their sources in [sources] (a source
    line already there for the name is replaced)."""
    out, section, placed = [], None, set()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section == "sources":
                out += [f"{k} = {json.dumps(s, ensure_ascii=False)}" for k, (_, s) in values.items() if k not in placed]
                placed |= set(values)
            section = stripped.strip("[]")
        key = stripped.split("=", 1)[0].strip() if "=" in stripped else None
        if section == "sources" and key in values:
            out.append(f"{key} = {json.dumps(values[key][1], ensure_ascii=False)}")
            placed.add(key)
            continue
        out.append(line)
        if section == "recipe" and key == "steps_rule":
            out += [f"{k} = {json.dumps(v)}" for k, (v, _) in values.items()]
    if section == "sources":
        out += [f"{k} = {json.dumps(s, ensure_ascii=False)}" for k, (_, s) in values.items() if k not in placed]
    return "\n".join(out) + "\n"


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
    check_experiment(cfg, card, plan)
    if not built_from(cfg, card, plan):
        raise CardError(f"trainset {card.trainset} was built from card {card_id} at another version")
    history = approvals_path(cfg, card_id)
    check_pending(card_id, plan, json.loads(history.read_text(encoding="utf-8"))["approvals"], card.sha256,
                  sheet_hashes(folder))
    check_validation_rows(card, plan)
    evaluation = card.fields["evaluation"]
    current = testset.current(records_home(cfg, "tests"))
    check_scoring_counts(card, current, records_home(cfg, "tests"))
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
    for item in (sheet["training"] + sheet["extra_weight"] + sheet.get("synthetic", []) + sheet.get("english", [])
                 + sheet.get("machine", [])):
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

