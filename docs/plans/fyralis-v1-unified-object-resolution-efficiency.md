# Efficient Object resolution inside the assimilation conversation

2026-09-13. Investigative analysis and proposed design; no runtime implementation, provider call,
branch adoption, merge or migration is performed by this document. This proposal refines the earlier
shared identity/assimilation/Search plan using the actual 48-record Rook receipts. Historical plans,
failed samples and databases remain unchanged.

## Recommendation

Use the model's existing reading of an assimilation batch to identify enduring participants and
interpret material references. Supply a small set of compact, source-backed identity records. Let
trusted database lookup find additional candidates and let existing Search supply source context
when needed. Apply grounded identity decisions through the existing trusted service, return only
new handles and relevant State, and continue the same conversation to the normal State commit.

The ordinary record should have no standalone identity model call, no registry-wide evidence packet,
and no requirement to explain every incidental noun. Hard ambiguity and genuinely new identities
still warrant additional context. Optimize total tokens through correct State publication, including
all tool continuations and repair; merely removing process launches is not the objective.

## Evidence and scope

Reviewed checkout: `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity`, branch
`codex/learning-token-efficiency`, HEAD `2e99c878`. The worktree contains inherited dirty work; the run's
saved hashes define its tested version. The default desktop cwd is a different checkout and is not
the tested identity path. No claim is transferred between those checkouts.

The recent run used separate per-record identity followed by native assimilation batches of eight.
The shared provider prototype and durable preparation/continuation primitives exist; its production
batch coordinator is still incomplete. The recommendation below is explicitly for the requested
shared-conversation target, not an assertion that the 48-record test already used it.

Receipts: `artifacts/rook-first20-auto/run-20260913T173648Z`. Reproducible offline measurements:
`artifacts/identity-efficiency-analysis/measure.py`, `request-measurements.json`, and
`reconsideration-measurements.json`. The script reads existing files and makes no model or DB call.

Measured identity cost:54 provider calls,1,557,813 input tokens including15,104 cached,112,767 output
tokens including60,622 reasoning tokens. No identity timeout occurred in the corrected campaign.
The raw saved prompts total4,037,176 characters. Their substantive sections break down as follows:

| Content | Characters | Approximate share |
| --- | ---: | ---: |
| Candidate identities plus evidence |2,931,902|72.7%|
| Additional source context |538,635|13.4%|
| Repeated identity instructions |524,556|13.0%|
| Trigger record plus metadata |38,195|0.95%|

The source text itself totals16,086 characters across those calls, including reconsiderations.
Median source text:196 characters. Median request:79,204. The85-character coffee joke S016 received
79,576 characters,52 Objects and72 candidate support packets drawn from22 distinct sources.
Character shares are not token attribution; provider usage also includes schemas/runtime overhead.

A mechanical reserialization keeping **every candidate**, but only its issued ID/name/kind/aliases,
shrinks candidate text from2,931,902 to205,278 characters:93.0% smaller. With everything else held
unchanged, this would remove67.6% of the request text. This is an offline payload upper-bound
experiment, not an executable replacement or a measured live token/quality improvement. The old
quote-support protocol cannot simply receive the shorter records without an explicit authority
adapter.

Saved outputs contain573 proposals:296 matches,30 creates,64 unresolved,180 not_entity and3 ambiguous.
There are69,282 characters of reasons and31,121 of mention quotes.180 no-Object decisions are31.4% of
all proposals. Output compression helps, but input accounts for about93% of identity token usage.

The earlier G0 shared-conversation screen is contrary evidence to a simplistic unification claim:
all three retained combined samples used more input tokens than their separate counterparts, and two
were slower. The current prototype appends the old identity prompt and context to reconciliation;
its fixture identity tool returns the complete reconciliation projection. Tool continuations then
carry accumulated context. A shared conversation needs compact material and deltas to be efficient.

## Root causes

### 1. Ranking without effective selection

IdentityContextReader reads visible Objects, performs per-Object access/support/alias work, sorts
candidates, and selects the first256. There were only26–56 candidates in this run, so ranking generally
reordered the whole registry. Each candidate receives source history; the top16 can receive three
excerpts. The dominant cost scales with company registry size rather than the record's ambiguity.

It also performs broad database work before truncation. Formatting a smaller prompt after enumerating
and hydrating every Object would improve tokens while retaining a database scalability problem.

### 2. Registry completeness is confused with novelty verification

`validate_identity_output` refuses CREATE when `candidate_coverage_complete` is false. This ties
creation to showing the model a complete candidate population. At more than256 eligible Objects,
ordinary creation can become unavailable even if the new project's name and introduction are clear.
Setting this flag to true for an arbitrary top-k list would be incorrect.

A model does not need every Object to assess an explicit introduction. The backend needs to check
relevant existing identities, native identifiers, aliases and potential collisions, then give the
model unresolved semantic alternatives. Neither a short list nor a full name list proves universal
nonexistence under unknown synonyms. The new contract must acknowledge that distinction.

### 3. Historical proof is resent to re-establish already registered facts

About92% of candidate text is nested evidence payload. Every routine identity decision can include
repeated source URLs, timestamps, attributes, authors, previous bindings and overlapping quotes.
Trusted identity records already retain source support. The model should receive validated identity
facts and fetch the underlying record when it must adjudicate meaning, conflict or identity change.
An identity record must not become independent authority for business claims.

### 4. The model performs an exhaustive annotation task alongside business understanding

Current instructions ask for per-occurrence decisions, contextual mentions, source quotations and
reasons. In practice it spends substantial work explaining why requirements, generic equipment,
outputs or grammatical references do not deserve Objects. Later assimilation reads the source again
and decides which of these references matter to the business meaning.

The useful output is grounded identity for enduring participants, meaningful relationships, future
retrieval and material uncertainty. It is not a complete parse of every noun phrase. This change
must retain discovery of a new durable entity even when no State change is ultimately published.
Restricting identity to final State owners would lose supporting actors and repeat the observed
coverage problem.

