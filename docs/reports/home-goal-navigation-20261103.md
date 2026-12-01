# Home leads to the relevant Goal — 2026-11-03

The founder's requirement is one place to start: identify the Goal needing attention, open it at
the relevant blocker or action, then review there. Home now presents a bounded list of whole-row
Goal destinations with a brief recorded reason. All and Decisions use the same composition.
Opening a row performs navigation only; it neither opens a review dialog nor submits a command.

## Requirement → affected paths → proof

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| One destination per Goal | `PersonalGoalHome`, `HomeGoalCard`, `DecisionRequests`, owning `home-navigation.css` | Native Home has three Goal rows, Show more, and no separate Review controls. Both filters open native Goals. |
| Land at the real request | `homeAttention` intent types → `App` handoff → `GoalBrief` anchors and `GoalInterventionDetails` exact request keys | New App regressions and desktop/phone clicks focus and reveal the actual blocker/decision above navigation and Ask. |
| Keep independent requests | Existing explicit-ID `homeAgenda` grouping; native Goal waiting/check consumers | Atlas decision commits once; it leaves Decisions while the separate staffing request remains in All and in Goal. Same-word checks keep independent reply controls. |
| Preserve drafts, sources and explicit confirmation | Existing `GoalFollowUp`, `FactualClarifications`, shared draft/receipt custody and native Decision workspace | Native source read → cancel initial option → correct option → explicit Confirm succeeds. Confirmation writing survives leaving/reopening; exact scoped Save succeeds. |
| Handle changed or failed reads honestly | Native Goal query readiness and one-shot Goal intent | Tests cover failure → explicit Retry → exact action; cached assessment → fresh matching or changed result; withdrawn exact request; both current/changed late results while writing in Ask. No substituted action or focus theft. |
| Preserve return and closed-Goal requests | Existing App inspector return and native waiting requests | Native Back restores Home filter, expanded list and clicked-row focus. Regression keeps an independent waiting decision reachable on a closed Goal without reopening it. |
| Do not invent personal priorities | Existing Home loading/error/unconnected paths, compact unlinked fallback | Saved Alpen data shows missing personal connections honestly; company browsing remains available. Unlinked and unavailable-Goal requests retain native request access. |

Checks bind Goal version, assessment, condition and, where issued, exact request key. Decisions
retain their own native ID and scope. A changed target yields a latest-state notice. Relevant native
fetch completion, rather than the absence of a visual skeleton, decides when a check intent can be
consumed. Polling cannot replay a consumed arrival or move active Ask/dialog writing.

## Preservation and lifecycle

Added: one-shot typed navigation intent, exact native DOM anchors, owning CSS, focused App
regressions and compact proof artifacts. Modified: Home's producer/row/fallback presentation, App
handoff, Goal arrival, personal confirmation presentation and affected assertions. Removed now:
Home's separate Review controls, per-row secondary request disclosures, Home's duplicate
GoalFollowUp host and the separate linked-decision card layout. Native review remains inside Goal.

Moving confirmation exposed an existing scope difference: Home's scoped form carries a
`request_key`; Goal's generic inline form does not. Personal confirmations therefore use the
existing scoped GoalFollowUp inside Goal, with the same private draft/receipt keys. Generic factual
reporting remains for Goals without personal interventions. Supported Home suggestions remain
read-only optional Goal context only when the native Goal version and assessment match; distinct
native Next guidance is retained. No new execution authority or inferred condition binding.

Preserved: every independent native request, decision/source/reply flow, existing private writing,
Ask/Work contracts, server admission, authority, budgets, human pauses, saved data, frozen hosts and
unrelated dirty work. No backend, schema, migration, dependency, runtime configuration, worker,
company/model command, database copy, compatibility flag or persistence change. There is no
temporary runtime path requiring later retirement.

The checkout was already extensively dirty. The [134-file baseline](artifacts/home-goal-navigation-20261103/baseline.json),
exact before-images, [turn-only diff](artifacts/home-goal-navigation-20261103/turn-diff.patch) and
[changed-file hashes](artifacts/home-goal-navigation-20261103/changed-files.json) distinguish this
work from prior changes. All existing modified test declarations remain; five renamed descriptions
reflect the new navigation boundary. [Declaration mapping](artifacts/home-goal-navigation-20261103/test-declarations.json).
HomeAttention retains exact check/source/draft assertions through the existing native Goal consumer;
HomeQueue retains independent same-word requests and distinct next guidance inside Goal. HomeDecisions
retains source, cancel/correction, commit and filter/expansion assertions through Goal. Relationship
coverage now asserts the exact Goal/decision handoff and that navigation does not open review.

