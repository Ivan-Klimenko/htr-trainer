"""scoring: One scorer, the Georgian view; The tag decides what is in the headline; The official score comes first; the
best is announced at once; Judge by the wider interval only; Every read-out says what it rests on; Per-line breakdown
with every verdict; The number itself; Mtavruli and the old letters fold; The bootstrap's settings are printed.

`scoring.line_errors(reference, reading)` -> {bucket: (errors, characters)} for the buckets of `scoring.buckets()`
(Georgian, then each out-of-scope group of the scope table), after the Georgian view of both texts: NFC; punctuation (Unicode P*) removed, ⁇ kept (it is doubt, not punctuation);
digits and everything in S* (№, +, =, currency signs) scored as Georgian-document content; "№", "N", "No" before a
number are one sign "№"; Mtavruli folds to Mkhedruli (Q17); every
character out of scope (the script module's scope table: Latin, Cyrillic, old Georgian - ჱ ჲ ჳ ჴ ჵ ჶ ჷ ჸ and the other
archaic letters, Asomtavruli, Nuskhuri - and other letters) is scored in its group's bucket, never folded and never in
the Georgian number (owner 2026-11-30); spaces by rules a–e (a: trimmed
and collapsed; b: a missing or extra word break is one error; c: a space
next to a digit or № costs nothing and is not counted; d: a space next to ⁇ likewise; e: a space between two letters of
one foreign phrase belongs to that foreign bucket). A ⁇ in the reference matches any reading there at no cost and is
not counted. Errors are character edits (substitution, deletion, insertion); a deleted or substituted reference
character's error goes to its bucket, an inserted character's to the bucket of its script (Georgian for digits,
symbols and spaces). `scoring.score(rows)` pools over the headline rows only (by the version's sets, never by the
letters): 100 × (1 − Σ errors ÷ Σ characters).
"""
import json

import pytest


def _row(text, read, line="docA/p1/l01", doc="docA", set_name="headline"):
    return {"id": line, "label": line, "doc": doc, "set": set_name, "text": text, "read": read}


# --- The Georgian view, one planted row per rule (and where it must not apply) --------------------------------------

TABLE = [
    # reference, reading, {bucket: (errors, chars)} (a bucket not named: (0, 0)), why
    ('გამარჯობა, მეგობარო!', 'გამარჯობა მეგობარო', {'Georgian': (0, 18)},
     'punctuation is not scored'),
    ('1892 წელი', '1893 წელი', {'Georgian': (1, 8)},
     'digits count; the space beside 1892 is not counted (c)'),
    ('N 5 სახლი', '№5 სახლი', {'Georgian': (0, 7)},
     'N before a number is №, no Latin error'),
    ('No 7 წერილი', '№ 7 წერილი', {'Georgian': (0, 8)},
     'No before a number is №'),
    ('№ 5 სახლი', 'N 5 სახლი', {'Georgian': (0, 7)},
     'a Latin N read for № costs nothing'),
    ('ჶერი', 'ფერი', {'Georgian': (0, 3), 'old Georgian': (1, 1)},
     'ჶ is old Georgian, not ფ (owner 2026-11-30)'),
    ('ჷ', 'ე', {'Georgian': (0, 0), 'old Georgian': (1, 1)},
     'ჷ is old Georgian (owner 2026-11-30)'),
    ('ᲒᲐᲛᲐᲠᲯᲝᲑᲐ', 'გამარჯობა', {'Georgian': (0, 9)},
     'Mtavruli folds (Q17)'),
    ('ჴელი', 'ხელი', {'Georgian': (0, 3), 'old Georgian': (1, 1)},
     'an old letter is scored in the old-Georgian bucket'),
    ('  ორი   სამი ', 'ორი სამი', {'Georgian': (0, 8)},
     'a: trimmed and collapsed'),
    ('ორისამი', 'ორი სამი', {'Georgian': (1, 7)},
     'a does not apply: an extra break inside a word'),
    ('ორი სამი', 'ორისამი', {'Georgian': (1, 8)},
     'b: a missing word break is one error'),
    ('1892 წ', '1892წ', {'Georgian': (0, 5)},
     'b does not apply beside a digit (c does)'),
    ('20 ივლისი', '20ივლისი', {'Georgian': (0, 8)},
     'c: a space beside a digit costs nothing'),
    ('ა ბ', 'აბ', {'Georgian': (1, 3)},
     'c does not apply between letters'),
    ('სახლი ⁇ კარი', 'სახლი კარი', {'Georgian': (0, 9)},
     'd: spaces beside ⁇ cost nothing'),
    ('სახლი ⁇ კარი', 'სახლი xyz კარი', {'Georgian': (0, 9)},
     '⁇ matches any reading there, foreign letters too'),
    ('სახლი კარი ⁇', 'სახლიკარი', {'Georgian': (1, 10)},
     'd does not apply to a space not beside ⁇'),
    ('ქუჩა Golovin street', 'ქუჩა Golovinstreet', {'Georgian': (0, 5), 'Latin': (1, 14)},
     'e: a space inside a foreign phrase is foreign'),
    ('ქუჩა Golovin', 'ქუჩაGolovin', {'Georgian': (1, 5), 'Latin': (0, 7)},
     'e does not apply between Georgian and Latin'),
    ('ქუჩა Golovin', 'ქუჩა Golovan', {'Georgian': (0, 5), 'Latin': (1, 7)},
     'a foreign word is scored in its own bucket'),
    ('ა⁇ბ', 'აXYZბ', {'Georgian': (0, 2)},
     '⁇ in the reference costs nothing'),
    ('აბგ', '', {'Georgian': (3, 3)},
     'an empty reading costs every character'),
    ('ქუჩა Головинская', 'ქუჩა Головинский', {'Georgian': (0, 5), 'Cyrillic': (2, 11)},
     'a Cyrillic word is scored in its own bucket'),
    ('Привет мир', 'Приветмир', {'Georgian': (0, 0), 'Cyrillic': (1, 10)},
     'a space inside a Cyrillic phrase is Cyrillic'),
    ('ქუჩა Ωmega', 'ქუჩა Omega', {'Georgian': (0, 5), 'Latin': (0, 4), 'other': (1, 1)},
     'a letter of no named group is other'),
    ('ⴀⴁ ⴂ', 'ⴀⴁⴂ', {'Georgian': (0, 0), 'old Georgian': (1, 4)},
     'a space inside an old-Georgian phrase is old Georgian'),
]


