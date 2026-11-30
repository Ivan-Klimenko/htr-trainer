## ADDED Requirements

### Requirement: Every owner save is kept once, in order
`ghtr ledger sync EXPORT` SHALL append every save in a desk export (answer, cut fix, tag, flag, note, message, tap), including every overwritten save from the desk's write logs, to the owner ledger exactly once, with its time and source; records already in the ledger SHALL never change or be dropped.

- **Source:** lessons B3, R22 ("every owner write first goes …" [S19]); register `desk_is_a_projection`.
- **Mark:** **RIGHT** (written anew).
- **Test:** `test_sync_keeps_every_save_once`.

#### Scenario: Two saves on one line between two syncs
- **WHEN** the ledger is synced
- **THEN** both are records, in time order, and the later one is the line's current save

#### Scenario: The same export synced twice
- **WHEN** it is synced again
- **THEN** no record is added

### Requirement: The ledger is a hash chain, anchored in git
Each record SHALL carry the hash of the record before it; `ghtr ledger check` SHALL fail on any edited, removed or reordered record, and on a head that differs from the one recorded in the repository of records.

- **Source:** lessons section 3 (6 tamperings caught).
- **Mark:** **RIGHT**.
- **Test:** `test_chain_catches_tampering`.

#### Scenario: Known-bad: one record's text edited by hand
- **WHEN** any command reads the ledger
- **THEN** the chain check fails and the command stops

### Requirement: Builds start from a fresh desk
A build that uses owner work (catalogue, test version, training set, desk) SHALL start from a desk stamp (the desk's newest save time per collection) that the ledger fully holds, made at most 60 minutes before the build; it SHALL record the stamp and the ledger head.

- **Source:** lessons B6; register `late_answers_next_build` (owner 2026-11-30, Q11).
- **Mark:** **RIGHT**.
- **Test:** `test_stale_desk_refused`.

#### Scenario: Known-bad: a save made after the stamp
- **WHEN** a build checks freshness
- **THEN** it fails until the ledger is synced and stamped again

### Requirement: Saves after a build go to the next build
A save made after a build's stamp SHALL never change that build; the next build's record SHALL list how many saves it adds since the previous one.

- **Source:** register `late_answers_next_build` (owner 2026-11-30, Q11).
- **Mark:** **RIGHT**.
- **Test:** `test_late_saves_listed_in_next_build`.

#### Scenario: A save arrives while a training set trains
- **WHEN** the next training set is built
- **THEN** it contains the save, and its plan lists it under "saved after the previous cut-off"
