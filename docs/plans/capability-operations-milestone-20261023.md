# One company handling capability requests — implementation and qualification plan

Date: 2026-10-23. Owner: this implementation chat, on the existing capability branch.
Authorization: the user requested this plan and implementation, including model authority.
Company execution authority remains a named human grant; model allowance cannot supply it.

## Milestone and measurable completion

One company can receive a concrete request, assess it against its maintained capabilities, ask
the right person for missing evidence, obtain an explicit human commitment, track actual work,
accept or reject delivery against the agreed terms, and learn from the outcome. The customer
request, supported company knowledge, commitment and reported/accepted delivery remain distinct.

First reference case: deliver 120 tonnes of specified cement to a named destination by an exact
deadline. The implementation is company independent. Alpen is available for real archived-source
qualification; selection of the first operational company is pending human input. Do not invent
a cement company, an employee response or a completed business operation to satisfy the gate.

Software qualification and an actual company pilot have separate completion receipts. Passing
the former never checks off the latter. The first operational pilot needs a real request, named
requester/planner/operator/acceptor, scoped authority and actual source/acceptance evidence.

## Architecture and reuse decisions

1. Keep Evidence, governed Objects, State, Retrieval and Learning as company understanding.
   Capabilities remain versioned Learning descriptions; no second learning engine or scheduler.
2. Combine the finished composition/deadline repair with the inquiry branch before extending it.
   Retain v50 request/result contracts and publish a distinct integrated prompt provenance.
3. Add a small operational request record, not a Goal per dispatch. Existing Decisions require
   Goal-scoped authority; creating task-like Goals solely to reuse their storage would change
   product meaning. Reuse their explicit-human-grant, atomic-command and Evidence patterns.
4. Prove the pure request state machine before adding persistence. Operational versions store
   declarations and control receipts, not alternative empirical State. Native Learning outputs
   are linked by reference; they are never re-ingested as original human evidence.
5. Use existing human Evidence custody, shared identity/State intake, capability inquiry review,
   exact-source authorization and capability publication for feedback. Explicit processing uses
   current runners; no new autonomous background worker, retry policy or model role.
6. Initial execution is human operated. Commitment records who accepted which exact terms and
   basis. Reported completion and authorized acceptance are not independent physical measurement.
7. Shared-resource checks cover explicitly declared exclusive resource windows. Planner-held
   inventory/reservation evidence is required. Automatic stock conversion, machine scheduling,
   universal unit conversion and optimization are separate future requirements, not hidden claims.

## Invariants — every agent must preserve

- Tenant/access checks apply to the complete original input closure, including uncited reads.
  A new human may receive request information only after provider-role grant and fresh visibility
  checks. Ordinary capability readers remain bound to their original Learning principal.
- Client JSON cannot set actor, grant, principal, status, timestamps, model policy or call budget.
- Every mutation has a command ID, immutable command digest and expected request version. Exact
  retry returns the original receipt; changed payload conflicts. No last-write-wins transitions.
- Calls and long processing run outside write transactions. Linking an assessment uses a short
  CAS transaction; a concurrent request change cannot silently accept a now irrelevant result.
- Assessment is not commitment. A commitment pins the exact terms and latest assessment/capability.
  Unsupported or unresolved feasibility does not become readiness through an approval flag.
- Input or capability changes before starting require review and explicit reconfirmation. They
  cannot silently revise a person's accepted commitment or silently resume physical work.
- Declared resource collisions reject the entire commitment, with no partial booking or evidence.
- Completion reports retain quantity/unit, actual time, original evidence and actor. Corrections
  append new history and identify the corrected report; never overwrite or count retries twice.
- Acceptance checks the original quantity, exact unit, deadline, destination/specification and
  declared acceptance criteria. A late/short report can be recorded but cannot be labelled fulfilled.
- Cancellation/failure preserve any actual partial delivery. Ending future work does not undo it.
- Human outcome evidence follows native intake before Learning. Reassessment preserves remaining
  uncertainty; an unchanged unknown verdict can be material learning.
- Existing human pauses, exhausted ledgers, serving data and historical receipts are preserved.

## Ordered work packages and ownership

Execute sequentially through gates. If later assigned to several agents, assign nonoverlapping
files below; the integration owner alone edits composition roots, exports, migrations and generated
snapshots. Agents must report base commit, changed files, executed proof and remaining limitations.
No concurrent mutation of the same checkout or opportunistic unrelated repairs.

