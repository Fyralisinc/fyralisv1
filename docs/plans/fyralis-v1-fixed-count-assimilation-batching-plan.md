# Fyralis v1 fixed-count assimilation batching plan

**Status:** implemented provider-free and bounded live-assay proven on 2026-08-12

## Objective

Reduce semantic-model calls and let signals that arrive together share one frozen context, while
preserving immutable Evidence, trusted admission, atomic Memory writes, durable recovery and a
small policy seam for future batching strategies.

This plan applies only to initial `ASSIMILATE` routes. Source revision and identity reconciliation
retain their target-exact workflows because they have different correctness and settlement rules.

## Accepted behavior

- `FixedCountBatchPolicy(N)` waits until N ordered ASSIMILATE events are claimable.
- `N - 1` events remain pending and cause no Retrieval or model call.
- An explicit `drain=True` may claim the final nonempty partial batch; ordinary operation never
  flushes a partial batch implicitly.
- Batch size defaults to one, so existing singleton deployments retain their behavior.
- Composition accepts either `assimilation_batch_size=N` or a caller-supplied
  `AssimilationBatchPolicy`, but not conflicting settings.
- The current fixed policy accepts `1 <= N <= 100`, matching the bounded outbox claim contract.

## Authority and transaction boundaries

1. The Evidence outbox selects events by `(created_at, event_id)` and atomically claims either the
   requested minimum or none.
2. One short-transaction tenant lease prevents two batch coordinators from semantically processing
   the same tenant concurrently. Tenants remain independent and may run concurrently.
3. Before Retrieval or any model call, `workflow_assimilation.batches` and `batch_members` record
   immutable ordered membership, policy identity, target size and input/configuration digests.
4. One batch attempt receives one semantic run ID and one frozen Retrieval snapshot.
5. Retrieval exposes every member as an issued trigger Evidence handle under that snapshot. It
   generates trigger-local Object pathways instead of incorrectly requiring every trigger Object
   to intersect one candidate.
6. The Semantic Loop returns one complete, order-independent finalization. Trusted Admission binds
   all citations and the Memory Ledger applies one atomic `MemoryEditBatch`.
7. The workflow records the terminal outcome before atomically acknowledging every outbox member.
   A crash after semantic commit replays the journal and batch receipt without duplicating Memory.

No database session is held across Retrieval, provider work or Memory application. Durable leases,
digests, attempt generations and the semantic journal provide the recovery boundary.

## Semantic contract

- `ContextTrigger.evidence_handles` and `BootstrapRequest.trigger_evidence_ids` are plural for
  assimilation. Singular compatibility accessors remain for reconciliation and existing callers.
- Every successful assimilation outcome includes one `TriggerAccounting` row per batch member:
  `contributed`, `no_change` or `abstained`.
- A write marks a trigger as contributed only when its canonical Evidence ID appears in the bound
  atomic edit set. No-change and abstain outcomes account for every trigger directly.
- In plural-trigger runs, `same_as` must name the exact trigger Evidence handles. All cited triggers
  from the target's source-item lineage bind one Replace; all independent triggers bind one Support;
  mixed replacement and corroboration provenance is rejected atomically.
- Within-batch edits are an unordered final state. A finalization cannot depend on a Proposition
  created earlier in the same finalization because only issued pre-run Proposition handles are
  mutable targets.

## Configurable semantic width

The trusted `MemoryEditBatch` contract now enforces only structural invariants: nonempty edits,
unique targets, unique IDs and nonduplicate remember semantics. Policy limits live in
`SemanticExecutionConfig`:

- `max_actions_per_finalization` defaults to 16 with no hard upper ceiling;
- `max_evidence_references_per_finalization` defaults to 64;
- `max_basis_evidence_per_action` defaults to 8.

The prompt declares the selected budgets and the runtime validates the canonically bound batch
before Memory commit. This keeps provider schema, trusted policy and commit width aligned while
allowing an operator to raise 16 explicitly.

## Storage

Migration `workflow_assimilation/002_batches.sql` owns:

- `tenant_leases` for session-free per-tenant serialization;
- `batches` for policy/configuration identity and terminal state;
- `batch_members` for immutable ordered event/Evidence membership;
- `batch_attempts` for retry generation, frozen Retrieval snapshot and exact outcome.

The original singleton job tables and APIs remain intact for default-size compatibility. Plural
batches use the batch-native tables and status reader.

