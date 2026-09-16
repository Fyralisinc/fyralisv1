# Declared Goal layer — implementation and qualification

Worktree: `fyralis-goal-layer`, branch `codex/goal-layer`, based on local main `17783168`.
This is an additive, explicitly selected capability in the existing semantic conversation. The
normal composition default remains State-only. The supported command exposes `--goals`; the same
runtime, compiler, admission and source workflow execute both selections. No second extractor,
background worker, generic entity framework or permanent experimental service was introduced.

## Implemented boundary

A Goal records an attributed owner's continuing desired outcome in natural language. Dates,
conditions and maintenance windows stay in that meaning rather than duplicated parsed fields.
Canonical Object identity and original Evidence remain authoritative. State independently records
forecasts, customer commitments, progress, obstacles, outcomes and qualified uncertainty. Goal is
never Evidence, an answer citation, or permission to act for its owner.

ADD, REVISE, CLOSE and REOPEN append immutable versions. Supported close reasons are achieved,
abandoned, superseded, invalidated and unmet. Owner and pursuit identity are stable; a correction
preserves history. Revision may replace complete support or explicitly inherit prior support.
Closing/reopening retains prior support. Inferred Goals are rejected by trusted admission.

One scoped group of Goal proposals accompanies State in ordinary and native provider output and
shared identity finalization. Invalid Goal proposals produce a durable rejection while independently
valid State can commit. The Goal disposition is frozen before sibling writes. Transactional drift
can change accepted to rejected, never the reverse; generic database faults replay the saved
proposal without recalling the provider. Rejected-only output is unresolved, never fake no-change.

The store serializes publication watermark capture and publishing per tenant. Reads start with
indexed owner/grounding/ID candidates, then select the latest version at the watermark before
checking current access. A hidden head cannot make an older readable version appear current.
Incomplete or partially hidden catalogs cannot authorize ADD by absence. Search can expose more
Objects and their Goals within the same frozen publication window. Catalogs remain bounded; an
overfull catalog fails closed rather than silently asserting complete knowledge.

Selected-Goal questions use existing Search, citation binding and final release.
Authorized rejected Goal processing in the pursuit scope is explicitly warned about; an older
stored target cannot silently look fully processed after a rejected update. Warning release requires
visibility of the complete recorded input scope, including searched Evidence and prior Goal support;
private-source diagnostics are not exposed through a public trigger. A changed warning set during
answering blocks release. Historical rejections conservatively remain warnings until an explicit
resolution mechanism is qualified; a later unrelated update does not silently clear them. They recheck
complete support and Object access, include exact Goal version/publication provenance, and do not
receive write capability. Exact historical replay requires both the returned Retrieval snapshot
and Goal publication pin; a fresh question gets a new run ID.

## Evidence and limits

- G0 paired read compatibility: six released answers, twelve physical calls; both baseline and
  Goal lanes correctly handled changed target/forecast/promise, conflicting owners, and incomplete
  maintenance measurements. This demonstrates compatibility, not accuracy uplift. All source
  Evidence was already in these initial packets.
- G0 separate discovery: two physical calls, initially no Evidence; autonomous Search retrieved
  two new original sources and the released answer correctly cited omitted readiness evidence.
  This guided-identity/State experiment is not source-ingestion end-to-end proof.
- G1/G2 component and integration tests cover versioning, support replacement/inheritance, exact
  replay, current access and document revocation, hidden heads, concurrent publication, atomic
  rollback, partial rejection, discovery, and crashes before/after Goal publication.
- Live declared lifecycle: ADD, REVISE, CLOSE and corrected REOPEN preserve one identity and
  cumulative support; exact retries make no extra model calls. Selected QA searched/cited original
  Evidence. A separate two-turn State-only control retained the independent target, forecast,
  promise and readiness meanings. Across all lifecycle attempts: 14 physical calls, 1,264,835 input
  tokens (936,704 cached), 31,521 output tokens. Failed attempts and the later budget stop are included.
