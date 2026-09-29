# Alpen batch 43: Investigation lookup and repair-feedback audit

2026-09-29. Branch: `codex/alpen-repair-integration`. The live Alpen continuation
remains paused. This audit used saved call metadata and a provider-free replay;
it did not make a model call or review answer quality.

## Observed failure

Batch 43 used three physical calls. The first response proposed one Investigation
with no `reviewed_investigation_ids`. The host added four IDs from a complete
pre-run catalog. The canonical runtime then reported
`call_9:invalid_investigation_request[Inquiry novelty review references an
unavailable lookup candidate]`. The source prefix had four stored open inquiries;
three were due to expire for the batch trigger and became `expired` when the
journaled runtime began. The pre-run catalog and preview validation still treated
them as candidates. A scoped lookup before the runtime began also returned them,
which is why the earlier local patch failed replay.

The runtime had the precise repair issue, but the atomic wrapper replaced it with
`semantic_repair_required` and a generic sentence. Both later prompts carried
that generic message. The saved receipts do not establish the second call's
underlying validator issue. The third call completed. This was a host boundary
failure, not evidence that the model needed to rethink the whole batch.

## Correction and boundary audit

- The pre-run Investigation catalog and callable lookup now exclude IDs in the
  runtime's read-only pending-expiration projection. Preview validation uses the
  same exclusion; the journaled run still persists expiration. Filtering occurs
  before ranking and pagination, so `complete`, totals and page boundaries refer
  to the effective candidate set.
- Host review-ID completion uses the scoped lookup and accepts only IDs that
  were issued in the complete first-call catalog. A newly appearing candidate or
  truncated lookup is treated as changed host context, not a model repair.
- If canonical admission requests another turn, the wrapper now sends its exact
  issue code and invalid call ordinal/content. An unexpected continuation or a
  failed outcome without a diagnostic is a host defect, not generic model feedback.
- Audited the other atomic rejection routes: identity wire/location/application,
  newly exposed State/Goals, parse/compile, preflight admission, and terminal
  outcome already carry specific errors or affected rows. The narrow amendment
  path remains limited to supported identity, Goal-owner and new-context rows;
  other genuine semantic decisions still use a counted full repair.

## Proof and limits

The focused atomic-validator, Investigation-store and conversation-continuation
suites passed: 33 tests. Scoped Ruff passed. Scoped MyPy found no new errors;
two unrelated missing-module errors remain in the copied checkout. A clone of the
unchanged 42-batch prefix replayed the saved first batch-43 response and its
original focused Search request with **zero model calls**. The exact batch routes
published in one provider response. The original frozen databases and receipts
were preserved. This proves the identified mechanical failure is removed for
that saved proposal; it does not establish answer quality, future first-call
rates, or a live continuation result.

Lifecycle: modified the native batch wrapper, Investigation lookup/store contract
and runtime preview validation; added focused regressions and this report;
superseded the stale pre-run catalog interpretation and generic canonical repair
feedback; retired the duplicate global catalog ranking. Preserved canonical
novelty judgment, Evidence/access checks, journaled expiration, atomic
publication, scripted paths, historical migrations, saved receipts, and paused
workers. No schema, migration, configuration, public API, background job or
temporary compatibility path was added. No cleanup remains from this repair.
