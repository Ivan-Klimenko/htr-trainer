"""The `ghtr` command: one function per command, chosen from the parser's table; refusals exit 2 with one line."""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from .agree import AgreeError
from .doubles import DoublesError
from .inspect_sheet import InspectError
from .label_register import RegisterError
from .lexicon import LexiconError
from .rebuild import RebuildError
from .soups import SoupError
from .models import ModelError
from .named_desk import NamedDeskError
from .owner_records import RecordsError

from . import cards, catalogue, ledger, oldtest, queue, reading, rehearse, release, scoring, testset, train, trainset
from .config import ConfigError, from_args
from .owner_sources import OwnerSourceError
from .roots import (InputRefused, RunNameUsed, check_input, existing_run, latest_run, records_home, report_folder,
                    run_folder, run_name)
from .split import SplitError
from .stops import BuildStopped

REFUSALS = (ConfigError, InputRefused, RunNameUsed, ledger.ExportError, ledger.ChainBroken, ledger.HeadMismatch,
            ledger.LedgerLocked, catalogue.BuildStopped, SplitError, testset.TestSetError, trainset.TrainSetError,
            cards.CardError, queue.QueueError, train.TrainingStopped, reading.ReadError, scoring.ScoreError,
            release.ReleaseError, ModelError, oldtest.OldTestError, RecordsError, NamedDeskError, AgreeError, LexiconError,
            SoupError, RegisterError, DoublesError, InspectError, RebuildError, OwnerSourceError)


def file_in(cfg, folder, name):
    """A plain file name inside a registered input folder, read through the registry."""
    if Path(name).name != name:
        raise InputRefused(f"{folder}: {name!r} is not a file name")
    return check_input(cfg, folder, "read") / name


