# Repair the complete operation lifecycle

Status: approved plan implemented in the current working candidate; scoped provider-free proofs pass.
Integrated/provider-free qualification is complete; fresh-model qualification failed before publication.
The follow-up reference/State investigation is complete; no additional fix is implemented. See
[the implementation report](../reports/operation-lifecycle-core-repair-20261027.md).
The proposal/analysis below is preserved as the decision history, not a production qualification.
Target: `codex/alpen-harness-live-loop-20261024`, HEAD3bdd37ce plus the preserved working source.
Alpen stays paused; company APIs/embeddings stay disabled. No frozen runtime, company data, existing
allowance, budget, pause or scheduler is changed by this proposal. No fresh Fyralis model call was
made for this analysis.

## 1. What the evidence establishes

The [exact99-node diagnosis](../../artifacts/failure-diagnosis-20261027/all-99-cases.json) remains
valid:78 test-side failures corrected,4 original failures retired with one obsolete scenario,
17 original failures retained. Four added generic-codec regression parameters also fail. Those
21 failures are not21 independent runtime defects. The later
[provenance audit](../../artifacts/runtime-provenance-20261027/report.md) reproduces six focused
cases in the current checkout and verifies the three affected files against the latest frozen
qualification. It finds a newly introduced Learning bypass over an included earlier fix, and no
complete missing-merge fix for the generic codec or post-ack publication issue in inspected history.

This deeper analysis adds a separate, evidenced Learning failure mechanism:

- In the real Learning trace, capability publication's selected-read/explanation prerequisites
  return `submission_format_invalid`, with remaining corrections2,1,0. The rejected seed's final
  reason is the explanation prerequisite, not an invalid scientific conclusion.
- `CodexCliProvider.capability_publish` routes every caught ValueError to the same
  `_learning_question_tools.invalid_submission` callback. That callback can terminate the whole
  research question. Other Learning submission code already returns `needs_material` for a
  comparable prerequisite, so this is inconsistent operation semantics.
- A [component probe](../../artifacts/operation-lifecycle-plan-20261027/prerequisite-counter-probe.json)
  demonstrates that a valid no_candidate effect succeeds on a fresh callback but is refused after
  three capability prerequisite errors. This proves the counter coupling, not a new full MCP or
  live-model qualification. Its initial invalid probe fixture and correction are also retained.
  [Saved live feedback](../../artifacts/operation-lifecycle-plan-20261027/live-prerequisite-rejections.json).

There are also concrete limits to the earlier publication proposal. `run_pass_with_tools` returns
publication recovery before dispatch for a publication_pending pass. `_prepare_native_question`
replays completed research. `_prepare_hypothesis_repair` requires an inflight attempt and records a
separate physical correction; acknowledgement automatically completes an inflight repair journal.
Migration032 defines that pre-ack journal shape. Migration016 forbids a testing seed from holding
terminal_outcome. Merely adding a pending-review blob somewhere does not provide a valid resumable
lifecycle. These existing contracts must guide the design.

Finally, the real batch's4->1->4 review findings have two evidenced contributors:

1. One final fee-model quotation was already read by the original author and present in the first
   reviewer input. Its later appearance is not explained by missing initial access alone.
2. Other final audit quotations were first delivered during contacts4/5. The source context grew
   between reviews. Handle presence in a catalog was not full-body delivery.

[Exact quote exposure](../../artifacts/operation-lifecycle-plan-20261027/review-source-exposure.json)
records this without certifying the proposed roles. Across the four comparable Goal-row transitions,
prior participant/artifact links were preserved; the new findings were not explained by those
links being dropped during correction.
[Preservation receipt](../../artifacts/operation-lifecycle-plan-20261027/goal-link-preservation.json).
The suggested Abhishek/Abishkar identity association remains unproven. A valid quote is not proof
of the role attribution or identity equivalence.

## 2. The core design mistake

The unit we must make correct is a **logical operation across its lifetime**. Several current
layers instead assume correctness can be established from one message or one completed callback.

