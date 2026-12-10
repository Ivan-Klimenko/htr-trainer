"""The one scorer (spec scoring): the Georgian view of a line, character edits by bucket, the pooled score of a test
version's headline, the paired interval over documents (and seeds), the read-out and the best-model record.

The Georgian view: NFC; punctuation (Unicode P*) removed, ⁇ kept; digits and everything in S* (№, +, =, currency
signs) scored as Georgian-document content; "№", "N", "No" before a number become one "№"; Mtavruli folds to Mkhedruli
(Q17); every out-of-scope character (the script module's scope table) is scored in its group's bucket, never folded
(owner 2026-11-30); whitespace trimmed and collapsed. Spaces next to a digit, № or ⁇ cost nothing
and are not counted; a space inside a foreign phrase belongs to that foreign bucket; a ⁇ in the reference matches any
reading there at no cost.
"""
import hashlib
import json
import random
import re
import unicodedata
from importlib.resources import files
from pathlib import Path

from . import reading, release, testset
from .script import bucket_of, buckets, group_of, is_mtavruli, to_mkhedruli
from .roots import records_home, run_folder, write_record

DOUBT = "⁇"
DRAWS = 4000          # bootstrap draws, a named value (spec scoring)
SEED = 0              # bootstrap seed, a named value
CARRY = 0.8           # "a few lines carry most of a difference": this share of it
NUMBER_SIGN = re.compile(r"(?:№|\bNo\.?|\bN\.?)\s*(?=\d)")


AS_LABELLED_RULE = ("the official score reads each scored test line from the owner's cut exactly as saved, nothing "
                    "added (no end padding, no extra height); a frozen line from its frozen crop; it alone decides best")


class ScoreError(Exception):
    pass


# --- The Georgian view ----------------------------------------------------------------------------------------------

def fold(ch):
    """Mtavruli to Mkhedruli; nothing else is folded (out-of-scope letters are scored as themselves)."""
    return to_mkhedruli(ch)


def view(text):
    text = NUMBER_SIGN.sub("№", unicodedata.normalize("NFC", text or ""))
    kept = "".join(fold(ch) for ch in text if ch == DOUBT or not unicodedata.category(ch).startswith("P"))
    return " ".join(kept.split())


def neighbours(text, i):
    left = text[i - 1] if i > 0 else ""
    right = text[i + 1] if i + 1 < len(text) else ""
    return left, right


def free_space(text, i):
    """A space next to a digit, № or ⁇ costs nothing (rules c, d)."""
    return text[i] == " " and any(n and (n.isdigit() or n in ("№", DOUBT)) for n in neighbours(text, i))


def bucket(text, i):
    """The bucket of a character (from the scope table); a space between two letters of one out-of-scope group belongs
    to that group (rule e)."""
    ch = text[i]
    if ch == " ":
        left, right = neighbours(text, i)
        if left and right and bucket_of(group_of(left)) == bucket_of(group_of(right)) != "Georgian":
            return bucket_of(group_of(left))
        return "Georgian"
    return bucket_of(group_of(ch))


# --- Character edits by bucket --------------------------------------------------------------------------------------

def align(ref, hyp):
    """The cheapest edit alignment of two viewed texts; -> (steps, cost). A step is "match", "delete", "insert" or
    ("doubt", k): the reference's ⁇ takes the reading's characters from k on."""
    n, m = len(ref), len(hyp)
    delete = [deletion_cost(ref, i) for i in range(n)]
    insert = [0 if free_space(hyp, j) else 1 for j in range(m)]
    inf = float("inf")
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    step = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0
    for i in range(n + 1):
        for j in range(m + 1):
            if i == 0 and j == 0:
                continue
            options = []
            if i > 0 and ref[i - 1] == DOUBT:
                best = min(range(j + 1), key=lambda k: (cost[i - 1][k], -k))     # the least absorbed, on a tie
                options.append((cost[i - 1][best], ("doubt", best)))
            if i > 0 and j > 0 and ref[i - 1] != DOUBT:
                options.append((cost[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]), ("match", None)))
            if i > 0 and ref[i - 1] != DOUBT:
                options.append((cost[i - 1][j] + delete[i - 1], ("delete", None)))
            if j > 0:
                options.append((cost[i][j - 1] + insert[j - 1], ("insert", None)))
            cost[i][j], step[i][j] = min(options, key=lambda o: o[0])
    steps, i, j = [], n, m
    while i or j:
        kind, k = step[i][j]
        steps.append((kind, i, j, k))
        i, j = (i - 1, k) if kind == "doubt" else (i - 1, j - 1) if kind == "match" else (i - 1, j) \
            if kind == "delete" else (i, j - 1)
    return list(reversed(steps)), cost[n][m]


