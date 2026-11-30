## ADDED Requirements

### Requirement: One language function
One function SHALL decide what script a text is in (Georgian, Cyrillic, Latin, mixed, none), used by the scorer, the label builder, the training-set check and the test builder alike; its edge cases SHALL be a table of planted examples: Roman numerals and "N" / "No" / "№" before a number count as Georgian-document content; digits alone are "none".
Source: register `roman_numerals_georgian`; lessons R21 (the same threshold lived in two programs with different exceptions). Mark: **FIXED** (old: two taggers, and Roman numerals counted as Latin). Test: `test_language_table`.

#### Scenario: Known-bad: a Georgian date line with "VIII"
- **WHEN** it is tagged
- **THEN** it is Georgian, not mixed

### Requirement: Document tags are kept, never deleted
A document's script (Georgian, Cyrillic, Latin, other letters), style (modern, old-style) and kind (handwritten, typed, printed) SHALL be catalogue tags with their source; rows of a non-Georgian, typed or printed document SHALL leave Georgian training sets and Georgian test headlines but SHALL never be deleted.
Source: register `keep_non_georgian_data` (owner 2026-11-27 "we should keep all the data anyway"), `german_russian_documents_out` (owner 2026-11-30 "German document should be excluded, and I think that Russian too."), `typed_pages_handwritten_back`. Mark: **RIGHT**. Test: `test_tagged_documents_leave_georgian_sets`.

#### Scenario: Known-bad: documents 12345 (German) and 67890 (Russian)
- **WHEN** a Georgian training set is built
- **THEN** none of their rows is in it, and the plan lists them under "out by document tag"

#### Scenario: Handwritten lines on a typed page
- **WHEN** a training set is built
- **THEN** they are in it; truly typed lines are out

### Requirement: Script is checked on the picture side too
A check SHALL compare a training line's text language with its document's script tag, and SHALL refuse a Georgian-looking label on a document tagged as another script.
Source: lessons R27 (two Cyrillic-looking pictures with Georgian labels). Mark: **FIXED** (old: written as a requirement, never built). Test: `test_label_against_document_script`.

#### Scenario: Known-bad: a Georgian machine label on a document tagged Cyrillic
- **WHEN** the training-set check runs
- **THEN** it fails and names the rows

### Requirement: Who sets a document tag
A document tag SHALL change only through a decision record; a machine check MAY propose a tag.
Source: owner decisions on 2026-11-27 and 2026-11-30 were all made by the owner. Mark: **UNDECIDED Q3** (recommended: machine proposes, the owner's tap decides). Test: `test_tag_needs_decision`.

#### Scenario: A machine check finds a Latin-script document
- **WHEN** the catalogue is built
- **THEN** a proposal appears for the owner; the document's rows stay where they are
