# Twenty-five founder situations — 2026-10-18

## Assessment

Executed all 25 planned situations through the current frontend in a fresh fictional5187 tab.
Ten completed without a material break in the tested interaction; two exposed reproduced frontend
breaks, five exposed interaction friction, six reached an existing capability/operation gap, and two
were limited by the authored preview. These categories describe journeys, not 25 independent bugs or
a product success rate. A single maintenance gap affects several journeys.

The strongest remaining trust failure is **being asked again for information already saved after
signing out and back in**. A second consistency failure is **a parent goal still counting an old
blocker after a decision has made that assessment outdated**. Much of navigation, evidence inspection,
explicit confirmation and same-session recovery now works.

This was an expert founder-perspective walkthrough, not measured human emotion or scientific user
validation. The lens was: Can I understand what matters, act without reconstructing context, recover
from an interruption, and feel confident that my contribution is remembered?

## Most consequential findings and affected paths

### 1. P1 — Returning can erase acknowledgement of saved work

Situation 7: saved an uncertain answer, successfully saved a correction after a 503 response, signed out, and
signed back in without reloading the fictional API. Home returned to Needs confirmation; the same
question reopened with an empty answer. The source report remained in the preview's evidence store.
This is loss of product acknowledgement, not demonstrated deletion of company evidence.

`App.tsx:142` mounts private drafts only inside the authenticated app; `GoalDrafts.tsx:25` uses an
in-memory map. `GoalFeedback.tsx:160` stores the successful reply receipt there and `goalReplies.ts`
recognizes replies only from that map. The preview's session DELETE/POST only flips authentication;
it does not clear its evidence. The shared frontend does not restore this acknowledgement from an
authorized saved-report read. The same lifetime applies to private outcome receipts.

Smallest repair direction: restore contributions from backend records on return, with exact actor,
question, goal-version and assessment semantics. Keep private unsent text distinct; do not mask the
problem with person-specific data or broad browser persistence.

### 2. P1 — The same decision produces inconsistent blocker counts

Situation 15 follow-through: after the Atlas decision is recorded and Acme later resolves, the settled
company catalog shows **Blocked 2** while Revenue shows **3 blocked in supporting work**. This persists
after reads settle. Atlas's detail correctly calls its checks earlier/pre-decision.

`GoalHome.tsx:211` computes the top filter with `currentGoalConditions`, including recorded decisions.
The descendant count at`:477` calls `savedGoalCondition` without decision acknowledgements. It counts
Atlas's old blocker as current. This is an actual shared presentation-path inconsistency, not a
fixture-specific invented fact. Use one current-assessment rule across parent summaries, child rows,
filters and detail; preserve earlier checks as explicitly historical.

Evidence: `15-count-disagreement.txt` and `15-count-disagreement-full.png`.

### 3. P1 — Saved contributions often have nowhere to go next

Situations 5, 10, 16, 17 and 21: answers, decisions and a new goal save successfully, but no assessment update
is scheduled and updating is unavailable. Stale goals offer the earlier view, not an available path
to current understanding. Existing shared worker capability is a separate fact from operating it on
this host; this audit did not activate it or authorize model calls.

`GoalBrief.tsx:487` and `GoalFeedback.tsx:45` render existing operation/maintenance state honestly;
preview operation flags intentionally omit assessment maintenance. The unassessed-goal message also
says an earlier view remains available when there is no assessment. The operational gate is a current,
authorized save → maintenance → revised assessment → acknowledgement journey, not another loading
animation. Shared blockers and durable handoff remain explicitly deferred.

### 4. P2 — A request can be actionable in wording but lack the material to do it

Situation 3: I am asked to review Maya's commitments. The available source says a plan exists but does
not contain those commitments. Ask for missing material correctly prepares a draft, but I still must
leave the product, obtain the material and remember to return. Source visibility and action material
are different requirements. `GoalFollowUp` renders the actual evidence; it should not fabricate the
missing plan. This is observed input incompleteness in this fixture, not proof of retrieval recall
against a real company corpus.

### 5. P2 — Decision-owned work still exposes competing generic actions

Situation 15: Hiring correctly shows Review decision for the compensation ceiling, then also offers
Follow up on Compensation ceiling and Draft a follow-up. `GoalBrief.tsx:908` and`:971` allow generic
follow-up when there is a personal request but no intervention; a waiting decision itself satisfies
that condition. The founder must choose between resolving the decision and writing a generic message.
Keep independent tasks visible, but route the decision's own blocker to its explicit decision flow.

### 6. P2 — Resuming work still requires rediscovery

Situation 4: exact message text survives, but reopening its request collapses it behind Draft a message
and the footer stops indicating that a draft exists. `GoalFollowUp.tsx:71` resets disclosure state to
false independently of the preserved writing.

Situation 22: Unsent writing can recover a goal revision, but View current goal leads to the read view;
resuming requires Sources, history and more detail → Edit goal statement. Editing a goal is not
suggested by that section's name (`App.tsx:1093`,`:1153`). Recovery prevents loss but still costs recall.

### 7. P2 — A temporary save failure presents the wrong primary recovery

