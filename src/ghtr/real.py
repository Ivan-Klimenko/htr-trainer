"""The real model (spec training: Every model provides one interface): Qwen3-VL-8B-Instruct with a LoRA adapter, behind
the same interface as the tiny model. Needs the optional libraries (`uv sync --extra real`) and the registered base;
nothing is downloaded (local files only).

Every model-side value comes from the card as a value with a source (adapter.settings): the line height and width
limits, the processor's pixel limits, the prompt, the chat template's hash, the reading settings, the dtype and the LoRA
shape. The picture a model sees is made by one function for the trainer and the reader alike.
"""
import hashlib
import json
import os
import shutil
import tomllib
from importlib.resources import as_file, files
from pathlib import Path

import torch
from PIL import Image

from . import adapter

NAME = "qwen3vl-8b-lora"
MODEL_FILE = "model.json"
PEFT_PREFIX = "base_model.model."      # peft's wrapper in front of the base model's own module names
SETTING_NAMES = ("view", "line_height", "stored_size", "min_width", "max_width", "min_pixels", "max_pixels", "prompt",
                 "chat_template_sha256", "max_new_tokens", "decoding", "repetition_penalty", "dtype", "attention",
                 "lora_rank", "lora_alpha", "lora_dropout", "lora_targets")


def settings_from_card(fields):
    """{name: {"value", "source"}} for the model's settings on a card's recipe."""
    recipe, sources = fields["recipe"], fields["sources"]
    return {name: {"value": recipe[name], "source": sources.get(name, "")} for name in SETTING_NAMES if name in recipe}


def sample_card():
    """The package's level-2 sample card (C0003)."""
    with as_file(files("ghtr").joinpath("sample", "records", "cards", "C0003.toml")) as path:
        return tomllib.loads(Path(path).read_text(encoding="utf-8"))


def sample_lines(n):
    """The first n of the package's rendered sample lines: (pictures, texts)."""
    pictures, texts = [], []
    with as_file(files("ghtr").joinpath("sample", "data", "lines")) as folder:
        for k in range(1, n + 1):
            record = json.loads((Path(folder) / f"line_{k}.png.render.json").read_text(encoding="utf-8"))
            with Image.open(Path(folder) / f"line_{k}.png") as image:
                pictures.append(image.convert("RGB").copy())
            texts.append(record["text"])
    return pictures, texts



ACTIVATION_CHECKPOINTING = "on (the old trainer's gradient_checkpointing_enable)"


PLAIN_VIEW_RULE = ("the old reader's plain view: height = the model's line height, width = round(W x height / H) clamped "
                   "to the card's width limits, BICUBIC, RGB")


def sized(image, settings):
    """A picture at the size the model reads it: T views (and a row read in view "T") resized to the line height; V2
    views as the old loader read them (h = max(line height, stored height), the width scaled with it and clamped to the
    card's limits, BICUBIC), unchanged when they already fit."""
    view = image.info.get("ghtr_view") or settings["view"]
    image = image.convert("RGB")
    if view in ("T", "T/1", "T/2"):
        height = settings["line_height"]
        width = round(image.width * height / image.height)
        width = max(settings["min_width"], min(settings["max_width"], width))
        return image.resize((width, height), Image.BICUBIC)
    size = v2_size(image.size, settings)
    return image if size == image.size else image.resize(size, Image.BICUBIC)


def v2_size(size, settings):
    """The old loader's size for a V2 picture of the given (width, height)."""
    w, h = size
    height = max(settings["line_height"], h)
    width = round(w * height / h)
    return max(settings["min_width"], min(settings["max_width"], width)), height

