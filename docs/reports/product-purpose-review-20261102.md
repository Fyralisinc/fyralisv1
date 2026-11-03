# Product purpose review — 2026-11-02

The product must help an overloaded founder stay oriented, understand what matters, contribute
judgment and move Goals forward without reconstructing fragmented context. Respect means accurate
scope, useful defaults, preserved writing, honest uncertainty and explicit consequences. It does
not require invented urgency or intimate language.

Persona: founder/executive, comfortable with ordinary business software, interrupted frequently,
carrying several unresolved decisions; desktop for sustained work and phone between meetings.
The first-time-user lens asks whether the object, reason, action and consequence are understandable
without knowledge of Fyralis's implementation.

The [complete purpose map](product-purpose-map-20261102.md) inventories44 production components,
9 rendering helpers, the production entry and separate Preview responsibility:55 mapped units,
zero missing mappings. Static nested controls and composition references are retained in the
[machine inventory](artifacts/product-purpose-20261102/component-inventory.json). Inventory coverage
is complete; it does not establish that every reachable state has fresh interaction proof.

## The most consequential changes

1. Keep unfinished Work requests through navigation and Ask, with one foreground and the correct return.
2. Separate original Goal evidence from assessment evidence and make every known reference reachable.
3. Keep one typed parent-Goal link and describe the recorded Required for relationship accurately.
4. Give Goal reading a useful detail or follow-up action; keep private writing and role restrictions.
5. Name Ask answers, work agreements and update evidence according to what they actually represent.

All previous work is preserved. Home still owns All needs and Decisions. Company goals remains the
catalog; company updates remains chronology. Global Ask and local Goal conversation have distinct
scope, reading context and writing custody. Work requests remains separately available because
provider scope/delivery/acceptance can be authorized while Work execution is unavailable. Explicit
Work selection, sources, currentness, consent, receipts, advanced controls and recovery remain.

## Findings and smallest implemented changes

Each finding is specific to the locked persona. Before and after screenshots/AX states are in
[the interaction manifest](artifacts/product-purpose-20261102/manifest.json); all entries include
console inspection. Evidence paths below use that artifact directory.

| ID / severity / layer | Surface and reproduction | Observed → expected; owning paths and implemented patch | Evidence |
| --- | --- | --- | --- |
| H1 High / Interaction | `?scene=work&view=requests`,1280px; open New request, type outcome, go Home, return; then Ask and wait for a result | Navigation discarded the private form. Requests could remain visible beside Ask, and Back said Company goals. Retain the actor-keyed visited pane using existing Work composition, hide it behind the active foreground, and name return Work requests. `App.tsx` requestsVisited/composition/Ask return. No new persistence protocol. | `11-request-draft-before`, `12-request-draft-lost`; `request-composition-before.log`; after `20-request-private-return`, `21-request-ask-foreground`, `23-request-ask-return`, `24-phone-request-form`; two new regression assertions. |
| M1 Medium / Architecture | Goal record,1280px; inspect Original sources; use a brief with4 references and distinct assessment citations | Assessment citations appeared under Original sources; references beyond the brief's first3 could be unreachable. Render original Goal IDs separately; deduplicate every known assessment producer: brief, answer citations, conditions and interventions. Keep claim-local links and complete catalog. `App.tsx`, `GoalBrief.tsx`, `goal-brief.css`. | `01-goal-evidence-inventory`; isolated baseline original group expected1/got2 in `baseline-counterexamples.log`; after `13-goal-source-roles`, `15-fourth-assessment-source-loaded`, `16-phone-source-exact`, `17-phone-goal-catalog-return`; regression opens all7 assessment IDs through actual client/drawer. |
| M2 Medium / Architecture | Atlas Goal,1280px; compare header parent button, Related goals and bottom metadata; activate parent link | Two navigation controls served the same parent. Metadata said Contributes to although its predicate was specifically required_for. Adjacent text also produced a run-on accessible name. Remove the header duplicate; keep typed Related goals, accurate Required for metadata and explicit text spacing. `App.tsx`, `GoalConnections.tsx`. | `01-goal-evidence-inventory`; isolated baseline duplicate expected0/got1; after `13-goal-source-roles`, `28-single-parent-navigation`; native parent opens growth; regression checks exact accessible name and selected Goal. |
| M3 Medium / Interaction | Goal with brief-only assessment,1280/375px; open Explain more; also read-only role | Opener promised extra explanation but showed empty More context/date and writing controls. Show Read assessment detail only for real extra content; otherwise Ask a follow-up focuses writing. Hide a useless empty action when Ask is unavailable; retain Read conversation for private history/writing. `GoalConversation.tsx`. The labelled suggestion row also gets its supported group role. | `04-goal-reading-purpose`; `empty-purpose-before.log`; after `18-phone-follow-up-resume`, `19-viewer-purpose`, `32-prompt-group-final`; regressions cover real detail/opener focus, brief-only writing, close/reopen, role loss/restoration, no automatic send. |
| M4 Medium / Feedback | Goal-scoped Ask with summary,1280px; expand detail | Full saved assessment incorrectly described a general Ask answer. Rename to Read full answer. Preserve answer, citations and scope. `CitedAnswer.tsx`; all active summary consumers are Ask answers. | Source/consumer inventory; existing Ask summary checks; after `25-ask-full-answer`, `26-ask-source`, `27-ask-goal-return`; expanded answer axe sample clean. |
| L1 Low / Architecture | Requests/Work,1280/768/375px; compare navigation with Home decision requests, inspect terms/delivery | Requests was ambiguous beside personal requests; Company operations/Company workspace repeated chrome without helping the task. Name the distinct lifecycle Work requests, explain delivery/acceptance, remove redundant kickers. Route remains `view=requests`. `App.tsx`, `CapabilityRequests.tsx`, `WorkHub.tsx`. | `02-work-inventory`, `03-request-purpose`, `07-agreement-detail`, `08-agreement-terms`; after `20-request-private-return`, `24-phone-request-form`, `30-work-purpose-preserved`; regression with requests enabled and Work disabled. |
| L2 Low / Feedback | Open an event-kind evidence record from Goal at375px | Unknown evidence kind defaulted to Document. Preserve known Document/Message/Ticket labels; call other kinds Source. Exact original bytes and source metadata stay available. `SourceReading.tsx`. | Focused source-kind regression; after `15-fourth-assessment-source-loaded`, `16-phone-source-exact`. |
| L3 Low / Feedback | Company updates; expand Why this matters to1 Goal | State version vocabulary required internal knowledge. Say completion checks cite this version of the update, retaining the explicit warning that the link does not establish progress. `GoalImpactLinks.tsx`. | Source regression retains exact linked Goal/version assertions; native `29-updates-chronology`, `31-update-goal-meaning`. |

