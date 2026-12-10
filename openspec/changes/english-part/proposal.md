# English in a card's training set, an English test, and Latin counted on Georgian lines

## Why
The owner, 2026-12-10: "I want to train from scratch beacuse the base model know english and our georgian model already
went through catastrophic forgetting. We just need to understand what do we need for this. I think that we need tiny
amount of english data, but maybe I'm wrong" and, to the plan below, "IAM yes, both arms 1% and 5%"
(records/owner_words/2026-12-10-english-from-scratch.txt). The package is Georgian-only by design: a set with a Latin row
is refused, a card names one synthetic pool, the test register holds one current Georgian test, and the score drops
punctuation and charges digits to Georgian. None of it can measure or train English.

## What changes (a rule change: what trains, a new test, a new score)
1. **English pools.** A named, hashed pool of English lines (picture + text), registered once in
   `records/english_pools.toml` from an input folder, as carried synthetic pools are. Two importers make a pool folder:
   IAM lines (parquet: image + text, Teklia/IAM-line) and the old project's synthetic English subset (parquet: jpg + text).
2. **A card may name an English part:** `[data] english = { pool = "<name>", share = 0.01 }`. The builder draws
   n = round(share × other samples per pass / (1 − share)) rows from the pool, each origin (IAM / synthetic) in the pool's
   own proportion, by a key of the pool, the share and the row (never the training seed), weight 1, read in the T view
   at the line height, as carried synthetic rows are. The rows ride in the synthetic manifest with label source
   `english`; the plan gets an `english` section (pool, share, formula, rows, resulting share, origins). No English
   validation rows: the validation set stays the reference card's.
3. **Main sets stay Georgian only.** The language check refuses a Latin or mixed row unless it is a row of the card's
   named English part. A card without `english` builds exactly as before.
4. **An English test**, registered apart from the Georgian tests (`records/english_tests/<name>/`: lines.jsonl, pictures,
   version.json; its own registry), from an English pool folder (IAM test lines). It never becomes the Georgian
   "current" test.
5. **Reading and scoring it.** `ghtr english read` reads an English test's stored pictures (T view) with a trained model
   or a soup into a read folder, as `ghtr read` does for Georgian. `ghtr english score` gives the character error rate
   over all characters (NFC, runs of white space as one space, nothing else removed) and the word error rate, per
   model, with an interval over lines; two models give their paired difference.
6. **Latin letters written on Georgian lines** are counted in every Georgian read-out (headline lines whose label has no
   Latin letter: the Latin letters the model wrote there), beside the official score.

## Questions for the owner (each with the default used until you say otherwise)
- Q1 The English part's origins: IAM lines and synthetic English **in the pool's own proportion** (default) or IAM only.
- Q2 The share counts against **all other samples per pass** (real + synthetic), so 5 % is 5 % of what the model sees
  (default).
- Q3 The kept Latin / mixed archive lines (≈ 170 / 670) stay out for now (default); a later change may add them.
