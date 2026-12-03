"""Machine labels (spec labels): readings made by machine methods, a registered data input.

The records file `label_methods.toml` lists each method: its kind ("arbiter" or "base"), its agreement threshold and
the source of that number, the side changes the method brings, its own source, and its files in the data root's
`machine_labels` folder with their sha256. Each file holds one JSON row per reading: the line's key, the cut id it was
read on, the method, the text, the agreement, the doubtful spans, the writer and, for a base label, its guard. The
catalogue attaches every reading to its line and tags a weak one (agreement under the method's threshold); whether a
reading becomes a training label is the training set's decision, by the card.
"""
import hashlib
import json
import tomllib

from .owner_sources import OwnerSourceError, pending_or_none
from .roots import check_input, records_home
from .split import SplitError, check_source
from .stops import BuildStopped

KINDS = ("arbiter", "base")


def read_methods(path):
    return tomllib.loads(path.read_text(encoding="utf-8")).get("methods", {}) if path.is_file() else {}


def load_methods(cfg, ledger_count):
    """method name -> its row, each source and threshold source checked."""
    methods = read_methods(records_home(cfg, "label_methods.toml"))
    decisions = records_home(cfg, "decisions")
    for name, row in sorted(methods.items()):
        if row.get("kind") not in KINDS:
            raise BuildStopped(f"label method {name}: kind {row.get('kind')!r} is not one of {', '.join(KINDS)}")
        source = str(row.get("source", ""))
        if source.startswith("ledger:"):
            try:
                check_source(f"label method {name}", source, decisions, ledger_count)
            except SplitError as e:
                raise BuildStopped(str(e)) from None
        else:
            try:
                row["_pending"] = pending_or_none(cfg, f"label method {name}", source)
            except OwnerSourceError as e:
                raise BuildStopped(str(e)) from None
        if not row.get("threshold_source"):
            raise BuildStopped(f"label method {name}: its threshold has no source")
    return methods


def read_labels(cfg, methods):
    """Every reading of every listed file, each file checked against the sha256 listed under its method."""
    if not methods:
        return []
    folder = check_input(cfg, "machine_labels", "read")
    rows = []
    for name, method in sorted(methods.items()):
        for file, digest in sorted(method.get("files", {}).items()):
            data = (folder / file).read_bytes()
            found = hashlib.sha256(data).hexdigest()
            if found != digest:
                raise BuildStopped(f"machine_labels/{file}: sha256 {found} is not the one listed under {name}")
            for text in data.decode("utf-8").splitlines():
                if text:
                    row = json.loads(text)
                    if row["method"] != name:
                        raise BuildStopped(f"machine_labels/{file}: a reading of {row['method']} under {name}")
                    rows.append(row)
    return rows


def attach(cfg, lines, by_key, ledger_count, only=None):
    """Each reading onto its line (line["machine"]), weak ones tagged; -> the record's summary, with every reading whose
    line key matches no catalogue line listed (never only counted). `only`: these methods alone (release 19: the
    methods a written build does not hold, attached at set time)."""
    methods = load_methods(cfg, ledger_count)
    if only is not None:
        methods = {name: row for name, row in methods.items() if name in only}
    without_line = []
    for row in read_labels(cfg, methods):
        line_id = by_key.get(row["line"])
        if line_id is None:
            without_line.append({"line": row["line"], "method": row["method"], "cut": row["cut"]})
            continue
        method = methods[row["method"]]
        weak = method["kind"] == "arbiter" and row["agreement"] < method["threshold"]
        lines[line_id]["machine"].append({"method": row["method"], "kind": method["kind"], "text": row["text"],
                                          "cut": row["cut"], "agreement": row.get("agreement"),
                                          "doubt": row.get("doubt", []), "writer": row.get("writer"),
                                          "guard": row.get("guard"), "weak": weak, "threshold": method["threshold"],
                                          **({"owner_row": True} if row.get("owner_row") else {}),
                                          **({"rule": row["rule"]} if row.get("rule") else {})})
    return {"methods": sorted(methods), "without_a_line": without_line}
