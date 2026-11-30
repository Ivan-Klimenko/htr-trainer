"""cuts-and-views: The cutter is applied, not trained here; One outline per line, two pictures.
rehearsal: Sample data is synthetic or hand-written.

A page cut more than once (several cut roots) gets one layout: the output of the root the rows of the last approved set
and of the current test name for it. Two named roots for one page are a conflict listed for the page, never a silent
pick; other roots' outputs are listed as another cut of the page, not used. A layout's line kinds are kept: a kind
removes nothing without a decided rule; a kind without one keeps its lines, flagged. A picture record names the decoder
that read its page (format, Pillow, libjpeg for JPEG) and the PNG encoder that wrote it; crop bytes are promised per
machine. The packaged sample is the same picture on both machines (pixels), the same file only where the encoder is the
same.
"""
import json

import pytest


PAGE_V1 = {"format": "page_v1", "key": "x__p01", "size": [400, 300], "sheets": [], "objects": [],
           "lines": [{"id": "l1", "kind": "handwritten", "extent": [[10, 10], [390, 12], [389, 40], [9, 38]]},
                     {"id": "l2", "kind": "stamp", "extent": [[10, 50], [390, 50], [390, 80], [10, 80]]}]}


def _outputs(tmp_path):
    out = {}
    for root in ("rp", "rr2"):
        path = tmp_path / root / "x__p01.json"
        path.parent.mkdir()
        path.write_text(json.dumps(PAGE_V1), encoding="utf-8")
        out[root] = path
    return out


