"""Training (spec training): a job under an approved card writes its start receipt before any model exists, stops on
any difference from the card and its plan, trains through the trainer's loader, logs its curve, keeps the card's
checkpoints and saves the one validation chooses.

Run folder: receipt.json, curve.jsonl (one line per training step and per validation), first_evaluation.json,
checkpoint_<step>.pt, model.pt (the chosen one) and result.json.
"""
import hashlib
import json
import os
import platform
import random
from importlib.metadata import version as installed
from pathlib import Path

import torch

from . import cards, models, release
from .loader import MANIFESTS, open_picture, read_manifest, read_pass
from .roots import existing_run
from .split import TEST_ROLES, from_record
from .trainset import doubt_masked


class TrainingStopped(Exception):
    pass


def installed_versions():
    """Pinned libraries by their distribution version (the package records), with the runtime string beside it: the
    Linux build of torch says 2.14.1+cu130 at runtime and 2.14.1 in its records; only the distribution is compared."""
    return {"python": platform.python_version(), "torch": installed("torch"), "torch_runtime": torch.__version__,
            "pillow": installed("pillow"), "ghtr": release.stamp()}


def trainset_folder(cfg, card):
    return existing_run(cfg, "trainsets", card.trainset)


def curves(card):
    return list(card.optional("curves") or [])


def synthetic_validation_rows(cfg, card):
    """The named synthetic validation draw, read only for a logged curve the card asks for."""
    folder = trainset_folder(cfg, card)
    return [dict(row, _folder=str(folder)) for row in read_manifest(folder, "synthetic_validation")]


def labels_of(card, rows):
    """The label method and doubt masks as the loader's rows carry them, beside the card's values."""
    machine = [r for r in rows if r["label_source"] not in ("owner", "synthetic")]
    with_doubt = [r for r in machine if r.get("doubt")]
    masked = [r for r in with_doubt if doubt_masked(r)]
    return {"method": card.optional("label_method"), "arbiter_masks": card.optional("arbiter_masks"),
            "machine_rows": len(machine), "rows_with_doubt": len(with_doubt), "rows_doubt_masked": len(masked)}


def check_labels(card, got):
    """Stop when the labels reaching the model differ from the card: method, masks on or off."""
    labels, plan = got["labels"], got["plan_machine"]
    if labels["method"] != plan.get("method"):
        raise TrainingStopped(f"labels: the card names method {labels['method']}, the training set was built with "
                              f"{plan.get('method')}")
    if labels["method"] and labels["arbiter_masks"] is None:
        raise TrainingStopped("labels: arbiter_masks is not given (a card value)")
    if labels["arbiter_masks"] and labels["rows_doubt_masked"] != labels["rows_with_doubt"]:
        raise TrainingStopped(f"labels: the card masks doubtful spans, but {labels['rows_doubt_masked']} of "
                              f"{labels['rows_with_doubt']} machine rows with doubtful spans reach the model masked")
    if labels["arbiter_masks"] is False and labels["rows_doubt_masked"]:
        raise TrainingStopped(f"labels: the card leaves doubtful spans unmasked, but {labels['rows_doubt_masked']} "
                              "machine rows reach the model masked")


def validation_rows(cfg, card):
    """The validation rows of the card's training set, each with the folder its picture is in."""
    folder = trainset_folder(cfg, card)
    return [dict(row, _folder=str(folder)) for row in read_manifest(folder, "validation")]


def charset_of(cfg, card):
    """Every character of the training (real and synthetic) and validation targets, in a fixed order."""
    folder = trainset_folder(cfg, card)
    rows = read_manifest(folder, "train") + read_manifest(folder, "synthetic") + validation_rows(cfg, card)
    chars = set()
    for row in rows:
        masked = {i for a, b in row.get("mask", []) for i in range(a, b)}
        chars |= {ch for i, ch in enumerate(row.get("text", "")) if i not in masked}
    return "".join(sorted(chars))


