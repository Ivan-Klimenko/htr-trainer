## ADDED Requirements

### Requirement: One rehearsal command, two levels
`ghtr rehearse` SHALL take a small sample through the whole chain: ledger, catalogue, test, training set, experiment card, a short training, reading, scoring, desk. It SHALL print one line per link (PASS or FAIL) and pass only when every link passes. Level 1 runs anywhere in minutes with a tiny stand-in model; level 2 (`--gpu`) runs on the server with the real base model for a few steps on a small real sample.
Source: GOAL.md point 5. Mark: **FIXED** (old: no such command). Test: `test_rehearse_level1` (in the test suite), `ghtr rehearse --gpu` (run by the research session).

#### Scenario: A link fails
- **WHEN** any link's output differs from what its spec requires
- **THEN** the rehearsal stops at that link and names it

### Requirement: The rehearsal runs the queued job itself
The rehearsal SHALL submit the real job file through the queue and run it from its first line to its last, every step after training included (reads, scoring, records).
Source: GOAL.md point 5; lessons R30 / R30a (a released job stopped after training because no test had run its read step). Mark: **FIXED**. Test: `test_rehearsal_runs_job_end_to_end`.

#### Scenario: Known-bad: a planted fault in a step after training
- **WHEN** the rehearsal runs a job whose read step exits early
- **THEN** the rehearsal fails at "reading"

### Requirement: Sample data is synthetic or hand-written
The rehearsal sample SHALL be rendered by the package's own renderer or written by hand (ledger, desk export); no real archive picture SHALL be stored in the repository.
Source: GOAL.md point 1 (owner 2026-11-30 "1-3 yes"). Mark: **FIXED**. Test: `test_fixtures_are_synthetic`.

#### Scenario: Known-bad: an archive crop added as a fixture
- **WHEN** the tree test runs
- **THEN** `test_fixtures_are_synthetic` fails: every picture under the fixtures needs a render record beside it (renderer version, font, text, seed) that re-renders it byte-identically
