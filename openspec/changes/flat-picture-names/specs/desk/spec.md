## ADDED Requirements

### Requirement: Picture files have flat, safe names and a desk build writes all or nothing
Every picture a build names from a line id SHALL have a flat, safe file name (no "/" or ":", short enough for any file
system, distinct for distinct ids), recorded on the card or row that shows it; an id of the plain shape keeps its
earlier name. `ghtr desk build` SHALL write into a hidden sibling folder and move it into place only when every file is
written: a failed build leaves no folder under the desk's name.

- **Source:** the first real desk build, 0.2.73 on the server (FileNotFoundError on a picture named from the id
  `<page sha>:docR/screen_v1/l13`; a half-written desk folder left behind), relayed by the coordinator 2026-12-11.
- **Test:** `test_picture_names_are_flat_safe_and_distinct`, `test_the_desk_builds_from_real_shaped_ids`,
  `test_a_failed_desk_build_leaves_nothing_under_its_name`, `test_no_builder_names_a_picture_from_an_id_by_hand`,
  `test_render_names_a_card_whose_picture_does_not_load`, `test_the_sample_ids_keep_the_names_built_training_sets_hold`,
  `test_ids_differing_only_in_case_get_different_files_on_a_case_blind_disk`,
  `test_a_group_id_that_is_not_a_plain_name_is_refused`.

#### Scenario: Known-bad: a line id holding "/"
- **WHEN** the desk is built with ids `<page sha>:<doc>/<page>/<line>`
- **THEN** every picture lies directly in pictures/, named as its card says