- The final normalized synthetic-source pilot passed ingestion, automatic identity, native shared
  Assimilation, actual selected-Goal QA Search, injected postcommit recovery and exact replay.
  That successful attempt used 3 calls, 92,129 input / 3,631 output tokens in 83.93 seconds. Its prior
  semantic failure remains preserved. This is a bounded synthetic-source pilot, not real-account
  operation. The saved shared-session source predates its final replay guard; the receipt records
  that drift. Later history/paging/adoption additions have provider-free proof only.
- Saved runtime/prompt bytes identify each candidate. Main-relative changes implement this feature;
  they do not imply that main already includes it. Baseline05 differs from lifecycle04 in concurrent
  Goal/Question-only code and Goal budget plumbing, while provider/compiler bytes match. The baseline
  used no Goal capability and no Question path. No quality or speed uplift follows from one pair.

Provider-free, live semantic quality, default activation and production operation are separate
states. These focused fixtures do not establish broad extraction quality, large-company latency,
inferred intent, real-account integration or production readiness. No deployment, main-branch merge,
existing-company database migration or broad Goal backfill is part of this implementation.

## Failures preserved and repairs

The first lifecycle call repeatedly submitted a bare State-review body. The tool now explains its
existing required response envelope explicitly; no permissive alternative decoder was introduced.
That call then exposed a preexisting Investigation bug: a second new inquiry was required to review
an ID created for its sibling earlier in the same transaction. Novelty review now excludes same-run
new siblings while exact-question deduplication and later-run review requirements remain intact.
All writes from that failed transaction rolled back. The exact saved proposal later recovered
State, Goal and Investigation writes without a model, and terminal replay remained write-free.

The next lifecycle run demonstrated the rejection boundary: a CLOSE redundantly supplied grounding
although CLOSE preserves it. The Goal group was rejected and correct State still committed. Goal
instructions now explicitly specify the empty/null lifecycle fields; strict validation remains.

The first completed source pilot passed mechanics but overstated source meaning: “no actual launch
or exception is approved” became “has not launched” in State. Its QA answer kept the source nuance.
The failure is preserved. Guidance now distinguishes absent authorization, absent observation and
explicit nonoccurrence; the exact unchanged source is used for the next independent attempt.

## Lifecycle accounting and remaining boundaries

Added compact Goal contracts/admission, two versioned tables and forward migration `043_goals.sql`,
plus indexed rejection-scope lookup in `044_goal_rejection_scope.sql` and bounded read receipts in
`045_goal_lookup_receipts.sql`,
separate journal context/disposition, provider sibling fields, read selection, operational capability
selection, tests, public contract snapshot and immutable proof bundles. Modified existing composition,
provider/compiler/runtime/journal, answering and shared identity wiring. The migration manifest is
updated; all historical SQL bytes and existing user databases are preserved.

Removed now: no existing runtime subsystem or historical receipt. No duplicate extraction path,
KEEP operation, contribution graph, scheduler, parsed deadline column or execution authority was
added. Existing target-bearing State is deliberately not bulk-deleted: unsupported migration could
lose an attributed commitment or forecast. An explicit human-reviewed adoption API now closes selected exact duplicate current-target
entries through existing State admission, after checking the admitted Goal. It preserves independent
forecasts and State history and replays the same reviewed selection. New declared-pursuit flows keep
the mutable target in Goal. Historical State/receipts remain evidence. The evaluation-only G0 wrapper is retained solely
to reproduce its experiment and is not imported by product code.

Explicitly outside this release: inferred-Goal admission, contribution/dependency graphs, planning
or acting on behalf of owners, automatic full-company backfill, ranking/caches, automatic broad
activation and production operations. A source-replaced or access-revoked predecessor is not
editable through an implicit privileged correction path; it fails closed. A separate governed
maintenance design would be needed for that case. No user-approved deferral is invented from an
unfinished test; active qualification results and remaining failures must be stated explicitly.


## Final scope additions and operational use

