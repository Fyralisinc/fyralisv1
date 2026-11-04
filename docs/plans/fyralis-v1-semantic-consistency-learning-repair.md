# Semantic consistency and Learning repair plan

Status: authorized and implemented on `codex/semantic-consistency-repair`, 2026-09-15; bounded integrated qualification complete with explicit remaining semantic and archival gates. The user authorized implementation and parallel work. Proof boundaries and remaining gates are recorded in `artifacts/semantic-consistency-repair-20260915/report.md`.

Basis: the completed Rook238 semantic review and root-cause investigation in the `fyralis-unified-identity` worktree. Read [investigation](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-unified-identity/artifacts/rook238-continuation-20260915/root-cause-review/report.md) first. Current run receipts outrank historical planning prose.

## Objective

When new company evidence arrives, Fyralis should update the affected current answers, retain still-valid meaning, settle answered uncertainties, and continue discovering new understanding while maintaining existing findings. Keep observed State, synthesized State, Evidence, Objects, independent Learning, and their authority boundaries.

The design has five invariants:

1. Anything validly issued during a conversation can be referenced in its final output; authorization is checked against the final context.
2. Independently changing questions remain independently maintainable. Qualifications defining the same claim stay attached to it.
3. Proposed changes have one executable representation. A source review or explanatory list is never another competing operation list.
4. An omitted unrelated entry is allowed; an unreviewed affected candidate is not silently represented as checked.
5. Deferred Learning work survives checkpoint advancement. A finding with an outstanding support review is not presented as freshly revalidated.

No new persistent universal fact graph, episode registry, general rule engine, or embedding dependency is proposed. No mandatory KEEP across all State. Semantic judgments remain model judgments, tested on generated transitions and held-out cases; structural validation must not claim to prove them.

## Phase 0 — Preserve the baseline and freeze the failure gates

Before implementation, preserve the current dirty worktree, diffs, untracked implementation files, prompt bytes, source manifest, configuration, and database receipts. Start the implementation branch from that verified snapshot; do not drop dirty work to switch branches. Preserve both Rook databases and the full238 artifacts unchanged.

Verify the latest local-main semantic prompt and compatible runtime, as required by the user's standing preference. Record any necessary candidate policy changes and the exact rendered requests. Do not silently replace the actual tested runtime with an older main checkout.

Create a versioned failure suite with expected meaning stored separately from model input:

- Sara: the same task is In Progress under a person and Done under its system.
- ANC-46: acceptance changes in project, assignee and design context.
- Rollback: completion removes a dependency stated under another project.
- Investigation: empty initial activation, then identity/Search exposes an inquiry that can now close.
- Deletion: an existing equivalent inquiry is outside the activated shortlist.
- Design: introduction, selection, merge, acceptance; alternatives and rationale survive relevant transitions.
- Liveness: accepted restart counts retain the success criterion, without fabricating a separately reported metric.
- Learning: maintenance exceeds pass capacity; a new employee/counterexample opportunity remains available.

Include controls for delayed older evidence, explicitly historical answers, corrections withdrawing old meaning, same ticket labels in different scopes, genuinely distinct unknowns, no material change, sparse employee evidence, and restricted sources.

Gate G0: the evaluation distinguishes wrong current assertions, omitted useful detail, valid historical truth, legitimate uncertainty and unsupported broadening. Freeze holdout scenarios from different domains. A holdout used for tuning becomes a regression case and needs a new counterpart.

## Phase 1 — Repair the dynamic Investigation contract

Modify the common response-schema builder, not a Rook-specific wrapper.

- For tool-enabled conversations, use stable transport shapes for Investigation references, decision arrays, and covered-existing references. Capacity comes from the configured session contract, not the number present before tools execute.
- Keep exact issued-handle, capability, tenant, access, version and evidence validation against the final context.
- Apply the same rule to identity deltas, Search deltas, repair envelopes and any refreshed continuation. Audit every initial-context enum/count in the dynamic contract for the same defect; change only fields that can actually expand.
- Keep schemas strict about shape and operations. A nonempty string is transport permission, not identity authority.
- Expose once-issued handles through the same context delivery mechanism. Explicit invalidation must produce an actionable diagnostic, not a silently impossible reference.