def browser_state():
    """Whether the headless browser the desk's render tests use is installed."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            path = Path(p.chromium.executable_path)
    except Exception as e:                       # the browser library itself is missing or broken
        return f"browser: not usable ({type(e).__name__}); run `uv sync`"
    if path.exists():
        return "browser: chromium ready"
    return "browser: chromium missing; run `uv run playwright install chromium`"


def cmd_setup(args):
    """Make this copy ready: the hooks (in a repository checkout) and the browser; print what is missing."""
    import subprocess

    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    root = Path(top.stdout.strip()) if top.returncode == 0 else None
    if root is None or not (root / ".githooks").is_dir():
        print("hooks: not a repository checkout (an installed package has no hooks); nothing to enable")
    else:
        subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=root, check=True)
        print("hooks: enabled (.githooks)")
    print(browser_state())
    return 0


def cmd_backup(args):
    from . import backup

    cfg = from_args(args.config)
    now = datetime.now(timezone.utc)
    if args.status:
        print(backup.status(cfg, now))
        return 0
    if bool(args.remote) == bool(args.to_folder):
        raise SystemExit("backup: give one of --remote NAME (rclone, the Mac) or --to-folder PATH")
    remote = backup.RcloneRemote(args.remote) if args.remote else backup.FolderRemote(args.to_folder)
    done = backup.run(cfg, remote, now)
    print(f"backup {done['date']}: {len(done['uploaded'])} archives uploaded; "
          f"{len(done['moved'])} stale folders moved to {backup.REMOVING}")
    return 0


def cmd_removal(args):
    from . import removals

    cfg = from_args(args.config)
    now = datetime.now(timezone.utc)
    if args.step == "list":
        made = removals.propose(cfg, args.id, args.paths, args.losses, now)
        for item in made["items"]:
            print(f"{item['path']}: {item['bytes']} bytes")
        print(f"removal {args.id}: {len(made['items'])} items listed; losses: {args.losses}; waiting for the owner's yes")
    elif args.step == "yes":
        removals.approve(cfg, args.id, args.words, args.via)
        print(f"removal {args.id}: the owner's yes recorded")
    else:
        done = removals.apply(cfg, args.id, now)
        print(f"removal {args.id}: {len(done['moved'])} moved to {removals.TARGET}, {len(done['skipped'])} skipped, "
              f"verified {done['verified']}")
    return 0


def import_old_test(cfg, args):
    """The old test into its input, written once; a refusal is printed by name and exits 1, nothing written."""
    if not (args.rows and args.left and args.crops_root):
        print("old test: --rows, --left and --crops-root are needed")
        return 1
    try:
        done = oldtest.import_old_test(cfg, args.name, args.rows, args.left, Path(args.crops_root), args.text_sources,
                                       say=print)
    except oldtest.OldTestError as e:
        print(f"old test: {e}")
        return 1
    parts = ", ".join(f"{k} {v}" for k, v in sorted({**done["by_set"], **done["by_state"]}.items()))
    print(f"old test {args.name}: {done['entries']} lines ({parts}); {done['crops']} crops copied by sha256")
    return 0


def cmd_import(args):
    from . import importing

    cfg = from_args(args.config)
    if args.step in ("split-dry-run", "split-apply"):
        from . import importing_split

        if args.step == "split-apply":
            words, lists = args.words, {}
            if args.words_file or args.lists_words_file:
                from .owner_sources import words_text           # release 33 review: the one check, before the prefix

                words = ("THE IMPORTED ROLE LISTS: " + words_text(args.words_file, "the split's role lists") +
                         ("\nTHE DOCUMENTS NO OLD RECORD PLACES: " +
                          words_text(args.lists_words_file, "the split's unplaced documents")
                          if args.lists_words_file else ""))
            for kind in ("held", "training"):
                given = getattr(args, kind)
                if given:
                    path, _, digest = given.rpartition(":")
                    lists[kind] = (Path(path), digest)
            importing_split.apply_split(cfg, args.name, words, args.via, owner_lists=lists or None)
            print(f"split {args.name}: written into the records root (split, tags, teacher draw, decisions)")
        else:
            importing_split.dry_run(cfg, args.name, datetime.now(timezone.utc))
            print((existing_run(cfg, "import-split", args.name) / "owner.txt").read_text(encoding="utf-8"), end="")
        return 0
    if args.step == "old-test":
        return import_old_test(cfg, args)
    if args.step == "awaiting-lines":
        try:
            n, rows = importing.write_awaiting_lines(cfg, args.name)
        except importing.ImportStopped as e:
            print(f"awaiting lines: {e}")
            return 1
        print(f"awaiting lines: {n} lines from {rows} confirm rows")
        return 0
    if args.step == "machine-labels":
        from . import importing_labels

        try:
            print(importing_labels.import_labels(cfg, args.name, args.catalogue, args.made_before, args.owner_words,
                                                 lines=args.lines, only=args.only, method=args.method,
                                                 file=args.file, roles=args.roles))
        except importing.ImportStopped as e:
            print(f"machine labels: {e}")
            return 1
        return 0
    if args.step == "waiting-pages":
        try:
            listed, unfound, roles = importing.write_waiting_pages(cfg, args.name, args.whole_document_when_unfound)
        except importing.ImportStopped as e:
            print(f"waiting pages: {e}")
            return 1
        def part(role):
            x = listed.get(role, {"pages": 0, "texts": 0})
            return (f"{role} {x['pages']} page{'s' if x['pages'] != 1 else ''} ({x['texts']} owner "
                    f"text{'s' if x['texts'] != 1 else ''})")
        print(f"waiting pages: {part('training')}, {part('validation')} written")
        others = sorted(r for r in listed if r not in ("training", "validation"))
        if others:
            print("  " + ", ".join(part(r) for r in others) + " listed, not written (they do not train)")
        if unfound:
            n = sum(unfound.values())
            print(f"  {n} stem{'s' if n != 1 else ''} without {'its' if n == 1 else 'their'} exact page: "
                  f"{'its' if len(unfound) == 1 else 'their'} whole document held ({', '.join(sorted(unfound))})")
            for d in sorted(unfound):
                if roles[d] not in ("training", "validation"):
                    print(f"  {d}: role {roles[d]}; nothing of it trains, so no page of it is written or lost")
        return 0
    if args.step == "dry-run":
        importing.dry_run(cfg, args.name, datetime.now(timezone.utc))
        print((existing_run(cfg, "import", args.name) / "accounting.txt").read_text(encoding="utf-8"), end="")
        print(f"dry run {args.name}: nothing is current until `ghtr import apply {args.name}`")
    else:
        importing.apply(cfg, args.name)
        print(f"import {args.name}: synced into the records ledger")
    return 0


def cmd_version(args):
    code = release.current()
    if args.check:
        if code.differing:
            print(f"installed files differ from release {code.number}: {', '.join(code.differing)}")
            return 1
        if not code.release:
            print(f"not a release install: {code.why}")
            return 1
        print(f"installed files match release {code.number}")
        return 0
    if code.release:
        print(f"ghtr {code.number} release {code.tag} commit {code.commit}")
    else:
        print(f"ghtr {code.stamp} (not a release install: {code.why})")
    return 0


def cmd_release_build(args):
    from datetime import datetime, timezone

    folder = release.build(Path(args.repo), Path(args.out), datetime.now(timezone.utc))
    print(f"release {folder.name}: {folder} (install as {folder / 'INSTALL.txt'} says)")
    return 0


def cmd_release_accept_job(args):
    out = Path(args.out)
    if out.exists():
        raise release.ReleaseError(f"{out} exists; a job file is written once")
    job = release.accept_job(args.project, args.version, workers=args.workers, tmp=args.tmp)
    out.write_text(json.dumps(job, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    where = job["steps"][1]["command"][2].split("TMPDIR=", 1)[1].split()[0]
    print(f"{job['name']}: {out} (suite on {args.workers} workers, temporary files under {where})")
    return 0


def cmd_release_summary(args):
    text, ok = release.acceptance_summary(args.folder)
    (Path(args.folder) / "acceptance.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if ok else 1


def cmd_rehearse(args):
    """The package's own sample in a machine of its own (or a given configuration's roots): level 1 with the tiny
    model; level 2 (--gpu) with the real model on a registered base, its jobs on one device."""
    import os
    import tempfile

    from . import models
    from .config import sample_config

    import os as _os

    if args.gpu:
        level, device = 2, queue.device_for(args.device)
    else:                       # the tiny model: the job's device inside a job, else the processor
        level, device = 1, queue.device_for(None) if _os.environ.get(queue.DEVICE) else "cpu"
    if args.config or os.environ.get("GHTR_CONFIG"):
        return rehearse.run(from_args(args.config), level, device)
    if level == 2 and not args.base:
        raise models.ModelError("level 2 on the package's sample needs --base: a registered base's record")
    # the machine lives in a temporary directory removed at the end, also on failure (release 9); the browser's own
    # temporary folders go inside it too; the report is copied out first, into the current folder
    if args.work:                                   # release 34: the 0.2.72 acceptance named a folder nothing made;
        Path(args.work).mkdir(exist_ok=True)        # the last folder only: a mistyped parent still fails loudly
    with tempfile.TemporaryDirectory(prefix="ghtr-rehearse-", dir=args.work) as machine:
        scratch = Path(machine) / "tmp"
        scratch.mkdir()
        saved = os.environ.get("TMPDIR"), tempfile.tempdir
        os.environ["TMPDIR"], tempfile.tempdir = str(scratch), str(scratch)
        try:
            cfg = sample_config(Path(machine) / "machine")
            if level == 2:
                record = json.loads(Path(args.base).read_text(encoding="utf-8"))
                target = cfg.model_root / models.BASES / f"{rehearse.LEVEL2_BASE}.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
            code = rehearse.run(cfg, level, device)
            run = latest_run(cfg, "rehearse")
            kept = Path.cwd() / f"ghtr-rehearse-report-{run.name}.txt"
            kept.write_bytes((run / "report.txt").read_bytes())
        finally:
            if saved[0] is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = saved[0]
            tempfile.tempdir = saved[1]
    print(f"report: {kept}")
    return code


def cmd_pages_register(args):
    from . import pages_layout

    entries = [json.loads(x) for x in Path(args.listing).read_text(encoding="utf-8").splitlines() if x.strip()]
    rows = pages_layout.register_pages(from_args(args.config), entries, add=args.add)
    jpeg = sum(1 for r in rows if r["format"] == "JPEG")
    print(f"pages register: {len(rows)} page{'s' if len(rows) != 1 else ''} ({jpeg} JPEG), manifest "
          f"{'added to' if args.add else 'written'}")
    return 0


def cmd_pages_map(args):
    from . import pages_layout

    cfg = from_args(args.config)
    try:
        done = pages_layout.write_page_map(cfg)
    except BuildStopped as e:
        print(f"pages map: {e}")
        return 1
    print(f"pages map: {done['pages']} pages, {done['ids']} old ids, {done['copies']} cop{'y' if done['copies'] == 1 else 'ies'}"
          f" folded, 0 collisions")
    if args.ledger:
        from .texts import OLD_PAGE_ID

        olds = {r["key"].split("/")[2] for r in ledger.read(Path(args.ledger))
                if r["key"].count("/") >= 3 and OLD_PAGE_ID.match(r["key"].split("/")[2])}
        resolved = sum(1 for x in olds if x in done["map"])
        print(f"ledger keys with an old page id: {resolved} resolved, {len(olds) - resolved} not resolved")
        for x in sorted(olds - set(done["map"])):
            print(f"  not resolved: {x}")
    return 0


def cmd_register_pool(args):
    from . import synth, synth_carried

    try:
        entry = synth_carried.register_pool(from_args(args.config), args.name, args.folder, args.owner_words,
                                            args.exception, args.retired, args.supersedes)
    except synth.SynthError as e:
        print(f"register-pool: {e}")
        return 1
    print(f"register-pool {args.name}: pool {entry['pool_sha256'][:12]}, drawn {entry['drawn_sha1'][:12]}, "
          f"renderer {entry['renderer']}" + (f"; supersedes {args.supersedes}" if args.supersedes else ""))
    return 0


def cmd_desk_named_build(args):
    """The desk for named lines, from the records and the latest catalogue build; its size printed."""
    from . import named_desk

    cfg = from_args(args.config)
    release.require("building a named desk", cfg=cfg)
    last = latest_run(cfg, "catalogue")
    if last is None:
        raise InputRefused("catalogue: no build yet; a named desk is built from the latest catalogue build")
    items = json.loads(Path(args.lines).read_text(encoding="utf-8"))["cards"]
    budget = {"bytes": args.budget_bytes} if args.budget_bytes else None
    built = catalogue.read_build(last)
    if args.from_agree:
        items = named_desk.from_agree(cfg, args.from_agree, items, built)
    words = None
    if args.lexicon:
        from . import lexicon

        listed, lexicon_record = lexicon.load(cfg, args.lexicon)
        words = {"words": listed, "floor": lexicon.FLOOR, "record": lexicon_record}
    made, record = named_desk.build(cfg, built, last.name, items, args.name, datetime.now(timezone.utc), budget,
                                    lexicon=words, hint_v=args.hint_v)
    folder = run_folder(cfg, "desk-named", args.name)
    for rel, data in made.items():
        (folder / rel).parent.mkdir(parents=True, exist_ok=True)
        (folder / rel).write_bytes(data)
    total = sum(len(v) for v in made.values())
    print(f"desk named {args.name}: {len(record['cards'])} cards, {len(made)} files, {total} bytes ({folder})")
    return 0


def cmd_desk_named_render(args):
    from . import desk

    cfg = from_args(args.config)
    result = desk.render(existing_run(cfg, "desk-named", args.name))
    for problem in result["problems"]:
        print(f"  {problem}")
    print(f"desk named {args.name}: {len(result['rendered'])} cards rendered, {len(result['problems'])} problems")
    return 0 if not result["problems"] else 1


def cmd_desk_production(args):
    """`ghtr desk hints|hints-job|build|render|publish-set|published|verify|page set` (release 31: the production
    desk, owner 2026-12-11)."""
    from . import desk, desk_production as dp

    cfg = from_args(args.config)
    what = args.desk_command
    try:
        if what == "hints":
            if bool(args.train) == bool(args.soup):
                raise SystemExit("desk hints: give one of --train RUN or --soup SOUP")
            release.require("making desk hints", cfg=cfg)
            run = existing_run(cfg, "train", args.train) if args.train else existing_run(cfg, "soups", args.soup)
            record = dp.make_hints(cfg, run, args.name, args.round)
            print(f"desk hints {args.name}: {record['lines']} lines read by "
                  f"{'model ' + args.train if args.train else 'soup ' + args.soup} ({record['model_sha256'][:12]})")
        elif what == "hints-job":
            if bool(args.train) == bool(args.soup):
                raise SystemExit("desk hints-job: give one of --train RUN or --soup SOUP")
            model = ["--train", args.train] if args.train else ["--soup", args.soup]
            job = dp.hints_job(cfg, args.name, model, args.ghtr, args.job_config,
                               ["--round", args.round] if args.round else [])
            Path(args.out).write_text(json.dumps(job, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"desk hints-job {job['name']}: written to {args.out} (add it with ghtr queue add)")
        elif what == "build":
            release.require("building the desk", cfg=cfg)
            record, folder = dp.build(cfg, args.name, args.hints, args.removals, args.round, args.scope_exits,
                                      args.variants, args.langcheck, args.notes)
            if record is None:
                print(f"desk build {args.name}: nothing changed since desk v{folder['version']}; no build made")
                return 0
            print(f"desk build {args.name}: desk v{record['desk_version']}, {len(record['files'])} page files, "
                  f"{record['bytes']} bytes ({folder}); changed: {', '.join(record['changed'])}")
            scope = record["scope"]
            print(f"  scope: {scope['lines']} lines on the desk, {sum(scope['out'].values())} not on it")
            for reason, n in sorted(scope["out"].items()):
                print(f"    not on the desk: {n} {reason}")
            for section, row in sorted(record["sections"].items()):
                print(f"  {section}: {row['cards']} cards, in {row['in']}, out {row['out']}")
            if record["refresh"]:
                print(f"  hints being refreshed: {len(record['refresh'])} lines")
            notes = record.get("notes")
            if notes:
                print(f"  Claude's notes: {notes['given']} given, {notes['shown']} on a card")
                if notes["not shown"]:
                    first = ", ".join(notes["first not shown"])
                    more = " …" if notes["not shown"] > len(notes["first not shown"]) else ""
                    print(f"  {notes['not shown']} note{'s' if notes['not shown'] != 1 else ''} on no card "
                          f"(no reading card shows the hint it was made on): {first}{more}")
        elif what == "render":
            result = desk.render(existing_run(cfg, "desk", args.name))
            for problem in result["problems"]:
                print(f"  {problem}")
            checked = result.get("checked") or {}
            print(f"desk render {args.name}: {len(result['rendered'])} cards rendered, {checked.get('dragged', 0)} "
                  f"boxes dragged, {checked.get('tapped', 0)} variants tapped, {len(result['problems'])} problems")
            return 0 if not result["problems"] else 1
        elif what == "screenshots":
            listed = desk.screenshots(existing_run(cfg, "desk", args.name), args.out)
            print(f"desk screenshots {args.name}: {len(listed)} pictures in {args.out}")
        elif what == "publish-set":
            out = dp.publish_set(cfg, args.name)
            print(f"desk publish-set {args.name}: desk v{out['desk_version']}, {len(out['files'])} files for "
                  f"{out['url']} (slug {out['slug']})")
        elif what == "published":
            path = dp.published(cfg, args.name, args.artifact_version)
            print(f"desk published {args.name}: recorded {path.name}")
        elif what == "verify":
            report = dp.verify(cfg, args.export, args.desk, args.live_index, args.live_files)
            bad = 0
            for part, items in report.items():
                for item in items:
                    print(f"  {part}: {item}")
                    bad += 1
            print(f"desk verify {args.desk}: {bad} problems")
            return 0 if bad == 0 else 1
        elif what == "export-check":
            kept, dropped = dp.export_from_dump(args.dump, args.out)
            for name, n in sorted(dropped.items()):
                print(f"  dropped: {name} ({n} documents): not a collection of the package")
            print(f"desk export-check: {sum(kept.values())} saves in {len(kept)} collections written to {args.out}; "
                  f"{sum(dropped.values())} documents of {len(dropped)} other collections dropped")
        else:
            path = dp.set_page(cfg, args.slug, args.url, args.owner_words, args.title)
            print(f"desk page set: {args.slug} recorded in {path.name}")
    except desk.DeskError as e:
        print(f"desk {what}: {e}")
        return 1
    return 0


def cmd_desk_language(args):
    """`ghtr desk asset register|lm-convert|channel-build` and `ghtr desk langcheck` (release 39: the language check on
    hints)."""
    from . import desk_production as dp, langcheck
    from .roots import RunNameUsed, run_folder

    cfg = from_args(args.config)
    what = getattr(args, "asset_command", None) or "langcheck"
    try:
        if what == "register":
            row = langcheck.register(cfg, args.kind, args.name, args.file, args.licence, args.owner_words)
            print(f"desk asset register: {args.kind} {args.name} = {row['file']} (sha256 {row['sha256'][:12]}), "
                  f"licence: {row['licence']}")
        elif what == "channel-build":
            release.require("the language check", cfg=cfg)
            hints = existing_run(cfg, "desk-hints", args.hints)
            try:
                folder = run_folder(cfg, "desk-channel", args.name)
            except RunNameUsed as e:
                raise langcheck.LangcheckError(str(e)) from None
            row, table = langcheck.build_channel(cfg, dp.latest_catalogue(cfg)[1], hints, args.hints, args.name,
                                                 args.owner_words, folder)
            print(f"desk asset channel-build: confusions {args.name} = {row['file']} (sha256 {row['sha256'][:12]}) "
                  f"from {row['pairs']} owner readings of training / validation lines against hints {args.hints}: "
                  f"{len(table['letters'])} letter swaps, {len(table['blocks'])} blocks")
        elif what == "lm-convert":
            meta = langcheck.convert_pickle(args.pickle, args.out)
            print(f"desk asset lm-convert: order {meta['order']}, {meta['contexts']} contexts, vocabulary "
                  f"{meta['vocabulary']}, from {meta['source_sha256'][:12]} -> {args.out}")
        else:
            release.require("the language check", cfg=cfg)
            hints = existing_run(cfg, "desk-hints", args.hints)
            variants = (args.variants, existing_run(cfg, "desk-hints", args.variants)) if args.variants else None
            record = langcheck.run(cfg, hints, args.hints, variants, args.lexicon, args.lm, args.confusions)
            try:
                folder = run_folder(cfg, "desk-langcheck", args.name)
            except RunNameUsed as e:
                raise langcheck.LangcheckError(str(e)) from None
            (folder / "langcheck.json").write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n",
                                                   encoding="utf-8")
            counts = record["counts"]
            print(f"desk langcheck {args.name}: {counts['lines']} lines, words {counts['words']}, "
                  f"{counts['variants']} second readings apart -> {folder / 'langcheck.json'}")
    except (langcheck.LangcheckError, dp.desk.DeskError) as e:
        print(f"desk {what}: {e}")
        return 1
    return 0


def cmd_desk_stamp(args):
    cfg = from_args(args.config)
    folder = check_input(cfg, "desk_stamp", "read")
    path = folder / f"{args.name}.json"
    if Path(args.name).name != args.name:
        print(f"desk stamp: {args.name!r} is not a name")
        return 1
    if path.exists():
        print(f"desk stamp: {path.name} exists; a stamp is written once")
        return 1
    try:
        stamp = ledger.make_stamp(json.loads(Path(args.live).read_text(encoding="utf-8")), datetime.now(timezone.utc))
    except ledger.StampRefused as e:
        print(f"desk stamp: {e}")
        return 1
    folder.mkdir(parents=True, exist_ok=True)         # a new machine has no stamp folder yet
    path.write_text(json.dumps(stamp, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"desk stamp {path.name}: taken at {stamp['taken_at']}, read by {stamp['read_by']}; newest: "
          + ", ".join(f"{k} {v}" for k, v in sorted(stamp["newest"].items())))
    return 0


def cmd_layouts_geometry(args):
    """Line geometry (the cutter's baseline and body per line) beside each layout that records its cutter output, from
    that very output (its sha256 checked); written once."""
    import hashlib

    from .roots import check_input

    cfg = from_args(args.config)
    layouts, out = check_input(cfg, "layout", "read"), check_input(cfg, "line_geometry", "read")
    pages, without_source, problems = {}, 0, []
    for path in sorted(layouts.rglob("*.json")):
        name = path.relative_to(layouts).as_posix()
        layout = json.loads(path.read_text(encoding="utf-8"))
        source = layout.get("source")
        if not source:
            without_source += 1
            continue
        if (out / name).exists():
            print(f"layouts geometry: {name} exists; line geometry is written once (nothing written)")
            return 1
        data = Path(source["file"]).read_bytes()
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            problems.append(f"{name[:-5]}: the cutter output is not the one the layout records")
            continue
        found = {str(x.get("id")): x for x in json.loads(data.decode("utf-8"))["lines"]}
        lines = {k: {"baseline": found[k]["baseline"], "body": found[k]["body"]}
                 for k in layout["lines"] if k in found and found[k].get("baseline") and found[k].get("body")}
        pages[name] = {"source": source, "lines": lines, "without": len(layout["lines"]) - len(lines)}
    if problems:
        for problem in problems:
            print(f"layouts geometry: {problem}")
        print("layouts geometry: nothing written")
        return 1
    for name, page in pages.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps({"source": page["source"], "lines": page["lines"]}, ensure_ascii=False, indent=1)
                          + "\n", encoding="utf-8")
    n, with_geo = len(pages), sum(len(p["lines"]) for p in pages.values())
    print(f"layouts geometry: {n} page{'s' if n != 1 else ''} written, {with_geo} lines with geometry, "
          f"{sum(p['without'] for p in pages.values())} lines without (corners as given)")
    print(f"layouts without a recorded cutter output: {without_source}")
    return 0


def cmd_objects_derive(args):
    """Each listed page's objects, from its source (a page output's objects, or a raw detector file with its class
    list), into the registered `objects` input, one file per page, written once; every row checked before any is
    written."""
    from . import layouts
    from .roots import check_input

    cfg = from_args(args.config)
    folder, layout_folder = check_input(cfg, "objects", "read"), check_input(cfg, "layout", "read")
    rows = [json.loads(x) for x in Path(args.listing).read_text(encoding="utf-8").splitlines() if x.strip()]
    classes = [c.strip() for c in args.classes.split(",") if c.strip()] if args.classes else None
    made = {}
    try:
        if classes:
            layouts.check_classes(classes)
        for row in rows:
            name = Path(row["name"]).with_suffix(".json")
            if not (layout_folder / name).is_file():
                raise layouts.LayoutError(f"{row['name']}: no layout for this page")
            if (folder / name).exists() or folder / name in made:
                raise layouts.LayoutError(f"{row['name']}: objects are written once")
            made[folder / name] = layouts.objects_record(row["name"], row["file"], row.get("sha256"),
                                                         row.get("cutter"), classes)
    except layouts.LayoutError as e:
        print(f"objects derive: {e} (nothing written)")
        return 1
    for target, record in made.items():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    count = sum(len(x["objects"]) for x in made.values())
    print(f"objects derive: {len(made)} page{'s' if len(made) != 1 else ''}, {count} objects")
    return 0


def cmd_layouts_derive(args):
    """Each listed page's layout from the output of the one cut root its rows name; conflicts and unused cuts listed."""
    from . import layouts
    from .roots import check_input

    cfg = from_args(args.config)
    folder = check_input(cfg, "layout", "read")
    rows = [json.loads(x) for x in Path(args.listing).read_text(encoding="utf-8").splitlines() if x.strip()]
    for row in rows:
        target = Path(row["name"]).with_suffix(".json")
        if (folder / target).exists():
            print(f"layouts derive: {target.as_posix()} exists; a layout is written once (nothing written)")
            return 1
    report = Path(args.report)
    report.mkdir(parents=True, exist_ok=False)
    written, conflicts, unused = 0, [], []
    for row in rows:
        got = layouts.layout_for_page(row["name"], set(row["named"]),
                                      {root: Path(f) for root, f in row["outputs"].items()}, row["cutters"])
        if got["conflict"]:
            conflicts.append({"page": row["name"], "conflict": got["conflict"]})
            continue
        target = folder / Path(row["name"]).with_suffix(".json")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(got["layout"], ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        written += 1
        unused += [{"page": row["name"], **u} for u in got["not_used"]]
    for name, items in (("conflicts.jsonl", conflicts), ("not_used.jsonl", unused)):
        (report / name).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in items), encoding="utf-8")
    print(f"layouts derive: {written} written, {len(conflicts)} conflict{'s' if len(conflicts) != 1 else ''}, "
          f"{len(unused)} other cut{'s' if len(unused) != 1 else ''} not used")
    return 0


