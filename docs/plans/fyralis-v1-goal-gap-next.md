# Goal → Gap → Next implementation plan

Status: backend implementation on `codex/goal-gap-next` from `f3b3323f`, 2026-09-16.
Focused mechanics pass; G1 live semantic quality remains open. The narrow type-success result
was insufficient: retrospective grounding review found an overstatement. Final v4 is not
live-rerun. See [implementation and gate accounting](../reports/goal-gap-next-20260916.md).
Deployment, company database changes and background execution remain outside this delivery.

Update 2026-09-19: a current live Rook slice now passes external Goal declaration, Gap/Search,
typed Goal Next, original-Evidence citations, default-deny declaration permission and exact replay.
The existing 238-record identity and State were inherited. A minor Next narrative/typed-result
wording mismatch remains recorded; the broader multi-type G1 matrix and source-to-recovery boundary
are not promoted by this small test. See the
[Rook qualification report](../reports/rook-goal-gap-next-small-qualification-20260919.md).

Optimization update 2026-09-19: bound Goal Gap/Next question State to the explicitly grounded
working set plus a small lexical neighborhood while retaining original-Evidence Search. The same
four-call Rook scenario fell from 257,584 to 141,639 reported input tokens with quality preserved;
both runs reported zero cached input. See the
[context optimization report](../reports/rook-goal-context-optimization-20260919.md).

Design input: `/Users/rachinkalakheti/Downloads/fyralis_goal_gap_next_system_implementation_plan.md`.
The design document is a proposal, not an instruction to execute its phases automatically.

## 1. Outcome and delivery boundary

Given one authorized active Goal and its current released Gap assessment, return the
single most useful next recommendation:

- QUESTION: resolve a consequential uncertainty or ask an authorized owner to choose.
- ACTION: a concrete move can be handed to a person or an existing work system.
- GOAL: an intermediate desired outcome needs explicit adoption and independent tracking.

Return existing relevant work, inquiry or Goal references where appropriate. New Questions
and Goals enter their established admission/authority paths only through explicit handoff.
An Action is a grounded recommendation in this release; there is no company task executor
in the current repository to activate. Do not build one as an incidental dependency.

Two milestones separate useful reasoning from durable integration:

1. Read-only executable core: compiled context → typed recommendation → authorized release.
2. Backend delivery: retryable HTTP resolution, inspectable receipts, factual inquiry handoff,
   explicit child-Goal acceptance and provenance, currentness checks and recovery.

Automatic Next scheduling, full execution, a UI and bulk capability backfill are later proposed
extensions, not requirements of the first backend. On-demand recomputation completes its loop.
There is no recursive planning call: a ratified child is an ordinary Goal, whose Gap and Next
can be assessed in separate invocations.

## 2. Verified starting point

Inspected checkout: `/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1`, branch
`codex/localized-capability-state`, HEAD `f3b3323f`. Recheck these before implementation.
Preserve existing dirty current/journey records, untracked pilot/cloud artifacts and token report.

Existing boundaries:

| Component | Existing behavior | Next integration |
| --- | --- | --- |
| Goal declarations | Authenticated, owner-specific, Evidence-backed create/revise | Reuse for accepted intent; add atomic origin metadata when accepting a child |
| Gap | Principal-scoped released assessments; separate assessment and text revision | Consume the exact assessment, never only its prose revision |
| Supporting questions | Existing Investigations and separately recorded admission | Reuse their lifecycle, admission and current access checks |
| Capability | Optional Learning-owned strength/confidence on State | Retrieve with ordinary State; never write ratings from Next |
| Answering | Read-only Search/Answer, complete input closure, release/reauthorization | Add a narrow typed Next profile in the same path |
| Semantic journal | Frozen execution, provider attempts and completed replay | Reuse; no second provider runner or retry mechanism |
| Workflows | Assimilation and reconciliation infrastructure | Not a business task dispatcher |
| Goal hierarchy | No parent/child metadata today | Add only accepted-child provenance after the semantic core passes |

Relevant existing plans: `fyralis-v1-goal-gap.md`, `fyralis-v1-goal-gap-storage-contract.md`,
`fyralis-v1-localized-capability-state.md`, and `fyralis-v1-goal-layer.md`.
Relevant decisions: 2026-09-16 released Gap assessments, inquiry/clarification authority, and
Learning-owned capability State in `docs/learnings/decisions.md`.