### W0 — Integration owner: combine the finished foundation

Inputs: inquiry/live proof at6a3e0e87; composition/deadline repair ata66d244b; common basee859e2f8.
Cherry-pick the repair; reconcile current-position/history records without dropping either result.
Keep Learningv50 and the inquiry migration. Reconcile prompt descriptions and regenerate public
contracts from source. Inspect every overlapping producer/consumer before resolving a conflict.

G0: scoped composition, inquiry, native preparation and snapshot checks pass on the same source.
No live calls before this gate. Save build/input hashes and preserve both previous proof bundles.

### W1 — Core owner: executable request contract

Files: a focused semantic-loop capability-operations module and its pure tests.
Terms: exact capability/provider, outcome, positive decimal quantity and explicit unit, destination,
specification, timezone-aware delivery deadline and a nonempty list of acceptance criteria.
Host fields: request identity/version, requester attribution, immutable history and timestamps.

Commands: create/revise before commitment; attach native assessment; commit/reconfirm exact terms;
start; report/correct progress or completion; accept/reject; fail/cancel. Derive visible status from
these records. A report is attributed; accepted delivery is the authorized acceptor's decision.

G1: smallest pure scenarios cover normal fulfillment, incomplete request correction, unsupported
assessment, old assessment/version, reconfirmation, partial delivery, late/short completion,
explicit correction, acceptance rejection/rework and terminal-state behavior. Add a declared
resource collision case and its successful alternative booking. No persistence until G1 passes.

### W2 — Persistence/application owner: existing native boundaries

Files: a small application service/store, one additive migration only when needed, human Evidence
catalog extension, app composition/exports. Use immutable request versions plus command receipts;
avoid a mutable second knowledge projection, queue, generalized workflow engine or feature flag.

Use a server-owned provider grant naming the actor and allowed request/plan/execute/accept roles.
Bind assessments to the native review run and exact capability. Reuse disclosure checks for the
full original basis when different humans participate. Human commands/reports use existing
Evidence custody, atomically with the operational version. Model judgments remain native records.

Resource windows are checked under a common provider transaction lock before committing. Record
the planner's inventory/reservation basis and the limited scope of the check. Preserve original
accepted terms when new knowledge requires reconfirmation.

An explicit learn/process method sends selected human evidence through the real shared native
runner, then targeted Learning and capability maintenance. Unfinished intake needs explicit native
recovery; no automatic continuation. A completed command replays without another model call.

G2: PostgreSQL/service proof crosses real creation, authorization, disclosure, Evidence append,
native assessment, commitments, progress, acceptance, native intake, capability revision and fresh
process recovery. Include changed-payload retries, two competing commits, permission revocation/
restoration, stale-input correction and transaction rollback. Retirement receipts are mandatory.

### W3 — Product owner: authenticated request interface

Files: one focused HTTP adapter, host routing and a small request interface using existing auth,
CSRF/body limits, error patterns and source viewer. Add navigation only where this actual workflow
needs it. GET reads never start a model call. Explicit assess/learn commands use the configured
bounded provider. Do not add messaging integrations, secret handling in client JSON or an execution
button that invokes equipment/software deployments.

The screen shows terms, current assessment and missing questions, who must answer/act, exact human
commitment, progress and acceptance. Paper/voice knowledge can enter as an attributed transcription
with original source references; do not claim automatic OCR/transcription where none exists.

G3: actual HTTP commands and browser interaction complete a request with separate authorized
actors; changed/stale commands receive actionable errors and can be corrected. The user can open
the original supporting records. Scope frontend checks to the new interface and affected routes.

### W4 — Qualification owner: integrated autonomy and source quality

Freeze source/runtime/model inputs and independent source expectations. Create a fresh bounded
ledger; do not reopen earlier ones. Start the integrated Alpen discovery assay with no capability
map; prove useful supported macro/micro structure without forcing unsupported relationships.
Then exercise gap/question and held-evidence update on that same build. Record any natural
correction and whether ordinary settlement finishes inside its actual deadline.

Separately qualify the physical request lifecycle against the cement reference using native
boundaries and explicit human roles. Authored fixtures establish mechanics only. A real human
pilot must use actual records/answers/work and be labelled pending until those events occur.
No new paid retry after a failed gate without diagnosing and freezing a corrected candidate.

