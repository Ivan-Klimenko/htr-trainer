# Independent review (2026-12-11)

A reader who did not write the change reviewed commits 67769c7..95a3bbe from a fresh clone of the public repository,
given the tests, the code and this change's requirements, not the author's conclusions. Eight findings; all fixed in
one commit with a planted-fault test each.

| # | Finding | Kind | What was done |
|---|---|---|---|
| 1 | Silent loss of saves: desk.js fell back to an in-memory store whenever `window.deskStore` was missing (store.js not loaded, or `claude.use` throwing at once, which `Promise.resolve(use(...))` does not catch); the page never said NOT SAVED | high | store.js wraps `use()` so a throw becomes "no store". desk.js uses the in-memory store only under the render harness's explicit `window.__deskHarness`; otherwise the banner says NOT SAVED at load and every save throws and marks its card failed. Test: `test_known_bad_store_missing_or_use_throwing_says_not_saved` (store.js hidden; `use()` throwing) |
| 2 | One shared banner, last writer wins: a failed save A followed by a good save B hid A | bug | Failures stay on the banner (by key) until the owner presses "I have seen this"; each card carries `data-saved` or `data-failed`. Test: `test_a_failure_stays_until_dismissed_whatever_the_order` (both orders) |
| 3 | "Nothing changed" missed changes | bug | The inputs add the package, the configuration file, the pictures' bytes and the desk record (its hash without its own number and in/out counts). Test: `test_each_input_counts_as_a_change` (template, package, config, removals, a new test version, new saves through a rebuilt catalogue) |
| 4 | What was published was never checked again | gap | `published` re-runs the check of disk, build and render, and the publish set against the disk. `verify --live-files` takes the live page's whole file set (JSON {served path: sha256} or a folder) and names every extra, missing or differing file; `--live-index` stays as a shortcut. Tests: `test_known_bad_published_checks_the_files_page_and_artifact_version_again`, `test_known_bad_verify_names_every_extra_missing_or_differing_live_file` |
| 5 | desk.json was not hashed | gap | build.json, render.json and publish.json carry desk.json's hash, and the three-way check includes it. Test: `test_known_bad_desk_json_or_a_page_file_differs_between_render_and_build` (desk.json, and desk.js, changed between build and render only) |
| 6 | `published` did not check the page or the artifact version | gap | The publish set's slug must be `records/desk_page.toml`'s; an artifact version already recorded is refused. In the test of finding 4 |
| 7 | Data cards were checked on the kinds table only; "pick the variant" was left out | bug | Every built card's kind is checked against `DATA_KINDS` before any render ("card kind X is not a data card"); `choice` (pick the variant, owner's Q2) is a data card. Spec updated. Test: `test_known_bad_a_built_card_that_is_not_a_data_card` |
| 8 | Store tests too thin; no reader for the page's real database | test gap | A refused current record shows NOT SAVED and is not counted saved; a second "unavailable" fails (no second retry). `ghtr desk export-check DUMP --out FILE` turns the database as read ({collection: [{id, data}]}) into the export `ledger sync` reads, dropping other collections with a count by name. Tests: `test_store_refusal_says_not_saved_and_unavailable_is_retried_once`, `test_export_check_keeps_the_package_collections` (an old-page `corrections` collection) |

After the fixes, these faults were planted one at a time and each was caught by the new tests:
- the in-memory fallback without the harness flag;
- dismissing a failure on the next save;
- a second retry on "unavailable";
- the package left out of the inputs;
- desk.json left out of the three-way check;
- the slug check removed;
- the built-card check removed;
- extra live files ignored.

One plant was not caught: removing store.js's try around `use()`. With the try gone, the throw stops store.js before it defines a store, so desk.js's own NOT SAVED fallback takes over and the owner still sees NOT SAVED. Both layers stay.

# Independent review of release 32, the desk's scope (2026-12-11)

A reader who did not write the change reviewed commits 1b9127c..3ad0103 from a fresh clone. Seven findings; all fixed
in one commit, each with a planted-fault test.

| # | Finding | Kind | What was done |
|---|---|---|---|
| 1 | A scope exit that empties a document blocked the build: its doctag/script cards vanished and "Documents shrinks by 2 cards without a recorded reason" was raised | high | The documents with a document-level save in the ledger keep their cards. A previous document with no line left on the desk leaves with its two cards, by the reason of its lines' exit (build.json `scope.document_exits`). A document leaving with no line exit is refused by name. Tests: `test_known_bad_a_scope_exit_that_empties_a_document`, `test_a_document_with_a_document_save_keeps_its_cards` |
| 2 | Held-out entries keyed by label (the old test's kept-out lines carry id = label) never matched. The build raised whenever such entries existed (the real test_v2 case), and "left the test rows" entries pulled training documents in | medium | `desk.resolve_left_out`: by id, else by label; only a line of a test role counts (and adds its document). The rest is counted apart by reason ("a held-out test line with no catalogue line", "... whose line is now training", teacher), shown at the top of the page and in build.json `held_out.apart`. `check_held_out` compares only the matched entries. Test: `test_held_out_entries_keyed_by_label_or_with_no_line` |
| 3 | The budget on real data | check | Real catalogue (read-only): 250 lines in scope (144 + 106), 166 documents (0 with a document save), about 832 cards, under the 1,500 budget, so the budget stays. Pictures at most SCREEN (1,600 px) on their longer side, as in the named desk (build.json `pictures.max_side`). Estimated from test_v2's 154 stored crops: the average falls from 221 KB to 167 KB and the largest to 0.49 MB, about 42 MB for 250 pictures. The hints read the full crop. Test: `test_pictures_at_screen_size_hints_on_the_full_crop` |
| 4 | calls_of: a file over the call's bytes went through; nothing said which old files to take away | gap | A file over CALL_LIMIT bytes is refused. publish.json `remove` lists the previous recorded version's files this build no longer has. Test: `test_publish_calls_index_last_once_and_files_removed` (index.html last and once; the byte limit) |
| 5 | The "not on the desk" count mixed teacher and held lines in | nit | `scope.apart` states them apart, also at the top of the page. Test: `test_teacher_and_held_lines_stated_apart_from_the_count` |
| 6 | The first scoped build | check | No production desk version exists on the server (no records/desk_versions, no desk_page.toml, no output/desk; read-only check). The first build compares with nothing and refuses exits. Test: `test_the_first_scoped_build_has_nothing_to_compare` |
| 7 | Weak tests | test gap | Test candidates, held-out lines, a flag-only line and a cut-fix-only line are on the desk (`test_test_candidates_held_out_flag_and_cut_fix_lines_are_on_it`). The hints test picks an in-scope line explicitly |

After the fixes, these faults were planted one at a time and each was caught:
- the document exits removed;
- document saves left out;
- held-out entries matched by id only;
- the role check removed;
- pictures at full size;
- the call byte check removed;
- `remove` emptied;
- teacher lines counted in the out count.

One more fact from the real data: all 126 held-out entries of test_v2 match no catalogue line, by id or by label. The desk states them apart (teacher 102, old-style 10, unanswered 6, excluded 6, unreadable 2).
