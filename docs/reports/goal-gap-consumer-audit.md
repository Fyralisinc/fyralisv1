# Goal gap consumer inventory — 2026-09-16

This is the implemented candidate on the isolated `codex/goal-layer` worktree, not a
production activation. The final integrated attempt passed one bounded live scenario; earlier
failed attempts remain evidence below. The pre-gap source and dirty
patch remain in `artifacts/goal-gap-baseline-20260916-01`. The four selected-Goal G1
cases passed using eight physical calls. The first integrated live attempt **failed**:
its answer inferred that Atlas had not launched from Evidence saying no launch or
exception was approved. Authorization does not establish occurrence or nonoccurrence.
The original assessment and failed-run receipts remain preserved; see
`artifacts/goal-gap-integrated-20260916-01/adjudication.md` and
`semantic-adjudication.json`. Follow-up inquiry resolution, automatic refreshed answer
and final exact replay were not reached in that live run. Passing component/stub tests
do not override this semantic failure.

## Final producers and consumers

| Boundary | Implemented producer / consumer | Authority and lifecycle |
| --- | --- | --- |
| Goal intent | `semantic_loop/goal_store.py`, `goal_admission.py`; source assimilation; `app/goal_declarations.py` | Existing immutable Goal versions remain canonical. Explicit declarations/revisions require server-owned grants and original Evidence; gap synthesis cannot write Goals or State. Ordinary source Goal capability remains an explicit selection. |
| Root bootstrap | `app/goal_gap_worker.py`, `GoalGapService.request_refresh` | Deterministic tenant + GoalVersion + role roots; principal/policy/compartment-scoped views are created on explicit requests or authorized worker bootstrap. Declaration does not synchronously synthesize an answer. Fair bounded current-head enumeration covers existing, source-derived and directly declared Goals. |
| Goal read release | `GoalGapService.get/history`, `GoalGapHttpApp` | Current active version selects its view. Complete released QA input closure is reauthorized before any cached text/history is returned. Unauthorized content is withheld; immutable historical assessment is not automatically current. Storage getters are trusted internal receipts, not public release APIs. |
| QA and provenance | `answering/service.py`, `types.py`; `SemanticLoop` QUESTION; ordinary/native Search | One selected-Goal answering path. `ask_with_receipt` adds a trusted released wrapper with exact request, snapshot, answer and all exposed Evidence/Object/State/inquiry/Goal inputs, including uncited Search material. Ordinary `ask` remains read-only. Saved context recovery rechecks authority. |
| Provider branch | `semantic_loop/goal_gap.py`, `goal_gap_admission.py`; `providers/goal_gap_wire.py`, normal/native provider bridges | Explicit gap requests expose at most three material inquiry proposals and an optional Evidence-backed future review hint. Unissued/invalid proposal metadata rejects that branch while preserving a valid factual answer. No new provider stack or model-side write capability. |
| Supporting inquiries | `app/goal_gap_inquiries.py`; existing Investigation store/admission/lookup/progress | Separate trusted admission commits with successful assessment publication. Admission is immutable and all-or-rejected in a savepoint; rejection does not discard the answer. Reuse/open decisions use existing semantic novelty rules. All consulted input support is preserved; more than eight Evidence inputs rejects inquiry admission rather than dropping private inputs. Omission does not close shared inquiries. |
| Inquiry access | Investigation activation, cached activation recovery, question/lookup and Learning reads; opening/reuse/supersession validation | Current and frozen document-specific grants supplement compartments for full seed and accumulated working support. This fixes an existing read/write authority gap exposed by the feature. Historical direct nondocument fixture-writer compatibility is preserved; document-supported writes fail closed without a principal. |
| Assessment persistence | `answering/goal_gap_store.py`, `goal_gap_types.py` | Four narrow records: views, coalesced refresh commands, immutable assessments, reverse watches. Exact retry keeps original frozen request; short database-time leases and Goal head/predecessor/generation fences prevent obsolete publication. Failed work requires explicit recovery; indeterminate inference is not blindly retried. |
| Evidence/source changes | Transactional producer projection in migration 047 | Appends, source/document head and entitlement transitions, route publication and relevant identity binding events create independent change IDs. Original Evidence and current visibility remain authority. Existing Evidence/Object outbox ownership is unchanged. Newly granted bound documents can route through an Object watch even without a previous source watch. |
| Identity and State changes | Object outbox, exact alias/reference rows, merges/invalidations; State effects, entry versions and support edges | Reverse canonical keys route relevant changes. Exact alias/reference support prevents unrelated private identity facts from suppressing public events. State delivery respects exact State access scope and complete original support; State is orientation, never original factual evidence. |
| Workflow completion | Assimilation jobs/batches/members; reconciliation scopes/targets/admissions | Forward workflow migrations project actual processing coverage changes, including completion without a State write. Route publication alone is not treated as semantic completion. Parent source workflows retain their own acknowledgments and scheduling. |
| Delivery and invalidation | `GoalGapChangeRouter.dispatch/deliver`; indexed changes/deliveries tables | Exact pending events, bounded fan-out and current authorization precede generation changes. Hidden events are internally acknowledged without visible staleness. ACK and authorized invalidation commit together; no maximum allocated sequence cursor. |
| Dynamic dependencies | Pre-bootstrap transaction snapshot; registration catch-up and scoped delivery | New watches catch retained producer transactions invisible to frozen QA, including active lower-allocated transactions and already-dispatched events. Goal-publication → routing → view lock order; registration and dispatch share routing lock. Application drains the selected view in the publication transaction; newer generation makes the answer obsolete. |
| Automatic execution/time | `GoalGapWorker.run_once`, `GoalGapService.request_automatic_refresh` | Default-denied trusted worker scopes, per-owner refresh permission, bounded claim/execution and internal automatic command namespace. A persisted justified review time uses the same generation/refresh path. Reads and source ingestion do not invoke model calls. Failed/indeterminate work is not hot-looped. |
| Human responses | `app/goal_clarifications.py`; declaration `revise` API | Authenticated replies are original Evidence with actor attribution, exact assessment/question ownership and idempotency; ordinary routing handles them. Factual clarification cannot revise intent. Explicit desired-target revision uses owner declaration authority and expected Goal version. No outbound messages. |
| Application and HTTP | `compose_runtime`, app/answering public exports, `GoalGapHttpApp` | Composed service, independent worker and clarification service; authentication/policies remain host-owned. GET Goal/gap/history/status, POST refresh, explicit failed-work resume, clarification and Goal revise routes. Refresh enqueues; resume/synchronous host convenience can execute. JSON cannot choose a privileged principal. |
| Operator command | `scripts/run_current.py refresh-gaps` | Requires explicit live authorization, owner Object allowlist, bounded refresh count and physical-call accounting. Reports selected capabilities/configuration. No automatic scheduler is installed; the independent five-batch Learning cadence is preserved. |
| SQL/contracts/package | Manifest, public API snapshot, schema snapshots/checks | Five gap-era forward migrations: semantic 046/047/048, assimilation 006, reconciliation 003. Total candidate bundle: 90; populated 85-migration Goal baseline upgrade preserves prior Goal records. No evaluation import belongs to installed runtime. |
| Evaluation | `qualify_goal_gap_core.py`, `qualify_goal_gap_integrated.py`, provider-free Goal/QA/API/worker tests | Harnesses remain outside product package for reproducibility. The production path does not use the initial evaluation-only synthesis wrapper. Frozen failed and successful receipts remain evidence, not rewritten results. |

