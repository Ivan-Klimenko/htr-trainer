"""The production desk (change production-desk, owner 2026-12-11: records/owner_words/2026-12-11-production-desk.txt and
2026-12-11-production-desk-yes.txt).

The whole desk has its commands: `ghtr desk hints` (a trained model or a soup reads every catalogue line's current
picture into <output>/desk-hints/<name>/, as a queue job of kind "reading"), `ghtr desk build --hints H --name D`
(the latest catalogue build, the current test, the newest recorded desk version as the previous desk; the folder
<output>/desk/<D>/ holds the page files, desk.json and build.json with every page file's sha256; "nothing changed" and
no folder when the inputs equal the newest recorded version's), `ghtr desk render D` (every card in the headless
browser; the page files' hashes recorded in render.json), `ghtr desk publish-set D` (publish.json: the one desk page
of records/desk_page.toml and every page file with its served path, absolute path and sha256, only when render passed
for exactly these files), `ghtr desk published D --artifact-version V` (records/desk_versions/<NNNN>.json, written
once) and `ghtr desk verify EXPORT --desk D [--live-index FILE]` (desk.verify, and the live index.html's sha256 must
be the build's). `ghtr desk page set --slug --url --owner-words` writes records/desk_page.toml once.
The page carries its own store (store.js, shipped in the package): `claude.use("db")`; a save is added to
"<collection>_log" first, then set as the current record of "<collection>" (doc id: the key, URI-encoded); a store
that is absent or refuses says so on the page and never claims a save. The desk holds data cards only.
"""
import hashlib
import json
from datetime import datetime, timezone

import pytest

from conftest import stamp_for, sync_exports
from test_named_desk import _run

EXPORTS = ("export_1.json", "export_2.json", "export_3.json", "export_4.json")
WORDS = "2026-12-11-production-desk"
SLUG, URL = "00000000-0000-4000-8000-000000000001", "https://claude.ai/artifact/planted-desk-page"


class PlantedModel:
    """A model that reads every picture the same way (the hints' plumbing, not a reader)."""
    name = "planted"

    def __init__(self, text="planted reading", sha="f" * 64):
        self.text, self.sha, self.calls = text, sha, []

    def read(self, pictures):
        self.calls.append(len(pictures))
        return [self.text] * len(pictures)

    def hash(self):
        return self.sha


@pytest.fixture
def live(sample_setup, tmp_path, monkeypatch):
    """The sample with its ledger in the records root, a catalogue built by the command, a registered current test,
    the owner's words for the page, and a planted model behind a train run."""
    return made_live(sample_setup, tmp_path, monkeypatch, EXPORTS)


