# Goal consumer and storage audit — 2026-09-16

This audit inspects the current Goal worktree, not deployed service behavior. Searches covered
`src`, `scripts`, `fyralis_evaluation`, the migration manifest and relevant tests. Goal records remain
derived intent; original Evidence and current access remain the authority for disclosure.

## Producers and consumers

| Surface | Current role and boundary |
|---|---|
| `providers/goal_wire.py`, `providers/codex_cli.py`, `providers/identity_batch.py` | Render and parse the Goal sibling in the existing conversation and native staged response. Malformed separable Goal proposals become rejection metadata; they do not rewrite valid State. |
| `semantic_loop/belief_reconciliation.py` | Compile issued Goal/Object/Evidence handles; require current trigger support and preserve independent State effects. |
| `semantic_loop/goal_admission.py`, `goals.py` | Bind canonical operations, enforce declaration-only standing, scope/issuance/grounding and bounded groups, and construct complete inherited or replacement support. |
| `semantic_loop/goal_store.py` | Sole Goal version writer. Atomic operation groups, expected versions, publication lock, exact run replay, immutable owner and append-only history. Scoped readers select the latest pinned version before authorization, and recheck frozen/current Evidence and grounding. |
| `semantic_loop/runtime.py` | Freeze Goal context and admission disposition, expand discovered scope at the original watermark, preserve State on Goal rejection, recover without repeated inference, and recheck Goal context/terminal receipt access on replay. |
| `semantic_loop/journal.py`, `postgres.py` | Trusted recovery records, including accepted operations or irreversible rejection disposition. Journal JSON is internal operational evidence, not an authorized user read API. |
| `answering/service.py`, `answering/types.py` | Supported selected-Goal read surface. Load an authorized pinned Goal, disclose scoped processing warnings, answer through existing Search/citation admission, then recheck Goal/Object access and warnings before release. Return Goal/version/publication and Retrieval pins. No Goal write capability. |
| `app/compose.py`, `shared_identity_batch.py` | One composition root. Explicit Goal capability selection; shared-session identity distinguishes Goal-enabled work. Shared terminal receipt replay rechecks complete Goal support before returning the result. |
| `workflows/outcomes.py`, `types.py`, `ingest.py`, `batch_store.py`, `reconcile.py` | Existing generic terminal records retain Goal receipts/rejections. Goal-only writes classify as writes; rejected-only Goal work is unresolved. Completed valid State/Investigation siblings can retain Goal rejection metadata. |
| `scripts/run_current.py` | Supported explicit `--goals` selection for shared assimilation; configuration/invocation receipts disclose resolved capabilities. Printed batch results use the shared runner's access-checked replay path. |
| `scripts/qualify_goal_lifecycle.py`, `qualify_goal_source_pilot.py` | Bounded qualification consumers; save private full receipts and check Goal/State/recovery behavior. Source-pilot user answers use `app.answering`, rather than raw receipt text as answer authority. |
| `fyralis_evaluation/goals`, G0 qualification scripts/tests | Retained experiment/proof fixtures. Production code does not import `GoalQuestionCore`; they are not a second production writer or answering path. |

### Internal receipts versus released reads

GoalStore `apply()` exact replay deliberately returns the immutable recorded write receipt before
new admission, even if current support has changed. Runtime terminal replay, the shared runner's
receipt-only replay, scoped store reads/history and selected-Goal answering perform the appropriate
current-access checks before their supported release paths.

The generic workflow stores and ordinary worker terminal returns remain trusted operational APIs:
they can return stored `SemanticRunOutcome` objects without an independent per-field user release
pass. They must not be exposed as an end-user Goal catalog or answer API. Current Goal CLI and source
pilot use the shared runner; selected-Goal questions use answering. The source scan found no HTTP
or public demo endpoint that releases raw Goal journal/store records. No additional current
unguarded user-visible Goal-detail path was established by this audit.

## Rejected processing remains visible without private-source leakage

A rejected Goal revision can coexist with successfully committed State and a completed workflow.
The selected-Goal reader therefore also consults scoped journal rejection metadata, instead of
assuming workflow completion proves that the stored pursuit was reconciled. The warning is generic:
rejection occurred in the pursuit's Object scope; it does not assert a fabricated exact Goal link.

`processing_warnings` uses the partial GIN scope index added by forward migration
`044_goal_rejection_scope.sql`. It streams matching journal rows and stops at the first fully
authorized warning. A rejection must have explicit trigger IDs and a nonempty visibility Evidence
closure containing those triggers. Runtime records all exposed Evidence and prior scoped Goal
support conservatively; all of it must remain accessible both currently and at the question's
Evidence cutoff. A public trigger with private searched support cannot reveal even the processing
warning to a reader lacking that support. Missing legacy visibility metadata fails closed; it is
not reconstructed from error messages or guessed.

Warnings are current operational uncertainty, including a newly rejected interpretation of old
Evidence, even when factual retrieval is pinned. Final answer release rechecks the tuple and fails
if it changed while answering. Evidence arriving after the factual cutoff is excluded. Later
unrelated Goal writes do not clear the warning; no governed resolution mechanism is claimed.

## Explicit selections preserved

Default `compose_runtime` remains `SEARCH + OBJECT_STATE`. `run_current.py --goals` adds `GOAL`
through that same root; Learning and question runs never inherit Goal mutation authority.
The existing CompanyYear, State-only, changing-company, correction/retrieval and Learning assay
scripts retain their explicit no-Goal capability sets. They are existing scoped evaluations, not
silent obsolete Goal consumers. The paired lifecycle control explicitly removes `GOAL` so that
State regression can be measured against its unchanged baseline. No automatic Goal backfill or
reprocessing of already acknowledged sources is implied by changing selection.