| Incorrect assumption | Counterexample | Required invariant |
| --- | --- | --- |
| A tool's final schema describes every legitimate phase | First account capture returns publication rules/needs_effect; the combined operation must preserve a valid account even when its effect is invalid | Phase progress and invalid proposals have distinct outcomes; the operation owns partial-work preservation |
| A domain/persistence dump is native wire | exclude-if-null/empty omits required fields; internal lifecycle/context fields leak into an incompatible generic schema | Actual renderer, advertised schema and decoder preserve the same supported meaning |
| Every refusal is an invalid submission | Complete selected reads/refresh explanation consumes format allowance and terminates research | Expected prerequisites retain work and use the existing total tool bound; actual invalid submissions retain their correction bound |
| Acknowledged research is permanently ready to publish | A sibling inquiry appears after capacity deferral | Research is immutable; current publication admission is rechecked independently |
| A reviewer supplies a stable exhaustive truth set | New bodies appear and an earlier-visible participant is noticed later | Review findings have explicit source scope and source-qualified meaning; known obligations and context changes remain visible |
| Passing local guards establishes the whole interaction | A new generic guard bypasses an older domain handler; global failures stop later gates | Shared changes must execute their actual affected producer/consumer and recovery paths |

These are several specific mistakes, not a claim that one abstraction explains every test failure.
The78 corrected fixtures/assertions, migration-prefix and source-head behaviors do not require
78 runtime changes. The115 import diagnostics do not establish115 model failures.

## 3. Five laws to enforce with existing machinery

1. **Represent meaning once per operation.** Each existing wire module/codec owns its supported
   fields. A rendered valid operation must validate and decode back to the same meaning. Host
   defaults may normalize empty/null representation; they may not remove links, lifecycle,
   qualifications or authorship. This does not require one universal codec for every operation.
2. **Preserve useful work before deciding its effect.** Capture the source-grounded account,
   validate the proposed effect, then acknowledge exactly once. Format feedback must not erase
   the account; an accepted effect cannot be silently replaced.
3. **Keep progress, invalidity, denial and uncertainty distinct.** A normal prerequisite is
   actionable progress. Invalid output gets bounded correction. Revoked authority remains denial.
   An unknown commit/dispatch outcome remains indeterminate and cannot trigger a blind repeat.
4. **Separate durable understanding from current commitment.** An acknowledgement freezes what
   was understood; it does not reserve inquiry capacity, freeze candidate identity or grant future
   authority. Publication either commits with a receipt or retains a specific blocker.
5. **Prove the whole transition.** Start with actual producers, include permitted mistakes, and
   finish at canonical publication and fresh-process replay. Preserve authority, fault and budget
   checks. Model semantic quality remains a separate source-based qualification.

The operational sequence is account capture -> effect validation -> research acknowledgement ->
current admission -> existing transactional writer -> completion receipt. Deferred admission
returns to that admission boundary, preserving the acknowledged account/output. It does not start
research again.

## 4. Packet A — Restore Learning's operation ownership and prerequisite semantics

Owner: the Learning/MCP boundary. Do this before post-ack lifecycle work.

### A1. One invalid-argument dispatch, not competing early returns

In `_StrictSearchArguments.intercept_tool_call`, compute outer/nested schema issues, then route
invalid Learning submission through its existing `invalid_learning_submit` callback. Ordinary
stateless tools retain generic schema rejection before their callbacks. Do not add a second repair
agent, loosen the registered schemas or let arbitrary invalid calls reach arbitrary writers.

The existing Learning callback must verify selected question identity, retain a well-formed
account, deliver the current rules when required, and reject the invalid effect through the
existing bounded path. Invoke it once. Unknown callbacks/faults and potentially committed results
must not be replayed as argument correction. Every tool call retains its current shared accounting.

The existing prompt already tells the model to call `finish_learning_explanation` before applying
publication rules. Keep that normal path; do not redesign it. The first combined submission's
`needs_effect` is protocol progress, not a format repair. Keep combined account/effect support and
valid-account retention on mistaken combined calls. Existing tools and the host's explanation
callback own this sequence; a new phase framework is unnecessary.