def made_live(sample_setup, tmp_path, monkeypatch, exports):
    """`live` from the named sample exports (the desk's scope tests take fewer, so some lines have no save)."""
    from ghtr import catalogue, reading, testset
    from ghtr.cli import main
    from ghtr.config import load

    records, data = sample_setup["records_root"], sample_setup["data_root"]
    config = str(sample_setup["config"])
    cfg = load(config)
    home = sync_exports(data, records / "ledger", exports)
    stamp = stamp_for(home, data / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", config]) == 0
    [run] = list((sample_setup["output_root"] / "catalogue").iterdir())
    built = catalogue.read_build(run)
    testset.register(records / "tests", testset.build(cfg, built, datetime.now(timezone.utc), records / "tests"))
    (records / "owner_words").mkdir(exist_ok=True)
    (records / "owner_words" / f"{WORDS}.txt").write_text("the owner's words (planted)\n", encoding="utf-8")
    (sample_setup["output_root"] / "train" / "planted").mkdir(parents=True)
    model = PlantedModel()
    monkeypatch.setattr(reading, "model_of", lambda cfg, run: (model, "T", "the model trained on", {"card": None}))
    return {"cfg": cfg, "config": config, "catalogue": built, "records": records, "out": sample_setup["output_root"],
            "data": data, "model": model, "tmp": tmp_path}


def _desk(live, capsys, *argv):
    return _run(capsys, "desk", *argv, "--config", live["config"])


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _made(live, capsys, hints="h1", name="d1"):
    if not (live["out"] / "desk-hints" / hints).exists():
        assert _desk(live, capsys, "hints", "--train", "planted", "--name", hints)[0] == 0
    code, out = _desk(live, capsys, "build", "--hints", hints, "--name", name)
    assert code == 0, out
    return live["out"] / "desk" / name, out


def _page_set(live, capsys):
    return _desk(live, capsys, "page", "set", "--slug", SLUG, "--url", URL, "--owner-words", WORDS)


def _rendered_and_set(live, capsys, name="d1", hints="h1"):
    folder, _ = _made(live, capsys, hints, name)
    assert _desk(live, capsys, "render", name)[0] == 0
    if not (live["records"] / "desk_page.toml").exists():
        assert _page_set(live, capsys)[0] == 0
    code, out = _desk(live, capsys, "publish-set", name)
    assert code == 0, out
    return folder


# --- The whole desk has its commands -----------------------------------------------------------------------------------

def test_desk_hints_from_a_model_and_its_job(live, capsys):
    """desk: The whole desk has its commands"""
    from ghtr import desk_production, queue, release

    code, out = _desk(live, capsys, "hints", "--train", "planted", "--name", "h1")
    assert code == 0, out
    folder = live["out"] / "desk-hints" / "h1"
    hints = json.loads((folder / "hints.json").read_text(encoding="utf-8"))
    assert set(hints) == set(desk_production.scope_of(live["cfg"], live["catalogue"])["lines"])   # the scope (rel. 32)
    line_id = sorted(desk_production.scope_of(live["cfg"], live["catalogue"])["lines"])[0]   # a line in scope
    line = live["catalogue"].lines[line_id]
    assert hints[line_id] == {"cut": line["current_cut"], "text": "planted reading", "model_sha256": "f" * 64}
    record = json.loads((folder / "hints_record.json").read_text(encoding="utf-8"))
    assert record["model_sha256"] == "f" * 64 and record["lines"] == len(hints) and record["name"] == "h1"
    assert sum(live["model"].calls) == len(hints) and max(live["model"].calls) > 1        # read in batches
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h1")[0] != 0      # a name is never reused
    job = desk_production.hints_job(live["cfg"], "h2", ["--soup", "soup-P-10"], "env-x/bin/ghtr", "ghtr-labels.toml")
    assert job["kind"] == "reading" and job["version"] == release.stamp()
    [step] = job["steps"]
    assert step["command"][:3] == ["env-x/bin/ghtr", "desk", "hints"] and "--soup" in step["command"]
    assert step["writes"] == [str(live["out"] / "desk-hints" / "h2" / "hints.json")]
    assert queue.add(live["cfg"], job) == "desk-hints-h2"


def test_desk_commands_build_render_publish_set(live, capsys):
    """desk: The whole desk has its commands"""
    folder, out = _made(live, capsys)
    assert "desk build d1: desk v1" in out
    for name in ("index.html", "desk.js", "store.js", "desk.json", "build.json"):
        assert (folder / name).is_file(), name
    build = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    assert build["desk_version"] == 1 and build["hints"]["name"] == "h1"
    assert build["hints"]["model_sha256"] == "f" * 64
    assert build["files"] == {rel: _sha(folder / rel) for rel in build["files"]}
    assert {"index.html", "desk.js", "store.js"} <= set(build["files"])
    assert any(rel.startswith("pictures/") for rel in build["files"])
    assert "desk.json" not in build["files"] and "build.json" not in build["files"]
    html = (folder / "index.html").read_text(encoding="utf-8")
    assert html.index('src="store.js"') < html.index('src="desk.js"')                # the store first
    assert "http://" not in html and "https://" not in html                            # nothing from outside
    code, out = _desk(live, capsys, "render", "d1")
    assert code == 0, out
    render = json.loads((folder / "render.json").read_text(encoding="utf-8"))
    assert render["problems"] == [] and render["files"] == build["files"]
    assert _page_set(live, capsys)[0] == 0
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code == 0, out
    publish = json.loads((folder / "publish.json").read_text(encoding="utf-8"))
    assert publish["slug"] == SLUG and publish["url"] == URL and publish["desk_version"] == 1
    assert {f["as"]: f["sha256"] for f in publish["files"]} == build["files"]
    assert all(f["path"] == str(folder / f["as"]) for f in publish["files"])


def test_known_bad_render_failure_blocks_the_publish_set(live, capsys):
    """desk: The whole desk has its commands"""
    folder, _ = _made(live, capsys)
    assert _page_set(live, capsys)[0] == 0
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code != 0 and "not rendered" in out                                          # never rendered
    html = (folder / "index.html").read_text(encoding="utf-8")
    some = json.loads((folder / "desk.json").read_text(encoding="utf-8"))["cards"]
    card = sorted(i for i in some if i.startswith("cutfix/"))[0]        # its kind comes before its id in the data
    planted = html.replace(f'"id": {json.dumps(card, ensure_ascii=False)}',
                           f'"id": {json.dumps(card, ensure_ascii=False)}, "kind": "unknown-kind"', 1)
    assert planted != html
    (folder / "index.html").write_text(planted, encoding="utf-8")
    code, out = _desk(live, capsys, "render", "d1")
    assert code != 0 and card in out
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code != 0 and "render" in out
    assert not (folder / "publish.json").exists()


def test_known_bad_a_file_changed_after_render(live, capsys):
    """desk: The whole desk has its commands"""
    folder, _ = _made(live, capsys)
    assert _desk(live, capsys, "render", "d1")[0] == 0
    assert _page_set(live, capsys)[0] == 0
    with open(folder / "desk.js", "a", encoding="utf-8") as f:
        f.write("\n// changed by hand\n")
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code != 0 and "desk.js" in out
    assert not (folder / "publish.json").exists()


# --- One permanent desk page ---------------------------------------------------------------------------------------

def test_desk_page_set_once(live, capsys):
    """desk: One permanent desk page"""
    code, out = _desk(live, capsys, "page", "set", "--slug", SLUG, "--url", URL, "--owner-words", "no-such-words")
    assert code != 0 and "no-such-words" in out
    assert not (live["records"] / "desk_page.toml").exists()
    assert _page_set(live, capsys)[0] == 0
    import tomllib
    page = tomllib.loads((live["records"] / "desk_page.toml").read_text(encoding="utf-8"))
    assert page["slug"] == SLUG and page["url"] == URL and page["owner_words"] == WORDS
    code, out = _desk(live, capsys, "page", "set", "--slug", "other", "--url", URL, "--owner-words", WORDS)
    assert code != 0 and "once" in out


def test_known_bad_publish_set_without_the_page_record(live, capsys):
    """desk: One permanent desk page"""
    folder, _ = _made(live, capsys)
    assert _desk(live, capsys, "render", "d1")[0] == 0
    code, out = _desk(live, capsys, "publish-set", "d1")
    assert code != 0 and "desk_page.toml" in out
    assert not (folder / "publish.json").exists()


def test_desk_verify_names_a_foreign_live_page(live, capsys):
    """desk: One permanent desk page"""
    folder = _rendered_and_set(live, capsys)
    export = live["data"] / "desk_export" / "export_4.json"
    same = live["tmp"] / "live_same.html"
    same.write_bytes((folder / "index.html").read_bytes())
    code, out = _desk(live, capsys, "verify", str(export), "--desk", "d1", "--live-index", str(same))
    assert code == 0, out
    other = live["tmp"] / "live_other.html"
    other.write_bytes((folder / "index.html").read_bytes() + b"<!-- edited by hand -->")
    code, out = _desk(live, capsys, "verify", str(export), "--desk", "d1", "--live-index", str(other))
    assert code != 0 and "the live page is not desk d1's build" in out


# --- Every desk version is recorded --------------------------------------------------------------------------------

def test_desk_version_recorded_once(live, capsys):
    """desk: Every desk version is recorded"""
    folder = _rendered_and_set(live, capsys)
    code, out = _desk(live, capsys, "published", "d1", "--artifact-version", "v-1")
    assert code == 0, out
    path = live["records"] / "desk_versions" / "0001.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    build = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    assert record["version"] == 1 and record["artifact_version"] == "v-1" and record["slug"] == SLUG
    assert record["build"] == "d1" and record["inputs"] == build["inputs"] and record["files"] == build["files"]
    assert record["hints"] == build["hints"] and record["sections"] == build["sections"]
    assert set(record["desk"]["cards"]) == set(json.loads((folder / "desk.json").read_text(encoding="utf-8"))["cards"])
    code, out = _desk(live, capsys, "published", "d1", "--artifact-version", "v-2")
    assert code != 0 and "once" in out
    assert json.loads(path.read_text(encoding="utf-8"))["artifact_version"] == "v-1"


def test_known_bad_published_without_a_publish_set(live, capsys):
    """desk: Every desk version is recorded"""
    _made(live, capsys)
    code, out = _desk(live, capsys, "published", "d1", "--artifact-version", "v-1")
    assert code != 0 and "publish-set" in out
    assert not (live["records"] / "desk_versions").exists()


def test_nothing_changed_records_no_new_build(live, capsys):
    """desk: Every desk version is recorded"""
    _rendered_and_set(live, capsys)
    assert _desk(live, capsys, "published", "d1", "--artifact-version", "v-1")[0] == 0
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "d2")
    assert code == 0 and "nothing changed since desk v1" in out
    assert not (live["out"] / "desk" / "d2").exists()
    live["model"].sha = "e" * 64                                      # a new best model: new hints, a new version
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h2")[0] == 0
    folder, out = _made(live, capsys, "h2", "d3")
    assert "desk build d3: desk v2" in out
    build = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    assert build["desk_version"] == 2 and build["previous"] == 1 and build["changed"] == ["hints"]