@pytest.mark.parametrize("reference, reading, expected, why", TABLE, ids=[r[3] for r in TABLE])
def test_scoring_table(reference, reading, expected, why):
    """scoring: One scorer, the Georgian view"""
    from ghtr import scoring

    got = scoring.line_errors(reference, reading)
    assert {b: got[b] for b in scoring.buckets()} == {b: expected.get(b, (0, 0)) for b in scoring.buckets()}, why


def test_fold_rule():
    """scoring: Mtavruli and the old letters fold"""
    from ghtr import scoring

    assert scoring.view("ᲒᲐᲛᲐᲠᲯᲝᲑᲐ ჳ ჲ ჱ ჵ ჴ") == "გამარჯობა ჳ ჲ ჱ ჵ ჴ"


def test_known_numbers_are_the_table(sample_setup):
    """scoring: Every read-out says what it rests on"""
    from ghtr import scoring

    assert scoring.check_known() == len(TABLE)                       # the package ships this table as its check


# --- The number itself ----------------------------------------------------------------------------------------------

def test_score_is_pooled_characters():
    """scoring: The number itself

    Line 1: 10 characters, 1 error (one letter misread). Line 2: 90 characters, none. Pooled: 1 − 1/100 = 99.00;
    the mean of the lines would be (90.0 + 100.0) / 2 = 95.00, which is not the score.
    """
    from ghtr import scoring

    ten, ninety = "აბგდევზთიკ", "ლ" * 90
    rows = [_row(ten, "აბგდევზთიშ", "docA/p1/l01"), _row(ninety, ninety, "docA/p1/l02")]
    assert scoring.score(rows)["headline"]["Georgian"] == pytest.approx(99.0)


def test_empty_and_missing_readings():
    """scoring: The number itself

    An empty reading of a 20-character line adds 20 errors: with a perfect 80-character line, 1 − 20/100 = 80.00.
    A line with no reading at all is scored as an empty reading.
    """
    from ghtr import scoring

    twenty, eighty = "მ" * 20, "ნ" * 80
    rows = [_row(twenty, "", "docA/p1/l01"), _row(eighty, eighty, "docA/p1/l02")]
    assert scoring.score(rows)["headline"]["Georgian"] == pytest.approx(80.0)
    missing = [_row(twenty, None, "docA/p1/l01"), _row(eighty, eighty, "docA/p1/l02")]
    assert scoring.score(missing)["headline"]["Georgian"] == pytest.approx(80.0)


