# The requirements of the new project (first list, for the owner's approval)

## Why
GOAL.md point 3: every behaviour is written down first, as a requirement with a test. A behaviour of the old project is
carried over only when this list says it is right. This is that list. No package code is written before it is approved.

## How to read it
- One folder per mechanism under `specs/` (20 mechanisms). Each requirement says:
  - the rule, in plain words;
  - **Source**: where the rule comes from. The owner's own words in quotes, with the date; a decisions-register id; or a
    lessons id (Ax, Bx, Cx, Dx, Rx are rows of the research session's lessons file).
  - **Mark**, one of:
    - **RIGHT**: the old project did this, and it is correct. It is carried over as behaviour, written anew.
    - **FIXED**: the old project did this wrongly or not at all. It says what changes.
    - **UNDECIDED Qn**: a question for the owner (listed below), with the agent's recommendation.
  - **Test**: the name of the test that will check it. The tests are written with the code, before it.
- A scenario under a requirement is a case the test must cover. "Known-bad" means a fault that happened before; the test
  plants it and must fail.

## The mechanisms
| # | folder | what it does |
|---|---|---|
| 1 | config | one file naming the data root and the output root |
| 2 | release | one numbered version on both machines, recorded everywhere |
| 3 | rehearsal | one command that runs the whole chain on a small sample (two levels) |
| 4 | queue | GPU jobs: one queue, preflight, the job run end to end |
| 5 | ledger | every owner save kept once, in order, never rewritten |
| 6 | routing | which line, document or card each saved answer is about |
| 7 | catalogue | one record per physical line: roles, texts, cuts, tags, states |
| 8 | document-tags | script, language, style and kind of documents and lines |
| 9 | cuts-and-views | line outlines, the owner's cut fixes, the standard (T) and taller (V2) pictures |
| 10 | labels | the text each training line learns from, and masks |
| 11 | synthetic | lines drawn by our own renderer with our fonts |
| 12 | training-set | the mix a training run reads, with its plan |
| 13 | cards | experiment cards, sheets, the owner's approval |
| 14 | training | the trainer, its start receipt and its guards |
| 15 | reading | reading test lines in the way each model trained |
| 16 | scoring | the one scorer, the Georgian view, intervals, read-outs |
| 17 | test-sets | building, freezing and registering test versions |
| 18 | soups | averaging models, and choosing among averages honestly |
| 19 | desk | building the desk, its checks, verifying the live desk, the page, hints |
| 20 | housekeeping | Drive backup, removals on the owner's word, the bot hand-over |

## Questions for the owner (UNDECIDED)
Each with the agent's recommendation. Nothing marked UNDECIDED is built until answered; until then the recommended answer
is assumed only where a test needs a value, and that is said in the test's name.

| # | question | recommendation |
|---|---|---|
| Q1 | Spaces in scoring (rules a–e): a missing or extra word break counts as 1 error; a space next to a digit or № is not scored; spacing around punctuation never costs. | Adopt a–e. They move known scores by 0.05 or less and end the "spaces on / off" switch. |
| Q2 | Card-level answers (script card, handwriting card, housekeeping): do they become document facts by themselves (for example a document tag), or only when you confirm? | They become proposals, shown to you as one tap ("Yes, tag document 12345 German"). Nothing changes data without that tap. |
| Q3 | Who may set a document's script / language tag? | A machine check may propose; only your tap sets it. |
| Q4 | A save followed within 2 minutes by your own cut fix on the same card: is the save a check of the new cut? | Yes, as today. The 2-minute window stays, written as a rule with a test. |
| Q5 | Training lines whose two machine readers agree only weakly (the 527 lines near the agreement threshold): train on them, mask them, or leave them out? | Leave them out of training until a later package measures them. Kept in the catalogue, tagged. |
| Q6 | Neighbour-masked pictures are retired: please confirm. ("We refused masked neighbours several weeks ago" was relayed; your words at the time are not in the records.) | Confirm. The new project has no masked pictures at all. |
| Q7 | The old never-train list of documents (from the retired old ruler): does it still bind? | Keep it as a listed exclusion with its reason, and show its count in every training-set plan, until you release it. |
| Q8 | The teacher's 102 test rows outside the fixed 10-row draw: report them in a side table of each read-out, or not at all? | Not in read-outs. They are the selection set for soups (veto only) and are listed in the test record. |
| Q9 | Is training the page cutter (the row finder) in the new project's scope? | Not in the first version. The cutter is applied as a fixed model, recorded by version. Cutter training stays a later mechanism. |
| Q10 | A selection set for choosing among soups that is neither training nor test: the 20 teacher rows give a ±2-point range (too wide to choose). Would you read a part of the development lines for this? | Yes, about 60 development lines from documents no model trained on, read by you over time. Until then soups are judged by the rule "better than each of the top three", with the teacher rows as a veto. |
| Q11 | Decisions recorded as practice but without your words: train / test split by document; nothing removed without your tap; actions through desk pages; the research-phase data policy (train on everything we have, licences before production); the bot changes only on your word; fixed test versions; punctuation not scored. | Confirm all seven in one answer. Each is then a requirement with your words as its source. |
| Q12 | The old project's 160 px bridge reads (taller-cut models read squeezed to 160 px, kept only to compare with old tables). Should the new project read that way at all? | No. Every model is read in the way it trained. Comparisons with old 160 px numbers go to the difference list (GOAL.md point 9). |

## What is not in this list
- The desk page's look and wording: specified in the desk mechanism by what it must show and do, then rewritten last.
- Experiments: none during the freeze.
