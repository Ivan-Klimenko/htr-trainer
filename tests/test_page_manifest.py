"""catalogue: One record per physical line. cuts-and-views: The cutter is applied, not trained here; Old-cutter
pictures are refused, with one exception.

Real pages stay where they lie: the pages input is one registered manifest, not a folder of copies or links. Each entry
names the document, the page name, the absolute path of the picture, its size, modification time and sha256. The
catalogue takes its pages only from the manifest. It refuses a file changed since it was hashed, and two entries holding
the same picture under different names unless one is listed as an exact copy of the other. The page reader reads the
bytes at the listed path and refuses bytes whose sha256 is not the listed one.

Layouts for real pages are derived from the cutter's own page outputs (format page_v1: each line an id, a kind and its
extent, four corners). Each layout names the cutter version that made the outlines and the source file with its sha256.
The owner's cut fixes are not baked in; they come from the ledger.
"""
import hashlib
import json
import os

import pytest


def _picture(path, colour):
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (40, 20), colour).save(path, format="JPEG")
    return path


def _entries(tmp_path):
    lying = tmp_path / "elsewhere"
    a = _picture(lying / "a" / "x__p01.jpg", (200, 200, 200))
    b = _picture(lying / "b" / "y__p01.jpg", (100, 100, 100))
    return [{"doc": "docA", "name": "docA/p1.jpg", "path": str(a)}, {"doc": "docB", "name": "docB/p1.jpg", "path": str(b)}]


def test_pages_come_from_their_manifest(sample_setup, tmp_path):
    """catalogue: One record per physical line"""
    from ghtr import pages_layout
    from ghtr.config import load
    from ghtr.split import Split
    from ghtr.stops import BuildStopped

    cfg = load(sample_setup["config"])
    entries = _entries(tmp_path)
    manifest = pages_layout.register_pages(cfg, entries)
    assert [r["name"] for r in manifest] == ["docA/p1.jpg", "docB/p1.jpg"]
    assert all({"path", "bytes", "mtime_ns", "sha256"} <= set(r) for r in manifest)
    pages = pages_layout.read_pages(cfg, Split({}))
    assert sorted(n for p in pages.values() for n in p["names"]) == ["docA/p1.jpg", "docB/p1.jpg"]
    page_bytes = pages_layout.page_reader(cfg)
    line = {"page": next(h for h, p in pages.items() if p["doc"] == "docA"), "page_names": ["docA/p1.jpg"]}
    assert page_bytes(line) == open(entries[0]["path"], "rb").read()

    os.utime(entries[1]["path"], ns=(1, 1))
    with pytest.raises(BuildStopped, match=r"docB/p1\.jpg: changed since it was hashed"):
        pages_layout.read_pages(cfg, Split({}))


def test_a_picture_under_two_names_needs_its_copy_listed(sample_setup, tmp_path):
    """catalogue: One record per physical line"""
    from ghtr import pages_layout
    from ghtr.config import load
    from ghtr.split import Split
    from ghtr.stops import BuildStopped

    cfg = load(sample_setup["config"])
    entries = _entries(tmp_path)
    twin = tmp_path / "elsewhere" / "a" / "x__p01_again.jpg"
    twin.write_bytes(open(entries[0]["path"], "rb").read())
    with pytest.raises(BuildStopped, match=r"docA/p1\.jpg and docA/p1_copy\.jpg hold the same picture"):
        pages_layout.register_pages(cfg, entries + [{"doc": "docA", "name": "docA/p1_copy.jpg", "path": str(twin)}])
    pages_layout.register_pages(cfg, entries + [{"doc": "docA", "name": "docA/p1_copy.jpg", "path": str(twin),
                                                 "copy_of": "docA/p1.jpg"}])
    pages = pages_layout.read_pages(cfg, Split({}))
    assert sorted(len(p["names"]) for p in pages.values()) == [1, 2]


