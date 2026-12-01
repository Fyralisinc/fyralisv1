# Expanded Goal end-to-end refinement — 2026-11-03

Persona: an overloaded founder moving between laptop and phone, who needs the position, exact
contribution and trustworthy evidence without learning the app. The changed UI is verified through
core native journeys. Full UX Audit **fails its saved-catalog performance gate**: the first company
cards read took8.178s, with8.408s LCP. This existing read delay is separate from the UI corrections;
the full scenario/pane/role/hardware matrix is also incomplete. No production or live-model claim.

## Ranked findings and smallest patches

1. **F1 — Reading competes with doing.** A nonpersonal blocked check repeated Review blocker beside
   Blocked/chevron, while an ordinary unassigned check looked like a personal task card. This edges
   out cosmetic work because it makes the founder sort false action cues. Remove only the decorative
   caption/CSS, preserve the native summary/follow-up, and flatten nonblocked unassigned rows.
2. **F4 — The same Goal changes names during loading.** In saved Alpen data the heading used its short
   admitted title while the Ask dock temporarily showed a longer raw outcome. Reuse the same
   version-matched overview and failed-read qualification for presentation titles. IDs, request
   bodies and draft stores do not change. This ranks above finishing details because it affects the
   founder’s first understanding of what they are asking about.
3. **F2 — Duplicate evidence and a missing reading path.** Acme rendered Source and Intervention
   source1 for the same ID; the latter was a browser-default button, and other condition sources
   were not listed. Enumerate unique condition IDs, omit only exact IDs already rendered in that
   context from intervention links, and use the existing source-link style. Keep unique request
   sources after saved replies. Trust and availability make this more consequential than framing.
4. **F3 — Related goals form another inset layer.** Replace the850px tinted card inside a1076px page
   with an aligned flat navigation list. Keep every native relation, label, rationale and handler;
   use the existing arrow as part of that row treatment. The framing issue is verified rendered;
   a missing arrow is not claimed as an independently reproduced navigation failure.
5. **F5 — Pin feedback outlives its context.** Pin → Unpin → decision leaves Pin removed above the
   Goal heading. Put visible success inside Goal options, keep a concise clipped role=status
   announcement for delayed completion after closing, and retain visible errors. Lower priority
   because the work still succeeds, but the stale message distracts from a later decision.

**F6, low priority, staged contract edge:** the existing missing-goal scene retained assessed_at
after clearing assessment_id. Show an assessment date only when an assessment exists. Preserve the
underlying timestamp and source dates. Reproduced in the staged fixture, not real-company data.

Product Design rules: one-primary-action, navigation-vs-action, structure-before-containers,
preserve-mental-model, preserve-user-input and keyboard-complete-flow. Impeccable distill/quieter
guidance governs the visual refinement. Independent critique kept6 findings, dropped0 as generic
and0 as duplicates; it pruned the arrow as a standalone defect and required version/failed-read
guards, preserved writing, delayed pin announcements and explicit staged-only evidence for F6.

## Requirement → affected paths → proof

- GoalBrief consumes the existing condition/intervention DTOs; it retains issued request keys,
  grouping, blocked order, native review/confirmation handlers, assessment qualification and drafts.
  Read-only summaries retain focus and private follow-ups. GoalInterventionDetails receives only
  already-rendered context IDs; exact-ID filtering changes presentation, not underlying records.
- Source issuance, decoding and authorized opening are unchanged. Distinct condition and request
  sources remain actionable through the original callback, including the saved-reply branch.
  Original source provenance stays independent of assessment dates.
- GoalConnections keeps active readable relationship filtering and its navigation handler. App
  reuses the same overview/error/version boundaries for visible titles; failed or mismatched reads
  cannot borrow a title to appear current. Pin mutation, retry, query-cache updates and errors stay
  native. No schemas, migrations, API/server, dependency, configuration, authority, budget, data,
  worker, provider or human-pause changes; no publication/staging path or compatibility layer added.
