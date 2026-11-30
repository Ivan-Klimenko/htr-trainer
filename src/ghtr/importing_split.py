"""The split import (spec catalogue, test-sets, document-tags), step c1: roles, document tags and the teacher draw from
the old project's role records, each a registered copy (`import/import.toml`, checked by importing.inputs).

Records and the role each gives, in order of precedence: the current test version's line list (a document with any
line there, held-out groups included, is test, whole; its "teacher" part is the fixed draw, its "veto" part the veto
set); the teacher pages (teacher test); the sealed page test (test); the validation and development lists; the last
approved training mix (training). A document in two records keeps the first role in that order and is listed as a
conflict; the old catalogue's roles are a cross-check only. A document no record places is held out (excluded, its
source saying why) and listed for the owner: never training by default. Documents taken out by language get their
script tag. Every row cites an import decision record naming its old record. A dry run writes under the output root;
`apply_split` writes the split, tags, draw and decisions into the records root once.
"""
import hashlib
import json
import tomllib
from pathlib import Path

from .importing import inputs
from .script import script_of
from . import release
from .roots import existing_run, records_home, run_folder, write_record

ORDER = (("test_version", "test"), ("teacher_pages", "teacher test"), ("sealed_pages", "test"),
         ("validation_docs", "validation"), ("dev_docs", "development"), ("dev_pages", "development"),
         ("training_mix", "training"), ("teacher_training", "teacher training"))
SCRIPTS = {"German": "Latin", "English": "Latin", "French": "Latin", "Russian": "Cyrillic", "Latin": "Latin",
           "Cyrillic": "Cyrillic", "other": "other"}
TEST_CLASS = ("test", "teacher test")      # two tests' memberships of one document are a note, not a conflict
UNPLACED = ("no old record gives this document a role; held out until the owner decides (written by the import, "
            "not an owner decision)")


class SplitImportError(Exception):
    pass


def read_record(path):
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(x) for x in text.splitlines() if x.strip()]
    return json.loads(text)


TEACHER_PARTS = ("teacher", "veto")


def document_of_key(line):
    """The document a line key names: a bare document number, or the part after a card family (<family>__<doc>__...)."""
    parts = [p for p in str(line or "").split("__") if p]
    if len(parts) == 1:
        return parts[0]
    if len(parts) >= 2:
        return parts[1]
    return None


def with_document(row):
    """A test row with its document: as recorded, or from its line key; a row whose key names none stops the import."""
    if row.get("doc"):
        return row
    doc = document_of_key(row.get("line"))
    if not doc:
        raise SplitImportError(f"a test row names no document (line {row.get('line')!r}, part {row.get('part')!r})")
    return {**row, "doc": doc, "doc_from": "its line key"}


def docs_of(name, data):
    """The documents a record places; the test version places a document unless all its rows are the teacher's
    draw or veto rows (those documents are the teacher's, placed by the teacher pages)."""
    if name == "test_version":
        return sorted({row["doc"] for row in data if row.get("part") not in TEACHER_PARTS})
    return sorted(data)


def decision(name, path, words):
    """An import decision: written by the import, pending until the owner approves the imported lists."""
    return {"id": f"IMP-{name}", "decision": f"roles imported from the old project's {name}",
            "words": f"{words} (old record {path.name})", "by": "the import, not the owner", "pending": True}


