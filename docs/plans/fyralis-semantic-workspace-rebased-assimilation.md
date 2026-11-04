# Rebased Assimilation with a Semantic Workspace

2026-09-24 integration note: selector-capable rebased execution now uses the
sparse-v1 identity wire, prompt and source-scoped lookup through the existing
shared session. Its refreshed State view includes the latest retained-handle
and owner self-reference fixes. This is provider-free integration, not a passed
live semantic/cost/latency promotion gate; Alpen v114 remains paused.

Status: implementation candidate on `codex/semantic-workspace-rebased-assimilation`, 2026-09-22.
The versioned rebased path, journal, physical-call preflight and provider-free recovery gates have
been added. Paired live semantic/cost qualification and native-path retirement remain open. The
user-paused Alpen v108 run has not been resumed. This plan implements the execution model in
`/Users/rachinkalakheti/Downloads/fyralis_assimilation_cost_latency_repair_plan.md`.
The simple paired live case currently fails the cost/latency promotion gate. Cumulative priced-token
and elapsed-time stop limits, hard-case parity and sequential transfer remain open; the native path
stays active by default.

## Outcome

Each model invocation receives the stable semantic contract, the current execution-local workspace,
currently authorized canonical context, and exact new material from the preceding action. It does
not inherit the raw earlier conversation. The host retains the full turn journal for recovery and
audit. After identity acceptance, the next invocation is rebuilt from accepted Objects, relevant
State/Goals/Investigations, trigger Evidence and unresolved needs; identity candidate cards leave
the model-facing context. The same rebasing rule applies after every later turn, not only at the
identity boundary.

Evidence, Objects, State, Goals, Investigations, Retrieval, staging, admission and publication keep
their current authority. Workspace prose is a revisable aid to reasoning and can never be a basis
for a canonical write.

## Current boundaries to reuse

- `SharedIdentityBatchRunner` in `src/fyralis/app/shared_identity_batch.py` already freezes batch
  membership and snapshot, restores accepted identity prefixes, records Searches, and passes final
  proposals through `compile_reconciliation` and the normal semantic conversation/admission path.
- `SharedIdentitySessions` in `src/fyralis/workflows/shared_identity.py` already owns the batch's
  `request_json`, `snapshot_json`, `lookups_json`, `searches_json`, `final_json` and `recovery_json`.
  Its current `record_recovery` replaces the entire JSON value, so it must be made safe for an
  additional revisioned workspace before any new writer is introduced.
- `CodexCliProvider.reconcile_identity_batch` currently keeps identity, Search, State review and
  finalization inside one native CLI invocation. Its accepted `state_ready` result already exposes
  a post-identity context delta. The CLI's structured one-shot call can be reused for fresh turns.
- `_BatchSession` supplies the existing trusted operations: identity apply/lookup, Search,
  Investigation/Goal lookup, current turn construction and issuance. `StateReviewSession` already
  supports staged drafts, digest-checked candidate amendments, selected-row reads and recovery.
  `EvidenceNavigation` already supports exact authorized range reads.
- `source_trial.py` currently freezes a physical-call ceiling based on one native session plus
  bounded repairs. Rebased mode makes one provider invocation per turn, so preflight, reservations,
  receipts and usage accounting must explicitly count those invocations.

These are the integration points. Do not create a second Search, Goal, State or admission engine.

## Small execution-local contract

Persist one versioned workspace inside the existing shared batch session's `recovery_json`:

```text
revision, digest, phase (identity | semantic), frozen snapshot/access digest,
trigger Evidence IDs and accepted Object IDs,
working account and open information needs,
pinned issued Evidence handles with exact ranges,
references to Search/read scope receipts,
current staged-draft digest and validation issues,
turn and budget counters
```

The account is small, replaceable, explicitly uncertain prose. Needs have a stable ID, question,
reason and open/satisfied/blocked status. Pins are references to issued Evidence, not copied source
bodies. Current State/Goals/Investigations are **rehydrated from existing authorized services** at
each turn, not duplicated as another truth store. The host owns structural fields and handle sets;
the model may replace only its account, needs and pin requests. Every pin or action handle must
resolve against the current issued set. A stale revision/digest is rejected.

Freeze modest per-turn character budgets for the account, needs, pinned passages and total rendered
request. If mandatory trigger or required canonical context cannot fit, stop with an explicit
budget/preflight failure and re-plan the batch. Optional material may be paged, but never silently
treated as complete. Search and exact reads remain available to recover unpinned material.

Each model response has one typed envelope:

```json
{
  "expected_revision": 4,
  "expected_digest": "...",
  "working_account": "...",
  "open_needs": [],
  "pin_requests": [],
  "actions": [{"kind": "search_memory", "arguments": {}}]
}
```

