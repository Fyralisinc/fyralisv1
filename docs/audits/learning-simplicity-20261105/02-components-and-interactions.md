# Current components, interactions and ownership

Code pointers below are repository-relative. The [module catalogue](modules/README.md) gives current source lines and function contracts. “Owner” means the component that decides or persists a fact, not a person assigned to maintain a file.

## 1. Current execution path

```mermaid
sequenceDiagram
  participant A as Assimilation
  participant P as PilotAutomationLoop
  participant W as BackgroundLearningWorker
  participant L as ScientificLearningLoop
  participant C as CodexCliProvider
  participant M as MCP and material delivery
  participant S as Domain stores
  participant U as Usage owner
  A->>P: Completed units and observed State
  P->>W: Explicit configured learning cycle
  W->>W: Scope lease, cohort, snapshot, profile and budget admission
  W->>L: run_pass_with_tools
  L->>L: Claim frontier, issue seeds, load or resume journal
  L->>C: Native pass callbacks and current contract
  C->>U: Begin physical invocation
  C->>M: Expose issued tools and handles
  M->>L: Prepare, read, search, explain, publish or submit
  L->>S: Fresh authority and scoped durable effect
  S-->>L: Accepted effect or actionable rejection
  L-->>M: Receipt, current context or checkpoint
  M-->>C: Model-visible result
  C->>U: Terminal output and reported usage
  C-->>L: Physical outcome, possibly failure after native effect
  L->>L: Derive pass result from durable question outcomes
  L-->>W: Native disposition and pending work
  W->>W: Preserve failure or continue eligible checkpoint; ACK coverage
```

This sequence has legitimate boundaries. The complexity is that several participants also maintain their own representations of “current question,” delivered context and completion. The simplification target is overlapping decisions and copies, not deletion of every participant.

The private Alpen controller adds source-gate, bounded exclusive allowance, historical pins, filesystem lease, status snapshots and receipts around this worker. That is operational qualification machinery, not the desired product Learning architecture. It must remain intact for current custody; its repeated full-history status work need not become a permanent product requirement.

## 2. Component responsibility ledger