### 5. Invalidation and reconsideration operate at a broad granularity

The service stores all trigger/context source IDs in an identity run's support_ids, in addition to
proposal-specific support. A changed context source can invalidate the whole run. Parent replies
also schedule earlier source reconsideration, and `reconsider` invokes ordinary full-source resolve.
This conflates material consulted with proof establishing a binding.

Do not exaggerate the saving demonstrated by Rook: each of the three N005 revision targets DID have
one earlier proposal directly citing N004. Those three targets are not proven unnecessary. But three
specific supported decisions led to33 new proposals across full-source reconsiderations (their prior
outputs contained36 proposals). The useful optimization is to review affected bindings and necessary
local context, while preserving untouched decisions; it is not to suppress reconsideration.

A reference's establishing sources, sources used to distinguish alternatives, and merely displayed
context are different dependencies. Dropping all non-positive dependencies would be unsafe. Use the
existing receipt to record the actually relied-on interpretation support, without building a new
company-wide dependency graph.

### 6. Shared sessions still repay context at every continuation

One provider session is not one inference. If a model emits lookup, apply, prepare and another prepare,
subsequent inference can include earlier prompts and results again. Prefix caching helps charged cost
where available; it does not make redundant context semantically free or reduce reported total tokens.
Keep conversations bounded by an existing assimilation batch, not a growing two-month transcript.

## Proposed executable flow

```text
Existing fixed assimilation batch, frozen source/access/history cutoffs
  → native IDs + relevant compact Object records + relevant State
  → one model conversation reads the batch and interprets its meaning
       ↳ optional batched Object lookup
       ↳ optional existing Search for exact source context
       ↳ apply grounded identity decisions through trusted code
          ← accepted handles + binding changes + newly needed State only
       ↳ ordinary assimilation result
  → existing State admission, durable receipt and workflow acknowledgement
```

Preserve source-specific receipts inside the batch. One conversation may prepare a tool request for
several records, but their identity commits still follow source order and existing cutoff rules.
Later source material must not silently establish knowledge at an earlier checkpoint. A later
clarification is an explicitly later reconsideration, not a backdated identity. Batch-end evaluation
and per-record historical evaluation must be distinguished in the paired test.

### A. Deterministic native identity and compact initial context

Keep directory ingestion, source-native author/assignee/mention identifiers and source references in
trusted code. A stable user ID can identify its employee directly. A Notion URL identifies a page;
it does not automatically identify every project discussed by that page. A plain-text name is a
candidate, even when only one matching name is registered; this does not prove sameness in a
statement introducing a second person with the same name.

Initial context contains:
- The raw batch sources once, with stable Evidence handles and necessary source structure.
- Source-native bindings and already accepted same-source continuity facts.
- Relevant compact Objects found through indexed source-reference/name/alias lookup and bounded
  parent/source links. Do not query/hydrate the entire registry first.
- Relevant existing State for likely participating Objects, marked as orientation rather than
  identity proof or Evidence. Do not dump all State for those Objects.

Illustrative identity record:

```json
{"id":"O7","kind":"person","name":"Priya Nair","aliases":["@priya"],"native_ref":"slack:U05"}
```

Native reference data is included only when authorized and useful. A disambiguator can use an existing
source-backed identity description or role excerpt; do not create a new LLM-generated profile layer
or regenerate people summaries at ingestion. For a disputed match, retrieve the actual supported
introduction/current identity correction. Recent State can guide that retrieval, never prove identity.

No second LLM is needed to extract lookup queries: structured IDs and inexpensive lexical/native
prefetch cover common cases; the shared model requests unknown names/phrases while already reading
the record. Existing indexes cover native references and normalized names/aliases. Any extra text
index should follow a measured missing-recall case; no full-registry scan hidden behind a small
returned result count.

### B. One bounded, batched Object lookup capability

Add `lookup_objects` as a thin read capability over the existing registry, not a new resolver or
separate vector database. It accepts several names/phrases and optional issued context references.
It returns compact candidates plus truthful collision/truncation information. Tenant, access,
snapshot and source-support flow remain server-owned. The same Object keeps the same conversation
handle. Repeat lookup returns an unchanged reference or a delta, not another full packet.

Use exact/native/alias lookup first; lexical similarity proposes alternatives. Existing semantic
retrieval can be evaluated later for nicknames or renamed/indirect references. Embeddings are not
necessary to achieve the measured payload reduction and must never be treated as identity proof.

Return a modest relevant working set and allow a targeted expansion. A numerical cap is a transport
budget, not proof of recall. Same-name collisions must be disclosed; the model must not create or
force-match merely because the desired candidate failed to fit the current page. At high ambiguity,
request a more specific lookup or preserve uncertainty.

Do not add separate mandatory detect, classify, search, rerank, verify and explain model stages.
Existing `search_memory` remains the tool for business Evidence and deeper source context. If its
existing tool contract can cleanly route an Object lookup, reuse that surface rather than expose two
duplicate Object-search implementations; the underlying registry read must still be bounded.

### C. Resolve meaningful references while doing assimilation

The shared model identifies:
- Explicit enduring entities, including newly introduced employees, customers, projects and maintained
  artifacts, even when their mention yields no immediate State write.
- Actors, owners, participants and related Objects needed to preserve business facts and retrieval.
- Pronouns/indirect references whose identity materially changes that meaning.
- Ambiguity that should remain represented or trigger a useful clarification.

Do not demand negative proposals for every incidental noun or repeated explanations of every clear
name. Clear repeated references can share a decision/reason while retaining exact anchors for the
occurrences actually bound. Never blanket-bind all identical spellings: two transcript occurrences
of “Alex” may refer to different people. A single clear source-to-Object posting is useful for retrieval;
the exact mention history remains available when references differ.

