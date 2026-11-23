# Learning complete-operation audit — 2026-10-31

The recurring problem crosses acquisition, historical input verification, native handoffs and
conversation delivery. Earlier fixes are present and produce real local savings. They do not
establish a bounded complete operation. Several current callers still discard information that
another existing layer already knows, or repeat the same checks within an uninterrupted read.

This is an **investigation, not an implementation closeout**. No application source, test,
contract, schema, migration, runtime setting, original data, frozen bundle, allowance or pause
was changed. No model/company API was called. New profiling uses server-enforced read-only
connections to the retained stopped384 head/OID606772605; native tests use empty owned fixtures.
The complete paid Alpen qualification was not rerun.

## Requirement and actual scope

The product needs evidence-grounded company understanding and bounded capabilities that can
support a consequential question, the right human answer, an update and reassessment. Learning
must preserve qualifications, historical meaning, current read permissions, provenance and
uncited dependencies. Goal judgment, accepted commitment and execution remain distinct.

The computational requirement is to process newly acquired material once, reuse unchanged
preparation and perform the necessary fresh checks at their owning boundary. Reading another
candidate is not permission to rebuild the entire company context. Successful correction,
atomic publication and cold recovery must preserve meaning as well as saved rows.

This audit inventories current Learning entry points and its existing retrieval, capability,
Goal, worker, transport, publication and recovery dependencies. It does **not** claim to inspect
every implementation line in unrelated assimilation, connector, Work or frontend subsystems,
nor to prove every possible interleaving or autonomous semantic decision.

Checkout: `codex/fyralis-consolidated-20261030`. The before/after audit pins1559 code/test/script
and contract files and3864 protected frozen/control/budget/pause files. Comparing354 source
files with frozen15 finds seven differences associated with subsequent Goal identity/product
work. The Learning loop, capability store, Goal Learning reader, Gap/Next services and retrieval
implementation inspected here match frozen15. The evidenced duplication is present in current
code; another missing merge is not the explanation established by this audit.

## Complete saved elapsed-time accounting

The55 native spans in saved15 do not overlap. Their union accounts for271.862s. Another16.018s
is outside the physical contact, giving287.880s of measured host work. The366.299s inside the
physical contact but outside native spans includes model, transport and scheduling; it cannot
be labeled pure inference. Together they account for654.179s of live wall time.

| Native boundary | Calls | Seconds |
|---|---:|---:|
| Select Learning questions |1|20.557|
| Prepare/restore Learning question |4|21.260|
| Read selected Learning material |3|0.073|
| Search State/history |1|12.613|
| Read Learning originals |7|1.129|
| Read capability catalog |3|22.767|
| Publish capabilities |1|15.213|
| Submit research |1|14.994|
| Read/restore Goal context |12|49.515|
| Read Goal originals |16|3.731|
| Goal Search |2|18.700|
| Submit Goal answers, including transition/finalization |4|91.310|

The last row includes62.666s for Gap submission→Next preparation,28.541s for final Next
submission and only0.102s for the two invalid submissions. The rejection checks themselves
are not the explanation for hundreds of host seconds.

**Acquisition was preclaimed during qualification preparation, outside this live timer.** The
287.880s figure is therefore not complete production non-LLM accounting. The new read-only
acquisition probe below finds a substantial excluded operation. Its timing must not simply be
added to the old total as if both were the same execution and instrumentation.

Saved traces expose operation wall spans, not historical subspans for every SQL query, lock,
serialization and atomic write. This audit accounts for all recorded elapsed intervals at their
native boundaries; it does not pretend to recover unrecorded internal timings. In particular,
the exact subdivision of the saved46.854s first Goal read and62.666s Gap transition remains
unmeasured. Current retained-data probes identify and bound important contributing paths.

Evidence: [complete timeline/payload accounting](../../artifacts/learning-end-to-end-audit-20261031/saved-operation-accounting.json),
[compact investigation summary](../../artifacts/learning-end-to-end-audit-20261031/investigation-summary.json).

## 1. Acquisition repeats the same historical closure before the model starts

