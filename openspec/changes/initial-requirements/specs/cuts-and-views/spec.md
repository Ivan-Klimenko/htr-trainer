## ADDED Requirements

### Requirement: One outline per line, two pictures
Each line SHALL have one outline (four corners on its page), from the page cutter or the owner's latest cut fix; the standard picture (T) and the taller picture (V2) SHALL both be made from it, each recording that outline and its own hash.

- **Source:** old specs (cuts and crops); register `old_cutter` (owner 2026-11-22 "let's not use the old cutter in the future").
- **Mark:** **RIGHT** (written anew).
- **Test:** `test_two_pictures_from_one_outline`.

#### Scenario: A line with no cutter geometry
- **WHEN** pictures are made
- **THEN** it has a standard picture only, marked "no taller picture"

### Requirement: The owner's cut fix wins everywhere, and fails loudly
A cut fixed by the owner SHALL replace the cutter's outline everywhere the line is used; if the picture for a fix cannot be made, the command SHALL fail and name the line, never skip it.

- **Source:** lessons B4, R16 (a fix with no picture went unseen).
- **Mark:** **FIXED** (old: a crash printed only in a log tail).
- **Test:** `test_cut_fix_used_everywhere`, `test_missing_fix_picture_fails`.

#### Scenario: Known-bad: a fix on a kind of line the picture step cannot handle
- **WHEN** pictures are made
- **THEN** the command fails with the line named

### Requirement: Old-cutter pictures are refused, with one exception
Pictures from the retired old cutter SHALL be refused by every training set and every new test version, except the archive test lines the owner checked and re-cut by hand.

- **Source:** register `old_cutter`, `archive_test_lines_are_hand_checked` (owner 2026-11-27 "we checked old test rows …" [S6]).
- **Mark:** **RIGHT**.
- **Test:** `test_old_cut_refused`.

#### Scenario: Known-bad: a training row on an old-cutter picture
- **WHEN** the training-set check runs
- **THEN** it fails and names the row

### Requirement: A turned cut is flagged
A cut stored turned by more than 45 degrees SHALL be flagged; its line SHALL have only its cut card, with the mark, until the cut is fixed or confirmed.

- **Source:** lessons R7.
- **Mark:** **RIGHT**.
- **Test:** `test_turned_cut_flagged`.

#### Scenario: Known-bad: an upright line stored upside down
- **WHEN** the desk is built
- **THEN** the line is flagged and not shown for reading

### Requirement: The cutter is applied, not trained here
The page cutter SHALL be applied as a fixed model recorded by its version; training the cutter is out of the first version.

- **Source:** GOAL.md (scope); old spec "Cutter applied, not trained here".
- **Mark:** **RIGHT**; owner 2026-11-30, Q9.
- **Test:** `test_cutter_version_recorded`.

#### Scenario: A new cutter version
- **WHEN** pictures are made
- **THEN** the recorded version stays until a decision adopts the new one

### Requirement: A cut's identity is its outline
A cut SHALL be named by a fingerprint of its outline, computed alike by the catalogue and the desk page (which writes it into each answer); cuts SHALL be ordered by time, never by name.

- **Source:** research session review 2026-11-30 (numbered cuts would renumber when a late save arrives); added after approval.
- **Mark:** **FIXED** (old: cut versions by counting).
- **Test:** `test_late_earlier_cut_fix_renames_nothing`, `test_same_corners_in_another_order_are_one_cut`.

#### Scenario: Known-bad: an earlier cut fix arrives late from a write log
- **WHEN** the catalogue is built again
- **THEN** every existing (line, cut) text keeps its key, and the cuts are listed in time order

#### Scenario: The fingerprint
- **WHEN** a cut is named
- **THEN** its name is "k" + 12 hex digits of the sha256 of its four corners, rounded to whole pixels and ordered clockwise from the corner with the smallest x + y, as compact JSON; a box is the special case, and a slanted outline is never its bounding box

#### Scenario: Two identical outlines
- **WHEN** the owner fixes a cut back to an outline the line had
- **THEN** it is the same cut

### Requirement: A new cutter version is applied only by a decision
A new cutter version SHALL be applied to a document only by a decision record naming it; until then the registered cuts stay, and every build SHALL print per document how many owner-labelled lines the new version would send to a check.

- **Source:** research session review 2026-11-30 (a re-cut turns owner texts into starting texts); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_new_cutter_moves_nothing_without_a_decision`, `test_recut_page_keeps_line_ids`.

#### Scenario: Known-bad: an owner-labelled line with no match in the new layout
- **WHEN** the decided re-cut is built
- **THEN** the line stays with its id and text, "needs a check" with the reason "no line of the new layout matches it"; a build where such a line vanishes stops

