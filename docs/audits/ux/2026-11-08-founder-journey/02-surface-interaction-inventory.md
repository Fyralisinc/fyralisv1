# 02 — Surface and interaction inventory

Final runtime status is maintained in [08 — Coverage and Confidence](08-coverage-confidence-report.md) and its [per-surface overlay](evidence/coverage-matrix.json). This source ledger does not inherit runtime coverage from visible JSX or a tested neighboring control.

Audit date: 2026-11-08 (America/Los_Angeles). **Source inventory with one narrow native-handler addendum.** React runtime/adversarial observations belong to the primary audit. ONB-P01 below separately executes the optional onboarding handler/service with fictional discovery and a memory-only writer; it supplies no browser or real configuration-persistence proof.

The current product is a query-state React application. `BrowserRouter` wraps the app, but no `<Routes>`/pathname screen router is implemented. `web/src/state/ui.ts` owns Home, Company goals, Work and Work requests; Goal detail overlays the selected base section; Company updates is a URL-backed full-page utility; Ask, Decision, source, Goal editor and other reviews are conditional surfaces. The separate Goal landscape prototype and fictional preview are distinct entrypoints.

## Evidence and completeness boundary

[Machine-readable inventory](evidence/surface-inventory.json) is the detailed source ledger. It contains every native interactive JSX expression reachable by the three current local module import closures, its stable `EL-…` ID, source line, containing function, label expression, attributes (including disabled state), event-handler body, nearest conditional ancestry, ancestor visibility/fieldset gates, entrypoint membership and source SHA-256. It also records custom component mounts, local state declarations, API adapter operations, semantic `SUR-…` / `ACT-…` groups, finite state dimensions and runtime probe candidates.

| Source-ledger category | Count | Meaning |
| --- | ---: | --- |
| Current import-closure TS/TSX modules | 60 | Three entrypoints; CSS, data-instance permutations and legacy JS are separate |
| Interactive JSX source expressions | 662 | Buttons, form/input/select/textarea, links, details/summary, event-bearing native nodes and native dialog expressions |
| Production-entry expressions | 593 | Includes conditional and data-driven controls; does not assert renderability for current user |
| Synthetic-entry expressions | 605 | Shared production expressions plus fictional audit controls |
| Separate prototype expressions | 63 | Includes imported shared source reader / answer controls |
| Custom component mount expressions | 177 | Composition ledger, not distinct runtime screen count |
| Local `useState` declarations | 188 | Initialization ledger; excludes server state and custom-hook draft Maps |
| API adapter operations | 55 | Exact current client implementations retained in JSON |
| Semantic surfaces / action groups | 60 / 306 | Human-readable grouping of the same source, not extra runtime coverage |
| Source expressions lacking a semantic surface | 0 | All extracted expressions map to one or more named surface regions |
| Legacy demo interaction call expressions | 44 | Separate historical Rook JS app; not current production navigation |

Counts overlap across entrypoints. A mapped expression may emit zero, one or many controls, and one control may participate in several journeys. The finite source-expression set of the named React closures is fully inventoried; the separate Python-rendered trial onboarding domain is recorded below with its own six source control expressions. Data-specific states, authorization combinations, asynchronous interleavings, responsive visibility, source-text variants and all backend behaviors are **not** exhaustively executed or proven by this work. Module reachability is broader than function/render reachability. The JSON states this limitation on every expression.

The extraction traversed TypeScript's parsed syntax trees from `web/src/main.tsx`, `web/src/preview/main.tsx`, and `web/src/prototypes/goal-landscape/main.tsx`, resolving local TS/TSX imports and excluding tests. Semantic review then traced handlers, current hooks, typed models, native API adapters and active component composition. Source hashes bind the snapshot; this repository has extensive pre-existing dirty work, so HEAD alone is not this inventory's source identity. No application tests, model calls, company commands, database changes or browser interactions were performed by this inventory agent.

## Current addressable navigation

| Stable route ID | Address / entry | Rendered surface | Restoration / restrictions |
| --- | --- | --- | --- |
| ROUTE-HOME | `/` or unknown `view` value | SUR-010 personal Home | `home=decisions` selects SUR-011; unknown view defaults to Home, without explicit redirect code |
| ROUTE-GOALS | `?view=company` | SUR-020 catalogue | `search` initializes search; `filter=pinned` initializes pin filter; component also remembers other browse filters |
| ROUTE-GOAL | Any base view plus `goal=<native Goal ID>` | SUR-030 / SUR-031 Goal focus | Closing clears Goal and returns that base section; URL does not encode condition selection |
| ROUTE-WORK | `?view=work[&work=<native Work ID>]` | SUR-090 + SUR-056 | Mount requires `session.operations.work`; no fallback workspace is rendered solely because URL says work |
| ROUTE-REQUESTS | `?view=requests` | SUR-100 | Mount requires `session.operations.capability_requests`; selected provider/request is local state, not addressable URL |
| ROUTE-UPDATES | `?panel=updates` | SUR-070 | Replaces visible primary content; close restores current base section |
| ROUTE-SAVED-ASK | Current URL plus `ask=<saved native receipt>` / stored receipt | SUR-052 / SUR-057 | Native completed read is distinct from generation; origin and continuation mapping additionally use page state |
| ROUTE-PROTOTYPE | Separate prototype host `/?goal=<saved key>` | SUR-130 | Key is curated prototype identifier, not production native ID; local additions have their own storage |
| ROUTE-SYNTHETIC | Separate preview entry/build | Same App + SUR-120 | Fetch intercepted by local authored API; never a company-data or model proof |
| ROUTE-LEGACY | Separate `demo/rook/web/index.html` app; `#overview`, `#projects`, `#people`, `#insights`, `#questions`, `#sources`, `#entity/:id/:tab` | Historical synthetic explorer | Not linked/imported by current production entry; preserved source is not current product availability |

`setSection`, `selectGoal`, `selectWork` and `setHomeFilter` use `pushState`. `popstate` reconstructs section/Goal/Work/filter/updates, closes Ask and Decision, and does not reconstruct transient source, Goal editor, route/delegation confirmation or condition-review state by URL. `resetIdentityNavigation` removes Goal/Work/Ask/view/panel/home when identity changes. See `web/src/state/ui.ts:1-150`.

### Requested names that are aliases or absent

| Requested name | Current implementation | Evidence |
| --- | --- | --- |
| `/login` | No pathname route. SessionGate renders sign-in after 401 on any URL | `web/src/app/App.tsx:148-295` |
| `/admin` | No current React screen, link or admin route. Access roster/configuration is operator filesystem/CLI; no signup/SSO/admin interface in current browser entry | `web/src/main.tsx:1-25; web/src/app/App.tsx:1800-1969` |
| `/knowledge` | No current production browser route. Knowledge is distributed through Goal, Ask, context and source readers; separate legacy Rook entity tab defaults to knowledge | `web/src/state/ui.ts:1-150; demo/rook/web/app.js:368` |
| `/decisions or view=decisions` | No current pathname or query-section route. Home filter uses home=decisions; Decision workspace modal from native IDs. Unrecognized view falls to Home all; no explicit redirect code. | `web/src/state/ui.ts:3-23` |
| `/workflows` | No standalone browser route. /workflows/authoring/:id is native API; WorkflowReview rendered inside Ask receipt | `web/src/api/workflows.ts:140-149; web/src/app/WorkflowReview.tsx:99` |

There is no onboarding wizard, invitation UI, credential reset, roster-management UI, signup or SSO flow in the current founder React entrypoints. Pass 1 found a separate optional Python-rendered trial onboarding page, inventoried below; it is not mounted in this App. Individual access is provisioned through operator configuration. This is an observed implementation boundary, not an invented requirement that the current local preview support every account feature.

## Roles, native authority and conditional visibility

| Layer | Finite flags / roles | What varies |
| --- | --- | --- |
| Session operations | `work`, `capability_requests`, `company_write`, `ask`, `assessment_refresh`, `next_resolve`, `next_accept`, `inquiry`, `goal_create`, `goal_revise`, `clarification`, `outcome_observation`, `outcome_evaluate`, `decision_commit`, `route_transition`, `delegation_transition` | Navigation, generation, writing and transition controls independently enabled or hidden |
| Request provider/detail roles | `request`, `plan`, `execute`, `accept` | Create/revise, assess/commit/learn, start/report/execute and accept/rework differ by current role and Request status |
| Workflow projection | `can_author`, `can_continue`, `selection_only`, `can_promote`, `pending_control` | Authoring versus saved-method use; case correction versus method revision; trial/save eligibility |
| Native record authority | Exact Goal/version/assessment/Next digest; Decision version/binding; Scenario/Delegation allowed actions + version; Work version/wait key; source tenant/compartments | A visible saved record alone does not issue a new action or reopen a paused/budget-closed operation |
| DEV `?fixture` | `useOperation` returns true | This bypasses per-operation UI helpers in development; Work/Requests mounts still inspect explicit session bits. Do not use this fixture as production authorization evidence |
| Separate prototype | Read-only saved snapshot + browser-local namespace | Local additions, Ask/follow-up drafts and native saved checks remain separate; no Send or native command is provided |

The client reads a strict final session contract (`web/src/api/session.ts:4-69`), carries session context/CSRF, rejects late foreign-identity responses, suspends on session expiry and clears non-session query/mutation caches on identity changes (`web/src/api/client.ts:25-190`, `web/src/app/useProductData.ts:204-254`). BroadcastChannel session changes lock other tabs. Server-side native checks remain the final permission boundary; UI availability is only one projection of it.

## Surface register

The table is the complete named grouping. The action register below and JSON carry exact triggers and results. Every listed surface is statically reviewed. React surfaces are runtime-unverified **by this inventory agent**; the explicit ONB-P01 exception for the separate onboarding handler/service is recorded below.