Tests must run the real renderer, frozen schema, MCP transition, final parser, admission and persistence. Start with zero inquiries, load one later, then close it. Repeat for covered-existing, multiple later inquiries, Search issuance, forged IDs, restricted inquiries and an unanswered inquiry that correctly stays open. Validate both the successful decision and the absence of an unintended new inquiry.

Gate G1: the three captured completion cases accept well-formed decisions through their original dynamic sequence; the old implementation fails the negative control. No paid call is needed for this mechanical gate.

Files: `providers/codex_cli.py`, `codex_search_mcp.py`, identity wrappers, `semantic_loop/belief_reconciliation.py`, `runtime.py`; tests for native Search/shared identity/dynamic schemas. Persistence schema: unchanged in this phase.

## Phase 2 — Make question boundaries and affected-answer reconciliation executable

### 2A. Keep questions independently maintainable

Use the existing State format. Refine the common meaning policy and examples around the evidenced distinction:

- Sara's general Lens assignment and LNS-22's current completion are separate questions.
- ANC-44's implementation, ANC-46 acceptance, and the rationale for choosing its fence are separate questions.
- The single-region limit and the committed-prefix criterion qualify the acceptance claim; do not split them into unconnected sentences.

Avoid duplicating current task status inside every person's general role answer. Where a person's own responsibility/outcome is materially different, keep that person's question and explicitly reconcile its changes. Do not require one canonical global answer to replace all useful perspectives.

Existing mixed entries must be handled on their next affected update. Use normal versioned REVISE plus justified ADD operations to narrow them; preserve their history. No bulk string splitter and no migration that guesses semantics.

### 2B. Review the consequences of actual proposed changes

Adding another paragraph of instructions would repeat an already-failed approach. Prototype one targeted review inside the existing continuous conversation:

1. The model stages its actual proposed candidates through a tool. These become the sole draft change set; nothing is published.
2. Trusted code prepares a compact review packet containing the before/after text, incoming evidence, and relevant currently asserted sibling answers.
3. Candidate discovery begins with already-issued entries, exact source-native references such as LNS-22, shared grounded Objects, and lexical question/answer matching. Search authorized active State for missing candidates using the existing full-text facilities. Embeddings can later improve ranking, but similarity never determines truth or identity.
4. Group candidates by the change under review. Exact reference matches and broader possible matches remain distinguishable. Do not claim that a bounded lexical shortlist is exhaustive.
5. The model amends the same draft or gives a brief unchanged/historical/not-affected disposition for the returned candidates. It may request more context when a material dependency remains unclear.
6. Commit the settled draft through existing admission and transactions. Do not regenerate a second full list of the same operations in final chat output.

A revision or removal changes the staged operation in place; an untouched staged operation stays intact. Draft revisions use a session-local digest and idempotent updates, recorded in the existing run/tool journal after the pure core passes. The final reference selects the exact reviewed draft. This is not a new persistent fact identity system.

Use one ordinary review cycle for overlapping changes, proposed new answers with existing coverage, or revisions removing prior meaning. Empty/safe no-change runs need no review turn. Return deltas for amendments, not the entire company packet. This review adds a model continuation and therefore real latency/token cost even within one conversation; measure that cost against prevented repairs and recovered meaning before adoption. Newly introduced effects require review of only their new consequences. Exhausting a bound yields an explicit unsettled result; do not silently drop an operation or claim complete reconciliation.

This is a proposed intervention requiring a live gate, not a deterministic completeness guarantee. Candidate selection and impact judgments must be measured separately.

### 2C. Preserve existing meaning during rewrite

The same review packet shows meaningful text removed from an old answer alongside the source introducing the update. For each affected answer, the model must restore still-valid meaning or explain its correction, expiry, or relocation into a new independent question. Use one concise explanation per changed answer, not a compulsory label for every sentence.

Rename the live wire field `retains_existing_meaning` to a name describing its real authority, such as `inherit_prior_support`. Update every current producer/consumer. Old immutable requests retain their old field and are read through explicit versioned replay handling. The rename does not itself solve preservation; it removes a misleading contract promise.

Do not let a textual diff decide that an omitted phrase is semantically required. Diff output is review context. Hard checks cover references, predecessor version, draft identity and valid source support. Semantic checks are tested behavior.

