# Assimilation simplified to cheap drafts and one atomic publication

## Result

The current atomic assimilation path no longer rehearses the full identity/State/Goal writer
while staging or amending a draft. It maintains one unpublished proposal, checks cheap input
and source prerequisites, and executes the existing canonical admission/publication transaction
only after the author finishes. A genuinely rejected canonical proposal still uses the existing
bounded correcting author; no independent reviewer or replacement repair worker is added.

The native author now finishes with `result:{done:true}`. Existing host-owned short references
and current-candidate amendments are preserved. The host owns bookkeeping; internal draft identity
depends on proposal content, not the entire changing read context. Reading another original does
not edit the proposal or force another rehearsal. Current normalization and canonical authority
checks remain decisive.

This implements [the scoped plan](../plans/assimilation-single-admission-20261028.md) and the
[causal findings](alpen-digest-latency-investigation-20261028.md). Original/stopped/paused Alpen
data, frozen runtimes and budgets remain unchanged. There were no model or company API calls.

## What was removed and preserved

Removed from active runtime:

- `_preview_atomic_native` and its full writer/rollback/reconstruction path.
- `_AtomicJointPrepared`, the deliberate exception used to roll back successful rehearsals.
- The writer's `preview` mode and preview-only `persist_recovery` switches.
- The rehearsal-only `settle_native_roots` helper.
- Finalization's copied shadow draft, context refresh and changed expected digest.
- Redundant post-rehearsal reads in author/correction validation callbacks.

The former preview callback signature remains the provider's existing `validate_atomic_joint`
seam, wired exclusively to `_check_atomic_native`. That check shares the identity wire decoder,
existing State Evidence normalization and Goal parsing. It performs no canonical writes. Unknown
or wrong-kind references get their existing precise row paths. New local Objects still undergo
identity-dependent parsing and fresh checks in the real writer; no provisional identity is granted
canonical authority by staging.

Preserved: `_admit_atomic_native`, atomic identity/State/Goal/inquiry publication, current source
and permission checks, saved proposals, valid sibling decisions, rollback and current-registry
fences, accepted-output reuse, lost-ack recovery, cold receipt replay and all historical evidence.
The generic explicit-digest component interface remains for its current callers and old readers;
it follows the same content-identity law and does not create a second writer or approval system.
Explicit stale tokens still reject. Pending restored drafts still require current revalidation.

Current commands are `shared-identity-batch-v35-single-admission` with
`native-subject-state-v4-single-admission`. Completed v34/v3, v34/v2 and scripted v34 commands,
plus earlier known commands, replay through current authority checks. Pending old semantics
stop before claim/provider dispatch and require explicit reassessment. Historical rows are not
rewritten. Existing batched metadata lookup preserves compatibility without per-version queries.

No schema, migration, dependency, frontend, persistent cache, background job, feature flag,
provider connection, production allowance or human-pause policy was added or changed.

## Existing machinery now does bounded work

`IdentityContextReader.read` materializes the requested family/reference candidates before
executing its unchanged visibility predicates. It checks current permissions on that scoped
set every time. A density witness contains 3,214 unrelated native references and evaluates the
authority predicates on exactly four relevant family rows, including merged references. Private
and future support, revocation/restoration and public-trigger nonflow remain covered. Removing
the scope barrier preserves output but fails the evaluated-work assertion.

Existing raw State preparation now treats `budget_report` as current delivery accounting rather
than an immutable State dependency. The real lookup/bootstrap producer changes its receipt while
hydrating only the added owner's State; fresh and reused turn/raw snapshot/report are exact and
the old preparation stays unchanged. Mixed create-plus-match can use the existing fresh-creation
route, guarded by actual registry watermarks and exact fresh metadata/State checks. No second
cache or authority shortcut was introduced.

Cheap Evidence and Goal reference failures precede writers. The combined three-Goal case
separately proves strict short-reference refusal and an issued wrong-kind reference rejected by
draft checks; correction preserves the other decisions and publishes exact participants/support.
This closes an observed cheap-Goal-check gap exposed while removing full rehearsals.

## Executed proof

The native full-flow witness traverses actual Codex provider assembly, registered MCP tools,
current decoding, draft correction/amendments, source reads, canonical publication and two cold
provider-forbidden replays. Model decisions are scripted; the non-model system is real.

