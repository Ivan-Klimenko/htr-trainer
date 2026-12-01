"""cards: the legacy-card list is written by a command (2026-12-02).

`ghtr card legacy add ID [--approved] --owner-words NAME` appends the card's id and its current sha256 to
records/legacy_picture_rule.toml under [cards]: a plain entry, or { sha256 = "...", approved = true } with --approved,
with a comment line naming the owner's words it rests on. The file is append-only: an id already listed is refused by
name, even after its card changed. It refuses an unknown card, a card that names its end rule (picture_ends: not
legacy), a call without the owner's words, and unreleased code outside a sandbox. The file keeps its header first and
reads back with the existing loader (cards.legacy_cards), so the added card loads.
"""
import hashlib

import pytest

WORDS = "w-legacy"


def _setup(sample_setup, card_id="C0099", end_rule=False):
    """A new card copied from C0001 under another id (optionally naming its end rule), and the owner's words file."""
    records = sample_setup["records_root"]
    text = (records / "cards" / "C0001.toml").read_text(encoding="utf-8").replace('id = "C0001"', f'id = "{card_id}"')
    if end_rule:
        text = text.replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\n', 1)
        text = text.replace("[sources]\n", '[sources]\npicture_ends = "made-up: the owner\'s end padding"\n', 1)
    (records / "cards" / f"{card_id}.toml").write_text(text, encoding="utf-8")
    (records / "owner_words").mkdir(exist_ok=True)
    (records / "owner_words" / f"{WORDS}.txt").write_text("made-up words of the owner: yes, as FC1b\n",
                                                          encoding="utf-8")
    return records / "legacy_picture_rule.toml"


def _run(capsys, *argv):
    from ghtr.cli import main

    capsys.readouterr()
    try:
        code = main(list(argv))
    except SystemExit as e:                  # argparse's refusal of an unknown command or option: its exit code
        code = e.code
    out = capsys.readouterr()
    return code, out.out + out.err


@pytest.mark.parametrize("approved", [False, True])
def test_legacy_add_appends_the_card_and_its_sha256(sample_setup, capsys, approved):
    """training: Start receipt"""
    from ghtr import cards
    from ghtr.config import load

    path = _setup(sample_setup)
    before = path.read_text(encoding="utf-8")
    sha = hashlib.sha256((sample_setup["records_root"] / "cards" / "C0099.toml").read_bytes()).hexdigest()
    code, out = _run(capsys, "card", "legacy", "add", "C0099", *(["--approved"] if approved else []),
                     "--owner-words", WORDS, "--config", str(sample_setup["config"]))
    assert code == 0, out
    after = path.read_text(encoding="utf-8")
    assert after.startswith(before)                                    # appended; the header stays first
    assert f"owner_words:{WORDS}" in after[len(before):]
    cfg = load(sample_setup["config"])
    assert cards.legacy_cards(cfg)["C0099"] == {"sha256": sha, "approved": approved}
    assert cards.load(cfg, "C0099").id == "C0099"                      # it loads as a legacy card now


@pytest.mark.parametrize("plant, card_id, extra, message", [
    ("none", "C0098", [], r"C0098: no such card"),
    ("end rule", "C0099", [], r"C0099: names picture_ends, so it is not a legacy card"),
    ("listed", "C0001", [], r"C0001: already listed"),
    ("no words", "C0099", ["--owner-words", "no-such-words"], r"no owner's words"),
])
def test_legacy_add_refuses_by_name(sample_setup, capsys, plant, card_id, extra, message):
    """training: Start receipt"""
    import re

    path = _setup(sample_setup, end_rule=plant == "end rule")
    before = path.read_bytes()
    words = extra or ["--owner-words", WORDS]
    code, out = _run(capsys, "card", "legacy", "add", card_id, *words, "--config", str(sample_setup["config"]))
    assert code == 2 and re.search(message, out), out
    assert path.read_bytes() == before


def test_legacy_add_is_append_only_a_changed_card_is_refused_by_name(sample_setup, capsys):
    """training: Start receipt"""
    path = _setup(sample_setup)
    cfg = str(sample_setup["config"])
    assert _run(capsys, "card", "legacy", "add", "C0099", "--owner-words", WORDS, "--config", cfg)[0] == 0
    card = sample_setup["records_root"] / "cards" / "C0099.toml"
    card.write_text(card.read_text(encoding="utf-8").replace("steps = 20", "steps = 21"), encoding="utf-8")
    before = path.read_bytes()
    code, out = _run(capsys, "card", "legacy", "add", "C0099", "--owner-words", WORDS, "--config", cfg)
    assert code == 2 and "C0099: already listed" in out, out
    assert path.read_bytes() == before


def test_legacy_add_is_a_release_door(sample_setup, tmp_path, monkeypatch, capsys):
    """release: No uncommitted code runs"""
    from ghtr import release
    from test_release import _dirty

    path = _setup(sample_setup)
    before = path.read_bytes()
    dirty, _ = _dirty(tmp_path)
    monkeypatch.setattr(release, "current", lambda: dirty)
    text = sample_setup["config"].read_text(encoding="utf-8")
    real = tmp_path / "real.toml"
    real.write_text("\n".join(x for x in text.splitlines() if not x.startswith("unreleased_code")) + "\n",
                    encoding="utf-8")
    code, out = _run(capsys, "card", "legacy", "add", "C0099", "--owner-words", WORDS, "--config", str(real))
    assert code == 2 and f"ghtr: a legacy card record refused: not a release install ({dirty.stamp}" in out, out
    assert path.read_bytes() == before
