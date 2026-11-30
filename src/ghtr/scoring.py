"""The one scorer (spec scoring): the Georgian view of a line, character edits by bucket, the pooled score of a test
version's headline, the paired interval over documents (and seeds), the read-out and the best-model record.

The Georgian view: NFC; punctuation (Unicode P*) removed, ⁇ kept; digits and everything in S* (№, +, =, currency
signs) scored as Georgian-document content; "№", "N", "No" before a number become one "№"; ჶ is ფ (ჷ, ჸ stay); Mtavruli
and the five old letters fold (ჳ→ვ, ჲ→ი, ჱ→ე, ჵ→ო, ჴ→ხ: the project's evaluation notes, to be confirmed by the owner);
whitespace trimmed and collapsed. Spaces next to a digit, № or ⁇ cost nothing
and are not counted; a space inside a foreign phrase belongs to that foreign bucket; a ⁇ in the reference matches any
reading there at no cost.
"""
import json
import random
import re
import unicodedata
from importlib.resources import files
from pathlib import Path

from . import __version__, reading, testset
from .roots import records_home, run_folder, write_record

BUCKETS = ("Georgian", "Latin", "Cyrillic")
FOREIGN = ("Latin", "Cyrillic")
DOUBT = "⁇"
DRAWS = 4000          # bootstrap draws, a named value (spec scoring)
SEED = 0              # bootstrap seed, a named value
CARRY = 0.8           # "a few lines carry most of a difference": this share of it
NUMBER_SIGN = re.compile(r"(?:№|\bNo\.?|\bN\.?)\s*(?=\d)")
OLD_LETTERS = {"ჳ": "ვ", "ჲ": "ი", "ჱ": "ე", "ჵ": "ო", "ჴ": "ხ", "ჶ": "ფ"}
FOLD_RULES = ("ჳ", "ჲ", "ჱ", "ჵ", "ჴ")


class ScoreError(Exception):
    pass


# --- The Georgian view ----------------------------------------------------------------------------------------------

def fold(ch):
    code = ord(ch)
    if 0x1C90 <= code <= 0x1CBA:                              # Mtavruli -> Mkhedruli
        return chr(code - 0x1C90 + 0x10D0)
    if 0x1CBD <= code <= 0x1CBF:
        return chr(code - 0x1CBD + 0x10FD)
    return OLD_LETTERS.get(ch, ch)


def view(text):
    text = NUMBER_SIGN.sub("№", unicodedata.normalize("NFC", text or ""))
    kept = "".join(fold(ch) for ch in text if ch == DOUBT or not unicodedata.category(ch).startswith("P"))
    return " ".join(kept.split())


def script(ch):
    code = ord(ch)
    if 0x10A0 <= code <= 0x10FF or 0x1C90 <= code <= 0x1CBF or 0x2D00 <= code <= 0x2D2F:
        return "Georgian"
    if ch.isalpha():
        name = unicodedata.name(ch, "")
        if name.startswith("LATIN"):
            return "Latin"
        if name.startswith("CYRILLIC"):
            return "Cyrillic"
    return None


def neighbours(text, i):
    left = text[i - 1] if i > 0 else ""
    right = text[i + 1] if i + 1 < len(text) else ""
    return left, right


def free_space(text, i):
    """A space next to a digit, № or ⁇ costs nothing (rules c, d)."""
    return text[i] == " " and any(n and (n.isdigit() or n in ("№", DOUBT)) for n in neighbours(text, i))


def bucket(text, i):
    """The bucket of a character: its script, or for a space inside a foreign phrase that foreign script (rule e)."""
    ch = text[i]
    if ch == " ":
        left, right = neighbours(text, i)
        if left and right and script(left) == script(right) and script(left) in FOREIGN:
            return script(left)
        return "Georgian"
    return script(ch) if script(ch) in FOREIGN else "Georgian"


# --- Character edits by bucket --------------------------------------------------------------------------------------

