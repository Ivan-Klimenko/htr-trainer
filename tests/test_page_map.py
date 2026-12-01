"""catalogue: Every piece of owner work is accounted for.

The imported ledger keys line saves the old way: card/<doc>/<old page id>/<line>, the old page id being the first 16 hex
digits of the page picture's md5. The page map (a registered input: old page id -> page name, computed from the very
files the pages manifest lists) lets the catalogue attach such a save to its line. An old page id the map does not have
is owner work not placed, named, never dropped. A save on a registered page that has no layout in this build is counted
"not checkable in this build (no layout yet)", not a conflict: the build's first lines say how many.
"""
import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from conftest import stamp_for, sync_exports

NOW = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)


def _old_id(path):
    return hashlib.md5(path.read_bytes()).hexdigest()[:16]


def _setup(sample_setup, tmp_path, map_docA=True, drop_layout=None):
    """The sample with its docA page saves re-keyed by the old page id, and a page map registered."""
    from ghtr.config import load

    data = sample_setup["data_root"]
    old = _old_id(data / "pages" / "docA" / "p1.png")
    for n in (1, 2, 3, 4):
        export = data / "desk_export" / f"export_{n}.json"
        export.write_text(export.read_text(encoding="utf-8").replace("/docA/p1/", f"/docA/{old}/"), encoding="utf-8")
    (data / "page_map").mkdir()
    pages = {old: "docA/p1.png"} if map_docA else {}
    (data / "page_map" / "page_map.json").write_text(json.dumps(pages), encoding="utf-8")
    if drop_layout:
        (data / "layout" / drop_layout).unlink()
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"page_map" = ["read", "list"]\n'),
                                      encoding="utf-8")
    cfg = load(sample_setup["config"])
    home = sync_exports(data, tmp_path / "ledger", ("export_1.json", "export_2.json", "export_3.json", "export_4.json"))
    return cfg, home, old


def _build(cfg, home, tmp_path):
    from ghtr import catalogue

    return catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)


