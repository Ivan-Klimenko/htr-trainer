"""Training sets (spec training-set, labels): built from a catalogue build with the card's values, written once, and
checked through the trainer's own loader.

A row is a training line with the owner's text: on the current cut (weight "confirmed") or only on an earlier cut (that
text with the picture of the cut it was typed on, weight "unconfirmed"). A weight is the whole number of times the row is
read in one pass. Lines of documents kept out of training (test, test candidate, development, validation, teacher test)
never train; validation lines are written as their own part. Every line left out is counted under its reason.
"""
import hashlib
import json
import tomllib
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import timezone
from pathlib import Path

from . import __version__, script, synth
from .texts import FLAGS, flags
from .cuts import PICTURE_KIND, crop
from .loader import read_manifest, read_pass
from .pages import NEAR_COPY_BITS, dhash, distance
from .render import RENDERER, render
from .roots import InputRefused, RunNameUsed, check_input, existing_run, records_home, run_folder
from .split import check_source, load_tags

KEPT_OUT = ("test", "test candidate", "development", "validation", "teacher test")
NO_TEXT = "no owner text (machine labels come with the labels link)"


class TrainSetError(Exception):
    pass


@dataclass
class TrainingSet:
    name: str
    rows: list
    validation: list
    plan: dict
    pictures: dict        # picture path inside the set -> PNG bytes
    synthetic: list = field(default_factory=list)
    synthetic_validation: list = field(default_factory=list)
    machine_out: list = field(default_factory=list)   # every line with a machine reading that is not in: label, reason


# --- Parameters and records -----------------------------------------------------------------------------------------

def check_params(params):
    if "writer_cap" not in params:
        raise TrainSetError("writer_cap is not given (a card value)")
    weights = params.get("weights", {})
    if params.get("label_method") and "arbiter_masks" not in params:
        raise TrainSetError("arbiter_masks is not given (a card value)")
    for name in ("confirmed", "unconfirmed") + (("machine",) if params.get("label_method") else ()):
        value = weights.get(name)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise TrainSetError(f"a weight is a whole number of reads per pass: {name} {value}")


def load_never_train(path, decisions_dir, ledger_count):
    """The old never-train list (records file): document -> reason; each row needs its source."""
    if not Path(path).is_file():
        return {}
    with Path(path).open("rb") as f:
        documents = tomllib.load(f).get("documents", {})
    for doc, row in documents.items():
        check_source(doc, row.get("source"), decisions_dir, ledger_count)
    return {doc: row["reason"] for doc, row in documents.items()}


# --- Checks ---------------------------------------------------------------------------------------------------------

def check_near_copies(catalogue, pages_dir):
    """No page of a training document looks like a page of a document kept out of training."""
    kept, training = [], []
    for page in catalogue.pages.values():
        role = catalogue.record["split"].get(page["doc"], {}).get("role", "training")
        name = page["names"][0]
        (training if role == "training" else kept).append((name, role, dhash((pages_dir / name).read_bytes())))
    for name, _, bits in training:
        for other, role, other_bits in kept:
            if role in KEPT_OUT and distance(bits, other_bits) <= NEAR_COPY_BITS:
                raise TrainSetError(f"{name} looks like {other} (a {role} page)")


def check_language(rows):
    """A main training set holds Georgian lines only (and lines of no letters)."""
    foreign = {}
    for row in rows:
        if row["script"] not in ("Georgian", "none"):
            foreign.setdefault(row["script"], []).append(row["label"])
    for name, labels in sorted(foreign.items()):
        raise TrainSetError(f"rows of script {name}: {len(labels)} ({', '.join(sorted(labels))})")


def check_labels(rows):
    for row in rows:
        if unicodedata.normalize("NFC", row["text"]) != row["text"]:
            raise TrainSetError(f"{row['label']}: the label is not NFC")


def mask_of(text):
    """The spans of ⁇ (doubt), merged when adjacent: masked in the loss, never guessed."""
    spans = []
    for i, ch in enumerate(text):
        if ch == "⁇":
            if spans and spans[-1][1] == i:
                spans[-1][1] = i + 1
            else:
                spans.append([i, i + 1])
    return spans


# --- Building -------------------------------------------------------------------------------------------------------

def owner_text_on(line, cut):
    on_cut = [e for e in line["texts"] if e["cut"] == cut]
    return on_cut[-1]["text"] if on_cut else None


