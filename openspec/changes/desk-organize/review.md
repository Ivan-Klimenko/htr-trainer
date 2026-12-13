# Release 37: the second reader's findings (2026-12-13)

An independent review of 7d83df7 (relayed by the coordinator) found eight faults. The tests came first (7e37372, xfail),
then the fixes in one commit ("Release 37, the second reader's findings: ..."). Each fault was planted back in the
source, the desk-organize tests were run, and the source was restored. Every plant was caught.

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 (medium) | Skip was disabled on the last card, so a cut fix with no place on its page as the last card was a dead end while earlier cards were still open | Skip past the last card wraps to the first still-open card other than this one, and stays enabled while one exists; ‹ and Skip pass over cards saved this visit (`nav.target`) | no wrap, Skip disabled on the last card, ‹ onto a card saved here: `test_skip_wraps_past_the_last_card_and_a_cut_with_no_place_is_no_dead_end` |
| 2 (medium) | No test showed that the removals are subtracted before the cap is checked | A test records desk_versions/0001.json with 510 files that the new build mostly drops: `remove` lists every dropped file, publish-set passes, and the page never holds more than 512 files after a call | F10 (the held files never lose the removals): `test_the_publish_set_removes_first_only_what_the_cap_needs`; F10b (nothing removed): that test and `test_the_publish_set_removes_with_the_last_call_when_the_cap_allows` |
| 3 (medium) | Removing with the first call broke "the page changes only after what it shows is there": the old index.html lost its pictures before the new one came | `remove_per_call` beside `calls`: the removals go with the last call (index.html's) when the old and new files together fit the cap; otherwise only as many as the cap needs go with the first call and the rest with the last. The cap is checked call by call in the same way | every removal with the first call: both tests named in row 2 |
| 4 (low-medium) | A desk with more page files than the page's cap was refused only at publish-set, after render | `check_budget` refuses it at build, naming the counts (pictures + the three page files, the cap), before anything is written | the check removed: `test_a_desk_with_more_files_than_the_page_holds_is_refused_at_build` |
| 5 (low-medium) | No fixture had an open cut fix, so the Fix a cut walk and a cut with no place were never exercised | A fixture plants two open cut fixes on one document: the first with its page region, the second with none. Save cut on the box opens the next card; render's walk reports `skipped: 1` with the wrap's end state (the skipped card shown, not "All done") | the walk clicking a Save cut that is not there (render stops); the skipped cut not counted: the test named in row 1 |
| 6 (low) | The List switch showed cards saved on this visit as well | The queue opens again at every List switch: only cards still open are listed | no re-open on the switch: `test_the_list_shows_only_the_still_open_cards` |
| 7 (low) | The document card did not show a tag that had been saved | The build puts the latest saved doctag/<doc> tag on the card ("saved tag: hand = one"), next to the script state; render checks that it is shown | the build without it, and the page without the line: `test_a_document_card_shows_its_saved_tag` |
| 8 (low) | ‹ was narrower than a fingertip, a step left the focus behind, and the position was not announced | `#prev{min-width:44px}`; after a step or a save, the new card's heading (tabindex -1) takes the focus; `#position` has `aria-live="polite"` | each of the three removed: `test_steps_move_the_focus_and_the_position_is_announced` |

## Accepted, not changed
- **The title record is written once.** The live records/desk_page.toml has no `title`, so the default "Georgian HTR
  Desk" applies (the artifact's title). Renaming the artifact needs a new page record.
- **Cut checks are reachable via "Show done" and "All cards in one list".** They are not open work (the spec's
  wording: a check to make only if a box looks wrong), so no task counts them.
- **F13 (a redundant line).** The relayed summary did not name the line, so it is left as it is. The coordinator is
  told; it is removed if trivial once named.

## Also changed with the fixes
- The earlier cap test is renamed `test_the_publish_set_names_the_cap_and_refuses_past_it`. It now checks
  `remove_per_call` instead of the dropped `remove_with_call`.
- The spec delta is updated for findings 1, 3, 4, 6, 7 and 8.
