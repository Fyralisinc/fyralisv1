# Shared identity, assimilation and Search conversation — proposed plan

2026-09-11. Planning only: no runtime change, migration, model call, rollout, merge or adoption
is authorized by this document. The user requested a detailed plan after discussing whether to
combine the three activities. This is a proposed implementation and experiment sequence, not a
claim that the combined system already exists.

## Objective and baseline

For one frozen incoming unit of Evidence, allow one model conversation to investigate identity
and business meaning, Search as needed, submit identity decisions to trusted code, receive actual
Object handles and refreshed State, and finish the current belief-reconciliation flow.

Use the existing identity plus MCP integration as the baseline:
`codex/mcp-search-current-main`, starting at main a20340c4 with the current uncommitted MCP changes.
Before implementation, preserve tracked changes and untracked proof artifacts, checkpoint the
complete tested candidate, and create a separate codex/ branch. Do not branch from bare a20340c4
and accidentally omit the MCP work. Compare actual source hashes and current main before selecting
the latest compatible prompt. Keep existing company databases and historical receipts untouched.

Two comparisons have different purposes:
- Primary: separate identity conversation followed by MCP assimilation versus a shared identity +
  MCP assimilation conversation. This isolates the added value of sharing identity reasoning.
- Secondary, after the primary gate: the earlier terminal-Search design versus the selected MCP
  design. Do not attribute improvements from changing both identity and Search at once to either.

## Current seams verified in code

- `app/identity_ingestion.py`: SourceIdentityIngestor appends with an identity route hold,
  registers directory identities/binds native authors, resolves identity, performs bounded
  reconsideration, then releases the route for downstream work.
- `objects/identity_service.py`: resolve prepares a frozen context and journal entry, invokes
  identify, validates, and calls an atomic commit. Commit checks registry version and exact visible
  support; creation, binding and the completed identity receipt are written together.
- `objects/discovery.py`: model proposals use source quotes; code anchors offsets. Existing actions
  are match, create, ambiguous, unresolved and not_entity. Reuse these semantics.
- `providers/codex_search_mcp.py`: one temporary authenticated MCP gateway currently exposes only
  read-only Search. An identity tool would introduce a write operation and must be described as such.
- `providers/codex_cli.py`: current native belief schema freezes Object, belief and stable-question
  choices at session start; Evidence handles alone can currently be discovered dynamically.
- `semantic_loop/runtime.py`: Search refreshes visible context but retains existing State write
  authority. Accepted new identities require an explicit trusted context transition.
- `retrieval/types.py`: snapshots pin Evidence, State, Object and binding cutoffs. Handles depend
  on tenant, run scope, access scope, kind and canonical ID, so retaining the run/access scope can
  preserve handles even when an authorized identity checkpoint changes Object/binding visibility.
- `workflows/ingest.py` and `workflows/batch_store.py`: durable jobs, batches and acknowledgement
  already exist. Reuse them; do not let a normal worker assimilate a completed shared-session input.

## Proposed semantic contract

One conversation may Search before and after identity acceptance. The model first investigates
whatever materially affects interpretation; there is no forced Search count or mandatory creation.
It submits source-grounded identity proposals through `apply_identity_decisions`. The name is
provisional, but the tool must make its write effect explicit. Trusted code anchors references,
validates admissibility, applies decisions, and returns accepted canonical handles and current
State orientation. It never calls another identity LLM inside this tool.

The final model response remains declarative belief reconciliation. Existing compilation,
operation admission and State persistence follow. Do not replace this with a giant final JSON
combining provisional Object IDs and State writes. Do not expose arbitrary registry writes,
merges, SQL, caller-selected tenant/snapshot authority, or multiple narrow CRUD tools.

Keep deterministic source-native IDs, known authors and directory handling outside the model.
Candidate names are possible matches, not accepted identities. Search rank, an earlier State
summary and a model's own explanation are not source support for identity. Retrieved Evidence
must pass the identity support-flow rules as well as ordinary read access; a user being able to
read a private record does not automatically allow it to establish a public source's binding.

Uncertainty remains a successful representational outcome. The model can preserve an unresolved
reference, retain supported meaning under an eligible owner, and create a material clarification
Investigation. A company fallback is an owner, never a claim that the company is the referent.
Do not require every noun to become an Object or every source fragment to receive an identity.
Keep conservative continuing-identity eligibility and the latest material-uncertainty guidance.