First optimize context and shared batching. Grouped output is a secondary wire-format change requiring
consumer tests; do not make the first successful core depend on a comprehensive mention-schema redesign.
Existing per-mention persistence can remain behind a compact model-facing adapter. Keep brief rationales
for creation, disambiguation, collective/attributed decisions and unresolved material references.

Not-entity omission must not resurrect an old erroneous binding. When correcting a prior decision,
explicitly retract/supersede it through the existing operation; silent omission only means no new
binding for an incidental occurrence. Original source Evidence is never discarded.

### D. Novelty and identity acceptance through the existing trusted service

Retain a visible `apply_identity_decisions` tool. It performs validation/commit, not another LLM call.
A normal batch should submit its coherent identity decisions together where practical, rather than
one tool round per name. New Object IDs must be returned by trusted code before State can use them.
A batched tool envelope identifies each source explicitly and invokes the existing per-source atomic
prepare/apply core in source order. Batch-local proposal references must be scoped and translated by
trusted code; they are never accepted as canonical IDs. Prepare later envelopes against earlier accepted
checkpoints, not a stale registry snapshot prepared for all sources before the first create. If a later
envelope fails, return the accepted prefix and the exact remaining failure; repair only unfinished
sources. This preserves existing atomicity without requiring a new whole-batch identity transaction.

For proposed creation, the backend performs a relevant registry duplicate/collision check before
commit. Reuse lookup results already issued in the same scoped request when still valid. A surfaced
possible existing referent is returned to the model for match, supported distinction, or uncertainty.
An exact same-name collision is not an automatic merge: distinct people/projects can share a name.
Native unique identifiers and established source identities remain enforced transactionally.

**Replace the all-registry candidate_coverage_complete prerequisite for this path.** Record the actual
query, searched scope/cutoff, returned candidates and truncation/collision result. The server must not
certify global novelty. It verifies supported introduction and relevant duplicate checking; the model
judges semantic sameness. Unresolved synonyms are a residual quality risk measured by hidden-candidate
and renamed-project cases, not solved by inventing a completeness flag. Never set the legacy flag true
for top-k candidates or silently weaken the old validator.

The compact identity record uses already validated registry facts. When the model relies on an issued
fact such as an exact supported alias or native ID, code attaches its stored provenance without making
the model retype the directory line. A new semantic association requires source anchoring; the model's
reason or current-State hint is not enough. This requires a small explicit adapter/contract change,
not dropping support validation. Reuse Object/binding writers and exact source support access checks.

Tool response contains only accepted mappings, changed bindings, new candidate handles, relevant State
not already delivered, context revision and any actionable error. Existing source content/instructions
are not repeated. No new `prepare_identity` model round is required after acceptance. No-change or
entirely pre-resolved inputs can get a trusted no-op receipt without a ritual empty identity tool call;
any genuinely new or uncertain binding still crosses the explicit acceptance boundary.

If the tool finds a repairable reference problem, return its exact location, cause, valid alternatives
where available and retryability. Preserve successful checkpoints. Do not launch a separate correction
model or regenerate accepted decisions just to explain a formatting error.

### E. Continue straight into ordinary State assimilation

The same conversation now has the source meaning, accepted participants and relevant State. It emits
the existing declarative reconciliation result. Trusted code parses against the updated issued handles
and applies the existing State writer; do not introduce a second fact writer.

Do not concatenate two entire independent prompts. Express a single business task with a short identity
protocol section and consistent authority/uncertainty rules. Maintain the latest accepted semantic policy;
when changing wording, record the new wrapper provenance and test its required facts explicitly.

Some records still need two or more model turns (identity acceptance then final State), and difficult
cases may need Search. “No standalone identity call” does not mean free identity computation. The saved
context and query results should be reused within the batch; start a fresh bounded context for the next
batch. Stable instruction/tool prefixes and deterministic handle ordering can improve caching, but
payload reduction is the primary optimization.

There is a further theoretical optimization: put existing-Object reference bindings into the final
State submission, reserving the identity tool for creation. That could remove one continuation on
ordinary plain-name records. It requires changing the current State authority/commit boundary and
measuring repair/recovery behavior. It is not needed for the first large saving and is not claimed
impossible or permanently rejected; test it only if the remaining checkpoint turn is a measured
bottleneck after the simpler shared core works.

Avoid a giant final response that mixes uncommitted local Object IDs with State writes in a new atomic
planner. The existing explicit checkpoint is simpler to validate and recover, especially for creation.
Fusing that checkpoint into final publication is not necessary to remove the current dominant waste.

### F. Target reconsideration without losing corrections

Keep existing revision invalidation and native parent-clarification triggers. Distinguish a saved run's
context from the actual dependencies of its accepted decisions. Reconsider the affected binding group,
relevant antecedent/speaker context and changed source; preserve unaffected decisions. The model must
still have enough context to detect that an earlier antecedent interpretation was wrong.

When the current shared batch already contains the correction, resolve affected references in that
conversation through existing reconsideration receipts. Coalesce several changes touching the same
record at the appropriate cutoff. Do not recursively restart independent full-source identity analyses.

Do not skip review just because a quoted substring stayed byte-identical: a changed sentence elsewhere
can negate it. Conversely, changing an experiment's numeric outcome should not require a fresh
justification of every employee's identity. The same model already reading that revision can identify
which identity decisions need change, with source-backed targeted results. No unconditional “all
old references remain valid” heuristic.

## Grounding and recovery that must survive optimization

- Correct native/person distinctions, supported new-Object eligibility, alias collision handling,
  collective references and author attribution remain. Company fallback is ownership, not identity.
- Raw Evidence, exact anchors, access/support-flow checks and temporal cutoffs remain authoritative.
- Candidate visibility alone never authorizes State writes. Only accepted context does.
- Bind related participants as well as State owners; test Evidence retrieval by employee/project.
- Identity effects commit atomically through the existing service with source-specific receipts.
- The unified coordinator holds routing through State completion; a separate worker cannot process the
  same source halfway through the conversation. No lock is held during model inference.
