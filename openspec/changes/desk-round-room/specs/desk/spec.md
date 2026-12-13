## ADDED Requirements

### Requirement: Line pictures in sheets
The build SHALL pack the desk's line pictures into sheets: PNG images of at most 24 line pictures stacked top to bottom
(each at its own size, left-aligned, a white gap between two), named by the sheet's content hash
(`pictures/sheet-<sha256, 20 hex>.png`). A sheet SHALL also close before the next picture would take it past ¾ of the desk's budget a picture
(estimated from the members' own PNG sizes), and a sheet still over that budget once encoded SHALL be split in two, as
often as needed, rather than refused (release 38 fix). Each staying line SHALL keep its sheet of the previous recorded
desk, unless that sheet must split, and a new
line take the first sheet with room, so a line entering or leaving changes only its own sheet (packed afresh when that
would need more than two sheets beyond a fresh packing). Every card that showed a line picture SHALL carry its sheet and the
picture's box in it (x, y, w, h, the sheet's size); each line's own picture hash SHALL be recorded apart at build
(desk.json `line_pictures`, from the line's picture, not by the packing) and checked by render and publish-set. The page
SHALL show exactly that box of the sheet at the picture's shape (a ratio box, no stretch, no neighbour or gap
visible), the sheet placed by pixels from the frame's laid-out width and again when that width changes (release 38 fix:
percentage offsets drifted most of a pixel on tall sheets). Region pictures (the cut fix's page under
the drag box) stay one file each. The page's file cap and the budget SHALL count sheets, naming the counts (sheets, line
pictures, regions, page files). Saves and routes are unchanged.

- **Source:** the proposal (records/owner_words/2026-12-13-desk-round-1.txt, "yes"): the page holds at most 512 files
  and desk v2 used 485 (technical change: the owner sees the same pictures).
- **Test:** `test_line_pictures_are_packed_into_sheets_named_by_content`, `test_the_page_shows_exactly_the_box`,
  `test_the_cap_counts_sheets_and_names_the_counts`, `test_known_bad_a_page_that_shows_the_neighbour`,
  `test_known_bad_two_lines_swap_their_boxes`, `test_a_line_leaving_changes_only_its_own_sheet`,
  `test_sheets_close_at_the_byte_target_and_stay_within_the_budget`, `test_a_sheet_over_the_budget_after_encoding_is_split`,
  `test_sheet_assignment_by_bytes_keeps_staying_lines`, `test_a_short_line_low_on_a_tall_sheet_is_placed_to_the_pixel`,
  `test_known_bad_a_sheet_box_that_is_not_the_line`.

#### Scenario: Known-bad: a page that shows the neighbour
- **WHEN** the page places the sheet without the box's offset
- **THEN** `desk render` names the card whose picture is not its line picture

#### Scenario: Known-bad: a sheet box that is not the line
- **WHEN** a box points at the wrong place of its sheet
- **THEN** `desk render` names the line whose box shows another picture than its own (its hash recorded at build)

### Requirement: The document card shows its document
Each document card SHALL show up to three line pictures of its document from the sheets: the desk's own lines of it,
in the build's order (no new file). A document with no line on the desk SHALL say so; a held document SHALL say that it
is held and looked at as a whole.

- **Source:** the proposal, item 2 ("yes", 2026-12-13).
- **Test:** `test_the_document_card_shows_up_to_three_of_its_lines`, `test_known_bad_a_document_card_without_its_pictures`,
  `test_a_held_document_says_its_lines_are_held`.

#### Scenario: Known-bad: a document card without its pictures
- **WHEN** the page leaves out a document card's pictures
- **THEN** `desk render` names the card and how many of its pictures it shows

### Requirement: Round lines without a cut card
A line on the desk only through a round SHALL get its reading card (and a choice card when the variants differ) but no
cut fix card, so it adds a line picture and no region (its region is not cut); a cut problem is said in the note. A line
counts as on the desk only through a round when its reasons other than its own save are round reasons, or, with no such
reason now, when it came on so in the previous recorded desk: its own save never gives it a cut card. A choice card the
previous desk had stays after the line's reading is saved, done ("the reading was saved"); a line read before gets
none, as before. A line on the desk for any
other reason keeps its cut fix card; a round line whose cut is stored turned (no reading card until the cut is fixed)
keeps its cut fix card. Hints may hold more lines than the desk's scope (a pool read for choosing a round); a scope line
missing from the hints is shown "being refreshed" and listed for a refresh, as before.

- **Source:** the proposal, item 3 ("yes", 2026-12-13); the coordinator (a pool of about 3,050 lines read, a round of
  200).
- **Test:** `test_a_round_only_line_gets_its_reading_card_and_no_cut_card`,
  `test_a_saved_reading_on_a_round_line_keeps_its_choice_card_done`,
  `test_a_round_line_keeps_no_cut_card_after_its_save_and_after_its_round`,
  `test_hints_wider_than_the_scope_and_a_small_round`, `test_the_round_on_real_shaped_ids_with_wider_hints`.

### Requirement: Render checks every picture
`desk render` SHALL check every line's box once (the sheet's pixels in the box against the line's own recorded hash),
picture the node in place at its own size in a wide window and compare the shown pixels with the box (no neighbour
row), check every picture frame's shape, offset and the sheet's height at phone width within 0.5 px (under the 8 px white
gap, so no neighbour can show), and check every document card's pictures the same way. It
reports its counts. `desk screenshots` still works.

- **Source:** the proposal, item 4 ("yes", 2026-12-13).
- **Test:** `test_render_checks_every_box_and_every_document_picture`, `test_known_bad_a_squashed_sheet_inside_the_card`,
  the known-bad tests above.
