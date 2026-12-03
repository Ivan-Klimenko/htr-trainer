"""Keep-out by kind and turn, the validation label method, the owner's turn mark (release 3, 2026-12-03; tests first).

(K) A card key `[data] keep_out = [...]` (absent or [] = today): "printed" takes out a line the cutter's class calls
printed (the line's kind), reason "printed by the cutter's class"; "turned" takes out a line the cutter turned
(`turned` not 0), reason "not upright (turned <n>°)". Both apply to machine lines (training and validation alike; a
machine line out by them is counted in plan["machine"]["out"] and the exclusions); a line with the owner's text is never
taken out by them: the owner's text beats the cutter's class, and a typed line's turn follows the owner's turn mark.
(T) A line with the owner's text follows the owner's turn mark, never the cutter's `turned` value: "right" -> in,
"upside down" -> out by the mark's reason; no mark -> in (research's proposal, 2026-12-03: the owner's text beats the
cutter's flag, like printed; today such a line is out as not upright "for a look" - its own test, easy to flip).
(V) A card key `[data] validation_label_method = "<m>"` (absent = today: a validation line takes its own method's base
label by the old order of truth): a validation-role line takes the reading of <m> (an arbiter reading, or a base label
its guard keeps) and is out with "no reading of the card's validation label method <m>" otherwise, never falling back;
plan["machine"]["validation_labels"] states it.
(C) The card loads with the new keys (each with its source; keep_out values from "printed", "turned"; the validation
method listed in label_methods.toml) and they enter trainset_params, so the set's identity (set_params_sha256) differs.
(A) `labels agree` splits its kept and left-out counts by each line's `turned` value in the reads' catalogue build.
(P) The identical-rows pin for a p2f/1 card without the new keys: tests/test_card_method_only.py, plus the explicit rows
below (today's v0.2.41 rows of this sample, described from its inputs).
"""
import json

import pytest

from test_card_method_only import _build, p2f_with_validation  # noqa: F401
from test_machine_import import _rebuild
from test_word_rule_language_lexicon import g

KEEP = pytest.mark.xfail(strict=True,
                         reason="tests-first: release 3 (keep-out by kind / turn, validation label method) (2026-12-03)")

PRINTED = "printed by the cutter's class"
UPSIDE_DOWN = "turn marked upside down: the cutter's turn is wrong for this line, out until fixed"
NOT_UPRIGHT = "the cutter's writing direction is not upright: for a look"


def _build_with(s, cat=None, **extra):
    from ghtr import cards, trainset

    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "p2f/1", "arbiter_masks": True,
              "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}, **extra}
    return trainset.build(s["cfg"], cat or s["cat"], card.trainset, params, s["now"])


def _line(s, label, cat=None):
    return next(x for x in (cat or s["cat"]).lines.values() if x["label"] == label)


def _labels(ts):
    return {r["label"] for r in ts.rows + ts.validation}


def _turn(s, label, mark=None, turned=180):
    """The cutter turned the line; the owner's mark on its current cut (a desk choice), if any."""
    line = _line(s, label)
    line["turned"] = turned
    if mark:
        line["turn_marks"] = {line["current_cut"]: mark}


# --- (P) today's rows, described -------------------------------------------------------------------------------------

def test_a_p2f_card_without_the_new_keys_builds_todays_rows(p2f_with_validation):
    """labels: Order of truth for a training label

    v0.2.41's rows of this sample, from its inputs: the owner's lines by their text, the machine lines by their p2f/1
    (training) and p2f-val/1 (validation) base labels."""
    s = p2f_with_validation
    ts = _build(s)
    got = {r["label"]: (r["label_source"], r.get("method"), r["weight_name"], r["weight"], r["mask"])
           for r in ts.rows + ts.validation}
    owner = ("owner", None, "confirmed", 6, [])
    assert got == {"docA/p1/l01": owner, "docA/p1/l02": owner, "docA/p1/l04": owner, "docA/p1/l05": owner,
                   "docB/p1/l01": ("owner", None, "confirmed", 6, [[7, 8]]),
                   "docB/p1/l02": ("base", "p2f/1", "machine", 2, []), "docB/p1/l03": ("base", "p2f/1", "machine", 2, []),
                   "docV/p1/l01": owner, "docV/p1/l02": owner,
                   "docV/p1/l03": ("base", "p2f-val/1", "machine", 2, [[0, 2]])}
    for r in ts.rows + ts.validation:
        line = _line(s, r["label"])
        assert r["cut"] == line["current_cut"]
        if r["label_source"] == "owner":
            assert r["text"] == line["text"]
        else:
            assert r["text"] == next(m["text"] for m in line["machine"] if m["method"] == r["method"])
    assert ts.plan["machine"]["out"] == {"owner text first": 1}


