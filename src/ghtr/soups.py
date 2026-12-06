"""Soups (spec soups): averaging trained models, fixing a round before any read, and the call against the top three.

A soup is its members' shared start plus the mean of their changes from it, recorded with its members, their model
hashes, the start and the picture view. Members must share the model, its character set and settings, and the start;
for the tiny sample model the start is its random initialisation. The real model's soup is the concatenated adapter,
exactly the mean of the members' changes whatever their LoRA initialisations, so its members must share the base (its
sha256 in each member's saved model record) and not the start; the record names the base and each member's init
(release 8). A soup whose members trained on different pictures has no view by rule: the round states it.

A round's candidates and predictions are written once, before any read; a candidate read later is shown late and
counted. The call is "better" only when the paired document interval against each of the top three excludes 0. The veto
set (owner 2026-11-30, Q8) can only veto: its verdict and line count are shown, never its lines, and it never chooses.
"""
import json
from pathlib import Path

from . import models, release, scoring
from .roots import RecordChanged, append_record, create_record, existing_run, records_home, run_folder

METHOD = "the shared start plus the mean of the members' changes from it"
REAL_METHOD = ("the concatenated LoRA adapter: B = [B1/N ... BN/N], A = [A1; ...; AN], alpha scaled with the "
               "rank: exactly the mean of the members' changes")
HISTORY_NOT_IMPORTED = "earlier choices on these lines not yet imported"


class SoupError(Exception):
    pass


# --- The average ------------------------------------------------------------------------------------------------------

def view_of(views, stated=None):
    """The picture view a soup is read in: its members' one view, or the view the round states with its reason."""
    found = sorted(set(views))
    if len(found) == 1:
        return found[0]
    if stated and stated.get("view") in found and stated.get("why"):
        return stated["view"]
    raise SoupError(f"members trained on different pictures: {', '.join(found)}; the round states the view")


def member(cfg, folder):
    folder = Path(folder)
    receipt = json.loads((folder / "receipt.json").read_text(encoding="utf-8"))
    result = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    plan = json.loads((existing_run(cfg, "trainsets", receipt["trainset"]) / "plan.json").read_text(encoding="utf-8"))
    base = None
    if receipt["recipe"]["model"] == models.REAL:      # the base the adapter was trained on, from its model record
        from . import real

        base = json.loads((folder / "model.pt" / real.MODEL_FILE).read_text(encoding="utf-8"))["base"]["sha256"]
    return {"run": folder.name, "folder": folder, "model_sha256": result["model_sha256"], "base": base,
            "start": receipt["starting_model"]["sha256"], "model": receipt["recipe"]["model"],
            "charset": receipt["charset"], "processor": receipt["processor"], "seed": receipt["recipe"]["seed"],
            "view": plan["picture_kind"], "picture_ends": (plan.get("picture_rule") or {}).get("ends")}


def compared(key, value):
    """What two members must share: the processor by its settings' values (the real model's receipt holds each as a
    value with its source, release 11; the source sentence says why, not how pictures are seen: release 29)."""
    if key == "processor" and isinstance(value, dict):
        return {k: v["value"] if isinstance(v, dict) and "value" in v else v for k, v in value.items()}
    return value


def check_members(found):
    """Members share the model, its character set and processor, and the start (the tiny model) or the base (the real
    model: the concatenated adapter is the mean of the changes whatever the LoRA initialisations)."""
    if len(found) < 2:
        raise SoupError("a soup needs at least two members")
    real = any(m["model"] == models.REAL for m in found)
    first = ("base", "train on different bases") if real else ("start", "start from different models")
    keys = [first, ("model", "are different models")]
    if not real:                                    # the real model's reader never uses the character set (release 10)
        keys.append(("charset", "have different character sets"))
    keys.append(("processor", "see pictures differently"))
    for key, what in keys:
        if len({json.dumps(compared(key, m[key]), sort_keys=True) for m in found}) > 1:
            named = ", ".join(f"{m['run']} ({key} {str(m[key])[:12]})" for m in found)
            raise SoupError(f"members {what}: {named}")


