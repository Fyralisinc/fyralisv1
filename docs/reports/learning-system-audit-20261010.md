# Learning system audit — 2026-10-10

## Verdict

Learning has a credible, increasingly simple research core: one model conversation chooses questions, reads company history and original sources, develops an explanation, then proposes a result. Its host correctly owns reference issuance, access, provenance, publication, budgets and recovery. There is no need to replace this core or introduce another reasoning subsystem.

**We have not established that it is the simplest, most expressive or most effective version of itself.** The largest remaining concern is semantic effectiveness, followed by an incomplete inquiry lifecycle and a publication policy that fits repeated empirical patterns better than some unique, bounded explanations. There are also concrete bookkeeping and error-feedback problems.

The 100-question Alpen backlog was created by Assimilation before recorded Learning ran. It is not evidence that Learning's four-question window caused trivial questions. Recent repairs qualify transport and recovery; they do not establish better question selection or deeper company understanding. The latest completed live sample produced eight open inquiries and no synthesized State. Some inquiries have useful, qualified working explanations, so zero synthesized entries is not equivalent to zero useful reasoning.

Recommended direction: finish the existing core's semantic lifecycle, remove unnecessary mechanical friction, and qualify the quality of questions and explanations on frozen company evidence. Preserve latent patterns and unresolved hypotheses; distinguish them from routine missing-status questions through model judgment. Raising capacity, removing grounding, adding semantic host heuristics or adding agents is not supported by this audit.

## Scope and evidence

This is a read-only runtime/product audit. It inspected the current working tree, relevant plans and earlier incidents, model-facing prompts and schemas, producer/consumer wiring, canonical publication, background scheduling, correction and replay. It executed provider-free checks, two native host probes in isolated automatically dropped test databases, and one expected-error probe through actual native MCP HTTP delivery. The only repository additions are this report and derived audit artifacts. No runtime, schema, migration, configuration, canonical company data or paused Alpen worker was changed; no new provider call was made.

The checkout is at `78e1045459685251a01344c5b675e7c66ec3793c`, with 721 pre-existing dirty paths. This is a working-tree audit, not qualification of that commit alone. [Manifest](artifacts/learning-system-audit-20261010/manifest.json) records 23 relevant source-file hashes at closeout; these were not an immutable pre-test runtime freeze. Current code and executed receipts take precedence over older plans.

Evidence includes:

- Current [architecture position](../learnings/current.md), [native adoption](../plans/fyralis-v1-learning-native-adoption.md), [depth budget](../plans/fyralis-v1-learning-depth-budget-20261008.md), [complete reads](../plans/fyralis-v1-learning-complete-reads-20261009.md), [explanation selection](../plans/fyralis-v1-learning-explanation-selection.md) and [Goal orientation](../plans/fyralis-v1-goal-informed-learning.md).
- The historical [Alpen335 root-cause audit](learning-inquiry-root-cause-alpen335-20261009.md), [Learning postmortem](learning-core-postmortem-20260921.md), [purpose diagnostic](learning-purpose-boundary-20260921.md) and [State handoff proof](learning-state-handoff-proof-20261010.md).
- The latest actual-model [host-owned inquiry coverage run](inquiry-host-owned-coverage-20261010.md), its saved tool events, and the separately executed [Goal-revision replay](live-learning-goal-replay-20261010.md).
- Newly executed [component checks](artifacts/learning-system-audit-20261010/component-checks.log), [integration/recovery checks](artifacts/learning-system-audit-20261010/integration-recovery-checks.log), [freshness probe](artifacts/learning-system-audit-20261010/freshness-probe.json) and [lifecycle/lookup probe](artifacts/learning-system-audit-20261010/lifecycle-probe.json).

## The current system, end to end