## Durable partial-batch recovery correction

The CompanyYear v2 live run exposed one missing recovery rule after this plan's initial proof. A
retryable partial batch retained immutable membership, but a later generic outbox claim could mix
those members with fresh eligible events. Recovery now runs before new formation:

- under the per-tenant coordinator lease, find the oldest durable batch with any unpublished
  member;
- reclaim its complete ordered event-ID set through one all-or-none exact outbox claim;
- process or terminally acknowledge that exact batch;
- invoke the configured batching policy only when no durable membership requires recovery.

PostgreSQL proof includes fresh arrivals alongside both a retryable partial batch and a
terminal-before-ack partial batch. This correction does not change fixed-count formation, partial
drain policy or provider semantics; it makes the already-declared durable membership boundary
authoritative during retry and crash replay.

## Long-document bootstrap capacity correction

The monitored CompanyYear v3 run exposed that fixed count and initial Retrieval capacity were
configured independently: one 13,840-character document section plus seventeen ordinary peers
exceeded the implicit 20,000-character mandatory-context budget. The correction keeps batching and
Retrieval simple and explicit:

- `SemanticExecutionConfig.bootstrap_max_characters` governs initial mandatory context;
- `search_max_characters` continues to govern each optional Search delta independently;
- assimilation, reconciliation and Question Answering pass the selected initial limit to Retrieval;
- CompanyYear declares 40,000 characters, above the measured 20,666-character maximum batch content
  plus canonical closure in the frozen open corpus;
- an input still beyond the selected limit terminates once as `mandatory_trigger_set_too_large`
  instead of retrying an unchanged policy violation.

PostgreSQL proof covers a batch exposing more than 20,000 Evidence characters to the semantic model
and a true overflow that makes zero provider calls and records exactly one failed attempt. Cost-aware
batch splitting remains a later option only if a qualified workload exceeds the explicit hard bound.

## Extension seam

A future policy implements only:

- stable `policy_id`;
- declared `target_size`;
- `claim(remaining_capacity, drain) -> BatchClaim | None`.

The durable store, exact outbox claim, Retrieval, Semantic Loop, accounting, Memory transaction and
acknowledgement logic do not depend on how that decision is made. Time windows, source affinity or
adaptive cost policies can therefore replace fixed count without changing authority boundaries.

## Provider-free proof

Required regressions cover:

- N-minus-one wait with zero model calls;
- Nth-member formation with ordered durable membership;
- one plural Retrieval snapshot, one semantic request and one atomic Memory commit;
- explicit partial drain;
- exact per-trigger accounting;
- explicit plural `same_as` admission;
- a configured 17-action finalization;
- migration replay, contract snapshot, lint, typecheck, architecture and repository tests.

This proof does not qualify live-model semantic quality, production throughput, a non-fixed policy
or deployment. Any live run remains separately authorized and capped.

## Search-context cost control follow-up

The first authorized ten-by-twenty live assay completed correctly but used twelve discretionary
Searches, so ten batch commits still required twenty-two physical model calls. The follow-up keeps
Search and repair available while reducing avoidable repeated context:

- canonical `SearchResultBundle` values remain complete inside Retrieval, exposure and the durable
  journal;
- the stateless model receives a separate `SemanticSearchResult` projection containing only records
  not already issued by the initial context or an earlier Search, plus minimal per-need coverage;
- issued-handle validation, mutable-target closure and trusted exposure accumulate over the initial
  context and every compact delta;
- Search result and character budgets are explicit `SemanticExecutionConfig` policy with defaults
  of 20 results and 20,000 characters; the bounded live assay selected 5 and 5,000;
- trusted instructions direct the model to Search only for a specific unresolved information need,
  not generic absence or completeness confirmation;
- evaluation accounting separately records the exact serialized semantic request and the exact
  provider-rendered prompt for every physical call.

Provider-free proof includes genuine PostgreSQL two-Search processing of a twenty-signal batch,
the deterministic ten-by-twenty receipt/audit path and the full I0-I10 gate. The separately
authorized `gpt-5.6-sol` comparison completed all ten batches in twelve calls: ten finalizations,
two Searches and zero repairs. All 200 Remember actions, Object bindings, basis signals and current
Propositions passed the semantic audit. Serialized semantic-request characters fell 76.32% from
the earlier receipt; exact rendered-prompt measurement is available only for the new run, so it is
not presented as an apples-to-apples provider-token reduction.
