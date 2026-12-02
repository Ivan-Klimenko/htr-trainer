"""Card B's pieces and two pre-start checks (2026-12-02; tests first).

(1) An exact-share synthetic draw: a card's `[data] synthetic = { carried = "<pool>", share = <float> }` draws from
the carried pool's drawn rows n = round(share × real samples per pass / (1 − share)) rows, deterministically (by the
pool and the share, never the training seed: the same rows for every seed of an experiment), the handwriting and
printed rows in the draw's own proportion; the plan records the rule, n and the resulting share (4 decimals). A share
outside (0, 1), or more rows than the draw holds, is refused by name. A `carried` pool without a share keeps every
drawn row (tests/test_carried_synth.py::test_carried_rows_are_exactly_the_runs_draw).
(2) The steps circle (research's form, 2026-12-02): the set's plan records set_params_sha256, the sha256 of the card's
set values (what Card.trainset_params gives the builder, without the card's own hash, id or training seed); preflight
compares that, not the whole card, so a card finished after its build (`ghtr card finish`: steps = round(samples per
pass / batch) from its set, checkpoints and mean steps by its `checkpoint_rule` / `mean_rule` = "fractions a / b /
...", each with its source) still matches its set; a change to its set values is refused as today; a legacy plan
without the field keeps the whole-card comparison.
(3) Pre-start checks: mean_steps not all among the checkpoints are refused when the card is loaded; `trainset check`
checks a carried synthetic row (which has no render record) by its picture's sha256, refusing a changed one by name.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports
from test_carried_synth import _pool, _set

PIECES = pytest.mark.xfail(strict=True, reason="tests-first: card B's pieces and pre-start checks (2026-12-02)")
NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
ALL = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
GROUPS = ("handwriting",) * 34 + ("printed",) * 6 + ("handwriting",) * 2         # a draw of 40 (34 / 6), 2 undrawn
FORMULA = "n = round(share × real samples per pass / (1 − share))"


# --- (1) the exact-share synthetic draw -------------------------------------------------------------------------------

@PIECES
def test_a_share_draws_n_rows_by_the_formula_the_same_for_every_seed(sample_setup, tmp_path):
    """training-set: The synthetic draw is a named value"""
    rows, drawn = _pool(sample_setup, groups=GROUPS)
    first = _set(sample_setup, tmp_path / "a", {"share": 0.4, "seed": 3})
    real = sum(r["weight"] for r in first.rows)
    n = round(0.4 * real / 0.6)
    assert 0 < n < len(drawn)                                                         # the plant holds: a reduction
    assert len(first.synthetic) == n and {r["id"] for r in first.synthetic} <= set(drawn)
    assert first.plan["synthetic"]["rows"] == n
    assert first.plan["synthetic"]["share_rule"] == {"share": 0.4, "formula": FORMULA, "real_samples": real, "rows": n,
                                                     "resulting_share": round(n / (real + n), 4)}
    hw = sum(1 for r in first.synthetic if r["group"] == "handwriting") / n
    assert hw == pytest.approx(34 / 40, abs=0.01)
    again = _set(sample_setup, tmp_path / "b", {"share": 0.4, "seed": 7})            # another training seed
    assert [r["id"] for r in again.synthetic] == [r["id"] for r in first.synthetic]


@PIECES
@pytest.mark.parametrize("share, message", [
    (0.7, r"carried synthetic pool pool1: share 0\.7 needs \d+ rows; its draw has 40"),
    (1.0, r"carried synthetic pool pool1: share 1\.0 is not between 0 and 1"),
    (0.0, r"carried synthetic pool pool1: share 0\.0 is not between 0 and 1"),
])
def test_a_share_the_pool_cannot_give_is_refused_by_name(sample_setup, tmp_path, share, message):
    """training-set: The synthetic draw is a named value"""
    from ghtr import trainset

    _pool(sample_setup, groups=GROUPS)
    with pytest.raises(trainset.TrainSetError, match=message):
        _set(sample_setup, tmp_path, {"share": share})


# --- (2) the steps circle ------------------------------------------------------------------------------------------

def _card(sample_setup, card_id, replace, sources):
    """C0001's content under another id and set, edited, listed with the legacy cards (by its sha256)."""
    folder = sample_setup["records_root"] / "cards"
    text = (folder / "C0001.toml").read_text(encoding="utf-8").replace('id = "C0001"', f'id = "{card_id}"')
    text = text.replace('trainset = "C0001-train"', f'trainset = "{card_id}-train"', 1)
    for old, new in replace:
        assert old in text, old
        text = text.replace(old, new, 1)
    text = text.replace("[sources]\n", "[sources]\n" + "".join(f'{k} = "made-up: {k}"\n' for k in sources), 1)
    path = folder / f"{card_id}.toml"
    path.write_text(text, encoding="utf-8")
    legacy = sample_setup["records_root"] / "legacy_picture_rule.toml"
    legacy.write_text(legacy.read_text(encoding="utf-8").rstrip("\n") +
                      f'\n{card_id} = "{hashlib.sha256(path.read_bytes()).hexdigest()}"\n', encoding="utf-8")
    return card_id


