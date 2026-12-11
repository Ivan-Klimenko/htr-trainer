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

pytestmark = pytest.mark.xfail(reason="tests-first: release 31 (2026-12-11)")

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
    the owner's words for the page, a planted model behind a train run, and hints h1 made by the command."""
    from ghtr import catalogue, reading, testset
    from ghtr.cli import main
    from ghtr.config import load

    records, data = sample_setup["records_root"], sample_setup["data_root"]
    config = str(sample_setup["config"])
    cfg = load(config)
    home = sync_exports(data, records / "ledger", EXPORTS)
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
    assert set(hints) == set(live["catalogue"].lines)
    line_id, line = next(iter(live["catalogue"].lines.items()))
    assert hints[line_id] == {"cut": line["current_cut"], "text": "planted reading", "model_sha256": "f" * 64}
    record = json.loads((folder / "hints_record.json").read_text(encoding="utf-8"))
    assert record["model_sha256"] == "f" * 64 and record["lines"] == len(hints) and record["name"] == "h1"
    assert sum(live["model"].calls) == len(hints) and max(live["model"].calls) > 1        # read in batches
    assert _desk(live, capsys, "hints", "--train", "planted", "--name", "h1")[0] != 0      # a name is never reused
    job = desk_production.hints_job("h2", ["--soup", "soup-P-10"], "env-x/bin/ghtr", "ghtr-labels.toml",
                                    live["out"])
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
    assert set(desk.DATA_KINDS) == {"read", "recheck", "testread", "cutfix", "doctag", "script", "msg"}


# --- The page carries its own store ----------------------------------------------------------------------------------

FAKE_DB = """window.__ops = [];
window.__fail = %s;
const collection = (name) => ({
  add: async (doc) => {
    if (window.__fail.length) { const code = window.__fail.shift(); throw {code: code}; }
    window.__ops.push({op: "add", collection: name, doc: doc}); return {id: String(window.__ops.length)};
  },
  doc: (id) => ({ set: async (doc) => { window.__ops.push({op: "set", collection: name, id: id, doc: doc}); } }),
});
window.claude = { use: async (n) => n === "db" ? { collection: collection } : null };"""


def _page(live, capsys, init=None, name="d1"):
    """The built page in the headless browser: (ops, banner text) after pressing Save text on a read card."""
    from ghtr import desk

    folder, _ = _made(live, capsys, name=name)
    data = json.loads((folder / "desk.json").read_text(encoding="utf-8"))
    card = sorted(i for i in data["cards"] if i.startswith("read/"))[0]
    with desk.playwright_session() as p:
        b = desk.browser(p)
        page = b.new_page()
        if init:
            page.add_init_script(init)
        page.goto((folder / "index.html").resolve().as_uri())
        page.wait_for_function("window.__deskReady === true")
        page.wait_for_function("document.getElementById('store-state').dataset.state !== 'connecting'")
        page.fill(f'[data-card="{card}"] input[name="text"]', "the owner's text")
        page.click(f'[data-card="{card}"] button[data-label="Save text"]')
        page.wait_for_function("document.getElementById('store-state').dataset.state !== 'saving'")
        ops = page.evaluate("window.__ops || []")
        banner = page.inner_text("#store-state")
        b.close()
    return card, ops, banner


def test_store_saves_round_trip_through_the_ledger(live, capsys):
    """desk: The page carries its own store"""
    from ghtr import ledger, routing

    card, ops, banner = _page(live, capsys, FAKE_DB % "[]")
    assert [(o["op"], o["collection"]) for o in ops] == [("add", "answers_log"), ("set", "answers")]
    assert ops[1]["id"] == card.replace("/", "%2F") and ops[0]["doc"] == ops[1]["doc"]
    assert "saved" in banner.lower() and "not" not in banner.lower()
    export = live["tmp"] / "live_export.json"
    collections = {}
    for o in ops:
        collections.setdefault(o["collection"], []).append(o["doc"])
    export.write_text(json.dumps({"exported_at": ops[0]["doc"]["at"], "collections": collections},
                                 ensure_ascii=False), encoding="utf-8")
    home = live["tmp"] / "ledger"
    added = ledger.sync(home, export)
    assert len(added) == 1                                 # the log and the current record are one save
    assert added[0]["key"] == card and added[0]["fields"]["text"] == "the owner's text"
    assert routing.route(card, routing.load_rules())["target"] == "line"


def test_store_not_connected_says_so(live, capsys):
    """desk: The page carries its own store"""
    _, ops, banner = _page(live, capsys, "window.claude = { use: async () => null };")
    assert ops == []
    assert "not connected" in banner.lower() and "not saved" in banner.lower()


def test_store_refusal_says_not_saved_and_unavailable_is_retried_once(live, capsys):
    """desk: The page carries its own store"""
    _, ops, banner = _page(live, capsys, FAKE_DB % '["denied"]')
    assert ops == [] and "not saved" in banner.lower()
    _, ops, banner = _page(live, capsys, FAKE_DB % '["unavailable"]', name="d2")    # once: retried, then kept
    assert [(o["op"], o["collection"]) for o in ops] == [("add", "answers_log"), ("set", "answers")]
    assert "not saved" not in banner.lower()