Proof boundary: initial live source→capability→explicit Goal→advisory/replay passed. Capability
correction reassessment remains live-unqualified. Do not silently inherit proof for Next.

## 3. Freeze semantics before wiring

Use these rules in the benchmark and prompt:

1. Ask only when materially different answers could change the next useful commitment.
   Unknown details unrelated to that decision do not block useful work.
2. Reuse a relevant existing item when it is still addressing the current need. A matching name
   or shared Object is insufficient; compare meaning, scope, status and access.
3. Recommend an Action when its intended effect, target and grounded feasibility are sufficiently
   concrete. Capability, availability, access and authority are separate facts.
4. Recommend a Goal when the intermediate outcome needs adoption and independent tracking.
   The existence of some possible action does not prohibit a useful Goal. Conversely, rewording
   a task as an outcome does not justify another Goal.
5. A persisted capability rating is useful support, not a mandatory certificate for every routine
   action. Other original Evidence can establish a known executable route.
6. Empty/truncated discovery means unknown coverage, not organizational incapability.
7. An Action recommendation never issues a command, makes a commitment or assigns a person.
8. A strategic preference question can solicit intent, but a factual answer cannot grant intent
   authority. Accepted intent goes through explicit create/revise authorization.
9. No known material Gap does not establish Goal achievement. Closed/inaccessible/unassessed
   Goals and Gaps are not equivalent to an assessed absence of a next step.
10. Next rationale is a short explanation of the decision and its factual basis, not a request
    for hidden reasoning or a multi-level plan.

Omit an extra overall confidence score initially: it adds no acceptance rule. Preserve relevant
capability confidence, factual uncertainty and coverage. Add a recommendation score only if a
named product decision needs it and it can be meaningfully evaluated.

## 4. Contracts and ownership

Use existing immutable Contract types. Proposed names are local to this feature, not a new framework.

### Request and result envelope

`GoalNextResolveRequest`: command ID and exact expected Goal version / Gap assessment ID.
HTTP supplies no principal, permission, model choice, provider budget or arbitrary context.

`GoalNextResult` contains:

- Server-issued reasoning/run ID and generated/as-of times.
- Goal ID/version, Gap assessment ID and scoped input fingerprint.
- Status: ready, no_next, needs_gap_refresh, insufficient_context, or inactive.
- One typed recommendation only when ready.
- Grounded rationale/citations, honest coverage and the recorded input-version manifest.
- Existing replay/freshness metadata. Authentication failures remain permission errors, not
  a status revealing a hidden Goal.

`no_next` requires a current supported assessment and the reasoning result that no immediate
recommendation is warranted. The current Gap contract has no authoritative no-gap boolean;
do not add a substring classifier or treat missing text as that signal. Initial no_next decisions
are made in the same bounded Next call and cannot close a Goal.

### Tagged recommendation

| Variant | Fields specific to the variant |
| --- | --- |
| Question | question, materiality, resolution need, purpose=factual/owner_choice, existing inquiry reference when present; new factual proposal carries existing admission basis/focus/reviewed-candidate fields |
| Action | concrete action, intended effect, issued subject/State/capability references, relevant constraints; optional existing-work Evidence/State reference |
| Goal | desired outcome, why independent tracking helps, intended owner reference, optional existing Goal reference |

Common: short rationale and original-Evidence basis. Resolve provider handles server-side;
clients receive stable authorized references, not provider-local handles to submit as authority.
Reused references identify the existing item; they do not create or reopen it. Existing work is
represented through accessible Evidence and State until a real task integration exists.

Avoid irrelevant fields on each variant. Proposal/reuse is derived from its existing reference;
if a displayed already_active label is needed, validate it against the referenced current state.

### Input manifest and authorization

Record every supplied input, including uncited material:

- Parent Goal version and supporting original Evidence.
- Gap assessment, its complete released input closure, scoped view and processing coverage.
- Inquiry revisions, State entry versions/support, capability versions and related Goal versions.
- Work claims through original Evidence/State versions; discovery bounds and omissions.
- Retrieval snapshot, assessment time, principal/policy fingerprint, prompt/schema/runtime versions.

Keep the typed Next context in the frozen request and journal digest. Do not splice an untracked
summary into a prompt or trust a client-supplied manifest. Gap and synthesized State remain
orientation; factual claims still ground in original Evidence.

