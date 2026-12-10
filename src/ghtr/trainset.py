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
                           machine_outcome, machine_plan, make_machine_row, readings, validation_labels)

from . import split as split_roles
from .cuts import PICTURE_KIND
from .texts import FLAGS
from .texts import flags as flags_of
from .owner_records import LineRecords
from .real_rows import (NEAR_COPY_HELD, KEPT_OUT, NO_TEXT, check_labels, check_language, exclusion, flag_exclusion,
                        load_never_train, make_row, near_copy_screen, owner_typed)
from .pages_layout import page_store
from .pictures import LEGACY_WORDS, ends_named, set_rule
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


AWAITING = "a person's text for this line awaits the owner's confirmation"
UNLISTED = "a document not in the split: refused, never trained by default"


RECORDS_READ = ("document_tags.toml", "never_train.toml", "page_copies.toml", "turn_marks.toml", "returned_lines.toml",
                "empty_pictures.toml")
OPTIONAL_READ = (("near_copy_holdout", "pairs.json"), ("awaiting_owner", "lines.json"),
                 ("waiting_owner_pages", "pages.json"))


def inputs_read(cfg):
    """The sha256 of every records file and registered optional input the set build reads (None for one absent), so a
    later check can tell which changed (release 6; recording only)."""
    from .roots import check_input

    out = {}
    for name in RECORDS_READ:
        path = records_home(cfg, name)
        out[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    for name, file in OPTIONAL_READ:
        if name in cfg.inputs:
            path = check_input(cfg, name, "read") / file
            out[f"{name}/{file}"] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return out


def optional_input(cfg, name, file, default):
    """A registered input's JSON file, or `default` where the input is not registered."""
    if name not in cfg.inputs:
        return default
    from .roots import check_input

    path = check_input(cfg, name, "read") / file
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def set_pictures_of_page(page_bytes, items):
    """A worker's part of the set: each (key, outline, kind, baseline, owner_fix, ends_rule) of one page, the page
    decoded once."""
    import io

    from PIL import Image

    from .pictures import line_picture

    image = None
    if any(item[2] != "T/1" for item in items):
        with Image.open(io.BytesIO(page_bytes)) as opened:
            image = opened.convert("RGB")
    return [(key, line_picture(page_bytes, outline, kind, baseline, image, owner_fix=owner_fix, ends_rule=ends_rule))
            for key, outline, kind, baseline, owner_fix, ends_rule in items]


def pictures_in_workers(catalogue, params, pages_dir, workers):
    """Every picture a training or validation line may need (its current cut, and its starting text's cut), made page
    by page in worker processes; -> picture_of(line, cut, outline, kind, baseline)."""
    from concurrent.futures import ProcessPoolExecutor
    from multiprocessing import get_context

    from .pictures import baseline_of, ends_named, row_ends

    kind, ends_rule = params.get("picture_kind", PICTURE_KIND), ends_named(params)
    by_page = {}
    for line in catalogue.lines.values():
        if line["role"] not in split_roles.TRAINING_ROLES + split_roles.VALIDATION_ROLES:
            continue
        cuts = {line["current_cut"]} | ({line["starting_text"]["cut"]} if line.get("starting_text") else set())
        for cut in sorted(cuts):
            outline = next(c["outline"] for c in line["cuts"] if c["cut"] == cut)
            by_page.setdefault(line["page_names"][0], []).append(((line["id"], cut), outline, kind,
                                                                   baseline_of(line, cut),
                                                                   row_ends(line, cut, ends_rule)[0], ends_rule))
    made = {}
    with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn")) as pool:
        futures = [pool.submit(set_pictures_of_page, (pages_dir / name).read_bytes(), items)
                   for name, items in by_page.items()]
        for future in futures:
            made.update(dict(future.result()))
    return lambda line, cut, outline, kind_, baseline: made[(line["id"], cut)]


PRINTED_OUT = "printed by the cutter's class"
NO_LETTER_OUT = "no letter in the machine label"   # keep_out "no letter" (release 28; owner 2026-12-04 13:50 "3. yes")


def no_letter(text):
    """True for a label with no letter at all (only digits, punctuation, signs or spaces)."""
    return not any(ch.isalpha() for ch in text or "")


def kept_out(line, keep_out, inside_at_least=None):
    """The card's keep_out on a line without the owner's text (the owner's text beats the cutter's class; a typed line's
    turn follows the owner's mark): "printed" by the cutter's class, "turned" by the cutter, "stamp" when at least
    inside_at_least of its cut lies inside a stamp box (release 4); or None."""
    if not keep_out or owner_typed(line):
        return None
    if "printed" in keep_out and line.get("kind") == "printed":
        return PRINTED_OUT
    if "turned" in keep_out and line.get("turned"):
        return f"not upright (turned {line['turned']}°)"
    if "stamp" in keep_out and (line.get("inside_objects") or {}).get("stamp", 0.0) >= inside_at_least:
        return f"inside a stamp box (\u2265 {inside_at_least:g})"
    return None


def rows_of(catalogue, params, tags, pages_dir, empty_on=False, waiting=frozenset(), awaiting=frozenset(),
            near_held=frozenset(), picture_of=None, records=None):
    """Each training or validation line to a real row, a machine row (by the order of truth) or a counted reason;
    machine_outcome and machine_mask are read from this module, where a test may plant a fault. records: the owner's
    page copies, turn marks and line tags (owner_records.LineRecords), or None.
    -> (rows, validation, pictures, reasons, machine_out, lines with readings, picture-check disagreements)."""
    rows, validation, pictures, reasons, machine_out, disagree = [], [], {}, {}, [], []
    method, with_readings = params.get("label_method"), 0
    keep_out, validation_method = params.get("keep_out") or [], params.get("validation_label_method")
    for line in sorted(catalogue.lines.values(), key=lambda x: x["label"]):
        if line["role"] == "held":                         # counted under its reason, never silently skipped
            reasons[line["id"]] = HELD_REASON
            continue
        if line["role"] == split_roles.NOT_IN_SPLIT:       # refused, never trained by default, never hidden
            reasons[line["id"]] = UNLISTED
            continue
        if line["role"] not in split_roles.TRAINING_ROLES + split_roles.VALIDATION_ROLES:
            continue
        copied = records.copy_reason(line) if records else None
        if copied:                                          # a copy page carries no role of its own
            reasons[line["id"]] = copied
            continue
        if line["label"] in awaiting and line["text"] is None and line["starting_text"] is None:
            reasons[line["id"]] = AWAITING                  # a person's text exists, not confirmed: never a machine label
            continue
        if set(line["page_names"]) & near_held:
            reasons[line["id"]] = NEAR_COPY_HELD
            continue
        if (line["text"] is None and line["starting_text"] is None
                and any(m.get("owner_row") for m in line.get("machine", []))):
            raise TrainSetError(f"{line['label']}: the approved run had the owner's text here, and the ledger has none")
        if (waiting and set(line["page_names"]) & waiting      # B2: no machine label beside an owner text not placed
                and line["text"] is None and line["starting_text"] is None):
            reasons[line["id"]] = WAITING_OWNER
            continue
        unknown = sorted(v for v in flags_of(line) - set(FLAGS) if v)
        if unknown:                                         # an owner's flag the package does not know: never silent
            reasons[line["id"]] = f"an owner's flag this package does not know ({unknown[0]!r}): for a look"
            continue
        turn = (records.turn_reason(line, NOT_UPRIGHT) if records  # the owner's mark on this cut decides; else
                else NOT_UPRIGHT if line.get("turned") else None)   # a turned cut waits for a look
        if turn:
            reasons[line["id"]] = turn
            continue
        kind = records.tag_reason(line) if records else None
        if kind:                                            # a line that is not handwriting (a stamp, typed, printed)
            reasons[line["id"]] = kind
            continue
        if line.get("old_cutter"):
            raise TrainSetError(f"{line['label']}: a training row on an old-cutter picture")
        has_readings = bool(readings(line, method)) or bool(
            validation_method and line["role"] not in split_roles.TRAINING_ROLES
            and any(m["method"] == validation_method and not m.get("owner_row") for m in line["machine"]))
        with_readings += has_readings
        why = flag_exclusion(line, tags, empty_on) or kept_out(line, keep_out, params.get("inside_at_least"))
        reading = None
        if not why and has_readings:
            reading, why = machine_outcome(line, method, line["role"], validation_method)
            if reading is not None and not why and "no letter" in keep_out and no_letter(reading["text"]):
                reading, why = None, NO_LETTER_OUT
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
            row, picture = make_machine_row(line, reading, params, pages_dir, machine_mask, picture_of=picture_of)
        else:
            row, picture = make_row(line, params["weights"], pages_dir, params.get("picture_kind", PICTURE_KIND),
                                    picture_of=picture_of, ends_rule=ends_named(params))
        (rows if line["role"] in split_roles.TRAINING_ROLES else validation).append(row)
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


def check_masks(machine, params):
    """With masking on, every entered row whose reading carries doubt is masked by it: counted from the readings, not
    from the rows (the dry run of 2026-12-01 dropped a base reading's doubt and counted nothing)."""
    if not params.get("arbiter_masks") or not machine.get("method"):
        return
    want, got = machine["readings_with_doubt"], machine["rows_doubt_masked"]
    if want != got:
        said = "1 entered row's reading carries doubt" if want == 1 else f"{want} entered rows' readings carry doubt"
        raise TrainSetError(f"masks: {said}, {got} row{'s are' if got != 1 else ' is'} masked by it")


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


def synthetic_part(cfg, params, count, real_samples=0):
    """-> (synthetic rows, synthetic validation rows, their pictures, the plan's section) as the card asks."""
    if not params.get("synthetic"):
        return [], [], {}, None
    try:
        if params["synthetic"].get("carried"):          # the named exception: the approved run's own pool
            from . import synth_carried

            return synth_carried.draw(cfg, params["synthetic"], count, real_samples)
        return synth.draw(cfg, params["synthetic"], count)
    except synth.SynthError as e:
        raise TrainSetError(str(e)) from None


def english_part(cfg, params, other_samples):
    """-> (English rows, their pictures, the plan's English section) as the card asks; nothing without `english`."""
    if not params.get("english"):
        return [], {}, None
    from . import english

    try:
        return english.draw(cfg, params["english"], other_samples)
    except english.EnglishError as e:
        raise TrainSetError(str(e)) from None


def trainset_folder_of(cfg, name):
    return existing_run(cfg, "trainsets", name)


def attach_methods_after(cfg, catalogue, only=None):
    """A written build holds the readings of the methods registered when it was built. The methods registered after it
    (or `only` these, as a plan recorded them) are attached to its lines here, in memory, by labels.attach; nothing is
    written to the build (release 19). -> their names, sorted; recorded for the plan."""
    from . import labels

    from datetime import datetime

    from .roots import run_name

    held = set(catalogue.record["machine_labels"]["methods"])
    count = catalogue.record["ledger_count"]
    build = run_name(datetime.fromisoformat(catalogue.record["built_at"]))      # the build's own run name
    methods = labels.load_methods(cfg, count)
    later = sorted(set(only) if only is not None else      # only a method registered from this very build rides in
                   {name for name, row in methods.items()
                    if name not in held and row.get("catalogue_build") == build})
    if later:
        by_key = {line["label"]: line_id for line_id, line in catalogue.lines.items()}
        labels.attach(cfg, catalogue.lines, by_key, count, only=set(later))
        catalogue.record["machine_labels"]["attached_at_set_time"] = later
    return later


def check_method_build(cfg, params, build):
    """A set on catalogue build `build` whose label method was registered from another build is refused (release 16:
    `labels register` records the agreement run's build); a method that records none is not checked."""
    method = params.get("label_method")
    path = records_home(cfg, "label_methods.toml")
    if not method or not path.is_file():
        return
    entry = tomllib.loads(path.read_text(encoding="utf-8")).get("methods", {}).get(method, {})
    registered = entry.get("catalogue_build")
    if registered and registered != build:
        raise TrainSetError(f"label method {method} was registered from catalogue build {registered}; the set would "
                            f"be on {build}")


def build(cfg, catalogue, name, params, now, reference=None, workers=1):
    """The build, as a sequence: values, inputs, rows, machine filters and accounting, synthetic rows, checks, plan."""
    check_params(params)
    pages_dir = page_store(cfg)
    count, decisions = catalogue.record["ledger_count"], records_home(cfg, "decisions")
    records = LineRecords(cfg, catalogue, count)
    held_by, back_from_hold = near_copy_screen(
        catalogue, pages_dir, optional_input(cfg, "near_copy_holdout", "pairs.json", []), records.copy_names)
    near_held = set(held_by)
    tags = load_tags(records_home(cfg, "document_tags.toml"), decisions, count)
    never = load_never_train(records_home(cfg, "never_train.toml"), decisions, count)
    try:
        empty_on = empty.adopted(cfg, count)
    except empty.EmptyError as e:
        raise TrainSetError(str(e)) from None
    returned = load_returned(cfg, count)
    awaiting = set(optional_input(cfg, "awaiting_owner", "lines.json", {}))
    picture_of = pictures_in_workers(catalogue, params, pages_dir, workers) if workers > 1 else None
    rows, validation, pictures, reasons, machine_out, with_readings, disagree = rows_of(
        catalogue, params, tags, pages_dir, empty_on, waiting_owner_pages(cfg), awaiting, near_held, picture_of,
        records)
    rows, never_out, capped, listed = filter_machine(rows, never, params["writer_cap"])
    machine_out += listed
    machine_in = [r for r in rows + validation if r["label_source"] != "owner"]
    check_accounting(params.get("label_method"), machine_in, machine_out, with_readings)
    synthetic, synthetic_validation, made, section = synthetic_part(cfg, params, count,
                                                                    sum(r["weight"] for r in rows))
    pictures.update(made)
    english_rows, english_made, english_section = english_part(
        cfg, params, sum(r["weight"] for r in rows) + sum(r["weight"] for r in synthetic))
    synthetic, pictures = synthetic + english_rows, {**pictures, **english_made}   # read as the synthetic rows are
    check_language(rows + synthetic, english=english_section)
    check_labels(rows + validation + synthetic + synthetic_validation)
    reference_rows = read_manifest(existing_run(cfg, "trainsets", reference), "train") if reference else None
    plan = make_plan(name, params, now, catalogue, rows, validation, reasons, never, reference, reference_rows,
                     (synthetic, synthetic_validation, section))
    plan["never_train"]["rows_out"], plan["writer_cap"]["rows_out"] = len(never_out), len(capped)
    if english_section is not None:                 # the card's English part (owner 2026-12-10)
        plan["english"] = english_section
    plan["inputs_read"] = inputs_read(cfg)           # recorded only: which records a later rebuild check finds changed
    plan["machine"] = machine_plan(params, machine_in, machine_out, with_readings)
    if params.get("label_method"):                  # the validation labels' method(s), in one line
        plan["machine"]["validation_labels"] = validation_labels(params["label_method"], validation,
                                                                 params.get("validation_label_method"))
    check_masks(plan["machine"], params)
    method, validation_method = params.get("label_method"), params.get("validation_label_method")
    if method and not any(m["method"] == method for line in catalogue.lines.values()    # release 19: a method the
                          for m in line.get("machine", [])):                            # build does not hold at all
        raise TrainSetError(f"label method {method} gives this set no machine row; nothing written (no line of the "
                            "build holds a reading of it)")
    if validation_method and not any(m["method"] == validation_method for line in catalogue.lines.values()
                                     if line["role"] not in split_roles.TRAINING_ROLES
                                     for m in line.get("machine", [])):
        raise TrainSetError(f"validation label method {validation_method} gives this set no validation row; nothing "
                            "written (no validation line of the build holds a reading of it)")
    attached = catalogue.record.get("machine_labels", {}).get("attached_at_set_time")
    if attached:
        plan["methods_attached_at_set_time"] = list(attached)
    plan["files"]["machine_out.jsonl"] = hashlib.sha256(manifest_bytes(machine_out)).hexdigest()
    plan["out_by_document_tag"] = out_by_tag(catalogue, reasons, tags)
    plan["picture_check_disagreements"] = {"count": len(disagree), "lines": disagree}
    plan["returned"] = returned_group(rows, returned)
    plan.update(records.plan(back_from_hold))       # page copies, turn marks, stamp lines: only where recorded
    if catalogue.record.get("unlisted_documents"):  # by name with their line counts, for "Left out, and why"
        plan["unlisted_documents"] = catalogue.record["unlisted_documents"]
    note = None
    if ends_named(params) is None:                 # legacy: the plan stays as FC1b's; the words go beside it
        note = {"ends": LEGACY_WORDS}
    else:
        plan["picture_rule"] = set_rule(params, plan["picture_kind"])
        plan["validation_picture_rule"] = set_rule(params, plan["picture_kind"])   # validation by the same rule
    pending = pending_sources(cfg, params, section, count)
    if english_section is not None and english_section.get("pending"):
        pending.append(english_section["pending"])
    plan = {"pending_sources": pending, **plan}   # first, for the morning sheet
    plan["config_sha256"] = hashlib.sha256(cfg.path.read_bytes()).hexdigest()
    if params.get("experiment"):                   # one set per experiment, shared by its seeds
        from .cards import experiment_cards

        plan["experiment"] = params["experiment"]
        plan["experiment_cards"] = experiment_cards(cfg, params["experiment"])
    return TrainingSet(name, rows, validation, plan, pictures, synthetic, synthetic_validation, machine_out, note,
                       reasons=reasons)
