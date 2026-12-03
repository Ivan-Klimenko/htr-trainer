"""training: Every model provides one interface. soups: An average of models is the exact mean of their changes.

The real model's adapter (level 2): a LoRA adapter on the base model, behind the same interface as the tiny model.
Its logic that needs no model is tested here anywhere, against a made-up tokenizer and a tiny random layer:

- the doubt rule "masked in the loss": masked character spans map to the target tokens that touch them (a token
  straddling a mask edge is masked; a character split over several byte tokens masks all of them); prompt tokens never
  count in the loss;
- the start identity (base hash, seed, rank, alpha, target modules, init) and the base registration (path, size and
  modification time of each file, sha256): a base whose size or time differs from its record is refused until re-hashed;
- save and load with a hash over the tensors, the base and the tokenizer;
- processor and reading settings as values with sources, never constants: each named, each with where it comes from;
- the soup as a concatenated adapter: B = [B1/N ... BN/N], A = [A1; ...; AN] gives exactly the mean of the members'
  changes; a soup can be a member (ranks add; the record states the parts); members must share base, unit rank,
  alpha and target modules.

What needs the real tokenizer, processor and weights is the named group `real_model`: it runs where the configuration
names the registered base (GHTR_REAL_MODEL) and is otherwise reported by name and count as "not run here: needs the
real model input", never skipped in silence.
"""
import json
import os
import subprocess
import sys

import pytest
import torch



GEO = "ქართული"          # seven Mkhedruli letters, three UTF-8 bytes each


class MadeUpTokenizer:
    """Byte-level pieces like the real one: ASCII letters merge in pairs; a Georgian letter is two tokens that both point
    at that one character (its bytes split 2 + 1); a space is its own token."""

    def __call__(self, text, return_offsets_mapping=True, add_special_tokens=False):
        ids, offsets, i = [], [], 0
        while i < len(text):
            ch = text[i]
            if ch.isascii() and ch.isalpha() and i + 1 < len(text) and text[i + 1].isascii() and text[i + 1].isalpha():
                ids.append(1000 + ord(ch)); offsets.append((i, i + 2)); i += 2
            elif not ch.isascii():
                ids += [2000 + ord(ch) % 500, 3000 + ord(ch) % 500]; offsets += [(i, i + 1), (i, i + 1)]; i += 1
            else:
                ids.append(ord(ch)); offsets.append((i, i + 1)); i += 1
        return {"input_ids": ids, "offset_mapping": offsets}


# --- the doubt rule: masked in the loss ------------------------------------------------------------------------------

def test_masked_characters_mask_their_tokens():
    """training: Every model provides one interface"""
    from ghtr import adapter

    tok = MadeUpTokenizer()
    text = "ab" + GEO                                   # tokens: "ab" | 7 letters x 2 byte tokens
    ids, labels = adapter.target_labels(tok, text, [])
    assert labels == ids and len(ids) == 1 + 14
    _, labels = adapter.target_labels(tok, text, [(2, 3)])        # the first Georgian letter
    assert labels[1:3] == [adapter.IGNORE, adapter.IGNORE] and adapter.IGNORE not in labels[3:] + labels[:1]
    _, labels = adapter.target_labels(tok, text, [(1, 2)])        # half of the merged "ab": the token straddles the edge
    assert labels[0] == adapter.IGNORE and adapter.IGNORE not in labels[1:]
    _, labels = adapter.target_labels(tok, text, [(3, 5)])        # letters 2-3: four byte tokens
    assert labels.count(adapter.IGNORE) == 4 and labels[3:7] == [adapter.IGNORE] * 4


def test_prompt_never_counts_and_the_end_token_does():
    """training: Every model provides one interface"""
    from ghtr import adapter

    ids, labels = adapter.join_labels(prompt_ids=[7, 8, 9], target_ids=[21, 22], target_labels=[21, adapter.IGNORE],
                                      end_id=2)
    assert ids == [7, 8, 9, 21, 22, 2]
    assert labels == [adapter.IGNORE] * 3 + [21, adapter.IGNORE, 2]


def test_a_line_all_masked_is_refused():
    """training: Every model provides one interface"""
    from ghtr import adapter

    with pytest.raises(adapter.AdapterError, match="nothing left to learn"):
        adapter.target_labels(MadeUpTokenizer(), GEO, [(0, len(GEO))])