### A2. Stop counting missing prerequisites as malformed output

Reuse `incomplete_learning_reads` and `learning_explanation_current` for capability and research
publication. Return the already-established needs_material shape, and a precise needs_explanation
response naming the existing finish tool, before attempting the corresponding write. Preserve the
final domain guards and current source authority checks at the writer.

Do not route these two normal prerequisites into invalid_submission. Keep every attempt charged
to the existing shared tool/session limit. Actual malformed, forged or unsupported publications
retain their existing correction allowance and terminal behavior. Do not reset counters, create
an independent capability allowance or raise any limit. Do not treat generic ValueError, access
revocation, corruption or an indeterminate write as a prerequisite.

Affected paths: `codex_search_mcp.py` invalid dispatch; `codex_cli.py`
`_learning_question_tools`, whole-pass explain/submit/capability callbacks; native closures in
`scientific_learning.py`; existing Learning wire and material-feedback helpers. Keep standalone
submission's no-native-account contract and native whole-pass distinctions explicit.

### Gate A

- All15 retained Learning failures pass through the actual MCP boundary.
- Valid account + malformed outer/nested/scalar effect -> exact account retained -> actionable
  correction -> explicit valid publication -> no-model cold replay.
- Finish/read/refresh prerequisites -> complete the requested material/account -> capability
  publication plus final research outcome succeeds under the same tool/correction limits.
- The exact same truly malformed sequence still exhausts its existing allowance and blocks a
  later result; a prerequisite cannot provide a route around terminal rejection.
- Preserve accepted-repeat idempotency, wrong/unissued/revoked references, fresh/targeted effects,
  local settlement, mandatory independent capability review and before/after-write crash controls.
- A readiness change after preflight still hits the final guard. Test Search, direct source/history
  continuation and repeat reads at the current freshness boundary; do not add a broader freshness
  policy without an actual failing dependency case.

Use existing Learning submission/combined-argument/combined-submission/local-settlement/whole-pass
and capacity-maintenance files. Add the observed capability-prerequisite regression there. Keep
its component and full-native proofs separate. Do not normalize deliberately invalid first calls.

## 5. Packet B — Complete the generic State codec, preserving semantics

Owner: the generic codec in codex_cli, with one owner for overlapping file edits.

Complete `_compact_semantic_call` / `_compact_repair_scope`, `_call_schema` and
`_parse_transport_call` together. Render and decode current lifecycle and contextual Object-token
arrays in the existing generic ADD representation. Explicitly emit required empty withdraw_add.
Use the existing Object/evidence handle resolution and admission; never accept raw canonical IDs
as newly issued references. Preserve the existing four fields and current formation-mode flags.

Keep old saved four-field calls readable with their existing continuous/empty-context defaults.
Current authoring advertises the full supported representation. Invalid null context, unknown
fields, invalid enum values and unissued/revoked links remain refused. Do not fix rendering by
silently dropping meaningful fields or by converting every domain model_dump into wire.

The native joint codec remains its own supported contract. Learning/Goal test producers should
use their existing operation-specific wire construction, including mandatory null/empty fields;
do not make every caller share a universal serializer or weaken schemas to fit stale fixtures.

### Gate B

- The four existing empty/nonempty × continuous/episodic regressions pass through actual
  rendering -> advertised schema -> decoder -> scoped recombination, with exact meaning equality.
- Actual generic correction -> admission -> publication -> cold replay preserves contextual
  links, lifecycle, all valid siblings, operation identity and withdrawal explanation.
- Existing real July source publication/replay and current unissued-basis withdrawal cases pass;
  ordinary-turn withdrawal, silent loss/reordering and unknown/retained withdrawal stay refused.
- Cover request-sensitive formation modes and synthesized read-only authority where this codec
  actually depends on them. Reject one_off; it is not a current lifecycle.
- Historical four-field decoding remains readable. Current malformed authoring is not silently
  turned into a different meaningful statement.