def cmd_base_register(args):
    from . import models

    record = models.register_base(from_args(args.config), args.name, Path(args.folder))
    print(f"base {args.name}: {len(record['files'])} files, sha256 {record['sha256']}")
    return 0


def cmd_ledger_sync(args):
    cfg = from_args(args.config)
    path = file_in(cfg, "desk_export", args.export)
    home = records_home(cfg, "ledger")
    added = ledger.sync(home, path)
    print(f"ledger sync {args.export}: {len(added)} added, {len(ledger.read(home))} records")
    return 0


def cmd_ledger_check(args):
    home = records_home(from_args(args.config), "ledger")
    found = ledger.check(home, args.expect_head)
    print(f"ledger: {len(ledger.read(home))} records, head {found}")
    left = ledger.unfinished(home)
    if left:
        print(f"{len(left)} unfinished segment folder{'s' if len(left) > 1 else ''} from an interrupted sync: "
              f"{', '.join(left)}")
    return 0


def build_catalogue(cfg, stamp_name, now, workers=1):
    """Build and write a catalogue from a desk stamp; print its summary line; -> the catalogue."""
    stamp = file_in(cfg, "desk_stamp", stamp_name)
    last = latest_run(cfg, "catalogue")
    previous = json.loads((last / "build.json").read_text(encoding="utf-8")) if last else None
    built = catalogue.build(cfg, records_home(cfg, "ledger"), stamp, now, previous, workers=workers)
    run = run_name(now)
    folder = run_folder(cfg, "catalogue", run)
    catalogue.write(folder, built)
    catalogue.register_lines(cfg, built)            # the line registry keeps ids across re-cuts
    r = built.record
    stray = len(r["machine_labels"]["without_a_line"])
    if stray:                                       # first, so it is not missed
        print(f"{stray} machine reading{' matches' if stray == 1 else 's match'} no catalogue line: listed in "
              f"{folder / 'machine_without_a_line.jsonl'}")
    print(f"catalogue build {run}: {r['pages']} pages, {r['lines']} lines, {r['conflicts']} conflicts, "
          f"{r['ledger_count']} saves ({r['added_since_previous']} new)")
    o = r["owner_texts"]
    print(f"owner texts: current {o['current']}, on an owner fix {o['on an owner fix']}, carried by the two-minute "
          f"rule {o.get('carried by the two-minute rule', 0)}, needs a check "
          f"{o['needs a check']}, not placed {o['not placed']}, not checkable in this build {o['not checkable']}")
    not_applied = {}
    for kind, row in built.accounting.items():
        for x in row["not_applied"]:
            not_applied[(kind, x["why"])] = not_applied.get((kind, x["why"]), 0) + 1
    for (kind, why), n in sorted(not_applied.items()):
        print(f"  not applied: {n} {kind} save{'s' if n != 1 else ''}: {why}")
    for doc in r["not_placed_documents"]:
        print(f"  {doc['doc']}: {doc['why']} ({doc['saves']} saves, {doc['owner_texts']} owner texts)")
    return built


def cmd_inspect_sheet(args):
    from . import inspect_sheet

    listing = inspect_sheet.sheet(from_args(args.config), args.source, args.reason, args.count, args.seed, args.name)
    print(f"inspect {args.name}: {len(listing['drawn'])} of {listing['available']} lines with {args.reason!r} from "
          f"{args.source} (seed {args.seed})")
    return 0


def cmd_soup_make(args):
    from . import soups

    cfg = from_args(args.config)
    if args.view and not args.why:
        raise InputRefused("--view needs --why: a stated view comes with its reason")
    names = [n.strip() for n in args.members.split(",") if n.strip()]
    members = [existing_run(cfg, "train", n) for n in names]
    stated = {"view": args.view, "why": args.why} if args.view else None
    record = soups.make(cfg, args.name, members, stated)
    print(f"soup {args.name}: {len(names)} members ({', '.join(names)}), view {record['view']}, "
          f"model {record['model_sha256'][:12]}")
    return 0


def cmd_soup_round(args):
    from . import soups

    cfg = from_args(args.config)
    home = records_home(cfg, "tests")
    version = testset.current(home) if args.test == "current" else args.test
    if not version:
        raise InputRefused("soup round: no current test version")
    candidates = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    if not isinstance(candidates, list) or not all(isinstance(c, dict) and c.get("name") for c in candidates):
        raise InputRefused(f"{args.candidates}: give a list of {{name, members, prediction}}")
    soups.fix_round_before_reads(cfg, args.name, version, candidates)
    print(f"round {args.name}: {len(candidates)} candidates on {version}, fixed before any read")
    return 0


def cmd_labels_register(args):
    from . import label_register

    cfg = from_args(args.config)
    file, count, relabelled, new = label_register.register(cfg, args.agree_run, args.method, args.owner_words,
                                                            args.readers_why)
    print(f"label method {args.method}: {count} rows from agreement run {args.agree_run} in machine_labels/{file} "
          f"({relabelled} relabelled, {new} new; pending the owner's review)")
    return 0


def cmd_catalogue_doubles(args):
    from . import doubles

    record = doubles.listing(from_args(args.config), args.name, args.inside, judge=args.judge)
    print(f"doubles {args.name}: {len(record['pairs'])} pairs in catalogue build {record['catalogue_build']}, "
          f"{len(record['left_out'])} lines to leave out, {len(record['for_a_look'])} for a look")
    return 0


def cmd_catalogue_replace_doubles(args):
    from . import doubles

    withdrawn, tagged = doubles.replace(from_args(args.config), args.old, args.new, args.owner_words)
    print(f"doubles {args.old} -> {args.new}: withdrawn {withdrawn}, tagged {tagged} (on the owner's words "
          f"{args.owner_words})")
    return 0


def cmd_catalogue_set_aside_doubles(args):
    from . import doubles

    tagged = doubles.set_aside(from_args(args.config), args.listing, args.owner_words)
    print(f"doubles {args.listing}: {len(tagged)} lines set aside as line tags of kind double")
    return 0


def cmd_catalogue_build(args):
    build_catalogue(from_args(args.config), args.stamp, datetime.now(timezone.utc), workers=args.workers)
    return 0


def catalogue_for(cfg, args, now):
    """(the catalogue, its build's name, how it was given): --catalogue BUILD, an existing build of the output root used
    as it is (nothing written; release 18 for test versions, as release 16 for sets), or --stamp, a new build."""
    if args.stamp and args.catalogue:
        raise InputRefused("give --stamp (a new catalogue build) or --catalogue BUILD, not both")
    if not args.stamp and not args.catalogue:
        raise InputRefused("give --stamp (a new catalogue build) or --catalogue BUILD")
    if args.catalogue:
        try:
            folder = existing_run(cfg, "catalogue", args.catalogue)
        except InputRefused:
            raise InputRefused(f"--catalogue {args.catalogue}: no such catalogue build") from None
        for part in ("catalogue.jsonl", "build.json", "conflicts.json"):
            if not (folder / part).is_file():
                raise InputRefused(f"--catalogue {args.catalogue}: the build is incomplete (no {part})")
        built = catalogue.read_build(folder)
        print(f"catalogue build {args.catalogue}: used as it is ({len(built.lines)} lines)")
        return built, args.catalogue, "--catalogue"
    built = build_catalogue(cfg, args.stamp, now, workers=args.workers)
    return built, run_name(now), f"built from the stamp {args.stamp}"


def cmd_testset_build(args):
    if args.picture_kind is not None and not (args.picture_kind_reason or "").strip():
        raise testset.TestSetError(f"--picture-kind {args.picture_kind} needs --picture-kind-reason (the version is made "
                                   f"in {testset.TEST_PICTURE_KIND} unless a reason is stated)")
    cfg = from_args(args.config)
    now = datetime.now(timezone.utc)
    home = records_home(cfg, "tests")
    testset.check_new_name(home, testset.next_name(home))      # before any catalogue or picture is made
    kind = args.picture_kind or testset.TEST_PICTURE_KIND
    built, build_name, given = catalogue_for(cfg, args, now)
    version = testset.build(cfg, built, now, home,
                            picture_kind=kind, picture_kind_reason=args.picture_kind_reason if args.picture_kind else None)
    version.record["catalogue_build"] = {"build": build_name, "given": given}
    if args.no_register:
        testset.write_built(home, version)
        state = (f"built, not registered: read its acceptance report, then ghtr testset register {version.name}")
    else:
        testset.register(home, version)
        state = "current"
    s = version.record["sets"]
    print(f"testset {version.name}: headline {s['headline']}, old-style {s['old-style']}, foreign {s['foreign']}, "
          f"left out {len(version.record['left_out'])} ({state})")
    return 0


def cmd_testset_register(args):
    cfg = from_args(args.config)
    name = testset.register_built(cfg, records_home(cfg, "tests"), args.name, despite=args.despite)
    print(f"testset {name}: registered (current)")
    return 0


