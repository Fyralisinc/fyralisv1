# System soundness audit — 2026-09-21

## Verdict and scope

The implementation has substantial working safeguards, but it is not yet sound enough to resume broad Alpen processing on the strength of passing component tests. The main weaknesses are at boundaries: validation versus freezing, domain publication versus run completion, workflow ownership versus actual writes, and partial results versus reported success.

This is a read-only runtime audit. No runtime code, migration, prompt, operational database, automation, or model configuration was changed. No live model calls were made. Tests used disposable PostgreSQL databases; the company database was queried in a read-only transaction. Audit files are the only intentional additions.

The active checkout is `codex/alpen-performance-reliability`, HEAD `78e1045459685251a01344c5b675e7c66ec3793c`, with extensive uncommitted and concurrent work. HEAD alone does not identify the audited implementation. The companion manifest records file hashes at closeout, not an isolated immutable checkout taken before inspection. Changes outside this turn must not be attributed to this audit.

“Every possible state” cannot be established by a finite test run. This report inventories the modeled state families, examines important combinations, and separates demonstrated defects, structural risks, and remaining qualification. It is not a complete security, deployment, performance, or live semantic-quality certification.

## Findings

### F1 — High: different ingestion paths settle the same failures differently

**Confirmed implementation mismatch.** `app/shared_identity_batch.py:164-313` claims routes and starts a durable batch, then performs bootstrap, identity reconciliation, compilation, and publication. Its outer `finally` releases routes and the tenant lease, but there is no matching failure settlement for exceptions before `record_outcome`.

By contrast, `workflows/ingest.py:610-749` explicitly classifies bootstrap, preflight, memory conflict, and semantic failures into terminal or retryable outcomes. An exception in the shared path can therefore leave a durable `running` batch with no active owner even when the process exited normally through an exception. A crash is a different case and legitimately requires lease-based recovery.

Existing shared-flow tests demonstrate useful checkpoint replay; they do not make these two failure contracts equivalent. A retryable workflow attempt also has a different semantic run ID, while the shared session is keyed by batch and rejects a saved snapshot from another attempt (`shared_identity_batch.py:211-219`). That refusal protects provenance, but it means “retryable” is not by itself an executable recovery instruction for this path.

**Repair boundary:** settle typed failures in the existing shared coordinator using the existing workflow status policy. Explicitly distinguish same-attempt continuation, new-attempt retry, and reviewed reassessment. Preserve original session and failure receipts; do not reset statuses or copy old outputs under a new contract.

**Gate:** inject bootstrap overflow/unavailability, provider timeout, parse failure, host abort, and interruption at each existing checkpoint. Assert durable status, released ownership, surviving effects, and the exact legal next operation. Cover both ingestion entry points.

### F2 — High: partial domain publication can disappear from a failure outcome

**Runtime sequence reproduced with fake stores; database crash/concurrency qualification still required.** `semantic_loop/runtime.py:2221-2279` publishes investigation effects before Object State. The investigation store uses its own transaction (`investigations.py:933-959`). If the subsequent State write raises `ObjectLocalStateConflict`, the runtime raises `object_state_changed`. `_apply_response` marks a retryable terminal result, and `_failed` constructs an outcome without the earlier effect receipt (`runtime.py:1199-1208,2966-2993`).

The audit probe executed the real `_apply_finalization` with injected stores and observed:

1. Investigation effects applied.
2. State publication conflicted.
3. Retryable exception returned without receipts.

This does not prove that Alpen encountered this sequence. It proves the control-flow gap; the store transaction boundaries explain why it matters. Same-run idempotency in the investigation store is valuable, but does not by itself make a newly allocated retry attempt account for prior effects.

**Repair boundary:** make partial publication recoverable and visible. First prove the failure in disposable PostgreSQL. Then choose the smallest solution consistent with intentional partial success: either atomic publication for the required group, or durable component receipts and continuation of an admitted publication plan. Do not introduce a generic transaction framework. Do not turn an already published effect into a purported no-write failure.

**Gate:** faults after each domain commit and before journal terminality, including a concurrent State conflict and changed authorization. Verify no hidden effects, duplicate effects, or unaccounted new-run retries.

### F3 — High: semantically partial results are reported as success

**Confirmed by implementation and a passing existing regression.** `test_catalog_concurrency_rejects_goal_after_state_and_replays_durable_rejection` demonstrates that State can publish, Goal publication can be rejected, and the result is `COMPLETED_WITH_WRITES` with `goal_rejection`. This is useful intentional behavior: independent valid State should not necessarily be discarded.