`_claim_frontier_chunk` calls `GoalLearningReader.load` with the Objects behind the chosen
frontier. That reader loads Goal leads, authorizes available Gap/Next/outcome feedback, then
calls `self.authorize` on the assembled context. These operations have their own nested scopes,
but there is no encompassing authorization boundary for the entire unchanged read.

Using the45 Object IDs from the saved15 frontier against the retained source head reproduces
the actual read-only acquisition sub-operation. It returns16 Goal leads and performs:

- 23.809s wall,3401SQL statements,506connections;
- 27 capability-basis checks covering only eight distinct historical publication bases;
- 16 completed-Learning digest loads and20 feedback checks.

**Diagnostic experiment:** wrap only this existing uninterrupted read in the existing capability
authorization boundary. No runtime file changes, grant lifetime across a model wait, writes,
different source data or alternate implementation:

- 9.393s wall,1423SQL,194connections;
- Eight basis checks for the same eight bases;
- The entire returned Goal context equals the actual saved15 Goal context exactly.

The structural proof is27→8 checks and3401→1423 statements with exact output, not a claim that
one warm serial timing establishes an SLO. This is a concrete missed producer before the
previously optimized Goal callback. No new information or intervening write justified those
extra historical traversals.

Evidence: [ordinary acquisition](../../artifacts/learning-end-to-end-audit-20261031/current-frontier-goal-work.json),
[existing-boundary experiment and exact saved-context check](../../artifacts/learning-end-to-end-audit-20261031/current-frontier-grouped-work.json).

## 2. Known canonical mappings are dropped at historical-verification handoffs

`QuestionInputClosure.exposure` already records canonical Evidence/Object/proposition mappings.
`SemanticLoop.reauthorize_question_inputs` instead iterates its contexts and calls `expose` or
`expose_historical` without passing that mapping. Retrieval consequently reverse-resolves
handles through broader hash queries, then loads the actual rows and checks visibility.

The existing private `_expose(..., _known_exposure=...)` and `_resolve_context_handles(...,
_known_ids=...)` already support bounded point resolution with fresh snapshot and row checks.
Assimilation preparation uses that path. Saved Question/Goal verification does not. The public
historical exposure wrapper does not forward such a hint. This is incomplete use of existing
machinery across consumers, not a missing database index or absent optimization implementation.

A saved native Gap receipt with five contexts demonstrates it on the retained source:

| Exact same historical exposure | Ordinary | Existing known-map path |
|---|---:|---:|
| Wall, instrumented serial diagnosis |0.701s|0.187s|
| SQL statements |75|75|
| Evidence handle resolutions |5|5|
| Point-bounded resolutions |0|5|
| Time in those resolution queries |0.296s|0.017s|

Returned canonical exposure digests are identical. Permissions, snapshot validation and actual
row loading still execute. Query counts alone miss this optimization: the same five queries
can examine a bounded ID set or a much larger candidate set.

The latest three-operation callback profile has120 unbounded Evidence reverse-resolution
queries taking4.315s. That is attributable work in this current read-side sample, not a claim
that every second of the old complete run came from this resolver.

Evidence: [known-exposure experiment](../../artifacts/learning-end-to-end-audit-20261031/known-exposure-proof.json).

## 3. The existing authorization memo covers some dependency kinds, not the whole check

`reauthorize_feedback` unions direct Evidence/Object visibility and deduplicates capability
and Learning references. It then invokes `reauthorize_question_inputs` separately for each
feedback dependency. `reauthorize` can invoke that same verifier again. There is no equivalent
memo for an identical complete Question-input closure within that same fresh scope.

One actual `GoalNext.prepare` performs11 Question-input checks for seven distinct
`(scope, receipt digest, historical/current)` combinations. One historical closure is checked
four times and the current Gap closure twice. Four repeated checks consume1.150s in this
instrumented preparation. Neither the closure, principal nor historical/current purpose changed.
This is an evidenced inner duplication that the capability-basis count does not measure.

Retain different historical/current checks, fresh boundaries after waits/writes, exact receipt
comparisons, inquiry support, source withdrawal and failure clearing. A component-local set of
checked publications does not cover these other paths automatically.

