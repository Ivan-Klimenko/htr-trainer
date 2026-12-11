## ADDED Requirements

### Requirement: Every card asks in plain words, with a label on every field
Every card kind SHALL have its question (`ask`), every button the plain words of what it writes (`says`) and every typed
field its label (`labels`) in desk_cards.toml; the build SHALL refuse a kind without them. The page SHALL show the
question, label every field (`<label for>`), put each button's words beside it (`aria-describedby`) and show the card's
place as section → group → chip N as of vN.

- **Source:** the directive of 2026-12-11 (release 36), relayed by the coordinator: "Labelled fields and plain words:
  what is asked and what each button writes, in plain English for a phone".
- **Test:** `test_every_kind_has_its_question_field_labels_and_button_words`,
  `test_the_page_labels_every_field_and_says_what_each_button_writes`, `test_known_bad_a_card_with_no_label`.

#### Scenario: Known-bad: a card with no label
- **WHEN** the page drops a field's label
- **THEN** `desk render` names the card and the field

### Requirement: The hint stands beside the picture, with its model or its refresh
A reading card SHALL show its hint beside the picture as "hint by <model>" with the text, or "being refreshed"; the
text field SHALL be prefilled by the prefill rule and say where the prefill came from.

- **Source:** the directive of 2026-12-11 (release 36), item 2.
- **Test:** `test_the_hint_says_its_model_or_being_refreshed_and_fills_the_field`.

### Requirement: The cut fix is a box dragged over the line's page
A cut fix card SHALL show the line's page region with the current cut drawn as a box whose four corners and four edges
are dragged by mouse or touch; "Save cut" SHALL write collection `cuts`, key `cutfix/<doc>/<page>/<line>`, fields
`{corners, on_cut}` with four [x, y] corners in whole page pixels, read by the catalogue as saved. A line with no place
on its page SHALL say so and offer the note only.

- **Source:** the directive of 2026-12-11 (release 36), item 3; the old desk's "Adjust the cut" card.
- **Test:** `test_a_mouse_drag_saves_the_dragged_corners`, `test_a_touch_drag_saves_the_dragged_corners`,
  `test_the_saved_corners_become_the_line_cut_through_the_ledger`, `test_a_cut_with_no_place_on_its_page_says_so`,
  `test_a_shrunk_offset_region_drags_in_page_pixels`, `test_steps_move_the_right_sides_of_a_reordered_outline`.

### Requirement: Pick the variant: candidates side by side, one tap
With `--variants H2`, a line not yet read whose two hints sets read its current cut differently SHALL get a choice
card: the candidates side by side, one tap picks, "Neither is right"; the save SHALL be collection `choices`, key
`choice/<doc>/<page>/<line>`, fields `{choice, candidates, on_cut}`, routed as a card question (recorded, never applied
as a label). The kinds table and the routing table are checked both ways.

- **Source:** the directive of 2026-12-11 (release 36), item 4; the owner's "picking the right variant" (2026-12-11).
- **Test:** `test_variants_side_by_side_one_tap_picks`, `test_the_choice_route_both_ways`.

### Requirement: Open and done, with tallies at the top
Every card SHALL be built open or done (done: an answer card saved; a cut fix on the owner's own cut; a document,
script or choice card with a save of its key in the catalogue's ledger); a cut fix with nothing asked stands with its
line. The page SHALL show tallies at the top, the open cards first by section → group → chip, then the done ones; a
card saved on the page SHALL move to done and show what was saved. store.js and its banners are unchanged.

- **Source:** the directive of 2026-12-11 (release 36), item 5.
- **Test:** `test_open_cards_first_then_done_with_tallies`, `test_a_saved_document_or_pick_is_built_done`,
  `test_a_failed_save_goes_back_to_open_and_says_not_saved`, `test_an_unmoved_save_cut_marks_the_cut_checked`.

### Requirement: The page is phone first, light and dark
The page SHALL be one column with no sideways scroll at 390 px wide, in light and dark themes (prefers-color-scheme).

- **Source:** the directive of 2026-12-11 (release 36), item 6.
- **Test:** `test_one_column_no_sideways_scroll_light_and_dark`,
  `test_known_bad_a_page_that_scrolls_sideways_on_a_phone`.

#### Scenario: Known-bad: a page wider than the phone
- **WHEN** a card is wider than 390 px
- **THEN** `desk render` reports that the page scrolls sideways

### Requirement: Render drags every box and taps every variant
`desk render` SHALL render at phone width and check every card of every kind (labels, words, question, place, hint
state, drag box), then drag every cut fix's box and tap every variant with a recording store: each save SHALL route,
name its button's collection and fields, carry exactly the dragged corners and name the choice tapped.

- **Source:** the directive of 2026-12-11 (release 36): "`desk render` checks every card of every kind, including that
  the drag box and the variant tap produce valid records in the headless browser".
- **Test:** `test_render_drags_every_box_and_taps_every_variant`, `test_known_bad_a_drag_that_saves_stale_corners`,
  `test_known_bad_a_variant_tap_that_saves_no_choice`, `test_known_bad_a_cut_fix_with_no_drag_box`,
  `test_the_full_page_on_real_shaped_ids`, `test_known_bad_render_catches_a_dropped_scale_offset_or_a_border`,
  `test_render_reports_its_counts_and_taps_every_choice_once`.

#### Scenario: Known-bad: a drag that saves stale corners
- **WHEN** the page saves the corners the box was built with, not the dragged ones
- **THEN** `desk render` names the card, the saved corners and the corners the drag gives

#### Scenario: Known-bad: a variant tap that saves no choice
- **WHEN** a tap saves a record without its choice
- **THEN** `desk render` names the card

### Requirement: Screenshots of the page for the owner
`ghtr desk screenshots D --out FOLDER` SHALL write phone-width pictures (light and dark) of the top of the page and of
one card of each kind, listed in screenshots.json; FOLDER must not exist.

- **Source:** the directive of 2026-12-11 (release 36).
- **Test:** `test_screenshots_of_the_top_and_one_card_of_each_kind`,
  `test_screenshots_never_inside_the_desk_and_nothing_left_on_a_crash`.