```mermaid
flowchart TD
    E[Original company Evidence] --> A[Assimilation: observed State, Goals and inquiries]
    A --> W[Worker: frozen changed-State frontier]
    W --> D[Model selects worthwhile questions and required belief reviews]
    D --> R[One conversation: histories, source reads and Search]
    G[Authorized Goals and derived orientation] --> D
    R --> X[Model saves a qualified working explanation]
    X --> J[Model judges the meaning and proposes a disposition]
    J --> H[Host: references, access, provenance, policy and durable acknowledgement]
    H --> S[Existing canonical State writer]
    H --> I[Existing inquiry store]
    H --> N[No new finding or unchanged belief receipt]
    H --> P[Safe budget pause or pending publication]
    S --> R
    I --> A
    I --> D
```

1. Assimilation captures observed company understanding and may open or advance inquiries. Learning's frontier is observed State changes, rather than every original Evidence record.
2. When the separate Learning worker runs, it groups completed intake work, freezes a snapshot and an observed-State watermark, and claims durable work. Main runtime composition enables it only when a Learning model is supplied.
3. Discovery offers changed State, existing questions, relevant resumable inquiries, active learned claims and authorized Goal orientation. The model chooses up to four questions; required reviews of changed learned support are preserved. A subject opportunity may legitimately yield no question.
4. The native provider keeps one conversation for the selected questions. It delivers compact indexes and full records separately. Search can discover other observed State and original Evidence; explicit pages finish selected Object histories and source families.
5. The model develops and saves a working explanation before receiving final publication instructions. An explanation can contain qualified hypotheses, alternatives and unresolved source-grounded connections without meeting learned-State admission rules.
6. The model submits `no_candidate`, `investigation`, `learned_belief`, or `reviewed_without_change`. `search` is an exploration decision, not a final publication. The host checks the contract and proposed provenance; it does not independently judge causal truth or business value.
7. The host acknowledges the immutable result before publishing through the existing State/inquiry boundaries. Resource exhaustion checkpoints research; a full inquiry pool retains acknowledged research as pending publication. Ambiguous provider delivery is not automatically restarted.
8. Later related observed State can trigger inquiry resumption or learned-support review. Completed results replay without a provider call, under current authorization. Historical Goal versions are allowed for completed history; active work still requires current Goal freshness.

## Component and integration inventory

