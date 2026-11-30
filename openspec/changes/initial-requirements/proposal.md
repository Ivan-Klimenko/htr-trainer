# The requirements of the new project (first list, for the owner's approval)

## Why
GOAL.md point 3: every behaviour is written down first, as a requirement with a test. A behaviour of the old project is
carried over only when this list says it is right. This is that list. No package code is written before it is approved.

## What Changes
The new project gets its full list of requirements: 112 requirements in 20 parts, each with its source, a mark (right / fixed / a question for you) and the test that will check it. Approved by the owner on 2026-11-30 (`approval.md`); every question below is answered.

## How to read it
- One folder per mechanism under `specs/` (20 mechanisms, 112 requirements). Each requirement says:
  - the rule, in plain words;
  - **Source**: where the rule comes from. The owner's own words in quotes, with the date; a decisions-register id; or a
    lessons id (Ax, Bx, Cx, Dx, Rx are rows of the research session's lessons file). A long quote shows its first words and
    a number such as [S7]; the full words are in `sources.md`.
  - **Mark**, one of:
    - **RIGHT**: the old project did this, and it is correct. It is carried over as behaviour, written anew.
    - **FIXED**: the old project did this wrongly or not at all. It says what changes.
    - Questions for the owner (Qn, listed below) were answered on 2026-11-30; each such requirement now carries RIGHT or FIXED
      with "owner 2026-11-30, Qn" as its source.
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

## Questions for the owner (answered 2026-11-30)
Each was put with the agent's recommendation. The owner's answer to all of them: "Yes, I agree with your recommendations"
(relayed by the research session), so every recommendation below is the owner's decision.

| # | question | recommendation = decision |
|---|---|---|
| Q1 | Spaces in scoring (rules a–e): a missing or extra word break counts as 1 error; a space next to a digit or № is not scored; spacing around punctuation never costs. | Adopt a–e. They move known scores by 0.05 or less and end the "spaces on / off" switch. |
| Q2 | Answers on card-level questions (script card, handwriting card, housekeeping) and document tags (script, language): do they change data by themselves, or only when you confirm? | They become proposals, shown to you as one tap ("Yes, tag document 12345 German"). A machine check may propose a tag too. Nothing changes data without your tap. |
| Q4 | A save followed within 2 minutes by your own cut fix on the same card: is the save a check of the new cut? | Yes, as today. The 2-minute window stays, written as a rule with a test. |
| Q5 | Training lines whose two machine readers agree only weakly (the 527 lines near the agreement threshold): train on them, mask them, or leave them out? | Leave them out of training until a later package measures them. Kept in the catalogue, tagged. |
| Q6 | Neighbour-masked pictures are retired: please confirm. ("We refused masked neighbours several weeks ago" was relayed; your words at the time are not in the records.) | Confirm. The new project has no masked pictures at all. |
| Q7 | The old never-train list of documents (from the retired old ruler): does it still bind? | Keep it as a listed exclusion with its reason, and show its count in every training-set plan, until you release it. |
| Q8 | The teacher's 102 test rows outside the fixed 10-row draw: report them in a side table of each read-out, or not at all? | Not in read-outs. They are the selection set for soups (veto only) and are listed in the test record. |
| Q9 | Is training the page cutter (the row finder) in the new project's scope? | Not in the first version. The cutter is applied as a fixed model, recorded by version. Cutter training stays a later mechanism. |
| Q10 | A selection set for choosing among soups that is neither training nor test: the 20 teacher rows give a ±2-point range (too wide to choose). Would you read a part of the development lines for this? | Yes, about 60 development lines from documents no model trained on, read by you over time. Until then soups are judged by the rule "better than each of the top three", with the teacher rows as a veto. |
| Q11 | Rules we follow but never recorded in your words: train / test split by document; nothing removed without your tap; actions through desk pages; the research-phase data policy (train on everything we have, licences before production); the bot changes only on your word; fixed test versions; punctuation not scored; the sealed page test opened only on your word. | Confirm all eight in one answer. Each then has your words as its source. |
| Q12 | The old project's 160 px bridge reads (taller-cut models read squeezed to 160 px, kept only to compare with old tables). Should the new project read that way at all? | No. Every model is read in the way it trained. Comparisons with old 160 px numbers go to the difference list (GOAL.md point 9). |
| Q13 | The unclear parts of machine-made labels: hide them from training (as in Package 1, 21,672 lines) or not (as in Package 2)? | Not hidden, as now, until a card measures the difference. |
| Q14 | At most 300 machine-labelled lines per writer (1,493 lines are out because of it). Keep the cap? | Keep it until a card measures it. Your own typed lines are never capped. |
| Q15 | Every seed of a package draws the same synthetic lines. Keep that? | Keep it, so seeds differ only by their seed. |
| Q16 | The synthetic lines used to check training progress are today simply the first 300 lines of the pool. | Make them a fixed, named set of 300, recorded with each training set. |
| Q17 | Scoring treats capital (Mtavruli) letters and the five old letters as their ordinary forms. Your words for this are not in the records. | Keep it, as every score since 29 Nov has. |
| Q18 | May line pictures cut from library pages be stored on your private Drive as dated archives, as approved on 26 Nov, or should they stay only on the Mac and the server? (Two of our records disagree.) | Keep the 26 Nov decision: private Drive only, never public. It is the only copy of your hand-checked test lines off the two machines. |

## What is not in this list
- The desk page's look and wording: specified in the desk mechanism by what it must show and do, then rewritten last.
- Experiments: none during the freeze.