def starting_model_hash(cfg, card):
    """The identity of the model the card starts from (a random start: the model and its seed; the real model: the
    registered base's hash and the adapter's seed, shape and init)."""
    return models.start_for_card(cfg, card)


NO_BAND = "none - first seed of this family"


def lowest_validation_loss(scores, checkpoints):
    return min(checkpoints, key=lambda s: (scores[s], s))


def last(scores, checkpoints):
    return max(checkpoints)


MEAN_RULE = "mean of the checkpoints at mean_steps"
CHOICES = {"lowest validation loss on real validation rows": lowest_validation_loss, "last": last, MEAN_RULE: None}
OPTIMIZERS = {"adam": torch.optim.Adam, "adamw": torch.optim.AdamW}
SCHEDULES = ("constant", "one cycle")
SAMPLERS = ("passes, continued", "passes, last partial batch dropped")
RECIPE_CHOICES = {"optimizer": tuple(OPTIMIZERS), "schedule": SCHEDULES, "sampler": SAMPLERS}


def trainable_counts(named):
    """Trainable tensors and parameters by group (language, vision) and in total, as the old trainer logged them."""
    out = {}
    for n, p in named:
        group = out.setdefault("vision" if ".visual." in f".{n}" else "language", {"tensors": 0, "parameters": 0})
        group["tensors"] += 1
        group["parameters"] += p.numel()
    out["total_parameters"] = sum(g["parameters"] for g in out.values())
    return out


def v2_rule_counts(sizes, settings):
    """How many V2 pictures (stored (width, height)) the old sizing rule squeezes or raises."""
    from .real import v2_size

    out = {"pictures": 0, "squeezed": 0, "raised": 0}
    for w, h in sizes:
        out["pictures"] += 1
        nw, nh = v2_size((w, h), settings)
        out["raised"] += nh > h
        out["squeezed"] += nw < round(w * nh / h)
    return out


def parameter_groups(named, lr, vision_rate):
    """The trainable parameters in two groups: the vision tower's at lr x vision_rate, the rest at lr."""
    vision = [p for n, p in named if ".visual." in f".{n}"]
    language = [p for n, p in named if ".visual." not in f".{n}"]
    groups = [{"name": "language", "params": language, "lr": lr}]
    if vision:
        groups.append({"name": "vision", "params": vision, "lr": lr * vision_rate})
    return groups


def schedule_of(card, optimiser):
    """The card's rate schedule over its steps (None: a constant rate)."""
    if card.value("schedule") == "constant":
        return None
    return torch.optim.lr_scheduler.OneCycleLR(optimiser, max_lr=[g["lr"] for g in optimiser.param_groups],
                                               total_steps=card.value("steps"), pct_start=card.value("warmup_share"),
                                               div_factor=card.value("start_div"),
                                               final_div_factor=card.value("end_div"))
CURVES = ("synthetic validation",)        # extra logged curves a card may ask for; never part of the choice


def choose(rule, scores, checkpoints):
    """The checkpoint the card's rule chooses, from the validation scores (never the test)."""
    return CHOICES[rule](scores, checkpoints)


def band_of(card):
    """The card's band {step: (low, high)}, or None for the first seed of a family."""
    band = card.optional("band")
    return {int(step): tuple(limits) for step, limits in band.items()} if band else None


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
    band = band_of(card)
    return {"card": card.id, "card_sha256": card.sha256, "trainset": card.trainset, "plan_rows": plan["rows"],
            "config_sha256": hashlib.sha256(cfg.path.read_bytes()).hexdigest(),
            "set_built_by": plan.get("package"),               # the release that built the set (the job's: "package")
            "plan_config_sha256": plan.get("config_sha256"),
            "plan_machine": plan.get("machine", {}),
            "files": {name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
                      for name in ("plan.json", *MANIFESTS.values(), "machine_out.jsonl")},
            "plan_files": plan["files"], "split": plan["split"],
            "rows": {"real": len(rows), "synthetic": len(read_manifest(folder, "synthetic")),
                     "samples": sum(one_pass.values()), "repeats": repeats,
                     "dropped_per_pass": sum(one_pass.values()) % card.value("batch")
                     if card.value("sampler") == SAMPLERS[1] else 0},
            "validation_rows": len(validation_rows(cfg, card)),
            "labels": labels_of(card, rows),
            "validation": {"read": ["real"] + (["synthetic"] if "synthetic validation" in curves(card) else []),
                           "chooses": "real"}, "masked_rows": sum(1 for r in rows if r["mask"]),
            "label_sources": sources, "recipe": {k: card.value(k) for k in card.fields["recipe"]},
            "doubt_rule": card.value("doubt"), "processor": models.processor_record(card),
            "charset": charset_of(cfg, card), "band": {str(k): list(v) for k, v in band.items()} if band else NO_BAND,
            "starting_model": {"kind": card.value("start"), "sha256": starting_model_hash(cfg, card)},
            "determinism": models.determinism(card.value("model")), "environment": installed_versions(), "package": release.stamp(),
            "model_loaded": False}


