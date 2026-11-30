# ghtr — Georgian handwriting recognition (new project, being built)

Repository: https://github.com/Ivan-Klimenko/htr-trainer (public). Archive images and real data never enter it.

How the project changes is in [PROCESS.md](PROCESS.md). What "done" means is in [GOAL.md](GOAL.md), the owner-approved definition; nothing else defines it. The requirements are
in `openspec/changes/initial-requirements/` (approved by the owner on 2026-11-30, with the changes made since listed in
its `approval.md`); the owner's decisions while building are in [DECISIONS.md](DECISIONS.md); third-party files in
[SOURCES.md](SOURCES.md).

## State today (2026-11-30)

The thin chain exists, and its level-1 rehearsal passes on a clean machine: twelve links, each built tests first and
reviewed as code by the research session. Every link is the smallest version that keeps its requirements' checks.

| link | command | what it does |
|---|---|---|
| config | (every command) | one configuration file: data, output, model and records roots; the data folders it may read |
| ledger | `ghtr ledger sync / check` | every owner save from the desk exports, kept once, in order, as a hash chain |
| routing | (inside the catalogue) | what each saved key is about: a line, a test line, a document or a card question |
| catalogue | `ghtr catalogue build` | one record per physical line: cuts by outline, the owner's text per cut, roles, states |
| test set | `ghtr testset build / check / complete` | frozen test versions; the newest is current; nothing leaves silently |
| training set | `ghtr trainset build / check` | the set a card names, checked through the trainer's own loader |
| synthetic | (inside the training set) | lines drawn by the package's own renderer from fonts registered as data (groups, sources, hashes), one font per line, 85 / 15 |
| card | `ghtr card sheet / approve / preflight` | every value a run uses; the owner's approval of the card and its sheet |
| training | `ghtr train` (a queue job) | the start receipt before any model; the checkpoint chosen by validation |
| reading | `ghtr read` | a model reads a test version the way it trained |
| scoring | `ghtr score` | the one scorer: the Georgian view, pooled characters, intervals over documents |
| desk | (built in the rehearsal) | the desk's cards from the catalogue; verify; render tests in a real browser |
| queue | `ghtr queue add / work / status / stop / hold` | every job, step by step, with its preflight |

Not built yet: the widening of every link beyond the sample (the expected failures marked "later link" say where); the
one-time import of the existing ledger, split, teacher draw and document tags; the first numbered release on the Mac and
the server; level 2 of the rehearsal (`ghtr rehearse --config …` on the server with the real model's adapter); the full
desk page, shown to the owner before it replaces the old desk. Level 1 runs a tiny model written in the package; it
proves the chain, not quality.

## Setting up a machine

    uv sync                              # the package and its pinned libraries (uv.lock)
    uv run playwright install chromium   # the headless browser the desk's render tests run in (see SOURCES.md)
    uv run ghtr setup                    # enables the hooks (guard + tests before a commit, guard before a push)
                                         # and says what is still missing; an installed package has no hooks

## The one rehearsal command

    uv run ghtr rehearse                 # level 1: the package's own sample, on a machine of its own, twelve links

It copies the sample that ships inside the package (synthetic pictures, hand-written exports and records) into new
temporary roots, runs every link, prints one line per link and where its report is, and exits 0 only when all pass.
Without the browser it fails at "desk" and says how to install it. `ghtr rehearse --config FILE` runs on a given
machine's roots (level 2).

## Tests

    uv run pytest -q -n auto             # every test in parallel (about half a minute); no server data needed