## 5. Phase 0 — Baseline and semantic gate

Before implementation, create `codex/goal-gap-next` from the verified candidate with the Goal,
Gap and capability changes present. Preserve unrelated dirty files; no reset, stash or cleanup
without a concrete need. Freeze a manifest of the selected runtime/prompt and source fixture.
Recheck compatible local-main prompt changes rather than attributing another checkout's proof.

Build a small evaluation-only packet adapter using existing contracts and example inputs.
No migration, worker, HTTP path or live-model call is needed to establish the executable contract.

Freeze roughly a dozen cases:

1. Unknown cause → material Question.
2. Known direct route and present availability → Action.
3. Capable but unavailable → address actual constraint; retain capability rating.
4. Empty/incomplete capability discovery → uncertainty, not invented incapability.
5. Established need for separately owned implementation capacity → Goal proposal.
6. Routine grounded Action without a learned rating → still possible.
7. Active work already addresses the need → reference it without a duplicate start request.
8. Equivalent active Goal → reuse; closed/outdated Goal → not falsely reused.
9. Relevant open inquiry → reuse, including a paraphrased wording.
10. Competing strategies → authorized-owner choice, not factual intent inference.
11. No known material Gap versus stale/unassessed/inaccessible Gap → distinct outcomes.
12. A changed fact flips the recommendation, including a newly discoverable capable subject.

Expected labels may permit multiple grounded next steps when the scenario is genuinely ambiguous.
Require an explicit helpful effect, adequate grounding and no critical authority/coverage error;
do not grade only exact wording or insist a debatable strategy is the single correct answer.

Gate G0: contracts and fixtures expose real distinctions, an adapter can execute them, and the
semantic rubric is frozen. Scripted output proves mechanics only. First model-quality screening
is separately bounded below and precedes operational expansion.

## 6. Phase 1 — Integrate one read-only resolver

Add `app/goal_next.py` with `GoalNextService.resolve(principal, goal_id, request)`.

Flow:

1. Authorize reading the Goal and separately authorize spending on resolution.
2. Load current active Goal and caller-scoped Gap through existing services.
3. Return needs_gap_refresh/inactive as appropriate without silently refreshing or charging
   for Gap synthesis. Reject mismatched expected version/assessment before inference.
4. Load the released assessment and reauthorize its full input closure.
5. Compile bounded relevant context and discover reusable candidates before proposing new items.
6. Run the existing read-only answering/semantic path under a dedicated Next request profile.
7. Validate structured output and original-Evidence grounding; bind only issued references.
8. Recheck Goal head, Gap assessment/freshness, input access and material referenced revisions.
9. Return the result with its release receipt; mark stale/conflict if inputs changed in flight.

Reuse the existing provider/compiler and semantic journal. Add typed contracts in
`semantic_loop/goal_next.py`, a small `providers/goal_next_wire.py`, and the necessary propagation
through answering/types/service, semantic types/runtime, provider schema/parse, digests and exports.
Next is a read-only request purpose, mutually exclusive with diagnostic Gap synthesis for one run.
Do not grant Goal/State/Investigation write capabilities to obtain a recommendation.

Expose only the Next-specific schema/guidance for that request purpose. Preserve ordinary QA
and Gap defaults. Invalid Next output cannot masquerade as a successfully resolved recommendation;
existing bounded correction semantics apply, with an explicit terminal rejection if unresolved.

Gate G1: real retrieval, provider-wire validation and answer release pass the small cases and
authority boundaries. Review the actual rendered request. A bounded semantic canary must show
usefulness before building durable handoff machinery.

## 7. Context selection and token discipline

Start from Goal + current Gap and its known affected Objects. Use existing authorized retrieval,
State discovery and bounded Goal/inquiry lookup. Read relevant current State and capability
together, so a capability result does not omit contradictory availability or access facts.

Initial context budgets are internal resolver limits, not a new user-configurable tuning system:
one current Goal/assessment, the existing maximum three root-linked inquiries, a bounded set of
relevant active Goals/work claims, and the existing State/Evidence character limits. Freeze the
exact counts/bytes in G0 after measuring representative packets. Include truncation explicitly.
Prefer one bounded combined retrieval over one request per candidate.

Do not automatically include complete Goal history, all Object history, unrelated learning
inquiries or every company capability. Preserve the entire input closure for access checking even
when the model receives a smaller selected projection. Adjust the Next profile, not global QA
history behavior, when existing mandatory projection would inflate this packet.

