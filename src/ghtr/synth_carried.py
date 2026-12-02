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
    data = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    pools = data.get("pools", {})
    if name in data.get("superseded", {}):
        raise SynthError(f"carried synthetic pool {name} is superseded by {data['superseded'][name]['by']}")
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


SHARE_FORMULA = "n = round(share × real samples per pass / (1 − share))"


def share_draw(name, used, share, real_samples):
    """The rows a share keeps of the run's draw: n by the formula, handwriting and printed rows in the draw's own
    proportion, each group's rows chosen by a key of the pool, the share and the row (never a training seed). -> (the
    rows, in the draw's order, the plan's share rule)."""
    if not isinstance(share, (int, float)) or isinstance(share, bool) or not 0 < share < 1:
        raise SynthError(f"carried synthetic pool {name}: share {share} is not between 0 and 1")
    n = round(share * real_samples / (1 - share))
    if n > len(used):
        raise SynthError(f"carried synthetic pool {name}: share {share} needs {n} rows; its draw has {len(used)}")
    handwriting = [r for r in used if r["font_group"] == "handwriting"]
    n_hw = round(n * len(handwriting) / (len(used) or 1))
    key = lambda r: hashlib.sha256(f"carried-share:{name}:{share!r}:{r['id']}".encode()).hexdigest()   # noqa: E731
    kept = {r["id"] for r in sorted(handwriting, key=key)[:n_hw]}
    kept |= {r["id"] for r in sorted((r for r in used if r["font_group"] != "handwriting"), key=key)[:n - n_hw]}
    rows = [r for r in used if r["id"] in kept]
    rule = {"share": share, "formula": SHARE_FORMULA, "real_samples": real_samples, "rows": len(rows),
            "resulting_share": round(len(rows) / (real_samples + len(rows)), 4) if rows or real_samples else 0.0}
    return rows, rule


def draw(cfg, values, ledger_count, real_samples=0):
    """-> (training rows, validation rows, pictures, the plan's synthetic section) from the carried pool; with a share,
    only the rows the share keeps of the run's draw (share_draw)."""
    name = values["carried"]
    entry = load_pool(cfg, name, ledger_count)
    folder = check_input(cfg, "synthetic_carried", "train") / entry.get("folder", name)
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
    used, share_rule = [pool[x] for x in drawn], None
    if values.get("share") is not None:
        used, share_rule = share_draw(name, used, values["share"], real_samples)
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
    if share_rule is not None:
        section["share_rule"] = share_rule
    return parts["train"], parts["validation"], pictures, section


def _count(rows, key):
    out = {}
    for r in rows:
        out[str(r.get(key))] = out.get(str(r.get(key)), 0) + 1
    return out


def register_pool(cfg, name, folder, owner_words, exception, retired, supersedes=None):
    """Write a pool's entry in synthetic_carried.toml from its files (written once; a listed name is refused);
    --supersedes adds a superseded entry for the old pool, never editing it. -> the entry."""
    from datetime import datetime, timezone

    from .owner_sources import owner_words_file

    path = records_home(cfg, "synthetic_carried.toml")
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    data = tomllib.loads(text) if text else {}
    pools = data.get("pools", {})
    if name in pools:
        raise SynthError(f"{name} is already listed; a pool is registered once")
    if supersedes and supersedes not in pools:
        raise SynthError(f"{supersedes} is not listed; nothing to supersede")
    if not owner_words_file(cfg, owner_words).is_file():
        raise SynthError(f"no owner's words {owner_words} in records/owner_words")
    if not str(exception).strip():
        raise SynthError(f"{name}: no exception in words")
    base = check_input(cfg, "synthetic_carried", "train") / folder
    pool_bytes = (base / "pool.jsonl").read_bytes()
    renderers = {json.loads(x)["renderer"] for x in pool_bytes.decode("utf-8").splitlines() if x.strip()}
    if len(renderers) != 1:
        raise SynthError(f"{folder}: the rows name {len(renderers)} renderers; a carried pool has one")
    entry = {"folder": folder, "pool_sha256": hashlib.sha256(pool_bytes).hexdigest(),
             "drawn_sha1": hashlib.sha1((base / "drawn.txt").read_bytes()).hexdigest(), "renderer": renderers.pop(),
             "retired_families": list(retired), "exception": exception, "source": f"owner_words:{owner_words}",
             "pending": True,
             "chosen_by": "the sessions under the owner's words, not yet seen by the owner; pending their review"}
    q = lambda v: json.dumps(v, ensure_ascii=False)        # noqa: E731
    block = f'\n[pools.{q(name)}]\n' + "".join(f"{k} = {q(v) if not isinstance(v, bool) else str(v).lower()}\n"
                                               for k, v in entry.items())
    if supersedes:
        block += (f'\n[superseded.{q(supersedes)}]\nby = {q(name)}\n'
                  f'at = {q(datetime.now(timezone.utc).isoformat())}\n')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + block, encoding="utf-8")
    return entry
