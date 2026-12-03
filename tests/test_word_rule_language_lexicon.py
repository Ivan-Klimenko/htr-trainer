"""The word rule, the language check and the lexicon input of the agreement filter (2026-12-03).

(1) The lexicon input: a word list is a registered data input. The data root's `lexicons` folder is listed in the
configuration, and the records file `lexicons.toml` lists each lexicon by name: its file, the file's sha256 and its
licence, and the source that registered it (added 2026-12-03, research: `source = "owner_words:<name>"`, the owner's
words in records/owner_words, checked as the other records' owner sources are). A lexicon not listed, a folder not
registered, a changed file (another sha256), a lexicon without a licence or without the owner's words is refused.
The file is "word<TAB>count" per line, words NFC; a line not in that form or a word not NFC is refused by its line
number. `--lexicon NAME` names it, and the agreement's report names the lexicon, its file, sha256, licence
and source.
(2) The word rule: `ghtr labels agree --reads A,B --name NAME --rule words --lexicon NAME --undecided mask|first`.
Added 2026-12-03 (research): the reads are aligned over tokens (a run of Georgian letters, a run of digits, or one other
character that is not a space); only a 1:1 place of two Georgian words can be decided by the lexicon; a differing
place of other tokens (a year, a punctuation mark) is undecided like any other. An insertion (tokens only in the second
read) is one undecided place, its doubt on the first read's token before it (the token after it at the line's start).
`--undecided` has no default: the owner's choice, refused without it.
A word is a run of Georgian letters (Mkhedruli, Mtavruli, Asomtavruli, Nuskhuri). The two reads' word lists are aligned
by difflib.SequenceMatcher (autojunk off). Each 1:1 pair inside an equal-length replace block is a word place. At a
differing place where exactly one of the two words is in the lexicon (count >= the floor, 5), that word is taken
("decided"). Where both or neither are, the first read's word stays and the place is "undecided". The words of an
unequal block (or a deletion) stay as the first read's and are undecided, one per token. With `--undecided mask` an
undecided place's span (a block's: from its first token to its last) is written as doubt; with `first` there is no
doubt, the place still counted. Lookups are on the NFC word as written, never case-mapped. The kept text is NFC.
Guards, checked in this order, each named in the report; a guarded line is left out of the output, since an unread line
has no base label to fall back to:
- "an empty read";
- "foreign letters" (any Latin or Cyrillic letter in either read);
- "repeat loop" (a unit of 2+ characters repeated 4+ times in a row in either read, (.{2,}?)\\1{3,});
- "length ratio" (the first read's length over the second's outside [0.67, 1.5]);
- corrected 2026-12-03 (release 8, research): "character agreement under A", the aligned character ratio of the two
  raw NFC reads (difflib, matched / the longer, before any lexicon edit) under `--min-agreement A`, required under the
  word rule; before: "too many differences" (10 or more differing places, or more than 40 % of the first read's
  letters (characters other than spaces) in differing tokens; an insertion counts as a place with no letters).
The report counts lines kept and guarded (by guard), and words decided, undecided and masked, in all, per class (with a
check set) and per length band.
(4) The language check, by letters, on every line (the kept text, else the first read's): the share of Georgian letters
among all letters. The line is tagged "georgian" (share >= agree.GEORGIAN_AT_LEAST, 0.9), "mixed" (share >=
agree.MIXED_AT_LEAST, 0.5) or "not georgian", or "no letters" when it has none. The report states the thresholds and the
counts and tags each line in report["lines"]; a tag never removes a line.
"""
import hashlib
import json

import pytest

from conftest import SAMPLE_INPUTS, write_config
from test_read_lines_agree import _cut, _label, _planted_read, _run

# Georgian written by a transliteration (one Latin letter per Georgian letter), so no Georgian run is in the source.
_LETTERS = dict(zip("abgdevzTiKlmnoPrstupkGqSCcZWHxjh", (chr(c) for c in (
    0x10D0, 0x10D1, 0x10D2, 0x10D3, 0x10D4, 0x10D5, 0x10D6, 0x10D7, 0x10D8, 0x10D9, 0x10DA, 0x10DB, 0x10DC, 0x10DD,
    0x10DE, 0x10E0, 0x10E1, 0x10E2, 0x10E3, 0x10E4, 0x10E5, 0x10E6, 0x10E7, 0x10E8, 0x10E9, 0x10EA, 0x10EB, 0x10EC,
    0x10ED, 0x10EE, 0x10EF, 0x10F0))))


