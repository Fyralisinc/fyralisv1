# 04 — State and interaction graph

Audit date: 2026-11-08. This model follows the current working-tree implementation, including changes newer than Git HEAD `48b73198f638170cd516170805cf8aa2ed9c3643`. HEAD alone does not identify these source bytes. No production source, database, policy, allowance or paused run was changed for this analysis.

The machine-readable artifact is [evidence/state-graph.json](evidence/state-graph.json). It contains 104 meaningful regional states and 131 representative transitions across 17 regions. Each node records view, role, data state, workflow context and source locations. Each edge records its event/API, authority, visible feedback and recovery. This is a hierarchical inventory with risk-weighted sequence coverage, not exhaustive coverage of the product's Cartesian state space. An inventoried edge is not a tested edge.

Coverage challenge expanded the first graph with explicit Decision, Approaches, Delegations and a separate operator-onboarding region. The added Decision paths map the primary synthetic-browser S04–S13 interactions; the graph conservatively leaves Approaches/Delegations acceptance transitions and external OAuth source-only. Primary browser evidence subsequently inspects approach/delegation review and cancel, not acceptance/grant issuance; see final08 for those tested subsets. [Coverage challenge](reviews/coverage-challenge.md) and [systemic review](reviews/systemic-root-review.md) qualify omissions, fixture limits and recommendations.

## The exposed product model

A founder reads an intended outcome, the latest authorized understanding of its position, what remains, what other work supports it, and what the founder can do next. The implementation preserves several independent native authorities:

| Native concept | What establishes it | What it does not establish |
| --- | --- | --- |
| Goal intent/version/lifecycle | Declared or extracted native Goal, immutable version and native lifecycle | Current progress, assignment, execution permission or achievement |
| Observed State | Authorized independently derived company understanding | Source authority or a declared Goal |
| Gap assessment/check | Released assessment for an exact Goal version, freshness and admitted sources | That every check is a task, an assigned obligation or a verified real-world outcome |
| Next proposal | Current completed recommendation, scope and proposal digest | Acceptance, spending authority, Work issuance or delivery |
| Next acceptance | Explicit native receipt: inquiry, child/reused Goal, owner choice or recommendation-only | External action completion; a recommendation-only Action remains advisory |
| Work | Native preparation and issued WorkFrame, exact origin, grants, journal, version, wait key and checks | Requester acceptance, parent Goal achievement or reusable method publication |
| Request | Native delivery terms, separate provider commitment, report and requester acceptance | A promise merely because a request was saved; proof merely because Work completed |
| Outcome expectation/observation/assessment | Frozen expectation after acceptance; attributed reports; separately released immediate/parent-effect assessment | A report alone settling or achieving the Goal |
| Workflow/method | Journal, exact review, explicit trial, qualified result and separate promotion | A draft method's authority to execute; a successful one-off automatically becoming reusable |
| Private writing/local prototype | In-memory per-identity draft Map; separately scoped browser-local prototype records | Any native request, Goal requirement, completion, issuance or authorization |

Sources: `web/src/model.ts:10-199,229-280,545-604,630-817`; `web/src/app/goalReplies.ts:61-106`; `src/fyralis/product/conversation.py:1-50`; `src/fyralis/app/workflow_authoring.py:394-447,450-590,1167-1274`. The current frontend plan explicitly keeps company truth and authority in native services: `docs/plans/fyralis-frontend-full-ux.md:16-21`.

## Regional structure

```mermaid
flowchart TD
    A[Session bootstrap] --> B{Issued valid identity?}
    B -->|401| C[Individual sign-in]
    B -->|service or release error| D[Retry unavailable session]
    B -->|yes| E[Authenticated workspace]
    E --> H[Home / company Goals]
    E --> W[Recorded Work]
    E --> R[Delivery Requests]
    E --> U[Company updates]
    H --> G[Exact Goal version + current or limited assessment]
    G --> N[Current Next proposal]
    N --> NC[Explicit adoption confirmation]
    NC --> O[Expectation / inquiry / child Goal / owner choice]
    G --> F[Attributed answer to an actual request]
    G --> Q[Scoped Ask]
    Q --> QA[Cited answer + actual native receipts]
    QA --> S[Currently authorized original source]
    QA --> WF[Selection / method review journal]
    N --> WP[Native Work preparation]
    WF --> WP
    R --> WP
    WP --> JW[Issued job / wait / result]
    JW --> WR[Separate delivery acceptance or effect assessment]
    E --> DR[Unsent writing recovery]
    E -->|session loss| C
```

