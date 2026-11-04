# Dimension veto retirement — 2026-09-07

Removed the word-overlap admission veto and forced-KEEP repair. Both the revised prompt and the old
semantic policy used in supported comparison runners now share current repair guidance. No embedding
threshold replaces the veto. No new model calls were made.

## Runtime change

Deleted validate_revision_basis_addresses_dimension, its call, generic-token list and sole-use token
helper/import. Deleted the diagnostic-specific prompt guidance, runtime classifier and constrained
repair validator. Deleted the obsolete forced-KEEP contract test suite. Existing semantic policy
already instructs Assimilation to reconcile changed meaning using original evidence/current State.
We do not add another reviewer or semantic validator. Admission no longer claims a missing shared
word proves the evidence irrelevant; unrelated but authorized evidence still requires model judgment.

Preserved hard checks for issued/visible Evidence, target binding and authorization, epistemic source
ceilings, affected-entry trigger basis, temporal regression, provenance/support lineage, disposition
coverage and frozen valid sibling operations in ordinary repair. Search/embeddings are untouched.

General prompt54/protocol21 and State-only prompt55/protocol37 supersede prior execution identities;
SemanticExecutionConfig defaults and public snapshot updated. No field/table/migration change. Old
receipts retained; use frozen runtime for historical execution or fresh versioned requests for new
work. No additional runtime compatibility branch.

## Both prompt variants

The old semantic policy lives in historical prompt snapshots, not a second production prompt file.
`scripts/old_prompt_policy.py` composes that policy with current `_repair_guidance` and explicit current
protocol identity. Active world-model comparison preparation and baseline stage continuation use it.
Normal old semantic instructions remain byte-identical; only repair guidance and identities change.
Tests load the actual e8cce5cf old policy and check both general and State-only rendering, proving
neither old nor revised prompts commands forced KEEP. Archived standalone run scripts and their
prompt files remain historical evidence, not updated launchers for new experiments. This is the
maintained evaluation policy composition, not a production dual-runtime/temporary compatibility path.

## Regression and persistence proof

Two focused regression cases, derived from the saved cancellation/deadline failures, fail with the
original dimension diagnostic before removal and pass after. The helper returns admitted REVISE
mutations retaining the original entry lineage. Existing unrelated-binding, access, source-ceiling
and temporal rejection controls are included in the focused suite.

More strongly, replayed all six ORIGINAL formation/change proposals, selecting calls1/2/3/4/6/7 from
`artifacts/evaluation/varied-change-validation-v1/live-20260907T040433Z`. No repaired proposal substituted.
Rebound only opaque handles by exact Object name, entry dimension and source record/revision key on
fresh tenants, then executed ledger/binding/bootstrap/SemanticLoop/admission/persistence with repair
allowance zero. Original statements, operations and source text remain unchanged. Each write replays
without model generation. This is provider-free saved-proposal qualification, not a fresh model run.

All three persisted results pass:
- Reassignment: South owns implementation/checklist; North explicitly no longer owns either.
- Cancellation: cancelled launch replaces the old schedule; signoff withdrawn; audit retained.
- Deadline: launch October20 and dependent review October18; October8 absent from active State.

Receipt: `artifacts/evaluation/varied-change-validation-v1/original-proposal-replay-v1/receipt.json`.
All six writes completed, all three state checks pass, zero physical model calls, source manifest
unchanged. Full original requests/responses, rebound requests/responses, final State and dump saved.
The original failed run and its repair outputs remain untouched.

All 269 focused admission/runtime/State/provider/contract tests pass. Ruff, strict mypy on four
changed source modules, and the public snapshot check pass. No fresh live-model qualification, embeddings implementation,
production activation or general company-coherence claim. Original-proposal replay demonstrates that
this runtime obstruction is removed; it does not prove all future semantic proposals will be correct.

## Lifecycle accounting

Added old-policy/current-repair composition for evaluation and original-proposal replay assay; updated
active comparison callers, regression/version assertions, plan/report and learning records. Removed
211 lines of obsolete forced-KEEP tests and the active admission/repair machinery. Preserved all
historical migrations, receipts, source databases and main checkout. No runtime flag or fallback to
remove later. No unrelated code changes.
