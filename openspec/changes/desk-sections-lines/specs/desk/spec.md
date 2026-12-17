## ADDED Requirements

### Requirement: Every card shows its section
Every card SHALL show, at its top, a label naming its section exactly as the section buttons name it. On the home
screen, when the section filter is All, each task button SHALL also show its count in each section on the chosen side
(sections with none left out), in the page's section order.

- **Source:** the owner, 2026-12-17 ("I will see category inside task on the desk? For example, "read a line" could be
  for train of dev or test, I cannot see it"; records/owner_words/2026-12-17-desk-sections-lines.txt).
- **Test:** `test_every_card_shows_its_section`, `test_task_buttons_count_each_section`,
  `test_known_bad_a_card_without_its_section`.

#### Scenario: Known-bad: a card without its section
- **WHEN** a card does not show its section label
- **THEN** `desk render` names the card: "does not show its section"

### Requirement: The document's lines as numbered buttons
In the one-at-a-time view the page SHALL show above the card a row of buttons, one per card of the same task, section
filter and group as the shown card, in chip order, each named by its chip; a done card or cut check SHALL be
marked "✓" (labelled), a waiting one not; the shown card's button SHALL be marked as the current one
(`aria-current`). Tapping a button SHALL open that card; a card not on the chosen side SHALL open on the All side. A
group with one card of the task SHALL show no row. The row is outside the cards and writes nothing to the store.

- **Source:** the owner, 2026-12-17 ("see already labeled rows in one interface with not yet labeled - we have this
  interface with buttons for row number and sign labeled/unlabeled").
- **Test:** `test_the_line_row_marks_each_line_of_the_document`, `test_a_line_button_opens_that_card`,
  `test_known_bad_a_line_row_without_its_marks`.

#### Scenario: Known-bad: a line row without its marks
- **WHEN** the line row marks no labelled line
- **THEN** `desk render` names the task and the card whose row is wrong

### Requirement: The All side
The switch SHALL be Waiting / Done / All. All SHALL show every card of each task (waiting, done and cut checks) in line
order (by section in the page's order, then by document as the build first lists it, then by chip), under the same task buttons, section filter, search, one-at-a-time and list views, each task counting
all its cards; a labelled card SHALL show its saved text, time and Edit as on the Done side, a waiting card its form.
The side SHALL be kept in the page address (`#side=all`). A save that finishes a card on the All side SHALL open the
next waiting card of the task, as on Waiting.

- **Source:** the owner, 2026-12-17 ("I want to be able to see already labeled rows in one interface with not yet
  labeled").
- **Test:** `test_the_all_side_counts_and_lists_every_card`, `test_a_save_on_the_all_side_opens_the_next_waiting`,
  `test_known_bad_an_all_side_that_counts_waiting_only`.

#### Scenario: Known-bad: an All side that counts waiting cards only
- **WHEN** a task on the All side counts only its waiting cards
- **THEN** `desk render` names the task, the count shown and the cards it has
