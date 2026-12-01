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

from . import empty, synth
from .loader import read_manifest
from .machine_rows import (without_writer, cap_writers, check_accounting, doubt_masked, filter_machine, machine_mask,
                           machine_outcome, machine_plan, make_machine_row, readings)

from .cuts import PICTURE_KIND
from .texts import FLAGS
from .texts import flags as flags_of
from .real_rows import (KEPT_OUT, NO_TEXT, check_labels, check_language, check_near_copies, exclusion,
                        flag_exclusion, load_never_train, make_row, owner_typed)
from .pages_layout import page_store
from .roots import existing_run, records_home
from .split import HELD_REASON, check_source, load_tags
from .trainset_base import TrainingSet, TrainSetError, check_params
from .trainset_folder import check, check_folder, write, write_into
from .trainset_plan import make_plan, manifest_bytes

__all__ = ["KEPT_OUT", "NO_TEXT", "TrainSetError", "TrainingSet", "build", "cap_writers", "without_writer", "check", "check_folder",
           "check_labels", "check_language", "doubt_masked", "machine_mask", "machine_outcome", "write", "write_into"]


WAITING_OWNER = "page holds owner text not yet placed"
NOT_UPRIGHT = "the cutter's writing direction is not upright: for a look"


def waiting_owner_pages(cfg):
    """Pages carrying an owner text still waiting to be placed (a registered input, pages.json {page name: count}), or
    an empty set where the input is not registered."""
    if "waiting_owner_pages" not in cfg.inputs:
        return set()
    from .roots import check_input

    path = check_input(cfg, "waiting_owner_pages", "read") / "pages.json"
    return set(json.loads(path.read_text(encoding="utf-8")))


def rows_of(catalogue, params, tags, pages_dir, empty_on=False, waiting=frozenset()):
    """Each training or validation line to a real row, a machine row (by the order of truth) or a counted reason;
    machine_outcome and machine_mask are read from this module, where a test may plant a fault.
    -> (rows, validation, pictures, reasons, machine_out, lines with readings, picture-check disagreements)."""
    rows, validation, pictures, reasons, machine_out, disagree = [], [], {}, {}, [], []
    method, with_readings = params.get("label_method"), 0
    for line in sorted(catalogue.lines.values(), key=lambda x: x["label"]):
        if line["role"] == "held":                         # counted under its reason, never silently skipped
            reasons[line["id"]] = HELD_REASON
            continue
        if line["role"] not in ("training", "validation"):
            continue
        if (line["text"] is None and line["starting_text"] is None
                and any(m.get("owner_row") for m in line.get("machine", []))):
            raise TrainSetError(f"{line['label']}: the approved run had the owner's text here, and the ledger has none")
        if waiting and set(line["page_names"]) & waiting:   # B2: no machine label beside an owner text not placed
            reasons[line["id"]] = WAITING_OWNER
            continue
        unknown = sorted(v for v in flags_of(line) - set(FLAGS) if v)
        if unknown:                                         # an owner's flag the package does not know: never silent
            reasons[line["id"]] = f"an owner's flag this package does not know ({unknown[0]!r}): for a look"
            continue
        if line.get("turned"):                             # the cutter's direction, or a turned cut: a look first
            reasons[line["id"]] = NOT_UPRIGHT
            continue
        if line.get("old_cutter"):
            raise TrainSetError(f"{line['label']}: a training row on an old-cutter picture")
        has_readings = bool(readings(line, method))
        with_readings += has_readings
        why = flag_exclusion(line, tags, empty_on)
        reading = None
        if not why and has_readings:
            reading, why = machine_outcome(line, method)
            if reading is None and why is None:
                continue                                  # neither in nor counted: the accounting check stops the build
        if why and has_readings:
            machine_out.append({"id": line["id"], "label": line["label"], "reason": why})
        if why == "owner text first" or (not why and reading is None):
            why = exclusion(line, tags)
        if why:
            reasons[line["id"]] = why
            continue
        if reading is not None:
            row, picture = make_machine_row(line, reading, params, pages_dir, machine_mask)
        else:
            row, picture = make_row(line, params["weights"], pages_dir, params.get("picture_kind", PICTURE_KIND))
        (rows if line["role"] == "training" else validation).append(row)
        pictures[row["picture"]] = picture
        if empty_on and line.get("empty_candidate") and owner_typed(line):    # the owner's text beats the check
            disagree.append({"label": line["label"], "state": "needs a check",
                             "reason": "the owner typed text, the check calls the picture empty"})
    return rows, validation, pictures, reasons, machine_out, with_readings, disagree


