# Product–core integration audit — 2026-10-17

## Finding

The product and core are connected for basic saved reads, cited answers and several governed
commands. They do **not yet form a complete founder workflow**: know where I am needed, understand
why, act, and see whether that action helped. The largest gaps are between existing subsystems,
alongside insufficient real saved assessments. A richer synthetic screen does not establish that
the real company pipeline supplies its content.

This is an audit, not a repair or a request to spend model calls. Shared-blocker understanding and
durable handoff tracking are explicitly deferred. No application code, contracts, migrations,
runtime settings, company records, allowances or human pauses were changed.

### Most consequential findings

1. **Personal Home has almost none of the real inputs it needs.** Alpen has assessments for one
   goal, zero saved personal interventions and zero typed decision requests. Empty attention is
   therefore a coverage result, not proof that Simanta has nothing to do.
2. **The UI can remain stale after the backend changes.** Its change signal follows Goal revisions,
   but assessments, decisions, routes and delegations have their own records. Local cache updates
   also miss dependent screens.
3. **Useful State understanding is disconnected from the normal frontend read.** Cards deliberately
   omit State changes and capabilities; UI sections still consume those fields. Full reads exist,
   but are too expensive to substitute indiscriminately.
4. **Ask and Home do not use the same meaning of attention.** Ask's saved attention shortcut only
   examines the first 20 catalog goals; normal answers are not given the configured Person identity.
5. **Feedback does not complete the loop.** Decision commits remain separate from assessment input;
   existing clarification and outcome-observation commands have no UI. Outcome rendering shows
   processing completion while hiding the actual conclusion about goal progress.

## Scope and evidence

Requirement: audit the founder journey through frontend consumers, browser transport, core
producers, persistence, update/recovery paths and the actual serving process. Distinguish missing
capability, missing connection, incorrect meaning, incomplete data and deployment/proof limits.

Inspected the current React shell/client/hooks, product projections and Ask, Goal/Gap/Next/outcome
services and HTTP routes, decision/authority/scenario/delegation paths, State and graph reads,
runtime composition and maintenance entrypoints, the real preview wrapper, and the synthetic API.
Reviewed earlier product/SSE qualification, cards/read-latency decisions and founder refinement
proofs. This does not requalify every core algorithm, migration or source adapter.

Evidence levels used below:

- **Live read:** actual 5176 HTTP and read-only PostgreSQL; no Ask or company commands.
- **Native controlled:** real services/HTTP/persistence in disposable test databases, with scripted
  providers. Successful workflows include route conflict → correction → acceptance, decision
  commit, assessment maintenance and outcome evaluation/replay.
- **Client controlled:** actual frontend client and mutation/event callbacks with query-cache
  instrumentation. This is not a browser rendering or timing test.
- **Inspection:** current producer/consumer/composition code. Explicitly separate from execution.

### Actual environments

| Surface | Observed state | What it proves |
| --- | --- | --- |
| Current checkout | HEAD `78e1045459685251a01344c5b675e7c66ec3793c` plus pre-existing dirty work | Audit applies to these current files, not HEAD alone |
| Real preview, 5176 | Frozen backend, PID 54830, `fyralis_goal_brief_live_20261013_02`, configured Simanta Person | Actual saved-data reads and host restrictions |
| Frozen backend comparison | All 256 compared Python files match current source, including the serving script | No drift found in that executable Python closure; not a dependency/environment equivalence claim |
| Real static frontend | Older published bundle; lacks latest “Return to answer” and “Checks met” markers | Latest synthetic-only refinements are not all published to 5176; prior work deliberately preserved it |
| Synthetic preview, 5187 | Current App/client with nine authored Rook goals and intercepted requests | Authored interaction demonstration, not native data production |

### Real Alpen readiness

| Saved record/read | Observed result |
| --- | --- |
| Current Goal records | 154 declared + 1,351 inferred with `active` status; another 24 closed |
| Goal assessment coverage | 3 assessments, **all for the same audit goal**; 1 saved current view |
| Personal interventions in those assessments | 0 |
| Personal endpoint | Configured, 0 core items, no current released rank view |
| Typed decisions / authority bindings | 0 / 0 |
| Expectations / outcome assessments | 0 / 0 |
| Connections / Goal relations / routes / child origins | 0 / 0 / 0 / 0 |
| Scenarios / delegations | 0 / 0 |
| Assessment refresh records | 3 completed, 2 failed, 1 pending |
| Next records | 1 completed, 2 failed |