Evidence: [actual verifier calls](../../artifacts/learning-end-to-end-audit-20261031/current-question-closure-work.json),
[duplicate-group analysis](../../artifacts/learning-end-to-end-audit-20261031/question-closure-duplication.json).

## 4. Cross-cycle provenance is a growing graph, not eight independent small records

The nine saved capability publications contain original Learning contexts, conversation
prefixes and Goal orientation. Goal feedback carries completed Learning references; those
references load earlier research, whose capabilities carry their own original contexts.
The newest publication reaches all eight prior publications when both direct capability edges
and Goal→Learning edges are counted. Looking only at direct capability references misses edges.

The latest publication's serialized context/prefix is about2.72MB in compact JSON for two small
capability records. Its main Goal context alone is about0.99MB in ordinary JSON, largely host
authorization receipts, while the model-facing Goal orientation omits those receipts. Host
verification cost and wire delivery cost are therefore different problems.

Keeping complete observed and uncited input authority is intentional. An old source cannot be
dropped merely because it is absent from the final citation list. However, storing complete
custody does not require reacquiring and revalidating every shared ancestor separately at each
helper. Nor should optional candidate discovery silently become compulsory reconstruction of
every related working record. The current broad initial Goal orientation includes16 Goal leads;
it is not selected specifically for the eventual two Dilli capabilities. This audit does not
assert all16 are semantically irrelevant or authorize pruning historical custody.

Even perfect memoization within one helper does not bound whole-pass cost if each subsequent
helper starts a fresh traversal, or if its cost grows with accumulating history. Existing-data
scale and graph shape must be part of the gate.

An important correction to earlier wording: `get` invocations are not physical record fetches.
In the new three-operation sample,256 capability `_get` calls include225 record-cache hits;
31 execute a capability SELECT. Calling all256 fetches or all of them redundant would be wrong.

## 5. Goal handoffs remain a sequence of overlapping complete verifications

Current active order is:

1. Seal completed/observed Learning inputs in `GoalReasoningSession.start`'s prerequisite.
2. Build Gap feedback and prior-original leads; prepare the ordinary Question.
3. After the model answer, release/reauthorize its Question receipt.
4. Reauthorize again in Gap completion; atomically catch up changes and save Gap/inquiries.
5. `goal_update_steps` calls `gaps.get`, then `resolve_steps` calls `Next.prepare`, which calls
   `gaps.get` and verifies the assessment again.
6. Register/claim the Next; verify its frozen inputs; `compute_steps` verifies again and shares
   the existing scope with native Question preparation.
7. Release the Next Question, verify compute results, save canonical Next, then perform public
   readback with fresh currentness/permission checks.

Some repetition is required: a model wait can change support, and canonical publication needs
current versions, relevant change catch-up and exact concurrency fences. The mistake is making
those fresh checks synonymous with reconstructing all historical inputs and repeatedly walking
the same closure inside an otherwise unchanged segment.

The selected retained384 current-code sequence takes28.271s: Next.prepare10.542s, native
compute/answer preparation8.499s, mandatory completed read9.229s. Each segment checks the same
eight distinct publication bases. These are separate freshness segments, not automatically24
removable checks. A separate actual `compute_steps` before/after its exact saved released answer
takes16.646s/2389SQL and returns the exact saved result; it excludes canonical writes and ordinary
Question release. These are cheap boundary reproductions, not the whole saved15 publication.

Evidence: [current callback sequence](../../artifacts/learning-end-to-end-audit-20261031/current-callback-work.json),
[complete read-only compute around saved answer](../../artifacts/learning-end-to-end-audit-20261031/current-complete-next-compute-work.json).

## 6. Model-context reuse and host preparation reuse are different lifetimes

Saved15 explicitly requests three Learning restores and eight Goal restores. The same capability
query is made three times, returning identical capability arrays. The latter costs22.767s of host
work and emits the same19,091-byte capability field each time. The catalog query ranks the issued
providers' records; changing its query does not itself change the frozen provider scope or
guarantee a positive match. A complete catalog of existing company capabilities does not assert
that the named engineer has a capability.

