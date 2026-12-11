# Release 36, real desk: handles on thin lines, the illegible mark, the hints' name

## Why
0.2.76 built the real desk on the server (250 lines, 832 cards, 232 boxes dragged), but `desk render` found 20
problems, so nothing was published. All 20 are cut-fix drags whose saved corners are not what the drag gives. Two more
faults showed on the real page: the reading card asks for ⁇ but gives no way to type it on a phone (the old desk had a
button; a phone keyboard gives "??", which the ledger and the catalogue keep as typed, so "??" would become a label), and
the hint names the base model ("qwen3vl-8b-lora") instead of the model that made the hints (soup-P-10).

## What changes
- A pointer that lands on overlapping handles grabs the handle whose centre is nearest, so the handle the owner drags
  moves exactly its own corners in the saved record, in the card's own order. Fixtures: the four real outlines, one
  stored turned 270 degrees, and a strongly leaning parallelogram; the page and render are both tested.
- The reading card gets a ⁇ button that types the mark at the cursor; typed "??" is saved as ⁇, and the card says so in
  plain words.
- The hint names the hints' own model in plain words from the hints record: a soup by its name and members ("soup-P-10
  (average of 10 card P models)"), a trained run by its name and card.

## Not changed
The catalogue's text import (it keeps the owner's text as saved), the routes, the store, the step buttons.