| Surface ID | Surface / entry | Gate | Source start(s) |
| --- | --- | --- | --- |
| SUR-001 | Session bootstrap / outage; All current URLs before authenticated shell | Unauthenticated or suspended session | `web/src/app/App.tsx:130` |
| SUR-002 | Different-person sign-in review; SessionGate pendingIdentity | Different identity accepted by login while prior unsent writing exists | `web/src/app/App.tsx:165` |
| SUR-003 | Main navigation and account menu; Home / Company goals / Work / Work requests / Company updates | Home, goals and updates readable; Work requires operations.work; requests requires operations.capability_requests | `web/src/app/App.tsx:1800`, `web/src/state/ui.ts:1` |
| SUR-004 | Sign-out unsent-work guard; Modal over current view | unsavedDrafts or unsavedRequests | `web/src/app/App.tsx:2029` |
| SUR-005 | Unsent writing recovery; Modal from header/account/sign-out | Identity-owned tracked drafts; resume controls require relevant operation/record context | `web/src/app/DraftRecovery.tsx:1` |
| SUR-010 | Personal Home action queue; /?home=all or default | Authorized personal-goals + waiting projections; readOnly copy derived from company_write/decision_commit | `web/src/app/PersonalGoalHome.tsx:43`, `web/src/app/HomeGoalCard.tsx:1`, `web/src/app/DecisionRequests.tsx:1` |
| SUR-011 | Home Decisions filter; /?home=decisions | Waiting independently readable; commit requires decision_commit | `web/src/app/PersonalGoalHome.tsx:294`, `web/src/state/ui.ts:70` |
| SUR-012 | Home saved context / other / pinned / coverage; Home fallback and secondary disclosures | Authorized company context; owner/involvement is not inferred from pin | `web/src/app/PersonalGoalHome.tsx:380` |
| SUR-020 | Company catalogue search, filters and pagination; /?view=company (+search/filter) | Authorized directory/progress; Add requires goal_create + owner option | `web/src/app/GoalHome.tsx:88` |
| SUR-021 | Company card supporting detail / group rows; Company Goal card disclosures | Native saved conditions and explicit graph relations; mock insights only where supplied | `web/src/app/GoalHome.tsx:520` |
| SUR-022 | Connected finding / recorded State investigation; Modal opened from conditional catalogue data | Only supplied finding/change; illustrative finding explicitly labelled | `web/src/app/GoalHome.tsx:875` |
| SUR-030 | Goal focus loading / unavailable / return; Any supported view + &goal=:goalId | Current authorized Goal focus; failed reads withhold cached detail | `web/src/app/App.tsx:2336`, `web/src/app/App.tsx:2790` |
| SUR-031 | Goal overview / outcome / status / check selection; Expanded Goal focus | Native Goal/Gap/graph; current checks cannot come from stale/foreign/version-mismatched saved overview | `web/src/app/GoalBrief.tsx:85`, `web/src/app/GoalConnections.tsx:1`, `web/src/app/GoalRecordedWork.tsx:1`, `web/src/app/GoalReadingPoints.tsx:1`, `web/src/app/GoalVisuals.tsx:1` |
| SUR-032 | Goal assessment source/history and refresh; Goal Assessment & sources / Goal record & sources | Reading allowed under current authority; refresh requires assessment_refresh; historical context grants no work authority | `web/src/app/GoalConversation.tsx:242`, `web/src/app/GoalAssessmentHistory.tsx:1`, `web/src/app/App.tsx:2670` |
| SUR-033 | Check-specific follow-up review and private message; Dialog from current condition/intervention | Current eligible native condition/request; clipboard draft is private; prepare Request requires capability_requests + provider options | `web/src/app/GoalFollowUp.tsx:1`, `web/src/app/GoalInterventionDetails.tsx:1` |
| SUR-034 | Saved Next recommendation / generation / acceptance; Goal next-move region | next_resolve to generate; next_accept to adopt; declared active Goal + current matching assessment + issued digest; owner-choice missing requirements blocks | `web/src/app/GoalBrief.tsx:659` |
| SUR-035 | Factual question answer / edit / conflict correction; Goal clarification form | operations.clarification and active Goal + issued current assessment question + recipient/canAnswer | `web/src/app/GoalFeedback.tsx:20` |
| SUR-036 | Outcome observations / correction / evaluation; Goal outcome records | outcome_observation / outcome_evaluate independently; correction only issued can_correct observations | `web/src/app/GoalFeedback.tsx:384` |
| SUR-037 | Connected Evidence / State context; Goal secondary context disclosure | Authorized read, lazily requested; record history does not establish Goal progress | `web/src/app/GoalFeedback.tsx:824` |
| SUR-038 | Goal create / revise editor; Dialog from Add goal / Edit goal statement | goal_create + allowed owner options, or goal_revise; expected native version | `web/src/app/GoalFeedback.tsx:911` |
| SUR-039 | Goal pin and optional tools; Goal options / More goal tools | company_write to pin; goal_revise to edit; tool transitions independently gated | `web/src/app/App.tsx:2370`, `web/src/app/App.tsx:2765` |
| SUR-040 | Goal related Work and exact launch; Goal Work overview / start separate case | work operation + authoritative Work context; canStart and issued Next/capability; native inputs/authority still checked | `web/src/app/GoalWorkLaunch.tsx:1` |
| SUR-050 | Global / scoped Ask composer dock; Ask launcher or Cmd/Ctrl+K; company/Goal/Work/source scope | operations.ask; selected native scope + context character budget | `web/src/app/App.tsx:650`, `web/src/app/App.tsx:980`, `web/src/app/App.tsx:1490`, `web/src/app/App.tsx:3200` |
| SUR-051 | Goal inline conversation / assessment disclosure; Goal-reading Ask dock and Read conversation | operations.ask for sending; saved native Goal context/source authority | `web/src/app/GoalConversation.tsx:1` |
| SUR-052 | Ask answer / visual result / earlier messages; Foreground saved or completed Ask response | Native saved answer authorized; Ask operation not required just to read completed receipt | `web/src/app/App.tsx:2820`, `web/src/app/CitedAnswer.tsx:1`, `web/src/app/AnswerGoalLinks.tsx:1`, `web/src/app/AnswerProgress.tsx:1` |
| SUR-053 | Contextual Goal explanation progress / recovery; Explanation screen after explain controls | operations.ask; fixed Goal/version/exact selected passage | `web/src/app/GoalExplainButton.tsx:1`, `web/src/app/App.tsx:2820` |
| SUR-054 | Conversation report / typed navigation / proposed action receipt; Ask response receipt area | Report current Goal basis; proposed pin requires company_write; proposed Next refresh requires next_resolve; confirmation_required | `web/src/app/ConversationReceipt.tsx:1` |
| SUR-055 | Workflow authoring / selection / trial / reuse; WorkflowReview inside Ask message receipt | workflow.can_author / can_continue / selection_only / can_promote; native revision + target digest; use-only case correction allowed | `web/src/app/WorkflowReview.tsx:1` |
| SUR-056 | Native Work receipt and controls; Ask, Goal related Work, Work hub, Requests | Current authorized Work read + expected version; native role/allowance and wait-key validation; controls disabled for stale/denied | `web/src/app/WorkReceipt.tsx:1` |
| SUR-057 | Saved-answer / explanation return and recovery banners; Other foreground view while saved reply exists | Return/dismiss completed receipt readable; retry button additionally requires canAsk in present code | `web/src/app/App.tsx:2082` |
| SUR-060 | Decision workspace / confirmation / conflict recovery; Modal from Home, Goal, Ask accepted owner choice | decision_commit + native authority binding + open status + expected version | `web/src/app/App.tsx:3285` |
| SUR-061 | Post-decision receipt / share handoff; Banner after successful decision | Successful native decision commit; clipboard sharing is separate | `web/src/app/App.tsx:2145` |
| SUR-070 | Company updates feed; ?panel=updates | Authorized independent company and context reads; Ask button requires ask | `web/src/app/App.tsx:3522`, `web/src/app/GoalUpdates.tsx:1` |
| SUR-071 | Proposed approaches and route comparison; Goal > More goal tools > Proposed approaches modal | route_transition + per-record allowed_actions + latest comparison/version | `web/src/app/App.tsx:3597`, `web/src/app/App.tsx:3790` |
| SUR-072 | Delegated permissions and confirmation; Goal > More goal tools > Delegated permissions modal | delegation_transition + native allowed_actions + current delegation version | `web/src/app/App.tsx:3678`, `web/src/app/App.tsx:3790` |
| SUR-080 | Original-source drawer / search / selected passage; Overlay from any Evidence citation | GET reauthorizes exact Evidence under current session; Ask actions require ask | `web/src/app/App.tsx:4050`, `web/src/app/SourceReading.tsx:1` |
| SUR-081 | Cited-answer source selector and linked Goals; Shared factual answer renderer | Only emitted citation IDs/current authorized sources; affected-Goal links not causal inference | `web/src/app/CitedAnswer.tsx:1`, `web/src/app/AnswerGoalLinks.tsx:1`, `web/src/app/GoalImpactLinks.tsx:1` |
| SUR-090 | Work hub / picker / filtering; ?view=work[&work=:id] | operations.work to mount; GET /work/context authoritative actor/provider/workspaces | `web/src/app/WorkHub.tsx:40`, `web/src/app/WorkHub.tsx:642` |
| SUR-091 | Work files / artifacts / preview / download; Work Files section | Authorized workspace/artifact revision; selected Work output/source/reference roles | `web/src/app/WorkHub.tsx:776` |
| SUR-092 | Upload original file / exact retry; Work Files or human Work reply input | operations.work; workspace from Work context; max 16 MiB; expected revision from head | `web/src/app/WorkHub.tsx:374`, `web/src/app/WorkHub.tsx:590` |
| SUR-093 | Teaching/import existing walkthrough; Work > Teach Fyralis or import a walkthrough | Work context current; walkthrough references exact artifacts/tool effects; no autonomous recording inference | `web/src/app/WorkHub.tsx:501`, `web/src/app/WorkHub.tsx:909` |
| SUR-094 | Method/result comparison; Work > Advanced tools & comparisons | improvement_available + native configured evaluation ID / source access | `web/src/app/WorkHub.tsx:1111` |
| SUR-095 | Advanced available-tool invocation; Work > Advanced tools > Available tools | Native tool qualification/version/resources; Work context + arguments checked server-side | `web/src/app/WorkHub.tsx:450`, `web/src/app/WorkHub.tsx:1196` |
| SUR-100 | Requests provider / list / dirty-switch guard; ?view=requests | operations.capability_requests to mount; allowed provider options; native roles from current list/detail | `web/src/app/CapabilityRequests.tsx:60` |
| SUR-101 | Request terms create / review / create result; New request; may carry Goal-prepared context | Current list roles includes request; current capability active; no pending operation | `web/src/app/CapabilityRequests.tsx:519`, `web/src/app/CapabilityRequests.tsx:1254`, `web/src/app/CapabilityRequests.tsx:34` |
| SUR-102 | Request assessment / human question / term revision; Selected Request assessment region | plan role assesses; answer only named recipient and nonterminal; requester with request role may revise before commitment | `web/src/app/CapabilityRequests.tsx:642` |
| SUR-103 | Human request commitment; Request > Commit to delivery | plan role + nonterminal ready/needs_reconfirmation/committed + assessment | `web/src/app/CapabilityRequests.tsx:742` |
| SUR-104 | Request Work preparation / start / fulfillment; Request execution region | execute starts committed/fulfillment; plan gathers missing info; native work_available; typed preparation inputs still validate authority | `web/src/app/CapabilityRequests.tsx:826`, `web/src/app/PreparationFields.tsx:1` |
| SUR-105 | Cumulative delivery report / correction; Selected Request delivery section | execute role + in_progress/awaiting_acceptance | `web/src/app/CapabilityRequests.tsx:948` |
| SUR-106 | Exact delivery acceptance / rework; Request awaiting_acceptance | accept role + awaiting_acceptance + exact report; plan/requester have limited exception rights | `web/src/app/CapabilityRequests.tsx:1000` |
| SUR-107 | Request attributed notes / learning / originals / history; Selected Request supporting records | Any native role may add attributed note; plan may learn; authorized evidence scoped to Request | `web/src/app/CapabilityRequests.tsx:1106` |
| SUR-120 | Synthetic audit controls; Separate synthetic preview entrypoint | Fictional Rook; fetch intercepted locally; no requests fall through | `web/src/preview/main.tsx:1` |
| SUR-130 | Separate Goal landscape overview / selection; Prototype /?goal=:savedKey | Pinned read-only snapshot; native source allowlist; viewer tenant/person from snapshot | `web/src/prototypes/goal-landscape/prototype.tsx:108` |
| SUR-131 | Prototype original-source reader; Prototype check / How we know / saved suggestion | GET only; source ID must be in snapshot allowlist | `web/src/prototypes/goal-landscape/prototype.tsx:1000` |
| SUR-132 | Prototype wording / review / local save; Add something missing | Browser-local tenant/person/canonical Goal scope; local revision checked; never native write | `web/src/prototypes/goal-landscape/AdditionEditor.tsx:15`, `web/src/prototypes/goal-landscape/prototype.tsx:350`, `web/src/prototypes/goal-landscape/additions.ts:1` |
| SUR-133 | Prototype saved local addition detail / history / archive; Selected local row in same reader | Current browser-local record; native links remain read-only | `web/src/prototypes/goal-landscape/AdditionEditor.tsx:246` |
| SUR-134 | Prototype follow-up and Ask drafts; Prototype reader lower dock | Preview read-only; no Ask/model route or company command | `web/src/prototypes/goal-landscape/prototype.tsx:1106` |