| Component / code | Inputs and processing | Outputs / authoritative state | Interaction and simplification judgment |
| --- | --- | --- | --- |
| `app/compose.py` | Config, stores, providers, retrieval, principal-aware services | Wired runtime and dependency authorizers | Composition chooses concrete implementations. Keep one current wiring path; inventory alternative roots before retiring adapters. |
| `app/pilot_worker.py` | Actual configured automation and cycle limits | Intake/Learning cycle results | Calls the existing worker. It must not invent consumption from raw source reads or bypass global settings. Keep cadence outside question semantics. |
| `app/learning_worker.py` | Scope/principal, completed batch cohort, snapshot, original execution profile and pass cap | `background_learning_jobs`, covered frontiers, job disposition | Owns cohort claim, single-flight and ordinary continuation. Does not decide a claim's business truth. Full operator history and compact control state should be different projections. |
| `scientific_learning.py`: frontier/work | Observed versions, maintenance, subject opportunities, exact teaching or capability need | Frozen discovery, seeds, claimed intervals, checkpoint CAS | Owns which work is issued and acknowledged. Four questions is a cap. Preserve fair maintenance and exact residual work. |
| `scientific_learning.py`: native question | Seed, immutable initial context, current issued context and callbacks | Working context, accepted response, publication/checkpoint and question outcome | Main candidate for one coordinator. It currently combines preparation, authorization traversal, recovery, effects, prompt policy and legacy routes. |
| `learning.py` | Typed admitted proposal, observations, lifecycle and writer scope | Provider-free State/learning transition | Trusted writer/admission core. Keep semantic distinctions and current authority; reduce duplicated preprocessing around it. |
| `learning_assessment.py` | Claim, comparison cases, exact observed clauses and contribution | Assessment validation and support selections | Enforces declared evidence rules, not factual entailment. Product-policy review is separate from mechanical simplification. |
| `learning_pending.py`, `learning_work.py` | Pending intervals and competing maintenance/subject obligations | Fair selection, exact claim/subtraction | Useful backlog semantics. Do not replace with only a scalar cursor. |
| `learning_goals.py`, `app/learning_goals.py` | Goal orientation or sealed Learning input, principal and snapshot | Bounded Goal context / authorized Learning read | Orientation is not evidence; completed versus observed inputs confer different claims. Keep this boundary, simplify transport duplication. |
| `providers/codex_cli.py` | Native pass callbacks, dynamic schemas, model settings and deadline | Model conversation, tool dispatch, physical terminal outcome | Owns physical conversation, not durable research truth. Deadline work/terminal reserve and usage completion must stay inside original hard limit. |
| `providers/codex_search_mcp.py` | Authenticated local tool requests and issued question scope | Schema-validated tool responses, continuations, errors | Adapter and delivery boundary. Generic registration plus dynamic phase validation currently exposes more protocol surface than semantic actions alone. |
| `providers/learning_wire.py` | Canonical context and effect DTOs | Phase-specific schema, decode, instructions and feedback paths | Necessary mapping, but string-rewritten policy and multiple schema/admission copies are candidates for one current contract. |
| `providers/learning_handles.py` | Trusted issued canonical IDs and complete capability references | Session-scoped Q/S/O/C handles and reverse resolution | Keep host identity/version binding. Diagnostic display must not mint a reference from a rejected proposal. |
| `providers/learning_material.py` | Complete prepared records, current context, delivery history and page budget | Replace/merge/append/reuse material fields, source progress, omissions | Does presentation caching and rollback, not permission caching. Host-owned assembly can reduce model bookkeeping; required bodies/read coverage remain explicit. |
| `providers/capability_wire.py` | Capability change set and issued references | Model-visible compact schema/decoded canonical change set | Preserve semantic program/episode/support contents and stable identity; eliminate only host-derived duplication. |
| `retrieval/postgres.py` | Principal, snapshot, source locator, page identity/current access | Exact original body/metadata/page and fresh authorization | Mixed locator compatibility and repeated checks create work. Separate exact identity lookup from alias discovery only with equivalence proof. |
| `semantic_loop/object_states.py` | Observed/synthesized effects and support ancestry | Canonical entry versions, lifecycle and current visibility | Store owns temporal/lifecycle meaning. Reads do not create fresh observations. Do not merge this store with model inference merely to reduce tables. |
| `capability_store.py` | Exact versioned capability changes, source and original-input dependency | Atomic capability versions, publication receipts, fresh catalog/readback | Publication may precede question completion. Repeated graph/fingerprint reconstruction is costly; immutable plan reuse must preserve current rights and tamper detection. |
| `capabilities.py` | Program/episode models, support, completeness and relationships | Typed capability content and invariants | The product value is in bounded ability, prerequisites, providers and steps. Storage/form variants may shrink; semantic detail cannot be discarded by default. |
| `investigations.py` | Consequential unresolved question, observed basis, scope, novelty/read receipts | Durable inquiry opening/activation/settlement and provenance | Inquiry is a domain unknown, not a failed invocation. Keep equivalent-unknown reuse and explicit resolution meaning. |
| `inquiry_lookup.py`, `inquiry_view.py` | Question and visible candidate inquiries, pagination | Lookup delivery and model-facing summaries | Delivery is not equivalence or settlement. Repeated browse continuations are a protocol-cost candidate; do not auto-settle from string similarity. |
| `learning_reference_repair.py` | Rejected response, exact eligible references, frozen semantic content | Constrained reference patch and validation | Preserve explicit correction and frozen meaning. A retained draft with exact edit may replace whole-payload resubmission after migration. |
| `learning_inquiry_review.py`, `learning_inquiry_repair.py` | Inquiry novelty/basis rejection and bounded candidate context | Review/repaired evidence basis | Some paths serve older execution routes. Classify consumers before deletion; successful correction and fresh admission must survive. |
| `semantic_loop/capability_inquiries.py`, `app/capability_inquiries.py` | Exact capability need and attributed answer State | Targeted Learning pass and sealed input | Targeted frontier has different consumption rights from ordinary backlog. Keep a shared question coordinator with explicit work purpose. |
| `app/capability_requests.py` | Resolution need, proposed recipient, draft and approval/event state | Human request lifecycle and attributed answers | Model recipient choice is not permission to send a message. This is a downstream workflow, not another research result field. |
| `app/goal_reasoning.py`, `app/preparation.py` | Goal question, prepared data, pending/completed Learning | Shared Goal/Learning reasoning and preparation reuse | Current consumers justify compatibility. A separate adapter can reduce mixed phase logic; removing it requires actual Goal handoff proof. |
| `app/workflow_learning.py` | Exact verified execution teaching sources | Scoped native Learning input/result | Optional Work integration, inactive in this pilot. Isolate Learning adapter, do not delete the Work product because it is currently off. |
| `answering/service.py`, `product/ask.py`, `product/goals.py` | Saved or new question/Goal with Learning dependency | Authorized answer/assessment/next step | Current results must consume the right completed/observed contract. Full Ask/Goal internals are outside this Learning-specific audit. |
| `providers/conversation_usage.py` | Allowance, invocation identity, bytes and reported tokens | Known/unknown/in-flight charge admission | Orthogonal to research journals. Unknown is a safe hold, not a result to erase. |
| `providers/codex_transport.py` | CLI process, hard deadline, tool server and output streams | Reaped process/whole-group status, terminal events and errors | Keep verified cleanup and original exception semantics. Simplify diagnostic wrappers, not live process safety. |
| `providers/model_budget.py` | Generic `SemanticModel.deliberate` calls | Alternative budgeted adapter | It is not the current preview CLI accounting path. Do not claim current Learning is charged twice by these two modules. |
| `scripts/serve_company_preview.py::AskCalls` | Explicit allowance identity and physical call callbacks | Persisted allowance/usage receipts | Current local pilot accounting owner. Historical private ledgers are evidence, not removable cache. |
| `scripts/run_current.py` | Alternate executable root/config | Runtime invocation | Migration inventory must include this root and qualification/evaluation scripts, not just `compose_runtime`. |

