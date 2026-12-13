## ADDED Requirements

### Requirement: The desk opens on its tasks, each with its open count
The page SHALL open on a home screen listing the tasks: Read a line (read, recheck, testread), Fix a cut (cutfix),
Document (document), Pick the variant (choice) and Messages (msg), in that order. Each task but Messages SHALL show its
number of open cards; a task with no open card SHALL show 0 and not be a button. Messages is always a button. Done cards
SHALL be hidden until "Show done (N)" (N: the cards with nothing asked: done, and cut checks to make only if a box looks
wrong), which lists them under the same section filter. Counts SHALL follow saves made on this visit.

- **Source:** the owner, 2026-12-13 ("yes to all" to the proposal: "1. task buttons with counts on the home screen,
  done hidden until "show done""; records/owner_words/2026-12-13-desk-organize.txt).
- **Test:** `test_home_lists_the_tasks_with_their_open_counts`, `test_counts_follow_a_save_and_done_shows_on_request`,
  `test_known_bad_a_task_count_that_counts_done_cards`.

#### Scenario: Known-bad: a task count that counts done cards
- **WHEN** the page counts a task's done cards as open
- **THEN** `desk render` names the task, the section, the count shown and the open cards it has

### Requirement: A section filter narrows every task
The home screen SHALL show a row of section buttons (All, then each section with cards other than Messages, by its
name, in the page's section order). The chosen section SHALL narrow every task's count and its cards, and combine with
the chosen task. The choice SHALL be kept in the page address (`#task=…&section=…`, `&list=1` for the list view) so a
reload keeps it; it writes nothing to the store.

- **Source:** the owner, 2026-12-13, item 2 ("a section filter (Test, Training, Validation, Documents) combined with
  any task").
- **Test:** `test_a_section_narrows_every_task_and_a_reload_keeps_it`.

### Requirement: One card at a time
Tapping a task SHALL open its first open card (in the build's order, under the section filter) with "‹ Tasks" and
"N of M" (M: the task's open cards when it was opened). A save that moves the card to done SHALL open the next open card
of the task; a note save, or a save that does not finish the card, SHALL stay on the card. After the last card the page
SHALL say "All done in this task" with the way back. "‹" and "Skip ›" SHALL move to the nearest still-open card
before or after without saving (Skip past the last card: the first still-open card other than this one; each enabled
while there is one), the new card's heading taking the focus and "N of M" announced; a card skipped and still open SHALL come back after the last card, before "All done in this task".
A "List" switch SHALL show the task's cards still open at once, and an "All cards" view (`#view=all`) the whole desk
as one list (open, then done, then messages).

- **Source:** the owner, 2026-12-13, item 3 ("one card at a time: Save opens the next card, "3 of 14" and back, a list
  view as a switch").
- **Test:** `test_one_card_at_a_time_save_opens_the_next`, `test_a_note_stays_and_the_end_says_all_done`,
  `test_the_list_switch_shows_the_task_at_once`, `test_a_skipped_card_comes_back_before_the_end`,
  `test_known_bad_a_save_that_does_not_open_the_next_card`,
  `test_skip_wraps_past_the_last_card_and_a_cut_with_no_place_is_no_dead_end`,
  `test_the_list_shows_only_the_still_open_cards`, `test_steps_move_the_focus_and_the_position_is_announced`.

#### Scenario: Known-bad: a save that does not open the next card
- **WHEN** a save moves the card to done but the page stays on it
- **THEN** `desk render` names the task and the card it stopped on

### Requirement: One card per document
The build SHALL make one `document` card per document in place of its doctag and script cards: the script question
(Georgian / Not Georgian) and the tag fields on one card. Each button SHALL save exactly as before: Georgian / Not
Georgian → `taps`, key `script/<doc>`, record kind `script`; Save tag → `tags`, key `doctag/<doc>`, record kind
`doctag`; Save note → `notes`, key `doctag/<doc>`. The card SHALL be done when a save of `script/<doc>` is known (the
ledger, or this visit); a tag stays optional and does not finish the card, and the latest saved tag is a line on the
card ("saved tag: <tag> = <value>"). desk_cards.toml's `document` kind names, on
each button, the card its key uses; every button card SHALL have a route. A desk built over a previous version whose
documents had doctag and script cards SHALL count them as merged into the document card, not as a shrink.

- **Source:** the owner, 2026-12-13, item 4 ("one card per document (kind + script together, 166 cards instead of
  332)").
- **Test:** `test_one_document_card_saves_both_keys_as_before`, `test_a_document_is_done_when_its_script_is_known`,
  `test_a_desk_over_the_old_document_cards_counts_them_merged`, `test_known_bad_a_document_save_under_a_new_key`,
  `test_a_document_card_shows_its_saved_tag`.

#### Scenario: Known-bad: a document save under a new key
- **WHEN** the page saves the script tap as `document/<doc>`
- **THEN** `desk render` names the card and the key that does not route

### Requirement: Render walks the tasks
`desk render` SHALL also open the home screen, tap every section and check every task's count against the open cards the
build gives that task and section; walk each task one card at a time to its end, saving each card with its finishing
button (N of M right at each step, the next card opened after each save); and save on every document card (the script
tap and a tag, each under its key as above). `desk screenshots` SHALL add the home screen in both themes.

- **Source:** the owner, 2026-12-13 (the proposal: "It goes through the usual steps (tests first, review, the same
  browser check with every card opened)").
- **Test:** `test_render_walks_every_task_and_checks_every_count`, `test_screenshots_add_the_home_screen`.

### Requirement: The page's title is the page's own
The build SHALL write the page's `<title>` from records/desk_page.toml's `title`, else the desk page's title on the
owner's link ("Georgian HTR Desk", the artifact's title since 2026-11-29), so the host's title rule leaves index.html as
built. `ghtr desk page set` takes `--title`.

- **Source:** publishing desk v1 (2026-12-13): the host set `<title>` to the artifact's title, so index.html differed
  from the build by its title alone (technical change).
- **Test:** `test_the_page_title_is_the_page_record_s`.

### Requirement: The publish set keeps within the page's file cap
publish.json SHALL carry `cap` (512) and `remove_per_call` (beside `calls`): the files the newest recorded version has
and the build does not go with the last call (index.html's), so the page changes only after what it shows is there;
when the old and new files together would pass the cap, as many as the cap needs go with the first call. publish-set
SHALL refuse, naming the counts, when the page's files after any call would still pass the cap. The build SHALL refuse
a desk whose page files (its pictures and the three page files) pass the cap, before any render.

- **Source:** publishing desk v1 (2026-12-13): the host refused a call with "manifest exceeds 512 entries, the most one
  version of this artifact may hold" (technical change); the second reader, 2026-12-13 (findings 2–4).
- **Test:** `test_the_publish_set_names_the_cap_and_refuses_past_it`,
  `test_the_publish_set_removes_with_the_last_call_when_the_cap_allows`,
  `test_the_publish_set_removes_first_only_what_the_cap_needs`,
  `test_a_desk_with_more_files_than_the_page_holds_is_refused_at_build`.

## MODIFIED Requirements

### Requirement: Open and done, with tallies at the top
As before, but a document card replaces the doctag and script cards: it is done when a save of `script/<doc>` is in the
catalogue's ledger. The tallies and the open-then-done list stand in the "All cards" view.

- **Source:** the owner, 2026-12-13, items 1 and 4.
- **Test:** `test_open_cards_first_then_done_with_tallies`, `test_a_saved_document_or_pick_is_built_done`.
