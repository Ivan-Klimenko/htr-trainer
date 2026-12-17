# Release 40: the second reader's findings (2026-12-17)

An independent review of 81a96fc from a fresh clone (a subagent that did not write the change, given the tests and the
code). It ran the new and neighbouring desk tests (39 + 98 passed) and probed the page; no HIGH finding. The slot
moving, saves, the next card after a save, the Done order, back / forward and `#side=all` held in its probes.

Before the fixes, the line row was widened on the author's own preview of the real desk (191 of 299 documents have one
reading card, so a row per document was mostly missing): the row became a strip of every line of the task in the shown
card's section, numbered 1 to N, scrolling inside a box about three rows high (requirement renamed "The lines as
numbered buttons"). The tests for it were written before the code, in the same working tree; one commit holds both.

| # | Finding | Fix | Caught by |
|---|---|---|---|
| M1 | A line tap with a search typed opened another card and switched to All | The strip holds only what the search finds; `jump` goes to All only for a card the search finds, else nothing changes | `test_a_search_narrows_the_strip_and_a_tap_opens_the_tapped_card` |
| M2 | Page and render ranked documents by first appearance (open part first), so the order followed status and render could fail on a correct page | One order everywhere: section, group by name, chip (as `place_cards` numbers chips) | `test_line_order_does_not_follow_status` |
| L1 | Render checked the row on All only, one section, no count | Render checks the strip on All and on Waiting (a labelled line opened from each, `#side=all` required) and reports "line strips checked" | `test_render_counts_the_strips_it_checked_and_a_hidden_label_is_named` |
| L2 | The section check compared text only | The label must be the card's first element and shown | the same test (the label hidden by CSS is named) |
| L3 | A cut check nobody saved showed ✓ "labelled" | Its own mark "·" ("a check only if the box looks wrong"), counted apart in the heading | `test_a_cut_check_has_its_own_mark` |
| L4 | The marks went stale after a failed save | `tally()` redraws the strip in the task view | (covered by the save tests; a failed save keeps the card open) |
| L5 | Long rows pushed the card down; Other scripts grouped by script | The strip scrolls inside a box about three rows high; it is per section, so Other scripts is one section's strip | `test_the_line_strip_marks_each_line_of_the_section` (`overflow-y: auto`, current in view) |
| L6 | Line buttons 40 px high | 44 px | — |
| L7 | Picks' "inert until Edit" guard only on Done | Also on All (not the whole-desk view, where render taps every choice) | the full render on the planted desk stays clean |
| L8 | The tapped card is not in the address | Said in the requirement | — |