The graph's arrows describe possible transitions; they do not grant any authority. The exact source, current-person role and configured operation may prevent an arrow from being available. A single session may read Goals while having no Ask, Work or Request capability.

## Roles and admission

There is no single `founder = administrator` rule. `session.operations` controls broad UI affordances. Native commands still repeat the actual authorization. `product_availability()` derives configured operations from the trusted host policy; outer host restrictions can further narrow them. See `src/fyralis/product/availability.py:10-89` and `src/fyralis/product/goals.py:2852-2878`.

- Readers have separate native Goal, original-source, saved-answer, Work and request visibility. A canonical Person and a display name confer no source or execution permission.
- Workflow `use` permits applicable saved-method selection and case correction. `author` permits method proposal/revision and trial review. `promote` is a separate publication right. `can_continue` may expire even while historical reads remain available. See `src/fyralis/app/workflow_authoring.py:89-122,182-253,415-444` and `web/src/app/WorkflowReview.tsx:677-714`.
- Request roles are independently projected as `request`, `plan`, `execute`, `accept`; action availability also depends on the current request state and relevant actor. See `web/src/app/CapabilityRequests.tsx:306-309,697-1090`.
- Session context, CSRF, full identity and the client epoch protect different boundaries. Context binds the actual cookie to the page; CSRF protects mutations; native scope determines access; the epoch prevents late responses being released after an identity change. They are not interchangeable.

The shared request client runtime-decodes the session. Other generic response bodies are TypeScript casts (`web/src/api/client.ts:208`); this inventory does not treat frontend type annotations as runtime proof that every native response is valid.

## Persistence and interruption model

| State | Owner and persistence | Restoration behavior / limitation |
| --- | --- | --- |
| Section, selected Goal/Work, Home filter, updates panel | URL query + Zustand (`web/src/state/ui.ts`) | `pushState`/`popstate` restore selected views; Ask-open and decision modal state are intentionally reset on browser history navigation. |
| Company browse/filter | GoalHome URL query and local state | Restored on popstate; server query follows its debounced search callback (`GoalHome.tsx:145-184`). |
| Native reads | TanStack Query plus current native reads | Product change token invalidates read keys; failed reads generally suppress cached actionable detail (`useProductData.ts:48-51,90-125`). Request detail is an exception documented by the companion adversarial review. |
| Original source, source selection, reading return | App local state and refs | Supported source→Ask→source detours preserve reading origin/scroll within the mounted workspace. Full reload does not preserve every modal/selection. |
| Supported private writing | GoalDraftProvider Map keyed by issued identity | Navigation/source detours preserve it. Same-person reauthentication preserves the provider. Explicit identity switch reviews discarding it. Full page/process loss destroys it; beforeunload warns when recognized unsaved writing exists. |
| Work teaching narration/tool arguments | WorkHub local useState | Hidden Work stays mounted after first visit; a session gate or reload unmounts it. It is outside shared Unsent writing and explicit sign-out protection. Confirmed loss in AQ-06/07 (ST-02). |
| Unsent Request forms | Uncontrolled form values/local refs and Request-level unsaved flag | Provider/request switches and explicit sign-out can warn. Same-person session expiry unmounts the forms and loses writing; AQ-08 (ST-02). |
| Pending/saved Ask recovery | Request IDs in sessionStorage; saved receipt ID in URL | Native GET reauthorizes saved requests; pending stream can resume without new Ask submission. Failed logout clears IDs before success (ST-01). |
| Pending Request command | Exact path/body/version/command ID in sessionStorage, keyed by actor | Explicit retry uses the identical native command; a second new command is blocked until resolution (`api/capabilityRequests.ts:104-141`). This stored body may contain submitted business text, unlike Goal launch's pointer-only bookmark. |
| Goal Work launch recovery | Actor/Goal/Next-scoped pointer and digests in sessionStorage | GET first recovers the native job. If launch is unconfirmed, exact original parameters must be reentered to match their digest; business values themselves are not stored (`GoalWorkLaunch.tsx:295-397`). |
| Workflow correction | Shared draft Map but key includes session epoch | Same-person reauthentication creates a different epoch/key. Old correction remains a recovery card, but exact inline resume needs further verification (ST-03 probe). |
| Workflow/Work/Request/Outcome data | Native services/journals and server persistence | Read recovery never implies dispatch; explicit revision-pinned commands own continuation/publication. Current authorization remains necessary after restart. |
| Goal landscape additions | Separate prototype localStorage namespace | Local requirements/supporting work, archive/restore and competing-tab recovery do not change native Goal/assessment/request authority. Not mounted in production App (`web/src/prototypes/goal-landscape/*`). |

