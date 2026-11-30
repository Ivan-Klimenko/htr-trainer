"""Training (spec training): a job under an approved card writes its start receipt before any model exists, stops on
any difference from the card and its plan, trains through the trainer's loader, logs its curve, keeps the card's
checkpoints and saves the one validation chooses.

Run folder: receipt.json, curve.jsonl (one line per training step and per validation), first_evaluation.json,
checkpoint_<step>.pt, model.pt (the chosen one) and result.json.
"""
import json
import platform
import random
from importlib.metadata import version as installed
from pathlib import Path

import torch

from . import __version__, cards, models
from .loader import open_picture, read_manifest, read_pass
from .roots import existing_run, records_home
from .split import TEST_ROLES, load


class TrainingStopped(Exception):
    pass


def installed_versions():
    return {"python": platform.python_version(), "torch": torch.__version__, "pillow": installed("pillow"),
            "ghtr": __version__}


def trainset_folder(cfg, card):
    return existing_run(cfg, "trainsets", card.trainset)


def validation_rows(cfg, card):
    """The validation rows of the card's training set, each with the folder its picture is in."""
    folder = trainset_folder(cfg, card)
    return [dict(row, _folder=str(folder)) for row in read_manifest(folder, "validation")]


def charset_of(cfg, card):
    """Every character of the training and validation targets, in a fixed order."""
    rows = read_manifest(trainset_folder(cfg, card), "train") + validation_rows(cfg, card)
    chars = set()
    for row in rows:
        masked = {i for a, b in row.get("mask", []) for i in range(a, b)}
        chars |= {ch for i, ch in enumerate(row.get("text", "")) if i not in masked}
    return "".join(sorted(chars))


def starting_model_hash(card):
    """The identity of the model the card starts from (for a random start: the model and its seed)."""
    return models.start_identity(card.value("model"), card.value("seed"))


def receipt(cfg, card):
    """What the job will load, written before any model exists."""
    folder = trainset_folder(cfg, card)
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    rows = read_manifest(folder, "train")
    one_pass = {}
    for row in read_pass(folder):
        one_pass[row["id"]] = one_pass.get(row["id"], 0) + 1
    repeats = {}
    for count in one_pass.values():
        repeats[str(count)] = repeats.get(str(count), 0) + 1
    sources = {}
    for row in rows:
        sources[row["label_source"]] = sources.get(row["label_source"], 0) + 1
    recipe = {k: card.value(k) for k in card.fields["recipe"]}
    return {"card": card.id, "card_sha256": card.sha256, "trainset": card.trainset, "plan_rows": plan["rows"],
            "rows": {"real": len(rows), "samples": sum(one_pass.values()), "repeats": repeats},
            "validation_rows": len(validation_rows(cfg, card)), "masked_rows": sum(1 for r in rows if r["mask"]),
            "label_sources": sources, "recipe": recipe, "doubt_rule": card.value("doubt"),
            "processor": dict(models.SETTINGS[card.value("model")]), "charset": charset_of(cfg, card),
            "starting_model": {"kind": card.value("start"), "sha256": starting_model_hash(card)},
            "environment": installed_versions(), "version": __version__, "model_loaded": False}


def check_receipt(cfg, card, got):
    """Stop on any difference from the card and its plan, naming the stage."""
    pinned = card.value("torch")
    if got["environment"]["torch"] != pinned:
        raise TrainingStopped(f"environment: torch {got['environment']['torch']} installed, the card names {pinned}")
    plan = got["plan_rows"]
    if (got["rows"]["real"], got["rows"]["samples"], got["rows"]["repeats"]) != (plan["real"], plan["samples"],
                                                                                    plan["repeats"]):
        raise TrainingStopped(f"plan: the loader gives {got['rows']}, the plan says {plan}")
    split = load(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), 10 ** 9)
    for row in validation_rows(cfg, card):
        if split.role(row["doc"]) in TEST_ROLES:
            raise TrainingStopped(f"validation: {row['label']} is a test line")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def evaluate(model, cfg, rows):
    """Validation loss (mean over rows) and readings, from the trainer's own pictures."""
    images = [open_picture(row["_folder"], row) for row in rows]
    model.net.eval()
    with torch.no_grad():
        loss = float(model.loss(images, [r["text"] for r in rows], [r["mask"] for r in rows]))
    model.net.train()
    return {"validation_loss": round(loss, 6), "reads": model.read(images)}


def band_check(curve, band):
    """-> None, or why a validation loss is outside the band given for its step."""
    for point in curve:
        if point.get("step") in band and "validation_loss" in point:
            low, high = band[point["step"]]
            if not low <= point["validation_loss"] <= high:
                return (f"validation loss {point['validation_loss']:.2f} at step {point['step']} is outside the band "
                        f"{low:.2f}–{high:.2f}")
    return None


def batches(folder, size, seed, steps):
    """`steps` batches drawn in order from one pass after another, each pass shuffled by the seed."""
    rng, queue, out = random.Random(seed), [], []
    while len(out) < steps:
        if len(queue) < size:
            one_pass = list(read_pass(folder))
            rng.shuffle(one_pass)
            queue += one_pass
        out.append(queue[:size])
        queue = queue[size:]
    return out


def run(cfg, card_id, folder):
    """Train under an approved card into `folder`; -> the result record."""
    card = cards.preflight(cfg, card_id)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    if any(folder.iterdir()):
        raise TrainingStopped(f"run: {folder} is not empty; a run never writes over another")
    got = receipt(cfg, card)
    write_json(folder / "receipt.json", got)
    check_receipt(cfg, card, got)
    model = models.get(card.value("model"), got["charset"], card.value("seed"))
    if model.init_identity() != got["starting_model"]["sha256"]:
        raise TrainingStopped(f"init: the model starts as {model.init_identity()}, the receipt names "
                              f"{got['starting_model']['sha256']}")
    data = trainset_folder(cfg, card)
    validation = validation_rows(cfg, card)
    optimiser = torch.optim.Adam(model.net.parameters(), lr=card.value("lr"))
    checkpoints, curve = {}, []
    with (folder / "curve.jsonl").open("w", encoding="utf-8") as log:
        for step, batch in enumerate(batches(data, card.value("batch"), card.value("seed"), card.value("steps")), 1):
            images = [open_picture(data, row) for row in batch]
            loss = model.loss(images, [r["text"] for r in batch], [r["mask"] for r in batch])
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
            point = {"step": step, "loss": round(loss.item(), 6)}
            log.write(json.dumps(point) + "\n")
            curve.append(point)
            if step % card.value("val_every") == 0:
                point = {"step": step, **{k: v for k, v in evaluate(model, cfg, validation).items() if k != "reads"}}
                log.write(json.dumps(point) + "\n")
                curve.append(point)
                if not (folder / "first_evaluation.json").exists():
                    write_json(folder / "first_evaluation.json", point)
            if step in card.value("checkpoints"):
                checkpoints[step] = {k: v.detach().clone() for k, v in model.net.state_dict().items()}
                torch.save(checkpoints[step], folder / f"checkpoint_{step}.pt")
    scores = {p["step"]: p["validation_loss"] for p in curve if "validation_loss" in p}
    chosen = min(checkpoints, key=lambda s: (scores[s], s))
    model.net.load_state_dict(checkpoints[chosen])
    digest = model.save(folder / "model.pt")
    result = {"card": card.id, "chosen": chosen, "chosen_by": card.value("choose"), "model_sha256": digest,
              "validation_loss": scores[chosen], "inputs": {"trainset": card.trainset, "card": card.id},
              "steps": card.value("steps"), "version": __version__}
    write_json(folder / "result.json", result)
    return result