def test_the_page_reader_refuses_bytes_that_changed_in_place(sample_setup, tmp_path):
    """catalogue: One record per physical line"""
    from ghtr import pages_layout
    from ghtr.config import load
    from ghtr.split import Split
    from ghtr.stops import BuildStopped

    cfg = load(sample_setup["config"])
    entries = _entries(tmp_path)
    pages_layout.register_pages(cfg, entries)
    pages = pages_layout.read_pages(cfg, Split({}))
    path = entries[0]["path"]
    stat = os.stat(path)
    data = bytearray(open(path, "rb").read())
    data[-3] ^= 0xFF                                         # same size, same time, other bytes
    open(path, "wb").write(bytes(data))
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
    line = {"page": next(h for h, p in pages.items() if p["doc"] == "docA"), "page_names": ["docA/p1.jpg"]}
    with pytest.raises(BuildStopped, match=r"docA/p1\.jpg: its bytes are not the hashed picture"):
        pages_layout.page_reader(cfg)(line)


PAGE_V1 = {"format": "page_v1", "key": "x__p01", "size": [400, 300], "sheets": [], "objects": [],
           "lines": [{"id": "l1", "kind": "handwritten", "extent": [[10, 10], [390, 12], [389, 40], [9, 38]],
                      "baseline": [[10, 30], [390, 32]], "body": 20.0},
                     {"id": "l2", "kind": "printed", "extent": [[10, 50], [390, 50], [390, 80], [10, 80]],
                      "baseline": [[10, 70], [390, 70]], "body": 18.0}]}


def test_a_layout_is_derived_from_the_cutters_page_output(tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr import layouts

    source = tmp_path / "x__p01.json"
    source.write_text(json.dumps(PAGE_V1), encoding="utf-8")
    layout = layouts.from_page_output(source, cutter="obb chain s1")
    assert layout["cutter"] == "obb chain s1"
    assert layout["source"] == {"file": str(source), "sha256": hashlib.sha256(source.read_bytes()).hexdigest()}
    assert layout["lines"] == {"l1": [[10, 10], [390, 12], [389, 40], [9, 38]],
                               "l2": [[10, 50], [390, 50], [390, 80], [10, 80]]}
    assert layout["kinds"] == {"l1": "handwritten", "l2": "printed"}


def test_a_layout_refuses_an_old_cutter_source(tmp_path):
    """cuts-and-views: Old-cutter pictures are refused, with one exception"""
    from ghtr import layouts

    source = tmp_path / "x__p01.json"
    source.write_text(json.dumps({**PAGE_V1, "format": "old_boxes"}), encoding="utf-8")
    with pytest.raises(layouts.LayoutError, match=r"x__p01\.json: not a cutter page output \(format old_boxes\)"):
        layouts.from_page_output(source, cutter="obb chain s1")


def test_pages_are_added_never_changed(sample_setup, tmp_path):
    """catalogue: One record per physical line

    A later registration adds pages to the manifest: a name already listed is refused (a listed page is never changed),
    and a new page holding the picture of a listed one must say so (copy_of)."""
    from ghtr import pages_layout
    from ghtr.config import load
    from ghtr.split import Split
    from ghtr.stops import BuildStopped

    cfg = load(sample_setup["config"])
    entries = _entries(tmp_path)
    pages_layout.register_pages(cfg, entries[:1])
    added = pages_layout.register_pages(cfg, entries[1:], add=True)
    assert [r["name"] for r in added] == ["docB/p1.jpg"]
    assert sorted(n for p in pages_layout.read_pages(cfg, Split({})).values() for n in p["names"]) == \
        ["docA/p1.jpg", "docB/p1.jpg"]
    with pytest.raises(BuildStopped, match=r"docA/p1\.jpg is already in the pages manifest"):
        pages_layout.register_pages(cfg, entries[:1], add=True)
    twin = tmp_path / "twin.jpg"
    twin.write_bytes(open(entries[0]["path"], "rb").read())
    with pytest.raises(BuildStopped, match=r"docA/p1\.jpg and docC/p1\.jpg hold the same picture"):
        pages_layout.register_pages(cfg, [{"doc": "docC", "name": "docC/p1.jpg", "path": str(twin)}], add=True)


def test_with_real_pages_a_document_missing_from_the_split_is_listed_with_its_lines(sample_setup, tmp_path):
    """catalogue: The split is a records file changed only by decisions

    With pages from a manifest (real data), every document with a page, a layout or a ledger save is to appear in the
    split by name with a source; one that does not is refused, never trained by default, and listed by name with its
    line count while the build goes on (the owner 2026-12-01; the sample's folder of pages keeps "a document not listed
    is training"). A document absent from the split that has only machine labels is listed the same way."""
    import shutil
    from datetime import datetime, timedelta, timezone

    from conftest import stamp_for, sync_exports
    from ghtr import catalogue, pages_layout
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    pages = sample_setup["data_root"] / "pages"
    lying = tmp_path / "lying"
    shutil.copytree(pages, lying)
    for p in pages.rglob("*.png"):
        p.unlink()
    entries = [{"doc": p.parent.name, "name": p.relative_to(lying).as_posix(), "path": str(p)}
               for p in sorted(lying.rglob("*.png")) if p.name != "p1_copy.png"]
    pages_layout.register_pages(cfg, entries)
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + '\n[documents.docA]\nrole = "training"\nsource = "decision:D0001"\n',
                     encoding="utf-8")
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    # docB has pages: it stops the build; docC has no page, no layout and no machine label, only a script-card save
    # in the sample's ledger (export_2): listed "not placed: no role, no page", never a stop (htr-e8, 2026-12-01)
    # corrected 2026-12-02: the owner: "yes, but it should't be hidden - we should see it in our 'Left out, and why' section on the card"; before: the build stopped: "1 document is in the data and not in the split: docB"
    built = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    assert built.record["unlisted_documents"] == [{"doc": "docB", "lines": 1}]





