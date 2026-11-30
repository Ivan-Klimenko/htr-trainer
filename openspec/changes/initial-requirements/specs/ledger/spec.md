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

### Requirement: Save times are full moments, ordered in UTC
A save's time SHALL be a full date and time with seconds and a zone; an offset SHALL be converted to UTC for ordering and the time as given SHALL be kept beside it; any other time SHALL refuse the export.

- **Source:** research session review 2026-11-30 (text order of mixed offsets is wrong order); added after approval.
- **Mark:** **FIXED** (old: times compared as text).
- **Test:** `test_offset_times_are_ordered_in_utc`, `test_known_bad_incomplete_times_are_refused`.

#### Scenario: Known-bad: a +03:00 time that sorts wrongly as text
- **WHEN** it is synced with a Z time that is later in fact
- **THEN** it comes first

### Requirement: One sync at a time
A sync SHALL hold a lock on the ledger; a second sync that finds it SHALL be refused with a clear line and SHALL write nothing.

- **Source:** research session review 2026-11-30 (the Mac's check-in and a hand run at once); added after approval.
- **Mark:** **FIXED** (old: no lock).
- **Test:** `test_known_bad_second_sync_finds_the_lock`.

#### Scenario: Known-bad: a sync while another holds the lock
- **WHEN** it starts
- **THEN** it stops with "ledger is locked" and no segment is written

### Requirement: The existing owner ledger is imported once, completely
`ghtr ledger import` SHALL read the old owner ledger and its desk exports as data (through the data root), build the new chain, and prove completeness: every old record once (counts by kind and key, both ways), times and texts byte-identical; what cannot be imported SHALL be listed for the owner.

- **Source:** research session review 2026-11-30 (2,058 records); added after approval.
- **Mark:** **FIXED** (old: none).
- **Test:** `test_import_is_complete`.

#### Scenario: The old format
- **WHEN** the import is specified
- **THEN** the old record format is described in this spec from the data, never from old code

#### Scenario: Old keys
- **WHEN** an old record is imported
- **THEN** its key is translated by routing's table of old key families, and the old key is kept in the record

#### Scenario: Owner state that is not a save
- **WHEN** the ledger is imported
- **THEN** the existing teacher draw and the first split are imported as their records files, each shown to the owner to confirm

#### Scenario: Known-bad: one old record missing from the new chain
- **WHEN** the completeness proof runs
- **THEN** it fails and names the record