def validates(card, step):
    """The steps the trainer validates at: the cadence, every checkpoint (the old run saved off its cadence) and the
    last step."""
    return (step % card.value("val_every") == 0 or step in card.value("checkpoints")
            or step == card.value("steps"))


MARGIN_GB = 4.0        # the worst batch must leave this much of the device free (a stated value)


def fits(peak_gb, total_gb):
    return peak_gb + MARGIN_GB <= total_gb


def model_picture(model, image):
    inputs = getattr(model, "inputs", None)
    return inputs.picture(image) if inputs is not None else image


def check_worst_batch(cfg, card, folder):
    """One optimizer step on the set's largest pictures as the model receives them (the worst batch the sampler could
    draw); its peak memory recorded against the device's total. -> the record."""
    data = trainset_folder(cfg, card)
    model = models.for_card(cfg, card, charset_of(cfg, card))
    rows = read_manifest(data, "train") + read_manifest(data, "synthetic")
    sized_rows, stored_v2 = [], []
    settings = model.inputs.settings if getattr(model, "inputs", None) is not None else None
    for row in rows:                                   # the size each picture reaches the model at
        image = open_picture(data, row)
        if settings and (image.info.get("ghtr_view") or settings["view"]) not in ("T", "T/1", "T/2"):
            stored_v2.append(image.size)
        w, h = model_picture(model, image).size
        sized_rows.append((w * h, row))
    worst = [r for _, r in sorted(sized_rows, key=lambda x: (-x[0], x[1]["id"]))[:card.value("batch")]]
    pictures = [open_picture(data, r) for r in worst]
    areas = [model_picture(model, p).size for p in pictures]
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    model.net.train()
    loss = model.loss(pictures, [r["text"] for r in worst], [r["mask"] for r in worst])
    loss.backward()
    OPTIMIZERS[card.value("optimizer")](model.trainable(), lr=card.value("lr")).step()
    if torch.cuda.is_available():
        peak = torch.cuda.max_memory_allocated() / 2 ** 30
        total = torch.cuda.get_device_properties(0).total_memory / 2 ** 30
        verdict = "fits" if fits(peak, total) else f"does not fit: peak {peak:.1f} GB + margin {MARGIN_GB} GB > {total:.1f} GB"
    else:
        peak, total, verdict = None, None, "fits (not measured on cpu)"
    record = {"card": card.id, "card_sha256": card.sha256, "batch": card.value("batch"), "margin_gb": MARGIN_GB,
              "rows": [{"id": r["id"], "label": r["label"], "pixels": w * h, "size": [w, h]}
                       for r, (w, h) in zip(worst, areas)],
              "trainable": trainable_counts(model.named_trainable()), "allocator": allocator_setting(),
              "v2_rule": v2_rule_counts(stored_v2, settings) if settings else {"pictures": 0, "squeezed": 0,
                                                                                "raised": 0},
              "loss": float(loss.detach()), "peak_gb": None if peak is None else round(peak, 2),
              "total_gb": None if total is None else round(total, 2), "verdict": verdict, "package": release.stamp()}
    Path(folder).mkdir(parents=True, exist_ok=True)
    write_json(Path(folder) / "check.json", record)
    if not verdict.startswith("fits"):
        raise TrainingStopped(f"worst batch: {verdict}")
    return record


