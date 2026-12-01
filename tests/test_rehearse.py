"""rehearsal: One rehearsal command, two levels.

`ghtr rehearse --config FILE` runs the links in a fixed order and prints one line per link, then a verdict line. The
rehearsal stops at the first link that fails: that link says why, every later link says "not run". The exact line format
is asserted here once; a later link changes only the expected states below, never the format.
"""
import re

import pytest





LINKS = ["config", "ledger", "routing", "catalogue", "test-set", "old-test", "training-set", "card", "training",
         "reading", "scoring", "soup", "desk"]          # old-test added 2026-12-01: the old test carried and accepted
HEADER = re.compile(r"^rehearse level 1 run (?P<run>\d{8}T\d{6}Z) version (?P<version>\S+)$")
LINE = re.compile(r"^(?P<link>[a-z-]+): (?P<state>PASS|FAIL)(?: (?P<why>\S.*))?$")
VERDICT = re.compile(r"^rehearse level 1: (?:PASS|FAIL at (?P<at>[a-z-]+))$")

# What each link prints today. A new link's implementation commit moves it from "FAIL not built yet" to "PASS" and
# moves the stopping point one link on.
EXPECTED = {"config": ("PASS", None), "ledger": ("PASS", None), "routing": ("PASS", None),
            "catalogue": ("PASS", None), "test-set": ("PASS", None), "old-test": ("PASS", None),
            "training-set": ("PASS", None),
            "card": ("PASS", None), "training": ("PASS", None), "reading": ("PASS", None),
            "scoring": ("PASS", None), "soup": ("PASS", None), "desk": ("PASS", None)}
EXPECTED.update({link: ("FAIL", "not run") for link in LINKS if link not in EXPECTED})


def parse(out):
    lines = out.rstrip("\n").split("\n")
    head, body, verdict = lines[0], lines[1:-1], lines[-1]
    assert HEADER.match(head), head
    states = {}
    for line in body:
        m = LINE.match(line)
        assert m, f"bad line format: {line!r}"
        states[m["link"]] = (m["state"], m["why"])
    assert list(states) == LINKS, list(states)
    m = VERDICT.match(verdict)
    assert m, verdict
    return HEADER.match(head), states, m["at"]


@pytest.mark.xfail(strict=True, reason="tests-first: the old-test link in the level-1 rehearsal (2026-12-01)")
def test_rehearse_level1(sample_setup, capsys):
    """rehearsal: One rehearsal command, two levels"""
    from ghtr import release
    from ghtr.cli import main

    code = main(["rehearse", "--config", str(sample_setup["config"])])
    out = capsys.readouterr().out
    head, states, at = parse(out)
    assert head["version"] == release.stamp()
    assert states == EXPECTED
    first_fail = next((link for link in LINKS if EXPECTED[link][0] == "FAIL"), None)
    assert at == first_fail
    assert code == (0 if first_fail is None else 1)


def test_rehearse_report_is_the_printed_text(sample_setup, capsys):
    """rehearsal: One rehearsal command, two levels"""
    from ghtr.cli import main

    main(["rehearse", "--config", str(sample_setup["config"])])
    out = capsys.readouterr().out
    run = HEADER.match(out.split("\n")[0])["run"]
    assert (sample_setup["output_root"] / "rehearse" / run / "report.txt").read_text(encoding="utf-8") == out


@pytest.mark.xfail(strict=True, reason="tests-first: the old-test link in the level-1 rehearsal (2026-12-01)")
def test_known_bad_failing_link_stops_the_rehearsal(sample_setup, capsys, monkeypatch):
    """rehearsal: One rehearsal command, two levels"""
    from ghtr import rehearse
    from ghtr.cli import main

    def broken(ctx):
        raise rehearse.LinkFailed("planted fault")

    monkeypatch.setitem(rehearse.LINK_CHECKS, "config", broken)
    code = main(["rehearse", "--config", str(sample_setup["config"])])
    _, states, at = parse(capsys.readouterr().out)
    assert code == 1 and at == "config"
    assert states["config"] == ("FAIL", "planted fault")
    assert all(states[link] == ("FAIL", "not run") for link in LINKS[1:])


def test_rehearsal_ledger_stays_in_its_run_folder(sample_setup, capsys):
    """rehearsal: One rehearsal command, two levels"""
    from ghtr.cli import main

    main(["rehearse", "--config", str(sample_setup["config"])])
    run = HEADER.match(capsys.readouterr().out.split("\n")[0])["run"]
    assert not (sample_setup["records_root"] / "ledger").exists()
    assert (sample_setup["output_root"] / "rehearse" / run / "records" / "ledger" / "000001" / "records.jsonl").exists()
