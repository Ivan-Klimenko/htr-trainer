# Approval of the requirements list

- **Date:** 2026-11-30.
- **What is approved:** this change (`initial-requirements`) as it stood at commit e97f7c1: 112 requirements in
  20 mechanisms, and the owner questions Q1, Q2 (which covers the former Q3) and Q4–Q18, each put with its recommendation.
- **How it was asked:** the research session put the list to the owner with the statement that agreeing with the
  recommendations covers every question and approves the list.
- **The owner's words (relayed by the research session):** "Yes, I agree with your recommendations"
- **Effect:** every recommendation is the owner's decision. The requirements that were marked UNDECIDED now carry RIGHT or
  FIXED with "owner 2026-11-30, Qn" as their source (the commit after e97f7c1 that adds this file). Package code may start,
  tests first (tasks.md, section 2).

| Q | decision |
|---|---|
| Q1 | Space rules a–e adopted; the "spaces on / off" switch ends. |
| Q2 | Card-level answers and machine checks only propose (document tags included); the owner's tap decides. |
| Q4 | A save followed within 2 minutes by the owner's own cut fix on the same card is a check of the new cut. |
| Q5 | Weak-agreement lines out of training until a card measures them; kept in the catalogue, tagged. |
| Q6 | Neighbour-masked pictures retired; the new project has none. |
| Q7 | The old never-train list kept as a listed exclusion with its reason and count until released. |
| Q8 | The teacher's lines outside the 10-line draw: not in read-outs; the soups' veto set; listed in the test record. |
| Q9 | Cutter training not in the first version; the cutter is applied as a fixed model, recorded by version. |
| Q10 | A development selection set of about 60 lines, read by the owner over time; until then "better than each of the top three", the teacher rows as a veto. |
| Q11 | All eight practices confirmed: split by document; nothing removed without the owner's tap; actions through desk pages; the research-phase data policy; the bot changes only on the owner's word; fixed test versions; punctuation not scored; the sealed page test opened only on the owner's word. |
| Q12 | No 160 px bridge reads; every model is read as it trained. |
| Q13 | Arbiter labels unmasked, as a named setting, until a card measures it. |
| Q14 | Writer cap of 300 machine-labelled lines kept until a card measures it; owner-typed lines never capped. |
| Q15 | The same synthetic draw for every seed, as a named setting. |
| Q16 | A fixed, named synthetic validation draw of 300, recorded with each training set. |
| Q17 | Mtavruli and the five old letters fold to their ordinary forms in scoring. |
| Q18 | The 26 Nov decision kept: line pictures on the private Drive as dated archives, never public. |

## Changes after approval (for the owner's next look)
Each is a change the research session asked for while reviewing the code; none changes a decision above.

