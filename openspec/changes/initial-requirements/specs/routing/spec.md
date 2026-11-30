## ADDED Requirements

### Requirement: Every saved key has a route
Every ledger key SHALL route to one of: a line, a document, a test line, a card-level question, or "unrouted"; the rules SHALL be data, one per card prefix, each tested; unrouted records SHALL be counted in every build and never applied or lost.

- **Source:** old spec "Every key is routed"; 2026-11-30: 233 card-level answers were unrouted.
- **Mark:** **FIXED** (old: rules differed between machines; card prefixes missing).
- **Test:** `test_every_key_routes`, `test_new_prefix_needs_route`.

#### Scenario: Known-bad: answers of a new card before its route exists
- **WHEN** a build runs
- **THEN** they are listed as unrouted with their prefix, not applied, and the desk check names the card

### Requirement: A card-level answer becomes a proposal, not a fact
An answer to a card-level question (for example "Is this document Georgian?") SHALL be recorded as the owner's answer and SHALL change data only through a decision record (owner 2026-11-30, Q2).

- **Source:** owner 2026-11-30 "German document should be excluded, …" [S21] (decided in chat after card answers).
- **Mark:** **FIXED** (old: 233 card-level answers unrouted); a proposal, applied on the owner's tap, owner 2026-11-30, Q2.
- **Test:** `test_card_answer_is_not_applied_without_decision`.

#### Scenario: The owner answers "not Georgian" for a document on the script card
- **WHEN** the catalogue is built
- **THEN** the document shows a proposal "tag as other script", and no training set changes until the decision exists

### Requirement: Re-check answers belong to their line
An answer saved on a re-check card SHALL count as the owner's text of the line it re-checks, and the latest owner text wins only among texts saved on the same cut.

- **Source:** register `text_belongs_to_its_cut`; lessons R11.
- **Mark:** **RIGHT**.
- **Test:** `test_recheck_routes_to_line`.

#### Scenario: A re-check answer after an earlier answer on the same cut
- **WHEN** the line's label is resolved
- **THEN** the re-check answer is the owner's text

### Requirement: Old desk keys are translated by a table that is data
On import, each old key SHALL be translated to `<card>/<rest>` by a data table (old key family → card, parts) derived from the ledger's own keys, never from the old routing program; the old key SHALL be kept; an untranslated key SHALL be unrouted with its family and count.

- **Source:** research session review 2026-11-30; added after approval.
- **Mark:** **FIXED** (old: one key shape per card).
- **Test:** `test_old_key_translation`, `test_untranslated_old_keys_listed`.

#### Scenario: Known-bad: an old key family with no translation
- **WHEN** the ledger is imported
- **THEN** its keys are listed as unrouted with the family and its count, never dropped and never guessed

#### Scenario: The new desk
- **WHEN** the new desk page saves an answer
- **THEN** it writes the `<card>/<rest>` key from its first day
