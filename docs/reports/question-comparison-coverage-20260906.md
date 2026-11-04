# Question comparison coverage — 2026-09-06

Implemented in isolated `codex/changing-company-story`. Original main and Object registry remain
unchanged. No live provider call, retained-database write, migration, promotion or new story run.

## Problem and resulting behavior

The saved Q2 request spent its eight State slots on one company summary, five DDDDDD dimensions,
and two CCCCCC dimensions. CCCCCC's stored five-day duration was omitted; Search only asked about
A/B, and the model finalized with a missing value despite one remaining Search round.

Question `search_current` now permits twelve Objects/64 entries within the unchanged 8,000-character
text budget. It ranks requested dimensions using PostgreSQL English stemming (e.g. durations to
duration), then serves one dimension per Object before another round of supplementary dimensions.
Oversized facts no longer prevent smaller later facts from being selected. The existing bounded
candidate query and access/time checks remain. This is bounded retrieval, not exhaustive cohort
identification or a semantic completeness guarantee.

Known authorized omissions set `selection_truncated` on the existing frozen State snapshot and
`question_state_selection_truncated` on the question provider request. Hidden entries do not produce
names/counts or the flag. False metadata is omitted to preserve older default JSON byte shape;
false does not assert complete company coverage. Runtime forwards it through provider compaction.

Question prompt v50 directs the model to identify population, period and necessary dimensions,
check all cases, search consequential gaps while budget remains, and distinguish unsearched,
pending, conflicting and not-found-within-budget facts. This is model policy, not a deterministic
semantic judge or a model output/schema change. Existing Answer coverage_statement carries limits.

Two recovery regressions justified small changes to existing branches: truncated single-Object
context no longer hard-restricts Search to that Object; two distinct empty/identical result searches
no longer terminate read-only answering before the model can explain a partial answer. Duplicate
questions and search-round caps remain enforced; write-mode no-progress stops remain unchanged.

## Verification

- 164 distinct focused tests pass: final recovery/answering/runtime group 90, store/provider/prompt
  boundaries 74. Thirteen new coverage regressions include six actual cases, twelve-slot fairness,
  oversized facts, pending outcomes, private omission metadata, conflicting reports, distinct
  January/February values, two-round recovery, empty-result partial answers and call-free replay.
- Scoped Ruff, strict mypy over five changed modules, public API snapshot and diff checks pass.
- The original frozen snapshot/principal read reproduces all six durations on corrected code:
  A3/B4/C5/D0/E0/F0, eight selected Objects/33 entries, 6,178 of 8,000 text characters. PostgreSQL
  connections enforce read-only transactions. No database write or provider call was made.
- Artifacts: `artifacts/evaluation/question-comparison-coverage-20260906/`. The replay script,
  snapshot, source digest, selected State, test logs and self-excluding hash manifest are retained.
- Early test failures are preserved separately: legacy JSON was initially parsed in strict Python
  mode; the scripted Search fixture initially exposed every record in bootstrap, so Search properly
  omitted already-known records. The fixture now exposes one initial record and requires discovery.
  The empty-result no-progress failure was a real runtime boundary and received the Question-only fix.

## Lifecycle and remaining proof

Removed/replaced now: four-Object/eight-entry Question caps, greedy whole-Object packing, blocking
smaller facts behind an oversized fact, hard-scoping from a known-truncated single-Object sample,
and the read-only no-progress early exit. No old selector/feature flag or dual runtime path remains.

Preserved: historical receipts/databases/migrations, raw Evidence and citation authority, access
and time guards, registry, Learning, Assimilation selection, write-mode Search stopping behavior,
old immutable JSON and original main. No tables, columns, workers, new tools or model-output schemas.

Records updated: journey current position and dated entry; decision 279; TODO resumption/completion;
reusable lessons; the dedicated lifecycle plan; this report and public API snapshot. Live model
behavior, full connected-company semantic qualification, transfer and safe harness stopping remain
unqualified/deferred. The larger selector alone does not prove correct live reasoning or scale.
