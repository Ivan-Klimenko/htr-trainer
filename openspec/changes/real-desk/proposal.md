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
- The reading card gets a ⁇ button that types the mark at the cursor. A reading with "??" is never rewritten silently:
  the card asks whether the marks are letters the owner cannot read (saved as ⁇) or real question marks (saved as
  typed), and the record names the choice (directive "??: ask, never convert silently", 2026-12-12).
- The hint names the hints' own model in plain words from the hints record: a soup by its name and members ("soup-P-10
  (average of 10 card P models)"), a trained run by its name and card.

## Not changed
The catalogue's text import (it keeps the owner's text as saved), the routes, the store, the step buttons.

## Cause (found with the fixtures, tests first)
The four outlines are not skewed: they are thin near-rectangles (corners 0 and 3 are 60-156 page pixels apart, about 13
CSS pixels on the phone). Each handle is a circle of radius 14 CSS pixels, and the circles are drawn in the order top,
right, bottom, left, 0, 1, 2, 3, so handle 3 lies on top of handle 0's centre. render pressed handle 0 at its centre;
the browser gave the press to handle 3, and the page moved corner 3. The saved record looked "leaning" only because
corner 3 had been dragged. render's expectation (corner 0 moves, in the card's order) was right; the page was wrong,
and the owner pressing the top-left handle of a thin line would have moved the bottom-left corner. The ordering of
review finding 8 was not involved (corner handles are in the card's own order; on thin-b the right edge handle was
likewise covered by corner 2). The fixtures reproduced the real render problems to the pixel ([278, 840] saved,
[277, 780] given, against [280, 830] / [279, 782] on the server).
