"""The card page (release 24, owner 2026-12-04 about 09:00: "The card building should be the projection agent
responsibility, you could just provide the link to me. And the card should be made in permanent script").

`ghtr card page CARD [--old-labels SET] --config C` writes <records root>/pages/<card>/<card sha256 prefix>/page.html
and its pictures under samples/ beside it, once (a second run that gives other bytes refuses). The page is a fragment:
its own <title>, the font <link>, <style>, then the content; no <!doctype>, <html>, <head>, <body> or <script>; every
other path relative. Its sections and their order are fixed in the package (cards.PAGE_SECTIONS); a section with
nothing to say prints "nothing"; "How the data were made" is required (no set, or no set plan: refused, no page); every
count in the data, scoring, settings and stops sections sits in an element naming its source record
(data-source="<root name>:<path inside the root>"); samples are seeded by the card (cards.pick), one group per kind
present, each picture the trainer's loader's own (open_picture) beside the model input the card's model is given
(models.input_maker: the CPU picture preparation the sheet uses; no model is loaded); with --old-labels SET, lines
whose label differs from SET's show the old label beside the new. The card's own words are printed as they are; the
page adds only fixed headings and table labels.
"""
import json
import shutil
from html.parser import HTMLParser

import pytest

pytestmark = pytest.mark.xfail(reason="tests-first: release 26 (2026-12-04)")

from test_card_method_only import _build, p2f_with_validation  # noqa: F401  (machine labels of method p2f/1)
from test_cards import NOW, _cfg, _edit_card, _ready, prepared  # noqa: F401  (the sample ledger, catalogue and test version)
from test_read_lines_agree import _run

SECTIONS = ("What it is", "What differs from the reference card", "How the data were made",
            "All the data and where each part goes", "How it is scored", "Settings", "Stops, time and cost",
            "Known limits", "Samples as the model receives them")
COUNTED = SECTIONS[2:7]                        # the sections whose every number names its source


class Page(HTMLParser):
    """The page's sections (h2 -> its text runs, each with the data-source of its innermost sourced element), its
    images and its other tags."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.sections, self.order, self.tags, self.images, self.links = {}, [], [], [], []
        self.current, self.in_h2, self.stack = None, False, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append(tag)
        if tag == "h2":
            self.in_h2 = True
        if tag == "img":
            self.images.append(a)
        if tag in ("link", "a") and (a.get("href")):
            self.links.append(a["href"])
        if tag not in ("img", "link", "meta", "br"):
            self.stack.append(a.get("data-source"))

    def handle_endtag(self, tag):
        if tag == "h2":
            self.in_h2 = False
        if tag not in ("img", "link", "meta", "br") and self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if self.in_h2:
            self.current = data.strip()
            self.order.append(self.current)
            self.sections[self.current] = []
        elif self.current and data.strip():
            source = next((s for s in reversed(self.stack) if s), None)
            self.sections[self.current].append((data.strip(), source))


def _page(sample_setup, prepared, capsys, *extra, card_id="C0001", build=True):  # noqa: F811
    from ghtr import cards

    if build:
        _ready(prepared, card_id=card_id, approve=False)
    code, out = _run(capsys, "card", "page", card_id, *extra, "--config", str(sample_setup["config"]))
    card = cards.load(prepared["cfg"], card_id)
    from ghtr import card_page

    # corrected 2026-12-04 (release 26): one page per card version and release, in its own folder. before: pages/<card>/<sha16>
    folder = sample_setup["records_root"] / "pages" / card_id / card.sha256[:16] / card_page.release_name()
    return code, out, folder


def _parse(folder):
    p = Page()
    p.feed((folder / "page.html").read_text(encoding="utf-8"))
    return p


def test_the_sections_in_their_fixed_order(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr import cards

    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    assert tuple(cards.PAGE_SECTIONS) == SECTIONS
    assert tuple(_parse(folder).order) == SECTIONS
    assert str(folder / "page.html") in out


def test_the_page_is_a_fragment_with_relative_paths_and_no_script(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    text = (folder / "page.html").read_text(encoding="utf-8")
    assert text.startswith("<title>")
    page = _parse(folder)
    assert not {"html", "head", "body", "script"} & set(page.tags) and "<!doctype" not in text.lower()
    assert "style" in page.tags
    fonts = [h for h in page.links if h.startswith("https://")]
    assert fonts == [h for h in page.links if h.startswith("https://fonts.googleapis.com/css2?")] and len(fonts) == 1
    assert all(not img["src"].startswith(("/", "http", "data:")) and (folder / img["src"]).is_file()
               for img in page.images)


def test_a_section_with_nothing_to_say_prints_nothing(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)          # the sample card has no cautions
    assert code == 0, out
    assert [t for t, _ in _parse(folder).sections["Known limits"]] == ["nothing"]


def test_how_the_data_were_made_is_required(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys, build=False)          # no set built
    assert code == 2 and "C0001: trainset C0001-train does not exist" in out, out
    assert not folder.exists()
    _ready(prepared, approve=False)
    (sample_setup["output_root"] / "trainsets" / "C0001-train" / "plan.json").unlink()
    code, out, folder = _page(sample_setup, prepared, capsys, build=False)
    assert code == 2 and "C0001: How the data were made: the set's plan.json is missing" in out, out
    assert not folder.exists()


def test_every_count_names_its_source_record(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    page = _parse(folder)
    for section in COUNTED:
        runs = page.sections[section]
        assert runs, section
        unsourced = [t for t, s in runs if any(ch.isdigit() for ch in t) and not s]
        assert unsourced == [], (section, unsourced)
        for _, source in runs:
            if source:
                root, _, path = source.partition(":")
                assert root in ("data_root", "output_root", "model_root", "records_root") and path, source
                assert (sample_setup[root] / path).exists(), source


def test_samples_are_seeded_and_the_page_is_the_same_twice(sample_setup, prepared, capsys):  # noqa: F811
    """cards: Sheets show the model's actual input"""
    from ghtr import cards
    from ghtr.loader import read_manifest

    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    first = (folder / "page.html").read_bytes()
    pictures = {p.name: p.read_bytes() for p in (folder / "samples").iterdir()}
    code, out, _ = _page(sample_setup, prepared, capsys, build=False)          # the same card: the same bytes
    assert code == 0, out
    shutil.rmtree(sample_setup["records_root"] / "pages")
    code, out, _ = _page(sample_setup, prepared, capsys, build=False)
    assert code == 0, out
    assert (folder / "page.html").read_bytes() == first
    assert {p.name: p.read_bytes() for p in (folder / "samples").iterdir()} == pictures
    rows = read_manifest(sample_setup["output_root"] / "trainsets" / "C0001-train", "train")
    owner = [r for r in rows if r["label_source"] == "owner"]
    shown = [img["data-row"] for img in _parse(folder).images if img.get("data-kind") == "owner"]
    # corrected 2026-12-04 (release 24, second tests commit): the page's own number per kind. before: cards.pick(owner, "C0001")
    assert shown == [r["id"] for r in cards.pick(owner, "C0001", cards.PAGE_SAMPLES)]
    kinds = {img["data-kind"] for img in _parse(folder).images}
    assert {"owner", "test"} <= kinds and kinds <= {"owner", "machine", "synthetic", "validation", "test"}


