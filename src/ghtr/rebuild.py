"""The training set's rebuild check (spec training-set: The plan is what the trainer reads; release 5).

A written set is rebuilt in memory with the installed code (trainset.build, the rows logic unchanged) on its own
catalogue build (the catalogue run whose build time its plan records) and the values its plan records, and every row and
validation row is compared field by field with the stored files. Nothing is written. The rebuild also gives each
left-out line its reason, for inspection.
"""
import json
from datetime import datetime

from .roots import existing_run, runs_of

FIELDS = ("id", "text", "mask", "doubt", "label_source", "method", "weight", "weight_name", "cut", "picture_sha256")
SHOWN = 10


class RebuildError(Exception):
    pass


def own_catalogue(cfg, name):
    """(the set's plan, its own catalogue run folder), found by the build time its plan records."""
    plan = json.loads((existing_run(cfg, "trainsets", name) / "plan.json").read_text(encoding="utf-8"))
    built_at = plan["catalogue"]["built_at"]
    for folder in runs_of(cfg, "catalogue"):
        path = folder / "build.json"
        if path.is_file() and json.loads(path.read_text(encoding="utf-8")).get("built_at") == built_at:
            return plan, folder
    raise RebuildError(f"{name}: its catalogue build (built at {built_at}) is not in the output root")


def rebuild(cfg, name, workers=1):
    """The set rebuilt in memory: -> (its plan, its catalogue folder, the catalogue, the rebuilt TrainingSet)."""
    from . import trainset
    from .catalogue import read_build

    plan, folder = own_catalogue(cfg, name)
    built = read_build(folder)
    if plan.get("methods_attached_at_set_time"):    # release 19: the methods the set took at set time, again
        trainset.attach_methods_after(cfg, built, only=plan["methods_attached_at_set_time"])
    params = dict(plan["params"])
    if "card" in plan:
        params.update({"card": plan["card"], "card_sha256": plan["card_sha256"]})
    reference = (plan.get("against_reference") or {}).get("reference")
    ts = trainset.build(cfg, built, name, params, datetime.fromisoformat(plan["built_at"]), reference, workers=workers)
    return plan, folder, built, ts


def stored(cfg, name, file):
    path = existing_run(cfg, "trainsets", name) / file
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x] if path.is_file() else []


def differences(cfg, name, ts):
    """Every differing row: [(label, what)], rows and validation rows by id."""
    out = []
    for file, rebuilt in (("rows.jsonl", ts.rows), ("validation.jsonl", ts.validation)):
        old = {r["id"]: r for r in stored(cfg, name, file)}
        new = {r["id"]: r for r in rebuilt}
        for line_id in sorted(set(old) | set(new)):
            a, b = old.get(line_id), new.get(line_id)
            label = (a or b).get("label", line_id)
            if a is None:
                out.append((label, f"only in the rebuild ({file})"))
                continue
            if b is None:
                out.append((label, f"only in the stored set ({file})"))
                continue
            fields = [f for f in FIELDS if a.get(f) != b.get(f)]
            if fields:
                shown = "; ".join(f"{f} (stored {a.get(f)!r}, rebuilt {b.get(f)!r})" for f in fields)
                out.append((label, shown))
    return out


CHANGED_RECORDS = 3                    # rows differ and the records they were built from changed: not a stop


def changed_records(cfg, plan):
    """The recorded files that differ today (changed, appeared or gone), or None for a plan that records none."""
    from .trainset import inputs_read

    built = plan.get("inputs_read")
    if built is None:
        return None
    now = inputs_read(cfg)
    return sorted(name for name in set(built) | set(now) if built.get(name) != now.get(name))


def check(cfg, name, workers=1):
    """-> (the lines to print, the exit code): rows identical (0); rows that differ under the same records (2, a
    stop); rows that differ after some records changed (CHANGED_RECORDS, naming them); a plan that records no files
    cannot tell the cause (2)."""
    plan, folder, _, ts = rebuild(cfg, name, workers)
    found = differences(cfg, name, ts)
    if not found:
        return [f"{name}: rows identical ({len(ts.rows)} rows, {len(ts.validation)} validation rows) on catalogue "
                f"build {folder.name}"], 0
    changed = changed_records(cfg, plan)
    if changed is None:
        head, code = (f"{name}: this set's plan does not record its records files: the cause of a difference cannot "
                      "be told"), 2
    elif changed:
        head, code = f"{name}: rows differ; these records changed since the set was built: {', '.join(changed)}", \
            CHANGED_RECORDS
    else:
        head, code = f"{name}: rows differ under the same records", 2
    lines = [head, f"{name}: {len(found)} row{' differs' if len(found) == 1 else 's differ'} from a rebuild on "
                   f"catalogue build {folder.name}"]
    lines += [f"  {label}: {what}" for label, what in found[:SHOWN]]
    if len(found) > SHOWN:
        lines.append(f"  ... and {len(found) - SHOWN} more")
    return lines, code
