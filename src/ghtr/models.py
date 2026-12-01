"""Models behind one interface (spec training: Every model provides one interface).

A model gives: its processor with named settings, its target with its rule for doubtful characters, its loss, save and
load with a hash, and read. Level 1 uses "tiny-sample": a small CRNN with CTC loss, written here, with random weights
drawn from the seed; the real model's adapter comes with level 2.
"""
import hashlib
import io
import json
from pathlib import Path

import torch
from torch import nn

TINY = "tiny-sample"
TINY_SETTINGS = {"height": 32, "grey": True, "keep_aspect": True, "pad": "to the batch"}
TINY_DOUBT = "drop masked characters from the target"
SETTINGS = {TINY: TINY_SETTINGS}


class ModelError(Exception):
    pass


class CRNN(nn.Module):
    """Three convolution blocks, one bidirectional GRU, one linear layer onto the characters and the CTC blank."""

    def __init__(self, classes):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2, 2),
            nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2, 2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d((2, 1), (2, 1)))
        self.rnn = nn.GRU(64 * 4, 64, bidirectional=True, batch_first=True)
        self.out = nn.Linear(128, classes)

    def forward(self, x):                                   # x: [batch, 1, 32, width]
        features = self.conv(x)                             # [batch, 64, 4, width / 4]
        b, c, h, w = features.shape
        sequence = features.permute(0, 3, 1, 2).reshape(b, w, c * h)
        return self.out(self.rnn(sequence)[0])              # [batch, width / 4, classes]


class TinySample:
    """The level-1 model: the CRNN, its processor and its CTC target."""

    name = TINY
    doubt_rule = TINY_DOUBT

    def __init__(self, charset, seed):
        self.charset, self.seed = charset, seed
        torch.manual_seed(seed)
        self.net = CRNN(len(charset) + 1)                   # class 0 is the CTC blank
        self.index = {ch: i + 1 for i, ch in enumerate(charset)}

    # --- processor ---
    def processor_settings(self):
        return dict(TINY_SETTINGS)

    def processor(self, image):
        return PROCESSORS[self.name](image)

    def batch(self, images):
        """Processor outputs padded with white to the widest of the batch."""
        tensors = [self.processor(image) for image in images]
        width = max(t.shape[-1] for t in tensors)
        out = torch.ones(len(tensors), 1, TINY_SETTINGS["height"], width)
        for i, t in enumerate(tensors):
            out[i, :, :, : t.shape[-1]] = t
        return out

    # --- target and loss ---
    def target(self, text, mask):
        """The CTC target: masked characters are dropped (the tiny model's doubt rule)."""
        masked = {i for a, b in mask for i in range(a, b)}
        out = []
        for i, ch in enumerate(text):
            if i in masked:
                continue
            if ch not in self.index:
                raise ModelError(f"character {ch!r} is not in the model's character set")
            out.append(self.index[ch])
        return out

    def loss(self, images, texts, masks):
        logits = self.net(self.batch(images))               # [batch, steps, classes]
        log_probs = logits.log_softmax(-1).permute(1, 0, 2)  # [steps, batch, classes]
        targets = [self.target(t, m) for t, m in zip(texts, masks)]
        flat = torch.tensor([i for t in targets for i in t], dtype=torch.long)
        lengths = torch.tensor([len(t) for t in targets], dtype=torch.long)
        steps = torch.full((len(targets),), log_probs.shape[0], dtype=torch.long)
        return nn.functional.ctc_loss(log_probs, flat, steps, lengths, blank=0, zero_infinity=True)

    # --- reading ---
    def read(self, images):
        """Greedy CTC reading of each picture."""
        self.net.eval()
        with torch.no_grad():
            best = self.net(self.batch(images)).argmax(-1)
        self.net.train()
        out = []
        for row in best.tolist():
            chars, last = [], 0
            for k in row:
                if k != last and k != 0:
                    chars.append(self.charset[k - 1])
                last = k
            out.append("".join(chars))
        return out

    # --- what the model is given, checkpoints ---
    def trainer_input(self, image):
        return model_input(self.name, image)

    def reader_input(self, image):
        return model_input(self.name, image)

    def read_height(self):
        return TINY_SETTINGS["height"]

    def loss_weight(self, texts, masks):
        """What the loss's mean is over: the lines (CTC's mean reduction)."""
        return len(texts)

    def trainable(self):
        return list(self.net.parameters())

    def named_trainable(self):
        return list(self.net.named_parameters())

    def save_mean(self, states, path, validation=()):
        """The exact mean of checkpoint states saved as the model; -> (hash, validation loss of the mean)."""
        import torch as _torch

        self.restore({k: sum(s[k] for s in states) / len(states) for k in states[0]})
        loss = None
        if validation:
            images = [open_row_picture(r) for r in validation]
            self.net.eval()
            with _torch.no_grad():
                loss = round(float(self.loss(images, [r["text"] for r in validation],
                                             [r["mask"] for r in validation])), 6)
            self.net.train()
        return self.save(path), loss

    def checkpoint(self):
        return {k: v.detach().clone() for k, v in self.net.state_dict().items()}

    def restore(self, state):
        self.net.load_state_dict(state)

    # --- identity, save and load ---
    def init_identity(self):
        return start_identity(self.name, self.seed)

    def hash(self):
        """sha256 of the parameters (in name order, as raw bytes) and the character set."""
        h = hashlib.sha256(self.charset.encode("utf-8"))
        for name, tensor in sorted(self.net.state_dict().items()):
            h.update(name.encode("utf-8"))
            h.update(bytes(tensor.detach().contiguous().flatten().view(torch.uint8).tolist()))
        return h.hexdigest()

    def save(self, path):
        buffer = io.BytesIO()
        torch.save({"state": self.net.state_dict()}, buffer)
        meta = {"model": self.name, "charset": self.charset, "seed": self.seed, "sha256": self.hash()}
        Path(path).write_bytes(buffer.getvalue())
        Path(str(path) + ".json").write_text(json.dumps(meta, ensure_ascii=False) + "\n", encoding="utf-8")
        return meta["sha256"]


