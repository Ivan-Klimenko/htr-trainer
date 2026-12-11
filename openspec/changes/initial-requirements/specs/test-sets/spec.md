## ADDED Requirements

### Requirement: Built from the catalogue, never from the desk
`ghtr testset build` SHALL build a new test version from the catalogue. Each line takes the owner's latest text on its current cut and its current picture. Each test picture SHALL be the picture the owner's text was checked on.

- **Source:** register `test_from_source_of_truth` (owner 2026-11-29 "not from the desk but from source of truth").
- **Mark:** **RIGHT**.
- **Test:** `test_test_text_and_picture_from_catalogue`.

#### Scenario: Known-bad: a line whose stored picture is turned, while the owner checked the upright one
- **WHEN** the test is built
- **THEN** the picture check fails for that line

### Requirement: Sets inside a version
A version SHALL hold the headline (modern-style Georgian lines, with the fixed 10-line teacher draw), the old-style set (kept apart, not scored, never sent for a check) and the foreign set (kept apart, scored apart).

- **Source:** owner 2026-11-30 "Also could we make the …" [S27], "Let's keep 10 teachers rows in our test"; retired `old_style_in_headline`, `foreign_lines_in_georgian_test`.
- **Mark:** **RIGHT**.
- **Test:** `test_version_sets`.

#### Scenario: Known-bad: an old-style line with text saved on an earlier cut
- **WHEN** the test is built
- **THEN** it is in the old-style set with the text and the picture of the cut it was typed on, and nothing asks the owner to check it

#### Scenario: The tag decides, never the letters alone
- **WHEN** a version is built
- **THEN** a digit-only line of a Georgian document is in the headline; a line of only Cyrillic or Latin letters, or mixing Georgian with a foreign phrase (marked mixed, as one unit), is foreign; every line of a document tagged as another script by a decision is foreign

### Requirement: The fixed teacher draw is a records file
The headline's ten teacher lines SHALL be a records file naming them and the decision that fixed them; a vanished draw line SHALL be listed, never replaced.

- **Source:** owner 2026-11-30 "Let's keep 10 teachers rows in our test"; research review; added after approval.
- **Mark:** **FIXED** (old: the draw lived in a program).
- **Test:** `test_known_bad_draw_file_disagrees_with_its_decision`, `test_known_bad_draw_line_that_no_longer_exists`.

#### Scenario: Making a draw
- **WHEN** no draw exists and one is made by a decision
- **THEN** it is drawn among the teacher-test lines in test at that moment, all of them if fewer than ten, and the decision says so; a later version never re-draws

#### Scenario: Known-bad: teacher lines and no draw
- **WHEN** a version is built
- **THEN** it refuses until a draw is made by a decision (at import, the existing draw is imported as that file)

### Requirement: No line leaves a test silently
A build SHALL list every candidate line left out, with its reason. It SHALL refuse while any line has no reason, and refuse when the headline shrinks against the previous version without a visible reason for every dropped line. A held-out line SHALL say so on its desk card.

- **Source:** owner 2026-11-29 "we silently remove the data …" [S3]; lessons R23.
- **Mark:** **RIGHT**.
- **Test:** `test_every_left_out_line_has_reason`.

#### Scenario: Known-bad: a line with no state
- **WHEN** the test is built
- **THEN** the build refuses and names it

### Requirement: Frozen versions; the newest is current
A registered version SHALL never be rewritten; a change is a new version, made before a real read-out when the owner has newer saves; the newest version SHALL be the current, official test from registration, every earlier one "previous".

- **Source:** register `fixed_test_versions` (owner 2026-11-30, Q11), `growth_freeze_before_scoring` [S28], `newest_test_is_current` [S29].
- **Mark:** **RIGHT**.
- **Test:** `test_versions_frozen`, `test_newest_is_current`.

#### Scenario: The stored status
- **WHEN** the registry is read
- **THEN** each version's stored status is a convenience: the newest is current by rule, and the check refuses any stored status that disagrees

#### Scenario: Known-bad: a crash between the version folder and the registry
- **WHEN** `ghtr testset check` runs
- **THEN** it names the unregistered folder with the one command that completes it (`ghtr testset complete <name>`, which first proves the folder matches its own record) or says to remove it by the removal protocol

#### Scenario: Known-bad: a registry where an older version is current
- **WHEN** the registry check runs
- **THEN** it fails

#### Scenario: Known-bad: a registered file edited
- **WHEN** any job's preflight runs
- **THEN** it fails on the hash

### Requirement: Owner changes enter only through the ledger
A correction or exclusion SHALL enter a new version only as a ledger record; a decision said only in chat SHALL first be written as a record.

- **Source:** old spec "Owner changes are rows".
- **Mark:** **RIGHT**.
- **Test:** `test_exclusion_needs_record`.

#### Scenario: An exclusion said only in chat
- **WHEN** the test is built
- **THEN** it is not applied until it is a record

### Requirement: The teacher block outside the draw
The teacher's test lines outside the 10-line draw SHALL not appear in read-outs; they SHALL be listed in the test record and used only as the soups' veto set.

- **Source:** owner 2026-11-30 "Let's keep 10 teachers rows in our test".
- **Mark:** **FIXED** (old: no written rule); owner 2026-11-30, Q8.
- **Test:** `test_teacher_block_rule`.

#### Scenario: A read-out on a version
- **WHEN** it is written
- **THEN** the teacher block follows the decided rule

### Requirement: The sealed page test
The sealed page test SHALL never be read, scored or opened except on the owner's word; every opening SHALL be a logged record, and every status SHALL show its last opening.

- **Source:** the project's standing rule ("the lockbox is opened only at gates"); owner 2026-11-30, Q11.
- **Mark:** **RIGHT** (enforcement **FIXED**: old: a rule only).
- **Test:** `test_sealed_test_needs_opening_record`.

#### Scenario: Known-bad: a job whose inputs reach the sealed test without an opening record
- **WHEN** preflight runs
- **THEN** it fails

### Requirement: Validation and development sets
The validation set (fixed lines from documents that never train) SHALL be the only set used to choose checkpoints and set bands; the development set SHALL never train and never serve as the test; both SHALL be named catalogue roles with their documents listed.

- **Source:** the project's method (checkpoints by validation, never by test); `split_by_document`; owner 2026-11-30, Q10, Q11.
- **Mark:** **FIXED** (old: only in job arguments).
- **Test:** `test_development_and_validation_never_train`.

#### Scenario: Known-bad: a development line in a training set
- **WHEN** the training-set check runs
- **THEN** it fails

#### Scenario: The owner reads development lines for soups
- **WHEN** they are saved
- **THEN** they become the soup selection set (owner 2026-11-30, Q10)