# --- identity, base registration, save and load ----------------------------------------------------------------------

def test_start_identity_names_everything_the_start_depends_on():
    """training: Every model provides one interface"""
    from ghtr import adapter

    base = dict(base_sha256="b" * 64, seed=1, unit_rank=32, alpha=64, targets=("q_proj", "v_proj"), init="lora default")
    first = adapter.start_identity(**base)
    assert first == adapter.start_identity(**base)
    for key, other in (("base_sha256", "c" * 64), ("seed", 2), ("unit_rank", 16), ("alpha", 32),
                       ("targets", ("q_proj",)), ("init", "gaussian")):
        assert adapter.start_identity(**{**base, key: other}) != first, key


def test_base_is_refused_after_a_change_until_rehashed(tmp_path):
    """training: Every model provides one interface"""
    from ghtr import adapter

    base = tmp_path / "base"
    base.mkdir()
    (base / "model-00001.safetensors").write_bytes(b"x" * 100)
    (base / "config.json").write_text("{}", encoding="utf-8")
    record = adapter.register_base(base)
    assert set(record["files"]) == {"model-00001.safetensors", "config.json"} and len(record["sha256"]) == 64
    assert adapter.check_base(record) == record["sha256"]
    os.utime(base / "model-00001.safetensors", ns=(1, 1))
    with pytest.raises(adapter.AdapterError, match=r"model-00001\.safetensors.*changed since it was hashed"):
        adapter.check_base(record)
    again = adapter.register_base(base)
    assert again["sha256"] == record["sha256"]                    # same bytes: the full re-hash confirms it
    assert adapter.check_base(again) == record["sha256"]


def test_base_record_leaves_out_hidden_caches(tmp_path):
    """training: Every model provides one interface

    A downloaded base folder holds the download tool's own cache (.cache/huggingface: locks and metadata); it is not the
    base, is left out of the record, and a change there does not refuse the base."""
    from ghtr import adapter

    base = tmp_path / "base"
    (base / ".cache" / "huggingface" / "download").mkdir(parents=True)
    (base / "model.safetensors").write_bytes(b"w" * 10)
    (base / ".cache" / "huggingface" / "download" / "model.safetensors.lock").write_text("", encoding="utf-8")
    record = adapter.register_base(base)
    assert set(record["files"]) == {"model.safetensors"}
    assert record["rule"] == adapter.BASE_RULE == "every file of the folder except those under hidden folders (a name starting with '.')"
    (base / ".cache" / "huggingface" / "download" / "new.metadata").write_text("x", encoding="utf-8")
    assert adapter.check_base(record) == record["sha256"]


def _tiny_adapter(seed, unit_rank=2, parts=1, alpha=4, base_sha256="b" * 64, targets=("layer",)):
    g = torch.Generator().manual_seed(seed)
    rank = unit_rank * parts
    tensors = {"layer.lora_A": torch.randn(rank, 5, generator=g, dtype=torch.float64),
               "layer.lora_B": torch.randn(3, rank, generator=g, dtype=torch.float64)}
    return {"base_sha256": base_sha256, "tokenizer_sha256": "t" * 64, "unit_rank": unit_rank, "parts": parts,
            "alpha": alpha * parts, "targets": list(targets), "tensors": tensors}


def test_adapter_saves_and_loads_by_hash(tmp_path):
    """training: Every model provides one interface"""
    from ghtr import adapter

    made = _tiny_adapter(1)
    digest = adapter.save(tmp_path / "adapter", made)
    loaded = adapter.load(tmp_path / "adapter")
    assert adapter.digest(loaded) == digest and torch.equal(loaded["tensors"]["layer.lora_A"],
                                                            made["tensors"]["layer.lora_A"])
    assert adapter.digest({**made, "base_sha256": "c" * 64}) != digest      # the base is part of the identity
    meta = json.loads((tmp_path / "adapter" / "adapter.json").read_text(encoding="utf-8"))
    meta["alpha"] = 8
    (tmp_path / "adapter" / "adapter.json").write_text(json.dumps(meta), encoding="utf-8")
    with pytest.raises(adapter.AdapterError, match="do not match the hash saved with them"):
        adapter.load(tmp_path / "adapter")


