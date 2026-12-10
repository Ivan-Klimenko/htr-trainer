## ADDED Requirements

### Requirement: An English test is kept apart from the Georgian tests
An English test SHALL be registered under `records/english_tests/<name>/` (lines.jsonl, pictures, version.json) in its own registry, written once; it SHALL never change which Georgian test is current, and a name already registered is refused.

- **Source:** owner 2026-12-10 ("IAM yes").
- **Mark:** **FIXED** (new).
- **Test:** `test_english_test_registered_apart`.

#### Scenario: Registering an English test
- **WHEN** an English test is registered
- **THEN** the Georgian registry and its current test are unchanged