Private text survives only where its actual producer writes the shared Map. A provider that survives reauthentication does not preserve local state inside a child that unmounts. This distinction explains the broad draft-recovery mismatch more precisely than a generic claim that “drafts are saved.”

## Asynchronous behavior and cross-route synchronization

- Product events are a finite fetch-stream response with a 15-second reconnect timer. The server token includes append-only Goal histories, mutable assessments/Next/expectations/outcomes/personal state, and explicit time boundaries. It is an invalidation hint, not a source/authorization fence (`src/fyralis/product/changes.py:1-118`; `web/src/api/client.ts:365-405`).
- Focus polls every 2.5 seconds while assessment/Next is pending/running and every 30 seconds for active Goals; read errors hide returned detail. A Next generation request is separately version/assessment/command pinned (`useProductData.ts:685-828`).
- WorkHub polls authorized context/list/tools every five seconds, even while retained behind another section. WorkReceipt polls active/waiting Work every three seconds, ignores older versions and disables controls against stale reads. Waiting on an external event is not a human-reply form. A changed human question requires explicit draft review (`WorkHub.tsx:243-330`; `WorkReceipt.tsx:63-99,174-238,564-571`).
- WorkflowReview polls trial reads only. It does not advance teaching or spend merely because the component mounts. Partial verification/publication can recover through the same original command. Current revision, review digest, scope, native roles and budgets still apply (`WorkflowReview.tsx:359-477`; `workflow_authoring.py:450-490`).
- Requests use Query invalidation after commands; embedded Work has its own native progress. Their form/source local state has separate race/denial defects: the companion review's AQ-01/02 confirms a late source from request A appearing under selected B and cached detail/source/actions remaining after a 403 reread. This graph does not imply all Query consumers share the stronger failed-read suppression used by `readResult()`.
- Source open/close and Ask completion are intentionally independent. An old Ask answer need not replace newly typed text or the reader's current Goal; AQ-05 is the positive controlled counterexample against overgeneralizing every late-response path as broken.

## Temporal and adversarial sequence coverage

| Sequence | Inventory / source review | Executed evidence | Result / confidence |
| --- | --- | --- | --- |
| Sign out fails while pending/saved Ask IDs and an events subscription exist | E08-E10 | Controlled actual client, AQ-04; [log](evidence/adversarial-vitest.log) | Confirmed: three recovery IDs disappear while session remains authenticated; original subscription does not continue across 60 seconds. One already-scheduled mock request can occur; do not claim zero requests. |
| Teach in Work then Sign out | E53 | Controlled App, AQ-06 | Confirmed: nonempty narration does not trigger unsent-writing confirmation. |
| Teach in Work then same-person expiry/sign-in | E07/E53 | Controlled App, AQ-07 | Confirmed: narration is blank afterward, no recovery entry. |
| Draft attributed Request note then same-person expiry/sign-in | E07/E67 | Controlled App, AQ-08 | Confirmed: note is blank afterward, no recovery entry. |
| Follow stale Work/Requests deep link under a read-only session | E41 | Actual current-source App + native saved-read browser N19/N20 | Confirmed: authenticated shell and Ask remain, selected main content blank, no unavailable-route recovery. |
| Late source read A arrives after selecting request B | Request/source cross-region edge; companion AQ-01 | Controlled component interaction | Confirmed cross-record source misattribution; companion owns detailed finding. |
| Access withdrawn during Request detail/source reading | Request/source cross-region edge; companion AQ-02 | Controlled 403 reread | Confirmed cached detail/source and enabled execution affordance retained; native write bypass not established. |
| Type a newer company question while an old answer finishes | E31-E33 | Controlled App, AQ-05 | Positive: newer writing retained, late answer remains reachable, one POST. |
| Exact workflow correction after same-person new epoch, using Resume method correction | E80 | Not executed in this sub-audit | Strong source risk, not a confirmed data-loss claim: old Map entry may remain copyable while resumed form uses a new key. |
| Invalid native workflow correction with actionable `detail` | E57 | Source trace + controlled actual client AQ-11 | Confirmed shared client drops `detail` and exposes `workflow_needs_correction`; native rejection→correction→success remains untested. |
| Two tabs change policy/access while a native command is pending | Inventoried identity/context/native revision controls | Not exercised here | Residual: response races beyond the existing controlled cases, native access-restoration lifecycle and current deployed host remain unqualified. |

