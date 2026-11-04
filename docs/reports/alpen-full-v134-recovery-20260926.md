# Full Alpen: first-batch host repair and v134 continuation

2026-09-26. **19 records recovered; batches two/three running.** Full quality and
completion remain open. GPT-6 Sol/high is unchanged.

## Observed failure and cause

The first v133 model call completed in about 400 provider seconds: 378,303 input
tokens, 304,640 cached, 12,561 output and 4,008 reasoning output. Its complete
proposal was rejected before publication. The repair invocation never reached
the provider because its full envelope was 303,655 characters, exceeding 300,000.
Total failed batch wall time was 411.6 seconds. There was one paid call, no paid
repair call, and no publication in the failed v133 database.

Zero-call reconstruction found the exact rejection: the Jira smart link repeats
the STR-4219 URL. The proposal supplied its exact quote AND occurrence 1, but the
host required the quote to be unique even with that explicit disambiguation. This
was a mechanical host defect, not unsupported identity or a bad company claim.
The repair request then included initial context plus a second full current context,
the rejected proposal and repeated pending identity decisions, causing the overflow.

## Small corrective core

- `_wire_span` accepts repeated exact quote regions when an explicit whole-token
  occurrence selects a mention within them. Absent quotes, substrings, out-of-range
  occurrences and ambiguous quotes without an occurrence still reject.
- Native terminal repair refreshes the existing request JSON with current context
  once rather than appending a second copy. Original guidance, source cards, issued
  State/Goals/Evidence, rejected proposal and concrete feedback remain. An opt-in
  terminal-rejection receipt now survives a subsequent size guard.
- Version native prompt v134 and batch v14. v133 preflights remain readable but
  cannot silently execute under changed bytes. Ordinary/legacy repair remains
  unchanged. No schema, migration, new semantic validator or model downgrade.

54 focused native/prompt/real-controller checks passed, scoped Ruff and mypy on
four source files passed, and the public contract snapshot passed. A genuine
ambiguous-quote negative probe still rejects, but its full repair envelope is
234,261 characters. This proves the measured repair path fits; it is not a guarantee
that every future packet fits.

## Recovery and source review

The unchanged original live terminal canonically publishes under v134 and replays
with zero additional model calls. Exactly 19 routes, 30 State versions and five
Goal versions are present. It retains both Turnkey recipe/Earn pursuits and Alpen's
distribution pursuit; preserves uncertain Alpen inclusion, TEE concern versus
independent recovery options, privacy/partner requirements, numerical Pikachu
scope, tentative Morpho deployment, and source-limited auditor/blocker claims.
Article mechanisms are attributed; generic navigation/tracing instructions remain
Evidence. No confirmed false claim or wrong binding found in this bounded review.
The shared-cache capability became an author-owned inferred Goal; its ownership
and standing remain a classification watchpoint for later company context.

Diagnostic attempts are preserved: copying a terminal failed checkpoint cannot
rerun that failed outcome; the first clean harness used a Python list against a
strict tuple contract; another replay lost the second Search's default expanded
breadth and triggered duplicate-question feedback. Corrected reconstruction uses
the real issued lookup sequence, focused then default-expanded Search, and read
receipts. These were harness mistakes, not extra model calls or runtime repairs.

New database `fyralis_alpen_full_20260926_v134` clones the recovered current-runtime
checkpoint. Its linked preflight preserves EVERY original batch and record in the
same order: 26,351 records / 1,313 batches; next is batch two. Only frozen runtime
provenance and prompt version change. The original paid call is carried into the
new durable call ledger, preserving the 3,939 overall reservation ceiling.
The old failed database, runtime, preflight, proposals, logs and all diagnostic
databases remain intact. No original status reset or destructive repair.

The sequential driver now also stops on partial results and Goal rejection.
It is launched through batch three; source-first review then gates full continuation.
The existing heartbeat ID `audit-full-alpen-v133-run` was updated to the new v134
target and remains quiet during normal progress. Old v108/v114 remain paused.