# --- settings are values with sources --------------------------------------------------------------------------------

def _settings(**changes):
    values = {"line_height": {"value": 40, "source": "card C9: the line height the model trained at"},
              "min_pixels": {"value": 3136, "source": "processor docs, pinned version"},
              "max_pixels": {"value": 1003520, "source": "processor docs, pinned version"},
              "prompt": {"value": "Read the line.", "source": "card C9"},
              "chat_template_sha256": {"value": "a" * 64, "source": "the base's tokenizer_config.json"},
              "max_new_tokens": {"value": 128, "source": "card C9: longest test line in tokens x 1.5"},
              "decoding": {"value": "greedy", "source": "generation docs, pinned version"}}
    values.update(changes)
    return values


def test_settings_are_values_with_sources():
    """training: Every model provides one interface"""
    from ghtr import adapter

    flat = adapter.settings(_settings(), view="T/1")
    assert flat["line_height"] == 40 and flat["decoding"] == "greedy"
    assert adapter.settings_sources(_settings())["min_pixels"] == "processor docs, pinned version"
    with pytest.raises(adapter.AdapterError, match="max_pixels has no source"):
        adapter.settings(_settings(max_pixels={"value": 1003520, "source": ""}), view="T/1")
    without = _settings()
    del without["prompt"]
    with pytest.raises(adapter.AdapterError, match="prompt is not set"):
        adapter.settings(without, view="T/1")
    with pytest.raises(adapter.AdapterError, match="stored_size is not set"):
        adapter.settings(_settings(), view="V2/1")                 # V2/1 lines are read at their stored size


# --- soups: the concatenated adapter ---------------------------------------------------------------------------------

def _mean(changes):
    return sum(changes) / len(changes)


@pytest.mark.parametrize("n", [2, 3])
def test_soup_is_mean_of_changes(n):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import adapter

    members = [_tiny_adapter(seed) for seed in range(n)]
    soup = adapter.soup(members)
    assert (soup["unit_rank"], soup["parts"]) == (2, n)
    assert soup["tensors"]["layer.lora_A"].shape == (2 * n, 5)
    assert torch.allclose(adapter.change(soup, "layer"), _mean([adapter.change(m, "layer") for m in members]),
                          atol=1e-12)


def test_a_soup_can_be_a_member():
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import adapter

    a, b, c = (_tiny_adapter(seed) for seed in (1, 2, 3))
    ab = adapter.soup([a, b])
    abc = adapter.soup([ab, c])
    assert abc["parts"] == 3 and abc["tensors"]["layer.lora_B"].shape == (3, 6)
    want = _mean([adapter.change(ab, "layer"), adapter.change(c, "layer")])
    assert torch.allclose(adapter.change(abc, "layer"), want, atol=1e-12)


@pytest.mark.parametrize("field,other", [("unit_rank", 4), ("base_sha256", "c" * 64), ("targets", ("other",)),
                                         ("alpha", 8)])
def test_soup_refuses_mismatched_members(field, other):
    """soups: An average of models is the exact mean of their changes

    Known-bad: Two members with different ranks"""
    from ghtr import adapter

    a = _tiny_adapter(1)
    b = _tiny_adapter(2, **{field: other})
    with pytest.raises(adapter.AdapterError, match=rf"{field}: member 1 .* member 2"):
        adapter.soup([a, b])


def test_a_soup_loads_through_the_one_loader(tmp_path):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import adapter

    soup = adapter.soup([_tiny_adapter(1), _tiny_adapter(2)])
    digest = adapter.save(tmp_path / "soup", soup)
    loaded = adapter.load(tmp_path / "soup")                      # the same loader as a single adapter
    assert adapter.digest(loaded) == digest and loaded["parts"] == 2


# --- the named group: needs the real model input ---------------------------------------------------------------------

def test_real_model_group_is_reported_where_it_cannot_run(tmp_path):
    """rehearsal: One rehearsal command, two levels"""
    (tmp_path / "test_x.py").write_text(
        "\n".join(["import pytest", "", "needs = pytest.mark.real_model", "", "", "@needs",
                   "def test_needs_the_base():", "    assert True", "", "", "def test_plain():", "    assert True", ""]),
        encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "GHTR_REAL_MODEL"}
    done = subprocess.run([sys.executable, "-m", "pytest", "-p", "ghtr.testing", "-p", "no:cacheprovider", "-q",
                           str(tmp_path)], capture_output=True, text=True, cwd=tmp_path, env=env)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "not run here: needs the real model input: 1 test (test_x.py::test_needs_the_base)" in done.stdout
    assert "1 passed" in done.stdout and "skipped" not in done.stdout


