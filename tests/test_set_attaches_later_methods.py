"""A set on a named build takes the label methods registered after that build (release 19, 2026-12-04).

A catalogue build attaches every registered method's readings to its lines when it is built. A set built on an existing
build (`trainset build --catalogue BUILD`, release 16) therefore saw no reading of a method registered after it (the
night of 3 December: 0 machine rows). Now the methods the build does not hold (not in its record's machine_labels) are
attached to its lines in memory at set time, by the same labels.attach (by line, the cut as the row gives it); nothing
is written to the catalogue folder; the plan records them (`methods_attached_at_set_time`), and the rebuild check
attaches the same ones. A set is refused, nothing written, when its card's label method gives it no machine row or its
card's validation label method gives it no validation row.
"""
import json

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 19 (2026-12-04)")


from test_labels_register import AGREED, _register, _set, registered_setup  # noqa: F401
from test_machine_import import _rebuild
from test_read_lines_agree import _run

BUILD = "20260109T120000Z"


def _registered(s, capsys):
    """agree/1 registered from ag1, whose report names the build written before it."""
    report = s["output_root"] / "labels-agree" / "ag1" / "report.json"
    report.write_text(json.dumps({**json.loads(report.read_text(encoding="utf-8")), "catalogue_build": BUILD}),
                      encoding="utf-8")
    code, out = _register(capsys, s)
    assert code == 0, out
    from ghtr import catalogue
    return catalogue.read_build(s["output_root"] / "catalogue" / BUILD)


def _machine(ts):
    return {r["label"]: r for r in ts.rows if r["label_source"] not in ("owner", "synthetic")}


def test_a_method_registered_after_the_build_is_attached_at_set_time(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    from ghtr import trainset

    s = registered_setup
    old = _registered(s, capsys)
    folder = s["output_root"] / "catalogue" / BUILD
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    assert "agree/1" not in old.record["machine_labels"]["methods"]
    assert trainset.attach_methods_after(s["cfg"], old) == ["agree/1"]
    ts = _set(s, old, False)
    assert _machine(ts)["docB/p1/l02"]["text"] == AGREED
    assert ts.plan["methods_attached_at_set_time"] == ["agree/1"]
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before           # nothing written to the build


def test_its_rows_equal_a_set_on_a_fresh_build_that_holds_the_method(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    from ghtr import trainset

    s = registered_setup
    old = _registered(s, capsys)
    trainset.attach_methods_after(s["cfg"], old)
    fresh = _rebuild(s)                                   # built now: holds agree/1 from the start
    assert "agree/1" in fresh.record["machine_labels"]["methods"]
    assert trainset.attach_methods_after(s["cfg"], fresh) == []
    named, built_now = _set(s, old, False), _set(s, fresh, False)
    assert named.rows == built_now.rows and named.validation == built_now.validation


def test_a_build_that_holds_every_method_attaches_nothing(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    from ghtr import trainset

    s = registered_setup
    _registered(s, capsys)
    fresh = _rebuild(s)
    before = json.dumps({k: v["machine"] for k, v in fresh.lines.items()}, sort_keys=True)
    assert trainset.attach_methods_after(s["cfg"], fresh) == []
    assert json.dumps({k: v["machine"] for k, v in fresh.lines.items()}, sort_keys=True) == before
    assert "methods_attached_at_set_time" not in _set(s, fresh, False).plan


def test_a_method_of_another_build_is_still_refused(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes

    A method registered from another build never rides in at set time (only agree/1, of this build, is attached), and
    a set on another build than its card's method's is refused."""
    from ghtr import trainset

    s = registered_setup
    old = _registered(s, capsys)
    report = s["output_root"] / "labels-agree" / "ag1" / "report.json"
    report.write_text(json.dumps({**json.loads(report.read_text(encoding="utf-8")),
                                  "catalogue_build": "20260110T120000Z"}), encoding="utf-8")
    code, out = _run(capsys, "labels", "register", "ag1", "--method", "agree/2", "--words", "w1", "--readers-why",
                     "made-up: a method of another build", "--config", str(s["config"]))
    assert code == 0, out
    assert trainset.attach_methods_after(s["cfg"], old) == ["agree/1"]
    with pytest.raises(trainset.TrainSetError, match=r"^label method agree/1 was registered from catalogue build "
                                                     rf"{BUILD}; the set would be on 20260110T120000Z"):
        trainset.check_method_build(s["cfg"], {"label_method": "agree/1"}, "20260110T120000Z")


def test_a_set_with_no_machine_row_of_its_method_is_refused(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    from ghtr import trainset

    s = registered_setup
    old = _registered(s, capsys)                          # not attached: the build holds no agree/1 reading
    with pytest.raises(trainset.TrainSetError, match=r"^label method agree/1 gives this set no machine row; nothing "
                                                     r"written"):
        _set(s, old, False)


def test_a_set_with_no_validation_row_of_its_validation_method_is_refused(registered_setup, capsys):
    """labels: A labelling method comes with its whole list of changes"""
    from ghtr import cards, trainset

    s = registered_setup
    old = _registered(s, capsys)
    trainset.attach_methods_after(s["cfg"], old)          # agree/1 holds no validation line
    card = cards.load(s["cfg"], "C0001")
    params = {**card.trainset_params(), "label_method": "agree/1", "arbiter_masks": False,
              "validation_label_method": "agree/1", "weights": {"confirmed": 6, "unconfirmed": 2, "machine": 2}}
    with pytest.raises(trainset.TrainSetError, match=r"^validation label method agree/1 gives this set no validation "
                                                     r"row; nothing written"):
        trainset.build(s["cfg"], old, card.trainset, params, s["now"])


def test_the_rebuild_check_attaches_the_same_methods(registered_setup, capsys):
    """training-set: The plan is what the trainer reads"""
    from ghtr import rebuild, trainset

    s = registered_setup
    old = _registered(s, capsys)
    trainset.attach_methods_after(s["cfg"], old)
    trainset.write(s["cfg"], _set(s, old, False))
    lines, code = rebuild.check(s["cfg"], "C0001-train")
    assert code == 0, lines
