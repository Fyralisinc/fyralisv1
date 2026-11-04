# Goal gap backend implementation — 2026-09-16

Status: implemented and bounded qualification completed; no production activation.

Candidate: isolated `codex/goal-layer` worktree, based on local main `17783168` plus the preserved
Goal implementation. Final source bytes are recorded in
`artifacts/goal-gap-final-20260916-03/source-sha256.json`. Broad regression proof predates two narrow
native-provider repairs, whose focused evidence is recorded separately below. No production deployment, original company
database migration, UI, or outbound messaging is part of this change.

## Delivered behavior

A Goal's gap is a cited, released assessment of an exact GoalVersion. It is not a canonical world
entity or a permanent Investigation. Independent principal/access views have immutable assessment
history, a latest pointer, separate freshness/refresh status, exact commands and frozen Question runs.
A new Goal commits immediately; gap inference runs independently for explicitly authorized scopes.

The application uses ordinary selected-Goal Question answering and actual Search. Successful release
captures all model-visible inputs, including uncited originals, source descriptors, Goal history,
State references and inquiry working sources. Both initial and cached release reauthorize this
closure. Current/frozen document permissions also apply to Inquiry lookup, activation, writes,
Learning consumers and saved activation recovery.

The model may propose at most three supporting inquiries and an Evidence-grounded future review
hint. QA remains read-only. Separate application admission validates the whole group against the
pre-write catalog, then atomically publishes inquiries and the root assessment. Rejected proposals
have a durable independent receipt. Existing Investigation progress/resolution remains authoritative;
omission from a later root does not falsely resolve an inquiry.

The independent worker handles exact change delivery, bounded current-head bootstrap, justified time
boundaries and coalesced refreshes. Reverse watches cover known sources and owner/grounded Objects,
allowing discovery beyond the previous question set. Changes include observed/synthesized State,
support-only updates, source and document revisions/grants, identity changes, Goal changes, Inquiry
progress and actual workflow processing completion. It does not consume other outbox acknowledgements
or change the five-batch Learning cadence.

Publication checks the current Goal head/status, lease, predecessor and generation. Newly learned
watches catch up changes invisible in the pre-bootstrap PostgreSQL transaction snapshot, including
already-dispatched and late-committing changes. Short ordered routing locks close registration races;
current authorization is checked before a change can affect public staleness. Model calls occur
outside these transactions. Indeterminate inference is recorded without automatic replay.

The authenticated ASGI API provides Goal/gap reads, history, queued refresh, status, explicit recovery,
factual clarification and expected-version intent revision. Factual replies are exact original
Evidence queued for normal ingestion; their source is ineligible as Goal intent support during later
assimilation. Revision uses a distinct owner-authorized declaration path. See [usage](goal-gap-usage.md).

## Evidence and boundaries

- Live core: four cases passed in eight physical calls, with four actual Searches and no repairs.
  These used guided identity/State fixtures and are not an ingestion proof. See the immutable
  `artifacts/goal-gap-core-20260916-01` receipts and [core report](goal-gap-core-20260916.md).
- Storage/worker: 35 focused PostgreSQL tests passed, including publication/replay/fencing,
  transaction rollback, late commit, scope privacy, current-head fairness, workflow completion,
  document grants and dynamic watch catch-up. See [storage report](goal-gap-storage-worker-20260916.md).
- Human and release boundaries: focused tests cover exact source attribution/replay, malicious
  intent-changing clarification, separate revision authority, uncited/private inputs and saved Inquiry
  authorization after revocation. Root's 35 combined API/inquiry/clarification tests passed after the
  MVCC wiring; the final full suite is the combined-candidate gate.
- Final static gates passed: Ruff, formatting, mypy, architecture and public contracts.
- The first integrated live attempt failed semantic review: “no launch is approved” became
  “Atlas had not launched.” Actual Search and inquiry admission worked, but the unsupported negative
  outcome fails the gate. The next source call was interrupted; four physical calls were consumed,
  twelve of the overall twenty-four-call campaign including G1. Original receipts and the isolated
  database remain preserved under `artifacts/goal-gap-integrated-20260916-01`.
- The repaired initial answer passed independent review in attempt 02. Follow-up native assimilation
  then exposed a preexisting draft-review validation defect: a settled draft included
  `investigation_assessment` when `OPEN_INVESTIGATION` was absent. The final strict parser rejected
  it. The raw `result/reviewed_draft` envelope was valid; this was not an envelope alias problem.
  Four calls were consumed; total campaign usage reached sixteen of twenty-four. Resolution and
  automatic-refresh live qualification remained incomplete in that attempt. Its receipts are
  preserved under `artifacts/goal-gap-integrated-20260916-02`.
- Broad final-02 regression: 2,160 cases exercised across three disjoint shards; 2,159 passed.
  The single query-plan fixture failure depended on cluster-wide xmin under concurrent tests.
  Its test-only old-history setup was corrected, and the plan plus two genuine MVCC cases passed.
  No query, index, or runtime logic changed for that correction.
