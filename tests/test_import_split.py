"""catalogue: The split is a records file changed only by decisions. test-sets: The fixed teacher draw is a records file.
document-tags: Who sets a document tag.

The split import (c1) builds the new split, document tags and teacher draw from the old project's role records, each a
registered copy: the current test version's line list (a document with any line in it, held-out groups included, is a
test document, whole; its "teacher" part is the ten-row draw, its "veto" part the veto set), the teacher pages, the
sealed page test, the validation and development lists, the last approved training mix, and the documents taken out by
language with the owner's decision. Each row cites an import decision record naming its old record. A document in two
records keeps the higher role (test, teacher test, validation, development, training) and is listed as a conflict; the
old catalogue's roles are a cross-check only; a document no record places is held out ("excluded", its source saying
so) and listed for the owner, never made training by default. Nothing is current until `apply_split`.
"""
import hashlib
import json
import tomllib
from datetime import datetime, timezone

import pytest

from conftest import SAMPLE_INPUTS, write_config

NOW = datetime(2026, 1, 9, 9, 0, tzinfo=timezone.utc)
TEST_ROWS = ([{"doc": "d1", "set": "main", "part": "main", "line": "d1/p01/l01", "text": "made-up a"},
              {"doc": "d1", "set": "main", "part": "main", "line": "d1/p01/l02", "text": "made-up b"},
              {"doc": "d2", "set": "oldstyle", "part": "main", "line": "d2/p01/l01", "text": "made-up c"},
              {"doc": "d3", "set": "foreign", "part": "main", "line": "d3/p01/l01", "text": "made-up d"},
              {"doc": "d5", "set": "held", "part": "never read", "line": "d5/p01/l01", "text": ""},
              {"doc": "r1", "set": "foreign", "part": "main", "line": "r1/p01/l01", "text": "made-up e"}]
             + [{"doc": "d4", "set": "main", "part": "teacher", "line": f"d4/p01/l0{i}", "text": f"made-up t{i}"}
                for i in range(1, 4)]
             + [{"doc": "d4", "set": "held", "part": "veto", "line": f"d4/p02/l0{i}", "text": f"made-up v{i}"}
                for i in range(1, 3)])
RECORDS = {"test_version": ("test_v85.jsonl", "".join(json.dumps(r) + "\n" for r in TEST_ROWS)),
           "teacher_pages": ("teacher_pages.json", json.dumps(["d4"])),
           "sealed_pages": ("sealed_pages.json", json.dumps(["s1"])),
           "validation_docs": ("validation_docs.json", json.dumps(["v1"])),
           "dev_docs": ("dev_docs.json", json.dumps(["e1"])),
           "training_mix": ("training_mix.json", json.dumps(["t1", "t2", "d1"])),
           "language_drop": ("language_drop.json", json.dumps({"g1": "German", "r1": "Russian"})),
           "dev_pages": ("dev_pages.json", json.dumps(["e1", "e2"])),
           "teacher_training": ("teacher_training.json", json.dumps(["tch_articles"])),
           "tag_proposals": ("tag_proposals.json", json.dumps({"t2": {"script": "Latin", "evidence": "old tagger"}})),
           "owner_texts": ("owner_texts.json", json.dumps({"t2": ["XII თავი ქალაქი"]})),
           "kind_tags": ("kind_tags.json", json.dumps({"t1": {"kind": "printed", "source": "old ledger seq 9"}})),
           "old_catalogue_roles": ("old_catalogue_roles.json", json.dumps({"t1": "training", "v1": "development"})),
           "documents_seen": ("documents_seen.json", json.dumps(
               {d: {"lines": 2, "owner_texts": 0} for d in ["d1", "d2", "d3", "d4", "d5", "s1", "v1", "e1", "t1",
                                                            "t2", "g1", "r1"]} | {"u9": {"lines": 3, "owner_texts": 1}}))}


@pytest.fixture
def setup(sample_setup, tmp_path):
    folder = sample_setup["data_root"] / "import"
    folder.mkdir()
    rows = []
    for name, (file, text) in RECORDS.items():
        (folder / file).write_text(text, encoding="utf-8")
        rows += [f"[files.{name}]", f'path = "{file}"', f'sha256 = "{hashlib.sha256(text.encode()).hexdigest()}"',
                 'copied_from = "a made-up old record"', 'copied_at = "2026-01-09T08:00:00Z"', ""]
    (folder / "import.toml").write_text("\n".join(rows), encoding="utf-8")
    (sample_setup["records_root"] / "split.toml").unlink()                  # the import starts the real records
    config = write_config(tmp_path / "ghtr_split.toml", sample_setup["roots"], {**SAMPLE_INPUTS,
                                                                                 "import": ["read", "list"]})
    return {**sample_setup, "config": config}