# --- The headline is the version's sets -----------------------------------------------------------------------------

def test_headline_by_tag():
    """scoring: The tag decides what is in the headline
    Known-bad: a Russian-only line"""
    from ghtr import scoring

    rows = [_row("1892", "1892", "docA/p1/l01"),                                   # digits only: counts
            _row("Привет", "", "docR/p1/l01", "docR", "foreign"),                 # foreign set: apart
            _row("ძველი", "", "docO/p1/l01", "docO", "old-style")]                # old-style: never
    result = scoring.score(rows)
    assert result["headline"]["Georgian"] == pytest.approx(100.0) and result["headline"]["lines"] == 1
    assert result["foreign"]["Cyrillic"] == pytest.approx(0.0) and result["foreign"]["lines"] == 1
    assert "old-style" not in result


# --- The interval ---------------------------------------------------------------------------------------------------

def _paired(diffs_by_doc, chars=20):
    """Rows of model A (all correct) and model B (d extra errors per line; negative d: A has them)."""
    a, b = [], []
    for doc, diffs in diffs_by_doc.items():
        for i, d in enumerate(diffs):
            text = "ა" * chars
            line = f"{doc}/p1/l{i:03d}"
            a.append(_row(text, text[: chars - max(0, -d)] if d < 0 else text, line, doc))
            b.append(_row(text, text[: chars - d] if d > 0 else text, line, doc))
    return a, b


def test_interval_resamples_documents_and_seeds():
    """scoring: Judge by the wider interval only"""
    from ghtr import scoring

    # Two documents of 50 lines: A better by 2 errors a line on docX, B better by 1 on docY. Lines alone would call A
    # better (100 lines, a steady sign); documents (only two) cannot.
    a, b = _paired({"docX": [2] * 50, "docY": [-1] * 50})
    by_lines = scoring.interval([a], [b], draws=4000, seed=0, unit="line")
    by_docs = scoring.interval([a], [b], draws=4000, seed=0)
    assert by_lines["low"] > 0 or by_lines["high"] < 0                 # a line-level bootstrap would call it
    assert by_docs["low"] <= 0 <= by_docs["high"] and by_docs["verdict"] == "no difference shown"
    assert by_docs["units"] == "documents"
    two = scoring.interval([a, a], [b, b], draws=4000, seed=0)
    assert two["units"] == "documents and seeds"


def test_better_only_when_the_interval_excludes_zero():
    """scoring: Judge by the wider interval only"""
    from ghtr import scoring

    a, b = _paired({f"doc{k}": [1] * 10 for k in range(12)})          # A better on every line of 12 documents
    result = scoring.interval([b], [a], draws=4000, seed=0)            # second minus first: A − B
    assert result["low"] > 0 and result["verdict"] == "better"


def test_bootstrap_settings_printed():
    """scoring: The bootstrap's settings are printed"""
    from ghtr import scoring

    assert (scoring.DRAWS, scoring.SEED) == (4000, 0)
    a, b = _paired({"docX": [1] * 5, "docY": [1] * 5})
    assert scoring.interval([a], [b], draws=scoring.DRAWS, seed=scoring.SEED)["printed"] == "4,000 draws, seed 0"


# --- Breakdown ------------------------------------------------------------------------------------------------------

def test_verdict_breakdown():
    """scoring: Per-line breakdown with every verdict"""
    from ghtr import scoring

    diffs = {"docR": [3] * 10, **{f"doc{k}": [0] * 10 for k in range(9)}}   # ten lines of docR carry the whole gap
    a, b = _paired(diffs)
    result = scoring.breakdown(a, b)
    assert result["first"] == "10 lines of docR carry 100% of the difference."
    assert len(result["lines"]) == 100 and set(result["parts"]) == {"headline"}


# --- Read-out: header, refusals, best model -------------------------------------------------------------------------

