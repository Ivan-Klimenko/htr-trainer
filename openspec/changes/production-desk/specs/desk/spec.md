## ADDED Requirements

### Requirement: The whole desk has its commands
`ghtr desk hints` (a trained model or a soup reads every catalogue line's current picture, in batches, as a queue job of
kind "reading"), `ghtr desk build`, `ghtr desk render` and `ghtr desk publish-set` SHALL make, check and list the whole
desk from the latest catalogue build, the current test, the ledger and named hints; the build SHALL record the sha256 of
every page file, render SHALL record the hashes of the files it rendered, and the publish set SHALL be refused unless
render passed for exactly the files on disk.

- **Source:** owner 2026-12-11 "I want that It will be the permanent part of our production project ... get rid of
  temporary scripts" (records/owner_words/2026-12-11-production-desk.txt); yes to the proposal
  (2026-12-11-production-desk-yes.txt).
- **Test:** `test_desk_hints_from_a_model_and_its_job`, `test_desk_commands_build_render_publish_set`,
  `test_known_bad_render_failure_blocks_the_publish_set`, `test_known_bad_a_file_changed_after_render`.

#### Scenario: The chain on the sample
- **WHEN** hints, build, render and publish-set run on the sample
- **THEN** the desk folder holds index.html, store.js, desk.js and the pictures, build.json lists each file's hash, and
  publish.json lists the same files with the page they go to

#### Scenario: Known-bad: a card the page cannot render, or a file changed after render
- **WHEN** publish-set runs
- **THEN** it is refused, names the card or the file, and writes nothing

### Requirement: One permanent desk page
The desk SHALL be published only to the page named in `records/desk_page.toml` (written once, on the owner's words),
only with the files of the publish set; `ghtr desk verify EXPORT --desk D --live-index FILE` SHALL fail when the live
page's index.html is not the build's.

- **Source:** owner 2026-12-11 "go, keep the old desk link".
- **Test:** `test_desk_page_set_once`, `test_known_bad_publish_set_without_the_page_record`,
  `test_desk_verify_names_a_foreign_live_page`.

#### Scenario: Known-bad: the live page edited by hand
- **WHEN** verify reads a live index.html that differs from the build's
- **THEN** it fails: "the live page is not desk D's build"

### Requirement: Every desk version is recorded
`ghtr desk published D --artifact-version V` SHALL write `records/desk_versions/<NNNN>.json` once (version, the page,
the artifact version, inputs by name and hash, files, sections with cards in and out, what changed, the hints model,
the desk record that the next build compares against); a build whose inputs equal the newest recorded version's SHALL
say "nothing changed" and make no folder.

- **Source:** owner 2026-12-11 (the loop: saves → ledger → catalogue → hints → build → publish → verify, republished only
  on a change); the baseline requirement "Lines are named to the owner by their place".
- **Test:** `test_desk_version_recorded_once`, `test_known_bad_published_without_a_publish_set`,
  `test_nothing_changed_records_no_new_build`.

#### Scenario: Two builds from the same inputs
- **WHEN** nothing changed since the newest recorded version
- **THEN** the build says so and no folder is made; new hints make the next version and name "hints" as the change

### Requirement: The desk is not the experiment cards
The desk SHALL hold data cards only (read, recheck, testread, cutfix, doctag, script, msg); any other card kind (an
experiment card, its sheet or page) SHALL be refused by the desk build, by name. Experiment cards keep their own pages
(`ghtr card page`).

- **Source:** owner 2026-12-11 "We should remember that the htr desk is not the replacement of the experiment cards".
- **Test:** `test_desk_refuses_experiment_cards`.

#### Scenario: Known-bad: an experiment card kind among the desk's card kinds
- **WHEN** the desk is built
- **THEN** it fails: "card kind <name> is not a data card"

### Requirement: The page carries its own store
The page SHALL save through store.js, shipped in the package (never added at publish time): `claude.use("db")`; each
save added to "<collection>_log" first, then set as the current record of "<collection>" (doc id: the key,
URI-encoded), in the shape the ledger's export reader takes; a store that is absent or refuses SHALL say "NOT SAVED" on
the page, and an "unavailable" refusal SHALL be retried once.

- **Source:** the published "First desk" (2026-12-02) had its store adapter and styling pasted in at publish time;
  owner 2026-12-11 (no temporary scripts).
- **Test:** `test_store_saves_round_trip_through_the_ledger`, `test_store_not_connected_says_so`,
  `test_store_refusal_says_not_saved_and_unavailable_is_retried_once`.

#### Scenario: A save from the live page
- **WHEN** the owner presses Save text and the export of the page's store is synced
- **THEN** the ledger holds one save with the key and text, routed to its line
