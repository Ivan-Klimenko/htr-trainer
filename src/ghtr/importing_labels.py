"""The machine-labels import (spec labels): the last approved set's rows as readings of one method, with provenance.

Inputs are carried files listed in the import input's import.toml (path, sha256): `p2f_mix` (the rows the approved run
trained on: stem, text, mask_spans; repeat copies __rN included) and `p2f_rules` (per stem: the builder's rule, the
cut kind it used and the writer). Cuts come from a written catalogue build. Written once: machine_labels/<file>, the
method entry in label_methods.toml, its decision record, and the listing under the output root.
"""
import hashlib
import json
import re
import tomllib
from datetime import datetime

from . import catalogue, ledger
from .importing import ImportStopped
from .pages_layout import manifest_rows
from .roots import check_input, records_home, run_folder
from .split import load as load_split

METHOD = "p2f/1"
FILE = "p2f_1.jsonl"
WORDS = ("labels decided by the P2 builder (arbiter, or a base label kept by a named guard); per-row agreement was not "
         "kept, so the weak-agreement rule cannot be applied to them and was applied by that builder")
REPEAT = re.compile(r"__r\d+$")


def carried(cfg, name):
    """A carried input's rows, its bytes checked against import.toml."""
    folder = check_input(cfg, "import", "read")
    listed = tomllib.loads((folder / "import.toml").read_text(encoding="utf-8"))["files"]
    if name not in listed:
        raise ImportStopped(f"{name}: not listed in import.toml")
    path = folder / listed[name]["path"]
    data = path.read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != listed[name]["sha256"]:
        raise ImportStopped(f"{path.name}: sha256 {found} is not the one import.toml lists")
    return [json.loads(x) for x in data.decode("utf-8").splitlines() if x.strip()], listed[name]


def carried_text(cfg, name):
    """A carried text input, its bytes checked against import.toml."""
    folder = check_input(cfg, "import", "read")
    listed = tomllib.loads((folder / "import.toml").read_text(encoding="utf-8"))["files"]
    if name not in listed:
        raise ImportStopped(f"{name}: not listed in import.toml")
    data = (folder / listed[name]["path"]).read_bytes()
    if hashlib.sha256(data).hexdigest() != listed[name]["sha256"]:
        raise ImportStopped(f"{listed[name]['path']}: sha256 is not the one import.toml lists")
    return data.decode("utf-8")


def key_of(stem):
    parts = stem.split("__")
    return f"{parts[-3]}/{parts[-2]}/{parts[-1]}", parts[-3]


def cut_for(line, kind, made_before):
    """(cut, None) or (None, why): the layout's cut for the builder's own cut, else the owner's latest fix saved
    before the set was made."""
    if str(kind).startswith("owner fix"):
        fixes = [c for c in line["cuts"] if str(c["by"]).startswith("ledger") and c["from"] < made_before]
        if not fixes:
            return None, "no owner fix of the line saved before the set was made"
        return fixes[-1]["cut"], None
    layout = [c for c in line["cuts"] if c["by"] == "layout"]
    return (layout[-1]["cut"], None) if layout else (None, "the line has no layout cut")


