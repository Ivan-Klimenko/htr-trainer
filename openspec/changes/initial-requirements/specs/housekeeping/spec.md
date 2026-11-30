## ADDED Requirements

### Requirement: Drive backup as one command
`ghtr backup` SHALL upload, from the Mac, dated archives of the ledger, the catalogue, the registries and the chosen models to the owner's private Drive folder. It SHALL never delete from Drive: stale items move to the folder for removing, which the owner empties. Every status SHALL show the age of the last backup.
Source: GOAL.md "The Drive backup is inside the new project, as one command"; register `drive_backup`, `drive_archives_and_removal_folder` (owner 2026-11-26 "stale data from the drive should be removed (moved to folder for removing)"); lessons R17. Mark: **FIXED** (old: run by hand, two days missed). Test: `test_backup_plan_never_deletes`.

#### Scenario: A stale archive on Drive
- **WHEN** the backup runs
- **THEN** it is moved to the removing folder, never deleted

### Requirement: Nothing is removed without a list and the owner's yes
A removal (files, data, desk assets, server folders) SHALL follow these steps:
1. a list with sizes and what would be lost;
2. the owner's yes;
3. a record of every path;
4. a recheck of each item (unchanged since the list, used by no running or queued job);
5. the removal as a rename into a folder for deletion (never a direct delete);
6. a verification.
Moves of data SHALL wait for running jobs that may use it.
Source: register `removals_on_the_owners_word` (Q11); old spec "List, yes, record, remove, verify"; the 2026-11-30 move of 453 old scripts. Mark: **RIGHT**. Test: `test_removal_protocol`.

#### Scenario: An item changed after the list
- **WHEN** the recheck runs
- **THEN** it is skipped and named

### Requirement: Retired mechanisms stay retired
Every mechanism the owner retired SHALL have a record with the owner's words and a check that fails if it comes back: a test in the suite, or a check in the desk build or the training-set check.
Source: the retired-mechanisms list of 2026-11-29 (owner "let's do it, we should do it long ago"); lessons R18. Mark: **RIGHT**. Test: `test_retired_mechanisms_checked`.

#### Scenario: Known-bad: a training set reaching a letter-made synthetic shard
- **WHEN** the retired check runs
- **THEN** it fails

### Requirement: Every known fault is a test
Every fault in the lessons file SHALL be either a planted-fault test that fails when the fault returns, or listed as an owner decision. The suite SHALL run before every commit.
Source: GOAL.md points 3 and 6; lessons (the research session's file). Mark: **FIXED**. Test: `test_every_lesson_mapped` (a table of lesson ids to test names, checked for completeness).

#### Scenario: A new lesson row without a test
- **WHEN** the suite runs
- **THEN** the mapping test fails and names the row
