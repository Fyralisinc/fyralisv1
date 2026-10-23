# Ask answer reuse from existing company knowledge

Research and proposed implementation sequence, October 20, 2026.

Ask should return an existing, authorized answer when it already answers the requested question.
Use generation for missing interpretation, synthesis or investigation. State supplies learned
answers; Goals supply declared intent and saved assessments; inquiries supply recorded uncertainty.
Keep those meanings distinct. The share of real questions that can bypass generation is unmeasured.

This applies external implementation patterns to current Fyralis paths. It does not implement or
activate a new route. The human-paused Ask campaign remains paused, with 75 completed physical calls
and no final same-build repeat matrix. No embedding/generative inference, database mutation,
provider activation, maintenance or continuation is part of this research.

## Existing implementations and useful lessons

| Implementation | Observed mechanism | Application to Fyralis |
| --- | --- | --- |
| [AWS QnABot settings](https://raw.githubusercontent.com/aws-solutions-library-samples/qnabot-on-aws/main/source/docs/settings.md) | Searches question fields first, can fall back to answer fields, and rejects embedding matches below configured thresholds before broader fallback. | Treat State's dimension/question as the first answer-match target. Use statement text for additional discovery. A related passage need not answer the same question. |
| [Microsoft Custom Question Answering API](https://learn.microsoft.com/en-us/rest/api/language/question-answering/question-answering/get-answers?view=rest-language-question-answering-2023-04-01) and [confidence guidance](https://learn.microsoft.com/en-us/azure/ai-services/language-service/question-answering/concepts/confidence-score) | Returns stored answers using exact QnA IDs or questions, metadata filters, thresholds and prior-question context. Thresholds require testing for the particular knowledge base. | A selected State entry can bypass semantic matching. Free-text matching needs calibrated acceptance and context; do not copy another system's numeric threshold. These are architecture references, not a recommendation to adopt the hosted product. |
| [Sentence Transformers semantic search](https://www.sbert.net/examples/sentence_transformer/applications/semantic-search/README.html) | Distinguishes matching similar questions from retrieving a longer answering passage. Corpus vectors are reusable; the query is encoded at lookup time. | Compare question-only and question-plus-answer retrieval views. Preserve owner context without letting a long statement dominate the question being matched. Reuse the existing embedding contract first. |
| [Sentence Transformers retrieve and rerank](https://www.sbert.net/examples/sentence_transformer/applications/retrieve_rerank/README.html) | Retrieves candidates with lexical or dense search, then optionally scores the query and candidate jointly using a cross-encoder. | A small reranker is an optional later experiment if it improves direct-answer precision enough to justify its inference cost. A relevance score alone does not certify answer sufficiency. |
| [Redis semantic-cache example](https://redis.io/docs/latest/develop/use-cases/semantic-cache/nodejs/) | Embeds a prompt, retrieves a scoped nearest cached prompt, applies a threshold and returns its stored response on a hit; otherwise generates and caches an answer. Uses metadata filters and expiry. | Reuse the hit/miss cascade and scope discipline. Bind reuse to canonical versions and access, rather than trusting expiry alone. PostgreSQL already holds the needed knowledge and caches; adding Redis is not required. The example uses a mock generator, so it is not a Fyralis cost benchmark. |
| [Azure AI Search semantic answers](https://learn.microsoft.com/en-us/azure/search/semantic-answers) | A reading-comprehension model selects existing answer passages rather than generating new prose; it can return no answer. | Render a stored State statement without rewriting it. Reading-comprehension, embedding and reranking models are still inference; bypassing generation is not necessarily bypassing all models. |

The resulting hypothesis is a retrieval-first answer cascade over maintained company records.
Fyralis already has reusable answers before a user asks. It need not create a second FAQ truth
store or automatically turn generated Ask replies into learned State.

## Current code and missing boundaries

`semantic_loop/object_states.py::ObjectLocalStateEntryRecord` already carries a question-like
`dimension`, its `statement`, owner/grounding, immutable entry/version IDs, effective time,
formation mode and complete source support. `QuestionAnsweringService` retrieves State but invokes
the semantic runner to author ordinary answers. There is no qualified direct State answer route.

`semantic_loop/state_discovery.py::discover_state` already combines semantic similarity, lexical
overlap and participant hints, and reuses vectors by tenant/model/text digest. Discovery results
are pinned to request/snapshot/principal identity and cached reads recheck visibility.
`migrations/retrieval/003_state_discovery.sql` supplies the derived vector and discovery caches.
`app/compose.py` accepts an optional State embedding transport; the inspected
`scripts/serve_company_preview.py` composition does not supply it. Implemented/injectable does not
mean active in the paused Ask host. Its earlier synthetic retrieval proof does not qualify
automatic real-company answer matching.

Two limitations matter before reuse. Existing discovery ranks candidates; its rank-fusion scores
are not calibrated answer confidence. It also considers current and historical State and can embed
uncached authorized candidate texts in batches during a lookup, then computes a question vector.
Simply switching it on could put a substantial cold indexing cost on the first Ask. Its 512-dimensional
contract and 4,096-candidate work bound must be respected and measured, not silently replaced by a
different library/model or an unbounded scan.

Other readers already preserve meaning and authority:

| Record | Direct response that can be appropriate | Meaning to preserve |
| --- | --- | --- |
| State | Full stored answer with matched question, sources and available time/formation labels. | Current learned belief at the authorized snapshot; a synthesis remains an inference. A historical hit is not current. |
| Goal | Declared owner, desired outcome, conditions and status, or a link to the saved Goal. | Intent/status of the Goal record does not prove execution, assignment to a particular person or achievement. Reuse `PostgresGoalStore` and `ProductGoalService`. |
| Current Gap or Next | Existing assessment/recommendation with its freshness and basis. | A stale/unassessed result is not current; a recommendation is not completed work. Preserve exact Goal/assessment versions and use existing authorized readers. |
| Inquiry | Recorded open question, what remains unresolved and what evidence is requested. | Its working hypothesis is not established company fact. An open record can lag newer knowledge; it does not prove the answer is unknown throughout the company. Reuse `PostgresInvestigationStore.search_open` and existing lookup scope. |
| Decision | Existing recorded decision, status and authority where actually present. | A suggested option or draft is not an accepted decision. |
| Evidence | Original captured passage and source metadata. | It establishes what that record says; source age and inference remain visible. |

`product/ask.py::ProductAskRequest.resolved` and `ProductGoalService.ask_attention/ask_changes`
already provide zero-generation product reads. Keep these first. The existing inquiry matcher
explicitly treats lexical/focus similarity as candidate nomination, not equivalence; retain that rule.

## Proposed answer cascade

1. Resolve existing typed product requests or an explicitly selected saved question/record.
   Reauthorize and render the stored result; no embedding or generation is needed for selection.
2. For free text, keep the actual question separate from trusted actor and selected-Goal context.
   Retrieve authorized current candidates with existing lexical/identity signals and reusable
   embeddings. Keep candidate record types explicit. Embed a distinct query once and reuse its vector
   across compatible searches; exact repeats can reuse the vector without reusing stale authority.
3. Admit a direct answer only when the candidate answers the requested subject, relation, time and
   scope, with its necessary qualifications. Start with explicit/exact selection. Enable automatic
   paraphrase acceptance only after its error/coverage tradeoff passes held-out review.
4. If ambiguous, offer the relevant saved questions or use the existing model path. Questions needing
   several independent answers, causal interpretation, temporal comparison, conflict resolution or
   new inference use a small selected context. Exact-source requests read originals, not State prose.
5. Revalidate versions, complete supporting access and processing/assessment currentness at release.
   Return source links and material gaps through the normal product answer flow.

The direct response should identify the matched saved question and preserve the full answer, including
uncertainty. A query asking who *approved* a role must not receive a stored answer about who
*proposed* it as an exact answer. Entity/time checks, negation, a top-candidate margin and similarity
scores can supply signals; none is a general proof of semantic completeness. Unknown scope falls
back rather than being guessed by another brittle keyword classifier.

Use one total model-packet budget for generated fallbacks. Do not enlarge State for every exact
source read. A missed candidate and a candidate that cannot answer the question are different
diagnostics and should be measured separately.

## Interactive latency requirements

Speed is an explicit acceptance criterion, alongside answer correctness. Proposed warm end-to-end
targets are below; these are design targets, not measurements or promises from the current host.
Measure submission to the usable, authorized answer under a stated deployment/network/workload.
Do not count an acknowledgement, progress animation or unsupported draft as answer delivery.

| Path | Proposed p95 target | Required work on the request path |
| --- | --- | --- |
| Selected record, exact stored answer or known product read | At most 300 ms | Resolve scope, read the record, validate current version/support access and render. No embedding or generation. |
| Free-text match to a stored answer | At most 1 second | At most one uncached query embedding, small candidate lookup, admission and the same release checks. No generation. |
| Original passage opening | At most 300 ms | Authorized immutable passage read; reuse content safely while rechecking mutable access. |
| Small synthesis over sufficient retrieved knowledge | At most 5 seconds | One small generation plus grounding/release. The provider/transport/context combination must demonstrate this before the target is accepted as met. |
| Deeper source investigation | Separate bounded research path | Show useful authorized saved knowledge promptly when it actually covers part of the request, label the remainder pending, and measure the final answer separately. Do not silently stretch routine lookup latency or call a partial answer complete. |

Keep the read path small. Reuse unchanged entry and query vectors; do not bulk-embed current/history
State on a cold Ask. Prepare needed vectors through controlled existing update/preparation operations
before enabling the semantic path. If unavailable, retain a correct lexical/direct route or report
the limitation; do not hide expensive initialization inside the first request. No scheduler is
introduced by this plan.

Use selective indexed candidate reads and hydrate only the selected records. Batch source/version/
visibility checks with the existing authorization primitives. A cache hit still checks access;
avoid rerunning discovery/ranking just to reauthorize. Keep complete necessary qualifications and
support rather than shortening answers to satisfy a stopwatch. Measure exact scoring at the real
candidate count before adopting an ANN index or another service.

Keep the embedding runtime warm and reuse available connections/transports where supported.
Measure provider process startup, prompt preparation/prefill, generation and final release separately.
Current stateless CLI calls and large post-Search packets cannot be assumed to meet the synthesis
target. Choose a transport/model/context combination only after the same quality and latency gate;
no provider change or inference experiment is activated here. Progressive output may expose only
admitted grounded content; raw model tokens must not bypass trusted release.

Record p50/p95/p99 under cold/warm conditions and concurrent requests, including source opens,
cache invalidation and permission changes. Add a total interactive deadline and cancellation/recovery
contract during implementation; per-provider timeouts alone do not bound the whole question.
If the five-second synthesis target requires unacceptable semantic loss, retain correctness and
explicitly route that workload to deeper investigation rather than claiming the speed gate passes.

## Smallest implementation gate

First prove an authorized State entry can be selected and returned without a generative provider,
through ProductAsk, trusted citation release, an original-source read and repeated authorization.
Compare the exact returned statement/qualifications/support with the canonical version. Reuse the
existing release primitives and input-authorization closure; do not fabricate a model attempt or
report an unperformed model call. Inventory the necessary receipt/public response extension before
coding it. Keep specialized Gap, Next, Outcome and feedback executions on their current explicit
contracts; a shared service optimization must not bypass their reasoning or admission.

Then compare the existing lexical retrieval with question-focused embedding retrieval on reviewed
State questions, unseen paraphrases and near misses. Include proposed/approved, current/historical,
actor/team, intent/achievement, known unknowns, multiple owners, unsupported premises and actual
source-detail requests. Keep related Goals/inquiries as typed context; begin their free-text
coverage with existing readers rather than bulk embedding every family.

Evaluate automatic acceptance using direct-answer precision versus coverage, measured at each
threshold. Report false direct answers, legitimate fallbacks and missed reusable answers separately.
Keep threshold tuning and final holdouts disjoint. Zero observed unsafe cases is a finite-sample
result, not a guarantee. Repeat the protected native HTTP-to-source flow on one frozen candidate
after model work is explicitly resumed; no new inference is authorized by this research note.

Measure cold/warm latency, embedding calls/texts, query-vector reuse, generation calls/input tokens
and total inference/storage cost. An embedding cache hit must still reauthorize the record. Source
revocation, State revision/closure, inquiry changes and Goal/Gap version changes invalidate answer
reuse where relevant. Preserve the frozen snapshot and processing-coverage checks too: newly pending
source corrections cannot be ignored just because a cited entry version has not changed yet.
TTL controls storage age; it does not establish current truth. A compact cost
comparison is local work + embedding fraction × embedding cost + reranking fraction × reranking
cost + generation fraction × generation cost + amortized indexing cost. Do not claim a savings
percentage or that most questions bypass generation before measuring the actual workload.

## Replacement and preservation lifecycle

| Category | Proposed change after the core gate |
| --- | --- |
| Add | Small direct-answer selection/release policy and meaningful native success/fallback/revocation checks; derived question-focused retrieval view only if the comparison justifies it. |
| Modify | Existing ProductAsk/Question orchestration, State discovery and provider projection only where the measured path requires it. Audit shared Goal/Gap/Next/Outcome/feedback consumers before changing common contracts. |
| Supersede and retire | Mandatory generation for admitted stored-answer lookups; treating nearest-neighbor rank as answer confidence; redundant context expansion for exact reads where the native gate proves it unnecessary. |
| Deliberately preserve | Canonical State/Goal/inquiry/Evidence stores, distinctions between fact/intent/uncertainty, authority, support closure, snapshots, bounded correction, source navigation, existing specialized workflows, historical migrations/receipts and every paused ledger/runtime. |
| Schemas and infrastructure | None in this research delivery. Reuse PostgreSQL and existing derived caches initially. No new truth store, Redis service, ANN index, bulk projection, scheduler, model-generated FAQ bank or global intent ontology. |
| Compatibility and cleanup | No new compatibility route/flag in this delivery. A future implementation must remove the superseded mandatory-generation path for its admitted cases while keeping one authorized fallback; retain immutable historical readers and receipts. |
| Documentation and proof | This plan and current/journey/reusable-lesson records only. No runtime promotion, new allowance, company-data write, full database copy or background work. |

Existing generation remains necessary where the recorded company model cannot directly answer.
The proposed simplification makes learned knowledge reusable at read time, without making Ask a
second writer or treating semantic similarity as authority.


## Authorized implementation lifecycle, 2026-10-20

The user now authorizes implementation and fresh real answer/source/latency verification, with
all model authority. Earlier campaigns, failed receipts, frozen runtimes and ledgers remain
unchanged and paused. Fresh verification uses a separate versioned ledger.

Add a small product-only stored-answer cascade and focused tests using native State, snapshot,
Evidence and document readers. Modify product composition and necessary request/response/UI
contracts to expose matched questions, provenance, honest coverage and latency. Supersede the
product's unconditional generative dispatch. Preserve the shared Question coordinator and
saved receipt versions for active Goal Gap/Next/Outcome/feedback and historical reads; these
are not unused legacy. Keep actor interpretation outside retrieval prose and reuse the native
coordinator for bounded synthesis/investigation. Request recovery reuses its journal.

No canonical schema, company fact, migration history, access policy or old allowance changes.
Derived embeddings reuse existing storage with explicit preparation rather than interactive
bulk population. No Redis, second truth store, automatic fact/Goal writes or unattended work.
Preserve preexisting dirty work and snapshot touched bytes. Scope proof to changed native
boundaries and actual product flows. Small owned fixture databases retire after exact-OID,
no-client checks without force; no company database copy is needed.

Core gate: exact/selected current State question -> unchanged qualified statement -> complete
authorized support -> original source, with zero generation. Check ambiguity, near misses,
currentness and revocation before wider matching and optimization. Latency targets above
remain unqualified until measured on the frozen final build. Remove obsolete product dispatch
when its replacement passes; retain historical evidence and document any remaining gate.


The native direct-answer gate passed (including actual Alpen State and original Evidence,
zero inference). Request recovery now requires one additive operational migration: a bounded
product-request journal stores the frozen QuestionRequest and existing protected release receipt,
not company facts. Its lifecycle is retained request evidence; it replaces unrepeatable random-only
HTTP dispatch, with no dual fact store or background scheduler. Existing model attempts remain in
the native semantic journal. New durable rows are excluded from canonical-data preservation roots,
and the migration must pass on a small owned fixture before application to the live database.

## Implementation outcome, 2026-10-20

The user-authorized cascade, native cited release, prepared question/answer discovery, typed saved
reads and durable browser recovery are implemented. Final runtime-11 repeats all six source-reviewed
question kinds on one unchanged release. Core/data/ledger, cleanup and speed receipts are recorded in
[the implementation report](../reports/ask-fast-answer-reuse-20261020.md). Three exact missing historical
migration resources were restored so root startup uses the same manifest as the qualified release;
only092 adds a new operational table. No company fact, old ledger or human pause changed.

Warm exact lookup meets the300ms target and warm accepted matching meets1s in the observed samples.
First-pass/mixed direct, cold semantic,5s synthesis and saved-assessment targets do not all pass.
These remain open requirements, not an agreed deferral or a claim of production readiness. No new
scheduler, general semantic cache, reranker, model migration or canonical answer backfill was added.
