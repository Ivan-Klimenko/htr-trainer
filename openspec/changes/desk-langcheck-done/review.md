# Release 39: the second reader's findings (2026-12-13)

An independent review of 1f1a7de (relayed by the coordinator). The suite passed (1530). The pickle reader held against
10 attack pickles. On the server, the real model converts in 33 s (5.1 GB of memory, a 598 MB SQLite file) and scores
the same as the old 119 to 1e-13; the real lexicon parses, and a search takes 0.4 ms per word.

The tests came first (fb8da74). The fixes are in one commit ("Release 39, the second reader's findings: ..."). Each
row names the planted fault that shows the fix is tested; all 17 plants in the table were caught.

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 | MED. The real table.json writes an empty side as "∅" (a row like "two letters → ∅"). `swaps_of` took "∅" as a letter, so a dropped or added letter was never restored. Digit read forms never matched, because tokens split digits from letters. Bigger: that table is a thin 120-row summary (42 lines), not old 121's channel | Two parts. (a) `swaps_of` reads "∅" as "". A run of letters and digits that holds a letter is one word, so "3→n" can restore it. (b) New `ghtr desk asset channel-build --hints H --name N --owner-words W` fits the channel the old-121 way, written fresh (`edit_blocks`, `fit_channel`, `channel_pairs`, `build_channel`). It takes one Levenshtein path per pair, merges each run of neighbouring edits into one block `written → read` (an empty side as ""), and counts the blocks. Blocks of at most one letter a side go to `letters`, longer ones to `blocks`. The pairs: the catalogue's owner text on the line's current cut (from the ledger, or the owner's dated words) for each training or validation line (`split.TRAINING_ROLES + VALIDATION_ROLES`; never a test role), against H's reading of the same cut. A reading with ⁇ is skipped. The table is written to `output/desk-channel/N/N.json` and registered as a confusions asset. Its record holds the sha256, `made_from` {H's name, sha256}, `pairs` and `lines`; `register` writes a dict value as a TOML inline table | ∅ read as a letter; digits split from letters: `test_empty_marks_and_digits_in_the_table_restore_letters`. Test lines taken; no line ids recorded; empty sides dropped: `test_the_channel_is_fitted_from_owner_readings_of_training_lines` |
| 2 | LOW-MED. The page's JSON in `<script type=application/json>` escaped only "</". A note holding "<!--<script" killed the page | Every "<" in the embedded data is written as `<` | only "</" escaped: `test_a_note_with_markup_keeps_the_page`. It builds with a note meaning `<!--<script> and </script>`, finds no "<" in the data, and the page shows the meaning |
| 3 | `load_notes` raised TypeError or AttributeError on a non-string field | `line`, `by`, `meaning` and `proposed` are each checked first: "note i (line …): FIELD is not a string (TYPE)" | check removed: `test_notes_of_another_type_and_unread_pickles_are_refused_by_name` (all four fields) |
| 4 | `lm-convert` on a corrupt, truncated or non-pickle file raised | The load catches UnpicklingError, EOFError, TypeError, ValueError, AttributeError, IndexError, KeyError, ImportError, MemoryError, OverflowError, UnicodeDecodeError and RecursionError. It refuses "NAME: not a readable pickle (…); nothing converted", and no table is written. The reader's own refusals still name the global | the first two dropped: the same test (a truncated pickle, "not a pickle at all", an empty file) |
| 5 | A hint with no checkable word (only ⁇, digits or punctuation) said "✓ every word is known" | `card_block` carries `words` (the number of words). The page says "no word to check" when it is 0, and `desk render` expects that text (`desk.no_word_or_known`) | the case dropped in desk.js: `test_the_block_shows_flags_proposal_and_use_proposed_fills_the_box` (a fourth case, "⁇ 12 ,") |
| 6 | A note shown on no card was silent | build.json `notes` = {given, shown, not shown, first not shown (up to 10 line ids)}. The build's report prints "Claude's notes: N given, K on a card" and "M note(s) on no card (…): ids" | nothing missing: `test_notes_on_no_card_are_listed` (a note on a round line, built without the round) |
| 7 | On the Done side, a cut check said "saved before this desk" with empty text | A check nobody saved on this visit says "a check to make only if the box looks wrong", with no time. After a save it shows the save | wording dropped: `test_done_side_words_for_checks_documents_and_choices` |
| 8 | A document card's time and order took doctag saves | `saved_at` of a document card reads the script key alone | doctag back in: the same test (`desk.saved_at` with a later doctag save, and with no script save) |
| 9 | On the Done side, a choice card's candidates stayed live; and `open()` moved cut checks into the Done part | (a) The picks' rows are hidden on Done cards until Edit is open (CSS), and the click handler returns there too. (b) `open()` re-appends only nodes already in the Done part, so a check stays beside its line's card. `done_order` (render) compares only done cards; checks stand by their line | picks live: the same test (not visible, then visible after Edit). Checks moved: the same test (the check's part is unchanged after a Done visit) |
| 10 | `save_trace` skipped every hidden button | Only `data-label="Edit"` is skipped. Any other hidden button raises DeskError "save trace: the KIND card's button 'LABEL' is hidden" (named at once instead of a 30 s click timeout) | every hidden button skipped: new `test_known_bad_a_hidden_save_button_is_named` (Save text hidden by CSS) |
| 11 | tests/test_desk_organize.py:121-130 compared only the read task's Done list | The test loops over every task with done cards and compares the visible Done list with the build's done cards (+ the card just saved) | the other tasks' Done lists also hold open cards: `test_counts_follow_a_save_and_done_shows_on_request` |
| 12 | The rare flood: a floor of 5 flagged 79 % of the lexicon's forms | Only unknown words (count 0) are flagged. The count stays in langcheck.json (and `candidate_floor` = 5 still bounds the closest real words). Cards never say "rare". The spec says so | rare flagged again: `test_the_language_check_flags_words_and_finds_hidden_words` ("another", count 3, is `known`, count 3) |