# --- (K) keep out by kind and by turn ----------------------------------------------------------------------------------

@KEEP
def test_printed_lines_are_kept_out_for_machine_labels_only(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    s = p2f_with_validation
    for label in ("docB/p1/l02", "docV/p1/l03", "docA/p1/l01"):
        _line(s, label)["kind"] = "printed"
    assert {"docB/p1/l02", "docV/p1/l03", "docA/p1/l01"} <= _labels(_build_with(s))      # no keep_out: as today
    ts = _build_with(s, keep_out=["printed"])
    assert "docB/p1/l02" not in _labels(ts) and "docV/p1/l03" not in _labels(ts)       # training and validation
    assert "docA/p1/l01" in _labels(ts)                                                 # the owner's text beats it
    assert ts.plan["machine"]["out"][PRINTED] == 2 and ts.plan["exclusions"][PRINTED] == 2
    assert {x["label"] for x in ts.machine_out if x["reason"] == PRINTED} == {"docB/p1/l02", "docV/p1/l03"}


@KEEP
def test_turned_machine_lines_are_kept_out_even_when_marked_right(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    s = p2f_with_validation
    _turn(s, "docB/p1/l02", mark="right")
    _turn(s, "docB/p1/l03")                                                            # no mark: out, as today
    ts = _build_with(s)
    assert "docB/p1/l02" in _labels(ts) and ts.plan["exclusions"][NOT_UPRIGHT] == 1
    ts = _build_with(s, keep_out=["turned"])
    assert "docB/p1/l02" not in _labels(ts)
    assert ts.plan["machine"]["out"]["not upright (turned 180°)"] == 1
    assert ts.plan["exclusions"][NOT_UPRIGHT] == 1                                     # the unmarked one, as before


@pytest.mark.parametrize("mark, kept, reason", [("right", True, None), ("upside down", False, UPSIDE_DOWN)])
def test_a_typed_line_follows_the_owners_turn_mark_whatever_keep_out_says(p2f_with_validation, mark, kept, reason):
    """training-set: The plan is what the trainer reads"""
    s = p2f_with_validation
    _turn(s, "docA/p1/l04", mark=mark)
    ts = _build_with(s, keep_out=["turned", "printed"])
    assert ("docA/p1/l04" in _labels(ts)) is kept
    if reason:
        assert ts.plan["exclusions"][reason] == 1
    assert "not upright (turned 180°)" not in ts.plan["exclusions"]


@KEEP
def test_a_typed_line_turned_by_the_cutter_with_no_mark_is_in(p2f_with_validation):
    """training-set: The plan is what the trainer reads

    research's proposal (2026-12-03): the owner's text beats the cutter's flag; flip this test to make it out. Today
    (v0.2.41) the line is out as "the cutter's writing direction is not upright: for a look"."""
    s = p2f_with_validation
    _turn(s, "docA/p1/l04")
    ts = _build_with(s)
    assert "docA/p1/l04" in _labels(ts) and NOT_UPRIGHT not in ts.plan["exclusions"]


# --- (V) the validation label method ----------------------------------------------------------------------------------

def _plant_arbiter(s, method, label, text):
    """An arbiter method's reading of one line, listed in label_methods.toml; -> the rebuilt catalogue."""
    import hashlib

    line = _line(s, label)
    row = {"line": label, "cut": line["current_cut"], "method": method, "text": text, "agreement": 1.0,
           "doubt": [], "writer": None}
    data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    file = method.replace("/", "_") + ".jsonl"
    (s["data_root"] / "machine_labels" / file).write_bytes(data)
    path = s["records_root"] / "label_methods.toml"
    path.write_text(path.read_text(encoding="utf-8") + f'\n[methods."{method}"]\nkind = "arbiter"\nthreshold = 0.0\n'
                    'threshold_source = "made-up"\nchanges = []\nsource = "owner_words:w1"\npending = true\n'
                    f'files = {{ "{file}" = "{hashlib.sha256(data).hexdigest()}" }}\n', encoding="utf-8")
    return _rebuild(s)


@KEEP
def test_a_named_validation_method_is_taken_and_stated(p2f_with_validation):
    """labels: Order of truth for a training label"""
    s = p2f_with_validation
    ts = _build_with(s, validation_label_method="p2f-val/1")
    row = next(r for r in ts.validation if r["label"] == "docV/p1/l03")
    assert (row["label_source"], row["method"]) == ("base", "p2f-val/1")
    assert ts.plan["machine"]["validation_labels"] == "p2f-val/1 (the card's validation label method)"
    agreed = g("SeTanxmebuli")
    cat = _plant_arbiter(s, "agree-val/1", "docV/p1/l03", agreed)
    ts = _build_with(s, cat, validation_label_method="agree-val/1")
    row = next(r for r in ts.validation if r["label"] == "docV/p1/l03")
    assert (row["text"], row["label_source"], row["method"]) == (agreed, "arbiter", "agree-val/1")


@KEEP
def test_a_validation_line_without_the_named_method_is_out_never_falling_back(p2f_with_validation):
    """labels: Order of truth for a training label"""
    s = p2f_with_validation
    cat = _plant_arbiter(s, "agree-val/1", "docV/p1/l01", g("sxva"))                # another validation line
    ts = _build_with(s, cat, validation_label_method="agree-val/1")
    assert "docV/p1/l03" not in _labels(ts)                                         # only p2f-val/1 there
    reason = "no reading of the card's validation label method agree-val/1"
    assert ts.plan["machine"]["out"][reason] == 1 and ts.plan["exclusions"][reason] == 1
    assert "docV/p1/l01" in _labels(ts)                                              # the owner's text first
    assert "docB/p1/l02" in _labels(ts)                                              # training lines: unchanged


# --- (C) the card --------------------------------------------------------------------------------------------------

def _card_with(s, data_lines, source_lines):
    path = s["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("[data]\n", "[data]\n" + data_lines, 1).replace("[sources]\n", "[sources]\n"
                                                                                 + source_lines, 1),
                    encoding="utf-8")


@KEEP
def test_the_card_carries_the_new_keys_into_the_sets_identity(p2f_with_validation):
    """training-set: The plan is what the trainer reads"""
    from ghtr import cards

    s = p2f_with_validation
    before = cards.load(s["cfg"], "C0001").set_params_sha256()
    _card_with(s, 'keep_out = ["printed", "turned"]\nvalidation_label_method = "p2f-val/1"\n',
               'keep_out = "made-up: the owner\'s rule"\nvalidation_label_method = "made-up: the old validation"\n')
    card = cards.load(s["cfg"], "C0001")
    params = card.trainset_params()
    assert (params["keep_out"], params["validation_label_method"]) == (["printed", "turned"], "p2f-val/1")
    assert card.set_params_sha256() != before


@KEEP
@pytest.mark.parametrize("data, message", [
    ('keep_out = ["sideways"]\n', "C0001: keep_out 'sideways' is not one of: printed, turned"),
    ('validation_label_method = "missing/1"\n',
     "C0001: validation label method missing/1 is not in label_methods.toml"),
])
def test_the_card_refuses_unknown_values(p2f_with_validation, data, message):
    """training-set: The plan is what the trainer reads"""
    from ghtr import cards

    s = p2f_with_validation
    name = data.split(" =")[0]
    _card_with(s, data, f'{name} = "made-up"\n')
    with pytest.raises(cards.CardError, match=message.replace("(", r"\(").replace(")", r"\)")):
        cards.load(s["cfg"], "C0001")


# --- (A) the agreement filter's split by turn ---------------------------------------------------------------------------

@KEEP
def test_the_agreement_report_splits_kept_and_out_by_each_lines_turn(sample_setup, tmp_path, capsys):
    """labels: Weak-agreement lines"""
    from test_read_lines_agree import CHECK, _planted_read, _run

    turns = {"p:h1": 180, "p:h5": 180, "p:p1": 90}                     # the rest: 0
    build = sample_setup["output_root"] / "catalogue" / "20260109T120000Z"
    build.mkdir(parents=True)
    (build / "build.json").write_text(json.dumps({"accounting": {}, "pages_index": {}}), encoding="utf-8")
    (build / "conflicts.json").write_text("[]", encoding="utf-8")
    (build / "catalogue.jsonl").write_text("".join(json.dumps({"id": line, "label": line, "turned": turns.get(line, 0)})
                                                   + "\n" for line, *_ in CHECK), encoding="utf-8")
    _planted_read(sample_setup, "A", 0)
    _planted_read(sample_setup, "B", 1)
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "tg", "--config", str(sample_setup["config"]))
    assert code == 0, out
    report = json.loads((sample_setup["output_root"] / "labels-agree" / "tg" / "report.json").read_text(encoding="utf-8"))
    # kept by the exact rule: h1, h2, h3, h4, j1, p1, p2; out: h5, h6, j2, j3, p3
    assert report["by_turn"] == {"0": {"kept": 5, "out": 4}, "90": {"kept": 1, "out": 0},
                                 "180": {"kept": 1, "out": 1}}