However, `app/source_trial.py:2078-2083` and `app/company_sources.py:167-171` count that disposition as `semantic_successful_batches` without inspecting Goal rejection. The source-status batch rows omit rejection details. The canary stopping condition checks failed/retryable/abstained counts, not partial Goal rejection. A company flow can therefore pass its reported success gate with an unfulfilled Goal operation.

The older abstention problem has been partly addressed: current company receipts separate abstention and reject it as canary success. Keep that repair. Workflow `COMPLETE` still includes abstention by design (`workflows/outcomes.py`), so it must continue to mean terminal execution, not complete understanding.

**Repair boundary:** retain the existing detailed semantic outcome as authority. Expose and gate partial results in company receipts and their active consumers. Do not invent a second truth store or require every successful batch to create a Goal.

**Gate:** State + rejected Goal, inquiry-only success, justified no-change, abstention, and unresolved failure must have distinguishable operational summaries and continuation decisions.

### F4 — High: expiry permits another owner, but shared-session writes are not lease-fenced

**Confirmed structural gap; stale-worker interleaving not reproduced in this audit.** `workflows/batch_store.py:180-212` increments and returns a lease generation from SQL, then reduces it to a boolean. That generation is not supplied to shared-session writes. `workflows/shared_identity.py:82-110` saves searches/recovery/final data without an owner or generation check. The shared coordinator's `fence()` checks registry version, not lease ownership (`shared_identity_batch.py:368-375`).

Long leases and identity registry checks reduce exposure but do not establish the invariant that a worker which lost ownership cannot write. A stalled process can outlive a lease without changing the object registry. A new owner and the resumed stale process then have no session-write fencing token to distinguish them. Semantic journal leases protect a later phase, not every earlier shared-session mutation.

**Repair boundary:** carry existing ownership/generation through the writes that rely on single ownership and enforce it in the write transaction. Renewal alone is insufficient. Audit ordinary batch settlement too; `_settle` currently verifies run identity/status rather than tenant ownership.

**Gate:** pause owner A, expire its lease, claim with B, then resume A. A must fail before shared-session, identity, canonical, or workflow mutation. Test release by the old owner does not release B.

### F5 — High: review acceptance is weaker than final admission

**Confirmed late failure; the full set of validator differences remains to be enumerated.** Native staging contains selected early Goal checks and an Investigation-handle check (`providers/state_review_session.py:116-158`). Canonical compilation and admission still happen later in the shared flow. The actual last Alpen attempt failed twice at `semantic_repair[6]|call_6:ambiguous_object[bridge]`, ending `semantic_repair_exhausted`.

The saved repair qualified the term as what the source labeled a bridge chart. Admission still detected an ambiguous canonical object. This establishes that a staged proposal reached a later grounding failure and the available repair did not resolve it; it does not establish that the underlying ambiguity rule should simply be removed. Grounding rejects ambiguous mentions in `semantic_loop/admission.py:295-319`; constrained reference repair preserves the operation shape while allowing prose changes (`runtime.py:4767-4787`).

Repeated additions of one-off prechecks leave the two validation surfaces able to diverge. This is the broader issue behind several earlier canary failures.

**Repair boundary:** inventory every final admission predicate and classify it as (a) deterministically checkable before freeze, (b) dependent on publication-time concurrency/access, or (c) semantic/model judgment. Reuse canonical deterministic validation before freezing. Keep publication-time checks. For every repairable error, prove that the permitted replacement can actually satisfy the failed predicate; otherwise return a host-owned rejection rather than spending a model repair.

**Gate:** ambiguous/generic labels, unissued handles, reuse-only inquiry IDs, incomplete novelty catalogs, unsupported Goal links, changed source visibility, and context overflow. Preserve positive cases and valid sibling changes.

### F6 — Medium: call ceilings do not bound cumulative recovery spending

**Confirmed accounting scope, not a claim that the existing invocation limit is broken.** Each company invocation creates a new provider with empty records and a new selected-batch call ceiling (`app/source_trial.py:1910-1933`; `providers/company_trial.py:31,79-147`). Prior invocations are not debited automatically. One physical CLI process can contain multiple model turns; its final observed usage is accumulated, but the initial prompt-character check is not a total conversation-token limit.

