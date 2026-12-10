"""Writing a training set once and checking it through the trainer's own loader (spec training-set)."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from .loader import read_manifest, read_pass
from .real_rows import check_against_tags, check_labels, check_language, near_copy_screen, owner_text_on
from .render import RENDERER, render
from .pages_layout import page_store
from .roots import InputRefused, RunNameUsed, check_input, existing_run, records_home, run_folder
from .split import TRAINING_ROLES, load_tags
from .trainset_base import TrainSetError
from .trainset_plan import manifest_bytes


PICTURE_NOTE = "picture_note.json"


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
    if ts.picture_note:                              # beside the plan, outside its hash: a legacy set's words
        (folder / PICTURE_NOTE).write_text(json.dumps(ts.picture_note, ensure_ascii=False, indent=1) + "\n",
                                           encoding="utf-8")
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
        if "render" not in row:                      # a carried row: not re-makeable here, checked by its picture
            if hashlib.sha256((folder / row["picture"]).read_bytes()).hexdigest() != row["picture_sha256"]:
                raise TrainSetError(f"synthetic row {row['id']}: the picture is not the one its row names")
            continue
        if row["render"].get("renderer") != RENDERER:
            raise TrainSetError(f"synthetic row {row['id']}: not drawn by {RENDERER}")
        if render(row["render"], fonts_dir) != (folder / row["picture"]).read_bytes():
            raise TrainSetError(f"synthetic row {row['id']}: the picture is not what its render record makes")


def canary_picture(pages_dir, row, plan):
    """A row's picture made again from its page and outline, by the set's kind and end rule (an owner's fix without
    ends; a legacy set as FC1b's)."""
    from .cuts import PICTURE_KIND
    from .pictures import OWNER_FIX_ENDS, line_picture

    rule = (plan.get("picture_rule") or {}).get("ends")
    return line_picture((pages_dir / row["page"]).read_bytes(), row["outline"], plan.get("picture_kind", PICTURE_KIND),
                        row.get("baseline"), owner_fix=row.get("picture_ends") == OWNER_FIX_ENDS, ends_rule=rule)


def check_owner_records(cfg, plan, parts, catalogue, pages_dir):
    """The set against the owner's page and line records and the near-copy hold-out list, as the build read them: a set
    built before a record changed is stale; a copy page's or a held page's line in the set, or a count other than the
    plan's, fails by name. -> {reason: lines} checked absent."""
    from .owner_records import LineRecords, check_absent, check_stale
    from .trainset import optional_input

    records = LineRecords(cfg, catalogue, catalogue.record["ledger_count"])
    check_stale(plan, records)
    held, _ = near_copy_screen(catalogue, pages_dir, optional_input(cfg, "near_copy_holdout", "pairs.json", []),
                               records.copy_names)
    awaiting = set(optional_input(cfg, "awaiting_owner", "lines.json", {}))
    return check_absent(plan, parts, catalogue, records, held, awaiting)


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
    pages_dir = page_store(cfg)
    for part, part_rows, allowed in (("training", rows, TRAINING_ROLES), ("validation", validation, ("validation",))):
        for row in part_rows:
            if hashlib.sha256((folder / row["picture"]).read_bytes()).hexdigest() != row["picture_sha256"]:
                raise TrainSetError(f"{row['label']}: the picture differs from its row")
            line = catalogue.lines.get(row["id"])
            if line is not None and line["role"] not in allowed:
                raise TrainSetError(f"{row['label']}: a {line['role']} line in the {part} rows")
    check_owner_records(cfg, plan, {"training": rows, "validation": validation}, catalogue, pages_dir)
    check_language(rows + synthetic, english=plan.get("english"))
    check_labels(rows + validation + synthetic)
    count = catalogue.record["ledger_count"]
    check_against_tags(rows + validation, load_tags(records_home(cfg, "document_tags.toml"),
                                                    records_home(cfg, "decisions"), count))
    for row in (r for r in rows + validation if r["label_source"] == "owner"):
        line = catalogue.lines.get(row["id"])
        if line is None or owner_text_on(line, row["cut"]) != row["text"]:
            raise TrainSetError(f"canary {row['label']}: the text is not the owner's")
        if (folder / row["picture"]).read_bytes() != canary_picture(pages_dir, row, plan):
            raise TrainSetError(f"canary {row['label']}: the picture is not the crop of its cut")
    for name, digest in plan["files"].items():           # last: any other change to a manifest since the build
        if hashlib.sha256((folder / name).read_bytes()).hexdigest() != digest:
            raise TrainSetError(f"{name} differs from the plan")
    return plan


def check(cfg, name, catalogue):
    return check_folder(cfg, existing_run(cfg, "trainsets", name), catalogue)
