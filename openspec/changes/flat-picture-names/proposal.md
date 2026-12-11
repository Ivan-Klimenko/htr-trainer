# Release 35: flat picture names, and a desk build that writes all or nothing

## Why
The first real `ghtr desk build` on the server (0.2.73: `--hints hints-P10-2026-12-11-gpu --name desk-2026-12-11`)
failed in desk.write: `FileNotFoundError: .../pictures/<page sha>_docR/screen_v1/l13.png`. Real catalogue line ids are
`<page sha>:<label>` for old-test lines placed without a box (oldtest._new_line), and labels hold "/"; the picture name
replaced only ":", so "/" made nested folders that write() never made. The sample's ids are all `<page sha>:<cut id>`,
so no test met the real shape. The failed build also left a half-written folder under the desk's name.

## What changes
1. **Flat, safe picture names** (`names.picture_path`): an id of the plain shape `<hex>:<letters, digits, '.', '-'>` up to
   120 characters keeps the name every earlier build gave it (`<hex>_<rest>.png`, so built training sets rebuild
   alike); any other id (one holding "/", or a long one) is named `id-` + 40 hex digits of its sha256. The two forms
   never meet, and each card and row records its picture's name. Used by the desk and by the training rows (machine and
   real), which had the same pattern.
2. **All or nothing**: the desk build writes into a hidden sibling folder and renames it into place only when every
   file is written; a failed build leaves nothing under the desk's name and the name stays free.
3. **Real-shaped ids in the tests**: the desk is built from the sample with every line id rekeyed to the real shape
   (`<page sha>:<label>`, one with a long suffix), and every builder that names files from ids is checked.

## Not changed
Test versions (testset.py) keep their names: their writer makes nested folders, so "/" never failed there, and a
registered version is never rewritten. No version bump, tag or publish.
