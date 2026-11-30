# Sample folder `desk_export`

Three desk exports written by hand for the new project (no text, key or id from the real desk). An export is one JSON
file: `{"exported_at": <UTC>, "collections": {<collection>: [{"key", "at", "fields"}, ...]}}`. A collection is a kind of
save (answers, cuts, tags, flags, notes, messages, taps); `<kind>_log` holds the saves the desk overwrote. A key is
`<card>/<rest>`: the card the save was made on, then what it is about (`doc/page/line` for line cards, `doc` for
document cards, an id for the message box). Answers carry the cut they were typed on (`cut`).

- `export_1.json`: 9 saves, one of every kind.
- `export_2.json`, a day later: the same saves, except that line l01's answer was overwritten (the first save is now in
  `answers_log`), line l04 got two saves (one in the log, one current) and one new script-card tap. Synced after
  export_1 it adds 4 records (13 in all); synced again it adds none.
- `export_3.json`, a day later: adds a re-check of l02 on the same cut, two saves of l05 on two different cuts and one
  test-line answer (4 more, 17 in all).