# --- level 2 proofs (deterministic, no thresholds): the real model input is needed --------------------------------------

def _real():
    """The registered base named by GHTR_REAL_MODEL, checked against its record."""
    from ghtr import adapter

    record = json.loads(open(os.environ["GHTR_REAL_MODEL"], encoding="utf-8").read())
    adapter.check_base(record)
    return record


def _model(seed=1, dtype=None, base=None):
    """The real model on the registered base (or a given one) with the level-2 sample card's settings (a test may set
    the dtype)."""
    from ghtr import models, real

    settings = real.settings_from_card(real.sample_card())
    if dtype:
        settings["dtype"] = {"value": dtype, "source": "this test: the check runs in float32"}
    return models.get(models.REAL, None, seed, base=base or _real(), settings=settings)


def _moved(model, steps=2):
    """Two training steps on the sample lines, so the adapter's change is not zero (LoRA starts with B = 0, and a proof
    on a zero change proves nothing)."""
    from ghtr.real import sample_lines

    pictures, texts = sample_lines(2)
    optimizer = torch.optim.AdamW([p for p in model.net.parameters() if p.requires_grad], lr=1e-3)
    for _ in range(steps):
        optimizer.zero_grad()
        loss = model.loss(pictures, texts, [[], []])
        assert torch.isfinite(loss)
        loss.backward()
        optimizer.step()
    assert any(float(t.abs().max()) > 0 for name, t in model.adapter_state()["tensors"].items() if name.endswith("B"))
    return model


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=40, minutes=10)
def test_real_tokenizer_masks_georgian():
    """training: Every model provides one interface"""
    from ghtr import adapter

    model = _model()
    text = GEO + " ⁇" + GEO[1:]                        # a doubtful first letter of the second word
    ids, labels = adapter.target_labels(model.tokenizer, text, [(8, 9)])
    kept = model.tokenizer.decode([i for i, l in zip(ids, labels) if l != adapter.IGNORE])
    assert "⁇" not in kept and GEO in kept


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=40, minutes=10)
def test_real_model_input_is_the_same_in_trainer_and_reader():
    """training: Every model provides one interface"""
    from ghtr.real import sample_lines

    model = _model()
    for picture in sample_lines(2)[0]:
        assert model.trainer_input(picture)["sha256"] == model.reader_input(picture)["sha256"]


NOISE_MULTIPLE = 10     # the self-soup's largest logit difference may be at most this many noise floors (htr-e8)
SEPARATION = 100       # a planted wrong soup must exceed the bound at least this many times (htr-e8)


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=45, minutes=20)
def test_real_reads_twice_alike_and_reloads_to_its_hash(tmp_path):
    """training: Every model provides one interface

    Exactly true, asserted: with the same batch composition and deterministic settings, the same model reads the same
    text twice, and the saved adapter reloads to its hash and reads the same text in the same batches. Nothing is
    asserted across different batch sizes (the kernels may sum in another order)."""
    from ghtr import models
    from ghtr.real import sample_lines

    model = _moved(_model())
    pictures = sample_lines(2)[0]
    first = model.read(pictures, batch_size=2)
    assert model.read(pictures, batch_size=2) == first
    digest = model.save(tmp_path / "m")
    again = models.load(tmp_path / "m")
    assert again.hash() == digest and again.read(pictures, batch_size=2) == first


