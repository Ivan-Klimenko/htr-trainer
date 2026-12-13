## ADDED Requirements

### Requirement: Language assets are registered inputs, never pickles
The lexicon, the character language model and the confusion table SHALL be registered by `ghtr desk asset register
--kind lexicon|lm|confusions --name N --file F --licence L --source owner_words:W`: the file is copied into the data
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
any other global in the pickle is refused by name and nothing is written. ghtr never loads a pickle otherwise.

- **Source:** the owner, 2026-12-13 (proposal desk-langcheck-done, A.1;
  records/owner_words/2026-12-13-desk-langcheck-done.txt).
- **Test:** `test_assets_register_once_with_sha256_licence_and_words`, `test_known_bad_a_changed_asset_is_refused`,
  `test_the_old_model_converts_to_a_plain_table_with_the_same_scores`,
  `test_known_bad_a_pickle_with_another_global_is_refused`.

#### Scenario: Known-bad: a pickle that names another global
- **WHEN** the pickle given to `lm-convert` names any global other than the old model's class and the plain containers
- **THEN** the conversion is refused, naming the global, and no table is written

### Requirement: The language check of a hints set
`ghtr desk langcheck --hints H [--variants V] --lexicon N --lm N --confusions N --name L` SHALL write
`output/desk-langcheck/L/langcheck.json`: for every line of the hints, the hint split into tokens (letter runs are
words; punctuation, digits and a run holding ⁇ are kept apart and never checked), each word's dictionary count and
flag (`unknown`: not in the lexicon; `rare`: under the lexicon's floor of 5; `known`), for an unknown or rare word up
to 3 known words its letters could hide (reached by at most two of the recognizer's confusion swaps from the table,
edit distance ≤ 2, ranked by the swaps' log-probability plus 0.3 × log count), each with its count and its swaps; the
model's score of the line in bits per character; and, where the second hints set reads the line apart, the same for
its reading. Words are looked up as written (NFC), never case-mapped. The page's words for an unknown word are "not a
known word", never "wrong". The file records the inputs' names and sha256.

- **Source:** the owner, 2026-12-13 (proposal A.2).
- **Test:** `test_the_language_check_flags_words_and_finds_hidden_words`,
  `test_known_bad_a_candidate_out_of_the_channel_or_too_far`, `test_the_language_check_on_real_shaped_lines`.

### Requirement: Claude's notes on a line, an input file
`desk build --langcheck L [--notes FILE]` SHALL put the language check on the reading cards with a hint (test reading
cards too), and a note per line from FILE (`{"notes": [{"line", "proposed", "meaning", "by"}]}`, `line` a line id of
the language check). A note SHALL be refused by name when its line is not in the language check, its `by` is empty,
its proposed reading is not NFC or holds a letter that is not Georgian (Georgian letters, spaces, digits, punctuation
and ⁇ only), or its meaning is empty. The build SHALL refuse a language check made from other hints than its own (by
name and sha256) and SHALL record the language check's and the notes file's sha256 among its inputs.

- **Source:** the owner, 2026-12-13 (proposal A.3).
- **Test:** `test_notes_are_checked_and_recorded`, `test_known_bad_a_language_check_of_other_hints`.

### Requirement: The language check block on the card
A reading card with a language check SHALL show under its hint "Language check (text only, not the picture)", each
flagged word with its closest known words and their counts ("not a known word" or "rare word (N)"), "✓ other words
are known" when some words are flagged, and only "✓ every word is known" when none is. A card with a note SHALL show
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
goes (`#view=done` opens the Done side). The Done side SHALL show the cards newest save first; each card the saved
text, the save time in the owner's local time, the letters changed from the hint marked, and "Edit", which opens the
card's form again; a new save is a new record and the earlier one is kept. A search box (a line's name, or a text on
its card) SHALL narrow both sides; it is matched as typed, never case-mapped.

- **Source:** the owner, 2026-12-13 ("could we organize done cards the same way as waiting for the labeling").
- **Test:** `test_the_switch_counts_each_side_and_the_address_keeps_it`,
  `test_done_shows_newest_first_with_time_changes_and_edit`, `test_edit_then_save_keeps_both_records`,
  `test_search_narrows_both_sides`, `test_known_bad_done_in_build_order`.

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
