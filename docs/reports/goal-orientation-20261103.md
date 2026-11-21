# Founder orientation — 2026-11-03

Persona: an overloaded founder or executive returning between interruptions. The UI must establish
what matters and what a click will do without instructions. Scoped implementation is complete;
strict full UX Audit remains **Incomplete**. This is real App code with native browser interaction,
not a staged mockup. Impeccable, Product Design and UX Audit informed the work.

## Requirement → affected paths → result

| Requirement | Active producers and consumers | Result |
| --- | --- | --- |
| A calm, predictable Home start | PersonalGoalHome agenda → HomeGoalCard → exact decision/reply/Goal callbacks | Goal context leads; a short request and explicit Review distinguish acting from navigating. Three initial rows, independent requests, Decisions filter, Show more and all authority gates remain. |
| Scan company work without reading paragraphs | company cards/GapRead → GoalHome → source, request, supporting Goal and search-return routes | Title, standing, saved status and check state form a scan line. Preview owns prose and supporting links. Search, filters, expanded return context and original sources survive. |
| Understand an expanded Goal before acting | current-version focus or permitted saved overview → GoalBrief → check evidence, personal contribution, GoalFollowUp, Work and record controls | Outcome/standing and position precede a visible check map. Desktop pairs checks with help; phone stacks them. Each row expands to its exact reason, sources and optional draft. |
| Represent uncertainty and authority faithfully | existing Goal/version/assessment/freshness/request gates → CheckProgress and CheckIcon | Counts describe recorded checks only. All-unknown checks show “unconfirmed”, not an empty progress track. Earlier/closed/after-decision counts are muted/qualified; missing or mismatched data has no chart. No reply/choice automatically completes a Goal. |
| Preserve orientation after a consequential action | existing native decision commit → App receipt/inspector → updated Goal | Only a confirmed choice on the same related Goal returns that Goal to its overview. Cancel remains nonmutating; an explicitly corrected choice commits once. Independent staffing requests remain. |

## Executed proof and corrections

- [Preserved before-images and source hashes](artifacts/goal-orientation-20261103/baseline.json)
  precede edits. No existing test file or test declaration was removed. The old obligation-before-
  position assertion is explicitly superseded by position/checks-before-help; callbacks and nonexecution
  assertions remain. Catalog selectors change to Preview. The collapsed-first completion assertion
  becomes visible rows plus an actual reason/source disclosure, not a no-op heading click.
- [Initial orientation regressions fail](artifacts/goal-orientation-20261103/orientation-before.log).
  The changed Home/Goal/App gate passes [136 checks in19 files](artifacts/goal-orientation-20261103/verified-affected-tests.log).
  Saved-data refinements receive [45 focused final checks](artifacts/goal-orientation-20261103/uncertainty-final.log).
  [TypeScript](artifacts/goal-orientation-20261103/typecheck.log) and the normal
  [production build](artifacts/goal-orientation-20261103/build.log) pass. The existing bundle-size
  advisory remains. No dependency/symlink, Vitest configuration or timeout was changed.
- Native walkthrough: Home → exact request/Goal; check row → authorized source → return;
  decision → Cancel → different option → Confirm → historical assessment; independent request →
  private edited message → catalog/Goal return → exact clipboard copy. Search and Preview expansion
  survive return. Screenshots05–14 and metrics in the artifact directory bind these interactions.
- Independent review caught the after-save cropped-position state. It was a retained internal scroll
  offset, not an overlay. The [focused failing360→0 regression](artifacts/goal-orientation-20261103/receipt-orientation-before.log)
  now succeeds; [native phone proof](artifacts/goal-orientation-20261103/12-receipt-phone-after.jpg)
  has scrollTop0 and receiptBottom=mainTop289.59. Fresh review confirms this finding resolved.
- [18 layout measurements](artifacts/goal-orientation-20261103/layouts.json) cover Home/catalog/Goal
  at375/768/1024/1280/1440/1920px, with no horizontal overflow or undersized measured row/Review
  targets. These fast geometry batches are separate from the real interaction manifest.