def deletion_cost(ref, i):
    return 0 if (ref[i] == DOUBT or free_space(ref, i)) else 1


def charge(ref, hyp, steps):
    """Each error to its bucket (the reference character's, or an inserted character's script), and what ⁇ took."""
    errors, absorbed = dict.fromkeys(buckets(), 0), []
    for kind, i, j, k in steps:
        if kind == "doubt":
            absorbed.append(j - k)
        elif kind == "match":
            errors[bucket(ref, i - 1)] += ref[i - 1] != hyp[j - 1]
        elif kind == "delete":
            errors[bucket(ref, i - 1)] += deletion_cost(ref, i - 1)
        else:
            errors[bucket(hyp, j - 1)] += 0 if free_space(hyp, j - 1) else 1
    return {"errors": errors, "absorbed": (sum(absorbed), max(absorbed, default=0))}


def count_chars(ref):
    """The reference characters that count, by bucket (not ⁇, not a free space)."""
    chars = dict.fromkeys(buckets(), 0)
    for i in range(len(ref)):
        if deletion_cost(ref, i):
            chars[bucket(ref, i)] += 1
    return chars


def line_errors(reference, reading_text):
    """{bucket: (errors, characters)} for one line after the Georgian view of both texts, and "absorbed"."""
    ref, hyp = view(reference), view(reading_text)
    steps, _ = align(ref, hyp)
    charged, chars = charge(ref, hyp, steps), count_chars(ref)
    out = {b: (charged["errors"][b], chars[b]) for b in buckets()}
    out["absorbed"] = charged["absorbed"]
    return out


def known_table():
    return json.loads(files("ghtr").joinpath("scoring_known.json").read_text(encoding="utf-8"))


def check_known():
    """Reproduce every known number before scoring anything new; -> how many."""
    table = known_table()
    for row in table:
        got = line_errors(row["reference"], row["reading"])
        for name in buckets():
            known = tuple(row["buckets"].get(name, (0, 0)))
            if got[name] != known:
                raise ScoreError(f"check: {row['why']} gives {got[name]}, the known number is {known}")
    return len(table)


# --- Scores and intervals -------------------------------------------------------------------------------------------

def pooled(per_line):
    """100 × (1 − Σ errors ÷ Σ characters) over lines' (errors, characters)."""
    errors = sum(e for e, _ in per_line)
    chars = sum(c for _, c in per_line)
    return 100.0 * (1 - errors / chars) if chars else None


def score(rows):
    """The headline (Georgian, with foreign words beside it) and the foreign set, by the version's sets."""
    out = {}
    for part in ("headline", "foreign"):
        lines = [line_errors(r["text"], r.get("read")) for r in rows if r["set"] == part]
        if lines or part == "headline":
            out[part] = {b: pooled([line[b] for line in lines]) for b in buckets()}
            out[part]["lines"] = len(lines)
    return out


def georgian_by_line(rows):
    return {r["id"]: (r["doc"], line_errors(r["text"], r.get("read"))["Georgian"]) for r in rows
            if r["set"] == "headline"}


