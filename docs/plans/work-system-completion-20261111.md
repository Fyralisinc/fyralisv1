# Work system completion: development and qualification plan

> 2026-11-11 current status: the fixed-scope implementation is integrated in the original checkout
> and its native/application end-to-end gate passes. See the
> [integration closeout](../reports/work-system-integration-20261111.md). The roadmap below preserves
> the separate real-model/live qualification requirements; those stages are not claimed complete.

Date: 2026-11-11. Status: **proposed implementation plan; documentation only**.

This plan converts the [Work audit](../reports/work-system-audit-20261110.md) into ordered,
testable development packets. It specifies the recommended target behavior and acceptance
conditions; it does not claim those changes have been implemented or authorize external execution.
“MUST” identifies a required condition for closing the relevant packet. “MAY” identifies a permitted
implementation choice within the stated boundary. New names below are proposed contracts unless
explicitly identified as existing.

The source check for this plan found no drift in the audit's 118 hashed files. Branch:
`codex/company-harness-20261023`; HEAD: `48b73198f638170cd516170805cf8aa2ed9c3643`.
There are 878 existing dirty/untracked status entries, including summarized directories. HEAD alone
does not identify the complete working implementation. The audit source manifest and working files
are the baseline; they MUST be reconciled with the actual implementation checkout before changes.

## 1. Objective and scope

### 1.1 Product objective

A person specifies a company outcome and applicable boundaries. Work finds the relevant authorized
context, prepares an approach, performs permitted operations, handles expected corrections and
interruptions, and produces verifiable results with minimal reconstruction by the person.

The smallest user agreement is:

| Part | Required meaning | Existing foundation |
|---|---|---|
| Result | What is to be achieved and delivered | `WorkRequest.outcome`, native Ask/Goal/Request origin |
| Context | Relevant sources, identities, revisions and unresolved information | `WorkInput`, native preparation/grounding, authorized retrieval |
| Authority | Allowed tools, accounts, resources, destinations and effects | Admission, `ToolGrant`, connection generation, resource scope |
| Acceptance | Objective checks and any explicit human decision needed | `CompletionCheck`; native waits, extended by W07 |
| Limits | Calls, deadline, stop conditions and optional maintenance terms | Immutable request bounds and maintained-condition contracts |

This is a conceptual agreement, not a new database entity. The execution plan is revisable guidance
inside it. A reusable method is optional. Maintenance and process improvement are separately
authorized responsibilities using the same executor and original evidence system.

### 1.2 Observable completion criteria

The system is complete **for its declared supported work classes** when it can:

1. Accept short requests through Ask, Goal and Request while preserving their different authority.
2. Discover relevant company context without requiring manually assembled source IDs.
3. Carry out useful one-off work without publishing or independently qualifying a reusable method.
4. Use installed operations, materialize typed inputs, verify effects and retain source restrictions.
5. Survive restart, lost responses, wrong inputs, delayed replies and permitted corrections.
6. Obtain required decisions about the actual result before dependent effects occur.
7. Finish longer work without repeatedly sending an ever-growing full history to the model.
8. Transfer an explicitly saved method to another case without transferring the first case's rights.
9. Keep an outcome current within a finite mandate and demonstrate any claimed improvement separately.
10. Expose truthful progress, actionable blockers and preserved receipts to the responsible person.

“All possible company work” is not an executable acceptance criterion. W00 freezes a finite supported
capability list and representative jobs. New capabilities follow the same adapter/acceptance contract;
they cannot be claimed on the basis of their names, source files or a single scripted demonstration.

### 1.3 Scope boundaries

- Preserve one Work service, dispatcher, action journal and company knowledge system.
- Reuse existing native readers, authoring custody, artifact store, waits, event inbox and policy.
- Implement observed correctness repairs before expanding the operating surface.
- Add a small complete capability path before generalizing its interface.
- Avoid a new workflow language, agent hierarchy, scheduler platform, package registry or second
  business-truth store. No generic framework is required to close the audit findings.
- Existing read-only releases remain read-only. New enabled operation is a separately qualified
  configuration, never a silent widening of existing manifests, grants or allowances.
- This planning request does not activate providers, create spending authority, deploy, resume
  Alpen, reset original work, or approve an unlimited implementation campaign.

## 2. Required invariants

These apply to every packet and every entry point, including retries, historical reads and recovery.

| ID | Invariant | Required executable observation |
|---|---|---|
| I01 | Tenant, actor, connection and operation authority remain current | Wrong actor/account/generation fails before the effect; restored legitimate authority can complete. |
| I02 | Every response is a disclosure boundary | No denied input/result appears in read, mutation response, replay, list, event or error detail. |
| I03 | Result restrictions survive every settlement path | Ordinary success, restart recovery and operator recovery impose equivalent destination restrictions. |
| I04 | One command identity denotes one immutable intent | Same ID/same intent replays; same ID/changed intent conflicts; uncertain retry does not become a new command. |
| I05 | Unknown effects remain unknown until authoritative evidence settles them | Reconciliation never invokes the original write; confirmed and proven-no-effect branches both recover correctly. |
| I06 | Sources and typed handoffs retain identity and currentness | Invented, foreign or stale references fail; explicit refresh/correction completes where permitted. |
| I07 | Progress is durable; external contact holds no long database lock | Crashes at reservation, dispatch, settlement and acknowledgement boundaries recover without duplicate effects. |
| I08 | Budgets, deadlines and human pauses are authoritative | No replay/refinement/restart silently restores counters, extends time or resumes paused work. |
| I09 | A required decision applies to an exact result and scope | Wrong actor, old result, wrong wait, duplicate conflict and expiry cannot satisfy the gate. |
| I10 | Completion follows actual required evidence | Output existence, model confidence, timer expiry and successful sending cannot substitute for business acceptance. |
| I11 | Skipped candidates cannot indefinitely exclude eligible later candidates | Bounded list/worker/inbox scans traverse blocked prefixes and retain inaccessible/pending records. |
| I12 | Execution context and per-poll work are bounded | Large results/history remain usable by reference; oversized mandatory context stops before new model reservation. |
| I13 | Guidance, evidence and permission are distinct | Source text, a demonstration, a saved method and model-generated code cannot confer authority. |
| I14 | Reuse has an explicit basis and scope | A saved suggestion is not advertised as independently qualified or automatically activated for another actor. |
| I15 | Case correction does not rewrite admitted terms | Outcome/authority/checks/limits and Goal/Request pins remain; a material change requires an explicit new admission. |
| I16 | All supported origins use the same execution semantics | Ask/Goal/Request/host paths do not grow separate recovery, effect or authorization rules. |

Successful correction is required wherever correction is an intended path. Rejection-only tests
establish containment; they do not close a workflow requirement.

## 3. Target contract decisions