Browser N19/N20 evidence: [Work DOM](evidence/N19-denied-work-deeplink.dom.txt), [Work image](evidence/N19-denied-work-deeplink.jpg), [Requests DOM](evidence/N20-denied-requests-deeplink.dom.txt), [Requests image](evidence/N20-denied-requests-deeplink.jpg). Controlled simulation is not native persistence/production proof; saved-read browser evidence is not fresh model/Work delivery proof.

## Missing and ambiguous recovery transitions

1. A rejected or unavailable Work/Requests deep link has no in-content state to explain why it cannot open. The URL and content gates are separate, leaving `nav.denied_deeplink` as a reachable blank state (ST-04).
2. Failed logout transitions into a still-authenticated workspace after already mutating its recovery/subscription epoch. That transition has no rollback/rebind path (ST-01).
3. Same-person reauthentication offers one broad recovery promise while actual producers implement different draft models. Work teaching and Request forms lack a corresponding restore edge (ST-02).
4. A native workflow validator supplies actionable correction `detail`, but shared transport drops it. The error state still exists, but its correction edge is less discoverable because the user is shown a code (ST-05).
5. Workflow correction recovery is epoch-dependent. Its previous text may be safe in Unsent writing but the Resume edge is not proven to repopulate the current form (ST-03 unresolved probe).

No unreachable native state, automatic unauthorized effect, live-model reliability, comprehensive finite transition coverage, fresh-process persistence, actual-company operation or production permission-revocation proof is claimed by this graph. The finite Workflow phase enum was inventoried in full; observed/proposed transition paths are representative, not every permissible phase/event pair.

## Coverage-challenge additions: independent authority journeys

Decision now has explicit loading, open, confirmation, conflict, recorded, obsolete and unavailable nodes. E87–E99 map Home/Goal/accepted owner-choice entry, current options, cancellation, expected-version conflict, explicit refresh, successful recording, original-source detour and return to Home. S04–S13 demonstrate the synthetic-browser confirmation/cancel/conflict/refresh/record/return sequence. S13 retains the independent Atlas staffing intervention; a recorded certification choice must not be generalized as hiding all Goal input. These browser responses are authored, not a native Decision persistence or live company permission proof.

Approaches now separates list/comparing/review/changed/updated/unavailable; delegation separately models list/review/changed/updated/unavailable. Both require current native versions and allowed actions, and both preserve exact targets/scope. A route acceptance changes the recorded route and does not execute work. A delegation acceptance or revocation changes recorded authority and does not prove a business effect. Effective time-bound authorization must still be re-read; visibility of an old accepted record is not a standing grant. These new states are source-reviewed, runtime-unverified.

The separate `TrialOnboardingWebApp` is an operator-started, loopback-bound HTML interface launched by `scripts/run_trial_onboarding.py`. It is not a founder React route or a product-session account wizard. Its own one-time operator bootstrap issues a dedicated secure cookie; Slack/Notion start/callback paths use provider-bound expiring single-use OAuth state, then native discovery supplies resource checkboxes. Selection writes disabled connector configuration files and redirects to the inventory page. No edge from that save to ingestion, Learning, models, founder Goals or production activation is claimed. External consent, credential exchange, discovered company resources and operator restart were not exercised. Its source-only nodes and edges close the previous inventory omission without borrowing founder-session proof.

The graph additionally records Home's Work-wait omission/assessment uncertainty, source-confirmed `canAsk` gating of a failed saved-read retry, and companion Request late-source/denied-cache states. Request browser fixtures are minimal `in_progress` read shapes without the commitment required by normal native Start. They do not qualify native lifecycle coherence, promised-date copy or delivery. The asynchronous source-association and raw-cache-denial mechanisms remain independently supported by source and controlled components. `deliver_by` is optional natively; a missing deadline alone is not a defect.

Final navigation addition: E128–E131 and `ask.return_hidden_by_updates` model UX-22/NAV-01. Its executed prelude is answer→Home→Company updates→Return; Return removes the banner but leaves `panel=updates`/notifications foreground and the answer hidden. Closing Updates reveals the retained answer. S43/S44 and independent AQ-14 qualify this transition; direct fresh answer→Updates alone has no Return banner and is not the reproduction.