Situation 6: a simulated 503 retains the answer and another Save answer succeeds. The error's embedded
button nevertheless says Review latest assessment, introducing an extra review step unrelated to the
failure. `GoalFeedback.tsx:293` changes prose for 409 but uses the same review action for every error.
Separate transient retry from an actual version conflict while retaining the draft and command safety.

### 8. Product-design questions still need founder validation

- Situation 1: the agenda supplies named requests and timing, but multiple Suggested now items offer
  little explicit help choosing one when the founder has only minutes. This is an evaluative concern,
  not a finding that the saved order is wrong. Do not invent urgency or business impact in React.
- Situation 19: opening Ask from a goal preloads the earlier company-wide question. Scope-dependent
  placeholder guidance disappears behind that old text. `App.tsx:245` retains one question state while
  the top Ask controls only open the dialog. Preserve resumption intentionally and make scope clear.
- Situation 21: the fictional create form offers only the company as owner, a statement, and save.
  Progress then stops at no assessment. Missing people/options here are preview data limits; this
  audit does not prove that all real workspaces lack them.
- Mobile fits and keyboard/modal focus behaves correctly in situation 25. Later requests still require
  scrolling; actual first-action comprehension needs observation with founders.

## All25 executed situations

Each numbered evidence file contains the resulting DOM state. Additional screenshots and journey
notes retain intermediate evidence. No click or timeout was itself counted as successful completion.

| # | Founder situation | Result | Observed outcome |
| --- | --- | --- | --- |
| 1 | Overloaded morning triage | Friction | Five personal goals and named asks/timing are visible; two are equally Suggested now. No explicit comparative consequence or choice of first action is provided. This is a prioritisation design judgment, not evidence that the recorded order is wrong. |
| 2 | Understand blocker and inspect evidence | Interaction works | Review blocker opens the exact explanation/source. Closing Original source returns to the same goal with its blocker disclosure still open. |
| 3 | Review work whose material is absent | Capability/operation gap | The source says the plan exists but does not contain the commitments. Ask for missing material gives an editable draft; founder cannot perform the requested review within the supplied information. Honest recovery, incomplete task. |
| 4 | Interrupt and resume message | Friction | Exact text survives navigating through Company and Home, but reopening the request collapses the existing draft behind Draft a message without an inline draft indicator. One extra discovery step is needed; no text loss. |
| 5 | Answer uncertainty and return Home | Capability/operation gap | Answer saves and Home acknowledges the exact reply without claiming progress. It says no assessment update is scheduled, so the founder’s contribution has no automatic path to an updated understanding on this host. |
| 6 | Failed correction and successful retry | Friction | 503 retains the exact edited answer and a second Save answer succeeds. Error’s prominent recovery is Review latest assessment although this failure was a transient save failure; retry is the original Save button. |
| 7 | Sign out and return after answering | Reproduced break | Same fictional API state survives logout, but Home again asks the answered question and Your answer is empty. Private acknowledgement/receipt is cleared with the authenticated app lifetime; founder gets asked to repeat saved work. Operator access secret wording is also developer-facing. |
| 8 | Review evidence and cancel a decision | Interaction works | Source returns to the decision; option selection asks for explicit confirmation; Cancel then close preserves both outstanding decisions. Scope says choice is not launch approval. |
| 9 | Changed decision and explicit recovery | Interaction works | Stale choice rejected with Refresh decision. Refresh clears prior confirmation; choosing and confirming again records the choice and closes the modal. Home shows Choices recorded and one fewer decision. |
| 10 | After decision, identify independent work | Capability/operation gap | Choice is recorded, old checks explicitly labelled pre-decision, and independent release-engineer allocation remains. Receipt says no message sent and offers copy. Assessment update is unavailable, leaving a manual handover and stale progress. |
| 11 | Navigate during slow save | Interaction works | Saving disables repeat submission. Done → Company → Home remains possible. On return Home acknowledges the completed answer. No duplicate save or lost acknowledgement in this same session. |
| 12 | Draft survives resolved request | Interaction works | Later Acme resolution removes the request. Unsent writing recovers exact text with current-goal navigation and no stale submit. Initial fast open/click encountered source drawer during loading; possible layout shift not classified as confirmed defect. |
| 13 | Search recovery and return context | Interaction works | No-match state names the query and offers Show all goals. Clear → Atlas search → open → Back to company goals preserves Atlas search. |
| 14 | Pinned catalog to global updates and read acknowledgement | Interaction works | All three goals retain names/Open goal links under an Atlas-only pinned catalog. Mark latest read survives close/reopen. |
| 15 | Parent and supporting decision context | Reproduced break | Grouped catalog → Revenue → supporting Hiring clearly labels Decision on supporting work then Decision for this goal. Hiring also offers generic Follow up on Compensation ceiling and Draft a follow-up beside the concrete decision, creating competing routes for the same blocker. Follow-through: after Atlas choice, the settled catalog says Blocked 2 but Revenue says 3 blocked in supporting work. Parent aggregation uses savedGoalCondition without decision acknowledgements while the top-level filter uses currentGoalConditions. Earlier Atlas checks are counted as current supporting blockers. |
| 16 | Stale assessment and recovery | Capability/operation gap | Earlier Oct5 position and verification explanation are accessible and labelled stale. No update is scheduled, updating is unavailable, and no named owner or available recovery action resolves the uncertainty. |
| 17 | Open an unassessed strategic goal | Capability/operation gap | Revenue goal honestly says Not assessed yet and gives linked supporting goals, source and supporting decision. No assessment update is scheduled or available. Copy incorrectly says an earlier view remains available despite no assessment. |
| 18 | Company question and citation return | Preview-limited | Ask response provides source passages and goal links; citation closes back to answer. Authored answer lists resolved Acme and still asks for the recorded Atlas choice. This exposes a synthetic Ask fixture limitation, not a live reasoning failure. |
| 19 | Goal-scoped Ask and return context | Friction | Goal question returns only that goal and navigation preserves Return to answer with the question. Opening a new goal Ask initially preloads the previous company-wide question, making reuse/scope less clear. Answer quality is authored-preview only. |
| 20 | Report and correct an action outcome | Interaction works | Observation saves; explicit earlier-report selection and corrected text save successfully. Saved source shows exact correction. Outcome remains Still observing results rather than treating report submission as impact proof. |
| 21 | Create a goal and inspect its position | Capability/operation gap | Goal creation succeeds and opens the new goal. Only company owner is offered in this preview; there is no deadline/operating owner/supporting-goal setup here. New goal has no assessment and no available assessment update. |
| 22 | Interrupt and finish goal revision | Friction | Exact unsaved revision survives navigation and saves successfully after returning. Recovery offers View current goal, requiring reopening Sources/history then Edit goal statement to resume. Editing is buried under a label that does not suggest changing the goal. |
| 23 | Routes and delegated authority | Preview-limited | Routes correctly empty, so route comparison remains untested. Fictional authority Accept → confirmation succeeds; after close/reopen the item is ACCEPTED and cannot be accepted again. Immediate pre-refetch snapshot was still PROPOSED, not a durable failure. |
| 24 | Incomplete coverage and failed-read recovery | Interaction works | Incomplete attention does not say all clear; separately recorded decision remains. Failed personal read shows Try again and company browsing. Restoring reads and using native Try again returns the agenda. Check for saved updates honestly leaves incomplete coverage unchanged while fixture remains incomplete. |
| 25 | Mobile and keyboard decision journey | Interaction works | At 390×844, agenda and decision fit without horizontal overflow. Enter opens choice; source Escape returns only to decision and restores source-button focus; Tab after final Confirm wraps to close. Choice remains uncommitted pending explicit confirmation. Mobile agenda still requires scrolling to later requests. |

