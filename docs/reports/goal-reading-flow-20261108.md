# Expanded Goal reading and action pass — 2026-11-08

Persona: overloaded Founder/CEO, interrupted across fragmented company context. Success is a clear
outcome, current situation, remaining check and useful action, without losing private work.

Scoped source/React interaction review is complete. **Rendered UX Audit: Incomplete.** Local browser
use remains disabled in Work settings, including after the founder said they would enable it and
after reconnecting. No new screenshot, axe, console, responsive, performance or founder-comprehension
verdict is claimed. The earlier [render](artifacts/goal-action-hierarchy-20261107/desktop-goal.png)
was inspected as a baseline, not as proof of this result. The demo is rebuilt on5192.

## Requirement → affected paths → executed proof

| Requirement/finding | Change | Proof |
|---|---|---|
| Title, outcome, situation and full reasoning overlap | GoalBrief suppresses an exactly repeated first outcome sentence; distinct outcome stays prominent. Literal scope and situation use sentence points. GoalConversation separates full assessment from conversation. | Three [failing-before regressions](artifacts/goal-reading-flow-20261108/failing-before.log); final reading/draft/source assertions pass. |
| Draft action floats at the heading, away from reading | Remove absolute positioning/header space reservation. Follow-up finishes the selected check, after explanation, work and sources, aligned to the reading edge. | Native draft edit → close → source → switch checks → reopen retains exact multiline writing; source callback receives original ID. Actual rendered alignment remains unverified. |
| Two next-action generators compete | Remove App footer generator; retain sole guarded GoalBrief generator, including when personal requests exist. | Actual App synthetic request carries exact goal version/assessment; authored typed result appears as Review next step. Requests remain reviewable. |
| Routes/Authority labels don't explain their outcomes | More goal tools groups Review proposed approaches and Review delegated permissions with short descriptions. Original scenario/delegation paths, rights and confirmation remain. | Actual App open/close → exact draft return; existing route acceptance, permission acceptance/revocation and error recovery checks pass. |
| Assessment and chat share a reading toggle | One Assessment & sources disclosure for full reasoning/date/citations/additional records; conversation has independent reading. Expansion survives return. | Saved explanation → Home → Goal remains expanded; Ask/draft/source return checks pass. No writing/turn/receipt key changed. |
| Equal wording could hide a cited passage; distinct fallback explanation could disappear | Keep original cited segments; preserve distinct native fallback. All brief/condition/request source IDs remain, without a second registry in Goal record. | Equal-position citation and distinct fallback regressions, plus exact five additional source IDs, pass. |
| Confirm step doesn't state its consequence | Name the actual operation: Open question, Open decision request, Create supporting goal or Adopt recommendation. | Cancel restores trigger focus; zero command before confirmation, exactly one on confirmation. Stale-path containment remains. |

Product decisions apply `rule/one-primary-action`, `rule/inline-before-modal`,
`rule/preserve-user-input`, `rule/preserve-mental-model`, `rule/destructive-names-action` and
`rule/keyboard-complete-flow` from Product Design. Reading points change presentation only: no
paraphrase, generated summary, urgency/assignment inference or deleted factual qualification.

## Executed evidence and limits

- [Final Goal gate](artifacts/goal-reading-flow-20261108/final-goal-gate.log):61 passes/9 files,
  covering reading, requests, source IDs, draft recovery, explanation return and optional tools.
- [Main journey run](artifacts/goal-reading-flow-20261108/final-journey.log) has44 passes and one
  superseded locator failure; its GoalBrief correction passes in the final gate. ConversationPlacement,
  FounderJourneyContinuity and GoalCalm pass there. Counts overlap and are not summed.
- [Utility paths](artifacts/goal-reading-flow-20261108/tools.log):4 selected passes;55 nodes
  deliberately skipped. [Final confirmation/authority](artifacts/goal-reading-flow-20261108/confirmation-authority-final.log):
  two selected passes;40 deliberately skipped. Prior failed labels and a1000ms loading-query timeout
  are retained. The latter uses a local bounded5000ms query, not a runtime latency waiver.
- [TypeScript and production build](artifacts/goal-reading-flow-20261108/build-final.log) pass;
  existing dependency-comment and bundle-size advisories remain.
- Current saved Goal and typed session/personal reads return200. New sends return405 before
  forwarding: [Goal read](artifacts/goal-reading-flow-20261108/saved-goal-smoke.json),
  [read/send boundary](artifacts/goal-reading-flow-20261108/saved-preview-smoke.json).

This is provider-free interaction plus existing saved-data read proof. It does not qualify model
generation, company execution, production operation or the unexecuted live visual audit.

## Lifecycle and preservation

Added GoalReadingPoints and two focused regression files. Modified GoalBrief/GoalConversation/App
composition and existing Goal styles. Retired duplicate footer generation, redundant assessment
source registry, old evidence-disclosure names/CSS target, absolute follow-up placement, exact
repeated outcome and generic confirmation label. Existing tests retain substantive assertions with
mapped names/DOM reading structure. Historical records and before source snapshots remain.

Preserved native requests, exact IDs, version/assessment scope, personal and conversation draft
keys, original/fallback text, every distinct source, source authorization, explicit confirmation,
admission, budgets, human pauses, dirty work, original tabs and original5176 service. No API/backend,
schema, migration, dependency, connector, policy, allowance, model or deployment changes. No owned
database or synthetic running host was added. No commit/push or user writing refresh/discard.

Updated plan, DESIGN, current, journey and decision records. Existing preservation lessons apply;
no duplicate learning or unagreed TODO is added. Remaining work: rendered desktop/phone/source/Ask
walkthrough when browser access is available, followed by founder assessment of this direction.
