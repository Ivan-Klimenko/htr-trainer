# The rehearsal sample

A small, made-up copy of everything the chain reads, used by `ghtr rehearse` level 1 and by the tests (which copy it into a
temporary data root first). Nothing here comes from an archive (spec rehearsal: "Sample data is synthetic or hand-written").

- `desk_export/`: four hand-written desk exports (see its README). The ledger itself is never sample data:
  `ghtr ledger sync` makes it under the records root.
- `desk_stamp/`: the desk's stamps (newest save per collection).
- `pages/`: page pictures drawn by the renderer (ruled boxes, no letters), one page under two names; docV is the
  validation document.
- `layout/`: the cutter's line boxes per page, written by hand.
- `lines/`: line pictures drawn by the package's own renderer, each with its render record; they wait for the font.
