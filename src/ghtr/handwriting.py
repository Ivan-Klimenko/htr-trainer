"""The handwriting-versus-print check's evaluation (spec document-tags).

The owner labelled lines handwritten, not handwritten or mixed. The bars are on the random 90 only: a check keeps
≥ 90 % of the handwritten and mixed lines (the owner kept mixed lines, 2026-11-30, read from the records file
`handwriting.toml`) and admits ≤ 10 % of the others. The 30 chosen lines (picked where the old filter fired) are shown
beside, never pooled. Rates come with 95 % Wilson intervals; when a bar is met by the point rate only, the words say
so. These lines have been seen before: every evaluation is logged with its candidate and threshold
(`handwriting_evaluations.jsonl`) and counted, and a changed threshold is a new candidate. A check is adopted only by
the owner's decision record citing an evaluation; this module never adopts one.
"""
import json
import math
import tomllib

from . import ledger
from .roots import RecordChanged, append_record, records_home
from .split import SplitError, check_source

KEPT_BAR, ADMITTED_BAR = 0.90, 0.10      # bars fixed 2026-11-29 (spec document-tags)
RULES = ("keep", "keep out")
Z = 1.959964                             # 95 %


class HandwritingError(Exception):
    pass


def wilson(k, n):
    if n == 0:
        return [0.0, 1.0]
    p, z2 = k / n, Z * Z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return [round(max(0.0, centre - half), 6), round(min(1.0, centre + half), 6)]


def mixed_rule(cfg):
    path = records_home(cfg, "handwriting.toml")
    row = tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if row.get("mixed") not in RULES:
        raise HandwritingError("the rule for mixed lines is undecided (no 'mixed' in handwriting.toml); no verdict")
    home = records_home(cfg, "ledger")
    count = len(ledger.read(home)) if home.is_dir() else 0
    try:
        check_source("the rule for mixed lines", row.get("source"), records_home(cfg, "decisions"), count)
    except SplitError as e:
        raise HandwritingError(str(e)) from None
    return row["mixed"]


def part(verdicts, labels, rule):
    """One part's counts: each label's row, and the kept / admitted sides by the rule for mixed lines."""
    by = {name: [verdicts[line] for line, label in labels.items() if label == name]
          for name in ("handwritten", "not handwritten", "mixed")}
    kept_side = by["handwritten"] + (by["mixed"] if rule == "keep" else [])
    other_side = by["not handwritten"] + (by["mixed"] if rule == "keep out" else [])
    kept, admitted = sum(kept_side), sum(other_side)
    return {"handwritten": {"n": len(by["handwritten"]), "kept": sum(by["handwritten"])},
            "not handwritten": {"n": len(by["not handwritten"]), "admitted": sum(by["not handwritten"])},
            "mixed": {"n": len(by["mixed"]), "kept": sum(by["mixed"]), "not kept": len(by["mixed"]) - sum(by["mixed"])},
            "kept": {"n": len(kept_side), "kept": kept, "rate": round(kept / len(kept_side), 6) if kept_side else 0.0,
                     "interval": wilson(kept, len(kept_side))},
            "admitted": {"n": len(other_side), "admitted": admitted,
                         "rate": round(admitted / len(other_side), 6) if other_side else 0.0,
                         "interval": wilson(admitted, len(other_side))}}


def words(random):
    kept, admitted = random["kept"], random["admitted"]
    out = []
    if kept["rate"] < KEPT_BAR:
        out.append(f"the kept bar is not met: {kept['rate']:.1%} of {kept['n']} lines")
    elif kept["interval"][0] < KEPT_BAR:
        out.append(f"the kept bar is met by the point rate only: the interval's lower end is {kept['interval'][0]:.1%}")
    if admitted["rate"] > ADMITTED_BAR:
        out.append(f"the admitted bar is not met: {admitted['rate']:.1%} of {admitted['n']} lines")
    elif admitted["interval"][1] > ADMITTED_BAR:
        out.append(f"the admitted bar is met by the point rate only: the interval's upper end is "
                   f"{admitted['interval'][1]:.1%}")
    return out


def evaluate(cfg, candidate, verdicts, parts, baseline=None):
    """candidate {name, threshold}; verdicts {line: kept as handwriting}; parts {"random": {line: label}, "chosen":
    {…}}; baseline: the old filter's verdicts, shown beside. -> the evaluation, logged."""
    rule = mixed_rule(cfg)
    random = part(verdicts, parts["random"], rule)
    log = records_home(cfg, "handwriting_evaluations.jsonl")
    earlier = log.read_text(encoding="utf-8").splitlines() if log.is_file() else []
    out = {"candidate": f"{candidate['name']}@{candidate['threshold']}", "threshold": candidate["threshold"],
           "evaluations_so_far": len(earlier) + 1, "mixed_rule": rule, "random": random,
           "chosen": part(verdicts, parts["chosen"], rule),
           "baseline": {"random": part(baseline, parts["random"], rule)} if baseline else None,
           "bars": {"kept": KEPT_BAR, "admitted": ADMITTED_BAR},
           "meets_bars": random["kept"]["rate"] >= KEPT_BAR and random["admitted"]["rate"] <= ADMITTED_BAR,
           "words": words(random), "adopt": "only by the owner's decision record citing this file"}
    try:
        append_record(log, (json.dumps(out, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))
    except RecordChanged as e:
        raise HandwritingError(str(e)) from None
    return out
