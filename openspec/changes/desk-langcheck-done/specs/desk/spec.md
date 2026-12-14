## ADDED Requirements

### Requirement: Language assets are registered inputs, never pickles
The lexicon, the character language model and the confusion table SHALL be registered by `ghtr desk asset register
--kind lexicon|lm|confusions --name N --file F --licence L --owner-words W`: the file is copied into the data
root's `lexicons` input (written once; the same bytes again are accepted, other bytes under its name refused) and its
record is written once, with the file's sha256, its licence and the owner's words (a lexicon in `lexicons.toml` as
before, the model and the table in `language.toml`). The file is checked before anything is written: a lexicon as
`word<TAB>count` in NFC, the model as the plain table below, the table as letters and blocks of `written`, `read` and
a count. A load SHALL re-hash the file against its record and refuse a changed file, an unlisted name, a record
without a licence or without the owner's words.
`ghtr desk asset lm-convert --pickle P --out O` SHALL convert the old project's character model once into a plain
SQLite table (each context with its total, its number of distinct next characters and its next-character counts;
the order, the vocabulary size and the pickle's sha256 in a meta table). The pickle is read by a restricted reader
that allows the old model's class name only (mapped to an empty holder, never its code) and the plain containers;
any other global in the pickle is refused by name and nothing is written; a file that is not a readable pickle
(truncated, corrupt, not a pickle) is refused by name as "not a readable pickle" and nothing is written. ghtr never
loads a pickle otherwise.
`ghtr desk asset channel-build --hints H --name N --owner-words W` SHALL fit the recognizer's confusion table from
pairs of the owner's reading (the catalogue's owner text on the line's current cut, from the ledger or the owner's
dated words) of each training or validation line, never a test line, and H's reading of the same cut, skipping a
reading with ⁇: one Levenshtein alignment per pair, each run of neighbouring edits one block `written → read` (an
empty side as ""), counted per block; blocks of at most one letter a side are `letters`, longer ones `blocks`. The
table is written to `output/desk-channel/N/N.json` and registered as a confusions asset, its record naming H (name and
sha256), the number of pairs and their line ids. The confusion table's "∅" (the old table's empty side) SHALL be read
as "".

- **Source:** the owner, 2026-12-13 (proposal desk-langcheck-done, A.1;
  records/owner_words/2026-12-13-desk-langcheck-done.txt).
- **Test:** `test_assets_register_once_with_sha256_licence_and_words`, `test_known_bad_a_changed_asset_is_refused`,
  `test_the_old_model_converts_to_a_plain_table_with_the_same_scores`,
  `test_known_bad_a_pickle_with_another_global_is_refused`,
  `test_the_channel_is_fitted_from_owner_readings_of_training_lines`,
  `test_notes_of_another_type_and_unread_pickles_are_refused_by_name` (review of release 39, findings 1 and 4).

#### Scenario: Known-bad: a pickle that names another global
- **WHEN** the pickle given to `lm-convert` names any global other than the old model's class and the plain containers
- **THEN** the conversion is refused, naming the global, and no table is written

