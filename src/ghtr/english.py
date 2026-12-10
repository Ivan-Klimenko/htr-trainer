"""English: pools, a card's English part, the English test, its reads and scores (owner 2026-12-10: "I want to train
from scratch beacuse the base model know english ... I think that we need tiny amount of english data"; "IAM yes, both
arms 1% and 5%"; records/owner_words/2026-12-10-english-from-scratch.txt).

A pool is a folder (pool.jsonl + pictures/) made by `make_pool` from a lines folder (lines.jsonl: file, text, origin,
key; written by a converter outside the package, for example from IAM's parquet files), registered once in
records/english_pools.toml. A card's `english = { pool, share }` adds the pool's rows to its set by `draw`; they ride in
the synthetic manifest with label source "english" and are read in the T view, as carried synthetic rows are. An
English test is registered apart from the Georgian tests (records/english_tests/), read from its stored pictures and
scored by its own error rates, never as the official score.
"""
import hashlib
import json
import random
import re
import shutil
import tomllib
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from . import release
from .owner_sources import OWNER_WORDS, OwnerSourceError, owner_words_file, pending_or_none
from .roots import check_input, records_home, run_folder
from .script import script_of

POOLS = "english_pools.toml"
TESTS = "english_tests"
VIEW = "T"                       # read at the line height, as the carried synthetic rows are
LABEL_SOURCE = "english"
SHARE_FORMULA = "n = round(share × other samples per pass / (1 − share))"
TEST_NAME = re.compile(r"^(iam|english)_[a-z0-9_]+$")
DRAWS, SEED = 4000, 0            # as the official intervals (scoring.DRAWS, scoring.SEED)


class EnglishError(Exception):
    pass


# --- pools ----------------------------------------------------------------------------------------------------------

def _rows(path):
    return [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]


def _empty_target(folder):
    folder = Path(folder).resolve()
    for parent in (folder, *folder.parents):
        if (parent / ".git").exists():
            raise EnglishError(f"{folder} is inside a git checkout ({parent}); pools never go into a repository")
    if folder.exists() and any(folder.iterdir()):
        raise EnglishError(f"{folder} is not empty; a pool is written once")
    (folder / "pictures").mkdir(parents=True, exist_ok=True)
    return folder