def _cfg(setup):
    from ghtr.config import load

    return load(setup["config"])


def _run(setup):
    from ghtr import importing_split

    return importing_split.dry_run(_cfg(setup), "split1", NOW), setup["output_root"] / "import-split" / "split1"


def test_roles_come_from_records(setup):
    """catalogue: The split is a records file changed only by decisions"""
    out, folder = _run(setup)
    split = tomllib.loads((folder / "split.toml").read_text(encoding="utf-8"))["documents"]
    roles = {doc: row["role"] for doc, row in split.items()}
    assert roles == {"d1": "test", "d2": "test", "d3": "test", "d5": "test", "d4": "teacher test", "s1": "test",
                     "v1": "validation", "e1": "development", "t1": "training", "t2": "training",
                     "r1": "test", "g1": "excluded", "u9": "excluded", "e2": "development",
                     "tch_articles": "teacher training"}                        # a tag never changes a role
    decisions = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (folder / "decisions").glob("*.json")}
    for doc, row in split.items():
        assert row["source"].startswith("decision:") and row["source"][9:] in decisions, doc
    assert "test_v85.jsonl" in decisions[split["d2"]["source"][9:]]["words"]   # each row cites its old record


def test_no_role_by_default(setup):
    """catalogue: The split is a records file changed only by decisions"""
    out, folder = _run(setup)
    assert out["no_record"] == ["g1", "u9"]                                 # held out and listed, never training
    owner = (folder / "owner.txt").read_text(encoding="utf-8").splitlines()
    assert owner[1] == "documents no old record places that carry your texts: u9 (3 lines, 1 text)"
    assert "documents no old record places (held out until you decide): g1, u9" in owner
    unplaced = json.loads((folder / "decisions" / "IMP-unplaced.json").read_text(encoding="utf-8"))
    assert unplaced["by"] == "the import, not the owner" and unplaced["pending"] is True


def test_conflicts_are_listed(setup):
    """catalogue: The split is a records file changed only by decisions"""
    out, _ = _run(setup)
    assert {"doc": "d1", "kept": "test", "also": "training", "why": "in the test version and in the training mix"} \
        in out["conflicts"]
    assert {"doc": "v1", "kept": "validation", "also": "development",
            "why": "the old catalogue gives another role (a cross-check, not a source)"} in out["conflicts"]


def test_language_drop_tags(setup):
    """document-tags: Who sets a document tag"""
    _, folder = _run(setup)
    tags = tomllib.loads((folder / "document_tags.toml").read_text(encoding="utf-8"))["documents"]
    assert {doc: row["script"] for doc, row in tags.items() if doc != "t1"} == {"g1": "Latin", "r1": "Cyrillic"}
    assert all(row["source"].startswith("decision:") for row in tags.values())


def test_teacher_draw_and_veto_from_the_test_version(setup):
    """test-sets: The fixed teacher draw is a records file"""
    out, folder = _run(setup)
    draw = json.loads((folder / "teacher_draw.json").read_text(encoding="utf-8"))
    assert draw["lines"] == ["d4/p01/l01", "d4/p01/l02", "d4/p01/l03"]
    assert out["veto"] == ["d4/p02/l01", "d4/p02/l02"]                      # the veto set: never in read-outs