### Requirement: The language check of a hints set
`ghtr desk langcheck --hints H [--variants V] --lexicon N --lm N --confusions N --name L` SHALL write
`output/desk-langcheck/L/langcheck.json`: for every line of the hints, the hint split into tokens (a run of letters
and digits holding a letter is a word, since the models read digits for letters; punctuation, digit runs and a run
holding ⁇ are kept apart and never checked), each word's dictionary count and flag (`unknown`: count 0; `known`
otherwise; the count is kept in the file and never shown as "rare": review of release 39, a floor of 5 flagged 79 % of
the lexicon's forms), for an unknown word up to 3 known words (at or over the lexicon's floor of 5) its letters could
hide (reached by at most two of the recognizer's confusion swaps from the table, a swap from or to nothing included,
edit distance ≤ 2, ranked by the swaps' log-probability plus 0.3 × log count), each with its count and its swaps; the
model's score of the line in bits per character; and, where the second hints set reads the line apart, the same for
its reading. Words are looked up as written (NFC), never case-mapped. The page's words for an unknown word are "not a
known word", never "wrong". The file records the inputs' names and sha256.

- **Source:** the owner, 2026-12-13 (proposal A.2).
- **Test:** `test_the_language_check_flags_words_and_finds_hidden_words`,
  `test_known_bad_a_candidate_out_of_the_channel_or_too_far`, `test_the_language_check_on_real_shaped_lines`,
  `test_empty_marks_and_digits_in_the_table_restore_letters`.

### Requirement: Claude's notes on a line, an input file
`desk build --langcheck L [--notes FILE]` SHALL put the language check on the reading cards with a hint (test reading
cards too), and a note per line from FILE (`{"notes": [{"line", "proposed", "meaning", "by"}]}`, `line` a line id of
the language check). A note SHALL be refused by name when its line is not in the language check, its `by` is empty,
its proposed reading is not NFC or holds a letter that is not Georgian (Georgian letters, spaces, digits, punctuation
and ⁇ only), its meaning is empty, or any of `line`, `by`, `meaning`, `proposed` is not a string ("… is not a string").
The build SHALL refuse a language check made from other hints than its own (by name and sha256) and SHALL record the
language check's and the notes file's sha256 among its inputs. A note shown on no card (its line has no reading card
with the hint it was made on) SHALL be listed: the count and the first 10 line ids in build.json (`notes`: given,
shown, not shown, first not shown) and in the build's report. The page's embedded data SHALL hold no "<" (each written
as \u003c), so no text in a note or a reading can end or comment out its script.

- **Source:** the owner, 2026-12-13 (proposal A.3).
- **Test:** `test_notes_are_checked_and_recorded`, `test_known_bad_a_language_check_of_other_hints`,
  `test_a_note_with_markup_keeps_the_page`, `test_notes_of_another_type_and_unread_pickles_are_refused_by_name`,
  `test_notes_on_no_card_are_listed` (review of release 39, findings 2, 3 and 6).

### Requirement: The language check block on the card
A reading card with a language check SHALL show under its hint "Language check (text only, not the picture)", each
flagged (unknown) word with its closest known words and their counts ("not a known word"; never "rare"), "✓ other
words are known" when some words are flagged, only "✓ every word is known" when none is, and "no word to check" when
the hint holds no word (only ⁇, digits or punctuation). A card with a note SHALL show
"Proposed: …", "Meaning: …" and a "Use proposed" button that puts the proposal into the text box; nothing is saved
until "Save text". `desk render` SHALL report a card that does not show its block, its flagged words or its proposal.

- **Source:** the owner, 2026-12-13 ("let "use proposed" be the button, and let it looks the way you described").
- **Test:** `test_the_block_shows_flags_proposal_and_use_proposed_fills_the_box`,
  `test_known_bad_a_card_without_its_language_check`.

#### Scenario: Known-bad: a card without its language check
- **WHEN** the page leaves out a card's language check block or its proposal
- **THEN** `desk render` names the card and what it does not show

### Requirement: Which text a reading save started from
A save to answers SHALL record `started_from`: "proposed" after "Use proposed", "hint" when the text box was filled from
the hint, "typed" when it was empty or emptied before typing or filled from the owner's earlier text ("variant" is kept for
a box filled from the second reading; this page has no such fill). Earlier saves without the field SHALL stay valid everywhere: sync, the ledger, the
export check and verify. Every save route is unchanged.

- **Source:** the owner, 2026-12-13 (proposal C).
- **Test:** `test_a_reading_save_says_which_text_it_started_from`, `test_an_old_save_without_started_from_stays_valid`.

### Requirement: Waiting and Done
The home screen SHALL show one switch, "Waiting N" and "Done M" (N: open cards, M: done cards and cut checks, under the
section filter and the search), and the same task buttons, section filter, one-at-a-time and list views on both sides,
each task counting the chosen side's cards. The side SHALL be kept in the page address (`#side=done`); "Show done"
goes (`#view=done` opens the Done side). The Done side SHALL show the done cards newest save first; each card the
saved text, the save time in the owner's local time, the letters changed from the hint marked, and "Edit", which opens
the card's form again; a new save is a new record and the earlier one is kept. A cut check nobody saved says "a check
to make only if the box looks wrong" (no save time) and stays beside its line's card; a document card's time is its
script save's alone; a done choice card's picks do nothing until Edit is open. The save trace SHALL skip only the
Done side's Edit button and name any other hidden button (review of release 39). A search box (a line's name, or a text on
its card) SHALL narrow both sides; it is matched as typed, never case-mapped.

- **Source:** the owner, 2026-12-13 ("could we organize done cards the same way as waiting for the labeling").
- **Test:** `test_the_switch_counts_each_side_and_the_address_keeps_it`,
  `test_done_shows_newest_first_with_time_changes_and_edit`, `test_edit_then_save_keeps_both_records`,
  `test_search_narrows_both_sides`, `test_known_bad_done_in_build_order`,
  `test_done_side_words_for_checks_documents_and_choices`, `test_known_bad_a_hidden_save_button_is_named`.

#### Scenario: Known-bad: Done in the build's order
- **WHEN** the Done side lists its cards in the build's order instead of newest save first
- **THEN** the test names the first card out of order

## MODIFIED Requirements

### Requirement: The desk opens on its tasks, each with its open count
The page SHALL open on a home screen listing the tasks: Read a line (read, recheck, testread), Fix a cut (cutfix),
Document (document), Pick the variant (choice) and Messages (msg), in that order. Each task but Messages SHALL show its
number of cards on the chosen side (Waiting: open; Done: done and cut checks); a task with none SHALL show 0 and not be
a button. Messages is always a button. Done cards SHALL be hidden on the Waiting side and listed on the Done side under
the same section filter. Counts SHALL follow saves made on this visit.

