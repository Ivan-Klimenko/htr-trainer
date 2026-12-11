"""The production desk (change production-desk, release 31; owner 2026-12-11: records/owner_words/
2026-12-11-production-desk.txt, "go, keep the old desk link. We should remember that the htr desk is not the replacement
of the experiment cards").

The whole desk by commands, around desk.py's tested functions: hints (a model reads every catalogue line's current
picture), a build into <output>/desk/<name>/ with the sha256 of every page file, the render record of the files it read,
the publish set for the one desk page (records/desk_page.toml), and a record per published version
(records/desk_versions/<NNNN>.json) that the next build compares against. Publishing itself is the agent's tool step:
exactly the files of the publish set, to the page the set names.
"""
import hashlib
import json
import tomllib
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path

from . import catalogue, desk, ledger, reading, release, testset
from .owner_sources import owner_words_file
from .roots import create_record, existing_run, latest_run, planned_run, records_home, run_folder

PAGE_RECORD = "desk_page.toml"
VERSIONS = "desk_versions"
TEMPLATE_FILES = (("desk_page", "index.html"), ("desk_page", "store.js"), ("desk_page", "desk.js"),
                  ("desk_cards.toml",), ("routes.toml",))
DeskError = desk.DeskError


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def latest_catalogue(cfg):
    last = latest_run(cfg, "catalogue")
    if last is None:
        raise DeskError("catalogue: no build yet; the desk is built from the latest catalogue build")
    return last, catalogue.read_build(last)


# --- Hints ------------------------------------------------------------------------------------------------------------

def make_hints(cfg, model_run, name):
    """Every catalogue line's current picture read by a trained model or a soup -> <output>/desk-hints/<name>/."""
    last, built = latest_catalogue(cfg)
    model, _view, _says, extra = reading.model_of(cfg, model_run)
    hints = desk.make_hints(model, built, cfg)
    folder = run_folder(cfg, "desk-hints", name)
    _write_json(folder / "hints.json", hints)
    record = {"name": name, "model_sha256": model.hash(), "model": getattr(model, "name", None), **extra,
              "train_run": str(model_run), "catalogue": last.name, "lines": len(hints), "package": release.stamp(),
              "made_at": datetime.now(timezone.utc).isoformat()}
    _write_json(folder / "hints_record.json", record)
    return record


def hints_job(cfg, name, model_args, ghtr, config):
    """The queue job that makes hints NAME: kind "reading", one step, its hints.json named as what it writes."""
    return {"name": f"desk-hints-{name}", "kind": "reading", "version": release.stamp(),
            "steps": [{"name": "hints", "command": [ghtr, "desk", "hints", *model_args, "--name", name,
                                                    "--config", config],
                       "writes": [str(planned_run(cfg, "desk-hints", name) / "hints.json")]}]}


# --- Build ------------------------------------------------------------------------------------------------------------

def versions(cfg):
    folder = records_home(cfg, VERSIONS)
    return sorted(folder.glob("[0-9][0-9][0-9][0-9].json")) if folder.is_dir() else []


def newest_version(cfg):
    found = versions(cfg)
    return _json(found[-1]) if found else None


def template_sha():
    root = files("ghtr")
    return _sha(b"".join(root.joinpath(*parts).read_bytes() for parts in TEMPLATE_FILES))


def package_stamp():
    return release.stamp()


def pictures_sha(pictures):
    """One hash over the desk's pictures: each served path and its bytes, in path order."""
    h = hashlib.sha256()
    for rel in sorted(pictures):
        h.update(rel.encode("utf-8") + b"\0" + _sha(pictures[rel]).encode("ascii") + b"\n")
    return h.hexdigest()


def desk_sha(record):
    """The desk record's hash without what every new version changes by itself (its number, the package, the
    sections' in / out against the previous desk): two builds from the same inputs hash alike."""
    version = record["version"]
    kept = {k: v for k, v in record.items() if k not in ("version", "package", "sections")}
    text = json.dumps(kept, sort_keys=True, ensure_ascii=False).replace(f"(desk v{version})", "(desk v)")
    return _sha(text.encode("utf-8"))