## Action and state register

For each group, its source regions identify the implementation; the JSON links its exact `EL-…` controls and source handler bodies. Native APIs below omit the common `/api` browser prefix. IDs are stable within this audit and may be referenced from journey, graph, findings and coverage documents.

### SUR-001 — Session bootstrap / outage

- Entry/context: All current URLs before authenticated shell.
- Gate: Unauthenticated or suspended session.
- Important states and variants: loading; session unavailable; 401 login; login pending; login rejected; active; different identity pending.
- Async boundary: GET /session; POST /session; DELETE /session.
- Persistence/return: Session cookie + server-owned profile; identity-owned page-memory drafts remain during same-person suspension. Full reload loses page-memory writing.
- Source: `web/src/app/App.tsx:130`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-001-01 | Open app | Read current protected session; show opening, outage/retry or sign-in |
| ACT-001-02 | Retry protected session | Refetch same session |
| ACT-001-03 | Enter individual secret and Continue | Attempt login; clear accepted secret; preserve same-person page writing |

### SUR-002 — Different-person sign-in review

- Entry/context: SessionGate pendingIdentity.
- Gate: Different identity accepted by login while prior unsent writing exists.
- Important states and variants: review; cancelling; cancel failed; accepted.
- Async boundary: DELETE /session.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/App.tsx:165`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-002-01 | Discard writing and continue | Activate new identity; reset identity navigation and caches |
| ACT-002-02 | Cancel sign-in | Cancel pending session and reset session read |
| ACT-002-03 | Retry cancellation after failure | Retry same pending identity cancellation |

### SUR-003 — Main navigation and account menu

- Entry/context: Home / Company goals / Work / Work requests / Company updates.
- Gate: Home, goals and updates readable; Work requires operations.work; requests requires operations.capability_requests.
- Important states and variants: home; goals; work; requests; updates; account expanded; sign-out pending; sign-out error.
- Async boundary: DELETE /session.
- Persistence/return: view/home/goal/work/panel query params use pushState; popstate restores route selection and closes Ask/decision. Account menu is local.
- Source: `web/src/app/App.tsx:1800`, `web/src/state/ui.ts:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-003-01 | Home or Company goals | Push query navigation; close foreground Ask/decision; preserve mounted Work/Requests state |
| ACT-003-02 | Work or Work requests | Open permitted operation workspace |
| ACT-003-03 | Company updates | Set panel=updates; hide other primary content |
| ACT-003-04 | Account summary / Escape / focus out | Toggle or dismiss account menu |
| ACT-003-05 | Sign out | Logout directly if no writing, else open unsent-work guard |

### SUR-004 — Sign-out unsent-work guard

- Entry/context: Modal over current view.
- Gate: unsavedDrafts or unsavedRequests.
- Important states and variants: open; review drafts; keep writing; discard/sign out; logout failure.
- Async boundary: DELETE /session.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/App.tsx:2029`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-004-01 | Review unsent writing | Open DraftRecovery instead of sign-out |
| ACT-004-02 | Return to request writing | Keep Request workspace available |
| ACT-004-03 | Keep writing | Close sign-out guard |
| ACT-004-04 | Discard and sign out | Explicitly logout; draft provider resets |

### SUR-005 — Unsent writing recovery

- Entry/context: Modal from header/account/sign-out.
- Gate: Identity-owned tracked drafts; resume controls require relevant operation/record context.
- Important states and variants: empty; draft list; copied; copy failed; discard review; discarded.
- Async boundary: Saved Ask read when workflow/conversation recovery needs it.
- Persistence/return: GoalDraftProvider Map is page-memory, keyed by identity and saved native basis; no general durable draft store.
- Source: `web/src/app/DraftRecovery.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-005-01 | Expand or copy writing | Read full exact draft; clipboard fallback preserves writing |
| ACT-005-02 | Resume conversation / goal / follow-up / Work / method correction | Navigate to correct native context and retain writing |
| ACT-005-03 | View current goal | Open current Goal independently of draft |
| ACT-005-04 | Discard then keep / confirm | Two-step private-draft deletion |
| ACT-005-05 | Close / Done / Escape | Return to opener |

### SUR-010 — Personal Home action queue

- Entry/context: /?home=all or default.
- Gate: Authorized personal-goals + waiting projections; readOnly copy derived from company_write/decision_commit.
- Important states and variants: loading; read failed; ranked/personal available; no personal links; current actions; no requests; checks met; partial coverage; earlier decision/report.
- Async boundary: GET /company/personal-goals; GET /waiting-on-you.
- Persistence/return: Home filter comes from ui state/query; exact action target is transient; provider preserves current private writing.
- Source: `web/src/app/PersonalGoalHome.tsx:43`, `web/src/app/HomeGoalCard.tsx:1`, `web/src/app/DecisionRequests.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-010-01 | Open goal / exact check / request | Select Goal with optional attention target to reveal matching check/decision |
| ACT-010-02 | Show more personal actions | Increase local visible count by 3 |
| ACT-010-03 | Try again | Refetch personal or waiting read independently |
| ACT-010-04 | Ask Fyralis | Open scoped composer |
| ACT-010-05 | Browse company goals | Open catalogue |
| ACT-010-06 | Add a goal | Open GoalEditor when enabled |

### SUR-011 — Home Decisions filter

- Entry/context: /?home=decisions.
- Gate: Waiting independently readable; commit requires decision_commit.
- Important states and variants: loading; waiting read failed; linked decisions; unlinked decisions; empty.
- Async boundary: GET /waiting-on-you.
- Persistence/return: Filter is URL backed; decision selection itself is not encoded in URL.
- Source: `web/src/app/PersonalGoalHome.tsx:294`, `web/src/state/ui.ts:70`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-011-01 | Decisions | Set home=decisions and render decision agenda |
| ACT-011-02 | All | Return Home action queue |
| ACT-011-03 | Open recorded request | Open Decision workspace independently of assessment status |
| ACT-011-04 | Show more decisions | Increase visible decision groups |

### SUR-012 — Home saved context / other / pinned / coverage

- Entry/context: Home fallback and secondary disclosures.
- Gate: Authorized company context; owner/involvement is not inferred from pin.
- Important states and variants: unavailable personalization; company loading/error; saved assessments; other linked goals; pinned; assessment coverage loading/error/empty.
- Async boundary: GET /company/cards?limit=20; GET /company/assessment-coverage.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/PersonalGoalHome.tsx:380`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-012-01 | How personal priorities work | Explain personal links and pins |
| ACT-012-02 | Check updated priorities | Refetch personal view |
| ACT-012-03 | Browse saved company context | Lazily request company context |
| ACT-012-04 | Open saved / other / pinned goal | Open Goal focus |
| ACT-012-05 | About this view / assessment coverage | Reveal scope and coverage; retry failed coverage |

### SUR-020 — Company catalogue search, filters and pagination

- Entry/context: /?view=company (+search/filter).
- Gate: Authorized directory/progress; Add requires goal_create + owner option.
- Important states and variants: initial loading; saved progress loading; refreshing; ready; partial; searching; no results; read error; more loading; all shown.
- Async boundary: GET /goals?limit=20&q=&pinned=; GET /company/cards?limit=20&cursor=.
- Persistence/return: Search/filter stored in URL by rememberBrowse; local result count, last opener and scroll remain while mounted. Filters other than all/pinned apply to loaded records.
- Source: `web/src/app/GoalHome.tsx:88`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-020-01 | Type search / clear search | Remember search; reset local count and trigger server directory search |
| ACT-020-02 | All / Pinned / Grouped / More filters | Apply all, grouped, decisions, blocked, verification, assessed or pinned lens |
| ACT-020-03 | Open goal | Open full Goal; retain browse view and opener |
| ACT-020-04 | Show more goals | Reveal next 8 local matches, else fetch next page |
| ACT-020-05 | Show all goals | Clear no-match search/filter |
| ACT-020-06 | Retry | Reload failed company read |
| ACT-020-07 | About these goals | Disclose record order and loaded-only coverage |
| ACT-020-08 | Add goal | Open GoalEditor if enabled |

### SUR-021 — Company card supporting detail / group rows

- Entry/context: Company Goal card disclosures.
- Gate: Native saved conditions and explicit graph relations; mock insights only where supplied.
- Important states and variants: normal card; grouped relation; current/historical/unassessed; blocked/unknown/met; decision available; connected finding/change.
- Async boundary: Same catalogue reads; source GET on demand.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/GoalHome.tsx:520`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-021-01 | Expand card context / group | Read exact saved conditions and linked Goal relationships |
| ACT-021-02 | Open related goal / decision | Select native Goal or Decision |
| ACT-021-03 | Read source | Open original-source drawer |
| ACT-021-04 | Ask / open finding | Start scoped Ask or investigation where supplied |

### SUR-022 — Connected finding / recorded State investigation

- Entry/context: Modal opened from conditional catalogue data.
- Gate: Only supplied finding/change; illustrative finding explicitly labelled.
- Important states and variants: open finding; open State update; source overlay; review suspended during Ask.
- Async boundary: GET /evidence/:id.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/GoalHome.tsx:875`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-022-01 | Read timeline or evidence | Open source and retain investigation |
| ACT-022-02 | Ask about finding | Close investigation and compose with suggested context |
| ACT-022-03 | Open related goal | Close investigation then select Goal |
| ACT-022-04 | Close / Escape | Return to catalogue opener |

### SUR-030 — Goal focus loading / unavailable / return

- Entry/context: Any supported view + &goal=:goalId.
- Gate: Current authorized Goal focus; failed reads withhold cached detail.
- Important states and variants: loading; matching saved overview while loading; read failed; Goal unavailable; ready.
- Async boundary: GET /goals/:id/focus; GET /goals/:id/expectations.
- Persistence/return: Goal ID in URL; selected Goal can exist above any base section. Last authorized opened record is distinct from catalogue membership.
- Source: `web/src/app/App.tsx:2336`, `web/src/app/App.tsx:2790`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-030-01 | Open Goal deep link | Fetch native Focus and outcome page |
| ACT-030-02 | Back to Home / company / Work / requests | Clear goal param and return underlying section |
| ACT-030-03 | Try again | Refetch exact Goal focus |

### SUR-031 — Goal overview / outcome / status / check selection

