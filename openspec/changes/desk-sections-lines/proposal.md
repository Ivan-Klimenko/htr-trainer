# The desk: each card's section, the document's lines as numbered buttons, and an All side (release 40)

## Why
The owner, 2026-12-17, after round 1 went live: "What can we do that I will see category inside task on the desk? For
example, "read a line" could be for train of dev or test, I cannot see it. Also I want to be able to see already
labeled rows in one interface with not yet labeled - we have this interface with buttons for row number and sign
labeled/unlabeled" (records/owner_words/2026-12-17-desk-sections-lines.txt on the server). The section is only in the
small grey place line, and a task shows either its waiting cards or its done ones, never both.

The plan was told to the owner in chat at once (items 1-3 below), with "maybe we adjust something after use" carried
from release 39; it follows their words item by item, so it starts without a second question (the owner's standing
rule: never wait on a question).

## What changes (a page change; every save keeps its collection, key and fields)
1. **The section on every card.** A coloured label at the top of each card names its section as the section buttons
   do (Modern test, Training lines, Validation lines, Other scripts (kept, not scored), Documents). On the home screen
   each task button also shows its count per section on the chosen side when the section filter is All (for example
   "Training lines 176 · Validation lines 144").
2. **The lines as numbered buttons.** Above the card in the one-at-a-time view, a strip of buttons, one per card of the
   same task in the shown card's section, in line order, numbered 1 to N: "✓" on a labelled one (done or a cut check),
   plain on one still waiting, the shown one marked as the current and scrolled into view; about three rows high, it
   scrolls inside itself. Tapping one opens that card; a card not on the chosen side opens on the All side. (First
   drafted per document; on the real desk 191 of 299 documents have one reading card, so it follows the old desk's
   numbered set instead.)
3. **An All side.** The switch becomes Waiting / Done / All. All shows every card of a task (waiting and labelled), in
   line order (section, then document, then chip), with the same task buttons, sections, one-at-a-time and list views; a labelled card shows its
   saved text and Edit as on the Done side, a waiting one its form. The side is kept in the address (`#side=all`). A
   save that finishes a card on the All side opens the next waiting card, as on Waiting.
4. **Render checks the new parts.** Render checks that every card shows its section; on the All side each task's count
   equals all its cards; in each task one card's line row has one button per card of its group with the right marks,
   and tapping a labelled line opens it.

## Not in this change
Any change to what a save writes or how a save becomes data; the hints, the catalogue, the ledger; experiment cards.
