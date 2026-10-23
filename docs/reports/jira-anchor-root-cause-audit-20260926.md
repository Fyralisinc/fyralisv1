# Jira anchor persistence: source rendering versus raw occurrence checks

2026-09-26. Read-only investigation of original failures and current candidate.
Full live run remains stopped at seven batches/132 records. Clean prefix reconstruction
now has seven canonical zero-call replays and exact semantic/support/owner parity
(183 State versions/39 Goal versions); this does not qualify the candidate or batch eight.

## Two failures, two guards

- v133 batch one: STR-4219 quote was one URL with occurrence 1. Jira rendered that
  URL twice as target and label. Quote uniqueness rejected it before occurrence
  selection. v134 allowed repeated quote regions when an explicit occurrence exists.
- v134 batch eight: STR-1449 quote covered one entire Jira smart link, occurrence
  null. The quote itself existed once, but contained the issue key twice. A second
  guard required exactly one raw whole-token mention inside the quote. v134's first
  fix left that guard unchanged.

The second locator violates the old literal prompt rule (supply occurrence when
quote contains multiple mentions), but its intended link/issue is unambiguous.
This is a restrictive representation contract rather than evidence of wrong identity
or unsupported State. We addressed the first symptom, not both checks over logical
source rendering. Existing first regression explicitly asserted that URL-only quote
without occurrence should reject, preserving the underlying assumption.

## Candidate is also incomplete

Executed matrix against frozen v134 and local v135:

| Locator | v134 | v135 candidate |
|---|---|---|
| Whole identical target/label smart-link quote, no occurrence | reject | accept |
| URL-only quote from that same link, no occurrence | reject | reject |
| URL quote with explicit occurrence | accept | accept |
| Two distinct links, no occurrence | reject | reject |
| Two ordinary mentions, no occurrence | reject | reject |

v135 coalesces mentions after quote uniqueness. Thus it fixes the whole-link
representation but cannot fix two raw quote matches inside one logical link.
Do not characterize current candidate as a complete solution. This conclusion
supersedes any impression that 55 passing checks establish broad anchor correctness.

Source census: all26,351 records scanned.306 records contain361 identical target/label
smart links;122 records contain136 Jira examples. These are potential repeated
renderings, not a count of rejected model proposals. This is not a rare one-ticket
edge case. No other link syntax was counted in that census.

## Repair is a separate amplification

Batch one repair duplicated initial plus current context and reached303,655 chars.
v134 replaced the request context and removed that copy. Batch eight refreshed
context plus rejected submission/schema reached311,931. Its feedback also repeated
6,955 characters of pending identity decisions already present in rejected submission.
Removing that redundancy alone leaves304,976, still over300,000. Other legitimate
context/output growth may contribute; no additional duplicate has yet been proved.
Do not claim all repair envelopes fit or increase the budget to hide the problem.
Both failed model calls finished; neither oversized repair reached the provider.
The native rejection receipt is in call-002-review.jsonl, the next attempt slot;
it is preserved despite no second paid call.

## Core remedy and proof boundary

Interpret exact quote regions and whole-token mentions together using the smallest
source-rendering equivalence proven by actual input: copies of the same target/label
within one link. Coalesce that equivalence before both uniqueness checks. Keep
original source offsets/digest, explicit occurrence compatibility, scoped support,
and rejection of absent text, substrings and truly distinct links/mentions. Do not
infer entity equivalence from similar names or collapse repeated prose generally.
Test equivalent locator forms across supported rendering syntax, with distinct-target
negative cases, rather than only the failing ticket spelling. Update prompt guidance
and superseded test expectations to agree. Preserve full diagnostic feedback while
excluding the redundant pending decisions from model repair input. Measure genuine
negative repair envelopes under the actual refreshed context; a guard failure is
still a safe stop where no further removable duplication is evidenced.

Before resuming: version the final compatible runtime; prove unchanged batch-eight
canonical publication and zero-call replay from the clean matched prefix; review
original sources and identity/State/Goals; carry all eight original paid calls and
frozen batch membership. Original v133/v134 failures and diagnostic databases remain.

## 2026-09-26 — Both Jira checks corrected; repair duplication measured and removed

Local v135/v15 now applies the same identical-target/label single-link equivalence
to both quote uniqueness and whole-token mention uniqueness. URL-only and whole-link
locators work; explicit raw occurrence remains compatible, distinct links/prose and
absent/substrings reject. Updated identity guidance and superseded URL-only negative
expectation. No frozen bytes changed.

Unchanged batch-eight terminal canonically publishes and zero-call replays on
diagnostic11 from the seven-batch matched prefix. Earlier diagnostic09/10 omitted
a Goal lookup event and remain preserved as harness failures. Corrected harness
reissues the exact saved company Goal lookup (owner handle and limit32).

Genuine absent-quote negative diagnostic12 produced305,155chars after removing
pending decision duplication. Refreshed Goal lookup result repeats full current
Goal cards already in catalog: compact repair-only identical cards to catalog
references, retain versions/history/completeness/cursor and differing cards. Actual
negative diagnostic13 still rejects and yields292,960chars under300,000, with zero
paid calls.26identical cards compacted. Full catalog unchanged. Scoped Ruff/mypy
passed before final compaction fixture; final56-test run and checks currently
pending completion. Live continuation remains held per user until full proof.

## 2026-09-26 — Jira/repair core gate closed; full v135 continuation resumes

Final56focused checks pass; scoped Ruff/mypy and contract snapshot pass. Both
URL-only and whole-link locator forms work through both guards; true ambiguity
and absent quotes remain rejected. Unchanged batch-eight terminal canonically
publishes23State/oneGoal and exactzero-call replay; actual genuine-negative repair
is292,960under300,000 with catalog/history/versions/pagination retained. Source
review preserves conditional Cumberland terms, company counterparty context,
forced-inclusion tracking and STR-4220 dependencies. User's pre-continuation fix
condition satisfied for observed failures; no universal claim about future packets.

Frozen full-run-20260926-v135/databasefyralis_alpen_full_20260926_v135 preserves
all26,351records/1,313batches, recovered150published records/206Stateversions/40Goal
versions, and all8originalpaidcalls:3,627,385input (2,973,440cached),92,379output,
27,080reasoningoutput. Recoveryusedzeropaidcalls. Prefix publication times are new;
original immutable receipts and failures remain historical. Preflight SHA256
9d7d38d20c2bfd3c1893259c3c11ee7ab10d0bd0677361a83187022812f6f382.

Removed duplicate pending identity decisions and repeated identical Goal bodies from
native model-visible repairs now. Preserve full raw diagnostics, legacy paths and
historical contract readers. Six source files modified; no schema,migration,budget,
model downgrade,flag or new semantic subsystem. Current runtime consumer scan finds
oldv134 only in explicit historical preflight reader. Fullmembership, later source
quality and downstream Search/answer usefulness remain open; nextcheckpointbatch10.