RESUME_EVERY = 500     # steps between resume points (a stated value; apart from the card's checkpoints)
RESUME_KEEP = 2        # resume points kept: the latest two
IDENTITY_FIELDS = ("card_sha256", "plan_sha256", "package", "config_sha256")
TINY_CHECKPOINTING = "not applicable (the tiny model)"


def allocator_setting():
    """The CUDA allocator setting the job runs with: stated, never set here."""
    return os.environ.get("PYTORCH_ALLOC_CONF") or os.environ.get("PYTORCH_CUDA_ALLOC_CONF") or "default (not set)"


def memory_now():
    """Allocated, reserved and the maximum allocated since the last call, in GB (None without a GPU)."""
    if not torch.cuda.is_available():
        return {"allocated_gb": None, "reserved_gb": None, "max_allocated_gb": None}
    out = {"allocated_gb": round(torch.cuda.memory_allocated() / 2 ** 30, 2),
           "reserved_gb": round(torch.cuda.memory_reserved() / 2 ** 30, 2),
           "max_allocated_gb": round(torch.cuda.max_memory_allocated() / 2 ** 30, 2)}
    torch.cuda.reset_peak_memory_stats()
    return out


def run_identity(got):
    """What a resume must find unchanged: the card, the set's plan, the release and the configuration."""
    return {"card_sha256": got["card_sha256"], "plan_sha256": got["files"]["plan.json"], "package": got["package"],
            "config_sha256": got["config_sha256"]}


def random_states():
    return {"torch": torch.get_rng_state(), "python": random.getstate(),
            "cuda": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None}


def set_random_states(states):
    torch.set_rng_state(states["torch"])
    random.setstate(states["python"])
    if states["cuda"] is not None:
        torch.cuda.set_rng_state_all(states["cuda"])


def write_resume_point(folder, step, model, optimiser, schedule):
    """The trainable state, the optimizer, the schedule, the sampler position (the step) and the random states; the
    latest RESUME_KEEP kept."""
    where = Path(folder) / "resume"
    where.mkdir(exist_ok=True)
    state = {"step": step, "model": model.checkpoint(), "optimiser": optimiser.state_dict(),
             "schedule": schedule.state_dict() if schedule is not None else None, "random": random_states()}
    part = where / f"resume_{step}.pt.part"
    torch.save(state, part)
    part.replace(where / f"resume_{step}.pt")
    points = sorted(where.glob("resume_*.pt"), key=lambda p: int(p.stem.split("_")[1]))
    for old in points[:-RESUME_KEEP]:
        old.unlink()                                       # this run's own earlier resume points


def latest_resume_point(folder):
    where = Path(folder) / "resume"
    points = sorted(where.glob("resume_*.pt"), key=lambda p: int(p.stem.split("_")[1])) if where.is_dir() else []
    if not points:
        raise TrainingStopped(f"resume: no resume point in {folder}")
    return points[-1]


def check_one_pass(got):
    """A card whose steps are one pass of the pool: the steps are round(samples per pass / batch)."""
    recipe = got["recipe"]
    if recipe.get("steps_rule") != "one pass":
        return
    want = round(got["rows"]["samples"] / recipe["batch"])
    if recipe["steps"] != want:
        raise TrainingStopped(f"steps {recipe['steps']} is not one pass of the pool: "
                              f"round({got['rows']['samples']} / {recipe['batch']}) = {want}")


