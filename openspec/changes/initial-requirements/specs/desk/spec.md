## ADDED Requirements

### Requirement: The desk is built by rule from the catalogue
`ghtr desk build` SHALL make every desk document from card definitions plus the catalogue and the ledger, by plain rules; no card SHALL be edited by hand. It SHALL run every desk check and print the difference against the last export of the live desk, field by field. Publishing is the agent's write of exactly those files; `ghtr desk verify EXPORT` SHALL prove that the live desk equals what was built.
Source: register `desk_is_a_projection` (owner 2026-11-28 "the desk should only be the projection and could be rebuilt in any moment with same plain rules"); GOAL.md point 4. Mark: **RIGHT**. Test: `test_desk_build_from_catalogue`, `test_desk_verify`.

#### Scenario: A published desk with one field changed by hand
- **WHEN** `ghtr desk verify` runs on its export
- **THEN** it fails and names the card, item and field

### Requirement: One card per line, one mechanic per kind of card
A line SHALL be answerable on exactly one live card and adjustable on one card. Every reading card SHALL use the one reading template, every word card the word template, every box card the box template. A button SHALL have one meaning, and no button SHALL look pre-chosen.
Source: retired `duplicate_answer_cards` (owner 2026-11-28 "I spend time for that rows twice"), `read_only_views`, `per_card_mechanics` (owner 2026-11-29 "all of subsection have the different mechanics"); lessons C1, C5, R10. Mark: **RIGHT**. Test: `test_one_card_per_line`, `test_templates`.

#### Scenario: Known-bad: one line on two reading cards
- **WHEN** the desk is built
- **THEN** the build fails and names the line and both cards

### Requirement: Every test line says where it stands
A test or test-candidate line SHALL show its state and reason on its card, and a "!" only when it needs the owner's action on a line they labelled. The top of the desk SHALL count the lines needing action and the lines not yet read. Old-style test lines SHALL show "kept apart, not scored; nothing needed".
Source: owner 2026-11-29 "I should see if the lines needs my action, especially if it is a reason for exclude them"; owner 2026-11-29 "if the card was never saved (text value), then it's just unanswered card" (relayed); owner 2026-11-30 (old-style set). Mark: **RIGHT**. Test: `test_line_state_shown`.

#### Scenario: A labelled line re-cut after its save
- **WHEN** the desk is built
- **THEN** it carries "!" and says what puts it back in the test

### Requirement: Hints shown openly, by the best model, on the current picture
Every reading line SHALL show a hint by the current best model, read on the line's current picture, with the language note in the agreed short form. Names SHALL be kept apart from the suggested line. A hint made on another picture SHALL show as "being refreshed", never as a hint. Hint reads MAY always run, even when experiments are frozen.
Source: register `hints_open_best_model` (owner 2026-11-25 "I always read the hints so we should not hide them"), `hint_form`; retired `hidden_hints`, `old_hint_versions`; lessons R4, C6. Mark: **RIGHT**. Test: `test_hint_on_current_picture`, `test_names_apart`.

#### Scenario: A line re-cut after its hint was made
- **WHEN** the desk is built
- **THEN** its hint shows as being refreshed, and a refresh job is listed

### Requirement: Every owner write is logged before it is current
The page SHALL write every owner save first to a log that only grows, then to the current document. A test SHALL click every kind of save on a local copy of the page and count the log writes.
Source: lessons R22, R8 (never test buttons on the live page). Mark: **RIGHT**. Test: `test_page_logs_every_save` (rendered on a local copy).

#### Scenario: Two saves on one line within a minute
- **WHEN** both are made
- **THEN** both are in the log

### Requirement: Nothing is removed from the desk by description
A card SHALL leave the desk only on the owner's word for that card, named by title and place, and only when it holds no test line, no open line, and every answer is in the ledger.
Source: retired `retire_stale_word_cards` (owner 2026-11-29 "Also please remove the section ... it's stale now"); lessons C4, R5. Mark: **RIGHT**. Test: `test_card_removal_guard`.

#### Scenario: Known-bad: removing a card that holds test lines
- **WHEN** the removal is built
- **THEN** it refuses and names the lines

### Requirement: Lines are named to the owner by their place
Every message or report to the owner that names a desk line SHALL name it by section, group and chip, as of a desk version.
Source: register `rows_named_by_place` (owner 2026-11-28 "Please tell me about the rows on the desk the way I could find them next time"). Mark: **RIGHT**. Test: `test_line_place_name`.

#### Scenario: A report about one line
- **WHEN** it is generated
- **THEN** it reads like "Modern-style writing → Modern test → chip 12 (desk v95)"

### Requirement: The page is rewritten last, with render tests
The desk page SHALL be rewritten in the new project as the last step, from these requirements. Render tests SHALL run every card of a built desk through the page's own code. A page with failing render tests SHALL never be published.
Source: GOAL.md point 1 (owner 2026-11-30 "1-3 yes": the page is rewritten too). Mark: **FIXED**. Test: `test_page_render_all_cards`.

#### Scenario: A page change that breaks one card's rendering
- **WHEN** the desk is built
- **THEN** the build fails before anything is published

### Requirement: Every card has a free note
Every card SHALL carry a free-form note field, and notes SHALL be read and answered at each check-in.
Source: register `free_note_on_every_card` (owner 2026-10-24 "an option for non-structured free answer, then just process them"). Mark: **RIGHT**. Test: `test_every_card_has_note`.

#### Scenario: A card definition without a note field
- **WHEN** the desk is built
- **THEN** the template check fails