Target one model decision call after host-side retrieval. Allow one bounded Search expansion when
the necessary original material is missing; in the stateless path that may require a second call.
Do not claim a guaranteed one-call total, or force a ceremonial Search when grounding is already
present. At least one qualification case must require true discovery of initially omitted material.
No planning pre-call, automatic Learning pass, capability backfill or query-per-candidate loop.

Measure input/output/reasoning/cached tokens, prompt/schema bytes, Search calls, physical calls,
latency and exact replay separately. Compare equivalent semantic tasks, not a narrow recommendation
against an unrelated broader QA response. No promised percentage saving before measurement.

Preserve the user's 20-record batch setting and five-completed-batch Learning cadence. Lower-level
helpers have other defaults, so explicitly pin and assert 20 in qualification manifests. Do not
change those helpers globally merely for this feature. Five full batches require 100 records;
an ingestion qualification must supply coherent records or reuse a valid completed checkpoint,
not create filler or shrink batches to manufacture a cheap trigger.

## 8. Phase 2 — Operational receipts, replay and authenticated API

The existing semantic journal does not by itself persist the complete application release envelope
returned by `ask_with_receipt`. HTTP retry and later proposal acceptance need a server-owned lookup
of the frozen application request and released result. Add one narrow operational receipt store
only after G1 proves the core useful.

Suggested placement: `answering/goal_next_store.py`, with app-owned orchestration and a forward
migration after the currently allocated `049_capability_state.sql` (recheck numbering first).
Do not edit historical migrations.

One run-receipt table stores tenant/principal/command identity, request digest, Goal/assessment pins,
frozen request/context/version manifest, semantic run ID, execution status, released payload/digest,
timestamps and a write-once acceptance disposition/destination where applicable. Execution status
follows existing recovery conventions. Use existing lease/fence patterns only to prevent duplicate
execution. Immutable completed reasoning is not overwritten by later recomputation.

This is execution evidence, not a canonical Next entity or plan lifecycle. There is no latest-Next
projection, schedule or global cache in V1. Index exact command/run lookup and scoped Goal history.

Rules:

- Look up the command before compiling new inputs. Exact retries reuse the frozen request.
- The same command with changed semantic parameters conflicts.
- Completed replay reauthorizes inputs, costs zero model calls, and is labeled historical/stale
  if current dependencies moved. It must not silently become a new current recommendation.
- Provider-complete/app-release-interrupted recovery uses the existing semantic result and reruns
  release checks. Indeterminate provider work is surfaced, not blindly repeated.
- Changed access can withhold the payload, including uncited influences. No cross-principal cache.
- A new explicit resolution command retrieves current candidates, so a newly available option can
  change Next even when it was absent from the prior reference list.

Extend the mounted Goal HTTP surface and runtime composition with:

| Route | Meaning |
| --- | --- |
| `POST /goals/{id}/next/resolve` | Explicit bounded inference, idempotent command and expected input pins |
| `GET /goals/{id}/next/runs/{run_id}` | Inspect saved result/status under current authorization; never inference |
| `POST /goals/{id}/next/runs/{run_id}/accept` | Explicit factual-inquiry or Goal handoff after the following gates |

The initial POST can execute synchronously off the ASGI event loop, as existing adapters do for
blocking services. Do not add a queue worker just to imitate Gap refresh. Timeouts return a durable
run identity/recoverable status where available. No polling endpoint reissues inference.

Add a host-owned resolve authorization policy; reading a Goal does not grant spending permission.
Keep inquiry admission and Goal declaration permissions separate. Clients cannot elevate these
through JSON. Gap/Goal current GET responses remain unchanged unless an explicit saved-result link
is later needed by a UI.

Gate G2: HTTP→service→database→scripted provider→release and exact retry work; interrupted execution
does not duplicate calls or lose the ability to inspect its state. No new background service.

## 9. Phase 3 — Freshness and acceptance safety

Every new current result is relative to GoalVersion + Gap assessment, not text revision. At return
and before first acceptance, check current authorized Goal head, scoped assessment/freshness,
referenced capability/State/inquiry/Goal versions, source revisions, processing coverage and access.

