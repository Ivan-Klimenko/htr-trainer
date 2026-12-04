"""The card page (release 24; owner 2026-12-04: "the card should be made in permanent script").

`ghtr card page CARD [--old-labels SET]` writes <records root>/pages/<card>/<card sha256 prefix>/page.html and its
pictures (samples/), once. The page is a fragment (its own <title>, the font link, <style>, then the content) in the
fixed look of card_page_style. Its sections and their order are fixed (cards.PAGE_SECTIONS); a section with nothing
to say prints "nothing". The card's own words are printed as they are; the page adds only fixed headings and table
labels. In the data, scoring, settings and stops sections every value sits in an element naming its source record
(data-source="<root name>:<path inside the root>"). Samples: cards.PAGE_SAMPLES of each kind present, picked by
cards.pick (seeded by the card), each the trainer's loader's own picture (open_picture) with the model input the card's
model is given (models.input_maker: the CPU picture preparation the sheet uses; no model is loaded); with --old-labels
SET, a sample whose label differs from SET's shows the old label beside the new.
"""
import html
import io
import json
from pathlib import Path

from . import cards, models, testset
from .card_page_style import FONTS, STYLE, TITLE
from .config import ROOTS
from .labels import read_methods
from .loader import open_picture, read_manifest
from .roots import InputRefused, existing_run, records_home, write_record

KINDS = (("owner", "Training · typed by the owner"), ("machine", "Training · machine-labelled"),
         ("synthetic", "Training · synthetic"), ("validation", "Validation"),
         ("test", "Test · as labelled (the official reading)"))
NOTHING = "nothing"
# Plain names for the set's known exclusion reasons (the wording of the page the owner agreed); a reason not listed
# here prints its record's own text. Matched by the reason's start, in this order.
EXCLUSION_NAMES = (
    ("no owner text (machine labels", "No label: the rule discarded the line, or no reading"),
    ("no reading of the card's", "No label: the rule discarded the line, or no reading"),
    ("a double:", "Doubled cuts"),
    ("the cutter's writing direction is not upright", "Cutter marked the line as turned"),
    ("not upright (turned", "Cutter marked the line as turned"),
    ("printed by the cutter's class", "Printed, by the cutter's class"),
    ("page holds owner text not yet placed", "On a page holding a text of the owner's not yet attached to a line"),
    ("looks like a kept-out page", "On a page that looks like a kept-out page"),
    ("a copy of ", "Copies of training pages among validation"),
    ("inside a stamp box", "Under a stamp"),
    ("document tagged", "Not modern Georgian (tagged another script, mixed)"),
    ("main model is Georgian only", "Not modern Georgian (tagged another script, mixed)"),
    ("a person's text for this line awaits", "A person's text awaiting the owner's confirmation"),
    ("turn marked upside down", "Marked upside down by the owner"),
    ("an owner's flag this package does not know", "Old desk mark"),
)


def page_folder(cfg, card):
    return records_home(cfg, "pages") / card.id / card.sha256[:16]


def esc(value):
    return html.escape(str(value), quote=True)


class Sources:
    """<root name>:<path inside the root> of a file, for data-source."""

    def __init__(self, cfg):
        self.roots = [(name, Path(getattr(cfg, name)).resolve()) for name in ROOTS]

    def of(self, path):
        path = Path(path).resolve()
        for name, root in self.roots:
            if path == root or root in path.parents:
                return f"{name}:{path.relative_to(root).as_posix()}"
        raise cards.CardError(f"{path}: not under any root")


def v(value, source, tag="span", cls=None):
    """A value in an element naming its source."""
    c = f' class="{cls}"' if cls else ""
    return f'<{tag}{c} data-source="{esc(source)}">{esc(value)}</{tag}>'


def section(title, body):
    return f"<section>\n<h2>{esc(title)}</h2>\n{body or '<p>' + NOTHING + '</p>'}\n</section>\n"


def items(values, source=None):
    if not values:
        return ""
    if source is None:
        return "<ul>" + "".join(f"<li>{esc(x)}</li>" for x in values) + "</ul>"
    return "<ul>" + "".join(f"<li>{v(x, source)}</li>" for x in values) + "</ul>"


def table(rows, head=("Part", "Count")):
    """rows: [(label without digits, value, source)]."""
    if not rows:
        return ""
    out = [f'<div class="scroll"><table><thead><tr><th>{esc(head[0])}</th><th class="n">{esc(head[1])}</th></tr>'
           "</thead><tbody>"]
    out += [f'<tr><td>{esc(label)}</td>{v(value, source, "td", "n")}</tr>' for label, value, source in rows]
    return "".join(out) + "</tbody></table></div>"