Notes:
- The channel test drops each pair's first letter in the hints, so the fitted table is known exactly: letters only,
  each `(first letter, "")`, counted per pair. A test-role line given a reading in the catalogue is never a pair.
- The order of the Done side within a task other than "read" is not tested on its own: the sample has two or more
  done cards only in the read task. Two extra plants on that order were not caught: `done_order` looking at the first
  task only, and the Done list sorted for the read task only. The per-task membership is tested (finding 11).
- `named_desk.py` (the named desk's page, not this desk) still escapes only "</". It is not part of this release;
  its data holds no Claude notes.
- I edited `src/` while the first tests commit's hook ran, and the hook refused it for stray writes. The code was set
  aside as a patch and the tests were committed again with nothing changing.

## Review of 0a77c6e (the second reader, 2026-12-14): render gate keeps every card clickable

The probe: on cut cards outside the pointer sample, a Save button with display:none, pointer-events:none or covered by
an overlay gave render problems [] (in-page `button.click()` presses any element). Tests first in 722904b
(tests/test_desk_render_gate.py, xfail); the fixes below.

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 | HIGH. In-page presses skipped every clickability check | `CLICKABLE` (JS) before every press: in the page's saves (`SCRIPT_SAVES`), the in-page walk (`WALK_STEPS`), and by the pointer (`_unclickable`: cut Save, taps, document fields and buttons, walk steps, the ?? check's field and buttons). It says why: missing, hidden (display / visibility / no offsetParent), no size, outside the window after `scrollIntoView({block: "center"})`, pointer-events none, disabled or read-only, or "covered by TAG.class" (`elementFromPoint` at the centre is neither the button nor inside it). Fields are checked the same way. Problem: "CARD: the WHAT is not clickable (WHY)" (", in the walk" for walk steps); the card is not pressed, and a walk step is skipped | hidden check gone, pointer-events check gone, cover check gone, the in-page saves unchecked, the in-page walk unchecked, the pointer Save cut unchecked: `test_known_bad_unclickable_buttons_outside_the_sample_are_named` (cut cards 4–6 of one shape: hidden, pointer-events:none, covered by an ::after overlay; plus a Save text hidden on a read card walked in the page) |
| 2 | HIGH. Walk pointer steps went to a task's first 3 steps | `walk_plan`: per task, the pointer takes the first 3 steps of each `walk_shape` (kind, section, prefill or none, language check or none, region or none, candidates, pictures 0–3+) and finishing button. The other steps run in the page, one call per run of steps. On a read card a second finishing button (`FINISH_ALSO`: "No text on this picture") takes over on a later card of a shape whose first card took Save text, 3 times a task. "Confirm text on this picture" is the recheck kind's finishing button. render.json `checked["walk shapes"]` = {task: {shape and button: [by pointer, steps]}} | pointer = first 3 of the task; no second button: `test_every_walk_shape_gets_pointer_steps` (asserts every shape of the open cards got pointer steps, by pointer == min(n, 3) per key) |
| 3 | MED. Shape keys too coarse | `cut_shape(card, geometry)` adds thin (CSS height < 2 × the page's HANDLE, read from desk.js), first corner near the picture's edge (within one HANDLE), and line picture or none. Every box is measured in one call (`ALL_GEOMETRY`) before the sample. `choice_shape` adds the language check and section. `document_shape` is (status, min(n, 3), held) | thin, edge, section, cap at 2, held dropped: `test_card_shapes_tell_thin_edge_held_and_language_check_apart` |
| 4 | MED. A batch ran on after missed saves; no latency | `SCRIPT_SAVES` stops after `MISSED_SAVES_STOP` = 3 missed saves. The rest are marked stopped, and one problem says "WHAT: the batch stopped after 3 missed saves; N not saved". The recording store logs each save's latency from the last press (a capture-phase click listener). render.json `saves` = {count, slowest 5, "over 5 s"} | never stops: `test_known_bad_a_batch_of_missed_saves_stops_and_slow_saves_are_listed`. No latency: that test and `test_a_save_over_five_seconds_is_listed` |
| 5 | MED. Tests checked counts as ≤, not == the sample | The gate test asserts tapped, documents by pointer, dragged (per `checked["drag shapes"]`) and walked by pointer (per walk shape) == min(n, 3) summed over shapes, computed in the test from the cards. The fixtures now have more than 3 cards of a shape in the read, choice and cut tasks, so the in-page walk runs (`_many_read_cards`). Before, the small fixture never reached `WALK_STEPS` | drags not per shape: the same test and `test_render_acts_by_pointer_on_a_sample_and_checks_every_save` |
| 6 | LOW. No check of the handle after a drag; no outward drag | `redrawn`: after each pointer drag's save, GEOMETRY is measured again and the handle compared with where the saved first corner puts it (1 px). `_outward_drag`: the render's first pointer drag is followed by a drag OUTWARD = 12 CSS px past the picture's top (else bottom) edge; the saved corner must be the page's hold (`on_picture`) | no outward drag; expecting no hold: `test_known_bad_a_page_that_lets_a_corner_off_its_picture` (desk.js `inside` patched to return the point) |
| 7 | LOW. Document pictures only on the pixel sample | `document_pictures` on every document card: each picture's box equals the box of its line (the build now writes `picture_lines`; for an older build, a line of the card's document), and the page's frame has that box (`data-box`) and that sheet (`img src`) | line check dropped: `test_known_bad_a_document_picture_of_another_line_or_sheet` |
| 8 | LOW. A per-candidate card with no pick button was skipped | "CARD: the variant card shows no pick button in the walk" (the step is still skipped, so the walk goes on) | skipped silently, in the page and by the pointer: `test_known_bad_a_variant_card_with_no_candidate_button_in_the_walk` (pick buttons hidden on one card; removed on a card walked in the page and on one walked by the pointer) |
| 9 | Requirement title | Renamed to "Render saves every card by its own button, the pointer on every card shape" (MODIFIED and RENAMED in this change's delta). The old title stays in full-desk-page's spec, and its tests there still name it | — |

Mac render of the real desk copy (1,333 cards, Mac only): 0 problems. Before this fix: 165 s. Now: 193 s in total (cards 39.1 s, walk 79.2 s, pictures 72.0 s). Checks: 36 dragged across 15 drag shapes, 1 outward drag, 252 cut saves; 6 tapped of 197 choice saves; 9 of 310 documents by pointer. The walk: read 320 (9 by pointer), cut 21 (6), document 310 (9), choice 197 (6); 0 skipped. 1,922 saves, none over 5 s; latency is now recorded in ms, to 3 decimals. On a 4–5× slower server that is about 15 min.

Notes:
- The walk covers open cards only. The real desk has no open recheck, testread, old-style or other-scripts cards, so those shapes do not appear there. The fixture tests the shapes it has.
- `_finish` was removed: the walk's pointer step (`_pointer_step`) presses the planned button.
- Plants: 21, all caught. With only the "hidden" line removed (G1), the no-size check still says "hidden (no size)".
  So G1 was planted again with both lines removed (G1b), and that is caught. G18 (in-page) and G19 (pointer Save cut)
  were missed by the first tests. The tests were strengthened: a pointer-sample card's Save cut is hidden too, and the
  pick buttons are removed by a page script on a card walked in the page and on one walked by the pointer.

## Re-review of 9d4dcf1 (the second reader, 2026-12-14): render checks every control

The probe: only the pressed button was checked. These all passed with no problem: an overlay over a cut fix's
picture (handles unreachable), a second candidate hidden, "Neither is right" hidden, and "No text on this picture"
hidden on a read card walked in the page. Tests first in a538311 (tests/test_desk_render_controls.py, xfail).

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 | MED. Controls render does not press were never checked | `control_checks` runs as the page first shows every card, before render presses anything. It runs `CLICKABLE` without pressing on every owner control (`button, input, textarea, select, [data-handle]`) of every full-page card; `.done-view` and `.marks-ask` are excluded. `control_needs` lists what each card must show: its kind's buttons, a pick button per candidate, "Use proposed" with a proposal, the ⁇ button on a reading card, and four corner handles on a region (a cut fix with no region needs only its note). A missing one is a problem: "CARD: no WHAT on the card". `done_order` checks the Edit button of every done card in each task's Done list the same way ("… on the Done side"). `CLICKABLE` now also says "not visible (opacity …)" when the product of opacities up the tree is under 0.1. It scrolls only when the element's centre is out of the window, and tries again at the centre when the first point is covered (a sticky bar). Handles are SVG and have no offsetParent; another handle of the same box on top counts as the handle (the page presses the nearest centre). A handle is tested where it shows on its picture: its centre, held 1 px inside the picture. If that point lies outside its circle, the handle is "off its picture" | no sweep; no opacity check; any cover accepted on a handle; buttons or handles left out of the sweep; the press point not held on the picture: `test_known_bad_every_control_of_every_card_is_checked`. Its cases, all outside the pointer sample: overlay over a cut picture, a corner a picture's height off its picture, the "Top" step button hidden, second pick hidden, "Neither is right" hidden, "No text" hidden on an in-page walked read card, ⁇ at opacity 0.05, "Use proposed" hidden, "Old style" hidden. No presence check; no Done-side sweep; no pick needs: `test_known_bad_a_control_gone_and_a_hidden_edit_on_the_done_side` |
| 2 | LOW-MED. A save over 5 s was only listed | Each is also a problem: "KEY: the save took S s (over 5 s)" | `test_known_bad_a_save_over_five_seconds_is_a_problem` |
| 3 | LOW. Zero outward drags was silent | Before measuring, the handle is scrolled to the window's middle so there is room past the picture's edge. Each pointer card is tried until one drag is made. With region cut fixes and none made, render reports "no outward drag: …" | `test_known_bad_no_outward_drag_is_a_problem` (OUTWARD larger than the window) |

Mac render of the real desk copy (desk13f): 4 problems, 197.7 s (cards 43.8 s, walk 77.3 s, pictures 73.9 s), 1,922
saves, none over 5 s, 1 outward drag. The 4 problems are real, on two cut fix cards (ids left out of this public repo):
- one card: corner handles 2 and 3 and the bottom side handle lie 14–17 CSS px below its region picture;
- the other: corner handle 3 lies 14 CSS px below its region picture.

The drag layer clips them, so the owner can only reach those corners with the step buttons. The stored cut reaches
past the region picture.

A first version tested handles at their centre and named 26 handles on 7 cards. Those centres lay 1.7–4 CSS px past
the picture's edge, and their clipped circles still show and can be pressed. So a handle is now tested where it shows,
and "off its picture" means no part of it can be reached.

Plants: 12. C5 (the Done-side sweep removed) was first planted as a no-op; planted properly, it is caught. C12 (no
centring before the outward drag) is not caught: the test desk always has room. The resulting zero-drag problem is
caught (C7).

## Region pictures hold every corner (the coordinator, 2026-12-14)

The root cause of the 4 real problems: the cut fix's region crop (the named desk's rule) clamped at the page's edge.
A stored corner past the page's edge then lay outside its picture, and its handle was out of reach. Tests first in
22e0b89 (tests/test_desk_region_margin.py, xfail).

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 | A region picture did not hold every stored corner | `region_crop` (desk.py) starts from the named desk's crop: a line's height above and below, a tenth of its width at each side. It then widens so every corner lies at least `need` inside, `need` = max(a handle's radius as shown on the narrowest card, `REGION_MIN_CSS` = 270 CSS px (a 320-px phone), 2 % of the box). It repeats until stable, since the margin grows with the picture. Past the page's edge it pastes onto a neutral pad (`REGION_PAD`, grey 128) instead of clamping. The frame's left/top may be negative there. Page pixel (x, y) lies at ((x - left) * scale, (y - top) * scale), with and without a pad or a downsizing to SCREEN. `cut_region` uses it; a frozen line uses its old-test box; a frozen crop with no box has no region, as before. The named desk's own pictures keep their rule | no widening; no pad; the page pasted at the corner; a margin that ignores the display; the frame from the clamped crop: `test_known_bad_a_cut_past_the_page_edge_is_held_with_a_margin` (past the bottom and past the left edge), `test_the_region_maps_page_pixels_exactly_at_both_ends` (marks at both ends of the box, page widths 600 and 4,000 so the region is downsized, with and without a pad), `test_every_built_cut_fix_holds_its_corners` |
| 2 | The strict rule back | A handle's centre must lie on its picture (±1 px), else "off its picture" | the lenient rule (where it shows) back: `test_known_bad_a_handle_a_few_pixels_off_its_picture` (a corner 4 picture pixels past the bottom) |

- `tests/test_full_desk_page.py::_offset_card` now also takes a region with left/top below 0. With the margin, the
  sample's regions reach past their small test pages; the offset test still has an offset.
- Open choice: a drag can now move a corner into the pad, past the page. The page holds corners on the region
  picture, not on the page. Such corners were already stored past the page, which is why this happened.

Mac render of the real desk copy (built by 0.2.82, old regions): 26 problems on 11 cut fix cards, 198.8 s (cards
44.6 s, walk 77.7 s, pictures 74.0 s), 1,922 saves, none over 5 s, 1 outward drag. The problems are 21 "off its
picture", 4 "covered by section.card" and 1 "covered by figure.cutbox": handle centres on or just past the old
picture's edge, outside the clipped drag layer. They are the 26 near-edge handles plus the 4 far ones (two of those
cards are the earlier 2).

