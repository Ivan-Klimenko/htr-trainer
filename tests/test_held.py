"""catalogue: Documents held by the owner.

A document the owner holds, to look at closely before giving it a role, has the role "held", set only by an owner's
decision. Every builder leaves its lines out and counts them under the one reason "held by the owner to look at
closely": the training set (in its plan's exclusions), the test version (in its record). The desk shows held documents
in their own section with their count, never as line cards. The owner's lists are applied by hash: a document in both the
held list and the training list, a document no record left unplaced, or a list changed after the owner approved it
stops the apply, and nothing is written. A later owner decision may give a held document any role.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports
from test_import_split import _cfg, _run, setup  # noqa: F401  (the split import's fixture)

building = pytest.mark.xfail(strict=True, reason="tests-first: (d) the held-by-owner place")
NOW = datetime(2026, 1, 9, 10, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")


def _hold(sample_setup, doc="docB"):
    records = sample_setup["records_root"]
    (records / "decisions" / "D0009.json").write_text(json.dumps(
        {"id": "D0009", "date": "2026-01-09", "decision": f"{doc} is held to look at closely",
         "words": "made-up words for the sample: hold it"}), encoding="utf-8")
    with (records / "split.toml").open("a", encoding="utf-8") as f:
        f.write(f'\n[documents.{doc}]\nrole = "held"\nsource = "decision:D0009"\n')


def _catalogue(sample_setup, tmp_path):
    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


@building
def test_held_documents_leave_every_builder(sample_setup, tmp_path):
    """catalogue: Documents held by the owner"""
    from ghtr import cards, split, testset, trainset

    _hold(sample_setup)
    cfg, cat = _catalogue(sample_setup, tmp_path)
    held = [x for x in cat.lines.values() if x["doc"] == "docB"]
    assert held and all(x["role"] == "held" for x in held)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)
    assert ts.plan["exclusions"][split.HELD_REASON] == len(held)
    assert not any(r["label"].startswith("docB/") for r in ts.rows + ts.validation)
    version = testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")
    assert version.record["held"] == {"documents": 1, "lines": len(held), "reason": split.HELD_REASON}
    assert not any(r["label"].startswith("docB/") for r in version.lines)


@building
def test_desk_shows_held_documents(sample_setup, tmp_path):
    """catalogue: Documents held by the owner"""
    from ghtr import desk, testset

    _hold(sample_setup)
    cfg, cat = _catalogue(sample_setup, tmp_path)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, NOW, tests_home))
    hints = {i: {"cut": x["current_cut"], "text": "made-up", "model_sha256": "m" * 64} for i, x in cat.lines.items()}
    built = desk.build(cfg, cat, tests_home, hints)
    held = [x for x in cat.lines.values() if x["doc"] == "docB"]
    assert [c["id"] for c in built.cards.values() if c["section"] == desk.HELD] == ["doctag/docB", "script/docB"]
    assert not any(c.get("line", "").startswith("docB/") for c in built.cards.values())
    assert (built.counts["held documents"], built.counts["held lines"]) == (1, len(held))


def _lists(setup, held, training):
    folder = setup["tmp"] if "tmp" in setup else setup["data_root"].parent
    out = {}
    for name, docs in (("held", held), ("training", training)):
        path = folder / f"{name}.txt"
        path.write_text("".join(f"{d}\n" for d in docs), encoding="utf-8")
        out[name] = (path, hashlib.sha256(path.read_bytes()).hexdigest())
    return out


@building
def test_apply_holds_the_owners_list(setup):
    """catalogue: Documents held by the owner"""
    import tomllib

    from ghtr import importing_split, split

    _run(setup)
    lists = _lists(setup, ["u9"], [])
    importing_split.apply_split(_cfg(setup), "split1", "made-up words: hold u9", via="the test", owner_lists=lists)
    rows = tomllib.loads((setup["records_root"] / "split.toml").read_text(encoding="utf-8"))["documents"]
    assert rows["u9"]["role"] == "held"
    decision = json.loads((setup["records_root"] / "decisions" / f"{rows['u9']['source'].split(':')[1]}.json")
                          .read_text(encoding="utf-8"))
    assert decision["approved"]["words"] == "made-up words: hold u9" and decision["lists"]["held"] == lists["held"][1]
    assert split.not_the_owners(rows["u9"]["source"], setup["records_root"] / "decisions") is None


@building
@pytest.mark.parametrize("case", ["in both", "not unplaced", "changed after approval"])
def test_apply_stops_on_a_bad_list(setup, case):
    """catalogue: Documents held by the owner

    Known-bad: a document in both the held list and the training list"""
    from ghtr import importing_split

    _run(setup)
    held, training = (["u9"], ["u9"]) if case == "in both" else (["d1"], []) if case == "not unplaced" else (["u9"], [])
    lists = _lists(setup, held, training)
    if case == "changed after approval":
        lists["held"][0].write_text("u9\nd1\n", encoding="utf-8")
    want = {"in both": "u9 is in both", "not unplaced": "d1 is not among the documents no record places",
            "changed after approval": "differs from the approved list"}[case]
    with pytest.raises(importing_split.SplitImportError, match=want):
        importing_split.apply_split(_cfg(setup), "split1", "made-up words", via="the test", owner_lists=lists)
    assert not (setup["records_root"] / "split.toml").exists()
