"""Synthetic lines (spec synthetic, training-set): drawn only by the package's renderer, from fonts registered as data.

Fonts: `groups.toml` in the data root's fonts input lists each font by id: its file (in that folder, or
"package:<name>" for a font shipped in the package), sha256, named instance, group ("handwriting" or "printed"), whether it
is a legacy handwriting font, its one companion font, and the source of its group (the owner's decision). A line takes
every letter from its own font; the companion draws only characters the font lacks, and for a legacy font also the
Latin letters (Roman numerals), never a letter of the Georgian scripts.

The draw: texts from the texts input (one per row), sorted, so a reordered pool draws the same lines; the training draw
keyed by the package (synth_draw "same for every seed") or by package and seed ("per seed"); the validation draw keyed by
the package alone and named "<package>/synthetic-validation". Fonts are given out by the shares: handwriting 85 %
(±1 point, spec), the legacy share of handwriting lines as the card says.
"""
import hashlib
import json
import math
import random
import tomllib
import unicodedata
from importlib.resources import files

from fontTools.ttLib import TTFont

from .render import LAYOUTS, RENDERER, layout_of, layout_record, load_font, render
from .roots import check_input, records_home
from .script import SCOPE, group_of, script_of
from .split import SplitError, check_source

GROUPS = ("handwriting", "printed")
HANDWRITING, HANDWRITING_POINTS = 0.85, 1      # owner 2026-11-29 [S26]: 85 / 15; ±1 point (the approved spec)
DRAWS = ("same for every seed", "per seed")
FONT_SIZE, HEIGHT, PAPER, INK = 36, 64, (244, 238, 224), (40, 40, 40)
NEEDED = ("count", "validation", "synth_draw", "layout", "fonts", "texts", "handwriting", "legacy_of_handwriting",
          "legacy_tolerance", "seed", "package")


class SynthError(Exception):
    pass


# --- Fonts ------------------------------------------------------------------------------------------------------------

def font_file(folder, name):
    if name.startswith("package:"):
        return files("ghtr").joinpath("fonts", name.removeprefix("package:"))
    return folder / name


def load_fonts(cfg, ledger_count):
    """font id -> entry (file, sha256, instance, group, legacy, companion, source, path, chars)."""
    folder = check_input(cfg, "fonts", "read")
    data = tomllib.loads((folder / "groups.toml").read_text(encoding="utf-8")).get("fonts", {})
    decisions = records_home(cfg, "decisions")
    fonts = {}
    for fid, row in sorted(data.items()):
        if not row.get("source"):
            raise SynthError(f"font {fid}: its group has no source")
        try:
            check_source(f"font {fid}", row["source"], decisions, ledger_count)
        except SplitError as e:
            raise SynthError(str(e)) from None
        if row.get("group") not in GROUPS:
            raise SynthError(f"font {fid}: group {row.get('group')!r} is not one of {', '.join(GROUPS)}")
        path = font_file(folder, row["file"])
        if not path.is_file():
            raise SynthError(f"font {fid}: {row['file']} is not there")
        found = hashlib.sha256(path.read_bytes()).hexdigest()
        if found != row["sha256"]:
            raise SynthError(f"font {fid}: sha256 {found} is not the groups file's")
        with TTFont(str(path), lazy=True) as tt:
            chars = frozenset(chr(c) for c in tt.getBestCmap())
        fonts[fid] = {**row, "id": fid, "legacy": bool(row.get("legacy")), "path": path, "chars": chars}
    for fid, row in fonts.items():
        if row.get("companion") not in fonts or row["companion"] == fid:
            raise SynthError(f"font {fid}: companion {row.get('companion')!r} is not another listed font")
    return fonts


# --- One line ---------------------------------------------------------------------------------------------------------

def font_ref(entry):
    return {"font": entry["file"].removeprefix("package:"), "font_sha256": entry["sha256"],
            "instance": entry.get("instance")}


def line_record(text, font_id, fonts, seed, layout):
    """The render record of one synthetic line: its font, and what (if anything) its companion draws."""
    font, companion = fonts[font_id], fonts[fonts[font_id]["companion"]]
    need = {ch for ch in text if not ch.isspace() and
            (ch not in font["chars"] or (font["legacy"] and group_of(ch) == "Latin"))}
    for ch in sorted(need):
        if ch not in companion["chars"]:
            raise SynthError(f"no font of the line draws {ch!r} ({font_id}, {companion['id']})")
    record = {"renderer": RENDERER, "kind": "line", **font_ref(font), "font_size": FONT_SIZE, "text": text,
              "seed": seed, "paper": list(PAPER), "ink": list(INK), "layout": layout_record(layout),
              "companion": {**font_ref(companion), "chars": "".join(ch for ch in text if ch in need)}}
    record["size"] = [line_width(record, font["path"].parent), HEIGHT]
    return record


def line_width(record, fonts_dir=None):
    engine = layout_of(record)
    own = load_font(record, FONT_SIZE, fonts_dir, engine)
    other = load_font(record["companion"], FONT_SIZE, fonts_dir, engine)
    chars = set(record["companion"]["chars"])
    width = sum(other.getlength(ch) if ch in chars else own.getlength(ch) for ch in record["text"])
    return int(math.ceil(width)) + 24


# --- The draw ---------------------------------------------------------------------------------------------------------

