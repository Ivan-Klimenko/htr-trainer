"""Registering an agreement run as a label method (release 1), and the guarded lines (release 2) (2026-12-03).

(R) `ghtr labels register AGREE_RUN --method NAME --words OWNER_WORDS` writes the agreement run's kept rows as the
machine-label file machine_labels/<NAME with "/" as "_">.jsonl (each row's method the registered one; line, cut, text,
agreement, doubt, rule as the run wrote them; no writer) and its label_methods.toml entry: kind "arbiter", threshold
0.0 (the run's own rule decided which lines agree; its source names the run and its rule), source
"owner_words:<OWNER_WORDS>" (pending the owner's review), the file and its sha256. Written once: a method already
listed or a file already there is refused. The catalogue attaches the rows as the method's readings, so a set built on
a card naming the method takes exactly the registered rows' texts (machine_rows.machine_outcome: an arbiter reading of
the card's method before any base label), their doubt as masks only when arbiter_masks; the p2f readings of the same
lines are not taken.
Added 2026-12-03 (research, release 2): `--readers-why WORDS` is required, and the method entry records it as
`readers_chosen` with the split of the registered lines by the latest catalogue build: `relabelled` (the line had a
reading of another method) and `new` (it had none), counted.
(G) A line with a machine reading (a p2f base label) but no reading of the card's label method is counted out of the
set with a named reason in its machine accounting, and the build does not stop.
"""
import json

import pytest

from test_machine_import import _import, _rebuild, _setup
from test_read_lines_agree import _run
from test_word_rule_language_lexicon import g

GUARDED = pytest.mark.xfail(strict=True,
                            reason="tests-first: the guarded line waits for release 2 (a machine_rows change; 2026-12-03)")
RELEASE2 = pytest.mark.xfail(strict=True,
                             reason="tests-first: release 2 (the card's label method only; a soup reads named lines) "
                                    "(2026-12-03)")
READERS = "made-up: two different readers, so their agreement means something"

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
    from ghtr import catalogue                       # added 2026-12-03: the build the registered lines are counted on
    from ghtr.roots import run_folder

    catalogue.write(run_folder(s["cfg"], "catalogue", "20260109T120000Z"), _rebuild(s))
    return {**s, "row": row}


def _register(capsys, s, *extra):
    # corrected 2026-12-03 (--readers-why is required); before: without it
    return _run(capsys, "labels", "register", "ag1", "--method", "agree/1", "--words", "w1", "--readers-why", READERS,
                *extra, "--config", str(s["config"]))


def _set(s, cat, masks):
    from ghtr import cards, trainset

    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "agree/1", "arbiter_masks": masks,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    return trainset.build(s["cfg"], cat, card.trainset, params, s["now"])


@RELEASE2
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


@RELEASE2
@pytest.mark.parametrize("case, message", [
    ("no such run", "labels-agree/ag9: no such run"),
    ("no such words", "the label method agree/1 rests on no owner's words (w9: no such file in records/owner_words)"),
])
def test_register_refusals_are_named(registered_setup, capsys, case, message):
    """labels: A labelling method comes with its whole list of changes"""
    s = registered_setup
    argv = ["labels", "register", "ag9" if case == "no such run" else "ag1", "--method", "agree/1", "--words",
            "w9" if case == "no such words" else "w1", "--readers-why", READERS,   # corrected 2026-12-03: required
            "--config", str(s["config"])]
    code, out = _run(capsys, *argv)
    assert code == 2 and message in out, out
    assert not (s["data_root"] / "machine_labels" / "agree_1.jsonl").exists()


@RELEASE2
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


@GUARDED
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


@RELEASE2
def test_register_records_why_these_readers_and_which_lines_were_relabelled_or_new(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes

    Added 2026-12-03 (research): an agreement run "ag2" keeping docB/p1/l02 (it had a p2f/1 reading: relabelled) and
    docA/p1/l03 (no reading: new)."""
    import tomllib

    s = registered_setup
    cat = _rebuild(s)
    folder = s["output_root"] / "labels-agree" / "ag2"
    folder.mkdir(parents=True)
    rows = [dict(s["row"], method="ag2"),
            dict(s["row"], method="ag2", line="docA/p1/l03", doubt=[],
                 cut=next(x for x in cat.lines.values() if x["label"] == "docA/p1/l03")["current_cut"])]
    (folder / "agree.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                        encoding="utf-8")
    (folder / "report.json").write_text(json.dumps({"rule": s["row"]["rule"], "kept": 2}), encoding="utf-8")
    code, out = _run(capsys, "labels", "register", "ag2", "--method", "agree/2", "--words", "w1", "--readers-why",
                     READERS, "--config", str(s["config"]))
    assert code == 0, out
    entry = tomllib.loads((s["records_root"] / "label_methods.toml").read_text(encoding="utf-8"))["methods"]["agree/2"]
    assert (entry["readers_chosen"], entry["relabelled"], entry["new"]) == (READERS, 1, 1)


@RELEASE2
def test_register_without_the_readers_why_is_refused(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    s = registered_setup
    code, out = _run(capsys, "labels", "register", "ag1", "--method", "agree/1", "--words", "w1",
                     "--config", str(s["config"]))
    assert code == 2 and "the following arguments are required: --readers-why" in out, out
    assert not (s["data_root"] / "machine_labels" / "agree_1.jsonl").exists()
