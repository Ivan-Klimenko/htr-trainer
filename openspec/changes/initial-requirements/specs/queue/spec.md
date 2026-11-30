## ADDED Requirements

### Requirement: Every GPU job goes through one queue
Every job that uses a GPU SHALL be submitted with `ghtr queue add` and run by the queue's workers, one per GPU; the queue SHALL keep pending, running, done, failed and held jobs as files, and a job's log SHALL start and end with a line naming the job, its GPU, its version and its exit status.

- **Source:** the project's standing rule (every GPU job through the queue); lessons R25.
- **Mark:** **RIGHT** (written anew).
- **Test:** `test_queue_runs_job_and_records_exit`.

#### Scenario: A step names what it writes
- **WHEN** a step exits 0 without writing the files its job file names for it
- **THEN** the job fails at that step with the missing file named, and no later step runs (the R30 fault)

#### Scenario: A job fails
- **WHEN** its command exits non-zero
- **THEN** it is moved to failed with its exit status, and the next job starts

### Requirement: Preflight before a job starts
Before a job starts, the queue SHALL run its preflight: the release check, the inputs registry, the test-version freeze check, and for a training job its approved card and its plan. A job that fails preflight SHALL be failed with the reason and not started.

- **Source:** register `night_run_on_new_package`, `fixed_test_versions`; lessons R25.
- **Mark:** **RIGHT**.
- **Test:** `test_preflight_refuses`.

#### Scenario: Known-bad: a training job with no approval row
- **WHEN** the queue picks it
- **THEN** it fails at preflight with "no approval"

### Requirement: Files a job uses are frozen while it runs
The queue SHALL record the hash of every file a job will read when it is added; a change while the job waits SHALL fail its preflight, and a change during a step SHALL fail the job after that step, both naming the file and its two hashes.

- **Source:** the project's standing rule (never change a file a running job uses); old spec "Frozen files".
- **Mark:** **RIGHT**.
- **Test:** `test_freeze_watch_reports_change`.

#### Scenario: Known-bad: a configuration file edited mid-run
- **WHEN** the freeze watch checks after the step
- **THEN** the job fails with "frozen file changed: <file>" and both hashes, and no later step runs

### Requirement: Only own processes are stopped
A command that stops a process SHALL stop only processes it started, identified by the queue's own records, never by name or pattern.

- **Source:** the server is shared (standing rule: kill only your own processes).
- **Mark:** **RIGHT**.
- **Test:** `test_stop_only_own_process`.

#### Scenario: Known-bad: a stop by process name
- **WHEN** a stop is asked for a process the queue did not start
- **THEN** it is refused

### Requirement: Jobs that must not share a GPU wait
A job whose card says it must not run beside training SHALL wait for the named jobs' completion records.

- **Source:** old spec "Never beside a seed".
- **Mark:** **RIGHT**.
- **Test:** `test_job_waits_for_named_jobs`.

#### Scenario: A read queued while a named training runs
- **WHEN** a GPU frees
- **THEN** it waits until the training's completion record exists