def g(text):
    """Mkhedruli from the transliteration; other characters as they are."""
    return "".join(_LETTERS.get(ch, ch) for ch in text)


def M(text):
    """Mtavruli (Georgian capitals: Mkhedruli + 0xBC0)."""
    return "".join(chr(ord(ch) + 0xBC0) if "\u10d0" <= ch <= "\u10ff" else ch for ch in g(text))


LEXICON = {g("saxli"): 50, g("Werili"): 20, g("deda"): 30, g("mama"): 30, g("Wqali"): 8, g("kalaki"): 3, g("sopeli"): 7}
LICENCE = "made-up: a word list written for the tests"
SOURCE = "owner_words:lexicon-words"


def _tsv(words):
    return "".join(f"{w}\t{n}\n" for w, n in words.items()).encode("utf-8")


@pytest.fixture
def lexicon_setup(sample_setup, tmp_path):
    """The sample with a registered `lexicons` input and a records entry for the made-up lexicon "made-up-words";
    `put(data, licence=..., source=..., sha=None)` writes the file and lists it (its own sha256 unless one is given);
    the owner's words that registered it are records/owner_words/lexicon-words.txt."""
    folder = sample_setup["data_root"] / "lexicons"
    folder.mkdir()
    records = sample_setup["records_root"] / "lexicons.toml"
    words = sample_setup["records_root"] / "owner_words"
    words.mkdir(exist_ok=True)
    (words / "lexicon-words.txt").write_text("made-up: use this word list for the word rule\n", encoding="utf-8")

    def put(data, licence=LICENCE, source=SOURCE, sha=None):
        (folder / "made_up_words.tsv").write_bytes(data)
        digest = sha or hashlib.sha256(data).hexdigest()
        licence_line = f'licence = "{licence}"\n' if licence else ""
        source_line = f'source = "{source}"\n' if source else ""
        records.write_text(f'[lexicons."made-up-words"]\nfile = "made_up_words.tsv"\nsha256 = "{digest}"\n'
                           + licence_line + source_line, encoding="utf-8")
        return digest

    digest = put(_tsv(LEXICON))
    config = write_config(tmp_path / "ghtr_lexicon.toml", sample_setup["roots"],
                          {**SAMPLE_INPUTS, "lexicons": ["read"]})
    return {**sample_setup, "config": config, "put": put, "sha256": digest, "folder": folder}


# --- (2) the word rule ----------------------------------------------------------------------------------------------

# corrected 2026-12-03 (release 8: the character agreement guard replaces "too many differences"): twelve words with
# another consonant and vowel each (agreement 0.74); before: ten words differing in their vowel only (0.88)
TEN_A = [chr(0x10D1 + i) + g("a") for i in range(12)]
TEN_B = [chr(0x10D1 + i + 12) + g("e") for i in range(12)]
SAME = g("saxli Werili megobari sopeli kalaki Wqali deda mama")
PAIRS = [  # (line, class, read A, read B)
    ("w:w0", "handwriting", g("saxli da Wqali"), g("saxli da Wqali")),  # no differing place
    ("w:w1", "handwriting", g("deda da mami"), g("deda da mama")),  # only B's word in: decided, B's
    ("w:w2", "handwriting", g("saxli axlos aris"), g("saxlo axlos aris")),  # only A's word in: decided, A's
    ("w:w3", "handwriting", g("deda Wavida kalakSi"), g("mama Wavida kalakSi")),  # both in: undecided
    # under the floor / absent: undecided
    ("w:w4", "handwriting", g("kalaki didia da lamazi"), g("kalaKi didia da lamazi")),
    ("w:w5", "handwriting", g("erTi ori sami oTxi xuTi"), g("erTi orisami oTxi xuTi")),  # a 2:1 block: two undecided
    ("w:w6", "handwriting", M("deda mama saxli"), M("dedi mama saxli")),  # Mtavruli: never case-mapped
    # added 2026-12-03 (research): differences outside letter runs, and insertions
    ("w:w7", "handwriting", g("dabada 1863 Wels"), g("dabada 1868 Wels")),  # a year: undecided
    ("w:w8", "handwriting", g("deda, mama da saxli."), g("deda. mama da saxli.")),  # punctuation: undecided
    ("w:w9", "handwriting", g("deda da mama Wavida kalakSi"), g("deda da kargi mama Wavida kalakSi")),  # inserted
    ("w:w10", "handwriting", g("mama Wavida kalakSi"), g("Cveni mama Wavida kalakSi")),  # inserted at the start
    ("w:g1", "junk", "", g("deda")),  # an empty read
    ("w:g2", "print", g("deda") + " mama", g("deda mama")),  # foreign letters
    ("w:g3", "junk", g("dedadedadedadeda"), g("dedadedadedadeda")),  # a repeat loop
    ("w:g4", "junk", g("deda"), g("deda da mama Wavida")),  # the length ratio
    ("w:g5", "handwriting", g("deda mama"), g("dedi mimi")),  # agreement 0.67 (corrected 2026-12-03; before: mami)
    ("w:g6", "handwriting", SAME + " " + " ".join(TEN_A), SAME + " " + " ".join(TEN_B)),  # agreement 0.74
]
GUARDED = {"an empty read": 1, "foreign letters": 1, "repeat loop": 1, "length ratio": 1,
           "character agreement under 0.75": 2}