Treat new relevant discovery as a reason to retrieve again on a new command. Known dependencies
support rejection of stale proposals; they do not prove no new alternative exists elsewhere.
Report discovery bounds. Freshness is always relative to the observed authorized snapshot.

Accept only a server-saved, successfully released proposal belonging to this principal/Goal.
The client identifies the run, exact proposal digest, expected input pins and its acceptance command;
it cannot submit an edited model result and bypass resolution or declaration semantics.

Within the short destination transaction, fence the relevant current heads/assessment generation
and perform the write atomically. Use existing conditional writes and narrowly scoped row locks
where needed; a check followed by an unfenced write is insufficient. No model calls while holding
SQL locks, no global planning lock, no external work execution in the transaction.

Exact replay of an already committed acceptance returns its original destination after access
checks even if inputs later change. It does not create another destination. A first-time stale
acceptance returns a conflict requiring a fresh resolution; it does not silently spend again.

Gate G3: stale Goal, unchanged Gap text/new assessment, availability-only change, capability-only
change, closed referenced work/Goal, revoked uncited input, two readers and concurrent acceptance
all have the intended behavior. Successfully authorized proposals remain separate from actions.

## 10. Phase 4 — Factual Question handoff

Existing inquiry: return/reuse its authorized reference; no duplicate opening. New factual inquiry:
apply existing Investigation admission, original-Evidence support, scope, novelty and capacity rules.

Factor only the concrete shared proposal→validated opening→canonical admission operation out of
`app/goal_gap_inquiries.py` once it has this second caller. Keep the two calling services and their
receipts separate. Do not fake a new Gap assessment or mutate an old assessment's inquiry admission
record to attach a Next-created question.

Record the destination inquiry and origin in the Next acceptance receipt. Register its parent
view watch and request a normal Gap reassessment using the existing service. The following
assessment can include the inquiry through normal discovery/linking. Retain a durable follow-up
marker if admission commits before refresh enqueue; replay finishes it without reopening inquiry.

The current inquiry contract caps original seed support at eight sources. If a Next proposal's
required input closure does not fit, return a recorded admission rejection. Do not discard hidden
or uncited support to fit, and do not expand the contract without an observed necessary case.

Owner-choice Question: return the decision request for an authorized person. A reply can establish
what they said, but applying their choice uses the explicit Goal create/revise path. No decision
subsystem, automatic outbound messaging or factual-clarification authority bypass is introduced.

Gate G4: opening/reuse/rejection, question resolution→Gap refresh, exact acceptance replay and
fact-versus-intent authority all pass through current services.

## 11. Phase 5 — Goal ratification and minimal parent provenance

Goal proposals remain inside the released Next result until a separately authorized acceptance.
The acceptance endpoint invokes the existing owner-specific declaration policy and records the
authenticated desired-state declaration as original Evidence. Model rationale is not itself proof
that the company has adopted a Goal.

For a new child, atomically create the ordinary Goal and one immutable origin link containing:

- Tenant, child Goal ID and creation version.
- Parent Goal ID and exact parent version at acceptance.
- Originating Gap assessment ID and Next reasoning ID.
- Acceptance command/receipt identity and timestamp.

Use a small Goal-owned relation table with tenant-qualified keys and an indexed parent lookup.
Do not widen every historical Goal operation just to store this optional relationship. Child reads
must authorize both Goals and the origin explanation; a public child cannot expose a private
parent Gap. The child declaration's complete modeled input scope must remain protected, as with
inquiry admission; acceptance cannot automatically declassify its content.

Borrow one database transaction through the existing declaration service and origin writer.
Child creation must not commit without its origin. No model rerun on acceptance. If the user edits
the proposed outcome, treat it as an explicit authored declaration with its own validated payload;
do not misrepresent it as acceptance of the unchanged proposal.

Initially create links only for newly declared children. Reusing an existing Goal references it
without automatic reparenting. This avoids cycles and duplicate hierarchy machinery. Parent closure
or changed relevance does not auto-close the child or rewrite origin history. Child completion does
not auto-achieve the parent. New Gap/Next reasoning reassesses whether it still helps.

Use the existing Gap bootstrap/refresh mechanism after child commit. Record pending follow-up so a
failed refresh request cannot lose an already ratified child. Read intent as created with Gap pending,
not as a failed Goal creation. Preserve normal Goal creation and worker selection behavior.