def _soup_folder(folder, states, model_folder):
    """Save a soup state with the members' model record (a planted wrong soup is saved the same way)."""
    from ghtr import adapter, real

    adapter.save(folder, states)
    (folder / real.MODEL_FILE).write_bytes((model_folder / real.MODEL_FILE).read_bytes())
    return folder


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=60, minutes=30)
def test_real_soup_deltas_by_the_library(tmp_path):
    """soups: An average of models is the exact mean of their changes

    Asserted with the library's own arithmetic, not the package's formula: in the loaded soup of two different members,
    every LoRA module carries the members' scale (alpha / rank, the trained one), and on sampled modules the delta
    weight the pinned peft computes equals the mean of the two members' deltas within a float32 tolerance; the planted
    control (the first member alone) is far from that mean."""
    from ghtr import adapter, models, real

    for seed, name in ((1, "m1"), (2, "m2")):
        model = _moved(_model(seed=seed))
        model.save(tmp_path / name)
        del model
    states = [adapter.load(tmp_path / n) for n in ("m1", "m2")]
    scale = states[0]["alpha"] / adapter.rank(states[0])
    real.save_soup(tmp_path / "soup", [tmp_path / "m1", tmp_path / "m2"])
    soup = models.load(tmp_path / "soup")
    layers = {name: module for name, module in soup.net.named_modules() if hasattr(module, "get_delta_weight")}
    assert len(layers) == len(states[0]["targets"])
    for name, module in layers.items():
        assert module.scaling["default"] == pytest.approx(scale, rel=1e-12), name
    picked = [n for n in states[0]["targets"] if n.endswith(("layers.0.self_attn.q_proj", "mlp.down_proj"))][:2]
    picked += [n for n in states[0]["targets"] if "visual" in n][:2]
    for target in picked:
        layer = next(m for n, m in layers.items() if n.endswith(target))
        got = layer.get_delta_weight("default").to(torch.float32).cpu()
        want = ((adapter.change(states[0], target) + adapter.change(states[1], target)) / 2).to(torch.float32)
        tolerance = 1e-5 * float(want.abs().max()) + 1e-8
        assert float((got - want).abs().max()) <= tolerance, target
        alone = adapter.change(states[0], target).to(torch.float32)
        assert float((alone - want).abs().max()) > 100 * tolerance, target       # the control separates


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=60, minutes=30)
def test_real_soup_of_members_with_different_seeds_through_soup_make(sample_setup):
    """soups: An average of models is the exact mean of their changes

    Added 2026-12-03 (release 8): the soups we make. Two real members on the registered base, trained two steps from
    different seeds (so different LoRA initialisations, different starts), as training runs under the output root;
    soups.make accepts them by their shared base, records the base and each member's init, and the concatenated
    adapter's delta weight, as the pinned peft computes it, equals the mean of the two members' changes on sampled
    modules (the first member alone, a planted control, is far from it)."""
    from ghtr import adapter, models, soups
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    out = sample_setup["output_root"]
    plan = out / "trainsets" / "T1" / "plan.json"
    plan.parent.mkdir(parents=True)
    plan.write_text(json.dumps({"picture_kind": "V2/2", "picture_rule": None}), encoding="utf-8")
    folders, inits = [], []
    for seed, name in ((1, "r-s1"), (2, "r-s2")):
        model = _moved(_model(seed=seed))
        folder = out / "train" / name
        folder.mkdir(parents=True)
        model.save(folder / "model.pt")
        inits.append(model.init_identity())
        (folder / "receipt.json").write_text(json.dumps({
            "trainset": "T1", "starting_model": {"kind": "the base with a seeded LoRA init", "sha256": inits[-1]},
            "recipe": {"model": models.REAL, "seed": seed}, "charset": None,
            "processor": model.processor_settings()}), encoding="utf-8")
        (folder / "result.json").write_text(json.dumps({"model_sha256": model.hash()}), encoding="utf-8")
        folders.append(folder)
        del model
    assert inits[0] != inits[1]                                              # two different starts
    record = soups.make(cfg, "r-soup", folders)
    assert record["base_sha256"] == _real()["sha256"]
    assert [m["init"] for m in record["members"]] == inits
    states = [adapter.load(f / "model.pt") for f in folders]
    soup = models.load(record["folder"] / "model.pt")
    layers = {name: module for name, module in soup.net.named_modules() if hasattr(module, "get_delta_weight")}
    picked = [n for n in states[0]["targets"] if n.endswith(("layers.0.self_attn.q_proj", "mlp.down_proj"))][:2]
    picked += [n for n in states[0]["targets"] if "visual" in n][:2]
    for target in picked:
        layer = next(m for n, m in layers.items() if n.endswith(target))
        got = layer.get_delta_weight("default").to(torch.float32).cpu()
        want = ((adapter.change(states[0], target) + adapter.change(states[1], target)) / 2).to(torch.float32)
        tolerance = 1e-5 * float(want.abs().max()) + 1e-8
        assert float((got - want).abs().max()) <= tolerance, target
        alone = adapter.change(states[0], target).to(torch.float32)
        assert float((alone - want).abs().max()) > 100 * tolerance, target       # the control separates


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=4, minutes=15)
def test_real_soup_read_path_separates_wrong_soups(tmp_path, record_property):
    """soups: An average of models is the exact mean of their changes

    The read path, in float32 (rounding is not the story): the bound is NOISE_MULTIPLE times the measured noise floor
    (the same adapter's teacher-forced logits on the sample lines in batches of 1 and of 2; a floor of 0 counts as one
    float32 step at the largest logit). The self-soup's logits against the model's must be within the bound; two planted
    wrong soups must exceed it by at least SEPARATION times: alpha not adjusted for the concatenated rank (half
    strength) and B not divided by the number of members (double strength). If they do not separate, the check fails
    as a check. Whether the greedy texts are identical is recorded as a fact."""
    from ghtr import adapter, models
    from ghtr.real import sample_lines

    from ghtr import real

    tiny = real.tiny_base(_real(), tmp_path / "tiny-base")      # the base's architecture and tokenizer, tiny and random
    model = _moved(_model(dtype="float32", base=tiny))
    pictures, texts = sample_lines(2)
    one = model.logits(pictures, texts, batch_size=1)
    two = model.logits(pictures, texts, batch_size=2)
    floor = max(float((a - b).abs().max()) for a, b in zip(one, two))
    step = torch.finfo(torch.float32).eps * max(float(x.abs().max()) for x in two)
    bound = NOISE_MULTIPLE * max(floor, step)
    model.save(tmp_path / "m")
    member = adapter.load(tmp_path / "m")
    right = adapter.soup([member, member])
    half = {**right, "alpha": member["alpha"]}                                    # alpha not adjusted
    double = {**right, "tensors": {k: (v * 2 if k.endswith("lora_B") else v) for k, v in right["tensors"].items()}}

    def difference(state, name):
        soup = models.load(_soup_folder(tmp_path / name, state, tmp_path / "m"))
        return max(float((a - b).abs().max()) for a, b in zip(soup.logits(pictures, texts, batch_size=2), two)), soup

    got, soup = difference(right, "right")
    wrong = {name: difference(state, name)[0] for name, state in (("half", half), ("double", double))}
    same_text = soup.read(pictures, batch_size=2) == model.read(pictures, batch_size=2)
    for name, value in (("noise_floor", floor), ("bound", bound), ("right_soup", got), ("half_strength", wrong["half"]),
                        ("double_strength", wrong["double"]), ("same_text", same_text)):
        record_property(name, value)
    print(f"floor {floor:.3e}; bound {bound:.3e}; right {got:.3e}; half {wrong['half']:.3e}; "
          f"double {wrong['double']:.3e}; texts identical: {same_text}")
    assert got <= bound
    assert min(wrong.values()) >= SEPARATION * bound


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=60, minutes=60)
def test_real_rehearsal_level2_passes_on_the_registered_base(tmp_path):
    """rehearsal: One rehearsal command, two levels

    Level 2: the twelve links on the package's sample with the real model (cards C0003 / C0004) on the base named by
    GHTR_REAL_MODEL, through the queue on one device (the server's GPU 0; on a machine without one, the CPU)."""
    import torch

    from ghtr.cli import main

    _real()
    # the physical GPU the queue gave the job running this suite (its CUDA_VISIBLE_DEVICES), else the processor
    device = os.environ.get("CUDA_VISIBLE_DEVICES") or ("0" if torch.cuda.is_available() else "cpu")
    code = main(["rehearse", "--gpu", "--device", device, "--base", os.environ["GHTR_REAL_MODEL"],
                 "--work", str(tmp_path)])
    assert code == 0


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=45, minutes=20)
def test_real_self_soup_bf16_difference_is_recorded(tmp_path, record_property):
    """soups: An average of models is the exact mean of their changes

    On the real base, in its working dtype: the self-soup's largest teacher-forced logit difference from the model, and
    whether the greedy texts are identical, are recorded as facts (the asserted proofs are the library delta check and
    the float32 read path on the tiny model). One model in memory at a time."""
    import gc

    from ghtr import models, real
    from ghtr.real import sample_lines

    model = _moved(_model())
    pictures, texts = sample_lines(2)
    two = model.logits(pictures, texts, batch_size=2)
    read = model.read(pictures, batch_size=2)
    model.save(tmp_path / "m")
    del model
    gc.collect()
    torch.cuda.empty_cache()
    real.save_soup(tmp_path / "soup", [tmp_path / "m", tmp_path / "m"])
    soup = models.load(tmp_path / "soup")
    diff = max(float((a - b).abs().max()) for a, b in zip(soup.logits(pictures, texts, batch_size=2), two))
    same_text = soup.read(pictures, batch_size=2) == read
    record_property("bf16_self_soup_difference", diff)
    record_property("bf16_same_text", same_text)
    print(f"bf16 self-soup difference {diff:.3e}; texts identical: {same_text}")
    assert diff == diff                                                        # a number, recorded