For the first version, one accepted identity envelope per source is sufficient. Searches and
rejected proposal repairs can precede it. Duplicate delivery returns the accepted result. A
substantively changed proposal after acceptance uses an explicit correction/reconsideration
path rather than silently replacing the accepted decision. This bounds the first implementation;
it does not forbid future Evidence from correcting identity.

## Phase 1 — Freeze the experiment and build the smallest executable core

Before new schemas or worker machinery, build a focused test coordinator using existing proposal
anchoring, validation, retrieval interfaces and reconciliation compiler with disposable or in-memory
stores. No alternative ontology, generalized agent framework or speculative workflow engine.

Initial inputs contain raw source Evidence, source-native identity facts, a compact candidate
catalog with support, and relevant existing State as orientation. Do not dump every Object's State
or expose expected identities, answers, exact Search queries or hidden governing records.

The coordinator owns one conversation with two tools: existing Search and identity application.
Return compact tool deltas containing accepted/rejected decisions, actual handles, relevant State
and a context revision. Search during identity investigation must work without an existing binding
and must be able to expose an existing candidate omitted from the initial catalog. The frozen
Evidence cutoff applies to all Search results and identity candidates. New tool results extend the
issued source/candidate set only through trusted retrieval, with truthful truncation reporting.

Use real source offsets computed by the existing anchoring code, not model-generated offsets.
Reuse the existing creation/matching/uncertainty decisions. Existing non-native identify remains a
wrapper over the same prepare/validate/apply core, not a second implementation of identity rules.

Core gate G0, before persistence expansion:
- A searched source resolves an ambiguous existing referent and is used in a grounded State result.
- A supported new Object receives a trusted handle that the final reconciliation can use.
- A genuinely ambiguous source retains safe meaning without invented identity.
- A fake canonical handle is rejected, while a legitimately issued post-tool handle is accepted.
- No hidden second identify call and no scripted query/answer instructions.

First prove these with deterministic tests. Then run a bounded paired live semantic screen on the
same cases. Screen failure triggers diagnosis of the exact boundary; do not build the worker and
migration layers simply because the architecture sounds attractive. The core screen does not
qualify production persistence or recovery.

## Phase 2 — Extract trusted identity execution without duplicating its rules

Refactor IdentityService.resolve into a model-independent prepared-decision path plus its current
identify wrapper. Preserve saved request/output replay, exact source support, alias visibility,
registry conflict checks, local-to-canonical mapping, corrections and late-reconsideration receipts.
`_commit` is currently private and expects a prepared run; an MCP handler must not call it directly
with model-supplied context or version numbers.

The MCP provider uses the model-facing quote-based proposal shape. The tool adapts it through the
same anchoring and validation path as the separate provider. The run owns command IDs, context
revisions, provider provenance and budgets. The model may reference only issued source/Object
handles. Return an explicit mapping for newly created local proposals and accepted existing Objects.

Malformed requests or unsupported identity effects return concise structured feedback: proposal
index/source reference, error code, exact reason, whether retrying can help, and accepted effects
if any. Failed validation before the atomic commit writes no decisions. A replayed accepted call
returns its result rather than consuming another creation or introducing a new model decision.

Do not add semantic string heuristics, similarity-as-identity rules, arbitrary confidence cutoffs,
mandatory exhaustive noun coverage, or a new LLM validator. Validation continues to protect source,
identity, access and mutation integrity. Ambiguity is represented rather than rejected as failure.

## Phase 3 — Refresh context and the final schema correctly

This is a required integration change, not optional prompt wording.

After accepted identity decisions, trusted code must update the current source bindings, expose
accepted Objects, select their relevant existing State, issue legitimate State targets and rebuild
the current reconciliation projection. Existing owner rules still decide which Objects are eligible;
merely discovering an unrelated Object through Search does not grant write authority.

Extend structural schema support to Object, belief, stable-question and Investigation references
that can legitimately be issued after session start. Validate all references and operation permissions
against the final trusted projection. Remove stale start-of-session enums/maxima only where dynamic
issuance requires it; retain exact membership and lifecycle checks in the parser/compiler.
Test zero initial Objects, an existing Object with nonempty State, and a new Object in one session.
Both the final parser and compiler must consume the same refreshed context.

