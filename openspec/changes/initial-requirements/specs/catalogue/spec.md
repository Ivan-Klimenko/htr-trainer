## ADDED Requirements

### Requirement: One record per physical line
`ghtr catalogue build` SHALL make one record per physical line, identified by its page's picture hash and its place on the page; a page stored under two names SHALL be one page, and every test, training set and desk card SHALL refer to catalogue lines.

- **Source:** register `desk_is_a_projection` (owner 2026-11-28 "the info about it should …" [S2]); lessons B5, A2.
- **Mark:** **RIGHT**.
- **Test:** `test_page_under_two_names_is_one`.

#### Scenario: The same page under two file names
- **WHEN** the catalogue is built
- **THEN** it holds one page with both names listed, and its lines once

#### Scenario: Page hashes at the scale of the archive (widening, not the thin chain)
- **WHEN** the catalogue runs on the real archive
- **THEN** page hashes come from a records file keyed by path, size and time, re-verified on a schedule; known-bad: a changed file under an unchanged name is found by the re-verification

#### Scenario: The page is cut again
- **WHEN** a new cutter version or a re-run gives the page new boxes
- **THEN** lines are matched by place (intersection over union at least 0.5); a matched line keeps its id and history, an unmatched new box is a new line, an old line without a match is listed, none is renamed (test `test_recut_page_keeps_line_ids`, a later link)

### Requirement: A text belongs to the cut it was checked on
Each owner text SHALL be stored with the cut (outline) it was typed or checked on; a line's current owner text is the latest text on its current cut; a text from another cut SHALL be only a starting text, shown as "typed on an earlier picture".

- **Source:** register `text_belongs_to_its_cut` (owner 2026-11-28 "but they have different crops now"), `reconfirm_on_the_cut`; lessons R11.
- **Mark:** **RIGHT**.
- **Test:** `test_text_keyed_by_cut`.

#### Scenario: Known-bad: an old text on a re-cut line
- **WHEN** a test version or training set is built
- **THEN** the old text is not used as the label of the new cut

### Requirement: The owner's own cut fix counts as a look
When the owner fixes a cut and a text was saved on the same card before the fix (within 2 minutes, owner 2026-11-30, Q4), the text SHALL count as checked on the new cut.

- **Source:** owner 2026-11-29 (a cut fix is a look at the text, relayed by the research session); lessons R23.
- **Mark:** **RIGHT**; the 2-minute window owner 2026-11-30, Q4.
- **Test:** `test_own_cut_fix_confirms_text`.

#### Scenario: Two cut fixes after one save (stated behaviour, the owner is asked)
- **WHEN** a text is saved, the cut is fixed 60 seconds later and again 200 seconds later
- **THEN** the window counts from the save, not from the previous fix: the text counts on the first new cut, not on the second

#### Scenario: Text saved, then the cut fixed 90 seconds later on the same card
- **WHEN** the catalogue is built
- **THEN** the text is the line's text on the new cut

### Requirement: Every line has one role and every test line a state with a reason
Each line SHALL have one role, set by rules, never by hand, and SHALL never both train and test; each test or test-candidate line SHALL carry a state with a one-sentence reason, and a line with no explainable state SHALL stop the build.

- **Source:** register `one_role_per_line`, `split_by_document` (owner 2026-11-30, Q11); owner 2026-11-29 "we silently remove the data …" [S3]; lessons R23.
- **Mark:** **RIGHT**.
- **Test:** `test_one_role`, `test_every_test_line_has_reason`.

#### Scenario: An out-of-scope letter in a modern-set line
- **WHEN** a line's owner text holds one old Georgian, Latin or other letter among Georgian ones
- **THEN** it raises no mark and nothing is left out, the same for every group; the owner's tag decides old-style

#### Scenario: Flags in order
- **WHEN** a test line carries several flags
- **THEN** the owner's exclusion wins over everything, then "no text", then "old style" (the vocabulary's order)

#### Scenario: The roles and states
- **WHEN** the catalogue is built
- **THEN** roles are training, test, test candidate, development, teacher test, teacher training, excluded; states are in test, needs a check, unanswered, unreadable, teacher block, excluded, old-style kept

