# Review record

## The second reading of 3ff7101..fb5a79c (relayed by the coordinator, 2026-12-12)
No blocker. Five findings, fixed in one commit ("Release 36, the second reader's findings (2): ..."). Each fault was
planted back, its tests run, and the source restored (fresh mtimes); every plant was caught. The ?? tests also ran 5
times with Chrome throttled ×6, `-n 4`: all passed.

| # | Finding | Fix | Planted fault caught by |
|---|---|---|---|
| 1 (medium) | The "??" answer applied to the text at the tap, not the text asked about | The text is kept at Save (`ctx.asked`); a choice made after the text changed saves nothing and the next Save asks again; the field's input event drops the question; the save applies the choice to the asked text | the check removed, the input-event drop removed: `test_an_edit_while_asked_drops_the_question_and_asks_again` |
| 2 (low) | The ⁇ button on a phone | `preventDefault` on its pointerdown (the field keeps focus and selection), an input event after inserting, the end of a field never focused | each of the three removed: `test_the_doubt_button_by_touch_keeps_the_field_and_types_as_typing` (CDP touch, no Playwright action on the page) |
| 3 (low) | NFC | The page saves a reading in NFC; the catalogue normalises an owner text that is not NFC to NFC and the text entry says so (`normalised`); compatibility characters and U+10FC stay | page: `test_the_reading_is_saved_in_nfc`; catalogue: `test_the_catalogue_reads_owner_text_in_nfc_and_says_so` |
| 4 (low) | The "??" button's words | "?? = letters I can't read (each run saved as one ⁇)" | the old words: `test_double_question_marks_ask_and_either_choice_is_saved` |
| 5 (low) | A member's result.json that is not a dict raised AttributeError | isinstance checks; a card only when it is non-empty text; else "average of N models" | the checks removed: `test_a_member_result_that_is_not_a_record_names_no_card` |
