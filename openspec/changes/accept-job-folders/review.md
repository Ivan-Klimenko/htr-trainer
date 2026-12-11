# Release 34: the second reader's findings (2026-12-11)

A fresh-clone review of 3a1c811..acbaf26 (relayed by the coordinator) found no blockers; both tests reproduce the
fault on the old code. Its two findings, fixed in one commit ("Release 34, the second reader's findings: ..."):

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 | accept_job never made the project absolute and the command passed --project as given: with a relative project every step, working inside the checkout, would point --junitxml, --work, --folder and TMPDIR under `<checkout>/<project>/...`, and since release 34 `mkdir -p` would quietly build that wrong tree | A relative `--project` (and a relative `--tmp`) is refused, naming why: the job's paths must be explicit | the check removed: `test_the_job_refuses_a_relative_path`, `test_the_command_refuses_a_relative_project` |
| 2 | `ghtr rehearse --work` made its folder with parents, so a mistyped path (a sibling project folder) would be made outside the project | Only the last folder is made; a missing parent fails loudly (the job makes the parent itself) | parents back: `test_rehearse_makes_only_the_last_folder` |