- A timeout after identity resumes from accepted identity; no duplicate create or repeat identity model
  step. A timeout after State commit recovers acknowledgement from its existing receipt.
- A global registry-version fence currently makes unrelated concurrent changes a conflict. Keep it
  during the smallest core, then prove bounded refresh/revalidation against touched identities and
  duplicate checks before claiming parallel scale. Do not silently ignore the fence or introduce a
  new distributed registry just to avoid a retry. Measure this under interleaved writes.
- Semantic coverage remains a gate: reducing identity output must not further lose staffing, SDK
  exclusion, customer dependencies or material uncertainty.

## Efficiency expectation and falsifiable gates

No globally optimal token budget can be proven from this corpus. Hard ambiguity has irreducible context
needs; a highly ambiguous directory will cost more than a stable native-ID record. The proper aim is
cost proportional to incoming meaning and actual ambiguity, rather than total registry size.

The directly measured opportunity is67.6% of standalone identity **request characters** from candidate
proof serialization alone. This does not establish an equal token, cost or end-to-end reduction.
Shared batching can amortize the54 identity instruction/context envelopes across six existing batches,
but additional tool continuations and larger joint contexts can offset that gain. Benchmark them.

Proposed qualification targets, not product limits or observed results:
- Routine known-entity records: no standalone identify invocation and no extra Object lookup when the
  needed native/compact records were already supplied.
- No automatic registry-wide evidence hydration or per-noun tool loop.
- At least80% lower identity-specific delivered context and at least30% lower total end-to-end reported
  tokens on matched bounded cases, without a material semantic regression. Also report uncached input,
  output/reasoning accounting, actual latency and failures separately. Do not pass on caching alone.
- Test with hundreds/thousands of irrelevant Objects: returned model context remains bounded and DB
  lookup is indexed/bounded. Use query plans/counters, not a mocked small result after a full scan.
- Zero new false merges, unsupported creations, wrong-owner State writes, temporal/access violations,
  duplicate effects or missed required known-case qualifiers in the frozen gate. Do not invent a
  universal accuracy percentage from a handful of examples.

## Smallest implementation sequence

1. **Freeze the gate and material contract.** Use the saved Rook baseline; preserve original receipts.
   Define compact source-backed records, shared handles/material dictionary and truthful lookup/novelty
   semantics. No new Object profile generator, model or ontology. Audit existing consumers of candidate
   completeness, support and occurrence bindings before changing the wire contract.
2. **Prove the shared core without live calls.** Extend the existing G0/G1 foundations with compact
   context, batched lookup, trusted identity application and additive State refresh. Include actual
   Object/State services. Prove native/no-op, omitted candidate, new Object, same-name ambiguity, private
   support, late clarification and replay. Keep grouped occurrence compression optional until this passes.
3. **Prove actual batch ownership/recovery.** Connect the missing coordinator to existing jobs/batches,
   source-specific checkpoints and Search receipts. Test before/after identity/State commit failures,
   registry interleaving and per-source temporal rules. No duplicate ordinary identify/assimilation route.
4. **Run a tiny paired live screen.** Three bounded batches, each arm receiving identical source bytes,
   starting DB, cutoffs, model, reasoning and budgets: (a) established actors plus incidental chatter;
   (b) omitted/same-name candidate plus explicit new project; (c) revision/clarification affecting an
   earlier binding and a required State qualification. Expected identities and source queries stay in
   the evaluator. Record all internal inference turns, not just CLI session count.
5. **Expand only after review.** Add transferred names/domain and irrelevant-registry scale controls,
   then the same48-record source prefix. Full company and autonomous Learning changes are unnecessary
   to prove this optimization. Broaden only if the core saves tokens and preserves useful meaning.

The screen is a proposed next gate; no live call was launched for this analysis. Tests must compare
both per-record identity and final State/QA coverage. A lower match count due to correct omission of
incidental noun annotations is different from losing a project/employee association. Version a new
semantic rubric and keep the old strict occurrence results rather than rewriting historical grades.

## Replacement and cleanup inventory for the proposed implementation

| Surface | Add/modify | Supersede/retain/cleanup |
| --- | --- | --- |
| Context/registry | Compact records, batched indexed lookup, shared material IDs, source-backed identity-fact adapter | Supersede whole-registry evidence hydration; retain accessible proof storage and existing registry |
| Identity contract | Scoped duplicate-check receipt and meaningful decisions; optional grouped wire output later | Supersede global completeness gate only in versioned new path; retain historical parser/receipts |
| Provider/MCP | Short shared protocol, batched identity apply, delta replies | Remove full IDENTITY_PROMPT concatenation and full projection echoes in selected unified path |
| Workflow/app | Finish shared batch coordinator, source receipts and explicit checkpoints | Remove standalone identify launch and early route release in adopted path; retain directory/correction APIs |
| State/assimilation | Reuse existing writer and continuation with accepted updated targets | No second writer or changed business truth/ownership semantics |
| Reconsideration | Separate actual interpretation dependencies from displayed context; targeted review | Retire full-source replay for narrow supported updates after correction gates; preserve old decision history |
| Storage | Prefer existing registry, identity-run JSON, receipts and indexes; prove any new linkage/index need first | No new entity store, speculative profile schema, vector DB or raw-Evidence duplication; old migrations preserved |
| Tests/evaluation | Scope/recall/coverage/cost/DB-bound/recovery controls and versioned reports | Preserve original48-record and G0 failures; do not compare only successful cheap samples |
| Documentation/config | New protocol provenance, explicit application selector only if required for the paired gate | This proposal is not adoption. No current setting changes; retire experiment selector at adoption/rejection |

Owner of the proposed experimental path: application/provider/identity integration. Removal gate:
provider-free recovery plus paired semantic/cost gates and explicit adopt/reject decision. After adoption,
remove the redundant standalone model launch from native ingestion and the old full-packet native builder;
keep only deliberately supported standalone correction/non-native and historical-replay consumers.
Do not let both ingestion architectures run for the same source. No indefinite temporary flag.

