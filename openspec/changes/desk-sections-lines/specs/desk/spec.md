## ADDED Requirements

### Requirement: Every card shows its section
Every card SHALL show, as its first element and shown, a label naming its section exactly as the section buttons name
it. Render SHALL check every card's label, the All side's counts, and per task the line strip of the first section with
two or more cards on the All and the Waiting side (a labelled line opened from each), and say how many strips it
checked. On the home
screen, when the section filter is All, each task button SHALL also show its count in each section on the chosen side
(sections with none left out), in the page's section order.

- **Source:** the owner, 2026-12-17 ("I will see category inside task on the desk? For example, "read a line" could be
  for train of dev or test, I cannot see it"; records/owner_words/2026-12-17-desk-sections-lines.txt).
- **Test:** `test_every_card_shows_its_section`, `test_task_buttons_count_each_section`,
  `test_known_bad_a_card_without_its_section`, `test_render_counts_the_strips_it_checked_and_a_hidden_label_is_named`.

#### Scenario: Known-bad: a card without its section
- **WHEN** a card does not show its section label
- **THEN** `desk render` names the card: "does not show its section"

### Requirement: The lines as numbered buttons
In the one-at-a-time view the page SHALL show above the card a strip of buttons, one per card of the same task in the
shown card's section (the chosen section, or the shown card's own when the filter is All) that the search finds, in
line order (as on the All side), numbered 1 to N, with a heading naming the section, the number labelled of N and the
cut checks apart; a done card SHALL be marked "✓" (labelled), a cut check nobody saved "·" (a check only if the box
looks wrong), a waiting one neither; the marks SHALL follow each save; the shown card's button SHALL be marked as the current one
(`aria-current`) and scrolled into the strip's view. The strip SHALL hold about three rows of buttons and scroll inside
itself. Tapping a button SHALL open that card; a card not on the chosen side SHALL open on the All side; a tap that cannot open
its card SHALL change nothing. The shown card is not kept in the page address (a reload opens the side's first card). A section with
one card of the task SHALL show no strip. The strip is outside the cards and writes nothing to the store.

- **Source:** the owner, 2026-12-17 ("see already labeled rows in one interface with not yet labeled - we have this
  interface with buttons for row number and sign labeled/unlabeled"; the old desk numbered every line of a set, and on
  the real desk 191 of 299 documents have one reading card, so a row per document would mostly be missing).
- **Test:** `test_the_line_strip_marks_each_line_of_the_section`, `test_a_line_button_opens_that_card`,
  `test_known_bad_a_line_strip_without_its_marks`, `test_a_search_narrows_the_strip_and_a_tap_opens_the_tapped_card`,
  `test_a_cut_check_has_its_own_mark`.

#### Scenario: Known-bad: a line strip without its marks
- **WHEN** the line strip marks no labelled line
- **THEN** `desk render` names the task and the card whose strip is wrong

### Requirement: The All side
The switch SHALL be Waiting / Done / All. All SHALL show every card of each task (waiting, done and cut checks) in line
order (by section in the page's order, then by group (document) name, then by chip, as the build numbers chips; never
by status), under the same task buttons, section filter, search, one-at-a-time and list views, each task counting
all its cards; a labelled card SHALL show its saved text, time and Edit as on the Done side, a waiting card its form.
The side SHALL be kept in the page address (`#side=all`). A save that finishes a card on the All side SHALL open the
next waiting card of the task, as on Waiting; a done variant card's picks SHALL do nothing until Edit, as on Done.

- **Source:** the owner, 2026-12-17 ("I want to be able to see already labeled rows in one interface with not yet
  labeled").
- **Test:** `test_the_all_side_counts_and_lists_every_card`, `test_a_save_on_the_all_side_opens_the_next_waiting`,
  `test_known_bad_an_all_side_that_counts_waiting_only`, `test_line_order_does_not_follow_status`.

#### Scenario: Known-bad: an All side that counts waiting cards only
- **WHEN** a task on the All side counts only its waiting cards
- **THEN** `desk render` names the task, the count shown and the cards it has