Gate G2: frozen proposal tests improve Sara/ANC-46/rollback and rationale preservation without compulsory global KEEP, false historical rewrites or protected-data leakage. Generated sequences must preserve every required meaning after each transition. Only then wire the prototype into publication and checkpoint recovery. Keep observed and learned write authority separate.

Primary files: `providers/question_review.py`, `codex_cli.py`, `codex_search_mcp.py`, `semantic_loop/belief_reconciliation.py`, `runtime.py`, `object_states.py`, and `app/shared_identity_batch.py`. Add one small pure review core only if needed by the actual shared consumers; no generalized workflow framework.

## Phase 3 — Separate inquiry activation from inquiry existence checks

Add a bounded, paginated lookup over the authorized open-Investigation backlog, usable from both Assimilation and Learning. Search by the proposed question and resolution need, with relevant Object/lineage context. Return compact inquiry ID, question, resolution condition, status and scope before fetching working detail.

- The three-item activation list remains the work shortlist. It is never the complete novelty check.
- Before a new inquiry can be staged, perform the equivalent-question lookup. The model reuses/updates an existing inquiry when the resolution condition is the same, or explains the meaningful difference for a new one.
- Reuse the exact-normalized match as a cheap shortcut. Do not add an embedding threshold that automatically merges identities.
- If lookup is truncated or uncertain, permit another page/query. Do not silently equate incomplete search with novelty.
- Enforce the shared admission path for all current opening producers, including Scientific Learning's direct `apply_effects` route. Concurrent exact duplicates remain prevented transactionally; semantically different concurrent wording cannot be promised impossible.

For existing duplicate rows, add an explicit `superseded` lifecycle with a canonical Investigation reference after the core duplicate controls pass. Keep the original question, evidence and decisions. An open unknown superseded by another open unknown is not empirically resolved or rejected.

Validate exact visible references, compatible access scope, no self-links/cycles, and a valid canonical target. Update activation, backlog counts, question retrieval, Learning resumptions, serializers, reports and public snapshots. Preserve access boundaries; do not union restricted evidence into a public canonical inquiry.

Gate G3: equivalent deletion questions are reused even when absent from activation; distinct cache-TTL and backup-purge questions remain separate when their actual resolution conditions differ. Historical duplicate receipts remain readable and canonical inquiry remains visibly open. Test the complete path through both Assimilation and Learning, including concurrent exact-duplicate creation.

A new forward migration is justified for supersession metadata and status. Historical migrations remain unchanged.

## Phase 4 — Separate Learning work intake from four-question execution capacity

The four-question limit should bound a conversation, not decide which obligations exist.

### 4A. Prove scheduling in a pure core first

Use two work kinds: reconsider a learned belief, and reconsider a changed subject. Keep one independent Learning worker at the existing five-batch cadence.

When useful discovery work exists, choose at most three maintenance questions plus one discovery question. Unused capacity is borrowable in either direction. Contradicted or withdrawn support receives priority within maintenance; older pending work cannot be indefinitely displaced by new updates.

Keep unselected work pending. Coalesce repeated changes to the same target/subject while retaining the earliest unreviewed point and newest cutoff, so its full intervening history remains fetchable. A review with no warranted new conclusion still counts as a considered opportunity; a subject is reconsidered again when materially new observations arrive.

Choose subject opportunities from actual changed role, decision, outcome and dependency context. Treat owner/grounded links as candidates, not proof of materiality. Sparse mentions may receive a no-question outcome. No employee scorecard, personality inference or forced quota of published findings.

Gate G4a: with more than four due maintenance items and new subject work, all obligations remain accounted for and both kinds make bounded progress. Test replay, repeated updates, empty discovery, no useful finding, and eventual drainage after input stops.

### 4B. Add only the durable bookkeeping proved necessary

The current seed ordinal/schema binds one discovery batch to four questions, so simply dropping the fourth required challenge or advancing its cursor would lose work. Add one small pending-work table keyed by tenant/access scope and target or subject, with source interval/cutoff, status and claim identity. Existing Learning batches/seeds remain the execution and result receipts; avoid adding a second job framework.