def test_a_sample_is_the_loaders_picture_beside_the_models_input(sample_setup, prepared, capsys):  # noqa: F811
    """cards: Sheets show the model's actual input
    The model input comes from models.input_maker, the CPU picture preparation the sheet uses: no model is loaded."""
    from PIL import Image

    from ghtr import cards, models
    from ghtr.loader import open_picture, read_manifest

    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    cfg = _cfg(sample_setup)
    card = cards.load(cfg, "C0001")
    ts = sample_setup["output_root"] / "trainsets" / "C0001-train"
    rows = {r["id"]: r for r in read_manifest(ts, "train")}
    make_input = models.input_maker(cfg, card)
    owner = [img for img in _parse(folder).images if img.get("data-kind") == "owner"]
    assert owner
    for img in owner:
        picture = open_picture(ts, rows[img["data-row"]])
        with Image.open(folder / img["src"]) as shown:
            assert shown.size == picture.size and shown.convert("RGB").tobytes() == picture.convert("RGB").tobytes()
        assert json.loads(img["data-model-input"]) == json.loads(json.dumps(make_input(picture)))


def test_a_relabel_card_shows_the_old_label_beside_the_new(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    from ghtr.loader import MANIFESTS

    _ready(prepared, approve=False)
    out_root = sample_setup["output_root"] / "trainsets"
    shutil.copytree(out_root / "C0001-train", out_root / "old-train")
    path = out_root / "old-train" / MANIFESTS["train"]
    path.chmod(0o644)
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
    changed = {}
    for row in rows[:2]:                                         # two lines with another label in the old set
        changed[row["label"]] = row["text"] = row["text"] + "ა"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    code, out, folder = _page(sample_setup, prepared, capsys, "--old-labels", "old-train", build=False)
    assert code == 0, out
    page = _parse(folder)
    olds = {img["data-row-label"]: img.get("data-old-label") for img in page.images if img.get("data-old-label")}
    assert olds == changed
    texts = [t for t, _ in page.sections["Samples as the model receives them"]]
    assert all(any(old in t for t in texts) for old in changed.values())


def test_the_page_on_record_is_never_rewritten(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner"""
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    page = folder / "page.html"
    page.chmod(0o644)
    page.write_text(page.read_text(encoding="utf-8") + "<p>changed</p>\n", encoding="utf-8")
    code, out, _ = _page(sample_setup, prepared, capsys, build=False)
    assert code == 2 and "C0001: the page on record differs from the page this card now gives" in out, out


PLANTED = {"differences": "PLANTED-DIFFERENCE-1", "cautions": "PLANTED-CAUTION-1",
           "chosen_without_the_owner": "PLANTED-CHOSEN-1", "predictions": "PLANTED-PREDICTION-1 (made by the sample)"}


def test_the_cards_own_words_stand_verbatim_in_their_sections(sample_setup, prepared, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner
    Every item of differences under "What differs", every caution and every choice made without the owner under
    "Known limits", the predictions with who made them under "What it is": the card's words as they are."""
    _edit_card(sample_setup, 'differences = ["first card: nothing to compare with"]',
               'differences = ["first card: nothing to compare with", "PLANTED-DIFFERENCE-1"]\n'
               'cautions = ["PLANTED-CAUTION-1", "PLANTED-CAUTION-2"]\nchosen_without_the_owner = ["PLANTED-CHOSEN-1"]')
    _edit_card(sample_setup, 'predictions = ["the tiny model reads none',
               'predictions = ["PLANTED-PREDICTION-1 (made by the sample)", "the tiny model reads none')
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    page = _parse(folder)
    texts = {name: " ".join(t for t, _ in runs) for name, runs in page.sections.items()}
    where = {"PLANTED-DIFFERENCE-1": "What differs from the reference card", "first card: nothing to compare with":
             "What differs from the reference card", "PLANTED-CAUTION-1": "Known limits", "PLANTED-CAUTION-2":
             "Known limits", "PLANTED-CHOSEN-1": "Known limits",
             "PLANTED-PREDICTION-1 (made by the sample)": "What it is"}
    for words, section in where.items():
        assert words in texts[section], (words, section)
        assert [s for s, x in texts.items() if words in x] == [section], words          # in that section only
    assert "nothing" not in [t for t, _ in page.sections["Known limits"]]


def test_the_readers_why_from_the_method_record(p2f_with_validation, capsys):  # noqa: F811
    """cards: A card before every run, approved by the owner
    "How the data were made" prints the set's label method and the method record's readers_chosen as they are."""
    from ghtr import trainset

    s = p2f_with_validation
    trainset.write(s["cfg"], _build(s))
    path = s["records_root"] / "label_methods.toml"
    text = path.read_text(encoding="utf-8")
    assert text.count('[methods."p2f/1"]\n') == 1
    path.write_text(text.replace('[methods."p2f/1"]\n', '[methods."p2f/1"]\nreaders_chosen = "PLANTED-READERS-WHY"\n'),
                    encoding="utf-8")
    code, out = _run(capsys, "card", "page", "C0001", "--config", str(s["config"]))
    assert code == 0, out
    [folder] = (s["records_root"] / "pages" / "C0001").glob("*/*")    # corrected 2026-12-04 (release 26): <sha16>/<release>
    texts = " ".join(t for t, _ in _parse(folder).sections["How the data were made"])
    assert "p2f/1" in texts and "PLANTED-READERS-WHY" in texts


def test_a_fixed_number_of_samples_per_kind(sample_setup, prepared, capsys):  # noqa: F811
    """cards: Sheets show the model's actual input"""
    from ghtr import cards, testset
    from ghtr.loader import read_manifest

    assert cards.PAGE_SAMPLES == 5                               # the agreed page shows four to six of each kind
    code, out, folder = _page(sample_setup, prepared, capsys)
    assert code == 0, out
    ts = sample_setup["output_root"] / "trainsets" / "C0001-train"
    train = read_manifest(ts, "train")
    tests_home = prepared["tests_home"]
    available = {"owner": sum(r["label_source"] == "owner" for r in train),
                 "machine": sum(r["label_source"] not in ("owner", "synthetic") for r in train),
                 "synthetic": len(read_manifest(ts, "synthetic")), "validation": len(read_manifest(ts, "validation")),
                 "test": len(testset.read_version(tests_home, testset.current(tests_home))[0])}
    shown = {}
    for img in _parse(folder).images:
        shown[img["data-kind"]] = shown.get(img["data-kind"], 0) + 1
    assert shown == {k: min(cards.PAGE_SAMPLES, n) for k, n in available.items() if n}