Across all saved tools,957,915 compact JSON bytes are exact repetitions of earlier top-level
fields in the same tool. Of these,421,411 are repeated Goal context-delta fields. This count is a
wire-duplication diagnostic, not exact backend-token attribution or proof that every explicit
restore was avoidable. Full restore is necessary after genuine receiver context loss. The saved
public transcript does not reveal private model reasoning, hidden truncation or compaction, so
this audit cannot establish why the model chose every repeated restore.

The single physical conversation retains discovery, research, Gap and Next history. Emitting a
delta updates the receiver's working view; it does not delete earlier messages from the backend
conversation. Reported input is6,916,630 tokens, including6,751,360 cached. Cached input still
counts under the existing2M target. The70.9M operation-weighted context bytes are not tokens.
The two reference corrections are one contributor to extra conversation work, not an adequate
explanation of the complete token bill.

This mechanism was already documented in the earlier token investigation. Subsequent delta and
reference fixes did not prove that the complete shared conversation fits its allowance. The
existing Goal-only provider entry point is an architectural option for a future phase boundary;
switching to it changes contact/session and semantic handoff behavior and must not be silently
introduced as a performance-only patch or automatic retry of the failed shared contact.

## 7. Budget, atomicity and failure semantics must remain distinct

The2M guard sees reported usage at contact completion. It detects overspending; it cannot prevent
all in-flight backend tokens. Saved15 successfully publishes knowledge and both Goal results,
then the invocation fails on reported input. Preserving the primary overrun and spent hold is
correct. Calling the workflow a successful budget qualification would not be correct.

The1000s bound did not expire in15. Native phase controls reserve Goal/finalization time, but a
reserve is not a measured cost bound for a large callback. A single tool can spend substantial
host work while its synchronous thread settles. Server `close` deliberately waits for the
serialized execution lock after transport cancellation so a committing tool is not abandoned.
This wait is a recovery requirement, not evidence that the model deadline guarantees immediate
cessation of all host work.

Capability publication owns its command id/digest, exact active question, current version/CAS,
support/provider checks, original input authorization and atomic record/receipt append. Post-save
readback starts fresh authorization. Research saves its acknowledgement before applying the
effect so later recovery can complete without another model. Gap owns its lease/generation,
watches/change catch-up and inquiry append transaction. Next owns frozen Goal/Gap consistency,
relevant change checks and its saved completion; acceptance/execution remain separately fenced.

Those boundaries cannot be removed merely because a neighboring layer checks similar data.
The audit did not separately profile actual Alpen atomic-write durations or every concurrent
source/identity publisher interleaving. The existing native rejection, rollback and lost-tail
proofs remain narrower than that production claim.

## Boundary inventory: ownership, reuse and evidence

