## ADDED Requirements

### Requirement: A dragged handle moves exactly its own corners
On a cut fix's box, a pointer pressed where handles overlap SHALL grab the handle whose drawn centre is nearest to it, so
a handle pressed at its centre is always the one dragged. A dragged corner handle SHALL move exactly that corner, and an
edge handle exactly its side's two corners, in the saved record in the card's own corner order; the other corners SHALL
be saved as the card had them. `desk render`'s expectation SHALL be the same rule.

- **Source:** the coordinator's directive of 2026-12-12 (0.2.76 on the real desk: 20 render problems, all cut-fix drags
  on thin lines, where corners 0 and 3 lie about 13 CSS pixels apart under 14-pixel handles).
- **Test:** `test_each_handle_moves_its_own_corners_on_real_outlines`, `test_render_passes_the_real_outlines`,
  `test_a_touch_drag_on_a_thin_line_moves_its_own_corner`.

#### Scenario: A thin line's top-left corner
- **WHEN** the owner presses the top-left handle of a line about 13 CSS pixels tall at its centre and drags it
- **THEN** the saved record moves corner 0 and no other corner

### Requirement: The illegible mark is ⁇, never a silent ??
A card whose text is a line's reading (a save to `answers`) SHALL offer a ⁇ button that types ⁇ (U+2047) at the
cursor and SHALL ask for ⁇ in its words ("Write ⁇ where a letter cannot be read (the ⁇ button types it)."). The page
SHALL never rewrite the owner's text silently: when a reading about to be saved holds two or more "?" in a row, the card
SHALL ask first, in plain words, with two buttons: "?? = letters I can't read (save as ⁇)", which saves every such run
as one ⁇, and "real question marks (save as typed)", which saves the text as typed. The record SHALL keep the text as
finally chosen and add the field `question_marks` naming the choice. A single "?" SHALL never ask; a message to Claude
is the owner's words and SHALL be saved as typed. `desk render` SHALL drive the question on one reading card and report
a "??" saved without asking.

- **Source:** the coordinator's directives of 2026-12-12, item 2 and "??: ask, never convert silently" (handwritten
  letters can hold real double question marks; the transcription convention is the owner's); the old desk's "? word"
  button.
- **Test:** `test_the_doubt_button_types_the_mark`, `test_double_question_marks_ask_and_either_choice_is_saved`,
  `test_render_drives_the_question_once`, `test_known_bad_a_silent_conversion_is_caught`,
  `test_an_edit_while_asked_drops_the_question_and_asks_again`,
  `test_the_doubt_button_by_touch_keeps_the_field_and_types_as_typing`.

The answer SHALL apply only to the text that was asked about: a text changed before the choice makes the choice save
nothing, typing drops the question, and the next Save asks again. The ⁇ button SHALL keep the focus and selection in
the field on a phone (no focus change on its press), type the mark at the cursor (at the end of a field never focused)
and fire the field's input event. The unreadable choice says that each run is saved as one ⁇.

#### Scenario: Known-bad: a silent conversion
- **WHEN** the page saves "??" as ⁇ without asking
- **THEN** `desk render` reports the reading's "??" as saved without asking

### Requirement: The hint names the hints' own model in plain words
The hint and the prefill SHALL name the model that made the hints, from the hints record: a soup as "<soup name>
(average of N card X models)" (the card when all members share one, from their training results), a trained run as
"<run name> (a card X model)", else the model's name with the hints' name.

- **Source:** the coordinator's directive of 2026-12-12, item 3 ("hint by qwen3vl-8b-lora" named the base model).
- **Test:** `test_the_hint_names_the_soup_and_its_members`, `test_the_hint_names_a_training_run_and_its_card`.

### Requirement: The owner's text is saved and read in NFC only
The page SHALL save a reading's text in NFC (canonical composition only: never NFKC, never a case change). Where the
catalogue takes an owner text, a text that is not NFC SHALL be normalised to NFC and the text entry SHALL say so
(`normalised`); nothing else in the text changes.

- **Source:** the project's hard rule (NFC only; never casefold, upper or NFKC on Georgian text); the second reading of
  3ff7101..fb5a79c, finding 3.
- **Test:** `test_the_reading_is_saved_in_nfc`, `test_the_catalogue_reads_owner_text_in_nfc_and_says_so`.
