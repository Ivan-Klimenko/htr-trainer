## ADDED Requirements

### Requirement: Every folder the acceptance job names exists before its step runs
Each step of the job `ghtr release accept-job` writes SHALL find every folder it names (the checkout, the temporary
folder, the output folder, the rehearsal's work folder, the junit file's folder, the summary's folder) in place before
its command runs, and `ghtr rehearse --work W` SHALL make W when it is missing (W only: a missing parent fails). A
relative `--project` or `--tmp` SHALL be refused: every step works inside the release's checkout.

- **Source:** the 0.2.72 server acceptance, "NOT ACCEPTED: level 1" (FileNotFoundError: the rehearsal's work folder
  was never made), relayed by the coordinator on 2026-12-11.
- **Test:** `test_every_step_of_the_job_finds_its_folders`, `test_rehearse_makes_its_work_folder`,
  `test_rehearse_makes_only_the_last_folder`, `test_the_job_refuses_a_relative_path`,
  `test_the_command_refuses_a_relative_project`.

#### Scenario: Known-bad: a step naming a folder nothing makes
- **WHEN** the job's steps run in a made-up project with stand-in programs
- **THEN** a stand-in given a missing folder records it and the test fails, naming the step and the folder