Do not claim this fixes the native Alpen review loop. It repairs a current generic path.

## 6. Packet C — Make acknowledged publication resumable without rewriting research

Owner: ScientificLearningLoop/worker lifecycle. Reuse the existing inquiry policy, writer,
LearningInquiryReviewRepair validator, native conversation and invocation accounting.

### C0. Prove the smallest semantic core first

Keep the exact two-seed/different-focus reproduction. Let seed1 publish after a capacity slot
opens. Seed2's current writer must return a specifically identified review-required blocker,
while preserving the original acknowledged output and the published sibling. A supplied explicit
review decision must then allow reviewed reuse or justified distinct opening through that same
writer. No additional persistence or dispatcher comes before this core gate.

Distinguish review-required at its real policy/store producer using a narrow typed reason or
subtype carried through the existing conflict contract. Do not infer it from message substrings,
from all ValueError, or just from finding candidates after an unrelated failure. Capacity,
revocation, corruption and unknown commit outcomes keep their existing meanings.

### C1. Store publication work separately from the pre-ack repair journal

Recommended refinement to the earlier plan: after C0 succeeds, add **one nullable
publication_review field to the existing attempts table**, with a small versioned migration.
It records only the pending/approved publication decision: original response digest, exact lookup
receipt/digest, review request/response and existing invocation identity. Keep finite review history
when a changed candidate requires another explicitly authorized decision. Derive original research
and source bodies from their existing immutable receipts; do not duplicate a company snapshot.

Do not overload repair_journal: its writers/readers assume pre-ack work, its acknowledgement path
can complete an inflight repair automatically, and its use can affect physical call counting.
Do not put pending state into learning_seeds.terminal_outcome while the seed is testing: the current
schema forbids that. A separate purpose-specific field on the existing journal row preserves both
lifetimes without a new table, queue or generic workflow engine. Old NULL rows retain old behavior.

Preserve research response_json/digest, initial/issued context/digests, seed_json, prior pre-ack
repair history and observed Learning input receipts exactly. Publication approval is an overlay
limited by existing `validate_inquiry_review_repair`: reviewed IDs/reuse choice/novelty reasoning,
with frozen question, focus, scientific assessment, observations and substantive research intact.
An ephemeral writer context can carry the new lookup delivery; do not mutate the old conversation
merely to make validation pass.

### C2. Wire explicit continuation through the real entry points

- `_apply_final_output` retains publication_pending for this known blocker, with an explicit
  capacity-versus-review reason. Other faults propagate. `_complete_seed` keeps pending research
  testing rather than claiming completed publication.
- `_prepare_native_question` checks pending publication review before replaying a completed
  output. Ordinary recovery first attempts the same known writer command/receipt path, not a
  newly invented proposal. Never rebuild a possibly committed command with different metadata.
- `run_pass_with_tools` must recognize an explicitly authorized publication-review resume before
  its current early publication-recovery return. Default calls/replays remain zero-model.
- Thread this intent from the existing explicit LearningWorker resume action through `_execute`
  and `_run_learning_pass`, with normal authorization and finite model admission. It must not be
  inferred from merely reading or retrying a pending publication. Insufficient/closed budgets
  remain blocking; do not reuse budget-paused as a disguised publication state.
- Reuse the provider's existing resume_seed_ids to freeze selection to pending-review seeds.
  Preparation delivers the saved research and current candidate review. Only the existing
  lookup/review submission operations are eligible; no rediscovery, explanation replacement,
  new capability publication or fresh scientific conclusion is allowed in that review phase.
- Give this phase a small explicit view on NativeLearningQuestion and the existing provider
  preparation adapter. `_learning_question_tools` currently rejects a repair-bearing initial
  request; do not bypass that guard by disguising post-ack work as fresh research. Use the same
  phase-aware preparation for whole-pass and standalone continuation. Unsupported adapters must
  stop before dispatch, not silently fall back to new research.