def out_by_tag(catalogue, reasons, tags):
    out = {}
    for line_id, why in sorted(reasons.items()):
        if why.startswith("document tagged"):
            doc = catalogue.lines[line_id]["doc"]
            entry = out.setdefault(doc, {"rows": 0, "script": tags[doc]["script"], "kind": tags[doc].get("kind"),
                                         "source": tags[doc]["source"]})
            entry["rows"] += 1
    return out


def load_returned(cfg, count):
    """Lines that passed an adopted handwriting check and return as candidates (records file), each with its check
    and source."""
    path = records_home(cfg, "returned_lines.toml")
    lines = tomllib.loads(path.read_text(encoding="utf-8")).get("lines", {}) if path.is_file() else {}
    for key, row in lines.items():
        check_source(key, row.get("source"), records_home(cfg, "decisions"), count)
    return lines


def returned_group(rows, returned):
    mine = [r for r in rows if r["label"] in returned]
    sources = {}
    for r in mine:
        sources[r["label_source"]] = sources.get(r["label_source"], 0) + 1
    return {"rows": len(mine), "label_sources": sources, "check": sorted({returned[r["label"]]["check"] for r in mine})}


def pending_sources(cfg, params, section, count):
    """Every choice of this set that rests on the owner's words, pending their review."""
    out = []
    if params.get("label_method"):
        from . import labels

        pending = labels.load_methods(cfg, count).get(params["label_method"], {}).get("_pending")
        if pending:
            out.append(pending)
    if section and section.get("pending"):
        out.append(section["pending"])
    return out


def synthetic_part(cfg, params, count):
    """-> (synthetic rows, synthetic validation rows, their pictures, the plan's section) as the card asks."""
    if not params.get("synthetic"):
        return [], [], {}, None
    try:
        if params["synthetic"].get("carried"):          # the named exception: the approved run's own pool
            from . import synth_carried

            return synth_carried.draw(cfg, params["synthetic"], count)
        return synth.draw(cfg, params["synthetic"], count)
    except synth.SynthError as e:
        raise TrainSetError(str(e)) from None


def build(cfg, catalogue, name, params, now, reference=None):
    """The build, as a sequence: values, inputs, rows, machine filters and accounting, synthetic rows, checks, plan."""
    check_params(params)
    pages_dir = page_store(cfg)
    check_near_copies(catalogue, pages_dir)
    count, decisions = catalogue.record["ledger_count"], records_home(cfg, "decisions")
    tags = load_tags(records_home(cfg, "document_tags.toml"), decisions, count)
    never = load_never_train(records_home(cfg, "never_train.toml"), decisions, count)
    try:
        empty_on = empty.adopted(cfg, count)
    except empty.EmptyError as e:
        raise TrainSetError(str(e)) from None
    returned = load_returned(cfg, count)
    rows, validation, pictures, reasons, machine_out, with_readings, disagree = rows_of(
        catalogue, params, tags, pages_dir, empty_on, waiting_owner_pages(cfg))
    rows, never_out, capped, listed = filter_machine(rows, never, params["writer_cap"])
    machine_out += listed
    machine_in = [r for r in rows + validation if r["label_source"] != "owner"]
    check_accounting(params.get("label_method"), machine_in, machine_out, with_readings)
    synthetic, synthetic_validation, made, section = synthetic_part(cfg, params, count)
    pictures.update(made)
    check_language(rows + synthetic)
    check_labels(rows + validation + synthetic + synthetic_validation)
    reference_rows = read_manifest(existing_run(cfg, "trainsets", reference), "train") if reference else None
    plan = make_plan(name, params, now, catalogue, rows, validation, reasons, never, reference, reference_rows,
                     (synthetic, synthetic_validation, section))
    plan["never_train"]["rows_out"], plan["writer_cap"]["rows_out"] = len(never_out), len(capped)
    plan["machine"] = machine_plan(params, machine_in, machine_out, with_readings)
    plan["files"]["machine_out.jsonl"] = hashlib.sha256(manifest_bytes(machine_out)).hexdigest()
    plan["out_by_document_tag"] = out_by_tag(catalogue, reasons, tags)
    plan["picture_check_disagreements"] = {"count": len(disagree), "lines": disagree}
    plan["returned"] = returned_group(rows, returned)
    plan = {"pending_sources": pending_sources(cfg, params, section, count), **plan}   # first, for the morning sheet
    plan["config_sha256"] = hashlib.sha256(cfg.path.read_bytes()).hexdigest()
    return TrainingSet(name, rows, validation, plan, pictures, synthetic, synthetic_validation, machine_out)