The real pages are server-only, so a local rebuild is not possible. Worst-case check on the copy: each region cut
fix's page is taken to end exactly at its old picture, and `region_crop` is run on the stored corners. Of 252 region
cut fixes, 133 old regions have a corner short of the new margin; rebuilt, 0 do. 142 regions get a pad in that worst
case. On the real pages, a pad appears only at a real page edge.

What the server rebuild must show: `desk render` with no "off its picture" and no handle "covered" problems. Region
pictures will be taller on wide lines, because the handle's margin on the narrowest phone grows with the picture's
width.

## Drags stay on the page (the coordinator's review of 936d703, 2026-12-14)

MED: desk.js `inside()` held a corner on the region picture, which now reaches past the page (the grey pad). The owner
could therefore save a corner off the page:
- The caption "the red box is exactly what the model reads" was false in the pad, where the model sees repeated
  edge pixels.
- For a line with no geometry, `pictures.make` → `check_box` raised "outside the page", and the whole catalogue build
  stopped.

Tests first in 2f3c312 (tests/test_desk_page_bounds.py, xfail).

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 | A drag or step could leave the page | The cut fix card carries `page_size` (the page picture's own size, read in `cut_region`). `inside()` holds a corner on the picture and on the page [0, W] × [0, H], widened only as far as the card's stored corners already lie; the step buttons use the same `inside()`. Render's expectation (`held_on_page`) mirrors it. A build without `page_size` keeps the picture hold alone | page clamp dropped; no page size on the card: `test_known_bad_a_drag_into_the_pad_is_held_on_the_page` (a drag up and left into the pad saves the page's edge), `test_known_bad_step_buttons_stay_on_the_page` ("Top: Taller" and "Start: Longer" pressed 400 times). Render's outward-drag expectation without the page: `test_the_drag_goes_inwards_and_expects_the_pages_own_hold`, `test_render_acts_by_pointer_on_a_sample_and_checks_every_save` |
| 2 | The pad looked like page | The part of the picture outside the page is shaded: an SVG path `.offpage`, black at 0.35, pointer-events none, under the box. The caption adds "The shaded part is outside the page; a corner stays on the page." | no shading: `test_the_card_names_its_page_and_shades_the_pad` |
| 3 | An off-page owner corner stopped the whole catalogue build | `texts.apply_cut_fixes(line, page_size, conflicts)`: a fix in page pixels with a corner further off the page than the corners of the cut it was saved on (1 px tolerance) is not applied (`OFF_PAGE`). It is named in the build's conflicts ("owner cut fix off the page, not applied", line, ledger n), and the line keeps its cut. The old desk's units keep their own rule (`PAST_THE_PAGE`) | no check; the stored corners ignored: `test_known_bad_an_off_page_owner_corner_is_named_not_a_stop` (80 px past is named; as far as the stored corners is applied) |

- Plants: 7. P6 (render's inward drag expecting only the picture hold) is not caught: an inward drag never reaches
  the pad. The page hold is checked through the outward drag (P7, caught).
- `test_known_bad_a_page_that_lets_a_corner_off_its_picture` now plants a page whose `inside()` holds nothing.
- The real desk copy was built before `page_size`, so its page keeps the picture hold. The server rebuild gives
  every cut fix card its page size.
- `tests/test_cuts_views.py::test_missing_fix_picture_fails` used an off-page box ([700, 10, 800, 60]) as its
  example of a picture the step cannot make. That box is now named, not a stop, so the test uses a box with no width
  on the page, which still stops the build loudly. The off-page case is the new
  `test_an_off_page_fix_is_named_not_a_stop`: the whole sample catalogue builds, the conflict names the line, and the
  line keeps its layout cut.
- The first commit attempt failed in the hook: `off_page` read the outline of a cut that has none (a frozen line's
  cut). It now treats such a cut as having no stored corners.
