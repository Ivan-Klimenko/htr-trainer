"""The training set's plan (spec training-set): what the trainer reads, counted, with every exclusion and the
difference against a reference set."""
import hashlib
import json
from collections import Counter
from datetime import timezone

from . import release, script
from .cuts import PICTURE_KIND
from .machine_rows import machine_rows_out, without_writer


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
            "changed": sorted((changed_row(before[i], after[i]) for i in before.keys() & after.keys()
                               if (before[i]["text"], before[i].get("label_source"))
                               != (after[i]["text"], after[i].get("label_source"))), key=lambda x: x["label"])}


def changed_row(before, after):
    """A row's change: its text, and its label's source when that changed too (two labels are compared only with
    their sources)."""
    out = {"label": after["label"], "from": before["text"], "to": after["text"]}
    if before.get("label_source") != after.get("label_source"):
        out["source"] = f"{before.get('label_source')} → {after.get('label_source')}"
    return out


def set_params_digest(params):
    """The sha256 of a set's values as the builder takes them from its card: everything but the card's own id and hash
    and the synthetic draw's training seed and card (the same set for every seed of an experiment)."""
    values = {k: v for k, v in params.items() if k not in ("card", "card_sha256")}
    if isinstance(values.get("synthetic"), dict):
        values["synthetic"] = {k: v for k, v in values["synthetic"].items() if k not in ("seed", "package")}
    return hashlib.sha256(json.dumps(values, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def manifest_bytes(rows):
    """A manifest as it is written: one sorted-key JSON row per line."""
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")


def make_plan(name, params, now, catalogue, rows, validation, reasons, never, reference, reference_rows, made):
    synthetic, synthetic_validation, section = made
    plan = {"name": name, "package": release.stamp(), "built_at": now.astimezone(timezone.utc).isoformat(),
            "params": {k: v for k, v in params.items() if k not in ("card", "card_sha256")},
            "language_function": script.VERSION,
            "catalogue": {"ledger_head": catalogue.record["ledger_head"],
                          "ledger_count": catalogue.record["ledger_count"],
                          "stamp_taken_at": catalogue.record["stamp"]["taken_at"],
                          "built_at": catalogue.record["built_at"]},
            "rows": counts(rows, synthetic), "exclusions": dict(Counter(reasons.values())),
            "masked_rows": sum(1 for r in rows if r["mask"]),
            "never_train": {"documents": sorted(never), "reason": never,
                            "rows_out": machine_rows_out(rows, lambda r: r["doc"] in never),
                            "owner_rows_kept": sum(1 for r in rows if r["doc"] in never)},
            "writer_cap": {"cap": params["writer_cap"], "rows_out": machine_rows_out(rows, lambda r: False),
                           "rows_without_a_writer": without_writer(rows)},
            "validation": {"rows": len(validation), "documents": sorted({r["doc"] for r in validation})},
            "synthetic": section or {"rows": 0, "draw": None, "note": "the card draws no synthetic lines"},
            "split": catalogue.record["split"], "picture_kind": params.get("picture_kind", PICTURE_KIND),
            "files": {"rows.jsonl": hashlib.sha256(manifest_bytes(rows)).hexdigest(),
                      "validation.jsonl": hashlib.sha256(manifest_bytes(validation)).hexdigest(),
                      "synthetic.jsonl": hashlib.sha256(manifest_bytes(synthetic)).hexdigest(),
                      "synthetic_validation.jsonl": hashlib.sha256(manifest_bytes(synthetic_validation)).hexdigest()}}
    if "card" in params:
        plan["card"], plan["card_sha256"] = params["card"], params["card_sha256"]
        plan["set_params_sha256"] = set_params_digest(params)     # what preflight compares, not the whole card
    if reference:
        plan["against_reference"] = {"reference": reference, **against(reference_rows, rows, reasons)}
    return plan
