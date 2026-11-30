## ADDED Requirements

### Requirement: An average of models is the exact mean of their changes
`ghtr soup` SHALL average adapters of different runs as the exact mean of their weight changes, and record its members and their hashes. Members SHALL share the base model, rank and target modules, and a mismatch SHALL stop the build.

- **Source:** the project's measured method (soups are fair improvements; owner 2026-11-06 "test all").
- **Mark:** **RIGHT** (written anew).
- **Test:** `test_soup_is_mean_of_changes`, `test_soup_refuses_mismatched_members`.

#### Scenario: Two members with different ranks
- **WHEN** the soup is built
- **THEN** the build stops and names the members

#### Scenario: Members trained on different pictures
- **WHEN** a soup's members trained on different views (T/1 and V2/1)
- **THEN** it has no own view by rule: the round's card states the view it is read in, with the reason, or the build stops

### Requirement: Candidates fixed before any read
The candidates of a soup round SHALL be written in the card before any of them is read, together with predictions. Each read-out SHALL state N, the number of distinct candidates tried on the same test lines, and SHALL warn that the best of N reads lower on fresh lines.

- **Source:** the research session's rule of 2026-11-29 / 30; register `test_numbers_steer_choices`.
- **Mark:** **RIGHT**.
- **Test:** `test_soup_round_fixed_before_reads`.

#### Scenario: A candidate added after the first reads
- **WHEN** the read-out is written
- **THEN** it is shown as added late and counted in N

#### Scenario: The history of these lines is not imported yet
- **WHEN** a read-out states N before the import has seeded the registry of models tried on the current test's lines
- **THEN** it says "of N candidates in this project; earlier choices on these lines not yet imported"

### Requirement: Better only against each of the top three
A soup SHALL be called better only if its paired document interval against each of the three best models excludes 0. A selection set no candidate trained on MAY veto a candidate, but SHALL never choose one while its interval is wider than the differences it would decide.

- **Source:** the rule of 2026-11-30 (the teacher veto set gives ±2 points).
- **Mark:** **RIGHT**; the selection set **FIXED** (owner-read development lines), owner 2026-11-30, Q10.
- **Test:** `test_soup_call_rule`.

#### Scenario: A candidate ahead by 0.2 with an interval crossing 0
- **WHEN** the call is made
- **THEN** it is "level"

#### Scenario: The veto set (owner 2026-11-30, Q8)
- **WHEN** a candidate is better on the headline but clearly worse on the veto set
- **THEN** it is "better, vetoed" and does not become the best model; better on the veto set gains nothing; only the veto set's verdict and line count are shown, never its lines
