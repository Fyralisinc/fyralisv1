# Founder overload repair — 2026-10-18

## Requirement and design basis

The founder should recognize the next useful contribution, act with the available evidence, and
return without having to remember which requests they already answered. The implementation follows
the [repair plan](../plans/founder-overload-repair-20261018.md) and the six findings in the
[walkthrough](founder-overload-audit-20261018.md).

Applied visibility of system status, recognition over recall, consistency and progressive disclosure
from [Nielsen's usability heuristics](https://www.nngroup.com/articles/ten-usability-heuristics/).
These are established design methods. The executed checks below prove specific behavior and layout,
not scientifically established founder relief or production reliability.

## Changes and affected paths

| Requirement | Changed producer and consumers | Executed proof |
| --- | --- | --- |
| Acknowledge my contribution wherever I return | The existing clarification receipt records the exact request context from the opened form. Shared `goalReplies` reads the current goal/version/assessment/question and matching draft. Home count/card, GoalBrief and company cards consume the acknowledgement. | Answer → saved → Home shows4 outstanding goals plus1 reply saved → catalog acknowledgement → detail → reopen. Edit/failed correction restores5; retry restores4. |
| Let me inspect the evidence and request missing material | GoalFollowUp reads the first cited source through existing authorized `useEvidence`, with full-source access and error/retry. Open request describes the actual entry. Ask for missing material prepares an editable request quoting the specific task, focuses the draft and preserves existing edits. | Inline source → material draft → edit → repeated material action retains text → copy → full source → return. Nothing sent. |
| Make the first scan shorter | HomeGoalCard keeps goal/status, request and evidenced timing visible. Full position, counts/date and personal rationale remain in named disclosures. Existing requests and order remain. | Production render plus desktop and390px mobile. First card446→286px; fifth goal starts2228→1598px in the same post-decision scenario. |
| Avoid promises of an update that is not active | Home, reply acknowledgement and goal detail distinguish actual queued/running/failed/idle state. Stale goals no longer offer optional next-step exploration that only repeats the assessment warning. | Native SOC2 view shows unavailable recovery without the dead-end control; saved state cases execute in the component/selector proof. |
| Summary shortcuts reach their exact subsets | PersonalGoalHome uses separate current-no-request and uncertain-goal sections and focus destinations. | Need updates focuses only SOC2/ARR; No request focuses only retention. |
| Present outcome evidence before judgment | GoalFeedback leads with saved observation sufficiency and the structured continue_observing disposition. Effect summaries remain, including negative findings; the next evidence/checkpoint is visible. | Actual retention view says Still observing results. Render proof preserves explicit negative later results and positive supported effects. |

A receipt recognizes a reply to the form opened from a specific request. It does not establish that
the unknown fact is now known, an executive decision was made, or the goal is complete. Every issued
question in that form must have a matching saved reply before that request is acknowledged. Other
request keys, unsaved edits, new assessments, stale views and changed versions do not inherit it.
Independently linked decisions and action requests remain. The receipt lives in the existing private
authenticated session owner; this change does not introduce durable cross-session receipt storage.

## Executed qualification

Bundle: `artifacts/founder-overload-repair-20261018-01/`.

- Normal TypeScript/Vite production build passes (`build.txt`). Affected-file Prettier passes.
- `check-repair.tsx` executes actual shared selectors and production React rendering, including exact
  request acknowledgement, unsaved/partial/unrelated inputs, edit/restore, new version/assessment,
  stale data, compact context, distinct summary subsets, maintenance states and outcome dispositions.
  Output: `proof.json`. The initial harness used the wrong outcome route; corrected it to the existing
  native `/goals/:id/expectations` contract and required a successful response/items before rendering.
  This was a proof setup error, not an application failure.
- Mounted frontend/native client with the isolated fictional API completed the positive answer
  journey and explicit503 correction: failed input remains present after navigation, is not counted
  as acknowledged, and successful retry produces the new receipt. Files include `answer-home.txt`,
  `reply-catalog.txt`, `failed-correction.txt`, `corrected-retry-home.txt` and screenshots.
- Material drafting/full-source return preserves custom writing. The added material shortcut never
  overwrites an existing draft. Its focus moves directly to the message editor; no extra form field
  is required. `material-source-return.txt` records the final behavior.
- Both summary destinations, stale-goal view and outcome view are saved in the bundle. Atlas choice
  → explicit confirm → recorded receipt preserves the independent staffing request and correctly
  says update not scheduled (`decision-independent-request.txt`).
- At390×844, the first action is around552px instead of712px. The fifth card starts about630px earlier
  (28% less vertical distance). The answer remains at232–322px, width336px, with16px text and no
  horizontal overflow. Geometry and screenshots are retained.

Existing affected Vitest labels were updated and compile in the build. The known stalled Vitest
startup was not rerun. Executed component/render proof and mounted browser journeys are the current
gates. No unrelated backend/test infrastructure work was performed.

## Remaining capability limits

- The Acme evidence still does not contain the actual recovery commitments. The product now shows
  what is available and prepares a specific request; it cannot complete a review without the material.
  The buyer intervention also does not acquire formal decision authority merely because its wording
  asks for a choice. Existing native decision flows are preserved.
- This preview still cannot start an assessment update. The UI no longer implies that idle work is
  underway. Worker deployment, permissions and actual maintenance require separate operational proof.
- Reply acknowledgements and drafts remain session-scoped. No database/schema/API was added to make
  them survive a reload or another device. Real Alpen end-to-end operation was not requalified.
- The mobile improvement is measured geometry. Founder task observation remains necessary to judge
  comprehension, emotional burden and whether the priority presentation is sufficient.

## Lifecycle and records

Added one small shared reply selector and the scoped proof/report. Modified existing Home, detail,
request, feedback and catalog consumers, receipt metadata, component CSS and four affected label
tests. Retired the mixed summary destination, duplicate initial-card situation prose, stale-goal
empty next-step disclosure, misleading idle awaiting wording and the old outcome heading. No runtime
producer/consumer retains the superseded labels/destination; historical reports remain evidence.

No API/schema/migration, worker, model call, permission/budget/pause change, feature flag or new
compatibility path. No company data changed. Only synthetic5187 assets were rebuilt. Real5176/5188
and unrelated dirty work remain. Synthetic test mutations were reset; viewport restored. Temporary
proof output module was removed, while the reusable script and receipts remain.

Updated current/journey, the material behavior decision and the reusable acknowledgement lesson.
TODO did not change: no new deferral was agreed. Shared blockers and durable handoff tracking retain
their previous deferral.