“Active” is a record status, not verification that all 1,505 records represent meaningful ongoing
company goals. The earlier goal-selection and historical participation issues remain material.
There is also undispatched maintenance work. Its presence does not authorize resuming a paused
campaign or establish that an intentionally inactive worker is malfunctioning.

## Journey coverage matrix

| Founder interaction | Core/native path | Current frontend/host connection | Result |
| --- | --- | --- | --- |
| Sign in as a person | Browser session + host principal/actor policy | Works for configured single operator | No end-user multi-person identity/onboarding contract |
| See where I am needed | Personal projection + saved Gap interventions + optional personal ranking | Home consumes supported actor-specific guidance | Real input coverage absent; F1 |
| See outstanding decisions | Decision service + authority-filtered waiting queue | List/detail/commit connected | No ordinary automatic request producer or UI creation; F5 |
| Browse and search goals | Authorized paginated Goal index/cards | Client downloads every page, searches locally | Cost and partial-search limitations; F11 |
| Pin a goal / read an update | Durable preferences / notification receipts | Native API exists, frontend connected | Real preview denies these writes; F10 |
| Open status and checks | Saved Goal Gap read | Brief Focus connected | Works for existing saved assessment; sparse company coverage |
| Refresh an assessment | Explicit authorized Gap refresh + maintenance worker | Refresh command wired | Host denies writes; worker not active in preview; F1/F10 |
| Understand why something changed | State history / Goal version history | Goal versions read; State omitted by cards/brief | F3 |
| Inspect original evidence | Authorized Evidence read + source locator | Source drawer connected | Real read successful; no model needed |
| Understand next move | Saved Next generated by maintenance or explicit command | Reads and adoption connected | Owner-choice meaning wrong; F8 |
| Prepare a nudge | Saved intervention/action + local editable draft | Copy/draft continuity implemented | Preparation only; delivery and handoff explicitly deferred |
| See ongoing work | Workstream/coverage projection | Limited workstreams rendered | Projection depends on latest Next; F12 |
| Set or correct a goal | Declaration/revision services + native commands | No general creation/revision UI | Existing capability not exposed; F6 |
| Answer a factual clarification | Admitted Gap supporting questions + clarification command | Contract fields/command absent from client | F6 |
| Report what happened after acting | Outcome observation/evaluation/history | Read-only summary UI | F6/F7 |
| Tell whether the action helped | Structured outcome effect assessment | Processing status rendered instead of effect | F7 |
| Ask a company question | Question service + cited answer release | Quick answer/source navigation connected | No configured actor passed; F2; no new live call in this audit |
| Ask what needs attention / changed | Deterministic saved visual query | Routed to first company projection page | F2 |
| Review/accept a route scenario | Draft, comparison, transition and guarded atomic acceptance | List/accept/reject, no comparison | F9 |
| Review delegated authority | Authority bindings + delegation lifecycle | List/accept/revoke, sparse details | F9; distinct from ordinary work delegation |
| See capabilities / richer context | Authorized State capability/trajectory projections | Normal company/brief reads omit them | F3 |
| Stay current after company/user activity | Domain persistence + product SSE + query cache | Goal watermark only; incomplete mutation invalidation | F4 |
| Understand system coverage and recovery | Refresh/Next records, maintenance receipts, budgets | Local pending/error states only | No unified product readiness/coverage contract; F1/F10 |

## Findings and smallest repair boundaries

### F1 — P1: The real personal experience lacks maintained input

**Requirement:** show supported priorities, reasons and useful actions; distinguish incomplete
understanding from nothing needing attention.

**Paths:** `src/fyralis/product/goals.py:472` personal projection;
`web/src/app/homeAttention.ts`; Gap/Next maintenance; `scripts/run_current.py:308` composition
and `:505` maintenance; `scripts/serve_company_preview.py:306` real host composition.