| Component | Current responsibility and integration | Assessment |
| --- | --- | --- |
| Assimilation → Learning | Observed State supplies the learning sequence, exact versions, owners and original Evidence lineage. Native intake also creates/updates inquiries. | Necessary admission boundary. Learning depends on what intake represented; source reads partially recover detail but are not a bypass into admitted State. |
| Composition and execution | `compose.py` constructs one scientific loop, one existing State writer, the inquiry store, Retrieval, optional Goal reader and worker. `run_current.py` supplies the provider and exposes inspect/learn/resume actions. | Main worker uses native whole-pass execution. It does not silently fall back to standalone research. |
| Worker scheduling | Five completed intake batches/jobs make new work due; scoped advisory lock prevents duplicate workers. Watermark/snapshot and consumed membership are durable. | Explicit cadence, not a guarantee Learning is operational whenever intake runs. No final-tail flush; fewer than five remaining intake units can wait indefinitely. |
| Frontier capture | Selects up to 64 changed observed versions, reads pending intervals and advances a compare-and-swap checkpoint. Exact selected sources are pinned. | Windowing is acceptable because pending obligations survive. Dismissed discovery material is a recorded model decision, not proof of semantic coverage. |
| Pending work/fairness | Existing JSON/queue rows retain exact support-review and subject intervals. Up to four fair claims, reserving a subject opportunity when present; at most twelve versions per obligation. | Prevents starvation and loss of concurrent arrivals. Required subject opportunities are not mandatory new inquiries; no-question receipts are allowed. |
| Question discovery | Model selects consequential unknowns/connections. Host forces required support maintenance, derives safe focus and freezes genuine resumption identity. | No deterministic business-value classifier. Worthwhileness remains a model obligation; normalization cannot certify that it chose a good question. |
| Inquiry resumption | Intake-origin inquiries now qualify when visible, current-format and related to new State. Learning-origin questions retain their creating scope. | Earlier origin exclusion is repaired. Related-Object matching and bounded candidate selection still limit which opportunities reach discovery. |
| Continuous research | One native session works through selected seeds, preserving explanations, Search results and independently accepted siblings. | Good simplification. Explicit standalone/evaluation APIs remain, with separate bounded contracts; they are not equivalent live-path evidence. |
| Initial histories | Selected sources and related Objects hydrate bounded histories with truncation markers, original source timestamps and locators. | Navigation is bounded. Intake order is not business chronology; the model must interpret dates and superseding conditions. |
| Complete history reads | Pages all authorized observed versions of an already-issued Object at the frozen snapshot, including otherwise omitted dimensions. | Successful complete-read, cursor, freshness, authorization, pause/resume and replay checks. This proves selected scope, not global recall. |
| Full material delivery | Index preview is separate from full immutable State records; final references require full delivered observations. Per-question eligibility survives a shared conversation catalog. | Good division of work. Large individual records remain intact. Synthesized entries are orientation, not new empirical cases. |
| Original-source Search/reads | Existing Retrieval resolves locators/keys, documents and comments; complete source paging preserves full records and continuation. | Correct authority reuse. Expected unavailable-source errors have poor native tool feedback. Ranked Search alone is not an exhaustive read. |
| Goal integration | Active Goals and authorized Gap/Next/Outcome summaries orient useful questions; dependency receipts stay host-owned. | Intent/acceptance/execution remain distinct. Goal prose cannot become factual Learning basis or authorize Goal revisions. Historical completed replay is fixed and separately proved. |
| Working explanations | Full prose is durably saved; final receipts preserve it separately from the publication judgment. Inquiry updates carry it forward. | Preserves tentative ideas. Freshness is correctly enforced for new evidence reads, but also unnecessarily for empty inquiry lookup bookkeeping. |
| Meaning assessment | Model chooses comparison unit, cases, roles, scope, contribution, owner and claim change. Shared validator checks references and publication policy. | Does not prove independence, falsification quality, causal warrant or usefulness. Two-case policy has an expressivity limitation described below. |
| Canonical State publication | Existing shadow admission/receipt and State writer enforce exact basis, observed authority, owner/target identity, dimension continuity, visibility and optimistic concurrency. | Keep these trusted-boundary checks. Reusing the writer is preferable to another Learning-specific canonical store. Duplicate checking at the writer is authority protection, not a second semantic model. |
| Inquiry publication/lifecycle | Existing inquiry store validates opening/reuse, access and capacity; native resumption can update working state. | Canonical lifecycle is richer than Learning's model contract. Answered or disproved local questions cannot receive a direct explicit final decision from Learning. |
| Correction | Format corrections, narrow reference patches, one quote reassessment, non-consuming material requests and non-acknowledging novelty preflight are distinct. | Supported successful correction is covered. No generic semantic repair stage is needed. Models still carry some irrelevant nullable wire fields. |
| Publication/recovery | Result journal precedes State/inquiry mutation. Accepted siblings survive failure; full-pool publication can retry without research; ambiguous delivery blocks automatic restart. | Preserve these controls. Capacity waiting and resource interruption must not be reported as a completed semantic answer. |
| Downstream reuse | Learned State joins normal State reads; pending support reviews project a warning. Inquiry working state reaches subsequent intake/learning orientation. Research explanations also remain in journals. | Durable research is not automatically a first-class factual answer surface. No direct retrieval of `learning_conversations` by ordinary answering was found; useful provisional knowledge and admitted knowledge remain separate. |