def test_saves_keyed_by_old_page_ids_reach_their_lines(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    from ghtr import catalogue
    from ghtr.config import load

    plain = sync_exports(sample_setup["data_root"], tmp_path / "plain", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    (tmp_path / "s0").mkdir()
    want = _states(catalogue.build(load(sample_setup["config"]), plain,
                                   stamp_for(plain, tmp_path / "s0", NOW - timedelta(minutes=30)), NOW))
    cfg, home, _ = _setup(sample_setup, tmp_path)
    cat = _build(cfg, home, tmp_path)
    assert _states(cat) == want
    assert not [c for c in cat.conflicts if c["kind"] == "owner work attached to no line"]


def test_an_old_page_id_the_map_does_not_have_is_named(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    cfg, home, old = _setup(sample_setup, tmp_path, map_docA=False)
    cat = _build(cfg, home, tmp_path)
    named = [x for row in cat.accounting.values() for x in row["not_applied"]]
    assert any(x["why"] == f"saved, not applied: no page for the old page id {old}" for x in named)


def test_saves_on_a_page_without_a_layout_are_counted_not_conflicts(sample_setup, tmp_path):
    """catalogue: Every piece of owner work is accounted for"""
    cfg, home, _ = _setup(sample_setup, tmp_path, drop_layout="docB/p1.json")
    cat = _build(cfg, home, tmp_path)
    assert not [c for c in cat.conflicts if str(c.get("line", "")).startswith("docB/")]
    named = [x for row in cat.accounting.values() for x in row["not_applied"]]
    assert any(x["why"] == "not checkable in this build (no layout yet)" and x["line"].startswith("docB/") for x in named)
    assert cat.record["not_checkable"] >= 1


def _strip_cuts(data, fix_for=None):
    """The sample's answers as the old ledger carried them: no cut named, the import's provenance written; the answer
    typed for an owner fix names the fix's time (old.for_cut_at). An answer without a cut and without that provenance
    stays refused by the routing."""
    for n in (1, 2, 3, 4):
        path = data / "desk_export" / f"export_{n}.json"
        export = json.loads(path.read_text(encoding="utf-8"))
        for row in (r for name, rows in export["collections"].items() if name.startswith("answers") for r in rows):
            row["fields"].pop("cut", None)
            row["fields"]["imported_from"] = "old ledger seq 1"
            if fix_for and row["key"] == fix_for[0]:
                row["fields"]["old"] = {"for_cut_at": fix_for[1]}
        path.write_text(json.dumps(export, ensure_ascii=False, indent=1), encoding="utf-8")


def _folder(path):
    path.mkdir(exist_ok=True)
    return path


def _states(cat):
    return {x["label"]: (x["text"], x.get("starting_text"), x.get("state")) for x in cat.lines.values()}


def test_answers_without_a_cut_take_the_cut_the_old_catalogue_held(sample_setup, tmp_path):
    """catalogue: A text belongs to the cut it was checked on

    An imported answer names no cut: it belongs to the line's layout cut, or to the owner's fix saved before it, or with
    old.for_cut_at to the owner's fix saved at that time. Built that way, every line's texts and state are those of the
    same ledger with the cuts saved."""
    import shutil

    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    data = sample_setup["data_root"]
    home = sync_exports(data, tmp_path / "ledger", ("export_1.json", "export_2.json", "export_3.json", "export_4.json"))
    want = _states(catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW))
    _strip_cuts(data, fix_for=("read/docA/p1/l05", "2026-01-07T09:04:00Z"))
    shutil.rmtree(tmp_path / "ledger2", ignore_errors=True)
    home2 = sync_exports(data, tmp_path / "ledger2", ("export_1.json", "export_2.json", "export_3.json", "export_4.json"))
    built = catalogue.build(cfg, home2, stamp_for(home2, _folder(tmp_path / "s2"), NOW - timedelta(minutes=30)), NOW,
                            previous=None)
    assert _states(built) == want
    counts = built.record["owner_texts"]
    assert set(counts) == {"current", "on an owner fix", "needs a check", "not placed", "not checkable"}
    assert counts["not placed"] == 0


def test_page_relative_corners_are_scaled_to_the_page(sample_setup, tmp_path):
    """cuts-and-views: The owner's cut fix wins everywhere, and fails loudly"""
    from PIL import Image

    from ghtr import catalogue
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    data = sample_setup["data_root"]
    home = sync_exports(data, tmp_path / "ledger", ("export_1.json", "export_2.json", "export_3.json", "export_4.json"))
    want = _states(catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW))
    w, h = Image.open(data / "pages" / "docA" / "p1.png").size
    path = data / "desk_export" / "export_3.json"
    export = json.loads(path.read_text(encoding="utf-8"))
    for row in export["collections"]["cuts"]:
        if row["key"] == "cutfix/docA/p1/l05":
            x0, y0, x1, y1 = row["fields"].pop("box")
            row["fields"]["corners"] = [[x0 / w, y0 / h], [x1 / w, y0 / h], [x1 / w, y1 / h], [x0 / w, y1 / h]]
            row["fields"]["unit"] = "corners in page-relative units of the old desk"      # written by the import
    path.write_text(json.dumps(export, ensure_ascii=False, indent=1), encoding="utf-8")
    home2 = sync_exports(data, tmp_path / "ledger2", ("export_1.json", "export_2.json", "export_3.json", "export_4.json"))
    built = catalogue.build(cfg, home2, stamp_for(home2, _folder(tmp_path / "s2"), NOW - timedelta(minutes=30)), NOW)
    assert _states(built) == want
    line = next(x for x in built.lines.values() if x["label"] == "docA/p1/l05")
    assert line["cuts"][-1]["note"] == "corners scaled from the old desk's page-relative units"


def test_pages_holding_unplaced_owner_text_are_held_out_of_training(sample_setup, tmp_path):
    """labels: Order of truth for a training label

    The owner's text is never overwritten by a model label: a page that carries an owner text still waiting for the page map gives no training line tonight: each of its lines
    is out under one counted reason, listed by page."""
    from ghtr import cards, catalogue, trainset
    from ghtr.config import load

    data = sample_setup["data_root"]
    (data / "waiting_owner_pages").mkdir()
    (data / "waiting_owner_pages" / "pages.json").write_text(json.dumps({"docA/p1.png": 2}), encoding="utf-8")
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"waiting_owner_pages" = ["read", "list"]\n'),
                                      encoding="utf-8")
    cfg = load(sample_setup["config"])
    home = sync_exports(data, tmp_path / "ledger", ("export_1.json", "export_2.json", "export_3.json", "export_4.json"))
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    card = cards.load(cfg, "C0001")
    ts = trainset.build(cfg, cat, card.trainset, card.trainset_params(), NOW)
    held = [x for x in cat.lines.values() if x["page_names"][0] == "docA/p1.png" and x["role"] == "training"]
    assert ts.plan["exclusions"]["page holds owner text not yet placed"] == len(held) > 0
    assert not any(r["label"].startswith("docA/p1/") for r in ts.rows)



