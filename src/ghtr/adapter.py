"""The real model's adapter, the parts that need no model (spec training: Every model provides one interface; spec
soups: An average of models is the exact mean of their changes).

An adapter here is a dict: base_sha256, tokenizer_sha256, unit_rank, parts (1 for a trained adapter; the number of
trained adapters a soup concatenates), alpha (alpha per part times parts, so alpha / rank stays the trained scale),
targets (the module names), and tensors {"<module>.lora_A": [rank, in], "<module>.lora_B": [out, rank]}. Its change of a
module's weight is (alpha / rank) · B · A.

The doubt rule "masked in the loss": a target token whose characters touch a masked span gets the ignore label; prompt
tokens never count; the end token counts.
"""
import hashlib
import json
from pathlib import Path

import torch

IGNORE = -100
META = "adapter.json"
TENSORS = "tensors.pt"


class AdapterError(Exception):
    pass


# --- the target and its labels ---------------------------------------------------------------------------------------

def _touches(start, end, mask):
    return end > start and any(start < b and a < end for a, b in mask)


def target_labels(tokenizer, text, mask):
    """The target's token ids and labels: a token whose characters touch a masked span is ignored in the loss."""
    encoded = tokenizer(text, return_offsets_mapping=True, add_special_tokens=False)
    ids = list(encoded["input_ids"])
    offsets = [tuple(o) for o in encoded["offset_mapping"]]
    labels = [IGNORE if _touches(s, e, mask) else i for i, (s, e) in zip(ids, offsets)]
    if ids and all(x == IGNORE for x in labels):
        raise AdapterError("nothing left to learn: every token of the line is masked")
    return ids, labels


def join_labels(prompt_ids, target_ids, target_labels, end_id):
    """The model's input ids and labels: the prompt never counts, the end token does."""
    ids = list(prompt_ids) + list(target_ids) + [end_id]
    labels = [IGNORE] * len(prompt_ids) + list(target_labels) + [end_id]
    return ids, labels


# --- identity and the base ------------------------------------------------------------------------------------------

def start_identity(base_sha256, seed, unit_rank, alpha, targets, init):
    """What a training start is: the base, the seed and the adapter's shape and initialisation."""
    data = {"base_sha256": base_sha256, "seed": seed, "unit_rank": unit_rank, "alpha": alpha,
            "targets": sorted(targets), "init": init}
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


BASE_RULE = "every file of the folder except those under hidden folders (a name starting with '.')"


def _files(folder):
    """The base's files by BASE_RULE: a download tool's own cache (.cache/huggingface) is not the base."""
    folder = Path(folder)
    return sorted(p for p in folder.rglob("*") if p.is_file()
                  and not any(part.startswith(".") for part in p.relative_to(folder).parts[:-1]))


def register_base(folder):
    """Hash the base model's files once: each file's size, modification time and sha256, and one sha256 over them."""
    folder = Path(folder)
    files = {}
    for path in _files(folder):
        stat = path.stat()
        files[path.relative_to(folder).as_posix()] = {"bytes": stat.st_size, "mtime_ns": stat.st_mtime_ns,
                                                       "sha256": _sha256(path)}
    total = hashlib.sha256("".join(f"{name}\t{row['sha256']}\n" for name, row in sorted(files.items()))
                           .encode("utf-8")).hexdigest()
    return {"path": str(folder), "rule": BASE_RULE, "files": files, "sha256": total}


def check_base(record):
    """The base's sha256 if every file still has the size and time it was hashed with; else refused."""
    folder = Path(record["path"])
    present = {p.relative_to(folder).as_posix() for p in _files(folder)} if folder.is_dir() else set()
    for name in sorted(present | set(record["files"])):
        row = record["files"].get(name)
        path = folder / name
        if row is None or not path.is_file():
            raise AdapterError(f"{name}: the base at {folder} changed since it was hashed (a file came or went); "
                               "re-hash it before use")
        stat = path.stat()
        if (stat.st_size, stat.st_mtime_ns) != (row["bytes"], row["mtime_ns"]):
            raise AdapterError(f"{name}: the base at {folder} changed since it was hashed (size or time); "
                               "re-hash it before use")
    return record["sha256"]


# --- save and load ---------------------------------------------------------------------------------------------------

def _raw_bytes(tensor):
    """A tensor's bytes; through NumPy where it is installed (the real model's environment), else element by element."""
    flat = tensor.flatten().view(torch.uint8)
    try:
        return flat.numpy().tobytes()
    except RuntimeError:                      # torch without NumPy (level 1)
        return bytes(flat.tolist())


SHAPE = ("base_sha256", "tokenizer_sha256", "unit_rank", "parts", "alpha", "targets")


