# GitHub inline trigger-Evidence coverage contract — 2026-09-18

GH-K30 passes its provider-free contract gate. It makes the complete inline Think response account
for the same frozen trigger batch after optional code Search, without splitting the batch or
changing State semantics.

## Contract

- Current inline prompt/protocol: `semantic-object-state-only-v53` / `capability-calls-v35`.
- Trusted input: canonical sorted opaque trigger handles in
  `required_evidence_coverage_handles`.
- Required complete output: the exact same list in `considered_evidence_handles`.
- Failure: missing, duplicate, reordered or invented handles produce
  `evidence_coverage_incomplete` and use the existing bounded protocol correction.
- Scope: investigation, finalization and protocol correction. Bounded semantic repair is exempt
  because it replaces only rejected calls while accepted siblings remain frozen.
- Meaning: acknowledgement of review only. It does not require one State mutation per trigger.

The strict output schema constrains member values and exact cardinality. The trusted parser enforces
exact canonical order and therefore also rejects duplicates. Only already-issued opaque run handles
cross the wire; canonical Evidence IDs, Repository identity and provider authority remain internal.

## Validation

Focused provider, prompt and company-trial tests pass, including plural canonical ordering,
missing/duplicate/invented values, protocol correction and semantic-repair exemption. The broader
semantic/provider/application/architecture run remains explicitly non-green for two unrelated
baseline repository-state failures: the absent preserved company-year `analysis.json` artifact and
one stale v5 signal-catalog assertion while current code emits v6. No model or source-provider call
ran. Ruff lint is green repository-wide. The repository-wide formatter check remains non-green on
the inherited 75-file formatting baseline; every Python file changed by GH-K30 is formatted.

## Lifecycle and limits

GH-K30 adds the v35 response acknowledgement and supersedes v52/v34 only for current inline
execution. It changes no database schema, migration, dependency, ingestion path, retrieval ranking,
batch width, State admission or deployed configuration. Historical model receipts remain immutable.
Provider-free conformance does not prove that a live model will preserve more useful facts; such a
comparison needs fresh explicit model-egress and physical-call authority.