# --- The desk is not the experiment cards ------------------------------------------------------------------------------

def test_desk_refuses_experiment_cards(live, monkeypatch):
    """desk: The desk is not the experiment cards"""
    from ghtr import desk

    kinds = desk.load_kinds()
    kinds["cardpage"] = {"card": "cardpage", "buttons": [
        {"label": "Approve card", "writes": {"collection": "answers", "fields": ["text"]}},
        {"label": "Save note", "writes": {"collection": "notes", "fields": ["note"]}}]}
    monkeypatch.setattr(desk, "load_kinds", lambda: kinds)
    with pytest.raises(desk.DeskError, match="card kind cardpage is not a data card"):
        desk.build(live["cfg"], live["catalogue"], live["records"] / "tests", {})
    assert set(desk.DATA_KINDS) == {"read", "recheck", "testread", "cutfix", "doctag", "script", "document", "msg",
                                 "choice"}


# --- The page carries its own store ----------------------------------------------------------------------------------

FAKE_DB = """window.__ops = [];
window.__fail = %s;            // per add (the log): a code to refuse with, or null to keep it
window.__failSet = %s;         // per set (the current record)
const refuse = (list) => { if (list.length) { const code = list.shift(); if (code) throw {code: code}; } };
const collection = (name) => ({
  add: async (doc) => { refuse(window.__fail); window.__ops.push({op: "add", collection: name, doc: doc});
                        return {id: String(window.__ops.length)}; },
  doc: (id) => ({ set: async (doc) => { refuse(window.__failSet);
                                        window.__ops.push({op: "set", collection: name, id: id, doc: doc}); } }),
});
window.claude = { use: async (n) => n === "db" ? { collection: collection } : null };"""


