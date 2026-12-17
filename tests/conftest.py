"""Shared test helpers: the synthetic sample and a configuration file that points at a copy of it.

The sample lives in the package (src/ghtr/sample/data) (synthetic pictures with their render records, hand-written desk
exports). Tests never use it in place: `sample_setup` copies it into a temporary data root and writes a configuration file
naming that data root, an output root and a model root, all under the test's temporary folder.
"""
import hashlib
import json
import math
import os
import shutil
from pathlib import Path

import pytest


# Set by git for hooks (in a linked worktree GIT_DIR and GIT_INDEX_FILE are absolute): a test's own `git init` / `git
# commit` inheriting them wrote a stray commit into the real repository and set core.bare (2026-12-01, local only).
GIT_HOOK_VARIABLES = ("GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE", "GIT_PREFIX", "GIT_OBJECT_DIRECTORY",
                      "GIT_COMMON_DIR", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
                      "GIT_AUTHOR_DATE", "GIT_EDITOR")
for _name in GIT_HOOK_VARIABLES:              # removed when the suite starts, before any fixture of any scope runs:
    os.environ.pop(_name, None)                # a suite run from a commit hook never reaches the repository it runs in

pytest_plugins = ["ghtr.testing"]     # the named group real_model: reported by name where it cannot run

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "src" / "ghtr" / "sample" / "data"               # the sample ships inside the package
SAMPLE_RECORDS = ROOT / "src" / "ghtr" / "sample" / "records"

# The input registry the sample is used with: folder (relative to the data root) -> allowed uses.
SAMPLE_INPUTS = {
    "desk_export": ["read", "list"],
    "desk_stamp": ["read", "list"],
    "pages": ["read", "list"],
    "layout": ["read", "list"],
    "lines": ["train", "test", "read", "list"],
}


ROOT_NAMES = ("data_root", "output_root", "model_root", "records_root")


def write_config(path, roots, inputs):
    """roots: {root name: folder} (any subset, so a test can leave one out); inputs: {folder: [uses]}."""
    q = lambda v: json.dumps(str(v), ensure_ascii=False)   # noqa: E731  (a JSON string is a TOML basic string)
    rows = [f"{name} = {q(folder)}" for name, folder in roots.items()]
    rows += ['unreleased_code = "tests on made-up data"', "", "[inputs]"]     # spec release: why unreleased code runs
    rows += [f"{q(folder)} = {json.dumps(uses)}" for folder, uses in inputs.items()]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


@pytest.fixture(autouse=True)
def outside_any_job(monkeypatch):
    """Each test is its own world: a suite run inside a queued job does not hand the job's device to the tests."""
    monkeypatch.delenv("GHTR_DEVICE", raising=False)



@pytest.fixture
def sample_setup(tmp_path):
    """-> dict(config=, roots=, and each root by name), with the sample copied into the data root and the sample records
    (split, decisions) into the records root."""
    data_root = tmp_path / "data"
    shutil.copytree(SAMPLE, data_root)
    output_root = tmp_path / "out"
    model_root = tmp_path / "models"
    records_root = tmp_path / "records"
    shutil.copytree(SAMPLE_RECORDS, records_root)
    for folder in (output_root, model_root):
        folder.mkdir()
    roots = {"data_root": data_root, "output_root": output_root, "model_root": model_root, "records_root": records_root}
    for folder in roots.values():
        (folder / ".ghtr-sandbox").write_text("a sandbox made by the tests\n", encoding="utf-8")
    config = write_config(tmp_path / "ghtr.toml", roots, SAMPLE_INPUTS)
    return {"config": config, "roots": roots, **roots}


def cut_id(outline):
    """A cut's identity, the spec's formula written here independently of the package: the four corners (a box
    [x0, y0, x1, y1] is the special case [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]), each rounded to the nearest whole
    pixel (halves up), put in clockwise order on the picture (y grows downwards) starting from the corner with the
    smallest x + y (then the smallest y); "k" + 12 hex digits of the sha256 of that list as compact JSON."""
    if len(outline) == 4 and all(isinstance(v, (int, float)) for v in outline):
        x0, y0, x1, y1 = outline
        outline = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
    pts = [[math.floor(x + 0.5), math.floor(y + 0.5)] for x, y in outline]
    area = sum(pts[i][0] * pts[(i + 1) % 4][1] - pts[(i + 1) % 4][0] * pts[i][1] for i in range(4))
    if area < 0:
        pts = pts[::-1]
    start = min(range(4), key=lambda i: (pts[i][0] + pts[i][1], pts[i][1]))
    pts = pts[start:] + pts[:start]
    return "k" + hashlib.sha256(json.dumps(pts, separators=(",", ":")).encode()).hexdigest()[:12]


def layout_box(line):
    """The sample layout's box of line "lNN" (the same on every sample page)."""
    i = int(line[1:]) - 1
    return [20, 20 + 60 * i, 620, 70 + 60 * i]


L02_FIX = [10, 40, 610, 92]           # export_1's cut fix of docA/p1/l02
L05_FIX = [20, 262, 620, 316]         # export_3's cut fix of docA/p1/l05


def sync_exports(data_root, home, names):
    """Sync sample exports (by file name) into a ledger home."""
    from ghtr import ledger

    for name in names:
        ledger.sync(home, data_root / "desk_export" / name)
    return home