def check_receipt(cfg, card, got):
    """Stop on any difference from the card and its plan, before any model exists, naming the stage."""
    check_one_pass(got)
    if got.get("plan_config_sha256") and got["config_sha256"] != got["plan_config_sha256"]:
        raise TrainingStopped(f"configuration: {cfg.path} changed since the training set was built")
    pinned = card.value("torch")
    if got["environment"]["torch"] != pinned:
        raise TrainingStopped(f"environment: torch {got['environment']['torch']} installed (runtime "
                              f"{got['environment'].get('torch_runtime')}), the card names {pinned}")
    for name, digest in got["plan_files"].items():
        if got["files"][name] != digest:
            raise TrainingStopped(f"files: {name} differs from the plan")
    plan = got["plan_rows"]
    if [got["rows"][k] for k in ("real", "synthetic", "samples", "repeats")] != \
            [plan[k] for k in ("real", "synthetic", "samples", "repeats")]:
        raise TrainingStopped(f"plan: the loader gives {got['rows']}, the plan says {plan}")
    check_labels(card, got)
    if "synthetic" in card.value("choose"):
        raise TrainingStopped(f"card: choose {card.value('choose')!r}: the checkpoint is chosen on real validation rows "
                              "only; synthetic validation is a logged curve")
    for name in curves(card):
        if name not in CURVES:
            raise TrainingStopped(f"card: curve {name!r} is not a known curve (known: {', '.join(CURVES)})")
    if "synthetic validation" in curves(card) and not synthetic_validation_rows(cfg, card):
        raise TrainingStopped(f"card: curves asks for synthetic validation, but trainset {card.trainset} has none")
    for name, allowed in RECIPE_CHOICES.items():
        if card.value(name) not in allowed:
            raise TrainingStopped(f"card: {name} {card.value(name)!r} is not one of: {'; '.join(allowed)}")
    if card.value("choose") == MEAN_RULE:
        for step in card.value("mean_steps"):
            if step not in card.value("checkpoints"):
                raise TrainingStopped(f"card: mean_steps {step} is not a saved checkpoint")
    if card.value("choose") not in CHOICES:
        raise TrainingStopped(f"card: choose {card.value('choose')!r} is not a known rule (known: "
                              f"{', '.join(sorted(CHOICES))})")
    for step in card.value("checkpoints"):
        if step > card.value("steps") or not validates(card, step):  # a checkpoint the rule may pick has its value
            raise TrainingStopped(f"card: checkpoint {step} has no validation at that step")
    split = from_record(got["split"])
    for row in validation_rows(cfg, card):
        if split.role(row["doc"]) in TEST_ROLES:
            raise TrainingStopped(f"validation: {row['label']} is a test line")


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def evaluate(model, rows, batch):
    """Validation loss from the trainer's own pictures, in batches (the old trainer's), each batch's mean weighted by
    what it is a mean over; no reading (a reading-based measure would be its own card value and cadence)."""
    total = weight = 0.0
    model.net.eval()
    with torch.no_grad():
        for start in range(0, len(rows), batch):
            part = rows[start:start + batch]
            images = [open_picture(row["_folder"], row) for row in part]
            texts, masks = [r["text"] for r in part], [r["mask"] for r in part]
            w = model.loss_weight(texts, masks)
            total += float(model.loss(images, texts, masks)) * w
            weight += w
    model.net.train()
    return {"validation_loss": round(total / weight, 6)}


def band_check(curve, band):
    """-> None, or why a validation loss is outside the band given for its step."""
    for point in curve:
        if point.get("step") in band and "validation_loss" in point:
            low, high = band[point["step"]]
            if not low <= point["validation_loss"] <= high:
                return (f"validation loss {point['validation_loss']:.2f} at step {point['step']} is outside the band "
                        f"{low:.2f}–{high:.2f}")
    return None


def batches(folder, size, seed, steps, sampler=SAMPLERS[0]):
    """`steps` batches drawn in order from one pass after another, each pass shuffled by the seed; with "last partial
    batch dropped" a batch never crosses a pass (the old trainer's sampler), else the passes continue into each other."""
    rng, queue, out = random.Random(seed), [], []
    drop = sampler == SAMPLERS[1]
    while len(out) < steps:
        if len(queue) < size:
            one_pass = list(read_pass(folder))
            rng.shuffle(one_pass)
            queue = one_pass if drop else queue + one_pass
        out.append(queue[:size])
        queue = queue[size:]
    return out