- Entry/context: Expanded Goal focus.
- Gate: Native Goal/Gap/graph; current checks cannot come from stale/foreign/version-mismatched saved overview.
- Important states and variants: active/closed/superseded; declared/proposed; unassessed/current/stale/unavailable; before decision; reply saved update needed; checks blocked/unsatisfied/unknown/satisfied; zero checks; phone overview folded.
- Async boundary: GET /goals/:id/focus.
- Persistence/return: Selected check and drafts use saved Goal/version/assessment keys in page memory; closed/historical variants label earlier checks.
- Source: `web/src/app/GoalBrief.tsx:85`, `web/src/app/GoalConnections.tsx:1`, `web/src/app/GoalRecordedWork.tsx:1`, `web/src/app/GoalReadingPoints.tsx:1`, `web/src/app/GoalVisuals.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-031-01 | Scope & success criteria / context disclosure | Read exact goal wording and saved supporting context |
| ACT-031-02 | Choose a check / status count | Reveal exact condition detail and move reading focus |
| ACT-031-03 | Open linked Goal / superseding Goal | Navigate native Goal relationship |
| ACT-031-04 | Open source | Open authorized original |
| ACT-031-05 | Explain goal / situation / completion | Start contextual Goal explanation Ask |

### SUR-032 — Goal assessment source/history and refresh

- Entry/context: Goal Assessment & sources / Goal record & sources.
- Gate: Reading allowed under current authority; refresh requires assessment_refresh; historical context grants no work authority.
- Important states and variants: current; stale/unavailable; unassessed; refresh idle/pending/running/failed; history loading/error/empty/older page.
- Async boundary: GET /goals/:id/gap/history?limit=1; POST /goals/:id/brief/refresh.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/GoalConversation.tsx:242`, `web/src/app/GoalAssessmentHistory.tsx:1`, `web/src/app/App.tsx:2670`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-032-01 | Assessment & sources / record disclosures | Read exact answer, scope, original sources and Goal metadata |
| ACT-032-02 | Update assessment / Assess this goal | Issue bounded refresh command against current Goal version |
| ACT-032-03 | Read earlier / older assessment | Fetch separately authorized historical page |
| ACT-032-04 | Try history again | Retry failed historical read |
| ACT-032-05 | Read historical source | Open exact original without promoting it to current |

### SUR-033 — Check-specific follow-up review and private message

- Entry/context: Dialog from current condition/intervention.
- Gate: Current eligible native condition/request; clipboard draft is private; prepare Request requires capability_requests + provider options.
- Important states and variants: request context; act/confirm; draft closed/open; source loading/error; edited; copied; copy failed; assessment changed.
- Async boundary: GET /evidence/:id.
- Persistence/return: Draft Map key includes native Goal/version/assessment/condition/intervention; copy does not send, assign, complete check or execute work.
- Source: `web/src/app/GoalFollowUp.tsx:1`, `web/src/app/GoalInterventionDetails.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-033-01 | Review blocker / prepare follow-up | Open saved check and exact intervention context |
| ACT-033-02 | Prepare follow-up / Draft a message | Create private editable draft |
| ACT-033-03 | Change check / basis / add recipient | Select exact condition/intervention and optional name |
| ACT-033-04 | Copy follow-up | Clipboard copy only; success marks current draft safe |
| ACT-033-05 | Prepare work request | Carry Goal outcome/specification into Requests create review |
| ACT-033-06 | Read original / retry source | Inspect cited original and return |
| ACT-033-07 | Done / Close / Escape | Return to check and retain draft |

### SUR-034 — Saved Next recommendation / generation / acceptance

- Entry/context: Goal next-move region.
- Gate: next_resolve to generate; next_accept to adopt; declared active Goal + current matching assessment + issued digest; owner-choice missing requirements blocks.
- Important states and variants: no Next; pending/running; failed/indeterminate; ready/no_next/insufficient_context; current/historical; unaccepted; confirmation; accepted inquiry/goal/recommendation/owner_choice/rejected.
- Async boundary: POST /goals/:id/next/resolve; POST /goals/:id/next/runs/:run/accept.
- Persistence/return: Recommendation drafts keyed by Goal/version/assessment/Next run; acceptance receipt persisted natively; acceptance is separate from execution.
- Source: `web/src/app/GoalBrief.tsx:659`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-034-01 | Review next move / disclosure | Read expected effect and exact saved recommendation |
| ACT-034-02 | Find / Reconsider next move | Generate current pinned Next if enabled |
| ACT-034-03 | Edit / Copy message draft | Private clipboard draft only |
| ACT-034-04 | Track supporting goal / Open question / Review choice / Adopt recommendation | Open type-specific confirmation |
| ACT-034-05 | Cancel confirmation | Return to original action |
| ACT-034-06 | Confirm named outcome | Accept issued exact proposal |
| ACT-034-07 | Open supporting Goal / decision request | Navigate accepted native destination |

### SUR-035 — Factual question answer / edit / conflict correction

- Entry/context: Goal clarification form.
- Gate: operations.clarification and active Goal + issued current assessment question + recipient/canAnswer.
- Important states and variants: editing; saving; saved; editing saved answer; save failed; 409 conflict; review latest basis.
- Async boundary: POST /goals/:id/gap/clarifications.
- Persistence/return: Page-memory writing/command/receipt keyed to current native question/basis; report is evidence awaiting processing, not satisfied-check state.
- Source: `web/src/app/GoalFeedback.tsx:20`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-035-01 | Type and Save answer | Save exact factual report against issued question and basis |
| ACT-035-02 | Edit answer / Done | Explicitly edit report then return saved state |
| ACT-035-03 | Review latest assessment | Refetch native Goal while retaining writing |
| ACT-035-04 | Use this assessment and keep my answer | Explicit rebase then save |
| ACT-035-05 | Try saving again | Retry same intended report |
| ACT-035-06 | Read saved report | Open accepted Evidence |

### SUR-036 — Outcome observations / correction / evaluation

- Entry/context: Goal outcome records.
- Gate: outcome_observation / outcome_evaluate independently; correction only issued can_correct observations.
- Important states and variants: loading/error/empty; open/settled/cancelled expectation; current/historical/unavailable assessment; report editing/saving/saved; conflict/review; earlier reports paginated.
- Async boundary: GET /goals/:id/expectations; GET /goals/:id/expectations/:expectation/observations; POST .../observations; POST .../evaluate.
- Persistence/return: Writing/command/report receipts live in draft Map; observations and evaluations native persistent records.
- Source: `web/src/app/GoalFeedback.tsx:384`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-036-01 | Load more actions / reports | Fetch next authorized page |
| ACT-036-02 | Report what happened | Open observation editor |
| ACT-036-03 | Correct earlier report | Choose exact correctable Evidence |
| ACT-036-04 | Save observation | Save exact new/correcting report |
| ACT-036-05 | Assess latest observations | Issue evaluation independently |
| ACT-036-06 | Use latest result and keep report / Keep report and retry | Explicit conflict/error recovery |
| ACT-036-07 | Read saved or earlier report / assessment source | Open original Evidence |

### SUR-037 — Connected Evidence / State context

- Entry/context: Goal secondary context disclosure.
- Gate: Authorized read, lazily requested; record history does not establish Goal progress.
- Important states and variants: closed; loading; error; ready; partial; empty.
- Async boundary: GET /goals/:id/context?limit=20.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/GoalFeedback.tsx:824`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-037-01 | Evidence connected to this goal | Start context read on disclosure |
| ACT-037-02 | Read full entry / source | Inspect saved entry or original |
| ACT-037-03 | Show more evidence | Reveal 3 more local entries or fetch next page |
| ACT-037-04 | Try again | Retry failed context |

### SUR-038 — Goal create / revise editor

- Entry/context: Dialog from Add goal / Edit goal statement.
- Gate: goal_create + allowed owner options, or goal_revise; expected native version.
- Important states and variants: new/edit; owner unavailable; editing; saving; saved; save error; foreign/latest version needs review.
- Async boundary: POST /goals; POST /goals/:id/revise.
- Persistence/return: Goal create/edit text, owner, reviewed version and command stored in identity page draft Map; native desired_state immutable versioning on save.
- Source: `web/src/app/GoalFeedback.tsx:911`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-038-01 | Choose owner / write goal statement | Update private Goal draft |
| ACT-038-02 | Save goal | Create or revise native Goal and open resulting focus |
| ACT-038-03 | Use latest version and keep draft | Rebase explicitly after concurrent change |
| ACT-038-04 | Close / Escape | Keep unsent writing in recovery |

### SUR-039 — Goal pin and optional tools

- Entry/context: Goal options / More goal tools.
- Gate: company_write to pin; goal_revise to edit; tool transitions independently gated.
- Important states and variants: pin loading/error/pending/saved; pinned/unpinned; tools collapsed/open.
- Async boundary: PUT /goals/:id/home-preference.
- Persistence/return: Pin persisted natively as preference; no Goal responsibility or status change.
- Source: `web/src/app/App.tsx:2370`, `web/src/app/App.tsx:2765`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-039-01 | Pin / Unpin | Set per-person preference after current read |
| ACT-039-02 | Retry goal options | Refetch failed pin basis |
| ACT-039-03 | Edit goal statement | Open GoalEditor |
| ACT-039-04 | Explore proposed approaches | Open scenarios utility |
| ACT-039-05 | Review delegated permissions | Open delegations utility |

### SUR-040 — Goal related Work and exact launch

- Entry/context: Goal Work overview / start separate case.
- Gate: work operation + authoritative Work context; canStart and issued Next/capability; native inputs/authority still checked.
- Important states and variants: loading/error/empty; existing jobs; selected job; separate-case review; preparing; needs_clarification/denied/unavailable; work issued; unconfirmed/denied saved read.
- Async boundary: GET /work?goal_id=; GET /work/:id; POST /goals/:id/next/:run/work.
- Persistence/return: Launch sessionStorage retains exact issued/pending identity; private input fields retain draft basis; server remains authority.
- Source: `web/src/app/GoalWorkLaunch.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-040-01 | Refresh / select / load more related Work | Read native Work and exact receipt |
| ACT-040-02 | Open job in Work | Set view=work&work=:id |
| ACT-040-03 | Start separate case / keep existing job | Explicitly distinguish reuse from duplicate case |
| ACT-040-04 | Provide named inputs / Start this work | Submit current native preparation contract |
| ACT-040-05 | Retry same launch | Reuse persisted operation identity |
| ACT-040-06 | Retry reading saved Work | Resolve issued record without claiming launch success |

### SUR-050 — Global / scoped Ask composer dock

- Entry/context: Ask launcher or Cmd/Ctrl+K; company/Goal/Work/source scope.
- Gate: operations.ask; selected native scope + context character budget.
- Important states and variants: closed; editing; selected context; over limit; pending; ready elsewhere; send error; stop failed; Ask unavailable.
- Async boundary: POST /ask; GET /ask/:id; POST /ask/:id/cancel.
- Persistence/return: Identity page-memory drafts scoped by company/Goal/Work; pending/saved Ask IDs persist in sessionStorage/URL. Full reload does not persist unsent writing.
- Source: `web/src/app/App.tsx:650`, `web/src/app/App.tsx:980`, `web/src/app/App.tsx:1490`, `web/src/app/App.tsx:3200`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-050-01 | Ask launcher / shortcut | Choose foreground company/Goal/Work scope and focus composer |
| ACT-050-02 | Read / remove selected context | Inspect source passage or remove context |
| ACT-050-03 | Enter / Send; Shift+Enter newline | Send trimmed message within remaining context budget |
| ACT-050-04 | Close / Escape | Keep draft and return focus |
| ACT-050-05 | Stop this reply | Request cancellation; in-flight inference may finish |
| ACT-050-06 | Read reply | Bring asynchronously completed answer foreground |
| ACT-050-07 | Retry interrupted message | Resume pending receipt or resubmit retained writing as applicable |

### SUR-051 — Goal inline conversation / assessment disclosure

- Entry/context: Goal-reading Ask dock and Read conversation.
- Gate: operations.ask for sending; saved native Goal context/source authority.
- Important states and variants: no turns; conversation collapsed/open; assessment collapsed/open; editing; pending; answer; interrupted; stop failed; saved receipt pending.
- Async boundary: POST /ask; GET /ask/:id; POST /ask/:id/cancel.
- Persistence/return: Turns, disclosure, selected quote and writing in page-memory draft Map per Goal/version. Pending native receipt stored separately.
- Source: `web/src/app/GoalConversation.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-051-01 | Read conversation / Read reply / View interrupted reply | Reveal latest relevant turn without losing Goal |
| ACT-051-02 | Suggested question | Send supplied Goal-context question |
| ACT-051-03 | Select passage / remove passage | Attach exact saved Goal passage to next question |
| ACT-051-04 | Send follow-up / Enter | Send in fixed Goal/version scope |
| ACT-051-05 | Try again | Resume interrupted native request |
| ACT-051-06 | Stop answering | Cancel native Ask request |
| ACT-051-07 | Close dock | Retain draft and return launcher |