def stamp_for(home, folder, taken_at):
    """A desk stamp the ledger fully holds, taken at taken_at, written to <folder>/stamp.json."""
    from ghtr import ledger

    newest = {}
    for r in ledger.read(home):
        newest[r["collection"]] = max(newest.get(r["collection"], ""), r["utc"])
    path = folder / "stamp.json"
    path.write_text(json.dumps({"taken_at": taken_at.isoformat().replace("+00:00", "Z"), "newest": newest}),
                    encoding="utf-8")
    return path


def add_saves(data_root, home, collection, saves, name):
    """Sync a planted export of [(key, at, fields)] in one collection."""
    from ghtr import ledger

    path = data_root.parent / f"{name}.json"
    path.write_text(json.dumps({"exported_at": saves[-1][1], "collections": {collection: [
        {"key": key, "at": at, "fields": fields} for key, at, fields in saves]}}, ensure_ascii=False), encoding="utf-8")
    ledger.sync(home, path)


# --- No test writes outside its own temporary folder (tests/stray.py) -------------------------------------------------

# --- The browser's tests on one worker (release 33, the second reader's findings) -----------------------------------
# Under many workers a loaded machine timed the browser's start out (180 s) and the worker's later browser tests failed
# after it. These files start the browser; with `--dist loadgroup` (the hook, the acceptance job) they share one
# worker. A test that starts the browser from a file not listed here fails, named (browser_outside_group).

BROWSER_GROUP = "browser"
BROWSER_FILES = {"test_browser_temp_root.py", "test_desk.py", "test_desk_production.py", "test_installed_rehearsal.py",
                 "test_named_desk_choices.py", "test_named_desk_hints.py", "test_named_desk_owner_suggestion.py",
                 "test_named_desk_tool.py", "test_read_parts_suggested.py", "test_setup.py", "test_temp_leftovers.py",
                 "test_desk_scope.py", "test_official_read_kinds.py", "test_rehearse.py", "test_release.py",
                 "test_real_shaped_ids.py", "test_full_desk_page.py", "test_desk_real_desk.py",
                 "test_desk_question_marks.py", "test_desk_organize.py", "test_desk_round_room.py",
                 "test_desk_langcheck_done.py", "test_desk_render_real.py", "test_desk_render_gate.py", "test_desk_render_controls.py", "test_desk_region_margin.py", "test_desk_page_bounds.py", "test_desk_sections_lines.py"}
BROWSER_STARTS = [0]


def _count_browser_starts():
    from contextlib import contextmanager

    from ghtr import desk

    started = desk.playwright_session

    @contextmanager
    def counted(*args, **kwargs):
        BROWSER_STARTS[0] += 1
        with started(*args, **kwargs) as session:
            yield session

    desk.playwright_session = counted


_count_browser_starts()


def browser_outside_group(nodeid, started, grouped):
    """-> the failure for a test that started the browser outside the browser's group, else None."""
    if started and not grouped:
        return (f"{nodeid} starts the browser but its file is not in BROWSER_FILES (tests/conftest.py): under many "
                "workers its browser would start beside the others")
    return None


def pytest_collection_modifyitems(config, items):
    for item in items:
        if Path(str(item.fspath)).name in BROWSER_FILES:
            item.add_marker(pytest.mark.xdist_group(BROWSER_GROUP))


@pytest.fixture(autouse=True)
def _browser_in_its_group(request):
    before = BROWSER_STARTS[0]
    yield
    wrong = browser_outside_group(request.node.nodeid, BROWSER_STARTS[0] > before,
                                  request.node.get_closest_marker("xdist_group") is not None)
    if wrong:
        pytest.fail(wrong)


def _controller(config):
    return not hasattr(config, "workerinput")         # pytest-xdist workers report to one controller


def pytest_sessionstart(session):
    if _controller(session.config):
        import stray

        session.config._tree_before = stray.tree_state(stray.repository_root())
        import tempfile

        session.config._temp_folder = tempfile.gettempdir()          # the temporary folder the session started with
        session.config._temp_before = stray.temp_entries(session.config._temp_folder)
        from ghtr.desk import browser_temp_parent                     # the browser's own folders: /tmp/ghtr-browser-*

        session.config._browser_folder = browser_temp_parent()
        session.config._browser_before = stray.browser_entries(session.config._browser_folder)


def pytest_sessionfinish(session, exitstatus):
    before = getattr(session.config, "_tree_before", None)
    if before is None or not _controller(session.config):
        return
    import stray

    found = stray.stray(before, stray.tree_state(stray.repository_root()))
    if found:
        print("\nstray writes into the repository during the tests: " + ", ".join(found))
        session.exitstatus = 1
    left = stray.temp_leftovers(session.config._temp_before, stray.temp_entries(session.config._temp_folder))
    if left:                                         # release 9: a run leaves nothing in the temporary folder
        print(f"\nleftovers in the temporary folder {session.config._temp_folder}: " + ", ".join(left))
        session.exitstatus = 1
    left = stray.temp_leftovers(session.config._browser_before, stray.browser_entries(session.config._browser_folder),
                                stray.BROWSER_PREFIXES)
    if left:                                         # release 33 review: the browser's folders outside TMPDIR too
        print(f"\nthe browser's leftovers in {session.config._browser_folder}: " + ", ".join(left))
        session.exitstatus = 1
