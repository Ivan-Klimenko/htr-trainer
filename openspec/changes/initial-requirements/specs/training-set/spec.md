## ADDED Requirements

### Requirement: The plan is what the trainer reads
`ghtr trainset build` SHALL write a training set with its plan, and the rows the trainer's own loader reads SHALL equal the plan.

- **Source:** lessons R24 (each real line read three times through linked files; 81,423 read against 54,282 planned).
- **Mark:** **FIXED**.
- **Test:** `test_trainer_reads_the_plan`.

#### Scenario: What the plan holds
- **WHEN** a training set is built
- **THEN** real rows by source and weight, synthetic rows and shares, exclusions by reason with counts, desk stamp and ledger head, the language function's version

#### Scenario: What a weight is
- **WHEN** a row has a weight
- **THEN** it is the whole number of times the row is read in one pass (from the card; a fraction is refused); the plan states distinct rows and samples per pass, by source and by weight, and the histogram of repeats per row, and the check reads that pass through the trainer's own loader

#### Scenario: Known-bad: a folder holding a file and two links to it
- **WHEN** the training-set check runs
- **THEN** it fails at the row count

### Requirement: Split by document; test lines never train
A training set SHALL contain no line of a document that has a test, test-candidate, development or teacher-test line, and no near-duplicate of such a page.

- **Source:** register `split_by_document` (owner 2026-11-30, Q11), `one_role_per_line`; lessons B5.
- **Mark:** **RIGHT**.
- **Test:** `test_no_test_document_trains`.

#### Scenario: The page-look check is a first screen
- **WHEN** a training page looks like a kept-out page (a difference hash within a named number of bits)
- **THEN** it is a first screen: before it may refuse a real build, its false-alarm and miss rates are measured on real pages and a second look (a larger hash or the line crops) confirms a hit; the catalogue's exact-copy check stays the hard stop

#### Scenario: Known-bad: a page of a test document stored under another name
- **WHEN** the check runs
- **THEN** it fails and names both names

### Requirement: Never rebuilt in place
A training set SHALL never be rebuilt in its own folder; a rebuild gets a new name, and the old one is kept until removed by the removal protocol.

- **Source:** the project's rule (data folders never rewritten).
- **Mark:** **RIGHT**.
- **Test:** `test_no_rebuild_in_place`.

#### Scenario: Building into an existing folder
- **WHEN** the builder starts
- **THEN** it refuses

### Requirement: The owner's exact work is in the build
Every build SHALL check a set of canary lines (the owner's own texts and cuts) and fail if any is not in the training set with exactly the owner's text and picture.

- **Source:** lessons B4 (canaries).
- **Mark:** **RIGHT**.
- **Test:** `test_canaries_present`.

#### Scenario: Known-bad: a build that used an older text for a canary line
- **WHEN** the check runs
- **THEN** it fails and names the line

### Requirement: What changed against the reference
Every training set SHALL list, against the training set its card names as reference, the rows added, removed and changed, with reasons.

- **Source:** lessons R21 (lines lost by a rule nobody decided), R26.
- **Mark:** **FIXED**.
- **Test:** `test_diff_against_reference`.

#### Scenario: A language rule removes 54 lines
- **WHEN** the plan is written
- **THEN** the 54 are listed with the rule

### Requirement: The old never-train list
The never-train list of documents kept from the retired old ruler SHALL stay a listed exclusion with its reason until the owner releases it, and its count SHALL be printed in every plan.

- **Source:** retired `old_ruler` (open note: whether its exclude list still binds).
- **Mark:** **FIXED** (old: an open note whether it binds); owner 2026-11-30, Q7.
- **Test:** `test_never_train_list_rule`.

#### Scenario: A document on the list
- **WHEN** a training set is built
- **THEN** it follows the decided rule, and the plan shows the count under its reason

### Requirement: The per-writer cap
The cap on lines per writer SHALL be a named card field (`writer_cap`), today 300 lines (1,493 lines out); the plan SHALL count the lines it removes.

- **Source:** the open item from the label rules (owner text already beats this cap: register `owner_text_beats_filters`).
- **Mark:** **RIGHT** (300 kept until a card measures it); owner 2026-11-30, Q14.
- **Test:** `test_writer_cap_field`.

#### Scenario: A writer with 400 machine-labelled lines
- **WHEN** the training set is built
- **THEN** 300 are in, 100 are counted out under the cap, and owner-typed lines are never capped

### Requirement: Main model is Georgian only; languages are their own recipe
A main training set SHALL hold only Georgian lines by the one language function; other-language lines are kept and tagged, and adding a language SHALL be its own written recipe and card.

- **Source:** retired `english_in_main_model` (owner 2026-11-28 "We need main Georgian model …" [S30]).
- **Mark:** **RIGHT**.
- **Test:** `test_main_set_georgian_only`.

#### Scenario: Known-bad: an English subset in a main training set
- **WHEN** the training-set check runs
- **THEN** it fails and names the subset

### Requirement: The synthetic draw is a named value
Whether every seed of a package draws the same synthetic lines SHALL be a named card field (`synth_draw`), today the same draw for every seed, recorded by its identity in each receipt.

- **Source:** old spec "Same synthetic draw"; research session review 2026-11-30.
- **Mark:** **RIGHT** (the same draw, so seeds differ only by their seed); owner 2026-11-30, Q15.
- **Test:** `test_synth_draw_field`.

#### Scenario: Two seeds of one package
- **WHEN** their receipts are compared
- **THEN** the synthetic draw identity is the same, as the card says

### Requirement: Synthetic validation is a fixed, named draw
The synthetic lines used for validation SHALL be a fixed draw named in the plan (identity and count), never "the first lines of the pool".

- **Source:** research session review 2026-11-30 (today: the first 300 lines of the pool).
- **Mark:** **FIXED** (old: the first 300 lines of the pool); a fixed named draw of 300, owner 2026-11-30, Q16.
- **Test:** `test_synth_validation_named`.

#### Scenario: Known-bad: a pool reordered between two runs
- **WHEN** the validation draw is read
- **THEN** it is the same named lines in both runs