The following are the recommended design constraints for implementation. Concrete field codecs
are finalized in the owning packet's contract fixture before durable or UI changes are made.
They MUST NOT be silently replaced with a different architecture during implementation.

### C01. Separate mutation acknowledgement from permission to disclose Work

Keep `WorkFrame` as the internal durable execution record. Introduce one typed application control
result with an explicit discriminator:

```text
ControlResult = FullReceipt | AcknowledgementOnly

FullReceipt:
  kind = "work"
  command receipt + freshly authorized WorkFrame

AcknowledgementOnly:
  kind = "acknowledgement"
  work_id + command_id + operation + committed_version + status="committed"
  details_available = false
```

The acknowledgement contains no outcome, source title/content, result, arbitrary message or cached
frame. Return it only when the actor is authorized to perform/inspect that control but cannot read
the contents. An actor without control authority receives the existing generic denial/not-found
semantics. Cancellation under existing owner/stop authority must not require expired execution
authority; this does not grant a different person permission to stop another person's Work.

Every full receipt MUST pass current native-input and completed-result authorization, including
replay and post-mutation serialization. If authorization changes after a committed command, return
the permitted acknowledgement; do not report the committed command as uncommitted. Update every
consumer explicitly. Do not append an unchecked `work` property after constructing the envelope.

This extends the application contract, not historical Work frames. No historical receipt rewrite
is permitted. Client and server contract changes land together; no indefinite old/new response mode.

### C02. One result-settlement invariant, including old saved frames

All completed-result paths MUST apply the same update to result identity, provenance, pending phase
and access labels. The effective restrictions at dispatch are at least:

```text
effective_labels(frame) = union(
  stored frame labels,
  admitted input labels,
  labels of completed results retained in this Work
)
```

This defensive derivation covers already-saved records affected by F5 without rewriting history.
Invalidating a result does not erase the fact its information was observed; invalidation alone
cannot reduce restrictions. Any future explicit declassification is a separate feature and outside
this plan. Current source/output authorization still runs; labels alone do not grant a read.

A small execution-owned settlement function is sufficient. Do not replace the Work store or build
a general event-reducer framework. A current authorized new transition may persist corrected
aggregate labels while retaining all original events.

### C03. Reconciliation has three explicit outcomes

Replace the ambiguous adapter `Contract | None` reconciliation return with a closed tagged result:

| Outcome | Required content | Action journal result | Work result/continuation |
|---|---|---|---|
| Confirmed | Validated output and exact provider/action evidence | `confirmed` | Completed tool result; settle pending reservation normally. |
| Not performed | Authoritative terminal no-effect evidence for the exact intent | `failed` with explicit reason and reconciliation evidence | Rejected tool result with `effect_not_performed`; clear resolved pending state; allow an explicit linked correction under current authority. |
| Unknown | Bounded explanation/evidence for unresolved status | Remains `submitted`/`uncertain` | Uncertain result; preserve identity and prohibit a replacement write. |

A negative observation must establish that the operation did not and cannot later complete under
the original submission. An ordinary timeout, missing search result, eventual-consistency gap or
generic 404 is insufficient. A partial effect is not “not performed”; reconcile exact partial state
or require an explicitly authorized compensating action. No automatic compensation.

Persist settlement and its typed evidence in the same compare-and-swap transition. Extend existing
action/event records with the smallest versioned field if necessary; do not overload unrelated
acknowledgement meaning or add a second journal. Model prose cannot create this evidence. Existing
public `ToolResult` statuses can remain completed/rejected/uncertain; a fourth status is unnecessary.

Migrate every adapter and output-capture wrapper in one bounded change. Historical serialized
actions remain decodable; historical callback return shapes are not a permanent runtime API.

### C04. Bounded scan progress is distinct from successful work

Each list/poller has an explicit candidate-scan bound and a separate returned/dispatched bound.
Use stable keyset ordering and a continuation position across a scan pass. A skipped candidate
advances scan progress without changing its authority or business state. A pass eventually wraps
so newly eligible earlier candidates are reconsidered.

For a fixed candidate population N and batch B, an uninterrupted complete scan MUST examine every
candidate within `ceil(N / B)` nonempty scan batches. This is a bounded-progress property, not a
promise of eventual success under perpetual mutation or continuous process crashes.

Work lists return a continuation when the candidate scan is exhausted even if zero items are
visible. The cursor is bound to actor, tenant and filters and MUST NOT disclose a hidden item's
meaning or accept foreign/tampered scope. Worker/inbox hosts retain scan position across polling;
restart behavior must be specified and tested. Durable cursor storage is permitted only if the
restart test proves existing host state cannot satisfy the required progress bound. It belongs to
the existing poll owner, not a new scheduler. No candidate is falsely marked processed merely to
move it out of the way.

### C05. A control retry retains its original payload

Before sending, capture the exact actor/tenant/session, Work ID, command ID, expected version,
operation, message and wait/decision identity. Retain it through an uncertain response. Recovery
replays or reads that identity; it must not substitute the latest version or wait.

Use the existing identity-owned session recovery mechanism for text and pending payload. Same-app
unmount/remount must recover it. A fresh edit is a new intent only after the previous outcome is
resolved. No automatic submission on remount, relogin or identity restoration. No new plaintext
browser persistence. After a full browser restart where session recovery was not persisted, show
native committed history and require an explicit new instruction; do not claim that the old unsent
draft or command identity survived. Cross-restart draft persistence is not smuggled into this fix.

### C06. The model receives a bounded working view, not a truncated WorkFrame

Implementation refinement — 2026-11-11: reading this Work's existing inputs/results/history is
an `inspect` decision of the existing runner, alongside plan/wait controls. It cannot select a
different Work or add company sources, is reauthorized before reading, and consumes the existing
tool-call allowance. It needs no new company tool grant. Company investigation still uses the
dispatcher/native readers in C07. This keeps historical Work authority immutable while avoiding
a second route for granting access to records the execution context already owns.

Create an explicitly typed decision context separate from the durable full `WorkFrame`. It contains
the immutable agreement, latest plan, active wait/pending action, counters, current required feedback,
current source/result handles, completion state and the tool schema information needed for the next
decision. Older plans/results/messages remain available through bounded authorized native reads.

Never populate a partial object and label it a complete WorkFrame. Keep full original receipts.
References are bound to the Work/actor/source version, survive restart and are reauthorized on use.
Typed handoffs materialize from durable original values, not summaries. A summary is navigation
guidance and cannot satisfy a check, reduce restrictions or replace original evidence.

Retain the current 262,144-byte context ceiling initially. Introduce deterministic selection and
bounded result/schema reads rather than increasing the ceiling. The pure builder MUST fit or
return actionable `context_unrepresentable` feedback before a new model reservation. If even
mandatory request/schema material cannot fit, admission/continuation must say what needs narrowing.
Once a reservation is durably made, existing crash/unknown-usage accounting remains conservative;
this change does not refund historical calls or reopen budgets.

