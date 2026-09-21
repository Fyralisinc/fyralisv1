# Fyralis v1 production ER consolidation sprint

## Status and objective

- Status: implemented and ER-only live-qualified on 2026-09-21.
- Objective: replace the local scenario-only identity pre-seeding path with one Evidence-first ER
  subsystem used by every ingestion route composed through `compose_runtime`.
- Product boundary: ER only. This sprint does not run or modify semantic Think, State, Retrieval,
  Investigation or Learning behavior beyond preserving the existing ER-before-semantics seam.
- Model selection: provider-neutral adjudicator port with `gpt-5.6-luna` as the qualified model;
  the local live proof may use the Codex-login adapter.

## Accepted product decisions

1. Native connector identity remains first and authoritative.
2. Generic extraction is multilingual and provider-neutral. A GLiNER service adapter is primary
   when configured; a deterministic Unicode/handle extractor is the fail-closed fallback.
3. Exact, lexical, fuzzy and embedding measurements produce candidates only.
4. Ambiguity model calls are entity-focused: one focal mention plus only deterministically linked
   canonical/provisional candidates. Unrelated queue members never share semantic context.
5. Luna is proposal-only. Access, span, kind, candidate membership, conflict, cutoff, lineage and
   predecessor validation remains deterministic.
6. Provisional alias attachment is allowed only through a validated adjudication receipt and is
   auditable. Promotion installs the supported aliases through `ObjectRegistry`.
7. CSEP replaces the generic fixed-count rule where a qualified calibration and source-evidence
   profile exists. Verified identifiers retain precedence. Unknown source types fail closed.
8. Existing Evidence is handled by a restart-safe backfill command using the same runtime API.
9. Failures in GLiNER, embeddings or Luna never block Evidence persistence; uncertain identity
   remains `AMBIGUOUS`.
10. Human review remains outside active composition.

## Source coverage

- Explicit profiles and proof: Slack, Jira, GitHub and documents.
- Every other registered source type enters the same generic Evidence-first runtime but receives
  conservative unknown-source promotion treatment until a versioned source-evidence profile is
  added.

## Human-sized implementation chunks

### C1 — Contract, lifecycle and source inventory

- Freeze this plan and the replacement inventory.
- Preserve all historical migrations, scenario receipts and review records.
- Supersede scenario pre-materialization; delete it only after the production path proves the same
  useful behavior.

### C2 — Production extraction and deterministic embeddings

- Add a bounded GLiNER HTTP adapter behind `GenericMentionExtractor`.
- Add resilient fallback without hiding provider failures from diagnostics/telemetry.
- Expand deterministic Unicode, username, repository and service-name extraction.
- Select a deterministic hashing embedding transport in the production ER composition so the
  existing exact-cosine candidate path is active without a second vector lifecycle.

### C3 — Entity-focused provisional candidates and LLM effects

- Search open provisionals with exact, initials/handle, lexical, fuzzy and optional embedding
  evidence under a hard scan bound.
- Include provisional candidates in ambiguity requests with opaque handles.
- Permit different-surface provisional observation only when a completed validated ambiguity
  attempt names that provisional, and persist that provenance.
- Install all supported aliases during promotion before subsequent exact resolution.

### C4 — Active CSEP promotion

- Build current CSEP assessments from canonical Evidence lineage, source families, calibrated
  signals, complete observation graphs and canonical novelty candidates.
- Persist every assessment and require its current digest at promotion.
- Activate supported kinds individually; unknown source families and incomplete searches remain
  ambiguous.

### C5 — Runtime composition and backfill

- Provide one product ER configuration that wires extraction, hashing embeddings, Luna
  adjudication and CSEP.
- Add a restart-safe tenant backfill over canonical Evidence missing the active runtime receipt.
- Update every current ingestion and reconciliation consumer through the shared preprocessor
  contract; do not create a connector-specific ER path.

### C6 — Scenario retirement and focused qualification

- Rebuild the company runner as a client of the production composition.
- Remove scenario-only extraction, clustering, cannot-link answer-key use and Object pre-seeding
  from the active run.
- Preserve old receipts as historical evidence.
- Prove Slack, Jira, GitHub, document and conservative unknown-source behavior.

### C7 — ER-only live proof and visual report

- Run one clean PostgreSQL ER scenario with configured Luna and no semantic Think execution.
- Report Evidence, mentions, resolved/ambiguous outcomes, canonical Objects by kind, provisionals,
  promotions with proof and model-call count.
- Produce a local review report showing every ingested record and its supported outcome.

## Lifecycle accounting

- Added: production extractor/embedding selection, provisional candidate evidence, adjudicated
  alias provenance, active assessment builder, backfill receipt and ER qualification report.
- Modified: extraction, candidate/provisional search, ambiguity payload/effects, promotion,
  composition, workflow preprocessor contract, migrations, tests and learning ledgers.
- Superseded: scenario-level Luna clustering and pre-Evidence Object materialization.
- Retired from active use: scenario expectation text as cannot-link authority.
- Deleted after proof: scenario-only model/extractor/materializer code with no remaining consumer.
- Preserved: historical migrations and receipts, review readers, canonical Objects/bindings,
  `EvidenceCandidate`, access semantics, ObjectRegistry authority and production two-state output.
- Compatibility paths: none may remain silently dual-active. Provider absence is an explicit
  fail-closed runtime state, not a legacy architecture.

## Completion gate

- All active ingestion routes use the same Evidence-first ER composition.
- No active scenario code creates Objects before canonical Evidence.
- LLM decisions cannot bypass deterministic candidate and conflict gates.
- CSEP assessment and promotion are replayable and current-state checked.
- Focused ER, Object, migration and workflow tests, Ruff and strict mypy pass.
- One fresh ER-only Luna run and its PostgreSQL-backed visual report are preserved.

## Closeout

- All Evidence composed through `compose_runtime` now uses the same extractor, candidate,
  provisional, ambiguity and promotion runtime. The restart-safe backfill covers Evidence that
  predates its runtime receipt.
- The scenario-only shared-batch clusterer, answer-key cannot-link authority and pre-Evidence
  Object materialization were deleted. Historical receipts and migrations remain preserved.
- Project CSEP construction is wired into normal composition and the workbench runs it in shadow.
  The frozen v1 calibration produced nine append-only assessments in the final run. It remains
  non-authoritative under TODO-20260919-071; the existing qualified identifier and independent
  Evidence policies retain promotion authority until a representative calibration is proven.
- Final clean run `run-20260921T092234-6d96beb8` processed 24 Evidence records and 92 mentions,
  resolved 49, retained 43 ambiguous, produced 10 canonical Objects and 35 provisional identities
  (10 promoted), and completed 24 isolated `gpt-5.6-luna` calls with no provider error.
- No semantic Think, State, Retrieval, Investigation or Learning runtime was executed.