def tiny_processor(image):
    """A picture -> [1, 32, width] floats in 0..1: grey, height 32, aspect kept."""
    grey = image.convert("L")
    width = max(4, round(grey.size[0] * TINY_SETTINGS["height"] / grey.size[1]))
    small = grey.resize((width, TINY_SETTINGS["height"]))
    data = torch.frombuffer(bytearray(small.tobytes()), dtype=torch.uint8).float() / 255.0
    return data.reshape(1, TINY_SETTINGS["height"], width)


PROCESSORS = {TINY: tiny_processor}


def model_input(name, image):
    """What a model is given for a picture: the processor's output, its height and its sha256."""
    tensor = PROCESSORS[name](image)
    return {"height": int(tensor.shape[-2]), "width": int(tensor.shape[-1]),
            "sha256": hashlib.sha256(bytes(tensor.contiguous().flatten().view(torch.uint8).tolist())).hexdigest()}


def start_identity(name, seed):
    """The identity of a randomly initialised model: what it is and its seed."""
    return hashlib.sha256(f"{name}:random init:seed={seed}".encode("utf-8")).hexdigest()


LEVEL1_DETERMINISM = "level 1: deterministic algorithms, one CPU thread"


def set_level1_determinism():
    """The tiny model on one CPU thread gives the same numbers for the same seed (spec training); an explicit call of
    the level-1 run, never a side effect of fetching a model."""
    torch.use_deterministic_algorithms(True)
    torch.set_num_threads(1)
    return LEVEL1_DETERMINISM


REAL = "qwen3vl-8b-lora"     # the real model (level 2): ghtr.real, with the optional libraries


def get(name, charset, seed, base=None, settings=None):
    """A model with fresh weights: the tiny model from its seed; the real one on the registered base with the card's
    settings (values with sources) and a LoRA adapter drawn from the seed."""
    if name == REAL:
        from . import real

        if base is None or settings is None:
            raise ModelError(f"{REAL} needs the registered base and the card's settings")
        return real.RealModel(seed, base, settings)
    if name != TINY:
        raise ModelError(f"model {name!r} is not available")
    return TinySample(charset, seed)