Duplicate control: resolve against bounded relevant active Goals first; reject an exact same
accepted proposal twice through stable destination identity and transaction fences. Do not claim
string equality proves semantic uniqueness. Concurrent independently worded proposals may require
review; keep that limitation explicit rather than adding a goal-equivalence subsystem.

Gate G5: unauthorized acceptance makes no Goal; authorized acceptance creates exactly one child,
original declaration Evidence and origin link; restart repairs pending Gap bootstrap; existing-Goal
reuse, private origins and parent/child lifecycle independence are preserved.

## 12. Phase 6 — Action recommendation boundary

Return actionable wording, intended effect, available candidate subjects, factual basis and current
constraints. When existing work is evidenced, point to it rather than starting the same activity.

The API does not accept ACTION into a fictitious internal task. The response explicitly identifies
it as a recommendation without an execution receipt. Humans may use it; actual resulting actions
enter Fyralis through normal source Evidence and later alter State, Gap and the next recommendation.

If a real task/work connector is selected later, add one explicit destination integration with its
own authorization, idempotency, acknowledgment and failure semantics. It is not part of this plan's
backend completion gate, and no abstract work-adapter framework is needed now.

Gate G6: active-work reuse and current constraints are visible; resolving or reading an Action
causes no assignment, external message, task creation or company mutation.

## 13. Later automatic refresh, only after a need is demonstrated

The first version recomputes on explicit request; saved-run reads and acceptance detect staleness.
That requires no Next worker or current-result cache. The UI need not exist to use these APIs.

If automatic updates become a requirement, measure the case before adding scheduling. Reuse existing
authorized change-delivery patterns and coalescing. Watch Goal/Gap and previously used references,
plus relevant affected Objects/discovery scope so new alternatives are not permanently invisible.
Do not subscribe every Next result to all company State, and do not expose private event existence
through public freshness. Only then justify a latest-result projection or durable automatic work.

Optional gate: an unreferenced newly capable subject or completed child causes exactly one useful
refresh, while unrelated or inaccessible changes cause no public signal or model call. This is a
proposed later boundary, not an already agreed TODO or implementation promise.

## 14. Qualification and cost control

Use focused checks at the changed boundaries; no blanket large suite and no tests merely mirroring
trivial data plumbing. No parallel agents under the user's existing instruction.

| Check | Evidence required |
| --- | --- |
| Semantic cases | Appropriate type, useful statement, no premature intent/action, coverage honesty |
| Wire/admission | Issued references only, malformed/hidden references rejected, ordinary QA unaffected |
| Retrieval | Initially omitted Evidence found; availability and existing work considered; omissions retained |
| Release | Full input closure including private uncited facts; stale/access-revoked output withheld |
| Persistence/API | One call on first resolve, zero on completed replay, mismatched retries conflict |
| Acceptance | Atomic inquiry/child destination, stale rejection, idempotent original destination replay |
| Recovery | Interrupt after provider result, before release, around destination commit and Gap enqueue |
| Nonregression | Goal declaration, diagnostic Gap, capability publication and existing QA remain separate |

Run formatting/lint/type checks on affected files and architecture/contract checks for the new
exports. Broaden only when a changed shared boundary or observed failure justifies it.

Live work is a separate finite campaign, not started by writing this plan. Proposed first canary:
up to six physical invocations across unknown→Question, feasible→Action, genuine intermediate
outcome→Goal and existing-reference reuse. Account Search/correction calls inside that allowance.
Calculate and freeze input/output/time budgets from rendered packets and observed usage before
launch; do not assert a token amount without inspecting actual request sizes. Stop on a critical
semantic/authority failure or exhausted allowance. HTTP/no-retry settings must be frozen explicitly
if reusing the prior qualification workaround; do not change global provider configuration.

A deterministic full story can reuse the production ingestion path with contract-perfect responses:
batch 20 → observed State → normal Learning at five completed batches → Gap → Next → authorized
Question/child Goal → new Evidence → updated Gap → different Next → restart/replay. Keep corrections
physically unavailable until their designated phase. Prove identity/source ownership from source
content, not hidden prebinding. This is provider-free integration, not model-quality evidence.

For live integration, reuse a verified checkpoint where possible and state its origin. A supplied
current Gap/State canary is partial reasoning proof, never called full source-to-recovery. Do not
restart a complete ingestion campaign merely to test the new classifier or to repair a harness.
If a fresh live source-to-recovery run is requested, separately budget its actual 20-record batches,
five-batch Learning, Gap and correction phases and persist resumable checkpoints first.

