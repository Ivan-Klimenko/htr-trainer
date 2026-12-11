# Release 34: every folder the acceptance job names exists before its step runs

## Why
The server acceptance of 0.2.72 (written by `ghtr release accept-job --version 0.2.72 --workers 4`) came back
"NOT ACCEPTED: level 1". The suite itself passed (1,405 tests: 1,395 passed, 0 failed, 10 held; real-model 6 run, 6
passed; wall 526 s on 4 workers; temporary folder 26 MB). The level-1 rehearsal step failed at once:
`tempfile.TemporaryDirectory(prefix="ghtr-rehearse-", dir=args.work)` raised FileNotFoundError, because the job's
`mkdir -p` made the temporary folder and the output folder but never the rehearsal's `--work .../rehearse1` folder.
No test ran the job's steps, so nothing caught it.

## What changes
- The job makes every folder its steps name (the rehearsal's work folder among them) before the step's command runs.
- `ghtr rehearse --work W` makes W (with its parents) when it is missing.
- A test runs every step of the job in a made-up project, with stand-in programs (uv, the checkout's python and ghtr)
  that record each call and refuse when a folder they are given (`--work`, `--folder`, the junit file's folder, the
  temporary folder) does not exist; every stand-in must have run, none refusing.
- The other steps (base-env, suite, summary) checked the same way.

## Not changed
No version bump, tag or publish here; the release is cut by the coordinator.
