# Native rationale-echo qualification — 2026-09-22

## Result: comparison incomplete

The first control reproduced the causal omission despite acquiring the full controller record.
The first candidate timed out at600 seconds with zero CLI events, tool calls, response bytes or
reported model turns. The campaign stopped at that execution failure, as predeclared. The second
pair did not start. There is no candidate explanation to judge; the hypothesis is unresolved,
not supported or rejected. No active runtime change was made.

## Intervention and controls

[Protocol](../plans/fyralis-v1-learning-rationale-echo-native.md) allowed four native calls maximum,
control/candidate then candidate/control, gpt-5.6-sol medium,600 seconds each, no retries or tuning.
Frozen source-scope runtime, selected question, source snapshot, budgets and publication path were
held fixed. Runtime copies and separate database clones were isolated from current production work.

The only candidate code change was one field in LearningMaterialDelivery.context:
`search_rationales: ()`. It suppresses re-emission in tool results while retaining the original
model-authored tool arguments in conversation history and rationales in persisted Search records.
It changes no instructions, mechanism cues, Search execution or explanation schema.

Provider-free preflight used the same saved initial and expanded contexts, including a repeated
prepare. Control/candidate outputs differed only in search_rationales. Both left the input contexts
and stored rationales unchanged. File comparisons found only learning_material.py changed in
candidate runtimes and no source-file differences for controls. All frozen files verified after
the attempts. Actual initial prompt/schema matched the prior native baseline and each other.

## Completed control

The control requested STR-4060 and STR-4409 roots, received the controller comment, and made three
Searches. It also investigated STR-4029 and STR-4411. The checkpoint describes staged retention,
paused FoundationDB, later cleanup uncertainty and the manual-sync restart warning, but does not
explain ongoing controller demand causing the autoscaler to rebuild removed capacity. A setting or
paused-state mention alone does not satisfy the causal gate.

It completed after317.82 seconds and13 paired Learning tool calls, ending as an investigation.
Checkpoint readback matched exactly; stored rationales remained intact; all608 pre-existing State
rows were unchanged; replay used no new model call. Returned rationale counts were0,1,1,2,3.
Reported usage:974,649 input tokens (878,720 cached),7,447 output tokens.

## Candidate execution failure

The candidate server started and the initial provider request was recorded. The CLI process emitted
no progress events, stdout or stderr throughout the wait. Timeout was recorded at600.047 seconds,
followed by server shutdown. The process was no longer present at closeout. There was no observable
Learning tool invocation, so the candidate delivery behavior was not exercised by the model.
The initial prompt was identical to control; this stall occurred before observable application of
the rationale-echo intervention. The internal reason for the stall was not diagnosed.

The harness records one physical provider attempt, zero reported turns, zero output bytes and
unknown token usage. Do not interpret missing usage as zero billed tokens or as proof that no
remote execution began. The error is `CodexCliTimeout: Codex CLI exceeded the 600s deadline`.
No retry was attempted. The remaining two frozen inputs were not executed.

## Disposition and evidence

The experiment cannot establish whether repeating rationales causes the omission or whether
suppressing them improves autonomous understanding. Control reproduction alone is not a treatment
comparison. Preserve this incomplete result; do not adopt the candidate or label it a failed
semantic remedy. No untouched-case qualification was reached.

[Public verdict](../../artifacts/learning-rationale-echo-native-20260922/verdict.json),
[completed-control verification](../../artifacts/learning-rationale-echo-native-20260922/verification.json),
and [preflight](../../artifacts/learning-rationale-echo-native-20260922/preflight-summary.json).
Private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-rationale-echo-20260922-01/`.
It retains frozen runtimes, candidate/control inputs, preflight outputs, exact requests, journal,
control checkpoint/readback/replay, candidate timeout/failure-state dump and unexecuted pair inputs.

Added experimental artifacts, plan/report and current/journey records. Prototype change exists
only in private frozen copies retained as evidence. No active source code, production prompt,
contract, schema, migration, configuration or test suite changed; no compatibility path introduced.
No production cleanup or architectural adoption requires decisions/TODO/learnings changes.

## Explicitly authorized retry — 2026-09-22

The user subsequently instructed “retry”, authorizing one replacement candidate attempt. The
original timeout, database and verdict remain preserved; this section adds a new result rather
than rewriting the failed attempt. The replacement used a new isolated database/receipt directory.
Candidate source code, selected task and baseline Evidence/State dumps were byte-identical to the
failed attempt. Actual initial prompt/schema matched the control. No experiment tuning occurred.

The retry completed in321.02 seconds with16 paired Learning tool calls and three Searches. All
returned rationale counts were zero; the original model-authored rationales remained stored. The
full controller record was delivered through STR-4409/STR-4060 issue-root reads. The model followed
STR-4411 and preserved the later durable shutdown in its checkpoint. It improved the explanation
of STR-4060's deliberate reversibility but again omitted controller demand causing autoscaler
capacity recreation and why stopping that demand makes node removal hold. Paused FoundationDB
and synchronization durability are discussed; the immediate demand/capacity dependency is not.

The primary causal gate therefore fails for both the completed control and replacement candidate.
The candidate preserves the sync warning and lifecycle uncertainty, but those do not satisfy the
missing autonomous explanation criterion. No benefit is established in this pair. This does not
prove rationale echoes can never contribute; it shows the specific suppression is not a sufficient
remedy in the observed run.

Exact checkpoint persistence was verified in issued context and inquiry materiality. All608 prior
State rows were unchanged, stored rationales were preserved and completed replay used no new model
call. Reported retry usage:1,090,279 input tokens (986,240 cached),7,512 output tokens. Total campaign
attempts are now3 including the timeout, with2 completed quality runs. The second pair remains
unrun: the user authorized one retry and this candidate failure already prevents the predeclared
both-pairs-success gate. No active runtime change or untouched-case qualification follows.

[Retry verdict](../../artifacts/learning-rationale-echo-native-20260922/retry-verdict.json) and
[verification](../../artifacts/learning-rationale-echo-native-20260922/retry-verification.json).
Private receipt directory: `pair-1-candidate-retry-1/` within the original experiment bundle.
No production code, contract, schema, migration or configuration changed. The private variant
remains only as experimental evidence. Current/journey/plan updated; no architectural adoption,
explicit deferral or new proven causal lesson requires decisions/TODO/learnings changes.