This analysis added only this proposal and offline measurement artifacts. It changed no runtime, tests,
schema, configuration, decisions or TODO status, so implementation lifecycle records were not falsely
advanced. There is no accepted design decision or newly agreed deferral to record yet.

## Concrete examples

**Known work:** “Priya will review Anchor's reset sequence.” Source-native author/mentions and relevant
compact Priya/Anchor identities are supplied. The shared model interprets the review responsibility and
binds the meaningful references. One batched trusted identity application returns any newly needed
Anchor State; the model finishes the normal update. No separate identity model or company-wide proofs.

**New project:** “We are starting Lantern, our new replay-verification project, led by Priya.” Relevant
lookup finds no established matching identity, with scope/collision status recorded truthfully. The model
proposes a persistent project with exact introduction support. Trusted code checks native/name collisions,
creates Lantern, and returns its canonical handle. The same conversation writes grounded ownership and
purpose. If a possible existing Lantern appears, the model distinguishes or matches it before creation.

**Ambiguity:** “She is taking over that recovery work.” Read the actual author/speaker and parent context.
If a relevant earlier message identifies Priya and Anchor, bind them with support. Otherwise retain the
meaning with explicit unidentified referents under a suitable existing owner/company and a material
clarification. Do not search the entire company endlessly or label the company as “she.”

**Incidental chatter:** the coffee joke is already read with the assimilation batch. It requires no new
Object, no full registry and no180-style negative annotation exercise. Its Evidence remains stored.

**Correction:** the revised exp12 note changes result interpretation. It is read once in the shared
batch; the few earlier references depending on that note are reviewed with their local context and
explicit correction support. Unrelated employee identities are not regenerated. Qualifier preservation
in the resulting State is checked alongside token savings.


## 2026-09-13 implementation checkpoint — compact source core, not full coordinator

Implemented on codex/compact-shared-identity: bounded candidate preparation, truthful scoped lookup,
source-backed compact cards, real prepared source tools, no-op acceptance and delta shared replies.
An observed first-name recall failure justified migration objects/013's two name-token indexes;
this supersedes the initial expectation of no migration. Index use is proved with 10,000 distractors.
The required-field compression failure and initial failed live pairs remain in immutable artifacts.
S016 shows a large bounded improvement; creation/ambiguity do not yet qualify total-cost targets.
The eight-session cap is exhausted for this checkpoint. No full replay or automatic adoption occurred.

Remaining gates: actual batched source membership and route ownership; source-ordered checkpoints,
batch-local references, preidentity Search replay, postidentity State continuation, targeted revision
reconsideration and a matched multi-record semantic/cost comparison. The source tools are the core
for that work, not a claim that those workflow paths are already wired. Retain standalone/correction
compatibility until those gates pass. Full evidence: artifacts/identity-efficiency-implementation/report.md.


## 2026-09-13 — Fresh-source integration result

The explicit shared batch coordinator is now implemented and has real PostgreSQL recovery tests.
Normal identity/Search/reconciliation runs in one provider session, then uses the existing State
admission path. Source revisions/directory integration and new semantic-attempt generation remain
outside this bounded gate. A two-record paired live batch preserved the same three business facts;
shared105656 input(67200cached)/2021output/51.2s versus separate37620/1652/52.1s. Shared also searched
and opened an acceptance investigation. This is functional integration evidence, not an efficiency
win or default adoption. Full provenance, metadata correction and lifecycle:
artifacts/shared-identity-batch/report.md.

## 2026-09-13 — Shared identity wire-guidance repair lifecycle

Modify the shared identity guidance and its provider-free regression tests: use the schema's
lowercase action literals, singular mention, and a schema-checked proposal example. Supersede the
misleading uppercase action instructions. Preserve strict identity validation, both shared provider
paths, standalone compatibility, all saved receipts and current runtime defaults. No contract,
schema, migration, storage, configuration or public snapshot change; no runtime path retired.
Examine joint creation/initial-State submission without implementing a new publication protocol.
This checkpoint makes no live latency or token-saving claim.

## 2026-09-13 — Joint initial-State submission lifecycle

Add a batch-provider terminal identity_batch envelope and private wire resolution helper. Modify the
batch prompt/schema and tests. Resolve source-qualified local references only for accepted creations
with empty State; then use the existing final parser/compiler and durable resolved-output receipt.
Preserve tool-based identity continuation for existing Objects and investigation, standalone provider
paths, strict identity/admission validation, workflow recovery, schemas, migrations and configuration.
No default selector change, new feature flag or public contract export. Supersede the batch-only
instruction that every creation requires a tool round trip; no runtime path is removed because the
tool path is still necessary for existing State. Test protocol, rejection and database recovery with
no paid calls. Historical receipts remain immutable.


Joint initial-State checkpoint: implemented and 54 provider-free tests pass. No paid comparison or
adoption; final-schema overhead is measured in characters only. No public/persistence contract
change or runtime path removal. See artifacts/shared-identity-batch/joint-submission-report.md.


2026-09-13 bounded live follow-up: both arms complete with source meaning intact, but joint-enabled
finalizes through tools after Search and an Investigation. No efficiency win or live exercise of the
terminal shortcut; no mixed follow-up performed. Report: artifacts/shared-identity-batch/joint-live-20260913T235113Z/report.md.

## 2026-09-13 — Joint Investigation focus lifecycle

Modify the joint batch owner-resolution helper, final schema and prompt to permit accepted creation
references in new Investigation focus_objects. Supersede the instruction excluding Investigation
references; preserve strict Evidence citations and normal final parser/compiler/admission. Add
joint publication/rejection/recovery tests and one bounded two-session live comparator. Preserve
historical receipts, default selectors, public contracts, migrations, storage, configuration and
existing-Object continuation. No new runtime path or compatibility flag; no path removed. Existing
Investigation focus handles remain valid and are checked by ordinary issued-catalog validation.


