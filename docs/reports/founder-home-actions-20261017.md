# Founder Home: show where help is needed

## Requirement and finding

A founder should be able to notice a request or blocker, understand the goal and their connection,
and take a useful next step from Home. The previous Home still required choosing a goal, waiting
for Focus and looking through its checks. Additional filters did not remove that work.

## Changed paths and lifecycle

- **Added:** `homeAttention.ts` selects eligible existing records; `HomeGoalCard.tsx` presents the
  actual check, relationship, saved guidance, dates, sources and follow-up together. New scoped
  Home regression tests and a labelled full-App browser harness preserve the correction paths.
- **Modified:** PersonalGoalHome now leads with independent decision requests and up to three
  goal action cards, with access to further cards and the other linked goals. Current saved
  personal rank is preserved; otherwise recorded blockers appear first without inferred urgency.
  Missing personal connections produce explicitly labelled company context. Home is named Home.
- **Modified:** DecisionRequests shows the exact required input and recorded affected-goal links.
  Request expansion focuses the fourth review button, rather than an intervening goal link.
- **Reused:** GoalFollowUp now takes the Goal and Gap it actually uses, instead of an entire Focus.
  Home can open it without a Focus request. Its private session/version/assessment key, editable
  per-condition messages, recipient requirement and copy-only semantics remain the same in detail.
  Home stores IDs and re-derives the draft's basis from current allowed records; failed reads,
  changed basis or missing conditions remove the active personal dialog.
- **Retired:** GoalHome's alternate personal catalog/ranking/next renderer and its unused CSS;
  the old passive Home fallback and styles. Company grouping/search/filter/zoom remain the company
  exploration path. No compatibility flag or second personal presentation remains active.
- **Preserved:** authorization, saved evidence, native decision and Next confirmation, GoalFocus,
  private draft lifetime, source reader, paused runs, budgets, current preview database and host.
  No backend/API/persistent schema/migration/configuration/dependency/provider/worker change.

Producers inspected: authenticated Waiting, personal core Goal/Gap/Next/relevance, saved personal
review freshness/citations, and company paginated Goal/Gap projection. Consumers inspected:
App composition and navigation; Home and company catalog; goal brief and follow-up; decision
workspace and shared request list; source drawer and session draft context. The component input
change was searched across all callers. The remaining `personal` prop belongs to GoalConnections,
not the retired GoalHome mode.

## Product decisions made during verification

- A decision linked to a goal does **not** establish that it covers every condition on that goal.
  An initial goal-ID deduplication was removed: the request appears first and independent checks
  remain accessible below. Suppressing those checks could hide a different blocker.
- A general Goal Next suggestion is labelled as guidance for the goal, even if the person also
  has a saved priority card. Only an actually supported personal next move says “Suggested for you”.
- A small screen exposed excessive introductory copy before the action. Shorten the heading and
  move detailed personal coverage into a disclosure; keep missing personal links visible.
- Unknown conditions remain unconfirmed checks, not blockers. Source dates and assessment dates
  remain separate. No recommendation or follow-up establishes a recipient, assignment or delivery.

## Executed proof

### Provider-free mechanics and actual browser interaction

- TypeScript build and production Vite build pass. Scoped formatting passes.
- Executed selector assertions cover current personal and company paths, exact blocked/unknown
  checks, source-supported personal next, matching current Goal Next, saved rank, absent links,
  stale/missing/mismatched/closed/proposed exclusions, old review and accepted recommendation.
  A core suggestion remains non-personal when the priority card has no supported next move.
- Controlled browser runs use the real App, query hooks and native HTTP client with explicit
  fictional Rook/status response variants. No real commands or provider calls are made.
- Home shows the actual Legal blocker and saved next with **zero goal reads**. The user opens the
  exact draft, names a recipient, edits and successfully copies it. Escape returns to its trigger.
- Original source opens from Home. Opening the actual goal preserves the same edited draft.
  Selecting the other unconfirmed condition opens its matching draft and retains the distinction.
- A denied personal refresh withdraws the personal action/dialog; separately authorized company
  context remains labelled. Restoring the read restores personal actions. A separate failed-read
  case completes user-visible Try again → personal context → usable follow-up, with focus restored.
- The decision request exposes input and affected goal, then opens the existing decision workspace.
  Other checks on the same goal remain present. Five requests start with three visible; expansion
  reveals the rest and focuses request four's review control despite the new goal-link buttons.
- At 390×844, page and Home widths are 390px; the follow-up dialog is 374px with no horizontal
  overflow. The shorter introduction leaves the blocker and direct follow-up visible sooner.

The new/updated Vitest cases are preserved but **not claimed as executed**. Recent scoped attempts
in the preceding UX passes stalled before any completed assertions; this pass does not spend time
repairing unrelated runner infrastructure or repeat broad tests. Browser interaction and selector
assertions are separate evidence, not a claim that the automated component suite passed.

### Actual Alpen preview

Static assets published to the existing `127.0.0.1:5176` host, with previous assets retained in the
bundle. Backend PID 4611, the preview database, original runtime and Ask ledger are unchanged.
Actual Home shows Simanta, zero recorded decisions and incomplete personal links. It surfaces the
existing audit assessment and its five unconfirmed checks as company context. Select Auditor fix
reviews → Draft follow-up opens the exact dated saved condition directly on Home, with recipient
empty and copy disabled. Escape returns to the initiating control. Read source opens the authorized
September 15 Fortnightly Sync, then returns to the same Home source button. Company pagination is
still active and the count says “in the records loaded so far”. The final screenshot and exact
observations are retained in `browser-receipt.json`. The Ask ledger is byte-identical at 3/6 used. No model calls,
messages, maintenance, company commands or held-run continuation are part of this work.

## Remaining gaps

Alpen's saved Simanta relationships and personal priority coverage remain incomplete, with very
limited maintained assessments. The available audit checks cannot establish Simanta's ownership or
a company-wide all-clear. Home therefore exposes company context honestly. Backend pagination/read
latency still delays the fallback; no low-latency or broad semantic-quality claim is made.

Follow-ups are editable questions with user-chosen recipients and a copy action. Delivery and replies
are not tracked. Preview writes remain restricted. The controlled native-client workflow does not
qualify production entitlement, real decision writes, live-model quality or reliability at scale.

## Records and artifacts

`artifacts/founder-home-actions-20261017-01/` contains source/asset backups, exact selector checks,
controlled browser harness, build/type/format output, publication hashes and final browser receipt.
Current context, journey, existing plan, one behavioral decision and a reusable lesson are updated.
No new postponement agreement was made; TODO is unchanged. Historical receipts and failed runs remain.