### SUR-052 — Ask answer / visual result / earlier messages

- Entry/context: Foreground saved or completed Ask response.
- Gate: Native saved answer authorized; Ask operation not required just to read completed receipt.
- Important states and variants: quick_answer/visual_query/navigate/action/work; summary/factual citations; Goal attention/model diff; prior answers; saved reply unavailable; denied/error/pending.
- Async boundary: GET /ask/:id; GET /evidence/:id.
- Persistence/return: Saved Ask query bookmark + scoped sessionStorage IDs; earlier in-page turns and origin mapping ephemeral; output-created Goal does not redefine submitted scope.
- Source: `web/src/app/App.tsx:2820`, `web/src/app/CitedAnswer.tsx:1`, `web/src/app/AnswerGoalLinks.tsx:1`, `web/src/app/AnswerProgress.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-052-01 | Return to prior view / source / Goal | Leave answer with captured reading origin |
| ACT-052-02 | Open source citation / source list | Inspect exact answer Evidence |
| ACT-052-03 | Open affected Goal / material change | Navigate native typed result |
| ACT-052-04 | Read original message / scope / earlier messages | Expand exact request, answer limits and prior turns |
| ACT-052-05 | Continue conversation | Open inline follow-up retaining submitted conversation scope |
| ACT-052-06 | Dismiss saved answer / work | Clear saved receipt pointer without deleting native Work |

### SUR-053 — Contextual Goal explanation progress / recovery

- Entry/context: Explanation screen after explain controls.
- Gate: operations.ask; fixed Goal/version/exact selected passage.
- Important states and variants: pending; failed; stopped; answer ready; retry.
- Async boundary: POST /ask; GET /ask/:id.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/GoalExplainButton.tsx:1`, `web/src/app/App.tsx:2820`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-053-01 | Explain | Send predefined question with exact passage and Goal basis |
| ACT-053-02 | Retry explanation | Repeat/resume explanation from retained scope |
| ACT-053-03 | Return / Stop | Return to Goal or request cancellation |

### SUR-054 — Conversation report / typed navigation / proposed action receipt

- Entry/context: Ask response receipt area.
- Gate: Report current Goal basis; proposed pin requires company_write; proposed Next refresh requires next_resolve; confirmation_required.
- Important states and variants: saved_for_processing/not_saved/unconfirmed/needs_review/unavailable; proposed/confirmed; pending/error/success.
- Async boundary: POST /ask/feedback; PUT /goals/:id/home-preference; POST /goals/:id/next/resolve.
- Persistence/return: Receipt saved natively; local completion/retry feedback ephemeral. Saved report is not completed Goal progress.
- Source: `web/src/app/ConversationReceipt.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-054-01 | Read saved report | Open exact Evidence |
| ACT-054-02 | Review latest Goal | Refetch basis after conflict |
| ACT-054-03 | Retry saving update / save against current Goal | Explicit report recovery |
| ACT-054-04 | Open this Goal | Use native issued navigation |
| ACT-054-05 | Confirm proposed action | Only then execute typed pin or Next refresh |

### SUR-055 — Workflow authoring / selection / trial / reuse

- Entry/context: WorkflowReview inside Ask message receipt.
- Gate: workflow.can_author / can_continue / selection_only / can_promote; native revision + target digest; use-only case correction allowed.
- Important states and variants: drafting; needs_input; review; trial; verification; save_review; promotion; reusable; blocked; cancelled; pending_control; read denied/stale; writing revision conflict.
- Async boundary: GET /workflows/authoring/:id; POST .../commands; GET /artifacts; GET /work/context.
- Persistence/return: Private correction draft in GoalDraftProvider; pending commands/issued authoring IDs preserved by native workflow, with explicit read reconciliation; no standalone browser workflow URL.
- Source: `web/src/app/WorkflowReview.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-055-01 | Continue instruction / Find saved method / Create plan | Advance native phase |
| ACT-055-02 | Answer question | Answer current native question |
| ACT-055-03 | Change approach / case or method scope | Review explicit correction; case correction need not author method |
| ACT-055-04 | Use this example / search / select / preview / more | Read authorized exact artifact revisions into correction |
| ACT-055-05 | Run this plan | Approve trial against reviewed digest/current values |
| ACT-055-06 | Check result / finish saving / recover recorded step | Advance named native boundary |
| ACT-055-07 | Edit typed Work inputs | Submit native preparation clarification |
| ACT-055-08 | Use this version and keep correction | Explicit revision rebase |
| ACT-055-09 | Review future scope / Use method next time | Review scope change then save exact method |
| ACT-055-10 | Retry same action | Resend pending exact command |
| ACT-055-11 | Keep this one-off / Cancel teaching | Cancel method-authoring lifecycle, preserving completed trial |

### SUR-056 — Native Work receipt and controls

- Entry/context: Ask, Goal related Work, Work hub, Requests.
- Gate: Current authorized Work read + expected version; native role/allowance and wait-key validation; controls disabled for stale/denied.
- Important states and variants: queued/running/waiting/needs_attention/completed/failed/cancelled; human_decision/external_event; pending uncertain; read current/stale/denied; draft wait changed.
- Async boundary: GET /work/:id; POST /work/:id/control.
- Persistence/return: Work native durable state; reply draft page-memory keyed by Work ID + wait basis. Receipt polls queued/running/waiting every 3s; stale failures retry, denial hides contents.
- Source: `web/src/app/WorkReceipt.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-056-01 | Send reply | Reply to current human wait with exact wait_key |
| ACT-056-02 | Use draft for current question | Explicitly accept retained writing against changed wait |
| ACT-056-03 | Resume remaining allowance | Resume needs_attention using existing native allowance |
| ACT-056-04 | Update direction | Steer nonterminal Work |
| ACT-056-05 | Stop work | Cancel Work; preserve records |
| ACT-056-06 | Check recorded operation | Reconcile known pending uncertain step |
| ACT-056-07 | Retry reading Work | Restore current authority before more controls |
| ACT-056-08 | Open output / source file | Download pinned artifact revision |
| ACT-056-09 | Plan / open questions / full request / activity disclosure | Read exact native plan, checks and receipts |

### SUR-057 — Saved-answer / explanation return and recovery banners

- Entry/context: Other foreground view while saved reply exists.
- Gate: Return/dismiss completed receipt readable; retry button additionally requires canAsk in present code.
- Important states and variants: failed saved read; answer retained elsewhere; explanation pending elsewhere; returned; dismissed.
- Async boundary: GET /ask/:id.
- Persistence/return: Saved receipt pointer persists in browser recovery storage/URL; foreground return and explanation origin are page-memory.
- Source: `web/src/app/App.tsx:2082`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-057-01 | Retry saved work | Reread exact saved receipt if canAsk gate permits |
| ACT-057-02 | Return to answer / explanation | Restore retained response, focus answer and keep origin context |
| ACT-057-03 | Dismiss saved answer / work | Clear saved pointer; retain native record |

### SUR-060 — Decision workspace / confirmation / conflict recovery

- Entry/context: Modal from Home, Goal, Ask accepted owner choice.
- Gate: decision_commit + native authority binding + open status + expected version.
- Important states and variants: loading; load error; open/read-only; option chosen; confirmation; saving; committed/obsolete; 409 version conflict.
- Async boundary: GET /decisions/:id; POST /decisions/:id/commit.
- Persistence/return: Selected decision/confirmation local; committed choice durable. URL does not encode modal selection.
- Source: `web/src/app/App.tsx:3285`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-060-01 | Read decision source | Open original and preserve choice review |
| ACT-060-02 | Choose option | Select without committing; reveal outcome confirmation |
| ACT-060-03 | Cancel | Return focus to chosen option |
| ACT-060-04 | Confirm choice | Commit native option/version |
| ACT-060-05 | Refresh decision / Try again | Read latest options after failed/conflicting write |
| ACT-060-06 | Close / Escape | Return to original request |

### SUR-061 — Post-decision receipt / share handoff

- Entry/context: Banner after successful decision.
- Gate: Successful native decision commit; clipboard sharing is separate.
- Important states and variants: receipt visible; copied; copy failed.
- Async boundary: Clipboard only.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/App.tsx:2145`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-061-01 | Copy decision to share | Copy choice + next-step request; nothing sent |
| ACT-061-02 | View related Goal | Open linked Goal |
| ACT-061-03 | Dismiss receipt | Hide local feedback only |

### SUR-070 — Company updates feed

- Entry/context: ?panel=updates.
- Gate: Authorized independent company and context reads; Ask button requires ask.
- Important states and variants: loading/error/empty; goal/company/all filters; search; unread/read; mark read pending/error; loaded-only partial.
- Async boundary: GET /company/cards?limit=20; GET /company/context; POST /notifications/:id/read.
- Persistence/return: panel query URL; acknowledgement durable per principal; selected filter/search local.
- Source: `web/src/app/App.tsx:3522`, `web/src/app/GoalUpdates.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-070-01 | Search / clear / filter | Filter loaded update types and text |
| ACT-070-02 | Read full update / sources | Expand exact saved change and original |
| ACT-070-03 | Open Goal | Leave updates then open native Goal |
| ACT-070-04 | Ask about update | Compose with exact update context |
| ACT-070-05 | Mark latest read | Persist notification acknowledgement |
| ACT-070-06 | Show more / load developments / load Goal updates | Separate local reveal and native pagination |
| ACT-070-07 | Capabilities disclosure / source | Read capability scope and original |
| ACT-070-08 | Close updates | Restore underlying section |

### SUR-071 — Proposed approaches and route comparison

- Entry/context: Goal > More goal tools > Proposed approaches modal.
- Gate: route_transition + per-record allowed_actions + latest comparison/version.
- Important states and variants: list loading/error/empty; draft/accepted/rejected; review accept/reject; comparison loading/error; changed proposal; forbidden action; saving/error/success.
- Async boundary: GET /scenarios; GET /scenarios/:id/comparison; POST /scenarios/:id/accept or reject.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/App.tsx:3597`, `web/src/app/App.tsx:3790`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-071-01 | Review proposed route / Reject | Open comparison + confirmation |
| ACT-071-02 | Read current/proposed routes and affected Goals | Review native scope before action |
| ACT-071-03 | Use reviewed proposal | Explicitly accept changed version as new basis |
| ACT-071-04 | Confirm accept/reject | Transition exact native proposal; does not carry out work |
| ACT-071-05 | Refresh proposal / retry comparison | Recover failed/stale reads |
| ACT-071-06 | Cancel / Close | Return to Goal tools |

