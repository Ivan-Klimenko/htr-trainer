"""The test suite's named group `real_model` (spec training, rehearsal level 2): tests that need the registered base
model run only where GHTR_REAL_MODEL names its record; anywhere else they are not run and the summary says so by name
and count, never as "skipped". Loaded by the tests' conftest (and with `-p ghtr.testing`).
"""
import os

import pytest

MARK = "real_model"
VARIABLE = "GHTR_REAL_MODEL"
_NOT_RUN = pytest.StashKey()


def pytest_configure(config):
    config.addinivalue_line("markers", f"{MARK}: needs the registered base model ({VARIABLE}); reported by name where "
                                       "it cannot run")
    config.stash[_NOT_RUN] = []


def pytest_collection_modifyitems(config, items):
    if os.environ.get(VARIABLE):
        return
    held = [item for item in items if item.get_closest_marker(MARK)]
    if held:
        items[:] = [item for item in items if not item.get_closest_marker(MARK)]
        config.hook.pytest_deselected(items=held)
        config.stash[_NOT_RUN].extend(item.nodeid for item in held)
    if hasattr(config, "workeroutput"):                       # an xdist worker: hand the names to the controller
        config.workeroutput["ghtr_not_run"] = list(config.stash[_NOT_RUN])


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error):
    """xdist controller: every worker collects the same tests, so take one worker's list."""
    names = getattr(node, "workeroutput", {}).get("ghtr_not_run", [])
    stash = node.config.stash[_NOT_RUN]
    if names and not stash:
        stash.extend(names)


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    names = config.stash[_NOT_RUN]
    if names:
        n = len(names)
        terminalreporter.write_line(f"not run here: needs the real model input: {n} test{'s' if n != 1 else ''} "
                                    f"({', '.join(names)})")
