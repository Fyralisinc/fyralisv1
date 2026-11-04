# Core cleanup — 2026-09-16

Authorized by the user after the main-branch audit, prioritizing core work and focused checks.
Baseline: local main 632e581c; clean checkout in fyralisv1.

## Lifecycle before implementation

- Add small shared implementations for duplicated custody writes, Jira captured-JSON parsing,
  and workflow outcome classification. Move call budgeting/accounting into runtime-owned modules.
- Modify runtime composition to honor explicitly empty capabilities; remove evaluation fakes from
  the application entrypoint. Move Phase 0 composition into evaluation and update its callers.
- Replace cross-component private imports with intentional public contracts. Move identity-to-State
  binding into the semantic component rather than giving providers a Retrieval dependency.
- Supersede duplicate implementations of Memory canonicalization and remove the unused Learning
  seed batch state. Preserve digest encodings and all admission/access/replay behavior.
- Modify packaging to include the existing migration bundle. Include demo code in lint/format
  targets and clear existing lint/format debt without modifying frozen artifact scripts.
- Preserve every SQL migration, database, historical receipt, saved qualification output, and
  semantic prompt/protocol. No new schema, migration, provider call, runtime selector, feature flag,
  or production activation. Existing Learning/replay compatibility remains governed by its gates.
- Preserve historical evaluation adapter imports as aliases to one runtime implementation. Owner:
  evaluation tooling. Remove aliases only after retained harnesses and replay consumers migrate;
  they must never maintain a second implementation. Current source ingestion uses runtime names.
- Public contracts: accounting models may change Python ownership, but their serialized schema
  must remain identical. Update the snapshot only for verified ownership changes.
- Tests: reuse focused composition, budgeting, identity binding, Memory, connector and architecture
  checks; run static checks and inspect the built wheel. Do not run broad historical/live campaigns.
- Documentation: update current operating guidance, journey and decision/lifecycle records with
  verified results and remaining work. No blanket archival or semantic redesign is implied.

Broader decomposition and measured SQL scaling remain on the audit inventory; this pass must not
replace behavior with a speculative design merely to shrink files. State review regrouping remains
the user's explicit existing deferral.

## Shared Learning transition construction

Extract the existing database-backed transition builder from the legacy Learning engine into one
module-level function. Both Learning paths call it with an explicit connection factory. Remove the
Scientific Learning constructor/cast and unused model-request parameter. Preserve all queries,
validation, mutations, digest inputs, persistence and replay; no schema or public wire change.
Verify the existing legacy and Scientific Learning write/replay cases on disposable test databases.

## Numbered historical documents

Inventory found 47 tracked numbered documents: 45 byte-identical copies and two distinct historical
versions. Remove only identical copies while retaining their canonical bytes and a checksum index.
Move the two distinct versions unchanged into docs/archive/20260916 with descriptive names. No
tracked links reference the old numbered filenames. Preserve the newly appearing, distinct untracked
investigative-lenses document without editing it; it is not part of this cleanup.

Global consumer scan found four frozen artifact baselines calling the legacy private transition
method. Preserve that signature as a thin adapter to the shared builder, with no duplicated logic.
Owner: Learning/evaluation maintainers. Remove only once those retained harnesses are pinned to
their original runtime or explicitly migrated and replayed. Current runtime consumers do not use it.

## Expanded authorization: current system only

The user now requires the complete original checklist, a net reduction in Python lines including
new files, and no historical or backward-compatibility runtime obligation. This supersedes the
compatibility gates above. Remove obsolete engines, adapters, selectors and their dedicated
commands/tests; update every current consumer. Retain shared admission/writing used by current
Scientific Learning. Historical receipts and SQL remain evidence, not executable support promises.
No original database is changed. No live provider calls or deployment are implied.

Lifecycle: retire the old incremental Learning engine and its provider call, composition selector,
and engine-only scenarios; remove evaluation budgeting aliases after updating maintained callers.
Current Scientific Learning admission, transition writer, contracts it actually uses, and native
Learning remain. No SQL/schema migration is needed for removing executable consumers; historical
tables can remain dormant until an explicitly applied forward migration. Update public snapshots
for verified API removals. Retired runner manifests name the original Git revision.