| Boundary / active producer→consumer | Necessary check and existing useful input | Audit status |
|---|---|---|
| CLI/pilot→worker/coordinator | Worker lock, due/frozen backlog, profile match, explicit failed/paused recovery; prepared pending Goal session | Current wiring reviewed; no production worker started |
| Worker→frontier claim | Frozen principal/scope/snapshot, checkpoint and pending work; acknowledged frontier replay | Code/recovery paths reviewed; full acquisition time missing from saved live timer |
| Frontier→Goal Learning reader | Current Goal leads and authorized historical feedback; saved flat inputs | Current-data27→8 duplicate-basis reproduction; exact saved orientation |
| Selection→seed claim/preparation | Exact selected seed and normalized discovery; already saved frontier/Goal context | Saved selection20.557s and active native flow; whole inner timing unrecorded |
| Preparation→material delivery | Selected full entries, bounded index, existing IDs/contracts and explicit partial coverage | Current delivery/restore code reviewed; source-gold and large-support prior gates not rerun here |
| Search→history/source preparation | New selected State/source only, preserved issued providers, existing trajectory/source pages | Current code/previous source-scope regression evidence; no blanket invalidation by Search count |
| Exact source read→source page | Frozen ordered membership, fresh access, section/revision checks; issued complete bodies | Existing batch resolver/body reuse reviewed; native uncited withdrawal controls executed |
| Prior source/history→publication readiness | Explicit bounded versus exhaustive scope, current working account and issued support | Current readiness code reviewed; no mechanical semantic relevance oracle claimed |
| Capability read→original Learning basis | Exact receipt, provider/access/current support; canonical records/context/prefix | DAG reconstructed from all nine saved publications; current-data profiles |
| Saved Question→canonical exposure | Exact receipt/snapshot/purpose and fresh visibility; existing CanonicalExposure | Missing known-map wiring reproduced with identical exposures |
| Feedback→Question-input verifier | Full uncited contexts/inquiries; existing fresh authorization set | Four same-scope duplicate checks reproduced |
| Capability authoring→atomic store→readback | Applicable schema/support, active question, version/CAS, provider and fresh post-save rights | Actual native expected mistake→correction→publication/cold passes; no Alpen write profile |
| Research authoring→acknowledgement→effect | Preserve account through nested invalid effect; novelty/quota/transition checks | Same native flow passes; pending/recovery active code reviewed |
| Research→Goal prerequisite | Sealed acknowledged context; completed versus observed status; no recovery publication on read | Current pure-input state/digest paths reviewed; saved checkpoints retained |
| Goal start→Gap preparation | Current Goal/coverage, historical feedback/original leads and question preparation | Code and saved first-read span; outer exact subspan attribution unrecorded |
| Question release→Gap atomic completion | Complete receipt, current Goal, watches, catch-up, generation and supporting inquiries | Native publication/cold path executed; all concurrent publisher interleavings not proved |
| Gap completion→Next preparation | Same saved Gap/Goal, relevant comparisons; held prepared native request | Existing outer sequential duplicate opportunities mapped; current real-data sequence profiled |
| Next answer→completion→public read | Answer release, versions, State dependencies, relevant change detection, fresh release rights | Exact saved-answer compute; native before/after-save withdrawal→restoration |
| Native tools→MCP/CLI | Registered nested contracts, canonical aliases, serialized execution, actionable bounded correction | SDK native correction executed; public payloads compared; backend private context not captured |
| Time/token/tool allowance→checkpoint | Host-inclusive clock, phase reserve, acknowledged durable pause, actual charge custody | Saved accounting reconciled; no claim of hard in-flight token prevention |
| Completion→worker progression | Pending inquiry publication may coexist with further learning; budget/failed/human hold must remain | Current worker/pilot paths reviewed; no scheduler/real backlog continuation executed |
| Durable receipt→cold process | Exact historical meaning, fresh current access, no new inference/writes | Fresh-process native144-scope proof executed; old full Alpen cold evidence is historical |
| Capability inquiry/human answer→Learning→Request/Goal | Same identity/evidence/model, exact need and attributed answer, independent execution authority | Current composition/entry points and prior conformance evidence inspected; no live person/API test |
| Direct/standalone/batch/reviewed-method entry points | Same stores/admission; explicit contracts/purposes, distinct model session policy | All source call sites inventoried; combined-path optimization does not automatically cover these |

Relevant code owners: `semantic_loop/scientific_learning.py`, `semantic_loop/capability_store.py`,
`app/learning_goals.py`, `app/goal_feedback.py`, `answering/service.py`,
`semantic_loop/runtime.py`, `retrieval/postgres.py`, `app/goal_reasoning.py`,
`app/goal_gaps.py`, `app/goal_next.py`, `app/goal_next_acceptance.py`,
`answering/goal_gap_store.py`, `answering/goal_next_store.py`,
`providers/codex_cli.py`, `providers/codex_search_mcp.py`, `providers/conversation_usage.py`,
`providers/learning_material.py`, `providers/goal_context_pages.py`, `app/learning_worker.py`,
`app/capability_inquiries.py`, `app/workflow_learning.py`, `app/compose.py`, `scripts/run_current.py`.

[Entrypoint and verification-consumer inventory](../../artifacts/learning-end-to-end-audit-20261031/entrypoint-and-verification-consumers.json)
records35 relevant calls,20 in runtime modules and15 in command/qualification scripts.
[Gate audit](../../artifacts/learning-end-to-end-audit-20261031/gate-audit.json) distinguishes
the substantive existing assertions from their evidenced omissions.