def what_it_is(card):
    f = card.fields
    out = [f"<p>{esc(f['purpose'])}</p>"]
    out.append("<h3>Outcomes</h3>" + items([f"{k}: {x}" for k, x in f["outcomes"].items()]))
    out.append("<h3>Predictions, written before the run</h3>" + (items(f["predictions"]) or f"<p>{NOTHING}</p>"))
    return "".join(out)


def what_differs(card):
    f = card.fields
    return f"<p><b>Reference:</b> {esc(f['reference'])}</p>" + items(f["differences"])


def how_made(cfg, card, plan, plan_src, methods, methods_src):
    out = []
    build = (plan.get("catalogue_build") or {}).get("build")
    if build:
        out.append(f"<p>The cuts: catalogue build {v(build, plan_src)}.</p>")
    method = (plan.get("machine") or {}).get("method")
    if method:
        record = methods.get(method, {})
        out.append(f"<h3>The label method</h3><p>{v(method, methods_src)}</p>")
        for key, label in (("changes", "What it changes"), ("readers_chosen", "Why these readers"),
                           ("threshold_source", "How lines were decided"), ("source", "Whose decision")):
            value = record.get(key)
            if value:
                value = "; ".join(value) if isinstance(value, list) else value
                out.append(f"<p><b>{esc(label)}:</b> {v(value, methods_src)}</p>")
    else:
        out.append("<p>No machine labels: the owner's lines and the synthetic lines only.</p>")
    by_source = (plan.get("rows") or {}).get("by_source") or {}
    rows = []
    for name, cell in sorted(by_source.items()):
        rows.append((f"{name}: rows", cell.get("rows"), plan_src))
        rows.append((f"{name}: showings per pass", cell.get("samples"), plan_src))
    out.append("<h3>Who wrote the labels</h3>" + (table(rows, ("Labels by", "Count")) or f"<p>{NOTHING}</p>"))
    return "".join(out)


def where_data_goes(plan, plan_src, test_rows, test_src):
    out = []
    r = plan.get("rows") or {}
    rows = [(label, r.get(key), plan_src) for key, label in
            (("real", "Real training rows"), ("synthetic", "Synthetic training rows"),
             ("samples", "Showings per pass"))if r.get(key) is not None]
    val = plan.get("validation") or {}
    if val.get("rows") is not None:
        rows.append(("Validation rows", val["rows"], plan_src))
        rows.append(("Validation documents", len(val.get("documents") or []), plan_src))
    out.append("<h3>Training and validation</h3>" + (table(rows) or f"<p>{NOTHING}</p>"))
    out.append("<h3>Left out of training and validation</h3>" + left_out(plan, plan_src))
    if test_rows is None:
        out.append(f"<h3>Test</h3><p>{NOTHING}</p>")
    else:
        out.append("<h3>Test</h3>" + table([("Test lines of the current version", len(test_rows), test_src)]))
    roles = {}
    for cell in (plan.get("split") or {}).values():
        roles[cell.get("role")] = roles.get(cell.get("role"), 0) + 1
    outside = [(f"Documents with the role {role}", n, plan_src) for role, n in sorted(roles.items())
               if role not in ("training", "validation", "test")]
    out.append("<h3>Outside training, validation and test</h3>"
               + (table(outside, ("What", "Documents")) or f"<p>{NOTHING}</p>"))
    return "".join(out)


def plain_reason(why):
    return next((name for start, name in EXCLUSION_NAMES if why.startswith(start)), None)


def left_out(plan, plan_src):
    """The exclusions under plain names (summed), then every reason as recorded in a closed details."""
    exclusions = plan.get("exclusions") or {}
    if not exclusions:
        return f"<p>{NOTHING}</p>"
    plain, raw = {}, sorted(exclusions.items(), key=lambda kv: (-kv[1], kv[0]))
    for why, n in raw:
        name = plain_reason(why)
        if name is not None:
            plain[name] = plain.get(name, 0) + n
    rows = [(name, n, plan_src) for name, n in sorted(plain.items(), key=lambda kv: (-kv[1], kv[0]))]
    unknown = [(why, n) for why, n in raw if plain_reason(why) is None]
    out = table(rows, ("Why", "Lines"))
    if unknown:
        out += ('<div class="scroll"><table><tbody>' + "".join(
            f'<tr>{v(why, plan_src, "td")}{v(n, plan_src, "td", "n")}</tr>' for why, n in unknown) + "</tbody></table></div>")
    out += ('<details><summary>Every reason as recorded</summary><div class="scroll"><table><tbody>' + "".join(
        f'<tr>{v(why, plan_src, "td")}{v(n, plan_src, "td", "n")}</tr>' for why, n in raw) + "</tbody></table></div></details>")
    return out


