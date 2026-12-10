"""English (owner 2026-12-10: "I want to train from scratch ... I think that we need tiny amount of english data";
"IAM yes, both arms 1% and 5%").

An English pool is a folder of English lines (pool.jsonl: id = md5 of the picture, its sha256, the text, the origin,
the source's own key; pictures/) made by `english.make_pool` from a lines folder (lines.jsonl: file, text, origin, key),
registered once in records/english_pools.toml with its hash and the owner's words. A card names it with
`english = { pool, share }`; the builder adds n = round(share × other samples per pass / (1 − share)) of its rows, each
origin in the pool's proportion, keyed by pool, share and row, weight 1, view "T", label source "english", in the
synthetic manifest; the plan's `english` section says so. A set without an English part stays Georgian only. An English
test lives apart (records/english_tests/), is read from its stored pictures and scored by its own error rates; every
Georgian read-out counts the Latin letters a model wrote on Georgian lines.
"""
import hashlib
import io
import json

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 30 (2026-12-10)")

TEXTS = [("Hello my friend", "IAM"), ("A MOVE to stop Mr. Gaitskell", "IAM"), ("from nominating any more", "IAM"),
         ("to Rome to attend the", "synthetic"), ("increase: სამი", "synthetic"), ("of the people", "IAM"),
         ("is to be made at a", "IAM"), ("machines to automate", "synthetic"), ("Labour Party", "IAM"),
         ("in the House of", "synthetic")]


def _png(i):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (200 + 7 * i, 30 + i), (250 - i, 250, 250)).save(out, format="PNG")
    return out.getvalue()


