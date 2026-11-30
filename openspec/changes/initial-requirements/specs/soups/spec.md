## ADDED Requirements

### Requirement: An average of models is the exact mean of their changes
`ghtr soup` SHALL average adapters of different runs as the exact mean of their weight changes, and record its members and their hashes. Members SHALL share the base model, rank and target modules, and a mismatch SHALL stop the build.

- **Source:** the project's measured method (soups are fair improvements; owner 2026-11-06 "test all").
- **Mark:** **RIGHT** (written anew).
- **Test:** `test_soup_is_mean_of_changes`, `test_soup_refuses_mismatched_members`.

#### Scenario: Two members with different ranks
- **WHEN** the soup is built
- **THEN** the build stops and names the members

### Requirement: Candidates fixed before any read
The candidates of a soup round SHALL be written in the card before any of them is read, together with predictions. Each read-out SHALL state N, the number of distinct candidates tried on the same test lines, and SHALL warn that the best of N reads lower on fresh lines.

- **Source:** the research session's rule of 2026-11-29 / 30; register `test_numbers_steer_choices`.
- **Mark:** **RIGHT**.
- **Test:** `test_soup_round_fixed_before_reads`.

#### Scenario: A candidate added after the first reads
- **WHEN** the read-out is written
- **THEN** it is shown as added late and counted in N

### Requirement: Better only against each of the top three
A soup SHALL be called better only if its paired document interval against each of the three best models excludes 0. A selection set no candidate trained on MAY veto a candidate, but SHALL never choose one while its interval is wider than the differences it would decide.

- **Source:** the rule of 2026-11-30 (the teacher veto set gives ±2 points).
- **Mark:** **RIGHT**; the selection set **FIXED** (owner-read development lines), owner 2026-11-30, Q10.
- **Test:** `test_soup_call_rule`.

#### Scenario: A candidate ahead by 0.2 with an interval crossing 0
- **WHEN** the call is made
- **THEN** it is "level"
