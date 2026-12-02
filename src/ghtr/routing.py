"""Routing (spec routing): what each saved key is about.

A key is "<card>/<rest>". The rules are data (routes.toml in this package): one rule per card, naming the target its saves
are about and the parts of <rest>. A save on a line or test line is attached to that line; an answer there becomes the
owner's text of the line on the cut it was typed on (the latest by UTC time, then ledger order). Saves on documents and
card questions are recorded as card answers and never applied: only a decision record changes data. A save no rule
explains is unrouted, with its reason; it is counted, never applied and never dropped.
"""
import tomllib
from dataclasses import dataclass, field
from importlib.resources import files

TARGETS = ("line", "test line", "document", "card question", "unrouted")
LINE_TARGETS = ("line", "test line")


class RulesError(Exception):
    pass


def load_rules():
    """The package's route rules: card -> {"target", "parts"}."""
    rules = tomllib.loads(files("ghtr").joinpath("routes.toml").read_text(encoding="utf-8"))
    for card, rule in rules.items():
        if rule.get("target") not in TARGETS[:-1] or not rule.get("parts"):
            raise RulesError(f"routes.toml: card {card!r} needs a target from {TARGETS[:-1]} and its parts")
    return rules


def unrouted(card, reason):
    return {"target": "unrouted", "card": card, "reason": reason}


def route(key, rules):
    """A key -> {"target", "card", "about"}, or {"target": "unrouted", "card", "reason"}."""
    card, sep, rest = key.partition("/")
    if not sep:
        return unrouted(None, f"no card in key {key!r}")
    if card not in rules:
        return unrouted(card, f"no route for card {card!r}")
    parts = rules[card]["parts"]
    if rules[card].get("rest") == "whole":          # the rest is one value (a line id may hold slashes)
        if not rest:
            return unrouted(card, f"{card}: expected {'/'.join(parts)}, got {rest!r}")
        return {"target": rules[card]["target"], "card": card, "about": rest}
    if len(rest.split("/")) != len(parts) or not all(rest.split("/")):
        return unrouted(card, f"{card}: expected {'/'.join(parts)}, got {rest!r}")
    return {"target": rules[card]["target"], "card": card, "about": rest}


def untested_rules(rules, examples):
    """The cards that have a rule but no example key."""
    tested = {key.partition("/")[0] for key in examples}
    return sorted(card for card in rules if card not in tested)


@dataclass
class Routing:
    lines: dict = field(default_factory=dict)          # line -> its saves, in time order
    test_lines: dict = field(default_factory=dict)     # test line -> its saves, in time order
    owner_texts: dict = field(default_factory=dict)    # (line, cut) -> the latest answer on that cut
    card_answers: list = field(default_factory=list)   # {"route", "record"} for documents and card questions
    unrouted: list = field(default_factory=list)       # (record, reason)
    counts: dict = field(default_factory=lambda: dict.fromkeys(TARGETS, 0))


def resolve(records, rules, cut_by_rule=None):
    """Route every record. An answer must name its cut, except an imported one and one on a line `cut_by_rule(key)`
    names (an old-test line): the catalogue's rule gives those their cut."""
    out = Routing()
    for record in sorted(records, key=lambda r: (r["utc"], r["n"])):
        where = route(record["key"], rules)
        is_answer = record["kind"] == "answer"
        imported = str(record["fields"].get("imported_from", "")).startswith("old ledger")   # its cut: catalogue rule
        if where["target"] in LINE_TARGETS and is_answer and "cut" not in record["fields"] and not imported and \
                not (cut_by_rule and cut_by_rule(record["key"])):
            where = unrouted(where["card"], f"{record['key']}: an answer without its cut")
        out.counts[where["target"]] += 1
        if where["target"] == "unrouted":
            out.unrouted.append((record, where["reason"]))
        elif where["target"] in LINE_TARGETS:
            saves = out.lines if where["target"] == "line" else out.test_lines
            saves.setdefault(where["about"], []).append(record)
            if is_answer:
                out.owner_texts[(where["about"], record["fields"].get("cut"))] = record
        else:
            out.card_answers.append({"route": where, "record": record})
    return out
