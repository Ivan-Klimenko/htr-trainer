"""A carried synthetic pool (a named exception for the first run, 2026-12-01; pending the owner's word).

The approved run's own rendered pool, carried as data (input `synthetic_carried/<pool>/`: pool.jsonl, the pictures,
drawn.txt), named in the records file synthetic_carried.toml with its hashes, the renderer that made it, the retired
families, the exception in words and its source. The rows used are exactly the run's drawn ones; each says it was made
by that renderer and is not re-makeable by this package; the owner's synthetic rule is checked on the rows themselves.
"""
import hashlib
import json
import tomllib

from .roots import check_input, records_home
from .script import script_of
from .owner_sources import OwnerSourceError, pending_or_none
from .synth import HANDWRITING, HANDWRITING_POINTS, SynthError, characters

REMAKE = "not re-makeable by this package"
VIEW = "T"                     # the old loader read every synthetic row at the run's line height (T path)


def load_pool(cfg, name, ledger_count):
    path = records_home(cfg, "synthetic_carried.toml")
    pools = tomllib.loads(path.read_text(encoding="utf-8")).get("pools", {}) if path.exists() else {}
    if name not in pools:
        raise SynthError(f"carried synthetic pool {name}: not named in synthetic_carried.toml")
    entry = pools[name]
    if not str(entry.get("exception", "")).strip():
        raise SynthError(f"carried synthetic pool {name}: no exception in words")
    try:
        entry["_pending"] = pending_or_none(cfg, f"carried synthetic pool {name}", entry.get("source"), words_only=True)
    except OwnerSourceError as e:
        raise SynthError(str(e)) from None
    return entry


def row_of(pool_row, part):
    return {"id": pool_row["id"], "label": f"carried:{pool_row['id']}", "doc": "synthetic", "text": pool_row["text"],
            "font_id": pool_row["font"], "group": pool_row["font_group"], "legacy": False,
            "family": pool_row.get("family"), "made_by": pool_row["renderer"], "remake": REMAKE, "view": VIEW,
            "picture": f"pictures/carried_{pool_row['id']}.jpg", "picture_sha256": pool_row["sha256"],
            "label_source": "synthetic", "weight": 1, "weight_name": "synthetic", "mask": [],
            "script": script_of(pool_row["text"]), "part": part}


def draw(cfg, values, ledger_count):
    """-> (training rows, validation rows, pictures, the plan's synthetic section) from the carried pool."""
    name = values["carried"]
    entry = load_pool(cfg, name, ledger_count)
    folder = check_input(cfg, "synthetic_carried", "train") / name
    data = (folder / "pool.jsonl").read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["pool_sha256"]:
        raise SynthError(f"carried synthetic pool {name}: pool.jsonl is not the recorded one")
    pool = {r["id"]: r for r in (json.loads(x) for x in data.decode("utf-8").splitlines() if x.strip())}
    drawn_text = (folder / "drawn.txt").read_text(encoding="utf-8")
    if hashlib.sha1(drawn_text.encode("utf-8")).hexdigest() != entry["drawn_sha1"]:
        raise SynthError(f"carried synthetic pool {name}: the drawn list is not the recorded draw")
    drawn = [x for x in drawn_text.split("\n") if x]
    missing = [x for x in drawn if x not in pool]
    if missing:
        raise SynthError(f"carried synthetic pool {name}: {len(missing)} drawn ids are not in the pool")
    retired = set(entry.get("retired_families", []))
    used = [pool[x] for x in drawn]
    for r in used:
        if float(r.get("glyph_mixing", 0)) != 0.0:
            raise SynthError(f"carried row {r['id']}: glyph mixing {r['glyph_mixing']}")
        if r.get("family") in retired:
            raise SynthError(f"carried row {r['id']}: a retired family: {r['family']}")
        if r["renderer"] != entry["renderer"]:
            raise SynthError(f"carried row {r['id']}: made by {r['renderer']!r}, not the recorded renderer")
    hw = sum(1 for r in used if r["font_group"] == "handwriting") / (len(used) or 1)
    if abs(hw - HANDWRITING) * 100 > HANDWRITING_POINTS + 1e-9:
        raise SynthError(f"carried synthetic pool {name}: handwriting share {hw:.3f} is outside "
                         f"{round(HANDWRITING * 100)} % ± {HANDWRITING_POINTS} point")
    drawn_set = set(drawn)
    undrawn = [r for i, r in sorted(pool.items()) if i not in drawn_set]
    pictures, parts = {}, {"train": [], "validation": []}
    for part, rows in (("train", used), ("validation", undrawn)):
        for r in rows:
            picture = (folder / r["picture"]).read_bytes()
            if hashlib.sha256(picture).hexdigest() != r["sha256"] or hashlib.md5(picture).hexdigest() != r["id"]:
                raise SynthError(f"{r['picture']} is not the picture the pool lists")
            row = row_of(r, part)
            parts[part].append(row)
            pictures[row["picture"]] = picture
    fonts = {}
    for r in used:
        fonts.setdefault(r["font"], {"group": r["font_group"], "rows": 0})["rows"] += 1
    section = {"rows": len(used), "carried": {"pool": name, "drawn": len(used), "drawn_sha1_matches_record": True,
                                              "exception": entry["exception"], "source": entry["source"]},
               "draw": {"synth_draw": "the approved run's own draw", "identity": entry["drawn_sha1"]},
               "validation": {"name": f"{name}/undrawn", "rows": len(undrawn),
                              "use": "a logged curve only; the checkpoint is not chosen on it"},
               "shares": {"handwriting": hw, "printed": 1 - hw}, "characters": characters(used),
               "pending": entry["_pending"], "made_by": entry["renderer"], "remake": REMAKE, "view": VIEW, "fonts": fonts,
               "families": dict(sorted(_count(used, "family").items()))}
    return parts["train"], parts["validation"], pictures, section


def _count(rows, key):
    out = {}
    for r in rows:
        out[str(r.get(key))] = out.get(str(r.get(key)), 0) + 1
    return out