def test_real_model_tests_state_their_limits(tmp_path):
    """rehearsal: One rehearsal command, two levels

    Every real_model test states its peak GPU memory and a time limit; past the time it fails rather than hangs, and a
    real_model test without limits is an error where the group runs. GPU memory is freed after each such test."""
    import ast

    from pathlib import Path as P

    missing = []
    for path in sorted(P(__file__).parent.glob("test_*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                marks = [ast.unparse(d) for d in node.decorator_list]
                if any("real_model" in m for m in marks) and not any("limits(" in m for m in marks):
                    missing.append(f"{path.name}::{node.name}")
    assert missing == []
    (tmp_path / "test_x.py").write_text("\n".join([
        "import time", "import pytest", "", "", "@pytest.mark.real_model", "@pytest.mark.limits(peak_gb=1, minutes=0.02)",
        "def test_slow():", "    time.sleep(5)", "", "", "@pytest.mark.real_model", "def test_no_limits():",
        "    assert True", ""]), encoding="utf-8")
    env = {**os.environ, "GHTR_REAL_MODEL": str(tmp_path / "record.json")}
    done = subprocess.run([sys.executable, "-m", "pytest", "-p", "ghtr.testing", "-p", "no:cacheprovider", "-q", "-rA",
                           str(tmp_path)], capture_output=True, text=True, cwd=tmp_path, env=env, timeout=120)
    assert "test_slow" in done.stdout and "time limit of 0.02 minutes" in done.stdout
    assert "test_no_limits" in done.stdout and "states no peak memory and time limit" in done.stdout
    assert done.returncode != 0


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=4, minutes=15)
def test_real_mean_of_checkpoints_is_the_exact_mean(tmp_path):
    """training: Saved model and evaluation

    The real model's "mean of the checkpoints" save (the old runs read a mean of their last checkpoints): the saved
    adapter is the concatenated mean of the checkpoints' adapters, and the pinned library's delta of the reloaded model
    equals the mean of the checkpoints' changes (on a tiny model of the base's architecture)."""
    from ghtr import adapter, models, real

    tiny = real.tiny_base(_real(), tmp_path / "tiny-base")
    model = _moved(_model(dtype="float32", base=tiny))
    first = model.checkpoint()
    _moved(model)
    second = model.checkpoint()
    model.save_mean([first, second], tmp_path / "mean")
    shape = model.adapter_state()
    states = [{**shape, "tensors": s} for s in (first, second)]
    loaded = models.load(tmp_path / "mean")
    layers = {n: m for n, m in loaded.net.named_modules() if hasattr(m, "get_delta_weight")}
    for target in states[0]["targets"][:3] + [t for t in states[0]["targets"] if "visual" in t][:1]:
        got = next(m for n, m in layers.items() if n.endswith(target)).get_delta_weight("default").float().cpu()
        want = ((adapter.change(states[0], target) + adapter.change(states[1], target)) / 2).float()
        assert float((got - want).abs().max()) <= 1e-5 * float(want.abs().max()) + 1e-8, target


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=4, minutes=10)
def test_real_training_checkpoints_activations(tmp_path):
    """training: Every model provides one interface

    The old trainer always called gradient_checkpointing_enable() and enable_input_require_grads() on the real model;
    without them the recipe's batch (16 V2/2 lines) did not fit an 80 GB GPU (FC1, 2026-12-01). The real model trains
    with activation checkpointing on, and says so in its record."""
    from ghtr import real

    tiny = real.tiny_base(_real(), tmp_path / "tiny-base")
    model = _model(dtype="float32", base=tiny)
    assert model.net.base_model.model.is_gradient_checkpointing
    assert model.activation_checkpointing == "on (the old trainer's gradient_checkpointing_enable)"


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=75, minutes=15)
def test_real_one_step_at_the_recipe_batch_fits():
    """training: Every model provides one interface

    One optimizer step of the registered base at the recipe's batch (16) on V2/2-size pictures (196 x 2,400, the tallest
    and widest real lines) fits the GPU: the limits plugin fails the test above its stated peak."""
    from PIL import Image

    from ghtr import models, real

    settings = real.settings_from_card(real.sample_card())
    settings["view"] = {"value": "V2/2", "source": "this test: the first training's view"}
    settings["stored_size"] = {"value": "as stored", "source": "this test: the first training's view"}
    model = models.get(models.REAL, None, 1, base=_real(), settings=settings)
    pictures = [Image.new("RGB", (2400, 196), (240, 236, 224)) for _ in range(16)]
    texts = ["ა" * 60 + " " + "ბ" * 19] * 16
    model.net.train()
    loss = model.loss(pictures, texts, [[] for _ in range(16)])
    loss.backward()
    torch.optim.AdamW(model.trainable(), lr=1e-4).step()
    assert torch.isfinite(loss)


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=4, minutes=10)
def test_real_loss_forward_builds_no_cache(tmp_path):
    """training: Every model provides one interface

    Training and validation forwards pass use_cache=False (the old trainer's checkpointing set it): no key-value cache is
    built for a loss."""
    from ghtr import real
    from ghtr.real import sample_lines

    tiny = real.tiny_base(_real(), tmp_path / "tiny-base")
    model = _model(dtype="float32", base=tiny)
    pictures, texts = sample_lines(2)
    assert model._batch(pictures, texts, [[], []])["use_cache"] is False


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=40, minutes=10)
def test_real_trainable_parameters_equal_the_old_runs():
    """training: Every model provides one interface

    The old run's log (P2f s3): 104,987,648 trainable parameters, 504 language tensors, 232 vision. Same base, rank and
    targets: the same numbers exactly, or the adapter sits somewhere else than the old one did."""
    from ghtr import train

    got = train.trainable_counts(_model().named_trainable())
    assert (got["language"]["tensors"], got["vision"]["tensors"], got["total_parameters"]) == (504, 232, 104_987_648)