Freeze the input membership, Evidence cutoff, semantic history cutoff and access scope. At the
identity checkpoint, record before/after Object and binding cutoffs under the registry transaction
and fence. Advance only through the session's accepted identity effects. Do not simply refreeze the
whole database or bump scalar cutoffs and accidentally admit concurrent unrelated changes.
If the registry changed outside the prepared fence, reprepare the bounded identity context or return
a precise conflict; never silently reinterpret a stale proposal. No long-held lock during inference.

Searches before and after the checkpoint retain their own snapshot revisions and replay recipes.
Preserve run/access scope so existing handles remain stable where their meaning remains valid;
explicitly supersede changed bindings/context. A generic global snapshot-overlay subsystem is not
part of this plan. Gate G1 must prove the minimal checkpoint implementation with interleaved writes.

## Phase 4 — Durable ownership, replay and recovery

Use existing identity receipts for accepted identity effects and existing semantic receipts for
State effects. Add only the minimal durable link from the shared run/tool ordinal to identity command,
request digest, accepted result and context revision, after G0 proves the semantic core useful.
The exact new migration is chosen after inspecting the latest manifest. Preserve all old migrations.

Persist identity completion atomically with its Object/binding effects using the existing transaction.
If the process dies before the shared-run link is stored, recover through the deterministic identity
command ID and existing completed receipt. Never rely on an in-memory tool result for deduplication.
Persist tool order and issuance metadata sufficient to reconstruct supported context without model
reasoning transcripts. Reuse content-free source-reference Search replay rather than copy raw Evidence.

The outer run exclusively owns each input until State completion or an explicit terminal outcome.
Do not call release_identity_route in the middle and let an ordinary worker race the shared session.
Adapt the existing jobs/batch ownership and route acknowledgement so the accepted semantic receipt
accounts for the source exactly once. Prove the route/receipt handoff across crashes; do not merely
suppress a duplicate worker after it has already made model calls.

A valid identity may remain committed when later assimilation fails. That is a durable partial stage,
not a successful completed input and not a reason to undo a grounded identity. Resume assimilation
from the accepted identity result. The original provider conversation may be unavailable after a
crash; a replacement session must receive reconstructed accepted context. Never promise zero provider
calls for an interrupted unfinished conversation. Completed-run replay must be call-free and unchanged.

Required fault cases:
1. Crash before identity commit: no identity effect.
2. Crash after identity commit but before tool response/link: recover same Object IDs and receipt.
3. Duplicate/concurrent delivery: one accepted command; no duplicate Objects or State effects.
4. Timeout after identity: retry/resume assimilation, preserving completed identity.
5. Crash after State commit but before route acknowledgement: acknowledge from the receipt; no rerun.
6. Registry changes between proposal and commit: truthful conflict/context refresh; no stale binding.
7. Access revocation during the session or replay: reject affected support/writes without leaking it.
8. Late Search contradicts a committed identity: preserve the discrepancy and use existing explicit
   correction handling; do not overwrite an unrelated Object's State to finish the run.
9. Source revision or parent clarification: retain existing support invalidation and bounded historical
   reconsideration. Historical recovery may remain a separate job and must be accounted for honestly.

Repair and transport retry counters remain distinct, persisted and bounded. Use the same declared
budgets in both experiment arms, include unsuccessful calls in measurements, and stop with precise
feedback when the failure cannot be repaired by changing model output. Reuse current validated limits;
do not introduce an unbounded loop or increase limits solely to make the experiment pass.

Gate G1: actual PostgreSQL identity + State + route recovery and exact terminal replay pass, including
foreign concurrent writes and post-tool references. Only then integrate the normal worker path.

## Phase 5 — Composition and batch integration

Add one explicit experimental selection in application composition, on the separate branch. The
application/workflow layer coordinates identity and semantic dependencies; the Object subsystem must
not import the provider, MCP server, semantic loop or application. Provider tools receive narrow callbacks.
The old standalone path calls the shared identity core and remains the comparison/fallback.

Keep the current batching policy. A first single-record fixture is a mechanism test, not a latency
comparison with production batches. Before deployment qualification, run the combined path with the
same frozen multi-record membership as the separate path. Keep source-specific identity receipts and
support even when one conversation handles several records. Reuse established Objects across the batch.
Do not erase directory handling, source-native author binding, revisions, bounded reconsideration,
company fallback or independent Learning scheduling. One batch may require multiple accepted source
identity envelopes; record each separately and refresh the shared context after accepted changes.