- In the existing learning_wire/result union, represent publication review with one narrow
  discriminated payload: decision=review_inquiry_publication plus novelty_reason and
  reuse_investigation_id. The host reconstructs the frozen full output and validates it with
  validate_inquiry_review_repair; the model must not copy its old assessment/question/evidence.
  Generate the registered MCP schema and decoder from that same owner. Current research calls
  cannot use the review variant to bypass acknowledgement or source checks.
- Reuse the review policy, not its pre-ack instructions verbatim: current
  INQUIRY_REVIEW_REPAIR_GUIDANCE says the preceding result was not acknowledged. The post-ack
  phase must accurately say research is acknowledged and only publication metadata is open.
- Reuse the existing inquiry-review validator and current transactional writer. A changed,
  closed or inaccessible candidate invalidates the approval or produces the real authority
  denial. Re-check at commit. Exact command/receipt idempotency survives lost acknowledgement.
- Audit early Goal-context authorization as well: research acknowledgement and pass completion
  are different. Reauthorize the sealed research dependency using its retained-input semantics,
  and new publication candidates using current admission. Do not replace old Goal/context bytes
  or silently reject legitimate later Goal progress as if research were being authored again.
  Revoked source authority still blocks. Already completed shared Goal work is not reopened by
  a publication-only session.
- `_finish_native_pass`, worker inspection/results and shared Goal reasoning keep published
  siblings plus pending seeds as a normal aggregate. Observed-context dependencies remain
  observations; they do not gain completed/publication authority through a resume.

Inventory all attempts SQL producers/consumers in scientific_learning.py, postgres.py,
app/capability_inquiries.py and the current qualification/storage readers before the additive
migration. Preserve the six pre-ack repair_journal consumers in the previous inventory. Update
public outcome snapshots only for the explicitly added blocker representation, with exact review.

### Gate C

Run actual native and worker entry points, not just the local writer helper:

- No-model retry reports an actionable pending review and makes no provider call.
- Explicit authorized resume -> current lookup -> strict metadata-only decision -> publication
  -> cold replay; original research, pre-ack repair and observed-input digests match.
- A prior completed pre-ack repair coexists unchanged with publication review.
- Goal progress after research acknowledgement does not rewrite its sealed dependency; current
  source revocation still denies publication/review disclosure. Previously completed Goal work
  retains its receipt without another model assessment.
- Candidate appearance between preflight/commit, closure/revocation after delivery, sibling race
  and concurrent retry all preserve current policy, exact receipts and no duplicate inquiry.
- Precommit rollback and postcommit acknowledgement loss recover the same command once.
- An inflight/unknown review dispatch cannot be relaunched blindly. Existing invocation receipts,
  session accounting and budget holds remain exact; no scheduler/pause/allowance change.
- Wrong review ID and substantive research edits are refused with appropriate feedback.
  A corrected legitimate decision succeeds; rejection alone is insufficient.

## 7. Packet D — Resolve semantic review instability with source-qualified decisions

This is a distinct problem from the structural defects. Preserve the current participation policy:
a material supported omission on a relevant historical Goal can still block; ambiguity remains an
observation/gap. Do not demote findings solely to make a batch publish.

D0 is a source-adjudication gate, before changing prompts or semantic policy. Review the nine saved
finding occurrences against exact role text, Goal-basis/pursuit connection, cutoff and identity.
Classify true omission, false/uncertain criticism, information newly delivered, or earlier-visible
material missed. Use the exposure/preservation receipts above. Some source exposure is established;
full role truth and the ambiguous name mapping are not yet adjudicated. Do not invent the answer.

Then implement only the evidenced minimum in the current goal_participation_review context/packet,
shared-batch acquisition and saved draft feedback:

1. Present the author the relevant Goal-basis/source navigation already available; finish required
   selected reads before asking it to judge that scope. Keep section/range reads and complete
   selected records; do not inject whole documents or every historical Goal into the prompt.
2. Compare actual delivered bodies, not merely catalog handles, when claiming author/reviewer
   context parity. A newly acquired material body is an explicit context delta. Return the delta
   with the actual selected correction and source/pursuit quotations.
