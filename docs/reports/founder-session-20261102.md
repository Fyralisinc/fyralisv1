# Founder session and Home redesign — 2026-11-02

**Implementation/local verification complete for the changed Home and writing guards. Full UX Audit
verdict: Incomplete.** Founder comprehension of the redesigned Home has not been retested, and the
fresh generation through the current UI and production operation remain unqualified. Current-UI saved-answer/source reading is now verified through the native boundary. These are distinct from the
completed source/component and local interaction proof below.

## Actual founder feedback sets the priority

The founder rejected the previous Home: it was confusing and overwhelming enough to want to close
the app. They then stated: “make it easy for me to do my job because i am always overloaded is the
topmost priority.” This is actual comprehension feedback. The earlier component inventory and green
mechanical checks did not prove the screen was helpful to a founder.

The redesign replaces the default Goal dashboard with three compact request entries. Each has one
direct review and a quiet Goal link; Show more retains the full list. Every independent same-worded
request and personal intervention remains identifiable; Decisions stays a filter within Home. Goal
status, progress, reasons and relationships no longer compete in the default view. The opened review
has the reason, original evidence and explicit response; Goal context retains progress/relationships.
Unconnected Home offers Ask/Goal discovery and keeps saved company context closed until requested.
No new urgency, ranking, implied ownership, task or backend concept is invented.

## Findings and corrections

| Finding / severity | Requirement, affected paths and smallest change | Before → executed successful proof | Remaining boundary |
| --- | --- | --- | --- |
| H1 High: Home overwhelms the intended founder | `PersonalGoalHome`, `HomeGoalCard`, `personal-goals.css`; request-led single-column composition,3 initial entries, direct review, explicit Show more; remove default status/progress/relationship controls and overview counts; retire43 obsolete CSS rules/selectors after consumer check | Human feedback; failing `home-calm-before-real.log`; `HomeCalm`, Home queue/relationship/filter/coverage regressions; native12/14/19/20 show readable rows, direct source/review/return, successful confirmation and honest earlier assessment | Local design/interaction proof; the founder has not yet reassessed this version. Context that is genuinely absent still needs evidence. |
| H2 High: Work-request writing silently disappears on refresh | `CapabilityRequests`, App sign-out composition, `capability-requests.css`; form dirty tracking, native leave protection and sign-out return; explicit discard for provider/request changes; same-target navigation is inert; pending submission fields are disabled; successful baseline is captured before await | Native03→04 loses text; failing `request-unload-before.log`; native21–25 preserve exact mixed-script fields through wrong turn/reload/sign-out, then acknowledge a successful request through operationApi. Four further critique regressions expose/fix pending edits, detached forms, disabled-fieldset baselines and stale navigation alerts; final13 ProductPurpose cases pass | App-lifetime form protection, not browser-storage recovery. Confirmed discard/sign-out/reload may discard writing. No broad claim for external permission/status changes or all provider behavior. |
| M1 Medium: Live answering remains slow and needs broader quality qualification | Existing frozen5176 runtime only; one read-only company question, no source/policy change | Native receipt completed in62,810ms:2 physical `gpt-6-luna` calls and1 embedding call. Three dated/caveated segments,188 prose words,33 unique citations; no report/action interpretation. Existing allowances unchanged | Frozen UI was observed at Home after dispatch/saved-route attempt; cause is unproven. Current App then recovered the same completed native receipt and opened4 authorized originals through an isolated GET-only host, without regeneration. Selected private-operation, commitment-only deployment and alerting clauses are corroborated. Fresh sending through the current build, all33 citations/numeric claims, general reliability and latency improvement remain unqualified. |
| M2 Medium (draft H3): Long user message dominates the answer | `App.tsx`, `ask-reading.css`; messages over120 characters or containing newlines get a compact Ask Fyralis heading, with the exact original under Your message; short headings stay unchanged | Actual real250-character question/screenshot30 creates249.6px headline. `ask-heading-before.log` fails;25 affected cases pass. Native36–38 reads the same real answer with41.6px heading, exact original preserved,375px width/no overflow | Presentation change only; no model summary, truncation or interpretation change. |

Product Design rules: preserve-user-input, cover-reachable-states, error-states-recovery,
keyboard-complete-flow, name-object-scope-consequence and smallest-intervention. Impeccable restraint
serves the Operate/Read modes; the actual founder reaction overrides a merely polished dashboard.

