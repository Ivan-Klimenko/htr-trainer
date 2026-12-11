# Three fixes from the test audit: uneven sample data, the owner's words checked first, a faster acceptance

## Why
The owner asked on 2026-12-11 for an audit of the tests ("please make an audit if all 1330 tests are needed, and how the
dream acceptance process may looks?"). The audit (a fresh clone of 0.2.71) found:
- almost every test needed;
- 6 of 17 planted one-line faults slipping through the whole suite, five because the sample data is too even and one
  because nothing checks that the owner's words file exists before double-line tags are replaced;
- a server acceptance of 15 to 20 minutes, run on one process with temporary files on the network disk.

To the three fixes proposed, the owner said: "yes, start with those three fixes"
(records/owner_words/2026-12-11-test-audit-three-fixes.txt).

## What changes
1. **Uneven sample data and named limits.** New tests on small uneven data:
   - lines scored on the owner's cuts beside lines from fixed pictures;
   - 2 of 5 old-test headline lines frozen;
   - a saved key with an empty part;
   - seeds that differ on both sides of an interval.

   Every named limit gets a test exactly at the limit and one step past it: the handwriting bars (kept 90 %, admitted
   10 %), the backup's 7 days, the agreement threshold 0.8, the doubles' inside share and overlap. Each fault the audit
   planted that slipped through (M01, M04, M09, M10, M12) must now fail a test.
2. **The owner's words are checked first, by one check.**
   - One function (`owner_sources.require_words`) refuses a missing name, a name that is not plain, a missing file,
     and an empty or white-space file.
   - Every command that takes the owner's words calls it before it reads or writes anything else: once in the command
     line for every `--owner-words`, and again in each library function (the doubles' replace among them, fault M06).
   - A table test runs every such command with missing and with empty words and checks that nothing in the records
     changed.
3. **Acceptance from the package, in parallel, with its summary.**
   - `ghtr release accept-job` writes the CPU acceptance job:
     - the suite in parallel, with workers set by a setting (default 8, at most 16);
     - one thread per worker;
     - temporary files on the machine's local disk (default /tmp), not the project's network disk;
     - the suite's wall time recorded.
   - `ghtr release summary` reads the suite's junit record and counts each outcome apart. Tests held as expected
     failures are never counted as passed (the summary held since 0.2.24). It also states the wall time and the
     rehearsal's lines, and says ACCEPTED or NOT ACCEPTED.
   - The hook test checks the hooks' content always. The "hook active in this copy" part is skipped, with a reason, in
     a copy without it (every fresh clone was red). `release build` refuses a checkout whose hook is not active.
   - Every name in a spec's `**Test:**` list must be a test that exists. The 12 stale names are corrected.

## Questions for the owner (each with the default used until you say otherwise)
- Q1 Temporary files of the acceptance in /tmp on the server (local disk, per job folder) rather than in the project's
  `work/` (default /tmp; the browser already uses /tmp since release 10).
- Q2 8 parallel workers in the acceptance (default), within the server's 16-core budget, one thread each.
