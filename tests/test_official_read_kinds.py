"""The official read whatever the model's view, and research's follow-ups of 2026-12-01 (tests first, for 0.2.23).

- The official picture is the PLAIN picture of the cut as saved, whatever kind the version stores: a V2/n version's
  line is read officially from its T/n picture (no ends, no extra height); the version-kind-equals-view check binds
  only the own-rule read (a V2-trained model such as FC1b is read officially from plain pictures, the mismatch stated
  on its card).
- A row outside the headline on a cutter's cut is read as "cutter cut as saved (no labelled cut)", never "as
  labelled", and the read record counts such rows per set.
- A listed card that names picture_ends has left the legacy behaviour and must name its view.
- A soup's own rule is its members' rule when they agree; an own-rule read of a soup whose members differ is refused.
"""
import pytest

from test_old_test_build import NOW, _catalogue, _setup

k = pytest.mark.xfail(strict=True, reason="tests-first: official read kinds and follow-ups (0.2.23)")


def _version(sample_setup, tmp_path):
    from ghtr import testset

    cfg, home = _setup(sample_setup, tmp_path)
    cat = _catalogue(cfg, home, tmp_path)
    return cfg, testset.build(cfg, cat, NOW, sample_setup["records_root"] / "tests")


@k
@pytest.mark.parametrize("stored, plain", [("T/1", "T/1"), ("T/2", "T/2"), ("V2/1", "T/1"), ("V2/2", "T/2")])
def test_the_official_picture_is_plain_whatever_kind_the_version_stores(sample_setup, tmp_path, stored, plain):
    """reading: Read the way the model trained"""
    from ghtr import pictures, reading

    cfg, version = _version(sample_setup, tmp_path)
    row = next(r for r in version.lines if r["label"] == "docU/p1/o1")            # an owner's fix
    record = {**version.record, "picture_kind": stored}
    got, rule = reading.official_picture(cfg, record, row)
    page = (sample_setup["data_root"] / "pages" / row["page"]).read_bytes()
    assert reading.plain_kind(stored) == plain
    assert got == pictures.line_picture(page, row["outline"], plain, row.get("baseline"), owner_fix=True)
    assert rule == "as labelled: the cut as saved"


@k
@pytest.mark.parametrize("version_kind, view, read, refused", [
    ("V2/2", "V2/2", "as labelled", False), ("T/2", "V2/2", "as labelled", False), ("V2/2", "T/2", "as labelled", False),
    ("V2/2", "V2/2", "own rule", False), ("T/2", "V2/2", "own rule", True)])
def test_the_kind_check_binds_only_the_own_rule_read(version_kind, view, read, refused):
    """reading: Read the way the model trained"""
    from ghtr import reading

    if refused:
        with pytest.raises(reading.ReadError, match=r"test_vX has pictures of kind T/2; the model trained on V2/2"):
            reading.check_kind("test_vX", version_kind, view, read, "the model trained on")
    else:
        reading.check_kind("test_vX", version_kind, view, read, "the model trained on")


@k
def test_a_row_outside_the_headline_on_a_cutters_cut_is_never_called_as_labelled(sample_setup, tmp_path):
    """reading: Read the way the model trained"""
    from ghtr import reading

    cfg, version = _version(sample_setup, tmp_path)
    cutter = next(r for r in version.lines if r["label"].startswith("docT/"))         # the layout's cut
    old_style = {**cutter, "set": "old-style"}
    _, rule = reading.official_picture(cfg, version.record, old_style)
    assert rule == "cutter cut as saved (no labelled cut)"
    reading.check_labelled([old_style])                                                # not refused: not headline
    assert reading.no_labelled_cut([old_style, {**cutter, "set": "foreign"}]) == {"foreign": 1, "old-style": 1}


@k
def test_a_listed_card_naming_its_end_rule_must_name_its_view(sample_setup):
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards
    from ghtr.config import load

    path = sample_setup["records_root"] / "cards" / "C0001.toml"
    text = path.read_text(encoding="utf-8").replace("[recipe]\n", '[recipe]\npicture_ends = "1 body"\n', 1)
    path.write_text(text.replace("[sources]\n", '[sources]\npicture_ends = "made-up"\n', 1), encoding="utf-8")
    with pytest.raises(cards.CardError, match=r"C0001: names picture_ends, so it is not legacy: name the picture kind "
                                              r"\(view\)"):
        cards.load(load(sample_setup["config"]), "C0001")


@k
@pytest.mark.parametrize("member_rules, want", [(["1 body", "1 body"], "1 body"), ([None, None], None),
                                                (["1 body", None], "refused")])
def test_a_soups_own_rule_is_its_members_rule(member_rules, want):
    """soups: An average of models is the exact mean of their changes"""
    from ghtr import reading

    if want == "refused":
        with pytest.raises(reading.ReadError, match=r"soup S: its members trained with different end rules "
                                                    r"\(1 body; 5 % of the width\); an own-rule read needs one"):
            reading.soup_rule("S", member_rules)
    else:
        assert reading.soup_rule("S", member_rules) == want
