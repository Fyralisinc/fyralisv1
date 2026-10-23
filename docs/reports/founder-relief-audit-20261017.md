# Founder relief audit — 2026-10-17

## Assessment

The product explains many personal requests clearly, but it still repeatedly asks the founder to
look for, prepare or verify more work. The central quality gap is whether the founder can confidently
put a responsibility down after understanding or acting on it.

Relief should come from knowing what requires my involvement, what someone else is handling, what
my action changed, and which uncertainties still matter. Serious blockers must remain visible.
Reassurance must come from current evidence and explicit responsibility, never from hiding unknowns.

This is an expert walkthrough of the actual frontend in the fictional Rook workspace at5187.
Emotional effects below are design judgments to validate with founders, not measured feelings or
scientific usability results. No application code was changed in this pass.

## What was exercised

Used desktop1280×720 and mobile390×844. Walked arrival, personal requests, coverage, both executive
decision reviews, decision submission, source inspection, a changed-decision conflict and explicit
successful correction, goal detail, prior checks, team-owned work, recommendation acceptance,
outcome reporting, interrupted drafts, Ask and return, company updates, read acknowledgement,
company filters, authoritative empty search and recovery, stale/missing assessments, failed personal
reads and recovery, deeper route/authority panels, all-checks-met work and later resolution.

The production React components, hooks and API client ran against the existing isolated fetch
simulator. Ask answers, company data and later evidence are authored. Mutations were simulated.
This does not qualify backend persistence, model judgment, real Alpen coverage or maintenance.
No paid calls, real company writes, external messages, worker changes or paused-run continuation.
The demo was reset and the temporary viewport override removed after the audit.

## Findings, in repair order

### 1. A goal with all checks met still asks me to find more work

**Observed:** Open “Build 3× qualified pipeline coverage.” The saved assessment says3 of3 checks met,
coverage3.1× and no personal next move. A prominent “Ways to move this forward” panel says no next
move has been generated and offers **Find next move**.

**Likely effect:** There is no comfortable stopping point. Even success becomes another incomplete
piece of administration.

**Cause and affected paths:** `GoalBrief.tsx:481` renders the next-move section for an active assessed
goal with Focus. Its generation control at571 checks freshness and standing, without a distinction
for all saved checks being met and no current personal request. Home already has a checks-met
section, so the same goal creates a different expectation on opening it. The secondary Find Next
entry in App and the Ask shortcut also need review when this behavior is repaired.

**Smallest repair:** Lead with the scoped fact that all saved checks are met and no personal request
is recorded. Keep optional exploration secondary. Preserve any independently supported decision or
intervention and never automatically close the canonical goal or claim the whole company is clear.

**Gate:** Current all-met goal with no request; the same goal with an independent decision; stale,
empty and failed assessments; Home → detail → return. Confirm no provider call is required to show
the saved state.

### 2. Recording a decision does not consistently retire the old request

**Observed:** Record Atlas's limited-launch review choice. The receipt and overview correctly say
the choice is saved and the assessment predates it. The earlier “Certification route chosen” check
still offers **Follow up**, which generates “what’s the latest on Certification route chosen?”
Company's Blocked filter also includes Atlas under the description “current saved assessment.”

**Likely effect:** I question whether my action counted and may ask the team to repeat work.

**Cause and affected paths:** Existing decision acknowledgements reach Home, GoalBrief and catalog
card copy, but the old-check follow-up at `GoalBrief.tsx:818` only tests that the goal is open and a
gap exists. Catalog filter/count eligibility uses `currentGoalConditions`, while card presentation
separately checks decisions after assessment. These are inconsistent interpretations of the same
saved choice. The old native assessment itself must remain intact.

**Smallest repair:** Make pre-decision checks clearly historical and stop presenting them as new
personal requests. Offer the recorded choice and its legitimate next step. Present a goal awaiting
reassessment consistently in catalog counts/filters. Preserve unrelated current interventions;
never infer from matching words that a choice completed a condition.

**Gate:** Decision → receipt → detail → old checks → filter counts → Home; independent staffing
request remains; later assessment supersedes the pending state. Include reload behavior using the
real saved-decision contract, not the simulator's reset semantics.

### 3. A specific executive task often becomes a generic message-writing task

**Observed:** Acme asks me to review Maya's recovery commitments. Prepare next move opens a draft
repeating “Review Maya’s recovery commitments...” and the intended benefit. It does not show those
commitments. The cited source says the plan is ready and a review is needed; it does not contain the
plan. Choosing the buyer-validation slot and confirming sponsor information use the same editor.