def _fake(fail=(), fail_set=()):
    return FAKE_DB % (json.dumps(list(fail)), json.dumps(list(fail_set)))


def _page(live, capsys, init=None, name="d1", saves=1, hide_store=False):
    """The built page in the headless browser after pressing Save text on `saves` read cards in order, each awaited:
    (cards, ops, banner text, {card: (data-saved, data-failed)})."""
    from ghtr import desk

    folder, _ = _made(live, capsys, name=name)
    if hide_store:                                       # the page's store did not load (a 404)
        (folder / "store.js").rename(folder / "store.js.hidden")
    data = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    cards = sorted(i for i in data["cards"] if i.startswith("read/"))[:saves]
    assert len(cards) == saves
    marks = {}
    with desk.playwright_session() as p:
        b = desk.browser(p)
        page = b.new_page()
        if init:
            page.add_init_script(init)
        page.goto((folder / "index.html").resolve().as_uri() + "#view=all")   # the whole desk as one list (release 37)
        page.wait_for_function("window.__deskReady === true")
        page.wait_for_function("document.getElementById('store-state').dataset.state !== 'connecting'")
        for card in cards:
            sel = f'[data-card="{card}"]'
            page.fill(f'{sel} input[name="text"]', "the owner's text")
            page.click(f'{sel} button[data-label="Save text"]')
            page.wait_for_function("s => { const c = document.querySelector(s); "
                                   "return c.dataset.saved || c.dataset.failed; }", arg=sel)
        for card in cards:
            el = page.query_selector(f'[data-card="{card}"]')
            marks[card] = (el.get_attribute("data-saved"), el.get_attribute("data-failed"))
        ops = page.evaluate("window.__ops || []")
        banner = page.inner_text("#store-state")
        if page.query_selector("#store-dismiss"):
            page.click("#store-dismiss")
            marks["after dismiss"] = page.inner_text("#store-state")
        b.close()
    return cards, ops, banner, marks