def flag_exclusion(line, tags):
    """The reason a line is left out whatever its label (a flag or the document's tag), or None."""
    for value, row in FLAGS.items():
        if value in flags(line) and row["state"] == "excluded":
            return f"flag '{value}'"
    tag = tags.get(line["doc"])
    if tag and tag["script"] != "Georgian":
        return f"document tagged {tag['script']} ({tag['source']})"
    return None


def exclusion(line, tags):
    """The reason a training or validation line is left out, or None."""
    why = flag_exclusion(line, tags)
    if why:
        return why
    if line["text"] is None and line["starting_text"] is None:
        return NO_TEXT
    text = line["text"] if line["text"] is not None else line["starting_text"]["text"]
    if script.script_of(text) not in ("Georgian", "none"):
        return f"main model is Georgian only: {script.script_of(text)}"
    return None


# --- Machine labels (spec labels) -------------------------------------------------------------------------------------

def readings(line, method):
    """The line's readings a card using `method` may take: that method's, and base labels."""
    return [m for m in line["machine"] if m["method"] == method or m["kind"] == "base"] if method else []


def machine_outcome(line, method):
    """-> (the reading that becomes the label, None) or (None, why the line takes no machine label): the order of
    truth is the owner's text, the arbiter's reading on the current cut, a base label its guard keeps."""
    if line["text"] is not None or line["starting_text"] is not None:
        return None, "owner text first"
    arbiter = [m for m in readings(line, method) if m["method"] == method and m["kind"] == "arbiter"]
    chosen = arbiter[-1] if arbiter else [m for m in readings(line, method) if m["kind"] == "base"][-1]
    if chosen["cut"] != line["current_cut"]:
        return None, "machine label on another cut"
    if chosen["kind"] == "arbiter" and chosen["weak"]:
        return None, f"weak agreement (below {chosen['threshold']})"
    if chosen["kind"] == "base" and chosen.get("guard") != "kept":
        return None, "base label not kept by its guard"
    if script.script_of(chosen["text"]) not in ("Georgian", "none"):
        return None, f"main model is Georgian only: {script.script_of(chosen['text'])}"
    return chosen, None


def machine_mask(doubt, text, masks_on):
    """The doubtful spans masked in the loss, when the card's arbiter_masks says so."""
    return [list(span) for span in doubt] if masks_on else []


def make_machine_row(line, reading, params, pages_dir):
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == line["current_cut"])
    picture = crop((pages_dir / line["page_names"][0]).read_bytes(), outline)
    doubt = reading["doubt"] if reading["kind"] == "arbiter" else []
    mask = sorted(mask_of(reading["text"]) + machine_mask(doubt, reading["text"], params["arbiter_masks"]))
    row = {"id": line["id"], "label": line["label"], "doc": line["doc"], "text": reading["text"],
           "cut": line["current_cut"], "page": line["page_names"][0], "outline": outline,
           "picture": f"pictures/{line['id'].replace(':', '_')}.png",
           "picture_sha256": hashlib.sha256(picture).hexdigest(), "label_source": reading["kind"],
           "method": reading["method"], "writer": reading["writer"], "doubt": doubt,
           "weight": params["weights"]["machine"], "weight_name": "machine", "mask": mask,
           "script": script.script_of(reading["text"])}
    return row, picture


def cap_writers(rows, cap):
    """Machine-labelled rows beyond `cap` per writer, in row order, are out; the owner's rows are never capped.
    -> (rows kept, rows out)."""
    kept, out, seen = [], [], {}
    for row in rows:
        if row["label_source"] == "owner":
            kept.append(row)
            continue
        seen[row["writer"]] = seen.get(row["writer"], 0) + 1
        (kept if seen[row["writer"]] <= cap else out).append(row)
    return kept, out


def make_row(line, weights, pages_dir):
    if line["text"] is not None:
        text, cut, weight_name = line["text"], line["current_cut"], "confirmed"
    else:
        text, cut, weight_name = line["starting_text"]["text"], line["starting_text"]["cut"], "unconfirmed"
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == cut)
    picture = crop((pages_dir / line["page_names"][0]).read_bytes(), outline)
    row = {"id": line["id"], "label": line["label"], "doc": line["doc"], "text": text, "cut": cut,
           "page": line["page_names"][0], "outline": outline,
           "picture": f"pictures/{line['id'].replace(':', '_')}.png",
           "picture_sha256": hashlib.sha256(picture).hexdigest(), "label_source": "owner",
           "weight": weights[weight_name], "weight_name": weight_name, "mask": mask_of(text),
           "script": script.script_of(text)}
    return row, picture