def _lines(folder, texts=TEXTS):
    """A lines folder as the parquet converters write it."""
    (folder / "pictures").mkdir(parents=True)
    rows = []
    for i, (text, origin) in enumerate(texts):
        name = f"pictures/l{i:03d}.png"
        (folder / name).write_bytes(_png(i))
        rows.append({"file": name, "text": text, "origin": origin, "key": f"k{i:03d}"})
    (folder / "lines.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                        encoding="utf-8")
    return rows


def _cfg(sample_setup):
    from ghtr.config import load

    text = sample_setup["config"].read_text(encoding="utf-8")
    if '"english" =' not in text:
        sample_setup["config"].write_text(text.replace("[inputs]\n", '[inputs]\n"english" = ["train", "read", "list"]\n'),
                                          encoding="utf-8")
    words = sample_setup["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "en1.txt").write_text("made-up owner words: English from scratch", encoding="utf-8")
    return load(sample_setup["config"])


def _pool(sample_setup, tmp_path, name="en1", texts=TEXTS):
    from ghtr import english

    cfg = _cfg(sample_setup)
    _lines(tmp_path / f"lines_{name}", texts)
    folder = sample_setup["data_root"] / "english" / name
    english.make_pool(tmp_path / f"lines_{name}", folder)
    entry = english.register_pool(cfg, name, name, owner_words="en1", made_by="made-up converter v1")
    return cfg, folder, entry


def _set(sample_setup, tmp_path, english_values=None, full=False):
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
    params = card.trainset_params()
    if english_values is not None:
        params = {**params, "english": english_values}
    ts = trainset.build(cfg, cat, card.trainset, params, now)
    return (ts, cfg, cat) if full else ts


# --- Pools ----------------------------------------------------------------------------------------------------------

def test_english_pool_registered_and_checked(sample_setup, tmp_path):
    """training-set: English pools are named and hashed
    Known-bad: a changed pool file"""
    import tomllib

    from ghtr import english

    cfg, folder, entry = _pool(sample_setup, tmp_path)
    pool = [json.loads(x) for x in (folder / "pool.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(pool) == len(TEXTS)
    for row in pool:
        data = (folder / row["picture"]).read_bytes()
        assert row["id"] == hashlib.md5(data).hexdigest() and row["sha256"] == hashlib.sha256(data).hexdigest()
    record = tomllib.loads((sample_setup["records_root"] / "english_pools.toml").read_text(encoding="utf-8"))
    got = record["pools"]["en1"]
    assert got["pool_sha256"] == hashlib.sha256((folder / "pool.jsonl").read_bytes()).hexdigest()
    assert got["origins"] == {"IAM": 6, "synthetic": 4} and got["rows"] == 10
    assert got["source"] == "owner_words:en1" and got["made_by"] == "made-up converter v1"
    with pytest.raises(english.EnglishError, match="en1 is already registered"):
        english.register_pool(cfg, "en1", "en1", owner_words="en1", made_by="again")
    with pytest.raises(english.EnglishError, match="no owner's words"):
        english.register_pool(cfg, "en2", "en1", owner_words="nothing", made_by="x")
    assert english.load_pool(cfg, "en1")[0]["rows"] == 10
    (folder / "pool.jsonl").write_text((folder / "pool.jsonl").read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(english.EnglishError, match="english pool en1: pool.jsonl is not the recorded one"):
        english.load_pool(cfg, "en1")


def test_english_pool_refuses_bad_lines(sample_setup, tmp_path):
    """training-set: English pools are named and hashed"""
    from ghtr import english

    _lines(tmp_path / "a", [("été", "IAM")])                   # decomposed é: not NFC
    with pytest.raises(english.EnglishError, match="not NFC"):
        english.make_pool(tmp_path / "a", tmp_path / "pa")
    _lines(tmp_path / "b", [("   ", "IAM")])
    with pytest.raises(english.EnglishError, match="no text"):
        english.make_pool(tmp_path / "b", tmp_path / "pb")
    _lines(tmp_path / "c", [("fine", "IAM")])
    english.make_pool(tmp_path / "c", tmp_path / "pc")
    with pytest.raises(english.EnglishError, match="is not empty"):
        english.make_pool(tmp_path / "c", tmp_path / "pc")


def test_a_tampered_english_picture_stops_the_build(sample_setup, tmp_path):
    """training-set: English pools are named and hashed"""
    from ghtr import trainset

    _, folder, _ = _pool(sample_setup, tmp_path)
    first = json.loads((folder / "pool.jsonl").read_text(encoding="utf-8").splitlines()[0])
    (folder / first["picture"]).write_bytes(_png(99))
    with pytest.raises(trainset.TrainSetError, match="is not the picture the pool lists"):
        _set(sample_setup, tmp_path, {"pool": "en1", "share": 0.5})


# --- The share draw -------------------------------------------------------------------------------------------------

def test_english_share_draw(sample_setup, tmp_path):
    """training-set: The English share is drawn by a stated formula
    A share the pool cannot give"""
    from ghtr import loader, trainset

    _pool(sample_setup, tmp_path)
    plain = _set(sample_setup, tmp_path / "a")
    other = plain.plan["rows"]["samples"]
    share = 0.3
    ts = _set(sample_setup, tmp_path / "b", {"pool": "en1", "share": share})
    n = round(share * other / (1 - share))
    english_rows = [r for r in ts.synthetic if r["label_source"] == "english"]
    assert len(english_rows) == n and 0 < n <= len(TEXTS)
    assert all(r["weight"] == 1 and r["view"] == "T" and r["weight_name"] == "english" and r["part"] == "english"
               for r in english_rows)
    section = ts.plan["english"]
    assert section["pool"] == "en1" and section["share"] == share and section["rows"] == n
    assert section["other_samples"] == other and section["formula"].startswith("n = round(share")
    assert section["resulting_share"] == round(n / (other + n), 4)
    iam = sum(1 for r in english_rows if r["origin"] == "IAM")
    assert iam == round(n * 6 / 10) and section["origins"] == {"IAM": iam, "synthetic": n - iam}
    assert ts.plan["rows"]["samples"] == other + n                      # the loader's pass counts them
    again = _set(sample_setup, tmp_path / "c", {"pool": "en1", "share": share})
    assert [r["id"] for r in again.synthetic] == [r["id"] for r in ts.synthetic]   # same rows, any seed
    assert [r["id"] for r in plain.rows] == [r["id"] for r in ts.rows]   # the real rows are untouched
    assert ts.validation == plain.validation                             # no English validation rows
    with pytest.raises(trainset.TrainSetError, match=r"share 0\.9 needs \d+ rows; the pool has 10"):
        _set(sample_setup, tmp_path / "d", {"pool": "en1", "share": 0.9})
    with pytest.raises(trainset.TrainSetError, match="share 1.5 is not between 0 and 1"):
        _set(sample_setup, tmp_path / "e", {"pool": "en1", "share": 1.5})
    built, cfg, cat = _set(sample_setup, tmp_path / "f", {"pool": "en1", "share": share}, full=True)
    written = trainset.write(cfg, built)
    assert sum(1 for r in loader.read_pass(written) if r["label_source"] == "english") == n
    trainset.check_folder(cfg, written, cat)                            # the folder check knows the English part


def test_english_part_only_latin_rows(sample_setup, tmp_path):
    """training-set: Main model is Georgian only; languages are their own recipe
    A Latin row outside the named English part"""
    from ghtr import trainset

    _pool(sample_setup, tmp_path)
    ts = _set(sample_setup, tmp_path / "a", {"pool": "en1", "share": 0.3})
    trainset.check_language(ts.rows + ts.synthetic, english=ts.plan["english"])      # its own rows pass
    stray = dict(ts.rows[0], label="docE/p1/l01", text="Hello my friend", script="Latin")
    with pytest.raises(trainset.TrainSetError, match=r"rows of script Latin: 1 \(docE/p1/l01\)"):
        trainset.check_language(ts.rows + ts.synthetic + [stray], english=ts.plan["english"])
    alien = dict(next(r for r in ts.synthetic if r["label_source"] == "english"), id="0" * 32,
                 label="english:" + "0" * 32)
    with pytest.raises(trainset.TrainSetError, match="not a row of the English part"):
        trainset.check_language(ts.rows + ts.synthetic + [alien], english=ts.plan["english"])
    with pytest.raises(trainset.TrainSetError, match="rows of script"):           # no English part: Georgian only
        trainset.check_language(ts.rows + ts.synthetic)


def test_card_passes_english_to_the_builder(sample_setup):
    """training-set: The English share is drawn by a stated formula"""
    from ghtr import cards, trainset_plan

    cfg = _cfg(sample_setup)
    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8")
    text = text.replace("[data]\n", '[data]\nenglish = { pool = "en1", share = 0.05 }\n', 1)
    text = text.replace("[sources]\n", '[sources]\nenglish = "owner_words:en1"\n', 1)
    path.write_text(text, encoding="utf-8")
    card = cards.load(cfg, "C0001")
    params = card.trainset_params()
    assert params["english"] == {"pool": "en1", "share": 0.05}
    other = dict(params, english={"pool": "en1", "share": 0.01})
    assert trainset_plan.set_params_digest(params) != trainset_plan.set_params_digest(other)


# --- The English test -----------------------------------------------------------------------------------------------

def _english_test(sample_setup, tmp_path, name="iam_test_v1"):
    from ghtr import english

    cfg = _cfg(sample_setup)
    _lines(tmp_path / "tlines", TEXTS[:6])
    english.make_pool(tmp_path / "tlines", tmp_path / "tpool")
    return cfg, english.register_test(cfg, name, tmp_path / "tpool", owner_words="en1")


def test_english_test_registered_apart(sample_setup, tmp_path):
    """test-sets: An English test is kept apart from the Georgian tests
    Registering an English test"""
    from ghtr import english

    tests = sample_setup["records_root"] / "tests"
    before = sorted(p.name for p in tests.iterdir()) if tests.exists() else []
    registry = (tests / "registry.json").read_text() if (tests / "registry.json").exists() else None
    cfg, record = _english_test(sample_setup, tmp_path)
    home = sample_setup["records_root"] / "english_tests"
    assert record["name"] == "iam_test_v1" and record["lines"] == 6 and record["source"] == "owner_words:en1"
    rows = [json.loads(x) for x in (home / "iam_test_v1" / "lines.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["text"] for r in rows] == [t for t, _ in TEXTS[:6]]
    for r in rows:
        assert hashlib.sha256((home / "iam_test_v1" / r["picture"]).read_bytes()).hexdigest() == r["sha256"]
    assert json.loads((home / "registry.json").read_text())["iam_test_v1"]["lines"] == 6
    assert (sorted(p.name for p in tests.iterdir()) if tests.exists() else []) == before
    assert ((tests / "registry.json").read_text() if (tests / "registry.json").exists() else None) == registry
    with pytest.raises(english.EnglishError, match="iam_test_v1 is already registered"):
        english.register_test(cfg, "iam_test_v1", tmp_path / "tpool", owner_words="en1")
    with pytest.raises(english.EnglishError, match="not an English test name"):
        english.register_test(cfg, "test_v9", tmp_path / "tpool", owner_words="en1")


def test_english_read_from_stored_pictures(sample_setup, tmp_path):
    """test-sets: An English test is kept apart from the Georgian tests"""
    from PIL import Image

    from ghtr import english, models

    trained = _trained_run(sample_setup, tmp_path)
    cfg, _ = _english_test(sample_setup, tmp_path)
    record = english.read(cfg, trained, "iam_test_v1", tmp_path / "eread")
    home = sample_setup["records_root"] / "english_tests" / "iam_test_v1"
    rows = [json.loads(x) for x in (home / "lines.jsonl").read_text(encoding="utf-8").splitlines()]
    model = models.load(trained / "model.pt")
    pictures = []
    for r in rows:
        with Image.open(home / r["picture"]) as image:
            picture = image.copy()
        picture.info["ghtr_view"] = "T"
        pictures.append(picture)
    reads = [json.loads(x) for x in (tmp_path / "eread" / "reads.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["read"] for r in reads] == model.read(pictures)
    assert [r["text"] for r in reads] == [r["text"] for r in rows]
    assert record["english_test"] == "iam_test_v1" and record["lines"] == 6 and record["view"] == "T"
    assert record["model_sha256"] == model.hash()
    with pytest.raises(english.EnglishError, match="is not empty"):
        english.read(cfg, trained, "iam_test_v1", tmp_path / "eread")


def _trained_run(sample_setup, tmp_path):
    from datetime import datetime, timedelta, timezone

    from conftest import stamp_for, sync_exports
    from ghtr import cards, catalogue, testset, train, trainset
    from ghtr.config import load

    now = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger", ("export_1.json", "export_2.json",
                                                                          "export_3.json", "export_4.json",
                                                                          "export_5.json"))
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, now, tests_home, picture_kind="T/1"))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), now))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words: run the sample card", via="the test")
    run = tmp_path / "train"
    train.run(cfg, "C0001", run)
    return run


# --- English scores -------------------------------------------------------------------------------------------------

def _read_folder(folder, pairs, model="m" * 64, test="iam_test_v1"):
    folder.mkdir(parents=True)
    (folder / "reads.jsonl").write_text("".join(
        json.dumps({"id": f"i{i}", "label": f"english:i{i}", "text": t, "read": r}, ensure_ascii=False) + "\n"
        for i, (t, r) in enumerate(pairs)), encoding="utf-8")
    (folder / "read.json").write_text(json.dumps({"model_sha256": model, "english_test": test, "lines": len(pairs),
                                                  "view": "T", "package": "x", "train_run": "r"}), encoding="utf-8")
    return folder


def test_english_score(sample_setup, tmp_path):
    """scoring: English is scored by its own error rates
    Punctuation counts"""
    from ghtr import english

    cfg = _cfg(sample_setup)
    assert english.char_errors("Hello, my friend", "Hello my friend") == (1, 16)      # the comma counts
    assert english.char_errors("Hello  my friend", "Hello my  friend") == (0, 15)     # white space runs are one space
    assert english.word_errors("the cat sat", "the hat sat") == (1, 3)
    a = _read_folder(tmp_path / "a", [("Hello, my friend", "Hello my friend"), ("the cat sat", "the cat sat"),
                                      ("of the people", "of the peple")])
    b = _read_folder(tmp_path / "b", [("Hello, my friend", "Hello, my friend"), ("the cat sat", "the cat sat"),
                                      ("of the people", "of the people")], model="n" * 64)
    out = english.score(cfg, {"A": [a], "B": [b]}, "en-score")
    text = out["text"]
    assert "english: A CER 5.00 % " in text and "WER" in text           # 2 errors of 40 characters
    assert "english: B CER 0.00 % " in text
    assert "B - A: -5.00 " in text and "(lines; 4,000 draws, seed 0)" in text
    assert "official" not in text                                       # never the official score
    with pytest.raises(english.EnglishError, match="read iam_test_v2, not iam_test_v1"):
        english.score(cfg, {"A": [a], "C": [_read_folder(tmp_path / "c", [("x", "x")], test="iam_test_v2")]}, "bad")


def test_latin_on_georgian_count(sample_setup):
    """scoring: Latin letters written on Georgian lines are counted
    A Latin letter on a Georgian line"""
    from ghtr import scoring

    rows = [{"label": "d1/p1/l01", "set": "headline", "text": "სამი", "read": "სამი a"},
            {"label": "d1/p1/l02", "set": "headline", "text": "ორი", "read": "ორი"},
            {"label": "d1/p1/l03", "set": "headline", "text": "Hello სამი", "read": "Hello სამი"},   # Latin in its label
            {"label": "d1/p1/l04", "set": "foreign", "text": "Привет", "read": "Privet"}]       # not a headline line
    got = scoring.latin_on_georgian(rows)
    assert got == {"letters": 1, "lines": ["d1/p1/l01"]}
    assert scoring.latin_on_georgian_line("M", [rows]) == "M: Latin letters written on Georgian lines 1 (1 line: d1/p1/l01)"