Retain requests, schemas, prompt/runtime hashes, per-call usage, failures and databases. Input-token
allowances checked between calls are soft thresholds; reserve headroom before another call without
claiming an in-flight hard ceiling. Prior unresolved capability correction proof stays unresolved
unless this specific candidate actually executes and passes it.

## 15. Implementation file map

| Location | Change |
| --- | --- |
| `semantic_loop/goal_next.py` | Typed recommendation, context references and mechanical validation |
| `semantic_loop/types.py`, `runtime.py`, question input/review/journal consumers | Thread and freeze Next purpose/context/output; retain read-only capabilities |
| `providers/goal_next_wire.py`, `codex_cli.py` | Scoped guidance, schema, issued-reference mapping and parse |
| `answering/types.py`, `service.py` | Next context/result propagation, receipt completeness and authorized release |
| `app/goal_next.py` | Resolve and accept orchestration with current-input checks |
| `answering/goal_next_store.py`, forward migration | Minimal operational run/release/acceptance receipts after G1 |
| `app/goal_gap_inquiries.py` | Extract only the shared admission operation needed by the second caller |
| `app/goal_declarations.py`, Goal store/origin helper, forward migration | Atomic ordinary Goal declaration plus child provenance after G4 |
| `app/compose.py`, `goal_gap_http.py`, `goal_host.py` | Mount service/routes and trusted resolve/accept policies |
| Existing tests under `tests/goals`, `tests/providers`, `tests/app` | Focused core, release, HTTP, concurrency/recovery and handoff scenarios |
| One qualification entry point outside installed package | Reuse execution path; save small frozen cases and receipts |

Do not turn this into an instruction to edit every listed file. Inspect actual consumers and touch
only the active paths carrying the new contract. Provider schemas, tool-final/native response
parsing, result digests, snapshots and recovery must agree; no unversioned silent metadata drop.

## 16. Lifecycle and cleanup inventory

| Category | Add/modify | Supersede/remove | Preserve |
| --- | --- | --- | --- |
| Runtime | Narrow resolver, typed QA branch, authorized acceptance | Evaluation-only duplicate wiring when production core replaces it | Diagnostic Gap, normal QA, all existing ingestion/Learning paths |
| Contracts | Optional scoped Next payload and full version manifest | One active new prompt/wire version replaces its candidate predecessor | Historical request and receipt decoding |
| Persistence | One operational receipt table; later one child-origin relation | No canonical Next/strategy/task store | Existing Goal/State histories and all migrations |
| Configuration | Trusted resolution permission and bounded request profile | No temporary feature flag planned | Batch size 20 in chosen operational settings; five-batch Learning |
| API | Explicit resolve/read/accept routes | No changes to existing route meanings | Current authentication and owner declaration rules |
| Tests/proof | Focused changed-boundary tests and versioned receipts | Throwaway live wrappers after reuse is possible | Failures, prior qualifications, databases and user artifacts |
| Documentation | Plan now; current/journey/report at implementation closeout | Active inaccurate claims corrected with dated history | Original proposal and historical design/proof |

No existing subsystem is being retired. No compatibility path is currently planned. If one becomes
necessary, name its owner and exact removal gate before adding it; do not leave two active writers.
Search every producer/consumer before closeout, including serializers, prompt schemas, runtime
selection, API release, journal recovery, evaluation adapters and public snapshots.

Implementation closeout updates current.md and a dated journey entry; decisions only for material
resolved choices; learnings only for demonstrated reusable findings; TODO only for explicitly
agreed deferrals or resumed/completed work. Creating this proposed plan alone does not alter those
records or imply acceptance of optional later phases.

## 17. Completion criteria

Backend delivery is complete when an authorized caller can obtain a grounded typed Next from a
current Gap, inspect/replay it without duplicate inference, explicitly admit a factual inquiry or
ratify an ordinary child Goal with provenance, and recompute after changed reality. Action outputs
are usable recommendations with honest execution status. Stale or unauthorized proposals cannot
produce new durable intent. No recursive planning engine, execution subsystem or worker is needed.

Report component proof, provider-free integration, bounded model-quality proof and deployment
separately. Merge/deployment, cloud migrations and recurring execution are separate actions;
none is implied by the plan document. List what was removed, what remains intentionally, and why.

