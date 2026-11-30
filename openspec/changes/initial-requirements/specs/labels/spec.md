## ADDED Requirements

### Requirement: Order of truth for a training label
A training label SHALL be the owner's text on the current cut, else the arbiter's reading, else (where a guard keeps it) the base label; the owner's text SHALL beat every machine filter.

- **Source:** register `owner_text_beats_filters`, `plain_relabel_arm` (owner 2026-11-26 "1. Combined in place of plain, please"); lessons B2.
- **Mark:** **RIGHT**.
- **Test:** `test_label_order`, `test_owner_text_beats_filters`.

#### Scenario: The filters the owner's text beats
- **WHEN** a line has the owner's text
- **THEN** the agreement threshold, the per-writer cap and the never-train list do not remove it

#### Scenario: Known-bad: a machine filter dropping a line the owner typed
- **WHEN** the training table is built
- **THEN** the line is in, with the owner's text

### Requirement: Labels are NFC and never case-mapped
Every label SHALL be NFC; no label SHALL be case-folded, upper-cased or NFKC-normalised.

- **Source:** the project's hard rule (case mapping converts between Georgian scripts; NFKC maps ჼ to ნ).
- **Mark:** **RIGHT**.
- **Test:** `test_labels_nfc_no_case_mapping`.

#### Scenario: Known-bad: a label with ჼ normalised by NFKC
- **WHEN** the table check runs
- **THEN** it fails

### Requirement: Doubt is a mask, never a guess
A ⁇ in the owner's text SHALL become a masked span; a recorded mask decision SHALL be applied with its source; every training set SHALL state how many rows carry masks.

- **Source:** the project's hard rule (illegible text is ⁇, never a guess); lessons R26 (a mask regime change went unstated).
- **Mark:** **RIGHT**.
- **Test:** `test_unclear_text_masked`.

#### Scenario: An owner text with ⁇
- **WHEN** the training set is built
- **THEN** that span is masked in the loss

### Requirement: Hand-labelled lines are one class with one weight
Every training line whose label is the owner's text SHALL be one class, whoever wrote the page, with one weight for lines confirmed on their current cut and a lower one for those not yet re-confirmed; the weights SHALL be in the card.

- **Source:** register `hand_labelled_one_class` (owner 2026-11-28 "May we have the same …" [S18]), `reconfirm_on_the_cut`.
- **Mark:** **RIGHT**.
- **Test:** `test_hand_labelled_weights`.

#### Scenario: A text not yet re-confirmed on the current cut
- **WHEN** a training set is built
- **THEN** the line trains at the lower weight with the text and the picture of the cut the text was typed on

#### Scenario: A teacher's line and an owner-typed archive line
- **WHEN** weights are given
- **THEN** both get the same weight

### Requirement: A labelling method comes with its whole list of changes
A new labelling method SHALL be adopted only with every side change it brings listed in the card (for example "no masks on the new labels").

- **Source:** lessons R26.
- **Mark:** **FIXED**.
- **Test:** `test_card_lists_label_method_changes`.

#### Scenario: Known-bad: a card adopting a method without its mask regime
- **WHEN** the card is checked
- **THEN** it is refused

### Requirement: Weak-agreement lines
Lines whose readers agree only weakly SHALL stay out of training until a card measures them; they SHALL stay in the catalogue, tagged.

- **Source:** the open item "lines near the agreement threshold".
- **Mark:** **FIXED** (old: an open item); owner 2026-11-30, Q5.
- **Test:** `test_weak_agreement_rule`.

#### Scenario: Every machine reading accounted for
- **WHEN** a training set uses machine labels
- **THEN** each line with a reading is in, or out under a counted reason listed by line, and the counts sum to the lines with readings; the threshold names its source

#### Scenario: A line just under the agreement threshold
- **WHEN** the training table is built
- **THEN** it follows the decided rule and is counted in the plan

### Requirement: Doubtful parts of machine labels
Whether the doubtful parts of arbiter labels are masked SHALL be a named card field (`arbiter_masks`), today unmasked (as in Package 2; Package 1 masked them on 21,672 rows).

- **Source:** lessons R26 (the change came unstated with the arbiter labels).
- **Mark:** **FIXED** (old: the value changed between packages unstated); unmasked until a card measures it, owner 2026-11-30, Q13.
- **Test:** `test_arbiter_masks_field`.

#### Scenario: A card without the field
- **WHEN** the job starts
- **THEN** it stops

#### Scenario: Known-bad: masks reaching the model differ from the card
- **WHEN** the job starts and the loader's rows carry masked doubtful spans the card says are unmasked, or the reverse
- **THEN** it stops at "labels: …" before any model