**Likely effect:** The product locates homework but leaves me to gather the material and choose how
to do it. Sending the generated imperative unchanged would not express a completed review or a
clear request to Maya.

**Cause and affected paths:** Shared saved intervention → HomeGoalCard/GoalInterventionDetails →
GoalFollowUp. `GoalFollowUp.tsx` uses `intervention.action` plus `intended_effect` directly as the
message body. The current data may establish an action without supplying its decision material.

**Smallest repair:** Match the entry action to the available evidence: open a cited artifact for a
review, open the existing native decision when explicitly linked, or open the existing factual
reply for an issued question. If the needed material is absent, say precisely what is missing and
offer a focused request for it. Do not invent plan contents, recipients or a decision-to-check link.
Do not add a model call merely to open a page.

**Gate:** Review with/without cited material, issued question, native decision and ordinary nudge;
each reaches the intended existing boundary with evidence and authority preserved.

### 4. Team-owned work still invites executive micromanagement

**Observed:** Retention says Maya is running reviews, the metric is96%, the checkpoint is October22
and no intervention is recorded. Detail nevertheless emphasizes “Ways to move this forward,”
“Review next step,” follow-up on the weekly review, and “Draft a follow-up.” Adopting the suggestion
creates a receipt but does not answer who now owns the next step.

**Likely effect:** A conscientious founder can interpret the controls as an invitation to interfere
or as more work they have failed to do.

**Smallest repair:** Where saved evidence establishes it, lead with the owner and checkpoint and
make voluntary investigation secondary. Maintain the distinction between no recorded request and
proof that everything is safe. Keep generic company recommendations out of the primary personal
action position when no personal involvement is established.

**Affected paths/gate:** GoalBrief's generic Next branch, Home's other-goals grouping, native Next
review/acceptance and outcome receipt. Test team-owned work with no request, explicit founder
intervention, unknown owner and later escalation. Durable delivery/reminders remain under their
existing deferral; this audit does not authorize that subsystem.

### 5. Home is too slow to scan, especially on a phone

**Observed:** On1280×720 only the first two requests are fully visible. At390×844 the first goal's
heading is at420px; Atlas's at1172px; the hiring decision at2102px. “Other goals” begins at2337px and
“Checks met” at2772px. The synthetic banner adds height, but accounts for only a small part of this
distance. Five goals contain two decisions and several intervention requests; the headline count
does not explain this relationship without reading the cards.

The two-column desktop cards also make requests look similarly urgent. Saved timing explanation
and supporting sources are disclosed separately on each card. `homeAgenda` appends decision-only
goals after action-bearing entries; this is not a unified semantic priority order. This walkthrough
does not establish that hiring should outrank another goal.

**Smallest repair:** Make the initial agenda a compact set of goal cards with one prominent request
line, its evidenced reason/timing and one relevant action. Expand deeper context on demand. Put
team ownership, completed checks and material coverage limits within easy reach of that initial
scan. Use existing saved priorities; show uncertainty where relative urgency is unknown.

**Gate:** Same underlying nine-goal scenario on desktop and mobile; all personal requests discoverable
without opening goals; no dropped second request on Atlas; no invented rank or all-clear claim.
Then test comprehension with actual founders rather than treating compactness as proof of relief.

### 6. Unknown coverage transfers monitoring responsibility to the founder

**Observed:** Incomplete personal coverage preserves independent decisions, which is useful. The
remaining message says Fyralis has not established involvement and offers “Check for saved updates.”
SOC2 says its assessment needs updating; the tested workspace provides no active repair or next
checkpoint there. Repeating a read without new saved information cannot complete the assessment.

**Likely effect:** The founder must remember to come back and verify whether the system has done
its work. They cannot tell whether anyone or anything is actually addressing the uncertainty.

**Smallest repair:** Surface actual maintenance state and permitted recovery beside the uncertainty:
queued/running, failed with recovery, or unavailable. Show a checkpoint only when supported. This
requires verifying the active backend worker and permissions; a frontend promise alone would be
misleading. Existing assessment worker capability must not be confused with deployed operation.

**Affected paths/gate:** PersonalGoalHome coverage/retry, GoalBrief assessment freshness/update,
saved worker/maintenance projections and composition. Test each supported state through the actual
host before claiming an automatic repair or notifying behavior. No worker was started here.

### 7. Unsent writing disappears on refresh

