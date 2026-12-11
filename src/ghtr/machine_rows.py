"""Machine rows (spec labels, training-set): which reading becomes a line's label (the order of truth), the doubtful
spans masked by the card's arbiter_masks, the never-train list and the per-writer cap on machine rows, and the
accounting by which every line with a reading is in or counted out."""
import hashlib
from collections import Counter

from . import script
from .cuts import PICTURE_KIND
from .names import picture_path
from .pictures import baseline_of, ends_named, line_picture, row_ends
from .real_rows import mask_of
from .split import TRAINING_ROLES
from .trainset_base import TrainSetError


def readings(line, method):
    """The line's readings a card using `method` may take: that method's, and base labels."""
    return [m for m in line["machine"] if (m["method"] == method or m["kind"] == "base") and not m.get("owner_row")] \
        if method else []


def no_method_reading(method):
    return f"no reading of the card's label method {method}"


def no_validation_reading(method):
    return f"no reading of the card's validation label method {method}"


def machine_outcome(line, method, role=None, validation_method=None):
    """-> (the reading that becomes the label, None) or (None, why the line takes no machine label): the order of
    truth is the owner's text, the arbiter's reading on the current cut, a base label its guard keeps. A training-role
    line (`role`) takes only a reading of the card's label method: without one it is out, never falling back to
    another method's base label (release 2, 2026-12-03); a validation line keeps its own method's base label, or, when
    the card names a validation label method, takes only that method's reading (release 3)."""
    if line["text"] is not None or line["starting_text"] is not None:
        return None, "owner text first"
    if role in TRAINING_ROLES and not any(m["method"] == method for m in readings(line, method)):
        return None, no_method_reading(method)
    if validation_method and role not in TRAINING_ROLES:
        own = [m for m in line["machine"] if m["method"] == validation_method and not m.get("owner_row")]
        if not own:
            return None, no_validation_reading(validation_method)
        arbiter = [m for m in own if m["kind"] == "arbiter"]
        chosen = arbiter[-1] if arbiter else own[-1]
        return checked(line, chosen)
    arbiter = [m for m in readings(line, method) if m["method"] == method and m["kind"] == "arbiter"]
    chosen = arbiter[-1] if arbiter else [m for m in readings(line, method) if m["kind"] == "base"][-1]
    return checked(line, chosen)


def checked(line, chosen):
    """The chosen reading's own checks: its cut, its agreement or guard, its script."""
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


def doubt_of(reading):
    """A reading's doubtful spans, whatever its kind (an imported base label keeps the masks its builder gave)."""
    return list(reading.get("doubt") or [])


def make_machine_row(line, reading, params, pages_dir, mask_rule=machine_mask, picture_of=None):
    outline = next(c["outline"] for c in line["cuts"] if c["cut"] == line["current_cut"])
    baseline = baseline_of(line, line["current_cut"])
    kind = params.get("picture_kind", PICTURE_KIND)
    owner_fix, ends = row_ends(line, line["current_cut"], ends_named(params))
    if picture_of is None:
        picture = line_picture((pages_dir / line["page_names"][0]).read_bytes(), outline, kind, baseline,
                               owner_fix=owner_fix, ends_rule=ends_named(params))
    else:
        picture = picture_of(line, line["current_cut"], outline, kind, baseline)
    doubt = doubt_of(reading)
    mask = sorted(mask_of(reading["text"]) + mask_rule(doubt, reading["text"], params["arbiter_masks"]))
    row = {"id": line["id"], "label": line["label"], "doc": line["doc"], "text": reading["text"],
           "cut": line["current_cut"], "page": line["page_names"][0], "outline": outline, "baseline": baseline,
           "picture": picture_path(line["id"]),
           "picture_sha256": hashlib.sha256(picture).hexdigest(), "label_source": reading["kind"],
           "method": reading["method"], "writer": reading["writer"], "doubt": doubt,
           "reading_doubt": list(reading.get("doubt") or []),
           "weight": params["weights"]["machine"], "weight_name": "machine", "mask": mask,
           "script": script.script_of(reading["text"])}
    if ends is not None:                            # a legacy set's rows stay as FC1b's
        row["picture_ends"] = ends
    return row, picture


def cap_writers(rows, cap):
    """Machine-labelled rows beyond `cap` per writer, in row order, are out; the owner's rows are never capped.
    -> (rows kept, rows out)."""
    kept, out, seen = [], [], {}
    for row in rows:
        if row["label_source"] == "owner" or row.get("writer") is None:   # no writer named: the cap cannot apply
            kept.append(row)
            continue
        seen[row["writer"]] = seen.get(row["writer"], 0) + 1
        (kept if seen[row["writer"]] <= cap else out).append(row)
    return kept, out


def without_writer(rows):
    """Machine rows the cap cannot act on: no writer is named for them (counted in the plan)."""
    return sum(1 for row in rows if row["label_source"] != "owner" and row.get("writer") is None)


def take_out(rows, rule):
    return [r for r in rows if not rule(r)], [r for r in rows if rule(r)]


def machine_rows_out(rows, rule):
    """Machine-labelled rows a rule removes (the owner's rows are never removed by a filter); none until the labels
    link brings machine labels, and then counted here."""
    return sum(1 for row in rows if row["label_source"] != "owner" and rule(row))


def validation_labels(method, validation, validation_method=None):
    """One line on the validation rows' machine labels: the card's validation label method when it names one; else
    their method(s), and whether the card's method relabelled them."""
    if validation_method:
        return f"{validation_method} (the card's validation label method)"
    methods = sorted({r.get("method") for r in validation if r["label_source"] != "owner" and r.get("method")})
    if not methods:
        return "no machine labels"
    return ", ".join(methods) + ("" if method in methods else ", not relabelled")


def machine_plan(params, machine_in, machine_out, with_readings):
    if not params.get("label_method"):
        return {"method": None, "rows": 0}
    return {"method": params["label_method"], "arbiter_masks": params["arbiter_masks"], "rows": len(machine_in),
            "lines_with_readings": with_readings, "out": dict(Counter(x["reason"] for x in machine_out)),
            "rows_with_doubt": sum(1 for r in machine_in if r["doubt"]),
            "readings_with_doubt": sum(1 for r in machine_in if r.get("reading_doubt")),
            "rows_doubt_masked": sum(1 for r in machine_in if r["doubt"] and doubt_masked(r))}


def doubt_masked(row):
    """Every doubtful span of a machine row lies inside its mask."""
    masked = {i for a, b in row["mask"] for i in range(a, b)}
    return all(set(range(a, b)) <= masked for a, b in row["doubt"])


def filter_machine(rows, never, cap):
    """The never-train list, then the per-writer cap, on machine rows only; -> (rows, never_out, capped, listed)."""
    rows, never_out = take_out(rows, lambda r: r["label_source"] != "owner" and r["doc"] in never)
    listed = [{"id": r["id"], "label": r["label"], "reason": f"never-train list: {never[r['doc']]}"} for r in never_out]
    rows, capped = cap_writers(rows, cap)
    listed += [{"id": r["id"], "label": r["label"], "reason": f"writer cap ({cap})"} for r in capped]
    return rows, never_out, capped, listed


def check_accounting(method, machine_in, machine_out, with_readings):
    """Every line with a reading is a row or a counted reason."""
    if method and len(machine_in) + len(machine_out) != with_readings:
        raise TrainSetError(f"machine labels: {with_readings} lines with readings, "
                            f"{len(machine_in) + len(machine_out)} accounted for")
