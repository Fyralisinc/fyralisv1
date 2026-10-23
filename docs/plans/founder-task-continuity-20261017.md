# Founder task continuity — 2026-10-17

## Requirement and observed failures

A founder should see goals directly, prepare one next move without losing reading position,
and return confidently to the same task. In the populated actual App, Home preparation opens a
focused dialog while Goal preparation jumps to a long inline editor below the completion checks.
Company's default grouped catalog exposes two roots while seven supporting goals are concealed;
duplicated decisions occupy most of its first screen. These observations are controlled fictional
Rook UX evidence, not evidence about Alpen's semantic completeness.

## Lifecycle before implementation

- Modify the existing GoalFollowUp to be the single focused, closeable editor for both Home and
  Goal detail. Remove the inline disclosure and duplicate Home dialog shell; preserve reactive
  session drafts, exact actor/Goal/version/assessment binding, source inspection, clipboard-only
  behavior and current personal-intervention checks. Put explanation behind saved-context details.
- Modify Home/detail consumers, their focused return behavior and affected styles. Mount the
  shared dialog at the app shell so the inspector stacking context cannot place it below navigation.
  Use the existing Home wording "checks met" consistently in detail and catalog summaries. Make close
  reachable independently of editor scroll; closing retains the draft and original reading place.
  A changed assessment or failed/withdrawn basis must not leave an old personal action open.
- Modify the Company catalog default to All goals. Grouped remains an explicit filter using the
  existing graph, with direct-child versus descendant blocker counts stated accurately. Preserve
  search/filter URL restoration, server record order, pagination, standalone decision entry and
  existing authority/freshness semantics. No new priority or inferred parent status.
- Replace affected interaction assertions and add scoped browser/native-render evidence for both
  entry points, source layering, close/focus/scroll, edit/copy/reopen, changed basis, Company search,
  grouping and back navigation at desktop/mobile. Keep known stalled Vitest qualification honest.
- Add a report/proof bundle; update current/journey and meaningful behavioral/lesson records.
- No backend contract, schema, migration, runtime policy, model, worker or company-data change.
  Preserve real5176/5188, tokens, ledgers, human pauses, historical source/proof bundles and all
  pre-existing checkout work. Publish only the separate fictional preview at5187.
- Remove superseded dialog/inline markup and CSS now. No temporary compatibility architecture,
  feature flag, persistence or deferred subsystem is introduced. Shared blockers and durable
  handoff tracking stay under their existing explicit deferral.

## Investigation scope adjustment

The mobile onboarding journey exposed another existing-path mismatch: an issued question and native
reply form appear only after the complete GoalBrief. Move that existing component into a presentational
slot after the next move and before the detailed checks. Preserve the same mutation, assessment
binding, receipt, correction and permission controls. This adds no write capability. Verify a factual
unknown answer through the actual synthetic client, its saved report and unchanged goal checks;
no claim of a real reassessment. Increase mobile editor text size and retain fixed close/copy controls.

The actual grouped-search → goal → back journey also lost keyboard focus when a bounded catalog
reread replaced the original opener. Keep a connected, visible opener; otherwise return to the
existing Company search or Home main. Preserve scroll and search/filter state. This only changes
focus recovery in the existing App navigation effect; it adds no navigation history or data model.

Native search completion revealed that the catalog's zero-result branch requires goals.length>0
for the recoverable empty state. Distinguish an empty filtered result from an empty unfiltered
catalog, retain Show all goals after the actual server response, and cover search plus pinned
zero-result cases. A filtered subset also cannot establish that a goal has no parent; remove that
subset-derived "Company Goal" label and consistently call declared records Goals. Existing native
hierarchy edges still drive the explicit grouped view.
