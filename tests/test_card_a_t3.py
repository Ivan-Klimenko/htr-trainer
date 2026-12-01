"""Card A T3 (the owner's decisions of 2026-12-01; tests first).

(6) A document named by a title is keyed by its number: records/document_aliases.toml carries the alias
([documents."<title>"] number, source; the files keep their names). The catalogue gives the title folder's lines the
number as their document, and the split's row for that number gives their role.
(8) Decision 5, its other half: on a line with a layout cut, the owner's text typed before the owner's later cut fix,
at any distance in time, is the line's current text on the fix's cut (not left on the layout cut, not a starting
text).
(9) An owner's exclusion belongs to the line and stays in force whatever happens to its cut (a cut fix, or a new
cutter whose layout no longer matches the line), until the owner lifts it.
(10) On real data (a pages manifest) a document missing from the split is refused, not trained by default, and never
hidden: the training-set build goes on, leaves its lines out under their reason and lists each such document by name
with its line count in the plan.
(owner-words) `ghtr records owner-words add NAME --text T | --file F` writes records/owner_words/NAME.txt once, the
words verbatim, through a release door; a second add of the same name is refused by name.
"""
import json
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from conftest import add_saves, cut_id, stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
TITLE = "Made_Up_Title"              # a document folder named by a title
NUMBER = "12345"                     # its (made-up) number
UNLISTED = "a document not in the split: refused, never trained by default"

T3_NUMBER = pytest.mark.xfail(strict=True, reason="tests-first: a title-named document keyed by its number "
                                                  "(card A T3, 2026-12-02)")
T3_TEXT = pytest.mark.xfail(strict=True, reason="tests-first: a text typed before the owner's later cut fix is current "
                                                "on the fix's cut (card A T3, 2026-12-02)")
T3_EXCLUDE = pytest.mark.xfail(strict=True, reason="tests-first: the owner's exclusion stays with the line whatever "
                                                   "happens to its cut (card A T3, 2026-12-02)")
T3_UNLISTED = pytest.mark.xfail(strict=True, reason="tests-first: an unlisted document refused and listed with its line "
                                                    "count (card A T3, 2026-12-02)")
T3_WORDS = pytest.mark.xfail(strict=True, reason="tests-first: the owner's words written by a command, once "
                                                 "(card A T3, 2026-12-02)")


def _decision(sample_setup, ident, words):
    (sample_setup["records_root"] / "decisions" / f"{ident}.json").write_text(json.dumps(
        {"id": ident, "date": "2026-01-08", "decision": words, "words": f"made-up words for the sample: {words}"}),
        encoding="utf-8")
    return f"decision:{ident}"


def _catalogue(sample_setup, tmp_path, saves=()):
    """saves: (collection, [(key, at, fields)]) added after the sample exports. -> (cfg, catalogue)."""
    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", EXPORTS)
    for i, (collection, rows) in enumerate(saves):
        add_saves(sample_setup["data_root"], home, collection, rows, f"extra_{i}")
    return cfg, catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


def _line(cat, label):
    [line] = [x for x in cat.lines.values() if x["label"] == label]
    return line


def _sample_text(label):
    """The sample's latest owner text for a line, read from the sample exports (no text written into this file)."""
    from conftest import SAMPLE

    found = []
    for name in EXPORTS:
        data = json.loads((SAMPLE / "desk_export" / name).read_text(encoding="utf-8"))
        found += [(r["at"], r["fields"]["text"]) for r in data["collections"].get("answers", [])
                  if r["key"] == f"read/{label}"]
    return max(found)[1]


# --- (6) a title-named document is keyed by its number ------------------------------------------------------------------

def _title_document(sample_setup):
    """A page folder named by a title: its own picture (docB's with one pixel changed) and docB's layout."""
    from PIL import Image

    data = sample_setup["data_root"]
    (data / "pages" / TITLE).mkdir()
    with Image.open(data / "pages" / "docB" / "p1.png") as opened:
        picture = opened.convert("RGB")
    picture.putpixel((1, 1), (0, 0, 0))
    picture.save(data / "pages" / TITLE / "p1.png")
    (data / "layout" / TITLE).mkdir()
    shutil.copy(data / "layout" / "docB" / "p1.json", data / "layout" / TITLE / "p1.json")


def _alias(sample_setup, source):
    (sample_setup["records_root"] / "document_aliases.toml").write_text(
        f'[documents."{TITLE}"]\nnumber = "{NUMBER}"\nsource = "{source}"\n' if source else
        f'[documents."{TITLE}"]\nnumber = "{NUMBER}"\n', encoding="utf-8")


