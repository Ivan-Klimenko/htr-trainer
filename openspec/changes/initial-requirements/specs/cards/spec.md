## ADDED Requirements

### Requirement: A card before every run, approved by the owner
A training or reading job SHALL run only under an experiment card the owner approved; the approval SHALL be a record with the owner's words, and a message from another session is never an approval of its own.

- **Source:** register `choice_rule`, `night_run_on_new_package`; lessons A6, R26.
- **Mark:** **RIGHT**.
- **Test:** `test_job_needs_approved_card`.

#### Scenario: What a card holds
- **WHEN** a card is written
- **THEN** it has: purpose and what each outcome leads to; data (sources, counts, weights, shares, exclusions); recipe; what differs from the reference package, one line per difference; duration and stop conditions; bars and predictions written before the run; cost

#### Scenario: What the owner approved
- **WHEN** a card is approved
- **THEN** the approval holds the card's sha256 and its sample sheet's, made before it; preflight refuses a missing sheet, a sheet or card changed since, a training set built from another version of the card, and a test version that is not current unless the card says why

#### Scenario: Known-bad: a computed difference the card does not list
- **WHEN** a card names a reference card
- **THEN** every value that differs and every row change of its training set (added, removed by reason, changed) must be in its differences, or preflight refuses and names it

#### Scenario: Known-bad: a training job with no approval record
- **WHEN** it is queued
- **THEN** preflight refuses it

### Requirement: Sheets show the model's actual input
Each card SHALL carry a sample sheet (30 training rows drawn in proportion to the pool, the extra-weight rows, 30 test lines) made from the trainer's and the reader's own input, at true size, with the exact prompt and the exact loss target (masked characters greyed).

- **Source:** owner 2026-11-29 ("please generate a picture with …" [S1]); lessons R27.
- **Mark:** **RIGHT**.
- **Test:** `test_sheet_from_model_input`.

#### Scenario: Known-bad: a sheet picture drawn before the processor's resize
- **WHEN** the sheet is made
- **THEN** it is refused as the card's sheet

### Requirement: Proof after the run
After a run, a proof page SHALL show every card field as planned and as run (receipt, guards, curves, read-out), naming every difference.

- **Source:** old spec "Proof sheet after the run"; lessons R25.
- **Mark:** **RIGHT**.
- **Test:** `test_proof_names_differences`.

#### Scenario: A run whose receipt differs from its card
- **WHEN** the proof is written
- **THEN** the difference is named field by field

### Requirement: Bars are written before, and a broken bar goes to the owner
A card's bars and predictions SHALL be fixed before the run; a bar found wrong after the result SHALL go to the owner, never be changed by the agents.

- **Source:** lessons A6; register `test_numbers_steer_choices`.
- **Mark:** **RIGHT**.
- **Test:** `test_card_frozen_at_approval`.

#### Scenario: A bar edited after the run started
- **WHEN** the proof is written
- **THEN** the edit is shown as a change after approval

### Requirement: Every value the run uses is on the card
Every value the trainer or the training-set builder uses SHALL be a named field of the card with its source; a value that is not on the card SHALL stop the job.

- **Source:** research session review 2026-11-30; lessons R26 (choices bundled inside an ingredient, never listed).
- **Mark:** **FIXED** (old: many values were defaults inside programs).
- **Test:** `test_unlisted_value_stops_job`.

#### Scenario: Known-bad: an averaging step wired into the trainer, not on the card
- **WHEN** the job starts
- **THEN** it stops and names the value