def test_store_saves_round_trip_through_the_ledger(live, capsys):
    """desk: The page carries its own store"""
    from ghtr import ledger, routing

    [card], ops, banner, marks = _page(live, capsys, _fake())
    assert [(o["op"], o["collection"]) for o in ops] == [("add", "answers_log"), ("set", "answers")]
    assert ops[1]["id"] == card.replace("/", "%2F") and ops[0]["doc"] == ops[1]["doc"]
    assert "saved" in banner.lower() and "not" not in banner.lower()
    assert marks[card][0] and marks[card][1] is None
    dump = live["tmp"] / "dump.json"                     # as the agent reads the page's database
    found = {}
    for i, o in enumerate(ops):
        found.setdefault(o["collection"], []).append({"id": o.get("id", str(i)), "data": o["doc"]})
    dump.write_text(json.dumps(found, ensure_ascii=False), encoding="utf-8")
    export = live["tmp"] / "live_export.json"
    code, out = _desk(live, capsys, "export-check", str(dump), "--out", str(export))
    assert code == 0, out
    added = ledger.sync(live["tmp"] / "ledger", export)
    assert len(added) == 1                                 # the log and the current record are one save
    assert added[0]["key"] == card and added[0]["fields"]["text"] == "the owner's text"
    assert routing.route(card, routing.load_rules())["target"] == "line"


def test_store_not_connected_says_so(live, capsys):
    """desk: The page carries its own store"""
    [card], ops, banner, marks = _page(live, capsys, "window.claude = { use: async () => null };")
    assert ops == []
    assert "not connected" in banner.lower() and "not saved" in banner.lower()
    assert marks[card][0] is None and marks[card][1]


