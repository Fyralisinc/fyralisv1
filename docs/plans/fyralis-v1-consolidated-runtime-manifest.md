# Fyralis v1 consolidated runtime manifest

Historical manifest: current local branch selection is documented in
[fyralis-v1-branch-consolidation-20260908.md](fyralis-v1-branch-consolidation-20260908.md).
The branches and prompt versions below describe the earlier consolidation.

## Purpose

This file identifies one reviewable branch that contains the latest accepted Fyralis v1 runtime.
It is a composition and lifecycle manifest, not a new architecture proposal.

- Branch: `codex/fyralis-v1-consolidated`
- Isolated worktree: `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-v1-consolidated`
- Accepted runtime base: `423b74396609887d41ecd47706ee7c855122efaf`
- Scientific Learning recovery branch: `codex/archive-scientific-learning-v4`
- Scientific Learning recovery commit: `51a5a2c`
- First consolidation integration commit: `106715f`

The branch is the canonical review candidate only after the proof gates below pass. It is not a
deployment or production-selection claim.

## Canonical runtime composition

`fyralis.app.compose_runtime` remains the sole non-test composition root. Its default write path is
now the accepted current path:

```text
Evidence Ledger
    -> Object Registry
    -> Postgres Retrieval and Search
    -> State-only semantic execution (prompt v25 / protocol v21)
    -> Object-local State
    -> Investigation lifecycle
    -> State-backed questions with Evidence citations
```

The same constructed instances are reused across all consumers:

| Authority/component | Consumers wired to the same instance |
| --- | --- |
| `EvidenceLedger` | Object binding, Assimilation, Reconciliation, Answer citations |
| `ObjectRegistry` | trusted admission and Reconciliation |
| `PostgresRetrieval` | Assimilation, Reconciliation, Search, Questions, scientific Learning |
| `SemanticLoop` | Assimilation, Reconciliation and Questions |
| `PostgresObjectLocalStateStore` | semantic writes, questions, both Learning writers |
| `PostgresInvestigationStore` | semantic reconciliation and scientific Learning |
| `PostgresLearningStateWriter` | Learning v2 and scientific Learning v4 |

`CompanyYearCorpusExecutor.compose` uses the same State/Search default and can forward both optional
Learning models into this composition. Its bundled provider-free model follows the selected write
capabilities instead of silently emitting legacy Memory actions.

## Included accepted components

- Evidence ingestion, immutable revisions, source descriptors and exact signal-type descriptions.
- Object registration, aliases, Evidence binding and access labels.
- PostgreSQL Retrieval, bounded Search continuation and replay-pinned snapshots.
- State-only semantic execution with current prompt `semantic-object-state-only-v26` and protocol
  `capability-calls-v22`.
- Object-belief reconciliation, including topic identity, source authority, perspective handling,
  localized repair and Investigation decisions. A live caller selects it by supplying
  `ReconciliationSemanticModel`; the current CompanyYear live runner does this with
  `--state-only --belief-reconciliation`.
- Object-local State add, revise, support and close lifecycle with immutable history.
- Investigation open, continue, resolve, reject and activation lifecycle.
- State-backed question answering with raw Evidence citation authority.
- Learning v2 for retained historical gates and explicit caller-owned use.
- Scientific Learning v4 discovery, durable seed queue, falsification-first testing, bounded Search,
  Investigation outcomes and synthesized-State outcomes.
- Assimilation fixed-count batching, per-item fault containment, Reconciliation routing, workflow
  recovery and exact replay.
- PostgreSQL migrations through `017_scientific_learning_v4.sql`.
- The separately versioned `world_model_reliability_v1` evaluation harness, including a real
  provider-free PostgreSQL Learning-loop case. This is qualification infrastructure, not an
  automatically active runtime service.

## Activation boundaries

- Normal `compose_runtime` and `CompanyYearCorpusExecutor.compose` writes are State + Search.
- Legacy Proposition/Memory execution is preserved only through an explicit
  `{SEARCH, MEMORY_EDIT}` capability selection. Historical demo, I10 and batching runners now make
  that selection explicitly.