class Inputs:
    """What the real model is given for a picture: the card's picture rule and the base's processor, without the
    weights (the trainer, the reader, the sheet and the checks all use this one class)."""

    def __init__(self, base, settings):
        from transformers import AutoProcessor

        self.base, self.values = base, settings
        self.settings = adapter.settings(settings, settings["view"]["value"])
        self.base_sha256 = adapter.check_base(base)
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
        self.processor = AutoProcessor.from_pretrained(base["path"], local_files_only=True)
        template = hashlib.sha256((self.processor.chat_template or "").encode("utf-8")).hexdigest()
        if template != self.settings["chat_template_sha256"]:
            raise adapter.AdapterError(f"the base's chat template has sha256 {template}, the card names "
                                       f"{self.settings['chat_template_sha256']}")
        self.processor.image_processor.size = {"shortest_edge": self.settings["min_pixels"],
                                               "longest_edge": self.settings["max_pixels"]}
        self.tokenizer = self.processor.tokenizer

    def picture(self, image):
        """The one picture the model sees, for the trainer and the reader alike."""
        return sized(image, self.settings)

    def prompt_text(self):
        conversation = [{"role": "user", "content": [{"type": "image"},
                                                     {"type": "text", "text": self.settings["prompt"]}]}]
        return self.processor.apply_chat_template(conversation, tokenize=False, add_generation_prompt=True)

    def encode(self, images):
        """The prompt with each picture: input ids, attention, token kinds, pixel values, the image grid (left padding)."""
        self.tokenizer.padding_side = "left"
        return self.processor(text=[self.prompt_text()] * len(images), images=[self.picture(i) for i in images],
                              return_tensors="pt", padding=True)

    def record(self, image):
        """The model input of one picture: its grid, the picture's height and a sha256 over what the model is given."""
        enc = self.encode([image])
        h = hashlib.sha256()
        for key in ("pixel_values", "image_grid_thw", "input_ids"):
            t = enc[key].contiguous()
            h.update(f"{key}\t{t.dtype}\t{list(t.shape)}\n".encode("utf-8"))
            h.update(adapter._raw_bytes(t))
        return {"height": int(self.picture(image).height), "width": int(self.picture(image).width),
                "grid": enc["image_grid_thw"].tolist(), "sha256": h.hexdigest()}