def start(cfg, card, folder):
    """Receipt written and checked, then the model built and its start identity checked; -> (receipt, model)."""
    got = receipt(cfg, card)
    got["allocator"] = allocator_setting()
    write_json(folder / "receipt.json", got)
    check_receipt(cfg, card, got)
    model = models.for_card(cfg, card, got["charset"])
    if model.init_identity() != got["starting_model"]["sha256"]:
        raise TrainingStopped(f"init: the model starts as {model.init_identity()}, the receipt names "
                              f"{got['starting_model']['sha256']}")
    got["trainable"] = trainable_counts(model.named_trainable())       # known once the adapter is attached
    got["activation_checkpointing"] = getattr(model, "activation_checkpointing", TINY_CHECKPOINTING)
    got["resumed_from"] = []
    write_json(folder / "receipt.json", got)
    (folder / "resume").mkdir(exist_ok=True)
    write_json(folder / "resume" / "identity.json", run_identity(got))
    return got, model


def resume_start(cfg, card, folder):
    """A run killed between steps continued from its latest resume point: the same card, plan, release and
    configuration, or refused by name; -> (receipt, model, the resume point's state, its record)."""
    point = latest_resume_point(folder)
    identity_file = folder / "resume" / "identity.json"
    stored = json.loads(identity_file.read_text(encoding="utf-8"))
    now = receipt(cfg, card)
    for field in IDENTITY_FIELDS:
        if stored.get(field) != run_identity(now)[field]:
            raise TrainingStopped(f"resume: the {field} differs from the interrupted run's")
    got = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    model = models.for_card(cfg, card, got["charset"])
    if model.init_identity() != got["starting_model"]["sha256"]:
        raise TrainingStopped(f"init: the model starts as {model.init_identity()}, the receipt names "
                              f"{got['starting_model']['sha256']}")
    state = torch.load(point, weights_only=False)
    record = {"step": state["step"], "sha256": hashlib.sha256(point.read_bytes()).hexdigest(),
              "package": release.stamp()}
    got["resumed_from"] = got.get("resumed_from", []) + [record]
    write_json(folder / "receipt.json", got)
    return got, model, state