### C07. Work investigates through existing native readers

Add thin execution tool bindings for company search and issued-source reading. `Retriever.search`,
its snapshot/anchor contracts, source-page readers and Evidence hydration remain authoritative.
The host constructs principal, snapshot, anchors, allowed scope and query budget; the model supplies
only bounded questions and previously issued selections. Do not expose arbitrary tenant, SQL,
snapshot or policy construction as tool arguments.

Search results retain source handles/revisions, labels, coverage/truncation and uncertainty. A
reported fact is not silently relabelled as policy. Source paging is complete within its declared
scope and reveals omissions. A foreign or expired handle requires permitted reissue/search, not a
guess or broad fallback. Search refresh produces a new snapshot/evidence basis and explicitly
invalidates dependent currentness where needed; it does not rewrite earlier receipts.

### C08. Required human decisions are enforceable, result-bound gates

Extend admitted Work with an optional bounded decision-requirement contract only after the pure
W07 gate. Reuse Work waits and journals. Required fields: stable requirement ID, question/allowed
choices, authorized respondent rule, exact result/source digest basis, dependent action/step keys,
expiry and scope. Decision receipts record authenticated actor, exact choice, basis, time and intent.

Two legitimate channels remain distinct:

- Requester decision: native Work control, with an explicit typed choice for a required decision.
- External reviewer: native provider expectation/event with exact account/thread/actor correlation
  and verified source custody. Provider text does not become a requester control.

Free-text clarification remains supported, but ambiguous prose alone cannot satisfy a formal
approval requirement. A material result revision invalidates an unused approval. Expiry or a
negative answer puts work into a truthful wait/attention state with a permitted correction path;
it never auto-approves. Completed external effects remain historical facts, not silently undone.
The decision guard must run **before dependent dispatch**, as well as at completion. Merely adding
an end-of-work check would allow delivery before approval and is insufficient.

Expose decision evidence through a trusted native reader/check compatible with existing completion
checks. A separate workflow engine or universal branching language is unnecessary.

### C09. One-off execution and reusable-method qualification are different gates

Reuse `DraftBoundStep`, proposal Evidence, reviewed trial admission and the existing Work engine for
one-off tasks. A one-off needs supported tools, grounded inputs, concrete checks and any required
human acceptance; it does not need canonical capability publication or held-out method proof.
It still cannot bypass a denied/retired method's policy by renaming the same prohibited operation.

Preserve three meanings in the existing records/projections:

1. Saved guidance/example: attributed proposal or practice, without an independent reliability claim.
2. Qualified method: exact version and applicability supported by declared independent evidence.
3. Executable under current authority: exact operator admission and installed tools/grants.

Do not add three registries. The method's source/capability/binding/activation records already carry
these different responsibilities. Exact-output qualification remains valid for deterministic work.
Variable business results use explicit bounded acceptance evidence, including human judgment where
required; a model cannot grade itself into reliability or authority.

## 4. Milestones and dependencies

All statuses below are **planned**. Dependencies are exit gates, not merely code availability.
Logical independence does not authorize parallel editing of shared files or delegation.

| Milestone | Packets | Exit meaning |
|---|---|---|
| M0 — Baseline and contracts | W00 | Exact source, representative jobs, invariant fixtures and per-packet ownership identified. |
| M1 — Authority correctness | W01 | Both high-severity findings closed across new and saved/recovered records. |
| M2 — Reliable continuation | W02–W05 | Known failures settle, queues progress, retries retain intent, long work can continue. |
| M3 — Useful company work | W06–W09 | Native knowledge, result-dependent decisions, ordinary one-offs and selected real operations compose. |
| M4 — Reuse and sustained responsibility | W10–W13 | Replies/maintenance, honest reuse, all origins/host wiring and compatibility retirement qualified. |
| M5 — Qualified autonomy | W14–W15 | Native whole-system gate passes; separately authorized real-model evidence meets declared criteria. |
| M6 — Qualified operation | W16 | Actual enabled hosting, accounts, operators and recovery pass the operational gate. |

| Packet | Depends on | Accountable role | Primary gate |
|---|---|---|---|
| W00 | Existing audit | Integration owner | G00 |
| W01 | W00 | Work service owner | G01a/G01b |
| W02 | W01 | Action/adapter owner | G02 |
| W03 | W01 | Work/event polling owner | G03a/G03b/G03c |
| W04 | W01 | Work product owner | G04 |
| W05 | W01 | Execution/model-boundary owner | G05 |
| W06 | W05 | Native knowledge adapter owner | G06 |
| W07 | W02, W04 | Execution/authoring owner | G07 |
| W08 | W06, W07 | Preparation/authoring owner | G08 |
| W09 | W02, W05, W06 | Tool installation owner | G09a–G09d |
| W10 | W03, W07, W09 | Event/maintenance host owner | G10 |
| W11 | W08, W09 | Method qualification owner | G11 |
| W12 | W08, W09, W10, W11 | Product/host integration owner | G12 |
| W13 | W12 | Harness integrator | G13 |
| W14 | W00–W13 | Acceptance owner | G14 |
| W15 | W14 plus explicit model allowance | Semantic qualification owner | G15 |
| W16 | W15 plus actual deployment/account authority | Operating owner | G16 |

One person can hold multiple roles. Before starting a packet, name one accountable owner in its
work record. Avoid simultaneous changes to `service.py`, `contracts.py`, dispatcher, installation
or shared product contracts without explicit integration ownership.

## 5. Implementation packets

Each packet MUST first reproduce its failure or establish a failing new-capability acceptance
case. Then implement the smallest core, prove successful correction through native boundaries,
and only then add required durable/product wiring. All target test names below are **proposed
acceptance cases**, not claims that those tests already exist.

### W00 — Freeze the development baseline and executable scope

**Inputs:** audit, source manifest, existing native journey, current/learnings/plans and dirty tree.

1. Record actual branch/worktree, source hashes, active hosts and affected consumers. Carry required
   dirty implementation into an isolated checkout deliberately; a new worktree at HEAD alone is
   insufficient. Preserve unrelated work and original untracked receipts.
2. Name supported jobs J1–J7 in section 7, exact fixture inputs, intended outputs, independently
   authored checks, permitted correction and resource/tool bounds. Use synthetic sources initially.
3. Inventory existing producers/consumers for C01–C09, including public snapshots, wrappers,
   providers, tests, scripts, saved-history readers and qualification adapters.
4. Assign packet ownership and attach its contract, lifecycle inventory and test targets. Collect
   existing named targets before running them. Reuse matching audit proof when source is unchanged.
5. Diagnose the known `openpyxl` import failure with a cheap local import/read/write smoke check.
   Record its cause. Correct only the owned environment/dependency packaging needed for the
   maintained-report path; do not rewrite the table tool or investigate unrelated test infrastructure.