def dry_run(cfg, name, now):
    """Build the proposed split, tags, teacher draw and decisions; write them and the owner's short lists under the
    output root; -> the summary."""
    found = inputs(cfg)
    data = {key: read_record(path) for key, path in found.items() if key != "owner_ledger"}
    if "test_version" in data:
        data["test_version"] = [with_document(row) for row in data["test_version"]]
    roles, conflicts, notes, decisions = {}, [], [], {}
    for record, role in ORDER:
        if record not in data:
            continue
        decisions[record] = decision(record, found[record], f"each document of this record is {role}")
        for doc in docs_of(record, data[record]):
            if doc in roles:
                if roles[doc]["role"] != role:
                    entry = {"doc": doc, "kept": roles[doc]["role"], "also": role,
                             "why": f"in the {label(roles[doc]['record'])} and in the {label(record)}"}
                    (notes if roles[doc]["role"] in TEST_CLASS and role in TEST_CLASS else conflicts).append(entry)
                continue
            roles[doc] = {"role": role, "record": record}
    for doc in sorted({row["doc"] for row in data.get("test_version", []) if row.get("part") in TEACHER_PARTS}):
        if doc not in roles:                     # a page only the teacher's draw or veto rows name: the teacher's
            roles[doc] = {"role": "teacher test", "record": "test_version"}
    tags = {}
    for doc, language in sorted(data.get("language_drop", {}).items()):
        decisions.setdefault("language_drop", decision("language_drop", found["language_drop"],
                                                       "documents taken out by language (owner 2026-11-30)"))
        tags[doc] = {"script": SCRIPTS.get(language, "other"), "source": "decision:IMP-language_drop"}
    for doc, row in sorted(data.get("kind_tags", {}).items()):         # the owner's own page-level taps (e.g. printed)
        decisions.setdefault("kind_tags", decision("kind_tags", found["kind_tags"],
                                                   "document kinds the owner set by their own exclusion taps"))
        tags.setdefault(doc, {"script": "Georgian", "source": "decision:IMP-kind_tags"})
        tags[doc]["kind"] = row["kind"]
    seen_rows = data.get("documents_seen", {})
    seen = sorted(set(seen_rows) | set(tags))
    no_record = [doc for doc in seen if doc not in roles]
    if no_record:
        decisions["unplaced"] = {"id": "IMP-unplaced", "decision": "documents no old record places", "words": UNPLACED,
                                 "by": "the import, not the owner", "pending": True}
    for doc in no_record:
        roles[doc] = {"role": "excluded", "record": "unplaced"}
    for doc, old in sorted(data.get("old_catalogue_roles", {}).items()):
        if doc in roles and roles[doc]["role"] != old:
            conflicts.append({"doc": doc, "kept": roles[doc]["role"], "also": old,
                              "why": "the old catalogue gives another role (a cross-check, not a source)"})
    per_record = {record: len(docs_of(record, data[record])) for record, _ in ORDER if record in data}
    for record, _ in ORDER:
        own = [d for d in docs_of(record, data.get(record, [])) if roles.get(d, {}).get("record") == record]
        if record in data and per_record[record] and not own:
            notes.append({"record": label(record), "why": f"the {label(record)} adds no documents of its own: all its "
                                                          f"{per_record[record]} have a higher role"})
    proposals = tag_proposals(data, tags, roles, seen_rows)
    rows = data.get("test_version", [])
    draw = [r["line"] for r in rows if r.get("part") == "teacher"]
    veto = [r["line"] for r in rows if r.get("part") == "veto"]
    folder = run_folder(cfg, "import-split", name)
    (folder / "decisions").mkdir()
    for record, d in decisions.items():
        (folder / "decisions" / f"{d['id']}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n",
                                                             encoding="utf-8")
    (folder / "split.toml").write_text(split_text({doc: {"role": r["role"], "source": f"decision:{decisions[r['record']]['id']}"}
                                                   for doc, r in roles.items()}), encoding="utf-8")
    tag_rows = [f'[documents."{doc}"]\nscript = "{t["script"]}"\n' + (f'kind = "{t["kind"]}"\n' if t.get("kind") else "")
                + f'source = "{t["source"]}"\n' for doc, t in sorted(tags.items())]
    (folder / "document_tags.toml").write_text("\n".join(tag_rows), encoding="utf-8")
    (folder / "teacher_draw.json").write_text(json.dumps({"decision": "IMP-test_version", "lines": draw}, indent=1)
                                              + "\n", encoding="utf-8")
    (folder / "conflicts.jsonl").write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in conflicts),
                                            encoding="utf-8")
    leak = sorted(c["doc"] for c in conflicts if c["kept"] == "test" and c["also"] == "training")
    with_texts = [(doc, seen_rows.get(doc, {})) for doc in no_record if seen_rows.get(doc, {}).get("owner_texts")]
    summary = {"roles": counts(roles), "conflicts": conflicts, "no_record": no_record, "draw": draw, "veto": veto,
               "tags": {doc: t["script"] for doc, t in tags.items()}, "leak": leak, "unplaced_with_texts": with_texts,
               "per_record": per_record, "proposals": proposals, "notes": notes}
    (folder / "owner.txt").write_text(owner_text(summary), encoding="utf-8")
    return summary