## Requirement → paths → executed proof → remaining gaps

| Requirement | Affected producers/consumers | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| Every UI unit serves a stated purpose | Production entry, all named JSX units/helpers, ProductApp composed surfaces, nested controls | AST inventory + explicit55-purpose registry + executable missing/extra/reference gate; source review and native walkthrough; complete map | Anonymous repeated controls belong to their owners; this is not per-control live semantic certification. |
| Private requests survive ordinary context switching | Main navigation, CapabilityRequests mount, actor gate, global Ask foreground/return | Two failures before patch; positive native Home→return and Ask→return;10 focused ProductPurpose tests; existing Work custody assertion retained | No browser-reload or cross-provider request-form recovery claim; no new draft system. |
| Evidence roles and navigation are honest and complete | Goal original IDs, brief refs, answer citations, condition/intervention refs, complete catalog, source drawer | Baseline failure replay; distinct original/assessment groups; all7 producer-path IDs opened via real client; native fourth reference/raw source/return focus | Authorized reads are fictional. New backend producer kinds would need an explicit contract update. |
| One relationship action preserves meaning | required_for predicate, Related goals callback, metadata, accessible name | Baseline failure; exact accessible name/correct parent regression; native growth navigation | No inferred relationship, ranking or completion propagation. |
| Reading and writing open intentionally under role gates | GoalConversation explanation/history/draft/quote/context, source return, CitedAnswer summaries | Positive extra-content and brief-only tests; disabled-role preservation;375px private writing/focus; full Ask/source/Goal return | No human comprehension or assistive-technology study; no live-model quality claim. |
| Full existing frontend contracts survive | Shared App composition, source formatter, Goal reading, Ask summaries, Work label | `frontend-qualified.log`:44 files,330 tests passed; `build-delivery.log`:normal TypeScript/Vite production build passed; final prompt-group patch passes29 affected checks in `prompt-group-qualified.log`; scoped formatting | Build retains existing >500kB chunk advisory; local performance below is synthetic, not production. |

The original temporary setup failures are preserved. The initial relationship matcher looked like
fixture incompleteness; rendered text inspection found the missing JSX space. Source-body assertions
must distinguish readable paragraphs from hidden raw originals. Reopened writing controls must be
requeried because they are new DOM nodes. None of those test corrections weakened the successful
source, focus, exact writing or navigation assertions.

## Native verification and hard-gate samples

Fresh browser proof uses actual final App/client components with fictional data on separately built
localhost5188. The ordinary5187 before-images are preserved. The audit host intercepts API requests
in memory and exposes no real backend; axe/performance code enters only its separate build. No paid
calls, company reads/writes, real commitments or resumed paused work occurred.