## Requirement → paths → proof

- **A calmer starting place:** Home begins with3 records; Show more exposes all5 fixture Goals and
  every independent issued request. Request titles open the exact review. Meaningful former assertions
  survive at their proper boundary: `HomeRelationships` checks direct Goal opening then typed active,
  readable Goal connections; `HomeDecisions` checks the reason in the actual review and preserved
  expanded independent requests across filters. Pure `homeAgenda` still returns5; the display bound
  does not shrink the data. `homeAttention` and its ordering/admission rules are unchanged.
- **Context without reconstruction:** native11–12 covers request→source→review→Escape→same opener.
  Native15–20 types an explicit unknown date, closes/reopens with exact writing, deliberately fails
  the first save, retries and succeeds. Home acknowledges the answer and removes the answered
  confirmation from active requests; View answer shows “Earlier assessment,” “Your reply is saved”
  and an unconfirmed check. It does not manufacture Goal completion.
- **Safe interruption and correction:** native21–25 covers request switch→Keep editing/focus,
  attempted reload→exact text retained, sign-out→Return to Work requests, then one explicit native
  request creation with exact apostrophe/accent/CJK/Arabic terms. The browser does not expose a native
  beforeunload handle; protection is evidenced by retained fields, contrasting the actual before-loss,
  plus cancellable-event regressions. Explicit discard is independently tested.
- **Successful commit and release:** held-success tests fence a newer edit, preserve exact submitted
  terms, acknowledge creation and clear leave protection. An existing attributed-note form can save,
  be edited/reverted and become clean again. Reverting all changes cancels an obsolete switch prompt
  without executing its proposed navigation. No stale empty FormData baseline remains.
- **Preserved frontend contracts:** `frontend-delivery.log`:45 files /335 tests passed.
  `build-delivery-final.log`:normal TypeScript/Vite build passed. The existing >500kB chunk advisory remains.
  Focused failures, setup errors and successful corrections are retained rather than overwritten.

## Finite scenario coverage

| Scenario family | Fresh evidence / reused proof | Limit |
| --- | --- | --- |
|1 First contact | Actual founder rejects prior screen; redesigned Home12/14, empty26/27, direct review11 | This is not a blind participant pass for the new screen. |
|2 Interrupted workflow | Ask05/06; requests03/04→21–24; private confirmation16; regression sign-out/correction | Explicitly authorized discard can clear app-lifetime text; no persistent private browser text. |
|3 Wrong turn | Request switch correction/explicit discard; source/review close and Home filter return | Existing unrelated specialized paths reuse the prior qualification. |
|4 Returning user | Opened requests/Show more/filter and saved confirmation19; currentness20 | No measured longitudinal founder efficiency. |
|5 Keyboard | Command-K/Escape05/06; review/source/Escape exact opener12; Keep editing focus21/22; regression focus after Show more | VoiceOver/forced-colors emulation is unavailable in this browser API. |
|6 Heavy data | Reuse prior0/1/100/1000 Goal/search/pagination proof; fresh empty26/27 and3→5 bounded Home tests | Not a new production-scale latency benchmark. |
|7 Consequence/consent | Unknown answer explicitly saved after retry; sign-out guard; native request creation; existing decision confirmation/receipt tests retained | No real business decision, external send, contract or execution performed. |
|8 Restricted role | Existing viewer/unavailable-operation/source admission proof; all final frontend gates | No new role/admission policy. |
|9 Lifecycle position | Fresh populated Home, empty/unconnected Ask/discovery and explicit context loading; partial/failure tests | Invite/org provisioning has no UI in this scope. |
|10 Round-trip integrity | Source/review/Home; saved confirmation→Home→same Goal; request→Home/Ask return regression; actual client saves | Finite exercised workflows, not every possible transition. |
|11 Data seasoning | Reuse prior1/7/30-day source/chronology proof; new Home removes default progress/status/time clutter | No backend freshness recomputation or production scheduler qualification. |

Real-flavour cases preserve O’Connor, accents, CJK and Arabic through fields and acknowledged terms.
Previous long/overlength, large-record and upload/date gates remain valid for unchanged contracts.
English-only product has no new RTL translation/print feature. Reduced-motion source protections are
unchanged; no unsupported browser emulation is claimed.

## Native gates and evidence

