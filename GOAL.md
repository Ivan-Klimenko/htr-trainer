# The goal of the new project, and what "done" means

Approved by the owner on 2026-11-30 ("Yes, yes, yes" to the goal text, the clean room and the freeze, put to them as
three questions by the research session). This page is the only definition of "done" for the rebuild. It is changed
only on the owner's word, and each change is dated here.

## Why this page exists

Earlier attempts to put the project in order failed, including the migration of 2026-11-29. The goal had been stated
as an activity ("migrate", "put in order"), so partial steps were reported as progress while the project still ran
from the old scripts and new scripts were added to them. The owner's words, 2026-11-30: "we have production-grade
project for our task with the rewritten behavior, no links to the old scripts, no copies for the old scripts, we need
the new project and we need to remove all the old scripts, we don't need to recreate our bugs, we need the project
with clean code structure and behaviour."

## Goal

A new, separate project for Georgian handwriting recognition that does everything we do today: the owner's desk and
its records, the data catalogue, tests, training sets, experiment cards, training, reading and scoring. It is written
from our written requirements for the right behaviour. The old project becomes a read-only archive and is not needed
for anything.

## Done

The project is done when every point below is true. Each point is checked by a command, not by a report.

1. **A new, empty repository.** It contains only the package, its specs, its tests and its documentation. There is no
   scripts folder and no file taken from the old project. Sample data in the repository is synthetic (rendered by the
   new project's own renderer) or written by hand; no real archive picture is stored in it. The desk page is
   rewritten too, as the last step; it is not an exception.
2. **No link to the old project.** Nothing in it imports, calls or reads any file of the old project. A test scans
   for this and fails otherwise.
3. **Every behaviour is written down first**, as a requirement with a test. A behaviour of the old code is carried
   over only if the specs state it as right. Every known fault is either fixed with a test or listed as a decision
   of the owner.
4. **One command per action**, from syncing the owner's desk answers to publishing the desk. The desk lives on
   claude.ai, so exporting and publishing are done by the agent; the commands are "build the desk files and run every
   check" and "verify that the live desk equals what was built".
5. **A fresh copy works.** On a clean machine, installing the package and running one rehearsal command takes a small
   sample of data through the whole chain: ledger, catalogue, test, training set, experiment card, a short training,
   reading, scoring, desk. The rehearsal passes. It has two levels, and both must pass: one that runs anywhere in
   minutes with a tiny stand-in model, and one on the server with the real model for a few steps. It runs the queued
   job itself from its first line to its last, every step after training included.
6. **The tests run anywhere**, with no server data, and run before every change is accepted.
7. **One version on both machines**, installed from a numbered release and recorded in every receipt and score table.
8. **The old project is archived**, after the new desk has replaced the old one. Its scripts are removed, and it is
   used only to read history.
9. **Differences from old results are listed.** Wherever the new project gives a different number or file than the old
   one, the difference is on a list as an intended fix. Nothing is unexplained.

## How it is built

- **Clean room.** The new project lives in a new folder and a new repository. The old project may be read to
  understand it, and run beside the new one to compare outputs. It is never imported, called or copied from.
- **One thin working chain first, then widen.** A small version of the whole chain that passes the rehearsal comes
  before any part is made complete.
- **Freeze.** After the seeds and soups of 2026-11-30 finish: no new experiments, no new cards and no desk features
  until the rehearsal passes on the full chain. The desk as it is keeps working from the old project meanwhile.
- **Who does what.** The project agent writes. The research session reviews the code itself and runs the acceptance
  checks from a fresh copy. The owner approves the list of requirements and sees the rehearsal.
- **"Done" is a green check.** A point above counts as met only when its command passes when the research session
  runs it. Nobody reports a point as met on someone else's word.
- **Size.** About fifteen mechanisms. The research session's estimate on 2026-11-30 was one to two weeks.

## Machine roles (owner, 2026-11-30 late evening: "yes, let's give each machine a stated role")

The project runs on two machines, and each has a stated role. "Runs on both" never means "does everything on both".

- **The server is the reference for data and models.** The page pictures and the base model exist only there. Cuts, the
  catalogue built against real pages, real synthetic lines, training, reading and scoring are made there and nowhere
  else. On the Mac those commands refuse to run on real data and say why; they do not produce something slightly
  different.
- **The Mac is for the desk and for development.** Building, checking and publishing the desk, syncing the owner's
  saves into the ledger, the Drive backup, and writing and testing the code happen there. The Mac must pass the tests
  and the level-1 rehearsal with the stand-in model, and nothing more is asked of it.
- **Identical results are promised per role, not across machines.** A picture, a set or a model is reproducible on the
  machine whose role makes it, with the versions of what made it recorded. The packaged sample is the one thing both
  machines must reproduce alike.
- Points 5, 6 and 7 are read with these roles: the tests and the level-1 rehearsal run anywhere; the level-2 rehearsal
  and everything on real data run on the server; one numbered release is installed on both.

## What is carried over, and how

- **The data** (pictures, labels, the owner ledger, model runs) stays where it is. The new project reaches it through
  one configuration file that names the data root. Data is never copied into the repository.
- **The owner's decisions** (the decisions register and the ledger) are records. They are read into the specs as
  requirements, each with its source.
- **The written requirements of 2026-11-29** (the OpenSpec changes in the old project) are source material for the
  new specs. They are rewritten for the new project, not linked.
- **Lessons** (the research archive's LESSONS.md) supply the planted-fault tests: every fault found so far becomes a
  test that must fail when the fault returns.

## Scope and names

- **The bot** stays its own project. The new project hands it the model and the reading rule; changing what the bot
  runs needs the owner's word.
- **The Drive backup** is inside the new project, as one command.
- **Names.** While it is being built the new project lives in `~/Work/pet/georgian-htr-new`. When it is done, the old
  project folder becomes `~/Work/pet/georgian-htr-old` and the new one becomes `~/Work/pet/georgian-htr` (owner,
  2026-11-30: "only while building, then the old should become ~/Work/pet/georgian-htr-old and the new
  ~/Work/pet/georgian-htr").

## Change log

- 2026-11-30: first version, approved by the owner.
- 2026-11-30, later the same morning: four clarifications (synthetic sample data; desk build / verify commands; two-level
  rehearsal that runs the queued job end to end; archiving after the new desk), the desk page rewritten, bot outside and
  backup inside, and the folder names — owner: "1-3 yes, 4 - only while building, then the old should become
  ~/Work/pet/georgian-htr-old and the new ~/Work/pet/georgian-htr".
- 2026-11-30, late evening: the section "Machine roles" added, after the first server run showed two faults that
  existed only because the machines differ (a library's version label; the text-shaping engine that draws synthetic
  lines). Put to the owner as "should the goal page give each machine a stated role, with the server as the reference
  for data and models and the Mac for the desk and development?" — owner: "yes, let's give each machine a stated role".
  The nine points are unchanged in wording; points 5, 6 and 7 are read with the roles.
