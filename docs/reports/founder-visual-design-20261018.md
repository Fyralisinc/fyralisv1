# Founder visual design — 2026-10-18

## Intent

Give the simplified product a coherent, calm and capable visual identity. Goal, status and personal
action remain the first scan. Warm paper and deep evergreen actions, expressive system-serif headings,
quiet borders, restrained status colors and consistent spacing replace the mixed visual treatment.
Dense operational text remains sans-serif. Relief is the design intent, not a measured outcome.

## Requirement → paths → executed proof → limits

| Requirement | Affected paths | Executed proof | Remaining limits |
| --- | --- | --- | --- |
| Calm, legible first scan without adding concepts | Shared tokens, app navigation, PersonalGoalHome/HomeGoalCard and goal-home/personal-goals styles. Existing information and priorities are preserved. | Actual desktop1280×800 and mobile390×844 Home; direct request/decision controls remain discoverable. Production rendering retains the simplification invariants. | Existing priorities and prose still depend on backend quality. No founder observation or time-to-action measurement. |
| One visual language across the journey | GoalBrief, request/answer/decision/Ask/source, feedback, goal editor and draft-recovery styles; preview chrome. Both normal main.tsx and preview/main.tsx load the same design files. | Mounted goal detail, answer dialog, source drawer and return, explicit decision selection/confirmation, saved acknowledgement, mobile editor and Ask focus. Normal TypeScript/Vite build passes. | Browser uses fictional data/API. This is not a new proof of live models, backend operation or external handoff. Ask was opened and typed into, not submitted to a real model. |
| Make action clear and state truthful | Evergreen primary buttons; subdued utilities; Home and GoalBrief presentation-only status attributes follow existing displayed states. | Atlas decision saves, changes to Decision recorded and retains the separate staffing request. Home answer acknowledgement removes only the answered request. Existing rendering proof checks independent work and historical/unknown positions. | No invented progress, statuses, ownership or assessments. No business contracts changed. |
| Read and act comfortably on phone/keyboard | Responsive cards, catalog/search, editor/dialog sizing, shared focus ring and reduced-motion support. | Home and catalog document widths equal390px; answer dialog374px; correction state has no horizontally offscreen buttons/textareas. Tab reaches Save answer with a visible2px evergreen outline. Ask input also has a visible2px outline. Save → View answer → Edit → corrected save completes in the mounted fictional app. | This is scoped responsive/focus evidence, not a full accessibility conformance audit or all-device qualification. |
| Readable shared colors | tokens.css and owning component styles | Eight text/background pairs exceed4.5:1; muted-on-paper4.80:1, main text11.30:1, primary action9.16:1. | Token checks do not certify every legacy color or control. |

## Evidence

`artifacts/founder-visual-design-20261018-01/` contains:

- `before-home.png`, `home-desktop.png`, `home-mobile.png`, `catalog.png`, `catalog-mobile.png`.
- `goal.png`, `answer-dialog.png`, `answer-mobile.png`, `editor-mobile.png`, `ask-mobile.png`.
- `decision.png`, `source.png`, `decision-saved.txt/png`, `correction-mobile.txt/png`.
- `build.txt`: normal production build; `rendering.txt`: existing simplification checks executed
  against current production components. No broad backend suite or stalled Vitest retry.
- `contrast.json`, `browser-proof.json`, `provenance.json`, scoped formatting/whitespace output.

Browser observations were corrected when the tool captured the transient loading state or attempted
to inspect a dialog that had already closed after successful saving. Fresh settled DOM showed the
Home acknowledgement/decision receipt; these were test assumptions, not product failures. An early
mobile screenshot retained desktop raster scaling immediately after a viewport change; settled DOM
geometry and subsequent screenshots confirmed the requested viewport. No app workaround was added.

## Lifecycle and records

Added: shared display-font, surface/action/status and elevation tokens; presentation-only status
attributes. No new product object, page or navigation category.

Modified: existing owning styles for app, goal-home, personal-goals, goal-brief, follow-up,
product-feedback, draft-recovery, tokens and synthetic preview; two status JSX attributes.
Normal and preview composition roots remain unchanged and consume the shared styles.

Retired/removed: violet accent token and its runtime consumers, inconsistent surface/action colors,
unformatted Add goal control. Existing styles were replaced in their owners; no parallel theme,
feature flag, temporary compatibility path or cleanup owner is needed.

Preserved: all goal/assessment/request/report data, existing saves/edits/recovery and explicit choice
confirmation, backend contracts, APIs, schemas, migrations, workers, configuration, model budgets,
real Alpen previews, paused runs, historical receipts and unrelated checkout work. No paid calls,
external messages or real company mutations occurred. Test input and choices were reset by reloading
only the synthetic preview; the temporary browser tab and viewport override are removed at closeout.

Updated current context, current-position and dated journey, the plan/report and the visual design
decision. No reusable architecture lesson was discovered; learnings.md is unchanged. TODO is unchanged
because no existing operating gap was closed or newly deferred by this presentation work.
