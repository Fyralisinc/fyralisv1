# Goal coverage failure: investigative audit — 2026-09-26

## Finding

The confirmed failure occurs during **pursuit classification/proposal**, before
validation: the model reads and preserves the intended work in State but does
not propose its Goal. The strongest explanation is an underspecified distinction
between a finite project outcome and a one-off task, compounded by stricter
ownership requirements for Goals than State. We have demonstrated those contract
and mechanical asymmetries; we have not established the model's private reason
or proven that one prompt sentence caused every omission.

This is not evidence that the validator deleted these live Goals: there were no
such Goal proposals to delete. Smaller batch size alone did not fix HR migration.
The readiness clarification recovered a different pursuit, not the general defect.

## Source-to-output trace

I inspected original sources, the exact saved rendered requests, initial catalogs,
identity proposals, original staged drafts, Search/read receipts and persisted
State/Goals. The full source contents were delivered unchanged, Goal guidance
appeared once, and `update_goal` was permitted in all three relevant requests.
See [trace proof](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-goal-cause-audit/source-to-proposal-trace.json).

| Case | What the source establishes | Model output | Finding |
| --- | --- | --- | --- |
| HR, 19-record batch | Jessica announces retiring Hi Bob, moving to Vacation Tracker and attempting to import already approved leave dates in the next day or two. Cutover/import completion is not established. | Correct migration State; Jessica identified/created; separate reusable FAQ Goal from the same source | Reading and speaker discovery succeeded. Migration pursuit classification failed. |
| HR, single-source reassessment | Same full source, with prior migration State and FAQ Goal visible; no equivalent migration Goal | Four existing State answers marked unaffected; no Goal update | The old State answer was sufficient for State comparison but should not substitute for a missing Goal. This result rules out a simple “too many triggers” explanation, not all context/attention effects. |
| Telemetry, 13-record batch | A specific central-backend architecture, unfinished build pieces, and an explicit desired comparison capability across three operators | Two accurate issue-owned State answers; no Goal, no company occurrence binding, no Goal-owner lookup for this pursuit | The model understood the purpose and implementation gap but did not represent the intended capability as a pursuit. Ownership is additionally unresolved at company level. |
| Recruiting | Active candidate pipelines, external recruiters and referral request; separately, an announced future start date | State, no recruiting Goal | Review candidate, not a proven omission. Status/activity alone can be valid State-only under the current policy; the frozen criteria did not mandate a recruiting Goal. |

HR's first request had a complete initial Goal catalog, so catalog incompleteness
did not explain its original omission. The later HR diagnostic and telemetry
request had partial catalogs. Telemetry's live model did perform an owner-scoped
lookup for David's liquidity Goal, proving the lookup path was usable for another
pursuit. It did not perform an analogous lookup for telemetry.

No later visible HR source established migration completion. The additional
stipend announcement does not settle the Vacation Tracker cutover. Conversely,
the source's near-term date does not automatically prove a still-active project
today: a Goal proposal must retain historical attribution and unconfirmed status.

## The core semantic ambiguity

[Goal guidance](../../src/fyralis/providers/goal_wire.py:16) first defines a future
outcome/artifact relevant beyond an immediate task. It then repeatedly requires
“continuing” work and excludes a “one-off task.” It never explicitly distinguishes:

- A one-time **action**, such as running a test or clicking an invitation.
- A finite **project**, such as completing an HR-system migration whose resulting
  workflow persists after the work finishes.
- A reusable **capability**, such as consistent telemetry/comparison across operators.

These are different boundaries. Finite duration and a single delivery do not
make a material project outcome equivalent to an incidental action. The HR source
contains both: employee password setup is an action; replacement of the HR system
and preserved approved dates is the project outcome. Telemetry likewise contains
implementation steps and a larger comparability outcome.

The accepted FAQ Goal and Andrew's launch-images/teaser-video Goal show that the
model does create bounded artifact pursuits. Yet it leaves the migration and
telemetry capability in State. This is observed inconsistent classification, not
proof that its internal rule is literally “artifacts only.” Adding an example for
readiness patched one boundary without resolving the general finite-project rule.

The prompt already explicitly says a target in State is not an existing Goal
([lines 43–47](../../src/fyralis/providers/goal_wire.py:43)). Therefore simply adding
that instruction again is unlikely to address the more specific ambiguity.

## Ownership creates an easier State-only path