## Preserved, replaced and deliberately absent

No canonical Goal, Evidence, Object, State or Investigation contract is replaced by a
Gap world entity. Existing Goal lifecycle/history, ordinary QA, source normalization,
identity/Search, State writers and independent Learning remain in place. Earlier SQL,
pre-gap source snapshots and all failed-run artifacts are preserved. The evaluation-only
wrapper has no production runtime consumer; its script remains a historical/proof tool.
There is no second production writer, compatibility fallback answering engine, general
Question framework, generic dependency graph, completion-percentage ontology or UI.

The source Goal capability and explicit gap request branch are supported authorization/
composition selections, not temporary migration flags. Default source capability behavior
is preserved. Automatic gap execution is default denied and requires deliberately supplied
policies. Stopping worker claims leaves canonical declarations/QA and historical receipts
intact; it does not remove SQL projection overhead from covered producer writes.

## Operational and qualification limits

- The integrated semantic gate failed; no activation/deployment recommendation follows.
  The frozen live run consumed four physical calls, one interrupted without completed
  token usage. Together with G1, 12 of the authorized 24 were consumed at that receipt;
  the remainder is not permission to silently resume after a critical failure.
- Exact equal segment text can reuse a text-revision ID. General semantic paraphrase
  equivalence is not inferred; every completed reassessment still has its own provenance.