def interval(first, second, draws, seed, unit="document"):
    """second − first, in score points: a paired bootstrap over documents (or lines), and over seeds when either side
    has more than one; "better" only when the interval excludes 0. Every run must hold the same lines; a draw whose
    lines hold no scored character is drawn again (and counted)."""
    a = [georgian_by_line(rows) for rows in first]
    b = [georgian_by_line(rows) for rows in second]
    every = set.intersection(*(set(run) for run in a + b))
    for run in a + b:
        extra = sorted(set(run) - every)
        if extra:
            raise ScoreError(f"interval: line {extra[0]} is not in every run")
    ids = sorted(every)
    groups = {}
    for i in ids:
        groups.setdefault(a[0][i][0] if unit == "document" else i, []).append(i)
    keys = sorted(groups)
    seeds = len(a) > 1 or len(b) > 1
    rng = random.Random(seed)

    def diff(chosen, a_runs, b_runs):
        lines = [i for k in chosen for i in groups[k]]
        after = pooled([run[i][1] for run in b_runs for i in lines])
        before = pooled([run[i][1] for run in a_runs for i in lines])
        return None if after is None or before is None else after - before

    whole = diff(keys, a, b)
    values, redrawn = [], 0
    while len(values) < draws:
        chosen = [rng.choice(keys) for _ in keys]
        a_runs = [rng.choice(a) for _ in a] if seeds else a
        b_runs = [rng.choice(b) for _ in b] if seeds else b
        value = diff(chosen, a_runs, b_runs)
        if value is None:
            redrawn += 1
            if redrawn > 10 * draws:
                raise ScoreError("interval: almost every draw holds no scored character")
            continue
        values.append(value)
    values.sort()
    low, high = values[int(0.025 * draws)], values[int(0.975 * draws) - 1]
    verdict = "better" if low > 0 else "worse" if high < 0 else "no difference shown"
    units = ("documents and seeds" if seeds else "documents") if unit == "document" else "lines"
    printed = f"{draws:,} draws, seed {seed}" + (f"; {redrawn} draws redrawn (no scored characters)" if redrawn else "")
    return {"difference": whole, "low": low, "high": high, "verdict": verdict, "units": units, "printed": printed,
            "redrawn": redrawn}


def breakdown(first, second):
    """Per line and per part, and a first sentence when a few lines carry most of the difference."""
    a, b = georgian_by_line(first), georgian_by_line(second)
    lines = [{"id": i, "doc": a[i][0], "first": a[i][1][0], "second": b[i][1][0], "difference": b[i][1][0] - a[i][1][0]}
             for i in sorted(a)]
    total = sum(x["difference"] for x in lines)
    parts = {"headline": {"lines": len(lines), "difference": total}}
    first_sentence = "the difference is spread over many lines."
    if total:
        by_doc = {}
        for x in lines:
            by_doc.setdefault(x["doc"], []).append(x)
        doc, members = max(by_doc.items(), key=lambda kv: abs(sum(x["difference"] for x in kv[1])))
        share = sum(x["difference"] for x in members) / total
        carriers = [x for x in members if x["difference"]]
        if share >= CARRY:
            first_sentence = f"{len(carriers)} lines of {doc} carry {round(100 * share)}% of the difference."
        else:
            top = sorted(lines, key=lambda x: -abs(x["difference"]))[:10]
            top_share = sum(x["difference"] for x in top) / total
            if top_share >= CARRY:
                first_sentence = f"{len(top)} lines carry {round(100 * top_share)}% of the difference."
    return {"lines": lines, "parts": parts, "first": first_sentence}


# --- The read-out ---------------------------------------------------------------------------------------------------