[Interaction manifest](artifacts/founder-session-20261102/manifest.json) carries timestamps, URLs,
screenshots/AX and console reads. [Metrics](artifacts/founder-session-20261102/) preserve every sampled
request/status, axe incomplete item, resource and observed performance value. Selected normal Home,
phone Decisions, request-success and empty-Home samples have zero axe violations, console warnings/
errors and unexpected authenticated403/404/5xx. Phone width375 equals document scroll width; request
and empty context tablet width768 is checked. The one intentional report503 is declared in
`controlled-fault-plan.md` before injection and followed by successful explicit retry.

Representative desktop Home: LCP676ms / CLS0.000696 / observed INP40ms. Phone Home:788ms /0.000696 /
24ms. Request-success tablet:572ms /0.006255 /48ms. These are small local synthetic samples, not field
or real answering latency. Decorative arrows remain manual contrast cases; zero axe violations is
not exhaustive accessibility certification. Capture13 was still desktop despite a viewport request;
its name is not phone proof. Capture14 confirms actual375px before judgment. A stale Done click after
save found that the app had already returned to Home; capture19 records the actual successful state.

Fresh critique: **Drafted4 / Kept4 / Generic0 / Duplicate0.** The read-only review exposed the two
pending-edit/navigation defects, then the disabled-form baseline and stale-alert cleanup. Each gets
failing and passing executable proof. It preserves the distinction between actual founder feedback,
local UI mechanics, selected native saved-answer/source reads, and unqualified fresh current-UI generation. See `findings-critique.md`.

## Lifecycle and preservation

The updated [purpose map](product-purpose-map-20261102.md) covers44 components,10 rendering helpers
and2 entry responsibilities:56 mappings, zero missing/extra/unreferenced. The extra helper renders
an exact intervention row; it adds no destination. Historical55-unit receipts remain intact; the
current inventory/gate is under this report's artifact directory.

Added: one focused Home suite and3 request-guard cases; scoped proof/receipts and the current map.
Modified: owning Home/request/App presentation, their dependent assertions/styles and meaningful
current/journey/decision/lesson/README records. Ask reading also collapses a long original message without changing it. Retired: default dashboard chrome/duplicated Home
Goal-context disclosures, their unused props/computation and43 CSS rules/selectors. Preserved: all
113 frontend before-images, prior dirty work/reports, request identities, saved order, sources,
Goal checks/relationships, writing/consent/currentness/authority and existing ledgers/pauses. No
schema/migration/dependency, backend runtime/policy, allowance increase or Learning continuation.
No company report/action was issued; normal native Ask/read bookkeeping and its existing provider usage remain in place.

Owned audit host/build/tabs are retired after preserving receipts; ordinary5187 is refreshed from
final source and a new review tab is retained. Existing user tabs are never reloaded/closed. Frozen
5176/5190 processes/config remain. No database copy, deployment or commit. No user-agreed deferral
was added, so todo.md is unchanged. [Preservation](artifacts/founder-session-20261102/preservation.json), [live allowance preservation](artifacts/founder-session-20261102/live-preservation.json), [resource retirement](artifacts/founder-session-20261102/retirement.json) and [tab retirement](artifacts/founder-session-20261102/tab-retirement.json) record exact boundaries. Final ordinary Home is capture39; [the retained preview](http://127.0.0.1:5187/) uses fictional data and makes no model calls.


## Final real-answer read boundary

The frozen legacy UI observation is not treated as a proven current defect. The final current App
uses a separately compiled localhost5189 GET-only proxy to unchanged5176. Its private upstream
cookie jar strips incoming browser cookies/upstream Set-Cookie; existing browser sessions are
untouched. Mutation methods are blocked before forwarding. Native GET receipt/source authorization
still executes. `live-read-http.jsonl` records the actual reads; no new model/embedding usage occurs.
Current UI recovers the saved answer, reads4 originals and keeps the250-character original exactly
available under Your message. The first report and deployment-specific README corroborate private
operation versus unconfirmed public readiness; the alert ticket corroborates detection/routing gaps.
The architecture original supplies context. This is selected-claim review, not certification of all
33 sources, dates, numeric incident/performance claims or broad answer quality.

Final live-read screen: axe violations0, console warnings/errors0, LCP872ms /CLS0.03683 /observed
INP32ms. Actual phone375px equals document width; exact-message preservation and heading geometry
are in `live-heading-after.json`. The real generation remains62.81s; reading a completed answer
without regeneration is a different operation. No production deployment or paid retry was used.