Joint Investigation focus checkpoint: implemented with 61 provider-free tests. Two bounded live
sessions completed; the model finally used joint identity/State, but opened no Investigation in that
arm. The focus extension's live path remains unexercised. Lower measured usage is confounded by
baseline Search/investigation differences. No default adoption or further run. Report: artifacts/shared-identity-batch/joint-investigation-live-20260914T012120Z/report.md.


2026-09-13 bounded Kestrel canary: joint initial State plus new Investigation local-focus publication
is now live-exercised, with correct canonical binding and call-free replay. One source-grounded
uncertainty case only; no newly discovered Search Evidence, no mixed batch/default adoption, and a
purpose/milestone decomposition caveat remains. Report: artifacts/shared-identity-batch/joint-focus-canary-20260914T012730Z/report.md.

## 2026-09-13 — Rook directory repair boundary

Mixed gate passed, including within-session quote repair. Rook directory hit 25 Object updates
against the canary's 16-action budget, then compact repair lost its excluded protocol_version and
fell back from v56 to v38. A byte-identical saved-response replay reproduced that defect without a
provider call. Modify only repair projection to preserve protocol identity; add an inline-protocol
variant of the existing atomic repair integration test. Supersede no contracts or schemas; preserve
validators, snapshots, historical failure receipts and defaults. Pilot configuration will allow 32
Object actions (25 source employees), rather than changing the global default. No migration/public
API change or compatibility flag; refreeze after tests before proceeding. The first pilot remains
failed evidence and is not rewritten. Harness serialization also needs dataclass-aware receipts.


Rook48 result: incomplete1/48 assimilated. The first fresh shared batch stopped at global record8
with source-scoped novelty failure after its terminal joint response; six accepted source identity
checkpoints remain but no batch State was admitted. No further paid recovery or full demo.
Report: artifacts/shared-identity-batch/rook48-20260914T015000Z/report.md.


## 2026-09-13 — Batch lookup reuse and terminal repair lifecycle

Modify shared batch lookup consumption and the batch provider terminal submission path. Reuse only
previously requested proposed-name lookups, re-executed under the receiving source's authorized
current registry cutoff. A shared check finding candidates requires source-specific model review;
it does not establish identity or absence. Add one bounded terminal rejection repair stage retaining
the MCP/Search scope, exact rejected payload, accepted prefix and current issued context. This is
an exceptional extra provider invocation, not transport session resumption. Supersede immediate
terminal identity rejection only; exhaustion still fails without dependent State publication.
Add PostgreSQL and deterministic provider tests; update journey/decisions/learnings and a new proof
report. Preserve canonical IDs/aliases, source grounding, public contracts, storage, migrations,
configuration, ordinary ingestion and immutable receipts. No new compatibility path/flag or runtime
path deletion. No live run or default adoption in this implementation.


Batch-repair checkpoint implemented; exact proof is in
artifacts/shared-identity-batch/batch-repair-report.md. No old path deleted: ordinary identity and
existing-State continuation still serve their named requirements. Historical Rook checkpoint and
broader G1/G2/adoption gates remain unchanged; no new deferral or TODO closure in this turn.


2026-09-13 bounded live retry: cloned parent database, completed records2–9 and replayed call-free.
Failed the cross-record Tidal link and semantic coverage gate, so expansion to48 was not started.
New repair/reuse mechanisms not exercised; model chose source-specific lookup/tool continuation.
Report: artifacts/shared-identity-batch/rook48-20260914T021631Z/report.md. No runtime/default change.


## 2026-09-13 — Whole-batch interpretation repair lifecycle

Modify shared-batch support admission to include already issued batch triggers as well as actual
Search members; extend only explicitly cited sources and preserve exact quotes, authorization and
cutoff checks. Modify the experimental batch guidance: reason across available records before
source-ordered commits, separate accepted identity from completed State, and distinguish operational
responsibility/independent governing questions from reporter rosters. Add PostgreSQL positive and
negative support tests and a bounded records2–9 live retry on a clone of the original failed batch.
Supersede Search-only sibling support and ambiguous batch guidance; preserve latest-main base
prompt, public contracts, storage, migrations, config/defaults, immutable receipts and ordinary
identity/State paths. No new flags, schema, auto-merger, coverage validator or extra model stage.
No runtime paths deleted. These are evidenced interface corrections; causal benefit for model
synthesis/identity remains a live hypothesis until tested.


Whole-batch repair checkpoint:59 provider-free tests pass; bounded live recovery reaches9 records
with the Tidal link and targeted missing State facts retained. Two240s timeouts before completion;
question fusion and some coverage gaps remain. No expansion/default adoption/new deferral.
Report: artifacts/shared-identity-batch/rook48-20260914T061159Z/report.md.


2026-09-13 continuation toward48 reached identity acceptance for records10–17, then failed State
parsing on a copied belief ID missing its final character.9/48 remain assimilated. One timeout and
one returned-but-rejected response; no runtime repair or further expansion in this continuation.
Report: artifacts/shared-identity-batch/rook48-20260914T063306Z/report.md.

## 2026-09-13 — Terminal belief reference repair lifecycle

Add private provider helper for invalid existing-belief references in shared batch output. One
bounded, tool-free correction chooses only issued IDs for the stated owner, with compact current
question/answer context. Patch only invalid belief fields; preserve the entire rest of the proposal
and reparse through ordinary ownership/duplicate/semantic validation. Modify shared batch final
parsing to invoke it only after an actual invalid-reference failure. Correct dynamic removal schema
which incorrectly requires h_ for real olste_ belief IDs. Preserve other reference types, exact
membership validation, canonical IDs/storage, schemas/migrations/public contracts/defaults and prior
receipts. No fuzzy ID repair, new flag, general model rewrite or additional normal-path call.
Add provider-free saved-receipt and controlled pipeline tests; preserve historical artifacts.
No runtime paths retired; immediate unrepaired failure is superseded only for eligible belief-ID
copy errors. No paid retry in this implementation until the bounded repair is proven.