WORDS_A = pytest.mark.xfail(strict=True,
                            reason="tests-first: the word rule's character agreement (2026-12-03)")


def _cell(kept, guarded, decided, undecided, masked):
    return {"kept": kept, "guarded": guarded, "decided": decided, "undecided": undecided, "masked": masked}


def _agree_run(setup, capsys, name, undecided, tmp_path):
    if not (setup["output_root"] / "reads" / "A").exists():
        _planted_read(setup, "A", 0, PAIRS)
        _planted_read(setup, "B", 1, PAIRS)
    check = tmp_path / f"check_{name}.json"
    check.write_text(json.dumps({_label(line): cls for line, cls, _, _ in PAIRS}), encoding="utf-8")
    # corrected 2026-12-03 (release 8: --min-agreement is required under the word rule): 0.75; before: none
    argv = ["labels", "agree", "--reads", "A,B", "--name", name, "--rule", "words", "--lexicon", "made-up-words",
            "--min-agreement", "0.75", "--check", str(check), "--config", str(setup["config"])]
    if undecided:
        argv[-2:-2] = ["--undecided", undecided]
    code, out = _run(capsys, *argv)
    if code != 0:
        return code, out, None, None
    folder = setup["output_root"] / "labels-agree" / name
    kept = {r["line"]: r for r in (json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8")
                                                         .splitlines())}
    return code, out, kept, json.loads((folder / "report.json").read_text(encoding="utf-8"))