def cmd_testset_set_aside(args):
    """A built, unregistered version set aside with its reason (read by nothing; its name free for a new build)."""
    cfg = from_args(args.config)
    target = testset.set_aside(cfg, records_home(cfg, "tests"), args.name, args.reason, datetime.now(timezone.utc),
                               acceptance=args.acceptance)
    print(f"testset {args.name}: set aside in {target.parent.name}/{target.name} ({args.reason})")
    return 0


def cmd_testset_complete(args):
    home = records_home(from_args(args.config), "tests")
    testset.complete(home, args.name)
    print(f"testset {args.name}: registered (current)")
    return 0


def cmd_testset_check(args):
    cfg = from_args(args.config)
    home = records_home(cfg, "tests")
    entries = testset.check_registry(home)
    for entry in entries:
        testset.check_pictures(cfg, home, entry["name"])
    print(f"testset registry: {len(entries)} version{'s' if len(entries) != 1 else ''}, "
          f"current {entries[-1]['name'] if entries else 'none'}, all files and pictures match")
    return 0


def cmd_test_accept(args):
    """The old test against the current test version: one line per old-test line with its state, the headline with
    and without the frozen lines; the report goes to <output root>/test-accept/latest.json; nothing is registered.
    Exits 0 only when the acceptance passes."""
    cfg = from_args(args.config)
    report = testset.accept_old_test(cfg, args.version)
    if report.get("refused"):
        print(f"refused: {report['refused']}")
    for m in report.get("left_out_mismatch", []):
        print(f"left out, {m['group']}: only in the old test {', '.join(m['only_in_the_old_test']) or 'none'}; only in "
              f"the version {', '.join(m['only_in_the_version']) or 'none'}")
    for x in report["lines"]:
        print(f"{x['label']}: {x['state']}")
    h = report["headline"]
    print(f"headline: old-test lines {h['lines']} (without the frozen lines: {h['without_frozen']}); the version's "
          f"whole headline: {h['whole']}")
    folder = report_folder(cfg, "test-accept")
    text = json.dumps(report, ensure_ascii=False, indent=1) + "\n"
    (folder / "latest.json").write_text(text, encoding="utf-8")
    (folder / f"{report['test_version']}.json").write_text(text, encoding="utf-8")   # what registering it reads
    print(f"acceptance of {report['test_version']} (built {report['version_built_at']}, package "
          f"{report['version_package']}): {'passed' if report['passed'] else 'failed'} "
          f"({folder / 'latest.json'})")
    return 0 if report["passed"] else 1


def shared_set(cfg, card):
    """For a seed of an experiment whose set is already written: the line saying so; else None."""
    name = card.optional("experiment")
    if name is None:
        return None
    try:
        folder = existing_run(cfg, "trainsets", card.trainset)
    except InputRefused:
        return None
    plan = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    if plan.get("experiment") != name:
        return None
    return f"trainset {card.trainset}: the set of experiment {name}, built for {plan.get('card')}; {card.id} trains on it"


def cmd_trainset_build(args):
    """One catalogue build, then each named card's set from it (two seeds of a family rest on one catalogue)."""
    cfg = from_args(args.config)
    now = datetime.now(timezone.utc)
    if args.stamp and args.catalogue:
        raise InputRefused("give --stamp (a new catalogue build) or --catalogue BUILD, not both")
    if not args.stamp and not args.catalogue:
        raise InputRefused("give --stamp (a new catalogue build) or --catalogue BUILD")
    if args.catalogue:                              # release 16: an existing build, as it is; no catalogue written
        try:
            folder = existing_run(cfg, "catalogue", args.catalogue)
        except InputRefused:
            raise InputRefused(f"--catalogue {args.catalogue}: no such catalogue build") from None
        for part in ("catalogue.jsonl", "build.json", "conflicts.json"):
            if not (folder / part).is_file():
                raise InputRefused(f"--catalogue {args.catalogue}: the build is incomplete (no {part})")
        build_name, given = args.catalogue, "--catalogue"
        for card_id in args.card:                   # before anything is read at length or written
            trainset.check_method_build(cfg, cards.load(cfg, card_id).trainset_params(), build_name)
        built = catalogue.read_build(folder)
        attached = trainset.attach_methods_after(cfg, built)
        print(f"catalogue build {build_name}: used as it is ({len(built.lines)} lines)"
              + (f"; label methods attached at set time: {', '.join(attached)}" if attached else "")
              + "; the set's pictures next")
    else:
        for card_id in args.card:                   # release 17: every card checked before a catalogue is built
            cards.load(cfg, card_id)
        built = build_catalogue(cfg, args.stamp, now, workers=args.workers)
        build_name, given = run_name(now), f"built from the stamp {args.stamp}"
        print(f"catalogue build {build_name}: done; the set's pictures next")
    for card_id in args.card:
        card = cards.load(cfg, card_id)
        trainset.check_method_build(cfg, card.trainset_params(), build_name)
        shared = shared_set(cfg, card)
        if shared:                                   # a later seed of an experiment: the set built once is its set
            print(shared)
            continue
        reference = card.fields["reference"]
        reference_set = (cards.load(cfg, reference).trainset
                         if (records_home(cfg, "cards") / f"{reference}.toml").is_file() else None)
        ts = trainset.build(cfg, built, card.trainset, card.trainset_params(), now, reference_set, workers=args.workers)
        ts.plan["catalogue_build"] = {"build": build_name, "given": given}
        trainset.write(cfg, ts)
        r, s = ts.plan["rows"], ts.plan["rows"]["by_source"].get("owner", {"rows": 0, "samples": 0})
        print(f"trainset {ts.name}: {r['real']} rows, {r['samples']} samples per pass (owner {s['rows']} rows / "
              f"{s['samples']} samples), {sum(ts.plan['exclusions'].values())} left out, "
              f"{ts.plan['synthetic']['rows']} synthetic, validation {ts.plan['validation']['rows']}")
    return 0


def cmd_trainset_near_copies(args):
    """The near-copy screen's pairs written once as the hold-out list (near_copy_holdout/pairs.json)."""
    from .pages_layout import page_store, read_pages
    from .real_rows import near_copy_pairs
    from .split import load as load_split

    cfg = from_args(args.config)
    home = records_home(cfg, "ledger")
    count = len(ledger.read(home)) if home.is_dir() else 0
    split = load_split(records_home(cfg, "split.toml"), records_home(cfg, "decisions"), count)
    pairs = near_copy_pairs(read_pages(cfg, split).values(), split.role, page_store(cfg))
    folder = check_input(cfg, "near_copy_holdout", "read")
    path = folder / "pairs.json"
    if path.exists():
        print(f"near copies: {path.name} exists; the hold-out list is written once")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(pairs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"near copies: {len(pairs)} pairs written ({len({p['training'] for p in pairs})} training pages held out)")
    return 0


def cmd_trainset_check(args):
    cfg = from_args(args.config)
    if args.rebuild:
        from . import rebuild

        lines, code = rebuild.check(cfg, args.name, workers=args.workers)
        print("\n".join(lines))
        return code
    last = latest_run(cfg, "catalogue")
    if last is None:
        raise InputRefused("catalogue: no build yet; the check compares the set with the newest catalogue")
    plan = trainset.check(cfg, args.name, catalogue.read_build(last))
    print(f"trainset {args.name}: plan, loader, pictures, canaries and documents agree (catalogue {last.name})")
    from .real_rows import NEAR_COPY_HELD

    for reason, n in sorted(plan["exclusions"].items()):     # checked against the records and the hold list
        if reason.startswith("a copy of ") or reason == NEAR_COPY_HELD:
            print(f"absent: {reason}: {n} line{'s' if n != 1 else ''} (as the plan)")
    return 0


def cmd_card_finish(args):
    """A one-pass card's steps and checkpoints from its built set, written with their sources."""
    values = cards.finish(from_args(args.config), args.card)
    print(f"card {args.card}: finished: " + ", ".join(f"{k} {v}" for k, v in values.items()))
    return 0


def cmd_card_legacy_add(args):
    """A card naming no end rule added to records/legacy_picture_rule.toml, once."""
    entry = cards.add_legacy(from_args(args.config), args.card, args.approved, args.owner_words)
    print(f"legacy card {args.card}: listed with sha256 {entry['sha256'][:12]}..."
          + (" (approved before the rule)" if entry["approved"] else "") + f", on the owner's words {args.owner_words}")
    return 0


def cmd_card_sheet(args):
    cfg = from_args(args.config)
    card = cards.load(cfg, args.card)
    sheet = cards.make_sheet(cfg, card, records_home(cfg, "tests"))
    print(f"card {card.id}: sheet with {len(sheet['training'])} training rows, {len(sheet['extra_weight'])} extra-weight "
          f"rows, {len(sheet['test'])} test lines ({cards.sheet_folder(cfg, card.id, card.sha256)})")
    return 0


def cmd_card_page(args):
    from . import card_page

    cfg = from_args(args.config)
    card = cards.load(cfg, args.card)
    folder = card_page.make_page(cfg, card, records_home(cfg, "tests"), args.old_labels)
    print(f"card {card.id}: page {folder / 'page.html'}")
    return 0


def cmd_card_approve(args):
    cfg = from_args(args.config)
    cards.approve(cfg, args.card, args.words, args.via)
    print(f"card {args.card}: approval recorded")
    return 0


def cmd_records_page_copy(args):
    """The owner's record that a page is a copy of another page (records/page_copies.toml)."""
    from . import owner_records

    entry, run = owner_records.add_page_copy(from_args(args.config), args.page, args.copy_of, args.owner_words)
    print(f"page copy: {entry['page']} is a copy of {entry['copy_of']} ({entry['source']}; names checked against "
          f"catalogue build {run}), recorded in {owner_records.PAGE_COPIES}")
    return 0


def cmd_records_turn_mark(args):
    """The owner's look at a line's cut (records/turn_marks.toml); without --cut, the line's current cut."""
    from . import owner_records

    entry, run, current = owner_records.add_turn_mark(from_args(args.config), args.line, args.cut, args.turn,
                                                      args.owner_words)
    which = "the line's current cut" if current else "not the line's current cut"
    print(f"turn mark: {entry['line']} cut {entry['cut']} ({which} in catalogue build {run}) {entry['turn']} "
          f"({entry['source']}), recorded in {owner_records.TURN_MARKS}")
    return 0


def cmd_records_line_tag(args):
    """The owner's record that a line is not handwriting (records/document_tags.toml, [lines])."""
    from . import owner_records

    entry, run = owner_records.add_line_tag(from_args(args.config), args.line, args.kind, args.owner_words)
    print(f"line tag: {args.line} is {entry['kind']} ({entry['source']}; checked against catalogue build {run}), "
          f"recorded in {owner_records.TAGS}")
    return 0


def cmd_records_owner_words(args):
    """The owner's words, verbatim, as records/owner_words/<name>.txt (written once), for the records commands."""
    from . import owner_records

    words = Path(args.file).read_bytes() if args.file else args.text.encode("utf-8")
    path = owner_records.add_owner_words(from_args(args.config), args.name, words)
    print(f"owner's words: {args.name} recorded ({len(words)} bytes, {path.name})")
    return 0


def cmd_records_teacher_draw_restate(args):
    """The teacher draw restated by line id under a new decision (the old draw file kept beside it)."""
    from . import owner_records

    decision, run = owner_records.restate_teacher_draw(from_args(args.config), args.decision, args.owner_words,
                                                       args.source)
    print(f"teacher draw: {len(decision['lines'])} lines restated by line id under {decision['id']} (from the old "
          f"test's stems; lines from catalogue build {run}); the old draw kept as "
          f"teacher_draw.{decision['restates']}.json")
    return 0


def cmd_records_text_source(args):
    """The owner's dated words for a line's text, recorded once (records/text_sources.jsonl)."""
    from . import owner_records

    record = owner_records.add_text_source(from_args(args.config), args.line, args.owner_words, args.at,
                                           args.text_from, args.text, args.note, args.scope)
    print(f"text source: {record['line']} at {record['at']} ({record['source']}, text {record['text_from']}) recorded")
    return 0


def cmd_card_approve_unseen(args):
    """An approval made unseen on the owner's words (a file in records/owner_words), for the owner's later review."""
    import hashlib

    from .owner_sources import owner_words_file

    cfg = from_args(args.config)
    try:
        cards.approve_unseen(cfg, args.card, args.owner_words, args.via)
    except cards.CardError as e:
        print(f"card {args.card}: {e}")
        return 1
    approval = cards.latest_approval(cfg, args.card)
    digest = hashlib.sha256(owner_words_file(cfg, args.owner_words).read_bytes()).hexdigest()
    print(f"card {args.card}: {approval['words']} (words file {args.owner_words}, sha256 {digest[:12]}…)")
    return 0


