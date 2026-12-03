"""Registering an agreement run as a label method (spec labels): its kept rows become a machine-label file and a method
entry, on the owner's words.

The run's rows (`ghtr labels agree`) are written as machine_labels/<method, "/" as "_">.jsonl, each row's method the
registered one, its line, cut, text, agreement, doubt and rule as the run wrote them, no writer. The label_methods.toml
entry is an arbiter with threshold 0.0 (the run's own rule decided which lines agree; the threshold's source names the
run and that rule), its source the owner's words (pending their review), and the file with its sha256. Written once.
The entry also records why these readers were chosen (`readers_chosen`, required) and the registered lines split by the
latest catalogue build: `relabelled` (the line had a reading of another method) and `new` (it had none).
"""
import hashlib
import json

from .owner_sources import OWNER_WORDS, owner_words_file
from .roots import check_input, existing_run, latest_run, records_home, write_record

FIELDS = ("line", "cut", "text", "agreement", "doubt", "rule")


class RegisterError(Exception):
    pass


def file_of(method):
    return method.replace("/", "_") + ".jsonl"


def split_of(cfg, method, rows):
    """(relabelled, new): the registered lines that had a reading of another method in the latest catalogue build, and
    those that had none."""
    from .catalogue import read_build

    build = latest_run(cfg, "catalogue")
    if build is None:
        raise RegisterError("labels register: no catalogue build to count the registered lines against")
    by_label = {x["label"]: x for x in read_build(build).lines.values()}
    relabelled = sum(1 for r in rows if any(m["method"] != method for m in (by_label.get(r["line"]) or {})
                                            .get("machine", [])))
    return relabelled, len(rows) - relabelled


def register(cfg, run_name, method, words, readers_why):
    """Write the run's rows and the method's entry; -> (the file's name, rows written, relabelled, new)."""
    folder = existing_run(cfg, "labels-agree", run_name)
    if not str(readers_why or "").strip():
        raise RegisterError("labels register: --readers-why: say why these readers were chosen")
    if not words or not owner_words_file(cfg, words).is_file():
        raise RegisterError(f"the label method {method} rests on no owner's words ({words}: no such file in "
                            "records/owner_words)")
    methods = records_home(cfg, "label_methods.toml")
    text = methods.read_text(encoding="utf-8") if methods.is_file() else ""
    if f'[methods."{method}"]' in text:
        raise RegisterError(f"label method {method} is already listed")
    out = check_input(cfg, "machine_labels", "read")
    file = file_of(method)
    if (out / file).exists():
        raise RegisterError(f"machine_labels/{file} is already there; a label file is written once")
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    rows = [json.loads(x) for x in (folder / "agree.jsonl").read_text(encoding="utf-8").splitlines() if x]
    labels = [{**{k: row.get(k) for k in FIELDS}, "method": method, "writer": None} for row in rows]
    relabelled, new = split_of(cfg, method, labels)
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in labels).encode("utf-8")
    q = lambda v: json.dumps(v, ensure_ascii=False)       # noqa: E731  (a JSON string is a TOML basic string)
    rule = report.get("rule", "")
    threshold_source = f"the agreement run {run_name} decided which lines agree ({rule}); no further threshold"
    changes = [f"machine labels from the agreement run {run_name}: its kept lines, their doubt as given"]
    entry = (f'[methods.{q(method)}]\nkind = "arbiter"\nthreshold = 0.0\nthreshold_source = {q(threshold_source)}\n'
             f'changes = {q(changes)}\nsource = "{OWNER_WORDS}{words}"\npending = true\n'
             f"readers_chosen = {q(readers_why)}\nrelabelled = {relabelled}\nnew = {new}\n"
             f'files = {{ {q(file)} = "{hashlib.sha256(data).hexdigest()}" }}\n'
             + (f"catalogue_build = {q(report['catalogue_build'])}\n" if report.get("catalogue_build") else ""))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / file, "xb") as f:                     # written once
        f.write(data)
    before = text + ("\n" if text and not text.endswith("\n") else "")
    write_record(methods, (before + ("\n" if before else "") + entry).encode("utf-8"))
    return file, len(labels), relabelled, new
