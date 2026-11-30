"""Training sets (spec training-set, labels): built from a catalogue build with the card's values, written once, and
checked through the trainer's own loader.

A row is a training line with the owner's text: on the current cut (weight "confirmed") or only on an earlier cut (that
text with the picture of the cut it was typed on, weight "unconfirmed"). A weight is the whole number of times the row is
read in one pass. Lines of documents kept out of training (test, test candidate, development, validation, teacher test)
never train; validation lines are written as their own part. Every line left out is counted under its reason.
"""
import hashlib

from . import synth
from .loader import read_manifest
from .machine_rows import (cap_writers, check_accounting, doubt_masked, filter_machine, machine_mask,
                           machine_outcome, machine_plan, make_machine_row, readings)
from .real_rows import (KEPT_OUT, NO_TEXT, check_labels, check_language, check_near_copies, exclusion,
                        flag_exclusion, load_never_train, make_row)
from .roots import check_input, existing_run, records_home
from .split import load_tags
from .trainset_base import TrainingSet, TrainSetError, check_params
from .trainset_folder import check, check_folder, write, write_into
from .trainset_plan import make_plan, manifest_bytes

__all__ = ["KEPT_OUT", "NO_TEXT", "TrainSetError", "TrainingSet", "build", "cap_writers", "check", "check_folder",
           "check_labels", "check_language", "doubt_masked", "machine_mask", "machine_outcome", "write", "write_into"]


def rows_of(catalogue, params, tags, pages_dir):
    """Each training or validation line to a real row, a machine row (by the order of truth) or a counted reason;
    machine_outcome and machine_mask are read from this module, where a test may plant a fault.
    -> (rows, validation, pictures, reasons, machine_out, lines with readings)."""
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
            row, picture = make_row(line, params["weights"], pages_dir)
        (rows if line["role"] == "training" else validation).append(row)
        pictures[row["picture"]] = picture
    return rows, validation, pictures, reasons, machine_out, with_readings


def synthetic_part(cfg, params, count):
    """-> (synthetic rows, synthetic validation rows, their pictures, the plan's section) as the card asks."""
    if not params.get("synthetic"):
        return [], [], {}, None
    try:
        return synth.draw(cfg, params["synthetic"], count)
    except synth.SynthError as e:
        raise TrainSetError(str(e)) from None


def build(cfg, catalogue, name, params, now, reference=None):
    """The build, as a sequence: values, inputs, rows, machine filters and accounting, synthetic rows, checks, plan."""
    check_params(params)
    pages_dir = check_input(cfg, "pages", "read")
    check_near_copies(catalogue, pages_dir)
    count, decisions = catalogue.record["ledger_count"], records_home(cfg, "decisions")
    tags = load_tags(records_home(cfg, "document_tags.toml"), decisions, count)
    never = load_never_train(records_home(cfg, "never_train.toml"), decisions, count)
    rows, validation, pictures, reasons, machine_out, with_readings = rows_of(catalogue, params, tags, pages_dir)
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
    return TrainingSet(name, rows, validation, plan, pictures, synthetic, synthetic_validation, machine_out)