ONE_PASS = [("steps = 20\n", 'steps_rule = "one pass"\n'),
            ("checkpoints = [10, 20]\n", 'checkpoint_rule = "fractions 0.5 / 1.0"\n')]


def _prepared(sample_setup, tmp_path):
    from ghtr import catalogue, testset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ALL)
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    return cfg, cat, tests_home


@PIECES
def test_a_card_finished_after_its_set_build_passes_preflight_and_trains(sample_setup, tmp_path, capsys):
    """training: Start receipt

    The card leaves out steps and checkpoints (steps_rule "one pass", checkpoint_rule "fractions 0.5 / 1.0"); its set
    is built; `ghtr card finish` writes steps and checkpoints from the set, with their sources; the finished card (a new
    whole-card hash) still matches its set by its set values: it passes preflight and trains on those steps."""
    from ghtr import cards, train, trainset
    from ghtr.cli import main

    _card(sample_setup, "C0081", ONE_PASS, ("steps_rule", "checkpoint_rule"))
    cfg, cat, tests_home = _prepared(sample_setup, tmp_path)
    card = cards.load(cfg, "C0081")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)
    assert ts.plan["set_params_sha256"] == card.set_params_sha256()
    trainset.write(cfg, ts)
    steps = round(ts.plan["rows"]["samples"] / 4)
    assert main(["card", "finish", "C0081", "--config", str(sample_setup["config"])]) == 0, capsys.readouterr()
    finished = cards.load(cfg, "C0081")
    assert finished.sha256 != card.sha256 and finished.set_params_sha256() == card.set_params_sha256()
    assert (finished.value("steps"), finished.value("checkpoints")) == (steps, [round(0.5 * steps), steps])
    assert "one pass" in finished.source("steps") and "fractions 0.5 / 1.0" in finished.source("checkpoints")
    cards.make_sheet(cfg, finished, tests_home)
    cards.approve(cfg, "C0081", words="made-up words: run it", via="the test")
    cards.preflight(cfg, "C0081")
    run = sample_setup["output_root"] / "train" / "b1"
    train.run(cfg, "C0081", run)
    assert json.loads((run / "result.json").read_text(encoding="utf-8"))["steps"] == steps