Verification: current composition, Scientific Learning write/replay and provider tests; static
consumer scans, architecture, types and contracts. Historical harness compatibility is no longer a
cleanup success criterion. The 56-item ledger records actual completion evidence, never inferred
completion from moving files or reducing test discovery.

## Current read and scheduling simplification

Replace cumulative job membership with newly consumed batch IDs and a cumulative count. Select at
most four eligible pending obligations per kind, then update/lock only the chosen obligations.
Keep scope isolation, exact frozen IDs, residual work, five-batch cadence and failed-job behavior.
No schema or historical receipt changes. Existing worker fairness, replay and concurrency checks
are the verification gate.

Unify current and snapshot State-record loading. Batch support-visibility and corroboration queries,
and prefetch explicit extend ancestors with one recursive query instead of one query per predecessor.
Keep current identity authorization, snapshot Evidence cutoffs, document-entitlement checks, lineage
validation, pending-support warnings and ordering. No persisted cache, access-policy relaxation,
schema change or approximation. Reuse the existing State/support access and replay tests.

## Bulk evidence outside ordinary checkout

Move tracked artifacts larger than 1 MiB, excluding Python source, into a local content-addressed
archive outside the repository. Copy and verify every SHA-256 before removing any active copy.
Keep a tracked path/size/checksum manifest and an explicit verify/restore command; preserve Git
history, smaller receipts, source fixtures, original databases and all historical migration SQL.
Archive movement never counts as Python simplification. Historical validation requires retrieved
bundles and fails at preflight when required bytes are absent; current runtime checks do not depend
on the bulk archive. No external upload or remote storage is introduced.

### Synthesized provenance lifecycle

Repair the evidenced 71-source Learning rejection by bounding synthesized provenance through its
existing graph: at most 64 observed State references, each with at most 64 establishing Evidence.
The exact union remains mandatory; observed admission and provider schemas retain their 64-item
limit. Modify trusted mutation/read validation, Learning admission and closure diagnostics; add
one forward SQL constraint migration and update the persisted-contract snapshot. Preserve the
80 historical migrations and existing receipts. Replace the old rejection regression with a
71-source write/read/replay check; no prompt, provider, configuration or live-run changes.

### Answer-release lifecycle

Add batch Evidence and document-citation reads to the existing ledger contracts, with single-item
reads delegating to them. Replace repeated authorization/source lookups with one batch for each
at final release. Preserve current policy checks, frozen catalog selection and coverage checks.
No schemas, migrations, configuration, prompts or historical artifacts change; verify existing
answering/access and document-citation scenarios.

### Response-envelope retirement lifecycle

Migrate maintained scripted responses and assertions to flat semantic calls; remove the legacy
SemanticFinalization contract, envelope decoder and response accessors from runtime/public exports.
Historical receipt JSON remains unchanged and its narrowly used read conversion moves to
repository-only evaluation tooling. Update budgeting classification and repair-analysis consumers.
No database schema, migration, configuration or prompt change. Verify current response contracts,
provider decoding, workflow and admission callers; collect historical tooling separately.

### Current operational command lifecycle

Replace the standalone background-Learning script with one maintained command for inspection,
shared identity/assimilation of held Evidence, and independent Learning. Expose the composition's
resolved config instead of reproducing its selectors. Persist resolved config, actual provider
prompts/schemas/responses and tool receipts per run. Select standalone Scientific Learning
explicitly; native continuous-pass activation remains a separately qualified behavior proposal.
Do not automatically switch reviewed real-account source imports to automatic identity. No
schema/migration changes or implicit source/model calls; inspect must work without a database.

### Finalization lifecycle

Replace the monolithic finalization body with explicit prepare/validate, apply and outcome stages.
Use one private admitted-plan record to carry already validated effects; preserve Memory,
Investigation, State and terminal-journal ordering, exception classification and repair ordinals.
Extract State-review policy and deduplicate common outcome accounting. No public contracts,
schemas, migrations, provider inputs, configuration or receipts change. Check existing finalization,
Investigation, shared-identity and crash/replay scenarios after the decomposition.

### State-admission policy separation

Extract the existing temporal-basis, source-quality/epistemic-ceiling and language/identity checks
from bind_object_states into named policies. Retain its request-local Evidence cache, exact issued
handles, registry-version checks, addition grounding reuse and add/revise/close ordering. No new
policy or public contract, migration, configuration or provider behavior; verify existing admission
and source-claim boundary tests.

