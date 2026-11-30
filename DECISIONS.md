# Owner decisions for the new project

One row per decision: the date, the decision, and the owner's words (relayed by the research session unless said otherwise).
GOAL.md holds the definition of "done"; this list holds the decisions taken while building.

| date | decision | owner's words |
|---|---|---|
| 2026-11-30 | The goal, a clean room, and a freeze of the old project after the day's seeds and soups | "Yes, yes, yes" |
| 2026-11-30 | Four clarifications to GOAL.md: synthetic sample data, desk build / verify commands, a two-level rehearsal that runs the queued job end to end, archiving after the new desk. The desk page is rewritten too, as the last step. The bot stays its own project; the Drive backup is inside, as one command. | "1-3 yes, 4 - only while building, then the old should become ~/Work/pet/georgian-htr-old and the new  ~/Work/pet/georgian-htr" |
| 2026-11-30 | Names: Mac folder ~/Work/pet/georgian-htr-new while building; at the end the old folder becomes ~/Work/pet/georgian-htr-old and this one ~/Work/pet/georgian-htr. Command `ghtr` (not objected to). | as above |
| 2026-11-30 | The server home is a folder of its own beside the old project's folder (proposed name georgian-htr-new, renamed with the Mac folder at the end). It holds only installed releases and their venv. Data stays in the old data root, reached through the one config file and read-only, except the new project's own outputs, which go to an outputs root of its own. | "yes, new project may have its own folder on the server, beside the old project's" |
| 2026-11-30 | The requirements list (112 requirements, 20 mechanisms, commit e97f7c1) approved; every recommended answer to Q1, Q2, Q4–Q18 adopted (openspec/changes/initial-requirements/approval.md) | "Yes, I agree with your recommendations" |
