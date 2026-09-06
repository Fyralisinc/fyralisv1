# Coherence live checkpoint continuation — 2026-09-06

The new gate intercepted the exact original stale KEEP failure in a fresh live B6 proposal. It then
rejected the repaired proposal and exhausted the one-repair budget. B6 failed closed: its complete
State and investigation effects were not committed. This qualifies interception and fail-closed
behavior for this case, not successful repair or the full changing-company story.

## Run and restoration

Runtime/core repair362faf1e, executed on committed evaluation runner
`6a7042df2c8f95bff3d394d6de44ad1aeb3045fb`, source digest
`30189a593e81af047bb6a78dedb3f908619e312a868decb7ac2ffd9bf81fa0ad`.
Exact-byte preflight restored the passed B5 dump, verified State versions/current State/batches/
investigations against its snapshot, and reached the next Reconciliation request with zero provider
calls. Its disposable database was dropped after saving proof. Live restored a separate clone and
rebound only the cursor's runtime digest and clone database identity; tenant, execution identity,
configuration, corpus and cursor101 remained unchanged. No B1–B5 provider calls were repeated.

- Preflight: `artifacts/evaluation/changing-company-story-v2/coherence-preflight-20260906T153757Z`.
- Live: `artifacts/evaluation/changing-company-story-v2/coherence-live-20260906T153821Z`.
- Retained live DB: `fyralis_coherence_224e5ad2d020`.
- Passed source dump SHA256:
  `23656dd397878afedeffed57b77c4e40216c5e18e7f5e475ec41a831f3e0bd9f`.
- Final failed-state dump:489738bytes, SHA256
  `ea45a3097d6e5b8a9e84477d0a02221a68d2388384ab8f02e4787d0768a2b331`.

Frozen sol medium,180-second timeout,zero transport retries. Five new physical calls completed;
38 inherited calls plus5 gives43 against the unchanged128 ceiling. No timeout, Search, Learning or
Question call occurred in this continuation. B7/B8 did not start. One authorized attempt, no retry.
The live receipt's `preflight_passed:false` indicates that the live invocation did not execute the
preflight sentinel; the separate required preflight receipt passed and was verified before dispatch.

## What the live calls established

1. Reconciliation corrected A's January approval duration to five days, preserving granted approval
   and historical time scope. That correction committed successfully.
2. B6 Assimilation proposed Orbit's public February14 target, conditional on acceptance tests, but
   retained entry `olste_dfdea0b335fc951dca9344d54e6ac5c7`: Project A depends on Lyra's gateway for
   Orbit's January31 deployment. The new gate paused before any B6 finalization write.
3. The independent read-only audit accepted two historical incident facts and rejected that dated
   dependency as stale. It said the dependency could be historicized or restated as continuing.
4. Repair changed the statement to past tense, explicitly identifying the now-superseded January31
   target. It preserved the Orbit reschedule and remaining facts.
5. Re-review rejected that same entry because historicizing the whole dependency lost independently
   useful current gateway-dependency meaning. The one permitted repair was consumed; the journal
   terminalized as `semantic_repair_exhausted`, with no State or investigation receipt.

The audit-inflight snapshot and final failed snapshot have identical active State, State-version
history and investigations. The original conditional January31 Orbit State consequently remains in
this failed clone; no partial February14 update was committed. Incoming Evidence is retained for
recovery. The native cursor is122, but B6 is failed with20 members and only five complete batches.
Cursor122 must not be treated as a passed checkpoint or used to skip the failed batch.

## Diagnosis and next boundary

The initial KEEP error is now detected. The remaining failure is inconsistent preservation guidance
across audit and repair: the first audit explicitly allowed historical scope, repair chose it, and
the second audit required retaining a continuing relationship. The frozen B6 rubric also allows
explicitly historical old dependencies. Therefore the second rejection alone does not establish
that repair violated the rubric; it applies the continuing-relationship requirement from the audit
prompt. This is a semantic convergence failure, not malformed transport or absent repair findings.

The entry combines two meanings: a gateway dependency and a deployment-target qualifier. A robust
repair should preserve the continuing relationship while marking/replacing the superseded target,
rather than converting the entire relationship to history. Audit and re-review need the same
preservation criterion. Increasing retries alone would not resolve this ambiguity. No further
runtime repair or live retry was made during this qualification turn.

## Evidence, lifecycle and closeout

Actual prompts, schemas and raw/typed outputs are preserved in physical001–005 and model-calls.jsonl.
The versioned `semantic-adjudication-v1.json` records findings separately from the original receipt.
Original31-file run manifest and all45 files in the source failure bundle verified unchanged; a
new v2 manifest covers the appended adjudication and archive listing. Final dump hash and pg_restore
archive listing verified. Original main and source databases untouched.

Added only the narrow evaluation checkpoint runner and its plan; no product contract, schema,
migration, registry or runtime change. Removed the named preflight clone; preserved its proof/dump,
the live failure clone, original B5/failure artifacts and all receipts. Journey, decision, TODO and
learnings records updated. Full story, Learning recovery, B7/B8, registry and production remain
unqualified/deferred. Any later authorized retry can reuse the immutable passed B5 dump.