def counts(rows, synthetic=()):
    """Real and synthetic rows, samples per pass, by label source and weight, and the repeats histogram."""
    real = len(rows)
    rows = list(rows) + list(synthetic)
    by_source, by_weight = {}, {}
    for row in rows:
        source = by_source.setdefault(row["label_source"], {"rows": 0, "samples": 0})
        source["rows"] += 1
        source["samples"] += row["weight"]
        weight = by_weight.setdefault(row["weight_name"], {"weight": row["weight"], "rows": 0, "samples": 0})
        weight["rows"] += 1
        weight["samples"] += row["weight"]
    repeats = Counter(row["weight"] for row in rows)
    return {"real": real, "synthetic": len(synthetic), "samples": sum(r["weight"] for r in rows), "by_source": by_source,
            "by_weight": by_weight, "repeats": {str(k): v for k, v in sorted(repeats.items(), reverse=True)}}


def against(reference_rows, rows, reasons):
    """Rows added, removed (with the reason) and changed against the reference set."""
    before = {r["id"]: r for r in reference_rows}
    after = {r["id"]: r for r in rows}
    return {"added": sorted(after[i]["label"] for i in after.keys() - before.keys()),
            "removed": sorted(({"label": before[i]["label"],
                                "reason": reasons.get(i, "no longer a training line of the catalogue")}
                               for i in before.keys() - after.keys()), key=lambda x: x["label"]),
            "changed": sorted(({"label": after[i]["label"], "from": before[i]["text"], "to": after[i]["text"]}
                               for i in before.keys() & after.keys() if before[i]["text"] != after[i]["text"]),
                              key=lambda x: x["label"])}


def build(cfg, catalogue, name, params, now, reference=None):
    check_params(params)
    pages_dir = check_input(cfg, "pages", "read")
    check_near_copies(catalogue, pages_dir)
    count = catalogue.record["ledger_count"]
    decisions = records_home(cfg, "decisions")
    tags = load_tags(records_home(cfg, "document_tags.toml"), decisions, count)
    never = load_never_train(records_home(cfg, "never_train.toml"), decisions, count)
    rows, validation, pictures, reasons, machine_out = [], [], {}, {}, []
    method, with_readings = params.get("label_method"), 0
    for line in sorted(catalogue.lines.values(), key=lambda x: x["label"]):
        if line["role"] not in ("training", "validation"):
            continue
        if line.get("old_cutter"):
            raise TrainSetError(f"{line['label']}: a training row on an old-cutter picture")
        has_readings = bool(readings(line, method))
        with_readings += has_readings
        why = flag_exclusion(line, tags)
        reading = None
        if not why and has_readings:
            reading, why = machine_outcome(line, method)
            if reading is None and why is None:
                continue                                  # neither in nor counted: the sum below stops the build
        if why and has_readings:
            machine_out.append({"id": line["id"], "label": line["label"], "reason": why})
        if why == "owner text first":
            why = exclusion(line, tags)
        elif not why and reading is None:
            why = exclusion(line, tags)
        if why:
            reasons[line["id"]] = why
            continue
        if reading is not None:
            row, picture = make_machine_row(line, reading, params, pages_dir)
        else:
            row, picture = make_row(line, params["weights"], pages_dir)
        (rows if line["role"] == "training" else validation).append(row)
        pictures[row["picture"]] = picture
    rows, never_out = take_out(rows, lambda r: r["label_source"] != "owner" and r["doc"] in never)
    machine_out += [{"id": r["id"], "label": r["label"], "reason": f"never-train list: {never[r['doc']]}"}
                    for r in never_out]
    rows, capped = cap_writers(rows, params["writer_cap"])
    machine_out += [{"id": r["id"], "label": r["label"], "reason": f"writer cap ({params['writer_cap']})"}
                    for r in capped]
    machine_in = [r for r in rows + validation if r["label_source"] != "owner"]
    if method and len(machine_in) + len(machine_out) != with_readings:
        raise TrainSetError(f"machine labels: {with_readings} lines with readings, "
                            f"{len(machine_in) + len(machine_out)} accounted for")
    synthetic, synthetic_validation, section = [], [], None
    if params.get("synthetic"):
        try:
            synthetic, synthetic_validation, made, section = synth.draw(cfg, params["synthetic"], count)
        except synth.SynthError as e:
            raise TrainSetError(str(e)) from None
        pictures.update(made)
    check_language(rows + synthetic)
    check_labels(rows + validation + synthetic + synthetic_validation)
    reference_rows = read_manifest(existing_run(cfg, "trainsets", reference), "train") if reference else None
    plan = make_plan(name, params, now, catalogue, rows, validation, reasons, never, reference, reference_rows,
                     (synthetic, synthetic_validation, section))
    plan["never_train"]["rows_out"], plan["writer_cap"]["rows_out"] = len(never_out), len(capped)
    plan["machine"] = machine_plan(params, machine_in, machine_out, with_readings)
    plan["files"]["machine_out.jsonl"] = hashlib.sha256(manifest_bytes(machine_out)).hexdigest()
    return TrainingSet(name, rows, validation, plan, pictures, synthetic, synthetic_validation, machine_out)


