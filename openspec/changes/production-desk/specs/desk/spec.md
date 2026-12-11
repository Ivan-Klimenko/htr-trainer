## ADDED Requirements

### Requirement: The whole desk has its commands
`ghtr desk hints` (a trained model or a soup reads every catalogue line's current picture, in batches, as a queue job of
kind "reading"), `ghtr desk build`, `ghtr desk render` and `ghtr desk publish-set` SHALL make, check and list the whole
desk from the latest catalogue build, the current test, the ledger and named hints; the build SHALL record the sha256 of
every page file and of desk.json, render SHALL record the hashes of the files it rendered, and the publish set SHALL be
refused unless render passed and every page file and desk.json is alike on disk, in the build and in the render.

- **Source:** owner 2026-12-11 "I want that It will be the permanent part of our production project ... get rid of
  temporary scripts" (records/owner_words/2026-12-11-production-desk.txt); yes to the proposal
  (2026-12-11-production-desk-yes.txt).
- **Test:** `test_desk_hints_from_a_model_and_its_job`, `test_desk_commands_build_render_publish_set`,
  `test_known_bad_render_failure_blocks_the_publish_set`, `test_known_bad_a_file_changed_after_render`,
  `test_known_bad_desk_json_or_a_page_file_differs_between_render_and_build`.

#### Scenario: The chain on the sample
- **WHEN** hints, build, render and publish-set run on the sample
- **THEN** the desk folder holds index.html, store.js, desk.js and the pictures, build.json lists each file's hash, and
  publish.json lists the same files with the page they go to

#### Scenario: Known-bad: a card the page cannot render, or a file changed after render
- **WHEN** publish-set runs
- **THEN** it is refused, names the card or the file, and writes nothing