@pytest.mark.xfail(strict=True, reason="tests-first: owner fixes reaching past the page (0.2.13)")
def test_the_import_states_the_old_desks_unit_and_refuses_corners_outside_it(sample_setup, tmp_path):
    """cuts-and-views: The owner's cut fix wins everywhere, and fails loudly

    The import knows its cut fixes come from the old desk: it writes their unit on each save, and a corner outside 0-1
    stops it, named; a fix in pixels from the new desk is never converted by its magnitudes."""
    from ghtr import importing

    rows = [{"seq": 1, "kind": "cutfix", "key": "cutfix:cf1__d1__d1__p01__l02", "at": "2026-01-05T09:04:00Z",
             "payload": {"corners": [[0.1, 0.2], [0.9, 0.2], [0.9, 0.3], [0.1, 0.3]]}}]
    fields = importing.cut_fix_fields(rows[0])
    assert fields["unit"] == "corners in page-relative units of the old desk"
    bad = {**rows[0], "payload": {"corners": [[10, 20], [90, 20], [90, 30], [10, 30]]}}
    with pytest.raises(importing.ImportStopped, match=r"^seq 1: a cut fix of the old desk with a corner more than 0\.25 "
                                                      r"of the page outside it"):
        importing.cut_fix_fields(bad)



edge_fix = pytest.mark.xfail(strict=True, reason="tests-first: owner fixes reaching past the page (0.2.13)")


@edge_fix
def test_an_owner_fix_a_little_past_the_page_is_kept(sample_setup, tmp_path):
    """cuts-and-views: The owner's cut fix wins everywhere, and fails loudly

    The old desk let the owner drag a handle past the page (10 of 257 imported fixes, at most 0.028 of the page): such
    a fix is kept like a layout frame past the page (the picture repeats the edge, how far is recorded); only a corner
    more than 0.25 of the page outside stops, named. 0.25 is a named value nobody decided; the evidence: the 257 imported
    fixes reach at most 0.028 of the page past it (10 saves; 2 past 0.01), far from 0.25."""
    from ghtr import importing, texts
    from ghtr.stops import BuildStopped

    a_little = [[0.1, -0.02], [0.9, -0.02], [0.9, 0.1], [0.1, 0.1]]
    assert importing.cut_fix_fields({"seq": 1, "payload": {"corners": a_little}})["unit"].startswith("corners in")
    line = {"label": "docA/p1/l01"}
    save = {"n": 7, "fields": {"corners": a_little, "unit": "corners in page-relative units of the old desk"}}
    outline, note = texts.fix_outline(save, line, lambda _: (600, 400))
    assert outline[0] == [60.0, -8.0] and note == "corners scaled from the old desk's page-relative units"
    broken = {"n": 8, "fields": {**save["fields"], "corners": [[0.1, -0.3], [0.9, -0.3], [0.9, 0.1], [0.1, 0.1]]}}
    with pytest.raises(BuildStopped, match=r"^docA/p1/l01: ledger 8: a cut fix in the old desk's units with a corner "
                                           r"more than 0\.25 of the page outside it"):
        texts.fix_outline(broken, line, lambda _: (600, 400))



@edge_fix
def test_the_build_checks_every_input_before_any_picture(sample_setup, tmp_path, monkeypatch):
    """catalogue: Every piece of owner work is accounted for

    A refused input is found in a first pass over every line, before any picture is made, and the stop lists every
    refusal, not the first one (catalogue-2 found its one bad fix after 70 minutes of pictures)."""
    from ghtr import catalogue, lines_registry
    from ghtr.config import load
    from ghtr.stops import BuildStopped

    made = []
    real = lines_registry.line_pictures
    monkeypatch.setattr(lines_registry, "line_pictures", lambda *a: made.append(1) or real(*a))
    path = sample_setup["data_root"] / "desk_export" / "export_4.json"
    export = json.loads(path.read_text(encoding="utf-8"))
    broken = [[0.1, -0.3], [0.9, -0.3], [0.9, 0.1], [0.1, 0.1]]
    for key in ("cutfix/docA/p1/l03", "cutfix/docV/p1/l02"):                # docV/p1/l02: the last line of the last page
        export["collections"].setdefault("cuts", []).append(
            {"key": key, "at": "2026-01-08T10:00:00Z",
             "fields": {"corners": broken, "unit": "corners in page-relative units of the old desk"}})
    path.write_text(json.dumps(export, ensure_ascii=False, indent=1), encoding="utf-8")
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    with pytest.raises(BuildStopped, match=r"^2 inputs refused before any picture: ") as stopped:
        catalogue.build(cfg, home, stamp_for(home, tmp_path, NOW - timedelta(minutes=30)), NOW)
    assert "docA/p1/l03" in str(stopped.value) and "docV/p1/l02" in str(stopped.value)
    assert made == []