def how_scored(card, card_src, current, test_src):
    f = card.fields
    scoring = f.get("scoring") or {}
    out = []
    for key, label in (("official", "Official score"), ("rule", "The rule"), ("view_mismatch", "The mismatch"),
                       ("test", "Test version")):
        if scoring.get(key):
            out.append(f"<p><b>{esc(label)}:</b> {v(scoring[key], card_src)}</p>")
    counts = scoring.get("counts") or {}
    if counts:
        out.append(table([(k.replace("_", " "), n, card_src) for k, n in counts.items()], ("Lines", "Count")))
    ev = (f.get("evaluation") or {}).get("test")
    if ev:
        out.append(f"<p><b>The card's test:</b> {v(ev, card_src)}"
                   + (f"; the current version is {v(current, test_src)}" if current else "") + "</p>")
    return "".join(out)


def joined(*parts):
    return "; ".join(str(x) for x in parts if x not in (None, "", []))


def settings(card, card_src, plan, plan_src):
    """Six plain lines (the agreed page), then every value in a closed details."""
    r, d = card.fields["recipe"], card.fields["data"]
    samples = (plan.get("rows") or {}).get("samples")
    validation = (plan.get("validation") or {}).get("rows")
    lines = [
        ("Model", joined(r.get("model"), r.get("base") and f"base {r['base']}",
                         r.get("lora_rank") and f"LoRA rank {r['lora_rank']}")),
        ("Length", joined(r.get("steps") and f"{r['steps']} steps", r.get("steps_rule"))),
        ("Batch and rate", joined(r.get("batch") and f"batch {r['batch']}", r.get("lr") and f"learning rate {r['lr']}",
                                  r.get("schedule"))),
        ("Saved model", joined(r.get("choose"), r.get("mean_steps") and "steps " + ", ".join(map(str, r["mean_steps"])))),
        ("Pictures", joined(r.get("view") or d.get("picture_ends"), r.get("line_height") and f"height {r['line_height']}",
                            r.get("max_width") and f"width limit {r['max_width']}")),
        ("Validation", joined(r.get("val_every") and f"every {r['val_every']} steps")),
    ]
    from_plan = {"Length": samples is not None and f"{samples} showings per pass",   # the set's own counts
                 "Validation": validation is not None and f"on {validation} lines"}
    top = "".join(f'<div><div class="k">{esc(k)}</div>{v(x, card_src, "div", "v")}'
                  + (v(from_plan[k], plan_src, "div", "v") if from_plan.get(k) else "") + "</div>"
                  for k, x in lines if x)
    cells = []
    for part in ("data", "recipe"):
        for key, value in card.fields[part].items():
            shown = json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
            cells.append(f'<div><div class="k">{esc(key.replace("_", " "))}</div>'
                         f'{v(shown, card_src, "div", "v")}</div>')
    every = ('<details><summary>All settings</summary><div class="two">' + "".join(cells) + "</div></details>"
             if cells else "")
    return ('<div class="two">' + top + "</div>" if top else "") + every


def stops(card, card_src):
    f = card.fields
    out = [f"<p><b>Time:</b> {v(f['duration'], card_src)}</p>"]
    if f.get("time_limit"):
        out.append(f"<p><b>Time limit:</b> {v(f['time_limit'], card_src)}</p>")
    out.append("<p><b>Stops:</b></p>" + items(f["stop"], card_src))
    out.append(f"<p><b>Cost:</b> {v(f['cost'], card_src)}</p>")
    return "".join(out)


def known_limits(card):
    f = card.fields
    out = items(f.get("cautions") or [])
    chosen = f.get("chosen_without_the_owner") or []
    if chosen:
        out += "<h3>Chosen without the owner</h3>" + items(chosen)
    return out


def picture_png(picture):
    buf = io.BytesIO()
    picture.save(buf, format="PNG")
    return buf.getvalue()


def label_html(text, mask):
    out, i = [], 0
    for a, b in sorted(mask or []):
        if a > i:
            out.append(esc(text[i:a]))
        out.append(f'<span class="m" title="hidden from the model">{esc(text[a:b])}</span>')
        i = max(i, b)
    out.append(esc(text[i:]))
    return "".join(out)


