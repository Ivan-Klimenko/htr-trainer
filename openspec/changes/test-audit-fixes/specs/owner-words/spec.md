## ADDED Requirements

### Requirement: The owner's words are checked first, by one check
Every command and library function that rests on the owner's words SHALL check them first, before it reads or writes
anything else, by one check (`owner_sources.require_words`): a missing name, a name that is not plain, a missing file,
and an empty or white-space-only file SHALL be refused alike ("... rests on no owner's words (...)"), and a refusal
SHALL leave the records and the outputs as they were. The command line SHALL name the owner's words by one option
(`--owner-words`) and check it centrally before any command runs.

- **Source:** the test audit of 2026-12-11 (planted fault M06: the double-tag replace wrote its record with no words
  check, and no test failed); owner 2026-12-11 "yes, start with those three fixes"
  (records/owner_words/2026-12-11-test-audit-three-fixes.txt).
- **Test:** `test_one_check_refuses_every_kind_of_missing_words`,
  `test_every_option_naming_the_owners_words_is_one_option`,
  `test_every_command_refuses_missing_words_before_anything_else`, `test_every_function_checks_the_words_first`,
  `test_the_doubles_replace_with_nothing_to_change_still_needs_the_words`,
  `test_no_module_checks_the_words_file_by_itself`,
  `test_the_doubles_set_aside_with_nothing_left_out_still_needs_the_words`,
  `test_the_splits_words_files_have_the_one_check`.

#### Scenario: Known-bad: the words check removed from one command
- **WHEN** a command's own check is removed or a missing or empty words file is given
- **THEN** a test fails for that command by name, and nothing is written