Primary implementation: [scientific loop](../../src/fyralis/semantic_loop/scientific_learning.py), [worker](../../src/fyralis/app/learning_worker.py), [native provider](../../src/fyralis/providers/codex_cli.py), [MCP boundary](../../src/fyralis/providers/codex_search_mcp.py), [material](../../src/fyralis/providers/learning_material.py), [wire](../../src/fyralis/providers/learning_wire.py), [handles](../../src/fyralis/providers/learning_handles.py), [meaning admission](../../src/fyralis/semantic_loop/learning_assessment.py), [State writer](../../src/fyralis/semantic_loop/learning.py), [inquiries](../../src/fyralis/semantic_loop/investigations.py), [Goal reader](../../src/fyralis/app/learning_goals.py), and [Retrieval](../../src/fyralis/retrieval/postgres.py).

## Checks: what the host establishes, and what it cannot establish

| Check | Host establishes | Meaning remains with the model |
| --- | --- | --- |
| Strict schemas and decision coherence | Supported fields/types; required assessment/proposal; valid lifecycle combination. | Whether that disposition is the right conclusion. |
| Issued handles and seed scope | IDs exist in the delivered question context; cross-question visibility grants no additional authority. | Which issued observations are relevant. |
| Exact quote resolution | Clauses occur in the issued observed State, allowing narrow display normalization. | Whether the clause supports the proposed interpretation. |
| Full material read | Cited observations were delivered in full, rather than merely previewed. | Whether the model considered every material qualification. |
| Complete selected reads | Started page scopes finish; explicitly requested sources and cited truncated histories receive completion checks. | Whether other relevant scopes were missed, and whether completeness of this scope warrants the conclusion. |
| Snapshot/current access | Tenant, principal, cutoffs, document entitlement and support visibility are valid at affected reads/writes. | Business effective dates and current applicability. |
| Explanation freshness | Search and new complete pages require a saved explanation against current research context. | Whether the explanation actually incorporates the new evidence well. |
| Declared cases | Exact duplicated observation sets cannot inflate the grounding count. | Real episode identity and independence; different IDs or quotes do not establish those. |
| Two cases and falsification | New/retained/strengthened learned claims satisfy the declared minimum and have a marked test. | A real discriminating test, adequacy of warrant, scope and causality. This is publication policy enforced mechanically, not just transport validation. |
| New contribution | A model-declared already-represented claim cannot be added. Same owner/dimension or normalized duplicate active statement is rejected. | Whether understanding is actually novel; dimension keys are storage slots, not a semantic equivalence proof. |
| Ownership and lifecycle | Issued owner, exact active target, continuity of owner/dimension and supported revision/retirement. | Whose property the conclusion concerns and whether it should narrow, strengthen or retire. |
| Observed basis closure | Basis is observed State; exact original Evidence closure stays visible and within supported capacities. | Whether that basis is sufficient to justify the meaning. Raw sources cannot silently substitute for admitted observations. |
| Inquiry coverage/reuse | Current matching candidates actually delivered by lookup are recorded by the host; reuse targets are compatible and visible. | Semantic equivalence, distinctness and materiality. Nonempty novelty prose is not proof of a worthwhile question. |
| Opening capacity | At most 100 open inquiries in this path; acknowledged work waits rather than inventing a substitute. | Which existing questions deserve continuation, resolution or rejection. |
| Maintenance coverage | Exact changed support is accounted for; reviewed-without-change has an active target and no contradictory disposition. | Whether the changed support invalidates the claim. |
| Publication concurrency | Original context/identity/State versions have not changed at the canonical write boundary. | A correct updated interpretation when new company evidence arrives. |
| Durable acknowledgement/replay | Accepted output is immutable; effects and receipts are idempotent; completed history respects current authorization. | Broad reliability, autonomous semantic quality and production behavior. |
| Budgets and pauses | Tool/correction/provider allowances are finite; resource checkpoints and ambiguous failures are distinguished. | Whether a question is adequately answered or further investigation is valuable. |

This separation mostly follows the intended principle. The host should keep provenance and authority checks even when the model is capable. It should not add deterministic rules for “interesting,” “causal,” “independent,” or “duplicate in meaning.” Existing case counts and storage-key uniqueness should be described honestly as policy and representation limits.

