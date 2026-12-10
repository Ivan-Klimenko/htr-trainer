## ADDED Requirements

### Requirement: English is scored by its own error rates
An English read SHALL be scored by the character error rate over all characters (NFC, runs of white space as one space, nothing else removed) and the word error rate, with an interval over lines; two models on one English test SHALL give their paired difference. It is never the official (Georgian) score.

- **Source:** owner 2026-12-10.
- **Mark:** **FIXED** (new).
- **Test:** `test_english_score`.

#### Scenario: Punctuation counts
- **WHEN** a reading drops a comma
- **THEN** the character error rate counts it

### Requirement: Latin letters written on Georgian lines are counted
Every Georgian read-out SHALL print, beside the official score, the number of Latin letters the model wrote on headline lines whose label holds no Latin letter, and the lines where it did.

- **Source:** owner 2026-12-10 (the plan's bar "no Latin letters on Georgian lines").
- **Mark:** **FIXED** (new).
- **Test:** `test_latin_on_georgian_count`.

#### Scenario: A Latin letter on a Georgian line
- **WHEN** a model writes "a" on a Georgian line
- **THEN** the read-out counts 1 and names the line
