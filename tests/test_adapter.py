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


def _model():
    """The real model on the registered base with the level-2 sample card's settings."""
    from ghtr import models, real

    return models.get(models.REAL, None, 1, base=_real(), settings=real.settings_from_card(real.sample_card()))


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
def test_real_tokenizer_masks_georgian():
    """training: Every model provides one interface"""
    from ghtr import adapter

    model = _model()
    text = GEO + " ⁇" + GEO[1:]                        # a doubtful first letter of the second word
    ids, labels = adapter.target_labels(model.tokenizer, text, [(8, 9)])
    kept = model.tokenizer.decode([i for i, l in zip(ids, labels) if l != adapter.IGNORE])
    assert "⁇" not in kept and GEO in kept


@pytest.mark.real_model
def test_real_model_input_is_the_same_in_trainer_and_reader():
    """training: Every model provides one interface"""
    from ghtr.real import sample_lines

    model = _model()
    for picture in sample_lines(2)[0]:
        assert model.trainer_input(picture)["sha256"] == model.reader_input(picture)["sha256"]


NOISE_MULTIPLE = 10     # the self-soup's largest logit difference may be at most this many noise floors (htr-e8)


@pytest.mark.real_model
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


@pytest.mark.real_model
def test_real_self_soup_change_equals_the_members_in_stored_dtype(tmp_path):
    """soups: An average of models is the exact mean of their changes

    Exactly true on the tensors: the soup of a model with itself, in the adapter's stored dtype, has the member's change
    within 4 units of that dtype's precision times the change's largest value (halving and concatenating are exact in
    binary floating point; the tolerance covers the product's rounding)."""
    from ghtr import adapter

    model = _moved(_model())
    model.save(tmp_path / "m")
    member = adapter.load(tmp_path / "m")
    soup = adapter.soup([member, member])
    dtype = next(iter(member["tensors"].values())).dtype
    for module in member["targets"]:
        want, got = adapter.change(member, module), adapter.change(soup, module)
        assert want.abs().max() > 0 or "visual" in module, module
        assert (got - want).abs().max() <= 4 * torch.finfo(dtype).eps * want.abs().max(), module


@pytest.mark.real_model
def test_real_self_soup_logits_within_the_measured_noise_floor(tmp_path, record_property):
    """soups: An average of models is the exact mean of their changes

    Measured first, then asserted. The noise floor: the same adapter's logits on the sample lines (the target texts
    teacher-forced) read in batches of 1 and in one batch of 2; the largest absolute difference. Then the self-soup's
    logits in a batch of 2 against the model's in a batch of 2: the largest difference must be within NOISE_MULTIPLE
    floors. A measured floor of 0 counts as one step of the model's working dtype at the size of the largest logit (the
    logits are compared in float32, but the model computes in its card dtype, bfloat16). Whether the greedy texts are
    identical is recorded as a fact, not asserted."""
    from ghtr import models, real
    from ghtr.real import sample_lines

    model = _moved(_model())
    pictures, texts = sample_lines(2)
    one = model.logits(pictures, texts, batch_size=1)
    two = model.logits(pictures, texts, batch_size=2)
    floor = max(float((a - b).abs().max()) for a, b in zip(one, two))
    model.save(tmp_path / "m")
    real.save_soup(tmp_path / "soup", [tmp_path / "m", tmp_path / "m"])
    soup = models.load(tmp_path / "soup")
    diff = max(float((a - b).abs().max()) for a, b in zip(soup.logits(pictures, texts, batch_size=2), two))
    same_text = soup.read(pictures, batch_size=2) == model.read(pictures, batch_size=2)
    for name, value in (("noise_floor", floor), ("self_soup_difference", diff), ("same_text", same_text)):
        record_property(name, value)
    print(f"noise floor {floor:.3e}; self-soup difference {diff:.3e}; texts identical: {same_text}")
    step = torch.finfo(getattr(torch, model.settings["dtype"])).eps * max(float(x.abs().max()) for x in two)
    record_property("dtype_step", step)
    assert diff <= NOISE_MULTIPLE * max(floor, step)