### Retrieval assembly lifecycle

Both current assembly callers supply planner-scored Evidence/Proposition candidates and pass no
backend. Remove the unreachable fallback scoring branch and backend argument; make planned
candidates required. Preserve current hard filters, history expansion, ordering, result/character
budgets and authorization. This removes an accidental second ranking implementation without
changing optional vector discovery. No schemas, migration, configuration or receipts change.

### Company read/presentation lifecycle

Move reusable company snapshot/history reads into an application service parameterized by
connection, principal, company label and scope. Keep Rook tenant/date/channel presentation in the
demo adapter. Share source-field projection with the demo's public-source guard. Remove cached
company read results so current access checks run on each request; retain immutable frozen
snapshot semantics. No schema, migration, provider, question or receipt changes. Format the
frontend and isolate HTTP fetching; verify portable read/HTTP and frontend interaction checks.

### Explicit Learning recovery lifecycle

Add read-only scoped job inspection and an explicit resume operation for completed discovery with
queued/completed seeds or the existing settled timeout/protocol retry allowance. Share the existing
seed retry predicate, reject native-pass/unfinished/inflight/exhausted work, and hold the same
worker advisory lock through inspection and execution. Add migration 042 for previous failed job
results, copied atomically when reopening a job. Keep provider attempt journals unchanged and
normal polling non-retrying. Extend the current command with status/resume actions and verify
no-ingestion resume, history preservation and unsafe recovery rejection on disposable databases.

### Typed provider dispatch

Replace runtime capability discovery by string attributes and unchecked casts with narrow,
runtime-checkable protocols at the owning semantic interfaces. Preserve supported provider
selection, optional tools and wire schemas. Change provider wrappers and their direct consumers;
add no registry, configuration flag, persistence, migration or compatibility adapter. Existing
provider and native-conversation checks are the acceptance gate.

### Execution leases

Use the declared provider call timeout and the configured maximum Search/repair calls to size
semantic ownership, then size workflow ownership above it. Shared identity uses the same resolved
workflow duration. Reject explicit leases below that relationship before opening a database or
calling a provider. Preserve generation fences and existing replay behavior; introduce no renewal
thread, schema, migration or background service. Local processing receives a fixed one-minute
margin per layer; this is a lease sizing bound, not a promise about arbitrary database stalls.

### Proposition write retirement and command inventory

Reject MEMORY_EDIT at the current application composition root. Retire the four dedicated
Proposition demo/phase/batching executables, their obsolete preflight and two dedicated checks;
remove old phase aliases from the everyday Makefile. Select State unconditionally in the retained
CompanyYear command and remove its obsolete selector. Record each script's operational,
verification, research or library role in a checked-in inventory. Preserve Memory ledger schemas,
migrations, Proposition retrieval/answer authorization, and low-level contract tests: these are
existing persisted data readers and transactional primitives, not a selectable current write
architecture. Native old-model write execution is no longer a supported application selection.
No data migration, receipt rewrite, live call or public wire-schema removal is involved.

### Complete conversation usage

Measure actual authorized MCP response-body bytes after serialization (including schemas, Search
and review packets), bootstrap/schema/output bytes per physical call, and provider-reported token
usage separately. Keep unknown usage unknown; never convert receipt bytes into claimed billed
tokens. The current command enforces explicit invocation call/byte/token allowances before the
next call; each physical attempt has its own receipt. Preserve material-delivery deduplication and
per-question eligibility. No prompts, admission, persistence schemas or Learning scheduling change.

### Optional exact vector discovery work bound

Keep exact ranking within an explicit supported window instead of silently pruning candidates.
Stream database candidates in 64-row pages, authorize each page before counting it, and reject
more than 4,096 authorized historical entries before any embedding call. Cached vectors remain
incremental by text digest; a request cannot cold-embed an unbounded company history. This bounds
hydrated candidates and external work while retaining current ranking for admitted requests.
Private/future candidates do not consume the window. No approximate index, ranking heuristic,
background embedding queue or schema is added without a measured workload requiring it. The
ordinary operational command continues to select non-vector State search.
