# How the project changes (from the baseline on)

Decided by the owner on 2026-11-30 (DECISIONS.md: "1 yes, 2 yes, 3 yes"). OpenSpec holds the requirements; this page
says how they change. It takes effect after the build: setting up and running OpenSpec (its configuration, archiving
the baseline) is the owner's own activity then (owner 2026-11-30: "I want to finish our project building and then I
will configure the openspec properly, it will be a separate activity").

## 1. Closing the baseline
When the widening's closing test passes (every requirement has a passing test), the change `initial-requirements` is
archived, so `openspec/specs/` holds the standing truth, tied to release 0.1.0. Before archiving, the owner gets a
one-page summary in plain words of everything that changed since their approval (commit 3b8f4c0): requirements added
and changed, and the named values nobody decided (approval.md's list, made readable). They read it first. tasks.md is
brought to the present.

## 2. Every change of behaviour is its own small change
1. A short proposal in plain words: why, what changes, and questions for the owner, each with a recommendation.
2. Delta requirements only (added / modified / removed), each with its scenarios and its source.
3. Tests first, with a planted fault per rule.
4. The code; the full suite and the rehearsal pass.
5. Archive the change; a new version number. The release note is the list of changes archived.

## 3. Two classes of change
- **Rule change:** it touches what the owner decided or sees: scores and how they are computed, test composition,
  what trains, labels, desk behaviour, any number or named value. It needs the owner's words, recorded with the change,
  before any code.
- **Technical change:** behaviour stays the same. It goes ahead and is listed in the release note.
- When in doubt, it is a rule change.

## 4. What is not an OpenSpec change
- An experiment card: its data and values go under the owner's card approval. Only a new mechanism a card needs is a
  change.
- A fault where the right behaviour is already specified: a test that fails, then the fix.

## 5. Independent review
Every rule change gets a review by a reader who did not write it, given the tests and the code (not the author's
conclusion), run from a fresh clone of the public repository. Its findings, and what was done about each, go into the
change before it is archived. The owner asks the research session for an audit when they want one; it does not review
by default after the handover.

## 6. Checks that stay on
- Every requirement has a passing test, and every test names a requirement (by the first line of its docstring).
- A named value without a source fails.
- The public-repository guard (guards/public_repo.py) runs before every commit and every push.
