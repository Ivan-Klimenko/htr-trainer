"""catalogue: Every piece of owner work is accounted for (2026-12-01, catalogue-3a against the pre-count).

- The old desk keyed a teacher page's lines `<doc>/teacher/teacher__<doc>__<page>__<line>`: the catalogue reads that
  form (the stem's document checked against the key's); a stem that does not parse or names another document is
  listed, never guessed; `<doc>/old/...` keys are listed by kind, not placed.
- The two-minute carry takes the owner fix's cut from the one map the fixes made (there is exactly one function that
  turns a fix into a cut id); an imported answer followed by an old-desk-units fix within two minutes is carried, and
  the owner texts count "carried by the two-minute rule" apart.
- A line carrying an owner flag the package does not know leaves training, counted and named.
- Documents named only by ledger saves are read from line and document keys only; card-level saves are not documents.
"""
import inspect
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

teacher = pytest.mark.xfail(strict=True, reason="tests-first: teacher keys, the carry's cut, unknown flags (0.2.14)")
NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


@teacher
@pytest.mark.parametrize("about, want", [
    ("docA/teacher/teacher__docA__p1__l01", ("docA/p1/l01", None)),
    ("docA/teacher/teacher__docB__p1__l01", ("docA/teacher/teacher__docB__p1__l01",
                                             "saved, not applied: the teacher stem names another document (docB)")),
    ("docA/teacher/garbage", ("docA/teacher/garbage", "saved, not applied: a teacher stem that does not parse")),
    ("docA/old/teacher__docA__p1__l01", ("docA/old/teacher__docA__p1__l01",
                                         "saved, not applied: an old-form key (old), not placed in this build")),
])
def test_teacher_keys_are_read_or_listed(about, want):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr import texts

    assert texts.placed_key(about, None) == want


def _add(sample_setup, collection, rows):
    path = sample_setup["data_root"] / "desk_export" / "export_4.json"
    export = json.loads(path.read_text(encoding="utf-8"))
    export["collections"].setdefault(collection, []).extend(rows)
    path.write_text(json.dumps(export, ensure_ascii=False, indent=1), encoding="utf-8")


def _build(sample_setup, tmp_path):
    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


@teacher
def test_a_teacher_key_reaches_its_line(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    _add(sample_setup, "answers", [{"key": "read/docB/teacher/teacher__docB__p1__l01", "at": "2026-01-08T10:00:00Z",
                                    "fields": {"text": "მესამე", "imported_from": "old ledger seq 8"}}])
    _, cat = _build(sample_setup, tmp_path)
    line = next(x for x in cat.lines.values() if x["label"] == "docB/p1/l01")
    assert line["text"] == "მესამე"
    assert not [c for c in cat.conflicts if c["kind"] == "owner work attached to no line"]


@teacher
def test_an_imported_answer_is_carried_to_an_old_desk_fix_within_two_minutes(sample_setup, tmp_path):
    """catalogue: A text belongs to the cut it was checked on"""
    from ghtr import texts

    _add(sample_setup, "answers", [{"key": "read/docB/p1/l01", "at": "2026-01-08T10:00:00Z",
                                    "fields": {"text": "მესამე", "imported_from": "old ledger seq 9"}}])
    _add(sample_setup, "cuts", [{"key": "cutfix/docB/p1/l01", "at": "2026-01-08T10:00:20Z",
                                 "fields": {"corners": [[0.03, 0.04], [0.97, 0.04], [0.97, 0.12], [0.03, 0.12]],
                                            "unit": "corners in page-relative units of the old desk"}}])
    _, cat = _build(sample_setup, tmp_path)
    line = next(x for x in cat.lines.values() if x["label"] == "docB/p1/l01")
    assert line["text"] == "მესამე" and line["current_cut"] == line["cuts"][-1]["cut"]
    assert not [c for c in cat.conflicts if c["kind"] == "answer on a cut the line does not have"]
    assert cat.record["owner_texts"]["carried by the two-minute rule"] == 1
    assert inspect.getsource(texts).count("cut_id(") == 1          # one function turns a fix into a cut id


@teacher
def test_an_unknown_owner_flag_takes_the_line_out_of_training(sample_setup, tmp_path):
    """training-set: The plan is what the trainer reads"""
    from ghtr import cards, trainset

    _add(sample_setup, "flags", [{"key": "read/docA/p1/l01", "at": "2026-01-08T10:00:00Z", "fields": {"flag": "multi"}}])
    cfg, cat = _build(sample_setup, tmp_path)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)
    assert ts.plan["exclusions"]["an owner's flag this package does not know ('multi'): for a look"] == 1
    assert not any(r["label"] == "docA/p1/l01" for r in ts.rows)


@teacher
def test_card_level_saves_are_not_documents(sample_setup, tmp_path):
    """catalogue: The split is a records file changed only by decisions"""
    import shutil

    from ghtr import catalogue, pages_layout
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    pages = sample_setup["data_root"] / "pages"
    lying = tmp_path / "lying"
    shutil.copytree(pages, lying)
    for p in pages.rglob("*.png"):
        p.unlink()
    pages_layout.register_pages(cfg, [{"doc": p.parent.name, "name": p.relative_to(lying).as_posix(), "path": str(p)}
                                      for p in sorted(lying.rglob("*.png")) if p.name != "p1_copy.png"])
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + '\n[documents.docA]\nrole = "training"\nsource = "decision:D0001"\n'
                     '\n[documents.docB]\nrole = "training"\nsource = "decision:D0001"\n', encoding="utf-8")
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    built = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    named = {d["doc"] for d in built.record["not_placed_documents"]}
    assert named == {"docC"}                                    # docC's script card names a document
    assert all("/" in x["key"] for x in built.record["card_level_saves"]) or built.record["card_level_saves"] == []