- Native earlier and version-mismatched scenes keep uncertainty explicit. Selected nominal Home,
  catalog, Goal, after-decision and phone scans have axe violations0 and console/API failures0.
  Representative phone LCP696ms, CLS0.0971 and INP40ms pass the local budget. These are local UI
  measurements, not a fresh-model or production reliability claim.
- A final GET-only view reuses the existing frozen native host and actual saved Alpen records.
  The mainnet roadmap's four uncertain checks remain unconfirmed; no personal request or commitment
  is invented. Its check opens the exact authorized source; optional drafting focuses the selected
  check, copies its exact message and returns to the same search. Model calls and company commands
  are blocked at the proxy before forwarding. The original source and dated assessment are retained.
- Real labels exposed a catalog defect: Proposed + progress status exceeded the150px column
  (166px content). Stacking those facts yields contentWidth=clientWidth at375/768/1280px and65px
  desktop clearance before the meter. Proposed standing is also explicit in expanded Goal. This
  data-specific correction is captured in [real layouts](artifacts/goal-orientation-20261103/real-layouts.json).
  All-unknown saved checks also exposed the misleading empty-track impression; the new unconfirmed
  presentation has a focused positive regression.
- The owned read proxy initially logged a client-cancelled upstream read as502 after navigation.
  [Original trace](artifacts/goal-orientation-20261103/live-read-http-first.jsonl) is preserved;
  the observer now records a disconnected client as cancellation without inventing an HTTP response.
  This is a proof-adapter correction, not a native backend repair. Final actual reads are recorded
  separately. The existing first catalog reads took6–7s; subsequent selected saved reads are faster.

Final evidence: [partial interaction manifest](artifacts/goal-orientation-20261103/interaction-manifest.md),
[independent review](artifacts/goal-orientation-20261103/review-notes.md),
[final actual-data accessibility gate](artifacts/goal-orientation-20261103/real-goal-final.metrics.json),
[active-Goal geometry](artifacts/goal-orientation-20261103/real-final-geometry.json) and
[resource/authority preservation](artifacts/goal-orientation-20261103/resources.json).
A final moderate duplicate-landmark finding led to explicit contribution/mode labels; the final scan
has zero violations. The original metric is retained. The geometry probe is scoped to the active
inspector so a retained hidden catalog cannot supply another Goal's count. The label-only final
[five orientation checks](artifacts/goal-orientation-20261103/accessibility-label-final.log) and build pass.

## Lifecycle, preservation and limits

Added GoalVisuals (check state/count and chevrons), one owning orientation stylesheet and five
orientation regressions. Modified HomeGoalCard, GoalHome, GoalBrief, compact intervention display
and the same-Goal post-commit return. Retired the outer completion disclosure, obligation-first
normal Goal order, default catalog prose and indistinguishable Home navigation/review rows.
No duplicate data model, compatibility flag or second active Goal architecture was added.

Backend, schema, migration, native contracts, credentials, provider policy, data, worker/human pauses
and budgets are unchanged. Existing Ask, Work, private writing, original sources, version conflicts,
publication/authorization and saved replay remain. Before-images, failed proof and historical
receipts are retained. Owned audit/read hosts and reproducible bundles retire after receipt capture;
ordinary5187 remains for review. Frozen5176/5190, prior saved-read5189 and earlier review tabs stay.
The final resource receipt records exact ownership, retirement and usage/allowance hashes.

Current/journey, this report, the product purpose map, DESIGN and one reusable lesson/decision record
change. TODO has no meaningful change: no new postponement was agreed. No commit or deployment.
Full thread/element exhaustion, the complete eleven-scenario audit battery, physical phone/keyboard,
founder comprehension, fresh model semantics and production operation are not established here.
Initial native read latency remains an existing limit; this visual change does not claim to fix it.