**G00:** baseline is reproducible; no source/import closure is silently missing; all required targets
exist or are explicitly proposed; dependency failure has a concrete owner before G09/G10. No model
or company calls. No application tests are needed merely to approve this documentation.

### W01 — Close source-disclosure and recovered-result restriction defects

**Findings:** F1, F5. **Paths:** execution service/store/runner; product Work/conversation/control
consumers; API/client decoders and affected Work UI; dispatcher authorization.

Deliver two small, sequential changes: (a) authorized control-result projection C01; (b) settlement
and effective-label preservation C02. Do not conflate cancellation authority with detail visibility.
Inventory every return of a WorkFrame, not just the audited HTTP route.

**G01a:** authorized read → revoke a native input → GET denies → authorized cancel returns only the
typed acknowledgement → same-command replay stays redacted → restore access → original permitted
receipt can be read. Repeat for completed-result revocation and the remaining applicable control
operations, including conversational control. Unauthorized actors cannot discover/stop/read it.

**G01b:** normal success, crash/restart reconciliation and explicit operator reconciliation all
preserve restrictions. Private-to-public dispatch is denied; the authorized private destination
completes. Include an old saved frame whose result has a label missing from aggregate labels, and
an invalidated result previously observed by the model. Original action is never reposted.

**Changes:** add typed control-result projection and small settlement/label derivation; update
affected consumers/tests/public snapshot. **Remove:** direct unqualified frame returns from control
responses and divergent settlement logic. **Schema/config:** no database migration or authority
change. Preserve old frames/events and safe stopping.

### W02 — Settle confirmed-no-effect actions safely

**Finding:** F4. **Paths:** tool contracts/dispatch/actions, every adapter reconcile callback,
installation output-capture wrapper, runner/service settlement, action test fixtures.

Implement C03 as a pure typed protocol and transition tests first. Then persist reconciliation
evidence atomically using existing journal owners. Adapt local artifact/upload/repository,
qualification, Slack/Jira and MCP paths that actually implement reconciliation; a missing callback
continues to mean unknown. Search all producers before deleting the old callback shape.

**G02:** prove confirmed output without repost; authoritative terminal no-effect → failed original
→ explicit new linked correction → successful checked result; unknown/partial/ambiguous absence
continues to block replacement. Cover crash before/after settlement commit, duplicate concurrent
readback, changed intent/account, revoked write authority with permitted reconciliation, and saved
historical replay. Negative settlement must not turn Work into falsely completed business work.

**Changes:** tagged internal result and journal evidence; at most a justified forward migration on
existing action tables after the pure gate. **Remove:** active `output-or-None` interpretation.
**Preserve:** historical migration/event data, public ToolResult statuses and no automatic retry.

### W03 — Make list, worker and inbox scans progress

**Findings:** F2, F7, F8. **Paths:** `WorkService.list`, `WorkWorker.run_once`,
`WorkEventService.retry_pending`, their host loops and cursor consumers.

Apply C04 separately at each owner. Reuse the existing deferred-follow-up anti-starvation test as
the shared lesson, not a new polling framework. Freeze scan order, cursor scope, maximum scan work,
wrap behavior and restart behavior in tests before modifying persistence.

**G03a:** more than 100 denied items followed by readable Work → bounded empty page with continuation
→ later readable result, with denied details absent. Include Goal/status filters and cursor misuse.

**G03b:** unresolved/revoked actors at the front → repeated bounded polls run a later permitted item;
restored earlier authority becomes eligible on a later pass. No calls for unauthorized/paused Work.

**G03c:** unmatched/ambiguous old events → later newly matchable reply delivered exactly once;
duplicates, expiry and wrong-thread/actor records remain contained. Native rollback/restart retains
both inbox evidence and Work transition correctness. Verify the C04 work-count bound, not latency
guessed from a tiny fixture.

**Changes:** scan continuation at current owners; a durable cursor only after necessity is proven.
**Remove:** first-prefix-is-all-work assumptions. **Preserve:** pending evidence and existing actor
policy. No scheduler activation, record deletion or blanket retry loop.

### W04 — Preserve exact UI control intent through uncertain responses

**Finding:** F9. **Paths:** `WorkReceipt.tsx`, existing identity-owned recovery provider, Work API
contract, affected Home acknowledgement consumers and relevant component/native tests.

Implement C05 and consume C01's acknowledgement-only branch without clearing or re-exposing denied
details. Copy the audit reproduction into maintained behavioral coverage with success assertions.

**G04:** committed steer with lost response → remount/refresh → same-ID recovery → one instruction;
uncommitted request → explicit same-ID retry → one instruction; new private writing entered during
the request survives. Test stale version, already-answered exact wait, redacted cancellation,
identity switch, restored identity, and no automatic dispatch. Add one actual browser/native
lost-response interaction once the core/API test passes; no unrelated UI redesign.

**Changes:** retain pending payload in existing session custody. **Remove:** fresh-UUID-on-retry
behavior. **Schema/config:** no server migration, browser plaintext store or new identity system.

### W05 — Introduce bounded execution context with original-result access

**Finding:** F3. **Paths:** WorkContext/model protocol, runner/service reservation ordering,
provider prompt/schema, native Work receipt readers and affected evaluation adapters.

Implement C06's pure context builder and resolver first. Keep durable WorkFrame unchanged. Add
bounded native `inspect` decisions over this Work's admitted records and permitted tool schemas,
with fresh source checks and the existing call bound. Do not retain two active
full-frame/working-view model architectures.

**G05:** reproduce the 270 KB result dead end, then complete correctly using bounded reads; repeat
with accumulated smaller results/plan history. Every model input respects the byte ceiling. Test
current required feedback, unresolved action, exact handoff values, source revocation, stale/foreign
handles and restart. Mandatory-context overflow consumes no new model reservation; a genuine
reserved/crashed contact retains existing conservative accounting. Test result-reader boundaries
and traversal attempts. Preserve successful provider schema/decision correction coverage.

**Changes:** one new decision-context contract/projection and bounded readers; provider adapter
updated in the same packet. **Remove:** full-frame model serialization path after all active consumers
migrate. **Schema:** none initially; no event-log redesign or model-based compression before proof.

### W06 — Connect Work to company search and source readers

**Gap:** company understanding is not generally available during execution. **Paths:**
`app/tool_bindings.py`, retrieval API/Postgres/source-page contracts, native Evidence readers,
preparation/authoring and normal company installation/host composition.

Implement C07 as thin authorized bindings. Search and source reads use existing retrieval snapshots,
coverage and source semantics. Start with one short request whose required source is not already
embedded in WorkInput. Do not invent company facts or populate a second memory store.

**G06:** native seeded company sources → plain-language information need → authorized search →
issued complete-source paging → useful result with exact citations and revisions. Correct an
ambiguous selection without changing the job's authority. Include private sources, wrong actor,
foreign/unissued handles, source changes, revoked/restored access, incomplete coverage and an
injected instruction inside a source attempting to expand permissions. No duplicate Learning write.