## Findings, ranked by consequence

### 1. Semantic effectiveness remains unqualified — highest priority, proof gap

The historical 335-batch snapshot had 177 inquiry creations, all from Assimilation, and no recorded Learning batches/seeds/jobs. The main diagnosis was opening selectivity: many questions sought missing completion, deployment or verification facts, rather than an explanation or consequential connection. A missing Learning worker explains accumulation and absent follow-through; it does not explain why those questions were opened.

The final current live 18-record sample completed three intakes and two Learning passes in five GPT-6 Sol/high sessions. It produced fourteen observed State versions, eight open inquiries, no synthesized State and no closures. Four Learning questions completed, and existing alert understanding advanced. That proves useful interactions can complete; it does not prove trivial-opening reduction, deep synthesis or performance across all 335 batches. The earlier paired comparison and repeated purpose diagnostic do not establish a reliable semantic improvement either.

The qualification sample deliberately lacks some requested sources. Its missing-source gaps cannot be treated as evidence that the full processed Alpen corpus lacks them. Conversely, access to the full corpus does not guarantee that the model finds or interprets the important records.

**Smallest next proof:** review the historical questions against original source evidence, distinguishing consequential questions, valuable latent hypotheses, answered questions, duplicates and routine checklist uncertainty. Then test the current model on frozen representative cases with source-grounded expected distinctions withheld from its prompt. Score question value, mechanisms, contrary evidence, revision quality, unsupported claims, useful no-question decisions, latency and cost. A capable direct company-data agent is a fair baseline if further architecture is proposed. Do not reset or resample exhausted prior comparisons.

### 2. Learning cannot explicitly settle a local inquiry without publishing learned State — confirmed contract limitation

`_apply_final_output` permits `no_candidate`, but that does not call `_decide_inquiry`. `investigation` keeps a resumed inquiry open. `_finish_transition` resolves a resumed inquiry only after a learned-State transition. Learning has no equivalent of Assimilation's direct `resolve_investigation` or `reject_investigation`, although the existing canonical store supports these dispositions.

The new native probe opens a real intake-origin inquiry, selects its actual resumption, submits `no_candidate`, completes successfully, and verifies that the inquiry stays open. Its scripted reason is not semantic proof that the question was answered; the probe establishes the operation boundary. Automatically interpreting `no_candidate` as resolution would be wrong because it can also mean insufficient support or no reusable finding.

**Consequence:** the model cannot express “this local question is answered, but there is no new generalization” or “authoritative evidence disproves its premise” as an explicit Learning disposition. That is a material expression gap for backlog cleanup. It is not proof that it caused all historical 100 openings.

**Smallest proposed change:** let a resumed Learning result explicitly carry the existing inquiry decision effect, with the same issued target, source support, authority and durable acknowledgement checks used by Assimilation. Keep no new learned claim separate from inquiry settlement. Prove answered-local, rejected-premise, worthwhile-still-open and unsupported-closure cases through native correction, publication and replay. Do not add automatic semantic closure, expiry, a second inquiry store or a cleanup daemon.

### 3. The learned-State warrant is not equally expressive for every kind of understanding — confirmed policy, unproved causal effect

`assess_learning_meaning` requires two distinct declared grounding cases for new/retained/strengthened claims and a falsification test. It correctly allows one contrary case to retire a claim and one supported case for a genuinely narrowed revision. One State paragraph can contain two cases; two source IDs do not establish independence.

This is sensible for a repeated empirical pattern. It can exclude a novel, carefully scoped one-off compatibility or dependency inference assembled from requirements and later decisions, even when the model can explain its warrant without two outcome cases. That inference can survive as provisional prose or an inquiry, but cannot use the same learned-State route. Source-only reasoning also cannot become an admitted observation merely because Learning read it.

The earlier funding-mechanism omission happened before admission: the model never proposed the missing explanation. Therefore the two-case gate is not an established root cause of that incident or of the 100-question backlog. Removing the requirement globally would not follow from the evidence.

