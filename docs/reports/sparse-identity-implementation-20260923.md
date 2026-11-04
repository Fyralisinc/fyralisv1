# Sparse native identity implementation

Qualification update (2026-09-23): a subsequent matched `gpt-6-sol`/medium
batch-four live screen completed and failed the source-grounded semantic gate.
See the [live screen](sparse-identity-gpt6-live-screen-20260923.md). The
provider-free statements below describe the implementation gate at that time,
not a promotion decision.

2026-09-23. Active checkout: `codex/semantic-workspace-rebased-assimilation` at
`78e1045459685251a01344c5b675e7c66ec3793c` before edits, with unrelated
work already present. This report describes the sparse identity changes in that
working tree. It is not a matched live qualification or deployment receipt.

## What changed

The native shared-batch path no longer computes a regex mention census or asks
for an initial lexical candidate page. Its initial identity packet carries source
facts and exact authorized author/prior-binding hints. Those hints receive
source-qualified selector cards. Plain-text names use the existing
`lookup_objects` tool on demand. Cards expose only selector, canonical name,
kind, and an exact matched alias when useful; the host retains full candidate
records and source-specific selector mappings. A clear new entity can be proposed
without an initial card; the existing host proposed-name lookup returns a
collision for model review before acceptance. The selector prompt is marked
`sparse-v1` and shared-batch recovery uses
`shared-identity-batch-v4-sparse`, preventing reinterpretation of an older
native packet as this one.

Active CLI defaults in `CodexCliConfig`, `run_current.py`, and
`run_company_sources.py` now request `gpt-6-sol` at medium reasoning. The
transport selects the app-bundled CLI when present and executable, falling back
to `codex` on PATH elsewhere; callers can still supply an explicit executable.
Existing explicitly pinned historical qualification scripts were not rewritten.

## Proof and limit

Focused provider-free PostgreSQL, prompt/wire, State readiness, replay, CLI
configuration and source-script tests passed. They include creation of an
unprepared lowercase project name, on-demand candidate issuance, source-specific
selector rejection, repeated occurrence repair, interrupted replay, and State
readiness after identity. Ruff lint and formatting checks and targeted
`git diff --check` pass. The initial packet assertions confirm that
`prepared_mentions`, `candidate_choices` and the top-level lexical `candidates`
field are absent. A source whose full text is already in the semantic Evidence
packet uses `text_from_evidence` rather than repeating it.

The npm `codex-cli 0.147.0` on PATH was smoke-tested with `gpt-6-sol` and
`model_reasoning_effort=medium` and returned HTTP 400. The app-bundled
`codex-cli 0.155.0-alpha.16` then completed the same smoke test with `READY`.
This isolates the earlier failure to the older CLI path, not a proven account
restriction. No Fyralis live call, paired latency run, token-cost comparison,
model-quality adjudication or deferral experiment was run under this model.
The requested default and working bundled CLI selection are in code. The operator-paused Alpen
v114 run and its saved receipts were not touched.

## Lifecycle and remaining gates

| Category | Result |
| --- | --- |
| Added | Sparse selector prompt/packet marker, focused assertions, this report. |
| Modified | Native initial preparation, candidate card projection, active CLI defaults, affected tests and current docs. |
| Superseded and removed | Native `_prepared_identity_mentions` regex, initial `candidate_choices` and `prepared_mentions` delivery, broad lexical candidate hydration. |
| Preserved | Standalone/rebased identity contracts, source-specific selector recovery, lookup pagination, exact mention support, authorization/cutoff and registry checks, name-collision review, State/Goal contracts, source reviews, zero-call replay, historical migrations and receipts. |
| Schema, migration, flags | No change. No deferred-identity store or runtime flag. |

The active producer/consumer search found no remaining native reader of the
removed initial fields; tests assert their absence. Selector mappings remain in
existing recovery JSON because accepted-prefix and interrupted repair need them.
Old native sessions keep their versioned contract rather than being interpreted
as v4. Fresh model access, a new frozen preflight, and the plan's source-grounded
matched gate are required before any speed, cost or semantic promotion claim.
Only after that result should the separate two-wave deferred-identity ablation
run. The paused Alpen continuation is outside this change.