def tag_proposals(data, tags, roles, seen_rows):
    """Script tags a machine proposed (the old tagger) for documents the owner has not decided: never tags until the
    owner taps them. Each with its evidence, the new script function's verdict over the owner's texts of the document
    (the old tagger counted Roman numerals as Latin), and what stays in the Georgian sets meanwhile."""
    out = []
    texts = data.get("owner_texts", {})
    for doc, row in sorted(data.get("tag_proposals", {}).items()):
        if doc in tags:
            continue                                         # the owner decided it: a tag, not a proposal
        verdicts = {}
        for text in texts.get(doc, []):
            v = script_of(text)
            verdicts[v] = verdicts.get(v, 0) + 1
        seen = seen_rows.get(doc, {})
        out.append({"doc": doc, "proposed": row["script"], "evidence": row.get("evidence", ""),
                    "new_function": dict(sorted(verdicts.items())), "role": roles.get(doc, {}).get("role"),
                    "lines": seen.get("lines", 0), "owner_texts": seen.get("owner_texts", 0)})
    return out


def label(record):
    return {"test_version": "test version", "training_mix": "training mix", "teacher_pages": "teacher pages",
            "sealed_pages": "sealed page test", "validation_docs": "validation list",
            "dev_docs": "reader development list", "dev_pages": "cutter development pages",
            "teacher_training": "teacher training pages", "language_drop": "language drop"}.get(record, record)


def counts(roles):
    out = {}
    for r in roles.values():
        out[r["role"]] = out.get(r["role"], 0) + 1
    return out


def owner_text(summary):
    order = ("test", "teacher test", "validation", "development", "training", "teacher training", "excluded")
    leak = summary["leak"]
    lines = [f"documents both in the current test and in the last approved training set: {len(leak)}"
             + (f" ({', '.join(leak)})" if leak else "")]                    # first, every time, even when 0
    if summary["unplaced_with_texts"]:
        lines.append("documents no old record places that carry your texts: " + ", ".join(
            f"{doc} ({row.get('lines', 0)} lines, {row['owner_texts']} text{'s' if row['owner_texts'] > 1 else ''})"
            for doc, row in summary["unplaced_with_texts"]))
    lines.append("documents by role: " + ", ".join(f"{role} {summary['roles'][role]}" for role in order
                                                    if role in summary["roles"]))
    lines.append("documents per record: " + ", ".join(f"{label(r)} {n}" for r, n in summary["per_record"].items()))
    lines.append(f"teacher draw: {len(summary['draw'])} rows; veto set: {len(summary['veto'])} rows")
    if summary["proposals"]:
        p = summary["proposals"]
        placed = [x for x in p if x["role"] not in (None, "excluded")]
        lines.append(f"tag proposals by the old tagger, not yet yours: {len(p)} documents, "
                     f"{sum(x['lines'] for x in p)} lines, {sum(x['owner_texts'] for x in p)} with your text; "
                     f"{len(placed)} of them have a role, so only those stay in the Georgian sets until you tap them; "
                     f"the other {len(p) - len(placed)} are in no set now (no record places them), and a tag matters "
                     "only if they are given a role")
        lines += [f"  proposal: {x['doc']} {x['proposed']} (role {x['role']}; new function on your texts: "
                  f"{x['new_function'] or 'no texts'})" for x in p]
    lines.append("tags: " + (", ".join(f"{doc} {script}" for doc, script in summary["tags"].items()) or "none"))
    lines += [f"conflict: {c['doc']} kept {c['kept']}, also {c['also']} ({c['why']})" for c in summary["conflicts"]]
    lines += [f"note: {n['doc']} is {n['kept']} and also {n['also']} ({n['why']})" if "doc" in n else f"note: {n['why']}"
              for n in summary["notes"]]
    if summary["no_record"]:
        lines.append("documents no old record places (held out until you decide): " + ", ".join(summary["no_record"]))
    return "\n".join(lines) + "\n"