def test_known_bad_store_missing_or_use_throwing_says_not_saved(live, capsys):
    """desk: The page carries its own store"""
    [card], ops, banner, marks = _page(live, capsys, _fake(), hide_store=True)            # store.js did not load
    assert ops == [] and "not saved" in banner.lower()
    assert marks[card][0] is None and marks[card][1]
    [card], ops, banner, marks = _page(live, capsys, "window.claude = { use: () => { throw new Error('gone'); } };",
                                       name="d2")
    assert ops == [] and "not saved" in banner.lower()
    assert marks[card][0] is None and marks[card][1]


def test_store_refusal_says_not_saved_and_unavailable_is_retried_once(live, capsys):
    """desk: The page carries its own store"""
    [card], ops, banner, marks = _page(live, capsys, _fake(["denied"]))
    assert ops == [] and "not saved" in banner.lower() and marks[card][0] is None
    [card], ops, banner, marks = _page(live, capsys, _fake(["unavailable"]), name="d2")    # once: retried, kept
    assert [(o["op"], o["collection"]) for o in ops] == [("add", "answers_log"), ("set", "answers")]
    assert "not saved" not in banner.lower() and marks[card][0]
    [card], ops, banner, marks = _page(live, capsys, _fake(["unavailable", "unavailable"]), name="d3")
    assert ops == [] and "not saved" in banner.lower() and marks[card][0] is None          # never a second retry
    [card], ops, banner, marks = _page(live, capsys, _fake([], ["denied"]), name="d4")     # the current record refused
    assert [(o["op"], o["collection"]) for o in ops] == [("add", "answers_log")]
    assert banner.startswith("NOT SAVED") and "this visit" not in banner
    assert marks[card][0] is None and marks[card][1]


def test_a_failure_stays_until_dismissed_whatever_the_order(live, capsys):
    """desk: The page carries its own store"""
    (a, b), ops, banner, marks = _page(live, capsys, _fake(["denied"]), saves=2)            # A fails, then B is kept
    assert marks[a][1] and marks[a][0] is None and marks[b][0] and marks[b][1] is None
    assert "not saved" in banner.lower() and a in banner and b not in banner.split("NOT SAVED")[1]
    assert "not saved" not in marks["after dismiss"].lower()
    (a, b), ops, banner, marks = _page(live, capsys, _fake([None, "denied"]), saves=2, name="d2")   # B fails after A
    assert marks[a][0] and marks[b][1] and "not saved" in banner.lower() and b in banner


def test_export_check_keeps_the_package_collections(live, capsys):
    """desk: The page carries its own store"""
    from ghtr import ledger

    save = {"kind": "note", "collection": "notes", "key": "read/docA/p1/l01", "at": "2026-12-11T10:00:00Z",
            "fields": {"note": "a note"}}
    dump = live["tmp"] / "dump.json"
    dump.write_text(json.dumps({"notes": [{"id": "read%2FdocA%2Fp1%2Fl01", "data": save}],
                                "notes_log": [{"id": "x1", "data": save}],
                                "corrections": [{"id": "c1", "data": {"row": 3}}, {"id": "c2", "data": {"row": 4}}]}),
                    encoding="utf-8")
    with pytest.raises(ledger.ExportError, match="unknown collection 'corrections'"):
        ledger.read_export(_raw(dump))                       # the dump as it is: refused
    export = live["tmp"] / "export.json"
    code, out = _desk(live, capsys, "export-check", str(dump), "--out", str(export))
    assert code == 0, out
    assert "dropped: corrections (2 documents)" in out
    assert set(json.loads(export.read_text(encoding="utf-8"))["collections"]) == {"notes", "notes_log"}
    assert len(ledger.sync(live["tmp"] / "ledger", export)) == 1
    code, out = _desk(live, capsys, "export-check", str(dump), "--out", str(export))
    assert code != 0 and "written once" in out


def _raw(dump):
    """The dump passed straight to the export reader, as if no check ran: its collections as they are."""
    raw = dump.with_name("raw.json")
    found = json.loads(dump.read_text(encoding="utf-8"))
    raw.write_text(json.dumps({"exported_at": "2026-12-11T10:00:00Z", "collections": {
        k: [d["data"] for d in v] for k, v in found.items()}}), encoding="utf-8")
    return raw


