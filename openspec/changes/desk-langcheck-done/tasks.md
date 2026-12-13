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