Belief-reference repair implemented with saved-response and PostgreSQL provider-free proof. No paid
recovery or adoption. Exact results/lifecycle: artifacts/shared-identity-batch/belief-reference-repair-report.md.
Canonical storage and ordinary admission preserved; no runtime path deleted or new TODO deferral.


2026-09-14 bounded live retry reaches17assimilated records in one89.12s call; no timeout or reference
repair. Staffing coverage is materially incomplete, so the semantic gate prevents expansion to48.
No runtime change. Report: artifacts/shared-identity-batch/rook48-20260914T155407Z/report.md.

## 2026-09-14 — Source-first new-question review repair lifecycle

Add a private shared-provider source review: every trigger explicitly considers new independently
changing questions; admitted candidates become ordinary new-State proposals directly, while
Evidence-only candidates and sources with no new questions retain a short explanation in the model
receipt. No duplicated candidate/State text and no extra normal-path model invocation. Modify the
shared terminal schema, guidance and normalization before identity-local reference resolution and
ordinary parsing. Supersede shared-batch new-belief creation inside response.objects; existing-belief
decisions remain there. Remove the old prompt-only coverage paragraph in this path. Preserve the
latest-main base prompt, ordinary/nonshared producers, canonical contracts, schemas/migrations,
storage, reference correction and historical receipts. Add provider-free source-review and joint
coordinator tests, including real N003 text and negative/no-new-meaning controls. No compatibility
flag or dual write path; saved canonical final outputs remain replayable unchanged. No paid live
run is part of this repair. Semantic candidate recall still needs a bounded live qualification;
owner remains shared-provider integration under the existing Rook adoption gate.


Implemented with90 provider-free checks and a final49-test rerun after prompt wiring; ruff, mypy
and public-contract snapshot pass. Fresh/joint/terminal-repair examples and normalization use the
same contract; no duplicate new-belief wire route remains in shared output. Latest-main semantic
base and inherited native Search adaptation preserved. No paid run or demo resume. Frozen N003
nine-question proof covers proposal preservation, not model nomination quality. Details:
artifacts/shared-identity-batch/question-review-repair-20260914/report.md.


2026-09-14 bounded live source-review result:17records complete,13 additions/3 revisions and24 active
entries, with call-free replay. Two calls/180.252s;150019 input (75648cached),7689 output. The second
call repaired inherited unbound Evan attribution, not a timeout/reference error. Staffing and planned
leave recovered, but broad questions still fuse independent roles and Cedar time is overstated.
The semantic gate remains open; records18–48 unstarted. No runtime change or wider adoption.
Report: artifacts/shared-identity-batch/rook48-20260914T164357Z/report.md.

2026-09-14 continuation toward33 blocked at17: match-only terminal identity plus existing-State
rows hit the creation-only resolve_initial_state restriction before semantic admission. One call,
150.816s,34035 input,8132 output. The planned staffing-update and unsupported-specificity recurrence
review remains unexercised. Runtime unchanged; preserve failed clone and accepted identity receipts.
Details: artifacts/shared-identity-batch/rook48-20260914T170436Z/report.md.

2026-09-14 authorized handoff repair lifecycle: modify the existing private local-reference binder
so issued Object handles pass unchanged to ordinary State validation; retain creation-only checks
for actual source/local references. Add match-only terminal and mixed-reference regression coverage.
Retire the blanket creation-only restriction for issued owners. Preserve ordinary admission,
identity authority, runtime prompts, schemas, migrations, configuration, stored outcomes and receipts;
none needs replacement. No new abstraction, compatibility path or feature flag. Update proof artifacts
and learning records. After provider-free checks, fork the failed checkpoint and resume only to33.

Handoff repair completed with73 provider-free tests and ruff/mypy. No new compatibility path or
obsolete runtime consumer remains. Continuation reached25 then hit the separate non-direct-owner
State restriction. No fresh live terminal-envelope binding proof; accepted identity was reused.
Stop33 semantic gate remains incomplete. See rook48-20260914T171737Z/report.md.

2026-09-14 cross-object write policy lifecycle (authorized): allow ordinary evidence-grounded ADD,
REVISE and CLOSE for selected affected owners, not only directly bound trigger owners. Preserve
actual affected_existing scope in compact projection; remove its ADD/trigger-only restrictions.
Load full visible State for related selected owners before writes; expose Search-reached objects
as selectable owners. Preserve privacy support-only scope, unknown-handle rejection, identity and
citation validation, stale-basis checks, stored receipts and migrations. Retain referenced_close_only
only for historical frozen requests; it has no current producer after projection repair. Owner is
semantic runtime; remove historical compatibility only when saved-run replay is explicitly retired.
Modify runtime/admission/compact prompts and tests/public snapshot as needed; no new flag, schema
migration, persistence machinery or paid run. Supersede batch-membership-as-write-authority.

Implemented cross-object writes through selected related/Search owners. Full related State loading
and presentation preserve existing questions; no mandatory KEEP expansion. Core scope, compact
projection/parser and prompts aligned. Runtime72 tests passed; lint/types/contracts passed. Final
provider suite in cross-object-write-repair-20260914/tests.txt. No paid run; checkpoint25 remains.
Historical close-only compatibility retained only for frozen replay with cleanup gate in TODO.

2026-09-14 live cross-object gate: completed33, three new questions/three revisions, no repair or
timeout, call-free replay. One191.276s call;251407 input (205312cached),7890 output. Policy-prompt
amendment beyond main explicitly recorded. Semantic retention concern remains for Harbor sample/shape;
not full semantic/adoption qualification. Report: rook48-20260914T185812Z/report.md.