def cmd_card_preflight(args):
    card = cards.preflight(from_args(args.config), args.card)
    print(f"card {card.id}: approved, sheet as approved, trainset {card.trainset} from this card, differences listed")
    return 0


def cmd_train(args):
    cfg = from_args(args.config)
    if args.action == "check":                       # the worst-batch check before the seeds
        try:
            record = train.check_worst_batch(cfg, cards.load(cfg, args.card), run_folder(cfg, "train-checks", args.name))
        except train.TrainingStopped as e:
            print(f"{args.name}: {e}")
            return 1
        peak = "not measured" if record["peak_gb"] is None else f"peak {record['peak_gb']} GB of {record['total_gb']} GB"
        print(f"{args.name}: {record['verdict']} ({peak}; {len(record['rows'])} rows, the largest "
              f"{record['rows'][0]['size'] if record['rows'] else None})")
        return 0
    folder = (existing_run(cfg, "train", args.name) if args.resume else run_folder(cfg, "train", args.name))
    result = train.run(cfg, args.card, folder, resume=args.resume)
    print(f"train {args.name}: card {result['card']}, chosen step {result['chosen']} "
          f"(validation loss {result['validation_loss']}), model {result['model_sha256'][:16]}")
    return 0


def cmd_read(args):
    cfg = from_args(args.config)
    if args.lines:
        return read_named_lines(cfg, args)
    if args.batch is not None:
        raise InputRefused("--batch goes with --lines: the official read's batch stays 8")
    if args.workers is not None:
        raise InputRefused("--workers goes with --lines: it makes a named read's pictures")
    if not args.test:
        raise InputRefused("read: give --test VERSION (or --lines FILE with --train RUN)")
    if bool(args.train) == bool(args.soup):
        raise SystemExit("read: give one of --train RUN or --soup SOUP")
    run = existing_run(cfg, "train", args.train) if args.train else existing_run(cfg, "soups", args.soup)
    record = reading.read(cfg, run, args.test, run_folder(cfg, "reads", args.name),
                          read=args.read or reading.AS_LABELLED)
    by = f"model {args.train}" if args.train else f"soup {args.soup}"
    print(f"read {args.name}: {record['lines']} lines of {record['test_version']} by {by} "
          f"(view {record['view']}, height {record['read_height']})")
    return 0


def read_named_lines(cfg, args):
    """`read --lines`: named catalogue lines by a training run or a soup, its own rule as run; nothing else on the
    line."""
    if args.train and args.soup:
        raise InputRefused("read --lines: give --train RUN or --soup SOUP, not both")
    given = [name for name, value in (("--test", args.test), ("--read", args.read)) if value]
    if given or not (args.train or args.soup):
        raise InputRefused(f"read --lines: {', '.join(given) or 'no --train or --soup'}: a read of named lines takes "
                           "one training run (--train) or one soup (--soup) and its own rule as run, nothing else")
    batch = reading.check_batch(args.batch if args.batch is not None else reading.DEFAULT_BATCH)
    run = existing_run(cfg, "train", args.train) if args.train else existing_run(cfg, "soups", args.soup)
    try:
        existing_run(cfg, "reads", args.name)
    except InputRefused:
        pass
    else:
        raise RunNameUsed(f"run name already used: reads/{args.name}")
    last = latest_run(cfg, "catalogue")
    if last is None:
        raise InputRefused("read --lines: no catalogue build to read the lines from")
    record = reading.read_lines(cfg, run, last, reading.read_ids(args.lines),
                                lambda: run_folder(cfg, "reads", args.name), name=args.name, batch=batch,
                                workers=args.workers if args.workers is not None else 1)
    rule = record["rule"]
    print(f"read {args.name}: {record['counts']['read']} of {record['lines']} lines read "
          f"({record['counts']['not read']} not read) of catalogue build {record['catalogue_build']} by "
          f"{'model ' + args.train if args.train else 'soup ' + args.soup} (its rule as run: {rule['picture_kind']}, "
          f"ends {rule['ends'] or 'as FC1b'}, "
          f"height {rule['read_height']})")
    return 0


def cmd_labels_agree(args):
    from . import agree

    from . import lexicon

    cfg = from_args(args.config)
    words = args.rule == "words"
    if words and not args.lexicon:
        raise InputRefused("--rule words needs --lexicon NAME")
    if words and not args.undecided:
        raise InputRefused("--rule words needs --undecided mask|first: the owner's choice")
    if not words and (args.lexicon or args.undecided):
        raise InputRefused(f"{'--lexicon' if args.lexicon else '--undecided'} goes with --rule words")
    if words and args.min_agreement is None:
        raise InputRefused("--rule words needs --min-agreement A: the owner's choice")
    if not words and args.document_foreign is not None:
        raise InputRefused("--document-foreign goes with --rule words")
    r = agree.min_agreement(args.min_agreement if args.min_agreement is not None else "1.0")
    d = agree.document_foreign(args.document_foreign) if args.document_foreign is not None else None
    if args.reads and (args.reads_a or args.reads_b):
        raise InputRefused("give --reads pairs or --reads-a / --reads-b, not both")
    if bool(args.reads_a) != bool(args.reads_b):
        raise InputRefused("--reads-a goes with --reads-b")
    if args.reads_a and not words:
        raise InputRefused("--reads-a / --reads-b go with --rule words")
    if not args.reads and not args.reads_a:
        raise InputRefused("give --reads A,B (or --reads-a and --reads-b)")
    if args.reads_a:
        side = {}
        for key, given in (("a", args.reads_a), ("b", args.reads_b)):
            names = [n.strip() for n in given.split(",")]
            if not all(names) or len(set(names)) != len(names):
                raise InputRefused(f"--reads-{key} {given}: give different reads, comma-separated")
            side[key] = [(n, existing_run(cfg, "reads", n)) for n in names]
        reads, first_read = side, side["a"][0]
    else:
        if not words and len(args.reads) > 1:
            raise InputRefused("several --reads pairs go with --rule words")
        pairs = []
        for given in args.reads:
            names = [n.strip() for n in given.split(",")]
            if len(names) != 2 or not all(names) or names[0] == names[1]:
                raise InputRefused(f"--reads {given}: give two different reads as A,B")
            pairs.append([(n, existing_run(cfg, "reads", n)) for n in names])
        reads, first_read = (pairs[0] if len(pairs) == 1 else pairs), pairs[0][0]
    check = json.loads(Path(args.check).read_text(encoding="utf-8")) if args.check else None
    build = agree.load_read(*first_read)[0].get("catalogue_build")
    try:
        build_folder = existing_run(cfg, "catalogue", build) if build else None
    except InputRefused:                            # the reads' build is not in the output root: no turn split
        build_folder = None
    turns = agree.turns_of(build_folder)
    kinds = agree.kinds_of(build_folder) if d is not None else None
    if d is not None and kinds is None:
        raise InputRefused(f"--document-foreign needs the reads' catalogue build {build} in the output root (the "
                           "cutter's kind of each line)")
    if words:
        listed, record = lexicon.load(cfg, args.lexicon)
        exempt = None
        if d is not None:                          # release 23: documents the owner exempted from the document guard
            from .split import load_tags

            count = json.loads((build_folder / "build.json").read_text(encoding="utf-8")).get("ledger_count")
            if count is None:                      # a build record without the count: the ledger as it is now
                count = len(ledger.read(records_home(cfg, "ledger")))
            tags = load_tags(records_home(cfg, "document_tags.toml"), records_home(cfg, "decisions"), count)
            exempt = {doc: t["source"] for doc, t in tags.items() if t.get("exempt") == "document guard"}
        kept, report = agree.agree_words(reads, args.name, listed, record, args.undecided, check, turns=turns,
                                         at_least=r, document_at_least=d, kinds=kinds, exempt=exempt)
    else:
        kept, report = agree.agree(reads, args.name, r, check, turns=turns)
    folder = run_folder(cfg, "labels-agree", args.name)
    agree.write(folder, kept, report)
    why = "; ".join(f"{k} {v}" for k, v in sorted((report.get("why") or report.get("guarded") or {}).items())) \
        or "none"
    print(f"labels agree {args.name}: kept {report['kept']}, dropped {report['dropped']} ({why}); {report['rule']}")
    return 0


def cmd_score(args):
    cfg = from_args(args.config)
    reads = {}
    for item in args.read:
        model, _, name = item.partition("=")
        if not name:
            raise InputRefused(f"--read {item!r}: give it as MODEL=READ_NAME")
        reads.setdefault(model, []).append(existing_run(cfg, "reads", name))
    out = scoring.readout(cfg, reads, args.name, args.test)
    print(out["text"], end="")
    return 0


def cmd_english(args):
    """`ghtr english ...`: English pools, the English test, its reads and scores (owner 2026-12-10)."""
    from . import english

    cfg = from_args(args.config) if args.english_command != "make-pool" else None
    try:
        if args.english_command == "make-pool":
            rows = english.make_pool(args.lines, args.out)
            print(f"english make-pool: {len(rows)} lines into {args.out}")
        elif args.english_command == "register-pool":
            entry = english.register_pool(cfg, args.name, args.folder, owner_words=args.owner_words,
                                          made_by=args.made_by)
            print(f"english register-pool {args.name}: {entry['rows']} rows, pool {entry['pool_sha256'][:12]}, "
                  f"origins {entry['origins']}")
        elif args.english_command == "register-test":
            folder = check_input(cfg, "english", "read") / args.folder
            record = english.register_test(cfg, args.name, folder, owner_words=args.owner_words)
            print(f"english register-test {args.name}: {record['lines']} lines")
        elif args.english_command == "read":
            if bool(args.train) == bool(args.soup):
                raise SystemExit("english read: give one of --train RUN or --soup SOUP")
            run = existing_run(cfg, "train", args.train) if args.train else existing_run(cfg, "soups", args.soup)
            english.test_rows(cfg, args.test)            # a test that does not exist uses up no run name
            record = english.read(cfg, run, args.test, run_folder(cfg, "english_reads", args.name))
            print(f"english read {args.name}: {record['lines']} lines of {args.test} "
                  f"by {'model ' + args.train if args.train else 'soup ' + args.soup}")
        else:
            reads = {}
            for item in args.read:
                model, _, name = item.partition("=")
                if not name:
                    raise InputRefused(f"--read {item!r}: give it as MODEL=READ_NAME")
                reads.setdefault(model, []).append(existing_run(cfg, "english_reads", name))
            print(english.score(cfg, reads, args.name)["text"], end="")
    except english.EnglishError as e:
        print(f"english {args.english_command}: {e}")
        return 1
    return 0


def cmd_queue_add(args):
    cfg = from_args(args.config)
    name = queue.add(cfg, json.loads(Path(args.job).read_text(encoding="utf-8")))
    print(f"queue: {name} added")
    return 0


def cmd_queue_work(args):
    cfg = from_args(args.config)
    while (name := queue.work_once(cfg, args.gpu)) is not None:
        state, record = queue.find(cfg, name)
        print(f"queue: {name} {state} (exit {record['exit']}{', ' + record['reason'] if record.get('reason') else ''})")
        if args.once:
            break
    return 0


def cmd_queue_status(args):
    for state, names in queue.status(from_args(args.config)).items():
        print(f"{state}: {', '.join(names) if names else '-'}")
    return 0


def cmd_queue_stop(args):
    queue.stop(from_args(args.config), args.name)
    print(f"queue: {args.name} asked to stop")
    return 0


def cmd_queue_hold(args):
    queue.hold(from_args(args.config), args.name)
    print(f"queue: {args.name} held")
    return 0