@WORDS_A
def test_the_word_rule_decides_by_the_lexicon_and_masks_the_undecided(lexicon_setup, tmp_path, capsys):
    """labels: Doubtful parts of machine labels"""
    code, out, kept, report = _agree_run(lexicon_setup, capsys, "wm", "mask", tmp_path)
    assert code == 0, out
    want = {"w:w0": (g("saxli da Wqali"), []), "w:w1": (g("deda da mama"), []), "w:w2": (g("saxli axlos aris"), []),
            "w:w3": (g("deda Wavida kalakSi"), [[0, 4]]), "w:w4": (g("kalaki didia da lamazi"), [[0, 6]]),
            "w:w5": (g("erTi ori sami oTxi xuTi"), [[5, 13]]), "w:w6": (M("deda mama saxli"), [[0, 4]]),
            # added 2026-12-03 (research): the year, the comma, the word before an insertion, the word after one at
            # the line's start
            "w:w7": (g("dabada 1863 Wels"), [[7, 11]]), "w:w8": (g("deda, mama da saxli."), [[4, 5]]),
            "w:w9": (g("deda da mama Wavida kalakSi"), [[5, 7]]), "w:w10": (g("mama Wavida kalakSi"), [[0, 4]])}
    assert sorted(kept) == sorted(_label(x) for x in want)                       # every guarded line is out
    for line, (text, doubt) in want.items():
        row = kept[_label(line)]
        assert (row["text"], row["doubt"], row["cut"], row["method"]) == (text, doubt, _cut(line), "wm"), line
    assert kept[_label("w:w1")]["words"] == {"decided": 1, "undecided": 0, "masked": 0}
    assert kept[_label("w:w5")]["words"] == {"decided": 0, "undecided": 2, "masked": 2}
    # corrected 2026-12-03 (release 8: the rule names A); before: without it
    assert kept[_label("w:w0")]["rule"] == ("words by lexicon made-up-words (count >= 5), character agreement at least "
                                            "0.75; undecided places masked (A, B)")
    # corrected 2026-12-03 (research's additions: four more kept pairs, one undecided place each); before: kept 7,
    # words undecided 5 / masked 5, handwriting 7 kept, under 15: 4 kept 1 / 1, 15 to 40: 3 kept 4 / 4
    assert (report["kept"], report["guarded"]) == (11, GUARDED)
    assert report["words"] == {"decided": 2, "undecided": 9, "masked": 9}
    assert report["lexicon_floor"] == 5
    assert report["by_class"] == {                     # corrected 2026-12-03 (release 8): the guard's name
        "handwriting": _cell(11, {"character agreement under 0.75": 2}, 2, 9, 9),
        "junk": _cell(0, {"an empty read": 1, "repeat loop": 1, "length ratio": 1}, 0, 0, 0),
        "print": _cell(0, {"foreign letters": 1}, 0, 0, 0)}
    assert report["by_band"] == {
        "under 15": _cell(5, {"an empty read": 1, "foreign letters": 1, "length ratio": 1,
                              "character agreement under 0.75": 1},
                          2, 2, 2),
        "15 to 40": _cell(6, {"repeat loop": 1}, 0, 7, 7),
        "over 40": _cell(0, {"character agreement under 0.75": 1}, 0, 0, 0)}
    guarded = {x["line"]: x.get("guard") for x in report["lines"]}
    assert guarded[_label("w:g4")] == "length ratio"
    assert guarded[_label("w:g6")] == "character agreement under 0.75"


@WORDS_A
def test_undecided_first_keeps_the_first_reads_words_without_doubt(lexicon_setup, tmp_path, capsys):
    """labels: Doubtful parts of machine labels"""
    code, out, kept, report = _agree_run(lexicon_setup, capsys, "wf", "first", tmp_path)
    assert code == 0, out
    assert kept[_label("w:w3")]["text"] == g("deda Wavida kalakSi") and kept[_label("w:w3")]["doubt"] == []
    assert kept[_label("w:w5")]["text"] == g("erTi ori sami oTxi xuTi") and kept[_label("w:w5")]["doubt"] == []
    assert kept[_label("w:w1")]["text"] == g("deda da mama")                       # a decided place is decided
    assert all(r["doubt"] == [] for r in kept.values())
    # corrected 2026-12-03 (research's additions: four more undecided places); before: undecided 5
    assert report["words"] == {"decided": 2, "undecided": 9, "masked": 0}
    # corrected 2026-12-03 (release 8: the rule names A); before: without it
    assert kept[_label("w:w0")]["rule"] == ("words by lexicon made-up-words (count >= 5), character agreement at least "
                                            "0.75; undecided places as the first read (A, B)")
    # corrected 2026-12-03 (research: --undecided has no default); before: a run without it masked as the default
    code, out, kept, report = _agree_run(lexicon_setup, capsys, "wd", None, tmp_path)
    assert code == 2 and "--rule words needs --undecided mask|first: the owner's choice" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "wd").exists()


OUTSIDE = {"w:w7": [[7, 11]], "w:w8": [[4, 5]], "w:w9": [[5, 7]], "w:w10": [[0, 4]]}