def digest(adapter):
    """sha256 over the adapter's shape fields and its tensors (by name: dtype, shape, bytes)."""
    h = hashlib.sha256(json.dumps({k: adapter[k] for k in SHAPE}, sort_keys=True).encode("utf-8"))
    for name, tensor in sorted(adapter["tensors"].items()):
        t = tensor.detach().contiguous().cpu()
        h.update(f"{name}\t{t.dtype}\t{list(t.shape)}\n".encode("utf-8"))
        h.update(_raw_bytes(t))
    return h.hexdigest()


def save(folder, adapter):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    torch.save({k: v.detach().contiguous().cpu() for k, v in adapter["tensors"].items()}, folder / TENSORS)
    meta = {**{k: adapter[k] for k in SHAPE}, "members": adapter.get("members", []), "sha256": digest(adapter)}
    (folder / META).write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta["sha256"]


def load(folder):
    """The one loader, for a trained adapter and a soup alike."""
    folder = Path(folder)
    meta = json.loads((folder / META).read_text(encoding="utf-8"))
    adapter = {**{k: meta[k] for k in SHAPE}, "members": meta.get("members", []),
               "tensors": torch.load(folder / TENSORS, weights_only=True)}
    if digest(adapter) != meta["sha256"]:
        raise AdapterError(f"{folder}: the tensors and settings do not match the hash saved with them")
    return adapter


# --- the change and the soup -----------------------------------------------------------------------------------------

def rank(adapter):
    return adapter["unit_rank"] * adapter["parts"]


def change(adapter, module):
    """(alpha / rank) · B · A, in float64."""
    a = adapter["tensors"][f"{module}.lora_A"].to(torch.float64)
    b = adapter["tensors"][f"{module}.lora_B"].to(torch.float64)
    return (adapter["alpha"] / rank(adapter)) * (b @ a)


def _shape_of(adapter):
    return {"base_sha256": adapter["base_sha256"], "unit_rank": adapter["unit_rank"],
            "alpha": adapter["alpha"] / adapter["parts"], "targets": sorted(adapter["targets"]),
            "tokenizer_sha256": adapter["tokenizer_sha256"]}


def check_members(members):
    """Members share the base, the unit rank, the alpha per part, the target modules and the tokenizer."""
    if len(members) < 2:
        raise AdapterError("a soup needs at least two members")
    first = _shape_of(members[0])
    for n, member in enumerate(members[1:], start=2):
        shape = _shape_of(member)
        for field in first:
            if shape[field] != first[field]:
                raise AdapterError(f"{field}: member 1 has {first[field]}, member {n} has {shape[field]}; "
                                   "the soup is not built")


def soup(members):
    """The concatenated adapter: B = [B1/N ... BN/N], A = [A1; ...; AN] — exactly the mean of the members' changes."""
    check_members(members)
    n = len(members)
    tensors = {}
    for module in members[0]["targets"]:
        tensors[f"{module}.lora_A"] = torch.cat([m["tensors"][f"{module}.lora_A"] for m in members], dim=0)
        tensors[f"{module}.lora_B"] = torch.cat([m["tensors"][f"{module}.lora_B"] / n for m in members], dim=1)
    parts = sum(m["parts"] for m in members)
    first = members[0]
    return {"base_sha256": first["base_sha256"], "tokenizer_sha256": first["tokenizer_sha256"],
            "unit_rank": first["unit_rank"], "parts": parts, "alpha": first["alpha"] / first["parts"] * parts,
            "targets": list(first["targets"]), "tensors": tensors,
            "members": [{"sha256": digest(m), "parts": m["parts"]} for m in members]}


# --- settings are values with sources --------------------------------------------------------------------------------

COMMON = ("min_pixels", "max_pixels", "prompt", "chat_template_sha256", "max_new_tokens", "decoding")
BY_VIEW = {"T/1": ("line_height",), "V2/1": ("stored_size",), "T/2": ("line_height",), "V2/2": ("stored_size",)}


def settings(values, view):
    """The processor and reading settings for a view, each a value with a source; -> {name: value}."""
    if view not in BY_VIEW:
        raise AdapterError(f"view {view!r}: settings exist for {', '.join(BY_VIEW)}")
    for name in BY_VIEW[view] + COMMON:
        row = values.get(name)
        if row is None or row.get("value") in (None, ""):
            raise AdapterError(f"{name} is not set")
        if not str(row.get("source") or "").strip():
            raise AdapterError(f"{name} has no source")
    return {name: row["value"] for name, row in values.items()}


def settings_sources(values):
    return {name: row["source"] for name, row in values.items()}