| date | change | why |
|---|---|---|
| 2026-11-30 | config: a fourth root, the records root, for what only grows and is backed up (the ledger, later registries); the output root keeps what can be made again | the ledger is the owner's source of truth, not a disposable output |
| 2026-11-30 | ledger: save times are full moments ordered in UTC; one sync at a time (a lock); the one-time import of the existing owner ledger, proved complete | text order of mixed offsets is wrong; two syncs at once; the 2,058 existing records must arrive whole |
| 2026-11-30 | routing: old desk keys translated on import by a table that is data (old key family → card), derived from the ledger's keys; untranslated keys unrouted with family and count | the real desk's keys are not `<card>/<rest>`; nothing dropped or guessed |
| 2026-11-30 | catalogue: the split is a records file (one row per non-training document with its decision or ledger source; entering or leaving the test only by a new decision; the first version derived from the data and shown to the owner); a save routed to a test card on a non-test line, or the reverse, stops the build | roles must come from the owner's decisions, not code; the old duplicate-card fault |
| 2026-11-30 | cuts: a cut is named by a fingerprint of its outline, not by counting; lines are identified by place, and a re-cut page matches lines by overlap (a later link) | a late cut fix would have renamed cuts; ids must survive a re-cut |
| 2026-11-30 | test-sets: an old-style line keeps the text and the picture of the cut it was typed on; the set follows the document tag and the text's script (digit-only lines stay in the headline, mixed lines are foreign as one unit); the fixed teacher draw is a records file with its decision, imported at import, never re-drawn | a text must never sit beside a picture it was not checked on; every score so far rests on the owner's ten teacher lines |
| 2026-11-30 | language function: the 90 % share is a named value for the owner to confirm; Roman numerals count only when well-formed. Flags: the owner's exclusion first. Teacher draw: made among lines in test. Test registry: the stored status is a convenience the check enforces; an unregistered version folder is named with the command that completes it. Labels: a text not re-confirmed trains at the lower weight with the picture of its own cut | numbers and rules nobody decided are shown; a crash must leave a way forward; a text never trains beside a picture it was not checked on |
| 2026-11-30 | training sets: a row's weight is the whole number of times it is read in one pass (from the card, e.g. 6 confirmed / 2 not yet re-confirmed; fractions refused); plans state rows and samples per pass, checked through the trainer's loader | the ×3 fault: weights must mean one thing, counted the same way by plan, check and trainer |
| 2026-11-30 | training sets: the page-look (near-copy) check is a first screen with a named threshold, measured on real pages and confirmed by a second look before it may refuse a real build; the exact-copy check stays the hard stop. Cards: every value a training set or the trainer uses is read from the approved card | look-alike printed forms would raise false alarms; values outside the card are how choices went unstated |
| 2026-11-30 | cards: an approval covers the card and the sample sheet the owner saw (both by sha256); preflight ties the card to its training set and test version; differences from the reference card are computed and must all be listed | what was approved is what runs; changes must never come along unstated |
| 2026-11-30 | records: one write function for everything under the records root. Queue: a step names the files it writes, and a step that exits 0 without them fails the job. Training: every model provides one interface (processor, loss with its doubt rule, save / load with a hash, read); determinism stated per level | one durable way to write what only grows; the R30 fault; level 1 and level 2 share every check but the model |
| 2026-11-30 | queue: a frozen file that changes fails the job (after the running step; at preflight if it changed while the job waited), naming the file and both hashes | a result made while its inputs changed cannot be said to come from its card; a log line nobody reads is not a guard |
| 2026-11-30 | queue: a just-claimed job without a worker identity is called dead only after CLAIM_GRACE_SECONDS (60, a named value); each step runs in its own process group so a stop ends its children. Training: the level-1 tiny model (a 147,460-parameter CRNN with CTC, written in the package, random start from the seed) and PyTorch 2.14.1 under the owner's standing install rule | no live job failed by a race; no orphaned process on a shared GPU |
| 2026-11-30 | scoring: the fold's table (ჳ→ვ, ჲ→ი, ჱ→ე, ჵ→ო, ჴ→ხ) to be confirmed by the owner, with each read-out counting the characters each fold rule touches; ⁇ absorption counted per model (no cap) | the owner decided that the fold exists, not its pairs; an unbounded match should be visible |
| 2026-11-30 | scoring: a named wording value CARRY = 0.8 (a read-out's first sentence names a document, or ten lines, when they carry at least 80 % of a difference); one script function for the whole package (the scorer imports it) | a wording rule, shown; two classifiers drift apart |
| 2026-11-30 | the five old letters are not folded (the owner's words are in DECISIONS.md); a line holding one is shown for the owner's check; the fold-count line keeps Mtavruli only | the owner: we make a modern language model |
| 2026-11-30 | one scope table: out-of-scope groups (Latin, Cyrillic, old Georgian incl. ჶ ჷ ჸ, other) scored in their own buckets and kept in their own sets by one rule; Mtavruli kept folded (the research session's recommendation, not objected to); the old-letter leave-out is withdrawn | the owner: "the same rules for that kind of data and handle it the same way always" |
| 2026-11-30 | desk: card kinds and their writes as data, checked both ways against routing; a desk never shrinks silently (per-section in / out, a shrink needs a recorded reason); verify names state differences by place; render tests run the page's own JavaScript in a pinned headless browser (Playwright) and fail, never skip, without it; the level-1 page is a minimal template through the same build and save path, and the old desk is replaced only by the full page shown to the owner | the old desk's faults: unrouted cards, lines leaving silently, pages published untested |
| 2026-11-30 | cuts: T and V2 pictures named "T/1" / "V2/1"; a new cutter version applied to a document only by a decision record, the count of owner-labelled lines it would send to a check printed first; an owner-labelled line without a match stays, needing a check; a turned cut keeps its line off the reading cards until fixed | a re-cut must never silently take the owner's lines out (it once took 24) |
| 2026-11-30 | synthetic: the legacy share of handwriting lines is 58 % ±2 points (was "about 58 %"); font groups are a registered data input whose groups each name the owner's decision | a bar must be a number; group membership is the owner's, not the code's |
| 2026-11-30 | synthetic (replaces the row above on the legacy share): the legacy share and its tolerance are card values, sourced to the owner's A3 ("about 58 %", no cap), not a spec bar; synthetic text takes the one language path and the plan counts its characters by scope group; the card's sheet shows synthetic rows by the same sampling, and a card with synthetic lines whose sheet shows none is refused | the owner decided 85 / 15 and A3, not a ±2-point bar; review htr-e8 |
| 2026-11-30 | training: the choice rule names its rows ("lowest validation loss on real validation rows"); the receipt states the validation sets read and the one that chooses; choosing on synthetic validation is refused; a card may ask for a logged synthetic validation curve | the checkpoint is chosen on real lines only; review htr-e8 |
| 2026-11-30 | labels: machine labels a registered input with hashes; the receipt states method, arbiter_masks and masked rows, and the job stops when they differ from the card; every machine reading in or counted out, listed, summing; thresholds name their source; machine rows on the card sheet | the P2 runs' unmasked arbiter labels were never decided (review htr-e8) |
| 2026-11-30 | document tags: the handwriting bars on the random 90 only (the chosen 30 beside), with Wilson intervals and words when only the point rate meets a bar; every evaluation logged and counted; adoption only by the owner's decision record; mixed lines on the kept side (owner "let's keep"); the empty-picture measure lists candidates and keeps them out only once adopted with its evaluation on the owner's six crops | the 120 lines were already seen with the old filter; a 27-line denominator is decided by two or three lines (review htr-e8) |
| 2026-11-30 | document tags: the empty-picture adoption also bounds the crops with owner text it calls empty (at most 2 %: this session's proposed value, FOR THE OWNER to confirm or change); logs that only grow are written by an append door that refuses changed earlier bytes | a measure calling every crop empty finds all six; a rewritten log can change history (review htr-e8) |
