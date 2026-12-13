# The desk, organised by task (release 37)

## Why
The owner, 2026-12-13, after the full page went live on their link: "can we organize HTR desk? The previous version had
sections with tasks and the buttons for showing exact tasks. Could we make something similar or the better way of
organization?" The page is one long list (347 open cards of five kinds mixed, then 484 done). Proposal shown in chat:
1. task buttons with counts on the home screen, done hidden until "show done"; 2. a section filter (Test, Training,
Validation, Documents) combined with any task; 3. one card at a time, Save opens the next card, "3 of 14" and back, a
list view as a switch; 4. one card per document (kind + script together, 166 cards instead of 332). Answer: "yes to
all" (records/owner_words/2026-12-13-desk-organize.txt on the server).

Publishing desk v1 (2026-12-13) also showed two gaps in the publish set, fixed here as technical changes.

## What changes (a page change; every save keeps its collection, key and fields)
1. **Home: task buttons.** The top of the page lists the tasks that have open cards, each with its open count: Read a
   line (read, recheck, testread), Fix a cut (cutfix), Document (document), Pick the variant (choice), Messages (msg).
   A task with no open card shows its count 0 and is not a button. Done cards are hidden; "Show done (N)" lists them
   (the same filter applies). Counts follow saves made on this visit.
2. **Section filter.** A row of section buttons (All plus each section on the desk, by its name) narrows every task's
   count and its cards; it combines with the task. The choice is kept in the page address (#task=…&section=…) so a
   reload keeps it; no store write.
3. **One card at a time.** Tapping a task opens its first open card (in the build's order: section → group → chip) with
   "‹ Tasks" and "N of M". A save that moves the card to done opens the next open card of the same task and section; a
   note save stays on the card. After the last card: "All done in this task" and the way back. A "List" switch shows
   all of the task's cards at once (the release 36 list, filtered).
4. **One card per document.** The build makes one `document` card per document in place of its doctag and script
   cards: the script question (Georgian / Not Georgian) and the tag fields on one card. Each button saves exactly as
   before: Georgian / Not Georgian → `taps`, key `script/<doc>`; Save tag → `tags`, key `doctag/<doc>`; Save note →
   `notes`, key `doctag/<doc>`. The card is done when its script tap is known (the ledger or this visit); a tag stays
   optional. desk_cards.toml gains the `document` kind (its question, labels and buttons, each button naming the card
   its key uses); doctag and script stay as kinds for the ledger and routes.
5. **Render checks the new page.** Render also opens the home screen, taps every task button in every section (counts
   equal the open cards shown), walks each task one card at a time to its end (N of M right, Save → next), and saves on
   every document card (both keys route as above). Screenshots add the home screen.

## Technical changes (behaviour the owner sees is unchanged)
6. **Page title.** The build writes the page's `<title>` from records/desk_page.toml (`title`), so the host's title rule
   leaves index.html as built and `desk verify --live-files` is clean.
7. **The page's file cap.** The publish set knows the artifact's 512-file cap: the first call carries `remove` (the
   recorded previous version's files the build no longer has); publish-set refuses, naming the counts, when the files
   after any call would pass the cap.

## Not in this change
Any change to what a save writes or how a save becomes data; the hints, the catalogue, the ledger; experiment cards.