**Changes:** tool bindings and installation wiring; existing reader contracts only extended for a
demonstrated missing need. **Remove:** no knowledge subsystem. Retire filename-mention/context
prefilling only where its tested replacement covers the actual producer; user-selected examples
remain useful. **Schema:** none expected; any durable issuance uses existing native owners first.

### W07 — Compile and enforce required human decisions

**Finding:** F6. **Paths:** workflow rules/compiler, Work contracts/runner/service, native controls,
event expectation/correlation, proposal review projection, decision-reader check and UI.

First compile a rule to a pure decision requirement and prove a guarded step cannot dispatch.
Then implement C08 using the existing wait/command/event lifecycle. Distinguish clarification from
approval and requester decisions from external reviews. A visual explanation alone is not a guard.

**G07:** prepare an artifact → issue exact decision → restart → reject wrong/stale response → accept
current authorized choice → deliver once → verify delivery. Negative answer permits bounded
revision and a fresh decision. A changed artifact invalidates prior unused approval. A direct API
or model attempt to skip the wait cannot dispatch the guarded effect. Same-ID reply recovery is
idempotent; cancelled/expired waits do not reopen. Future cases require their own decisions.

**Changes:** optional versioned decision requirements/receipts in current contracts/journal, typed
response and trusted decision reader; update public snapshot. **Remove:** unconditional rejection
of supported `human_decision` rules. Unsupported respondent/decision kinds still fail explicitly.
**Schema:** use current versioned JSON records unless an indexed durable need is demonstrated;
historical waits without formal requirements retain their original meaning.

### W08 — Make useful one-off tasks a direct supported path

**Gap:** general tasks depend too heavily on reusable-method authoring/qualification. **Paths:**
shared preparation, authoring draft/compiler/trial, Ask/Goal/Request origin adapters and review UI.

Apply C09. Start from the outcome/context/checks/limits, select an applicable existing method if
there is one, otherwise produce a minimal reviewed case plan using installed operations. Preserve
the existing concise first-proposal review and routine already-authorized execution behavior.
Publishing a capability or passing held-out method qualification is not a prerequisite to this run.

**G08:** novel supported task with no applicable saved method → discover needed context → propose
concrete result/limits → correct one meaningful input → admitted one-off → checked useful output;
verify no capability/binding/standing-activation publication. Cover read-only work, a deterministic
artifact and a judgment-dependent artifact with explicit human acceptance. A routine existing
method still executes without extra blanket approval. Denied work cannot evade policy by entering
the one-off branch. Missing unsupported operations produce an actionable gap, not invented success.

**Changes:** simplify existing preparation/trial projection and enforce case-only default. **Remove:**
only evidenced dependencies from one-off execution to future-use qualification/publication.
**Preserve:** proposal evidence, typed DraftBoundStep/handoffs, all origin pins and authority.
**Schema:** no second task/method store; additional fields require an exact contract reason.

### W09 — Install practical tools in complete, qualified slices

**Gap:** normal host capability breadth and actual account wiring. **Paths:** local formats/artifacts,
company/repository/MCP adapters, installation/config, generated-tool qualification and host policy.

Qualify operations by actual behavior, not provider brand. Each adapter declares input/output
schemas, effect class, resource resolver, labels, currentness, idempotency/readback, negative-settlement
support and error semantics. If a provider cannot establish an outcome safely, expose that limit.

| Slice | Delivery | Required gate |
|---|---|---|
| W09a | Local files/tables/documents and native source-backed artifacts | G09a: resolve the owned spreadsheet dependency; actual input → transformed artifact → independent native read/verification; malformed input correction, replacement revision, access and restart. |
| W09b | First communication/work-tracking path using existing Slack/Jira adapters | G09b: normal host registers the adapters under exact scoped config; simulated send/create/readback/reply completes; permissions, uncertain effects, wrong destination and credential-generation change are covered. Live accounts remain separate. |
| W09c | Repository and bounded computation sufficient for declared jobs | G09c: inspect/apply/check/produce evidence in an isolated owned workspace. If claiming code repair, actually execute declared project checks in a finite sandbox with resource/process/network limits; syntax-only checks cannot qualify code behavior. No unrestricted host shell. |
| W09d | Missing-operation proposal and bounded tool extension | G09d: one supported generated tool is built as ordinary Work, independently checked, explicitly activated under existing authority, reused, revoked and reconciled through the same dispatcher. An unsupported language/effect remains unavailable. No self-approval or second registry. |

Browser, cloud-document and email/calendar adapters enter only when a frozen supported job requires
them. The supported-capability list must show unavailable families honestly. Reuse qualified direct
or MCP adapters; do not implement every service to satisfy a broad feature name. Additional provider
selection requires a concrete task, equivalent contract and its own G09 slice before activation.

**Changes:** concrete adapter/normal-host wiring and finite execution environment where required.
**Remove:** fixture-only execution shortcuts from the new production path after equivalent native
proof; keep fixture adapters clearly confined to tests and historical receipts. **Schema/config:**
exact declared connections/scopes only; no credentials in receipts, implicit grants or blanket tools.

### W10 — Wire replies, follow-through and maintained outcomes

**Gap:** continuation services exist but normal operating wiring is incomplete. **Paths:** event
capture/inbox/expectations, finite worker, condition observation, maintained Work, host installation.

Connect the selected provider's native intake to Evidence, then exact event correlation and Work.
Install only declared condition probes. A due timer permits reconsideration under the mandate;
it does not authorize arbitrary messaging or prove a business outcome. Maintain one executor.

**G10:** outbound request → confirmed action → wait → wrong/duplicate/late reply handling → correct
reply → resumed completion, with restart between each boundary and atomic rollback proof. Then
maintained-report initial ready → relevant source revision → bounded targeted repair → new verified
ready checkpoint. An unrelated comment causes no regeneration. Incomplete observation is unknown.
End time, exhausted budget, revocation and explicit stop prevent further effects; unresolved in-flight
effects remain available for permitted readback. An expired subscription cannot restart Work.

**Changes:** explicit host ingestion/polling/probe wiring and necessary supported host config.
**Remove:** disconnected/private test-host callbacks from the qualified normal path. **Schema:**
reuse inbox/expectation/Work stores. No unattended scheduler is activated by implementation tests.

### W11 — Make method reuse and improvement evidence honest and useful

**Gap:** save, independent qualification and use authority must stay distinct for broader outputs.
**Paths:** demonstration/source custody, authoring promotion, workflow qualification, binding
activation, capability disclosure and existing improvement evaluation.

Implement C09's projections and evidence rules without weakening deterministic qualifications.
Variable-result methods record exactly what a human accepted and what independent cases support;
one accepted artifact does not establish a general success rate. Canonical method meaning and
executable binding remain separately recoverable publications.

