# One Home with a Decisions filter — 2026-11-02

The requested change is complete. Home has **All needs** and **Decisions** filters. Remove the
top-right Decisions destination and its waiting overlay; retain the same decision review, correction,
explicit confirmation and receipt. The selected filter is encoded as `?home=decisions`.

## Requirement → affected paths → proof

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| One starting place; reversible filtering. | `App`, `PersonalGoalHome`, `state/ui`; owning header/Home styles. | Native Home selection, Space/Tab/Enter, reload, browser Back/Forward, and375/768/1280px views. No header destination or waiting utility remains. |
| Every request remains independent, including unavailable Goal context. | Full `useWaiting` feed → filtered `DecisionRequests`; existing All needs agenda and unlinked fallback preserved. No request selector or API change. | Native four-request fixture includes three same-worded requests, one without a Goal link; Show more exposes all four and the exact unlinked request opens through GET `/api/decisions/unlinked-copy`200. Component/native-client checks also cover failed personal reads. |
| Preserve work and context through review and return. | Existing decision/source dialogs and receipt; Home filter URL/state; All needs pane stays mounted while hidden. | Native source→review→cancel restores opener focus; linked Goal→Home retains filter. Cancel initial choice→choose another→explicit confirmation→receipt succeeds. Count2→1 removes only the recorded request; independent Atlas allocation remains on All needs. Expanded progress and other requests survive filter switching. |
| Pending, failure and empty are distinguishable and recoverable. | Existing `DecisionRequests` state/retry handlers reused inside Home. | Native held read→both requests; one injected503→Try again→200; empty filter→All needs with other personal requests. No stale zero count is presented while loading or failed. |
| Reachable, readable controls on phone and desktop. | Filter pressed states, request heading hierarchy and44px request controls. | Native geometry20/23 checks375/768px; desktop1280px; selected final axe4.14.0 samples have zero violations. Normal console warnings/errors and network faults are zero. |

## Evidence and failures retained

Artifacts: [home-decisions-filter-20261102](artifacts/home-decisions-filter-20261102/).

- `regression-before.log`: all four initial workflow regressions fail before implementation.
- `core-verified.log`:55 checks pass across four core files, including explicit commit/read/authority
  guards in the existing shell suites. `dependent-checks.log`:67 checks across11 dependent files
  pass; the UI state checks overlap, so these are not additive independent guarantees.
- Preservation review finds that the first filter implementation remounts All needs and loses open
  context. `context-before.log` records the failing successful-return assertion. Keep All needs
  mounted under `hidden`; `final-affected-checks.log` passes74 checks across eight affected files,
  including the new context regression. Native39→40 and `41-retained-context.json` prove both
  disclosures and the independent request stay available. Final42 axe sample is clean.
- The build catches unsupported `exact` options in new Testing Library role assertions; correct
  those calls rather than changing types or suppressing errors. Final TypeScript/Vite build passes.
- Consistent fixture Home mounting exposes a timing assumption in the existing catalog focus test:
  it captured a card before the250ms search read settled. Preserve the original focus/search/clear/
  filter assertions and wait for the actual typed-query result before capturing its opener. The
  corrected check passes in the final affected run. No production focus policy changed.
- Normal `21-phone-accessibility.json`, `25-desktop-accessibility.json`,
  `26-all-needs-accessibility.json` and final42 have zero axe violations/console errors/warnings.
  The deliberately injected503 is isolated in `31-controlled-recovery-measure.json`, followed by
  successful retry; it is not a normal-route success. `36-unlinked-measure.json` records the exact
  successful unlinked request read. Local representative final performance: LCP420ms,
  CLS0.000599, sampled interaction percentile32ms. These are lab observations on authored data.
- `geometry-gate.js`, `20-phone-geometry.json`, `23-tablet-geometry.json` retain executable edge,
  overflow,44px target and retired-header checks. `37-request-preservation.json` records four
  independent review buttons and zero Goal-link buttons on the unlinked request.
- The first ordinary handoff image44 captured stale compositor paint despite a populated accessible
  tree. Preserve it; presenting the review browser yields verified visible image45. Existing user
  tabs were not reloaded or closed.

Fresh independent review finds no material blocker and confirms the full waiting feed, retained
review/consent controls, URL return and retirement inventory. Its observation about disclosure
remounting led to the additional failing/passing preservation check above.

## Lifecycle and limits

Modify10 existing frontend files plus the frontend README. Add two focused test files and isolated
audit fixtures/receipts. Retire the `waiting` utility union/producer/overlay, its shell-only selectors,
the fixture-only Home→catalog bypass, and catalog copy pointing to “Decisions above”. Fixture catalog
behavior remains under Company goals; original zoom/source/search/commit assertions remain in their
actual destinations. The request model, `waiting` query/API and backend Work waiting statuses remain
current and deliberately preserved. No temporary runtime compatibility path or second decision inbox.

The111-file pre-change source baseline and hash inventory remain at
`/tmp/fyralis-home-decisions-20261102-baseline` and `baseline.json`; `scoped.diff` maps the existing
frontend changes. Preserve unrelated dirty work, private drafts, actual requests, authority, budgets,
human pauses, original data and earlier proof. No backend/API/schema/migration/dependency/provider
change, company/model call, database copy, deployment or commit.

Refresh ordinary synthetic preview5187 and leave a new review tab without reloading existing user
tabs. Stop instrumented5188 and retire its reproducible browser build after saving hashes; retain
audit source, screenshots, manifest, failed checks and successful receipts. Update current/journey,
the material navigation decision, reusable lessons and plan/README. No agreed TODO deferral changed.

The **full affected UI flow** is locally verified. A fresh exhaustive whole-app UX Audit was not
run; its formal verdict would be Incomplete. This proof does not certify real-company completeness,
native backend authorization, live-model meaning/latency, production operation, screen-reader use or
human comprehension. Existing authority controls were preserved, not promoted by synthetic success.