**Smallest next proof:** qualify an existing-record one-off inference, a repeated association and a tempting unsupported generalization under the current contract. Require useful bounded meaning, explicit warrant and contrary checks. Change the existing admission rule only if it rejects a demonstrated useful, properly scoped result; keep provenance/authority unchanged. Do not introduce a theory graph or new claim taxonomy before that core gate proves necessity.

### 4. Inquiry lookup bookkeeping needlessly invalidates explanations — confirmed defect

`save_read_context` clears `explanation_search_count` for every saved context update. Correctly, new history/source pages use it. Inquiry lookup also uses it merely to save delivered candidate IDs.

The native probe completes history/source reads and correctly receives a freshness rejection until it refreshes its explanation. It then performs an inquiry lookup returning **zero candidates**. The host invalidates the explanation again despite adding no research record or candidate meaning. Resaving the exact same explanation permits final submission.

Both explanation-refresh failures in the saved final live run immediately followed inquiry lookup, as recorded in the [event sequences](artifacts/learning-system-audit-20261010/saved-live-refresh-sequences.json). Those lookups returned candidates, so their semantic relevance cannot be dismissed automatically; the empty-result probe isolates the purely mechanical invalidation. The initial audit suspicion that complete reads failed to invalidate an explanation was disproved and is preserved in the [discarded hypothesis](artifacts/learning-system-audit-20261010/discarded-hypothesis.json).

**Smallest proposed change:** distinguish research-material changes from delivery bookkeeping when saving the existing context. Preserve invalidation for new evidence/history; avoid unconditional invalidation merely to record host coverage. The model still owns whether newly viewed inquiry meaning changes its explanation. Cover empty lookup, repeat delivery, new material and fresh-process recovery; no new schema or persistence layer is needed.

### 5. Expected unavailable-source errors have unnecessarily coarse model feedback — confirmed integration weakness

The saved live gate contains five Search errors and four complete-source-read errors for exact records unavailable in its authorized sample. Retrieval raises typed `RetrievalNotFound`/other Retrieval errors; the native MCP `pass_call` catches `ValueError`, while those errors derive from `FyralisError`. Expected misses therefore escape the structured native result path and become coarse tool errors. The model recovered, but repeated failures spent time and tools without good diagnostic help.

The new [actual MCP probe](artifacts/learning-system-audit-20261010/unavailable-source-mcp.json) confirms the loss: a scripted `RetrievalNotFound` with the authorized-snapshot explanation becomes `Error executing tool read_learning_source`, with no structured content. This is a transport observation, not a new model test.

**Smallest proposed change:** translate the known expected Retrieval outcomes at the read/Search tool boundary into stable actionable results. For an unavailable read, state that the exact source is unavailable in the authorized frozen scope; do not assert global nonexistence or disclose hidden records. Distinguish ambiguous key, invalid cursor and stale context. Preserve unexpected crash and authorization failure behavior rather than catching every exception. Prove actual MCP correction and successful subsequent reads within the existing allowance.

### 6. Lexical inquiry lookup can hide candidates from semantic review — confirmed retrieval limitation, unmeasured duplicate incidence

`rank_open_inquiries` includes exact questions, an empty broad query, or at least two shared terms. Shared focus improves ranking only after inclusion. A same-Object question with different terminology can disappear before the model evaluates whether it is equivalent.

The synthetic probe returns zero candidates for a differently worded payout/retry question despite identical focus; the existing broad lookup returns the candidate. This is not proof that the two synthetic questions are equivalent in a real company's context, nor that lexical exclusion caused the historical backlog. It proves the host can restrict the material available for a semantic decision. Discovery's question list and broad lookup provide alternate navigation, so this is not an absolute inability to find the inquiry.