The preserved v9 receipt illustrates the distinction: two physical calls reported 421,380 input tokens, including 288,640 cached input tokens, and produced no State effects. Cached input is a subset, not an additional total. This receipt proves that attempt's usage only; it is not an aggregate recovery-cost analysis.

**Repair boundary:** retain physical-call limits, but name their invocation scope accurately. For a user-approved aggregate recovery budget, persist reservations/debits at the existing orchestration boundary across resumes. Track completed-turn usage and unknown usage on interrupted calls honestly. Do not claim an exact provider-token ceiling if the transport cannot enforce one during an in-flight turn.

**Gate:** resume after successful/failed/interrupted calls, unknown usage, and budget exhaustion before another call. Separate physical processes, provider turns, reported tokens, cached tokens, estimates, and elapsed time.

### F7 — Medium: architecture guard fails on the current checkout

**Executed failure: four violations.** `scripts/check_architecture.py` reports:

- `app/source_trial.py:63` imports a providers implementation instead of its public package.
- `providers/learning_material.py:8` imports retrieval outside the permitted dependency graph.
- `providers/codex_search_mcp.py:29` imports retrieval and its internal errors module: two violations.

The last import came from my earlier host-abort repair. Local focused checks were insufficient; that change should also have passed the architecture gate. The other violations are present in the shared checkout; this audit does not attribute their authorship.

**Repair boundary:** translate retrieval failures into the existing provider-facing host-defect contract at composition/callback boundaries and restore public imports. Inspect the Learning adapter requirement before moving its dependency. Do not weaken the architecture rules solely to make the check green.

**Gate:** architecture check plus the existing host-abort and provider callback tests.

## State and transition coverage

These are the meaningful state families and interactions to qualify, not an assertion that every cross-product has been tested.

| Area | States / transitions | Audit evidence and remaining boundary |
|---|---|---|
| Evidence intake | new, duplicate, revised, identity-held, ready; pending → processing → published | Route types and exact membership consumers inspected. Source connectors, cursor crashes and live synchronization not qualified here. Published is delivery terminality, not semantic success. |
| Documents/access | unavailable/coarse/fine-grained entitlement; revision and grant/revocation | Document route types inspected; inquiry support revocation tests passed. Full connector entitlement propagation remains outside this proof. |
| Identity | lookup → proposal → rejected/pending/accepted prefix → ready | Shared integration tests passed for reuse, Search, crash checkpoints and replay. Stale-owner interleaving and all late validation paths remain open. |
| Retrieval | frozen snapshot, mandatory overflow, truncated optional results, new lookup exposure, revoked input | Snapshot use traced; host overflow ownership differs across paths. No current latency or relevance benchmark was run. |
| Native review | unstaged → staged/frozen → amended → final; correction and semantic repair | Selected early guards traced; F5 shows prefreeze/final mismatch. Need one predicate inventory, not more isolated guards. |
| Semantic journal | active → model-inflight → completed; attempt inflight/completed/failed | Terminal failure and replay traced. Domain commit before terminality requires F2 qualification. |
| Canonical publication | admitted → component effects → run receipt | Intentional State/Goal partial success tested; investigation/State failure seam exposed by runtime probe. |
| Workflow | running → retryable/complete/failed; outbox acknowledgment and replay | Shared checkpoint tests passed. F1/F3/F4 identify inconsistent settlement, success meaning, and ownership. |
| Goals | inferred/declared; active/closed; adoption and supersession | Goal runtime and adoption tests passed. Explicit adoption and declared-only execution guards inspected; inference remains a live-quality question. |
| Gap | unassessed/current/stale/unavailable; pending/running/completed/obsolete/failed/indeterminate | Worker tests passed for invalidation, transactional acknowledgment, late changes, fanout and scope. No fresh live Gap quality run. |
| Next | pending/running/completed/failed/indeterminate; current/historical/unavailable; acceptance/reuse/rejection | Frozen Goal/Gap/version inputs and declared-only execution guards inspected. Not all Next interleavings executed this turn. |
| Outcome | expectation open/settled/cancelled; assessment promotion/historical result; pending follow-up | Atomic assessment/replay and uncited-input revocation tests passed. Serializable publication, expected-head promotion and pending follow-up inspected. |
| Scenario | draft → accepted/rejected; stale expected route version | Existing product scenario/delegation flow passed; store applies accepted Route changes transactionally. Full concurrent acceptance matrix not rerun. |
| Delegation | proposed → accepted/revoked; validity window; parent revocation | Parent/current-version and bounded-scope checks inspected; integrated product test passed. Every expiry/revocation race not executed here. |
| Learning | not due/busy/running/failed/resumed; unresolved/resolved inquiry | Separate worker lock and scoped explicit recovery inspected. No hidden-answer or broad-learning-quality claim. |
| Answer release | generated → admitted → authorized → released; revoked cached inputs | Immediate release rebootstrap and full-input reauthorization traced; inquiry and Outcome revocation tests passed. Not a complete adversarial security audit. |
| Product/UI | loading, empty, current, stale, denied, unavailable, failed operations | 13 frontend state tests passed. No browser-to-live-model run or complete UX-state enumeration performed. |

