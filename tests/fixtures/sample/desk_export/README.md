# Sample folder `desk_export`

Two desk exports written by hand for the new project (no text, key or id from the real desk). An export is one JSON file:
`{"exported_at": <UTC>, "collections": {<collection>: [{"key", "at", "fields"}, ...]}}`. A collection is a kind of save
(answers, cuts, tags, flags, notes, messages, taps); `<kind>_log` holds the saves the desk overwrote.

- `export_1.json`: 9 saves, one of every kind.
- `export_2.json`, a day later: the same saves, except that line l01's answer was overwritten (the first save is now in
  `answers_log`), line l04 got two saves (one in the log, one current) and one new tap. Synced after export_1 it adds 4
  records (13 in all); synced again it adds none.
