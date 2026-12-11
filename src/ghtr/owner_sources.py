"""Sources that rest on the owner (2026-12-01): a choice that changes what trains rests on an owner's decision (a
decision record carrying the owner's words) or on the owner's own words (owner_words:<name>, a file in
records/owner_words), and then it is pending their review. A session's record is never such a source."""
import json
import re
from pathlib import Path

from .roots import records_home

OWNER_WORDS = "owner_words:"


class OwnerSourceError(Exception):
    pass


PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def owner_words_file(cfg, name):
    return records_home(cfg, "owner_words") / f"{name}.txt"


def require_words(cfg, name, what, error=OwnerSourceError):
    """The one check of the owner's words (release 33): a plain name of a file in records/owner_words holding words.
    -> its source string "owner_words:<name>"; else `error` ("<what> rests on no owner's words (...)")."""
    name = "" if name is None else str(name)
    if not name:
        why = "no name given"
    elif not PLAIN_NAME.fullmatch(name) or ".." in name:
        why = f"{name}: not a plain name"
    elif not owner_words_file(cfg, name).is_file():
        why = f"{name}: no such file in records/owner_words"
    else:
        words_text(owner_words_file(cfg, name), what, error, shown=name)
        return f"{OWNER_WORDS}{name}"
    raise error(f"{what} rests on no owner's words ({why})")


def words_text(path, what, error=OwnerSourceError, shown=None):
    """The owner's words in a file given by its path (the import's --words-file): the same check's refusals for a
    missing or empty file. -> the text."""
    if not path:
        raise error(f"{what} rests on no owner's words (no file given)")
    shown = shown or str(path)
    try:
        text = Path(path).read_bytes().decode("utf-8")
    except FileNotFoundError:
        raise error(f"{what} rests on no owner's words ({shown}: no such file)") from None
    except (OSError, UnicodeDecodeError) as e:
        raise error(f"{what} rests on no owner's words ({shown}: unreadable: {e})") from None
    if not text.strip():
        raise error(f"{what} rests on no owner's words ({shown}: the file holds no words)")
    return text


def pending_or_none(cfg, what, source, words_only=False):
    """-> {"what", "rests_on"} for a source resting on the owner's words (pending), None for an owner's decision;
    anything else is refused. With words_only, only the owner's words themselves are accepted."""
    source = str(source or "")
    if source.startswith(OWNER_WORDS):
        require_words(cfg, source[len(OWNER_WORDS):], what)
        return {"what": what, "rests_on": source}
    if not words_only and source.startswith("decision:"):
        path = records_home(cfg, "decisions") / f"{source.split(':', 1)[1]}.json"
        if path.is_file() and str(json.loads(path.read_text(encoding="utf-8")).get("words", "")).strip():
            return None
    raise OwnerSourceError(f"{what} rests on no owner's words")
