# Local-first native joint repair

2026-09-29. Integration branch: `codex/local-first-repair-merge-20260929`.

Status: the local-first host/provider path and focused regressions are
implemented. The [provider-free report](../reports/local-joint-repair-20260929.md)
records the actual selection boundary and checks. No live-model qualification
or full Alpen continuation was run.

## Evidenced requirement and smallest core

The v26 native runner saves a complete atomic proposal but sends most host
rejections to a complete model rewrite. In the frozen Alpen batch-39 run, a
precise identity locator was repaired locally and a subsequent State-owner
binding error caused a full rewrite. In the relationship batch-38 run, the
same broad `joint_response_invalid` classification made a full rewrite lose
material Swan meaning. Batch 40 sent an Investigation admission error to a
full rewrite despite a canonical call ordinal. The user's intended rule is
local repair for every rejection whose target can be identified safely.

The executable core is: host-selected existing JSON paths, a structured
replacement for only those paths, application to the saved proposal, and the
unchanged complete atomic validation. A path is localizable only when the
host can identify the exact existing field or row from structured validation
data or an exact call ordinal. The reviewer can request full repair when the
selected scope lacks enough source context or a row must be added or
deleted. Errors without a trustworthy target still use counted full repair.

## Lifecycle inventory

- Add: path-targeted repair schema/application and focused provider and runner
  regressions, including sibling preservation and wrong-path rejection.
- Modify: native rejection feedback for targetable identity, State-binding,
  and canonical call failures; native provider review routing and its scoped
  prompt and current-position documentation. Keep the durable v26 policy ID:
  the saved proposal and execution contract are compatible.
- Supersede: full proposal regeneration for those targetable failures.
- Retire/delete now: no existing persistence or writer. Keep the v26
  identity-mention, Goal-owner and newly exposed context patch shapes for
  their already proven paths; they remain active rather than duplicating them.
- Preserve: Evidence/identity authority, exact issued handles, source read
  checks, canonical admission, rollback and recovery, scripted/legacy paths,
  historical migrations, failed-run bundles and receipts, and the paused
  full Alpen worker/heartbeat.
- No schema, migration, configuration, background job, public API, or new
  truth store changes. No compatibility flag or dual writer is introduced.

The gate is focused provider-free tests for target selection, schema, patch
scope, rollback/revalidation and full fallback. Saved-response replays can
prove host mechanics; live semantic quality, total cost and production use
remain separate gates.

## Closeout inventory

Added exact-path review and tests. Modified the native runner, provider,
initial-State binder and direct source review. The v26 policy identifier is
preserved for retryable batch compatibility. The
targetable cases above now supersede their full-rewrite path. No runtime
module, migration, schema, configuration, artifact or historical receipt was
deleted. The v26 row-review contract remains for its existing cases and old
recovery; it has one owner, the native provider, and can be retired only after
old pending v26 sessions are no longer resumable and its three cases pass the
same exact-path reviewer with saved-response parity. Broad errors with no exact target
remain counted full repair; this is the intentional escape, not a second
writer. The existing paused-run and live semantic gates remain open.