## Phase 6 — Paired quality and efficiency evaluation

Start with eight frozen scenarios in fresh isolated stores:
1. Established project/person with reliable native references: no unnecessary Search or creation.
2. A genuinely new persistent project, with a separate incidental noun that should not become an Object.
3. Same/similar project names, resolved only by retrieved source context.
4. An existing referent omitted from initial candidates, found through Search; no duplicate creation.
5. Unresolvable reference: attributed meaning and material clarification survive without invented identity.
6. A maintained notebook versus a one-off scratch note: contextual eligibility, no hard type whitelist.
7. A cross-project dependency whose second source is not returned in the first Search: actual dependent
   Search choice and result contribution, rather than a scripted two-query test.
8. A multi-record clarification/revision sequence changing an earlier ambiguous or accepted interpretation.

Use the same model/build, reasoning effort, batch membership, source bytes, cutoffs, starting registry
and State, retrieval candidate implementation, access, and declared budgets in both arms. Share the
same identity and assimilation guidance text where possible. Only the sequencing/tool integration should
differ. Expected results stay in the evaluator. Do not prebind ambiguous mentions or preinject required
historical sources. Both arms may choose no Search when sufficient context exists.

Run one pair per scenario first: 16 end-to-end trial units, not 16 model calls. Review every failure
before expanding. Freeze the successful candidate, then run two further repetitions of all eight pairs
for 24 pairs total. Alternate/randomize arm order to reduce cache/time-of-day bias. Preserve every
failed receipt and version new candidate runs after any repair; never quietly replace bad samples.
This is a bounded screen and initial comparison, not a statistically strong production guarantee.

Measure from first provider work through final durable State/acknowledgement:
- Correct identity matches, supported creations, false creations/merges and appropriate uncertainty.
- Meaning coverage, wrong-owner contamination, lost qualifications, unsupported certainty, contradiction
  handling and actual contribution from discovered sources to final State or Investigation.
- Completion, repairs, retries, duplicate writes, no-op replay and recovery correctness.
- End-to-end latency; identity/Search/model/commit timing where observable; median and observed tail.
- Actual provider-reported input, cached input, output and reasoning tokens with their documented
  accounting relationship. Do not double-count reasoning if it is included in output.
- All model invocations, session counts, Search calls and transport retries. Session count is not
  inference-request count. Missing usage remains unavailable, never an estimated zero.

The existing evaluation adapter estimates some tokens from characters; use raw provider completion
usage for this comparison. Retain input/schema hashes, prompt versions, source/State snapshots,
provider settings, failures, raw safe usage and adjudication separately. Native tool errors and retries
must be included in cost/latency totals. Cache behavior must be reported, not normalized away silently.

Gate G2: no new fabricated identity, source/access violation, wrong-owner write or duplicate effect;
all required facts/qualifications and uncertainties meet the frozen case criteria; completion and
recovery are at least as good as baseline. Report any baseline failures as failures too. Adopt only
if the candidate also improves grounded meaning or has a clear practical efficiency benefit without
quality loss. A suggested efficiency target is 20% lower median end-to-end latency or uncached input
usage, with no material tail/retry regression; this is a proposed practical threshold, not an observed
result or statistical significance claim. Token counts alone are not monetary costs.

## Phase 7 — Adoption or rejection and cleanup

If the candidate passes, run the existing small Rook pilot through real automatic identity and actual
retrieval, then expand to the two-month demo under a separate rollout decision. The initial suite does
not prove production source ingestion, all company histories or independent Learning behavior.

After adoption, the chosen native composition must stop making a separate identify call for the same
input. Remove experimental-only orchestration, redundant prompt rebuilding and duplicate routing for
that path. Preserve standalone identity for native-directory/correction/reconsideration entry points
and supported non-native providers. Historical protocols and migrations remain replayable.

If rejected, retain the experiment/proof and remove any experimental runtime selection from the normal
composition. Keep only independently useful repairs with their own tests. Do not leave two accidental
default architectures or claim success from fewer process launches alone.

Experimental selection owner: application/semantic runtime. Cleanup gate: G2 plus bounded Rook pilot
and explicit adoption/rejection. If adoption is postponed, record it in todo with this gate. Broader
retirement of terminal Search remains the separate compatibility decision in the MCP integration plan.

## Lifecycle inventory before implementation