def check_values(values):
    for name in NEEDED:
        if name not in values:
            raise SynthError(f"{name} is not given (a card value)")
    if values["layout"] not in LAYOUTS:
        raise SynthError(f"layout {values['layout']!r} is not one of: {'; '.join(LAYOUTS)}")
    if values["synth_draw"] not in DRAWS:
        raise SynthError(f"synth_draw {values['synth_draw']!r} is not one of: {'; '.join(DRAWS)}")


def read_texts(cfg, name):
    folder = check_input(cfg, "texts", "read")
    texts = sorted({x for x in (folder / name).read_text(encoding="utf-8").splitlines() if x.strip()})
    for text in texts:
        if unicodedata.normalize("NFC", text) != text:
            raise SynthError(f"texts/{name}: {text!r} is not NFC")
    return texts


def kinds(count, values):
    """How many lines go to legacy handwriting, other handwriting and printed fonts."""
    handwriting = round(count * values["handwriting"])
    legacy = round(handwriting * values["legacy_of_handwriting"])
    return {"legacy": legacy, "handwriting": handwriting - legacy, "printed": count - handwriting}


def pools(fonts):
    out = {"legacy": [], "handwriting": [], "printed": []}
    for fid, row in sorted(fonts.items()):
        out["printed" if row["group"] == "printed" else ("legacy" if row["legacy"] else "handwriting")].append(fid)
    return out


def draw_part(key, count, values, fonts, texts):
    rng = random.Random(hashlib.sha256(key.encode("utf-8")).hexdigest())
    by_kind = pools(fonts)
    order = []
    for kind, n in kinds(count, values).items():
        if n and not by_kind[kind]:
            raise SynthError(f"no {kind} font in the groups file, and {n} lines need one")
        order += [rng.choice(by_kind[kind]) for _ in range(n)]
    shuffled = texts[:]
    rng.shuffle(shuffled)
    return [line_record(shuffled[i % len(shuffled)], fid, fonts, rng.randrange(2 ** 31), values["layout"])
            | {"_font_id": fid}
            for i, fid in enumerate(order)]


def make_row(record, part, fonts, fonts_dir):
    fid = record.pop("_font_id")
    digest = hashlib.sha256(json.dumps([part, record], sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    label = f"synthetic:{digest[:16]}"
    picture = render(record, fonts_dir)
    row = {"id": label, "label": label, "doc": "synthetic", "text": record["text"], "font_id": fid,
           "group": fonts[fid]["group"], "legacy": fonts[fid]["legacy"], "render": record,
           "picture": f"pictures/synth_{digest[:16]}.png", "picture_sha256": hashlib.sha256(picture).hexdigest(),
           "label_source": "synthetic", "weight": 1, "weight_name": "synthetic", "mask": [],
           "script": script_of(record["text"])}
    return row, picture


def identity(rows):
    return hashlib.sha256(json.dumps([r["render"] for r in rows], sort_keys=True,
                                     ensure_ascii=False).encode("utf-8")).hexdigest()


def shares(rows):
    hw = [r for r in rows if r["group"] == "handwriting"]
    n = len(rows) or 1
    return {"handwriting": len(hw) / n, "printed": (len(rows) - len(hw)) / n,
            "legacy_of_handwriting": sum(1 for r in hw if r["legacy"]) / (len(hw) or 1)}


def check_shares(found, values):
    if abs(found["handwriting"] - HANDWRITING) * 100 > HANDWRITING_POINTS + 1e-9:
        raise SynthError(f"synthetic shares: handwriting {round(found['handwriting'] * 100)} % is not "
                         f"{round(HANDWRITING * 100)} % (±{HANDWRITING_POINTS} point)")
    if abs(found["legacy_of_handwriting"] - values["legacy_of_handwriting"]) > values["legacy_tolerance"] + 1e-9:
        raise SynthError(f"synthetic shares: legacy {round(found['legacy_of_handwriting'] * 100)} % of handwriting "
                         f"lines is not the card's {values['legacy_of_handwriting']} ± {values['legacy_tolerance']}")


def characters(rows):
    out = {group: 0 for group in SCOPE["groups"]}
    for row in rows:
        for ch in row["text"]:
            group = group_of(ch)
            if group is not None:
                out[group] += 1
    return out


def draw(cfg, values, ledger_count):
    """-> (training rows, validation rows, pictures, the plan's synthetic section)."""
    check_values(values)
    fonts = load_fonts(cfg, ledger_count)
    texts = read_texts(cfg, values["texts"])
    key = values["package"] if values["synth_draw"] == DRAWS[0] else f"{values['package']}/seed {values['seed']}"
    name = f"{values['package']}/synthetic-validation"
    pictures, parts = {}, {}
    for part, part_key, count in (("train", key, values["count"]), ("validation", name, values["validation"])):
        parts[part] = []
        for record in draw_part(part_key, count, values, fonts, texts):
            row, picture = make_row(record, part, fonts, check_input(cfg, "fonts", "read"))
            parts[part].append(row)
            pictures[row["picture"]] = picture
    found = shares(parts["train"])
    check_shares(found, values)
    section = {"rows": len(parts["train"]), "draw": {"synth_draw": values["synth_draw"],
                                                     "identity": identity(parts["train"])},
               "validation": {"name": name, "identity": identity(parts["validation"]),
                              "count": len(parts["validation"])},
               "shares": found, "characters": characters(parts["train"]),
               "fonts": {fid: {"file": f["file"], "sha256": f["sha256"], "group": f["group"], "legacy": f["legacy"],
                               "source": f["source"]} for fid, f in fonts.items()}}
    return parts["train"], parts["validation"], pictures, section