## Why earlier audits missed this family

1. **They measured expensive helpers after acquisition.** Goal orientation inside frontier claim
   was preclaimed outside the qualification timer and absent from callback profiles. The new
   acquisition counterexample shows the same defect before the old optimization's starting point.
2. **Their executable invariants did not cover all check kinds.** The current full SDK test really
   does count callback work, checks unique loads inside Next.prepare and detects a fragmented-scope
   mutant. It is inaccurate to say no full-flow work assertion existed. But it counts Learning
   digest loads on one small provenance graph, permits phase-specific repeated loads and does not
   count identical Question-input verification or unbounded reverse-resolution work.
3. **Fixtures did not represent accumulated graph cost.** The two-cycle fixture is useful and
   real, but the held data have eight ancestor publication bases, multiple completed research
   references, overlapping contexts and16 initial Goals. Correct output and a bounded number of
   wrapper calls do not bound the cost of each call as this graph grows.
4. **An available optimization was mistaken for complete consumer coverage.** The known canonical
   exposure path exists and is wired into assimilation preparation. Saved Goal/Learning verification
   still takes the broader path. Consolidation checks preserve named obligations; they do not infer
   every missing consumer or a complete computational budget.
5. **Receiver deltas were conflated with inference-history reduction.** The provider may correctly
   return small deltas while the shared backend conversation remains large. Explicit restores are
   legal, and their actual frequency was not bounded by a successful complete-work allowance test.
6. **The stop condition was a repaired incident plus passing scoped gates.** Reports often stated
   the missing full-operation proof honestly, but that missing proof remained the next live run's
   discovery job. The correct release gate must make the missing requirement actionable before
   another paid qualification, rather than bury it in the limitations paragraph.

The earlier source-lookup/callback and token-overrun reports already identified this shared family.
The new evidence extends it to acquisition, precise known-map handoffs and same-scope Question
closure checks. This audit must not relabel every rediscovered symptom as an entirely new root cause.

## Smallest coherent proposed correction — not implemented

1. **Own each uninterrupted read at its actual outer boundary.** Use the existing authorization
   boundary for acquisition Goal orientation and other evidenced synchronous reader handoffs.
   Close it before model waits and canonical writes. Keep failed-boundary clearing. Explicitly
   inventory the remaining separate freshness segments rather than wrapping the entire pass.
2. **Pass preparation already owned by the caller.** Use the saved CanonicalExposure for exact
   current/historical input resolution, and the existing prepared Question/record/page values for
   unchanged bodies. Retain fresh visibility, snapshot, record-version and dependency comparisons.
   Do not use a canonical hint as authority or silently omit a mixed unknown batch.
3. **Complete reuse inside that existing boundary.** Deduplicate identical Question-input checks
   by principal, snapshot, receipt content and historical/current purpose. Union compatible
   source/current-visibility work using the existing readers. Keep per-receipt content comparisons,
   and distinct cutoffs/purposes. Do not add a cache service or dependency registry.
4. **Remove redundant handoff loading, not checks.** Feed explicit proposed changes and existing
   prepared input into the canonical admission/save owner. Journal acknowledgement, actual changes
   and necessary completion receipts must retain their established transaction/recovery contracts.
   Post-save release requires current checks; it need not rediscover known canonical identities.
   Profile the actual Gap catch-up/save and Next completion, not only preparation.
5. **Separate delivery recovery from acquisition.** Repeated exact queries must reuse acquired
   records and perform only necessary fresh checks. Preserve explicit full restore after receiver
   loss and source/reference continuity. Ordinary changes must not resend stable catalogs, schemas
   or Goal/capability bodies. Do not ban legitimate restores to make a cost metric pass.
6. **Settle the conversation budget at the workflow level.** First measure the corrected combined
   flow's complete native work and visible delivery. If one shared conversation still cannot fit
   the target, evaluate the existing Goal-only session with a canonical completed-Learning handoff
   as an explicit behavioral/budget decision. No new reviewer/service and no automatic paid retry.

