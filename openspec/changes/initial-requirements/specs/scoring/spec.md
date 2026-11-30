## ADDED Requirements

### Requirement: One scorer, the Georgian view
`ghtr score` SHALL be the only scorer. It SHALL give one Georgian number per model and test, with Latin and Cyrillic letters scored in their own buckets beside it. Its rules SHALL be written as a planted table:
- punctuation is not scored (Q11);
- digits and symbols count;
- "№", "N" and "No" before a number are one sign;
- ჶ counts as ფ, while ჷ and ჸ stay themselves;
- Mtavruli and the five old letters fold to their Mkhedruli forms;
- the space rules are Q1.
Source: register `official_score_first` (owner 2026-11-17), `separate_script_scores` (owner 2026-11-22 "we need to have separate score and also we need one scor anyway"), `georgian_view_rules`; retired `pre_geo_view_scoring`. Mark: **RIGHT**, with the space rules **UNDECIDED Q1**. Test: `test_scoring_table`.

#### Scenario: A line with a Latin "N" before a number
- **WHEN** it is scored
- **THEN** the "N" matches "№" and adds no Latin error

### Requirement: The tag decides what is in the headline
A test line of a Georgian document SHALL count in the headline unless it is tagged foreign, mixed, old-style or typed; the characters of its text SHALL never decide.
Source: register `headline_by_tag` (owner 2026-11-29 "Yes, I agree with your recommendation"). Mark: **FIXED** (old: "a line needs a Georgian letter"). Test: `test_headline_by_tag`.

#### Scenario: A digit-only line of a Georgian document
- **WHEN** the headline is scored
- **THEN** it counts

#### Scenario: Known-bad: a Russian-only line
- **WHEN** the headline is scored
- **THEN** it does not count

### Requirement: The official score comes first; the best is announced at once
Every report SHALL show the official score first: the Georgian score on the current test, in each model's own view. Other views appear only beside it, labelled. The best model SHALL be one record. A new best, or a tie, SHALL be stated as such at once.
Source: register `official_score_first`, `headline_is_the_newest_best` (owner 2026-11-28 "you continue to tell me Official score: 94.09 %. It is unacceptable"); lessons A5. Mark: **RIGHT**. Test: `test_report_order`, `test_best_model_record`.

#### Scenario: A new model scores highest
- **WHEN** its read-out is written
- **THEN** the best-model record changes in the same step and the report says "new best" (or "tie")

### Requirement: Judge by the wider interval only
A difference between models or packages SHALL be judged by a paired interval that resamples documents, and also seeds when there are two or more. Only that interval is printed. A call of "better" needs the interval to exclude 0.
Source: register `wider_interval_only` (owner 2026-11-27 "Let's judge by the wider range. Let's do not print both"); lessons A3. Mark: **RIGHT**. Test: `test_interval_resamples_documents_and_seeds`.

#### Scenario: Two seeds against four
- **WHEN** the difference is computed
- **THEN** the interval resamples both documents and seeds

### Requirement: Every read-out says what it rests on
Every read-out SHALL start with:
- the held-out test lines with their reasons;
- what each model trained on, as receipted;
- the count of choices made on these same lines ("best of N");
- a check line that reproduces known numbers before anything new is scored.
Source: owner 2026-11-29 (held-out lines named in every status, relayed); lessons R26; the research session's rule of 2026-11-30 (reproduce known numbers first). Mark: **FIXED**. Test: `test_readout_header`.

#### Scenario: Known-bad: a read-out whose check line differs from the known numbers
- **WHEN** it is written
- **THEN** the writer stops before scoring anything new

### Requirement: Per-line breakdown with every verdict
A verdict SHALL come with a per-line and per-part breakdown. When a few lines carry most of a difference, that SHALL be said first.
Source: lessons section 4 ("every verdict comes with a per-line breakdown"). Mark: **RIGHT**. Test: `test_verdict_breakdown`.

#### Scenario: A difference carried by 10 teacher lines
- **WHEN** the read-out is written
- **THEN** its first sentence says so
