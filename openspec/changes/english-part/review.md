# Independent review (2026-12-10)

A reader who did not write the change reviewed commits 5c5327c and f650d88 from a fresh clone of the public
repository. It was given the tests, the code and this change's requirements, not the author's conclusions. It planted
faults in a scratch copy. Results: tests/test_english.py 10 passed. Full suite: one failure, `test_hooks_run_the_guard`,
which comes from the fresh clone (no `core.hooksPath`), not from this change.

| # | Finding | Kind | What was done |
|---|---|---|---|
| 1 | The per-origin split could draw more than n rows with 3 or more origins (a negative last count; 30/30/30/10, n = 5 gave 15) | bug | `english.split`: largest remainder (ties by origin name), never above an origin's rows. `check_language` now also refuses an English part whose rows are not exactly the plan's. Tests: `test_english_draw_with_four_origins_gives_n_rows`, `test_english_share_split_follows_the_pool`, `test_english_part_count_is_the_plans` |
| 2 | The origin proportion was not really tested | test gap | Test with a 60/30/10 pool drawing 6/3/1, plus the four-origin test; the old split, planted, now fails |
| 3 | The Latin count line in the Georgian read-out was untested | test gap | `test_every_georgian_readout_counts_latin_letters` (the line removed, planted, fails) |
| 4 | The card sheet and page with an English part were untested | test gap | `test_card_sheet_and_page_show_the_english_part` (sheet rows, the page group, `check_sheet_shows`) |
| 5 | WER and the intervals were unchecked | test gap | `test_english_score_word_rates_and_intervals`: exact WER, bounds on both intervals and both paired differences |
| 6 | WER had no interval, and the paired difference covered CER only | gap against the wording | WER gets its interval and its own paired difference line |
| 7 | The Latin count listed a line once per seed | nit | Letters add up over seeds ("over N seeds"); each line is named once. Test added |
| 8 | A failed `register_test` left a half-written folder; no NFC check on test texts | nit | Every line (text, NFC, picture hash) is checked before anything is written. Test added. `check_input` stays in the CLI, where the folder name is resolved |
| 9 | `english read` used up its run name when the test did not exist; a short model answer was cut silently | nit | The CLI checks the test before making the folder; `read` refuses a count mismatch |
| 10 | `make-pool` writes wherever `--out` points | nit | It refuses a target inside a git checkout. Test added |
| 11 | English read-outs shared `<output root>/scores/` | nit | They go to `<output root>/english_scores/` |
| 12 | The card's `english` value was not checked at load; a share giving no rows built a set | nit | The card refuses anything but a table of exactly `pool` (a name) and `share`; a draw of 0 rows is refused |

After the fixes, each of these faults was planted on its own and each was caught by the English tests: the read-out
line removed, the sheet's English rows emptied, the page group removed, WER by characters, a fixed interval, the old
split, and the row-count check removed.
