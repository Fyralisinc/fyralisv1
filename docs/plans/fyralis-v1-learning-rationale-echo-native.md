# Native rationale-echo qualification

2026-09-22. User authorized testing the sole continuation change identified in the audit.
Maximum four native provider invocations: control, candidate, candidate, control (two pairs).
gpt-5.6-sol medium,600 seconds each, one invocation per isolated native run, no retries/tuning.
Stop on transport or recording failure. A completed semantic failure is retained, not rerun.

Use the frozen source-scope qualification runtime, original selected question/purpose, original
snapshot and pre-Learning database clone. Preserve tool descriptions, Search budgets, evidence,
checkpoint/publication and model instructions. Each run can naturally choose its own searches;
differences in delivered evidence limit attribution to synthesis alone.

Candidate only: LearningMaterialDelivery.context emits an empty search_rationales tuple instead of
repeating prior rationales. Their original tool arguments remain in conversation history and their
stored Search records remain intact. Do not delete history, rewrite accounts, repeat source bodies,
add a model call, or supply the controller mechanism. Control is unchanged. Prototype exists only
in private frozen runtime copies; no active-checkout code is modified during qualification.

Provider-free preflight compares both deliveries over the same saved initial/issued contexts,
including repeated prepare: all fields except search_rationales must be identical; original stored
rationales must remain. Freeze scripts/code/tasks before calls and verify actual initial requests.

Primary gate: autonomously explain continued controller demand causing autoscaler capacity
recreation and why stopping that demand lets node removal hold. A setting name is insufficient;
exact numbers/words are unnecessary. Independently score source acquisition, sync durability,
uncertainty, and preservation through native persistence and zero-call replay. If the source was
not delivered, mark acquisition failure and synthesis opportunity untested, not a synthesis miss.

Advance only if both candidates pass the causal gate and persistence while both corresponding
controls with delivered source fail the causal gate, without factual regressions. This tiny test
would justify separately qualifying transfer on an untouched case, not production adoption or a
general root-cause claim. Otherwise reject this intervention as unqualified and stop this line.
No untouched-case run is included in this four-call diagnostic ceiling.

Lifecycle: private runtime variant, provider-free preflight and immutable live receipts; add report,
plan/artifacts and current/journey records. No active runtime, contract, schema, migration,
configuration, test suite or production prompt changes. No compatibility paths/flags introduced.
Retain private variants as experimental evidence, not active architecture. Preserve historical runs.

## Closeout

First control completed with causal omission; first candidate timed out without CLI/tool events
or output. Stopped after two provider attempts; second pair not run. Hypothesis unresolved,
no active change. See [report](../reports/learning-rationale-echo-native-20260922.md).

## Authorized retry closeout

User explicitly authorized one retry after the timeout. Replacement candidate completed with no
rationale echoes but failed the causal gate despite full source delivery. Both completed arms fail;
second pair unrun because the repeated-success gate cannot be met. Preserve timeout separately.
No active runtime adoption. See the report's retry section.