@pytest.fixture
def two_reads(sample_setup, tmp_path):
    """The sample card trained and read twice on the current version (the same model: a zero difference)."""
    from datetime import datetime, timedelta, timezone

    from conftest import stamp_for, sync_exports
    from ghtr import cards, catalogue, reading, testset, train, trainset
    from ghtr.config import load

    now = datetime(2026, 1, 8, 10, 30, tzinfo=timezone.utc)
    cfg = load(sample_setup["config"])
    home = sync_exports(sample_setup["data_root"], tmp_path / "ledger",
                        ("export_1.json", "export_2.json", "export_3.json", "export_4.json",
                         "export_5.json"))   # corrected 2026-12-01: the test line is an owner cut, as in the real test
    cat = catalogue.build(cfg, home, stamp_for(home, tmp_path, now - timedelta(minutes=30)), now)
    tests_home = sample_setup["records_root"] / "tests"
    testset.register(tests_home, testset.build(cfg, cat, now, tests_home))
    card = cards.load(cfg, "C0001")
    trainset.write(cfg, trainset.build(cfg, cat, card.trainset, card.trainset_params(), now))
    cards.make_sheet(cfg, card, tests_home)
    cards.approve(cfg, "C0001", words="made-up words", via="the test")
    run = sample_setup["output_root"] / "train" / "m1"
    train.run(cfg, "C0001", run)
    reads = []
    for name in ("r1", "r2"):
        reading.read(cfg, run, "current", sample_setup["output_root"] / "reads" / name)
        reads.append(sample_setup["output_root"] / "reads" / name)
    return {"cfg": cfg, "reads": reads, "tests_home": tests_home}


def test_readout_header(two_reads):
    """scoring: Every read-out says what it rests on"""
    from ghtr import release, scoring

    out = scoring.readout(two_reads["cfg"], {"A": [two_reads["reads"][0]], "B": [two_reads["reads"][1]]}, "s1")
    lines = out["text"].splitlines()
    assert lines[0] == f"read-out s1 on test_v1 package {release.stamp()}"
    assert lines[1].startswith("check: ") and "known numbers reproduced" in lines[1]
    assert lines[2] == "test_v1: 1 headline lines; held out: none"
    assert any(x.startswith("A trained on C0001-train (5 rows, 30 samples per pass)") for x in lines[3:7])
    assert any(x.startswith("choices made on these lines: ") for x in lines[3:9])
    assert "4,000 draws, seed 0" in out["text"]


def test_known_bad_check_line_differs(two_reads, monkeypatch):
    """scoring: Every read-out says what it rests on
    Known-bad: a read-out whose check line differs from the known numbers"""
    from ghtr import scoring

    table = scoring.known_table()
    table[0] = dict(table[0], buckets={**table[0]["buckets"], "Georgian": [5, 18]})
    monkeypatch.setattr(scoring, "known_table", lambda: table)
    with pytest.raises(scoring.ScoreError, match=r"^check: .* gives \(0, 18\), the known number is \(5, 18\)"):
        scoring.readout(two_reads["cfg"], {"A": [two_reads["reads"][0]]}, "s1")
    assert not (two_reads["cfg"].output_root / "scores" / "s1").exists()


def test_known_bad_reads_refused(two_reads):
    """scoring: One scorer, the Georgian view"""
    from ghtr import scoring

    r1 = two_reads["reads"][0]
    record = json.loads((r1 / "read.json").read_text())
    record["test_version"] = "test_v9"
    (r1 / "read.json").write_text(json.dumps(record))
    with pytest.raises(scoring.ScoreError, match="r1 read test_v9, not test_v1"):
        scoring.readout(two_reads["cfg"], {"A": [r1]}, "s1", test_version="test_v1")
    del record["view"]
    (r1 / "read.json").write_text(json.dumps(record))
    with pytest.raises(Exception, match="r1: no view recorded"):
        scoring.readout(two_reads["cfg"], {"A": [r1]}, "s1")


def test_different_views_are_said(two_reads):
    """scoring: The official score comes first; the best is announced at once"""
    from ghtr import scoring

    r2 = two_reads["reads"][1]
    record = json.loads((r2 / "read.json").read_text())
    record["view"] = "v2/1"
    (r2 / "read.json").write_text(json.dumps(record))
    out = scoring.readout(two_reads["cfg"], {"A": [two_reads["reads"][0]], "B": [r2]}, "s1")
    assert "views differ: A T/1, B v2/1" in out["text"]


def test_report_order(two_reads):
    """scoring: The official score comes first; the best is announced at once"""
    from ghtr import scoring

    out = scoring.readout(two_reads["cfg"], {"A": [two_reads["reads"][0]]}, "s1")
    first_score = [x for x in out["text"].splitlines() if "Georgian" in x][0]
    assert first_score.startswith("official: A Georgian ") and "test_v1" in first_score