## 3. Allowed integration data flow

| Edge | Allowed payload | Required check | Forbidden inference / ownership leak |
| --- | --- | --- | --- |
| Assimilation → worker | Completed batch identity, exact observed versions | Uncredited completion units, original scope/profile and fresh snapshot | Source read alone does not mean Learning consumed it. |
| Worker → research | Frozen frontier and required pending obligations | Same principal/tenant/access scope; lease; budget admission | Worker does not mark useful research complete merely to advance a cursor. |
| Observed State → question | Exact entry versions, complete statements, grounded identities and lineage | Cutoff, current visibility, issued selection | A synthesized claim, Goal prose or old inquiry note is not a new observation. |
| Retrieval → model | Authorized complete source or explicit page/omission | Current source/version/page authority | Delivery does not equal endorsement or entailment. |
| Model → explanation | Text, explicit support/contrary references and uncertainty | Issued IDs and content/coverage contract | Host must not invent semantic endorsement from every read page. Selected-support binding already automates identity plumbing. |
| Model → capability writer | Semantic change set over issued identities | Typed complete content, current input/write authority, exact version/CAS and idempotency | Publishing one capability does not settle the scientific question. |
| Model → scientific writer | Disposition, assessment/proposal or bounded unknown | Phase schema, temporal/evidence/lifecycle admission, current support | Counts or exact quotes do not prove causal independence or factual correctness. |
| Question → inquiry | Consequential resolution need and observed basis | Novelty/reuse, eligible recipients and current writer support | Tool failure does not automatically become company knowledge. |
| Inquiry → human request | Explicit need and recipient/draft | Actual workflow authority/approval | Selecting a person is not sending authority. |
| Learning → Goal/Ask | Sealed completed research or explicitly observed context | Exact input digest, principal and fresh full required dependency | Pending context cannot silently masquerade as completed research. |
| Provider → usage owner | Invocation-correlated terminal usage | Exact call identity and report contract | Accepted output cannot substitute for missing input usage. |

## 4. Persistent facts and custody