- **Source:** the owner, 2026-12-13 (desk-organize, item 1; desk-langcheck-done, D: "Show done" replaced by the switch).
- **Test:** `test_home_lists_the_tasks_with_their_open_counts`, `test_counts_follow_a_save_and_done_shows_on_request`,
  `test_known_bad_a_task_count_that_counts_done_cards`.

### Requirement: Render saves every card by its own button, the pointer on every card shape
`desk render` SHALL render at phone width and check every card of every kind (labels, words, question, place, hint
state, drag box), then save every cut fix, every variant and every document card, and walk every task, with a
recording store: each save SHALL route, name its button's collection and fields, carry exactly the corners shown and
name the choice tapped. The pointer (a real drag, tap or walk step) SHALL act on the first 3 cards of each card shape:
a cut fix's status, where its first corner lies on the box, a turned box, a thin box (under two handles tall as shown),
a first corner near its picture's edge and a line picture or none; a variant card's status, candidate count, pictures,
language check and section; a document card's status, picture count (0, 1, 2, 3 or more) and a held document; within
each task, a walk step's kind, section, prefill or none, language check or none, region, candidates and pictures; the
first variant card with every candidate and "Neither is right". Every other card SHALL be saved by its own button
inside the page and checked the same way; before each such press, the button (and each field filled) SHALL be shown,
in the window, under no other element at its centre, not pointer-events:none and not disabled (or read-only); a card
whose button is not so is named. Every owner control of every card (each pick button and "Neither is right", each kind's buttons, "Use proposed", the
⁇ button, the cut fix's step buttons, its handles (centred on its picture) and fields; Edit on the Done side) SHALL be
checked the same way without pressing, and SHALL be on the card; a control at under 0.1 opacity is not visible. A
batch SHALL stop after 3 missed saves and say so. The drag SHALL move the first
corner towards the box's middle, expect the corner the page holds on its picture, and measure the handle again after
the save; the first drag of a render is followed by one drag outwards past the picture's edge, whose saved corner
must be held on the picture. A save SHALL be waited for 30 seconds; every save's latency is recorded and a save over
5 s listed in render.json and named as a problem. A render with cut fixes on page regions and no outward drag is a
problem. Every line's sheet box SHALL be pixel-checked once (the frames whole in the window pictured
in one shot, below the page's sticky bars), the document cards' pictures on the first 3 cards of each picture count;
on every card each picture's box SHALL be its line's box and its picture its box's sheet, and every frame's shape is
checked. A variant card with no pick button in the walk is a problem, never skipped. render.json SHALL record the
seconds of the cards, the walk and the pictures.

- **Source:** the directive of 2026-12-11 (release 36); the real desk of 2026-12-13 (release 39 fix: turned round
  lines, four saves missed on the shared server, 1,333 cards in ~75 minutes; the coordinator: "trace saves on a sample
  per kind + every distinct card shape"); the second reader of 0a77c6e (2026-12-14: every card clickable).
- **Test:** `test_the_drag_goes_inwards_and_expects_the_pages_own_hold`, `test_the_page_keeps_a_corner_on_its_picture`,
  `test_a_slow_save_still_reaches_the_store`, `test_render_acts_by_pointer_on_a_sample_and_checks_every_save`,
  `test_every_card_shape_gets_the_pointer`, `test_known_bad_a_wrong_step_late_in_a_task_is_named`,
  `test_known_bad_unclickable_buttons_outside_the_sample_are_named`, `test_every_walk_shape_gets_pointer_steps`,
  `test_card_shapes_tell_thin_edge_held_and_language_check_apart`,
  `test_known_bad_a_batch_of_missed_saves_stops_and_slow_saves_are_listed`, `test_a_save_over_five_seconds_is_listed`,
  `test_known_bad_a_page_that_lets_a_corner_off_its_picture`, `test_known_bad_a_document_picture_of_another_line_or_sheet`,
  `test_known_bad_a_variant_card_with_no_candidate_button_in_the_walk`, `test_known_bad_every_control_of_every_card_is_checked`,
  `test_known_bad_a_control_gone_and_a_hidden_edit_on_the_done_side`, `test_known_bad_a_save_over_five_seconds_is_a_problem`,
  `test_known_bad_no_outward_drag_is_a_problem`.

#### Scenario: Known-bad: a button outside the pointer sample that cannot be pressed
- **WHEN** a Save button on a card past the pointer sample of its shape is hidden, pointer-events:none or covered
- **THEN** render names the card and why its button is not clickable

#### Scenario: Known-bad: a control render does not press, hidden or covered
- **WHEN** an overlay covers a cut fix's picture, or a second pick, "Neither is right" or "No text on this picture" is
  hidden on a card outside the pointer sample
- **THEN** render names the card and the control

## RENAMED Requirements
- FROM: `### Requirement: Render drags every box and taps every variant`
- TO: `### Requirement: Render saves every card by its own button, the pointer on every card shape`