def build(cfg, name, hints_name, removals_path=None):
    """-> (build record, folder), or (None, newest version) when the inputs equal the newest recorded version's.
    Inputs: the catalogue build, the current test version, the hints, the page template, the removals, the package,
    the configuration file, the pictures' bytes and the desk record (review 2026-12-11, finding 3)."""
    last, built_catalogue = latest_catalogue(cfg)
    hints_folder = existing_run(cfg, "desk-hints", hints_name)
    hints_bytes = (hints_folder / "hints.json").read_bytes()
    hints_record = _json(hints_folder / "hints_record.json")
    removals = _json(removals_path) if removals_path else []
    tests_home = records_home(cfg, "tests")
    previous = newest_version(cfg)
    made = desk.build(cfg, built_catalogue, tests_home, json.loads(hints_bytes),
                      previous=previous["desk"] if previous else None, removals=removals)
    inputs = {"catalogue": {"run": last.name, **{k: built_catalogue.record[k] for k in ("ledger_head", "ledger_count")}},
              "test_version": testset.current(tests_home),
              "hints": {"name": hints_name, "sha256": _sha(hints_bytes)},
              "page": template_sha(),
              "removals": _sha(Path(removals_path).read_bytes()) if removals_path else None,
              "package": package_stamp(),
              "config": _sha(Path(cfg.path).read_bytes()),
              "pictures": pictures_sha(made.pictures),
              "desk": desk_sha(made.record)}
    if previous is not None and previous["inputs"] == inputs:
        return None, previous
    folder = run_folder(cfg, "desk", name)
    desk.write(folder, made)
    changed = (sorted(k for k in inputs if inputs[k] != previous["inputs"].get(k)) if previous
               else ["first version"])
    record = {"name": name, "desk_version": made.record["version"], "previous": previous["version"] if previous else None,
              "inputs": inputs, "changed": changed,
              "hints": {"name": hints_name, "model_sha256": hints_record["model_sha256"], "sha256": _sha(hints_bytes)},
              "sections": made.record["sections"], "counts": made.counts, "refresh": made.refresh,
              "files": desk.page_files(folder), "desk_json": desk.desk_json_sha(folder), "package": release.stamp(),
              "built_at": datetime.now(timezone.utc).isoformat()}
    _write_json(folder / "build.json", record)
    return record, folder


# --- The page and the publish set -------------------------------------------------------------------------------------

def page_record(cfg):
    path = records_home(cfg, PAGE_RECORD)
    if not path.is_file():
        raise DeskError(f"no desk page: records/{PAGE_RECORD} names none (ghtr desk page set)")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def set_page(cfg, slug, url, owner_words):
    """records/desk_page.toml, written once: the one page the desk is published to."""
    if not owner_words_file(cfg, owner_words).is_file():
        raise DeskError(f"the desk page rests on no owner's words ({owner_words}: no such words file)")
    path = records_home(cfg, PAGE_RECORD)
    if path.exists():
        raise DeskError(f"records/{PAGE_RECORD} is written once; it names {page_record(cfg)['slug']}")
    text = (f"# The one desk page (ghtr desk page set, {datetime.now(timezone.utc).isoformat()}).\n"
            f"slug = {json.dumps(slug)}\nurl = {json.dumps(url)}\nowner_words = {json.dumps(owner_words)}\n")
    path.parent.mkdir(parents=True, exist_ok=True)
    create_record(path, text.encode("utf-8"))
    return path


def check_files(folder, name):
    """The page files and desk.json now, as built and as rendered: all three alike, every file named; -> (build
    record, render record, page files now)."""
    record = _json(folder / "build.json")
    rendered = folder / "render.json"
    if not rendered.is_file():
        raise DeskError(f"{name} is not rendered: run ghtr desk render {name} first")
    result = _json(rendered)
    cards = _json(folder / "desk.json")["cards"]
    if result["problems"] or sorted(result["rendered"]) != sorted(cards):
        raise DeskError(f"render tests failed for {name}; nothing is published")
    now = desk.page_files(folder)
    views = {"now": {**now, "desk.json": desk.desk_json_sha(folder)},
             "build": {**record["files"], "desk.json": record.get("desk_json")},
             "render": {**result.get("files", {}), "desk.json": result.get("desk_json")}}
    for rel in sorted(set().union(*views.values())):
        found = {k: v.get(rel) for k, v in views.items()}
        if len(set(found.values())) != 1:
            where = ", ".join(f"{k} {(v or 'missing')[:12]}" for k, v in found.items())
            raise DeskError(f"{rel} differs between the build, its render and the disk ({where}); "
                            "build and render again")
    return record, result, now


def publish_set(cfg, name):
    """publish.json: the page and every page file (served path, absolute path, sha256), only when render passed for
    exactly the files on disk, which are the build's (desk.json included in the check, not published)."""
    folder = existing_run(cfg, "desk", name)
    page = page_record(cfg)
    record, _, now = check_files(folder, name)
    out = {"slug": page["slug"], "url": page["url"], "desk": name, "desk_version": record["desk_version"],
           "desk_json": record["desk_json"],
           "files": [{"as": rel, "path": str(folder / rel), "sha256": sha} for rel, sha in sorted(now.items())]}
    _write_json(folder / "publish.json", out)
    return out


