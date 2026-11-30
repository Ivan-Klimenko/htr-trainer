"""document-tags: Document tags are kept, never deleted; Script is checked on the picture side too; Who sets a document
tag; Empty pictures are found; Handwriting versus print is checked, and adopted only with its bars; Lines that pass
return as candidates.

Document tags (records file `document_tags.toml`, each row with its decision or ledger source) give a document's
script and, optionally, its kind ("handwritten", "typed", "printed"). A typed or printed document's lines leave Georgian
sets unless the owner flagged the line "handwritten". The handwriting check is evaluated on the owner's labelled lines
(three labels: handwritten, not handwritten, mixed; a mixed line counts on the "kept" side, as the owner decided, and is
shown as its own row; the rule is read from the records file `handwriting.toml`); its bars are fixed in the spec; only
the owner's decision record adopts a check. The empty-picture measure lists candidates in every catalogue build and keeps them out only once a
decision adopts it with its evaluation on the owner's six "no text" crops.
"""
import io
import json
from datetime import datetime, timedelta, timezone

import pytest
from PIL import Image

from conftest import add_saves, stamp_for, sync_exports

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
NOW = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
PARAMS = {"writer_cap": 300, "weights": {"confirmed": 6, "unconfirmed": 2}}


@pytest.fixture
def home(sample_setup, tmp_path):
    return sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)


def _cfg(sample_setup):
    from ghtr.config import load

    return load(sample_setup["config"])


def _catalogue(sample_setup, home):
    from ghtr import catalogue

    return catalogue.build(_cfg(sample_setup), home, stamp_for(home, home.parent, NOW - timedelta(minutes=30)), NOW)


def _build(sample_setup, home, name="ts1"):
    from ghtr import trainset

    return trainset.build(_cfg(sample_setup), _catalogue(sample_setup, home), name, PARAMS, NOW)


def _tags(sample_setup, rows):
    (sample_setup["records_root"] / "document_tags.toml").write_text("\n".join(rows) + "\n", encoding="utf-8")


def _labels(ts):
    return sorted(r["label"] for r in ts.rows)


# --- Tags take documents out of Georgian sets, kept and counted -------------------------------------------------------

def test_tagged_documents_leave_georgian_sets(sample_setup, home):
    """document-tags: Document tags are kept, never deleted
    Known-bad: the German and the Russian documents the owner took out (2026-11-30)"""
    _tags(sample_setup, ["[documents.docB]", 'script = "Cyrillic"', 'source = "decision:D0001"'])
    ts = _build(sample_setup, home)
    assert not [r for r in ts.rows if r["doc"] == "docB"]
    assert ts.plan["out_by_document_tag"] == {"docB": {"rows": 1, "script": "Cyrillic", "kind": None,
                                                       "source": "decision:D0001"}}


def test_handwritten_lines_on_a_typed_page(sample_setup, home):
    """document-tags: Document tags are kept, never deleted"""
    _tags(sample_setup, ["[documents.docA]", 'script = "Georgian"', 'kind = "typed"', 'source = "decision:D0001"'])
    add_saves(sample_setup["data_root"], home, "flags", [("read/docA/p1/l01", "2026-01-07T09:20:00Z",
                                                          {"flag": "handwritten"})], "hand")
    ts = _build(sample_setup, home)
    assert [x for x in _labels(ts) if x.startswith("docA")] == ["docA/p1/l01"]   # the handwritten line is back
    assert ts.plan["out_by_document_tag"]["docA"]["rows"] == 3                   # l02, l04, l05 (l03 has no text)


# --- The picture side -------------------------------------------------------------------------------------------------

def test_label_against_document_script(sample_setup, home):
    """document-tags: Script is checked on the picture side too
    Known-bad: a Georgian machine label on a document tagged Cyrillic"""
    from ghtr import trainset

    ts = _build(sample_setup, home)
    trainset.write(_cfg(sample_setup), ts)
    _tags(sample_setup, ["[documents.docB]", 'script = "Cyrillic"', 'source = "decision:D0001"'])   # tagged later
    with pytest.raises(trainset.TrainSetError, match=r"rows labelled Georgian on a document tagged Cyrillic: "
                                                     r"docB/p1/l01"):
        trainset.check(_cfg(sample_setup), "ts1", _catalogue(sample_setup, home))


# --- Who sets a tag ---------------------------------------------------------------------------------------------------

def test_tag_needs_decision(sample_setup, home):
    """document-tags: Who sets a document tag"""
    from ghtr.split import SplitError

    _tags(sample_setup, ["[documents.docB]", 'script = "Cyrillic"'])
    with pytest.raises(SplitError, match=r"docB: no source"):
        _build(sample_setup, home)
    _tags(sample_setup, [])
    add_saves(sample_setup["data_root"], home, "answers", [("read/docB/p1/l01", "2026-01-07T09:20:00Z",
                                                            {"text": "Dear friend, greetings", "cut": "ka02847ef72ca"})],
              "latin")
    cat = _catalogue(sample_setup, home)
    assert cat.record["tag_proposals"] == [{"doc": "docB", "script": "Latin", "lines": 1, "of": 1,
                                            "by": "script_of on the owner's texts"}]
    [line] = [x for x in cat.lines.values() if x["label"] == "docB/p1/l01"]
    assert line["role"] == "training"                                      # a proposal moves nothing