# --- Review findings (2026-12-11): the checks of what changed and what was published -----------------------------------

def _publish(live, capsys, name, version):
    folder = _rendered_and_set(live, capsys, name=name)
    code, out = _desk(live, capsys, "published", name, "--artifact-version", version)
    assert code == 0, out
    return folder


def _changed(live, capsys, name, hints="h1"):
    code, out = _desk(live, capsys, "build", "--hints", hints, "--name", name)
    assert code == 0, out
    assert "nothing changed" not in out, out
    return json.loads((live["out"] / "desk" / name / "build.json").read_text(encoding="utf-8"))["changed"]


def test_each_input_counts_as_a_change(live, capsys, monkeypatch):
    """desk: Every desk version is recorded"""
    import time

    from ghtr import desk_production, testset
    from ghtr.cli import main

    _publish(live, capsys, "d1", "v-1")
    for key in ("package", "config", "pictures", "desk", "page", "removals", "test_version", "catalogue"):
        assert key in json.loads((live["records"] / "desk_versions" / "0001.json").read_text(encoding="utf-8"))["inputs"]
    monkeypatch.setattr(desk_production, "template_sha", lambda: "0" * 64)          # a template change
    assert "page" in _changed(live, capsys, "t1")
    monkeypatch.undo()
    monkeypatch.setattr(desk_production, "package_stamp", lambda: "0.0.0+planted")  # a package change
    assert _changed(live, capsys, "t2") == ["package"]
    monkeypatch.undo()
    config = live["config"]
    original = open(config, encoding="utf-8").read()
    with open(config, "a", encoding="utf-8") as f:                                  # a configuration change
        f.write("\n# changed\n")
    assert _changed(live, capsys, "t3") == ["config"]
    with open(config, "w", encoding="utf-8") as f:
        f.write(original)
    record = json.loads((live["out"] / "desk" / "d1" / "desk.json").read_text(encoding="utf-8"))
    card, old = next((i, c) for i, c in record["cards"].items() if i.startswith("document/"))
    removals = live["tmp"] / "removals.json"
    removals.write_text(json.dumps([{"card": card, "title": card, "place": old["place"], "words": "planted"}]),
                        encoding="utf-8")
    code, out = _desk(live, capsys, "build", "--hints", "h1", "--name", "t4", "--removals", str(removals))
    assert code == 0 and "removals" in json.loads((live["out"] / "desk" / "t4" / "build.json").read_text(
        encoding="utf-8"))["changed"], out
    records = live["records"]                                                       # a new test version
    testset.register(records / "tests", testset.build(live["cfg"], live["catalogue"], datetime.now(timezone.utc),
                                                      records / "tests"))
    assert "test_version" in _changed(live, capsys, "t5")
    from conftest import add_saves                                                  # new saves, a new catalogue
    add_saves(live["data"], records / "ledger", "notes",
              [("read/docA/p1/l01", "2026-12-11T09:00:00Z", {"note": "a later note"})], "later")
    time.sleep(1.1)                                                                 # a new catalogue run name
    stamp = stamp_for(records / "ledger", live["data"] / "desk_stamp", datetime.now(timezone.utc))
    assert main(["catalogue", "build", "--stamp", stamp.name, "--config", live["config"]]) == 0
    assert "catalogue" in _changed(live, capsys, "t6")


def test_known_bad_desk_json_or_a_page_file_differs_between_render_and_build(live, capsys):
    """desk: The whole desk has its commands"""
    assert _page_set(live, capsys)[0] == 0
    for name, rel in (("d1", "desk.json"), ("d2", "desk.js")):
        folder, _ = _made(live, capsys, name=name)
        with open(folder / rel, "a", encoding="utf-8") as f:               # changed after the build, before render
            f.write("\n")
        assert _desk(live, capsys, "render", name)[0] == 0
        code, out = _desk(live, capsys, "publish-set", name)
        assert code != 0 and rel in out and "differs between the build, its render and the disk" in out
        assert not (folder / "publish.json").exists()