### SUR-072 — Delegated permissions and confirmation

- Entry/context: Goal > More goal tools > Delegated permissions modal.
- Gate: delegation_transition + native allowed_actions + current delegation version.
- Important states and variants: list loading/error/empty; proposed/accepted/revoked; validity disclosure; confirmation; changed authority request; saving/error/success.
- Async boundary: GET /delegations; POST /delegations/:id/accept or revoke.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/App.tsx:3678`, `web/src/app/App.tsx:3790`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-072-01 | Read validity | Inspect start/end dates and recorded people/Goals |
| ACT-072-02 | Accept / Revoke | Select exact transition and show consequence |
| ACT-072-03 | Use latest request | Rebase confirmation to changed native version |
| ACT-072-04 | Confirm transition | Persist native authority transition |
| ACT-072-05 | Refresh authority request | Recover failed/conflicting write |
| ACT-072-06 | Cancel / Close | Return to Goal tools |

### SUR-080 — Original-source drawer / search / selected passage

- Entry/context: Overlay from any Evidence citation.
- Gate: GET reauthorizes exact Evidence under current session; Ask actions require ask.
- Important states and variants: opening; error; 403 unavailable; ready; search match/no match; passage selected; metadata/exact text disclosed.
- Async boundary: GET /evidence/:id.
- Persistence/return: Source Ask origin stores source ID/context/search/scroll/base route/Goal and protected-review state in page memory; source contents are not write authority.
- Source: `web/src/app/App.tsx:4050`, `web/src/app/SourceReading.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-080-01 | Find in source | Show matching exact paragraphs and count; no match offers shorter phrase |
| ACT-080-02 | Select source text by pointer or keyboard | Capture exact excerpt for Ask |
| ACT-080-03 | Read exact original / source details / claim | Inspect bytes, date, locator and cited claim |
| ACT-080-04 | Ask about passage / source | Capture source search+scroll+origin; close source and open context composer |
| ACT-080-05 | Try again | Refetch failed authorized original |
| ACT-080-06 | Close / backdrop / Escape | Return focus and preserved originating review |

### SUR-081 — Cited-answer source selector and linked Goals

- Entry/context: Shared factual answer renderer.
- Gate: Only emitted citation IDs/current authorized sources; affected-Goal links not causal inference.
- Important states and variants: single source; multiple sources; source menu expanded; context explanation; Goal links.
- Async boundary: GET /evidence/:id.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/CitedAnswer.tsx:1`, `web/src/app/AnswerGoalLinks.tsx:1`, `web/src/app/GoalImpactLinks.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-081-01 | Single citation | Open exact original |
| ACT-081-02 | Multiple sources disclosure | Choose exact citation instead of fabricating one source |
| ACT-081-03 | Open related Goal | Follow recorded support/relationship |

### SUR-090 — Work hub / picker / filtering

- Entry/context: ?view=work[&work=:id].
- Gate: operations.work to mount; GET /work/context authoritative actor/provider/workspaces.
- Important states and variants: loading; error; empty; status filter; ready; more page; selected deep link; read revoked.
- Async boundary: GET /work/context; GET /work?status=&cursor=; GET /work/tools; GET /work/:id.
- Persistence/return: Mounted after first visit and hidden across navigation, keyed by actor; identity/access clears private Work state. Selection URL backed; local filters are not.
- Source: `web/src/app/WorkHub.tsx:40`, `web/src/app/WorkHub.tsx:642`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-090-01 | Ask Fyralis to do work | Compose new request or selected native Work context |
| ACT-090-02 | Refresh / status filter | Reload list/context/tool choices |
| ACT-090-03 | Choose recorded Work | Set selected Work URL, focus native receipt |
| ACT-090-04 | Load more Work | Append native cursor page |
| ACT-090-05 | Read selected job | Render shared WorkReceipt |

### SUR-091 — Work files / artifacts / preview / download

- Entry/context: Work Files section.
- Gate: Authorized workspace/artifact revision; selected Work output/source/reference roles.
- Important states and variants: outputs/sources/referenced/all; files loading/error; empty; preview open; more text; download.
- Async boundary: GET /artifacts?resource_id=&offset=; GET /artifacts/:resource/:artifact?revision=&offset=; GET ...&download=1.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/WorkHub.tsx:776`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-091-01 | Select workspace / file lens | Choose authorized workspace and outputs/source/references/all files |
| ACT-091-02 | Reload / more files | Page native artifact index |
| ACT-091-03 | Preview file / more text | Read exact revision with bounded text pages |
| ACT-091-04 | Download file | Download pinned revision |
| ACT-091-05 | Close preview | Return file list |

### SUR-092 — Upload original file / exact retry

- Entry/context: Work Files or human Work reply input.
- Gate: operations.work; workspace from Work context; max 16 MiB; expected revision from head.
- Important states and variants: no workspace; selecting; uploading; saved; validation error; unconfirmed pending; same upload retry.
- Async boundary: GET /artifacts/:resource/:filename; POST /artifacts.
- Persistence/return: PendingUpload component-memory; upload is native artifact save separate from sending Work reply.
- Source: `web/src/app/WorkHub.tsx:374`, `web/src/app/WorkHub.tsx:590`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-092-01 | Select file | Validate size, read current head, construct exact upload identity/revision |
| ACT-092-02 | Upload success | Add exact artifact to visible file set; no Work continuation |
| ACT-092-03 | Retry same file upload | Resend original pending body rather than new upload |

### SUR-093 — Teaching/import existing walkthrough

- Entry/context: Work > Teach Fyralis or import a walkthrough.
- Gate: Work context current; walkthrough references exact artifacts/tool effects; no autonomous recording inference.
- Important states and variants: collapsed; advanced import; recording; stopped; narration editing; saving; saved Evidence; capture failed/pending.
- Async boundary: POST /demonstrations/capture; GET /work/:id.
- Persistence/return: Recording fields and pending capture component-memory while mounted; saved demonstration native Evidence.
- Source: `web/src/app/WorkHub.tsx:501`, `web/src/app/WorkHub.tsx:909`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-093-01 | Teach by conversation | Open contextual Ask |
| ACT-093-02 | Start recording | Remember initial artifact/tool references in local capture |
| ACT-093-03 | Stop capture | Read native job and collect completed action references |
| ACT-093-04 | Select files; scope/action/rationale/narration | Attribute exact demonstration and meaning |
| ACT-093-05 | Correct earlier demonstration | Supply prior Evidence + correction |
| ACT-093-06 | Save walkthrough | Save native demonstration Evidence |
| ACT-093-07 | Retry same capture | Reuse exact pending body |
| ACT-093-08 | Start another recording | Reset local capture after accepted save |

### SUR-094 — Method/result comparison

- Entry/context: Work > Advanced tools & comparisons.
- Gate: improvement_available + native configured evaluation ID / source access.
- Important states and variants: not configured; editing ID; loading; proposal/adopted_unmeasured/observed_on_cases/no_observed_improvement/unknown; error; source open.
- Async boundary: GET /work/improvements/:id; GET /evidence/:id.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/WorkHub.tsx:1111`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-094-01 | Load comparison | Read installed comparison; no evaluation computation claimed |
| ACT-094-02 | Read comparison source | Open source inline |
| ACT-094-03 | Close source | Return comparison |

### SUR-095 — Advanced available-tool invocation

- Entry/context: Work > Advanced tools > Available tools.
- Gate: Native tool qualification/version/resources; Work context + arguments checked server-side.
- Important states and variants: choose tool; schema disclosed; JSON editing; invoking; completed/rejected/uncertain; pending retry/reconcile; error.
- Async boundary: POST /work/tools/invoke.
- Persistence/return: Pending invocation and exact arguments remain in mounted Work hub; no fresh arbitrary invocation on uncertainty retry.
- Source: `web/src/app/WorkHub.tsx:450`, `web/src/app/WorkHub.tsx:1196`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-095-01 | Choose tool | Read tool effect/description and schemas |
| ACT-095-02 | Edit accepted arguments | Enter native JSON proposal |
| ACT-095-03 | Run tool | Invoke exact installed tool/version |
| ACT-095-04 | Retry same invocation / Check uncertain operation | Reuse pending command; reconcile known uncertainty |
| ACT-095-05 | Read result | Render native output/feedback |

### SUR-100 — Requests provider / list / dirty-switch guard

- Entry/context: ?view=requests.
- Gate: operations.capability_requests to mount; allowed provider options; native roles from current list/detail.
- Important states and variants: loading/error/empty; provider selected; request selected; new request; unsaved changes; pending command; recovery.
- Async boundary: GET /capability-requests?provider_object_id=; GET /capabilities?provider_object_id=; GET /capability-requests/:id.
- Persistence/return: Mounted across navigation, keyed by actor; dirty-form tracking + beforeunload guard; exact pending operation sessionStorage per actor.
- Source: `web/src/app/CapabilityRequests.tsx:60`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-100-01 | Change provider / request / New request | Navigate immediately or show dirty-write guard |
| ACT-100-02 | Keep editing | Cancel navigation and focus last input |
| ACT-100-03 | Discard changes and switch | Explicitly discard local tracked form changes |
| ACT-100-04 | Reload records / retry loading | Refetch list/detail/catalogue |
| ACT-100-05 | Retry saved command | Resend exact pending request identity/payload/version |

### SUR-101 — Request terms create / review / create result

- Entry/context: New request; may carry Goal-prepared context.
- Gate: Current list roles includes request; current capability active; no pending operation.
- Important states and variants: terms editing; required field invalid; review; access lost; creating; created/no commitment; error.
- Async boundary: POST /capability-requests.
- Persistence/return: Uncontrolled form retained while mounted; requestReview stores typed terms; prepared Goal identity/specification retained; creation result native durable.
- Source: `web/src/app/CapabilityRequests.tsx:519`, `web/src/app/CapabilityRequests.tsx:1254`, `web/src/app/CapabilityRequests.tsx:34`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-101-01 | Choose capability / outcome / quantity/unit / delivery details | Enter request terms; capability reviewed separately |
| ACT-101-02 | Review request | Reveal full exact terms before creation |
| ACT-101-03 | Edit request | Return retained form and focus outcome |
| ACT-101-04 | Create request | Create native request only; no delivery commitment |
| ACT-101-05 | Return to Goal | Open originating native Goal from prepared request |
| ACT-101-06 | Check access again | Refresh current requester role |

### SUR-102 — Request assessment / human question / term revision

