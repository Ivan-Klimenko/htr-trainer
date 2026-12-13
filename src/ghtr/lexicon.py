"""Lexicons (spec labels): word lists the word rule of the agreement filter decides by, a registered data input.

The records file `lexicons.toml` lists each lexicon by name: its file in the data root's `lexicons` folder, the file's
sha256, its licence, and its source, the owner's words that registered it (`owner_words:<name>`, a file in
records/owner_words). The file holds "word<TAB>count" per line, each word NFC. A lexicon not listed, a folder not
registered, a changed file, a lexicon without a licence or without the owner's words, a line not in that form and a word
not NFC are refused by name. Words are looked up exactly as written (NFC), never case-mapped.
"""
import hashlib
import tomllib
import unicodedata

from .owner_sources import OwnerSourceError, pending_or_none
from .roots import check_input, records_home

RECORDS = "lexicons.toml"
FLOOR = 5                               # a word counts as in the lexicon from this count up (the word rule's floor)


class LexiconError(Exception):
    pass


def load(cfg, name):
    """-> (words: {word: count}, its record {name, file, sha256, licence, source}), every check passed."""
    path = records_home(cfg, RECORDS)
    listed = tomllib.loads(path.read_text(encoding="utf-8")).get("lexicons", {}) if path.is_file() else {}
    if name not in listed:
        raise LexiconError(f"lexicon {name}: not listed in {RECORDS}")
    row = listed[name]
    folder = check_input(cfg, "lexicons", "read")
    source = row.get("source")
    if not source:
        raise LexiconError(f"lexicon {name}: no source (owner_words:<name>, the owner's words that registered it)")
    try:
        pending_or_none(cfg, f"lexicon {name}", source, words_only=True)
    except OwnerSourceError as e:
        raise LexiconError(str(e)) from None
    if not row.get("licence"):
        raise LexiconError(f"lexicon {name}: no licence listed")
    file = row.get("file", "")
    data = (folder / file).read_bytes()
    found = hashlib.sha256(data).hexdigest()
    if found != row.get("sha256"):
        raise LexiconError(f"lexicons/{file}: sha256 {found} is not the one listed under {name}")
    return parse(data, file), {"name": name, "file": file, "sha256": found, "licence": row["licence"], "source": source}


def parse(data, file):
    """A lexicon file's bytes -> {word: count}; a line not word<TAB>count or a word not NFC is refused by name."""
    words = {}
    try:
        text_all = data.decode("utf-8")
    except UnicodeDecodeError:
        raise LexiconError(f"lexicons/{file}: not UTF-8") from None
    for number, text in enumerate(text_all.splitlines(), 1):
        if not text.strip():
            continue
        word, tab, count = text.partition("\t")
        if not tab or not word or "\t" in count or not count.strip().isdigit():
            raise LexiconError(f"lexicons/{file} line {number}: not word<TAB>count")
        if unicodedata.normalize("NFC", word) != word:
            raise LexiconError(f"lexicons/{file} line {number}: a word not NFC")
        words[word] = words.get(word, 0) + int(count)
    return words
