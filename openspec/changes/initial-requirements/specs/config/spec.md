## ADDED Requirements

### Requirement: One configuration file names every root
The package SHALL read where data lives and where its own outputs go from one configuration file per machine (data root, output root, model root), and SHALL hold no path to any machine's folders in its code. The configuration file is not part of the repository.
Source: GOAL.md "What is carried over" ("one configuration file that names the data root"); owner 2026-11-30 "yes, new project may have its own folder on the server, beside the old project's". Mark: **FIXED** (old: paths written into each program and job). Test: `test_config_is_the_only_path_source`.

#### Scenario: Known-bad: a path to a machine folder written in the code
- **WHEN** the repository is scanned
- **THEN** the test fails and names the file

#### Scenario: No configuration file
- **WHEN** any command that touches data runs without one
- **THEN** it stops and says which file it looked for, before reading anything

### Requirement: The data root is read-only
The package SHALL never write, move or delete anything under the data root; every file it makes SHALL go under the output root, in a folder named by the command and its run.
Source: owner 2026-11-30 (data stays in the old data root, read-only except the new project's own outputs, relayed by the research session); register `removals_on_the_owners_word`. Mark: **FIXED** (old: builders wrote beside the data they read). Test: `test_no_write_under_data_root`.

#### Scenario: Known-bad: a builder writing its output next to its input under the data root
- **WHEN** the command runs on the sample data with the data root made read-only
- **THEN** it succeeds and every new file is under the output root

### Requirement: Inputs are registered
Every data folder a command reads SHALL be listed in a registry of data roots with what it may be used for (train, test, read, list); reading an unlisted folder, or using a folder for a use it is not listed for, SHALL stop the command.
Source: lessons B1 (old-cutter leftovers), R15; register `old_cutter`. Mark: **RIGHT** (the old allow-list did this). Test: `test_unregistered_input_refused`.

#### Scenario: Known-bad: a training set reaching a folder listed "read, list" only
- **WHEN** the training-set check runs
- **THEN** it fails and names the folder