**Smallest next proof/change:** test semantic paraphrases from the actual pool. If needed, use the existing broad/same-focus candidate delivery before excluding candidates lexically. Keep equivalence with the model; do not add a deterministic similarity threshold that silently merges questions. A new embedding subsystem is not justified yet.

### 7. Operational limits need explicit interpretation — confirmed behavior, not all defects

- Four selected questions are a pass window, not a lifetime cap. Native research has no fixed per-question Search ceiling. It shares the 128-tool allowance and provider deadline; safe explicit budget resumption preserves material and accepted siblings.
- Frontier/history/source envelopes bound delivery, not the truth of a conclusion. Selected full scopes can page; bounded Search cannot certify corpus-wide recall. Four questions sharing a budget can still require another acknowledged session for deep scopes.
- Five-intake cadence has no final-tail flush. An open question alone does not schedule another call; related new observed State normally provides the trigger. A Goal change alone is not a new observed-State interval. This avoids idle polling but limits autonomous reconsideration of unchanged material.
- Capacity is still 100 open inquiries. Full-pool publication now waits safely rather than losing acknowledged research. Existing waiting work requires explicit recovery; future intake can create separate due work. Increasing capacity would postpone, rather than explain or repair, question-quality problems.
- Current inquiries are not expired merely because unrelated ingestion advanced a global sequence. This protects potentially valuable future patterns. It increases the importance of supported semantic settlement and selective openings.
- Completed Goal replay now distinguishes historical access from freshness for new work. The saved live-result replay after a real persisted Goal revision passes, but the revision itself was scripted. Ordinary replay also is not strictly SQL-read-only: journal insertion/row locks reject a read-only transaction even when content roots remain unchanged. Treat strict read-only retrieval as a separate unimplemented capability, not an unresolved live replay failure.

Do not remove these resource/authority controls to simulate depth. Any cadence or runtime policy change requires its own evidenced requirement and authorization.

### 8. One retained test asserts a superseded Search contract — executed failure

`tests/retrieval/test_learning_handoffs.py::test_family_budget_failure_is_explicit` expects three large original source records to throw `RetrievalBudgetExceeded` under an 8,000-character Search envelope. Current Retrieval selects bounded source candidates and records omissions; complete paging is the exhaustive read boundary. The expectation no longer matches the current documented design.

This is a real failing integration check. It is not evidence that complete source pages truncate a record, and it was not silently removed or changed in this audit. The earlier complete-read closeout says the obsolete implicit-budget expectation was removed; the current checkout still contains this one. That is an executable-contract/documentation cleanup gap.

**Smallest proposed repair:** replace the obsolete expectation with proof that bounded Search reports incomplete coverage and the existing complete-source API reconstructs all exact records under the same authorization and cutoff. Preserve mandatory context budget failures. Run this boundary's controls rather than weakening the assertion to “no exception.”

## What to simplify, and what to preserve

The intended core remains: **choose a worthwhile question → inspect evidence → explain and challenge it → explicitly decide what changed → publish safely**. Most present mechanics serve that core.

Preserve the single canonical State writer, shared inquiry store, host-owned delivery coverage, issued reference codecs, complete paging, current authorization, historical Goal reads, durable acknowledgement, idempotent publication, maintenance obligations and bounded correction/resource pauses. These are not the cause of low semantic value by themselves.

Simplify the evidenced boundaries first: direct inquiry dispositions, bookkeeping-only context updates, typed expected tool feedback, and the stale source-contract test. Treat the learned-State warrant and inquiry candidate recall as focused semantic qualifications, not permission to relax every guard. The strict nullable result schema and the large combined loop module are maintenance candidates, but this audit did not show that their size alone causes failures. Splitting files or creating generic frameworks is lower priority than completing the intended interaction.

Temporary paths were not added by this audit. Explicit standalone/evaluation APIs and historical v36/v37 receipts remain intentional consumers; they should not be deleted merely because the worker is native. Any future retirement must inventory their callers, replay artifacts and public snapshots first.

## Executed proof and remaining gaps

