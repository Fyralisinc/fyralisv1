# Alpen saved repair-call audit — 2026-09-24

This is a read-only audit of saved CLI event streams and MCP review receipts.
The operator-paused Alpen production database, isolated trial databases, model
calls, and historical receipts were not changed. Counts below refer to tool
submissions within one physical CLI call, not separate physical model calls.
An accepted State stage proves mechanical admission, not complete company
understanding.

## Recent same-model traces

| Isolated trace | First State stage | Rejected State submissions | Final State path | What the saved trace shows |
| --- | ---: | ---: | --- | --- |
| v125 material-delta batch four | 150s | 0 | one accepted stage; 156s CLI | Mechanically fast, but the saved semantic adjudication failed: important UI-owned State and Goals were missing. Zero repairs is not a quality gate. |
| v125 native batch four control | 144s | 2 stages | third stage accepted; 175s CLI | Both rejections were `ambiguous_object[bridge]`. |
| v126 company-fallback continuation, first three calls | 267s / 172s / 103s | two rejected amendments after one ambiguous-bridge stage; one existing-belief-shape stage; none in the third call | targeted amendments settled the first two calls; the third had two accepted stages | The third call's second accepted stage is a revision, not a rejected repair. The continuation later paused, so do not call it a complete run. |
| v126 independent-updates batch four | 210s | one rejected stage, one malformed amendment, eleven further rejected amendments | one amendment settled at 466s; another full stage settled at 534s; 537s CLI | The first error was a non-null `stable_question` on existing entries. A five-row amendment guessed an out-of-range index. Subsequent canonical errors repeatedly reported `state_uncertainty_not_supported_by_basis` on changing call ordinals. |

The v126 independent call made 13 amendment attempts, 12 unsuccessful. Its
first stage proposed 16 State belief rows and its final full stage contained
14; the two dropped rows were company-fallback bridge reports. The receipt
records 12 State effects and no partial/abstained batch. That does not settle
whether the dropped source meaning was invalid or lost: the preserved source
text supports factual bridge statements, but the identity/grounding question
requires separate adjudication. From first Stage to CLI finish took about
327 seconds. Only about 48 seconds across all Stage/Amend tool callbacks were
measured; the remainder includes model generation, provider wait, streaming
and CLI continuation, which these receipts cannot separate.

The earlier same-model v115 control shows the historical interface cost more
starkly: five rejected complete stages, seven rejected amendments, eight full
draft reads and one accepted amendment; its first stage was at 197s and the
CLI finished at 427s. The v119 and v120 variants each had one ambiguous-bridge
stage rejection and one successful amendment. The v116/v117 ledger experiment
is analyzed separately in `alpen-artifact-ledger-root-cause-20260923.md`;
v117 also had five stages, three amendments and six full reads. These runs
used differing prompts and identity delivery, so their total durations are
not controlled effects of any one repair change.

## Repair categories and avoidability

1. **Wire shape and edit addressing — avoidable system friction.** An existing
   State entry carried a non-null `stable_question`; the parser required null
   but reported no affected Object/row path. The model guessed five belief
   positions and one was outside the saved draft. Earlier sparse-v2 traces
   repeatedly submitted an invalid belief envelope. The host knows the exact
   field contract and saved row indices. A field-specific path diagnostic or
   safe normalization of a redundant unchanged question can prevent guessing;
   a bounded path amendment can preserve every unrelated row. The new
   localized-repair implementation supplies the path-edit mechanism and
   forbids same-session full restaging of a rejected draft, but it has not yet
   been live-tested against these saved attempts.

2. **Ambiguous Object wording — sometimes system-caused, sometimes a real
   identity question.** `bridge` repeatedly matched multiple Objects in
   v115/v119/v120 and later isolated runs. A cited, explicitly selected
   Bridge UI owner now has a narrow self-reference allowance, but the company
   fallback case is different: it retains an unresolved subject without
   pretending the company owns that identity. A blanket relaxation would
   invent a binding. The system should report the exact span and competing
   source-grounded candidates; then one local edit or deferred identity
   decision can settle it. Some first rejections may still be justified.

3. **Opaque source-grounding failure — the v126 repeated-repair loop.** The
   canonical error named `state_uncertainty_not_supported_by_basis` and
   `add_1`/`add_2`, but not the problematic mention or source relationship.
   As the model removed or changed rows, `call_8` became `call_7`, then lower
   ordinals, and the same error recurred. This is a poor diagnostic for a
   mutable proposal. The *repeated loop* is avoidable with stable saved paths,
   offending text spans and a clear distinction between unsupported factual
   claims, ambiguous identity, and permissible unresolved attribution. The
   host must not automatically accept an actually unsupported claim.

4. **Missing workflow context or bookkeeping — partly avoidable.** Saved
   traces also show an Investigation novelty lookup required before opening,
   a Goal revision missing newer State evidence, and an old requirement to
   account for every trigger exactly once. Current material-delta output
   removes model-authored no-change bookkeeping, and this change can amend
   Goal/Investigation branches without resending State. Issued inquiry and
   newer Goal context should be surfaced before the first proposal; whether
   an inquiry or Goal is substantively warranted still needs model judgment.

5. **Identity protocol errors — avoidable input-contract turns, but not all
   identity reasoning.** Recent GPT-6 comparison traces rejected exact quote
   mismatches, an omitted previously submitted mention, an unissued opaque
   handle, and a catalog-only Object used as a write target. Better source-
   scoped selectors, explicit write-target sets and preserving pending
   decisions can prevent these protocol retries. The trusted identity choice
   and source authority check should remain.

The highest-confidence avoidable calls are the malformed edit, repeated full
draft submissions/reads, and field-shape retries whose valid value follows
from already issued context. The v126 grounding loop is the largest recent
cost, but its semantic resolution needs a source-grounded case review; simply
loosening admission to make the call pass would risk losing the product's
meaning. Repairs occur after a long pre-stage interval, so eliminating every
repair alone cannot establish a twofold whole-batch latency improvement.

Primary evidence: `qualification-20260924-independent-updates-v126/batch4-v126.calls/call-001-review.jsonl`
and `call-001-events.jsonl`; `qualification-20260924-company-fallback-v126/through-batch8.calls`;
`qualification-20260924-sparse-rebased-v125/native-batch4-v125.calls`;
`qualification-20260924-material-delta-v125/batch4-v125.calls` and
`qualification-result.md`; `qualification-20260923-sparse/think-v115-control-next22.calls`;
and the preserved v119/v120 call directories. All directories are under the
private `~/fyralis-company-trial-alpen/` root.