- Added6 focused tests across GoalPageClarity/GoalLoadingTitle. Existing decorative-caption
  locators now click the same actual check; all behavior assertions remain. Existing pin coverage
  gains closed-options/announcement assertions.73 distinct affected checks pass across scoped runs:
  [component/source correction](artifacts/expanded-goal-review-20261103/continuity-and-correction.log),
  [title/navigation](artifacts/expanded-goal-review-20261103/title-after.log),
  [typed title fixture](artifacts/expanded-goal-review-20261103/title-final.log),
  [pin/retry](artifacts/expanded-goal-review-20261103/pin-feedback.log),
  [assessment/source](artifacts/expanded-goal-review-20261103/assessment-date-and-sources.log), plus
  five unchanged passing files in the initial scoped run. Repeated checks are not counted twice.
  [TypeScript/Vite](artifacts/expanded-goal-review-20261103/build-final.log) and format/diff checks pass;
  the existing chunk-size advisory remains.

## Native interaction and visual verification

Eight core journey groups exercised: Home arrival; personal/read-only/met checks; review and private
writing; source/Ask/back; options and reversible pin/edit entry; corrected explicit decision; related
Goal/browser-back navigation; current/earlier/unassessed/no-request/saved-choice states and responsive
reading. This is8/8 core groups, not exhaustion of every advanced route/authority/outcome control.

- Home opens the exact Acme request. An edited mixed-script message survives review → original
  source → source-context Ask → Back, then Home → reopen Goal → reopen request. Nothing is sent to
  another person. The exact request key remains. Synthetic Ask and choice commands use fictional
  data and no model/provider. Pin is undone; edit entry is closed without changing the goal.
- A tentative Atlas choice is cancelled, corrected and explicitly confirmed. The native receipt
  appears, the decision leaves the active list, the independent staffing request remains, and
  earlier-check qualification replaces current input cues. No route choice claims launch approval.
- A delayed800ms pin response completes after Goal options closes: the visible success stays
  inside its disclosure and a1px clipped status announces the result. Native DOM/role verified;
  physical screen-reader speech is not qualified. Pin is restored to its original state.
- Final375px phone and768px tablet retain44px review targets without horizontal overflow; desktop
  Goal/related content both align at1076px. Read-only rows are flat, personal actions remain
  prominent, and hover help/private Ask behavior is preserved. Current, long saved, earlier, met
  and unassessed views are examined. No new visual finding remains in these bounded slices.
- Selected synthetic flow/decision/phone and saved-data axe scans have0 violations,0 console
  errors/warnings and0 network4xx/5xx. Synthetic nominal LCP516ms, CLS0.000735 and INP48ms are local
  observations. Saved-data CLS0.00716/INP40ms are clean, but LCP8.408s fails the4s skill budget.
  First company cards GET8.178s; focus reads roughly1.1–1.3s. No backend/frozen runtime is changed.
- Current UI reads a real saved Alpen goal and its authorized original source through a GET-only
  proxy. During the rich read, the heading and dock both show the same short title with Loading
  related work still visible ([proof](artifacts/expanded-goal-review-20261103/saved-title-final.json)).
  No actual-company POST, new answer generation, data copy or pause continuation occurs.

Evidence: [before lower page](artifacts/expanded-goal-review-20261103/before-lower.png),
[after lower page](artifacts/expanded-goal-review-20261103/after-lower.png),
[sources](artifacts/expanded-goal-review-20261103/after-sources.png),
[draft return](artifacts/expanded-goal-review-20261103/draft-return.png),
[phone](artifacts/expanded-goal-review-20261103/phone-final.png),
[tablet](artifacts/expanded-goal-review-20261103/tablet-final.png),
[delayed pin](artifacts/expanded-goal-review-20261103/pin-closed-options.json).
Metrics JSON retains interaction timestamps, native request traces and accessibility results.

## Preservation, corrections and cleanup

Before files and a scoped patch preserve the dirty checkout. Initial test authoring assumed the
first condition was personal, used an ambiguous global label, and used invalid role/section test
options. Corrected to the actual personal condition, scoped summary and typed API; original
assertions and timeouts are intact. Compact failed logs remain. Removed now: decorative read-only
caption and dead styles, duplicate same-context links, inset related framing, stale global visible
pin success and orphaned assessment-date presentation. No cleanup compatibility path remains.

Normal5187 is refreshed in a new deliverable tab; existing user tabs and private writing are not
reloaded. Owned5188/5191 hosts, generated bundles and disposable tabs are retired, retaining source
harnesses and compact receipts. Frozen5176/5190/5189 services remain untouched. DESIGN/current/
journey/decision records change; a reusable loading-title lesson is added. No new agreed deferral
or TODO change. Existing first-read latency and production/hardware/model qualification remain open.