| Surface | Added or changed | Superseded, preserved, or removed |
| --- | --- | --- |
| Runtime | One shared-session coordinator; prepared identity apply path; native identity tool; trusted context transition | Separate identify call superseded only in selected native ingestion; existing rules shared |
| Contracts | Typed identity tool input/result, context revision/checkpoint, dynamic issued-reference parsing | Existing identity actions, source anchoring and belief output semantics preserved |
| Schemas/migrations | Minimal durable session-to-identity receipt linkage after G0; next unused migration only | No new Object kinds, entity graph, raw-Evidence copies or historical migration changes |
| Retrieval | Preidentity Search/candidate exposure and per-checkpoint replay | Existing ranking, access, source authority and bounded budgets preserved |
| Workflows | Exclusive input ownership and existing job/batch acknowledgement integration | Early route release superseded for shared runs; standalone routing preserved |
| Provider/config | Existing MCP gateway gains one explicit write tool; one experimental composition selection | Latest semantic guidance retained; no generic agent framework or new deployment |
| Tests/proof | Core, fake/provider-free, PostgreSQL faults, blinded paired live suite, Rook pilot | Historical failures/receipts immutable; no baseline rewrites |
| Documentation | This plan, then journey/decisions/learnings/todo when implementation/adoption warrants | Planning is not recorded as implemented or accepted behavior |
| Deletions | On adoption remove selected native path's redundant identify launch and experimental wiring | No data deletion; standalone compatibility removed only after explicit consumer retirement |

Before closing, inventory all producers/consumers: public exports/snapshots, app/source ingestion,
workflows, provider serializers and diagnostics, retrieval replay, identity journaling and correction,
State target selection/admission, evaluation wrappers, scripts and frozen test adapters. Update every
active consumer of changed contracts. Record exactly what was removed and what remains supported.

## Deliverables and immediate next step

Deliver: frozen baseline and inputs; runnable core and gate report; minimal trusted identity refactor;
post-identity context/schema proof; durable replay/route recovery; integrated batch runner; paired
quality/latency/token report with raw receipts; explicit adopt/reject and cleanup inventory.

The first execution step is preserving the complete MCP worktree and building G0. Do not begin with a
full-company run or persistence expansion. Do not merge into main merely because the core executes.


## Execution started — 2026-09-11

User authorized implementation in a new branch. Complete MCP baseline is checkpointed at9133cd02;
working branch codex/unified-identity-assimilation. Start with G0: add an explicitly invoked provider
core and one identity tool to the existing gateway, dynamic final-reference schema and disposable
qualification coordinator/tests. Current composition, storage schemas, migration chain and defaults
remain unchanged before G0. The new callback does not call an identity LLM. Preserve existing Search
mode as read-only when no identity executor is supplied. Temporary experimental core owner is the
application/provider integration; G0 and G2/adoption determine integration or removal.


## G0 checkpoint — 2026-09-11

Prototype and corrected bounded live screen complete. 223 regressions pass; real provider uses both
tools and final current belief compiler. Missing-candidate pair shows meaningful recovery in the combined
arm; new-project and unresolved controls retain the required information. This remains a disposable
registry/retrieval experiment. No durable combined commit, workflow or production-default adoption.

Evidence: artifacts/unified-identity-g0/report.md and adjudication.json. Initial malformed allowance and
incorrect candidate-completeness receipts are preserved. No general performance improvement; combined
was slower in two retained pairs with higher total input tokens in all three. Existing normal defaults
are intact. G1/G2 and real pilot remain outstanding; the broad plan is not marked complete.


## G1 foundation checkpoint — 2026-09-11

Implemented shared durable identity preparation/application, source-context extension and atomic
Object/binding cutoff receipts. SemanticLoop now exposes its real provider boundary as a continuation;
ordinary run drives that same generator. This is the selected replacement for mutating a journaled
request or feeding a fake model into the writer. New public contracts are snapshotted; historical
migrations and defaults are unchanged. Runtime consumer inventory is recorded with the proof bundle.

The outer coordinator is still required. It must start the semantic continuation only after accepted
identity, persist preidentity Search receipts and link them to the identity checkpoint/semantic attempt,
retain frozen Evidence/State history, and own source routing through normal workflow acknowledgement.
Do not call G1 or the live pilot complete from the foundation tests. Full detailed status and lifecycle:
artifacts/unified-identity-g1-foundation/report.md.