@pytest.mark.xfail(strict=True, reason="tests-first: the loss at the answer positions only, after the GPU measurement (0.2.20)")
@pytest.mark.real_model
@pytest.mark.limits(peak_gb=4, minutes=10)
def test_real_loss_at_the_answer_positions_equals_the_full_loss(tmp_path):
    """training: Every model provides one interface

    The loss is computed from the vocabulary logits of the answer positions only (the prompt and picture positions
    never count): equal to the library's full-logits loss within float tolerance, on the tiny base in float32."""
    from ghtr import real
    from ghtr.real import sample_lines

    tiny = real.tiny_base(_real(), tmp_path / "tiny-base")
    model = _moved(_model(dtype="float32", base=tiny))
    pictures, texts = sample_lines(2)
    masks = [[[0, 2]], []]
    batch = model._batch(pictures, texts, masks)
    model.net.eval()
    with torch.no_grad():
        full = float(model.net(**batch).loss)
        ours = float(model.loss(pictures, texts, masks))
    assert abs(ours - full) <= 1e-5 * max(1.0, abs(full))
    assert model.loss_positions == "answer positions only"


@pytest.mark.real_model
@pytest.mark.limits(peak_gb=4, minutes=10)
def test_real_model_record_states_activation_checkpointing(tmp_path):
    """training: Every model provides one interface"""
    from ghtr import real

    tiny = real.tiny_base(_real(), tmp_path / "tiny-base")
    model = _model(dtype="float32", base=tiny)
    model.save(tmp_path / "m")
    record = json.loads((tmp_path / "m" / real.MODEL_FILE).read_text(encoding="utf-8"))
    assert record["activation_checkpointing"] == real.ACTIVATION_CHECKPOINTING
