# Founder intuitive flow — 2026-10-18

## Requirement and diagnosis

The founder should see where a goal stands, why it needs them and what the next click does without
decoding the UI. Continued inspection confirmed that previous reliability fixes left the reading
and action structure unclear: Home hid the goal position, long sentences acted as unlabeled
buttons, and confirmation preparation repeated several layers of explanation before the input.
Goal detail also offered generic follow-up controls alongside the specific personal request.

The open real5176 tab serves an earlier frontend. The current synthetic preview was inspected
separately; it also exhibited these design problems. Real5176/5188 have not been replaced.

## Affected paths and implementation

- HomeGoalCard now presents the saved goal situation beside Your part, in one ordered column of
  goal cards. View goal, Review request and Review decision are explicit, distinct controls.
  The reason remains visible. Existing priority ordering and independent requests remain intact.
- Decision-only cards now read the already available current, version-matched overview. This closes
  a consumer gap: hiring had an assessment but its card used only the decision request. Current
  counts cover all assessed goal conditions; pre-decision narrative/counts are explicitly earlier.
- Shared GoalInterventionDetails gives Home and detail the same request entry. GoalBrief suppresses
  duplicate generic follow-ups when specific personal interventions are present; check explanations
  and source access remain. Generic paths without a specific intervention remain available.
- GoalFollowUp names the task plainly. An admitted confirmation opens Your input with the existing
  question and answer form first; the reason, original update and optional message follow. Action
  requests open their action/reason and source review. Focused FactualClarifications removes repeated
  headings/instructions, retains question context on demand, and preserves native saving/recovery.
- Retired the old Home footer/context controls, their unused styles, the redundant check label in
  personal request detail and old Prepare labels. Updated affected test expectations. No new schema,
  API, migration, worker, semantic inference, paid model call or compatibility layer.

## Executed proof

Bundle: `artifacts/founder-intuitive-flow-20261017-01/`.

- Normal TypeScript/Vite build passes (`build.txt`).
- Executed actual React rendering and shared selectors (`check-render.tsx`, `render-proof.json`):
  visible position/reason, distinct controls, removed footer, independent decision/intervention,
  qualified pre-decision context, current overview on a decision-only card, rejected stale/version
  mismatch, focused question before optional detail, unchanged ordinary factual form, and no
  duplicate generic follow-ups beside a specific personal request.
- Mounted fictional App/client: Home → action review → original source → return → draft message →
  close/reopen → matching Goal detail retains the edited message. Message was never sent.
- Home → Atlas decision → explicit confirmation → recorded choice. Card changes to Decision
  recorded, labels its previous assessment and preserves the independent staffing request.
- Home → confirmation → answer → save → close/reopen preserves acknowledgement without repeat-save.
  Existing report commands and receipt semantics remain; no completed goal is fabricated.
- At390×844, the confirmation answer occupies y231.8–321.8 with16px type, and Save is visible without
  scrolling. The previous audit measured an unsaved confirmation answer around y613. The document
  remains390px wide. Desktop and mobile screenshots are retained; viewport restored.

New/updated Vitest assertions compile but were not executed because repeated startup stalls are
already documented. The executable React rendering and browser checks above are separate proof.
No unrelated test-infrastructure work was undertaken.

## Remaining limits and lifecycle

These changes are an interaction hypothesis, not measured evidence that founders find the product
intuitive or relieving. Real founder task observation and feedback remain necessary. Long source
material, incomplete assessment coverage, missing review documents and backend maintenance activity
remain independent limitations; this UI does not invent them. Native sources remain readable.

Only fictional5187 assets were published. Synthetic test reports/choice were reset after proof and
Home was shown. Original Alpen data, real runtimes, closed allowances, human pauses and unrelated
dirty work remain. No backend writes or paid calls occurred. No temporary compatibility path or new
deferral was introduced. Current/journey, the behavior decision and reusable lesson were updated;
TODO did not require a change.