def line_errors(reference, reading_text):
    """{bucket: (errors, characters)} for one line, after the Georgian view of both texts."""
    ref, hyp = view(reference), view(reading_text)
    n, m = len(ref), len(hyp)
    delete = [0 if (ref[i] == DOUBT or free_space(ref, i)) else 1 for i in range(n)]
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
                best = min(range(j + 1), key=lambda k: (cost[i - 1][k], -k))
                options.append((cost[i - 1][best], ("doubt", best)))
            if i > 0 and j > 0 and ref[i - 1] != DOUBT:
                options.append((cost[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]), ("match", None)))
            if i > 0 and ref[i - 1] != DOUBT:
                options.append((cost[i - 1][j] + delete[i - 1], ("delete", None)))
            if j > 0:
                options.append((cost[i][j - 1] + insert[j - 1], ("insert", None)))
            cost[i][j], step[i][j] = min(options, key=lambda o: o[0])
    errors = dict.fromkeys(BUCKETS, 0)
    absorbed = []
    i, j = n, m
    while i or j:
        kind, k = step[i][j]
        if kind == "doubt":
            absorbed.append(j - k)
            i, j = i - 1, k
        elif kind == "match":
            errors[bucket(ref, i - 1)] += ref[i - 1] != hyp[j - 1]
            i, j = i - 1, j - 1
        elif kind == "delete":
            errors[bucket(ref, i - 1)] += delete[i - 1]
            i -= 1
        else:
            errors[bucket(hyp, j - 1)] += insert[j - 1]
            j -= 1
    chars = dict.fromkeys(BUCKETS, 0)
    for i in range(n):
        if delete[i]:
            chars[bucket(ref, i)] += 1
    out = {b: (errors[b], chars[b]) for b in BUCKETS}
    out["absorbed"] = (sum(absorbed), max(absorbed, default=0))
    return out


def known_table():
    return json.loads(files("ghtr").joinpath("scoring_known.json").read_text(encoding="utf-8"))


def check_known():
    """Reproduce every known number before scoring anything new; -> how many."""
    table = known_table()
    for row in table:
        got = line_errors(row["reference"], row["reading"])
        for name, key in (("Georgian", "georgian"), ("Latin", "latin")):
            if got[name] != tuple(row[key]):
                raise ScoreError(f"check: {row['why']} gives {got[name]}, the known number is {tuple(row[key])}")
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
            out[part] = {b: pooled([line[b] for line in lines]) for b in BUCKETS}
            out[part]["lines"] = len(lines)
    return out


def georgian_by_line(rows):
    return {r["id"]: (r["doc"], line_errors(r["text"], r.get("read"))["Georgian"]) for r in rows
            if r["set"] == "headline"}


def interval(first, second, draws, seed, unit="document"):
    """second − first, in score points: a paired bootstrap over documents (or lines), and over seeds when either side
    has more than one; "better" only when the interval excludes 0."""
    a = [georgian_by_line(rows) for rows in first]
    b = [georgian_by_line(rows) for rows in second]
    ids = sorted(a[0])
    groups = {}
    for i in ids:
        groups.setdefault(a[0][i][0] if unit == "document" else i, []).append(i)
    keys = sorted(groups)
    seeds = len(a) > 1 or len(b) > 1
    rng = random.Random(seed)

    def diff(chosen, a_runs, b_runs):
        lines = [i for k in chosen for i in groups[k]]
        return (pooled([run[i][1] for run in b_runs for i in lines]) -
                pooled([run[i][1] for run in a_runs for i in lines]))

    whole = diff(keys, a, b)
    values = []
    for _ in range(draws):
        chosen = [rng.choice(keys) for _ in keys]
        a_runs = [rng.choice(a) for _ in a] if seeds else a
        b_runs = [rng.choice(b) for _ in b] if seeds else b
        values.append(diff(chosen, a_runs, b_runs))
    values.sort()
    low, high = values[int(0.025 * draws)], values[int(0.975 * draws) - 1]
    verdict = "better" if low > 0 else "worse" if high < 0 else "no difference shown"
    units = ("documents and seeds" if seeds else "documents") if unit == "document" else "lines"
    return {"difference": whole, "low": low, "high": high, "verdict": verdict, "units": units,
            "printed": f"{draws:,} draws, seed {seed}"}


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