class RealModel:
    """The base with a LoRA adapter (a trained adapter, or a soup's concatenated one)."""

    name = NAME
    doubt_rule = "masked in the token loss"

    def __init__(self, seed, base, settings, state=None):
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForImageTextToText

        self.seed, self.base, self.values = seed, base, settings
        self.inputs = Inputs(base, settings)
        self.settings, self.base_sha256 = self.inputs.settings, self.inputs.base_sha256
        self.tokenizer_sha256 = base["files"]["tokenizer.json"]["sha256"]
        path = base["path"]
        self.processor, self.tokenizer = self.inputs.processor, self.inputs.tokenizer
        dtype = getattr(torch, self.settings["dtype"])
        device = "cuda" if torch.cuda.is_available() else "cpu"
        base_model = AutoModelForImageTextToText.from_pretrained(path, local_files_only=True, dtype=dtype,
                                                                 attn_implementation=self.settings["attention"])
        base_model.gradient_checkpointing_enable()           # as the old trainer always did: memory, not the result
        base_model.enable_input_require_grads()
        self.activation_checkpointing = ACTIVATION_CHECKPOINTING
        rank = state["unit_rank"] * state["parts"] if state else self.settings["lora_rank"]
        alpha = state["alpha"] if state else self.settings["lora_alpha"]
        targets = state["targets"] if state else self.settings["lora_targets"]
        torch.manual_seed(seed)                               # the adapter's init is drawn from the seed
        config = LoraConfig(r=rank, lora_alpha=alpha, lora_dropout=self.settings["lora_dropout"],
                            target_modules=targets)
        self.net = get_peft_model(base_model, config).to(device)
        self.device = device
        self.unit_rank = state["unit_rank"] if state else self.settings["lora_rank"]
        self.parts = state["parts"] if state else 1
        self.alpha = alpha
        self.members = state.get("members", []) if state else []
        if state:
            self._load_tensors(state["tensors"])
        self.end_id = self.tokenizer.convert_tokens_to_ids("<|im_end|>")

    # --- the picture and the processor ---
    def picture(self, image):
        return self.inputs.picture(image)

    def _encode(self, images):
        return self.inputs.encode(images)

    def trainer_input(self, image):
        return self.inputs.record(image)

    def reader_input(self, image):
        return self.inputs.record(image)

    def read_height(self):
        return self.settings.get("line_height")

    def processor_settings(self):
        return dict(self.settings)

    # --- the target and the loss ---
    def _batch(self, images, texts, masks):
        enc = self._encode(images)
        rows, kinds = [], []
        for k, (text, mask) in enumerate(zip(texts, masks)):
            keep = enc["attention_mask"][k].bool()
            prompt = enc["input_ids"][k][keep].tolist()
            ids, labels = adapter.target_labels(self.tokenizer, text, mask)
            rows.append(adapter.join_labels(prompt, ids, labels, self.end_id))
            # the processor's token kinds for the prompt (image tokens marked); the target and end tokens are text (0)
            kinds.append(enc["mm_token_type_ids"][k][keep].tolist() + [0] * (len(ids) + 1))
        width = max(len(ids) for ids, _ in rows)
        pad = self.tokenizer.pad_token_id
        input_ids = torch.full((len(rows), width), pad, dtype=torch.long)
        labels = torch.full((len(rows), width), adapter.IGNORE, dtype=torch.long)
        attention = torch.zeros((len(rows), width), dtype=torch.long)
        token_kinds = torch.zeros((len(rows), width), dtype=torch.long)
        for k, (ids, lab) in enumerate(rows):                 # right padding for the loss
            input_ids[k, : len(ids)] = torch.tensor(ids)
            labels[k, : len(lab)] = torch.tensor(lab)
            attention[k, : len(ids)] = 1
            token_kinds[k, : len(ids)] = torch.tensor(kinds[k])
        return {"input_ids": input_ids.to(self.device), "attention_mask": attention.to(self.device),
                "labels": labels.to(self.device), "mm_token_type_ids": token_kinds.to(self.device),
                "pixel_values": enc["pixel_values"].to(self.device),
                "image_grid_thw": enc["image_grid_thw"].to(self.device),
                "use_cache": False}                   # no key-value cache for a loss (the old trainer's setting)

    def loss(self, images, texts, masks):
        """The mean token loss of the batch (the caller sets train or eval mode)."""
        return self.net(**self._batch(images, texts, masks)).loss

    def loss_weight(self, texts, masks):
        """What the loss's mean is over: the counted target tokens (the end token included)."""
        return sum(sum(1 for x in adapter.target_labels(self.tokenizer, t, m)[1] if x != adapter.IGNORE) + 1
                   for t, m in zip(texts, masks))

    def trainable(self):
        return [p for p in self.net.parameters() if p.requires_grad]

    def named_trainable(self):
        return [(n, p) for n, p in self.net.named_parameters() if p.requires_grad]

    def save_mean(self, states, path, validation=()):
        """The exact mean of the checkpoints' adapters (the concatenated adapter) saved as the model, with this model's
        record; the mean is not loaded into the training model, so its validation loss is not measured here."""
        shape = self.adapter_state()
        members = [{**shape, "tensors": dict(s), "members": []} for s in states]
        digest = adapter.save(path, adapter.soup(members))
        meta = {"model": NAME, "seed": self.seed, "base": self.base, "settings": self.values,
                "activation_checkpointing": self.activation_checkpointing}
        (Path(path) / MODEL_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return digest, None

    def checkpoint(self):
        """The adapter's tensors (a checkpoint holds the adapter, never the base)."""
        return {k: v.clone() for k, v in self.adapter_state()["tensors"].items()}

    def restore(self, tensors):
        self._load_tensors(tensors)

    def logits(self, images, texts, batch_size):
        """Teacher-forced logits over each line's target tokens (no mask), read in batches of batch_size."""
        self.net.eval()
        out = []
        with torch.no_grad():
            for start in range(0, len(images), batch_size):
                batch = self._batch(images[start:start + batch_size], texts[start:start + batch_size],
                                    [[] for _ in texts[start:start + batch_size]])
                logits = self.net(**{k: v for k, v in batch.items() if k != "labels"}).logits
                for k in range(logits.shape[0]):
                    where = (batch["labels"][k] != adapter.IGNORE).nonzero().flatten() - 1
                    out.append(logits[k, where].float().cpu())
        return out

    # --- reading ---
    def read(self, images, batch_size=8):
        """Greedy reading in batches of batch_size, with the card's reading settings."""
        if self.settings["decoding"] != "greedy":
            raise adapter.AdapterError(f"decoding {self.settings['decoding']!r}: only greedy reading is built")
        self.net.eval()
        texts = []
        with torch.no_grad():
            for start in range(0, len(images), batch_size):
                enc = {k: v.to(self.device) for k, v in self._encode(images[start:start + batch_size]).items()}
                made = self.net.generate(**enc, max_new_tokens=self.settings["max_new_tokens"], do_sample=False,
                                         repetition_penalty=self.values.get("repetition_penalty", {}).get("value",
                                                                                                         1.0),
                                         eos_token_id=self.end_id)
                new = made[:, enc["input_ids"].shape[1]:]
                texts += [t.strip() for t in self.tokenizer.batch_decode(new, skip_special_tokens=True)]
        return texts

    # --- the adapter, save and load ---
    def adapter_state(self):
        from peft import get_peft_model_state_dict

        state = get_peft_model_state_dict(self.net)
        tensors, modules = {}, set()
        for key, tensor in state.items():
            for part in ("lora_A", "lora_B"):
                tail = f".{part}.weight"
                if key.endswith(tail):
                    module = key[: -len(tail)]
                    module = module[len(PEFT_PREFIX):] if module.startswith(PEFT_PREFIX) else module
                    modules.add(module)
                    tensors[f"{module}.{part}"] = tensor.detach().cpu()
        return {"base_sha256": self.base_sha256, "tokenizer_sha256": self.tokenizer_sha256,
                "unit_rank": self.unit_rank, "parts": self.parts, "alpha": self.alpha, "targets": sorted(modules),
                "tensors": tensors, "members": self.members}

    def _load_tensors(self, tensors):
        from peft import set_peft_model_state_dict

        state = {}
        for name, tensor in tensors.items():
            module, part = name.rsplit(".", 1)
            state[f"{PEFT_PREFIX}{module}.{part}.weight"] = tensor
        result = set_peft_model_state_dict(self.net, state)
        unexpected = [k for k in getattr(result, "unexpected_keys", []) if "lora_" in k]
        if unexpected:
            raise adapter.AdapterError(f"the adapter has tensors the model does not: {unexpected[:3]}")

    def init_identity(self):
        return adapter.start_identity(self.base_sha256, self.seed, self.settings["lora_rank"],
                                      self.settings["lora_alpha"], [self.settings["lora_targets"]], "LoRA default")

    def hash(self):
        return adapter.digest(self.adapter_state())

    def save(self, folder):
        digest = adapter.save(folder, self.adapter_state())
        meta = {"model": NAME, "seed": self.seed, "base": self.base, "settings": self.values,
                "activation_checkpointing": self.activation_checkpointing}
        (Path(folder) / MODEL_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return digest


def load(folder):
    """A saved adapter or soup with its model record: the base, the settings and the seed it was made with."""
    folder = Path(folder)
    meta = json.loads((folder / MODEL_FILE).read_text(encoding="utf-8"))
    state = adapter.load(folder)
    model = RealModel(meta["seed"], meta["base"], meta["settings"], state=state)
    if model.hash() != adapter.digest(state):
        raise adapter.AdapterError(f"{folder}: the model built from the adapter does not hash to the adapter")
    return model


def save_soup(folder, members_folders):
    """A soup of saved real models: the concatenated adapter, with the first member's model record."""
    states = [adapter.load(f) for f in members_folders]
    digest = adapter.save(folder, adapter.soup(states))
    meta = json.loads((Path(members_folders[0]) / MODEL_FILE).read_text(encoding="utf-8"))
    (Path(folder) / MODEL_FILE).write_text(json.dumps(meta, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return digest


TINY_TEXT = {"hidden_size": 64, "intermediate_size": 128, "num_hidden_layers": 2, "num_attention_heads": 4,
             "num_key_value_heads": 2, "head_dim": 16}
TINY_VISION = {"depth": 2, "hidden_size": 64, "intermediate_size": 128, "num_heads": 4, "out_hidden_size": 64,
               "deepstack_visual_indexes": [0, 1]}


def tiny_base(base, folder):
    """A tiny, randomly initialised model of the base's own architecture, with the base's tokenizer, processor and
    chat template (no weights copied), registered as a base: for checks whose arithmetic, not size, is the point."""
    import torch
    from transformers import Qwen3VLConfig, Qwen3VLForConditionalGeneration

    source, folder = Path(base["path"]), Path(folder)
    folder.mkdir(parents=True)
    for name in base["files"]:
        if not name.endswith((".safetensors", ".safetensors.index.json")):
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / name, folder / name)
    config = json.loads((source / "config.json").read_text(encoding="utf-8"))
    config["text_config"].update(TINY_TEXT)
    scaling = dict(config["text_config"].get("rope_scaling") or {})
    if "mrope_section" in scaling:
        scaling["mrope_section"] = [4, 2, 2]                 # sums to head_dim / 2
        config["text_config"]["rope_scaling"] = scaling
    config["vision_config"].update(TINY_VISION)
    torch.manual_seed(0)
    Qwen3VLForConditionalGeneration(Qwen3VLConfig(**config)).to(torch.bfloat16).save_pretrained(folder)
    return adapter.register_base(folder)
