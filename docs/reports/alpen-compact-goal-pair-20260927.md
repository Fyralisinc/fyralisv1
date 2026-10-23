# Compact State and distinct Goals: matched prompt test

2026-09-27. Two new paid GPT-6 Sol/high calls on the original 22 batch-two
records and identical pre-batch checkpoints. Full Alpen and heartbeat stay paused.

## Intervention and provenance

Both databases clone the original experiment prefix with 30 State versions and
five Goal versions. Both arms use the same newly frozen current-local runtime,
native v136, including the already-tested first-letter locator correction and
localized repair workflow. Historical v135 bytes remain unchanged.

Base requests and schemas match exactly. Compared with the earlier frozen-v135
control request, the fresh initial request adds only the 189-character explanation
that host repair continues the same conversation; source/State/Goal content is
unchanged. Subsequent Search uses the current frozen reader in both arms.
The earlier broader candidate is a historical reference, not a matched third arm.

The hybrid retains the control's smallest-change and compact-belief instructions
and adds 577 characters:

> Write compact State updates that preserve material facts, conditions and uncertainty.
> Separately preserve each distinct continuing desired outcome as a Goal. Recording a pursuit
> in State does not replace its Goal; existing Goals cover it only when they express the same
> outcome. Keep independently achievable outcomes distinct. Keep Goal wording concise, and
> retain inferred standing and tentative scope when adoption is unconfirmed. Return only the
> actual updates in the issued schema, without omission explanations or an extra review pass.

No expected named answers, coverage fields, review stage or extra tools were added.
Goal definition, schema, model/high, 600-second deadline and budgets are fixed.
Each arm was capped at one paid invocation. Pre-call request/hash checks passed.

## Measured results

| Measure | Fresh control | Hybrid |
|---|---:|---:|
| Paid calls | 1 | 1 |
| Model/tool conversation seconds | 299.51 | 371.94 |
| New canonical State versions | 26 | 24 |
| Saved State statement characters | 11,405 | 11,150 |
| New canonical Goals | 2 | 5 |
| Saved Goal desired-state characters | 252 | 780 |
| Reported input | 418,258 | 274,977 |
| Reported cached input | 342,656 | 212,224 |
| Reported output | 8,972 | 11,507 |
| Reasoning output, included in output | 2,566 | 4,621 |
| Non-reasoning output | 6,406 | 6,886 |
| Search calls | 2 | 2 |
| Object lookups | 3 | 1 |
| CLI-observed tool seconds | 17.048 | 17.025 |
| Repair requests / paid repairs | 0 / 0 | 0 / 0 |
| Exact batch routes published | 22 | 22 |
| Zero-call replay | Passed | Passed |

The hybrid takes 72.43 seconds more, or 24.18%. State text is 2.24% shorter;
non-reasoning output is only 7.49% greater. Reasoning output is 80.09% greater and
accounts for 2,055 of the 2,535 additional output tokens. These token measurements
do not identify the precise latency contribution: outside tool intervals, time
includes input processing, reasoning, generation and provider/network waiting.
Direct tool time is effectively equal; no repair or additional Search round
explains the extra time.

Full experiment arm wall times are 362.55 and 435.70 seconds. They include source
preparation, an intentional pre-call release barrier and host work; they are not
unmodified production end-to-end batch latency. Total reported usage is 693,235
input, 554,880 cached input, 20,479 output and 7,187 reasoning output. Reasoning is
included in output, not an additional independent billable total.

## Source-first semantic result

| Selected source-supported outcome | Control Goal | Hybrid Goal |
|---|---|---|
| Future Bitcoin mainnet support | Yes | Yes |
| Proof-generation efficiency | Yes | Yes |
| Alchemy deployment on testnet | No | Yes |
| Engineering knowledge sharing | No | Yes, person-only |
| Delivery accountability and planning | No | Yes, person-only |
| Borrowing-distributor integration solution | No | No |
| M2 deployment, pending at retrospective | No | No |
| Broader engineering review participation | No | No |
| Internal/public engineering documentation | No | No |

These are nine selected review cases, not a universal gold standard or proof
every historical pursuit remains active at the company cutoff. The M2 source
supports pending deployment at retrospective time; neither later completion nor
current-cutoff persistence is inferred. The exact prefix already has the borrow-kit
State details, so absent new State versions for that meaning are not a loss.
The prior ecosystem/distribution Goal does not explicitly contain the distinct
integration-solution outcome. Turnkey's prior cookbook has a different owner.

The three additional hybrid Goals are meaningful and preserve inferred standing
and tentative/adoption uncertainty. No equivalent same-owner duplicate was found
within new Goals or against the five prior Goals. However, knowledge sharing and
accountability are owned and grounded only on the native Notion person. Actual
company-owner and company-linked Goal reads miss knowledge sharing in both arms.
Recording more Goals does not solve company visibility.

The hybrid also retains the concrete prospective Morpho/day-one, Circle USDC,
Agora AUSD and Fluid report in one compact company State, with unresolved source
labels and uncertain deployment scope. The control leaves the broad prior
distribution summary without these explicit arrangements. Both retain important
selected constraints: conditional STR-1936 attack and unknown empty-batch premise,
dated STR-3315 dependencies, historical M2 deployment absence, documented versus
completed migration, and ordinary Turnkey signing versus deeper services.
State packing/ownership and Object creation differ between arms; semantic identity
parity and exhaustive source coverage are not established by these checks.

## Decision

Partial success: the targeted rule adds three useful Goals and explicit ecosystem
facts while keeping State compact. It does not reproduce the broader candidate's
nine Goals, resolve company grounding, or retain the matched control's latency.
Do not promote the prompt or silently authorize another paid experiment. The
broader candidate's earlier nine Goals and 588.99-second time are historical
context, not evidence of a controlled speedup from this hybrid.

No host rejection occurred, so no validator fix was required here. Both canonical
publication and zero-call replay passed. No live Ask answer, full-company quality
or universal completeness/speed claim is made.

## Lifecycle and artifacts

Added: experiment plan/scripts, frozen current snapshot, two diagnostic databases,
requests, traces, call accounting, exact readback/replay and source review receipts.
Modified: current/journey/TODO reflect the completed partial result.
Superseded/retired/deleted: nothing in the production runtime.
Preserved: earlier experiments, all failures, historical/frozen bytes and full-run
pause. No runtime prompt, validator, schema, migration, model, configuration,
background worker or deployment changed. No compatibility path was introduced.
The copied runtime and diagnostic databases are retained evidence; no production
consumer uses this policy or either experiment script. Learnings/decisions need
no new entry: this single pair did not establish a new reusable causal conclusion
or adopt a behavioral/architectural decision. Existing quality gates remain open.

Bundle:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/compact-goal-pair-20260927-01`.
Primary receipts: `manifest.json`, `request-comparison.json`,
`historical-request-delta.json`, `comparison.json`, `source-review.json`,
both `semantic-inventory.json` files and `closeout-proof.json`.
The full target remains exactly 26,351 Evidence records, 164 published records,
220 State versions and 43 Goal versions. No frozen worker was launched.
