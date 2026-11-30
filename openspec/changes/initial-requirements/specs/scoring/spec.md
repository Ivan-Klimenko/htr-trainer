## ADDED Requirements

### Requirement: One scorer, the Georgian view
`ghtr score` SHALL be the only scorer: one Georgian number per model and test, Latin and Cyrillic in their own buckets beside it, its rules a planted table.

- **Source:** register `official_score_first` (owner 2026-11-17), `separate_script_scores` (owner 2026-11-22 "we need to have separate …" [S22]), `georgian_view_rules`; retired `pre_geo_view_scoring`.
- **Mark:** **RIGHT**; the space rules a–e **FIXED** (old: a switch, off by default), owner 2026-11-30, Q1.
- **Test:** `test_scoring_table`.

#### Scenario: The table's rules
- **WHEN** a line is scored
- **THEN** punctuation is not scored (owner 2026-11-30, Q11); digits and symbols count; "№", "N", "No" before a number are one sign; Mtavruli folds (owner 2026-11-30, Q17); out-of-scope characters go to their group's bucket (owner 2026-11-30); spaces follow rules a–e (owner 2026-11-30, Q1): a. trim and collapse whitespace; b. a missing or extra word break is one error; c. a space next to a digit or № is not scored; d. a space next to ⁇ is free; e. a space inside a foreign phrase is foreign

#### Scenario: A line with a Latin "N" before a number
- **WHEN** it is scored
- **THEN** the "N" matches "№" and adds no Latin error

### Requirement: The tag decides what is in the headline
A test line of a Georgian document SHALL count in the headline unless it is tagged foreign, mixed, old-style or typed; the characters of its text SHALL never decide.

- **Source:** register `headline_by_tag` (owner 2026-11-29 "Yes, I agree with your recommendation").
- **Mark:** **FIXED** (old: "a line needs a Georgian letter").
- **Test:** `test_headline_by_tag`.

#### Scenario: A digit-only line of a Georgian document
- **WHEN** the headline is scored
- **THEN** it counts

#### Scenario: Known-bad: a Russian-only line
- **WHEN** the headline is scored
- **THEN** it does not count

### Requirement: The official score comes first; the best is announced at once
Every report SHALL show the official score first: the Georgian score on the current test, in each model's own view. Other views appear only beside it, labelled. The best model SHALL be one record. A new best, or a tie, SHALL be stated as such at once.

- **Source:** register `official_score_first`, `headline_is_the_newest_best` (owner 2026-11-28 "you continue to tell me …" [S23]); lessons A5.
- **Mark:** **RIGHT**.
- **Test:** `test_report_order`, `test_best_model_record`.

#### Scenario: A new model scores highest
- **WHEN** its read-out is written
- **THEN** the best-model record changes in the same step and the report says "new best" (or "tie")

### Requirement: Judge by the wider interval only
A difference between models or packages SHALL be judged by a paired interval that resamples documents, and also seeds when there are two or more. Only that interval is printed. A call of "better" needs the interval to exclude 0.

- **Source:** register `wider_interval_only` (owner 2026-11-27 "Let's judge by the wider …" [S24]); lessons A3.
- **Mark:** **RIGHT**.
- **Test:** `test_interval_resamples_documents_and_seeds`.

#### Scenario: Two seeds against four
- **WHEN** the difference is computed
- **THEN** the interval resamples both documents and seeds

### Requirement: Every read-out says what it rests on
Every read-out SHALL start with:
- the held-out test lines with their reasons;
- what each model trained on, as receipted;
- the count of choices made on these same lines ("best of N");
- a check line that reproduces known numbers before anything new is scored.

- **Source:** owner 2026-11-29 (held-out lines named in every status, relayed); lessons R26; the research session's rule of 2026-11-30 (reproduce known numbers first).
- **Mark:** **FIXED**.
- **Test:** `test_readout_header`.

#### Scenario: Known-bad: a read-out whose check line differs from the known numbers
- **WHEN** it is written
- **THEN** the writer stops before scoring anything new

### Requirement: Per-line breakdown with every verdict
A verdict SHALL come with a per-line and per-part breakdown. When a few lines carry most of a difference, that SHALL be said first.

- **Source:** lessons section 4 ("every verdict comes with a per-line breakdown").
- **Mark:** **RIGHT**.
- **Test:** `test_verdict_breakdown`.

#### Scenario: A difference carried by 10 teacher lines
- **WHEN** the read-out is written
- **THEN** its first sentence says so

### Requirement: The number itself
The Georgian score SHALL be 1 − (edit errors summed over all headline lines) ÷ (reference characters summed over all headline lines): pooled over characters, not a mean of lines; an empty reading counts every reference character as an error.

- **Source:** the scorer's definition (one scorer since 10-18); research session review 2026-11-30.
- **Mark:** **RIGHT** (stated for the first time).
- **Test:** `test_score_is_pooled_characters`.

#### Scenario: Two lines: 10 characters with 1 error, and 90 with 0
- **WHEN** they are scored
- **THEN** the score is 99.0, not 95.0

#### Scenario: A line with no reading
- **WHEN** a read file has no row for a line of the version
- **THEN** it is scored as an empty reading; a read row for a line the version does not have is refused

#### Scenario: An empty reading of a 20-character line
- **WHEN** it is scored
- **THEN** it adds 20 errors

### Requirement: Mtavruli and the old letters fold
Mtavruli capitals SHALL fold to their Mkhedruli forms before scoring; every character out of scope SHALL be scored in its group's bucket, never folded.

- **Source:** register `georgian_view_rules` (the rule text includes the fold; the owner's recorded answers of 2026-11-29 approve the proposal, but the fold's own words are not found).
- **Mark:** **RIGHT** for Mtavruli (owner 2026-11-30, Q17, kept); **FIXED** for the old letters (owner 2026-11-30, in DECISIONS.md).
- **Test:** `test_fold_rule`.

#### Scenario: Out of scope, one rule
- **WHEN** a reference or a reading holds a character outside the scope table (Latin, Cyrillic, old Georgian including ჶ ჷ ჸ, other)
- **THEN** it is scored in its group's bucket, never folded and never in the Georgian number; a group enters scope by one change of the table; every read-out says how many characters the Mtavruli fold touched

#### Scenario: Doubt absorbs readings, visibly
- **WHEN** a ⁇ in the reference matches a long stretch of a reading
- **THEN** it costs nothing, and the read-out gives per model the read characters absorbed by ⁇ and the longest single absorption

#### Scenario: A reading in Mtavruli of a Mkhedruli label
- **WHEN** it is scored
- **THEN** it follows the decided rule

### Requirement: The bootstrap's settings are printed
The number of bootstrap draws and the random seed SHALL be named values, printed in every read-out.

- **Source:** research session review 2026-11-30.
- **Mark:** **FIXED** (old: fixed inside the program).
- **Test:** `test_bootstrap_settings_printed`.

#### Scenario: A read-out
- **WHEN** it is written
- **THEN** it says "4,000 draws, seed 0" (or the card's values)