# --- Empty pictures ---------------------------------------------------------------------------------------------------

def _png(image):
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def test_empty_picture_check(sample_setup, home):
    """document-tags: Empty pictures are found"""
    from ghtr import empty

    written = (sample_setup["data_root"] / "lines" / "line_1.png").read_bytes()
    blank = _png(Image.new("RGB", (600, 50), (244, 238, 224)))
    assert not empty.is_empty(written) and empty.is_empty(blank)
    framed = Image.new("RGB", (600, 50), (244, 238, 224))                   # a crop whose only ink is the frame
    for x in range(600):
        framed.putpixel((x, 0), (40, 40, 40))
    assert empty.is_empty(_png(framed))
    cat = _catalogue(sample_setup, home)
    assert "docA/p1/l01" in cat.record["empty_picture_candidates"]          # the sample's crops are blank boxes
    assert "docA/p1/l01" in _labels(_build(sample_setup, home))            # listed, not taken out: not adopted


def test_empty_picture_check_adopted_only_with_its_evaluation(sample_setup, home):
    """document-tags: Empty pictures are found
    Known-bad: the six crops the owner marked as having no text"""
    from ghtr import trainset

    path = sample_setup["records_root"] / "empty_pictures.toml"
    path.write_text('adopted = true\nsource = "decision:D0001"\n', encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match=r"the empty-picture check is adopted only with its evaluation on "
                                                     r"the owner's six 'no text' crops"):
        _build(sample_setup, home)
    path.write_text('adopted = true\nsource = "decision:D0001"\nevaluation = { found = 6, of = 6, '
                    'labelled_called_empty = 1, labelled = 100, file = "e.json" }\n', encoding="utf-8")
    layout = sample_setup["data_root"] / "layout" / "docB" / "p1.json"       # a line with no owner text and no flag,
    data = json.loads(layout.read_text(encoding="utf-8"))                     # on a blank part of the page
    data["lines"]["l02"] = [305, 200, 395, 330]
    layout.write_text(json.dumps(data), encoding="utf-8")
    ts = _build(sample_setup, home)
    assert ts.plan["exclusions"]["empty picture (adopted check)"] == 1          # the unlabelled blank crop goes
    assert "docB/p1/l02" not in _labels(ts)
    assert "docA/p1/l01" in _labels(ts)                                       # the owner's text beats the check
    disagree = ts.plan["picture_check_disagreements"]
    assert {"label": "docA/p1/l01", "state": "needs a check",
            "reason": "the owner typed text, the check calls the picture empty"} in disagree["lines"]
    blank = {x["label"] for x in _catalogue(sample_setup, home).lines.values() if x.get("empty_candidate")}
    in_set = {r["label"] for r in ts.rows + ts.validation}
    assert disagree["count"] == len(disagree["lines"]) == len(blank & in_set)   # every owner line the check calls empty


# --- The handwriting check: bars, mixed lines, the log ----------------------------------------------------------------

RANDOM = {**{f"h{i}": "handwritten" for i in range(27)}, **{f"m{i}": "mixed" for i in range(9)},
          **{f"n{i}": "not handwritten" for i in range(54)}}
CHOSEN = {**{f"c{i}": "handwritten" for i in range(10)}, **{f"d{i}": "not handwritten" for i in range(20)}}


def _verdicts(hand_kept, others_admitted, mixed_kept=9):
    """Made-up verdicts: True = the check keeps the line as handwriting."""
    out = {f"h{i}": i < hand_kept for i in range(27)}
    out.update({f"m{i}": i < mixed_kept for i in range(9)})
    out.update({f"n{i}": i < others_admitted for i in range(54)})
    out.update({f"c{i}": True for i in range(10)})
    out.update({f"d{i}": i < 15 for i in range(20)})                       # the chosen 30: reported beside
    return out


def _evaluate(sample_setup, verdicts, mixed_rule="keep", name="cand", threshold=0.5):
    """The rule for mixed lines comes from the records (owner 2026-11-30: "let's keep"); None leaves it out."""
    from ghtr import handwriting

    rules = sample_setup["records_root"] / "handwriting.toml"
    if mixed_rule is None:
        rules.unlink(missing_ok=True)
    else:
        rules.write_text(f'mixed = "{mixed_rule}"\nsource = "decision:D0001"\n', encoding="utf-8")
    return handwriting.evaluate(_cfg(sample_setup), {"name": name, "threshold": threshold}, verdicts,
                                {"random": RANDOM, "chosen": CHOSEN})


