# Language check on hints, and a Waiting / Done switch (release 39)

## Why
The owner, 2026-12-13: "We had some procedure for the hints - checking them with language models and proposing the
corrections and the corrected phrase meaning, could we do the same? Also could we organize done cards the same way as
waiting for the labeling, please let think about interface". Shown: the block and the switch below. Answer: "let "use
proposed" be the button, and let it looks the way you described, maybe we adjust something after use"
(records/owner_words/2026-12-13-desk-langcheck-done.txt on the server).

The old project did this with its scripts 119 (char 7-gram LM on Leipzig web+wiki), 121/122 (the recognizer's letter
confusion channel and the dictionary candidates it reaches), 135/160 (word evidence for a reading) and a written
proposal + meaning by Claude from the text only (never the picture). Those scripts are in the old repo's git history
(before bf9f9bd8). Measured there: letting the dictionary change hints automatically did not help (names, old spellings
and real misspellings get "corrected"), so the proposal is shown beside the hint, never prefilled.

## What changes
### A. Language check (computed)
1. **Assets, server-only (never in the public repo: Georgian text):** lexicon v3 (1.03 M forms with counts; Leipzig
   word lists + Hunspell + Wikisource; old project data/lex/ka_words_v3.tsv), the char 7-gram LM (old
   data/lm/char7_leipzig.pkl, 343 MB) and the confusion data (old data/confusions/table.json and the channel of 121).
   They are registered as project inputs by sha256 with their licence lines (Leipzig CC BY; Wikisource CC BY-SA;
   Hunspell's licence as recorded in the old SOURCES.md). No pickle is loaded by ghtr: a one-time recorded conversion
   writes the LM in a plain format (counts in a table) that ghtr reads.
2. **`ghtr desk langcheck --hints H [--variants V] --name L`** writes output/desk-langcheck/L/langcheck.json: for every
   line of the hints, the hint split into words (punctuation kept apart), each word's dictionary count, a flag
   (unknown / rare under a set count / known), and up to 3 real words the models' usual letter mix-ups could hide
   (edit distance ≤ 2, reachable by the channel, with counts and the swaps); the LM score of the hint line; and, where
   the second model differs, the same for its reading. Names cannot be told apart from unknown words: the flag says
   "not a known word" only, never "wrong".
3. **Claude's notes, an input file** (`--notes FILE`, {"notes":[{"line","proposed","meaning","by"}]}): the proposed
   reading (NFC, Georgian + punctuation + ⁇; never NFKC/casefold) and its meaning in English, written by Claude from
   the text and the evidence only. `by` is required. The build records the file's sha256.

### B. The block on the card (reading cards with a hint; test reading cards too)
Under the hint: "Language check (text only, not the picture)", each flagged word with its closest real words and
counts, "✓ other words are known" when so, "Proposed: …", "Meaning: …", and a [Use proposed] button that puts the
proposal into the text box (nothing is saved until Save text). Lines without a note show the computed part only;
lines with nothing flagged show "✓ every word is known" only. Collapsed state is not needed.

### C. Which text a save started from
A reading save records `started_from`: "hint", "proposed", "variant" or "typed" (a new optional field; earlier saves
without it stay valid everywhere: sync, ledger, export, verify). This lets the next release measure whether the
proposals help before anything is used for more.

### D. Waiting / Done switch
One switch at the top, [Waiting N] [Done M]; the same task buttons, section filter, one-at-a-time and list views on
both sides, counts for the chosen side; "Show done" goes. Done side: newest save first; each card shows the saved text,
the save time (owner's local time as the page shows it), the letters changed from the hint highlighted, and [Edit],
which reopens the card; a new save is a new record and the earlier one is kept (as today). A search box (line name or
text) on both sides. The page address keeps the side (#side=done).

## Not in this change
Using the language check to change hints or labels; choosing a round; what other saves write.