def test_owner_lists_and_apply(setup):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import importing_split

    out, folder = _run(setup)
    owner = (folder / "owner.txt").read_text(encoding="utf-8").splitlines()
    assert owner[0] == "documents both in the current test and in the last approved training set: 1 (d1)"
    assert ("documents by role: test 6, teacher test 1, validation 1, development 2, training 2, "
            "teacher training 1, excluded 2" in owner)
    assert not (setup["records_root"] / "split.toml").exists()              # nothing current before apply
    with pytest.raises(importing_split.SplitImportError, match=r"needs the owner's words"):
        importing_split.apply_split(_cfg(setup), "split1", "", via="the test")
    importing_split.apply_split(_cfg(setup), "split1", "made-up words: yes, these lists", via="the test")
    applied = tomllib.loads((setup["records_root"] / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert applied["d4"]["role"] == "teacher test"
    with pytest.raises(importing_split.SplitImportError, match=r"the records already hold a split"):
        importing_split.apply_split(_cfg(setup), "split1", "again", via="the test")   # written once; changes go by decision


def test_import_decisions_are_not_the_owners(setup):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import split

    _, folder = _run(setup)
    records = setup["records_root"]
    for path in (folder / "decisions").glob("*.json"):                     # copied as written: pending, by the import
        (records / "decisions" / path.name).write_bytes(path.read_bytes())
    (records / "split.toml").write_text('[documents.d2]\nrole = "test"\nsource = "decision:IMP-test_version"\n'
                                        '\n[documents.u9]\nrole = "excluded"\nsource = "decision:IMP-unplaced"\n',
                                        encoding="utf-8")
    with pytest.raises(split.SplitError, match=r"d2: source decision:IMP-test_version was written by the import, not "
                                               r"the owner; it cannot set the role test"):
        split.load(records / "split.toml", records / "decisions", 0)
    (records / "split.toml").write_text('[documents.u9]\nrole = "excluded"\nsource = "decision:IMP-unplaced"\n',
                                        encoding="utf-8")
    assert split.load(records / "split.toml", records / "decisions", 0).role("u9") == "excluded"   # its narrow use
    (records / "document_tags.toml").write_text('[documents.g1]\nscript = "Latin"\n'
                                                'source = "decision:IMP-language_drop"\n', encoding="utf-8")
    with pytest.raises(split.SplitError, match=r"g1: tag source decision:IMP-language_drop was written by the import"):
        split.load_tags(records / "document_tags.toml", records / "decisions", 0)


def test_applied_import_decisions_carry_the_owners_words(setup):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import importing_split, split

    _run(setup)
    importing_split.apply_split(_cfg(setup), "split1", "made-up words: yes, these lists", via="the test")
    records = setup["records_root"]
    loaded = split.load(records / "split.toml", records / "decisions", 0)
    assert loaded.role("d2") == "test" and loaded.role("u9") == "excluded"
    assert split.load_tags(records / "document_tags.toml", records / "decisions", 0)["g1"]["script"] == "Latin"


def test_two_development_records_and_tag_proposals(setup):
    """document-tags: Who sets a document tag"""
    out, folder = _run(setup)
    assert out["per_record"]["dev_docs"] == 1 and out["per_record"]["dev_pages"] == 2
    tomllib_split = tomllib.loads((folder / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert tomllib_split["e2"]["role"] == "development" and tomllib_split["tch_articles"]["role"] == "teacher training"
    [p] = out["proposals"]                                                  # proposed, never tagged by itself
    assert (p["doc"], p["proposed"], p["new_function"]) == ("t2", "Latin", {"Georgian": 1})   # a Roman numeral
    tags = tomllib.loads((folder / "document_tags.toml").read_text(encoding="utf-8"))["documents"]
    assert "t2" not in tags and tomllib_split["t2"]["role"] == "training"
    owner = (folder / "owner.txt").read_text(encoding="utf-8")
    assert "tag proposals by the old tagger, not yet yours: 1 documents" in owner


def test_two_tests_are_a_note_and_an_empty_record_is_said(setup):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import importing_split

    folder = setup["data_root"] / "import"
    (folder / "sealed_pages.json").write_text(json.dumps(["s1", "d4"]), encoding="utf-8")   # a teacher page sealed too
    manifest = (folder / "import.toml").read_text(encoding="utf-8")
    old = hashlib.sha256(json.dumps(["s1"]).encode()).hexdigest()
    new = hashlib.sha256(json.dumps(["s1", "d4"]).encode()).hexdigest()
    (folder / "import.toml").write_text(manifest.replace(old, new), encoding="utf-8")
    out = importing_split.dry_run(_cfg(setup), "split2", NOW)
    assert {"doc": "d4", "kept": "teacher test", "also": "test",
            "why": "in the teacher pages and in the sealed page test"} in out["notes"]
    assert not [c for c in out["conflicts"] if c["doc"] == "d4"]


def test_owner_page_exclusion_becomes_a_kind_tag(setup):
    """document-tags: Document tags are kept, never deleted"""
    _, folder = _run(setup)
    tags = tomllib.loads((folder / "document_tags.toml").read_text(encoding="utf-8"))["documents"]
    assert (tags["t1"]["kind"], tags["t1"]["source"]) == ("printed", "decision:IMP-kind_tags")
    roles = tomllib.loads((folder / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert roles["t1"]["role"] == "training"                                # a kind tag never changes a role


def _with_test_rows(setup, extra):
    """The registered test record with more rows, its sha256 updated in the import registry."""
    folder = setup["data_root"] / "import"
    text = RECORDS["test_version"][1] + "".join(json.dumps(r) + "\n" for r in extra)
    (folder / "test_v85.jsonl").write_text(text, encoding="utf-8")
    toml = (folder / "import.toml").read_text(encoding="utf-8")
    old = hashlib.sha256(RECORDS["test_version"][1].encode()).hexdigest()
    (folder / "import.toml").write_text(toml.replace(old, hashlib.sha256(text.encode()).hexdigest()), encoding="utf-8")


def test_a_held_row_without_a_document_is_placed_by_its_key(setup):
    """catalogue: The split is a records file changed only by decisions

    Known-bad: a test row without a document"""
    _with_test_rows(setup, [{"doc": "", "set": "held", "part": "held: excluded", "line": "d9", "text": ""},
                            {"doc": None, "set": "held", "part": "veto", "line": "teacher__d4__p03__l01", "text": ""}])
    _, folder = _run(setup)
    rows = tomllib.loads((folder / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert "" not in rows
    assert rows["d9"]["role"] == "test"


def test_a_row_whose_key_names_no_document_stops_the_import(setup):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import importing_split

    _with_test_rows(setup, [{"doc": "", "set": "held", "part": "veto", "line": "", "text": ""}])
    with pytest.raises(importing_split.SplitImportError, match="a test row names no document"):
        _run(setup)


def test_an_empty_document_name_is_never_written():
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr import importing_split

    with pytest.raises(importing_split.SplitImportError, match="an empty document name"):
        importing_split.split_text({"": {"role": "test", "source": "decision:IMP-test_version"}})


def test_a_document_named_only_by_the_teachers_rows_is_teacher_test(setup):
    """catalogue: The split is a records file changed only by decisions

    The teacher's draw and veto rows belong to the teacher's pages; a document that only those rows name (the
    word-list page of the veto set) is a teacher test document, never training by default."""
    _with_test_rows(setup, [{"doc": None, "set": "held", "part": "veto", "line": "teacher__w3__p01__l1", "text": ""},
                            {"doc": None, "set": "held", "part": "veto", "line": "teacher__w3__p01__l2", "text": ""}])
    _, folder = _run(setup)
    rows = tomllib.loads((folder / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert rows["w3"] == {"role": "teacher test", "source": "decision:IMP-test_version"}


split_cli = pytest.mark.xfail(strict=True, reason="tests-first: split-apply takes the owner's lists (0.2.5)")


@split_cli
def test_split_apply_command_takes_the_owners_lists(setup, tmp_path):
    """catalogue: Documents held by the owner

    The command gives the same records as the function: the owner's lists each with its sha256, and the two parts of
    the words each from its own file (the imported lists; the documents no record places)."""
    from ghtr.cli import main
    from test_held import _lists

    _run(setup)
    lists = _lists(setup, ["u9"], [])
    imported = tmp_path / "imported.txt"
    imported.write_text("made-up words: the imported lists, approved unseen", encoding="utf-8")
    placed = tmp_path / "placed.txt"
    placed.write_text("made-up words: hold u9", encoding="utf-8")
    assert main(["import", "split-apply", "split1", "--words-file", str(imported), "--lists-words-file", str(placed),
                 "--held", f"{lists['held'][0]}:{lists['held'][1]}", "--training",
                 f"{lists['training'][0]}:{lists['training'][1]}", "--via", "the test", "--config",
                 str(setup["config"])]) == 0
    rows = tomllib.loads((setup["records_root"] / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert rows["u9"] == {"role": "held", "source": "decision:IMP-owner_held"}
    decision = json.loads((setup["records_root"] / "decisions" / "IMP-owner_held.json").read_text(encoding="utf-8"))
    assert "made-up words: hold u9" in decision["approved"]["words"]
    assert "made-up words: the imported lists, approved unseen" in decision["approved"]["words"]