def take_out(rows, rule):
    return [r for r in rows if not rule(r)], [r for r in rows if rule(r)]


def machine_plan(params, machine_in, machine_out, with_readings):
    if not params.get("label_method"):
        return {"method": None, "rows": 0}
    return {"method": params["label_method"], "arbiter_masks": params["arbiter_masks"], "rows": len(machine_in),
            "lines_with_readings": with_readings, "out": dict(Counter(x["reason"] for x in machine_out)),
            "rows_with_doubt": sum(1 for r in machine_in if r["doubt"]),
            "rows_doubt_masked": sum(1 for r in machine_in if r["doubt"] and doubt_masked(r))}


def doubt_masked(row):
    """Every doubtful span of a machine row lies inside its mask."""
    masked = {i for a, b in row["mask"] for i in range(a, b)}
    return all(set(range(a, b)) <= masked for a, b in row["doubt"])


def manifest_bytes(rows):
    """A manifest as it is written: one sorted-key JSON row per line."""
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")


def machine_rows_out(rows, rule):
    """Machine-labelled rows a rule removes (the owner's rows are never removed by a filter); none until the labels
    link brings machine labels, and then counted here."""
    return sum(1 for row in rows if row["label_source"] != "owner" and rule(row))


def make_plan(name, params, now, catalogue, rows, validation, reasons, never, reference, reference_rows, made):
    synthetic, synthetic_validation, section = made
    plan = {"name": name, "version": __version__, "built_at": now.astimezone(timezone.utc).isoformat(),
            "params": {k: v for k, v in params.items() if k not in ("card", "card_sha256")},
            "language_function": script.VERSION,
            "catalogue": {"ledger_head": catalogue.record["ledger_head"],
                          "ledger_count": catalogue.record["ledger_count"],
                          "stamp_taken_at": catalogue.record["stamp"]["taken_at"]},
            "rows": counts(rows, synthetic), "exclusions": dict(Counter(reasons.values())),
            "masked_rows": sum(1 for r in rows if r["mask"]),
            "never_train": {"documents": sorted(never), "reason": never,
                            "rows_out": machine_rows_out(rows, lambda r: r["doc"] in never),
                            "owner_rows_kept": sum(1 for r in rows if r["doc"] in never)},
            "writer_cap": {"cap": params["writer_cap"], "rows_out": machine_rows_out(rows, lambda r: False)},
            "validation": {"rows": len(validation), "documents": sorted({r["doc"] for r in validation})},
            "synthetic": section or {"rows": 0, "draw": None, "note": "the card draws no synthetic lines"},
            "split": catalogue.record["split"], "picture_kind": PICTURE_KIND,
            "files": {"rows.jsonl": hashlib.sha256(manifest_bytes(rows)).hexdigest(),
                      "validation.jsonl": hashlib.sha256(manifest_bytes(validation)).hexdigest(),
                      "synthetic.jsonl": hashlib.sha256(manifest_bytes(synthetic)).hexdigest(),
                      "synthetic_validation.jsonl": hashlib.sha256(manifest_bytes(synthetic_validation)).hexdigest()}}
    if "card" in params:
        plan["card"], plan["card_sha256"] = params["card"], params["card_sha256"]
    if reference:
        plan["against_reference"] = {"reference": reference, **against(reference_rows, rows, reasons)}
    return plan


# --- Writing and checking -------------------------------------------------------------------------------------------

