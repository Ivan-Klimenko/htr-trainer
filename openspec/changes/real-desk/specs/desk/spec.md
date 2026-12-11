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
cursor, and SHALL say in plain words that typed "??" is saved as ⁇; the page SHALL save any run of two or more question
marks in that text as one ⁇, so "??" never reaches the ledger, the catalogue or a label. A message to Claude is the
owner's words and SHALL be saved as typed.

- **Source:** the coordinator's directive of 2026-12-12, item 2; the project's convention (⁇ or ignore, never a guess);
  the old desk's "? word" button.
- **Test:** `test_the_doubt_button_types_the_mark_and_question_marks_save_as_it`.

### Requirement: The hint names the hints' own model in plain words
The hint and the prefill SHALL name the model that made the hints, from the hints record: a soup as "<soup name>
(average of N card X models)" (the card when all members share one, from their training results), a trained run as
"<run name> (a card X model)", else the model's name with the hints' name.

- **Source:** the coordinator's directive of 2026-12-12, item 3 ("hint by qwen3vl-8b-lora" named the base model).
- **Test:** `test_the_hint_names_the_soup_and_its_members`, `test_the_hint_names_a_training_run_and_its_card`.