@T3_NUMBER
def test_a_title_named_document_is_keyed_by_its_number(sample_setup, tmp_path):
    """catalogue: The split is a records file changed only by decisions

    The split names the document by its number (here as validation, so the role shows); the alias carries the
    title folder to that number. Its lines take the number as their document and the number's role; their labels and
    page names keep the folder's name (no file is renamed)."""
    _title_document(sample_setup)
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + f'\n[documents."{NUMBER}"]\nrole = "validation"\n'
                     'source = "decision:D0005"\n', encoding="utf-8")
    _alias(sample_setup, _decision(sample_setup, "D0301", "the title-named document is named by its number"))
    _, cat = _catalogue(sample_setup, tmp_path)
    lines = [x for x in cat.lines.values() if x["page_names"][0].startswith(f"{TITLE}/")]
    assert lines                                                                       # the plant holds
    assert {x["doc"] for x in lines} == {NUMBER}
    assert {x["role"] for x in lines} == {"validation"}
    assert all(x["label"].startswith(f"{TITLE}/p1/") for x in lines)


@T3_NUMBER
def test_a_document_alias_without_a_source_is_refused(sample_setup, tmp_path):
    """catalogue: The split is a records file changed only by decisions"""
    from ghtr.split import SplitError
    from ghtr.stops import BuildStopped

    _title_document(sample_setup)
    _alias(sample_setup, None)
    with pytest.raises((SplitError, BuildStopped), match=rf"{TITLE}: no source"):
        _catalogue(sample_setup, tmp_path)


# --- (8) a text typed before the owner's later cut fix is current on the fix's cut ---------------------------------------

@T3_TEXT
def test_a_text_typed_before_a_later_cut_fix_is_current_on_the_fixs_cut(sample_setup, tmp_path):
    """catalogue: The owner's own cut fix counts as a look

    docA/p1/l04 has a layout cut and the owner's text on it (2026-01-06 08:10); the owner fixes its cut two days later.
    The text is the line's current text on the fix's cut, with no starting text."""
    from ghtr.real_rows import owner_text_on

    fix = [22, 202, 620, 252]
    _, cat = _catalogue(sample_setup, tmp_path, [("cuts", [("cutfix/docA/p1/l04", "2026-01-08T09:31:00Z",
                                                            {"box": fix})])])
    line = _line(cat, "docA/p1/l04")
    assert line["current_cut"] == cut_id(fix)                                          # the plant holds
    assert line["text"] == _sample_text("docA/p1/l04")
    assert line["starting_text"] is None
    assert owner_text_on(line, line["current_cut"]) == line["text"]


# --- (9) the owner's exclusion stays with the line -------------------------------------------------------------------

@T3_EXCLUDE
def test_an_excluded_line_stays_excluded_whatever_happens_to_its_cut(sample_setup, tmp_path):
    """catalogue: Every line has one role and every test line a state with a reason

    docT/p1/l01 is excluded by the owner. After a cut fix it is still excluded; after a new cutter (applied by a
    decision) whose layout no longer matches it, it is still excluded with the owner's reason - not "needs a check" -
    and the test version leaves it out under the owner's flag."""
    from ghtr import catalogue, testset
    from ghtr.config import load
    from ghtr.texts import FLAGS

    owner = ("excluded", FLAGS["exclude"]["reason"])
    cfg, cat = _catalogue(sample_setup, tmp_path, [
        ("flags", [("testread/docT/p1/l01", "2026-01-07T09:20:00Z", {"flag": "exclude"})]),
        ("cuts", [("cutfix/docT/p1/l01", "2026-01-07T09:40:00Z", {"box": [22, 22, 620, 72]})])])
    line = _line(cat, "docT/p1/l01")
    assert (line["state"], line["reason"]) == owner                                    # after the cut fix
    catalogue.register_lines(cfg, cat)
    layout = sample_setup["data_root"] / "layout" / "docT" / "p1.json"
    layout.write_text(json.dumps({"cutter": "sample-cutter/2", "lines": {"l02": [340, 200, 620, 300]}}),
                      encoding="utf-8")
    with (sample_setup["records_root"] / "cutters.toml").open("a", encoding="utf-8") as f:
        f.write('\n[apply.docT]\ncutter = "sample-cutter/2"\nsource = "decision:D0001"\n')
    (tmp_path / "again").mkdir()
    _, second = _catalogue(sample_setup, tmp_path / "again", [
        ("flags", [("testread/docT/p1/l01", "2026-01-07T09:20:00Z", {"flag": "exclude"})]),
        ("cuts", [("cutfix/docT/p1/l01", "2026-01-07T09:40:00Z", {"box": [22, 22, 620, 72]})])])
    kept = second.lines[line["id"]]
    assert kept["unmatched"]                                                            # the plant holds
    assert (kept["state"], kept["reason"]) == owner
    version = testset.build(load(sample_setup["config"]), second, NOW, sample_setup["records_root"] / "tests")
    left = {x["label"]: x for x in version.record["left_out"]}
    assert left["docT/p1/l01"]["state"] == "excluded" and left["docT/p1/l01"]["flag"] == "exclude"