| Fact | Current authoritative store/owner | Duplicates or projections to scrutinize |
| --- | --- | --- |
| Cohort and control disposition | `background_learning_jobs`, worker | Full nested pass result in current job plus appended full recovery histories and controller copies. |
| Intake coverage | `learning_checkpoints`, `learning_batches`, loop | Worker summary cursors must derive from the actual acknowledged frontier. |
| Concurrent unresolved work | `learning_pending_work`, pending-work component | Claims and residual source intervals are not replaceable by only a summary cursor. |
| Selected research identity | `learning_seeds`, loop | Provider/MCP indexes should be views of issued seeds, not new independently mutable identities. |
| Whole-pass progress | `learning_passes`, loop | Aggregate status/outcome should derive from durable siblings; repeated copies are candidates for references. |
| Initial/current issued context | `learning_conversations`, loop, digest/CAS | `initial`, current working, prepared and delivered forms have distinct purposes; avoid retaining several complete equivalent working copies. |
| Accepted response and correction | `runs`, `attempts`, loop | Prefix/context/response material also appears in publications and sealed inputs; use exact references where contract permits. |
| Searches and read receipts | `searches`, context source/history selections | Keep read identity/coverage; reduce representation churn and redundant restore traffic. |
| Observed/learned State | `object_local_state_entry_versions`, `object_local_state_effects`, State store | No scalar job status can replace version/lifecycle/support meaning. |
| Durable unknown | `investigations`, `investigation_seed_evidence`, `investigation_opening_admissions` | Seed, inquiry and message are different records; avoid unnecessary conversion, not useful identity. |
| Capability/publication | `capability_versions`, `capability_publications`, capability store | Publication embeds original-input dependencies; repeated verification can use an immutable plan with fresh authority. |
| Physical charge/process | `ConversationBudget`, `AskCalls`, transport and saved ledgers | Separate from native effects. Preserve exact historical unknown/held states. |

Historical migrations are evidence and stay. A new read projection or reference is not permission to rewrite old receipts or backfill canonical company data.

## 5. Recovery is a product of states, not one enum

```mermaid
stateDiagram-v2
  [*] --> Issued
  Issued --> Researching: admitted physical call
  Researching --> Checkpointed: ordinary bounded yield
  Checkpointed --> Researching: fresh scope/profile/budget admission
  Researching --> Accepted: native result committed
  Researching --> PartiallyPublished: independent capability committed
  PartiallyPublished --> Researching: continue exact pending question
  Researching --> Held: fault or ambiguous boundary
  PartiallyPublished --> Held: fault or uncertain continuation
  Accepted --> NativeComplete: durable pass derivation
  NativeComplete --> [*]
```

The diagram describes native research. In parallel, a physical invocation moves from reserved → in flight → reported or unknown; process cleanup can fail after an accepted result. A usable handoff requires the appropriate native state **and** accounted physical settlement. Therefore this diagram must never be implemented as a single replacement for the usage ledger.

| Situation | Recovery owner / permitted transition | Preserve / refuse |
| --- | --- | --- |
| Ordinary `time_budget` or `question_yield` checkpoint | Native worker resumes after scope/profile/admission checks | Accepted siblings, partial context and publications; no new failure snapshot needed for every healthy yield. |
| Final effect committed, memory ACK missing | Native authorized replay/readback can acknowledge exact saved result where existing guards allow | No provider rerun or repeated publication. |
| Mistaken issued handle or review reference | Current contract returns actionable field/choice feedback; explicit bounded corrected command | Semantic contents stay explicit; diagnostics do not mint authorization. |
| Published capability, question unfinished | Read known publication, continue only unfinished semantic work | Never infer publication means research done or publish it again. |
| Process cleanup exception after result/usage | Transport proves reaped zero exit and absent whole group before treating denied signal as benign | Live/unverified group, nonzero exit and genuine authorization errors remain faults. |
| Provider failure without usage or resumable checkpoint | Inspect native effects and blockers; hold if unfinished/ambiguous | No invented checkpoint, elapsed-time availability inference, automatic model switch or unknown-charge reset. |
| Source withdrawal or changed input | Fresh authorization refuses exposure/effect/replay | Do not use an old permission cache to force completion. |
| Newer State exceeds frozen cutoff | Admission rejects unsupported temporal shape; explicit future work can address it | Do not silently rebase the current question. |

The existing033 capacity hold is the fifth kind, not ordinary bounded continuation. Making its recovery explicit is a legitimate future design problem; this audit does not authorize it or provide proof that retry is safe.