@WORDS_A
@pytest.mark.parametrize("mode", ["mask", "first"])
def test_differences_outside_letter_runs_and_insertions_are_undecided_places(lexicon_setup, tmp_path, capsys, mode):
    """labels: Doubtful parts of machine labels

    Added 2026-12-03 (research): a year ("1863" / "1868") and a punctuation mark ("," / ".") are undecided places; an
    insertion is one undecided place, its doubt on the first read's word before it, or after it at the line's start;
    masked in mask mode; in first mode the first read's characters stay, unmasked, and the place is still counted."""
    code, out, kept, _ = _agree_run(lexicon_setup, capsys, f"wo_{mode}", mode, tmp_path)
    assert code == 0, out
    for line, doubt in OUTSIDE.items():
        row = kept[_label(line)]
        a = next(x[2] for x in PAIRS if x[0] == line)
        assert row["text"] == a, line                                            # the first read's characters
        assert row["doubt"] == (doubt if mode == "mask" else []), line
        assert row["words"] == {"decided": 0, "undecided": 1, "masked": 1 if mode == "mask" else 0}, line


@WORDS_A
def test_the_lexicon_lookup_is_exact_never_case_mapped(lexicon_setup, tmp_path, capsys):
    """labels: Labels are NFC and never case-mapped

    The Mtavruli word M("deda") case-folds to the lexicon's g("deda"); looked up as written it is not in the lexicon, so
    its place stays undecided (case-mapped, it would have been decided)."""
    code, out, kept, _ = _agree_run(lexicon_setup, capsys, "wc", "mask", tmp_path)
    assert code == 0, out
    row = kept[_label("w:w6")]
    assert row["words"] == {"decided": 0, "undecided": 1, "masked": 1} and row["text"].startswith(M("deda"))


def test_the_word_rule_needs_a_lexicon(lexicon_setup, capsys):
    """labels: Doubtful parts of machine labels"""
    _planted_read(lexicon_setup, "A", 0, PAIRS)
    _planted_read(lexicon_setup, "B", 1, PAIRS)
    # corrected 2026-12-03 (--undecided is now required too): given here, so only the lexicon is missing
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "wn", "--rule", "words", "--undecided",
                     "mask", "--config", str(lexicon_setup["config"]))
    assert code == 2 and "--rule words needs --lexicon NAME" in out, out
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "wn", "--lexicon", "made-up-words",
                     "--config", str(lexicon_setup["config"]))
    assert code == 2 and "--lexicon goes with --rule words" in out, out
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "wn", "--rule", "words", "--lexicon",
                     "made-up-words", "--config", str(lexicon_setup["config"]))           # added 2026-12-03
    assert code == 2 and "--rule words needs --undecided mask|first: the owner's choice" in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "wn").exists()


# --- (1) the lexicon input ------------------------------------------------------------------------------------------

@WORDS_A
def test_the_report_names_the_lexicon_its_file_sha256_and_licence(lexicon_setup, tmp_path, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    code, out, _, report = _agree_run(lexicon_setup, capsys, "wl", "mask", tmp_path)
    assert code == 0, out
    # corrected 2026-12-03 (research: the record carries its source); before: no source
    assert report["lexicon"] == {"name": "made-up-words", "file": "made_up_words.tsv",
                                 "sha256": lexicon_setup["sha256"], "licence": LICENCE, "source": SOURCE}


@WORDS_A
@pytest.mark.parametrize("case, message", [
    ("not listed", "lexicon other-words: not listed in lexicons.toml"),
    ("not registered", "lexicons: not registered in"),
    ("changed", "lexicons/made_up_words.tsv: sha256 {found} is not the one listed under made-up-words"),
    ("no licence", "lexicon made-up-words: no licence listed"),
    ("not NFC", "lexicons/made_up_words.tsv line 3: a word not NFC"),
    ("not word-tab-count", "lexicons/made_up_words.tsv line 2: not word<TAB>count"),
    # added 2026-12-03 (research): the owner's words that registered it
    ("no source", "lexicon made-up-words: no source (owner_words:<name>, the owner's words that registered it)"),
    ("no such words", "lexicon made-up-words rests on no owner's words (owner_words:missing-words: no such file)"),
    ("a decision", "lexicon made-up-words rests on no owner's words"),
])
def test_a_lexicon_not_registered_or_not_as_listed_is_refused(lexicon_setup, tmp_path, capsys, case, message):
    """labels: A labelling method comes with its whole list of changes"""
    setup, name = dict(lexicon_setup), "made-up-words"
    found = ""
    if case == "not listed":
        name = "other-words"
    if case == "not registered":
        setup["config"] = write_config(tmp_path / "ghtr_plain.toml", lexicon_setup["roots"], SAMPLE_INPUTS)
    if case == "changed":
        data = _tsv({**LEXICON, g("babua"): 9})
        lexicon_setup["put"](_tsv(LEXICON))
        (lexicon_setup["folder"] / "made_up_words.tsv").write_bytes(data)   # changed after it was listed
        found = hashlib.sha256(data).hexdigest()
    if case == "no licence":
        lexicon_setup["put"](_tsv(LEXICON), licence=None)
    if case == "not NFC":
        lexicon_setup["put"](_tsv({g("deda"): 30, g("mama"): 30, "cafe\u0301": 6}))
    if case == "not word-tab-count":
        lexicon_setup["put"](g("deda\t30\nmama 30\n").encode("utf-8"))
    if case == "no source":
        lexicon_setup["put"](_tsv(LEXICON), source=None)
    if case == "no such words":
        lexicon_setup["put"](_tsv(LEXICON), source="owner_words:missing-words")
    if case == "a decision":
        lexicon_setup["put"](_tsv(LEXICON), source="decision:D0001")
    _planted_read(setup, "A", 0, PAIRS)
    _planted_read(setup, "B", 1, PAIRS)
    # corrected 2026-12-03 (--undecided is now required): given, so the lexicon alone is refused; release 8: and
    # --min-agreement
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "wr", "--rule", "words", "--lexicon",
                     name, "--undecided", "mask", "--min-agreement", "0.75", "--config", str(setup["config"]))
    assert code == 2 and message.format(found=found) in out, out
    assert not (lexicon_setup["output_root"] / "labels-agree" / "wr").exists()