3. Carry known review obligations in existing draft feedback, bound to Goal/row, draft digest,
   source/version and required distinction. A correction must close them or retain a precise
   unresolved reason, preserve qualified role scope and keep unrelated valid work.
4. Verify the targeted correction and changed meaning. Do not restart a general historical search
   merely because another review cycle began. Newly discovered material defects must still be
   surfaced; bounded scope does not authorize hiding a known issue or accepting an unsupported
   participant. Keep draft retention and the existing finite correction stop.
5. Resolve people through existing native identity/evidence machinery. Mere name similarity,
   mention, authorship or title does not establish identity or role. Keep an unresolved mapping
   explicit when evidence is insufficient.

Existing shared author/reviewer guidance and context already exist. Do not create another role
ontology, reviewer, truth store, global person-in-document rule or maintenance pipeline. The
source labels in D0 decide whether any further prompt/acquisition change is justified. A code
invariant cannot prove the semantic truth of every natural-language role.

Gate D uses source-adjudicated cases for real participation, incidental mention, historical scope,
uncertain identity and late source delivery. Prove correct update/observation/gap and knowledge
preservation through existing publication/recovery. A fresh source-qualified author/reviewer
qualification is still required; do not claim one accepted review establishes completeness.

## 8. Packet E — Repair ownership seams without changing authority

Apply the existing [115-site/13-family inventory](../../artifacts/failure-diagnosis-20261027/architecture-root-plan.md).
This is evidence-based architecture cleanup, not a wholesale rewrite.

First route27 already-public imports through existing facades and expose only the44 actually
needed coherent domain contracts. Keep symbol identity and behavior. Isolate the sensitive changes:

- Objects owns merge/publication fencing. Tools receives the required same-connection two-phase
  port through existing app composition. Preserve registry lock BEFORE grant lock, original
  lock modes, exact historical grant replay before merged-dependency admission, atomic grant/event
  write and rollback. Supply every real constructor; no permissive default/no-op fence.
- Preserve current snapshot/source authorization in identity and inquiry read projections.
- Keep retrieval adaptation in host composition/current semantic ports instead of provider
  imports into a forbidden later layer.
- Preserve exact Unicode digest bytes, vector checks, dynamic codec flags and bearer parsing.
  Do not replace an implementation with a similarly named helper without parity.

Gate E: zero current architecture diagnostics, all negative fixtures intact, same-connection
merge/issuance races and moved behavior's actual authority/codec/receipt/replay gates pass.
No broad allowlist, underscore-export blanket or duplicate parser is an acceptable fix.

## 9. Packet F — Enforce closure and preserve cost

Use the current provider-path inventory, consolidation manifest/checker, Make and tests. Add one
focused test-operation-lifecycle Make target using the existing pytest files to execute these
concrete boundaries together. Wire it into the existing aggregate; do not build another test framework. Bind the three known recurring
boundary requirements and the prerequisite sequence to named implementations and substantive
assertions while preserving every current27 guarantee.

Every qualification receipt must identify actual imported module paths/hashes, HEAD plus dirty
source manifest, target database identity and provider-disabled configuration. Reuse the existing
provenance/preparation machinery. A branch name or earlier passing snapshot is insufficient.

The aggregate must collect required static and functional outcomes even if an earlier group
fails, and return failure if any group fails. A red architecture/type group must not prevent later
functional evidence from executing or be ignored. Within a focused regression run, fail-fast is
fine; it must not masquerade as full coverage. Scope expansion follows concrete shared-code
producers/consumers, not general architectural proximity.

Execution order: A and B may proceed independently with explicit codex_cli file ownership; C0 can
run alongside them, then C's native integration follows A. E's pure facade changes can parallel
those packets; transaction/codec seams have separate owners. D0 uses saved evidence independently;
semantic implementation waits for its rubric. F's maps/gates grow with completed packets. Do not
merge overlapping dirty snapshots or use file recency/ancestry as behavior proof.

