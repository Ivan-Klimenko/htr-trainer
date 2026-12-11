## ADDED Requirements

### Requirement: The desk is built by rule from the catalogue
`ghtr desk build` SHALL make every desk document by plain rules from card definitions, the catalogue and the ledger, run every desk check, and print the field-by-field difference to the last live export; `ghtr desk verify EXPORT` SHALL prove the live desk equals the build.

- **Source:** register `desk_is_a_projection` (owner 2026-11-28 "the desk should only be …" [S7]); GOAL.md point 4.
- **Mark:** **RIGHT**.
- **Test:** `test_desk_build_from_catalogue`, `test_desk_verify`.

#### Scenario: Publishing
- **WHEN** the build passes
- **THEN** the agent writes exactly the built files to the live desk; no card is ever edited by hand

#### Scenario: A published desk with one field changed by hand
- **WHEN** `ghtr desk verify` runs on its export
- **THEN** it fails and names the card, item and field

### Requirement: One card per line, one mechanic per kind of card
A line SHALL be answerable on one live card and adjustable on one card; each kind of card SHALL use its one template; a button SHALL have one meaning and none SHALL look pre-chosen.

- **Source:** retired `duplicate_answer_cards` (owner 2026-11-28 "I spend time for that rows twice"), `read_only_views`, `per_card_mechanics` (owner 2026-11-29 "all of subsection have the …" [S8]); lessons C1, C5, R10.
- **Mark:** **RIGHT**.
- **Test:** `test_one_card_per_line`, `test_templates`.

#### Scenario: A line whose cut is stored turned
- **WHEN** the desk is built
- **THEN** it has only its cut card, with the mark, until the cut is fixed or confirmed; then its answer card returns

#### Scenario: Known-bad: one line on two reading cards
- **WHEN** the desk is built
- **THEN** the build fails and names the line and both cards

### Requirement: Every test line says where it stands
A test line SHALL show its state and reason on its card, with a "!" only when a line the owner labelled needs their action; the top of the desk SHALL count lines needing action and lines not yet read.

- **Source:** owner 2026-11-29 "I should see if the …" [S9]; owner 2026-11-29 "if the card was never …" [S10] (relayed); owner 2026-11-30 (old-style set).
- **Mark:** **RIGHT**.
- **Test:** `test_every_test_line_says_where_it_stands`.

#### Scenario: Sections for the sets kept apart
- **WHEN** the desk is built
- **THEN** old-style lines are in "Old-style (kept, not scored)" and every out-of-scope group's lines in "Other scripts (kept, not scored)" under the group's name, from the scope table with no code per group

#### Scenario: Never saved, or saved
- **WHEN** a line was never saved
- **THEN** it is "not yet read" with no "!", counted only there; a saved line shows its ✓ and its saved text, never a prefill

#### Scenario: Held-out lines
- **WHEN** a line is out of the current test
- **THEN** its card shows the reason in the version record's words, and the top of the desk counts them by reason with their population, equal to the record's

#### Scenario: An old-style test line
- **WHEN** the desk is built
- **THEN** it shows "kept apart, not scored; nothing needed" and no "!"

#### Scenario: A labelled line re-cut after its save
- **WHEN** the desk is built
- **THEN** it carries "!" and says what puts it back in the test

### Requirement: Hints shown openly, by the best model, on the current picture
Every reading line SHALL show a hint by the current best model on the line's current picture, names kept apart from the suggested line; a hint made on another picture SHALL show as "being refreshed".

- **Source:** register `hints_open_best_model` (owner 2026-11-25 "I always read the hints …" [S11]), `hint_form`; retired `hidden_hints`, `old_hint_versions`; lessons R4, C6.
- **Mark:** **RIGHT**.
- **Test:** `test_hints_shown_openly_on_the_current_picture`, `test_a_hint_is_shown_exactly_as_read`.

#### Scenario: Hint reads during a freeze
- **WHEN** experiments are frozen
- **THEN** hint reads still run

#### Scenario: A line re-cut after its hint was made
- **WHEN** the desk is built
- **THEN** its hint shows as being refreshed, and a refresh job is listed

### Requirement: Every owner write is logged before it is current
The page SHALL write every owner save first to a log that only grows, then to the current document. A test SHALL click every kind of save on a local copy of the page and count the log writes.