# --- (10) an unlisted document on real data: refused, listed with its line count -----------------------------------------

@T3_UNLISTED
def test_an_unlisted_document_is_left_out_and_listed_with_its_line_count(sample_setup, tmp_path):
    """catalogue: The split is a records file changed only by decisions

    Real pages (a manifest); docB has a page and a layout but no row in the split. The catalogue build goes on; the
    training set leaves docB's line out under its reason and lists docB with its line count by name."""
    from ghtr import cards, pages_layout, trainset
    from ghtr.config import load

    pages = sample_setup["data_root"] / "pages"
    lying = tmp_path / "lying"
    shutil.copytree(pages, lying)
    for p in pages.rglob("*.png"):
        p.unlink()
    cfg = load(sample_setup["config"])
    pages_layout.register_pages(cfg, [{"doc": p.parent.name, "name": p.relative_to(lying).as_posix(), "path": str(p)}
                                      for p in sorted(lying.rglob("*.png")) if p.name != "p1_copy.png"])
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + '\n[documents.docA]\nrole = "training"\n'
                     'source = "decision:D0001"\n', encoding="utf-8")
    _, cat = _catalogue(sample_setup, tmp_path)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)
    assert not any(r["doc"] == "docB" for r in ts.rows + ts.validation)
    assert ts.plan["exclusions"][UNLISTED] == 1
    assert ts.plan["unlisted_documents"] == [{"doc": "docB", "lines": 1}]
    assert any(r["doc"] == "docA" for r in ts.rows)                                   # the listed document trains


# --- the owner's words, written by a command ---------------------------------------------------------------------------

def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


@T3_WORDS
def test_owner_words_add_writes_the_words_once_verbatim(sample_setup, tmp_path, capsys):
    """config: Records that only grow have their own root

    --text and --file each write records/owner_words/<name>.txt with the words exactly as given; a second add of the
    same name is refused by name and the file is unchanged."""
    cfg = str(sample_setup["config"])
    words = sample_setup["records_root"] / "owner_words"
    text = "made-up words of the owner: yes, train the copies' pages"
    code, out = _run(capsys, "records", "owner-words", "add", "w-text", "--text", text, "--config", cfg)
    assert code == 0, out
    assert (words / "w-text.txt").read_bytes() == text.encode("utf-8")
    given = tmp_path / "relayed.txt"
    given.write_bytes("made-up words, two lines:\n  the second, indented\n".encode("utf-8"))
    code, out = _run(capsys, "records", "owner-words", "add", "w-file", "--file", str(given), "--config", cfg)
    assert code == 0, out
    assert (words / "w-file.txt").read_bytes() == given.read_bytes()
    code, out = _run(capsys, "records", "owner-words", "add", "w-text", "--text", "other words", "--config", cfg)
    assert code == 2 and "w-text: the owner's words are already recorded" in out, out
    assert (words / "w-text.txt").read_bytes() == text.encode("utf-8")


@T3_WORDS
@pytest.mark.parametrize("name, args, message", [
    ("../w", ["--text", "made-up"], "../w: not a plain name"),
    ("w-empty", ["--text", "   "], "w-empty: no words"),
])
def test_owner_words_add_refuses_a_bad_name_or_no_words(sample_setup, capsys, name, args, message):
    """config: Records that only grow have their own root"""
    code, out = _run(capsys, "records", "owner-words", "add", name, *args, "--config", str(sample_setup["config"]))
    assert code == 2 and message in out, out
    folder = sample_setup["records_root"] / "owner_words"
    assert not folder.exists() or not any(folder.iterdir())                       # nothing written


@T3_WORDS
def test_owner_words_add_is_a_release_door(sample_setup, tmp_path, monkeypatch, capsys):
    """release: No uncommitted code runs"""
    from ghtr import release
    from test_release import _dirty

    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    real = tmp_path / "real.toml"
    real.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                    encoding="utf-8")
    code, out = _run(capsys, "records", "owner-words", "add", "w1", "--text", "made-up", "--config", str(real))
    assert code == 2 and f"ghtr: an owner's words record refused: not a release install ({dirty.stamp}" in out, out
    assert not (sample_setup["records_root"] / "owner_words" / "w1.txt").exists()