def rows_of(cfg, folder, version_rows):
    """A read's rows joined with the version's lines (a line without a reading reads as empty)."""
    reads = {}
    for text in (Path(folder) / "reads.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(text)
        reads[row["id"]] = row["read"]
    by_id = {r["id"]: r for r in version_rows}
    unknown = sorted(set(reads) - set(by_id))
    if unknown:
        raise ScoreError(f"{Path(folder).name} reads a line the version does not have: {unknown[0]}")
    return [{**r, "read": reads.get(r["id"])} for r in version_rows]


def latin_on_georgian(rows):
    """Latin letters a model wrote on headline lines whose label holds no Latin letter (owner 2026-12-10: the bar "no
    Latin letters on Georgian lines"). -> {"letters", "lines": [labels]}."""
    letters, lines = 0, []
    for r in rows:
        if r.get("set") != "headline" or any(group_of(ch) == "Latin" for ch in r["text"]):
            continue
        n = sum(1 for ch in (r.get("read") or "") if group_of(ch) == "Latin")
        if n:
            letters += n
            lines.append(r["label"])
    return {"letters": letters, "lines": lines}


def latin_on_georgian_line(model, seeds, shown=10):
    """The read-out's line for one model: letters added up over its seeds, each line named once."""
    per_seed = [latin_on_georgian(run) for run in seeds]
    letters = sum(g["letters"] for g in per_seed)
    named = list(dict.fromkeys(x for g in per_seed for x in g["lines"]))
    text = f"{model}: Latin letters written on Georgian lines {letters}"
    if len(seeds) > 1:
        text += f" over {len(seeds)} seeds"
    if named:
        k = len(named)
        more = f" and {k - shown} more" if k > shown else ""
        text += f" ({k} line{'s' if k != 1 else ''}: {', '.join(named[:shown])}{more})"
    return text


def fold_counts(version, version_rows):
    """How many headline reference characters the Mtavruli fold touches on this test."""
    texts = "".join(unicodedata.normalize("NFC", r["text"]) for r in version_rows if r["set"] == "headline")
    return f"fold on {version}: Mtavruli {sum(1 for ch in texts if is_mtavruli(ch))} reference characters"


def held_out(record):
    left = record.get("left_out", [])
    if not left:
        return "none"
    return f"{len(left)} (" + "; ".join(f"{x['label']}: {x['state']} - {x['reason']}" for x in left) + ")"


def trained_on(name, read_record):
    """What a read model trained on: a training run's set and card, or a soup's members and the view it reads in."""
    soup = read_record.get("soup")
    if soup:
        return (f"{name} is the soup {soup['name']} of {', '.join(soup['members'])}, view {read_record['view']} "
                f"(from {soup['view_from']})")
    receipt = json.loads((Path(read_record["train_run"]) / "receipt.json").read_text(encoding="utf-8"))
    return (f"{name} trained on {receipt['trainset']} ({receipt['rows']['real']} rows, {receipt['rows']['samples']} "
            f"samples per pass), card {receipt['card']}, view {read_record['view']}")


def register_choice(cfg, version, model_sha256):
    """The models scored on a version, so a read-out can say how many choices were made on these lines."""
    path = records_home(cfg, "scores_registry.json")
    registry = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"scored": []}
    if {"test_version": version, "model_sha256": model_sha256} not in registry["scored"]:
        registry["scored"].append({"test_version": version, "model_sha256": model_sha256})
        write_record(path, (json.dumps(registry, indent=1) + "\n").encode("utf-8"))
    return sum(1 for x in registry["scored"] if x["test_version"] == version)


def no_labelled_counts(records):
    """{set: count} of rows read without a labelled cut, as the reads recorded them (the first read of each model;
    every read of one version counts the same rows)."""
    out = {}
    for recs in records.values():
        for set_name, n in (recs[0].get("no_labelled_cut") or {}).items():
            out[set_name] = max(out.get(set_name, 0), n)
    return dict(sorted(out.items()))


