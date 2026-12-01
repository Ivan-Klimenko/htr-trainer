# Sample folder `desk_export`

Five desk exports written by hand for the new project (no text, key or id from the real desk). An export is one JSON
file: `{"exported_at": <UTC>, "collections": {<collection>: [{"key", "at", "fields"}, ...]}}`. A collection is a kind of
save (answers, cuts, tags, flags, notes, messages, taps); `<kind>_log` holds the saves the desk overwrote. A key is
`<card>/<rest>`: the card the save was made on, then what it is about (`doc/page/line` for line cards, `doc` for
document cards, an id for the message box). Answers carry the cut they were typed on (`cut`): the outline's fingerprint, "k" + the first 12 hex digits of the
sha256 of its four corners `[[x0,y0],[x1,y0],[x1,y1],[x0,y1]]` (whole pixels, compact JSON).

- `export_1.json`: 9 saves, one of every kind.
- `export_2.json`, a day later: the same saves, except that line l01's answer was overwritten (the first save is now in
  `answers_log`), line l04 got two saves (one in the log, one current) and one new script-card tap. Synced after
  export_1 it adds 4 records (13 in all); synced again it adds none.
- `export_3.json`, a day later: adds a re-check of l02 on its new cut (the cut fix of export_1 made it, two minutes
  after l02's first answer, so that answer also counts on c2), l05's answer on its layout cut, a cut fix of l05 three minutes
  later (outside the two-minute window), l05's answer on the new cut, and one test-line answer (5 more, 18 in all).
- `export_4.json`, a day later: the owner's texts of the two lines of docV, the validation document (2 more).
- `export_5.json`: only an owner cut fix of the test line docT/p1/l01, a minute after its answer (inside the two-minute
  window, so the answer stays current on the new cut): the test line is an owner cut, as in the real test. Synced only
  by the tests that read or score the test.