@PIECES
def test_a_card_whose_set_values_changed_is_not_finished_and_is_refused_at_preflight(sample_setup, tmp_path, capsys):
    """training: Start receipt

    After the build the card's data section changes (writer_cap): `card finish` refuses by name, writing nothing; the
    card (finished by hand) is refused at preflight as today."""
    from ghtr import cards, trainset
    from ghtr.cli import main

    _card(sample_setup, "C0085", ONE_PASS, ("steps_rule", "checkpoint_rule"))
    cfg, cat, tests_home = _prepared(sample_setup, tmp_path)
    card = cards.load(cfg, "C0085")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    path = sample_setup["records_root"] / "cards" / "C0085.toml"
    path.write_text(path.read_text(encoding="utf-8").replace("writer_cap = 300", "writer_cap = 299", 1),
                    encoding="utf-8")
    before = path.read_bytes()
    capsys.readouterr()
    code = main(["card", "finish", "C0085", "--config", str(sample_setup["config"])])
    out = capsys.readouterr()
    assert code == 2 and ("C0085: its set values no longer match set C0085-train; nothing written"
                          in out.out + out.err), out
    assert path.read_bytes() == before
    path.write_text(path.read_text(encoding="utf-8").replace('steps_rule = "one pass"\n',
                                                             'steps_rule = "one pass"\nsteps = 20\ncheckpoints = [10, 20]\n',
                                                             1), encoding="utf-8")
    cards.make_sheet(cfg, cards.load(cfg, "C0085"), tests_home)
    cards.approve(cfg, "C0085", words="made-up words: run it", via="the test")
    with pytest.raises(cards.CardError, match=r"trainset C0085-train was built from card C0085 at another version"):
        cards.preflight(cfg, "C0085")


@PIECES
def test_a_recipe_change_keeps_the_set_and_a_legacy_plan_falls_back_to_the_whole_card(sample_setup, tmp_path):
    """training: Start receipt

    A recipe-only change after the build (lr) leaves the set values as they were: preflight passes. A plan without the
    set values' hash (a legacy set) keeps today's whole-card comparison: the same change is refused."""
    from ghtr import cards, trainset

    _card(sample_setup, "C0086", [], ())
    cfg, cat, tests_home = _prepared(sample_setup, tmp_path)
    card = cards.load(cfg, "C0086")
    folder = trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW))
    path = sample_setup["records_root"] / "cards" / "C0086.toml"
    path.write_text(path.read_text(encoding="utf-8").replace("lr = 0.003", "lr = 0.002", 1), encoding="utf-8")
    cards.make_sheet(cfg, cards.load(cfg, "C0086"), tests_home)
    cards.approve(cfg, "C0086", words="made-up words: run it", via="the test")
    cards.preflight(cfg, "C0086")                                                   # the set values are the same
    plan_path = folder / "plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    del plan["set_params_sha256"]                                                   # as a legacy set's plan
    plan_path.chmod(0o644)
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    with pytest.raises(cards.CardError, match=r"trainset C0086-train was built from card C0086 at another version"):
        cards.preflight(cfg, "C0086")


# --- (3) pre-start checks ------------------------------------------------------------------------------------------

@PIECES
def test_mean_steps_not_among_the_checkpoints_are_refused_at_load(sample_setup):
    """training: Start receipt"""
    from ghtr import cards
    from ghtr.config import load

    _card(sample_setup, "C0083", [('choose = "lowest validation loss on real validation rows"\n',
                                   'choose = "mean of the checkpoints at mean_steps"\nmean_steps = [10, 15]\n')],
          ("mean_steps",))
    with pytest.raises(cards.CardError, match=r"C0083: mean_steps 15 is not among the checkpoints \(10, 20\)"):
        cards.load(load(sample_setup["config"]), "C0083")


@PIECES
def test_trainset_check_checks_carried_synthetic_rows_by_their_pictures(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    A set with carried synthetic rows (no render record) passes its check; a carried row's picture changed after the
    write is refused by name."""
    from ghtr import catalogue, trainset
    from ghtr.config import load

    _pool(sample_setup)
    ts = _set(sample_setup, tmp_path)
    cfg = load(sample_setup["config"])
    folder = trainset.write(cfg, ts)
    home = tmp_path / "ledger"
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW + timedelta(days=1) - timedelta(minutes=30)),
                          NOW + timedelta(days=1))
    trainset.check_folder(cfg, folder, cat)
    row = ts.synthetic[0]
    path = folder / row["picture"]
    path.chmod(0o644)
    path.write_bytes(b"made-up: another picture")
    with pytest.raises(trainset.TrainSetError, match=rf"synthetic row {row['id']}: the picture is not the one its row "
                                                     r"names"):
        trainset.check_folder(cfg, folder, cat)
