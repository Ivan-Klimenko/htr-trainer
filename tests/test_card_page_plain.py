"""The card page in plain words (release 25, research 2026-12-04 on card R's first page by command).

On top of release 24: the header holds the card's `title` and `summary` (the card author's words; a card approved
before these fields existed takes them from records/card_titles.toml, [cards."<id>"] title, summary, source), the
experiment's cards with their seeds and the release that wrote the page; "How lines were decided" counts the
agreement run's reads per side and puts their names in a closed details; "Who wrote the labels" names the label
sources plainly (fixed in the package) with rows and showings as two columns; "Training and validation" has the four
columns part, lines, used?, how; the test part gives the scored lines as the owner's cuts plus fixed pictures, the
read-not-scored groups, and every group kept out of the test with its reason (the version record); a page with
--old-labels shows three machine groups (label changed, new lines, label unchanged), five each; known values print in
plain form (the saved model, the pictures) with the raw value in the details; numbers have thousands separators; a
test sample says whether it is the owner's cut or a fixed picture.
"""
import json

import pytest

from test_card_method_only import p2f_with_validation  # noqa: F401  (machine labels of method p2f/1)
from test_card_page import Page, _page, _parse
from test_cards import _edit_card, prepared  # noqa: F401
from test_read_lines_agree import _run

TITLE = "Card C: PLANTED-TITLE in the owner's words"
SUMMARY = "PLANTED-SUMMARY: one line saying what the card does."


def _header(folder):
    text = (folder / "page.html").read_text(encoding="utf-8")
    return text[text.index("<header>"):text.index("</header>")]


