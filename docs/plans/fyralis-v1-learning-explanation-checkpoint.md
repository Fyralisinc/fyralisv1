# Explanation before publication — 2026-09-21

Authorized after the positive working-explanation diagnostic. Implement one checkpoint inside the
existing native session, not an additional provider invocation or separate learning subsystem.

Add finish_learning_explanation(seed_id, explanation), carrying a source-grounded account with
uncertainties and next evidence. Persist it in the existing issued conversation JSON with Search
round count. Publish only after a current checkpoint. Additional Search makes the checkpoint stale
without deleting it; refresh before publication. Delay publication instructions and schema until
checkpoint acknowledgement. Preserve the full explanation alongside the final publication reason
when materializing outcomes/inquiries. Final acknowledged model output remains immutable.

Modify native runtime, provider/MCP tooling, request context and scripted/test consumers. Version
prompt and current public snapshot; existing optional JSON serialization supports absent historical
checkpoints, so no table migration. Old acknowledged recovery remains supported; explicit standalone
APIs remain unchanged. No feature flag, second model call, batch change, authority relaxation or
new persistence table. Remove upfront native publication instructions/schema. The original source
qualification and observed-State citation gates stay intact.

Tests: early submission rejection, current/stale checkpoint, durable text, source authorization,
publication/recovery/replay and actual MCP staging. One fresh frozen live known-case qualification,
unchanged original question, same model, no answer hints; assess mechanism/chronology/uncertainty.
Preserve failures. Update current/journey/decisions/learnings; no deferred compatibility cleanup.