Use the existing operation payload validators. Supported actions are the existing identity apply
and lookup, Search, exact Evidence read, Goal/Investigation lookup, State stage/amend/read, and
finish using the reviewed draft digest. The host executes them; the model cannot invoke storage or
publish directly. Independent read-only actions may share one response. The current candidate
executes them in order with a separate durable result for each; concurrent database scopes are
not added without a measured need. Identity application, stage/amend and finish are sequential
barriers. Do not add a generic plugin/action framework.

## Turn construction and execution

1. Load and reauthorize the frozen batch, principal, snapshot and current workspace. If the access
   scope or entitlement version changed, invalidate the model-authored account and pins; stop or
   rebuild under a newly frozen authorized attempt. Never carry possibly revoked prose forward.
2. Build a fresh request: stable versioned instructions and action schema first; then the fixed
   task, current workspace, currently authorized State/Goal/Investigation and trigger material, and
   exact new action results. Previously delivered identity cards, old assistant text, old tool
   arguments, rejected drafts and unpinned old result bodies are absent.
3. Reserve one physical provider call, persist the request digest and turn number, then call the
   same model/reasoning configuration through a one-shot structured CLI invocation. A provider
   timeout before a recorded response may require another paid invocation, but causes no tool
   effect. The reservation remains accounted for.
4. Persist the validated response **before** executing its actions. Apply the revisioned workspace
   update and dispatch actions through the existing `_BatchSession`, `StateReviewSession` and
   `EvidenceNavigation` operations. Persist exact response/result receipts or immutable references
   and their digests before constructing the next model turn.
5. After `apply_identity_decisions` returns `state_ready`, force the identity-to-semantic rebase.
   Hydrate accepted Object IDs and relevant current State, Goals and Investigations through the
   existing `current_turn`/context-delta path. Keep the original trigger Evidence and authorized
   exact readings. Exclude unresolved identity candidate cards unless the model explicitly asks
   for an authorized read.
6. Stage and repair proposals using the existing retained draft. A local error returns its digest,
   affected source/candidate and validation issue; amendment changes only those candidates, then
   validates the entire assembled draft. Existing selected-row and full-draft reads remain escape
   hatches. Finish only with a currently valid reviewed digest; keep final trusted admission and
   atomic publication unchanged.

Model-supplied workspace prose is never cited or converted directly into State, Goal or
Investigation effects. Final per-trigger State/Goal dispositions remain explicit; an absent
disposition never means “reviewed.” Remove mechanical repetition from proposal wire format only
after measuring actual duplicated bytes and proving the same coverage and admission rules.

## Durable recovery without a new canonical subsystem

Extend the existing session `recovery_json` with a compact, revisioned workspace and append-only
turn receipts. Use a row lock and compare-and-set revision/digest for updates; change the current
whole-value `record_recovery` writer to preserve workspace fields. Store model responses and action
arguments exactly, plus result bodies or references to the existing identity, Search, range-read
and staged-draft receipts with verified digests. Full provider request/response artifacts remain
versioned audit evidence. Watch JSON size and write latency; add a child turn table only if the
measured journal cannot support the required depth.

Recovery rules:

- Request recorded but no model response: repeat that turn with a new counted physical call;
  execute no action from an absent response.
- Response recorded but action not completed: use the recorded response, not another model call.
  Existing identity commands/checkpoints and draft digests provide idempotency; read-only actions
  may rerun under fresh authorization. If an exact old result cannot be safely reconstructed,
  stop for reassessment instead of fabricating it.
- Action result recorded: reuse the receipt, advance the workspace revision once and build the next
  turn. A stale or duplicate response cannot advance twice.
- Final proposal recorded: reuse existing final/admission/outbox recovery. A completed batch replays
  with zero provider calls and no duplicate State, Goal or route effects.

Inject crashes at each boundary before live use. Do not assume the old native conversation can
resume from its implicit transcript; the new journal is the recovery authority for rebased turns.

## Delivery order and gates

### 1. Freeze control and measure the real cost curve

Use versioned clones of the paused Alpen state and a compatible **current-runtime** preflight for
both arms. Freeze the same batch membership, principal, source bytes, snapshot, model, reasoning,
retrieval, semantic policy and admission. Instrument each provider invocation's rendered request,
reported cached/uncached input, output/reasoning, elapsed time and action spans. Native CLI usage
may not expose every internal continuation; retain exact event and rendered-request evidence, and
do not infer per-turn billing where it is unavailable. Preserve old v108 receipts as historical
data, not as a causal control for changed v109/v110 prompts or changed retrieval.