Checkpoint advancement and pending-work insertion must be atomic. Claiming a pass freezes the selected work and its source cutoff. Completing a result acknowledges only its frozen interval; changes arriving during the pass stay pending. Crashes/replay must not lose obligations or publish twice.

Surface pending support review using the existing quality/status projection infrastructure. Readers can use a belief as a dated last-qualified interpretation, but must not mistake it for newly revalidated current understanding. Keep this metadata separate from source truth. Audit State context, Search/QA orientation, Learning material and summaries that expose synthesized entries. Existing evidence-grounding and publication concurrency checks remain required.

Replace automatic frontier shrinking as the mechanism for fitting mandatory maintenance after queue scheduling is qualified. Retain actual material-size limits and historical replay compatibility. Do not silently maintain both scheduling architectures.

## Phase 5 — Make maintenance clause-aware and discovery comparison-driven

### 5A. Avoid full re-testing for irrelevant paragraph changes

Reuse exact observation clauses already present in Learning assessment receipts. Store/index only the clause-to-target references needed to retrieve those assessments efficiently; no new semantic fact IDs.

When cited State changes, show the last assessed clauses plus the before/after difference. Within the existing Learning conversation, classify whether the change affects support, scope, a counterexample, or only unrelated context. Unchanged substrings alone are not sufficient to skip review: an added retraction can invalidate a still-present quote.

Provide a reviewed-without-change outcome for targeted maintenance. It must name the exact target and new interval considered, preserve valid basis and record its reason. It acknowledges maintenance without writing a duplicate synthesized paragraph. Changed support or warrant proceeds through normal assessment and REVISE/CLOSE. It must not become an unrestricted no-candidate escape for an unsupported target.

### 5B. Bring contrasting cases into the actual test

For each comparison, prepare a small set containing original cases, relevant changed support, and candidate boundary/contrary cases. Use the existing current-State and history Search. Keep the material index compact, but expose a short source-grounded reason a candidate may affect the comparison, so it does not look like another irrelevant title in a 77-entry list.

Read candidate observations before treating them as evidence. The assessment states whether each selected relevant case supports, limits, contradicts, or falls outside the claim. Use the existing case/observation structure where possible. No requirement to manufacture a counterexample or claim causality.

Preserve exact target identity and owner during maintenance, while permitting a supported change of scope in its answer. A different relationship becomes a separate discovery item. Same-question maintenance must not be interpreted as a prohibition on examining newer populations or cases that could undermine its scope. If a materially distinct question is warranted, queue it rather than losing it under maintenance pressure.

Use these concrete gates:

- Traceability: QRY-31/REL-17/Experiment12 versus QRY-38/REL-24 failures despite complete inputs; distinguish interpretability from successful outcome.
- Static copy: HBR-63 may need no replay manifest; do not force a runtime-validation rule onto it.
- Employee: Sara's cross-project measurement role, or Priya/Luis's changing technical responsibilities, grounded in project-owned history and bounded to recorded periods.
- Negative controls: one incidental appearance, no material change, an existing identical comparison, and a genuine correction.

Gate G4b: newer cases materially improve or appropriately bound the conclusion; employee-focused work adds an evidence-backed connection rather than a role list. Measure admission, novelty, countercase treatment and source sufficiency separately.

## Phase 6 — Integrated qualification, then repair a clone of existing memory

First run the provider-free suite through actual composition, source routing, native identity/Search, ordinary revision sources, staged semantic publication, background Learning, retrieval and replay. Snapshot tests alone do not qualify the dynamic path. Keep current access, provenance, explicit-correction, concurrency and old-receipt tests.

The first live campaign should be bounded to 12 physical provider invocations, including timeout retries. Freeze the allocation before execution. Prioritize the three captured State transitions, sequential rationale/acceptance preservation, a dynamic Investigation closure, maintenance-heavy Learning, employee/contrasting-case Learning, and a small actual Retrieval/QA check. Reuse saved baseline receipts for diagnosis; reserve paired frozen calls for any claimed cost/quality comparison. If the cap prevents a gate from being exercised, label it unqualified rather than extending the campaign silently.

