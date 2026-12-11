# Release 36: the second reader's findings (2026-12-12)

A fresh-clone review of 43d5a81..f9d8f85 (relayed by the coordinator) found eight faults, fixed in one commit
("Release 36, the second reader's findings: ..."). Each fault was planted back in the source, the full-page tests run,
and the source restored (fresh mtimes); every plant was caught.

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 (high) | The region's shrink scale was untested: every sample region had scale 1.0 and left 0, and render used the page's own formula | A fixture shows regions at a 320 px screen limit (scale ≈ 0.5) and cut further in at the left and top (non-zero offset); the drag and the drawing are checked there by the tests and by render | `k: perCss()` (scale dropped): `test_a_shrunk_offset_region_drags_in_page_pixels`, `test_known_bad_render_catches_a_dropped_scale_offset_or_a_border[scale]`; the offset dropped from the drawing: the same two (`[offset]`) and every render on the sample |
| 2 (medium) | The expected corners came from the build's own value | Tests take the corners from the catalogue's current outline (`cuts.corners`), assert the card equals them, and check handle 0's screen centre = picture content + (corner − frame)·scale / picture px per CSS px within 1 px; render checks the same for every box; the build's corners are `cuts.corners` of the outline | a toPicture without the scale: the shrunk tests; build corners shifted by 3 px: `test_a_mouse_drag_saves_the_dragged_corners`, `test_a_touch_drag_saves_the_dragged_corners`, the shrunk test, `test_an_unmoved_save_cut_marks_the_cut_checked` |
| 3 (medium) | A failed save on a done card stayed under Done with its old "saved:" words; a choice was pressed before its save | On failure the card goes back to open and `.saved-now` says NOT SAVED; a pick (and "Neither is right") presses only after the store kept it | `moveToDone(node)` in the catch, and pressing before the save: `test_a_failed_save_goes_back_to_open_and_says_not_saved` |
| 4 (medium) | `img{border:1px}` was in the measured width and under the drag layer | `.stage img.region{border:0}` (an inset outline draws the edge); tests and render check that the drag layer lies on the picture's content box within 0.5 px | the border back: the mouse-drag and shrunk tests, `[border]`, and every render on the sample |
| 5 (low) | render did not report its counts, could act on nothing unnoticed, tapped only the first candidate, and read the routing rules per save | `desk render` prints boxes dragged and variants tapped; boxes or variants with nothing done is a problem; the first variant card gets every candidate and "Neither is right"; rules read once | first candidate only, no minimum counts, rules per save: `test_render_reports_its_counts_and_taps_every_choice_once` |
| 6 (low) | "Save cut" with the box unmoved left the card as a cut check | No new route: the cuts route already records the fix, and the catalogue applies it as no change; the build reads a cut fix on the current cut whose corners are that cut as the owner's check (`owner_cut` → "checked"), so the card is done ("you checked this cut") | the check ignored: `test_an_unmoved_save_cut_marks_the_cut_checked` |
| 7 (low) | screenshots wrote straight into --out, and --out could be inside the desk's folder (published files) | Written into a hidden sibling and renamed at the end (its own half-made folder removed on a failure, as desk build does); --out inside the desk folder is refused | written in place, and inside allowed: `test_screenshots_never_inside_the_desk_and_nothing_left_on_a_crash` |
| 8 (low) | The step buttons and edge handles assumed the corners were stored top-left first | The page orders the corners on the picture (clockwise from the smallest x + y, as cuts.clockwise) before the sides, edge handles and steps act; saves keep the card's order | no ordering: `test_steps_move_the_right_sides_of_a_reordered_outline` (an outline stored bottom-right first) |

## Release 0.2.75 not accepted: a touch tap that never became a click

On the server (Linux headless Chromium, 4 workers, two trainings on the CPU) `test_a_touch_drag_saves_the_dragged_corners`
waited 30 s for a save that never came, after a touch drag and `page.tap` on Save cut. Alone it passed.

**Can the page lose a tap after a touch drag? No.** The four candidates, against the page's code:

| Candidate | Why it cannot lose the tap |
|---|---|
| the drag's pointerup handler still running | it is one synchronous line (`start = null`); input events run in order on the page's one thread |
| preventDefault swallowing the click | only the handle's own pointerdown calls it, which by the Pointer Events spec stops compatibility mouse events, not click, and it belongs to the drag's touch, not to the tap on Save |
| a drag flag never cleared | the flag is per handle and Save never reads it; Save has only a click handler |
| Save re-rendered or moved under the finger | the drag changes only the SVG layer's attributes (absolutely placed over a picture of fixed size); the card moves only after the save |

Checked on the Mac: a tap straight after the CDP touchEnd, Chrome throttled ×6, ×20 and with 10 CPU burners, 4–8
workers: 140 of 140 saved; a finger held 0–6 s on Save still clicked. The fault did not reproduce here.

**Cause (inferred, not reproduced: no Linux browser here, and the server is not touched).** A synthetic tap becomes a
click only if Chrome's gesture detector sees touchend before its long-press timer (500 ms on Linux; the Mac's
headless Chrome has none: a 6 s hold still clicked). Playwright installs non-passive `touchstart` / `touchend`
listeners on the window for its hit-target check, so every touch waits for the page's main thread; on a loaded machine
the wait passes 500 ms, the tap becomes a long press and no click is sent. On a real phone the page has no touch
listeners on Save, so a slow page cannot turn a quick tap into a long press there.

**Fix (tests only; the page is unchanged).** Every drag in the tests ends by waiting on the page's real state: the
drawn handle's centre is where the pointer let go (1 px), so a lost drag fails as such. The touch test presses Save
with a click, which runs the same click handler a finger's tap does; the finger's part of the test is the drag. No
test sleeps or waits on time. Repeat run: the 29 full-page tests (mouse drag, touch drag, variant taps among them),
Chrome throttled ×6 on every page, `-n 4`, 20 times: 580 of 580 passed.
