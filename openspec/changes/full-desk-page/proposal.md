# The full desk page (release 36)

## Why
The owner, 2026-12-11: "Our htr desk is for the data - adjusting labels and boxes, generating the hints, checking the
data or picking the right variant. It is the main page for working with data for me" (records/owner_words/
2026-12-11-production-desk.txt, quoted in openspec/changes/production-desk/proposal.md). Release 31 gave the desk its
commands, store and checks; 0.2.74 built the real desk on the server (250 lines, 832 cards, 0 render problems). But the
page is the level-1 template: unlabelled text boxes, the cut fix as a bare text field of corners, no drag box, a hint
on few cards, no variants to pick between, no open/done tallies. tests/test_desk.py says the old desk is replaced only
by the full page, shown to the owner first. This change makes the full page.

The working parts are taken from the old desk (the old project's docs/desk/index_v88.html … v94 and its generators
402_desk_pair, 408/409_desk_pages, 436–439 desk_ab, 547_desk_cards_h4): plain words on every card, the "Adjust the cut"
card (the line in its page with the cut drawn on it; Top / Bottom / Start / End step buttons; "Undo all moves"), the
hint with its model or "being refreshed", the word question with one tap per word, open and finished tallies. No
archive picture is copied into this repository.

## What changes (a page change; what a save writes is unchanged except where named)
1. **Labelled fields, plain words.** desk_cards.toml gives every kind its question (`ask`), every button what it writes
   in plain words (`says`) and every field its label (`labels`); the build refuses a kind without them. The page shows
   the question, labels every field, and puts each button's words beside it. Every card shows its place: section →
   group → chip N as of vN.
2. **The hint beside the picture.** "hint by <model>" (the hints' model name, else the start of its hash) or "being
   refreshed"; the text field is prefilled by the existing prefill rule (the owner's earlier text, else the machine's
   reading), and the page says which.
3. **Cut fix: a box to drag.** The cut fix card shows the line in its page (a region picture, `pictures/region-
   <picture stem>.jpg`, the named desk's region rule) with the current cut drawn over it: four corner handles and four
   edge handles, dragged by mouse or touch (pointer events), plus the old desk's step buttons and "Undo all moves".
   "Save cut" writes `cuts` / key `cutfix/<doc>/<page>/<line>` / fields `{corners, on_cut}`: four [x, y] corners in
   whole page pixels (tl, tr, br, bl), the cut it was made on, the shape the catalogue's cut fix reader takes as it is.
   A line whose picture is a fixed crop with no place on its page says so and offers the note only.
4. **Pick the variant.** `ghtr desk build --variants H2`: a second hints set (another model). A line not yet read whose
   two readings of its current cut differ gets a choice card: the readings side by side, one tap picks; "Neither is
   right"; the save is `choices` / key `choice/<doc>/<page>/<line>` / fields `{choice, candidates, on_cut}`. The route
   is a card question (recorded, never applied as a label: only the owner's text is a label). The page also draws
   picture candidates (a candidate with a picture) so a later source of cut variants needs no new page.
5. **Open and done.** Tallies at the top (to do, done, cut checks if a box looks wrong; per kind). Open cards first, by
   section → group → chip; then done cards. A card is done when the build knows its save (an answer card's saved
   state; a cut fix whose current cut is the owner's; a document, script or choice card with a save of its key in the
   ledger), or when saved on this visit: it moves to done and shows what was saved. store.js and its banners are
   unchanged.
6. **Phone first.** One column, no sideways scroll at 390 px, light and dark themes (prefers-color-scheme).
7. **Render checks every card of every kind** in the headless browser at phone width: rendered, a label on every field,
   plain words on every button, the question shown, the place shown, the hint's state shown, a drag box on every cut
   fix with a place on its page, and no sideways scroll. It then drags every cut fix's box and taps every variant with a
   recording store: each save must route, name the button's collection and fields, carry the dragged corners exactly
   (a stale or unmoved box is a problem) and name the choice tapped.
8. **`ghtr desk screenshots D --out FOLDER`:** phone-width pictures (light and dark) of the top of the page and of one
   card of each kind, for showing the page to the owner. FOLDER must not exist.

## The level-1 template
It goes: the full page replaces index.html and desk.js in place. Two templates would mean two render paths and two
page hashes for one store and one save path; the full page passes every level-1 check (the same build, routing, store,
log-before-current, free note, no pre-chosen button, render tests). The fallback until the owner has seen the full page
is the old desk on the owner's link, which this release does not touch.

## Not in this change
Publishing the page over the owner's link (the owner sees the screenshots first); applying a variant pick or a cut
check as data beyond what the catalogue already does (a pick stays a recorded card answer); any server step.
