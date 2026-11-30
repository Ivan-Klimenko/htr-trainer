## ADDED Requirements

### Requirement: Every saved key has a route
Every key in the ledger SHALL route to exactly one of: a line, a document, a test line, a card-level question (not a line), or "unrouted"; the routing rules (one per card key prefix) SHALL be data with a test per prefix. An unrouted record SHALL be listed by count and prefix in every build record and SHALL never be applied or lost.
Source: old spec "Every key is routed"; 2026-11-30: 233 card-level answers (script, handwriting, housekeeping cards) were unrouted and blocked the desk's pre-work check. Mark: **FIXED** (old: two copies of the routing rules differed between machines; card-level prefixes missing). Test: `test_every_key_routes`, `test_new_prefix_needs_route`.

#### Scenario: Known-bad: answers of a new card before its route exists
- **WHEN** a build runs
- **THEN** they are listed as unrouted with their prefix, not applied, and the desk check names the card

### Requirement: A card-level answer becomes a proposal, not a fact
An answer to a card-level question (for example "Is this document Georgian?") SHALL be recorded as the owner's answer and SHALL change data only through a decision record (Q2).
Source: owner 2026-11-30 "German document should be excluded, and I think that Russian too" (decided in chat after card answers). Mark: **UNDECIDED Q2** (recommended: a proposal, applied on the owner's tap). Test: `test_card_answer_is_not_applied_without_decision`.

#### Scenario: The owner answers "not Georgian" for a document on the script card
- **WHEN** the catalogue is built
- **THEN** the document shows a proposal "tag as other script", and no training set changes until the decision exists

### Requirement: Re-check answers belong to their line
An answer saved on a re-check card SHALL count as the owner's text of the line it re-checks, and the latest owner text wins only among texts saved on the same cut.
Source: register `text_belongs_to_its_cut`; lessons R11. Mark: **RIGHT**. Test: `test_recheck_routes_to_line`.

#### Scenario: A re-check answer after an earlier answer on the same cut
- **WHEN** the line's label is resolved
- **THEN** the re-check answer is the owner's text