def make(cfg, name, members, stated_view=None):
    """Average trained runs into the soup run `name`; -> its record (with "folder")."""
    import torch

    found = [member(cfg, folder) for folder in members]
    check_members(found)
    view = view_of([m["view"] for m in found], stated_view)
    first = found[0]
    folder = run_folder(cfg, "soups", name)
    if first["model"] == models.REAL:          # the concatenated adapter: exactly the mean of the members' changes
        from . import adapter, real

        try:
            digest = real.save_soup(folder / "model.pt", [m["folder"] / "model.pt" for m in found])
        except adapter.AdapterError as e:
            raise SoupError(str(e)) from None
        method = REAL_METHOD
    else:
        start = models.get(first["model"], first["charset"], first["seed"]).net.state_dict()
        states = [torch.load(m["folder"] / "model.pt", weights_only=True)["state"] for m in found]
        soup = {k: start[k] + sum(s[k] - start[k] for s in states) / len(states) for k in start}
        model = models.get(first["model"], first["charset"], first["seed"])
        model.net.load_state_dict(soup)
        digest, method = model.save(folder / "model.pt"), METHOD
    record = {"name": name, "members": [{"run": m["run"], "model_sha256": m["model_sha256"]} for m in found],
              "start": first["start"], "method": method, "view": view, "stated_view": stated_view,
              "model_sha256": digest, "package": release.stamp()}
    if first["model"] == models.REAL:               # the shared base and each member's own LoRA initialisation
        record.update({"start": None, "base_sha256": first["base"],
                       "members": [{"run": m["run"], "model_sha256": m["model_sha256"], "init": m["start"],
                                    "charset": m["charset"]} for m in found]})
    if any(m["picture_ends"] for m in found):        # named rules; a soup of legacy sets keeps its record as it was
        record["member_picture_ends"] = [m["picture_ends"] for m in found]
    (folder / "soup.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return {**record, "folder": folder}


# --- A round, fixed before any read -----------------------------------------------------------------------------------

def round_path(cfg, name):
    return records_home(cfg, "soup_rounds") / f"{name}.json"


def fix_round(cfg, name, test_version, candidates):
    """Write the round's candidates and predictions once, before any of them is read."""
    path = round_path(cfg, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"round": name, "test_version": test_version, "candidates": candidates}
    try:
        create_record(path, (json.dumps(data, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))
    except FileExistsError:
        raise SoupError(f"round {name} is fixed; a round is written once") from None
    return data


def already_read(cfg, names):
    """The first candidate soup (of `names`) a read names, with that read: (soup, read run name) or None."""
    from .roots import runs_of

    for folder in runs_of(cfg, "reads"):
        path = folder / "read.json"
        if path.is_file():
            soup = (json.loads(path.read_text(encoding="utf-8")).get("soup") or {}).get("name")
            if soup in names:
                return soup, folder.name
    return None


def fix_round_before_reads(cfg, name, test_version, candidates):
    """Fix a round, refused when a candidate soup has already been read (a round is fixed before any read)."""
    found = already_read(cfg, [c.get("name") for c in candidates])
    if found:
        raise SoupError(f"round {name}: candidate {found[0]} was already read (reads/{found[1]}); a round is fixed "
                        "before any read")
    return fix_round(cfg, name, test_version, candidates)


def history_imported(cfg, test_version):
    """Whether the registry of models tried on these lines holds the history from before this project."""
    path = records_home(cfg, "scores_registry.json")
    registry = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return test_version in registry.get("history_imported", [])


def read_note(cfg, name, candidate):
    """Before a candidate's read-out: N (the distinct candidates tried on the round's lines), late or not, the
    warning, and what the count covers."""
    fixed = json.loads(round_path(cfg, name).read_text(encoding="utf-8"))
    planned = [c["name"] for c in fixed["candidates"]]
    log = round_path(cfg, name).with_suffix(".reads.jsonl")
    tried = [json.loads(x)["name"] for x in log.read_text(encoding="utf-8").splitlines()] if log.is_file() else []
    late = candidate not in planned
    if candidate not in tried:
        try:
            append_record(log, (json.dumps({"name": candidate, "late": late}) + "\n").encode("utf-8"))
        except RecordChanged as e:
            raise SoupError(str(e)) from None
        tried.append(candidate)
    n = len(set(planned) | set(tried))
    says = f"of {n} candidates in this project"
    if not history_imported(cfg, fixed["test_version"]):
        says += f"; {HISTORY_NOT_IMPORTED}"
    return {"n": n, "late": late, "warning": f"the best of {n} candidates reads lower on fresh lines",
            "count_says": says}


# --- The call ---------------------------------------------------------------------------------------------------------

def call(candidate, top, veto=None, draws=4000, seed=0):
    """"better" only against each of the top three (paired document intervals excluding 0); the veto set may veto,
    never choose. `candidate` and each top entry are lists of read rows (one list per seed)."""
    against = {name: scoring.interval(runs, candidate, draws, seed) for name, runs in sorted(top.items())}
    verdicts = {r["verdict"] for r in against.values()}
    result = "better" if verdicts == {"better"} else "worse" if verdicts == {"worse"} else "level"
    out = {"call": result, "best": result == "better",
           "against": {name: {k: r[k] for k in ("difference", "low", "high", "verdict")} for name, r in against.items()}}
    if veto:
        out["veto"] = veto_view(veto, against, draws, seed)
        if result == "better" and out["veto"]["verdict"] == "worse":
            out["call"], out["best"] = "better, vetoed", False
    return out


def veto_view(veto, against, draws, seed):
    r = scoring.interval(veto["best"], veto["candidate"], draws, seed)
    width = r["high"] - r["low"]
    deciding = max((abs(x["difference"]) for x in against.values() if x["difference"] is not None), default=0.0)
    if width > deciding:
        why = (f"its interval ({width:.1f} points) is wider than the differences it would decide ({deciding:.1f}); "
               "a veto set may veto, never choose")
    else:
        why = "a veto set may veto, never choose"
    lines = len(veto["candidate"][0])
    return {"verdict": r["verdict"], "lines": lines, "used_to_choose": False, "why": why}