Its production-shaped synthetic case has 30 sources, 3,121 prior State entries, two Searches,
real lookup accounting growth, mixed discovery, new identity and a Goal revision. The primary
terminal uses `done:true` after a later original read. It records:

| Complete synthetic operation | Result |
|---|---:|
| Wall time, including startup/tools/publication; no model inference | 11.568s |
| SQL executions | 4,899 |
| Full cold State preparations | 1 |
| Incremental extensions | 3 |
| Canonical publications / identity batch applies / State writes | 1 / 1 / 1 |
| Individual source identity applications | 30 |
| Identity/State writers while staging, amending or reading later originals | 0 |
| Cold completed replays | 2, no extra writes/provider calls |

The fixture now enforces total time below 45s and SQL at most 5,500, alongside primitive work
limits and exact stored content. Those are bounds for this synthetic operation, not proof of
Alpen's real-data 45-second target. The 542 source/script/helper/test fingerprints stayed identical
during its primary protocol proof. Receipt: `artifacts/assimilation-core-primary-done-20261028.xml`
and its before/after custody maps.

Additional affected proof covers:

- Same-contact cheap rejection → explicit correction → accepted draft → late original → terminal.
- Genuine late existing State discovered by real admission → rollback → one existing correcting
  author contact → precise State revision → cold replay, within two contacts and no reviewer.
- Fault before publication, fault/lost acknowledgement after committed publication, exact cold
  recovery, current source withdrawal and restoration, and same-value canonical invalidation.
- Corrected Goal withdrawal, preserved valid State and Goal siblings, roles and support history.
- Disabled preparation-reuse and duplicate accepted-output-load mutations: publication/replay
  still succeeds, then the work gate rejects the regression.
- Recovery writes inside the actual transaction roll back with writers; durable restore and
  correction succeed afterward. The removed skip-recovery flag is not needed for that proof.
- Current/historical command compatibility and refusal of pending old semantics.

Exact receipts and deduplicated outcomes are in the task's `proof-closeout.json`. Failed receipts
are preserved: stale v34 expectations, old raw-ID fixture choices, old context-rotation assertions,
the missing cheap Goal precheck and a census initially counting seed setup all have explicit
corrections. Invalid test selector/collection attempts are recorded as failed commands, not passes.
Scoped types, Ruff, architecture, contract snapshot and consolidation checks are recorded separately.

## Gate preservation and historical lesson

All 40 preceding consolidation obligations, including the concurrently arriving independent
host-owned author references, remain. A 41st obligation binds one-publication drafts, late-read
identity, current rights, exact context reuse and reference-query evaluated work. Removed private
implementations and changed assertions have explicit old/new mappings in
`artifacts/assimilation-single-admission-20261028/gate-assertion-mapping.json`.
`make test-assimilation-single-admission` declares the focused affected paths. Static gate checks
test/implementation existence and retained assertions; executed XMLs supply actual proof.

September 21's context-bound-digest assumption and September 28's context-stabilization repair
left a permitted later read capable of invalidating an unchanged proposal. This change deliberately
supersedes that assumption: the draft names changes; fresh current admission owns authority. The
new late-read/native and no-staging-writer checks make that distinction executable rather than
adding another stabilization or repair layer.

## Custody and practical limits

Fresh server-read-only comparisons preserve 97 table scopes across original, stopped and both
paused databases. All 2,628 earlier frozen/qualification files, the 713-file failed candidate,
14 original accounting files and 741 prior live compact artifacts match. Protected consumers
are empty at closeout. No full Alpen copy or new allowance was created. Synthetic owned test
databases retire through existing exact-OID/zero-client fixture cleanup.

The optional saved-Alpen adapter under the task artifact directory was prepared and checked
offline only. It is not runtime wiring, an executed test, a new run, or a latency result. No new
frozen candidate was promoted. Real-model behavior, actual Alpen completion and total real-data
host time below 45s remain unqualified. Mechanical checks do not establish semantic completeness.

Current/Journey/Learnings and the material decision record are updated. Historical reports,
migrations, failed bundles and receipts remain. TODO has no new deferral agreement to record.