The shared intervention schema and authorized personal reader exist. The real preview supplies
read authorizers but does not configure the assessment/review worker authorizers and scheduling
needed to maintain the company. Its saved assessments contain no interventions. The native controlled
probe successfully maintains a Gap and Next, then reads them without further provider calls.
That proves the mechanism, not useful Alpen-wide assessments.

**Smallest repair boundary:** qualify the existing shared producer → saved assessment → personal
read for representative real goals, under separately authorized operation. Make saved-data coverage,
pending/failure and freshness visible without suggesting that absence means all clear. Do not add
a Simanta-specific inference path, treat all 1,505 records as founder priorities, or run paid work
on page load. Goal selection and semantic quality need their own evidence.

### F2 — P1: Ask loses actor context and silently truncates saved views

**Paths:** `src/fyralis/product/ask.py:46` intent resolution, `:165` visual query and `:232` question
request; `src/fyralis/product/goals.py:1736` Ask composition;
`src/fyralis/answering/types.py:40` Question request.

The product host passes its configured actor to personal goals, decisions, delegations and scenarios,
but not Ask. Quick answers receive the service principal, question and optional goal; the supported
`context_object_ids` field is left empty. There is no explicit binding of “I” to Simanta in this
request. This is a request-context gap, not proof that every model answer will be wrong.

“What needs attention?” uses company projection attention: pins and missing/stale/unavailable
assessments. It does not use the personal intervention agenda. Its reader uses the default first
20 goals. In a native 21-goal case, a pinned goal on page two disappears from Ask; asking what
changed for that existing goal returns an empty list. The result exposes no continuation/coverage
metadata. Zero provider requests were needed to reproduce this.

**Smallest repair boundary:** pass the authenticated actor through the normal context contract;
use the existing personal agenda for personal-attention intents; read selected-goal changes directly
and give company-wide results explicit bounded coverage. Do not turn a first page into an apparently
complete answer or use pins/assessment backlog as personal urgency.

### F3 — P1: The fast read disconnected State-derived product sections

**Paths:** `web/src/api/client.ts:40` company pagination;
`src/fyralis/product/goals.py:1050` projection and `:1614` `include_state`;
`web/src/app/GoalHome.tsx:160`, `GoalBrief.tsx:138`, `App.tsx:943` consumers.

Every normal company request uses `/company/cards`, which deliberately returns empty
`state_changes` and `capabilities`. The UI still reads those fields for movement and capabilities.
Brief Focus also omits the fuller State trajectory. The full core projection can supply these:
a controlled State read produced one change and one capability through `/company/home`, and zero
through `/company/cards` with otherwise equivalent Goal-version changes.

`material_changes` is built from Goal versions, not general company State developments. Existing
copy often correctly says “Goal record updated,” but it cannot substitute for what changed in the
company. The earlier cards decision intentionally avoided expensive State work; it left a product
read connection unfinished.

**Smallest repair boundary:** supply bounded, authorized State context when the user needs it,
through an explicit scoped read or suitable maintained projection. Keep cards inexpensive.
Do not simply switch all catalog pages back to the full endpoint: a real full read exceeded this
audit's 60-second timeout.

### F4 — P1: Change delivery does not follow projection dependencies

**Paths:** `src/fyralis/semantic_loop/goal_store.py:604` Goal watermark;
`src/fyralis/product/goals.py:1582` events; `web/src/app/useProductData.ts:49` SSE handling and
mutation callbacks at `:437`, `:523`, `:574`, `:608`, `:647`.

`/events` emits the Goal publication sequence. Gap/Next publication, committed decisions, accepted
routes and delegations can change what the user should see without changing that sequence.
The frontend ignores repeated sequence values. Native probes confirmed both successful assessment
maintenance and successful decision/route transitions with unchanged event sequence.

Local mutation handling does not close the hole:

| Successful operation | Cache updates observed | Dependent read omitted |
| --- | --- | --- |
| Refresh brief | Focus, company | Personal agenda |
| Accept Next | Focus, company | Outcomes, personal agenda |
| Commit decision | Decision record, waiting queue | Personal/Goal/assessment-dependent views |
| Accept scenario | Scenario list | Goal graph/Focus/company route context |
| Accept delegation | Delegation list | Waiting/authority-dependent decisions |