def test_a_document_named_only_by_ledger_saves_is_listed_and_with_a_page_listed_as_not_in_the_split(sample_setup,
                                                                                                    tmp_path):
    """catalogue: The split is a records file changed only by decisions

    A document named only by ledger saves (no page in the manifest, no layout, no machine label) cannot give a line: it
    is listed in the build's first lines as "not placed: no role, no page" with its saves and owner texts counted, and
    does not stop the build. Once a page is registered for it, the next build lists it as not in the split, with its
    line count, until it has a role."""
    import shutil
    from datetime import datetime, timedelta, timezone

    from PIL import Image

    from conftest import stamp_for, sync_exports
    from ghtr import catalogue, pages_layout
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    pages = sample_setup["data_root"] / "pages"
    lying = tmp_path / "lying"
    shutil.copytree(pages, lying)
    for p in pages.rglob("*.png"):
        p.unlink()
    entries = [{"doc": p.parent.name, "name": p.relative_to(lying).as_posix(), "path": str(p)}
               for p in sorted(lying.rglob("*.png")) if p.name != "p1_copy.png"]
    pages_layout.register_pages(cfg, entries)
    split = sample_setup["records_root"] / "split.toml"
    split.write_text(split.read_text(encoding="utf-8") + '\n[documents.docA]\nrole = "training"\nsource = "decision:D0001"\n'
                     '\n[documents.docB]\nrole = "training"\nsource = "decision:D0001"\n', encoding="utf-8")
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    built = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    assert built.record["not_placed_documents"] == [{"doc": "docC", "why": "not placed: no role, no page", "saves": 1,
                                                     "owner_texts": 0}]
    picture = tmp_path / "docC.png"
    Image.new("RGB", (64, 40), (240, 240, 240)).save(picture)
    pages_layout.register_pages(cfg, [{"doc": "docC", "name": "docC/p1.png", "path": str(picture)}], add=True)
    (tmp_path / "s2").mkdir()
    # corrected 2026-12-02: the owner: "yes, but it should't be hidden - we should see it in our 'Left out, and why' section on the card"; before: the build stopped: "1 document is in the data and not in the split: docC"
    built = catalogue.build(cfg, home, stamp_for(home, tmp_path / "s2", now - timedelta(minutes=30)), now)
    assert built.record["unlisted_documents"] == [{"doc": "docC", "lines": 0}]
