## ADDED Requirements

### Requirement: Drive backup as one command
`ghtr backup` SHALL upload dated archives (ledger, catalogue, registries, chosen models) from the Mac to the owner's private Drive folder, SHALL never delete from Drive, and every status SHALL show the backup's age.

- **Source:** GOAL.md [S16]; register `drive_backup`, `drive_archives_and_removal_folder` [S17]; lessons R17.
- **Mark:** **FIXED** (old: run by hand, two days missed).
- **Test:** `test_backup_plan_never_deletes`.

#### Scenario: Stale items
- **WHEN** an archive is stale
- **THEN** it moves to the folder for removing, which the owner empties

#### Scenario: A stale archive on Drive
- **WHEN** the backup runs
- **THEN** it is moved to the removing folder, never deleted

### Requirement: Nothing is removed without a list and the owner's yes
A removal SHALL follow: a list with sizes and losses, the owner's yes, a record of every path, a recheck of each item, a rename into a folder for deletion (never a direct delete), and a verification; data moves SHALL wait for running jobs.

- **Source:** register `removals_on_the_owners_word` (Q11); old spec "List, yes, record, remove, verify"; the 2026-11-30 move of 453 old scripts.
- **Mark:** **RIGHT**.
- **Test:** `test_removal_protocol`.

#### Scenario: An item changed after the list
- **WHEN** the recheck runs
- **THEN** it is skipped and named

### Requirement: Retired mechanisms stay retired
Every mechanism the owner retired SHALL have a record with the owner's words and a check that fails if it comes back: a test in the suite, or a check in the desk build or the training-set check.

- **Source:** the retired-mechanisms list of 2026-11-29 (owner "let's do it, we should do it long ago"); lessons R18.
- **Mark:** **RIGHT**.
- **Test:** `test_retired_mechanisms_checked`.

#### Scenario: Known-bad: a training set reaching a letter-made synthetic shard
- **WHEN** the retired check runs
- **THEN** it fails

### Requirement: Every known fault is a test
Every fault in the lessons file SHALL be either a planted-fault test that fails when the fault returns, or listed as an owner decision. The suite SHALL run before every commit.

- **Source:** GOAL.md points 3 and 6; lessons (the research session's file).
- **Mark:** **FIXED**.
- **Test:** `test_every_lesson_mapped` (a table of lesson ids to test names, checked for completeness).

#### Scenario: A new lesson row without a test
- **WHEN** the suite runs
- **THEN** the mapping test fails and names the row

### Requirement: What may leave the machines
The private Drive SHALL hold only what the owner listed (records, models, label data, the archives approved 2026-11-26); nothing SHALL be public; third-party sets and the bot's photos stay off Drive; personal details never go into outside requests.

- **Source:** register `drive_backup`, `drive_archives_and_removal_folder` (owner 2026-11-26), `research_data_policy`; owner 2026-11-17 / 11-26.
- **Mark:** **RIGHT**, except the line pictures: **UNDECIDED Q18** (two records disagree).
- **Test:** `test_backup_plan_lists_only_allowed`.

#### Scenario: Known-bad: a backup plan listing a third-party dataset
- **WHEN** the plan is checked
- **THEN** it fails and names the folder

#### Scenario: Line pictures cut from library pages
- **WHEN** a backup plan lists them
- **THEN** it follows Q18: until answered, the 26 Nov decision stands (dated archives on the private Drive only, never public)