State can preserve material meaning using the company fallback despite unresolved
specific ownership ([State guidance](../../src/fyralis/providers/state_meaning_compact.py:68)).
Goals require a source-bound owner or author, and direct the model to omit an
unresolved proposal rather than guess ([Goal guidance](../../src/fyralis/providers/goal_wire.py:50)).
These safeguards protect ownership, but the proposal path needs a clear way to
distinguish a speaker's own work from organizational intent without losing the pursuit.

- The HR trigger bound Jessica and the meeting document, not Alpen Labs. Jessica
  was available for a narrower migration Goal, just as for the accepted FAQ Goal.
  Thus identity is not a complete explanation for HR's omission.
- Telemetry initially bound the Jira project, issue and an exact Jira author
  Person. The author had an opaque user label, not a resolved human name. The
  source says the team runs op3, but no company occurrence was resolved. The
  company fallback is orientation for State; it is not proof of company intent.
- A reporter/author handle mechanically grounds a personal proposal; it does not
  prove the reporter owns every team outcome. Successful admission alone cannot
  decide the best semantic owner.

## Mechanical counterfactuals, zero live calls

On a new isolated clone, I submitted explicitly hand-authored candidate Goals
through real shared staging and canonical preview, then stopped before publication.
These probes test admissibility, **not autonomous discovery or semantic ownership**.
No live model calls occurred; State/Goal version counts stayed at the base values
(174/21). Preserved [probe bundle](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-goal-cause-audit/).

| Candidate ownership | HR migration | Telemetry capability |
| --- | --- | --- |
| Jessica / exact Jira author | Catalog lookup complete; candidate settles | Catalog lookup complete; candidate settles |
| Company fallback | Company lookup remains incomplete; staging returns `goal_catalog_incomplete` | Lookup returns `goal_lookup_scope_not_issued` |

The personal probes demonstrate that no semantic “finite migration/telemetry is
forbidden” gate exists in canonical admission. The company probes expose concrete
scope/context obstacles. They did **not** occur as live repairs on these missed
pursuits, so they are not established causes of the original model omissions.

For HR company lookup, existing company Goals refer to additional Objects absent
from this narrow canonical exposure. `goal_contexts` omits those Goals when their
grounded handles are unavailable, and `lookup_goal_page` marks the page incomplete
([lookup](../../src/fyralis/semantic_loop/goal_lookup.py:106)). A completed store
page therefore does not necessarily finish the model's owner catalog. Telemetry's
company fallback handle is in projected orientation but absent from the canonical
Goal lookup exposure on this narrow source. These cases need explicit context
expansion or binding; blindly weakening ownership/completeness would hide the gap.

The probe's first version omitted required unchanged-State decisions, and an
intermediate version attempted lookups before finishing identity. Those harness
failures are preserved separately and were corrected before the reported probes.
They were not live-model repairs or evidence of missing-Goal discovery.

## Why normal completion did not catch it

The compiler accounts for a source when its State or Goal operations cite it
([compiler](../../src/fyralis/semantic_loop/belief_reconciliation.py:960)). That is
appropriate cheap mechanical accounting, but it cannot show that every pursuit
inside the source was discovered. HR was cited by State and a FAQ Goal; telemetry
was cited by two State answers. Both sources can pass accounting while losing a
different intended outcome. Empty Goal updates are valid, as they should be for
sources with no supported pursuit.

The single-source reassessment is still a reconciliation conversation with prior
State, rather than an independent intent extractor. It reduces the number of
triggers but retains the same definition, ownership rules and State-first task.
Its omission strengthens the classification diagnosis; it does not establish a
causal test of all context effects. Large context, output order and attention remain
possible contributors, not demonstrated root causes.

## Smallest corrective direction

1. Define a Goal by the **material intended outcome**, grounded ownership and
   scope. Explicitly allow finite projects and capabilities. Exclude an incidental
   action, prediction or mere status report; do not require endless/repeated work.
2. Separate outcome identification from State novelty within the existing model
   conversation. Match each supported outcome to existing Goals, then resolve
   ownership and propose updates. No second full-source model pass or per-source
   explanation rows are needed.
3. Give the model a usable owner path: retain narrow personal attribution where
   supported; bind organizational intent when established; request missing context
   rather than silently substitute State. Resolve the demonstrated company catalog/
   exposure obstacles without treating fallback as automatic Goal ownership.
4. Test the general rule on the same frozen sources plus negative controls for
   password setup, a one-off test, pure recruiting status and completed facts.
   Judge proposed outcomes, owners and retained uncertainty, not Goal counts.

This audit changes no runtime, prompt, schemas, migrations or configuration. It
adds only an isolated probe and evidence/report records. Production remains paused.
The exact causal contribution of a revised definition requires a new matched live
comparison; no such comparison was run in this investigation.
