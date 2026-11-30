"""Sources that rest on the owner (2026-12-01): a choice that changes what trains rests on an owner's decision (a
decision record carrying the owner's words) or on the owner's own words (owner_words:<name>, a file in
records/owner_words), and then it is pending their review. A session's record is never such a source."""
import json

from .roots import records_home

OWNER_WORDS = "owner_words:"


class OwnerSourceError(Exception):
    pass


def owner_words_file(cfg, name):
    return records_home(cfg, "owner_words") / f"{name}.txt"


def pending_or_none(cfg, what, source, words_only=False):
    """-> {"what", "rests_on"} for a source resting on the owner's words (pending), None for an owner's decision;
    anything else is refused. With words_only, only the owner's words themselves are accepted."""
    source = str(source or "")
    if source.startswith(OWNER_WORDS):
        if not owner_words_file(cfg, source[len(OWNER_WORDS):]).is_file():
            raise OwnerSourceError(f"{what} rests on no owner's words ({source}: no such file)")
        return {"what": what, "rests_on": source}
    if not words_only and source.startswith("decision:"):
        path = records_home(cfg, "decisions") / f"{source.split(':', 1)[1]}.json"
        if path.is_file() and str(json.loads(path.read_text(encoding="utf-8")).get("words", "")).strip():
            return None
    raise OwnerSourceError(f"{what} rests on no owner's words")
