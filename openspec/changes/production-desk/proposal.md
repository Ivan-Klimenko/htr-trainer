# The production desk: one command chain, one permanent page, one loop

## Why
The owner, 2026-12-11: "Our htr desk is for the data - adjusting labels and boxes, generating the hints, checking the
data or picking the right variant. It is the main page for working with data for me and I want that It will be the
permanent part of our production project, we remade the project to get rid of temporary scripts, what should we do to
have production version of htr desk for me?" and, to the plan below, "go, keep the old desk link. We should remember
that the htr desk is not the replacement of the experiment cards" (records/owner_words/2026-12-11-production-desk.txt).

Today the package can build, check and render a desk (desk.build, make_hints, render, verify, publish_files; the desk
requirements of the baseline), but only the desk for named lines has commands. The owner's live desk
(https://claude.ai/artifact/3czp8Uh3P4WTBvkPE7hYas) was last published on 2026-11-29 from the old project's scripts; the
one desk the new package built ("First desk", 2026-12-02) was published once and never again. Hints, publishing and
reading the answers back are done by hand, case by case.

## What changes (a rule change: what the owner sees and how their saves come back)
1. **Commands for the whole desk:** `ghtr desk hints` (the current best averaged model reads every line a reading card
   shows, on its current picture: a queue job), `ghtr desk build` (the desk from the catalogue, the tests, the ledger and
   the latest hints, with every desk check, and the difference to the previous desk per section), `ghtr desk render`
   (every card through the page's own code in a headless browser) and `ghtr desk verify EXPORT` (the live desk equals
   the build, field by field). The commands wrap the functions the baseline already tests; a step that fails writes
   nothing.
2. **One permanent page.** The desk is published only to the owner's existing desk page (its slug recorded in
   `records/desk_page.toml`), never to a new page, and only the files `ghtr desk build` wrote, after `ghtr desk render`
   passed. Publishing is a tool step of the agent (a server cannot publish); the build records the hash of every file it
   wrote, and `ghtr desk verify` on the next export proves the live page is those files.
3. **The loop, at every check-in:** export the desk's saves → `ghtr ledger sync` → when there are new saves, a new best
   averaged model, or new pages: catalogue → hints (if the model or a picture changed) → build → render → publish →
   verify. Each run is recorded (desk version, inputs, counts, what changed) in `records/desk_versions/`.
4. **The desk and the experiment cards stay apart.** The desk shows data cards only (reading, re-check, test reading,
   cut fix, document tag, script tag, pick the variant); an experiment card's page is made by `ghtr card page` and
   published as its own private page, as now. The desk build refuses a card kind that is not a data card.
5. **The old desk's answers stay.** The old records' import brought the old desk's saves into the ledger; the first
   production desk is published over the same page, so the owner's link stays. The old page's database is read
   once more before the switch, and its last saves go through `ledger sync` first.

## Questions for the owner (each with the default used until you say otherwise)
- Q1 **Hints model:** the current best averaged model (today soup-P-10, 95.05) (default), refreshed when a better one is
  recorded.
- Q2 **Card kinds on the first production desk:** reading, re-check, test reading, cut fix, document tag, script tag,
  pick the variant (default). Old-desk extras not yet in the package (line tags for joined pairs / old letters, the
  letter atlas link, decision cards): tell me which you still use; each becomes its own small change.
- Q3 **When the desk is republished:** at a check-in only when something changed (default), never more than once an
  hour, so a page you are working on does not reload under you.