def test_known_bad_published_checks_the_files_page_and_artifact_version_again(live, capsys):
    """desk: Every desk version is recorded"""
    import tomllib

    folder = _rendered_and_set(live, capsys)
    with open(folder / "store.js", "a", encoding="utf-8") as f:            # changed after the publish set
        f.write("\n")
    code, out = _desk(live, capsys, "published", "d1", "--artifact-version", "v-1")
    assert code != 0 and "store.js" in out
    assert not (live["records"] / "desk_versions").exists()
    folder = _rendered_and_set(live, capsys, name="d2")
    publish = json.loads((folder / "publish.json").read_text(encoding="utf-8"))
    (folder / "publish.json").write_text(json.dumps({**publish, "slug": "another-page"}), encoding="utf-8")
    code, out = _desk(live, capsys, "published", "d2", "--artifact-version", "v-1")
    assert code != 0 and "another-page" in out and SLUG in out
    (folder / "publish.json").write_text(json.dumps(publish), encoding="utf-8")
    assert _desk(live, capsys, "published", "d2", "--artifact-version", "v-1")[0] == 0
    assert tomllib.loads((live["records"] / "desk_page.toml").read_text(encoding="utf-8"))["slug"] == SLUG
    live["model"].sha = "e" * 64
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h2")[0] == 0
    _rendered_and_set(live, capsys, name="d3", hints="h2")
    code, out = _desk(live, capsys, "published", "d3", "--artifact-version", "v-1")
    assert code != 0 and "artifact version v-1 is recorded already" in out
    assert not (live["records"] / "desk_versions" / "0002.json").exists()


def test_known_bad_verify_names_every_extra_missing_or_differing_live_file(live, capsys):
    """desk: One permanent desk page"""
    folder = _rendered_and_set(live, capsys)
    export = live["data"] / "desk_export" / "export_4.json"
    build = json.loads((folder / "build.json").read_text(encoding="utf-8"))["files"]
    same = live["tmp"] / "live_same.json"
    same.write_text(json.dumps(build), encoding="utf-8")
    code, out = _desk(live, capsys, "verify", str(export), "--desk", "d1", "--live-files", str(same))
    assert code == 0, out
    picture = next(rel for rel in build if rel.startswith("pictures/"))
    other = {**{k: v for k, v in build.items() if k != picture}, "desk.js": "0" * 64, "extra.html": "1" * 64}
    bad = live["tmp"] / "live_bad.json"
    bad.write_text(json.dumps(other), encoding="utf-8")
    code, out = _desk(live, capsys, "verify", str(export), "--desk", "d1", "--live-files", str(bad))
    assert code != 0
    for words in (f"{picture} is missing", "desk.js differs", "extra.html is extra"):
        assert f"the live page is not desk d1's build: {words}" in out
    live_folder = live["tmp"] / "live_folder"                                # a folder of the live files
    for rel in build:
        (live_folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (live_folder / rel).write_bytes((folder / rel).read_bytes())
    assert _desk(live, capsys, "verify", str(export), "--desk", "d1", "--live-files", str(live_folder))[0] == 0


def test_known_bad_a_built_card_that_is_not_a_data_card(live, monkeypatch):
    """desk: The desk is not the experiment cards"""
    from ghtr import desk

    made = desk.line_cards

    def with_a_sheet(line, hints, left, *rest):        # release 36: line_cards takes the hint model, region, ...
        cards = made(line, hints, left, *rest)
        return [*cards[:-1], {**cards[-1], "kind": "sheet"}]          # the cut card turned into a card sheet

    monkeypatch.setattr(desk, "line_cards", with_a_sheet)
    with pytest.raises(desk.DeskError, match="card kind sheet is not a data card"):
        desk.build(live["cfg"], live["catalogue"], live["records"] / "tests", {})
