# Ask to goal continuity — 2026-10-17

## Delivered

A founder can open a goal directly from an answer, review its current saved status and personal
next move, prepare a follow-up, and return to the same answer and reading position. Cancelling a follow-up question also preserves reading position and focus. The question,
answer and citations are retained during that exploration; no second Ask is required. The actual
App is published in the fictional Rook preview at **http://127.0.0.1:5187/**.

The connections are precise but limited: the answer and an authorized Goal/matching-version
assessment use the same Evidence ID. The UI says “Goal using this evidence.” It does not infer a
named goal, owner, urgency or common blocker from prose. Multiple goals sharing a source remain
separate, with two visible and the rest in a disclosure. Explicit released goal IDs retain their
native navigation path and authorized detail read.

## Requirement → affected paths → proof → remaining gap

| Requirement | Affected paths | Executed proof | Remaining gap |
|---|---|---|---|
| Continue from understanding to work | Released Ask citations → readable company/personal/focus records → `goalsUsingEvidence` → `AnswerGoalLinks` → native Goal detail | Native client answer matched Acme/Growth/Atlas; each detail has its saved actor intervention. Desktop/mobile browser opened links and prepared actual shared drafts | Shared evidence is a navigation clue, not semantic proof of a shared blocker; only loaded records are considered |
| Preserve the investigation | App explicit Ask exploration state → mounted hidden answer → return control/focus | Source → goal → edited draft → answer → goal retains edited text; later paragraph returns to its link and scroll position (desktop370px, mobile394px). Dismiss returns focus to Goal detail | Answer and drafts remain session state; no durable conversation or delivery tracking |
| Keep ordinary navigation clear | Existing route reset plus explicit Home/Company controls; full-workspace result layout | Home dismisses an ordinary answer even when already selected. Hidden Home/detail do not expose background controls. The old238px sidebar offset is removed | Exhaustive keyboard/screen-reader qualification was not run |
| Preserve admission and factual scope | Existing native reads and commands; failed reads omitted from derived link inputs | Browser personal failure withdraws derived links while preserving the released answer/source access; restoration repopulates the same answer. Selector rejects wrong-version/unavailable assessment links and text-only resemblance | Failed-source authorization is still the existing native source boundary; no new backend security qualification |
| Support existing Ask modes coherently | Quick answer context, goal focus, attention list and model-diff goal links share navigation handler; proposals retain explicit confirmation | Browser goal-focus exploration/return, proposal → Confirm → actual synthetic pin, saved attention → goal. Native typed-mode checks cover filtered changes and empty attention | Model-diff navigation is checked at the native data boundary and code path, not separately browser-driven |
| Recover from sparse saved views | Ask visual empty-state rendering → Review Home | Empty saved attention explicitly states its limited scope, and Review Home restores personal requests | Saved company attention is still a separate projection from personal requests; this frontend change does not merge backend semantics |
| Explain the effect of an action | Existing Ask pin proposal copy | Corrected “on your Home” to the actual Company goals / Pinned destination; existing expectation updated | Recommendation refresh remains its existing permission/spending boundary; no model refresh executed |

## Executed verification

- `npm run build`: TypeScript plus ordinary Vite build passes (116modules).
- `node web/scripts/check-answer-goals.mjs`: focused native-client and exact-source selector checks
  pass, including canonical/assessment/condition/intervention sources, unavailable/wrong versions,
  duplicates, multiple goals per source, closed-goal navigation and unsupported answers. Typed
  proposals do not mutate before explicit confirmation.
- `node web/scripts/check-preview-ux.mjs`: existing eight simulator workflow groups pass after
  adding its typed Ask modes. No network fallback, model calls or real-data writes.
- Actual App browser: initial desktop answer/source/goal/draft/return; failed-link restoration;
  ordinary Home dismissal; empty visual recovery; explicit navigation and confirmed pin; mobile
 390×844 answer → goal → edited draft → return → reopen → dismiss with restored focus. Document
  width390, result width390, no visible underlying main. Browser error/warning log empty at capture.
- Added `AnswerContinuity.test.tsx` for bounded shared-source rendering and full native-client App
  continuity; updated the existing pin-copy expectation. These Vitest interaction assertions are
  not counted as executed: the immediately preceding bounded attempt stalled before assertions.
  No unrelated test infrastructure repair/retry. The browser exercised the successful interaction.
- Scoped formatting and diff/whitespace checks pass. Proof output and screenshots are in
  `artifacts/ask-goal-continuity-20261017-01/`.

A final cancel-and-return check caught the answer remounting at scroll0. Retaining its DOM during
the Ask dialog and focusing only a new answer fixes the interruption; the corrected browser flow
restores the follow-up button and reading position. A regression assertion was added.

An initial TypeScript build caught optional goal_gaps access; corrected before the passing build.
The visual inspection found obsolete sidebar positioning and focus remaining behind the answer;
these are fixed in the actual product CSS/rendering. The existing simulator previously ignored typed
Ask modes; it now mirrors those existing contracts so their real UI can be audited.

## Lifecycle and records

Added: one exact-Evidence selector, bounded answer-goal link component, scoped check script and
interaction regressions, plan/report/proof artifacts. Modified: existing App Ask rendering/state,
source inventory, focus/navigation and pin copy; affected CSS and simulator's existing Ask route.
Removed: obsolete sidebar offset/mobile absolute positioning, the always-expanded duplicate source
inventory, and unconditional destructive result reset during explicit Ask exploration.

The ordinary navigation reset is intentionally retained; so are the full answer, coverage, all
sources, native detail authorization, personal intervention gates and explicit command confirmation.
No backend/API/schema/migration/configuration change, new model work, persistent state or temporary
compatibility path. Existing historical proofs are retained. Real Alpen5176 and its database, model
allowances and human pauses are untouched. The synthetic preview runs the real frontend components.

Current/journey and meaningful decision/lesson records updated. TODO unchanged: no new explicit
postponement or resumption was agreed. This pass does not claim production operation, model answer
quality, real Simanta coverage, semantic shared-constraint understanding or human usability validation.

## Remaining product gaps

- Durable handoff, delivery, acknowledgement and follow-up tracking.
- Core reconciliation of decisions with refreshed goal assessments.
- Evidence-supported cross-goal constraints rather than merely shared sources.
- Real personal coverage and saved-data latency.
- Unified semantics between saved company attention and personal requests.
