## ADDED Requirements

### Requirement: Start receipt
In its first minute every training job SHALL write a receipt of what it actually loaded and SHALL stop before the model loads on any difference from its card's plan.

- **Source:** lessons R25 (four seeds trained on a regime nobody chose).
- **Mark:** **RIGHT** (written anew).
- **Test:** `test_receipt_stops_on_difference`.

#### Scenario: What the receipt holds
- **WHEN** a job starts
- **THEN** files, real and synthetic rows, shares, repeat histogram, picture kind, masks, synthetic draw identity, excluded and empty rows, label source, starting model hash, learning rate, steps, batch, augmentation, package version

#### Scenario: Known-bad: the right training set with the wrong starting model
- **WHEN** the job starts
- **THEN** it stops at "init"

### Requirement: One seed first
After a new or changed training-set builder, further seeds of a package SHALL wait for seed 1's receipt and its first evaluations.

- **Source:** lessons R25.
- **Mark:** **RIGHT**.
- **Test:** `test_further_seeds_wait`.

#### Scenario: Two seeds of a new package queued together
- **WHEN** the queue picks the second
- **THEN** it waits for the first seed's step-500 evaluation

### Requirement: Early band and stop-both
Each seed's evaluations at steps 250 and 500 SHALL be checked against a band from earlier seeds of the same family, and the job stopped outside it; when seeds of one package run together, a fault in any of them (receipt, band, crash) SHALL stop all of them.

- **Source:** owner 2026-11-29 (stop both, relayed); old specs "Early band", "Stop both".
- **Mark:** **RIGHT**.
- **Test:** `test_band_stops_run`, `test_pair_stops_both`.

#### Scenario: Known-bad: validation loss 0.55 at step 250
- **WHEN** the band guard reads the curve
- **THEN** the job is stopped and the reason written

### Requirement: Saved model and evaluation
A run SHALL keep its checkpoints at the card's steps and save the average the card names; validation loss every 250 steps and validation accuracy every 500 SHALL be logged; test lines are never used to pick a checkpoint.

- **Source:** the project's method (loss / accuracy cadence, test never picks); register `test_numbers_steer_choices`.
- **Mark:** **RIGHT**.
- **Test:** `test_checkpoint_choice_never_uses_test`.

#### Scenario: The rows the checkpoint is chosen on
- **WHEN** a card names its choice rule
- **THEN** the rule names real validation rows; a card choosing on synthetic validation is refused, and a synthetic validation curve is only logged

#### Scenario: A test set passed as validation
- **WHEN** the job starts
- **THEN** the receipt refuses it

### Requirement: The same model evaluated by any code gives the same numbers
Equivalence between two pieces of training or reading code SHALL be decided by deterministic checks (identical batches, parameters, receipts; the same saved model evaluated by both); a statistical comparison of runs is used only with its noise measured and its false-fail rate stated.

- **Source:** lessons R28.
- **Mark:** **FIXED** (old: noisy end-to-end comparisons used as pass / fail).
- **Test:** `test_same_model_same_eval`.

#### Scenario: A rehearsal comparison of two runs
- **WHEN** it is used as a proof
- **THEN** its rule states the measured noise and false-fail rate, or it is not accepted

### Requirement: The environment is recorded and compared
The receipt SHALL record the pinned library versions, the base model's identity (path and hash) and the processor's settings, and SHALL stop the job when any of them differs from the card.

- **Source:** old spec "Pinned environment recorded"; research session review 2026-11-30.
- **Mark:** **FIXED** (old: not recorded).
- **Test:** `test_environment_in_receipt`.

#### Scenario: Known-bad: a library upgraded between the card and the run
- **WHEN** the job starts
- **THEN** it stops at "environment"

### Requirement: Every model provides one interface
Every model SHALL provide its processor with named settings, its loss with its rule for doubtful characters, save and load with a hash, and read; the card SHALL name the model, and the receipt, the sheet, the guards and the reads SHALL use only this interface.

- **Source:** research session review 2026-11-30 (level 1 runs a tiny model, level 2 the real one); added after approval.
- **Mark:** **FIXED** (old: model code spread over scripts).
- **Test:** `test_model_interface`.

#### Scenario: Doubt per model
- **WHEN** a target has masked (⁇) characters
- **THEN** the tiny CTC model drops them from its target and the real model masks them in the token loss; the card names which

#### Scenario: Determinism is stated per level
- **WHEN** runs are compared
- **THEN** the tiny model on one CPU thread gives the same curve and parameter hash for the same seed; the real model on a GPU is judged by deterministic checks of its inputs and by the same saved model evaluated twice, never by curves

