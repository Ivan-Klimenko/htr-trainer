## MODIFIED Requirements

### Requirement: Main model is Georgian only; languages are their own recipe
A main training set SHALL hold only Georgian lines by the one language function; other-language lines are kept and tagged, and adding a language SHALL be its own written recipe and card. A card that names an English part (`english = { pool, share }`) is such a recipe: its set may hold the Latin and mixed rows of that named part, and no other non-Georgian row.

- **Source:** retired `english_in_main_model` (owner 2026-11-28 "We need main Georgian model …" [S30]); owner 2026-12-10 (records/owner_words/2026-12-10-english-from-scratch.txt).
- **Mark:** **FIXED** (an English part on the owner's word).
- **Test:** `test_main_set_georgian_only`, `test_english_part_only_latin_rows`.

#### Scenario: Known-bad: an English subset in a main training set
- **WHEN** the training-set check runs on a set without an English part holding a Latin row
- **THEN** it fails and names the rows

#### Scenario: A Latin row outside the named English part
- **WHEN** a set with an English part holds a Latin row of another source
- **THEN** the check fails and names it

## ADDED Requirements

### Requirement: English pools are named and hashed
An English pool SHALL be registered once in `records/english_pools.toml` from its folder (pool.jsonl and pictures), with its sha256, its origins' counts, the owner's words and the import that made it; a build SHALL refuse a pool whose files differ from the record, and a picture whose hash differs from its row.

- **Source:** owner 2026-12-10; the carried-pool rule (synthetic_carried).
- **Mark:** **FIXED** (new).
- **Test:** `test_english_pool_registered_and_checked`.

#### Scenario: Known-bad: a changed pool file
- **WHEN** pool.jsonl differs from the recorded hash
- **THEN** the build fails and names the pool

### Requirement: The English share is drawn by a stated formula
A card's English part SHALL add n = round(share × other samples per pass / (1 − share)) rows of the named pool, each origin in the pool's own proportion, chosen by a key of the pool, the share and the row (never the training seed), weight 1, read in the T view; the plan SHALL state the pool, share, formula, rows, resulting share and origins; every seed of the experiment gets the same rows.

- **Source:** owner 2026-12-10 ("both arms 1% and 5%"); the carried share rule.
- **Mark:** **FIXED** (new).
- **Test:** `test_english_share_draw`.

#### Scenario: A share the pool cannot give
- **WHEN** n exceeds the pool's rows
- **THEN** the build fails and says how many rows the share needs