- Goal source catalog→fourth source→exact original→close returns focus to the fourth opener.
- Brief-only follow-up focuses writing; exact synthetic thought survives close/reopen, with zero Ask calls.
- Read-only Goal retains checks/evidence without a useless empty conversation opener.
- Request outcome survives Home→return and Ask→return. Unsupported synthetic question gave an
  actionable hint; explicitly correcting to the authored question produced the cited answer. Two
  deliberate Ask submissions, no automatic resubmission. The component gate separately proves exactly
  one successful Ask followed by return without a second request.
- Scoped Ask→Read full answer→original source→same Goal; the single typed parent action opens growth.
- Work still requires exact selection and groups waiting input/files; updates remains loaded chronology
  with version-specific impact wording. All mutations in these fixtures are fictional.

| Final sample | Width | axe violations | Console warn/error | LCP | CLS | Observed INP |
| --- | --- | --- | --- | --- | --- | --- |
| Goal with open follow-up/source catalog |375 |0 |0/0 |684ms |0 |32ms |
| Request-origin Ask answer |768 |0 |0/0 |512ms |0.0089 |32ms |
| Retained request form |375 |0 |0/0 |512ms |0.0089 |32ms |
| Goal-scoped expanded Ask |1280 |0 |0/0 |696ms |0.0011 |48ms |

[Metrics JSONs](artifacts/product-purpose-20261102/) preserve all requests/statuses, axe incomplete
items, resources and event counts. Sampled phone document width equals375px; visible layouts were
inspected. Maximum observed interaction is a small-sample metric, not a field performance guarantee.
HTTP/API records contain no unexpected403/404/5xx. Earlier complete bounded UI qualification and
six-width stress remain linked in [the prior report](premium-founder-ui-verification-20261102.md);
unchanged mechanics were reused instead of repeating unrelated backend/live workflows.

**Full UX Audit verdict: Incomplete.** This pass completes the requested source/component-purpose
map and fixes/verifies the evidenced interactions. It is not a new exhaustive11-scenario, every-
element, all-role/pane/volume audit. Its affected hard-gate samples are green; that does not upgrade
it to a whole-product Pass or certify founder comprehension, real answering latency or production
operation.

The fresh review found a labelled generic prompt div in axe's incomplete results. A failing role
assertion and `role="group"` correction now clear that issue in the final phone scan. Before/after
metrics are both preserved. Remaining incomplete entries concern decorative arrow/circle glyphs and
backgrounds obscured during the scan. [Manual computed-color/contrast review](artifacts/product-purpose-20261102/manual-contrast-review.json)
records text ratios4.68–11.30:1, send glyph8.41:1, decorative link arrow9.33:1 and redundant check
circles3.38:1. The text status accompanies each circle. This is a bounded review, not exhaustive
accessibility certification. The final phone scan is `phone-goal-group-final-metrics.json`.

Fresh critique: **Drafted8 / Kept8 / Generic0 / Duplicate0**. The [review record](artifacts/product-purpose-20261102/findings-critique.md)
logs the concrete corrections. Inventory now fails for missing/extra mappings or unreferenced
components; the final55-unit gate passes. No additional reviewed runtime defect remained.

## Lifecycle and preservation

Added: explicit purpose map/registry and executable inventory gate;10 focused regressions; scoped
before/after interaction, counterexample and metric evidence. Modified:17 baseline source/style/existing-test files,
primarily owning UI components, their label assertions and one heading style; also frontend README and
current/journey/material decision/lesson records. Superseded/removed: duplicate parent header button,
incorrect source grouping, empty reading chrome, misleading labels and accidental Requests unmount/
double foreground. No complete component, source, request, receipt, history, validation or role gate
was deleted. There is no temporary compatibility route or feature flag.

Preserved:114-file pre-change baseline at `/tmp/fyralis-product-purpose-20261102-baseline`, existing
dirty source, all prior reports/proof, independent request identities, private Goal/Ask/Work writing,
new request fields during in-app navigation, original evidence bytes, consent/currentness guards,
backend/API/schema/migrations/dependencies, runtime policies, budgets and human pauses. Frozen5176/
5190 remain untouched. General quick-action CSS remains because Goal options still consumes it.

Owned temporary baseline-replay source and separate audit build/host are retired after preserving
counterexample/hash/interaction receipts. Ordinary synthetic5187 is refreshed from final source and
left as the review handoff; existing user tabs are not reloaded or closed. No deployment or commit.
No explicitly agreed deferral was added, so todo.md needs no change. No database was created/copied.

[Preservation receipt](artifacts/product-purpose-20261102/preservation.json): all114 before-image hashes
match;96 baseline files are unchanged and18 are deliberately edited (the17 source/style/existing-test files
plus README). The new ProductPurpose regression file is additive. [Retirement/handoff receipt](artifacts/product-purpose-20261102/retirement.json)
records exact owned resources and final processes. Existing user tabs were preserved. Ordinary
Home/Decisions→Goal record→Home is freshly exercised in captures33–36. Captures35/36 have a browser
compositor paint failure; capture33 is the inspected valid image of the same ordinary Home state.
