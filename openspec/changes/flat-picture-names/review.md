# Release 35: the second reader's findings (2026-12-11)

A fresh-clone review of 2606789..43d5a81 (relayed by the coordinator) found no blocking faults: no collisions, the
clean-up removes only its own mkdtemp folder, an existing folder is refused. Its findings, fixed in one commit
("Release 35, the second reader's findings: ..."):

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 (medium) | desk render checked that a picture loaded only for named-desk kinds; the slash-id desk test never rendered | Render names "no picture" for every card that has a `picture` (and every named-desk card, as before); the slash-id desk is rendered with no problems | the check back to named kinds only: `test_render_names_a_card_whose_picture_does_not_load` (a picture file planted with bytes that are not a picture) |
| 2 (medium) | No test proved built training sets keep their picture names | Every sample line id is plain and named exactly as before (`pictures/<id with ':' as '_'>.png`); the server's 18 catalogue builds were counted read-only: 811,184 ids, 809,042 plain, none renamed | a shorter plain limit: `test_the_sample_ids_keep_the_names_built_training_sets_hold` |
| 3 (low) | The mkdtemp folder is 0700 and the rename kept it | chmod 0755 (run_folder's mode) before the rename | chmod removed: `test_the_desk_builds_from_real_shaped_ids` |
| 4 (low) | PLAIN_ID allowed A-Z: two ids differing only in case would share a file on the Mac's case-blind disk | PLAIN_ID is lower case only. Checked first: no id of the sample, and none of the 18 server catalogue builds, changes name (all plain ids are `<sha>:k<hex>`) | A-Z back: `test_ids_differing_only_in_case_get_different_files_on_a_case_blind_disk` |
| 5 (low) | named_desk built `pictures/group_<id>` from the input's group id, and the writer makes sub-folders: "/" or "../" would nest the file or leave the run folder | A group id that is not a plain name (letters, digits, '.', '-', '_', not starting with '.', no "..") is refused, named | refusal removed: `test_a_group_id_that_is_not_a_plain_name_is_refused` (`../escape`, `a/b`, empty, `.hidden`) |

The new desk test file renders, so it joins the browser's group (tests/conftest.py BROWSER_FILES).