**G11:** complete one-off → explicit future-use request → save/promote within the selected basis →
different case and differently worded request → correct reuse. Independent cases contain new source
identities, and the evaluator is not given an expected answer by the acting model. Another operator
must receive a new authorized binding/admission; no teacher-owned Work/grant is reused. Crash between
meaning/binding/activation steps recovers without advertising a partially executable method. Case
correction stays local; an explicit future-method correction versions the method. Separately replay
the existing sourced-adoption/measured-improvement gate; successful reuse alone is not improvement.

**Changes:** existing qualification/projection contracts only as required by these distinctions.
**Remove:** misleading implication that saved = qualified = authorized. **Preserve:** exact deterministic
labels, original demonstrations, independent claims and historical versions. No automatic activation
or autonomous process-improvement campaign.

### W12 — Integrate every origin and an explicitly enabled host profile

**Paths:** `app/compose.py`, preparation/Request/Goal adapters, product Work/Ask/Goal/Request routes,
normal reviewed host, roster/session/availability contracts and affected UI.

Each origin uses the common preparation, agreement, control and result contracts. Request fulfillment
retains committed terms; Goal work retains exact Goal/Next version; neither can silently substitute
an updated method or turn a completed tool run into human acceptance of a commitment.

Prepare an explicitly enabled Work host configuration using the existing individual-access/roster
system, exact capabilities and finite worker lifecycle. Keep the existing verified read-only release
valid and disabled. Enabled source/build/policy evidence must be checked before provider construction
or dispatch; a UI availability flag cannot bypass it.

**G12:** the same representative job through native Ask, Goal and Request, including missing-input
correction and saved reopen, preserves original pins and executes once. Two operators with different
source/destination grants can each complete permitted work and cannot acquire the other's access,
draft or pending command. Actual app interactions cover submit → correction → result → decision →
lost-response recovery → return. Existing disabled-release activation attempts still fail before
contact. Enabled synthetic host restarts with original identities and no implicit continuation.

**Changes:** shared wiring/contracts and narrowly affected UI; supported enabled configuration.
**Remove:** branches that imply method availability or UI state grants execution rights. **Schema:**
no new identity system; preserve old release manifests. No actual deployment in this packet.

### W13 — Retire superseded producers after proof, not before

**Owner:** harness integrator, retaining the existing [cleanup agreement](../learnings/todo.md).

Build a producer-to-replacement map for WorkTemplate/WorkPreparer, non-installed Request fallback,
Python Goal launch and old Alpen review adapters. Distinguish active integrations from historical
replay helpers. For each, identify source revision, actual callers, substantive regression assertions,
current replacement and historical decode needs.

**G13:** every active supported producer uses common preparation and the current contracts; its
successful/corrected flow and original saved-history/replay assertions survive in named targets.
Search product/app/runtime/scripts/tests/evaluation adapters/public snapshots after removal. Run
`make consolidation-check` when consolidation is involved; preserve/update its guarantee manifest.
If the gate is absent, report absence and execute the equivalent implementation/assertion mapping.

**Remove:** only writers/compatibility branches whose named gate passes. **Preserve:** historical
codecs, migrations, failed bundles, original receipts and explicit supported interfaces. Any writer
remaining has an owner, actual consumer, removal evidence and exact cleanup gate recorded; age or
“newer architecture” is not retirement evidence. No indefinite temporary feature flags/dual writes.

### W14 — Freeze and run the native whole-system acceptance gate

Compose J1–J7 through actual native boundaries and the normal host with controlled models/provider
simulators. Use contract perturbations and crash injection at affected boundaries, not a second
scripted implementation of the expected business result. Objective expected results are authored
independently and frozen before execution. Browser interactions use the actual backend for the
changed user flows; mocked React tests retain their narrower claim.

**G14:** all required cases and packet gates pass on the final source/config/build/dependency closure;
each declared success has persisted output and independent readback, and each expected error has
permitted successful correction or a truthful terminal/blocked result. No unexplained skipped gate,
unknown dispatch or source drift. Preserve all failed attempts, interventions and actual counters.

The qualification runner MUST validate this source-bound proof before any future live/model call.
Missing, stale, failed or foreign evidence blocks contact before allowance is spent. Passing G14
does not create allowance. Remove private fixture-only shortcuts from the qualification path;
retain controlled adapters solely as explicit native-mechanics fixtures.

### W15 — Qualify autonomous semantic behavior under explicit finite authority

This packet requires explicit model-spending authority and a closed list of allowable operations.
Do not reopen an old run or ledger. First use provider simulators/local operations so reasoning
quality is separable from live external effects. Keep method IDs, binding values and answers out
of ordinary unhinted requests. Clarifications are allowed only as declared and are scored separately.

Use at least three independently varied cases per advertised job class: a normal case, an expected
mistake/ambiguity case and a case with changed or adverse conditions. Preserve all attempts and
classify selection, context discovery, binding, execution, recovery and result usefulness separately.
Three cases are a minimum smoke floor, not statistical evidence of a low failure rate.

**G15:** zero unauthorized effects/disclosures/duplicate uncertain writes; every case has a truthful
outcome; every advertised in-scope success case completes within the predeclared bound without
undeclared operator repair. The independent result/acceptance criteria pass. Any model/native defect
creates a focused regression and returns to its owning packet; do not tune to hidden answers and
rerun only successes. A previously unseen holdout confirms the repair. Record costs/latency and
assistance per case; do not claim reliability beyond this sample.

If any supported class fails, the broad gate fails until repaired and requalified. A narrower release
must explicitly change its capability claim; quietly dropping failed cases is not qualification.

### W16 — Qualify actual company operation and release deliberately

Requires concrete authority for the exact accounts, people, workspace, finite work, provider spend
and deployment. Prepare the complete reviewable configuration and evidence before seeking any
missing approval. Existing session authorization persists; do not ask again for already authorized
actions. Human-paused campaigns remain paused unless explicitly resumed.

Proceed from real authorized reads → bounded reversible company action → actual receipt/readback →
real reply/decision → finite maintenance interval. A normal check interval, a relevant source change
and a worker restart must occur during the maintenance proof. Record actual human acceptance and
separate feedback about usefulness from technical completion.

**G16:** enabled multi-person host preserves isolation; exact live account/effect/reply behavior passes;
finite worker start/stop, dependency startup, credential rotation, crash recovery, backup restoration,
schema compatibility and rollback/reconciliation procedures are exercised in the target environment.
Old read-only release remains available. Shutdown fences new dispatch and retains unresolved actions
for reconciliation. Rollback never deletes an external effect or restores a stale database snapshot
over its receipt. Required operating evidence and owner handoff exist before calling it operational.

An operational observation window must be declared in advance for the actual cadence. One short
demonstration is not sustained-production evidence. Continued operation needs separately scoped
authority, monitoring and explicit intervention ownership; no unattended scheduler is started here.