def test_best_model_record(sample_setup):
    """scoring: The official score comes first; the best is announced at once"""
    from ghtr import scoring
    from ghtr.config import load

    cfg = load(sample_setup["config"])
    good, bad = _paired({f"doc{k}": [2] * 10 for k in range(12)})
    first = scoring.update_best(cfg, "test_v1", {"name": "A", "model_sha256": "a" * 64, "rows": [bad]})
    assert first == "new best: A"
    same = scoring.update_best(cfg, "test_v1", {"name": "A2", "model_sha256": "c" * 64, "rows": [bad]})
    assert same.startswith("tie: A2 and A")
    better = scoring.update_best(cfg, "test_v1", {"name": "B", "model_sha256": "b" * 64, "rows": [good]})
    assert better == "new best: B"
    record = json.loads((sample_setup["records_root"] / "best_model.json").read_text())
    assert (record["name"], record["test_version"]) == ("B", "test_v1")



def test_doubt_absorption_is_counted():
    """scoring: One scorer, the Georgian view

    A reading that runs on for 40 characters where the reference has ⁇ costs nothing, but the absorption is counted:
    40 read characters absorbed, the longest 40.
    """
    from ghtr import scoring

    got = scoring.line_errors("ა⁇ბ", "ა" + "x" * 40 + "ბ")
    assert got["Georgian"] == (0, 2) and got["absorbed"] == (40, 40)
    assert scoring.line_errors("ა ⁇ ბ ⁇ გ", "ა xy ბ z გ")["absorbed"] == (3, 2)


def test_readout_shows_fold_and_absorption(two_reads):
    """scoring: Mtavruli and the old letters fold"""
    from ghtr import scoring

    text = scoring.readout(two_reads["cfg"], {"A": [two_reads["reads"][0]]}, "s1")["text"]
    assert "fold on test_v1: Mtavruli 0 reference characters" in text
    assert "A: ⁇ absorbed 0 read characters, longest 0" in text



# --- Review notes of link 10 (htr-e8) -------------------------------------------------------------------------------


def test_known_table_has_every_group():
    """scoring: One scorer, the Georgian view"""
    from ghtr import scoring

    table = scoring.known_table()
    for group in scoring.buckets():
        assert any(row["buckets"].get(group, [0, 0]) != [0, 0] for row in table), group


def test_adding_a_group_to_scope_is_one_table_change(monkeypatch):
    """scoring: One scorer, the Georgian view"""
    from ghtr import scoring, script

    assert scoring.line_errors("ჶერი", "ფერი")["old Georgian"] == (1, 1)
    monkeypatch.setitem(script.SCOPE, "in_scope", script.SCOPE["in_scope"] + ["old Georgian"])
    got = scoring.line_errors("ჶერი", "ფერი")
    assert got["Georgian"] == (1, 4) and "old Georgian" not in scoring.buckets()


def test_interval_refuses_runs_of_different_lines():
    """scoring: Judge by the wider interval only"""
    from ghtr import scoring

    a, b = _paired({"docX": [1] * 5, "docY": [1] * 5})
    with pytest.raises(scoring.ScoreError, match=r"interval: line docY/p1/l004 is not in every run"):
        scoring.interval([a], [b[:-1]], draws=100, seed=0)


def test_interval_redraws_draws_without_characters():
    """scoring: Judge by the wider interval only"""
    from ghtr import scoring

    a, b = _paired({"docX": [1] * 5})
    empty = [_row("⁇", "x", f"doc{k}/p1/l001", f"doc{k}") for k in "EFG"]   # three documents with nothing to score
    result = scoring.interval([a + empty], [b + empty], draws=500, seed=0)
    assert result["redrawn"] > 0                                       # a draw of only empty documents is drawn again
    assert f"{result['redrawn']} draws redrawn (no scored characters)" in result["printed"]
    assert result["low"] <= result["high"]


def test_alignment_charge_and_count_alone():
    """scoring: One scorer, the Georgian view"""
    from ghtr import scoring

    ref, hyp = scoring.view("ორი სამი"), scoring.view("ორისამი")
    steps, cost = scoring.align(ref, hyp)
    assert cost == 1
    none = dict.fromkeys(scoring.buckets(), 0)
    assert scoring.charge(ref, hyp, steps)["errors"] == {**none, "Georgian": 1}
    assert scoring.count_chars(ref) == {**none, "Georgian": 8}
