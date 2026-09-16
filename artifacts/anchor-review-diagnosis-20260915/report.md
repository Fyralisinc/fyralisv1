# Anchor no-change decision: instrumented diagnosis — 2026-09-15

## Outcome

The replay captured an incorrect initial no-change explanation and a later correct proposed update.
It did not persist the update: final validation rejected an unrelated Object-handle typo accepted in
the first staged draft. That validation-timing defect is now repaired and verified offline. The
semantic no-change weakness remains unqualified; no second paid call was made.

The original failed run's explanation remains unavailable. These conclusions concern the new replay,
whose input/schema and complete frozen request exactly match that earlier run.

## What the model actually submitted

The first draft proposed no changes. Review returned 21 source/State pairs, including Anchor's answer:

> Harbor rollback remains a separate incomplete dependency and the acceptance alone does not authorize customer-feed enablement.

The stored entry's effective date was August 3. The supplied drill-passed Evidence was August 5/6.
Other visible State contained later history through August 26.

The model attempted to acknowledge Anchor using this explanation:

> The August 6 excerpt is bounded historical context: later issued State already records the completed drill, accepted pilot scope, feed enablement, and the August 26 ownership handback, so it neither contradicts nor changes the current answer.

It reused that explanation for seven review items. Fourteen other items shared another explanation.
The error in the Anchor explanation is concrete: information being recorded in other later State does
not make this older still-current answer correct. The rationale refers to the overall later snapshot
and unrelated developments instead of resolving this entry's explicit incomplete-drill clause. This is
neither a missing-source explanation nor a genuine disagreement between attributed perspectives.

That first acknowledgment was rejected because Anchor's review ID was truncated. The next amendment
acknowledged the other 20 items and left Anchor alone. The returned packet then contained just Anchor
and the same source comparison. The model proposed:

> Harbor rollback was a separate dependency and subsequently passed on August 5; Anchor acceptance alone did not authorize customer-feed enablement.

It retained the earlier 30/30 result, zero observed duplicate rows, single-region limit, injector-setup
diagnosis, and remaining evidential limits. It also supplied an entry-specific explanation identifying
the obsolete incomplete-rollback qualifier. One proposal initially used `disposition:current` instead
of `state`; the tool rejected it and the model corrected that enum. Final review settled.

The narrowing preceded the improvement. This supports a focused-review hypothesis, but it is not a
controlled demonstration that batch size caused the error: extra deliberation and model variability
also changed. The diagnosis is based on public submitted explanations, not hidden reasoning.

## Why the correct proposal was not saved

The initial ordinary response included an unchanged Alex C entry under a mistyped Object handle:
`h_3e6a13d8be7dff6cb41f3d17` instead of the issued `h_3e6a13d8be79b78b09f32d17`.
Staging checked source-review candidates but did not validate retained response Object handles.
It therefore locked an invalid envelope. The model itself supplied the correct handle in subsequent
restaging, twice, but replacing an existing draft through stage is prohibited. Amendments edit source
candidates and review acknowledgments, not this retained response row. The typo survived to final
canonical parsing, which rejected the whole result. It was not the reason for the semantic no-change
judgment; it was a separate obstacle to publishing the later correction.

An exact offline replay reproduced all eight tool results and the final parser error. An evaluator-only
counterfactual replacing only the already-model-corrected handle passed parsing. No inferred/fuzzy
identity mapping was used and no database was modified by that experiment.

## Changes and validation

1. Existing opt-in MCP State review receipts now retain the submitted arguments alongside results,
   including acknowledgment reasons and rejected requests. Normal metadata logs remain content-free.
   There is no new sink, flag, prompt requirement or model-visible field. Deep copying before callback
   execution preserves what was submitted. Recording disabled, enabled and failing produces identical
   real-MCP schemas and responses in tests.
2. `question_review.normalize` now rejects an unissued Object in retained response rows before draft
   creation. This moves an existing identity requirement earlier; it does not impose semantic consensus,
   infer identities or automatically repair an ID. The final canonical parser retains its safeguards.
   The check is shared by ordinary adaptation and reviewed envelopes, not a Rook-specific workaround.

The real-MCP regression proves a rejected invalid first submission does not lock the session and a
corrected submission can stage and settle. Captured offline replay after the fix rejects the bad first
submission, accepts the model's corrected submission, applies its already-recorded amendments with
new host-issued draft digests, and passes both parsing and compilation. Pending review counts are
21 → 1 → 8 → 0. This is provider-free protocol/compiler proof, not a fresh semantic or persistence pass.

- Initial diagnostic suites: 33 passed.
- Provider suite after the validation repair: 390 passed; these overlap, do not add the counts.
- Final Ruff, mypy and public contract checks pass.
- No database schema, migration, tool schema, semantic policy or prompt change; no path retired and
  no temporary compatibility path added. Historical artifacts and existing diagnostic result fields
  are preserved. No automatic consensus, forced rewrite or global KEEP requirement introduced.

## Live run and provenance

One physical `gpt-5.6-sol:medium` invocation; about151 seconds harness elapsed. Eight review tool calls,
including four rejected operations. Runtime repair count is zero, but this must not hide the four tool
rejections. No Search, no automatic identity resolution, no additional model calls on replay.
603,366 input tokens, including533,888 cached; 7,015 output tokens, with1,821 reasoning output separately
reported by the provider. These are recorded counts, not a monetary-cost estimate.

The fresh clone is `fyralis_anchor_diagnosis_9a908ad137`. The old run ID and clock were retained in this
separate database solely to reproduce the frozen input exactly. Source and original complete-run
fingerprints matched the earlier receipt before cloning and remained unchanged afterward. State
versions and effects in the clone are unchanged. Final disposition was `failed_retryable`, replayed
without another provider call.

Deliberately scoped comparison uses the earlier candidate v80 perspective prompt; local main at
77c95458 uses v78. Rendered prompt/schema and frozen request equality were asserted before and at the
paid call. The diagnostic run differed from the preceding run only in optional receipt recording and
the prior harmless unused-variable rename. The early Object check was implemented AFTER this live
receipt, with offline proof only. No merge, push or full Rook rerun.

## Next semantic experiment

Test whether a smaller, answer-specific review presentation reliably distinguishes an existing
current clause from facts recorded elsewhere. Preserve source attribution, effective dates, scope,
original qualifications and the option to retain real disagreement. Compare against the same frozen
batch and a control where historical or differently scoped claims should remain unchanged. Do not
claim that another general prompt instruction is sufficient: the existing policy already says that
recording a fact somewhere does not update every affected answer.

## Receipts and lifecycle closeout

`evaluation.json` links the target, attempted no-change explanation and later proposal.
`live/tool-results.jsonl` contains exact public arguments/results; `live/provider-exception.json`
contains the final failure. `offline-replay.json` records reproduction before the early-check fix;
`early-owner-replay.json` records the post-fix compiler proof. The older offline_replay.py is an exact
pre-fix reproducer and intentionally no longer reproduces acceptance under the repaired runtime.

Updated journey and learnings records. No decisions-ledger change: no new semantic policy or
architecture was selected. No TODO change: there is no new explicitly agreed deferral. Nothing was
deleted; the result-only diagnostic blind spot and late owner-check placement were repaired for new
executions. Failed receipts and the original databases remain intact. Semantic reliability remains
open because this single replay does not qualify a focused-review intervention.
