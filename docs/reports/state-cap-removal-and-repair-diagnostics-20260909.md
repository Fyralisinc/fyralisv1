# Aggregate State cap removal and actionable repair

Implemented in the Rook demo worktree, `codex/rook-demo-known-identities`.
The live run remains stopped at checkpoint 167; no provider calls or demo-database writes were
made during this implementation.

## Result

Removed the 8,000-character aggregate per-Object State limit from admission, persistence transition
validation, rendering, State/context contracts and history candidate readers. A project can retain
multiple independently maintained answers whose combined text exceeds that former ceiling.

Preserved per-entry 1,980-character limits, source/provenance and access checks, atomic finalization,
and separate query, history-selection and model-context budgets. No SQL migration is needed:
existing text columns do not enforce aggregate State length. The obsolete constant and public export
were removed; the public API schema snapshot was refreshed.

State validation no longer reduces ValueError to a bare invalid_object_state_update code. Repairs
receive the validation reason, plus entry/operation or field paths where applicable. Remaining
character errors report the actual qualified length and per-entry limit. Generic handle/citation
admission failures also preserve their messages. Pydantic diagnostics retain field and constraint
without copying rejected input into the error text.

The existing journaled error string carries these details through restart. There is no new error
schema, migration, parallel retry mechanism or model call. Repair guidance explains correction and
existing ABSTAIN semantics: when no valid supported correction is possible, explicitly terminate the
whole proposal without committing its State changes. Frozen siblings and accountability still apply.

## Validation

- 214 selected regression tests passed in 94.50 seconds, including State persistence/readback,
  runtime admission/repair, interrupted replay, history selection, Learning, selected reconciliation,
  trusted admission and architecture contracts.
- New controlled runtime tests persist and read State above 8,000 characters, then exercise a real
  unchanged-REVISE validation failure. They verify the diagnostic reaches repair, survives an
  interruption, and permits either correction or no-write ABSTAIN. Completed replay makes no model
  calls. Both corrected and unchanged stored State remain readable above the former limit.
- Contract controls cover 5, 16 and 64 maximum-length entries; per-entry limits still reject overflow.
- Ruff, strict mypy over the six changed implementation modules, architecture checks, schema snapshot
  verification and git diff whitespace checks pass.
- The first compatibility pass found one stale explicit prompt-version assertion. It and the default
  configuration versions were updated before the final passing run. No semantic gate was relaxed to
  make these tests pass.

Receipts: `artifacts/evaluation/state-cap-removal-v1/tests-final.log` and `implementation-proof.json`.
These are provider-free proofs, not a claim that the previously failed live batch now succeeds.

## Lifecycle closeout

Removed now: aggregate-cap constant/export, admission and persistence rejection, rendering rejection,
and maximum lengths on aggregate State readers. Modified: diagnostic production and guidance,
normal/default and State-only prompt/protocol versions, public schema snapshot and related tests.
Added: dedicated regression file, implementation plan/report and proof receipt.

Preserved: SQL migrations, prior failed/interrupted runs and databases, source fixture/gold, identity
inputs, per-entry constraints, retrieval budgets and atomicity. No production flag, compatibility
writer, schema field or deferred cleanup was introduced. Historical plans retain their old results
with an explicit supersession note. Legacy bare diagnostics remain readable as historical receipts;
current State ValueError producers emit the detailed form.

Journey, decisions and learnings record this change. No new TODO change was warranted: the prior
request to stop the live run remains in effect. Any future continuation must use a new, versioned
runtime/configuration boundary; do not silently resume a frozen old request under these new bytes.
The separate later object_state_basis_unavailable failure is outside this repair's proof.