| Requirement | Affected paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| References/access/grounding must remain mechanical and authorized | Wire/handles, quote/assessment, State writer, inquiry review, Goal reader | Focused component and integration suites: **212 passed, one failed** across 33 selected test files. No new provider calls. | No whole-repository green claim; no broad production reliability estimate. |
| Expected corrections must complete, not just reject | Native MCP submission, reference/quote repair, material reads, inquiry lookup, ordinary/native intake | Existing provider-free positive correction/publication/replay cases passed, including actual local MCP paths. | Scripted recovery is not lower autonomous error incidence. |
| Selected histories/sources must be complete and fresh | Read callbacks, frozen Retrieval scopes, material delivery, persisted conversations | Existing multi-page/access/pause/replay tests passed; new probe completes eight exact source records and verifies read freshness rejection then success. | Global source recall and semantic completeness are not mechanically proven. |
| Host delivery bookkeeping should not create meaning work | Context persistence and inquiry lookup | Empty lookup deterministically invalidates the explanation; same prose resubmission succeeds. Saved live sequences show the two related refresh failures. | Audit only; defect not repaired. |
| Learning should express meaningful inquiry settlement independently of new learned State | Discovery/resumption, final result contract, inquiry store | Actual intake-origin resumption followed by native `no_candidate` completes and leaves the inquiry open. | Explicit answered/rejected disposition is absent; scripted reason does not establish a real answer. |
| Models should see potential matches before deciding equivalence | Inquiry ranking and broad lookup | Same-focus synthetic paraphrase is excluded; existing broad query returns it. | Actual semantic equivalence and impact on the historical pool need original-source review. |
| Inquiry capacity must not lose research | Acknowledgement, pending publication, worker explicit recovery | Full-pool, accepted-sibling, restored-capacity, current-access and replay cases passed. | No semantic triage of the 100 historical questions performed. |
| Completed Learning must survive later Goal revisions | Goal store/history reader, ordinary/native Learning completed readers | Inspected saved executed replay: real persisted v1→v2 revision, two fresh process readers, zero provider attempts, 118 table content roots unchanged during replay. | Autonomous revision quality and strict SQL-read-only retrieval remain separate. |
| Current checks must express the current read contract | Retrieval Search and complete paging | One named legacy expectation fails; current complete-read controls pass. | Test/documentation reconciliation remains undone. |
| Learning must provide founder-useful connected understanding | Full model/source/State/Goal/Inquiry flow | Inspected actual-model 18-record gate and earlier semantic diagnoses. | No new model experiment, no full-335-batch semantic replay, no validated reduction of trivial questions or broad useful-synthesis rate. |

The newly executed suites took 136.84 seconds and 74.76 seconds respectively. The first had 133 passes/one failure; the second had 79 passes. The three additional probes are scripted native-boundary observations, not additional model-quality tests. Saved live gate latency/token counters are historical evidence, not current measurements or billing estimates.

## Next steps, in order

1. Repair the small confirmed friction points and reconcile the source-read test. Require successful native correction/read/publication/replay proof, preserving budgets and authority.
2. Complete explicit inquiry settlement using the existing canonical effects. Prove that answered/disproved questions can close, and valuable unresolved patterns stay open with updated understanding.
3. Audit the historical 100 inquiries against original evidence before closing or merging anything. Separate semantic judgments from the host's mechanical execution.
4. Qualify the current core on representative frozen company cases, including a useful one-off connection, a repeated pattern, a later correction, a valuable latent hypothesis and a routine status question that should not open.
5. Change the publication warrant or candidate delivery only where that proof demonstrates a current limitation. Compare added machinery with a capable direct-agent baseline before expanding architecture.

Those are recommendations, not actions taken or fresh-call authorization. This audit added the report and derived receipts only; it removed no runtime path. Current-position/journey/decisions/TODO were not edited because no implementation, architectural adoption or explicit cleanup deferral occurred. Historical plans, failed runs and original receipts remain intact.