def published(cfg, name, artifact_version):
    """records/desk_versions/<NNNN>.json, written once, after the publish set's files went to the page; the files are
    checked again (now, build, render, publish set), the page against records/desk_page.toml, and an artifact version
    is recorded once."""
    folder = existing_run(cfg, "desk", name)
    if not (folder / "publish.json").is_file():
        raise DeskError(f"{name} has no publish set: run ghtr desk publish-set {name} first")
    publish = _json(folder / "publish.json")
    record, _, now = check_files(folder, name)
    listed = {f["as"]: f["sha256"] for f in publish["files"]}
    if listed != now:
        differ = sorted(set(listed) ^ set(now) | {k for k in set(listed) & set(now) if listed[k] != now[k]})
        raise DeskError(f"the publish set is not the files on disk ({', '.join(differ)}); run publish-set again")
    page = page_record(cfg)
    if publish["slug"] != page["slug"]:
        raise DeskError(f"the publish set names page {publish['slug']}, the desk page is {page['slug']}")
    version = record["desk_version"]
    newest = newest_version(cfg)
    n = newest["version"] if newest else 0
    if version <= n:
        raise DeskError(f"desk v{version} is recorded already; a version is written once")
    if version != n + 1:
        raise DeskError(f"desk v{version} does not follow the newest recorded version v{n}")
    for path in versions(cfg):
        if _json(path)["artifact_version"] == artifact_version:
            raise DeskError(f"artifact version {artifact_version} is recorded already ({path.name})")
    out = {"version": version, "slug": publish["slug"], "url": publish["url"], "artifact_version": artifact_version,
           "build": name, "inputs": record["inputs"], "files": record["files"], "desk_json": record["desk_json"],
           "hints": record["hints"], "sections": record["sections"], "changed": record["changed"],
           "previous": record["previous"], "package": release.stamp(),
           "recorded_at": datetime.now(timezone.utc).isoformat(), "desk": _json(folder / "desk.json")}
    path = records_home(cfg, VERSIONS) / f"{version:04d}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        create_record(path, (json.dumps(out, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    except FileExistsError:
        raise DeskError(f"desk v{version} is recorded already; a version is written once") from None
    return path


def live_files(path):
    """{served path: sha256} of the live page: a JSON file of that shape, or a folder of the live files."""
    path = Path(path)
    if path.is_dir():
        return {p.relative_to(path).as_posix(): _sha(p.read_bytes()) for p in sorted(path.rglob("*")) if p.is_file()}
    found = _json(path)
    if not isinstance(found, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in found.items()):
        raise DeskError(f"{path.name}: not a JSON object of served path -> sha256")
    return found


def verify(cfg, export_path, name, live_index=None, live=None):
    """desk.verify for the build's desk, and the live page against the build: its whole file set (`live`: a JSON
    {served path: sha256} or a folder; every extra, missing or differing file named), or its index.html alone."""
    folder = existing_run(cfg, "desk", name)
    _, built_catalogue = latest_catalogue(cfg)
    report = desk.verify(cfg, export_path, _json(folder / "desk.json"), records_home(cfg, "ledger"), built_catalogue)
    report["live page"] = []
    built = _json(folder / "build.json")["files"]
    lead = f"the live page is not desk {name}'s build"
    if live is not None:
        found = live_files(live)
        for rel in sorted(set(built) | set(found)):
            if rel not in found:
                report["live page"].append(f"{lead}: {rel} is missing")
            elif rel not in built:
                report["live page"].append(f"{lead}: {rel} is extra")
            elif found[rel] != built[rel]:
                report["live page"].append(f"{lead}: {rel} differs")
    if live_index is not None and _sha(Path(live_index).read_bytes()) != built["index.html"]:
        report["live page"].append(f"{lead}: its index.html differs")
    return report


# --- The page's store, read back ---------------------------------------------------------------------------------------

def export_from_dump(dump_path, out_path, now=None):
    """The page's database as the agent reads it ({collection: [{id, data}]}) -> the export `ledger sync` reads: the
    package's collections (ledger.KINDS and their _log) kept, every other collection dropped and counted by name."""
    dump = _json(dump_path)
    if not isinstance(dump, dict):
        raise DeskError(f"{Path(dump_path).name}: not a JSON object of collection -> documents")
    kept, dropped, collections = {}, {}, {}
    for collection, docs in sorted(dump.items()):
        if collection.removesuffix(ledger.LOG_SUFFIX) not in ledger.KINDS:
            dropped[collection] = len(docs)
            continue
        entries = []
        for doc in docs:
            data = doc.get("data") if isinstance(doc, dict) else None
            if not isinstance(data, dict) or not data.get("key"):
                raise DeskError(f"{collection}: document {doc.get('id') if isinstance(doc, dict) else doc!r} has no "
                                "data with a key")
            entries.append(data)
        collections[collection] = entries
        kept[collection] = len(entries)
    out_path = Path(out_path)
    if out_path.exists():
        raise DeskError(f"{out_path} exists; an export is written once")
    at = (now or datetime.now(timezone.utc)).isoformat().replace("+00:00", "Z")
    out_path.write_text(json.dumps({"exported_at": at, "collections": collections}, ensure_ascii=False, indent=1)
                        + "\n", encoding="utf-8")
    return kept, dropped