def load(path):
    """A saved model: the tiny model's file, or a real model's folder (adapter or soup, one loader)."""
    if Path(path).is_dir():
        from . import real

        return real.load(path)
    meta = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    model = get(meta["model"], meta["charset"], meta["seed"])
    model.net.load_state_dict(torch.load(path, weights_only=True)["state"])
    if model.hash() != meta["sha256"]:
        raise ModelError(f"{path}: the parameters do not match the hash saved with them")
    return model


# --- one entry for a card: which model, its base, its settings, its start, its inputs ------------------------------------

BASES = "bases"           # <model root>/bases/<name>.json: a registered base (adapter.register_base)
LEVEL2_DETERMINISM = ("level 2: deterministic checks of the inputs and of the same saved model read twice, never "
                      "curves (spec training)")


def is_real(card):
    return card.value("model") == REAL


def base_record(cfg, name):
    """A registered base by name, checked against its files (size and time; a change needs a re-hash)."""
    from . import adapter

    path = cfg.model_root / BASES / f"{name}.json"
    if not path.is_file():
        raise ModelError(f"base {name!r} is not registered under the model root ({BASES}/{name}.json)")
    record = json.loads(path.read_text(encoding="utf-8"))
    try:
        adapter.check_base(record)
    except adapter.AdapterError as e:
        raise ModelError(str(e)) from None
    return record


def register_base(cfg, name, folder):
    """Hash a base once and register it by name under the model root (written once)."""
    from . import adapter
    from .roots import create_record

    path = cfg.model_root / BASES / f"{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    record = adapter.register_base(folder)
    try:
        create_record(path, (json.dumps(record, indent=1) + "\n").encode("utf-8"))
    except FileExistsError:
        raise ModelError(f"base {name!r} is already registered") from None
    return record


def card_settings(card):
    from . import real

    return real.settings_from_card(card.fields)


def for_card(cfg, card, charset):
    """The model a card trains: the tiny model from its seed, or the real one on the card's registered base."""
    if is_real(card):
        return get(REAL, charset, card.value("seed"), base=base_record(cfg, card.value("base")),
                   settings=card_settings(card))
    return get(card.value("model"), charset, card.value("seed"))


def processor_record(card):
    """The receipt's processor: the tiny model's fixed settings, or the real model's card values with sources."""
    if is_real(card):
        return card_settings(card)
    return dict(SETTINGS[card.value("model")])


def start_for_card(cfg, card):
    """The identity of the model the card starts from."""
    if is_real(card):
        from . import adapter

        base = base_record(cfg, card.value("base"))
        return adapter.start_identity(base["sha256"], card.value("seed"), card.value("lora_rank"),
                                      card.value("lora_alpha"), [card.value("lora_targets")], "LoRA default")
    return start_identity(card.value("model"), card.value("seed"))


def determinism(name):
    return LEVEL2_DETERMINISM if name == REAL else LEVEL1_DETERMINISM


def set_determinism(name):
    """Level 1: deterministic algorithms on one CPU thread. Level 2: seeds only (the checks are deterministic)."""
    if name == REAL:
        return LEVEL2_DETERMINISM
    return set_level1_determinism()


def input_maker(cfg, card):
    """image -> its model input record, as the card's model is given it (the sheet and its check use this)."""
    if is_real(card):
        from . import real

        inputs = real.Inputs(base_record(cfg, card.value("base")), card_settings(card))
        return inputs.record
    name = card.value("model")
    return lambda image: model_input(name, image)


def inputs_of_saved(path):
    """image -> model input record for a saved model (a read's check), without loading a real model's weights."""
    if Path(path).is_dir():
        from . import real

        meta = json.loads((Path(path) / real.MODEL_FILE).read_text(encoding="utf-8"))
        return real.Inputs(meta["base"], meta["settings"]).record
    meta = json.loads(Path(str(path) + ".json").read_text(encoding="utf-8"))
    return lambda image: model_input(meta["model"], image)


def open_row_picture(row):
    """A validation row's picture through the trainer's loader (the row carries its folder)."""
    from .loader import open_picture

    return open_picture(row["_folder"], row)