#### Scenario: Known-bad: a document with a training line and a test line
- **WHEN** the catalogue is built
- **THEN** the build stops and names the document

### Requirement: Conflicts block work, not just reports
Conflicts the catalogue finds (two owner texts on one cut, a frozen test text older than the owner's newest text, owner work attached to no line) SHALL be listed with the line; a desk card that would ask the owner to work on a line with an open conflict SHALL not be built until the conflict is fixed by rule or decided by the owner.

- **Source:** lessons R10, R12.
- **Mark:** **RIGHT**.
- **Test:** `test_conflicts_are_listed`.

#### Scenario: Known-bad: a line with two different owner texts on the same cut
- **WHEN** a card containing it is built
- **THEN** the desk build fails and names the line

### Requirement: Every piece of owner work is accounted for
Each catalogue build SHALL print, for every kind of owner work (answers, cut fixes, tags, placed boxes), how many are saved, applied, and used by which test version and training set, and list by line the ones used nowhere.

- **Source:** lessons R16.
- **Mark:** **FIXED** (old: a one-off reconciliation).
- **Test:** `test_owner_work_reconciled`.

#### Scenario: Known-bad: a cut fix whose picture was never made
- **WHEN** the catalogue is built
- **THEN** it is listed as "saved, not applied" with its line

### Requirement: The split is a records file changed only by decisions
The split SHALL be a records-root file, one row per non-training document, each naming the decision or ledger record behind it; an unlisted document is training; a document SHALL enter or leave the test rows only by a new decision.

- **Source:** research review 2026-11-30; owner 2026-11-30, Q11; added after approval.
- **Mark:** **FIXED** (old: roles spread over programs).
- **Test:** `test_known_bad_split_rows_are_refused`,
  `test_known_bad_entering_test_without_a_decision`.

#### Scenario: Known-bad: a row without a source
- **WHEN** the split is loaded
- **THEN** it is refused and names the document

#### Scenario: Known-bad: a test row without a document
- **WHEN** an imported test record holds a row whose document is empty or missing
- **THEN** the row takes its document from its line key, or the import stops and names it; an empty document name is never written (found 2026-12-01: 59 held rows had become a document named "")

#### Scenario: Known-bad: a test page copied under a training document's name
- **WHEN** the catalogue is built
- **THEN** it stops and names both page names

#### Scenario: The first version
- **WHEN** the existing ledger is imported
- **THEN** the first split is derived from the data (the current test's, development and teacher documents) and shown to the owner as a list to confirm

### Requirement: Documents held by the owner
A document the owner holds, to look at closely before giving it a role, SHALL have the role "held", set only by an owner's decision; every builder (training set, test version, development selection) SHALL leave its lines out and count them under the reason "held by the owner to look at closely"; the desk SHALL show held documents in their own section with their count; the owner's lists SHALL be applied by their sha256, and a later owner decision may give a held document any role.

- **Source:** the owner 2026-11-30 (the documents no old record places: "Leave them held, I meant"; the amended decision approved "Approve as written"); research session review 2026-11-30; added after approval.
- **Mark:** **FIXED** (new).
- **Test:** `test_held_documents_leave_every_builder`, `test_desk_shows_held_documents`, `test_apply_holds_the_owners_list`, `test_apply_stops_on_a_bad_list`.

#### Scenario: Known-bad: a document in both the held list and the training list
- **WHEN** the owner's lists are applied
- **THEN** the apply stops and names the document; a list changed after approval or a document no record left unplaced stops it too, and nothing is written

### Requirement: Routed test lines agree with roles
An answer routed as a test line on a line whose role is not test, or routed as a line on a test line, SHALL stop the build and name the line.

- **Source:** research session review 2026-11-30 (the old duplicate-card fault); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_known_bad_routed_role_disagrees`.

#### Scenario: Known-bad: a test card's answer on a training line
- **WHEN** the catalogue is built
- **THEN** it stops: "routed as a test line, but its role is training"
