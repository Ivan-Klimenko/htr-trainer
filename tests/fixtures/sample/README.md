# The rehearsal sample

A small, made-up copy of everything the chain reads, used by `ghtr rehearse` level 1 and by the tests (which copy it into a
temporary data root first). Nothing here comes from an archive (spec rehearsal: "Sample data is synthetic or hand-written").

- `desk_export/`: two hand-written desk exports (see its README). The ledger itself is never sample data: `ghtr ledger
  sync` makes it under the output root.
- `lines/`: line pictures drawn by the package's own renderer, each with its render record; they wait for the font.