## What passed and what remains unproven

Executed provider-free checks:

- 33 tests across shared identity batches, Goal runtime, Scenario/Delegation product integration, and inquiry replay authority.
- 22 tests across Goal adoption, Gap worker, atomic Outcome/replay, and uncited-input revocation.
- 13 frontend state tests.
- A real-runtime/fake-store publication-order fault probe.
- Architecture check: **failed**, four violations.

The 55 backend tests create and remove disposable databases. No live provider calls were used. Existing positive tests are evidence worth preserving, not evidence that F1–F7 are solved. No full-suite, fresh broad-corpus semantic evaluation, production deployment test, or exhaustive security test was performed.

Read-only inspection of `fyralis_alpen_20260921_affected_recovery7` confirmed affected batch `949d916b6909d5df6dc083f0735c943d` is failed/`semantic_repair_exhausted`; both saved attempts report the bridge ambiguity. No recovery process was running when inspected. The latest failed receipt remains preserved; there was no restart.

## Consolidated repair order and exit gates

1. **Freeze the contract and checkout for repair.** Record prompt/runtime/schema hashes and settle the meaning of terminal, semantically complete, partial, retryable and reassessment. Keep model capability separate from user execution authority. Preserve current dirty work and original Alpen evidence.
2. **Restore mechanical consistency.** Fix F7 and F1; use existing fault types/status policy. Prove a single failure has the same durable meaning through ordinary and company entry points. No new scheduler or general workflow framework.
3. **Prove then close publication and ownership gaps.** Reproduce F2 and F4 in disposable PostgreSQL before choosing the smallest implementation. Fault every commit/receipt boundary and stale-owner takeover. Publication must either be atomic for its required group or resumable with complete durable receipts.
4. **Align review with admission.** Build the predicate inventory in F5. Move shared deterministic checks before freeze; leave access/concurrency checks at commit. Prove repairability for each repair diagnostic and preserve valid siblings. Avoid spending live calls to discover deterministic impossibilities.
5. **Fix externally visible truth and cost accounting.** Resolve F3/F6 through receipts, status consumers and orchestrator budgeting. Audit every active completion consumer, including Learning scheduling and product coverage, for workflow-complete versus semantic-complete assumptions.
6. **Run the transition gate.** Use table-driven tests for the named transitions and pairwise hazards: access revoked during replay; ownership lost during a provider call; State conflict after investigation commit; Goal rejection after State commit; prompt change during retry; interruption with unknown usage; stale Gap/Next accepted; Outcome completed before follow-up; old UI response after scope change. Retain failure receipts and verify zero-call replay where applicable.
7. **Only then qualify live behavior.** Use a small frozen isolated corpus containing identity ambiguity, inferred and declared Goals, inquiry reuse, State revision, actual Search, Gap/Next/Outcome, and correction. Require exact membership and explicit partial-result accounting. A failed canary stops for diagnosis; no automatic widening into broad recovery. Original Alpen remains paused until a separate continuation decision.

The implementation lifecycle should add only the necessary regression cases, receipt fields and ownership checks; modify existing coordinators/validators; retire contradictory success predicates and misplaced adapter imports; preserve historical migrations, journals, failed databases and receipts. No migration is authorized by this audit: decide whether one is necessary only after the executable publication/ownership probes. Do not add compatibility flags or parallel truth stores.

## Records and artifacts

This report and `artifacts/system-soundness-audit-20260921/` are the audit deliverables. Runtime lifecycle records were not rewritten: there was no implementation closeout or completed recovery. Existing plans and historical claims remain evidence; this report explicitly limits current qualification. The next implementation must update its lifecycle inventory and current-position/journey records as required by AGENTS.md.
