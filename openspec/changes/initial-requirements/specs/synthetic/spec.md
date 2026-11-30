## ADDED Requirements

### Requirement: Our renderer and our fonts only
Synthetic lines SHALL be drawn only by the package's own renderer from font files listed with their licences; data made from separate-letter datasets SHALL be refused.

- **Source:** register / retired `letter_made_synthetic` (owner 2026-11-29 "it should be only generated …" [S25]).
- **Mark:** **RIGHT**.
- **Test:** `test_only_our_renderer`.

#### Scenario: Font groups are registered data
- **WHEN** fonts are loaded
- **THEN** each font's file matches its sha256 and its group names the owner's decision as its source, or loading stops

#### Scenario: Known-bad: a shard made from a letters dataset
- **WHEN** a training set reaches it
- **THEN** the check fails

### Requirement: One font per line
Every glyph of a synthetic line SHALL come from its font; a missing character SHALL come from one fixed companion font of its group, recorded per line.

- **Source:** retired `glyph_mixing` (owner 2026-11-29 "we should remove glyph mixing"); register `synth_own_marks_then_companion`, `synth_roman_from_companion`.
- **Mark:** **RIGHT**.
- **Test:** `test_one_font_per_line`, `test_companion_only_for_missing`.

#### Scenario: Legacy handwriting fonts
- **WHEN** a legacy font is drawn
- **THEN** it draws its own digits and marks; the companion draws only what it truly lacks, and its Roman numerals

#### Scenario: Known-bad: a line drawing letters from two fonts
- **WHEN** it is rendered
- **THEN** the renderer refuses it

### Requirement: 85 / 15 font groups
A training set SHALL draw 85 % of its synthetic lines from handwriting fonts and 15 % from printed-looking fonts (±1 point); the legacy fonts' share of handwriting lines SHALL be the card's, within the card's stated tolerance.

- **Source:** owner 2026-11-29 [S26] (85 / 15); register `synth_legacy_share_kept` (owner A3).
- **Mark:** **RIGHT**.
- **Test:** `test_synthetic_shares`.

#### Scenario: The legacy share is a card value
- **WHEN** a card draws synthetic lines
- **THEN** it states the legacy share and its tolerance; the owner kept the legacy fonts at "about 58 %", no cap (2026-11-29, A3), so today's cards say 0.58

#### Scenario: Known-bad: a 70 / 30 pool
- **WHEN** the training-set check runs
- **THEN** it fails

### Requirement: Every synthetic picture can be re-made
Each synthetic line SHALL carry its render record (renderer version, font, text, seed), and the renderer SHALL re-make it byte-identically from that record.

- **Source:** GOAL.md point 1 (synthetic sample data in the repository).
- **Mark:** **FIXED**.
- **Test:** `test_render_is_reproducible`.

#### Scenario: A fixture picture
- **WHEN** it is re-rendered from its record
- **THEN** the bytes are identical