### Requirement: One permanent desk page
The desk SHALL be published only to the page named in `records/desk_page.toml` (written once, on the owner's words),
only with the files of the publish set; `ghtr desk verify EXPORT --desk D --live-files F` (a JSON {served path: sha256}
or a folder of the live files) SHALL fail on every extra, missing or differing live file, naming it; `--live-index`
checks index.html alone.

- **Source:** owner 2026-12-11 "go, keep the old desk link".
- **Test:** `test_desk_page_set_once`, `test_known_bad_publish_set_without_the_page_record`,
  `test_desk_verify_names_a_foreign_live_page`, `test_known_bad_verify_names_every_extra_missing_or_differing_live_file`.

#### Scenario: Known-bad: the live page edited by hand
- **WHEN** verify reads a live index.html that differs from the build's
- **THEN** it fails: "the live page is not desk D's build"

### Requirement: Every desk version is recorded
`ghtr desk published D --artifact-version V` SHALL check the files again (disk, build, render, publish set), the publish
set's page against `records/desk_page.toml`, and refuse an artifact version already recorded, then write
`records/desk_versions/<NNNN>.json` once (version, the page, the artifact version, inputs by name and hash, files,
sections with cards in and out, what changed, the hints model, the desk record that the next build compares against).
The inputs are the catalogue build, the current test version, the hints, the page template, the removals, the package,
the configuration file, the pictures' bytes and the desk record; a build whose inputs equal the newest recorded
version's SHALL say "nothing changed" and make no folder.

- **Source:** owner 2026-12-11 (the loop: saves → ledger → catalogue → hints → build → publish → verify, republished only
  on a change); the baseline requirement "Lines are named to the owner by their place".
- **Test:** `test_desk_version_recorded_once`, `test_known_bad_published_without_a_publish_set`,
  `test_nothing_changed_records_no_new_build`, `test_each_input_counts_as_a_change`,
  `test_known_bad_published_checks_the_files_page_and_artifact_version_again`.

#### Scenario: Two builds from the same inputs
- **WHEN** nothing changed since the newest recorded version
- **THEN** the build says so and no folder is made; new hints make the next version and name "hints" as the change

### Requirement: The desk is not the experiment cards
The desk SHALL hold data cards only (read, recheck, testread, cutfix, doctag, script, msg, and choice: pick the variant,
the owner's agreed Q2); any other card kind (an experiment card, its sheet or page), in the kinds table or on any built
card, SHALL be refused by the desk build by name, before any render. Experiment cards keep their own pages
(`ghtr card page`).

- **Source:** owner 2026-12-11 "We should remember that the htr desk is not the replacement of the experiment cards".
- **Test:** `test_desk_refuses_experiment_cards`, `test_known_bad_a_built_card_that_is_not_a_data_card`.

#### Scenario: Known-bad: an experiment card kind among the desk's card kinds
- **WHEN** the desk is built
- **THEN** it fails: "card kind <name> is not a data card"

### Requirement: The page carries its own store
The page SHALL save through store.js, shipped in the package (never added at publish time): `claude.use("db")`; each
save added to "<collection>_log" first, then set as the current record of "<collection>" (doc id: the key,
URI-encoded), in the shape the ledger's export reader takes. A store that is absent, fails to load, throws or refuses
(the log or the current record) SHALL say "NOT SAVED" on the page and mark the card failed, never saved; the in-memory
store is used only under the render harness's explicit flag; an "unavailable" refusal SHALL be retried once, never
twice; a failure SHALL stay on the page until the owner dismisses it; each card is marked saved or failed.
`ghtr desk export-check DUMP --out FILE` SHALL turn the page's database as read ({collection: [{id, data}]}) into the
export `ledger sync` reads, keeping the package's collections and dropping every other, counted by name.

- **Source:** the published "First desk" (2026-12-02) had its store adapter and styling pasted in at publish time;
  owner 2026-12-11 (no temporary scripts).
- **Test:** `test_store_saves_round_trip_through_the_ledger`, `test_store_not_connected_says_so`,
  `test_store_refusal_says_not_saved_and_unavailable_is_retried_once`,
  `test_known_bad_store_missing_or_use_throwing_says_not_saved`, `test_a_failure_stays_until_dismissed_whatever_the_order`,
  `test_export_check_keeps_the_package_collections`.

#### Scenario: A save from the live page
- **WHEN** the owner presses Save text and the export of the page's store is synced
- **THEN** the ledger holds one save with the key and text, routed to its line

### Requirement: The desk has a scope
The desk SHALL hold (a) every line of a test document of the current test version (the documents of its rows, of the
test-role lines, and of its held-out entries matched to a test line by id or by label), (b) every line with an owner
save of any kind in the ledger and (c) the lines of a named round file (`--round FILE`: {"cards": [{"line",
"reason"}]}), each card stating why it is on the desk, plus the document tag and script tag cards of those lines'
documents, of held documents and of documents with a document-level save, and the message box; every other line SHALL
get no card and no hint and be counted by reason in build.json and at the top of the page, with teacher lines and held
documents' lines stated apart from that count. Held-out entries that match no test line on the desk (no catalogue
line, a teacher line, a line now of another role) SHALL be counted apart, not compared with the cards. Pictures SHALL
be at most the named desk's screen size on their longer side (stated in build.json); hints read the full crop.
`ghtr desk hints` SHALL read only the lines in scope. A build over the budget (cards, page bytes, a picture's bytes)
SHALL be refused before anything is written, and the publish set SHALL be split into calls within the artifact limits
(files and bytes a call; a file over a call's bytes is refused), index.html last and once, with the previous version's
files this build no longer has listed to remove. A line leaving the scope SHALL need a recorded reason
(`--scope-exits FILE`); a document left with no desk line and no document save leaves with its cards by that reason.
The first build has nothing to compare and takes no exits.

- **Source:** the real catalogue (45,100 lines, 2026-12-03): a card and a hint for every line is neither a page nor a
  night's GPU time; the coordinator's default scope, to be stated to the owner (2026-12-11); the baseline requirement
  "A desk never shrinks silently".
- **Test:** `test_a_training_line_without_saves_is_off_the_desk`, `test_a_line_the_owner_saved_is_on_it`,
  `test_a_round_file_adds_lines_with_their_reason`, `test_known_bad_an_over_budget_scope_is_refused`,
  `test_publish_set_is_split_into_calls_within_the_artifact_limits`,
  `test_known_bad_a_line_leaving_the_scope_without_a_reason`, `test_hints_read_only_in_scope_lines`,
  `test_known_bad_a_scope_exit_that_empties_a_document`, `test_a_document_with_a_document_save_keeps_its_cards`,
  `test_held_out_entries_keyed_by_label_or_with_no_line`, `test_pictures_at_screen_size_hints_on_the_full_crop`,
  `test_publish_calls_index_last_once_and_files_removed`, `test_teacher_and_held_lines_stated_apart_from_the_count`,
  `test_the_first_scoped_build_has_nothing_to_compare`, `test_test_candidates_held_out_flag_and_cut_fix_lines_are_on_it`.

#### Scenario: Known-bad: a round ends and its lines vanish
- **WHEN** the next build has no round file and no recorded exits for the round's lines
- **THEN** it is refused, naming the lines: "N lines leave the desk's scope without a recorded reason"

#### Scenario: Known-bad: a scope over the budget
- **WHEN** the scope gives more cards, bytes or a bigger picture than the budget
- **THEN** the build is refused and no folder is made
