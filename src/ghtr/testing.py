"""The test suite's named group `real_model` (spec training, rehearsal level 2): tests that need the registered base
model run only where GHTR_REAL_MODEL names its record; anywhere else they are not run and the summary says so by name
and count, never as "skipped". Loaded by the tests' conftest (and with `-p ghtr.testing`).
"""
import gc
import os
import signal

import pytest

MARK = "real_model"
VARIABLE = "GHTR_REAL_MODEL"
_NOT_RUN = pytest.StashKey()


LIMITS = "limits"
LEFT_GB = 1.0             # GPU memory a real_model test may leave behind after its teardown


def pytest_configure(config):
    config.addinivalue_line("markers", f"{MARK}: needs the registered base model ({VARIABLE}); reported by name where "
                                       "it cannot run")
    config.addinivalue_line("markers", f"{LIMITS}(peak_gb, minutes): a {MARK} test's peak GPU memory and time limit")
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


# --- limits: every real_model test states its peak GPU memory and time; past the time it fails, it never hangs -------

def _cuda():
    try:
        import torch
    except ImportError:
        return None
    return torch if torch.cuda.is_available() else None


def pytest_runtest_setup(item):
    if item.get_closest_marker(MARK) is None:
        return
    if item.get_closest_marker(LIMITS) is None:
        pytest.fail(f"{item.nodeid}: a {MARK} test that states no peak memory and time limit", pytrace=False)
    torch = _cuda()
    if torch is not None:
        torch.cuda.reset_peak_memory_stats()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    limits = item.get_closest_marker(LIMITS) if item.get_closest_marker(MARK) else None
    if limits is None:
        yield
        return
    minutes = limits.kwargs["minutes"]

    def over(signum, frame):
        pytest.fail(f"{item.name}: past its time limit of {minutes} minutes", pytrace=False)

    previous = signal.signal(signal.SIGALRM, over)
    signal.setitimer(signal.ITIMER_REAL, minutes * 60)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


def pytest_runtest_teardown(item, nextitem):
    limits = item.get_closest_marker(LIMITS) if item.get_closest_marker(MARK) else None
    if limits is None:
        return
    gc.collect()
    torch = _cuda()
    if torch is None:
        return
    peak = torch.cuda.max_memory_allocated() / 1e9
    torch.cuda.empty_cache()
    left = torch.cuda.memory_allocated() / 1e9
    item.user_properties += [("peak_gb", round(peak, 2)), ("stated_peak_gb", limits.kwargs["peak_gb"]),
                             ("left_gb", round(left, 3))]
    if peak > limits.kwargs["peak_gb"]:
        pytest.fail(f"{item.name}: peak GPU memory {peak:.1f} GB over its stated {limits.kwargs['peak_gb']} GB",
                    pytrace=False)
    if left > LEFT_GB:
        pytest.fail(f"{item.name}: left {left:.1f} GB on the GPU after its teardown", pytrace=False)