- Entry/context: Selected Request assessment region.
- Gate: plan role assesses; answer only named recipient and nonterminal; requester with request role may revise before commitment.
- Important states and variants: unassessed; needs_information; assessment/human question; answering; ready; revise terms; saving/error.
- Async boundary: POST /capability-requests/:id/assess; POST .../answer; POST .../commands(action=revise).
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/CapabilityRequests.tsx:642`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-102-01 | Assess current request | Run native assessment |
| ACT-102-02 | Submit answer and reassess | Save named recipient answer then assess |
| ACT-102-03 | Revise request terms | Save new exact terms before commitment |

### SUR-103 — Human request commitment

- Entry/context: Request > Commit to delivery.
- Gate: plan role + nonterminal ready/needs_reconfirmation/committed + assessment.
- Important states and variants: commit editing; required source/resource/date; saving; committed; error/conflict.
- Async boundary: POST /capability-requests/:id/commands(action=commit).
- Persistence/return: Native persistent commitment; interface explicitly leaves real stock sufficiency and reservation truth with planner.
- Source: `web/src/app/CapabilityRequests.tsx:742`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-103-01 | Choose real reservation, source, resources and promised date | Provide explicit human stock/resource commitment |
| ACT-103-02 | Confirm human commitment | Save exact assessment/capability/source/resource-bound commitment |

### SUR-104 — Request Work preparation / start / fulfillment

- Entry/context: Request execution region.
- Gate: execute starts committed/fulfillment; plan gathers missing info; native work_available; typed preparation inputs still validate authority.
- Important states and variants: committed/in_progress/needs_information; preparing; needs_clarification/denied/unavailable; native Work; captured original available.
- Async boundary: POST /capability-requests/:id/commands(action=start); POST .../work; GET .../work-evidence; POST .../work-learn.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/CapabilityRequests.tsx:826`, `web/src/app/PreparationFields.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-104-01 | Record Work started | Transition committed request to in_progress |
| ACT-104-02 | Gather missing information | Prepare gap Work |
| ACT-104-03 | Execute committed request | Prepare fulfillment Work |
| ACT-104-04 | Supply named Work inputs / continue | Correct typed native case binding |
| ACT-104-05 | Refresh Work and answers | Refetch current Request detail |
| ACT-104-06 | Read captured original | Open exact Work Evidence |
| ACT-104-07 | Learn and reassess request | Ingest selected captured native Work Evidence |

### SUR-105 — Cumulative delivery report / correction

- Entry/context: Selected Request delivery section.
- Gate: execute role + in_progress/awaiting_acceptance.
- Important states and variants: editing; partial/completed report; correct earlier report; saving; saved; error.
- Async boundary: POST /capability-requests/:id/commands(action=report).
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/CapabilityRequests.tsx:948`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-105-01 | Enter cumulative quantity/date/report/completed | Describe observed delivery |
| ACT-105-02 | Correct prior report | Bind correction to exact prior report Evidence |
| ACT-105-03 | Save delivery report | Persist cumulative attributed delivery report |

### SUR-106 — Exact delivery acceptance / rework

- Entry/context: Request awaiting_acceptance.
- Gate: accept role + awaiting_acceptance + exact report; plan/requester have limited exception rights.
- Important states and variants: criteria unchecked/checked; destination/specification confirmed; acceptance saving; fulfilled; rework/cancel/fail.
- Async boundary: POST /capability-requests/:id/commands(action=accept/reject/cancel/fail).
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/CapabilityRequests.tsx:1000`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-106-01 | Confirm each acceptance criterion / destination / specification | Prepare human acceptance for exact current report |
| ACT-106-02 | Accept exact delivery report | Persist acceptance; terminal fulfilled |
| ACT-106-03 | Choose exception / give reason | Select state-eligible rework, failure or cancellation |
| ACT-106-04 | Submit named exception | Record exception and reason; native gate controls legal transition |

### SUR-107 — Request attributed notes / learning / originals / history

- Entry/context: Selected Request supporting records.
- Gate: Any native role may add attributed note; plan may learn; authorized evidence scoped to Request.
- Important states and variants: note editing; saved; learn pending; history ready/error; original open; terminal records readable.
- Async boundary: POST /capability-requests/:id/commands(action=note); POST .../learn; GET .../evidence; GET .../history.
- Persistence/return: Ephemeral component state unless otherwise noted
- Source: `web/src/app/CapabilityRequests.tsx:1106`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-107-01 | Save attributed information | Record text, source/person reference and observed date |
| ACT-107-02 | Select evidence and reassess | Ingest Request Evidence with attribution |
| ACT-107-03 | Read original / version history | Fetch exact authorized Request records |
| ACT-107-04 | Close source | Return current Request |

### SUR-120 — Synthetic audit controls

- Entry/context: Separate synthetic preview entrypoint.
- Gate: Fictional Rook; fetch intercepted locally; no requests fall through.
- Important states and variants: starting; personal read failure; incomplete coverage; later resolution; decision changed; next report save failure; slow/normal; reset.
- Async boundary: Local createPreviewApi state only.
- Persistence/return: Fixture state in memory; reset clears current synthetic session/records. Not production controls.
- Source: `web/src/preview/main.tsx:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-120-01 | Fail personal / restore reads | Inject persistent personal error or allow product retry |
| ACT-120-02 | Incomplete / restore coverage | Change fictional personal coverage |
| ACT-120-03 | Later Acme resolution | Advance fixture evidence |
| ACT-120-04 | Change decision during review | Inject optimistic version conflict |
| ACT-120-05 | Fail next report save | Inject one expected save failure |
| ACT-120-06 | Slow / normal reads | Set 3000ms / 250ms response delay |
| ACT-120-07 | Reset entire demo | Navigate to pathname and reload authored data |

### SUR-130 — Separate Goal landscape overview / selection

- Entry/context: Prototype /?goal=:savedKey.
- Gate: Pinned read-only snapshot; native source allowlist; viewer tenant/person from snapshot.
- Important states and variants: snapshot loading/failure; four saved Goal choices; current/stale/closed; native check selected; phone detail; local addition selected.
- Async boundary: GET /snapshot.json.
- Persistence/return: goal query is prototype key, not production canonical Goal ID. Selection/Ask/follow-up memory scoped per saved Goal; additions durable in localStorage.
- Source: `web/src/prototypes/goal-landscape/prototype.tsx:108`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-130-01 | Choose saved Goal | Push prototype goal key, reset reading subview, keep per-Goal drafts |
| ACT-130-02 | Select requirement / personal request | Open exact saved condition in shared reader |
| ACT-130-03 | How we know | Open full saved assessment and original scope |
| ACT-130-04 | Back through saved Goal link | Return to originating local addition |
| ACT-130-05 | Removed additions / Restore | Restore exact local archived record if parent/leaf invariants hold |

### SUR-131 — Prototype original-source reader

- Entry/context: Prototype check / How we know / saved suggestion.
- Gate: GET only; source ID must be in snapshot allowlist.
- Important states and variants: loading; source error; source ready; find match/no match.
- Async boundary: GET /api/evidence/:id.
- Persistence/return: Page-memory source origin/search/focus; existing company sources unchanged.
- Source: `web/src/prototypes/goal-landscape/prototype.tsx:1000`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-131-01 | Read source | Open full exact original with captured origin and scroll |
| ACT-131-02 | Find in source | Search exact paragraphs via shared SourceFinder |
| ACT-131-03 | Try source again | Repeat authorized read |
| ACT-131-04 | Back to check / How we know / suggestion | Restore source opener and reading position |

### SUR-132 — Prototype wording / review / local save

- Entry/context: Add something missing.
- Gate: Browser-local tenant/person/canonical Goal scope; local revision checked; never native write.
- Important states and variants: write; validation; review; required/helpful; requirement/goal/action; existing Goal link/local draft; save failure; revision conflict; saved.
- Async boundary: No native write; localStorage only.
- Persistence/return: Dedicated localStorage document with stable IDs/history/parents, scoped tenant+person; final write validates loops/action leaves and exact native attachment basis.
- Source: `web/src/prototypes/goal-landscape/AdditionEditor.tsx:15`, `web/src/prototypes/goal-landscape/prototype.tsx:350`, `web/src/prototypes/goal-landscape/additions.ts:1`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-132-01 | Write what else matters | Keep exact natural wording before classifying |
| ACT-132-02 | Review addition | Choose Requirement / Supporting goal / Action |
| ACT-132-03 | Choose required/helpful / linked Goal / placement | Review semantic role and explicit attachment |
| ACT-132-04 | Edit wording | Return to write preserving all fields |
| ACT-132-05 | Save addition / save changes | Validate final local document and expected revision before localStorage success |
| ACT-132-06 | Keep for later / Back | Retain local draft |
| ACT-132-07 | Retry saved additions | Reload/rebase only dirty local drafts after storage/conflict error |

### SUR-133 — Prototype saved local addition detail / history / archive

- Entry/context: Selected local row in same reader.
- Gate: Current browser-local record; native links remain read-only.
- Important states and variants: requirement; supporting goal linked/unavailable/local draft; action leaf; children; earlier wording; archived.
- Async boundary: localStorage only.
- Persistence/return: Archive/restore preserves IDs/history/relationships; linked native Goal may be unavailable and requires explicit relinking.
- Source: `web/src/prototypes/goal-landscape/AdditionEditor.tsx:246`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-133-01 | Open child / linked Goal | Navigate same reader or actual saved linked Goal with return |
| ACT-133-02 | Add supporting work / add to Goal draft | Create nested local draft under allowed parent |
| ACT-133-03 | Edit addition | Review exact existing stable item |
| ACT-133-04 | Remove from Goal | Archive exact local record without deletion |
| ACT-133-05 | Earlier wording | Read retained history |
| ACT-133-06 | Back | Return requirements or parent |

### SUR-134 — Prototype follow-up and Ask drafts

- Entry/context: Prototype reader lower dock.
- Gate: Preview read-only; no Ask/model route or company command.
- Important states and variants: check draft closed/open; edited; Ask closed/open; draft kept across detours.
- Async boundary: None.
- Persistence/return: Ask/follow-up writing page-memory; no Send is exposed; typed writing is not a native request.
- Source: `web/src/prototypes/goal-landscape/prototype.tsx:1106`.

| Action ID | Trigger | Implemented result |
| --- | --- | --- |
| ACT-134-01 | Draft follow-up / close draft | Private check-scoped message editing only |
| ACT-134-02 | Ask Fyralis / Cmd+K | Focus preview Ask draft |
| ACT-134-03 | Close Ask / Escape | Retain per-Goal writing and return focus |

## Cross-feature context graph

```mermaid
flowchart LR
  Home[Home action / decision queue] --> Goal[Goal + exact check]
  Company[Company goals + browse state] --> Goal
  Goal --> Source[Authorized original source]
  Source --> Ask[Scoped Ask / saved answer]
  Ask --> Source
  Ask --> Goal
  Goal --> Follow[Private follow-up]
  Follow --> Request[Reviewed Work request]
  Goal --> Next[Review exact Next]
  Next --> Goal
  Next --> Decision[Decision + choice confirmation]
  Decision --> Receipt[Saved choice + share receipt]
  Ask --> Workflow[Method review / input correction]
  Workflow --> Work[Native Work receipt]
  Goal --> Work
  Request --> Work
  Work --> Files[Outputs / source files]
  Updates[Company updates] --> Goal
  Updates --> Source
  Updates --> Ask
  Drafts[Unsent writing] --> Follow
  Drafts --> Ask
  Drafts --> Workflow
  Drafts --> Work
```

Important context-carrying edges are also in `cross_feature_transitions` in the JSON. The graph summarizes intended implemented composition; an edge is not a runtime success claim. In particular, a private copied message is not delivered Work; a Request is not a delivery commitment; a selected method is not native Work issuance; an adopted recommendation is not execution; a saved report is not reassessment; met checks do not close a Goal.

## State-space and asynchronous boundaries

The JSON `state_models` separates finite enums from unbounded dimensions. Finite control branches can be transition-tested exhaustively only after choosing actual native preconditions. The product-wide cross-product of record identities, permissions, assessment versions, timestamps, content, model output, tool effects, viewport geometry and asynchronous ordering is not finite in a practical audit. Use transition pairs and risk-weighted sequences across these boundaries:

1. **Read currentness:** `readResult` suppresses errored cached product detail; native Work additionally distinguishes current/stale/denied. Current-source permission loss differs from network failure and from empty results.
2. **Background reads and pagination:** Company directory/progress pages and updates/context pages are separate. Local reveal controls can precede fetching additional records. Group/blocked/verification filters are loaded-only and cannot assert company-wide absence from a partial page.
3. **Ask continuation:** Send captures selected Goal/Work/source scope. Navigation while pending can defer foreground takeover; saved answers and pending receipts survive through different mechanisms. Cancellation is a request and may not stop an in-flight inference. Completed saved reads and permission to generate are distinct.
4. **Corrections:** Clarification/outcome/Goal editor/Workflow/Work each bind writing to different native revisions or wait keys. Explicit rebase retains writing; it is not silent permission to use stale evidence or spend more allowance.
5. **Native execution:** Workflow phases, Goal launch and Request execution share typed preparation feedback (`needs_clarification`, `denied`, `unavailable`) and `PreparationFields` scalar/list/boolean input contract. Actual Work must have its own issued identity and independent effect/readback boundary.
6. **Ambiguous writes:** Requests persist exact pending operation in sessionStorage and offer same-command retry. Work upload/tool/capture and Goal launch use their own pending-body/recovery paths. Do not assume one recovery mechanism covers all features.
7. **Identity changes:** Session cookie/profile, response context, query/mutation cache, page-memory draft provider, Ask recovery pointers and mounted Work/Requests state all participate. Role loss while a form is open and relogin as another principal sharing a Person require separate probes.
8. **Prototype persistence:** New additions are validated localStorage documents with expected revision, stable IDs, parents, archive/history and explicit native attachment basis. Ask/follow-up writing retains a page-memory lifetime. Cross-tab storage conflict and unavailable linked native Goal are separate states from ordinary local save.

Request `status` and some result statuses are typed as general strings. The source branches enumerated here are not asserted to be the complete backend enum. No unreachable-state or dead-end verdict follows merely from an unrendered branch. Candidate recovery/route ambiguities must be tested or reported as source-supported inference.

## Runtime handoff and residual unknowns

- **PROBE-01** (SUR-001, SUR-002, SUR-005): Same-person session expiry then wrong/correct login; different-person cancel then explicit discard; verify exact writing and cached source/Work isolation.
- **PROBE-02** (SUR-010, SUR-011, SUR-020, SUR-030): Home exact check/decision → Goal → source → return; catalogue search/filter/pagination → Goal → Back/reload; direct unavailable Goal and view=decisions URL.
- **PROBE-03** (SUR-031, SUR-033, SUR-080): Phone select lower check → read full detail without dock obstruction; type draft → source/search → return → another Goal → return; clipboard rejection then manual copy.
- **PROBE-04** (SUR-050, SUR-051, SUR-052): Type while prior reply pending; navigate away before completion; new scope draft; return saved answer; stop failure; reload pending vs completed receipt. Use synthetic Ask only unless authorized.
- **PROBE-05** (SUR-035, SUR-036, SUR-060): Synthetic save failure then corrected success; decision version changes during confirmation; keep report after assessment change; independent Decision still reachable when Goal Focus fails.
- **PROBE-06** (SUR-055, SUR-056): Provider-free workflow needs_input→case correction→review→trial→verification→save review; stale/denied reads disable control; Work wait-key changes preserve but require explicit draft reuse.
- **PROBE-07** (SUR-090, SUR-091, SUR-092, SUR-093, SUR-095): Synthetic Work list/deep-link→output preview/download→source file→upload revision conflict→same-body retry; recording stop/save; invalid JSON correction; uncertain invocation reconcile.
- **PROBE-08** (SUR-100, SUR-101, SUR-102, SUR-103, SUR-104, SUR-105, SUR-106): Disposable four-role Request lifecycle; loss of request/plan/execute/accept role at each open form; dirty provider switch; preparation clarification vs denied vs unavailable; saved command after lost response.
- **PROBE-09** (SUR-071, SUR-072): Approach/delegation review→source→return; current version/action changes while confirmation open; correction then exact transition in fictional fixture.
- **PROBE-10** (SUR-130, SUR-131, SUR-132, SUR-133, SUR-134): Prototype every saved check + local create/edit/archive/restore + cross-tab local revision conflict + storage quota/error + linked Goal unavailable; keyboard and phone source/Ask return.
- **PROBE-11** (SUR-057): Completed saved-read error recovery button is gated by !canAsk although completed saved reads are allowed with Ask disabled. Confirm read-only transient-failure recovery.

The route/role/state inventory should drive the primary audit's coverage matrix. Routes hidden by current read-only profile are **inventoried and inaccessible for that profile**, not passed. Work, Request, workflow, generation and transition paths need provider-free fictional fixtures before interaction. Prototype and historical demo coverage must stay separate from production. Geometry, keyboard tab order, screen-reader names, focus restoration, reduced motion, touch keyboard overlap, live console/network behavior and real request timing require actual browser evidence.

Source-only review flagged two specific probe candidates: saved-work retry is additionally gated by `canAsk` (`App.tsx:2089-2093`) even in the completed-read recovery banner, and unknown `view=decisions` is not explicitly redirected to the canonical `home=decisions` filter (`state/ui.ts:3-23`). These are qualified hypotheses about recovery/legacy expectations until the primary audit establishes user-visible impact.

Current documentation consulted for intent and recorded boundaries: `web/PRODUCT.md`; `docs/learnings/current.md`; `docs/plans/fyralis-frontend-full-ux.md`; `docs/plans/founder-frontend-flow-20261014.md`; `docs/plans/unified-release-individual-access-20261106.md`; `docs/plans/work-contract-repair-20261108.md`; linked current reports for release/access, Work contract repair and Goal additions. The actual current source/typed contract wins when historical prose differs. No historical test or browser pass has been transferred to this snapshot by this inventory.

## Inventory validation

The JSON parses; semantic/action/element IDs are unique, all referenced action and interaction IDs resolve, every extracted current interaction source expression maps to a named surface, and each recorded source line falls within the captured file. Source hashes are rechecked in the scoped audit verification. These checks establish inventory integrity only. Application functionality, transition success, visual/accessibility quality, model behavior and production operation remain independent claims.

## Pass-1 addition — separate trial source onboarding domain

A root-level coverage challenge found a genuine browser domain outside the React import closures. `scripts/run_trial_onboarding.py:26-160` launches `TrialOnboardingWebApp`; `scripts/README.md:160` classifies it as explicit qualification/research. The optional disposable operator journey is described in `docs/runbooks/slack-notion-source-trial-v1.md:35-92`. It is separate from the founder product/session, and its availability in a real company has not been established by this audit. It must not be hidden behind an unqualified “no onboarding UI exists” statement.

This adds **SUR-150–152 / ACT-150–152**, seven distinct route paths and **six Python HTML interactive source expressions**, counted separately from the unchanged 662 React expressions. The total semantic register is now 60 surfaces / 306 action groups. The JSON `additional_browser_domains` carries exact control lines and source hashes.

| Surface | Routes / controls | Native states and gates | Unverified boundary |
| --- | --- | --- | --- |
| SUR-150 operator bootstrap | `GET /?access=…` → clean `/`; `/healthz` | One-use operator token, Secure/HttpOnly/SameSite cookie; unauthenticated/invalid/reused 401, success 303 | Real bootstrap/session/restart; no current founder login or role map applies |
| SUR-151 source connection | Connect Slack `/oauth/slack/start`; Connect Notion `/oauth/notion/start`; respective `/callback?state=&code=` | Operator-authenticated start, provider-bound OAuth state, consent/denial, exchange/discovery, plain400 callback failure, successful303 home return | External OAuth/provider consent, credentials, inventory discovery and error correction all unexecuted |
| SUR-152 resource selection | Form `POST /selection`; repeated Slack conversation and Notion page checkboxes; Save disabled trial configuration | Exact Origin/form content/size bounds; connected/disconnected inventory; at least one discovered resource; native save creates disabled config files then303 | Native validation→correction→save and resulting file persistence/reload unexecuted |

Native HTML is generated at `src/fyralis/app/trial_onboarding_http.py:173-205`: two connection anchors, one form, two repeated checkbox templates and one submit button. Source labels, counts and checkbox instances depend on discovered resources; six source templates are not six possible runtime controls. Native save errors are plain responses, and successful save redirects to a rebuilt discovery page without a visible configuration path/receipt or prechecked persisted selection. Those are source observations, not runtime usability verdicts.

### Safe isolated visual copy

[onboarding-preview.html](evidence/onboarding-preview.html) is generated by [render-onboarding-preview.py](scripts/render-onboarding-preview.py) using the actual native `_home` formatter and a fictional in-memory snapshot. It constructs no operator host, OAuth coordinator, connector, secret store or configuration writer. Source hashes are embedded in the HTML comment and in the JSON. OAuth hrefs and the native form target are rewritten **only in this labelled audit copy** to a same-document blocked-action notice; a CSP blocks network connections/form dispatch. The native absence of viewport metadata is preserved. The audit banner/status/title and blocked-action script are additional audit scaffolding. Checkbox/layout/keyboard inspection of this copy cannot prove native login, OAuth, form submission, configuration persistence, recovery or real resource access. No browser inspection is claimed by the inventory agent.

The installed product also exposes operator CLI/API workflows (`README.md:26`; `scripts/run_current.py:32-50`; authority binding API at `src/fyralis/app/authority_binding_http.py:30-86`). These are user-facing operational interfaces, but they are not hidden `/admin` or `/knowledge` browser routes. Founder N/S/E observations do not qualify their command-line usability, source onboarding, capture/ingestion, deployment or backend lifecycle. See the coverage challenge for the explicit scoping decision and remaining operational-user gap.

## ONB-P01 — Post-save selection readback, narrowly executed

The newly discovered unchecked-form question was probed through **actual `TrialOnboardingWebApp.handle` and `TrialOnboardingService.save_selection`/typed builders**, using fictional typed discovery records and replacing only the private configuration writer with an in-memory capture. No operator HTTP server, provider/OAuth call, secret store, DB or real installation-configuration file was used. [Rerunnable script](scripts/probe-onboarding-selection.py), [exact sequence/config payloads](evidence/onboarding-selection-probe.json), [before HTML](evidence/onboarding-selection-before.native.html), [after HTML](evidence/onboarding-selection-after.native.html).

The valid selected Slack subset and Notion page produce `POST /selection`303 and both exact typed `enabled:false` configuration payloads in the fake store. The redirect and revisit return200 with **byte-identical HTML to before save**, all three generated checkbox instances unchecked and no completion/selected-subset receipt. An empty resubmit produces400 without changing the captured configurations; explicitly selecting the original subset again succeeds303. This executes the positive native service path and one bounded correction, while filesystem durability, external OAuth, actual HTTP/cookie transport and browser post-submit behavior remain unqualified.

The actual store writer (`source_onboarding.py:151-155`) is deliberately idempotent/write-once: identical bytes are accepted; a different existing payload is rejected. The optional trial runbook instructs stopping after selection. Therefore this observation establishes **missing completion/readback feedback**, not lost saved configuration, unauthorized activation or a requirement for editable settings. SUR-150/152 and the corresponding handler actions now carry this exact coverage tier in JSON; SUR-151 external OAuth remains unexecuted. [Qualified finding and intent counterevidence](reviews/onboarding-findings.md).