def write_into(folder, ts):
    """Write a training set into a new, empty folder; files and folders read-only."""
    folder = Path(folder)
    (folder / "pictures").mkdir()
    for rel, data in ts.pictures.items():
        (folder / rel).write_bytes(data)
    for manifest, rows in (("rows.jsonl", ts.rows), ("validation.jsonl", ts.validation),
                           ("synthetic.jsonl", ts.synthetic), ("synthetic_validation.jsonl", ts.synthetic_validation),
                           ("machine_out.jsonl", ts.machine_out)):
        (folder / manifest).write_bytes(manifest_bytes(rows))
    (folder / "plan.json").write_text(json.dumps(ts.plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for path in folder.rglob("*"):
        path.chmod(0o444 if path.is_file() else 0o555)


def write(cfg, ts):
    try:
        folder = run_folder(cfg, "trainsets", ts.name)
    except RunNameUsed:
        raise TrainSetError(f"trainsets/{ts.name} exists; a rebuild needs a new name") from None
    write_into(folder, ts)
    return folder


def check_synthetic(cfg, folder, rows):
    """Every synthetic row was drawn by the package's renderer, and its picture is what its render record makes."""
    try:
        fonts_dir = check_input(cfg, "fonts", "read")
    except InputRefused:
        fonts_dir = None
    for row in rows:
        if row["render"].get("renderer") != RENDERER:
            raise TrainSetError(f"synthetic row {row['id']}: not drawn by {RENDERER}")
        if render(row["render"], fonts_dir) != (folder / row["picture"]).read_bytes():
            raise TrainSetError(f"synthetic row {row['id']}: the picture is not what its render record makes")


def check_folder(cfg, folder, catalogue):
    """The plan, the trainer's loader, the pictures, the documents, the labels and the canaries agree."""
    folder = Path(folder)
    for path in sorted(folder.rglob("*")):
        if path.is_symlink():
            raise TrainSetError(f"{path.relative_to(folder).as_posix()} is a link")
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    rows = read_manifest(folder, "train")
    validation = read_manifest(folder, "validation")
    if len(rows) != plan["rows"]["real"]:
        raise TrainSetError(f"row count: the loader reads {len(rows)} rows, the plan says {plan['rows']['real']}")
    synthetic = read_manifest(folder, "synthetic")
    check_synthetic(cfg, folder, synthetic + read_manifest(folder, "synthetic_validation"))
    if len(synthetic) != plan["rows"]["synthetic"]:
        raise TrainSetError(f"synthetic rows: the loader reads {len(synthetic)}, the plan says "
                            f"{plan['rows']['synthetic']}")
    one_pass = Counter(row["id"] for row in read_pass(folder))
    if sum(one_pass.values()) != plan["rows"]["samples"]:
        raise TrainSetError(f"samples per pass: the loader reads {sum(one_pass.values())}, "
                            f"the plan says {plan['rows']['samples']}")
    repeats = {str(k): v for k, v in sorted(Counter(one_pass.values()).items(), reverse=True)}
    if repeats != plan["rows"]["repeats"]:
        raise TrainSetError(f"repeats per row: the loader reads {repeats}, the plan says {plan['rows']['repeats']}")
    pages_dir = check_input(cfg, "pages", "read")
    for part, part_rows, allowed in (("training", rows, ("training",)), ("validation", validation, ("validation",))):
        for row in part_rows:
            if hashlib.sha256((folder / row["picture"]).read_bytes()).hexdigest() != row["picture_sha256"]:
                raise TrainSetError(f"{row['label']}: the picture differs from its row")
            line = catalogue.lines.get(row["id"])
            if line is not None and line["role"] not in allowed:
                raise TrainSetError(f"{row['label']}: a {line['role']} line in the {part} rows")
    check_near_copies(catalogue, pages_dir)
    check_language(rows + synthetic)
    check_labels(rows + validation + synthetic)
    for row in (r for r in rows + validation if r["label_source"] == "owner"):
        line = catalogue.lines.get(row["id"])
        if line is None or owner_text_on(line, row["cut"]) != row["text"]:
            raise TrainSetError(f"canary {row['label']}: the text is not the owner's")
        if (folder / row["picture"]).read_bytes() != crop((pages_dir / row["page"]).read_bytes(), row["outline"]):
            raise TrainSetError(f"canary {row['label']}: the picture is not the crop of its cut")
    for name, digest in plan["files"].items():           # last: any other change to a manifest since the build
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise TrainSetError(f"{name} differs from the plan")
    return plan


def check(cfg, name, catalogue):
    return check_folder(cfg, existing_run(cfg, "trainsets", name), catalogue)
