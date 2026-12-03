"""Registering an agreement run as a label method, and the guarded lines (release 1, 2026-12-03; tests first).

(R) `ghtr labels register AGREE_RUN --method NAME --words OWNER_WORDS` writes the agreement run's kept rows as the
machine-label file machine_labels/<NAME with "/" as "_">.jsonl (each row's method the registered one; line, cut, text,
agreement, doubt, rule as the run wrote them; no writer) and its label_methods.toml entry: kind "arbiter", threshold
0.0 (the run's own rule decided which lines agree; its source names the run and its rule), source
"owner_words:<OWNER_WORDS>" (pending the owner's review), the file and its sha256. Written once: a method already
listed or a file already there is refused. The catalogue attaches the rows as the method's readings, so a set built on
a card naming the method takes exactly the registered rows' texts (machine_rows.machine_outcome: an arbiter reading of
the card's method before any base label), their doubt as masks only when arbiter_masks; the p2f readings of the same
lines are not taken.
(G) A line with a machine reading (a p2f base label) but no reading of the card's label method is counted out of the
set with a named reason in its machine accounting, and the build does not stop.
"""
import json

import pytest

from test_machine_import import _import, _rebuild, _setup
from test_read_lines_agree import _run
from test_word_rule_language_lexicon import g

REGISTER = pytest.mark.xfail(strict=True,
                             reason="tests-first: release 1 (soups, label register, guarded lines, doubles) (2026-12-03)")

AGREED = g("SeTanxmebuli teksti")                            # the agreement run's text for docB/p1/l02
NO_METHOD_READING = "no reading of the card's label method agree/1"


@pytest.fixture
def registered_setup(sample_setup, tmp_path):
    """The machine-import sample (p2f/1 base labels on docB/p1/l02 and docB/p1/l03, the owner's words w1) and an
    agreement run "ag1" that kept docB/p1/l02 only, with a doubtful span."""
    s = _setup(sample_setup, tmp_path)
    assert _import(s)[0] == 0
    line = next(x for x in s["cat"].lines.values() if x["label"] == "docB/p1/l02")
    folder = sample_setup["output_root"] / "labels-agree" / "ag1"
    folder.mkdir(parents=True)
    rule = "words by lexicon made-up-words (count >= 5); undecided places masked (A, B)"
    row = {"line": "docB/p1/l02", "cut": line["current_cut"], "method": "ag1", "text": AGREED, "agreement": 0.95,
           "doubt": [[0, 3]], "rule": rule, "words": {"decided": 0, "undecided": 1, "masked": 1}}
    (folder / "agree.jsonl").write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    (folder / "report.json").write_text(json.dumps({"rule": rule, "reads": ["A", "B"], "kept": 1}), encoding="utf-8")
    return {**s, "row": row}


def _register(capsys, s, *extra):
    return _run(capsys, "labels", "register", "ag1", "--method", "agree/1", "--words", "w1", *extra,
                "--config", str(s["config"]))


def _set(s, cat, masks):
    from ghtr import cards, trainset

    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "agree/1", "arbiter_masks": masks,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    return trainset.build(s["cfg"], cat, card.trainset, params, s["now"])


@REGISTER
def test_register_writes_the_rows_and_the_method_entry_once(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    import hashlib
    import tomllib

    s = registered_setup
    code, out = _register(capsys, s)
    assert code == 0, out
    path = s["data_root"] / "machine_labels" / "agree_1.jsonl"
    [row] = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    want = {k: s["row"][k] for k in ("line", "cut", "text", "agreement", "doubt", "rule")}
    assert {k: row[k] for k in want} == want and row["method"] == "agree/1" and row.get("writer") is None
    entry = tomllib.loads((s["records_root"] / "label_methods.toml").read_text(encoding="utf-8"))["methods"]["agree/1"]
    assert (entry["kind"], entry["threshold"], entry["source"]) == ("arbiter", 0.0, "owner_words:w1")
    assert "ag1" in entry["threshold_source"] and s["row"]["rule"] in entry["threshold_source"]
    assert entry["files"] == {"agree_1.jsonl": hashlib.sha256(path.read_bytes()).hexdigest()}
    code, out = _register(capsys, s)
    assert code == 2 and "label method agree/1 is already listed" in out, out


@REGISTER
@pytest.mark.parametrize("case, message", [
    ("no such run", "labels-agree/ag9: no such run"),
    ("no such words", "the label method agree/1 rests on no owner's words (w9: no such file in records/owner_words)"),
])
def test_register_refusals_are_named(registered_setup, capsys, case, message):
    """labels: A labelling method comes with its whole list of changes"""
    s = registered_setup
    argv = ["labels", "register", "ag9" if case == "no such run" else "ag1", "--method", "agree/1", "--words",
            "w9" if case == "no such words" else "w1", "--config", str(s["config"])]
    code, out = _run(capsys, *argv)
    assert code == 2 and message in out, out
    assert not (s["data_root"] / "machine_labels" / "agree_1.jsonl").exists()


@REGISTER
@pytest.mark.parametrize("masks", [True, False])
def test_a_set_on_the_registered_method_takes_its_rows_not_the_p2f_readings(registered_setup, capsys, masks):
    """labels: Order of truth for a training label"""
    s = registered_setup
    assert _register(capsys, s)[0] == 0
    cat = _rebuild(s)
    ts = _set(s, cat, masks)
    row = next(r for r in ts.rows if r["label"] == "docB/p1/l02")
    assert (row["text"], row["label_source"], row["method"]) == (AGREED, "arbiter", "agree/1")   # not p2f's text
    assert row["doubt"] == [[0, 3]]
    assert ([0, 3] in row["mask"]) is masks                                       # doubt masked only when asked


@REGISTER
def test_a_line_with_no_reading_of_the_cards_method_is_counted_out_by_name(registered_setup, capsys):
    """labels: Order of truth for a training label

    docB/p1/l03 has a p2f/1 base label (its guard kept it) and no reading of agree/1: on a card naming agree/1 it is
    counted out under a named reason, the build does not stop, and the p2f text never trains."""
    s = registered_setup
    assert _register(capsys, s)[0] == 0
    cat = _rebuild(s)
    ts = _set(s, cat, True)                                                       # the build does not stop
    assert "docB/p1/l03" not in {r["label"] for r in ts.rows + ts.validation}
    assert {"id": next(x["id"] for x in cat.lines.values() if x["label"] == "docB/p1/l03"), "label": "docB/p1/l03",
            "reason": NO_METHOD_READING} in ts.machine_out
    assert ts.plan["machine"]["out"].get(NO_METHOD_READING) == 1