def fold_counts(version, version_rows):
    """How many headline reference characters each fold rule touches on this test."""
    texts = "".join(unicodedata.normalize("NFC", r["text"]) for r in version_rows if r["set"] == "headline")
    mtavruli = sum(1 for ch in texts if 0x1C90 <= ord(ch) <= 0x1CBF)
    rest = ", ".join(f"{ch}→{OLD_LETTERS[ch]} {texts.count(ch)}" for ch in FOLD_RULES)
    return f"fold on {version}: Mtavruli {mtavruli}, {rest} reference characters"


def held_out(record):
    left = record.get("left_out", [])
    if not left:
        return "none"
    return f"{len(left)} (" + "; ".join(f"{x['label']}: {x['state']} - {x['reason']}" for x in left) + ")"


def trained_on(name, read_record):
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


def readout(cfg, reads, name, test_version=None):
    """Score reads ({model: [read folders, one per seed]}) on one test version; -> {"text", "record"}."""
    lines = [f"check: {check_known()} known numbers reproduced"]
    records = {m: [reading.check_read_file(f) for f in folders] for m, folders in reads.items()}
    version = test_version or next(iter(records.values()))[0]["test_version"]
    for m, folders in reads.items():
        for folder, record in zip(folders, records[m]):
            if record["test_version"] != version:
                raise ScoreError(f"{Path(folder).name} read {record['test_version']}, not {version}")
    home = records_home(cfg, "tests")
    version_rows, version_record = testset.read_version(home, version)
    headline = sum(1 for r in version_rows if r["set"] == "headline")
    lines.append(f"{version}: {headline} headline lines; held out: {held_out(version_record)}")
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
    rows = {m: [rows_of(cfg, f, version_rows) for f in folders] for m, folders in reads.items()}
    for m, seeds in rows.items():
        s = score([r for run in seeds for r in run])
        latin, cyrillic = s["headline"]["Latin"], s["headline"]["Cyrillic"]
        lines.append(f"official: {m} Georgian {s['headline']['Georgian']:.2f} on {version} "
                     f"({s['headline']['lines'] // len(seeds)} headline lines, {len(seeds)} seed(s))"
                     + (f"; Latin {latin:.2f}" if latin is not None else "")
                     + (f"; Cyrillic {cyrillic:.2f}" if cyrillic is not None else ""))
    for m, seeds in rows.items():
        counts = [line_errors(r["text"], r.get("read"))["absorbed"] for run in seeds for r in run
                  if r["set"] == "headline"]
        lines.append(f"{m}: ⁇ absorbed {sum(c[0] for c in counts)} read characters, "
                     f"longest {max((c[1] for c in counts), default=0)}")
    names = list(rows)
    for other in names[1:]:
        iv = interval(rows[names[0]], rows[other], DRAWS, SEED)
        lines.append(f"{other} - {names[0]}: {iv['difference']:+.2f} [{iv['low']:+.2f}, {iv['high']:+.2f}] "
                     f"({iv['units']}; {iv['printed']}): {iv['verdict']}")
        lines.append(breakdown(rows[names[0]][0], rows[other][0])["first"])
    text = "\n".join(lines) + "\n"
    folder = run_folder(cfg, "scores", name)
    (folder / "readout.txt").write_text(text, encoding="utf-8")
    record = {"test_version": version, "models": {m: [r["model_sha256"] for r in recs] for m, recs in records.items()},
              "version": __version__}
    (folder / "readout.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return {"text": text, "record": record}


def update_best(cfg, version, candidate):
    """Keep one best-model record; -> "new best: …", "tie: … and …" or "not better: …", said at once."""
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
