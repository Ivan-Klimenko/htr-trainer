"""The split (spec catalogue): which documents are not plain training, each with the decision or ledger record that put
it there. A document not listed is training. A document enters or leaves the test rows only by a new decision."""
import json
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .script import SCOPE

ROLES = ("training", "test", "test candidate", "development", "validation", "teacher test", "teacher training",
         "excluded", "held")
HELD_REASON = "held by the owner to look at closely"     # role "held": only an owner's decision sets it
TEST_ROLES = ("test", "test candidate", "teacher test")
TRAINING_ROLES = ("training", "teacher training")          # the one list of roles whose lines train
VALIDATION_ROLES = ("validation",)                         # the one list of roles whose lines validate
SOURCE = re.compile(r"^(decision):(\S+)$|^(ledger):(\d+)$")


class SplitError(Exception):
    pass


NOT_IN_SPLIT = "not in the split"     # the role of a real document's lines when the split does not name it (never trains)


@dataclass(frozen=True)
class Split:
    rows: dict            # document -> {"role", "source"}
    unlisted: frozenset = frozenset()    # real documents the split does not name: refused, listed (owner 2026-12-01)

    def role(self, doc):
        if doc in self.rows:
            return self.rows[doc]["role"]
        return NOT_IN_SPLIT if doc in self.unlisted else "training"


def check_source(doc, source, decisions_dir, ledger_count):
    if not source:
        raise SplitError(f"{doc}: no source")
    m = SOURCE.match(source)
    if not m:
        raise SplitError(f"{doc}: source {source!r} is neither decision:<id> nor ledger:<n>")
    if m[1] and not (Path(decisions_dir) / f"{m[2]}.json").is_file():
        raise SplitError(f"{doc}: decision {m[2]} not found")
    if m[3] and not 1 <= int(m[4]) <= ledger_count:
        raise SplitError(f"{doc}: ledger record {m[4]} not found")


def not_the_owners(source, decisions_dir):
    """Who wrote a decision, when it is not the owner's: a record written by the import (or any session) and not
    approved by the owner's words. -> that author, or None for an owner's decision or a ledger record."""
    m = SOURCE.match(source or "")
    if not m or not m[1]:
        return None
    path = Path(decisions_dir) / f"{m[2]}.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    by = data.get("by")
    if by and not data.get("approved"):
        return by
    return None


OWNER_PREFIX = "IMP-owner_"       # decisions written from the owner's words relayed by a session


def check_owner_words(source, decisions_dir):
    """An IMP-owner_* decision counts as the owner's only with the owner's words in it."""
    m = SOURCE.match(source or "")
    if not m or not m[1] or not m[2].startswith(OWNER_PREFIX):
        return
    data = json.loads((Path(decisions_dir) / f"{m[2]}.json").read_text(encoding="utf-8"))
    if not str((data.get("approved") or {}).get("words") or "").strip():
        raise SplitError(f"{m[2]}: an owner's decision without the owner's words")


def load(path, decisions_dir, ledger_count):
    with Path(path).open("rb") as f:
        documents = tomllib.load(f).get("documents", {})
    rows = {}
    for doc, row in documents.items():
        if row.get("role") not in ROLES:
            raise SplitError(f"{doc}: unknown role {row.get('role')!r}")
        check_source(doc, row.get("source"), decisions_dir, ledger_count)
        check_owner_words(row["source"], decisions_dir)
        author = not_the_owners(row["source"], decisions_dir)
        if author and row["role"] != "excluded":                # only holding a document out may rest on it
            raise SplitError(f"{doc}: source {row['source']} was written by {author}; it cannot set the role "
                             f"{row['role']}")
        rows[doc] = {"role": row["role"], "source": row["source"]}
    return Split(rows)


def check_change(before, after):
    """A document entering or leaving the test rows needs a new decision as its source."""
    if before is None:
        return
    for doc in sorted(set(before.rows) | set(after.rows)):
        was, now = before.role(doc) in TEST_ROLES, after.role(doc) in TEST_ROLES
        if was == now:
            continue
        source = after.rows.get(doc, {}).get("source", "")
        new_decision = source.startswith("decision:") and source != before.rows.get(doc, {}).get("source")
        if not new_decision:
            raise SplitError(f"{doc} {'enters' if now else 'leaves'} the test rows without "
                             f"{'a' if now else 'a new'} decision")


def from_record(rows):
    """The split as a build record kept it (already checked when that build ran)."""
    return Split({doc: dict(row) for doc, row in json.loads(json.dumps(rows)).items()})


SCRIPTS = tuple(SCOPE["groups"]) + ("mixed",)


EXEMPTIONS = ("document guard",)               # release 23: a document the owner exempts from `labels agree`'s document guard
KINDS = ("handwritten", "typed", "printed")     # a document's kind; typed and printed documents leave Georgian sets


def load_tags(path, decisions_dir, ledger_count):
    """Document tags (records file, changed only by decisions): document -> {"script", "kind", "source"} (and "exempt"
    when the owner exempted it: release 23); no file, no tags."""
    if not Path(path).is_file():
        return {}
    with Path(path).open("rb") as f:
        documents = tomllib.load(f).get("documents", {})
    tags = {}
    for doc, row in documents.items():
        if row.get("script") not in SCRIPTS:
            raise SplitError(f"{doc}: unknown script {row.get('script')!r}")
        if row.get("kind") not in (None,) + KINDS:
            raise SplitError(f"{doc}: unknown kind {row.get('kind')!r}")
        if row.get("exempt") not in (None,) + EXEMPTIONS:
            raise SplitError(f"{doc}: unknown exemption {row.get('exempt')!r}")
        check_source(doc, row.get("source"), decisions_dir, ledger_count)
        author = not_the_owners(row["source"], decisions_dir)
        if author:
            raise SplitError(f"{doc}: tag source {row['source']} was written by {author}; a tag needs the owner's "
                             "decision")
        tags[doc] = {"script": row["script"], "kind": row.get("kind"), "source": row["source"]}
        if row.get("exempt"):
            tags[doc]["exempt"] = row["exempt"]
    return tags


ALIASES = "document_aliases.toml"     # records: a document folder named by a title -> the document's number


def load_aliases(path, decisions_dir, ledger_count):
    """Document aliases (records file, owner's decisions; 2026-12-01: a title-named document is named by its number,
    carried as an alias, files not renamed): folder name -> document name; no file, no aliases."""
    if not Path(path).is_file():
        return {}
    with Path(path).open("rb") as f:
        documents = tomllib.load(f).get("documents", {})
    aliases = {}
    for folder, row in documents.items():
        check_source(folder, row.get("source"), decisions_dir, ledger_count)
        author = not_the_owners(row["source"], decisions_dir)
        if author:
            raise SplitError(f"{folder}: alias source {row['source']} was written by {author}; an alias needs the "
                             "owner's decision")
        number = str(row.get("number") or "").strip()
        if not number or "/" in number:
            raise SplitError(f"{folder}: an alias names no document number")
        aliases[folder] = number
    return aliases


def document_of(name, aliases):
    """The document a page or layout name belongs to: its folder, or the folder's alias."""
    folder = name.split("/")[0]
    return aliases.get(folder, folder)
