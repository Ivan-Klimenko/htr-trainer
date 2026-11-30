## ADDED Requirements

### Requirement: One language function
One function SHALL decide a text's script (Georgian, Cyrillic, Latin, mixed, none) for the scorer, the label builder, the training-set check and the test builder alike, with its edge cases as a table of planted examples.

- **Source:** register `roman_numerals_georgian`; lessons R21 (the same threshold lived in two programs with different exceptions).
- **Mark:** **FIXED** (old: two taggers, and Roman numerals counted as Latin).
- **Test:** `test_language_table`.

#### Scenario: The scope table
- **WHEN** a character is classified
- **THEN** one table in the script module says: in scope (the 33 modern Mkhedruli letters, digits, symbols, space; Mtavruli folded first) or a named out-of-scope group (Latin, Cyrillic, old Georgian, other); every code point of the Georgian blocks has its place; a line is Georgian at 90 % in-scope letters, else its main group's own set, kept

#### Scenario: Roman numerals and number signs
- **WHEN** a line has "VIII" or "N 5" / "№ 5"
- **THEN** it is Georgian-document content; digits alone are "none"

#### Scenario: The 90 % share (a named value; the owner is asked to confirm it)
- **WHEN** a text has 89 %, 90 % or 91 % Georgian letters
- **THEN** it is mixed, Georgian, Georgian: a Georgian line with one short foreign word stays Georgian, and its foreign letters are scored in their own bucket

#### Scenario: Only a well-formed numeral is a numeral
- **WHEN** a text holds "DIM LI MIX", "I am" or a lone "C"
- **THEN** they are Latin words; a Roman number counts only when well-formed (up to 3999) and, for a single letter, beside a number ("V 1892 წ.", "XIX ს." are Georgian)

#### Scenario: Known-bad: a Georgian date line with "VIII"
- **WHEN** it is tagged
- **THEN** it is Georgian, not mixed

### Requirement: Document tags are kept, never deleted
A document's script, style and kind SHALL be catalogue tags with their source; rows of a non-Georgian, typed or printed document SHALL leave Georgian training sets and test headlines and SHALL never be deleted.

- **Source:** register `keep_non_georgian_data` (owner 2026-11-27 "we should keep all the data anyway"), `german_russian_documents_out` [S15], `typed_pages_handwritten_back`.
- **Mark:** **RIGHT**.
- **Test:** `test_tagged_documents_leave_georgian_sets`.

#### Scenario: Known-bad: the German and the Russian documents the owner took out (2026-11-30)
- **WHEN** a Georgian training set is built
- **THEN** none of their rows is in it, and the plan lists them under "out by document tag"

#### Scenario: Handwritten lines on a typed page
- **WHEN** a training set is built
- **THEN** they are in it; truly typed lines are out

### Requirement: Script is checked on the picture side too
A check SHALL compare a training line's text language with its document's script tag, and SHALL refuse a Georgian-looking label on a document tagged as another script.

- **Source:** lessons R27 (two Cyrillic-looking pictures with Georgian labels).
- **Mark:** **FIXED** (old: written as a requirement, never built).
- **Test:** `test_label_against_document_script`.

#### Scenario: Known-bad: a Georgian machine label on a document tagged Cyrillic
- **WHEN** the training-set check runs
- **THEN** it fails and names the rows

### Requirement: Who sets a document tag
A document tag SHALL change only through a decision record; a machine check MAY propose a tag.

- **Source:** owner decisions on 2026-11-27 and 2026-11-30 were all made by the owner.
- **Mark:** **FIXED** (old: tags changed by hand after chat); a machine check or a card answer proposes, only the owner's tap decides, owner 2026-11-30, Q2.
- **Test:** `test_tag_needs_decision`.

#### Scenario: A machine check finds a Latin-script document
- **WHEN** the catalogue is built
- **THEN** a proposal appears for the owner; the document's rows stay where they are

### Requirement: Empty pictures are found
A check SHALL find pictures with no writing on them (blank or nearly blank crops) and keep them out of training and tests, listed with their lines.

- **Source:** the owner's handwriting cards of 2026-11-29 (six "no text" crops found by the owner).
- **Mark:** **FIXED** (old: none).
- **Test:** `test_empty_picture_check`.

#### Scenario: The other side of the evaluation
- **WHEN** the measure is evaluated for adoption
- **THEN** it finds all six of the owner's "no text" crops and calls at most 2 % of the crops the owner typed text on empty (this session's proposed value, 2026-11-30, listed for the owner in approval.md); an evaluation without that count, or above it, is refused

#### Scenario: Known-bad: the six crops the owner marked as having no text
- **WHEN** the check runs
- **THEN** all six are found

### Requirement: Handwriting versus print is checked, and adopted only with its bars
A handwriting-versus-print check SHALL be adopted only by the owner's decision record, and only if on the owner's random 90 lines it keeps ≥ 90 % of handwritten and mixed lines and admits ≤ 10 % of the others.

- **Source:** the owner's handwriting cards of 2026-11-29 [S]; bars fixed 2026-11-29; mixed kept, owner 2026-11-30 (DECISIONS.md).
- **Mark:** **FIXED** (old: a score filter alone dropped ~2,240 lines).
- **Test:** `test_handwriting_check_bars`.

#### Scenario: The old score filter alone
- **WHEN** it fires on a Georgian line
- **THEN** the line is not dropped for that alone

#### Scenario: A check that keeps 85 % of the handwritten lines
- **WHEN** it is evaluated on the random 90
- **THEN** it is not adopted

#### Scenario: What the evaluation shows
- **WHEN** a candidate is evaluated
- **THEN** it shows the kept and admitted rates with their 95 % Wilson intervals, mixed lines as their own row, the 30 chosen lines (picked where the old filter fired) beside and never pooled, the old filter's own rates as a baseline (not a bar), and in words when a bar is met by the point rate only, with the interval's lower end beyond it

#### Scenario: The lines have been seen
- **WHEN** a candidate is evaluated on these lines
- **THEN** the evaluation is logged with its candidate and threshold and shows how many evaluations were made on them so far; a changed threshold is a new candidate, the earlier result stays on record; without the records' rule for mixed lines no verdict is given

### Requirement: Lines that pass return as candidates
Lines the old filter dropped that pass the adopted handwriting check SHALL return as training candidates with machine labels, counted in the plan as their own group.

- **Source:** the same cards (2026-11-29).
- **Mark:** **FIXED**.
- **Test:** `test_returned_lines_counted`.

#### Scenario: 1,500 lines pass
- **WHEN** the plan is written
- **THEN** they are one counted group with their label source
