"""desk: Picture files have flat, safe names and a desk build writes all or nothing (release 35, 2026-12-11).

The first real desk build failed: real line ids are `<page sha>:<label>` for old-test lines placed without a box, the
label holds "/", and the picture name replaced only ":" (FileNotFoundError on pictures/<sha>_docR/screen_v1/l13.png);
the failed build left a half-written folder. The sample's ids are all `<page sha>:<cut id>`, so these tests rekey the
sample's catalogue to the real shape (and one long id) and build the desk from it.
"""
import copy
import hashlib
import json
import re
from pathlib import Path

import pytest

from test_desk_production import _desk, live  # noqa: F401  (the sample with a catalogue, a test and a planted model)

from ghtr.desk import NAMED_KINDS, _page_data_text

SHA = hashlib.sha256(b"a made-up page").hexdigest()
SRC = Path(__file__).resolve().parent.parent / "src" / "ghtr"


def test_picture_names_are_flat_safe_and_distinct():
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    from ghtr import names

    plain = f"{SHA}:k5fb02f80677d"
    assert names.picture_path(plain) == f"pictures/{SHA}_k5fb02f80677d.png"        # the name every earlier build gave
    real = [f"{SHA}:docR/screen_v1/l13", f"{SHA}:docR/screen_v1/l14", f"{SHA}:" + "x" * 300,
            f"{SHA}:docA/p1/l01", f"{SHA}:k5fb02f80677d/extra", f"{SHA}_k5fb02f80677d", "a:b:c"]
    got = [names.picture_path(x) for x in real]
    for name in got:
        stem = name[len("pictures/"):-len(".png")]
        assert name.startswith("pictures/") and name.endswith(".png")
        assert re.fullmatch(r"[A-Za-z0-9._-]+", stem) and len(stem) <= 130, name
    assert len(set(got + [names.picture_path(plain)])) == len(real) + 1
    assert got == [names.picture_path(x) for x in real]                               # the same every time


def _real_shaped(built):
    """The catalogue with every line id in the real shape <page sha>:<label>, the first with a long suffix."""
    out = copy.deepcopy(built)
    lines = {}
    for i, line in enumerate(sorted(out.lines.values(), key=lambda x: x["label"])):
        line["id"] = f"{line['page']}:{line['label']}" + ("/" + "long_part_" * 30 if i == 0 else "")
        lines[line["id"]] = line
    out.lines = lines
    return out


def test_the_desk_builds_from_real_shaped_ids(live, capsys, monkeypatch):
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    from ghtr import desk_production

    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h1")[0] == 0
    real = _real_shaped(live["catalogue"])
    assert any("/" in i.split(":", 1)[1] for i in real.lines)
    last = desk_production.latest_catalogue(live["cfg"])[0]
    monkeypatch.setattr(desk_production, "latest_catalogue", lambda cfg: (last, real))
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d1")
    assert code == 0, out
    folder = live["out"] / "desk" / "d1"
    pictures = sorted(p.relative_to(folder).as_posix() for p in (folder / "pictures").rglob("*"))
    assert pictures and all(p.count("/") == 1 and ":" not in p for p in pictures), pictures   # flat: no sub-folders
    text = (folder / "index.html").read_text(encoding="utf-8")
    named = set(re.findall(r'"(?:sheet|region)": ?"(pictures/[^"]+)"', text))      # release 38: sheets and regions
    assert named and named <= set(pictures), sorted(named - set(pictures))[:3]       # each card finds its picture
    code, out = _desk(live, capsys, "render", "d1")                # release 35 review: the page shows every picture
    assert code == 0, out
    assert json.loads((folder / "render.json").read_text(encoding="utf-8"))["problems"] == []
    assert (folder.stat().st_mode & 0o777) == 0o755                # the mode run_folder gives, not mkdtemp's 0700


def test_render_names_a_card_whose_picture_does_not_load(live, capsys):
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h1")[0] == 0
    assert _desk(live, capsys, "build", "--hints", "h1", "--name", "d1")[0] == 0
    folder = live["out"] / "desk" / "d1"
    cards = json.loads(_page_data_text(folder))["cards"]
    card = next(c for c in cards if c.get("picture") and c.get("kind") not in NAMED_KINDS)
    sheet = folder / card["picture"]["sheet"]                                  # release 38: its sheet
    sheet.chmod(0o644)
    sheet.write_bytes(b"planted: not a picture")       # the file is there, the picture is not
    code, out = _desk(live, capsys, "render", "d1")
    problems = json.loads((folder / "render.json").read_text(encoding="utf-8"))["problems"]
    assert f"{card['id']}: no picture" in problems, problems


def test_the_sample_ids_keep_the_names_built_training_sets_hold(live):
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    from ghtr import names

    ids = sorted(live["catalogue"].lines)
    assert ids and all(names.PLAIN_ID.fullmatch(i) for i in ids)
    assert [names.picture_path(i) for i in ids] == [f"pictures/{i.replace(':', '_')}.png" for i in ids]


def test_ids_differing_only_in_case_get_different_files_on_a_case_blind_disk():
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    from ghtr import names

    upper, lower = f"{SHA}:Kabc", f"{SHA}:kabc"
    assert names.picture_path(upper).lower() != names.picture_path(lower).lower()


def test_a_failed_desk_build_leaves_nothing_under_its_name(live, capsys, monkeypatch):
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    from ghtr import desk

    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h1")[0] == 0
    written = desk.write

    def half_written(folder, built):
        (Path(folder) / "pictures").mkdir(parents=True, exist_ok=True)
        (Path(folder) / "pictures" / "one.png").write_bytes(b"made up")
        raise OSError("planted: the disk filled up halfway")

    monkeypatch.setattr(desk, "write", half_written)
    before = sorted(p.name for p in (live["out"] / "desk").iterdir()) if (live["out"] / "desk").is_dir() else []
    with pytest.raises(OSError, match="planted"):
        _desk(live, capsys, "build", "--hints", "h1", "--name", "d1")
    after = sorted(p.name for p in (live["out"] / "desk").iterdir()) if (live["out"] / "desk").is_dir() else []
    assert after == before                                  # no folder under the name, no hidden one left either
    monkeypatch.setattr(desk, "write", written)
    assert _desk(live, capsys, "build", "--hints", "h1", "--name", "d1")[0] == 0        # the name is still free


def test_no_builder_names_a_picture_from_an_id_by_hand():
    """desk: Picture files have flat, safe names and a desk build writes all or nothing"""
    found = []
    for path in sorted(SRC.glob("*.py")):
        if path.name in ("names.py", "testset.py"):         # test versions keep their names (see the proposal)
            continue
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"""\[["']id["']\]\.replace\(""", line):
                found.append(f"{path.name}:{i}")
    assert found == []
