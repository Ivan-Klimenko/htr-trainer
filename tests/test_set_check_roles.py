"""The set check takes its roles from split.TRAINING_ROLES (2026-12-02; tests first).

The builder trains every line whose role is in split.TRAINING_ROLES ("training", "teacher training"); the written
set's check allowed only "training" in the training rows, so a set with teacher-training rows stopped its own check.
The check now takes the training part's roles from the same list; a line of any other role in the training rows, and
a validation row whose line is not validation, are still refused by name.
"""
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

ROLES = pytest.mark.xfail(strict=True, reason="tests-first: the set check takes its roles from split.TRAINING_ROLES "
                                              "(2026-12-02)")
NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _role(sample_setup, doc, role):
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + f'\n[documents.{doc}]\nrole = "{role}"\n'
                     'source = "decision:D0001"\n', encoding="utf-8")


def _catalogue(sample_setup, tmp_path, name):
    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / name, EXPORTS)
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path / name, NOW - timedelta(minutes=30)), NOW)


def _written(sample_setup, tmp_path):
    from ghtr import cards, trainset

    cfg, cat = _catalogue(sample_setup, tmp_path, "first")
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)
    return cfg, cat, ts, trainset.write(cfg, ts)


@ROLES
def test_a_set_with_teacher_training_rows_passes_its_check(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads"""
    from ghtr import trainset

    _role(sample_setup, "docB", "teacher training")
    cfg, cat, ts, folder = _written(sample_setup, tmp_path)
    assert "docB/p1/l01" in {r["label"] for r in ts.rows}                          # the plant holds: it trains
    trainset.check_folder(cfg, folder, cat)


def test_a_held_line_in_the_training_rows_is_still_refused(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    (Kept as it is.) docB trains when the set is built; checked against a catalogue where docB is held, its row is
    refused by name."""
    from ghtr import trainset

    cfg, _, _, folder = _written(sample_setup, tmp_path)
    _role(sample_setup, "docB", "held")
    _, held = _catalogue(sample_setup, tmp_path, "second")
    with pytest.raises(trainset.TrainSetError, match=r"^docB/p1/l01: a held line in the training rows"):
        trainset.check_folder(cfg, folder, held)


def test_a_validation_row_whose_line_is_not_validation_is_still_refused(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads

    (Kept as it is.) docV validates when the set is built; checked against a catalogue where docV trains, its rows are
    refused by name."""
    from ghtr import trainset

    cfg, _, _, folder = _written(sample_setup, tmp_path)
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8").replace('role = "validation"', 'role = "training"'),
                     encoding="utf-8")
    _, now_training = _catalogue(sample_setup, tmp_path, "second")
    with pytest.raises(trainset.TrainSetError, match=r"^docV/p1/l0\d: a training line in the validation rows"):
        trainset.check_folder(cfg, folder, now_training)
