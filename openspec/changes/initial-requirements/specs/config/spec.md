## ADDED Requirements

### Requirement: One configuration file names every root
The package SHALL read its data, output, model and records roots from one configuration file per machine, kept outside the repository, and SHALL hold no machine path in its code.

- **Source:** GOAL.md "What is carried over" ("one configuration file that names …" [S4]); owner 2026-11-30 "yes, new project may have …" [S5].
- **Mark:** **FIXED** (old: paths written into each program and job).
- **Test:** `test_config_is_the_only_path_source`.

#### Scenario: Known-bad: a path to a machine folder written in the code
- **WHEN** the repository is scanned
- **THEN** the test fails and names the file

#### Scenario: No configuration file
- **WHEN** any command that touches data runs without one
- **THEN** it stops and says which file it looked for, before reading anything

### Requirement: The data root is read-only
The package SHALL never write, move or delete anything under the data root; every file it makes SHALL go under the output root (in a folder named by the command and its run) or under the records root.

- **Source:** owner 2026-11-30 (data stays in the old data root, read-only, relayed by the research session); register `removals_on_the_owners_word`.
- **Mark:** **FIXED** (old: builders wrote beside the data they read).
- **Test:** `test_no_write_under_data_root`.

#### Scenario: Known-bad: a builder writing its output next to its input under the data root
- **WHEN** the command runs on the sample data with the data root made read-only
- **THEN** it succeeds and every new file is under the output root

### Requirement: Inputs are registered
Every data folder a command reads SHALL be listed in a registry of data roots with what it may be used for (train, test, read, list); reading an unlisted folder, or using a folder for a use it is not listed for, SHALL stop the command.

- **Source:** lessons B1 (old-cutter leftovers), R15; register `old_cutter`.
- **Mark:** **RIGHT** (the old allow-list did this).
- **Test:** `test_unregistered_input_refused`.

#### Scenario: Known-bad: a training set reaching a folder listed "read, list" only
- **WHEN** the training-set check runs
- **THEN** it fails and names the folder

### Requirement: Records that only grow have their own root
The ledger and later registries SHALL live under the records root, which SHALL be neither inside the data root nor inside the output root; only one function SHALL hand out folders under it.

- **Source:** research session review 2026-11-30 (the ledger is the owner's source of truth, not a disposable output); added after approval.
- **Mark:** **FIXED** (old: records beside outputs).
- **Test:** `test_records_root_outside_data_and_output_roots`, `test_every_record_goes_through_records_home`.

#### Scenario: One way to write a record
- **WHEN** anything is written under the records root
- **THEN** it goes through one function of the roots module (a temporary name in the same folder, flush, fsync, rename), or its sibling that creates a file that must not exist yet (a lock); a test spies on every write and refuses any other

#### Scenario: Known-bad: a records root inside the output root
- **WHEN** the configuration is loaded
- **THEN** it is refused and says so