Focus polling can later refresh its own view; window focus/reconnect may refresh other queries.
The defect is inconsistent timely propagation, not a claim that every stale screen remains stale
forever. Even a changed Goal sequence currently does not invalidate every domain list.

**Smallest repair boundary:** invalidate the actual projection dependencies on local success and
make the existing change mechanism cover their durable changes. Prove each relevant non-Goal
mutation with the Goal version held constant. Earlier SSE qualification covered a newly declared
Goal; it did not establish this broader contract. Avoid faster whole-company polling as a substitute.

### F5 — P1: Decisions are a separate workflow, not yet an assessment feedback loop

**Paths:** `src/fyralis/app/decision_http.py`, `app/decisions.py:63` and `:100`;
`semantic_loop/decision_store.py:103`; `app/learning_goals.py`;
`web/src/app/App.tsx` session decision acknowledgements.

Typed decision creation exists through an explicit native command. No producer was found that
turns ordinary assimilation/Learning output into these governed requests; the frontend also has
no creation flow. Consequently the waiting queue covers requests explicitly entered into that
subsystem, not every decision the company evidence may imply.

After a valid commit, the decision store writes a new decision version and command receipt.
The successful native probe observed no new Evidence or Goal Gap change; the assessed-learning
input reader does not consume the decision store. The UI's recent-choice acknowledgement is
session-local and does not constitute a new assessment. Reopening the company can therefore show
the older unresolved understanding.

**Smallest repair boundary:** feed the committed decision fact, with provenance, into the existing
understanding/reassessment path. Present the recorded choice while reassessment is pending.
Separately define how a supported need for a choice becomes a request. A model discovering a
decision need must not grant decision authority, and saving a choice must not mark the goal achieved.

### F6 — P1: Existing human feedback commands have no product entry point

**Paths:** `src/fyralis/app/goal_gap_http.py:108`, `:123`, `:325`;
`app/goal_gaps.py:106` and `:643`; Goal declaration/revision HTTP;
`web/src/api/client.ts`, `web/src/model.ts`.

The backend can expose admitted supporting questions, accept an exact assessment-bound factual
clarification, record observations about adopted actions, evaluate outcomes and retain history.
The frontend lacks these commands; its Gap type also omits `supporting_questions` and
`inquiry_admission`. General Goal declaration/revision exists without a corresponding product flow.
The user can read, request recomputation or prepare a message, but cannot supply several kinds of
information that the core already knows how to receive.

**Smallest repair boundary:** expose the existing narrowly authorized clarification and observation
paths in context, with successful correction/re-read proof. Clarification only applies to admitted
questions; it is not an unrestricted “edit the truth” API. Choose goal-authoring UI separately from
these high-value correction paths. Preserve explicit authority and budget boundaries.

### F7 — P1: Outcome rendering hides the result and loses continuation

**Paths:** `web/src/model.ts:426`, `web/src/api/client.ts:286`, `web/src/app/App.tsx:890`;
`src/fyralis/answering/goal_outcome_types.py`, outcome read/observation/evaluation routes.

The native successful outcome workflow saved `latest_assessment.status = completed` while the
actual conclusion was `answer.goal_outcome.parent_effect.status = not_supported`. The UI displays
the expectation's lifecycle status and “completed,” omitting that conclusion. Completion here
describes assessment execution, not achievement or effectiveness.

The TypeScript expectation shape declares `observation`/`expected_by`; the native contract returns
`parent_effect`/`observation_basis`/`evaluation_horizon`. The currently rendered immediate-effect
field still works, so this is not an observed crash. Native result fields needed for a useful outcome
experience are missing from the frontend contract. The client also discards `next_cursor` and
coverage, returning only the first items array; a controlled 20-item page with continuation triggers
one request and no continuation handling.

**Smallest repair boundary:** align the consumed native contract, display the assessed effect with
evidence/freshness/uncertainty, and retain explicit bounded continuation. Tie adoption and observation
success to outcome cache refresh. “Assessment completed” may be metadata, not the headline result.

### F8 — P2: An owner-choice question is presented as an investigation

