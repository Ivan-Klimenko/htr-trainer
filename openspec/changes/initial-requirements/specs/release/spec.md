## ADDED Requirements

### Requirement: One numbered release on both machines
The package SHALL be installed on the Mac and on the server only from a numbered release (a git tag and the wheel built from it); `ghtr version` SHALL print the same number on both, and a job SHALL refuse to start when the installed version is not the one its card names.

- **Source:** GOAL.md point 7; lessons R29 (releases were copied folders that differed between machines).
- **Mark:** **FIXED**.
- **Test:** `test_version_matches_tag`, `test_job_refuses_other_version`.

#### Scenario: Known-bad: a file edited on the server after install
- **WHEN** `ghtr version --check` runs
- **THEN** it reports the installed files as different from the release

### Requirement: Every record names the version
Every receipt, read file, score table, test build record and desk build record SHALL carry the package version that made it.

- **Source:** GOAL.md point 7.
- **Mark:** **FIXED** (old: a side file beside some runs).
- **Test:** `test_records_carry_version`.

#### Scenario: Known-bad: a score table without a version
- **WHEN** it is written
- **THEN** the writer refuses

### Requirement: No uncommitted code runs
A job SHALL refuse to start from a working tree with uncommitted changes or from an installed copy that differs from its release.

- **Source:** old spec "Clean tree, recorded commit"; lessons R29.
- **Mark:** **FIXED** (old: not checked).
- **Test:** `test_dirty_tree_refused`.

#### Scenario: Known-bad: a run started after a local edit
- **WHEN** the job starts
- **THEN** it stops before reading data

### Requirement: The repository is public, so what may enter it is checked
A guard SHALL fail a commit or a push on a tracked picture, font, model or archive outside an allowed list, a file above the size limit, an e-mail address, a home or server path, a host name or address, an old-project document number, or Georgian text not in the allowed set.

- **Source:** the owner's repository (2026-11-30, public); research session review 2026-11-30; added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_repo_is_clean`, `test_known_bad_text`.

#### Scenario: Known-bad: an owner-typed line pasted into a test
- **WHEN** the guard runs before a commit or a push
- **THEN** it fails and names the line; real data, exports, score tables with real lines and the difference list stay in the records and output roots, outside the repository

### Requirement: Nothing is taken from the old project
The repository SHALL hold no scripts folder, no file whose bytes match a file of the old project (unless listed in SOURCES.md with its official source), and no near-copy of the old project's code, exact or with its names changed.

- **Source:** GOAL.md points 1 and 2 (owner 2026-11-30, the clean room); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_no_file_taken_from_the_old_project`, `test_no_file_is_a_near_copy_of_old_code`.

#### Scenario: Known-bad: an old function pasted with its names changed
- **WHEN** the near-copy check runs
- **THEN** it fails and names the windows

### Requirement: No link to the old project
Nothing in the repository SHALL import, call or read a file of the old project; its name SHALL appear only in GOAL.md and DECISIONS.md.

- **Source:** GOAL.md point 2 (owner 2026-11-30); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_repository_has_no_link_to_the_old_project`.

#### Scenario: Known-bad: a planted old path
- **WHEN** the scan runs
- **THEN** it fails and names the file

### Requirement: Every requirement has a passing test
Every test SHALL name one requirement in the first line of its docstring, every requirement SHALL have at least one test (a later step's requirement listed with its step until its test arrives), and no test SHALL write outside its own temporary folder.

- **Source:** task 2.3 of the approved change; GOAL.md point 6; research session review 2026-11-30 (stray writes); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_every_requirement_has_a_test`, `test_every_test_names_a_requirement`.

#### Scenario: Known-bad: a test that leaves a file in the repository
- **WHEN** the session ends
- **THEN** the run fails and names the path

