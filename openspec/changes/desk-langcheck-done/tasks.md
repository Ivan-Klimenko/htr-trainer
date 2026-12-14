# Tasks: desk-langcheck-done (release 39)

- [x] Proposal (owner's "yes", 2026-12-13; records/owner_words/2026-12-13-desk-langcheck-done.txt on the server).
- [x] Delta requirements.
- [x] Tests first, each rule with a planted fault: asset registration and its refusals, the pickle conversion and its
      restricted reader, the language check (flags, hidden words through the channel, real-shaped lines), notes and the
      build's refusal of another hints set's check, the block on the card and "Use proposed", started_from (and an old
      save without it through sync, ledger, export check and verify), the Waiting / Done switch, Done newest first
      with time, changes and Edit, Edit then save keeping both records, the search.
- [x] Code: ghtr/langcheck.py (assets, the plain model, the channel, the check), the commands (`desk asset register`,
      `desk asset lm-convert`, `desk langcheck`, `desk build --langcheck --notes`), the cards' block and saved times,
      the page's block, started_from, the switch, the Done side and the search; render's checks.
- [x] Full suite, guard; push (every rule's planted fault caught: 18 plants). The coordinator runs the independent review and the release.
- [ ] On the server (the coordinator): register the three assets, convert the model, run the check, build.

## Review of 1f1a7de (the second reader, 2026-12-13)
- [x] Tests first with planted faults (fb8da74); the fixes for findings 1–12; review.md
- [x] `ghtr desk asset channel-build`: the channel fitted from the owner's readings of training / validation lines

## Review of 0a77c6e (the second reader, 2026-12-14): render gate keeps every card clickable
- [x] Tests first (tests/test_desk_render_gate.py, xfail; 722904b): unclickable buttons outside the sample (hidden,
      pointer-events:none, covered; a walked read card), walk pointer steps per shape and button, shape keys (thin,
      near-edge, picture; language check, section; 0–3+ pictures, held), a batch stopping after 3 missed saves,
      per-save latency and saves over 5 s, the outward drag at the edge, document pictures on every card, a variant
      card with no pick button in the walk.
- [x] Code: the clickability check before every press in the page and by the pointer; walk plan by shape; shape keys;
      the miss cap and latency; the drag re-measured; document pictures by line and sheet; the requirement renamed.
- [x] Plants (21, all caught), suite, guard, push; the Mac render of the real desk copy (problems, seconds).

## Re-review of 9d4dcf1 (2026-12-14): render checks every control
- [x] Tests first (tests/test_desk_render_controls.py, xfail; a538311): every control of every card checked without pressing
      (overlay over a cut picture, step button, second pick, "Neither is right", "No text" on an in-page walked card,
      ⁇ at opacity 0.05, "Use proposed", "Old style"), a control gone, Edit hidden on the Done side; a save over 5 s
      a problem; no outward drag a problem.
- [x] Code, plants (12; one defensive uncaught), suite, guard, push; the Mac render of the real desk copy.