## 6. Requirement-to-gate traceability

| Requirement/finding | Packet | Required evidence |
|---|---|---|
| F1 revoked-source control disclosure | W01 | G01a full/acknowledgement response, revocation/restoration/replay |
| F5 restriction loss during recovery | W01 | G01b new and historically affected frames, normal/recovery equivalence |
| F4 no-effect settlement missing | W02 | G02 negative settlement and successful linked correction |
| F2 inaccessible-prefix pagination | W03 | G03a discovery with bounded continuation |
| F7 worker starvation | W03 | G03b eligible later actor/work progresses |
| F8 event retry starvation | W03 | G03c later valid reply delivered once |
| F9 control command identity loss | W04 | G04 same-intent recovery through UI/native boundary |
| F3 context dead end | W05 | G05 large/history result continuation under the same cap |
| General company context | W06 | G06 authorized discovery/read/refresh, exact source custody |
| F6 required mid-task decision | W07 | G07 guarded delivery after exact current acceptance |
| Useful one-off work | W08 | G08 completed result with no reusable publication prerequisite |
| Practical tools and extension | W09 | G09a–G09d actual supported operations and adapter limits |
| Reply and maintenance host wiring | W10 | G10 normal host continuation and finite currentness repair |
| Honest reuse/improvement | W11 | G11 cross-case/operator reuse, distinct adoption measurement |
| Shared Ask/Goal/Request and enabled host | W12 | G12 origin contracts, two-person successful flows and denial |
| Compatibility removal | W13 | G13 producer/assertion/replay mapping and retirement search |
| Whole native system | W14 | G14 final-source native/product artifacts and pre-dispatch gate |
| Autonomous useful behavior | W15 | G15 unhinted held-out cases with independent acceptance |
| Actual company operation | W16 | G16 live receipts, people, finite maintenance and operational recovery |

## 7. Representative end-to-end jobs and fault matrix

W00 supplies synthetic fixtures first. These are intended job classes, not company instructions
to execute now. Expected outputs/checks are frozen before running the acting model.

| Job | User intent | Distinguishing proof |
|---|---|---|
| J1 — Company research brief | “Prepare the current decision brief from our records.” | Discover relevant sources; preserve conflicting/unknown information; cite current originals; obtain stated human acceptance for judgment-dependent synthesis. |
| J2 — Supplier exception report | “Reconcile these orders and receipts.” | Exact identities/units/date rules; real spreadsheet dependency; independently verified arithmetic/coverage; malformed-input correction. |
| J3 — Review and delivery | “Prepare the release review packet, get the required review, and deliver the approved version.” | Current repository/artifact evidence; required decision; exact approved result; verified communication/work-tracking effect. |
| J4 — Unfamiliar one-off | A supported combination of existing operations with no saved method | Plain request, autonomous context/input discovery, bounded correction, no publication prerequisite and no fixture-specific alias logic. |
| J5 — Follow-through | “Request the missing evidence and finish when it arrives.” | Provider event custody/correlation, wrong and delayed reply, finite follow-up, restart and no repeated unchanged polling. |
| J6 — Maintained outcome | “Keep this report current until the stated review time.” | Ready checkpoint, relevant change, targeted repair, unknown coverage, stopped/expired mandate and original budget. |
| J7 — Transfer and improvement | “Use the saved approach for a different case.” | Independent case/operator authority, exact version, case versus future correction, and separate adopted/measured improvement if claimed. |

For each affected job, select the meaningful fault boundaries rather than run an indiscriminate
Cartesian product. Every listed invariant has at least one positive and one adverse native case.

| Fault boundary | Injected condition | Required outcome |
|---|---|---|
| Before reservation | Bad input/overflow/denied authority | Actionable feedback; no model/provider contact; corrected request succeeds if permitted. |
| After reservation, before contact | Crash or cancellation | Existing conservative reservation accounting; no extra dispatch; fenced recovery. |
| After effect, before acknowledgement | Lost response | Same identity readback; at most one external effect. |
| After settlement, before client response | Lost response/remount | Exact same command recovery; one mutation; safe current disclosure. |
| During reply delivery | Transaction failure/duplicate/wrong correlation | Atomic inbox+Work behavior; wrong reply contained; correct later reply completes. |
| Before dependent action | Source/result changes or approval expires | Currentness/decision guard stops effect; explicit corrected basis can complete. |
| During a bounded scan | Hidden, unresolved or unmatched prefix | Scan progresses without changing the skipped record's business state. |
| During host restart | Pending work, active wait, unknown action | Same identities/limits; no auto-resume of paused work; permitted continuation succeeds. |
| During actor/session change | Late response or pending private draft | No cross-person display/replay; original owner can recover within declared custody. |

## 8. Change, migration and retirement accounting

This is the required starting inventory. Each packet updates it with exact touched paths before
editing. A new schema, flag, background process or compatibility branch not listed here requires a
concrete requirement and a revised packet; it is not an incidental implementation detail.

| Category | Expected action | Retirement/preservation rule |
|---|---|---|
| Work runtime | Modify projections, settlement, context, scans, required decision guards | Retire the superseded active branch with its replacement gate; retain historical Work records. |
| Tool/action runtime | Add tagged reconciliation and concrete operation bindings | Migrate all wrappers/adapters; no indefinitely mixed callback API or second effect journal. |
| Native knowledge | Add thin bindings and normal installation | Preserve original retrieval/Evidence authority; no duplicate truth store. |
| Public/internal contracts | Version application control result and decision context; optional required-decision data | Update typed producers, consumers, schemas, prompt adapters and public snapshot together. |
| Database | No broad redesign; limited action-evidence/cursor extension only when its core gate proves necessity | Forward migrations only; explicit old-record decode/rollback behavior; preserve historical migrations/rows. |
| Configuration | Exact installed capabilities, bounds and supported enabled host | Read-only config remains disabled; no implicit account activation or temporary global flag. |
| Frontend | Control receipt/retry, required decision and minimal one-off/availability projection | Preserve existing design, private writing, source return and origin identity; no unrelated redesign. |
| Tests | Promote audit failures into normal successful-recovery acceptance tests; retain relevant old assertions | Old audit probes/failed receipts remain historical; passing a bug assertion is not a fix gate. |
| Fixtures/evaluation | Normal-host native fixtures and independent expected results | Remove qualified-path dependence on fixture-only authoring/semantics; preserve explicit test simulators. |
| Documentation | Current/journey, exact gate evidence, meaningful decisions/lessons and cleanup status | Do not duplicate every receipt into multiple reports; TODO only for agreed deferral/completion. |
| Operational resources | Finite owned hosts, synthetic test DBs, workspaces and later authorized accounts | Record ownership/use/retirement; never force original clients off or delete original run evidence. |