def make_pool(lines_folder, out_folder):
    """A pool folder from a lines folder: each picture under pictures/<md5><suffix>, pool.jsonl with id (md5), sha256,
    text, origin and the source's key. A text that is not NFC or is empty, or a picture twice, is refused. -> rows."""
    lines_folder = Path(lines_folder)
    lines = _rows(lines_folder / "lines.jsonl")
    for line in lines:                                   # every line checked before anything is written
        key = line.get("key", line.get("file"))
        if not str(line.get("text", "")).strip():
            raise EnglishError(f"{key}: no text")
        if unicodedata.normalize("NFC", line["text"]) != line["text"]:
            raise EnglishError(f"{key}: the text is not NFC")
        if not line.get("origin"):
            raise EnglishError(f"{key}: no origin")
    out = _empty_target(out_folder)
    rows, seen = [], set()
    for line in lines:
        data = (lines_folder / line["file"]).read_bytes()
        md5 = hashlib.md5(data).hexdigest()
        if md5 in seen:
            raise EnglishError(f"{line.get('key')}: the same picture twice ({md5})")
        seen.add(md5)
        picture = f"pictures/{md5}{Path(line['file']).suffix.lower()}"
        (out / picture).write_bytes(data)
        rows.append({"id": md5, "picture": picture, "sha256": hashlib.sha256(data).hexdigest(), "text": line["text"],
                     "origin": line["origin"], "key": line.get("key")})
    (out / "pool.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return rows


def _toml_str(value):
    return json.dumps(value, ensure_ascii=False)


def _pools(cfg):
    path = records_home(cfg, POOLS)
    return tomllib.loads(path.read_text(encoding="utf-8")).get("pools", {}) if path.exists() else {}


def _words_source(cfg, what, owner_words):
    if not owner_words_file(cfg, owner_words).is_file():
        raise EnglishError(f"{what} rests on no owner's words ({OWNER_WORDS}{owner_words}: no such file)")
    return f"{OWNER_WORDS}{owner_words}"


def _origins(rows):
    out = {}
    for r in rows:
        out[r["origin"]] = out.get(r["origin"], 0) + 1
    return dict(sorted(out.items()))


def register_pool(cfg, name, folder_name, owner_words, made_by):
    """Name a pool folder (input "english") in records/english_pools.toml, once. -> the entry."""
    release.require("an English pool", cfg=cfg)
    if name in _pools(cfg):
        raise EnglishError(f"english pool {name} is already registered")
    source = _words_source(cfg, f"english pool {name}", owner_words)
    folder = check_input(cfg, "english", "train") / folder_name
    data = (folder / "pool.jsonl").read_bytes()
    rows = _rows(folder / "pool.jsonl")
    entry = {"folder": folder_name, "pool_sha256": hashlib.sha256(data).hexdigest(), "rows": len(rows),
             "origins": _origins(rows), "made_by": made_by, "source": source,
             "registered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "package": release.stamp()}
    origins = ", ".join(f"{_toml_str(k)} = {v}" for k, v in entry["origins"].items())
    text = (f"\n[pools.{_toml_str(name)}]\nfolder = {_toml_str(folder_name)}\npool_sha256 = {_toml_str(entry['pool_sha256'])}\n"
            f"rows = {entry['rows']}\norigins = {{ {origins} }}\nmade_by = {_toml_str(made_by)}\n"
            f"source = {_toml_str(source)}\nregistered_at = {_toml_str(entry['registered_at'])}\n"
            f"package = {_toml_str(entry['package'])}\n")
    path = records_home(cfg, POOLS)
    with path.open("a", encoding="utf-8") as f:
        f.write(text)
    return entry


def load_pool(cfg, name):
    """-> (entry, rows, folder) of a registered pool whose pool.jsonl is the recorded one."""
    pools = _pools(cfg)
    if name not in pools:
        raise EnglishError(f"english pool {name}: not named in {POOLS}")
    entry = dict(pools[name])
    try:
        entry["_pending"] = pending_or_none(cfg, f"english pool {name}", entry.get("source"), words_only=True)
    except OwnerSourceError as e:
        raise EnglishError(str(e)) from None
    folder = check_input(cfg, "english", "train") / entry["folder"]
    data = (folder / "pool.jsonl").read_bytes()
    if hashlib.sha256(data).hexdigest() != entry["pool_sha256"]:
        raise EnglishError(f"english pool {name}: pool.jsonl is not the recorded one")
    return entry, _rows(folder / "pool.jsonl"), folder


def _share(name, share):
    if not isinstance(share, (int, float)) or isinstance(share, bool) or not 0 < share < 1:
        raise EnglishError(f"english pool {name}: share {share} is not between 0 and 1")
    return share


def split(n, origins):
    """n rows over the origins in the pool's proportion, by largest remainder (ties by origin name), never more than an
    origin holds. -> {origin: rows}; the counts add up to n."""
    total = sum(origins.values())
    quota = {o: n * c / total for o, c in origins.items()}
    got = {o: min(int(q), origins[o]) for o, q in quota.items()}
    order = sorted(origins, key=lambda o: (-(quota[o] - int(quota[o])), o))
    while sum(got.values()) < n:
        for o in order:
            if sum(got.values()) < n and got[o] < origins[o]:
                got[o] += 1
    return got


def draw(cfg, values, other_samples):
    """A card's English part: n = round(share × other samples per pass / (1 − share)) rows of the pool, each origin in
    the pool's proportion (largest remainder), chosen by a key of the pool, the share and the row (never a
    training seed). -> (rows, pictures, the plan's section)."""
    name = values.get("pool")
    share = _share(name, values.get("share"))
    entry, pool, folder = load_pool(cfg, name)
    n = round(share * other_samples / (1 - share))
    if n > len(pool):
        raise EnglishError(f"english pool {name}: share {share} needs {n} rows; the pool has {len(pool)}")
    if n == 0:
        raise EnglishError(f"english pool {name}: share {share} gives no rows ({other_samples} other samples)")
    key = lambda r: hashlib.sha256(f"english-share:{name}:{share!r}:{r['id']}".encode()).hexdigest()   # noqa: E731
    origins = _origins(pool)
    kept = set()
    for origin, want in split(n, origins).items():
        kept |= {r["id"] for r in sorted((r for r in pool if r["origin"] == origin), key=key)[:want]}
    rows, pictures = [], {}
    for r in pool:
        if r["id"] not in kept:
            continue
        data = (folder / r["picture"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != r["sha256"] or hashlib.md5(data).hexdigest() != r["id"]:
            raise EnglishError(f"{r['picture']} is not the picture the pool lists")
        picture = f"pictures/english_{r['id']}{Path(r['picture']).suffix}"
        rows.append({"id": r["id"], "label": f"english:{r['id']}", "doc": "english", "text": r["text"],
                     "origin": r["origin"], "key": r.get("key"), "view": VIEW, "picture": picture,
                     "picture_sha256": r["sha256"], "label_source": LABEL_SOURCE, "weight": 1,
                     "weight_name": LABEL_SOURCE, "mask": [], "script": script_of(r["text"]), "part": "english"})
        pictures[picture] = data
    section = {"pool": name, "share": share, "formula": SHARE_FORMULA, "other_samples": other_samples, "rows": n,
               "resulting_share": round(n / (other_samples + n), 4) if n or other_samples else 0.0,
               "origins": {o: sum(1 for r in rows if r["origin"] == o) for o in origins},
               "pool_sha256": entry["pool_sha256"], "made_by": entry["made_by"], "source": entry["source"],
               "pending": entry["_pending"], "view": VIEW, "ids": sorted(r["id"] for r in rows),
               "validation": "none: the validation set stays the reference card's"}
    return rows, pictures, section


# --- the English test -----------------------------------------------------------------------------------------------

def _tests_home(cfg):
    return records_home(cfg, TESTS)


def _registry(home):
    path = Path(home) / "registry.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def register_test(cfg, name, pool_folder, owner_words):
    """An English test from a pool folder (its pictures and texts), written once under records/english_tests/<name>/
    with its own registry; the Georgian tests are never touched. -> the version record."""
    release.require("an English test", cfg=cfg)
    if not TEST_NAME.match(name):
        raise EnglishError(f"{name} is not an English test name (iam_… or english_…)")
    home = _tests_home(cfg)
    registry = _registry(home)
    if name in registry or (home / name).exists():
        raise EnglishError(f"{name} is already registered")
    source = _words_source(cfg, f"English test {name}", owner_words)
    pool_folder = Path(pool_folder)
    data = (pool_folder / "pool.jsonl").read_bytes()
    pool = _rows(pool_folder / "pool.jsonl")
    for r in pool:                                       # every line checked before anything is written
        if not str(r.get("text", "")).strip() or unicodedata.normalize("NFC", r["text"]) != r["text"]:
            raise EnglishError(f"{r.get('key')}: the text is empty or not NFC")
        if hashlib.sha256((pool_folder / r["picture"]).read_bytes()).hexdigest() != r["sha256"]:
            raise EnglishError(f"{r['picture']} is not the picture the pool lists")
    rows = []
    folder = home / name
    (folder / "pictures").mkdir(parents=True)
    for r in pool:
        shutil.copyfile(pool_folder / r["picture"], folder / r["picture"])
        rows.append({"id": r["id"], "label": f"english:{r['id']}", "text": r["text"], "origin": r["origin"],
                     "key": r.get("key"), "picture": r["picture"], "sha256": r["sha256"]})
    (folder / "lines.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                        encoding="utf-8")
    record = {"name": name, "lines": len(rows), "pool_sha256": hashlib.sha256(data).hexdigest(), "source": source,
              "registered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "package": release.stamp(),
              "view": VIEW}
    (folder / "version.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    registry[name] = {"lines": len(rows), "registered_at": record["registered_at"], "source": source}
    (home / "registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def test_rows(cfg, name):
    home = _tests_home(cfg)
    if name not in _registry(home):
        raise EnglishError(f"{name}: no such English test")
    return _rows(home / name / "lines.jsonl"), home / name


def read(cfg, train_run, name, folder):
    """Read an English test's stored pictures (T view) with a trained model or a soup into an empty folder."""
    from . import loader, reading

    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise EnglishError(f"{folder} is not empty; a read never writes over another")
    rows, home = test_rows(cfg, name)
    model, _view, _says, extra = reading.model_of(cfg, train_run)
    pictures = []
    for r in rows:
        data = (home / r["picture"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != r["sha256"]:
            raise EnglishError(f"{name}: {r['picture']} is not the picture the test lists")
        pictures.append(loader.picture_of_bytes(data, {"view": VIEW}))
    readings = model.read(pictures) if rows else []
    if len(readings) != len(rows):
        raise EnglishError(f"{name}: the model gave {len(readings)} readings for {len(rows)} lines")
    folder.mkdir(parents=True, exist_ok=True)
    record = {"model_sha256": model.hash(), "model": model.name, **extra, "view": VIEW, "english_test": name,
              "lines": len(rows), "read_height": model.read_height(), "package": release.stamp(),
              "train_run": str(train_run)}
    (folder / "reads.jsonl").write_text("".join(
        json.dumps({"id": r["id"], "label": r["label"], "text": r["text"], "read": got}, ensure_ascii=False) + "\n"
        for r, got in zip(rows, readings)), encoding="utf-8")
    (folder / "read.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


# --- English scores -------------------------------------------------------------------------------------------------

def norm(text):
    """NFC and runs of white space as one space; nothing else removed (punctuation and case count)."""
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def _distance(a, b):
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def char_errors(reference, reading):
    """-> (edits, reference characters)."""
    ref = norm(reference)
    return _distance(ref, norm(reading)), len(ref)


def word_errors(reference, reading):
    """-> (word edits, reference words)."""
    ref = norm(reference).split(" ") if norm(reference) else []
    hyp = norm(reading).split(" ") if norm(reading) else []
    return _distance(ref, hyp), len(ref)


def _read_folder(folder):
    folder = Path(folder)
    if not (folder / "read.json").is_file():
        raise EnglishError(f"{folder.name}: no read record")
    return json.loads((folder / "read.json").read_text(encoding="utf-8")), _rows(folder / "reads.jsonl")


def _rate(lines, pick):
    errors = sum(lines[i][0] for i in pick)
    total = sum(lines[i][1] for i in pick)
    return 100.0 * errors / total if total else 0.0


def _per_line(seeds, measure):
    """Per test line: (edits, reference size) summed over a model's seeds, in the test's line order."""
    by_id = {}
    for rows in seeds:
        for r in rows:
            e, n = measure(r["text"], r.get("read"))
            got = by_id.setdefault(r["id"], [0, 0])
            got[0] += e
            got[1] += n
    return by_id


def score(cfg, reads, name):
    """Score English reads ({model: [read folders, one per seed]}) on one English test: character and word error
    rates, each with an interval over lines; each later model against the first, paired by line, for both rates. -> {"text", "record"}."""
    from .scoring import write_readout

    release.require("an English read-out", cfg=cfg)
    loaded = {m: [_read_folder(f) for f in folders] for m, folders in reads.items()}
    test = next(iter(loaded.values()))[0][0]["english_test"]
    for m, folders in reads.items():
        for folder, (record, _) in zip(folders, loaded[m]):
            if record["english_test"] != test:
                raise EnglishError(f"{Path(folder).name} read {record['english_test']}, not {test}")
    lines = [f"english read-out {name} on {test} package {release.stamp()}"]
    chars = {m: _per_line([rows for _, rows in recs], char_errors) for m, recs in loaded.items()}
    words = {m: _per_line([rows for _, rows in recs], word_errors) for m, recs in loaded.items()}
    ids = sorted(next(iter(chars.values())))
    for m in loaded:
        if sorted(chars[m]) != ids:
            raise EnglishError(f"{m}: its reads are not the same lines as the first model's")
    rng = random.Random(SEED)
    draws = [[rng.randrange(len(ids)) for _ in ids] for _ in range(DRAWS)]
    every = list(range(len(ids)))

    def interval(values):
        got = sorted(values)
        return got[int(0.025 * (len(got) - 1))], got[int(0.975 * (len(got) - 1))]

    table = {m: [chars[m][i] for i in ids] for m in loaded}
    wtable = {m: [words[m][i] for i in ids] for m in loaded}
    for m, recs in loaded.items():
        cer, wer = _rate(table[m], every), _rate(wtable[m], every)
        low, high = interval(_rate(table[m], d) for d in draws)
        wlow, whigh = interval(_rate(wtable[m], d) for d in draws)
        lines.append(f"english: {m} CER {cer:.2f} % [{low:.2f}, {high:.2f}], WER {wer:.2f} % [{wlow:.2f}, {whigh:.2f}] "
                     f"on {test} ({len(ids)} lines, {len(recs)} seed(s))")
    names = list(loaded)
    for other in names[1:]:
        first = names[0]
        for what, t in (("", table), ("WER ", wtable)):
            diff = _rate(t[other], every) - _rate(t[first], every)
            low, high = interval(_rate(t[other], d) - _rate(t[first], d) for d in draws)
            verdict = "lower error" if high < 0 else "higher error" if low > 0 else "no difference shown"
            lines.append(f"{other} - {first}: {what}{diff:+.2f} [{low:+.2f}, {high:+.2f}] "
                         f"(lines; {DRAWS:,} draws, seed {SEED}): {verdict}")
    text = "\n".join(lines) + "\n"
    record = {"english_test": test, "models": {m: [rec["model_sha256"] for rec, _ in recs] for m, recs in loaded.items()},
              "package": release.stamp()}
    write_readout(run_folder(cfg, "english_scores", name), text, record)
    return {"text": text, "record": record}