def test_the_header_holds_the_title_summary_cards_seeds_and_release(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import __version__

    _edit_card(sample_setup, 'purpose = ', f'title = "{TITLE}"\nsummary = "{SUMMARY}"\npurpose = ')
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    header = _header(folder)
    assert f"<h1>{TITLE}</h1>".replace("'", "&#x27;") in header
    assert SUMMARY in header
    assert "C0001" in header and "seed 1" in header
    assert f"release {__version__}" in header


def test_a_card_approved_before_the_fields_takes_them_from_the_titles_record(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    (sample_setup["records_root"] / "card_titles.toml").write_text(
        f'[cards."C0001"]\ntitle = "{TITLE}"\nsummary = "{SUMMARY}"\nsource = "made-up words for the sample"\n',
        encoding="utf-8")
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    header = _header(folder)
    assert "PLANTED-TITLE" in header and SUMMARY in header


def test_a_card_without_a_title_says_so_in_its_header(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    assert "<h1>C0001</h1>" in _header(folder) and "no title on the card" in _header(folder)


def test_the_agreement_runs_reads_are_counted_per_side_with_their_names_closed(p2f_with_validation, capsys):
    """cards: A card before every run, approved by the owner"""
    from test_card_method_only import _build
    from ghtr import trainset

    s = p2f_with_validation
    trainset.write(s["cfg"], _build(s))
    path = s["records_root"] / "label_methods.toml"
    text = path.read_text(encoding="utf-8")
    head, _, rest = text.partition('[methods."p2f/1"]\n')
    table, sep, after = rest.partition("\n[")
    table = "\n".join(x for x in table.split("\n") if not x.startswith("threshold_source = "))
    table += ('\nthreshold_source = "the agreement run planted-join decided which lines agree (side a ra1, ra2, ra3; '
              'side b rb1, rb2)"')
    path.write_text(head + '[methods."p2f/1"]\n' + table + sep + after, encoding="utf-8")
    report = s["output_root"] / "labels-agree" / "planted-join"
    report.mkdir(parents=True)
    (report / "report.json").write_text(json.dumps({"reads": {"a": ["ra1", "ra2", "ra3"], "b": ["rb1", "rb2"]}}),
                                        encoding="utf-8")
    code, out = _run(capsys, "card", "page", "C0001", "--config", str(s["config"]))
    assert code == 0, out
    [folder] = (s["records_root"] / "pages" / "C0001").glob("*/*")    # corrected 2026-12-04 (release 26): <sha16>/<release>
    html = (folder / "page.html").read_text(encoding="utf-8")
    made = html[html.index("<h2>How the data were made</h2>"):html.index("<h2>All the data")]
    assert "side a: 3 reads, side b: 2 reads" in made
    closed = made[made.index("<details>"):made.index("</details>")]
    assert all(name in closed for name in ("ra1", "ra2", "ra3", "rb1", "rb2"))
    assert "ra1, ra2, ra3" not in made.replace(closed, "")


def test_label_sources_have_plain_names_and_two_columns(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import card_page

    assert card_page.SOURCE_NAMES == {"arbiter": "machine-labelled by the two readers and the dictionary",
                                      "base": "machine-labelled", "owner": "typed by the owner",
                                      "synthetic": "synthetic",
                                      "english": "English: IAM handwriting or synthetic English"}   # 2026-12-10
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    html = (folder / "page.html").read_text(encoding="utf-8")
    who = html[html.index("<h3>Who wrote the labels</h3>"):]
    who = who[:who.index("</table>")]
    assert "<th>Labels by</th><th class=\"n\">Rows</th><th class=\"n\">Showings per pass</th>" in who
    assert "typed by the owner" in who and "owner: rows" not in who


def test_training_and_validation_have_four_columns(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    html = (folder / "page.html").read_text(encoding="utf-8")
    part = html[html.index("<h3>Training and validation</h3>"):]
    part = part[:part.index("</table>")]
    assert "<th>Part</th><th class=\"n\">Lines</th><th>Used?</th><th>How</th>" in part


def test_the_test_part_names_scored_read_and_kept_out_lines(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import testset

    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    home = prepared["tests_home"]
    rows, record = testset.read_version(home, testset.current(home))
    html = (folder / "page.html").read_text(encoding="utf-8")
    part = html[html.index("<h3>Test</h3>"):html.index("<h3>Outside")]
    headline = [r for r in rows if r["set"] == "headline"]
    own = sum(1 for r in headline if r.get("picture_rule") is not None)
    # corrected 2026-12-04 (release 25, second tests commit): every row of the agreed page, each from the version
    # record's sets. before: only the owner's-cuts row was checked
    want = {"Scored lines on the owner&#x27;s cuts": own, "Scored lines from fixed pictures": len(headline) - own}
    sets = record.get("sets") or {}
    if sets.get("old-style"):
        want["Read, not scored: old-style"] = sets["old-style"]
    if sets.get("foreign"):
        want["Read, not in the headline: foreign"] = sets["foreign"]
    for label, n in want.items():
        assert f"<td>{label}</td><td class=\"n\" data-source=" in part, label
        cell = part[part.index(f"<td>{label}</td>"):]
        assert f">{n:,}</td>" in cell[:cell.index("</tr>")], label
    for group in record.get("left_out_groups") or []:
        assert group["reason"].replace('"', "&quot;").replace("'", "&#x27;") in part


# corrected 2026-12-04 (release 25, second tests commit): the third group, unchanged lines; the sample fixture has two
# machine lines, so the three groups are shown over two cases. before: changed and new only, in one case
@pytest.mark.parametrize("case", ["one changed", "one new"])
def test_a_relabel_page_has_three_machine_groups(p2f_with_validation, capsys, case):
    """cards: Sheets show the model's actual input"""
    import shutil

    from test_card_method_only import _build
    from ghtr import cards, trainset
    from ghtr.loader import MANIFESTS

    s = p2f_with_validation
    trainset.write(s["cfg"], _build(s))
    out_root = s["output_root"] / "trainsets"
    shutil.copytree(out_root / "C0001-train", out_root / "old-train")
    path = out_root / "old-train" / MANIFESTS["train"]
    path.chmod(0o644)
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    machine = [r for r in rows if r["label_source"] not in ("owner", "synthetic")]
    assert len(machine) == 2
    if case == "one changed":
        machine[0]["text"] = machine[0]["text"] + "ა"
        want = {"machine changed": [machine[0]["id"]], "machine unchanged": [machine[1]["id"]]}
    else:
        rows.remove(machine[1])                                 # a machine line the old set did not train: "new"
        want = {"machine new": [machine[1]["id"]], "machine unchanged": [machine[0]["id"]]}
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    code, out = _run(capsys, "card", "page", "C0001", "--old-labels", "old-train", "--config", str(s["config"]))
    assert code == 0, out
    [folder] = (s["records_root"] / "pages" / "C0001").glob("*/*")    # corrected 2026-12-04 (release 26): <sha16>/<release>
    shown = {}
    for img in _parse(folder).images:
        if img["data-kind"].startswith("machine"):
            shown.setdefault(img["data-kind"], []).append(img["data-row"])
    assert shown == want and cards.PAGE_SAMPLES == 5


def test_known_values_in_plain_form_and_numbers_with_separators(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import card_page

    assert card_page.plain_value("choose", "mean of the checkpoints at mean_steps", {"mean_steps": [2693, 3490, 4286]}) \
        == "the exact average of steps 2,693 / 3,490 / 4,286"
    assert card_page.plain_value("view", "V2/2", {"max_width": 2400}) == \
        "the taller kind, read at stored height; width limit 2,400 px"
    assert card_page.plain_value("view", "T", {"max_width": 2400}) == "plain, as cut; width limit 2,400 px"
    assert card_page.number(68568) == "68,568" and card_page.number(0.0003) == "0.0003"
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    html = (folder / "page.html").read_text(encoding="utf-8")
    settings = html[html.index("<h2>Settings</h2>"):html.index("<h2>Stops")]
    assert "<summary>All settings</summary>" in settings


def test_a_test_sample_says_owner_cut_or_fixed_picture(sample_setup, prepared, capsys):  # noqa: F811
    """cards: Sheets show the model's actual input"""
    from ghtr import testset

    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    home = prepared["tests_home"]
    rows = {r["id"]: r for r in testset.read_version(home, testset.current(home))[0]}
    html = (folder / "page.html").read_text(encoding="utf-8")
    p = Page()
    p.feed(html)
    tests = [img for img in p.images if img["data-kind"] == "test"]
    assert tests
    for img in tests:
        want = "the owner's cut" if rows[img["data-row"]].get("picture_rule") is not None else "a fixed picture"
        assert img["data-picture"] == want