- **Source:** lessons R22, R8 (never test buttons on the live page).
- **Mark:** **RIGHT**.
- **Test:** `test_every_save_is_logged_before_it_is_current` (rendered on a local copy).

#### Scenario: Two saves on one line within a minute
- **WHEN** both are made
- **THEN** both are in the log

### Requirement: Nothing is removed from the desk by description
A card SHALL leave the desk only on the owner's word for that card, named by title and place, and only when it holds no test line, no open line, and every answer is in the ledger.

- **Source:** retired `retire_stale_word_cards` (owner 2026-11-29 "Also please remove the section …" [S12]); lessons C4, R5.
- **Mark:** **RIGHT**.
- **Test:** `test_removal_only_on_the_owners_word_for_that_card`.

#### Scenario: Known-bad: removing a card that holds test lines
- **WHEN** the removal is built
- **THEN** it refuses and names the lines

### Requirement: Lines are named to the owner by their place
Every message or report to the owner that names a desk line SHALL name it by section, group and chip, as of a desk version.

- **Source:** register `rows_named_by_place` (owner 2026-11-28 "Please tell me about the …" [S13]).
- **Mark:** **RIGHT**.
- **Test:** `test_lines_named_by_place`.

#### Scenario: A report about one line
- **WHEN** it is generated
- **THEN** it reads like "Modern-style writing → Modern test → chip 12 (desk v95)"

### Requirement: The page is rewritten last, with render tests
The desk page SHALL be rewritten in the new project as the last step, from these requirements. Render tests SHALL run every card of a built desk through the page's own code. A page with failing render tests SHALL never be published.

- **Source:** GOAL.md point 1 (owner 2026-11-30 "1-3 yes": the page is rewritten too).
- **Mark:** **FIXED**.
- **Test:** `test_render_every_card`.

#### Scenario: A page change that breaks one card's rendering
- **WHEN** the desk is built
- **THEN** the build fails before anything is published

### Requirement: Every card has a free note
Every card SHALL carry a free-form note field, and notes SHALL be read and answered at each check-in.

- **Source:** register `free_note_on_every_card` (owner 2026-10-24 "an option for non-structured free …" [S14]).
- **Mark:** **RIGHT**.
- **Test:** `test_every_card_has_a_note`.

#### Scenario: A card definition without a note field
- **WHEN** the desk is built
- **THEN** the template check fails

### Requirement: Nothing is asked of the teacher
No card SHALL ask anything of the teacher, and her rows SHALL stay as they are.

- **Source:** owner 2026-11-19 "No, I will not ask my teacher again, sorry"; owner 2026-11-28 "Ok, let's keep teachers rows as they are" (register `teacher_pages`).
- **Mark:** **RIGHT**.
- **Test:** `test_nothing_is_asked_of_the_teacher`.

#### Scenario: A card definition addressed to the teacher
- **WHEN** the desk is built
- **THEN** it is refused

### Requirement: The agents never type a reading of handwriting into a label
A label SHALL come only from the owner or from the machine readers; no agent SHALL type its own reading of Georgian handwriting into a label, a test text or a prefill.

- **Source:** the standing rule since 2026-11-01 (an agent reading test lines by eye scored 64.15 against 92.89 on 2026-11-21: not usable as reader or labeller).
- **Mark:** **RIGHT**.
- **Test:** `test_prefills_have_sources`.

#### Scenario: A label whose source is an agent
- **WHEN** any build reads it
- **THEN** it is refused

### Requirement: Card kinds and their writes are data, checked against routing
Each card kind SHALL be data naming its buttons and what each writes (collection, key shape, fields); a button whose save has no route, or a route no button can produce, SHALL fail the build.

- **Source:** research session review 2026-11-30 (the 233 unrouted card-level answers); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_known_bad_button_without_route_and_route_without_button`.

#### Scenario: A new card kind before its route
- **WHEN** the desk is built
- **THEN** it fails and names the button and its key shape

### Requirement: A desk never shrinks silently
A build SHALL print, per section, cards in and out against the previous desk, and SHALL refuse a shrink without a recorded reason.

- **Source:** research session review 2026-11-30 (the rule of test versions); added after approval.
- **Mark:** **FIXED**.
- **Test:** `test_known_bad_shrink_without_a_recorded_reason`.

#### Scenario: Lines leave the catalogue
- **WHEN** the next desk is built
- **THEN** it refuses and names the section and the count