def parser():
    p = argparse.ArgumentParser(prog="ghtr")
    sub = p.add_subparsers(dest="command", required=True)
    ve = sub.add_parser("version", help="the installed code: its release, or why it is not one")
    ve.add_argument("--check", action="store_true", help="check the installed files against the release's record")
    ve.set_defaults(run=cmd_version)
    rl = sub.add_parser("release", help="numbered releases").add_subparsers(dest="release_command", required=True)
    rb = rl.add_parser("build", help="build the release of the tagged clean commit into <out>/<number>/")
    rb.add_argument("--repo", default=".", help="the checkout (default: here)")
    rb.add_argument("--out", required=True, help="the releases folder (outside the repository)")
    rb.set_defaults(run=cmd_release_build)
    ra = rl.add_parser("accept-job", help="write the CPU acceptance job of a release (the suite in parallel), once")
    ra.add_argument("--version", required=True, help="the release number")
    ra.add_argument("--project", required=True, help="the project folder holding accept-<version>/ and output/")
    ra.add_argument("--workers", type=int, default=release.ACCEPT_WORKERS,
                    help=f"suite workers, 1 to {release.MOST_WORKERS} (default {release.ACCEPT_WORKERS})")
    ra.add_argument("--tmp", help="a folder for the suite's temporary files OUTSIDE the project (e.g. /tmp); the "
                                  "server's rule keeps work inside the project, so give it only when allowed "
                                  "(default: <project>/work/tmp-accept-<version>)")
    ra.add_argument("--out", required=True, help="the job file to write")
    ra.set_defaults(run=cmd_release_accept_job)
    rs = rl.add_parser("summary", help="the acceptance summary of an acceptance folder, into its acceptance.txt")
    rs.add_argument("--folder", required=True, help="the folder holding suite.xml, suite.time and rehearse1.log")
    rs.set_defaults(run=cmd_release_summary)
    sub.add_parser("setup", help="make this copy ready: enable the hooks, check the browser").set_defaults(
        run=cmd_setup)
    bk = sub.add_parser("backup", help="archive what may leave the machines to the private Drive (never deletes)")
    bk.add_argument("--remote", help="the rclone remote, e.g. NAME:folder (the Mac)")
    bk.add_argument("--to-folder", help="a folder standing in for the remote")
    bk.add_argument("--status", action="store_true", help="print the backup's age")
    bk.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    bk.set_defaults(run=cmd_backup)
    im = sub.add_parser("import", help="the one-time import of the old records: a dry run, then apply")
    im.add_argument("step", choices=["dry-run", "apply", "split-dry-run", "split-apply", "waiting-pages",
                                         "machine-labels", "awaiting-lines", "old-test"])
    im.add_argument("name", help="the dry run's name under the output root's import folder")
    im.add_argument("--words", help="split-apply: the owner's words approving the imported lists")
    im.add_argument("--via", default="the owner, to this session", help="split-apply: who relayed the words")
    im.add_argument("--words-file", help="split-apply: the owner's words approving the imported lists, from a file")
    im.add_argument("--lists-words-file", help="split-apply: the owner's words on the documents no record places")
    im.add_argument("--held", help="split-apply: the owner's held list as PATH:SHA256")
    im.add_argument("--training", help="split-apply: the owner's training list as PATH:SHA256")
    im.add_argument("--catalogue", help="machine-labels: a written catalogue build (its folder)")
    im.add_argument("--made-before", help="machine-labels: when the approved set was made (UTC)")
    im.add_argument("--owner-words", help="machine-labels: the owner's words (records/owner_words/<name>.txt) they rest on")
    im.add_argument("--lines", default="p2f_mix", help="machine-labels: the carried lines file (import.toml name)")
    im.add_argument("--only", help="machine-labels: a carried list of the stems to use (import.toml name)")
    im.add_argument("--method", default="p2f/1", help="machine-labels: the method's name")
    im.add_argument("--file", default="p2f_1.jsonl", help="machine-labels: the file written under machine_labels")
    im.add_argument("--roles", default="training", help="machine-labels: training or validation")
    im.add_argument("--rows", help="old-test: the old test's rows (jsonl)")
    im.add_argument("--left", help="old-test: the old test's left-out lines with state and reason (jsonl)")
    im.add_argument("--crops-root", help="old-test: the folder the rows' picture paths are relative to")
    im.add_argument("--text-sources", help="old-test: stem -> the named source of its text (json)")
    im.add_argument("--whole-document-when-unfound", action="store_true",
                    help="waiting-pages: a stem whose exact page is not in the manifest holds its whole document")
    im.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    im.set_defaults(run=cmd_import)
    rm = sub.add_parser("removal", help="list, the owner's yes, apply (rename into _to_delete, verify)")
    rm.add_argument("step", choices=["list", "yes", "apply"])
    rm.add_argument("--id", required=True)
    rm.add_argument("--losses", default="", help="list: what would be lost")
    rm.add_argument("--words", help="yes: the owner's words")
    rm.add_argument("--via", default="the owner, to this session", help="yes: who relayed the words")
    rm.add_argument("paths", nargs="*", help="list: the paths")
    rm.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    rm.set_defaults(run=cmd_removal)
    r = sub.add_parser("rehearse", help="run the whole chain on the sample, link by link")
    r.add_argument("--config", help="a configuration file; without one: the package's own sample in temporary roots")
    r.add_argument("--gpu", action="store_true", help="level 2: the real model (cards C0003 / C0004) on one device")
    r.add_argument("--device", help="level 2: the physical GPU (or cpu); inside a queued job the job's own device is "
                                    "taken and another is refused")
    r.add_argument("--base", help="level 2 on the sample: the registered base's record (from ghtr base register)")
    r.add_argument("--work", help="where the temporary machine is made (default: the system's temporary folder)")
    r.set_defaults(run=cmd_rehearse)
    pg = sub.add_parser("pages", help="real pages, where they lie").add_subparsers(dest="pages_command", required=True)
    pr = pg.add_parser("register", help="hash the listed pages where they lie into the pages manifest (written once)")
    pr.add_argument("listing", help="a JSON-lines file: doc, name, path (and copy_of for an exact copy)")
    pr.add_argument("--add", action="store_true", help="add new pages to the existing manifest (never change one)")
    pr.add_argument("--config")
    pr.set_defaults(run=cmd_pages_register)
    pm = pg.add_parser("map", help="old page ids (md5[:16]) -> page names, from the pages manifest (written once)")
    pm.add_argument("--ledger", help="a ledger home: count the old page ids in its keys the map resolves")
    pm.add_argument("--config")
    pm.set_defaults(run=cmd_pages_map)
    sy = sub.add_parser("synthetic", help="synthetic lines").add_subparsers(dest="synthetic_command", required=True)
    srp = sy.add_parser("register-pool", help="register a carried pool from its files (written once)")
    srp.add_argument("name")
    srp.add_argument("--folder", required=True, help="the pool's folder in the synthetic_carried input")
    srp.add_argument("--owner-words", required=True, help="records/owner_words/<name>.txt the pool rests on")
    srp.add_argument("--exception", required=True, help="the exception, in words")
    srp.add_argument("--retired", action="append", default=[], help="a retired family (repeat)")
    srp.add_argument("--supersedes", help="a listed pool this one supersedes")
    srp.add_argument("--config")
    srp.set_defaults(run=cmd_register_pool)
    dk = sub.add_parser("desk", help="the desk").add_subparsers(dest="desk_command", required=True)
    dst = dk.add_parser("stamp", help="a desk stamp from a named read of the live desk (written once)")
    dst.add_argument("live", help="a JSON file: read_at, read_by, desk, newest (per ledger collection)")
    dst.add_argument("--name", required=True, help="the stamp's name in the desk_stamp input")
    dst.add_argument("--config")
    dst.set_defaults(run=cmd_desk_stamp)
    dh = dk.add_parser("hints", help="a trained model or a soup reads every catalogue line's current picture (a queue "
                                     "job: see hints-job)")
    dh.add_argument("--train", help="a training run")
    dh.add_argument("--soup", help="a soup run")
    dh.add_argument("--name", required=True, help="the hints' name under the output root's desk-hints folder")
    dh.add_argument("--round", help="a round file: its lines are in scope too (the build names the same file)")
    dh.add_argument("--config")
    dh.set_defaults(run=cmd_desk_production)
    dhj = dk.add_parser("hints-job", help="write the queue job (kind reading) that makes hints NAME")
    dhj.add_argument("--train")
    dhj.add_argument("--soup")
    dhj.add_argument("--name", required=True)
    dhj.add_argument("--round", help="a round file, as for desk hints")
    dhj.add_argument("--ghtr", required=True, help="the ghtr the job runs (the release environment's)")
    dhj.add_argument("--job-config", required=True, help="the configuration file the job names")
    dhj.add_argument("--out", required=True, help="the job file to write")
    dhj.add_argument("--config")
    dhj.set_defaults(run=cmd_desk_production)
    db_ = dk.add_parser("build", help="the whole desk from the latest catalogue, the current test, the ledger and "
                                      "named hints (never published by this command)")
    db_.add_argument("--hints", required=True, help="a desk-hints name")
    db_.add_argument("--name", required=True, help="the build's name under the output root's desk folder")
    db_.add_argument("--removals", help="a JSON list of removals: card, title, place, the owner's words")
    db_.add_argument("--round", help='a round file: {"cards": [{"line": <line id>, "reason": <words>}]}')
    db_.add_argument("--scope-exits", help='lines leaving the scope: [{"line": <line id>, "reason": <words>}]')
    db_.add_argument("--variants", help="a second desk-hints name: a line not yet read that it reads apart from "
                                        "--hints gets a card to pick the variant")
    db_.add_argument("--langcheck", help="a desk-langcheck name made from these hints: the language check on the "
                                         "reading cards (release 39)")
    db_.add_argument("--notes", help='Claude\'s notes: {"notes": [{"line", "proposed", "meaning", "by"}]}')
    db_.add_argument("--config")
    db_.set_defaults(run=cmd_desk_production)
    das = dk.add_parser("asset", help="the language check's assets (release 39)").add_subparsers(
        dest="asset_command", required=True)
    dar = das.add_parser("register", help="copy an asset into the lexicons input and record it once (sha256, licence, "
                                          "the owner's words)")
    dar.add_argument("--kind", required=True, choices=["lexicon", "lm", "confusions"])
    dar.add_argument("--name", required=True)
    dar.add_argument("--file", required=True)
    dar.add_argument("--licence", required=True)
    dar.add_argument("--owner-words", required=True, help="the owner's words the asset rests on (records/owner_words)")
    dar.add_argument("--config")
    dar.set_defaults(run=cmd_desk_language)
    dcb = das.add_parser("channel-build", help="fit the recognizer's swaps from the owner's readings of training and "
                                               "validation lines (never test lines) against a hints set; register them "
                                               "as a confusions asset")
    dcb.add_argument("--hints", required=True, help="the hints set whose readings are compared")
    dcb.add_argument("--name", required=True)
    dcb.add_argument("--owner-words", required=True, help="the owner's words the asset rests on (records/owner_words)")
    dcb.add_argument("--config")
    dcb.set_defaults(run=cmd_desk_language)
    dac = das.add_parser("lm-convert", help="the old character model's pickle -> a plain SQLite table, once (a "
                                            "restricted reader: the old class's name and plain containers only)")
    dac.add_argument("--pickle", required=True)
    dac.add_argument("--out", required=True, help="the table to write (never over another file)")
    dac.add_argument("--config")
    dac.set_defaults(run=cmd_desk_language)
    dlc = dk.add_parser("langcheck", help="the language check of a hints set: words, flags, hidden words, the model's "
                                          "score -> output/desk-langcheck/NAME/langcheck.json")
    dlc.add_argument("--hints", required=True)
    dlc.add_argument("--variants", help="a second desk-hints name: its differing readings checked too")
    dlc.add_argument("--lexicon", required=True)
    dlc.add_argument("--lm", required=True)
    dlc.add_argument("--confusions", required=True)
    dlc.add_argument("--name", required=True)
    dlc.add_argument("--config")
    dlc.set_defaults(run=cmd_desk_language)
    drn = dk.add_parser("render", help="every card of a desk build in the headless browser")
    drn.add_argument("name")
    drn.add_argument("--config")
    drn.set_defaults(run=cmd_desk_production)
    dsh = dk.add_parser("screenshots", help="phone-width pictures (light and dark) of the top of a desk build's page "
                                             "and of one card of each kind")
    dsh.add_argument("name")
    dsh.add_argument("--out", required=True, help="a new folder for the pictures")
    dsh.add_argument("--config")
    dsh.set_defaults(run=cmd_desk_production)
    dps = dk.add_parser("publish-set", help="publish.json: the desk page and every page file, after render passed")
    dps.add_argument("name")
    dps.add_argument("--config")
    dps.set_defaults(run=cmd_desk_production)
    dpd = dk.add_parser("published", help="record a published desk version (written once)")
    dpd.add_argument("name")
    dpd.add_argument("--artifact-version", required=True, help="the page's version id after the publish")
    dpd.add_argument("--config")
    dpd.set_defaults(run=cmd_desk_production)
    dvf = dk.add_parser("verify", help="an export of the live desk against a build, the ledger and the catalogue")
    dvf.add_argument("export")
    dvf.add_argument("--desk", required=True, help="the build the live page should be")
    dvf.add_argument("--live-index", help="the live page's index.html, read back after the publish (a shortcut)")
    dvf.add_argument("--live-files", help="the live page's whole file set: a JSON {served path: sha256} or a folder "
                                          "of the live files; every extra, missing or differing file is named")
    dvf.add_argument("--config")
    dvf.set_defaults(run=cmd_desk_production)
    dxc = dk.add_parser("export-check", help="the page's database as read ({collection: [{id, data}]}) -> the export "
                                             "ledger sync reads; other collections dropped and counted")
    dxc.add_argument("dump")
    dxc.add_argument("--out", required=True, help="the export file to write (never over another)")
    dxc.add_argument("--config")
    dxc.set_defaults(run=cmd_desk_production)
    dpg = dk.add_parser("page", help="the one desk page").add_subparsers(dest="page_command", required=True)
    dpgs = dpg.add_parser("set", help="records/desk_page.toml, written once, on the owner's words")
    dpgs.add_argument("--slug", required=True)
    dpgs.add_argument("--url", required=True)
    dpgs.add_argument("--owner-words", required=True)
    dpgs.add_argument("--title", help="the page's <title> (default: the desk page's title on the owner's link)")
    dpgs.add_argument("--config")
    dpgs.set_defaults(run=cmd_desk_production)
    dn = dk.add_parser("named", help="the desk for named lines").add_subparsers(dest="named_command", required=True)
    dnb = dn.add_parser("build", help="build a desk for the lines a file names (never published by this command)")
    dnb.add_argument("--lines", required=True, help='a JSON file: {"cards": [{"line", "card", "reason", ...}]}')
    dnb.add_argument("--name", required=True, help="the desk's name under the output root's desk-named folder")
    dnb.add_argument("--budget-bytes", type=int, help="the folder's byte budget (default: the package's)")
    dnb.add_argument("--from-agree", help="an agreement run: each listed line's suggestion, readings and differing "
                                          "places from it")
    dnb.add_argument("--lexicon", help="a registered lexicon: the main reading's words not in it are marked")
    dnb.add_argument("--hint-v", help="the hints' version, recorded in every save of the page")
    dnb.add_argument("--config")
    dnb.set_defaults(run=cmd_desk_named_build)
    dnr = dn.add_parser("render", help="open the built page in the headless browser and check every card")
    dnr.add_argument("name")
    dnr.add_argument("--config")
    dnr.set_defaults(run=cmd_desk_named_render)
    ly = sub.add_parser("layouts", help="layouts from the cutter's page outputs").add_subparsers(dest="layouts_command",
                                                                                               required=True)
    ld = ly.add_parser("derive", help="write each listed page's layout from the one cut root its rows name")
    ld.add_argument("listing", help="a JSON-lines file: name, named (roots), outputs (root -> file), cutters (root -> version)")
    ld.add_argument("--report", required=True, help="a new folder for conflicts.jsonl and not_used.jsonl")
    ld.add_argument("--config")
    ld.set_defaults(run=cmd_layouts_derive)
    lgeo = ly.add_parser("geometry", help="the cutter's baseline and body per line, beside each layout (written once)")
    lgeo.add_argument("--config")
    lgeo.set_defaults(run=cmd_layouts_geometry)
    ob = sub.add_parser("objects", help="the cutter's object boxes, their own input").add_subparsers(
        dest="objects_command", required=True)
    od = ob.add_parser("derive", help="each listed page's objects from its source, one file per page, written once")
    od.add_argument("listing", help="a JSON-lines file: name (the page), file (a page output or a raw detector file), "
                                    "sha256 (of the file), cutter")
    od.add_argument("--classes", help="a raw detector file's class names in its id order, comma-separated (required "
                                      "for that form)")
    od.add_argument("--config")
    od.set_defaults(run=cmd_objects_derive)
    bs = sub.add_parser("base", help="the real model's base").add_subparsers(dest="base_command", required=True)
    br = bs.add_parser("register", help="hash a base once and register it by name under the model root")
    br.add_argument("name")
    br.add_argument("folder")
    br.add_argument("--config")
    br.set_defaults(run=cmd_base_register)
    lg = sub.add_parser("ledger", help="the owner ledger").add_subparsers(dest="ledger_command", required=True)
    s = lg.add_parser("sync", help="add a desk export's new saves to the ledger")
    s.add_argument("export", help="a file name in the registered desk_export folder")
    s.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    s.set_defaults(run=cmd_ledger_sync)
    c = lg.add_parser("check", help="check the chain and print its head")
    c.add_argument("--expect-head", help="the head recorded in git; a different head fails")
    c.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    c.set_defaults(run=cmd_ledger_check)
    cat = sub.add_parser("catalogue", help="the catalogue of lines").add_subparsers(dest="catalogue_command",
                                                                                    required=True)
    b = cat.add_parser("build", help="build the catalogue from the pages, layout, split and ledger")
    b.add_argument("--stamp", required=True, help="a desk stamp file name in the registered desk_stamp folder")
    b.add_argument("--workers", type=int, default=1, help="processes making the pictures, page by page (default 1)")
    b.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    b.set_defaults(run=cmd_catalogue_build)
    cd = cat.add_parser("doubles", help="list the latest build's lines whose current cuts cover the same writing")
    cd.add_argument("--name", required=True, help="the listing's name under the output root's doubles folder")
    cd.add_argument("--inside", required=True, help="R in (0, 1]: contained when more than R of the smaller outline "
                                                    "lies inside the larger (no default: a stated parameter)")
    cd.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    cd.set_defaults(run=cmd_catalogue_doubles)
    cd.add_argument("--judge", help="an agreement run whose kept lines decide which line of a pair is left out "
                                    "(release 21)")
    cr = cat.add_parser("replace-doubles", help="replace a set-aside listing's double tags by another listing's: "
                                                "withdrawn entries beside the old tags, nothing deleted")
    cr.add_argument("old")
    cr.add_argument("new")
    cr.add_argument("--owner-words", required=True, help="the owner's words (records/owner_words/NAME.txt)")
    cr.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    cr.set_defaults(run=cmd_catalogue_replace_doubles)
    ca = cat.add_parser("set-aside-doubles", help="record a listing's left-out lines as line tags of kind double")
    ca.add_argument("listing", help="the doubles listing's name")
    ca.add_argument("--owner-words", required=True, help="the owner's words (records/owner_words/NAME.txt)")
    ca.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    ca.set_defaults(run=cmd_catalogue_set_aside_doubles)
    ts = sub.add_parser("testset", help="test versions").add_subparsers(dest="testset_command", required=True)
    tb = ts.add_parser("build", help="build the catalogue, then a new test version, and register it as current")
    tb.add_argument("--stamp", help="a desk stamp file name in the registered desk_stamp folder (a new catalogue "
                                    "build)")
    tb.add_argument("--catalogue", help="an existing catalogue build of the output root, used as it is (no catalogue "
                                        "written; release 18)")
    tb.add_argument("--workers", type=int, default=1, help="processes making the catalogue's pictures, page by page")
    tb.add_argument("--no-register", action="store_true",
                    help="write the version built, not registered: read its acceptance report, then register it")
    tb.add_argument("--picture-kind", help="the version's picture kind instead of T/2 (needs --picture-kind-reason)")
    tb.add_argument("--picture-kind-reason", help="why the version is made in another picture kind")
    tb.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tb.set_defaults(run=cmd_testset_build)
    trg = ts.add_parser("register", help="register a built version as current, on its acceptance report")
    trg.add_argument("name")
    trg.add_argument("--despite", help="the owner's words for registering a version whose acceptance did not pass")
    trg.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    trg.set_defaults(run=cmd_testset_register)
    tsa = ts.add_parser("set-aside", help="set a built, unregistered version aside, with a reason")
    tsa.add_argument("name")
    tsa.add_argument("--reason", required=True, help="why the version is set aside")
    tsa.add_argument("--acceptance", help="an acceptance report to keep with it, named explicitly (an earlier "
                                          "release's is matched by its file time)")
    tsa.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tsa.set_defaults(run=cmd_testset_set_aside)
    tc = ts.add_parser("check", help="re-hash every registered version and re-make its pictures")
    tc.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tc.set_defaults(run=cmd_testset_check)
    tco = ts.add_parser("complete", help="register a version folder a crash left outside the registry")
    tco.add_argument("name")
    tco.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tco.set_defaults(run=cmd_testset_complete)
    te = sub.add_parser("test", help="the test against the old test").add_subparsers(dest="test_command",
                                                                                     required=True)
    ta = te.add_parser("accept", help="compare every old-test line with the current test version (registers nothing)")
    ta.add_argument("--version", help="a built or registered version's name (default: the current one)")
    ta.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    ta.set_defaults(run=cmd_test_accept)
    tr = sub.add_parser("trainset", help="training sets").add_subparsers(dest="trainset_command", required=True)
    trb = tr.add_parser("build", help="build the catalogue, then the training set a card names, with its values")
    trb.add_argument("--card", required=True, action="append", help="a card whose [data] names the set and its values "
                     "(repeat: every card's set from one catalogue build)")
    trb.add_argument("--workers", type=int, default=1, help="processes for the catalogue's and the set's pictures")
    trb.add_argument("--stamp", help="a desk stamp file name in the registered desk_stamp folder (a new catalogue "
                                     "build)")
    trb.add_argument("--catalogue", help="an existing catalogue build of the output root, used as it is (no catalogue "
                                         "written; release 16)")
    trb.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    trb.set_defaults(run=cmd_trainset_build)
    trn = tr.add_parser("near-copies", help="write the near-copy screen's pairs as the hold-out list (written once)")
    trn.add_argument("--config")
    trn.set_defaults(run=cmd_trainset_near_copies)
    trc = tr.add_parser("check", help="check a training set against its plan, its loader and the newest catalogue")
    trc.add_argument("name")
    trc.add_argument("--rebuild", action="store_true", help="rebuild the set's rows in memory on its own catalogue "
                                                             "build and compare them field by field (nothing written)")
    trc.add_argument("--workers", type=int, default=1, help="--rebuild: processes making the pictures (default 1)")
    trc.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    trc.set_defaults(run=cmd_trainset_check)
    tr2 = sub.add_parser("train", help="train under an approved card (a queue job's step)")
    tr2.add_argument("action", nargs="?", default="run", choices=["run", "check"],
                     help="run (default) or check: one step on the set's largest pictures, its peak memory")
    tr2.add_argument("--card", required=True)
    tr2.add_argument("--resume", action="store_true",
                     help="continue the run of this name from its latest resume point (same card, set, release, config)")
    tr2.add_argument("--name", required=True, help="the run's name under the output root's train folder")
    tr2.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tr2.set_defaults(run=cmd_train)
    rd = sub.add_parser("read", help="read a test version (or named catalogue lines) with a trained model, the way "
                                     "it trained")
    rd.add_argument("--train", help="the training run's name")
    rd.add_argument("--soup", help="a soup run's name (read in its own view)")
    rd.add_argument("--test", help="a test version's name, or current")
    rd.add_argument("--lines", help="a file of catalogue line ids, one per row: read with the training run's own rule "
                                    "as run (its receipt and plan; no option sets it), on the latest catalogue build")
    rd.add_argument("--name", required=True, help="the read's name under the output root's reads folder")
    rd.add_argument("--batch", type=int, help="a named read's generation batch (default 8, at most 64); --lines only")
    rd.add_argument("--workers", type=int, help="a named read's pre-flight: processes making the pictures, page by "
                                                "page (default 1); --lines only")
    rd.add_argument("--read", choices=list(reading.READS),
                    help="as labelled (the official read, the default) or own rule (the model's own picture rule; "
                         "never official); a test version's read only")
    rd.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    rd.set_defaults(run=cmd_read)
    ins = sub.add_parser("inspect", help="inspection sheets").add_subparsers(dest="inspect_command", required=True)
    isht = ins.add_parser("sheet", help="draw N lines a source gives a reason, each on its page crop (written once)")
    isht.add_argument("--from", dest="source", required=True,
                      help="KIND:NAME (agree:RUN, doubles:LISTING, trainset:SET, catalogue:BUILD)")
    isht.add_argument("--reason", required=True, help="the reason the lines are drawn for (an unknown one lists them)")
    isht.add_argument("--count", type=int, required=True, help="how many lines (all when fewer have the reason)")
    isht.add_argument("--seed", type=int, required=True, help="the draw's seed (stated in the listing)")
    isht.add_argument("--name", required=True, help="the sheet's name under the output root's inspect folder")
    isht.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    isht.set_defaults(run=cmd_inspect_sheet)
    sp = sub.add_parser("soup", help="soups: averaged models and their rounds").add_subparsers(dest="soup_command",
                                                                                         required=True)
    sm = sp.add_parser("make", help="average named training runs into a soup run")
    sm.add_argument("name", help="the soup's name under the output root's soups folder")
    sm.add_argument("--members", required=True, help="RUN,RUN,...: training runs under the output root's train folder")
    sm.add_argument("--view", help="the view the soup is read in, when its members trained on different pictures")
    sm.add_argument("--why", help="the reason for a stated view")
    sm.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    sm.set_defaults(run=cmd_soup_make)
    sr = sp.add_parser("round", help="fix a round's candidates and predictions, before any of them is read")
    sr.add_argument("name", help="the round's name (records/soup_rounds/NAME.json)")
    sr.add_argument("--test", required=True, help="the test version the round reads, or current")
    sr.add_argument("--candidates", required=True, help="a JSON file: a list of {name, members, prediction}")
    sr.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    sr.set_defaults(run=cmd_soup_round)
    lb = sub.add_parser("labels", help="machine labels from reads").add_subparsers(dest="labels_command", required=True)
    lr = lb.add_parser("register", help="register an agreement run's rows as a label method, on the owner's words")
    lr.add_argument("agree_run", metavar="AGREE_RUN",
                    help="the agreement run's name under the output root's labels-agree folder")
    lr.add_argument("--method", required=True, help="the label method's name (e.g. agree/1)")
    lr.add_argument("--owner-words", "--words", dest="owner_words", required=True,
                    help="the owner's words (records/owner_words/NAME.txt) it rests on")
    lr.add_argument("--readers-why", required=True, help="why these readers were chosen (for the card page)")
    lr.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    lr.set_defaults(run=cmd_labels_register)
    ag = lb.add_parser("agree", help="keep the lines where two reads of named lines agree, as machine-label rows")
    ag.add_argument("--reads-a", help="the word rule, two readers joined by line: every read of the first reader, "
                                      "comma-separated (with --reads-b)")
    ag.add_argument("--reads-b", help="every read of the second reader, comma-separated (with --reads-a)")
    ag.add_argument("--reads", action="append",
                    help="A,B: two reads of named lines (names under the reads folder); once per pair: the pairs of "
                         "one relabel joined in one run (one catalogue build, one first and one second reader, no "
                         "line twice; the word rule)")
    ag.add_argument("--name", required=True, help="the filter's name under the output root's labels-agree folder "
                                                  "(also the rows' method)")
    ag.add_argument("--min-agreement", help="R in (0, 1]: kept where the aligned character agreement is at least R, "
                                            "the differing words as doubt (default 1.0: exact after NFC)")
    ag.add_argument("--rule", choices=["characters", "words"], default="characters",
                    help="characters (the default: exact, or --min-agreement) or words (the lexicon decides differing "
                         "words; needs --lexicon and --undecided)")
    ag.add_argument("--lexicon", help="the registered lexicon (records lexicons.toml) the word rule decides by")
    ag.add_argument("--undecided", choices=["mask", "first"],
                    help="the word rule's undecided places: mask (written as doubt) or first (the first read's, "
                         "unmasked); no default: the owner's choice")
    ag.add_argument("--document-foreign", help="D in (0, 1], the word rule: a document whose share of handwritten "
                                               "lines guarded for foreign letters is at least D (judged with at least "
                                               "10 handwritten lines) loses its other kept lines")
    ag.add_argument("--check", help="a JSON file: line label -> class (e.g. handwriting / junk / print); the report "
                                    "counts each class")
    ag.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    ag.set_defaults(run=cmd_labels_agree)
    sc = sub.add_parser("score", help="the one scorer: a read-out of reads on one test version")
    sc.add_argument("--read", action="append", required=True, help="MODEL=READ_NAME, once per read (seeds: repeat)")
    sc.add_argument("--name", required=True, help="the read-out's name under the output root's scores folder")
    sc.add_argument("--test", help="the test version scored (default: the reads' own, which must agree)")
    sc.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    sc.set_defaults(run=cmd_score)
    en = sub.add_parser("english", help="English pools, the English test, its reads and scores").add_subparsers(
        dest="english_command", required=True)
    emp = en.add_parser("make-pool", help="a pool folder from a lines folder (lines.jsonl: file, text, origin, key)")
    emp.add_argument("lines", help="the lines folder")
    emp.add_argument("--out", required=True, help="the new pool folder (empty or absent)")
    emp.set_defaults(run=cmd_english)
    erp = en.add_parser("register-pool", help="name a pool folder of the english input (written once)")
    erp.add_argument("name")
    erp.add_argument("--folder", required=True, help="the pool's folder in the english input")
    erp.add_argument("--owner-words", required=True, help="records/owner_words/<name>.txt the pool rests on")
    erp.add_argument("--made-by", required=True, help="how the pool was made, in words")
    erp.add_argument("--config")
    erp.set_defaults(run=cmd_english)
    ert = en.add_parser("register-test", help="an English test from a pool folder (written once, own registry)")
    ert.add_argument("name", help="iam_… or english_…")
    ert.add_argument("--folder", required=True, help="the pool folder in the english input")
    ert.add_argument("--owner-words", required=True)
    ert.add_argument("--config")
    ert.set_defaults(run=cmd_english)
    erd = en.add_parser("read", help="read an English test with a trained model or a soup")
    erd.add_argument("--test", required=True)
    erd.add_argument("--train")
    erd.add_argument("--soup")
    erd.add_argument("--name", required=True, help="the read's name under the output root's english_reads folder")
    erd.add_argument("--config")
    erd.set_defaults(run=cmd_english)
    esc = en.add_parser("score", help="English error rates (never the official score)")
    esc.add_argument("--read", action="append", required=True, help="MODEL=READ_NAME, once per read (seeds: repeat)")
    esc.add_argument("--name", required=True)
    esc.add_argument("--config")
    esc.set_defaults(run=cmd_english)
    qu = sub.add_parser("queue", help="the job queue").add_subparsers(dest="queue_command", required=True)
    for name, helptext, func, extra in (("add", "add a job file", cmd_queue_add, "job"),
                                        ("work", "run pending jobs on one GPU (or cpu)", cmd_queue_work, None),
                                        ("status", "list jobs by state", cmd_queue_status, None),
                                        ("stop", "stop a running job (only through its recorded pid)", cmd_queue_stop,
                                         "name"),
                                        ("hold", "hold a pending job", cmd_queue_hold, "name")):
        q = qu.add_parser(name, help=helptext)
        if extra:
            q.add_argument(extra)
        if name == "work":
            q.add_argument("--gpu", required=True, help="the GPU index, or cpu")
            q.add_argument("--once", action="store_true", help="run one job, then stop")
        q.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
        q.set_defaults(run=func)
    rc = sub.add_parser("records", help="the owner's page and line records, written by command only").add_subparsers(
        dest="records_command", required=True)
    for name, helptext, func in (("page-copy", "a page that is a copy of another page: no role of its own",
                                  cmd_records_page_copy),
                                 ("turn-mark", "the owner's look at the turn of a line's cut", cmd_records_turn_mark),
                                 ("line-tag", "a line that is not handwriting (a stamp, typed, printed)",
                                  cmd_records_line_tag)):
        r = rc.add_parser(name, help=helptext).add_subparsers(dest="records_action", required=True)
        a = r.add_parser("add", help="add one entry, once (names checked against the latest catalogue build)")
        if name == "page-copy":
            a.add_argument("page", help="the copy: a page name (any of its names)")
            a.add_argument("--copy-of", required=True, help="the page it copies (any of its names)")
        else:
            a.add_argument("line", help="the line's label, as the catalogue names it")
        if name == "turn-mark":
            a.add_argument("--cut", help="the cut looked at (default: the line's current cut in the latest build)")
            a.add_argument("--turn", required=True, help='"right" or "upside down"')
        if name == "line-tag":
            a.add_argument("--kind", required=True, help="stamp, typed or printed")
        a.add_argument("--owner-words", required=True, help="the owner's words: a file name in records/owner_words")
        a.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
        a.set_defaults(run=func)
    ow = rc.add_parser("owner-words", help="the owner's words, written once, for the records commands")
    owa = ow.add_subparsers(dest="records_action", required=True).add_parser("add", help="write NAME once, verbatim")
    owa.add_argument("name", help="the words file's name in records/owner_words")
    given = owa.add_mutually_exclusive_group(required=True)
    given.add_argument("--text", help="the owner's words, quoted")
    given.add_argument("--file", help="a file holding the owner's words, copied byte for byte")
    owa.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    owa.set_defaults(run=cmd_records_owner_words)
    td = rc.add_parser("teacher-draw", help="the fixed teacher draw").add_subparsers(dest="records_action",
                                                                                     required=True)
    tdr = td.add_parser("restate", help="restate the draw by line id under a new decision, once")
    tdr.add_argument("--decision", required=True, help="the new decision record's id")
    tdr.add_argument("--owner-words", required=True, help="the owner's words: a file name in records/owner_words")
    tdr.add_argument("--source", help="what the restatement rests on, in words")
    tdr.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tdr.set_defaults(run=cmd_records_teacher_draw_restate)
    tsr = rc.add_parser("text-source", help="the owner's dated words for a line's text").add_subparsers(
        dest="records_action", required=True).add_parser("add", help="record the owner's dated words for one line, once")
    tsr.add_argument("--line", required=True, help="the line's label")
    tsr.add_argument("--owner-words", required=True, help="the owner's words: a file name in records/owner_words")
    tsr.add_argument("--at", required=True, help="when the owner said it: a full UTC moment, e.g. 2026-12-01T09:00:00Z")
    given = tsr.add_mutually_exclusive_group(required=True)
    given.add_argument("--text-from", choices=["old-test"], help="the text is the old test's for the line")
    given.add_argument("--text", help="the text, as the owner gave it")
    tsr.add_argument("--note", help="a note on the record")
    tsr.add_argument("--scope", help="what the words cover")
    tsr.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    tsr.set_defaults(run=cmd_records_text_source)
    cd = sub.add_parser("card", help="experiment cards").add_subparsers(dest="card_command", required=True)
    cpg = cd.add_parser("page", help="write the card's page (fixed sections, sources, samples), once")
    cpg.add_argument("card")
    cpg.add_argument("--old-labels", help="a training set whose labels the samples show beside the new ones")
    cpg.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    cpg.set_defaults(run=cmd_card_page)
    cfi = cd.add_parser("finish", help="fill a one-pass card's steps and checkpoints from its built set")
    cfi.add_argument("card")
    cfi.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    cfi.set_defaults(run=cmd_card_finish)
    lg = cd.add_parser("legacy", help="the cards that may omit their end rule").add_subparsers(
        dest="legacy_command", required=True)
    la = lg.add_parser("add", help="list a card naming no end rule, once, with its sha256 (append-only)")
    la.add_argument("card")
    la.add_argument("--approved", action="store_true", help="the card was approved before the rule")
    la.add_argument("--owner-words", required=True, help="the owner's words: a file name in records/owner_words")
    la.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
    la.set_defaults(run=cmd_card_legacy_add)
    for name, helptext, func in (("sheet", "make the card's sample sheet from its training set", cmd_card_sheet),
                                 ("approve", "record the owner's approval of the card and its sheet", cmd_card_approve),
                                 ("approve-unseen", "record an approval made unseen on the owner's words (a file)",
                                  cmd_card_approve_unseen),
                                 ("preflight", "check that a job may run under the card", cmd_card_preflight)):
        c = cd.add_parser(name, help=helptext)
        c.add_argument("card")
        if name == "approve":
            c.add_argument("--words", required=True, help="the owner's own words, quoted")
            c.add_argument("--via", required=True, help="how the words came (desk, chat, relayed by ...)")
        if name == "approve-unseen":
            c.add_argument("--owner-words", required=True, help="the words file's name in records/owner_words")
            c.add_argument("--via", required=True, help="who records it, under those words")
        c.add_argument("--config", help="the configuration file (else GHTR_CONFIG)")
        c.set_defaults(run=func)
    return p


def check_owner_words(args):
    """Release 33: every command given the owner's words (--owner-words) has them checked here, before it runs."""
    if getattr(args, "owner_words", None) is None:
        return
    from .owner_sources import require_words

    require_words(from_args(getattr(args, "config", None)), args.owner_words, getattr(args, "command_name", "ghtr"))


def _name_commands(p, path=()):
    """Every command's parser learns its own name (`labels register`), for the central words check's message."""
    for action in p._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                _name_commands(sub, path + (name,))
            return p
    p.set_defaults(command_name=" ".join(path))
    return p


def main(argv=None):
    args = _name_commands(parser()).parse_args(argv)
    try:
        check_owner_words(args)
        return args.run(args)
    except REFUSALS as e:
        sys.stdout.flush()                          # release 17: what was printed first, so the refusal is last
        print(f"ghtr: {e}", file=sys.stderr)
        return 2
