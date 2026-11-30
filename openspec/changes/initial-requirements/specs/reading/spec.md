## ADDED Requirements

### Requirement: Read the way the model trained
The reader SHALL give each model its pictures as its training did (same picture kind, same letter size, same loading code); a model's own view SHALL come from what it trained on, never from a list of names.

- **Source:** lessons R27 (taller pictures squeezed to 160 px at reading: letters at 0.82 of training size), 2026-11-29 own-view fault (a list of names missed a new package).
- **Mark:** **FIXED**.
- **Test:** `test_reader_uses_training_loader`, `test_own_view_from_training`.

#### Scenario: Reading in batches
- **WHEN** a real model reads a test version
- **THEN** it reads in batches of a size its card names, with the same readings as one picture at a time (a later-link test)

#### Scenario: An averaged model
- **WHEN** its own view is asked
- **THEN** it comes from its members: any V2-trained member means V2

#### Scenario: Known-bad: a V2-trained model read at 160 px
- **WHEN** a read is made
- **THEN** it is refused

#### Scenario: Known-bad: a model trained on V2 that is on no list
- **WHEN** its own view is asked
- **THEN** the answer is V2

### Requirement: No 160 px bridge reads
The new project SHALL not read taller-trained models squeezed to 160 px; old numbers made that way go to the differences list.

- **Source:** owner 2026-11-29 "we should not transfer all …" [S20] (relayed).
- **Mark:** **FIXED** (old: taller-trained models were also read squeezed to 160 px for old tables); owner 2026-11-30, Q12.
- **Test:** `test_no_fixed_160_mode`.

#### Scenario: A request for a 160 px read
- **WHEN** it is made
- **THEN** the reader has no such option

### Requirement: Reads say how they were made
Every read file SHALL record the model, its own view, the picture kind, the read size, the test version and the package version; scoring SHALL refuse a read file without them.

- **Source:** old spec "Reads say how they were made"; retired `masked_neighbours` (a read on masked pictures went unseen).
- **Mark:** **RIGHT**.
- **Test:** `test_read_record_required`.

#### Scenario: Known-bad: a read file without its view
- **WHEN** it is scored
- **THEN** scoring refuses it

### Requirement: No picture kind by default
A read SHALL be told the picture kind or take it from the model's training; there SHALL be no default, and masked neighbour pictures do not exist in the new project.

- **Source:** lessons R15 (third time a read used a retired picture kind by default); retired `masked_neighbours` (owner 2026-11-30, Q6).
- **Mark:** **FIXED**.
- **Test:** `test_no_picture_kind_default`.

#### Scenario: A model whose training set states no picture kind
- **WHEN** it is read
- **THEN** the reader stops and says so

### Requirement: The reading rule handed to the bot
The package SHALL export the reading rule (model, picture kind, letter size, prompt) as a file for the bot's own project; what the bot runs changes only on the owner's word.

- **Source:** GOAL.md "The bot stays its own project"; register `bot_changes_need_owner` (owner 2026-11-30, Q11).
- **Mark:** **RIGHT**.
- **Test:** `test_bot_rule_export`.

#### Scenario: A new best model
- **WHEN** the rule is exported
- **THEN** the export names it, and the bot keeps its current model until the owner says otherwise