# --- (4) the language check ---------------------------------------------------------------------------------------

LANGUAGE = [  # (line, class, read A, read B): the reads agree, so every line is kept (exact rule)
    ("l:l1", "handwriting", g("gamarjoba megobaro"), g("gamarjoba megobaro")),  # 1.0
    ("l:l2", "handwriting", "Привет друг", "Привет друг"),  # Russian: 0.0
    ("l:l3", "print", "made-up words", "made-up words"),  # Latin: 0.0
    ("l:l4", "print", "12.03.1897", "12.03.1897"),  # a date: no letters
    ("l:l5", "handwriting", g("karTuli") + " abc", g("karTuli") + " abc"),  # 7 of 10: mixed
    ("l:l6", "handwriting", g("gamarjoba") + " x", g("gamarjoba") + " x"),  # 9 of 10: exactly 0.9, georgian
    ("l:l7", "handwriting", g("da") + " ab", g("da") + " ab"),  # 2 of 4: exactly 0.5, mixed
]


def test_every_line_is_tagged_by_its_share_of_georgian_letters_and_never_removed(sample_setup, capsys):
    """labels: Labels are NFC and never case-mapped"""
    from ghtr import agree

    _planted_read(sample_setup, "A", 0, LANGUAGE)
    _planted_read(sample_setup, "B", 1, LANGUAGE)
    code, out = _run(capsys, "labels", "agree", "--reads", "A,B", "--name", "lg",
                     "--config", str(sample_setup["config"]))
    assert code == 0, out
    folder = sample_setup["output_root"] / "labels-agree" / "lg"
    kept = [json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(kept) == len(LANGUAGE)                                            # a tag never removes a line
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    assert (agree.GEORGIAN_AT_LEAST, agree.MIXED_AT_LEAST) == (0.9, 0.5)
    assert report["language"]["thresholds"] == {"georgian": 0.9, "mixed": 0.5}
    assert report["language"]["counts"] == {"georgian": 2, "mixed": 2, "not georgian": 2, "no letters": 1}
    tags = {x["line"]: (x["language"], x["georgian_share"]) for x in report["lines"]}
    want = {"l:l1": ("georgian", 1.0), "l:l2": ("not georgian", 0.0), "l:l3": ("not georgian", 0.0),
            "l:l4": ("no letters", None), "l:l5": ("mixed", 0.7), "l:l6": ("georgian", 0.9), "l:l7": ("mixed", 0.5)}
    for line, (tag, share) in want.items():
        got_tag, got_share = tags[_label(line)]
        assert got_tag == tag, line
        assert got_share == (None if share is None else pytest.approx(share, abs=1e-6)), line