def import_labels(cfg, name, catalogue_run, made_before, owner_words, lines="p2f_mix", only=None, method=METHOD,
                  file=FILE, roles="training"):
    """-> the summary; writes the labels, the method entry, its decision and the listing."""
    out_folder = check_input(cfg, "machine_labels", "read")
    target = out_folder / file
    if target.exists():
        raise ImportStopped(f"{file} exists; machine labels are written once")
    from .split import TRAINING_ROLES as TRAINS, VALIDATION_ROLES

    allowed = {"training": TRAINS, "validation": VALIDATION_ROLES}.get(roles)
    if allowed is None:
        raise ImportStopped(f"--roles {roles!r}: training or validation")
    from .owner_sources import owner_words_file

    if not owner_words or not owner_words_file(cfg, owner_words).is_file():
        raise ImportStopped(f"the labels rest on the owner's words: no owner's words {owner_words!r} in "
                            "records/owner_words")
    made_before = ledger.to_utc(made_before, "--made-before")
    mix, mix_entry = carried(cfg, lines)
    rules = {r["stem"]: r for r in carried(cfg, "p2f_rules")[0]} if lines == "p2f_mix" else {}
    if only:
        wanted = {x.strip() for x in carried_text(cfg, only).splitlines() if x.strip()}
        mix = [r for r in mix if REPEAT.sub("", r["stem"]) in wanted]
    built = catalogue.read_build(catalogue_run)
    lines = {x["label"]: x for x in built.lines.values()}
    with_manifest = manifest_rows(cfg) is not None
    count = built.record["ledger_count"]
    split = load_split(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), count)
    folded, firsts = {}, {}
    for r in mix:
        base = REPEAT.sub("", r["stem"])
        entry = folded.setdefault(base, {"repeats": 0, "row": None})
        if base == r["stem"]:
            entry["row"] = r
        else:
            entry["repeats"] += 1
            firsts.setdefault(base, r)
    rows, listed = [], []
    for base, entry in sorted(folded.items()):
        row = entry["row"] or firsts[base]
        rule = rules.get(base, {"rule": "a row of the run outside the builder's rows", "cut": "chain", "writer": None})
        key, doc = key_of(base)
        line = lines.get(key)
        role = line["role"] if line else split.role(doc)
        if with_manifest and doc not in split.rows:
            listed.append({"stem": base, "why": "its document is not in the split"})
            continue
        if role not in allowed:
            listed.append({"stem": base, "why": f"its document's role is {role}"})
            continue
        if line is None:
            listed.append({"stem": base, "why": "no such line in the catalogue"})
            continue
        cut, why = cut_for(line, rule.get("cut"), made_before)
        if why:
            listed.append({"stem": base, "why": why})
            continue
        reading = {"line": key, "cut": cut, "method": method, "text": row.get("text", row.get("label")),
                   "agreement": None,
                   "doubt": row.get("mask_spans") or [], "writer": rule.get("writer"), "guard": "kept",
                   "rule": rule["rule"], "repeats": entry["repeats"], "stem": base}
        if base.startswith("teacher__"):                 # the old builder weighted teacher-page rows as owner rows
            reading["rule"] = "a teacher-page row (an owner row of the old builder)"
        if rule["rule"] == "owner" or base.startswith("teacher__"):
            reading["owner_row"] = True
        rows.append(reading)
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")
    report = run_folder(cfg, "import", name)
    (report / "listed.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in listed),
                                         encoding="utf-8")
    out_folder.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    (report / "provenance.json").write_text(json.dumps({
        "what": f"the approved run's rows ({lines}{', only ' + only if only else ''}) as machine labels of method {method}", "made": datetime.now().isoformat(),
        "chosen_by": "the sessions under the owner's words, not yet seen by the owner; pending their review",
        "rests_on": f"owner_words:{owner_words}", "inputs": {"p2f_mix": mix_entry, "made_before": made_before}},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    methods = records_home(cfg, "label_methods.toml")
    text = methods.read_text(encoding="utf-8") if methods.exists() else ""
    if f'[methods."{method}"]' in text:
        raise ImportStopped(f"label method {method} is already listed")
    q = lambda v: json.dumps(v, ensure_ascii=False)       # noqa: E731
    methods.write_text(text + ("\n" if text else "") + f'[methods."{method}"]\nkind = "base"\nthreshold = 0.0\n'
                       f"threshold_source = {q(WORDS)}\nchanges = {q(['no per-row agreement'])}\n"
                       f'source = "owner_words:{owner_words}"\npending = true\nfiles = {{ {q(file)} = "{hashlib.sha256(data).hexdigest()}" }}\n',
                       encoding="utf-8")
    owner = sum(1 for r in rows if r.get("owner_row"))
    masked = sum(1 for r in rows if r["doubt"])
    reps = sum(e["repeats"] for e in folded.values())
    summary = (f"machine labels {name}: {len(rows)} lines ({owner} owner row{'s' if owner != 1 else ''}, {masked} "
               f"masked), {reps} repeat{'s' if reps != 1 else ''} folded, {len(listed)} listed")
    (report / "summary.txt").write_text(summary + "\n", encoding="utf-8")
    return summary