Private bundles: `~/fyralis-company-trial-alpen/full-run-20260926-v133` (failure,
diagnostics and proofs) and `full-run-20260926-v134` (active continuation).
New preflight SHA-256:
`fba24bdc1b390c706861a9504a85bb2f42a2631cca73cc655da7f7565c54e342`.
See `batch-0001/source-review.json`, `recovery-proof.json`, `engineering-proof.json`,
`provenance.json`, `launch-early.json`, `progress.json` and per-batch receipts.

Lifecycle: four source files and focused tests changed; exact quote resolver and
repair rendering replaced, repeated repair context retired. Additive diagnostic
hook; historical preflight reader preserved explicitly. No new persistence/worker
architecture or deferred cleanup. Records updated: current, journey, decisions,
learnings, TODO, full-run plan and this report. Remaining full-data/answer/quality
gates are existing work, not proof supplied by this recovery.

## 2026-09-26 — Batch two accepted; diagnostic reader corrected

Two batches now publish exactly 41 records. Batch two accepted 23 State versions
and one company mainnet Goal in one paid call, with zero repairs; exact publication
and zero-call replay passed. Its 290-second wall receipt includes a subsequent
readback failure: the driver queried semantic_run_id directly on State versions.
That column belongs to formation effects. Preserved the failed driver/receipt and
created run_frozen_v2.py with the proper formation_effect_id join. No frozen
semantic-runtime, schema, migration, model or reasoning change. Batch three is
running under PID 2406, with a new launch/hash receipt and the same exclusive lock.

Mixed-batch source review remains open: compare uncited distribution/borrow-kit
meeting detail with existing State/Goals before judging coverage. Full continuation
requires that review, not publication counts alone. The heartbeat now follows the
versioned driver/log. Existing historical runs remain preserved.

## 2026-09-26 — Early Alpen gate passed; full sequential continuation

All first-three batches published exactly 62 records,85 State versions and15 Goal
versions with six Search rounds. Source-first review and zero-call replay support
bounded continuation, not exhaustive quality. Partner plans remain prospective;
company mainnet/testing/recovery intentions are retained. Pikachu later evidence
updates partial shutdown to zero nodes/pods while preserving data and the unresolved
GitOps restart risk. Distribution/borrow-kit meaning overlaps previously retained
State; ecosystem detail, retrospective knowledge-sharing intent and Goal ownership
remain coverage watchpoints. No severe false binding or unsupported outcome found
in this early review. Downstream answer usefulness remains open.

Preserved per-batch source-review receipts and early-core-gate.json. Three actual
paid calls including the original v133 call report907,127 input tokens (692,992
cached),34,766 output and10,029 reasoning output. Batch wall times411.6/289.9/492.0s
include original failure/readback overhead, not only provider time. Frozen semantic
runtime unchanged; versioned driver v2 launched through batch1313 under PID16383,
log worker-full-v2.log. No concurrent writer. Heartbeat remains every150seconds;
next meaningful source checkpoint around batch10,then50. Full membership, later
semantic quality and downstream usefulness still required before qualification.

## 2026-09-26 — Full run stops at batch eight for anchor/repair audit

Seven batches published132records. Batch eight model completed, but S17 quoted a
Jira smart link with STR-1449 repeated in target and label and no occurrence. Host
rejected it as multiple whole-token mentions; repair envelope311,931 exceeds300,000.
No paid repair call. Worker exited; failure artifacts retained. Classification is
pending: one logical hyperlink may expose restrictive raw-text anchoring, while
repair context growth needs measured diagnosis. Preserve frozen v134 and replay
captured issuance/terminal before any new versioned compatible continuation.

## 2026-09-26 — Batch-eight corrective candidate under proof

