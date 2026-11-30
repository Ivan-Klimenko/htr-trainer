## ADDED Requirements

### Requirement: Order of truth for a training label
A training line's label SHALL be: the owner's text on its current cut; else the arbiter's reading (two readers and a dictionary agree); else, where a guard keeps it, the base label. The owner's text SHALL win over every machine filter (agreement threshold, per-writer cap, never-train list).
Source: register `owner_text_beats_filters`, `plain_relabel_arm` (owner 2026-11-26 "1. Combined in place of plain, please"); lessons B2. Mark: **RIGHT**. Test: `test_label_order`, `test_owner_text_beats_filters`.

#### Scenario: Known-bad: a machine filter dropping a line the owner typed
- **WHEN** the training table is built
- **THEN** the line is in, with the owner's text

### Requirement: Labels are NFC and never case-mapped
Every label SHALL be NFC; no label SHALL be case-folded, upper-cased or NFKC-normalised.
Source: the project's hard rule (case mapping converts between Georgian scripts; NFKC maps ჼ to ნ). Mark: **RIGHT**. Test: `test_labels_nfc_no_case_mapping`.

#### Scenario: Known-bad: a label with ჼ normalised by NFKC
- **WHEN** the table check runs
- **THEN** it fails

### Requirement: Doubt is a mask, never a guess
A ⁇ in the owner's text SHALL become a masked span; a recorded mask decision SHALL be applied with its source; every training set SHALL state how many rows carry masks.
Source: the project's hard rule (illegible text is ⁇, never a guess); lessons R26 (a mask regime change went unstated). Mark: **RIGHT**. Test: `test_unclear_text_masked`.

#### Scenario: An owner text with ⁇
- **WHEN** the training set is built
- **THEN** that span is masked in the loss

### Requirement: Hand-labelled lines are one class with one weight
Every training line whose label is the owner's text SHALL be one class, whoever wrote the page, with one weight for lines confirmed on their current cut and a lower one for those not yet re-confirmed; the weights SHALL be in the card.
Source: register `hand_labelled_one_class` (owner 2026-11-28 "May we have the same rule for all labeled by hands data in the train?"), `reconfirm_on_the_cut`. Mark: **RIGHT**. Test: `test_hand_labelled_weights`.

#### Scenario: A teacher's line and an owner-typed archive line
- **WHEN** weights are given
- **THEN** both get the same weight

### Requirement: A labelling method comes with its whole list of changes
A new labelling method SHALL be adopted only with every side change it brings listed in the card (for example "no masks on the new labels").
Source: lessons R26. Mark: **FIXED**. Test: `test_card_lists_label_method_changes`.

#### Scenario: Known-bad: a card adopting a method without its mask regime
- **WHEN** the card is checked
- **THEN** it is refused

### Requirement: Weak-agreement lines
Lines whose readers agree only weakly SHALL be handled as Q5 decides.
Source: the open item "lines near the agreement threshold". Mark: **UNDECIDED Q5** (recommended: out of training until measured; kept and tagged). Test: `test_weak_agreement_rule`.

#### Scenario: A line just under the agreement threshold
- **WHEN** the training table is built
- **THEN** it follows the decided rule and is counted in the plan
