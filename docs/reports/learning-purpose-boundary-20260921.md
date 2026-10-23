# Decision-purpose explanation-boundary contrast — 2026-09-21

## Result

Mixed evidence: candidate2/2 and control1/2 complete scoped explanations. The first pair's advantage
did not repeat cleanly; no runtime change, extra reconstruction stage or further live test was made.
This is a bounded diagnostic of explicit purpose, not a root-cause finding or native qualification.

## Actual boundary and limitations

The original native run used --ephemeral. Its saved process stdout is absent, and no corresponding
persisted session was found in the expected session directory. Receipts retain the initial prompt
and tool result bodies, not a resumable session or complete assistant/tool-call transcript. We did
not modify session internals or pretend to fork the original model state.

Both arms received an explicitly labeled reconstructed continuation: exact initial prompt and all14
recorded result events before finish_learning_explanation, in chronological order, including repeated
material. Missing assistant messages, tool-call arguments and internal state were not invented.
The result was422,203 characters in control. Publication material and the saved explanation were
excluded because they followed the selected boundary. Source results and State reads remained in
their original order; this was not the earlier deduplicated source-first packet.

Both ran in fresh provider sessions with the same frozen runtime, model gpt-5.6-sol/medium,
600-second deadline and an explanation-only diagnostic output envelope. Tools were unavailable;
the output represents what would be supplied to the checkpoint. No actual checkpoint/publication or
database write occurred. This shared envelope and reconstructed history differ from the live native
protocol; positive findings could not justify claiming native or persistence success.

The candidate alone appended this sentence:

> Purpose of this explanation: assess which portions of the reported resource-reduction approach can be repeated, under which conditions, and what remains unknown.

Exact prompt comparison verifies no other arm difference. No controller answer, quantities or
mechanism checklist appeared in that added instruction. The private rubric assesses decision-relevant
meaning rather than exact terminology. All inputs and stop rules were frozen before the first call.

## Pair results

| Run | Complete | Seconds | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| pair-1-control | No | 55.8 | 124,653 | 1,411 |
| pair-1-candidate | Yes | 57.7 | 124,374 | 1,482 |
| pair-2-candidate | Yes | 83.6 | 124,374 | 2,180 |
| pair-2-control | Yes | 60.4 | 124,655 | 1,526 |

Control1 preserved costs, partner dependency, later complete shutdown, sync durability and the
STR-4135 contrast, but omitted the observed controller-demand/intervention chain. Both candidates
explained that continued demand recreated nodes and pausing reconciliation let zero hold, separately
from later synchronization risk. Control2 also explained that chain correctly. All retained limits
on policy attribution, Testing II outcome and subsequent verified durability.

The same investigator scored outputs with arm identities visible, not independent/blinded judging.
A narrower defensible control answer can fail the operational adequacy rubric without every sentence
being false. The changed purpose also clarifies desired scope, so a future stronger result would not
by itself demonstrate a general increase in reasoning capability.

The predeclared rule required repeated candidate improvement against failing controls before further
qualification. That condition did not hold across both pairs. Four calls exhausted the diagnostic
ceiling; no tuning/retry or runtime alteration followed. Candidate2/2 versus control1/2 is suggestive,
not a reliable effect estimate. Do not reinterpret it as zero possible benefit or definitive anchoring
causality. Native context/history/presentation remain unresolved contributors.

## Receipts and disposition

Private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-purpose-boundary-20260921-01`.
Inspect protocol.json, pair-*/prompt.txt, schema.json, exact physical requests, outcome.json,
score.json, usage.json and verdict.json. Frozen hashes and actual model prompts verify. The reused
runner's stage label says source-first-contrast; it is an inherited diagnostic label, not evidence
that this packet used source-first reordering. Actual bytes and protocol define the intervention.

Only reports/current/journey records changed. No prompt, tool, schema, migration, source data,
production setting or batch size changed. No architectural adoption or cleanup deferral required
decisions/TODO edits. The reviewer-proposed additional reconstruction operation remains rejected.

Total usage: 498,056 reported input tokens and 6,599 output tokens across four physical calls.
