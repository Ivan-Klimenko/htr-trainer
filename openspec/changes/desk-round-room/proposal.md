# Room for rounds, and the document's pictures (release 38)

## Why
The owner, 2026-12-13, asked why the unlabelled training rows and the dev lines are not on the desk. They are in the
catalogue (43,643 training and 1,170 validation lines with no owner save); the desk's scope takes unlabelled lines
only through a round file, and none was made. Proposal shown: a first round of 200 lines beside the current cards,
hints prefilled (150 training lines where two models disagree most, 50 validation lines at random), "Pick the variant"
where two models differ; then a heartbeat line naming both open questions (the round; pictures on the document cards).
Answer: "yes" (records/owner_words/2026-12-13-desk-round-1.txt on the server).

The page cannot take the round as built today: the artifact holds at most 512 files, and desk v2 already uses 485
(250 line pictures, 232 region pictures, 3 page files). Each new line adds a picture.

## What changes
1. **Line pictures in sheets (technical: the owner sees the same pictures).** The build packs the line pictures into
   sheets: images of at most 24 line pictures stacked top to bottom (each at its own size, left-aligned), named by the
   sheet's content hash (`pictures/sheet-<sha>.png`); desk.json gives each card its sheet and the picture's box in it
   (x, y, w, h). The page shows the box of the sheet at the picture's size (no stretch, no neighbour visible). Region
   pictures (the cut fix's page with the drag box) stay one file each. The cap check counts sheets. With 450 line
   pictures the page needs about 19 sheets + the regions + 3.
2. **The document card shows its document.** Each document card shows up to three line pictures of the document (the
   desk's own lines of it, in the build's order; none on the desk: it says so), from the same sheets; no new file.
3. **Round lines without a cut card.** A line that is on the desk only through a round gets its reading card (and a
   choice card when the variants differ) but no cut fix card, so it adds one line picture and no region. A cut problem
   is said in the note. (Lines on the desk for other reasons keep their cut cards.)
4. **Render checks** every sheet crop (the shown picture equals the line picture byte-for-byte after decoding: pixel
   compare at the picture's size, no neighbour row), and every document card's pictures.

## Not in this change
Choosing a round's lines (a round file is an input: its lines and reasons are recorded with the build); what a save
writes; the hints; the ledger.