def readout(cfg, reads, name, test_version=None):
    """Score reads ({model: [read folders, one per seed]}) on one test version; -> {"text", "record"}."""
    release.require("an official read-out", cfg=cfg)
    records = {m: [reading.check_read_file(f) for f in folders] for m, folders in reads.items()}
    for recs in records.values():
        if any(record.get("official", True) is False for record in recs):     # older reads have no field: official
            raise ScoreError("not official: the official score reads the test as labelled")
    version = test_version or next(iter(records.values()))[0]["test_version"]
    if testset.is_built(records_home(cfg, "tests"), version):
        raise ScoreError(f"{version} is built, not registered")
    lines = [f"read-out {name} on {version} package {release.stamp()}",
             f"check: {check_known()} known numbers reproduced"]
    for m, folders in reads.items():
        for folder, record in zip(folders, records[m]):
            if record["test_version"] != version:
                raise ScoreError(f"{Path(folder).name} read {record['test_version']}, not {version}")
    home = records_home(cfg, "tests")
    version_rows, version_record = testset.read_version(home, version)
    headline = sum(1 for r in version_rows if r["set"] == "headline")
    lines.append(f"{version}: {headline} headline lines; held out: {held_out(version_record)}")
    unlabelled = no_labelled_counts(records)
    if unlabelled:                                   # read as saved outside the headline, never called as labelled
        lines.append("no labelled cut (read as saved): " + ", ".join(f"{s} {n}" for s, n in unlabelled.items()))
    lines += [trained_on(m, recs[0]) for m, recs in records.items()]
    choices = 0
    for recs in records.values():
        for record in recs:
            choices = register_choice(cfg, version, record["model_sha256"])
    lines.append(f"choices made on these lines: {choices} models scored on {version} (best of {choices})")
    lines.append(fold_counts(version, version_rows))
    views = {m: recs[0]["view"] for m, recs in records.items()}
    if len(set(views.values())) > 1:
        lines.append("views differ: " + ", ".join(f"{m} {v}" for m, v in views.items()))
    trained = {m: recs[0].get("train_config_sha256") for m, recs in records.items()}
    if len(set(trained.values())) > 1:              # said plainly: the runs did not share one configuration
        lines.append("the runs were trained under different configurations: "
                     + ", ".join(f"{m} {(sha or 'not recorded')[:12]}" for m, sha in trained.items()))
    rows = {m: [rows_of(cfg, f, version_rows) for f in folders] for m, folders in reads.items()}
    for m, seeds in rows.items():
        s = score([r for run in seeds for r in run])
        beside = "".join(f"; {b} {s['headline'][b]:.2f}" for b in buckets()[1:] if s["headline"][b] is not None)
        lines.append(f"official: {m} Georgian {s['headline']['Georgian']:.2f} on {version} "
                     f"({s['headline']['lines'] // len(seeds)} headline lines, {len(seeds)} seed(s)){beside}")
    for m, seeds in rows.items():
        counts = [line_errors(r["text"], r.get("read"))["absorbed"] for run in seeds for r in run
                  if r["set"] == "headline"]
        lines.append(f"{m}: ⁇ absorbed {sum(c[0] for c in counts)} read characters, "
                     f"longest {max((c[1] for c in counts), default=0)}")
        lines.append(latin_on_georgian_line(m, seeds))
    names = list(rows)
    for other in names[1:]:
        iv = interval(rows[names[0]], rows[other], DRAWS, SEED)
        lines.append(f"{other} - {names[0]}: {iv['difference']:+.2f} [{iv['low']:+.2f}, {iv['high']:+.2f}] "
                     f"({iv['units']}; {iv['printed']}): {iv['verdict']}")
        lines.append(breakdown(rows[names[0]][0], rows[other][0])["first"])
    text = "\n".join(lines) + "\n"
    record = {"test_version": version, "models": {m: [r["model_sha256"] for r in recs] for m, recs in records.items()},
              "package": release.stamp(),
              "config": {"path": str(cfg.path), "sha256": hashlib.sha256(cfg.path.read_bytes()).hexdigest()},
              "trained_under": trained}
    write_readout(run_folder(cfg, "scores", name), text, record)
    return {"text": text, "record": record}


def write_readout(folder, text, record):
    """The one writer of a score table: it refuses a table or record that names no package version."""
    package = record.get("package")
    first = text.split("\n", 1)[0]
    if not package or not first.endswith(f" package {package}"):
        raise ScoreError("the score table names no package version; it is not written")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "readout.txt").write_text(text, encoding="utf-8")
    (folder / "readout.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


def update_best(cfg, version, candidate):
    """Keep one best-model record; -> "new best: …", "tie: … and …" or "not better: …", said at once."""
    release.require("the best-model record", cfg=cfg)
    if candidate.get("card"):
        from . import cards

        if cards.approved_unseen(cfg, candidate["card"]):
            raise ScoreError(f"{candidate['card']} was approved unseen; it becomes best only after the owner approves "
                             "it seen")
    path = records_home(cfg, "best_model.json")
    keep = {"name": candidate["name"], "model_sha256": candidate["model_sha256"], "test_version": version,
            "rows": candidate["rows"]}
    if not path.is_file():
        write_record(path, (json.dumps(keep, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        return f"new best: {candidate['name']}"
    best = json.loads(path.read_text(encoding="utf-8"))
    iv = interval(best["rows"], candidate["rows"], DRAWS, SEED)
    said = f"{iv['difference']:+.2f} [{iv['low']:+.2f}, {iv['high']:+.2f}], {iv['printed']}"
    if iv["verdict"] == "better":
        write_record(path, (json.dumps(keep, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
        return f"new best: {candidate['name']}"
    if iv["verdict"] == "no difference shown":
        return f"tie: {candidate['name']} and {best['name']} ({said}); the record keeps {best['name']}"
    return f"not better: {candidate['name']} ({said}); the best stays {best['name']}"