- Subsequent native draft shape/guidance and actual `ih_` handle-schema repairs passed 70 focused
  checks. The final-03 agent execution record preserves exact command, result and provenance; this
  is not represented as another full-suite run. Final lint, formatting, types, architecture, public
  contracts and installed-wheel checks pass. Frontend checks passed with unchanged frontend bytes.
- Final integrated attempt 03 passed mechanical and independent semantic review in six physical
  calls. Actual normalization/automatic identity/assimilation created the Goal and State; Search
  discovered and cited omitted pending Procurement Evidence. Three supporting inquiries were
  admitted, two resolved through ordinary follow-up assimilation, and the occurrence question
  remained open. One automatic refresh published a second current assessment, reused the remaining
  inquiry and removed the obsolete October 2 timer. Recovery and final source/refresh replay used
  zero additional calls. Goal intent, forecast, promise, readiness and actual occurrence stayed
  distinct. See `artifacts/goal-gap-integrated-20260916-03/results.json`, both adjudications and
  `root-final-adjudication.json`; final source drift is empty.
- Campaign total: 22 of 24 authorized physical calls, including failed/interrupted attempts; two
  unused. Final successful attempt: 401,747 input (273,152 cached) and 13,460 output tokens,
  346.48 seconds including manual review. This qualifies one frozen synthetic end-to-end story,
  not arbitrary live quality, real-account source connectors, production operation or scale.

The intermediate `artifacts/goal-gap-integration-20260916-01` run is deliberately not a final gate.
It caught table-shape assumptions in processing triggers, stale migration counts/contracts, and an
already loaded clarification self-deadlock while parallel implementation was changing. Its failures
are preserved. Fresh repaired-path tests passed after the fixes. No historical receipt was rewritten.

## Scale and operational limits

EXPLAIN showed that anti-joining acknowledged immutable receipts rescans retained history even for
an empty poll. The indexed pending delivery projection avoids that. A separate catch-up plan prunes
16,384 old matching changes and examines 1,027 recent changes to find three matches; recent unrelated
volume can still affect cost. These are query-plan proofs, not production throughput measurements.

Projection triggers also record mutations for tenants without active views. Naively skipping those
writes loses changes that commit across first-view registration. This deliberate storage/write cost
and queue retention require operational measurement before a broad rollout; there is no automatic
purge of historical receipts or claim of indefinite storage bounds.

Inquiry admission retains the full input visibility closure under the existing eight-original seed
limit. Larger closures reject the proposal group without losing the root. Clarification denies source
scopes relying on named-document-only grants that the existing Evidence AccessLabel cannot preserve.
Watch catch-up is bounded to 1,024 matching changes; overflow fails closed and requires a fresh request
after pending delivery is drained. These limits are explicit, not silent truncation or broader access.

## Lifecycle accounting

Added: released-answer receipts, operational view/refresh/assessment/watch/delivery records, inquiry
admission receipts, refresh and clarification services, HTTP routes, independent worker, CLI action,
provider metadata contracts, tests and qualification harnesses. Five forward migrations bring the
candidate from 85 to 90 migrations; the populated upgrade preserves existing Goal JSON.

Modified: the one QA release path, Inquiry authorization consumers, Goal source admission,
composition/public exports, provider schema for explicitly enabled gap requests, operational command,
contract snapshot and the current records. Existing declaration creation, State/Goal history,
ordinary QA output, ingestion ownership, canonical source storage and Learning cadence are preserved.

Removed now: no preexisting canonical schema or historical artifact. Superseded: the initial
internal gap guidance marker v1 is replaced by v2 in all active producers/consumers; original v1
receipts retain their saved instructions. Native review now rejects unrepresentable response fields
before settlement; no permissive alternate terminal parser or legacy handle schema remains. The temporary evaluation wrapper
is not used by runtime; production service owns its proven guidance. Reproduction scripts remain
outside the installed product. There is no dual writer, old gap path, generic Question graph, recursive
question scheduler, or compatibility flag awaiting removal. The optional internal gap metadata mode
selects this request contract while preserving ordinary QA.

The low-level Investigation writer retains its existing trusted nondocument-call compatibility;
all active production callers now provide principal/snapshot, and missing-principal document-backed
operations fail closed. A breaking public-signature cleanup is unnecessary for this feature.

Final producer/consumer inventory is saved in
`artifacts/goal-gap-final-20260916-03/consumer-scan.txt` and summarized by
[the consumer audit](goal-gap-consumer-audit.md). No deployed worker is enabled automatically.

## Record updates

The approved plan, current position, journey, decisions and reusable lessons were updated with
meaningful boundaries and failure evidence. Consumer audit, usage, storage/core and implementation
reports carry the actual proof. Existing todo.md release exclusions remain; no additional postponed
implementation or temporary cleanup was agreed. No empty TODO or history rewrite was introduced.
