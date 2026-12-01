# Founder return journey — 2026-10-17

## Observed requirement violation

After saving a factual answer or an outcome observation, leaving and returning retains the
text but loses the form's acknowledgement. The same submission is offered again. A founder
must be able to recognize completed reporting without mistaking it for a completed goal.

## Affected paths and lifecycle

- Modify `GoalFeedback`'s clarification and observation forms. Both produce commands through
  `useGoalFeedback` → the existing API client → native clarification/observation endpoints.
  Home preparation and Goal detail consume the clarification form; Goal outcomes consume the
  observation form. Both use the authenticated, in-memory `GoalDraftProvider`.
- Retain the server-returned evidence receipt with the exact submitted text and current assessment
  (and correction target for observations) in that existing session owner. Withdraw repeat-save
  only for that acknowledged input; edits, another assessment and another correction target remain
  distinct submissions. Keep the original report reachable after navigation.
- Retire mutation-local success as the sole indicator of a saved report. Preserve read permissions,
  version conflicts, command IDs, attribution, explicit correction, pending safeguards and draft
  exit protection. Do not mark requests or goals resolved from a report receipt.
- The slow-response journey also reproduced lost pending state after reopening. Keep pending and
  failure state in the same existing session owner. Add a one-shot report-save failure control only
  to the synthetic preview to exercise native-client failure → navigation → retry → receipt; the
  real API and runtime have no new fault mode or flag.
- No backend contracts, schema, migrations, workers, policies, budgets or data changes. No new
  persistence layer, compatibility flag or temporary runtime. Preserve real previews, closed
  campaigns, paused runs and existing uncommitted changes. Publish only the fictional5187 assets.
- Add scoped executable regression checks and a browser proof bundle; update current/journey and
  reusable lessons. No new deferred subsystem or change to the durable-handoff deferral.

## Proof

Exercise save → source receipt → leave/reopen across Home/detail, then edit and save again.
Exercise outcome observation → leave/reopen → correction selection → successful corrected report.
Verify unchanged input has no repeat-save affordance, edited input is actionable, receipt remains
readable and saved input does not trigger an unsent-draft warning. Build the production frontend.
Use the actual frontend/client with the explicit fictional API. Existing Vitest startup stalls are
not a reason to repair unrelated infrastructure or claim test assertions ran.