2026-09-14 unchanged-runtime continuation reached41, then previously issued Cedar entry became
unavailable to final parser after tools. Stop48 gate incomplete; preserve call-03 initial request
and output for consistency investigation. One timeout retry succeeded, no extra repair. Report:
rook48-20260914T190741Z/report.md. No full first20% semantic or efficiency qualification.

2026-09-14 issued-entry repair lifecycle: factor trusted Search-owner selection into a private helper
used by both target selection and entry presentation. Keep all visible entries of Search-reached
owners in the issued catalogue, just as related owners were already kept. Supersede scope-dependent
loss of visibility when related becomes direct through Search. Add regression for exact role transition;
preserve access filtering, write policy, current-State identity, schema/migrations/configuration and
historical receipts. No new persistent cache, compatibility path, blanket registry exposure or retries.
After provider-free checks, fork41 and resume only through48 with exact reviewed runtime provenance.

2026-09-14 same consistency repair, second boundary: Search must deliver newly issued State, not
merely expose it to final parser. Add optional post-Search context callback to private MCP transport,
wire existing delta tracker across shared-batch/single-source/native-belief callers, and preserve
Learning/plain Search behavior. No new persisted contract/schema or retry. This supersedes silent
post-Search catalogue growth. Test transport delivery/order and all reconciliation consumers;
preserve first live failure at44 before bounded retry to48.

2026-09-14 consistency closeout:75 selection/coordinator checks,13 MCP checks,72 reconciliation
checks passed (overlapping suites), lint/mypy/contracts pass. First48 completed after repaired delta
delivery. Final retry used inherited Search, so fresh delta delivery remains provider-free proof.
No persistent catalogue/cache or new retry path. Full semantic/cost caveats at193549Z/report.md.


2026-09-14 optional-review and uniform-State repair: retire total visible-belief decisions from
shared/native reconciliation. Project and enforce the ordinary source-linked required-review set;
preserve explicit required unaffected decisions as typed KEEP. Omitted optional siblings remain
unchanged. Reuse the initial model-facing renderer in all identity/Search deltas; retire raw internal
model dumps from these delivery paths. Update adapter/public snapshot and regressions; preserve
ordinary revision/repair routing, identity/citation/owner checks, database schema/config and historical
receipts. Lifecycle inventory: artifacts/shared-identity-batch/optional-review-uniform-state-20260914/lifecycle.md.
141 distinct targeted checks pass across provider/compiler/MCP/repair and PostgreSQL shared workflow
(includes one added compiler check run separately from the140-test suite); lint/types/contracts pass.
Live continuation is a clone of record17, stopping at48, capped at12 provider invocations with timeout
retry. Current report belongs to rook48-optional-review-20260915T000527Z. No broader demo, Learning or
QA run is authorized by this gate. No temporary compatibility path or deferred cleanup is introduced.


2026-09-14 optional-review closeout: Rook48 completed from cloned17 in10 provider calls,1 timeout
retry and2 successful semantic repairs; all shared replays call-free and68 prior versions intact.
Final141 tests, lint/types/contracts pass. Post-live cleanup removes residual total-owner wording
and permits late IDs in standalone native Search schemas; that cleanup has provider-free proof only.
No deferred compatibility path or database change. Current semantic limitations include Sara's missed
harness Done update across Objects and inherited Cedar scope. Reports:
optional-review-uniform-state-20260914/report.md and rook48-optional-review-20260915T000527Z/report.md
under artifacts/shared-identity-batch/.


## 2026-09-14 — Reconcile existing questions before new questions

Authorized after the Sara/LNS-22 investigation. Reverse shared source-review priority: reconcile
question-level consequences across relevant owners first, then nominate genuinely new questions.
Source reviews and existing decisions keep their established JSON meanings; private property order
now places response before source_reviews. No blanket KEEP requirement or automatic cross-owner copy.

Lifecycle inventory: artifacts/shared-identity-batch/reconcile-existing-first-20260915/lifecycle.md.
Modify the common renderer and delta tracker to order State first. Reconciliation MCP Search removes
repeated Evidence bodies/references and Object cards already delivered through initial context plus
deltas; retain native author/document/source metadata, coverage, omissions, propositions, identity
Evidence mappings and the complete original server audit. Known author handles are explicitly
rendered. Native/plain Search uses one structured payload; plain Search retains full material because
it has no reconciliation refresh. Shared batch already suppressed SDK text duplication: the earlier
SDK-only diagnosis missed its actual extension. No new compatibility flag, schema migration or call.

Required source-linked review now intersects changed canonical Evidence IDs with the authorized
snapshot's full support/corroboration IDs, then limits decisions to issued detailed writable observed
entries. Displayed citation availability no longer changes that selection. Update every active helper
consumer, including the tracked duplicate narrow-review test; preserve historical artifacts/scripts.

Provider-free gate: four-stage assignment, corrected note, new harness Object, explicit Done sequence
through real shared workflow/MCP Search/admission/persistence/replay. Scripted choices prove that the
same Sara question can be updated with scope retained and an unrelated role unchanged; they do not
prove live model nomination. No paid rerun or source fixture lineage rewrite was performed.

2026-09-14 live follow-up: the original four-record Sara batch now passes autonomous nomination from
the saved pre-update State. Real Search discovers the existing status question; Sara v3 records Done
and Loom v5 preserves benchmark limits. Only these existing lineages changed, with one Victor request
ADD. All101 prior versions/unrelated entries preserved; original database unchanged; replay call-free.
Two calls/two Searches, one isolated investigation repair for an unsupported Farah attribution, zero
timeouts.138.8s;195877 input (107008 cached),5150 output. Lower total input but higher uncached input
than the old final batch, so cost reduction is unproven. Authorized policy remains beyond unchanged
local main. This proves the bounded original-failure gate only; no broader demo or Learning/QA run.
No runtime/schema/configuration change or new compatibility path. Report:
artifacts/shared-identity-batch/rook-sara-live-20260915/report.md.