## 18. 2026-09-19 inferred-Goal live closeout

A fresh small source-to-product run now proves automatic identity plus State and Goal in one
assimilation outcome, real Search-backed Gap and Next, authenticated product projection, crash
recovery and zero-call replay. Manual review found inquiry reuse mislabeled as Action; Goal Next v8
now requires supplied-inquiry reuse to be a Question carrying its issued inquiry ID. A second review
found fixture ambiguity causing unsupported launch nonoccurrence; the source and evaluation gate now
preserve missing observation separately. Focused tests and the final five-call live run pass. See
[the qualification report](../reports/inferred-goal-full-demo-20260919.md) for lifecycle, tokens,
failures and the precise proof boundary.

No schema, migration, route, worker, authority, feature flag or compatibility path changed. v7
receipts and every failed database remain preserved. The ordinary worker is still configured for
20, but this fresh unresolved identity path uses its existing one-to-eight-source shared intake and
the demo had one member; it is not a new true width-20 qualification.

## 19. 2026-09-19 product completion

The product read layer now derives automatic-versus-explicit creation provenance from the original
Goal source while leaving semantic standing untouched. Goal Focus selects the newest completed Next
for the exact displayed Goal version and Gap assessment, then calls the existing core read method so
authorization, input access and freshness are rechecked. React displays the recommendation and uses
the existing exact-pinned resolve command for explicit Find/Refresh. No automatic Next scheduling,
second store, new route or model call was introduced.

Focused product and browser tests, TypeScript checking, production build, static Python checks and
a real browser read over the preserved live database pass. The browser displayed current Goal, Gap
and Question-type Next with zero new calls and no console errors or warnings after repairing repeated
Evidence citation keys. Current normal width-20 and integrated Goal-story regressions also pass as
separate gates; the special fresh-identity contract remains one to eight sources.

## 20. 2026-09-19 Action and child-Goal live closeout

The remaining Goal Next v9 live branches now pass on isolated current-source Rook fixtures. Action
targets only the unsatisfied/unknown conditions advanced by executable worksheet work. Child Goal
targets only the Quarry conditions advanced by an independently tracked quota-bounded acceptance
outcome. Both replay without calls and preserve Objects and State.

The investigation found that reference-valid Action structure can still contradict itself
semantically. Admission now rejects the observed read-only status-determination form, and provider
guidance states the existing classification rule explicitly. This enforces the planned boundary; it
does not add execution authority or a new planning layer. Historical-clock State conflict, rejected
Gap projection, authorization failures and an honest stale-work Question remain preserved as failed
or nonqualifying receipts. See the
[qualification report](../reports/goal-next-v9-action-child-goal-live-qualification-20260919.md).

Added: the narrow admission guard, two regressions, harness scenario/current-source controls, two
passing receipts and this closeout. Modified: Action guidance and active implementation records.
Superseded in the active runtime: no contract or path. Retired/deleted: none. Preserved: all schemas,
migrations, routes, workers, old contracts, original Rook data, historical receipts and unrelated
worktree changes. No temporary compatibility path or deferred cleanup was introduced.


## 21. 2026-09-20 acceptance and product lifecycle closeout

The existing acceptance service is now reachable from the Goal cockpit. The UI confirms the exact
displayed proposal before sending its Goal version, Gap assessment, run ID and proposal digest to the
existing acceptance route. It reports commitment-specific results: inquiry opened, child Goal
tracked, or recommendation adopted without execution.

Fresh browser mutations over isolated live-result clones prove both durable branches. Child-Goal
acceptance created one child origin, one open expectation and a waiting parent workstream. Action
acceptance created one open expectation, no child Goal and no fabricated workstream. The Action's
target conditions remain uncovered or unknown until observed work exists. Exact backend replay does
not duplicate either acceptance. See the
[browser lifecycle report](../reports/goal-next-v9-lifecycle-browser-qualification-20260920.md).

Added: product acceptance wiring, confirmation copy, focused regressions, qualification host, cloned
databases and receipts. Modified: typed browser projections and the React Next card. Superseded: the
read-only Next card in the active React UI. Retired/deleted: none. Preserved: all core contracts,
authority checks, routes, migrations, workers and historical evidence. No temporary compatibility
path exists. Execution and Outcome assessment remain evidence-driven later events, not acceptance
side effects.