Implemented candidate v135/v15: one Jira smart link with identical target/label
may identify one implicit mention; distinct links/text remain ambiguous, explicit
occurrence unchanged. Native repair feedback omits pending_decisions already
contained in rejected_submission, retaining full diagnostic packet.55 focused
checks and scoped Ruff pass. No frozen runtime modified or worker resumed.
Captured replay on a diagnostic clone hit AssimilationEventConflict because the
existing failed batch is fenced to its original configuration. This is a recovery
harness boundary, not proof of candidate canonical admission; prefix-compatible
checkpoint construction and exact unchanged proposal proof remain pending.

## 2026-09-26 — Clean compatible-prefix proof in progress

Preserved failed v134 and its configuration fence. Started a new source-only
diagnostic database fyralis_alpen_v135_clean_prefix_20260926_01 with canonical
author keys. Rebuild script replays original first-seven terminals under frozen
v134 with exact issuance and zero-call replay, with no paid calls. First batch
accepted; remaining prefix replay and exact semantic parity are still pending.
Only a proven clean prefix may seed batch-eight v135 proof/continuation. No
historical failed batch reset, scope bypass or new live worker.

Recovery checkpoint (2026-09-26): first three original terminals now canonically
accepted and replayed into the source-only reconstructed prefix, zero paid calls;
four remain pending. Native rejection is durably stored in call-002-review.jsonl
(the next attempt slot), not lost. Measured duplicated pending_decisions is6,955
characters; removing it alone leaves304,976 of the original311,931-character repair
envelope, still above300,000. Further duplicate-context diagnosis is required; do
not claim the repair budget problem solved from that removal alone.

Recovery harness correction (2026-09-26): clean-prefix attempt01 accepted six
batches, then failed on duplicate Search at seven because it used overall tool
ordinal rather than Search ordinal. Preserved attempt01 including retryable state.
New script/database attempt02 uses result.search.ordinal; zero paid calls.
No semantic host change or live continuation. Exact parity remains pending.

Recovery parity checkpoint (2026-09-26): corrected prefix attempt02 has accepted
and zero-call replayed two batches. Exact State operation,dimension,lifecycle,
support mode,statement,canonical owner,grounding and Evidence basis match original;
Goal outcome,standing,status,operation,reason,owner,grounding and support also match
(53 State/six Goal versions). Rebuilt publication times intentionally differ; original
receipts preserved. Full seven-batch parity and batch-eight proof remain pending.

Recovery parity checkpoint (2026-09-26): corrected prefix attempt02 has accepted
five of seven terminals with zero-call replay. Verified exact semantic/support/owner
parity through recovered batches; no paid calls. Prepared capture_batch8_v135_clean.py
for a new isolated diagnostic clone only after all seven and final parity succeed.
Live run still stopped132records. Repair duplicate removal is measured but envelope
fit is not yet demonstrated. Historical failures remain untouched.

## 2026-09-26 — Deep Jira audit finds candidate still too narrow

Clean prefix02 now accepts/replays allseven, with exact183State/39Goal semantic,
support and owner parity and zero paid calls. Deep locator matrix demonstrates
v135 candidate still rejects a URL-only quote from one identical target/label link:
it coalesces mentions after quote uniqueness. Both guards must use the same proven
logical-link equivalence.306records contain361duplicated-rendering links;122contain
136Jira examples. Candidate cannot yet be qualified or used to resume. Repair's
6,955duplicate removal still leaves304,976chars; further fit unproved. See
[jira-anchor-root-cause-audit](../reports/jira-anchor-root-cause-audit-20260926.md).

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

## 2026-09-26 — v135 batch nine transport timeout; live worker stopped

Eight batches/150 records remain published (206 State versions/40 Goal versions).
Batch nine,14 records, failed its first physical CLI invocation at600.015seconds;
worker84481 exited. No staged submission or repair event was captured and the
response file is empty. Host review includes four identity lookups, one Goal
lookup, one invalid original-range read and a corrected read. Last CLI progress
was137.251seconds; at about436.5seconds stderr reports websocket idle timeout,
stream disconnected and internal sampling retry. No final token usage is reported;
42,540 input is only a request-size estimate, not actual billed input. Preserve
failure bundle and prior paid accounting; provider internal retry usage is unknown.
This is not evidence of recurrent Jira-anchor rejection. No runtime change or
worker restart made. Recovery must preserve the failed batch, inspect durable
session/terminal evidence and honor the frozen600second deadline before a scoped
compatible retry; batch10 source-quality gate remains pending.