G4: autonomous source-sensitive behavior passes its independently reviewed scope; every required
workflow boundary has executed positive proof and recovery. If a semantic gate fails, preserve it
and fix only the evidenced cause. A schema-valid result alone does not pass semantic review.

### W5 — Pilot owner: real company acceptance

Select one company, one request class, named actors, exact acceptance criteria and a bounded
operating period. Run normal, incomplete-answer and changed-condition requests. Track time to a
usable decision, unresolved questions, missed/late commitments, acceptance disputes and human
corrections. A single success does not establish a reliability rate.

G5: actual company-approved requests have traversed request -> assessed gaps/answers -> explicit
commitment -> reported execution -> accepted/rejected delivery -> updated understanding. Report
the observed population and unresolved failures. External work cannot be simulated into this gate.

## Lifecycle inventory before changes

| Category | Add/modify | Preserve/remove |
| --- | --- | --- |
| Runtime | Integrate composition guidance; small request core/service; explicit feedback processing | Preserve ordinary Learning, Goals, Decisions, authority and model budgets |
| Contracts | Request terms, human commands, progress/acceptance and read receipts | Keep historical Learning/capability codecs; no universal industrial ontology |
| Persistence | Only operational versions/idempotency justified by G1; native Evidence for human reports | Keep Evidence/State canonical; no duplicate knowledge store or background queue |
| Configuration | Explicit host provider-role grants and request route wiring | No implicit authority or serving-host deployment |
| Product | Authenticated request flow and original-source access | Reuse current auth/CSRF/error mechanisms; no external messages |
| Tests/proof | Scoped core, native/service/HTTP/browser and bounded live receipts | Preserve failed candidates, historical experiments and closed ledgers |
| Documentation | This plan, current/journey, material decision, reusable lessons, report | Record only real deferrals; preserve dated history |

No temporary dual writer/read path is intended. Integration supersedes only ambiguous active
guidance, never historical source bytes. If a temporary compatibility path becomes necessary,
name its owner and exact removal gate before adding it. Delete no historical migrations/receipts.

## Agent closeout contract

For each package supply: requirement -> actual affected paths -> executed successful proof ->
remaining gaps. List added/modified/removed/preserved artifacts. Record exact branch/commit and
resource hashes, model/physical-call accounting and every owned database's retirement/current use.
Do not transfer proof between checkouts, count scripted output as autonomy, or call a request
fulfilled because a model or a test said it was. Stop broadening checks once the affected gates
pass, unless a new change or concrete failure justifies more.

## Execution checkpoint

- G0 passed on integrated4c48bb27:11 focused composition/inquiry/preparation checks; v50/promptv64.
- G1 passed:11 pure lifecycle scenarios before persistence. The core also passes scoped strict
  mypy with imported dependency diagnostics suppressed; four existing errors in imported modules
  are separately retained, not repaired as part of this task.
- W2's first full native workflow passed, followed by concurrent booking/correction and stale-input
  reconfirmation. Uncited source revocation exposed native authorization errors crossing the new
  disclosure adapter as a conflict; that boundary now returns permission denial and succeeds after
  access restoration. A repeated company name in JSON required explicit locator correction in the
  authored intake fixture; the real native correction path is retained, not bypassed.
- Operational recipients can answer an issued question without a planning role. Resource choices
  are explicitly scoped by the provider grant and exposed as named options. Source/identity closure
  includes operational actors/resources and recursively referenced originals.
- Added server-owned company Learning-principal selection for operational users. It is not accepted
  in client JSON and does not weaken principal-bound capability storage.


## Implementation closeout

G0–G3 are implemented and mechanically qualified through the actual native/application/HTTP/browser
boundaries. G4 used three fresh bounded Sol/high conversations: empty catalog → six capabilities
with four component references → unknown request/named release owner → same-inquiry reassessment
after held evidence. The live QA capability is correctly retained; provider-disabled human answer
and outcome tests separately prove capability revisions. See the report for exact receipts and
post-live validation-only changes. All owned empty databases and unused allowances are closed.

G5 is not fulfilled by software or authored data. A selected company/request, named authorized
people and actual work/acceptance evidence are still needed. Use the pilot runbook to configure
those existing identities and source permissions. No external company execution was fabricated.