Keep existing incremental preparation (`advance_identity_context`) and lexical preparation.
They are already present in this candidate; do not reimplement a historical missing optimization.
Where these changes touch acquisition/revalidation, keep exact fresh/reused parity, current authority,
rollback invalidation and bounded work-count gates. Compare the affected complete operation on an
authorized existing-data scale before latency claims. Current65–87-second live tool observations
under concurrent testing do not prove a sub45-second bound; earlier tool time and all host time
were different measurements. No unrelated retrieval rewrite is included.

After targeted packets pass, run their real composition/recovery gates. The55-file ownership
repair plus shared MCP/lifecycle changes justify one final current backend regression run; do not
repeat the entire suite after each patch. Keep old opt-in model canaries separate. No frontend
redesign/browser campaign is part of this backend plan; test an existing frontend contract only
if an actual changed response dependency requires it. Preserve unrelated existing lint/type
failures as separate outcomes rather than quietly fixing or suppressing them for a green count.

## 10. Release proof, resource limits and cleanup

Deterministic closure requires: all surviving original failed nodes and the four codec regressions
pass; the new prerequisite and publication-resume cases pass;115 architecture diagnostics are
resolved without rule weakening. Successful expected correction must reach publication/restart,
with zero knowledge loss and exact invocation accounting. Original malformed/auth/fault/exhaustion
rejections remain. Current test-side fixes and the six-parameter retirement mapping stay preserved.

Fresh model quality requires separate bounded authorization after these gates. Freeze candidate
bytes once, name the model/settings, use an isolated Alpen copy and a new finite allowance, and
retain failures. Re-run batch1240 plus first Learning on the last published frontier. Measure:
normal first submission versus protocol progress versus actual structural correction; source-
adjudicated Goal/identity correctness; every research disposition; bounded capability conditions/
unknowns; staging work/time; canonical publication and provider-forbidden replay. A valid
no_candidate is useful restraint, not automatically a failure. Workflow completion is not proof
that every question was accepted or the company is fully understood.

Do not change a frozen runtime while its proof runs, reopen old budgets, invent employee answers
or resume original Alpen. Existing in-flight token accounting cannot enforce an unreported hard
8M ceiling; retain honest finite admission/usage records, and do not solve that separate backend
limitation by changing allowance semantics. No live call or company-copy creation is authorized
by this written plan alone.

Lifecycle accounting for implementation:

| Category | Proposed change / preservation |
| --- | --- |
| Runtime | Modify existing MCP routing/readiness, generic codec, scientific publication continuation and precise ownership seams; no second engine |
| Contracts | Complete generic fields, precise prerequisite/blocker feedback and metadata-only inquiry review; keep old receipt decoding and authority |
| Storage | After C0 only, one nullable field on existing attempts plus one additive migration; keep repair_journal and all original history |
| Configuration/budgets/pauses | No increases, defaults, scheduler or pause changes |
| Product/UI | No redesign or separate workflow; existing consumers updated only for an actual changed contract |
| Tests/gates | Retain original assertions and failures; add current prerequisite/resume success+fault proofs; explicit incoming-behavior mappings |
| Superseded/removed | Conflicting early rejection routing, malformed-control assumptions, inappropriate prerequisite charging and obsolete private cross-imports |
| Preserved compatibility | Historical four-field calls, pre-ack repair journals, frozen artifacts and actual supported generic/standalone routes; no retirement based on age |
| Proof artifacts/data copies | Preserve compact model/source/fault receipts; retire any future owned copy only after exact-OID/zero-client checks and final absence; preserve original company data |

No temporary dual writes or feature flags are proposed. Wire compatibility is a deliberate durable
read obligation; owner is the existing provider codec and it cannot be deleted while retained
receipts depend on it. Production composition must use one required fence/owner, with obsolete
imports removed in the same packet. Any unexpected temporary path needs an explicit owner and
removal gate before introduction.

This plan refines the older fix proposal using actual entry-point, schema and live-feedback evidence.
It aims to eliminate the demonstrated host contradictions and enforce their successful lifecycle.
It does not promise zero future model mistakes or that every possible schedule has been tested.