Run generated-State sequences: later steps receive the actual model's earlier State, not evaluator-corrected State. Expected answers never enter model input. Require actual Search to discover needed history in at least one Learning case and actual Retrieval for the QA checks. Record semantic omissions, wrong assertions, candidate-selection misses, review rounds, repairs, latency, cached/uncached tokens and replay calls independently.

After these gates, clone the completed Rook238 database. Use explicit reconciliation run IDs over its existing Evidence; do not fabricate new source events or bypass admission with SQL:

- Reconcile the known stale answers and their conflicting active copies.
- Restore warranted rationale from existing Evidence/history.
- Resolve satisfied Investigations and supersede genuine duplicates without pretending deletion is answered.
- Drain pending Learning maintenance and selected new comparisons.
- Check person/project/current/historical answers against the resulting active memory and original sources.

This repairs the demonstration without paying to reingest all238 records. A later chronological rerun is a broader regression qualification, not a prerequisite for the first corrective proof and not implicitly authorized by this plan.

## Lifecycle inventory

| Area | Add/modify | Supersede/retire | Preserve |
|---|---|---|---|
| Runtime | Dynamic inquiry contract; targeted staged-change review; inquiry lookup; pending Learning scheduling | Initial-snapshot dynamic restrictions; maintenance-first truncation and its frontier-shrink workaround after replacement passes | Registry, Evidence, State versions, grounding, access, write transactions, independent Learning cadence |
| Contracts | Versioned draft review/acknowledgment; support-inheritance naming; inquiry supersession; maintenance no-change outcome; pending-review projection | Misleading live retention-field name and duplicate final emission of staged changes | Existing operation meanings and immutable historical envelopes |
| Schemas/migrations | Forward migrations only for inquiry supersession and proved pending Learning work/needed assessment lookup | No historical migration edits | Existing State/Evidence storage; old receipt readers |
| Configuration | Named bounded review and four-question execution policy | No blanket increased limits or permanently parallel old/new behavior | Model defaults, latest-main prompt policy, security, timeouts and independent scheduling unless separately authorized |
| Tests | Frozen failure fixtures, generated transitions, holdouts, real tool-chain/replay and access controls | Tests asserting accidental old restrictions | Existing semantic/provenance/snapshot controls |
| Artifacts | New versioned proposal, candidate and repair-clone receipts | No overwritten historical outcomes | Failed runs, original238, first48, original prompt/provider receipts |
| Documentation | Current-position update and dated closeout on implementation; decisions for accepted behavior; meaningful lessons and TODO status | Superseded present-tense claims via dated updates | Historical reports and decisions |

Compatibility is for old receipt reading/replay, not two indefinitely active implementations. The implementation owner must enumerate all active producers/consumers before switching the default, including native/shared/ordinary providers, workers, corpus/demo adapters, scripts, serializers, tests and public API snapshots. Assign the runtime maintainer ownership of cleanup; remove active old emitters when new-path replay, end-to-end gates and consumer inventory pass. Historical readers remain explicitly versioned while retained receipts need them.

Proposed commit order: frozen regressions; dynamic contract; pure change-review core and question gates; shared runtime integration; inquiry lookup/supersession; pure Learning scheduler; durable queue integration; comparison/employee qualification; final integration and repair-clone report. Do not implement later persistence before its named pure-core gate passes. The plan itself adds no migrations, runtime flags, tasks or provider calls.


## 2026-09-15 — Authorized three-gap follow-up

Completed shared obligation/confirmation and independent-question guidance, complete assessed
exclusion lineage with frozen v4 replay compatibility, and bounded comparison. Six conversations
used; exact outcomes and limitations are in artifacts/semantic-gap-followup-20260915/report.md.
Final Sara and directed Learning published/replayed; generated transitions recovered exactly
from saved tool receipts after a harness-only error. Investigation lookup's issued-context bug
was additionally repaired and tested. This does not close general summary-precision, autonomous
discovery or original-memory rewrite gates. The branch is not merged.


2026-09-15 merge acceptance: the user authorized local-main integration with summary precision
retained as a known non-blocking limitation. This supersedes the earlier merge hold, not the
remaining semantic-quality proof boundaries. See docs/reports/semantic-consistency-merge-20260915.md.

Local-main fast-forward completed on 2026-09-15 at runtime commit f58ab2c9; no remote push.