## Executed checks and observed corrections

- Initial focused navigation regressions failed before implementation; the original receipt is
  retained. Iteration failures were obsolete Home selectors, a missing exact confirmation scope,
  closed-Goal request reach and premature cached-read reconciliation. Their corrective tests remain.
- The directly importing affected gate exercised 229 cases in 33 actual files: 225 passed and four
  old presentation selectors failed. Those four assertions were updated to the actual Goal or
  compact fallback destination, retaining their intended behavior.
- Final focused acceptance: **95/95 cases in eight actual files**, including App, App states,
  HomeGoalNavigation's 11 generated cases, GoalAttention, GoalBrief, GoalComposition, HomeQueue and
  FeedbackContinuity. [Receipt](artifacts/home-goal-navigation-20261103/acceptance-final.log).
  That command also listed a nonexistent `GoalReplies.test.tsx`; Vitest ignored it. It is not counted
  as executed proof. There is no claim of a fresh all-frontend-suite pass.
- TypeScript and Vite build pass. The pre-existing bundle-size advisory remains.
  [Receipt](artifacts/home-goal-navigation-20261103/build-final.log).
- Native current-App synthetic desktop flow: Goal/blocker arrival → explicit review → source →
  return; Decisions → Atlas → source → choose → Cancel → corrected choice → explicit Confirm.
  Exactly one decision POST returns 200. Independent staffing request remains. Confirmation writing
  survives close → Home → Goal → reopen; one scoped clarification POST returns 201. Receipt says
  saved; no message is sent. Native request logs are in the desktop measurement receipt.
- At 1280×720, Home Show more is 44px tall and ends at y622.09, above the resting Ask launcher at
  y644. At 390×844, the decision action is 44px tall at y406.25–450.25, below navigation and above
  Ask at y767. Both document widths match their viewports. Phone Back restores Decisions and row
  focus. [Desktop geometry](artifacts/home-goal-navigation-20261103/home-desktop-geometry.json).
- Selected desktop Goal/Home and phone Goal/Home axe scans report **zero violations**, console
  errors/warnings zero, API 5xx zero. Synthetic desktop session LCP 496ms, CLS 0.09993, INP 40ms;
  phone-origin session LCP 672ms, CLS 0.000034, INP 48ms. Metrics are local session observations,
  not field performance. Desktop Home accessibility was also scanned after restoring the viewport.
  [Desktop Goal](artifacts/home-goal-navigation-20261103/goal-desktop-measurements.json),
  [phone Goal](artifacts/home-goal-navigation-20261103/goal-phone-measurements.json),
  [phone Home](artifacts/home-goal-navigation-20261103/home-phone-measurements.json),
  [desktop Home](artifacts/home-goal-navigation-20261103/home-desktop-measurements.json).
- Current source was built against the existing saved-data host through a GET-only proxy. Saved
  Home reports unestablished personal connections and keeps company navigation available. No actual
  personal attention list exists in that snapshot; synthetic data proves that specific active path.
  [Saved state](artifacts/home-goal-navigation-20261103/saved-home-state.json).
- Independent critique of source and desktop screenshots found no material unresolved concern in
  the requested flow: five concrete draft/reach/arrival concerns retained and addressed, no generic
  or duplicate findings. Native interaction and responsive proof are separate parent-run evidence.

Screens: [Home](artifacts/home-goal-navigation-20261103/02-home-after.jpg),
[Goal arrival](artifacts/home-goal-navigation-20261103/03-goal-arrival.jpg),
[phone Home](artifacts/home-goal-navigation-20261103/04-home-phone.jpg),
[phone Goal](artifacts/home-goal-navigation-20261103/05-goal-phone.jpg).

## Remaining boundaries

This closes the scoped frontend navigation change. Strict exhaustive UX Audit remains **Incomplete**:
the complete scenario/stress matrix, participant comprehension, physical keyboard/device behavior,
fresh model semantics and production operation were not qualified. Synthetic command success is
not saved-company mutation or live-model proof. Saved personal requests remain unavailable rather
than manufactured. No paused run was resumed, no new provider call was made and no deployment was
performed. Earlier failure receipts remain alongside the final successful evidence.

Records changed: plan, DESIGN, current position, dated journey entry, material decision and reusable
learning. TODO needs no update: no implementation work was explicitly deferred. Owned audit tabs,
GET-only/audit hosts and generated audit bundles are retired after preserving compact receipts;
the regular 5187 synthetic review preview is refreshed from current source. Existing user tabs,
prior deliverable and frozen saved-data hosts remain untouched.
