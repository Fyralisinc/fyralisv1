# Bounded real-model human-inquiry trial

Date: 2026-11-10. Runtime: `868210e9`, `codex/learning-from-people-20261109`.
Model: `gpt-6-sol`, medium reasoning; 240 seconds per contact. Learning prompt v75.

**Result: the trial demonstrated a useful question, a valuable simulated answer and improved native
company understanding in one synthetic episode. It did not qualify the complete end-to-end loop.**
A late reported-token limit interrupted the targeted review's return after its native result was
acknowledged. Contributor completion, the colleague answer, cold replay and independent evaluation
were not reached. No further model calls were made.

## What the inquiry actually uncovered

The original Northstar records said OR-42 was marked Done Tuesday and Orion deployed Friday. They
named Maya as implementer/review participant and Noor as the later deployment coordinator. They did
not define Done or explain the interval. The inquirer did not receive the private explanation.

It selected Maya and asked:

> For OR-42, what did the Tuesday 14:00 Done mark mean in relation to the work that led to Orion's Friday deployment? Please correct the recorded sequence if it misses or misstates a step.

The simulated Maya had a fixed private knowledge set. A separate real-model contact answered the
actual question from that set. She explained that Done meant implementation and ordinary CI were
complete; partner replay compatibility sign-off was still required, discussed verbally, absent
from the issue checklist and unowned until Thursday. She reported running it and telling Noor it
passed at 16:00 Thursday. She explicitly could not attribute the entire interval to that step.

The real native reply intake then updated the Orion and Northstar State and the existing inquiry.
It separated implementation, acceptance and deployment; retained the account as Maya's report; and
kept the contribution to elapsed time uncertain. The next real Learning contact read those updated
State entries. It acknowledged a revised work program and chose a narrower follow-up to Noor about
what determined Friday's deployment time after the Thursday pass. It did not establish a general
causal rule or authorize an intervention.

This is consequential new context relative to the supplied records. It changes the interpretation
of Done and reveals an undocumented requirement/ownership gap. The actual generated next direction
was to distinguish sign-off timing from deployment scheduling. A checklist/ownership change could
be investigated; this trial did not demonstrate an operational improvement.

## Executed boundaries and proof limits

| Boundary | Result |
| --- | --- |
| Digital record → identity/Assimilation → State | Real-model intake completed, including a corrected native proposal in the same contact. The exact accepted model/tool transcript was later replayed through native interfaces after a harness failure; no new inference was charged for that replay. |
| Ordinary prompt comparison | An ablated-guide contact selected multiple research questions and advanced an investigation without issuing a person question. The harness incorrectly tried to read it as a human question. Its reader was corrected and a direct regression added. |
| Focused source anchor → question/person | Real model selected its question and Maya, with quoted participation support. No hidden answer, intended recipient or desired conclusion was supplied. This used the existing focused HumanInquiryNeed path, so it does not qualify broad autonomous company discovery. |
| Save the actual reply | Native immutable Evidence and linkage; exact retry replayed. Saving and replay performed zero inference. |
| Reply → native updated understanding | Real identity/Assimilation completed; the next model's native input/read material independently contained the updated attributed State and inquiry account. |
| Targeted Learning review | Native capability publication and final investigation effect were acknowledged. Late usage then raised before the outer pass/worker returned successfully. Accepted effects are not a successful worker completion receipt. |
| Contributor completion / colleague Ask / cold replay | Not reached on this live result. Earlier authored proof is not substituted for it. |
| Misleading-premise second case / independent model evaluator | Not run within this allowance. |

The candidate and ablation did not use equivalent request modes, so no prompt superiority or A/B
quality improvement is claimed. The question is grounded, neutral and answerable within this fixed
persona; one synthetic answer does not establish real employee effort, answerability or business
value. Quality assessment here is the primary assistant's inspection against the sealed facts, not
an independent evaluator-model score or company review.

## Bounds, actual usage and failure

The original allowance was **16 physical contacts, a 1,000,000 reported-input-token threshold,
20,000,000 measured input bytes and a 30-minute live window**. A continuation carried forward the
original settled usage and deadline; it did not open another allowance.

Actual unique cumulative usage:

- 6 physical contacts; all 6 reported, 0 unknown, 0 in flight.
- 1,206,924 reported input tokens, of which 1,004,032 were cached input.
- 13,042 reported output tokens.

The 1M threshold was crossed when the sixth contact reported its usage after inference. The
adapter cannot hard-cap backend input while inference is running. Its budget check raised
`ConversationAllowanceExceeded` even though the model had already submitted an acknowledged native
result. The review's outer completion and later stages were consequently interrupted. Calling this
a successful full-loop run would be incorrect. No allowance was enlarged and no further model
contact was dispatched.

This exposes two practical readiness issues: the full native context is expensive even for one
small episode, and late known usage needs an explicit native handoff that preserves acknowledged
work while holding future dispatch. The remaining qualification is exact zero-call settlement of
that state followed by a real colleague read/recovery and independent value assessment under an
adequately planned, separately authorized finite allowance. Those were not repaired or claimed in
this evaluation task.

## Evidence, custody and changes

[Structured results](artifacts/human-inquiry-live-20261109/results.json) retain the actual question,
answer, before-inquiry view, saved evidence ID, acknowledged native effects, failure and usage.
[Final live receipt](artifacts/human-inquiry-live-20261109/live-02/receipt.json) records the failed
outer run. [Actual model/tool events](artifacts/human-inquiry-live-20261109/live-02/calls/events.jsonl)
and each call's request/response retain the semantic and accounting evidence. The original
[failed comparison receipt](artifacts/human-inquiry-live-20261109/live-01/receipt.json) is preserved.
[Cases](artifacts/human-inquiry-live-20261109/cases.json) separate connected records, each simulated
employee's private facts and reviewer expectations.

The [runner](../../scripts/run_human_inquiry_live.py) requires the existing source-bound native gate
and its own source/case/profile-bound provider-free rehearsal before any paid dispatch. It reserves
every contact through the existing durable ledger, refuses missing proof before charging, and
preserves prior charges across continuation. The optional-question reader fix, ancestor allowance
closure and final native-state archival are harness changes only. No application runtime, prompts,
public contracts, migrations or deployment configuration changed during this trial. The current
provider-free smoke is recorded separately from the live evidence. Current/journey/learnings
records were updated. No new architectural policy or agreement to postpone work was made, so
`decisions.md` and `todo.md` did not need a new entry.

All eight trial/rehearsal databases existing at the end of the live trial were retired with exact
OID/client checks; [final catalog receipt](artifacts/human-inquiry-live-20261109/final-retirement.json).
The final post-run provider-free rehearsal has its own retirement receipt. No company database was
copied. Model/tool/quality receipts remain. Original Alpen data, ledgers, allowances, human pauses
and the independent pilot worktree were not changed. There were no employee messages or deployment.
