## ADDED Requirements

### Requirement: Sample data reaches every named limit
The tests SHALL hold small uneven data, made up in the tests, where the sample is even: lines scored on the owner's cuts
beside lines from fixed pictures, frozen and unfrozen old-test headline lines, seeds that differ on either side of an
interval, saved keys with an empty part. Every named limit (the handwriting bars 90 % kept and 10 % admitted, the
backup's 7 days, the agreement thresholds, the language shares 0.9 and 0.5, the doubles' overlap 0.5 and inside share)
SHALL be tested exactly at the limit and one step past it.

- **Source:** the test audit of 2026-12-11 (five planted faults slipped through the suite: M01, M04, M09, M10, M12);
  owner 2026-12-11 "yes, start with those three fixes" (records/owner_words/2026-12-11-test-audit-three-fixes.txt).
- **Test:** `test_the_card_page_counts_owner_cut_and_fixed_picture_lines_apart`,
  `test_the_old_test_headline_counts_its_lines_without_the_frozen_ones`, `test_a_key_with_an_empty_part_is_unrouted`,
  `test_the_interval_draws_the_seeds_of_either_side`, `test_the_handwriting_bars_at_their_limit_and_one_step_past`,
  `test_the_backup_moves_a_folder_only_past_seven_days`, `test_the_agreement_threshold_at_its_limit_and_one_step_past`,
  `test_the_language_shares_at_their_limit_and_one_step_past`, `test_the_doubles_overlap_at_its_limit_and_one_step_past`,
  `test_the_doubles_inside_share_at_its_limit_and_one_step_past`.

#### Scenario: Known-bad: a comparison moved by one
- **WHEN** any named limit's comparison is changed from "at most" to "under" (or the like), or a count drops one side
- **THEN** a test fails

### Requirement: Acceptance runs from the package, in parallel, with a summary by outcome
`ghtr release accept-job --version V --project P [--workers N] [--tmp T] --out F` SHALL write the CPU acceptance job:
the base environment, the suite with N workers (default 8, 1 to 16: the server's 16 cores), one thread each, its
temporary files under T/ghtr-accept-V (default /tmp, a local disk, not the network disk) and its wall time recorded,
the level-1 rehearsal, and the summary. `ghtr release summary --folder F` SHALL count each outcome apart (passed, failed,
errors, held as expected failures, skipped), state the suite's wall time, and say CPU PART ACCEPTED only with no failure,
no error, a passing level-1 rehearsal and a recorded wall time; it writes acceptance.txt. A release SHALL be built only
from a checkout whose commit hook is active; the hook test SHALL skip, saying why, in a copy without the hook, and every
test a spec names SHALL exist.

- **Source:** the test audit of 2026-12-11 (acceptance 15 to 20 minutes on one process on the network disk; 12 spec
  test names that no longer exist; the hook test failing in a fresh clone); owner 2026-12-11 "yes, start with those
  three fixes".
- **Test:** `test_the_job_runs_the_suite_in_parallel_on_local_temporary_files`,
  `test_the_workers_stay_within_the_servers_budget`, `test_the_command_writes_the_job_once`,
  `test_the_summary_counts_each_outcome_and_states_the_wall_time`,
  `test_the_summary_refuses_a_failed_rehearsal_or_a_missing_time`, `test_the_summary_command_writes_the_acceptance_file`,
  `test_a_release_is_built_only_with_the_commit_hook_active`, `test_every_test_a_spec_names_exists`,
  `test_the_hook_check_skips_in_a_copy_without_the_hook`, `test_the_summary_counts_each_outcome_apart`.

#### Scenario: Known-bad: a summary counting held tests as passed
- **WHEN** the suite holds a test as an expected failure
- **THEN** the summary names it held, not passed

#### Scenario: Known-bad: a release from a checkout without the hook
- **WHEN** `core.hooksPath` is not `.githooks`
- **THEN** the build is refused ("the commit hook is not active") and writes nothing