Historical input custody remains intact. Reducing future over-broad orientation is a separate
semantic change: it requires preserving discovery of relevant existing Goals and an executable
way to read their details. Simply deleting receipts or hiding contrary material is not an optimization.

## Required fail-fast proof before the next paid qualification

- Drive the real worker/coordinator→frontier→native SDK→research/capability→Gap→Next path. Start
  the timer before acquisition. Include pending-publication and acknowledged recovery branches;
  do not substitute a preclaimed frontier or a standalone helper for the actual production root.
- Use a small ancestral diamond with shared sources, multiple research questions, prior Gap/Next
  and source pages, then retained real-data probes. Assert primitive SQL work and canonical-ID
  bounds across the whole operation, partitioned by genuine freshness segments. The new27-for-eight
  acquisition and11-for-seven input-check cases must fail the gate until repaired.
- Include current/historical snapshots, source aliases, mixed known/unknown handles, relevant new
  State, conflicts, withdrawn uncited support, unrelated changes, explicit receiver loss, native
  invalid request→actionable correction→successful publication, rollback and lost acknowledgement.
  Compare complete meaning/unknowns/identity as well as exact unchanged canonical outputs.
- Assert the expected fresh checks still execute after model yields and canonical saves; a mutant
  carrying grants across either boundary must fail. A mutant dropping a relevant dependency must
  fail even when all rows being written remain unchanged.
- Repeat guarded retained-data profiling for the expensive actual boundaries. Then measure one
  complete provider-free operation on representative history. Small fixture timings, sums of
  incomparable profiles, query count alone and passing overrun detection cannot qualify45s/2M.
- Only after that evidence supports the complete budget should a separately authorized paid run
  test autonomous semantics, first-attempt behavior and actual backend usage. Keep native mechanics,
  saved replay, live model behavior and production reliability separate.

## Executed proof, lifecycle and remaining gaps

Six scoped native checks pass in23.000s: actual SDK nested-error correction→capability/research→
Gap→Next→fresh-process cold; withdrawal after model yield; withdrawal after save and restoration;
coordinator preparation/journal ordering; failed nested scope clearing; uncited support rechecks.
The cold subprocess uses0providers/0datawrites with144 unchanged scopes. These are fixture/native
mechanics and cannot establish fewer autonomous repairs or complete-scale latency.

`make consolidation-check` passes its static target/implementation/assertion inventory. It does
not execute those targets or prove completeness. New read-only probes and saved analysis are
under [the audit artifact directory](../../artifacts/learning-end-to-end-audit-20261031/).

One diagnostic initially selected an empty direct Next-feedback list and stopped before querying
that closure. It was corrected to use the actual saved Gap receipt; this was a probe-selection
error, not a new runtime defect. The failed attempt did not write source data.

Added: this plan/report, pure saved-receipt analysis, bounded read-only probes, current native
proof and custody receipts. Modified: meaningful Current/Journey/Learnings records only.
Superseded/retired runtime paths: none. Runtime code, tests, contracts, schemas, migrations,
configuration, historical failed bundles/receipts and all existing compatibility paths are preserved.
No new flag, dual reader/writer, service or owned Alpen copy. Native fixtures are retired by exact
OID/no-client/normal DROP with final catalog absence. Original320/stopped384 remain retained.

[Custody/retirement closeout](../../artifacts/learning-end-to-end-audit-20261031/custody-closeout.json)
confirms all1559 code/contract and3864 protected file hashes exact, four named empty fixtures
independently absent, both original head OIDs unchanged with0active clients, and48.06GiB free.
A fifth standard empty fixture passed its own exact-OID/no-client/DROP/final-absence teardown;
its name was not retained for a separate named catalog recheck. No proof DB remains in use.
Decisions/TODO remain unchanged because this audit implements no behavior or new agreed deferral.

Still unproven: the proposed fixes are not implemented; complete-operation45s and2M; exact old
atomic-write/internal handoff durations; all concurrent publisher interleavings; why the model
privately chose every restore; autonomous semantic completeness/right-person quality; production
operation. This audit supplies counterexamples and a coherent gate requirement, not a claim that
all future defects have been found.