def samples(card, make_input, groups, old, files):
    """groups: [(kind, heading, folder, rows)] -> the section's html; the pictures into files."""
    out = []
    for kind, heading, folder, rows in groups:
        picked = cards.pick(rows, card.id, cards.PAGE_SAMPLES)
        if not picked:
            continue
        out.append(f'<div class="kind"><h3>{esc(heading)}</h3>')
        for row in picked:
            picture = open_picture(folder, row)
            record = make_input(picture)
            name = f"samples/{len(files) + 1:03d}.png"
            files[name] = picture_png(picture)
            width = int(record.get("width", picture.width)) if isinstance(record, dict) else picture.width
            height = int(record.get("height", picture.height)) if isinstance(record, dict) else picture.height
            attrs = {"src": name, "alt": f"line picture {row['label']}", "width": max(1, width // 2),
                     "height": max(1, height // 2), "data-kind": kind, "data-row": row["id"],
                     "data-row-label": row["label"],
                     "data-model-input": json.dumps(record, ensure_ascii=False, sort_keys=True)}
            before = old.get(row["id"])
            changed = before is not None and before != row["text"]
            if changed:
                attrs["data-old-label"] = before
            out.append('<div class="sample"><div class="strip"><img '
                       + " ".join(f'{k}="{esc(x)}"' for k, x in attrs.items()) + "></div>")
            out.append(f'<div class="label">{label_html(row["text"], row.get("mask"))}</div>')
            if changed:
                out.append(f'<div class="old"><span class="oldk">the old label: </span>{esc(before)}</div>')
            out.append(f'<div class="meta"><span>line <b>{esc(row["label"])}</b></span>'
                       f'<span>the model receives <b>{esc(width)} × {esc(height)}</b> px</span></div></div>')
        out.append("</div>")
    if not out:
        return ""
    return ('<p class="note">Each picture is the one the trainer opens, shown at half the size the model receives it; '
            "under it is the text the model must write.</p>" + "".join(out))


def make_page(cfg, card, tests_home, old_labels=None):
    """Write the card's page once; -> the folder. Refused without the set or its plan."""
    try:
        ts = existing_run(cfg, "trainsets", card.trainset)
    except InputRefused:
        raise cards.CardError(f"{card.id}: trainset {card.trainset} does not exist; build it from the card first") \
            from None
    if not (ts / "plan.json").is_file():
        raise cards.CardError(f"{card.id}: How the data were made: the set's plan.json is missing")
    src = Sources(cfg)
    plan = json.loads((ts / "plan.json").read_text(encoding="utf-8"))
    plan_src = src.of(ts / "plan.json")
    card_src = src.of(records_home(cfg, "cards") / f"{card.id}.toml")
    methods_path = records_home(cfg, "label_methods.toml")
    methods = read_methods(methods_path)
    methods_src = src.of(methods_path) if methods_path.is_file() else plan_src
    try:
        current = testset.current(tests_home) if Path(tests_home).is_dir() else None
    except testset.TestSetError:
        current = None
    test_rows, test_src = None, None
    if current:
        test_rows = testset.read_version(tests_home, current)[0]
        test_src = src.of(Path(tests_home) / current / "version.json")
    old = {}
    if old_labels:
        old_folder = existing_run(cfg, "trainsets", old_labels)
        old = {r["id"]: r["text"] for part in ("train", "validation") for r in read_manifest(old_folder, part)}
    train = read_manifest(ts, "train")
    groups = [("owner", KINDS[0][1], ts, [r for r in train if r["label_source"] == "owner"]),
              ("machine", KINDS[1][1], ts, [r for r in train if r["label_source"] not in ("owner", "synthetic")]),
              ("synthetic", KINDS[2][1], ts, read_manifest(ts, "synthetic")),
              ("validation", KINDS[3][1], ts, read_manifest(ts, "validation"))]
    if current:
        groups.append(("test", KINDS[4][1], Path(tests_home) / current, test_rows))
    files = {}
    bodies = {
        cards.PAGE_SECTIONS[0]: what_it_is(card),
        cards.PAGE_SECTIONS[1]: what_differs(card),
        cards.PAGE_SECTIONS[2]: how_made(cfg, card, plan, plan_src, methods, methods_src),
        cards.PAGE_SECTIONS[3]: where_data_goes(plan, plan_src, test_rows, test_src),
        cards.PAGE_SECTIONS[4]: how_scored(card, card_src, current, test_src),
        cards.PAGE_SECTIONS[5]: settings(card, card_src, plan, plan_src),
        cards.PAGE_SECTIONS[6]: stops(card, card_src),
        cards.PAGE_SECTIONS[7]: known_limits(card),
        cards.PAGE_SECTIONS[8]: samples(card, models.input_maker(cfg, card), groups, old, files),
    }
    head = (f"<title>{esc(TITLE)}</title>\n"
            f'<link rel="stylesheet" href="{esc(FONTS)}">\n<style>{STYLE}</style>\n')
    top = (f'<div class="page">\n<header><div class="eyebrow">{esc(TITLE)}</div>'
           f"<h1>{esc(card.id)}</h1></header>\n")
    page = head + top + "".join(section(t, bodies[t]) for t in cards.PAGE_SECTIONS) + "</div>\n"
    files["page.html"] = page.encode("utf-8")
    folder = page_folder(cfg, card)
    if folder.exists():
        on_record = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        if on_record != files:
            raise cards.CardError(f"{card.id}: the page on record differs from the page this card now gives")
        return folder
    write_record(folder, files)
    for path in folder.rglob("*"):
        if path.is_file():
            path.chmod(0o444)
    return folder
