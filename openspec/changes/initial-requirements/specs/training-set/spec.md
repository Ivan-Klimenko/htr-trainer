## ADDED Requirements

### Requirement: The plan is what the trainer reads
`ghtr trainset build` SHALL write a training set with a plan: real rows by source and weight, synthetic rows and shares, exclusions by reason with counts, document-tag exclusions, desk stamp and ledger head, language-function version. The rows the trainer reads SHALL equal the plan, counted by the trainer's own loader.
Source: lessons R24 (each real line read three times through linked files; 81,423 read against 54,282 planned). Mark: **FIXED**. Test: `test_trainer_reads_the_plan`.

#### Scenario: Known-bad: a folder holding a file and two links to it
- **WHEN** the training-set check runs
- **THEN** it fails at the row count

### Requirement: Split by document; test lines never train
A training set SHALL contain no line of a document that has a test, test-candidate, development or teacher-test line, and no near-duplicate of such a page.
Source: register `split_by_document` (Q11), `one_role_per_line`; lessons B5. Mark: **RIGHT**. Test: `test_no_test_document_trains`.

#### Scenario: Known-bad: a page of a test document stored under another name
- **WHEN** the check runs
- **THEN** it fails and names both names

### Requirement: Never rebuilt in place
A training set SHALL never be rebuilt in its own folder; a rebuild gets a new name, and the old one is kept until removed by the removal protocol.
Source: the project's rule (data folders never rewritten). Mark: **RIGHT**. Test: `test_no_rebuild_in_place`.

#### Scenario: Building into an existing folder
- **WHEN** the builder starts
- **THEN** it refuses

### Requirement: The owner's exact work is in the build
Every build SHALL check a set of canary lines (the owner's own texts and cuts) and fail if any is not in the training set with exactly the owner's text and picture.
Source: lessons B4 (canaries). Mark: **RIGHT**. Test: `test_canaries_present`.

#### Scenario: Known-bad: a build that used an older text for a canary line
- **WHEN** the check runs
- **THEN** it fails and names the line

### Requirement: What changed against the reference
Every training set SHALL list, against the training set its card names as reference, the rows added, removed and changed, with reasons.
Source: lessons R21 (lines lost by a rule nobody decided), R26. Mark: **FIXED**. Test: `test_diff_against_reference`.

#### Scenario: A language rule removes 54 lines
- **WHEN** the plan is written
- **THEN** the 54 are listed with the rule

### Requirement: The old never-train list
The never-train list of documents kept from the retired old ruler SHALL be applied as Q7 decides, and its count SHALL be printed in every plan.
Source: retired `old_ruler` (open note: whether its exclude list still binds). Mark: **UNDECIDED Q7** (recommended: keep it as a listed exclusion with its reason until released). Test: `test_never_train_list_rule`.

#### Scenario: A document on the list
- **WHEN** a training set is built
- **THEN** it follows the decided rule, and the plan shows the count under its reason