**Paths:** `web/src/app/GoalBrief.tsx:605`, `:643`, `:666`; Next acceptance service and types.

All Next questions get “Open this question for investigation in Fyralis?” and “Open question.”
An `owner_choice` recommendation has different semantics: accepting it records an owner-choice
acceptance, creating neither an investigation nor a Decision and recording no selected answer.
The native probe confirmed zero such destinations. The UI then says “Your choice is recorded,”
which overstates what happened.

**Smallest repair boundary:** branch on the existing question purpose. Show factual inquiry as
inquiry; present an owner choice as a request for the user's input, using an appropriate authorized
recording path. Until that path is exposed, do not describe adoption as an answered choice.

### F9 — P2: Route and authority review omit information the backend already supplies

**Paths:** scenario/delegation HTTP and services; `web/src/model.ts:407`;
`web/src/app/App.tsx:1753`; client scenario/delegation methods.

Scenarios support a comparison endpoint with proposed/current routes and impacts. The UI offers
accept/reject after title, description and status, without fetching that comparison. Delegation
records include actors, scope targets and validity; the frontend's summary/types omit much of it.
Buttons are driven by status, while the backend also requires the appropriate creator/delegate/
delegator and current authority. Those guards remain important; failures should not be the first
explanation of who may perform an action.

**Smallest repair boundary:** connect existing comparison/detail reads and show allowed actions
before committing. Preserve stale-base feedback and correction: the native successful scenario
test already exercises them. This authority feature is not ordinary work assignment or the deferred
handoff-tracking feature. Creation workflows are also absent, but need not all be added at once.

### F10 — P2: The host's operating mode is not a product contract

**Paths:** `scripts/serve_company_preview.py:170`; browser session response;
frontend pin/read/refresh/accept/decision controls.

The real preview deliberately rejects every company mutation outside session/Ask with
`403 read_only_preview`. The UI uses the normal client and does not receive a structured host
capability contract, so it can offer controls this host will refuse. Ask has a separately bounded
existing allowance; its availability must not imply assessment/decision write authority.

**Smallest repair boundary:** communicate permitted actions and explain unavailable commands at
their point of use. Keep the preview restrictions and spending guards. Supporting a write-capable
deployment is a separate operational decision, not an audit fix. The configured single-operator
principal/Person is also an explicit product limit, not a verified multi-user identity system.

### F11 — P2: The read strategy is too expensive for the actual catalog

**Paths:** `web/src/api/client.ts:40`; company query and local search/filtering; native index/Focus.

The client sequentially fetches all 20-goal pages. At the inspected snapshot, 1,529 current records
imply 77 pages. Partial results can render, but search only covers what has arrived; later refreshes
can retain prior data until the complete fetch finishes. First two real pages took 3.225 and 2.499
seconds, and one saved brief Focus took 7.042 seconds. A full `/company/home?limit=20` read timed out
after 60 seconds. These are individual samples, not percentiles or a measured full-catalog duration.

**Smallest repair boundary:** bounded server-side discovery/filtering and selected-goal reads,
with explicit coverage and measured latency. Semantic goal selection is a separate prerequisite:
downloading fewer questionable goals does not make the catalog founder-relevant. Keep model work
out of ordinary reads.

### F12 — P2: “Workstreams” are a latest-recommendation view, not complete execution coverage

**Paths:** `src/fyralis/product/goals.py:713` `_workstreams` and `:882` coverage;
`web/src/app/GoalBrief.tsx`; frontend `execution_coverage` declaration.

The projection returns at most one workstream from the latest Next: evidenced existing work, or
an accepted intermediate goal. It returns none when that Next is absent or becomes a question.
Previously tracked work can therefore disappear from this view even while its underlying State
or child goal still exists. The backend also returns condition execution coverage that the UI does
not consume. Current real audit Focus returns no workstreams.

**Smallest repair boundary:** describe this bounded evidence accurately; if the product promises
ongoing team coverage, read the existing relevant work/goal relationships beyond the latest Next.
Do not imply that an empty recommendation-derived list proves no work is happening. Complete work
tracking is not established here and should not grow into the deferred handoff subsystem implicitly.

## Why previous checks did not reveal all of this