## Corrections during the audit

- Authority initially appeared PROPOSED just after the success toast. After refetch and reopening,
  it is ACCEPTED with no repeat Accept action. This is not retained as a persistent defect. The final
  situation 23 result supersedes its premature chronological notes.
- The revised goal briefly showed its old title while the catalog explicitly checked for updates.
  The settled catalog shows the new statement; this is not counted as a failed revision.
- A fast missing-material action opened the source drawer during loading once. Stable retry worked.
  A layout-shift hypothesis is unconfirmed and excluded from the confirmed findings.
- Locator timeouts after successful decision/Ask submission occurred because the UI had already
  transitioned to the result screen. Fresh state confirmed completion; these are not product errors.

## Preview and proof boundaries

Ask's free-text answer is authored, not model-generated. In situation 18 it repeated an obsolete Atlas
choice and included a resolved goal. `preview/api.ts:424` selects hardcoded demo goals and saved prose;
this is a preview coverage problem, not evidence that the real Question service gives that answer.
Route proposals are empty in this fixture, so route comparison/acceptance is not qualified here.
Authority acceptance, factual feedback and outcome correction were simulated through the real UI
and preview API. No real company commands or messages were sent.

These 25 situations cover distinct founder goals and combinations of navigation, changing information,
authentication, failed/slow requests, editing, evidence, decisions and mobile/keyboard use. They do not
exhaust all possible interaction sequences, real permissions, production races, long-term operation,
live model quality or every core workflow.

## Evidence and lifecycle

Plan: [25-situation plan](../plans/founder-25-situations-20261018.md).
Evidence: [audit artifacts](../../artifacts/founder-25-situations-20261018-01/).
`journeys.json` contains exactly one final verified outcome per situation. Chronological notes retain
superseded observations explicitly. `audit-scope.json` records checkout identity and inspected/built
file hashes; hashes do not by themselves prove deployed-source equivalence.

Added this report, plan and browser evidence. Updated current position and appended the dated journey;
added the reusable lesson about acknowledgement and parent aggregation across return journeys.
No application, schema, migration, API, worker, configuration, test or runtime bytes changed. No model
calls, real Alpen writes, budget/guard changes or paused-run continuations. Fictional audit changes
were reset, the temporary tab closed, and the viewport override removed. Existing product tabs are
preserved. No new architectural decision or explicit deferral; decisions/TODO therefore unchanged.
Only scoped documentation consistency/whitespace checks are required for these changes.