**Observed:** A customized Acme follow-up survives closing and navigation, but a normal page refresh
restores the default draft. `GoalDraftProvider` is a React in-memory Map. This is a production
frontend lifetime property, separate from the simulator also resetting fictional server mutations.

**Smallest repair:** Preserve the existing privacy decision: do not silently store company text in
localStorage. Within current capability, state the lifetime clearly and protect unsaved work from
accidental unload. If durable drafts are chosen, use an authenticated scoped persistence boundary
with explicit cleanup. That is a separate implementation choice, not authorized by this audit.

**Gate:** Follow-up, factual answer, outcome report and goal-edit drafts; navigation, refresh,
session expiry, logout/actor change, revised assessment and source permission loss.

### 8. Some language sounds accusatory or exposes system machinery

**Observed:** The no-later-results outcome displays “Expected benefit not supported.” Ask shows
“Propose refresh Next.” Successful recommendation acceptance says its effect is not established,
no message was sent and completion is not established. The information is important, but the
combined presentation emphasizes caveats more than what was accomplished or what happens next.

**Smallest repair:** State the saved result first, then the relevant limit and concrete next step.
Use ordinary words for Ask shortcuts. For outcome labels, preserve the backend distinction between
unsupported and inconclusive; do not convert genuine counterevidence into “waiting for results.”
The tested no-results case exposes a label/assessment alignment question requiring that review.

**Affected paths/gate:** GoalFeedback effect labels and outcome basis, GoalBrief acceptance receipt,
App Ask shortcuts and decision receipt. Test positive, negative and absent outcome evidence.

### 9. Deeper tools unexpectedly switch from the goal to the company

**Observed:** From retention, “Authority records” opens an Atlas authority request. “Route records”
opens an Atlas route. The dialog says Company workspace, but neither entry label signals the scope
change. Some deeper content also exposes a bare “unknown” record value.

**Smallest repair:** Filter using existing explicit goal links or clearly name the company-wide
destination. Never invent a relation to keep the panel populated. Keep empty-state escape simple.

**Affected paths/gate:** App's goal utility triggers and global scenario/delegation consumers;
scoped match, unrelated records and no available records; correct return to the originating goal.

### 10. Failure recovery changes the apparent identity of the workspace

**Observed:** A failed personal read changed Rook Systems/Alex's initials to “Company”/“C.” The
independent decisions stayed usable. Restore reads → Try again recovered the original identity
and agenda successfully.

**Smallest repair:** Separate an authenticated identity from attention-read availability where the
session contract permits. Preserve only still-authorized identity; keep failed action guidance
withdrawn. A data read error should not resemble an account change.

**Affected paths/gate:** App companyName/initials, usePersonalGoals failure handling and session
identity. Test transient failure, actual session expiry and genuine actor switch separately.

## What already helps

- Home states why the founder is involved and names a concrete action rather than only a status.
- Source overlays and navigation retained context; an outcome-report draft survived leaving the goal.
- Decision conflict returned actionable feedback. Refreshing, choosing a different option and
  explicitly confirming succeeded, and the saved choice left the pending-decision queue.
- The observation receipt exposed the exact saved source without painting the goal complete.
- Empty authoritative search retained Show all recovery. Failed personal reads retained independent
  decisions and recovered with explicit retry.
- Later Acme evidence removed the personal request and moved the goal to checks met.
- Mobile had no horizontal overflow in the observed390px viewport; decision choices were readable.

## Evidence and next repair gates

Bundle: `artifacts/founder-relief-audit-20261017-01/`. See `audit-observations.json`, captured DOM,
screenshots, console output and `source-manifest.json`. The strongest examples are
`checks-met-still-finds-work.png`, `recorded-choice-follow-up.png`,
`recorded-choice-blocked-filter.txt` and `mobile-home.png`.

Start with findings1–2: the existing UI already has the facts required to avoid soliciting
unnecessary work. Verify all entry points and their successful transitions together. Then refine
action/material fit and Home scanning, preserving the existing backend evidence and authority.

No application test suite was run: this was an audit and documentation pass, with direct browser
interaction and source inspection. Historical stalled Vitest results remain unqualified. No broad
real-world reliability, exhaustive accessibility, live semantic quality or measured emotional
benefit is claimed. Application implementation, backend contracts, schemas, migrations, runtime
configuration, budgets and human pauses are deliberately unchanged. This report proposes repairs;
it does not mark them completed or revive deferred shared-blocker or durable-handoff work.
