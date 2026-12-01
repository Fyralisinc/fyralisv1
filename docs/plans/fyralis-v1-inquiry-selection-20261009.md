# Inquiry selection with room for discovery

Date: 2026-10-09. Status: implemented provider-free candidate; live semantic quality unqualified.

## Requirement and evidence

Routine missing confirmations must not automatically become persistent inquiries. A question can
instead earn investigation through a concrete consequence or an evidence-grounded anomaly,
connection or pattern worth explaining. Discovery need not have an immediate business payoff.
Deferring investigation must preserve source observations and justified uncertainty, without
inventing State or deleting clues. Existing inquiry authority, access, grounding, publication,
budgets and human pauses remain intact.

The [Alpen335 audit](../reports/learning-inquiry-root-cause-alpen335-20261009.md) found an assurance
checklist pattern despite historical prompt guidance against routine monitoring. The earlier
[selectivity plan](fyralis-v1-investigation-selectivity-and-convergence-plan.md),
[consequential reconciliation result](fyralis-v1-consequential-state-investigation-reconciliation-plan.md),
DEC-20260828-193 and LRN-20260828-241 show the same distinction: authority-correct output can still
be low-value. The user explicitly requires room for patterns whose future value is not yet known.

## Smallest core and affected paths

One shared natural-language selection rule in the existing semantic prompt module reaches:

- native atomic joint policy through `native_joint_policy.INVESTIGATION_POLICY`;
- compact belief reconciliation through `_belief_reconciliation_prompt`;
- ordinary assimilation/reconciliation through `trusted_instructions`;
- Learning discovery, native exploratory research and final single/batched hypothesis instructions.

Existing `materiality`, `why_useful` and final `reason` carry the relevant explanation. No field,
semantic classifier, additional model call, scoring subsystem or second store is added. Keep observed
State source-qualified; an exploratory connection is a question, not a proven recurring rule.

## Lifecycle before implementation

Added: one shared instruction constant, focused prompt-boundary checks, a frozen source-backed
case packet and validation/report artifacts. Modified: the four affected prompt producers,
prompt-version constants/default, public snapshot defaults, existing version/obsolete contract
expectations, and meaningful learning records.
Superseded/removed: vague opening-only consequence wording and urgency ordering that can exclude
exploratory value; unconditional ingestion wording that forbids even proposing a pattern question.
Preserved: State truth thresholds, source/access/identity admission, novelty/reuse, inquiry
publication and recovery, all historical versions/receipts, current inquiry statuses, budgets,
worker configuration, source databases and unrelated dirty checkout changes.

Contracts/schemas/migrations: no shape or runtime-contract change; prompt versions change for
provenance. Configuration/dependencies/background work: no change. Tests: delivery across each
active prompt path plus existing successful inquiry and native correction/replay boundaries.
No temporary compatibility route, feature flag or dual architecture is introduced. Historical
receipts remain historical; no old prompt selector is added.

## Proof and limits

Execute provider-free checks for complete shared-policy delivery, capability gating and unchanged
wire/compilation. Exercise successful inquiry publication, native bounded correction and durable
replay with existing scripted integration gates in a disposable test database. Freeze actual Alpen
source observations and independently state routine-confirmation, consequential-blocker,
exploratory-pattern and future-evidence expectations; keep evaluation expectations out of model
input. Provider-free fixtures establish transport/contracts, not a model's semantic choices.

No new paid model call, canonical ingestion continuation, backlog adjudication, worker launch or
company database migration is authorized by this implementation. Live suppression/retention of
questions remains a separate qualification claim. The previously found lifecycle/capacity gaps
remain outside this change; removing questions or raising capacity is not its success criterion.