Qualify the separate 24-term lexical repair on the same representative corpus with query plans,
access/cutoff checks and a frozen relevance set. The old 756-term query matched the whole corpus,
so reproducing its entire candidate population is not a useful gate; preserving relevant authorized
Evidence and honest coverage is. Keep the **same** qualified retrieval version in both workspace
comparison arms. Do not attribute a retrieval change to rebasing.

### 2. Implement the workspace and journal provider-free

Add the minimal workspace/response contracts, one CAS writer in `SharedIdentitySessions`, a turn
builder and one host action dispatcher in `SharedIdentityBatchRunner`. Reuse existing validators,
services and one-shot CLI transport. Provider-free tests cover 2-turn and synthetic 30-turn
requests: no old transcript, bounded model-facing bytes, correct pins/new material, stale-digest
rejection, authorization/revocation, all crash points and zero-call completed replay. Prove exact
source scope: a comment read is not an issue-family read, and truncation/expansion is explicit.

### 3. Wire identity-to-semantic rebase, then every-turn rebase

First prove the phase boundary without changing the model or semantic rules: accepted identity
prefix survives, candidate cards disappear, current State/Goals/Investigations and trigger Evidence
arrive. Then apply the same fresh-turn builder to every Search, read, lookup, stage and repair round.
Retain the native path as the paired control only during qualification. One `execution_mode` in a
new frozen preflight selects the path; do not silently switch an old preflight.

### 4. Make budgeting and accounting honest

Replace the native-path assumption of roughly one physical invocation per batch with a frozen
rebased-turn ceiling and a cumulative priced-token/elapsed budget. Reserve before **each** turn,
record every attempt including timeout, and report tokens/cost per trigger and per admitted
semantic change. The current `max_search_rounds <= 4` remains an explicit separate Search budget;
increase it only if hard-case evidence requires more searches. Use a generous safety ceiling rather
than a tiny normal turn limit. Exhaustion preserves the workspace as unresolved work; it must not
silently publish a no-change judgment. Keep the historical preflight schema readable and its call
accounting unchanged.

### 5. Paired live qualification and transfer

Run a small same-start-state control/candidate comparison on ambiguous identity, Goal continuation,
Search, Investigation reuse, genuine no-change, source correction and draft-repair cases. Compare
semantic equivalence, missed material changes, source-review completeness, claim strength,
citations, uncertainty, canonical effects, tool count, wall time and normalized token-priced cost.
Then run a bounded sequential clone where candidate State/Goals from one batch become the next
batch's real context. Preserve failures and never promote an arm because it is merely cheaper.

Promotion requires no material semantic, access, provenance or replay regression; no lost trigger
coverage; bounded later-turn context; and the reviewer's minimum **40% lower normalized priced cost**
and **30% lower median source-ready-to-publication latency** on the same source span. Track the
reviewer's preferred 60% cumulative-input and 50% latency targets separately. If quality fails,
repair the smallest evidenced workspace/hydration defect and rerun the affected frozen cases; if
the cost/latency gate fails, keep the native path and do not re-plan batching.

### 6. Simplify after proof

Only after sequential transfer passes: remove measured mechanical duplication in the first
proposal, regenerate phase-aware batch sizes from complete rendered request/cost data, and test a
cheaper model or lower reasoning effort as a separate variable. Retire the native shared-session
execution path only after all consumers/preflights are migrated and historical replay remains
readable. Do not introduce a generic summarizer, second reviewer, knowledge graph, new company
memory primitive or provider API rewrite for this repair.

## Lifecycle inventory

- Add: execution-local workspace/turn response contracts, a CAS journal method, fresh-turn
  builder/dispatcher, explicit scope receipts where absent, per-turn usage and crash tests.
- Modify: shared batch orchestration, one-shot CLI adapter, session recovery writer, versioned
  preflight/call reservations/receipts, and only the necessary source-review wire duplication.
- Supersede: implicit native transcript as working memory for newly qualified rebased batches.
- Retire later: native shared-session execution only after paired and sequential gates, with owner
  `SharedIdentityBatchRunner` and exact cleanup gate above.
- Delete now: no canonical schema or existing authority path. Remove accidental duplicate context
  carriage as each rebase is proven, rather than keeping two active prompt assemblers in rebased
  mode.
- Preserve: Evidence and all canonical admission/persistence, historical migrations and receipts,
  old preflight readability, the paused v108 database and worker state, and the native control lane
  until promotion.
- Defer: a dedicated turn table, transport replacement, embedding redesign, model downgrade and
  batch-size change until the named evidence above justifies each.

No live Alpen bulk continuation is part of this plan. Its paused status survives planning and
qualification work on isolated clones.