- `ReconciliationSemanticModel` is the accepted rich belief-reconciliation selector for current
  live State runs. The generic State prompt remains available for provider-free controls and
  historical assays.
- Learning v2 and scientific Learning v4 are composed only when their model is explicitly supplied.
  Composition makes no provider call.
- Scientific Learning has no automatic scheduler or production selector. Activation remains
  deferred under `TODO-20260828-054`.
- Consequence-based State/Investigation scale promotion, deployment and production remain deferred
  under `TODO-20260825-052`.

## Superseded, retired and preserved

Superseded for canonical composition:

- Implicit `{SEARCH, MEMORY_EDIT}` defaults in the application and CompanyYear composition roots.
- Callers that accidentally depended on those defaults; they now request legacy behavior explicitly.

Not included in the canonical runtime:

- The rejected two-stage semantic compiler from `codex/state-semantic-compiler-v1`.
- An automatic scientific-Learning scheduler or production selector.
- Production connectors, deployment configuration or live-provider authorization.

Deliberately preserved:

- Historical migrations and both Learning generations required for replay.
- Every retained database, source dump, failed run, passing receipt and separate adjudication.
- All pre-consolidation branches and worktrees, including dirty and untracked evidence.
- The scientific recovery branch and commit named above.

Nothing is deleted by this consolidation. Worktree or branch cleanup requires a separate reviewed
operation after this branch is accepted.

## Proof gates

The closeout must record exact results for:

1. focused composition identity/default tests;
2. focused State, Search, Investigation, Question and both Learning paths;
3. migration replay and public-contract/architecture checks;
4. a compact provider-free PostgreSQL CompanyYear execution through the real composition root;
5. one complete repository test execution because the shared composition boundary changed;
6. Ruff and strict mypy for the changed source boundary.

These gates prove provider-free composition and regression safety. They do not prove live-model
semantic quality, production scheduling, connector operation, deployment or production readiness.

## Closeout result

- Exact composition/default and shared-instance tests pass.
- The compact five-case PostgreSQL proof passes State/Search/question execution, belief
  reconciliation with Investigation resolution, Learning v2 write/replay and scientific Learning
  Search/replay.
- Architecture and public-contract checks pass.
- Strict mypy passes 126 source files; Ruff passes every file changed by the consolidation.
- One complete pytest execution collected 1,016 tests and passed 1,011. Its only five failures were
  current-byte guards for the five Learning preflights invalidated by the composition change.
  Fresh versioned zero-call preflights then passed all five lanes, and the five exact failed tests
  pass 5/5. Source and test behavior did not change after the complete execution, so the unchanged
  1,011 results are reused rather than repeating the full gate.
- The eleven pre-existing Ruff formatting drifts were mechanically formatted during the subsequent
  reliability qualification; repository-wide format validation is part of that closeout.
- No live LLM call ran.

## Subsequent world-model reliability qualification

- `world_model_reliability_v1` adds nine provider-free cases and a 17-surface coverage ledger while
  leaving all named large tiers disabled.
- The first matrix passed six cases and preserved three failures caused or confounded by equal-score
  shared fusion ending with a generated canonical-ID tie-break.
- `integer-rrf-v4` puts a stable Evidence/source or Proposition/basis-Evidence key before opaque ID.
  Fresh-run `WM-R009` passed three consecutive qualification runs; `WM-R003` rebatching and
  `WM-R004` restricted-input public noninterference then passed unchanged. The durable final matrix
  is 9/9 green at `runs/20260829T011300Z/`; the failed predecessor remains immutable.
- The evaluator uses the public `semantic_loop` package. Its snapshot now includes the existing
  Learning-trajectory and Object-State effect contracts/builders; their schemas and runtime behavior
  are unchanged.
- Repository formatting, Ruff, strict mypy over 128 source files, architecture and public contracts
  pass. I0-I10 passes against 104,094 signals. One complete 1,028-test run passed 1,024 and exposed
  four historical request-digest fixtures that inherited v4 accidentally; explicitly pinning those
  preserved v3 fixtures made all 44 directly affected tests pass, so the unaffected 1,024 results
  are reused under proportional validation. Learning preflights v50/v48/v56 pass with zero physical
  calls. No live provider, connector, deployment or production operation ran.