def loop(cfg, card, model, folder, state=None):
    """Batches in; the curve (with validation and the band checked at the card's cadence) and the checkpoints out;
    with a resume point's state, continued after its step."""
    data, validation, band = trainset_folder(cfg, card), validation_rows(cfg, card), band_of(card)
    synthetic = synthetic_validation_rows(cfg, card) if "synthetic validation" in curves(card) else []
    groups = parameter_groups(model.named_trainable(), card.value("lr"), card.value("vision_rate"))
    optimiser = OPTIMIZERS[card.value("optimizer")]([{"params": g["params"], "lr": g["lr"]} for g in groups],
                                                    lr=card.value("lr"), weight_decay=card.value("weight_decay"))
    schedule = schedule_of(card, optimiser)
    clip = card.value("clip_norm")
    checkpoints, curve, done = {}, [], 0
    if state is not None:
        done = state["step"]
        model.restore(state["model"])
        optimiser.load_state_dict(state["optimiser"])
        if schedule is not None:
            schedule.load_state_dict(state["schedule"])
        text = (folder / "curve.jsonl").read_text(encoding="utf-8")
        kept = folder / f"curve_interrupted_{done}.jsonl"      # the interrupted run's curve, kept as it was
        n = 1
        while kept.exists():                                   # never overwritten: a second resume gets a number
            n += 1
            kept = folder / f"curve_interrupted_{done}_{n}.jsonl"
        kept.write_text(text, encoding="utf-8")
        curve = [json.loads(x) for x in text.splitlines() if json.loads(x)["step"] <= done]
        (folder / "curve.jsonl").write_text("".join(json.dumps(p) + "\n" for p in curve), encoding="utf-8")
        # first_evaluation.json stays as written: the first evaluation the run made
        for step in card.value("checkpoints"):
            if step <= done:
                checkpoints[step] = torch.load(folder / f"checkpoint_{step}.pt", weights_only=False)
        set_random_states(state["random"])
    model.net.train()
    with (folder / "curve.jsonl").open("a" if state is not None else "w", encoding="utf-8") as log:
        for step, batch in enumerate(batches(data, card.value("batch"), card.value("seed"), card.value("steps"),
                                             card.value("sampler")), 1):
            if step <= done:
                continue                                   # the sampler position: the same batches, in order
            loss = model.loss([open_picture(data, r) for r in batch], [r["text"] for r in batch],
                              [r["mask"] for r in batch])
            if not torch.isfinite(loss):
                raise TrainingStopped(f"loss: not a finite number at step {step}")
            rate = optimiser.param_groups[0]["lr"]
            optimiser.zero_grad()
            loss.backward()
            if clip != "off":
                torch.nn.utils.clip_grad_norm_([p for g in groups for p in g["params"]], clip)
            optimiser.step()
            if schedule is not None:
                schedule.step()
            points = [{"step": step, "loss": round(loss.item(), 6), "lr": rate}]
            if validates(card, step):                       # the cadence, every checkpoint and the last step
                points.append({"step": step, "validation_loss": evaluate(model, validation, card.value("batch"))["validation_loss"]})
                points[-1]["memory"] = memory_now()
                if synthetic:                                    # logged only; save() chooses on validation_loss
                    points.append({"step": step,
                                   "synthetic_validation_loss": evaluate(model, synthetic, card.value("batch"))["validation_loss"]})
                if not (folder / "first_evaluation.json").exists():
                    write_json(folder / "first_evaluation.json", points[-1])
                torch.cuda.empty_cache()                         # frees cached memory; no result changes
            for point in points:
                log.write(json.dumps(point) + "\n")
                curve.append(point)
            log.flush()
            stop = band_check(points, band) if band else None
            if stop:
                raise TrainingStopped(f"band: {stop}")
            if step in card.value("checkpoints"):
                checkpoints[step] = model.checkpoint()            # the real model: the adapter only
                torch.save(checkpoints[step], folder / f"checkpoint_{step}.pt")
            if step % RESUME_EVERY == 0 and step < card.value("steps"):
                write_resume_point(folder, step, model, optimiser, schedule)
    return curve, checkpoints


def save(card, model, folder, curve, checkpoints, validation=(), resumed_from=()):
    """The checkpoint the card's rule chooses from the validation scores (or the exact mean of named checkpoints),
    saved as the model; -> the result."""
    scores = {p["step"]: p["validation_loss"] for p in curve if "validation_loss" in p}
    if card.value("choose") == MEAN_RULE:
        steps = list(card.value("mean_steps"))
        chosen = "mean of steps " + ", ".join(str(s) for s in steps)
        digest, loss = model.save_mean([checkpoints[s] for s in steps], folder / "model.pt", validation)
    else:
        chosen = choose(card.value("choose"), scores, sorted(checkpoints))
        model.restore(checkpoints[chosen])
        digest, loss = model.save(folder / "model.pt"), scores[chosen]
    result = {"card": card.id, "chosen": chosen, "chosen_by": card.value("choose"), "model_sha256": digest,
              "validation_loss": loss, "inputs": {"trainset": card.trainset, "card": card.id},
              "steps": card.value("steps"), "package": release.stamp(), "resumed_from": list(resumed_from)}
    write_json(folder / "result.json", result)
    return result


def run(cfg, card_id, folder, resume=False):
    """Train under an approved card into an empty folder, or (resume) continue the run killed in that folder from its
    latest resume point; -> the result record."""
    card = cards.preflight(cfg, card_id)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    models.set_determinism(card.value("model"))
    if resume:
        got, model, state = resume_start(cfg, card, folder)
    else:
        if any(folder.iterdir()):
            raise TrainingStopped(f"run: {folder} is not empty; a run never writes over another")
        (got, model), state = start(cfg, card, folder), None
    curve, checkpoints = loop(cfg, card, model, folder, state)
    return save(card, model, folder, curve, checkpoints, validation_rows(cfg, card), got["resumed_from"])