- The September SSE proof creates a Goal and sees its sequence advance. That positive case does
  not exercise independent assessment/decision/route stores. This audit adds reproductions at
  precisely those boundaries.
- The synthetic API returns all nine goals in one cards response; scenarios, delegations and
  expectations are empty. It cannot reveal the real pagination and structured outcome mismatches.
- Synthetic `EventSource` never emits, and its simulation controls invalidate the entire query
  cache. A simulated update can look correct while native domain invalidation is incomplete.
- TypeScript's `request<T>` casts JSON to `T`; a successful frontend build cannot establish Python
  response compatibility. The outcome mismatch passed that boundary silently.
- Source and native component tests can pass while the running preview intentionally forbids the
  command, lacks producer data, or serves an older static UI. These are separate proof obligations.

**Smallest future gate:** use captured native responses for the specific consumed UI fields and
run successful domain mutations through their actual cache/event paths. Keep the synthetic journey
for interaction exploration. Do not replace one with the other or build a generic test platform
before these concrete regressions are closed.

## Repair order proposed for a separate implementation task

1. **Make available saved truth reach the right person and stay current:** align Ask/Home context,
   repair read coverage and dependency invalidation, expose operating/coverage limits. This can
   begin without paid calls or altering existing data.
2. **Connect existing useful reads and feedback:** scoped State context; correct Next/outcome
   semantics; admitted clarification and observation submission; decision facts into reassessment.
3. **Qualify representative real company journeys:** from existing evidence to a useful personal
   assessment, then a real permitted user fact/choice to an updated assessment. Assess data selection,
   semantic quality and latency separately. Any paid or paused operation needs its own authorization.
4. **Complete secondary governed surfaces only where required:** route comparison and authority
   detail/action availability; broader goal authoring and full work coverage after their product
   scope is chosen. Shared blockers and durable handoff remain deferred.

## Executed proof, preservation and limits

Receipts and reproducible diagnostics are in
[`artifacts/product-core-integration-audit-20261017-01`](../../artifacts/product-core-integration-audit-20261017-01/).

| Evidence | Execution | Result |
| --- | --- | --- |
| `runtime-inventory.json`, `read_runtime.py` | Read-only SQL, authenticated GETs, isolated audit session | Real coverage/timings above; no new Ask usage; retained full-read timeout |
| `static-preview-markers.json` | Source/bundle marker inspection | Real UI publication differs from latest synthetic refinement |
| `test_boundary_probes.py`, `boundary-probes.xml` | Five scoped disposable-DB native tests | Successful decision/route/correction, maintenance and outcome paths reproduce gaps |
| `ask-page-probe.xml` | One additional 21-goal native test | First-page-only Ask results reproduced without provider calls |
| `frontend_boundary_probe.mjs`, `frontend-boundary-probe.json` | Bundled actual hooks/client with controlled adapters | Cache omissions, identical-event behavior, outcome contract/continuation reproduced |
| `native-focus.json`, `native-outcomes.json` | Captured native controlled responses | Concrete transport evidence; fictional test data, not Alpen assessment conclusions |

These probes deliberately assert the current defects for diagnosis; they are not green acceptance
tests declaring that behavior correct. Repairs should turn the affected cases into positive
end-to-end gates with retained denial/conflict controls. No unrelated suite, Vitest repair, build,
browser mutation, new live model call or production qualification was attempted. Existing source
access, command authority, CSRF, correction and budget controls are preserved, not newly exhaustively
reaudited. No claim is made that the audit discovered every semantic or concurrency defect.

The first full-State GET timed out before the initial diagnostic saved its result. The failure was
retained in the successful bounded inventory; the expensive read was not repeated. The successful
diagnostic closed its own session. No user browser session or running host was replaced. Ask usage
hashes before/after match. Controlled mutations occurred only in disposable test databases.

**Lifecycle:** added audit plan, report and diagnostic receipts; recorded the explicit deferral and
updated current position/journey plus the reusable proof lesson. Removed or superseded no runtime
path, contract, schema, migration, configuration or historical evidence. No compatibility layer or
feature flag was added. No architectural implementation decision was made, so `decisions.md` did
not need a new entry. All reported repairs remain proposals; deferred work remains deferred.
