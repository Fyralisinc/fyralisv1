# Founder simplification — 2026-10-18

## Why this changed

The user rejected the latest UX as more complicated and overloading. The prior repairs preserved
writing and authority, but their presentation accumulated category links, nested context controls,
repeated freshness explanations and editable forms after saving. Mechanical reliability did not
establish an intuitive product. This pass removes that visible bookkeeping.

## Requirement → affected paths → executed proof → limits

| Requirement | Changed paths | Executed proof | Limit |
| --- | --- | --- | --- |
| Scan goals and act without interpreting assessment categories | PersonalGoalHome, HomeGoalCard, compact GoalInterventionDetails and personal-goals.css: one attention summary, visible goal/status/check progress, personal request/reason and direct action. Other goals share one disclosure. The overview link names its full destination and separately counts goals needing updated information. | Production rendering preserves five actionable goal cards, independent requests and uncertain information while removing per-card context/source disclosures. Mounted desktop/mobile Home, request and decision journeys. | Existing backend priority and supplied prose remain authoritative; no invented urgency or new summaries. |
| Read a goal without repeated system explanations | GoalBrief and goal-brief.css: one freshness notice, a clearly historical checks section and one Sources & update details disclosure. Editing/pinning remain in Goal options in App. | Mounted source opening/return, stale goal and goal-editor opening; production rendering of stale and unassessed cases. | Inactive updates remain inactive and explicitly described. Missing working material remains missing. |
| Finish an answer, then correct it only when wanted | GoalFeedback and product-feedback.css collapse an acknowledged answer into one confirmation with expandable exact text, Edit and original source. A direct confirmation appears once under Your part in GoalBrief. Home acknowledges a returning saved reply before removing its request. | Mounted answer → save → Home confirmation → return → edit → simulated503 → retry → collapsed saved answer with keyboard focus → original report. Sign-out/sign-in restores the backend-shaped saved answer; mobile width390 equals scroll width390. Production rendering asserts one answer input and no competing Reply button. | This uses the fictional API in browser. Native Evidence durability and access proof belong to the preceding repair; no backend runtime changed here. |
| Simplify without losing independent work or recovery | Existing goal selectors, private drafts, exact report receipts, native writes, retries and decision confirmation remain. Related decision detail is opened directly. | Mounted Atlas choice confirmation removes that decision while retaining the release-engineer request. Goal options still opens the existing editor. Scoped production checks and normal frontend build pass. | No external handoff, new model behavior, broad reliability or measured founder relief claim. |

## Evidence and verification

Evidence is in `artifacts/founder-simplification-20261018-01/`:

- `before-home.png`, `home.png`, `mobile-home.png`: actual production frontend, fictional data.
- `save-confirmed.txt`, `returned-answer.txt`, `session-return.txt`, `correction-retry.txt`,
  `saved-source.txt`, `saved-answer.png`, `mobile-saved-answer.png`: contribution/correction journey.
- `single-answer-path.txt`, `request-source.txt`, `goal-options-editor.txt`,
  `decision-preserves-independent-request.txt`: one primary answer path and retained capabilities.
- `check-simplification.tsx` / `production-checks.json`: executed production components/preview
  contracts, not screenshots alone. `build.txt`: TypeScript and Vite build.
- Existing affected interaction tests were updated for progressive disclosure. Vitest was not
  rerun after the previously documented startup stalls; do not label these tests executed.
- Scoped formatting and whitespace checks pass. No unrelated application or backend suite ran.

Two browser assertions initially missed their target: a report includes its attribution prefix,
and reload restores the selected goal route. Fresh DOM inspection corrected both test assumptions;
neither was a product failure. Typechecking caught an optional source ID and a browser-style
`exact` option accidentally used in a Testing Library locator; both were fixed before final build.

## Lifecycle and records

Removed: three Home category links and sections, per-card context/source disclosures, duplicate
saved-report prose, permanently expanded saved textareas, duplicate confirmation actions,
repeated maintenance instructions and their unused styles. Sources and update mechanics moved to
existing detail views; no backend capability was removed. Editing/pinning moved to one secondary
Goal options disclosure. No feature flag, compatibility path, backend contract, schema, migration,
worker, operational configuration or data producer was added or changed.

Preserved: immutable Evidence and own-report correction/access gates, private unsent writing,
retries, explicit decision confirmation, independent actions, real Alpen data, paused runs,
allowances, historical receipts and unrelated checkout changes. No paid calls or real company writes.

Current/journey, the plan/report, one behavioral decision and reusable lesson are updated. TODO has
no meaningful change: this pass adds no new deferral or claim to close existing operating gaps.
The preview remains synthetic. Whether this feels intuitive is a user judgment; these checks prove
specific interactions and simpler visible hierarchy, not scientific usability or product completion.
