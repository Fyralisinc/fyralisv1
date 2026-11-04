# Founder intuitive flow — 2026-10-17

## Requirement and observed failure

The founder must understand the situation, why they are needed and what the next click will do.
The latest synthetic Home hides the goal position, uses long action sentences as unlabeled buttons
and scatters secondary disclosures. Confirmation preparation repeats goal/check/action/reason and
instructions before the actual question. Mechanical save reliability did not solve this structure.
The currently open real5176 also serves an older frontend; distinguish the revised preview explicitly.

## Lifecycle and paths before implementation

- Reorganize existing HomeGoalCard into a consistent goal situation and personal request. Show saved
  position directly, make View goal explicit and use a labelled request button. Preserve ranking,
  independent requests, company/personal scope, incomplete coverage and old-assessment qualification.
  Retire duplicated card context/footer controls; sources stay reachable in request detail and goal.
- Use the same structured request labels in Home and GoalBrief through GoalInterventionDetails.
  No semantic inference from verbs or person names; `confirm` versus `act` comes from saved metadata.
  Withdraw duplicate generic follow-ups when specific interventions already supply the entry point.
- Decision-only cards also need the existing goal assessment even when no intervention is attached.
  Wire the existing current/version-matched overview into those cards; do not infer a new assessment.
- Simplify GoalFollowUp: identify the goal, name the task, put admitted factual questions first for
  confirmations, put request/context first for actions, expose message drafting with a plain label.
  Use a focused presentation of the existing FactualClarifications form; remove duplicated headings
  and instructional copy in that context only. Preserve commands, receipts, authority and drafts.
- Modify only component-owned CSS and affected tests. Add scoped browser/render proof and records.
  No schema, migrations, backend, model calls, new workers, allowance/pause or real-data changes.
  No new feature flag, compatibility path or durable handoff subsystem. Preserve unrelated dirty work.
- Publish only synthetic5187 and show that exact page. Real5176/5188 remain preserved. This is an
  interaction hypothesis to validate with the user, not a scientifically proven usability result.

## Proof gates

Inspect normal/pending-decision/company cards with the actual components. In the mounted frontend,
Home → review request → source → return; Home → confirmation → save → reopen; explicit decision review;
Goal detail's matching entry; mobile first-input visibility and absence of overflow. Build normally.
Do not rerun the known stalled Vitest infrastructure or unrelated backend checks.

Work began October17 and completed October18 in the local timezone. Artifact paths retain their
creation date.