def test_handwriting_check_bars(sample_setup):
    """document-tags: Handwriting versus print is checked, and adopted only with its bars"""
    low = _evaluate(sample_setup, _verdicts(23, 2))                        # 23 / 27 + 9 mixed kept = 32 / 36 = 89 %
    assert low["meets_bars"] is False
    near = _evaluate(sample_setup, _verdicts(25, 6))                       # 34 / 36 kept, 6 / 54 = 11 % admitted
    assert near["meets_bars"] is False
    good = _evaluate(sample_setup, _verdicts(25, 5))                       # 34 / 36 = 94 %, 5 / 54 = 9 %
    assert good["meets_bars"] is True and good["adopt"] == "only by the owner's decision record citing this file"
    kept = good["random"]["kept"]
    assert (kept["n"], kept["kept"]) == (36, 34) and kept["interval"][0] < 0.9 < kept["interval"][1]
    assert any("met by the point rate only" in w for w in good["words"])  # the interval's low end is under the bar
    assert good["chosen"]["handwritten"] == {"n": 10, "kept": 10}           # reported beside, never pooled
    assert good["random"]["mixed"] == {"n": 9, "kept": 9, "not kept": 0}


def test_mixed_rule_must_be_decided(sample_setup):
    """document-tags: Handwriting versus print is checked, and adopted only with its bars"""
    from ghtr import handwriting

    with pytest.raises(handwriting.HandwritingError, match=r"the rule for mixed lines is undecided"):
        _evaluate(sample_setup, _verdicts(25, 5), mixed_rule=None)
    out = _evaluate(sample_setup, _verdicts(25, 5), mixed_rule="keep out")  # made-up: mixed counted with the others
    assert out["random"]["admitted"] == {"n": 63, "admitted": 14, "rate": round(14 / 63, 6),
                                         "interval": out["random"]["admitted"]["interval"]}
    assert out["meets_bars"] is False


def test_every_evaluation_is_logged(sample_setup):
    """document-tags: Handwriting versus print is checked, and adopted only with its bars"""
    first = _evaluate(sample_setup, _verdicts(25, 5), threshold=0.5)
    second = _evaluate(sample_setup, _verdicts(25, 5), threshold=0.6)       # a changed threshold: a new candidate
    assert (first["evaluations_so_far"], second["evaluations_so_far"]) == (1, 2)
    assert second["candidate"] == "cand@0.6" and first["candidate"] == "cand@0.5"
    log = sample_setup["records_root"] / "handwriting_evaluations.jsonl"
    rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()]
    assert [r["candidate"] for r in rows] == ["cand@0.5", "cand@0.6"]      # the earlier result stays on record


# --- Lines that pass return as candidates -----------------------------------------------------------------------------

def test_returned_lines_counted(sample_setup, home):
    """document-tags: Lines that pass return as candidates"""
    (sample_setup["records_root"] / "returned_lines.toml").write_text(
        '[lines."docA/p1/l01"]\ncheck = "cand@0.5"\nsource = "decision:D0001"\n', encoding="utf-8")
    ts = _build(sample_setup, home)
    assert ts.plan["returned"] == {"rows": 1, "label_sources": {"owner": 1}, "check": ["cand@0.5"]}


# --- The empty-picture evaluation has two sides; the evaluation log only grows ----------------------------------------

@pytest.mark.parametrize("evaluation, message", [
    ('{ found = 6, of = 6, file = "e.json" }', r"the empty-picture evaluation must say how many of the owner-labelled "
                                               r"crops it calls empty"),
    ('{ found = 6, of = 6, labelled_called_empty = 40, labelled = 100, file = "e.json" }',
     r"the empty-picture check calls 40\.0 % of the owner-labelled crops empty; the bar is at most 2 %"),
])
def test_empty_adoption_needs_both_sides(sample_setup, home, evaluation, message):
    """document-tags: Empty pictures are found"""
    from ghtr import trainset

    (sample_setup["records_root"] / "empty_pictures.toml").write_text(
        f'adopted = true\nsource = "decision:D0001"\nevaluation = {evaluation}\n', encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match=message):
        _build(sample_setup, home)


def test_evaluation_log_only_grows(sample_setup):
    """document-tags: Handwriting versus print is checked, and adopted only with its bars"""
    from ghtr import handwriting

    _evaluate(sample_setup, _verdicts(25, 5), threshold=0.5)
    _evaluate(sample_setup, _verdicts(25, 5), threshold=0.6)
    log = sample_setup["records_root"] / "handwriting_evaluations.jsonl"
    log.write_text(log.read_text(encoding="utf-8").replace("cand@0.5", "cand@0.4", 1), encoding="utf-8")
    with pytest.raises(handwriting.HandwritingError, match=r"handwriting_evaluations\.jsonl: earlier rows changed"):
        _evaluate(sample_setup, _verdicts(25, 5), threshold=0.7)