def owner_placed(folder, words, via, owner_lists):
    """The owner's lists for the documents no record places, checked by sha256: {doc: role} and their decisions."""
    split_text = (folder / "split.toml").read_text(encoding="utf-8")
    unplaced = {doc for doc, row in tomllib.loads(split_text).get("documents", {}).items()
                if row["source"] == "decision:IMP-unplaced"}
    docs, decisions = {}, []
    for kind, role, decision in (("held", "held", "documents held by the owner to look at closely"),
                                 ("training", "training", "documents no record placed, made training by the owner")):
        if kind not in owner_lists:
            continue
        path, approved = owner_lists[kind]
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != approved:
            raise SplitImportError(f"the {kind} list {path} differs from the approved list (sha256 {approved})")
        for doc in [x.strip() for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]:
            if doc in docs:
                raise SplitImportError(f"{doc} is in both the held and the training list")
            if doc not in unplaced:
                raise SplitImportError(f"{doc} is not among the documents no record places")
            docs[doc] = role
        decisions.append({"id": f"IMP-owner_{kind}", "decision": decision, "words": words, "lists": {kind: approved},
                          "by": f"the owner (words relayed by {via})", "approved": {"words": words, "via": via},
                          "pending": False})
    return docs, decisions


def split_text(rows):
    """The split as a records file, written from data: {document: {"role", "source"}}, sorted by document; an empty
    document name is never written."""
    if any(not str(doc).strip() for doc in rows):
        raise SplitImportError("an empty document name; nothing is written")
    q = lambda v: json.dumps(v, ensure_ascii=False)   # noqa: E731  (a JSON string is a TOML basic string)
    return "# Imported from the old project's role records (c1).\n\n" + "\n".join(
        f"[documents.{q(doc)}]\nrole = {q(row['role'])}\nsource = {q(row['source'])}\n" for doc, row in sorted(rows.items()))


def with_owner_places(path, placed):
    """The dry run's split read as data, each owner-placed document given its role and the owner's decision."""
    rows = {doc: dict(row) for doc, row in tomllib.loads(Path(path).read_text(encoding="utf-8"))["documents"].items()}
    for doc, role in placed.items():
        rows[doc] = {"role": role, "source": f"decision:IMP-owner_{'held' if role == 'held' else 'training'}"}
    return split_text(rows)


def apply_split(cfg, name, words, via, owner_lists=None):
    """Write the dry run's split, tags, draw and decisions into the records root, once, with the owner's words
    approving the imported lists. The documents no record places stay held out under the import's pending decision,
    except those the owner's lists place (owner_lists: {"held" | "training": (path, approved sha256)})."""
    release.require("applying the imported split", cfg=cfg)
    folder = existing_run(cfg, "import-split", name)
    if not words or not words.strip():
        raise SplitImportError("applying the imported split needs the owner's words approving the lists")
    if records_home(cfg, "split.toml").exists():
        raise SplitImportError("the records already hold a split; a change goes by decision, not by a second import")
    placed, owner_decisions = owner_placed(folder, words, via, owner_lists or {})
    for path in sorted((folder / "decisions").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["id"] != "IMP-unplaced":
            data["approved"] = {"words": words, "via": via}
            data["pending"] = False
        write_record(records_home(cfg, "decisions") / path.name,
                     (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    for data in owner_decisions:
        write_record(records_home(cfg, "decisions") / f"{data['id']}.json",
                     (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    for file in ("document_tags.toml", "teacher_draw.json"):
        write_record(records_home(cfg, file), (folder / file).read_bytes())
    write_record(records_home(cfg, "split.toml"), with_owner_places(folder / "split.toml", placed).encode("utf-8"))