The complete scoped catalog can be paged through the existing provider gateway using issued Object
and Goal handles. Reads use at most eight pages, 32 heads per page and 64,000 returned target
characters per run. Opaque cursors bind the exact scope and publication window. Hidden or unissued
items keep completeness false; a completed owner catalog permits absence decisions only for that
owner. Goal lookup and history are orientation, never independent citation or mutation authority.
Read receipts are durable before the next effect; replay and finalization recheck access. ADD also
rechecks its observed catalog inside the writer's transaction.

Selected QA supplies at most eight authorized Goal versions / 8,000 target characters. Missing or
truncated history stays explicitly partial. Existing State history/source discovery and Evidence
Search support comparison; moving a target cannot be narrated as execution progress. Final release
rechecks every supplied Goal version and rejected-processing warning.

See [usage](goal-layer-usage.md), [consumer audit](goal-consumer-audit.md),
[independent review](goal-final-review.md), and [provider qualification](goal-provider-lifecycle-g3.md).
Final repository checks and immutable candidate hashes are recorded in the closeout receipt.


All preserved live qualification receipts together account for **34 physical calls**, 1,681,761
reported input tokens (1,066,880 cached) and 46,187 output tokens, including failed attempts. This
is evaluation cost, not a request-path latency estimate. Setup failures and replay/recovery made no
additional provider calls. The receipt manifest retains per-call requests, schemas and provenance.


The last recovery review also exercises Search followed by Goal lookup in a native attempt that
ends with a protocol error, then a successful attempt followed by a terminal-record interruption.
This combination exposed missing Search restoration for failed attempts before the next saved
request digest was checked. The correction restores each attempt's exact Search and Goal reads
before interpreting that attempt's disposition. Both NoChange and State/Goal write outcomes must
recover without another provider call; earlier failed qualification output is preserved separately.


## Final verification and handoff

The frozen full current suite passed **2,004 tests across eight shards**, with no candidate-file
drift. Final combined-tool recovery review then found and repaired the narrow failed-attempt
Search reconstruction defect described above. Only `semantic_loop/runtime.py` and its native
recovery regression changed after the full gate. On that final code, **182 affected runtime,
repair, shared-source, workflow and Goal tests passed**, plus the agent's **41 targeted provider /
native / shared checks**. Those counts overlap and are not added into a fabricated unique total.

Final Ruff/format, mypy (175 source files), architecture, public contracts and installed-wheel
migration packaging pass. Frontend formatting/syntax checks passed in the full gate; frontend bytes
were unchanged afterward. The final receipt compares the two exact code manifests and reports no
follow-up drift. This is a full-suite pass followed by a narrow fix and targeted requalification,
not a claim that the entire suite was rerun after that final fix.

- [Frozen full-suite receipt](../../artifacts/goal-final-verification-20260916-01/receipt.json)
- [Final affected-path receipt](../../artifacts/goal-final-recovery-verification-20260916-01/receipt.json)
- [Preserved recovery failure and correction](../../artifacts/goal-native-lookup-recovery-20260916-01/adjudication.md)
- [Final proof-file manifest](../../artifacts/goal-final-recovery-verification-20260916-01/artifact-manifest.json)

Implementation records updated: current position, journey, decisions, reusable lessons and explicit
release-boundary TODOs; plan, usage, consumer audit and independent review provide the detailed
handoff. Removed now: no historical SQL, Evidence, State history, receipt or existing subsystem.
The exact reviewed adoption path is implemented; no original-company cleanup was executed. The
G0 comparison wrapper remains evaluation-only for reproducibility. Broader inferred intent,
automatic backfill, ranking/Learning orientation and task execution remain outside the declared core.

All changes remain uncommitted in the isolated `codex/goal-layer` worktree. Local main remains clean
at `17783168`; no merge, deployment or existing-company database migration was performed.


## Later extension: explicit external creation

A subsequent user request added an authenticated backend declaration service and mountable
`POST /goals` without model inference. See the [separate report](goal-declarations-20260916.md).
The frozen test and source manifests above remain historical and do not include that extension.