def test_one_layout_per_page_from_the_root_the_rows_name(tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr import layouts

    outputs = _outputs(tmp_path)
    cutters = {"rp": "obb chain s1", "rr2": "obb chain s1, random re-cut 2"}
    got = layouts.layout_for_page("docA/p1.jpg", {"rp"}, outputs, cutters)
    assert got["conflict"] is None and got["layout"]["source"]["file"] == str(outputs["rp"])
    assert got["layout"]["cutter"] == "obb chain s1"
    assert got["not_used"] == [{"root": "rr2", "file": str(outputs["rr2"]), "why": "another cut of this page, not used"}]
    two = layouts.layout_for_page("docA/p1.jpg", {"rp", "rr2"}, outputs, cutters)
    assert two["layout"] is None and two["conflict"] == "docA/p1.jpg: the rows name two cut roots for one page (rp, rr2)"
    none = layouts.layout_for_page("docA/p1.jpg", {"rp"}, {"rr2": outputs["rr2"]}, cutters)
    assert none["layout"] is None and none["conflict"] == "docA/p1.jpg: the named root rp has no output for this page"


def test_every_stem_prefix_has_a_root(tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    from ghtr import layouts

    roots = {"rp": "cut root a", "tD": "cut root b"}
    assert layouts.root_of_stem("rp__103__p02__l6", roots) == ("rp", "103__p02", "l6")
    with pytest.raises(layouts.LayoutError, match=r"kw1__9__f0p001__l3: the stem prefix kw1 has no cut root"):
        layouts.root_of_stem("kw1__9__f0p001__l3", roots)


def test_a_kind_without_a_decided_rule_keeps_its_lines_flagged(sample_setup, tmp_path):
    """cuts-and-views: The cutter is applied, not trained here"""
    from datetime import datetime, timedelta, timezone

    from conftest import stamp_for, sync_exports
    from ghtr import catalogue, layouts
    from ghtr.config import load

    path = sample_setup["data_root"] / "layout" / "docA" / "p1.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["kinds"] = {name: ("stamp" if name == "l02" else "handwritten") for name in data["lines"]}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert layouts.kind_rule("handwritten")["action"] == "keep"
    assert layouts.kind_rule("stamp") == {"action": "keep, flagged", "why": "no decided rule for the kind stamp"}
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    line = next(x for x in cat.lines.values() if x["label"] == "docA/p1/l02")
    assert (line["kind"], line["kind_rule"]) == ("stamp", "keep, flagged: no decided rule for the kind stamp")


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_a_picture_record_names_its_decoder_and_encoder(fmt):
    """cuts-and-views: One outline per line, two pictures"""
    import io

    import PIL
    from PIL import Image, features

    from ghtr import pictures

    out = io.BytesIO()
    Image.new("RGB", (120, 60), (210, 210, 210)).save(out, format=fmt)
    made = pictures.make(out.getvalue(), [10, 10, 100, 40], None)
    want = {"format": fmt, "pillow": PIL.__version__, "png_zlib": features.version("zlib")}
    if fmt == "JPEG":
        want["libjpeg"] = features.version("libjpeg_turbo")
    assert made["decoder"] == want
    assert pictures.summary(made)["decoder"] == want


def test_pages_register_command(sample_setup, tmp_path, capsys):
    """catalogue: One record per physical line"""
    from PIL import Image

    from ghtr.cli import main

    picture = tmp_path / "lying" / "x__p01.jpg"
    picture.parent.mkdir()
    Image.new("RGB", (40, 20), (200, 200, 200)).save(picture, format="JPEG")
    listing = tmp_path / "pages.jsonl"
    listing.write_text(json.dumps({"doc": "docZ", "name": "docZ/p1.jpg", "path": str(picture)}) + "\n", encoding="utf-8")
    assert main(["pages", "register", str(listing), "--config", str(sample_setup["config"])]) == 0
    assert "pages register: 1 page (1 JPEG), manifest written" in capsys.readouterr().out


def test_the_sample_is_the_same_picture_on_every_machine():
    """rehearsal: Sample data is synthetic or hand-written

    Pixels are compared everywhere; bytes only where the record's PNG encoder (Pillow's zlib) is this machine's."""
    from PIL import features

    from test_fixtures import FIXTURES, pictures, record_of

    for p in pictures(FIXTURES / "data"):
        record = json.loads(record_of(p).read_text(encoding="utf-8"))
        assert set(record["encoder"]) == {"pillow", "png_zlib"}, p.name
    from ghtr.render import same_picture

    for p in pictures(FIXTURES / "data"):
        record = json.loads(record_of(p).read_text(encoding="utf-8"))
        assert same_picture(record, p.read_bytes()) == ("bytes" if record["encoder"]["png_zlib"] ==
                                                        features.version("zlib") else "pixels"), p.name


derive_c2 = pytest.mark.xfail(strict=True, reason="tests-first: ghtr layouts derive (0.2.2)")


@derive_c2
def test_layouts_derive_command(sample_setup, tmp_path, capsys):
    """cuts-and-views: The cutter is applied, not trained here

    One listing row per page: its name, the roots the rows name, the outputs each root holds and the cutter version of
    each root. A page with one named root gets its layout file; a conflict writes no layout and is listed; outputs not
    used are listed; nothing is written over an existing layout."""
    from ghtr.cli import main

    outputs = _outputs(tmp_path)
    cutters = {"rp": "obb chain s1", "rr2": "obb chain s1, random re-cut 2"}
    rows = [{"name": "docZ/p1.jpg", "named": ["rp"], "outputs": {k: str(v) for k, v in outputs.items()}, "cutters": cutters},
            {"name": "docZ/p2.jpg", "named": ["rp", "rr2"], "outputs": {k: str(v) for k, v in outputs.items()},
             "cutters": cutters}]
    listing = tmp_path / "layouts.jsonl"
    listing.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    assert main(["layouts", "derive", str(listing), "--report", str(tmp_path / "report"),
                 "--config", str(sample_setup["config"])]) == 0
    out = capsys.readouterr().out
    assert "layouts derive: 1 written, 1 conflict, 1 other cut not used" in out
    written = json.loads((sample_setup["data_root"] / "layout" / "docZ" / "p1.json").read_text(encoding="utf-8"))
    assert written["cutter"] == "obb chain s1" and set(written["lines"]) == {"l1", "l2"}
    assert not (sample_setup["data_root"] / "layout" / "docZ" / "p2.json").exists()
    conflicts = [json.loads(x) for x in (tmp_path / "report" / "conflicts.jsonl").read_text().splitlines()]
    assert conflicts == [{"page": "docZ/p2.jpg", "conflict": "docZ/p2.jpg: the rows name two cut roots for one page (rp, rr2)"}]
    assert main(["layouts", "derive", str(listing), "--report", str(tmp_path / "report2"),
                 "--config", str(sample_setup["config"])]) == 1
    assert "docZ/p1.json exists; a layout is written once" in capsys.readouterr().out