## Physical storage query check

Actual PostgreSQL `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON)` output is preserved in
[the scoped query receipt](../../artifacts/goal-storage-explain-20260916-01/receipt.json).
A disposable migrated database held 129 structurally valid Goal entries/versions: 128 population
pursuits and one separately grounded sparse pursuit. No existing database or provider was used.
The receipt includes exact SQL, source SHA-256, index definitions and three executed query plans.

- Explicit Goal ID, owner scope and grounded-Object scope each returned only the sparse pursuit.
- Each plan performed one latest-version `goal_versions_pkey` index lookup (one returned row,
  one loop). It did not project the full tenant's Goal version records before limiting scope.
- The grounded-Object candidate branch used `goal_grounding_idx` with one matching row. Candidate
  selection projects identity only; actual current/pinned-head selection follows before filtering.
- PostgreSQL chose sequential scans over the small 129-row identity table, including the owner
  branch, despite the available `goal_owner_idx`. This result is not evidence of constant-time
  owner selection, production-scale latency or index use on every relation.
- The store limits candidate head records to `limit + 1`, authorizes complete support in batches,
  and reports incomplete scope when truncated or when a candidate head is hidden. It never falls
  back to an older readable version or uses a hidden head as proof of absence.

## Lifecycle closeout

Added: compact Goal contracts/admission/store, the two Goal tables and publication sequence,
journal context/disposition columns and rejection-scope index, selected-Goal reading, explicit operational selection and
focused proof cases. Modified: existing provider/compiler/runtime/journal/composition and receipt
consumers. Superseded/removed: no old Goal subsystem existed; no parallel production extractor,
writer, compatibility flag backend or migration rewrite was introduced. Preserved: current default
selection, State history and independent commitments/forecasts, all historical migrations and
receipts, and qualification controls. There is no blanket State-target deletion or perpetual
State/Goal synchronization. Promotion cleanup is bounded to an explicitly adopted pursuit.

Intentionally outside this release: inferred company strategy, unlimited catalog paging, privileged
repair of inaccessible historical support, automatic dependency/contribution persistence and action
execution. Current document revision or identity changes can make a predecessor inaccessible; this
fails closed and is not silently repaired with broader authority.

Verification: Goal store, admission and safety tests exercise version history/support/replay,
whole-group rollback including a mid-insert PostgreSQL error, concurrency, hidden-head catalogs,
real Search scope discovery and recovery after a later publication. Operational tests cover both
capability selections, exact replay, rejected selection changes and unchanged defaults. These are
provider-free mechanics; live semantic and production claims belong to their separate receipts.


## Reviewed adoption and bounded lookup closeout

`PostgresGoalStore.load_page` uses the same scoped candidate/head query with a trusted-host
`after_goal_id` continuation, at the frozen publication watermark. The host exposes an opaque
receipt cursor, not canonical Goal IDs or caller-selected SQL offsets. Pages contain at most 32
candidate heads; separate page access completeness prevents later visible pages from erasing an
earlier hidden head. ADD publication rechecks all relied-upon catalog versions' current support
inside its transaction, as well as the tenant publication fence.

`adopt_reviewed_goal_duplicates` is a public, provider-free operational API over the existing
external-conversation State runtime. Its caller supplies a saved request and explicit human review
of up to 16 exact entry versions on four Objects. It validates the active admitted Goal, original
State versions and full support; ordinary `no_longer_current` closures preserve all history. The
review digest is journal-bound, terminal retries recheck original Evidence access, and independent
entries remain unchanged. It performs no lexical matching or database backfill. This is the one
bounded adoption cleanup path; no perpetual State/Goal synchronization or second writer was added.
Tests cover a preserved forecast, historical State, exact replay, changed selection/version and
access denial. A final Goal recheck after State context construction prevents retirement when a
concurrent Goal revision or private-support replacement invalidates the reviewed target; two real
PostgreSQL fault-injection cases preserve the original State under those changes. No existing company database was cleaned up.

The paginated query was re-executed with `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)` in a fresh
disposable 129-Goal database: [receipt](../../artifacts/goal-storage-explain-20260916-02/receipt.json).
All three sparse scopes read one latest version (one loop); the grounded scope used
`goal_grounding_idx`. PostgreSQL still chose scans of the small identity table, so this establishes
scoped version access rather than constant-time or production-scale performance.


## Explicit external declaration extension, 2026-09-16

Producer inventory now includes `GoalDeclarationService` and its mountable `GoalDeclarationHttpApp`.
Composition exposes `goal_declarations`; app public exports and the contract snapshot include the
request, grant and receipt. Trusted explicit admission uses the same grounding and Goal writer;
signal-derived admission still requires its ordinary catalog proof. The service records original
Evidence, canonical author references/bindings, semantic journal and source-route acknowledgement
atomically. Existing Goal read/history/answering consumers need no alternate representation.
Transactional Retrieval bootstrap serializes its programs on a borrowed cursor; ordinary Retrieval
keeps parallel read connections. No old contract was superseded, and no persistence migration,
workflow classifier, evaluation adapter or provider transport requires replacement. See the
[declaration report](goal-declarations-20260916.md) for proof and host integration boundaries.