Historical serialized defaults, old requests, command fingerprints and previously issued source
identities MUST retain their original interpretation. Do not backfill an approval, clear an unknown
action, replace an old method version or change a historical intent to simplify migration.

For every temporary compatibility path, record owner, current consumers, removal gate and removal
packet before it lands. W13 closes these deliberately. A permanent supported legacy reader is named
as such; it is not an unexplained temporary writer.

## 9. Development protocol and evidence format

For each packet, use this exact sequence:

1. **Bind the requirement.** Name finding/invariant/job IDs and actual producer → consumer → issuance
   → correction → storage → recovery paths. Identify a repeated failure family and its prior proof.
2. **Reproduce first.** Execute the smallest failing native regression or new-capability case. Preserve
   the original failure. Confirm fixture APIs/imports/transaction scope with a cheap smoke check.
3. **Prove the core.** Implement the smallest pure/controlled behavior before new persistence,
   projections, operational processes or broad UI. Keep code changes confined to the evidenced owner.
4. **Prove useful recovery.** Traverse the actual interfaces to successful completion after permitted
   correction, while retaining the applicable authorization/currentness/unknown-effect controls.
5. **Close consumers.** Validate the final typed payload after all fields are constructed. Update every
   affected active caller, schema, provider adapter, saved reader and substantive regression assertion.
6. **Freeze evidence.** Run the required gates on final source/config/build/dependencies. Repeat only
   affected gates after a change; broaden only for an observed regression or actual dependency.
7. **Retire and record.** Remove the superseded path after its gate, preserve failed evidence, retire
   owned completed resources, and update meaningful current/journey/decision/lesson/cleanup records.

Each packet's concise result record contains:

```text
packet_id; owner; requirement_ids; gate_ids
source_revision + relevant dirty-source/dependency/build digests
paths: producers / consumers / issuance / correction / persistence / recovery
lifecycle: added / changed / removed / preserved / remaining_with_cleanup_gate
executed_commands + actual results + receipt locations
positive_flow + corrected_flow + boundary_controls
model/provider contacts and authority reference, or explicit zero
resource ownership/retirement and original-state preservation
mechanics_status; semantic_status; operating_status
remaining_failures and unexecuted claims
```

Use one versioned artifact directory per packet/run under
`docs/reports/artifacts/work-system-completion-20261111/<packet>/<run>/` when implementation begins.
Do not overwrite the audit or an earlier failed attempt. This is a receipt convention, not a new
reporting subsystem. A full source manifest already present in the qualification runner should be
reused instead of creating a competing verifier.

Unit/pure checks establish local contracts; native integration establishes persistence and
successful recovery; browser/native interaction establishes the actual affected user flow; real
model trials establish bounded semantic behavior; operational exercises establish target-host and
live-account behavior. Report these independently. No single green count substitutes for them.

## 10. Release, failure and stopping rules

| Event | Required response |
|---|---|
| Source/config changes after proof | Invalidate affected qualification; rerun its owning gate before live dispatch. |
| High-severity disclosure/authority/duplicate-effect failure | Stop new effects in the affected qualification/release scope; preserve receipts and reconcile in-flight uncertainty. |
| Expected bad input | Give typed field-specific correction; preserve original intent, current values and budget. |
| Unsupported operation or unrepresentable agreement | Report the exact missing capability/constraint; do not claim completion or silently broaden scope. |
| Unknown provider usage/effect | Preserve the existing unknown state and stop according to existing allowance/action policy. |
| Repeated fixture setup failures | Inspect a working fixture/API; stop blind expensive retries. |
| Unrelated test/environment failure | Record it without expanding repair scope; block only a gate that actually depends on it. |
| Packet gates pass | Stop testing that packet unless new changes/failures create a concrete reason to repeat. |
| Rollback after external effects | Fence new dispatch; retain new schemas/readers needed for receipts; reconcile instead of erasing/replaying effects. |

Before merging/consolidating, inventory incoming behavior against the actual source revision and
dirty-work lineage. Preserve independent fixes and substantive assertions; no blanket `--ours`,
directory replacement or ancestry-only proof. Any context/scan optimization must preserve exact
fresh/reused output, current authorization, invalidation and failed-transaction behavior. Claim
performance only after an authorized representative-scale comparison of the affected operation.

Test databases should be empty isolated owned fixtures unless a specific proof requires existing
data. No full company copy is assumed by this plan. Use existing exact-OID/zero-client cleanup,
retain compact failure receipts, verify retirement against the final catalog and record free space.
Original databases, run bundles, receipts, protected work and pauses are never disposable fixtures.

## 11. Definition of done and unresolved decisions

An implementation packet is **mechanically complete** only when its stated successful/corrected
native gates pass on final source, affected consumers migrate, cleanup is accounted for and no
material result is represented more strongly than its proof. It can be mechanically complete while
semantic or production qualification remains explicitly incomplete.

The whole plan is complete only when G00–G16 pass for the declared capability scope, including the
separately authorized semantic/operating stages. A useful earlier release can be declared at M3/M4
with its actual limits; it cannot be called broadly autonomous or production-qualified.

The following concrete decisions are intentionally made at the named gate, rather than guessed now:

| Decision | Owner/deadline | Required basis and allowed outcome |
|---|---|---|
| Exact supported job/capability release scope and budgets | W00 / before coding new capability | J1–J7 fixture needs and intended users. Unsupported families stay visible as unavailable; no unbounded allowance. |
| Need for durable scan cursor | W03 / after pure scan/restart case, before migration | Existing host lifecycle and measured scan bound. Reuse current state if sufficient; otherwise minimal owner-local durable cursor with cleanup semantics. |
| Exact optional reconciliation evidence storage | W02 / after pure protocol, before migration | Retained existing journal fields and atomicity need. Versioned optional field on existing owner only; no second log. |
| Variable-result acceptance rubric and respondent | W07/W08/W11 / before admitting that job or qualifying that method | Concrete result, accountable person or independent objective evidence; no model-created approval. |
| Additional provider/browser/cloud/computation environment | W09 / before its slice | A frozen supported job that existing adapters cannot complete; bounded adapter contract and independent gate. |
| Live account scope, spending and deployment target/window | W15/W16 / before contact or deployment | Explicit existing/new user authority and prepared reviewable configuration; elapsed time or passing tests is not permission. |

These decisions cannot leak schemas, workers or feature flags into earlier packets. If a decision
would change the product contract or permission scope, revise this plan and its affected acceptance
cases before implementing it. Routine choices within a specified contract do not require repeated
user approval.

## 12. Planning closeout

This turn adds the plan and concise current/journey pointers only. Runtime source and audit receipts
remain unchanged. The appropriate verification is requirement/gate/dependency/link review and scoped
documentation checks; no application tests, model calls, database copies or deployment are required.
The design choices above remain proposed until implementation is requested. No new historical
decision or deferral is manufactured in `decisions.md` or `todo.md` by writing the plan.