## 2026-09-26 — Scoped batch-nine transport retry

Durable batch status is retryable, terminal_outcome null. No recovered final
response. Launch one frozen-runtime retry through batch9 only, PID7924, using
versioned driver run_frozen_v3.py (receipt attempt suffix only), preserving failed
batch-0009 and writing batch-0009-attempt-02. Semantic runtime, model/high reasoning,
600second deadline and budgets unchanged. Driver hash/launch saved in v135 bundle.
Audit retry before continuing; physical-call ledger retains original failed call,
whose reported token usage is unavailable. Later checkpoints remain pending.


## 2026-09-26 — Batch-nine retry accepted; batch-ten checkpoint launched

Retry completed244.72s wall/213.22s transport, one call/no repairs,14routes,
14State versions/3Goals; total164published records. Exact actual-provider zero-call
replay passes. Bounded source review retains tentative Cumberland/backstop/CLO,
feature-gate decision and attributed technical design; distribution LOI coverage
and prior DB-refactor State remain checkpoint watchpoints. Reported retry352,305
input/273,536cached/6,792output/1,706reasoning; firsttimeout usage still unknown.
Launch same frozen driver/runtime throughbatch10 only; original failure preserved.


## 2026-09-26 — Batch-ten proposal rejection and repair overflow; held

Nine batches164records published. Batch10 firstcall returned367.03seconds,
then native identity rejection and rendered repair328,944>300,000 stopped driver
at379.36seconds. No paidrepair. S16 proposes OL with quote "Block assembly and STF
agree on the starting height." containing no OL mention: observed genuine malformed
locator candidate, not the prior duplicated Jira-link form. Confirm exact source
and rejection, then reproduce measured repair composition before changing runtime.
Reported call659,748input/567,680cached/10,871output/1,735reasoning. Preserve frozen
v135/failure and ledger; worker16305 exited; no livewriter. Broader checkpoint and
downstream retrieval remain pending. Budget not raised; no acceptance bypass.


## 2026-09-26 — User stops live run; batch-ten repair investigation

User explicitly requested stop and deep explanation. Heartbeat PAUSED; no frozen
worker remains. Nine batches164records,220Stateversions43Goalversions published;
no further paid call or runtime change authorized during this read-only explanation.
Batch10 genuine malformed OL locator is confirmed against STR-3161 source: OL
occurs in neighboring code paths, not the selected quote. Rejection is appropriate
for the submitted location, separate from earlier logical Jira duplicate bug.

Repair regenerated full expanded current context, rather than merely reporting the
invalid field. Reconstructing delivered deltas yields97,391chars State versus21,008
initially; current Goal catalog17,240 and compact lookup pages3,606. Four Search
source previews expand to frozen full content (13,950 additional chars). Composed
reconstruction327,495 vs actual328,944 leaves1,449chars not exactly reproduced;
source/reference/projection detail must be proven before any exact-byte claim.
Full context202,167 plus retained prompt/identity/schema and37,131 rejected proposal
accounts for most envelope. Feedback without duplicate pending decisions is364;
those previous duplicate fixes are insufficient to guarantee arbitrary repair fits.
No evidence that cached input caused the byte limit; token accounting differs from
rendered request character limits. Root design weakness is an unbounded expanded
repair snapshot against a fixed envelope, plus nonlocalized error feedback. Proposed
next design should preserve prior transcript/current authoritative context and send
precise failed locator feedback without unnecessarily resending the whole snapshot;
requires bounded core proof, schema/contract/consumer audit and separate compatible
continuation, not a budget raise or accepting an invalid location. No implementation
performed. Saved repair-full-source-size-audit.json in preserved batch10 bundle.

