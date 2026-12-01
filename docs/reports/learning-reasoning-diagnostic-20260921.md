# Learning reasoning diagnostic — 2026-09-21

## Outcome

Positive diagnostic: the same model and original question, using the same18 read State entries and
15 retrieved source records, produced the previously missing explanation when asked only to
investigate rather than also decide formal publication. One82.5-second call;37,169 input and2,172
output tokens. No new source search, answer hints, database writes, runtime edits or publication.

It explained re-garbling costs, partner IP allowlists, later complete shutdown and the causal chain
from controller demand through autoscaling to recreated nodes. It connected both infrastructure
configuration warnings to the distinction between a temporary zero-node observation and a durable
shutdown. It also compared STR-4433, a third record already delivered in the preceding live run:
after testing, some S3/PVC state was deleted while chain state remained to avoid regeneration,
re-funding and re-staking. The original source supports this contrast and explicitly records the
shutdown ordering. This is stronger source-grounded synthesis, not new-to-founder validation.

## Instruction and stopping-decision audit

The production prompt explicitly allows raw Evidence to refine an inquiry and its working reason,
but formal assessment/publication requires issued observed-State quotes. It simultaneously asks for
exploration, case selection, grounding/falsification, ownership, inquiry identity, novelty and a
publishable output. The saved run's final reason explicitly says the additional source clauses are
not admitted State. It preserves some restart warnings but leaves out economic/partner consequences
and asks for admitted observations from plans it has already read.

This is not a discovered storage rejection. `_inquiry_source_basis` includes access-checked retrieved
Evidence in an inquiry's source basis, and inquiry creation/update uses the model's reason. The
missing connections were absent from the submitted explanation. The previous1000-character cap is
not present. Nor is there an explicit rule forbidding these connections in reason.

Thus the prompt contains a genuine task tension, not a simple instruction that makes deeper working
understanding illegal. Publication requirements may dominate attention and the original question
may anchor the answer. The diagnostic tests whether the model can reason with that burden removed.

## Frozen experiment

Input copied only the original question, actual read State entries and actual delivered Evidence
records from `learning-structured-source-live-20260921-01`. Repeated immutable records were deduped.
No prior model explanations, audit answer, scoring criteria, additional records or next-step hints
were provided. Retained the shared selection/reasoning guidance. Replaced the publication task and
schema with three free-text fields: explanation, uncertainties and next_evidence. Same provider,
model and medium reasoning effort. One invocation,900-second maximum; no retries.

The request and evidence digest were frozen before invocation. The independent criteria were
regeneration/partner dependencies, durable-shutdown connection and preserved uncertainty about
Testing II/later disposition. All three appeared and were checked against supplied sources.

## What this does and does not establish

The model is capable of extracting these connections from the available records, even with the
original question unchanged. Missing facts and an intrinsically impossible question are therefore
insufficient explanations for the preceding failure. The result supports separating investigation
from publication as the next narrowly targeted change.

It does NOT establish that one prompt clause caused the omissions. The diagnostic also consolidates
context, removes tool/workflow obligations, allows a longer explanatory output and omits prior
assistant history. A single stochastic run cannot isolate their individual contributions. This was
a capability diagnostic on a known case, not a matched causal ablation or proof of production gains.
The explanation remains bounded: it does not establish a universal policy, resolve Testing II, or
prove the retained assets' eventual disposition. No founder surprise was measured.

## Recommended next implementation

Preserve a source-grounded working explanation before asking which portion qualifies for formal
publication. Apply the current admission rules afterward, retaining the richer explanation in the
inquiry even if only part can become learned State. This recommendation does not require relaxing
source authority or admitting raw records as State. Validate that separation through the existing
native session and durable recovery rather than treating this offline response as system success.
No new runtime stage or persistence contract was implemented in this diagnostic turn.

## Artifacts and records

Private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-reasoning-diagnostic-20260921-01`.
Contains frozen runtime, preflight, exact diagnostic input/prompt, response, usage and separate verdict.
Current/journey/learnings updated. No decisions/TODO change: this is evidence for a proposed design,
not an implemented architecture decision or explicit postponement. Historical receipts preserved.
