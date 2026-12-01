"""synthetic: a named exception for the first run (2026-12-01, htr-e8; pending the owner's word).

The synthetic part may be the approved run's own rendered pool, carried as data: the input `synthetic_carried/<pool>/`
holds pool.jsonl (one row per picture: id = md5 of its bytes, its sha256, text, font, font group, glyph mixing, the
renderer that made it, its family) with the pictures, and drawn.txt (the run's drawn ids, as its receipt kept them).
The records file synthetic_carried.toml names the pool: the sha256 of pool.jsonl, the sha1 of the drawn list (the
receipt's synth_draw_sha), the renderer's recorded identity, the retired families, the exception in words and its
source. A card uses it with synthetic.carried = <pool>. The rows used are exactly the drawn ones; every row says it was
made by that renderer and is not re-makeable by this package; the owner's rule is checked on the rows themselves (85 /
15 within a point, no glyph mixing, no retired family); the validation draw is the pool's undrawn rows, named. The
model reads carried rows as the old loader did: resized to the line height (view "T"), whatever the card's view.
"""
import hashlib
import io
import json

import pytest

RENDERER = "a made-up old renderer v1"
TEXTS = ["ერთი", "ორი", "სამი", "ოთხი", "ხუთი"]


def _jpg(i):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (120 + i, 40), (200 + i, 200, 200)).save(out, format="JPEG")
    return out.getvalue()


def _pool(sample_setup, groups=("handwriting",) * 17 + ("printed",) * 3 + ("handwriting",) * 2, mixing=0.0,
          family="v5", drawn_n=None, words="made-up words: carry the pool for the first run", tamper=None):
    """A pool of len(groups) pictures; the first drawn_n (default all but 2) are the run's draw."""
    folder = sample_setup["data_root"] / "synthetic_carried" / "pool1"
    (folder / "pictures").mkdir(parents=True)
    rows = []
    for i, group in enumerate(groups):
        data = _jpg(i)
        md5 = hashlib.md5(data).hexdigest()
        (folder / "pictures" / f"{md5}.jpg").write_bytes(data)
        rows.append({"id": md5, "sha256": hashlib.sha256(data).hexdigest(), "picture": f"pictures/{md5}.jpg",
                     "text": TEXTS[i % len(TEXTS)], "font": f"font{i % 4}", "font_group": group,
                     "glyph_mixing": mixing if i == 0 else 0.0, "renderer": RENDERER, "family": family,
                     "stem": f"syn_{i:03d}"})
    if tamper:
        (folder / "pictures" / f"{rows[1]['id']}.jpg").write_bytes(_jpg(99))
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (folder / "pool.jsonl").write_text(text, encoding="utf-8")
    n = len(rows) - 2 if drawn_n is None else drawn_n
    drawn = sorted(r["id"] for r in rows[:n])
    (folder / "drawn.txt").write_text("\n".join(drawn), encoding="utf-8")
    (sample_setup["records_root"] / "synthetic_carried.toml").write_text(
        f'[pools.pool1]\npool_sha256 = "{hashlib.sha256(text.encode()).hexdigest()}"\n'
        f'drawn_sha1 = "{hashlib.sha1(chr(10).join(drawn).encode()).hexdigest()}"\n'
        f'renderer = "{RENDERER}"\nretired_families = ["letters"]\nexception = "{words}"\nsource = "owner_words:w1"\n'
        'pending = true\n',
        encoding="utf-8")
    words = sample_setup["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "w1.txt").write_text("made-up owner words: carry it", encoding="utf-8")
    text = sample_setup["config"].read_text(encoding="utf-8")
    sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"synthetic_carried" = ["train", "read", "list"]\n'),
                                      encoding="utf-8")
    return rows, drawn


def _set(sample_setup, tmp_path, extra=None):
    from datetime import datetime, timedelta, timezone

    from conftest import stamp_for, sync_exports
    from ghtr import cards, catalogue, trainset
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    now = datetime(2026, 1, 9, 12, 0, tzinfo=timezone.utc)
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json"))
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    card = cards.load(cfg, "C0001")
    params = {**card.trainset_params(), "synthetic": {"carried": "pool1", "seed": 3, "package": "C0001",
                                                      **(extra or {})}}
    return trainset.build(cfg, cat, card.trainset, params, now)


def test_carried_rows_are_exactly_the_runs_draw(sample_setup, tmp_path):
    """synthetic: Every synthetic picture can be re-made"""
    rows, drawn = _pool(sample_setup)
    ts = _set(sample_setup, tmp_path)
    synthetic = ts.synthetic                                      # the set keeps synthetic rows apart
    assert sorted(r["id"] for r in synthetic) == drawn
    assert all(r["made_by"] == RENDERER and r["remake"] == "not re-makeable by this package" for r in synthetic)
    assert all(r["view"] == "T" for r in synthetic)
    section = ts.plan["synthetic"]
    assert section["carried"] == {"pool": "pool1", "drawn": len(drawn), "drawn_sha1_matches_record": True,
                                  "exception": "made-up words: carry the pool for the first run",
                                  "source": "owner_words:w1"}
    assert section["validation"]["name"] == "pool1/undrawn" and section["validation"]["rows"] == 2
    assert section["shares"]["handwriting"] == pytest.approx(17 / 20)


@pytest.mark.parametrize("case, want", [
    ("mixing", "glyph mixing"),
    ("retired", "a retired family: letters"),
    ("shares", r"handwriting share 0\.6"),
    ("tamper", "is not the picture the pool lists"),
    ("no words", "no exception in words"),
])
def test_carried_pool_is_checked_on_its_own_rows(sample_setup, tmp_path, case, want):
    """synthetic: Every synthetic picture can be re-made"""
    from ghtr import trainset

    kw = {"mixing": {"mixing": 0.3}, "retired": {"family": "letters"},
          "shares": {"groups": ("handwriting",) * 6 + ("printed",) * 4 + ("handwriting",) * 2},
          "tamper": {"tamper": True}, "no words": {"words": ""}}[case]
    _pool(sample_setup, **kw)
    with pytest.raises(trainset.TrainSetError, match=want):
        _set(sample_setup, tmp_path)


def test_a_drawn_list_that_is_not_the_recorded_draw_stops(sample_setup, tmp_path):
    """synthetic: Every synthetic picture can be re-made"""
    from ghtr import trainset

    _pool(sample_setup)
    path = sample_setup["data_root"] / "synthetic_carried" / "pool1" / "drawn.txt"
    path.write_text("\n".join(path.read_text(encoding="utf-8").split("\n")[:-1]), encoding="utf-8")
    with pytest.raises(trainset.TrainSetError, match="the drawn list is not the recorded draw"):
        _set(sample_setup, tmp_path)


def test_carried_rows_are_read_at_the_line_height_under_any_view(tmp_path):
    """synthetic: Every synthetic picture can be re-made"""
    from PIL import Image

    from ghtr import loader, real

    path = tmp_path / "p.png"
    Image.new("RGB", (300, 60), (255, 255, 255)).save(path)
    settings = {"view": "V2/2", "line_height": 160, "min_width": 8, "max_width": 4000}
    image = loader.open_picture(tmp_path, {"picture": "p.png", "view": "T"})
    assert real.sized(image, settings).size == (800, 160)
    plain = loader.open_picture(tmp_path, {"picture": "p.png"})
    assert real.sized(plain, settings).size == (800, 160)              # a V2/2 picture under the line height is raised
    #                                                                     (the old loader's V2 rule; corrected 2026-12-01)