- Supporting inquiries use the existing bounded Investigation model. No recursive inquiry
  graph was introduced. The final frozen live prerequisite-change scenario passed; general quality and production cost remain unqualified.
- Proposal date support and materiality require semantic quality; typed checks enforce
  issued Evidence, shape and a future time, not independent entailment of every proposed
  timestamp. Unsupported inference remains possible, as the failed integrated answer shows.
- Catch-up is bounded at 1,024 matching changes and read-committed publication isolation;
  overflow fails closed and needs a fresh command. PostgreSQL EXPLAIN proves pending-index
  lookup and pruning of retained old history at measured fixtures, not constant cost under
  arbitrary recent traffic, long transactions, or production scale.
- Covered canonical mutations currently create change projections even without active views.
  Ingestion write/storage overhead is unmeasured. Operators need periodic unmatched dispatch
  housekeeping; retained change/delivery history has no automatic deletion policy because
  outstanding frozen requests may need registration catch-up. No unsafe no-view guard was added.
- Authentication, worker/refresh/declaration/clarification policies, host scheduling and cookie
  origin policy are deployment responsibilities. No scheduler, outbound sender, infrastructure
  rollout, existing company database migration or broad backfill occurred here.

The storage/router/migration/coverage focused gate passed 35 tests; owned Ruff and three-module
mypy checks passed. See `goal-gap-storage-worker-20260916.md` for commands and actual SQL plans.
The final-02 disjoint regression shards exercised 2,160 cases: 2,159 passed. The lone query-plan
fixture failure depended on concurrent cluster-wide xmin; a deterministic historical-row fixture
passed the exact plan test and two genuine MVCC tests. Final-03 contains post-fix manifests and
70 focused native-provider checks, separately from the broad-02 baseline. Static, package and
frontend checks pass. No whole-suite rerun of final-03 bytes is claimed.

During the final broad run, its early failure was independently identified as the
local-main upgrade test's stale expected total (85 rather than 90). The actual upgrade
succeeded and preserved historical checksums. Only that test expectation was corrected;
both source-integration upgrade tests and their Ruff check then passed. The original
broad-run failure remains in its log. The separate Investigation frontier wrapper
repair belongs to the QA recovery review and is recorded in its own focused receipt.

The second integrated attempt passed its first-answer review, then exposed a native draft shape
defect: the settled draft included investigation_assessment without opening authority. Stage,
amendment and settlement now check capability-dependent field shape before the strict final parser;
no field is silently dropped. Dynamic inquiry handle schemas use the actually issued ih_ prefix.
These narrow repairs have focused proof, and the original second-attempt receipt is preserved.
The final integrated attempt is reported in the implementation report.

Final attempt 03 passed the integrated prerequisite-change, automatic-refresh and zero-call replay
gates with independent root semantic review. Twenty-two of twenty-four campaign calls were used.
This supersedes the earlier attempts only as current bounded qualification, never by rewriting
their failed receipts. Full results and exact post-fix regression boundaries are in the implementation
report and artifacts/goal-gap-integrated-20260916-03.
