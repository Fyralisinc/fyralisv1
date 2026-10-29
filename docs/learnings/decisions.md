# Decision record

Material behavioral and architectural choices are recorded here with stable IDs. Entries are
append-only; when a decision changes, mark its status and add a new superseding decision.

## DEC-20260809-001 — Start as a boundary-enforced modular monolith

- Status: accepted
- Context: components must remain independently changeable without paying distributed-system costs
  before the product thesis is proven.
- Decision: use one Python deployable and one PostgreSQL database, with the dependency direction
  `foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop -> workflows -> app`.
  Connectors and model providers remain adapters behind public ports.
- Rationale: this gives replaceable component boundaries and atomic transactions with the least
  operational machinery.
- Alternatives: microservices; a flat package organized by technical layer.
- Consequences: cross-component imports are checked automatically, and each stateful component owns
  its PostgreSQL schema.
- Revisit when: measured scaling or independent deployment requirements justify a process boundary.
- Evidence: `architecture/dependencies.json` and passing architecture fixtures.

## DEC-20260809-002 — Use coherent Propositions rather than mandatory atomic clauses

- Status: accepted
- Context: mandatory clause atomization would split qualifications and causal explanations, hurting
  correction and retrieval quality.
- Decision: a Proposition stores one coherent natural-language meaning and its grounded Objects.
  Clause decomposition and generated facets are deferred.
- Rationale: coherent meanings preserve the semantic unit a human would recognize and correct.
- Alternatives: one subject-predicate-object fact per Proposition; free-form documents as memory.
- Consequences: replacement asks whether two meanings answer the same semantic question; validators
  enforce structure but do not pretend to prove that semantic judgment.
- Revisit when: repeated evaluation demonstrates corrections are too broad or retrieval cannot
  recover necessary subclaims within bounded context.
- Evidence: the reviewer implementation plan and Phase 0 Proposition contracts.

## DEC-20260809-003 — Limit canonical mutation to four operations

- Status: accepted mutation vocabulary; model-batch portion superseded by DEC-20260809-015
- Context: the model needs a compact semantic action language that trusted code can validate and
  commit atomically.
- Decision: the only Memory mutations are `remember`, `support`, `replace` and `retire`. One final
  batch is an order-independent set; intermediate search is not a mutation.
- Rationale: each operation has one clear state effect, while richer reasoning remains outside the
  storage API.
- Alternatives: database-shaped model patches; a general graph-edit language.
- Consequences: a target can appear at most once per batch, final actions use only canonical
  handles, and invalid or stale actions reject the whole batch.
- Revisit when: a repeated product-shaped case cannot be expressed without abusing one of the four
  operations.
- Evidence: `src/fyralis/memory/actions.py` and its batch tests.

## DEC-20260809-004 — Separate admission Evidence from corroboration

- Status: superseded by DEC-20260809-015
- Context: provenance must distinguish Evidence required to justify a Proposition's meaning from
  later Evidence that merely supports it.
- Decision: remember/replace attach admission Evidence with semantic role `expresses`; support adds
  corroboration with role `supports`. Proposition access closure and mandatory reconciliation derive
  only from admission.
- Rationale: this prevents restricted corroboration from changing existing visibility or semantic
  identity.
- Alternatives: treat every Evidence link identically; maintain source authority scores.
- Consequences: corroborating Evidence is independently access-filtered and never substitutes for a
  missing visible admission basis.
- Revisit when: qualification exposes a case where corroboration legitimately changes the stored
  meaning and should therefore be promoted through replacement.
- Evidence: access and reference-memory tests.

## DEC-20260809-005 — Keep Phase 0 provider-free and proof-limited

- Status: accepted
- Context: model behavior would obscure structural defects before component contracts and canonical
  effects were executable.
- Decision: Phase 0 uses scripted fakes, open scenarios, oracles and an independent reference model.
  I0 claims only contract composition, boundary enforcement and reference semantics.
- Rationale: deterministic failure attribution must precede live-model qualification.
- Alternatives: begin with a real model and debug the full system simultaneously.
- Consequences: passing I0 makes no Evidence Ledger, runtime workflow, model-quality or production
  claim.
- Revisit when: not applicable; later gates deliberately add those proof classes separately.
- Evidence: `scripts/run_i0.py` output and `make check`.

## DEC-20260809-006 — Maintain repository-owned learning records

- Status: accepted
- Context: implementation knowledge, mistakes, design choices and explicit deferrals must survive
  chat boundaries and later iterations.
- Decision: maintain `learnings.md`, `decisions.md`, `journey.md` and `todo.md` under
  `docs/learnings/`. Root `AGENTS.md` makes review and meaningful closeout updates part of future
  engineering work.
- Rationale: repository-local history is visible to the user, reviewers and future agents.
- Alternatives: rely on chat history; keep one undifferentiated journal; update records only on
  request.
- Consequences: records are proactive but evidence-based; meaningless edits are explicitly avoided.
- Revisit when: the files become too noisy to locate current state or materially slow normal work.
- Evidence: user direction on 2026-08-09 and root `AGENTS.md`.

## DEC-20260809-007 — Define Evidence identity separately from payload equality

- Status: accepted
- Context: delivery replay, acknowledgement loss and changed immutable/security fields require
  different outcomes.
- Decision: Evidence identity is `(tenant, source instance, source item key, revision key)`. A stable
  payload digest covers all source-stable immutable candidate fields, including access, author,
  locator, topology, content and source timestamps. Delivery-local and database-assigned timestamps
  are excluded.
- Rationale: identical delivery returns the existing Evidence, while the same revision identity with
  a changed immutable payload fails closed instead of silently weakening provenance or access.
- Alternatives: content hash only; random Evidence identity per delivery; include observed/recorded
  timestamps in the replay digest.
- Consequences: equivalent attribute order is canonicalized, command receipts have a separate
  request digest, and canonical Evidence retains the selected SourceDescriptor version.
- Revisit when: a real connector identifies a field currently treated as source-stable that is in
  fact delivery-local or nondeterministic.
- Evidence: payload/normalization tests, duplicate/conflict tests and Evidence schema uniqueness.

## DEC-20260809-008 — Make source revision capability immutable per source instance

- Status: accepted
- Context: full snapshots, predecessor patches and immutable events have incompatible head rules.
- Decision: each SourceDescriptor declares one of three capabilities. The capability cannot change
  across descriptor versions for a source instance. Full snapshots compare total order; patches
  require the current predecessor; immutable-event items accept one revision.
- Rationale: source-specific semantics avoid treating a missing patch as a safe snapshot or a valid
  late snapshot as a branch.
- Alternatives: one universal predecessor rule; connector-specific code inside the Ledger; silently
  replace source capability on descriptor update.
- Consequences: gap/conflict Evidence is preserved with an anomaly and no semantic route; a late
  lower-order full snapshot is preserved as historical without an anomaly.
- Revisit when: a real source requires an additional explicit revision capability with testable head
  semantics.
- Evidence: pure revision classifier, database head tests and concurrency races.

## DEC-20260809-009 — Route each Evidence at most once in its append transaction

- Status: accepted
- Context: scheduling both assimilation and reconciliation for one head-advancing revision would
  create two logical semantic runs for the same observation.
- Decision: initial current Evidence emits `assimilate`; a current-head advance emits `reconcile`;
  duplicate, historical, gap and conflict dispositions emit no route. The selected route and old/new
  head identifiers enter a transactional outbox with the Evidence, and PostgreSQL allows at most one
  route row per Evidence.
- Rationale: consumers receive one unambiguous semantic responsibility, recoverable after restart.
- Alternatives: emit generic Evidence events and let consumers compete; insert separate assimilation
  and reconciliation jobs; publish outside the transaction.
- Consequences: reconciliation is responsible for assimilating new revision content; outbox claims
  use leases and can be recovered after worker loss.
- Revisit when: an additional consumer needs Evidence notifications; add a separate non-semantic
  event family rather than weakening exclusive semantic routing.
- Evidence: outbox constraints, I1, duplicate/late tests and lease-recovery test.

## DEC-20260809-010 — Guarantee one canonical effect, not one physical attempt

- Status: accepted
- Context: retries, concurrent deliveries and lost acknowledgements can repeat physical calls to the
  Ledger, while the canonical result must remain singular.
- Decision: serialize a command by tenant and command ID, persist an append receipt with request
  digest and exact result, and return it on identical replay. A changed command payload conflicts.
  Independently, identical source revision delivery returns the existing Evidence with no route.
- Rationale: this is implementable entirely within PostgreSQL and does not overclaim transport-level
  exactly-once delivery.
- Alternatives: assume callers never retry; create new Evidence on every attempt; claim a physical
  exactly-once guarantee.
- Consequences: concurrent same-command calls create one Evidence, one route and one receipt, while
  different commands delivering the same revision create no duplicate canonical effect.
- Revisit when: external providers expose stronger idempotency/status APIs that can safely reduce
  physical retry ambiguity.
- Evidence: receipt recovery, concurrent command and duplicate delivery tests.

## DEC-20260809-011 — Treat source references as identity and names as candidates

- Status: accepted
- Context: different company entities can legitimately share a display name or alias, while a
  connector's stable source reference identifies one source object exactly.
- Decision: exact `(tenant, source instance, namespace, value)` references resolve one Object and
  take precedence. Canonical names and aliases are normalized lookup keys but are not globally
  unique; zero matches are unresolved and multiple matches are ambiguous.
- Rationale: silently merging same-name entities corrupts every later Proposition and correction.
- Alternatives: tenant-global unique names; choose the first alias match; create an Object whenever
  lookup fails.
- Consequences: registration may reuse an existing exact source identity, changed source-identity
  payloads conflict, and uncertainty remains explicit for later review.
- Revisit when: a real source proves that its proposed reference namespace is not stable enough to
  carry exact identity.
- Evidence: Object schema uniqueness, source-reference race tests and I2 ambiguity proof.

## DEC-20260809-012 — Separate immutable binding decisions from current selection

- Status: accepted
- Context: identity corrections must preserve what the system previously believed while ensuring
  that readers see at most one current binding for an Evidence mention.
- Decision: every binding attempt creates an append-only decision. A separately owned current row
  selects the active decision and can advance only from an explicitly expected predecessor.
- Rationale: one table should not be forced to provide both immutable history and mutable current
  state semantics.
- Alternatives: update bindings in place; mark historical rows mutable with an `is_current` flag;
  permit several current candidates and choose at read time.
- Consequences: unchanged replay returns the current decision, correction creates a successor, and
  concurrent stale correction fails instead of overwriting a newer decision.
- Revisit when: binding correction becomes part of Phase 7 reconciliation and needs a richer
  reviewed or rejected lifecycle.
- Evidence: append-only correction, expected-current, concurrency and fault-matrix tests.
- Phase 7 review outcome (2026-08-10): the selected-decision chain remained sufficient. The
  correction event now schedules semantic impact through DEC-20260810-023; no reviewed/rejected
  state was added to canonical binding history.

## DEC-20260809-013 — Give identity definitions and Evidence bindings separate clocks

- Status: accepted
- Context: aliases, source references and Object definitions change resolution meaning, but each
  ordinary Evidence binding must not invalidate every in-flight run for a busy tenant.
- Decision: identity-definition mutations advance the tenant Object Registry version. Binding
  decisions advance a separate tenant binding sequence and record the Object Registry version they
  used.
- Rationale: the two state families have different consistency and liveness requirements.
- Alternatives: one global Object version for every row; no binding watermark; hold a database
  transaction across downstream reasoning.
- Consequences: a run can freeze both cutoffs, reject relevant identity drift and still permit
  unrelated binding progress.
- Revisit when: Phase 4 retrieval proves a narrower per-Object version is necessary for concurrency.
- Evidence: migration clocks, binding records and no-registry-advance binding tests.

## DEC-20260809-014 — Keep v1 grounding deterministic and conservative

- Status: accepted
- Context: generated meaning must attach only Objects actually grounded in its text; copying target
  Objects during replacement or resolving pronouns without context would manufacture continuity.
- Decision: Phase 2 grounding considers access-visible candidates, accepts longest non-overlapping
  exact names/aliases and returns unresolved for pronoun-only references. It never inherits Objects
  from a previous Proposition merely because that Proposition is a mutation target.
- Rationale: false identity is more damaging than an explicit unresolved result at this stage.
- Alternatives: fuzzy or embedding matching; pronoun heuristics; blind target-Object inheritance.
- Consequences: contextual and model-assisted creation remains deferred, while later workflows must
  handle unresolved and ambiguous outcomes explicitly.
- Revisit when: identity evaluation demonstrates a safe contextual resolver with measured precision.
- Evidence: grounding unit tests, no-blind-inheritance test and I2.

## DEC-20260809-015 — Structure model lifecycle actions, not model understanding

- Status: accepted
- Context: the revision 2 provider contract required the model to emit Proposition `kind`,
  perspective, Object arrays, Evidence arrays and a nested `MemoryActionBatch`. Those fields
  duplicated meaning already expressed in natural language, could disagree with it, exposed storage
  structure to the model and made the model responsible for runtime batching.
- Decision: the provider-visible semantic interface is `search(question)`, `remember(statement)`,
  `replace(target, statement)`, `support(target, evidence_or_evidence_list)`,
  `retire(target, reason)`,
  `no_change(reason)` and `abstain(reason)`, plus typed Answer in answer mode. Statements and
  retirement reasons contain reserved citations to issued Evidence handles. Targets and explicit
  support Evidence are opaque issued handles; canonical IDs never enter the model protocol.
  Canonical Proposition v1 stores clean natural-language meaning without required `kind` or
  perspective fields. Trusted admission escapes source-text citation lookalikes, extracts and
  validates model citations, strips markers, grounds Objects, derives Evidence role and access,
  binds IDs and current target versions, and creates an internal atomic edit batch. `remember` and
  `replace` derive `basis`; `support` derives `corroborates`. Search executes before edit buffering;
  the runtime, not the model, owns final batching and one-transaction commit.
- Rationale: lifecycle choice and belief wording are irreducibly semantic, while identity,
  provenance mechanics, access, canonical record shape and atomicity are deterministic system
  responsibilities. This avoids both a second semantic compiler over free prose and a model-authored
  database mutation object.
- Alternatives: retain the revision 2 structured Proposition/action schema; let the model describe
  all desired memory changes in one paragraph; infer lifecycle operations deterministically.
- Consequences: the Phase 0 model-facing contracts, API snapshot, reference model, oracles and
  scripted provider must migrate before Phase 3 and I0-I2 must be rerun. Evidence and Object runtime
  proofs remain narrow and valid unless the migration exposes a regression. Perspective, modality,
  causality, confidence and temporal scope remain in Proposition meaning; any later structured
  versions are rebuildable retrieval aids rather than admission authority.
- Revisit when: repeated evaluated cases show that the simple lifecycle tools cannot express a
  necessary semantic effect, or deterministic grounding/citation binding cannot safely admit the
  model-authored language.
- Evidence: user-approved natural-language-memory-edit boundary on 2026-08-09, revision 3 of the
  authoritative reviewer implementation plan, provider-tool schema tests, public API snapshot and
  the passing I0-I2 revision 3 regression.

## DEC-20260809-016 — Derive current Memory from append-only lifecycle records

- Status: accepted
- Context: mutable truth/current flags would erase why understanding changed and could accidentally
  resurrect a predecessor after its successor was retired.
- Decision: Proposition meaning and creation basis are immutable. `support` appends corroboration;
  `replace` creates a new Proposition plus one unique `supersedes` edge; `retire` appends a reason
  and its Evidence. A mutable target version provides optimistic concurrency, but currentness is
  derived from the absence of both a successor edge and retirement at the requested cutoff.
- Rationale: history remains auditable while one database constraint and sorted target locks enforce
  a single winning lifecycle transition.
- Alternatives: update Proposition meaning in place; maintain `is_current`; treat a history chain
  as a stack that falls back after retirement.
- Consequences: retiring a successor never revives its predecessor, same-meaning replacement is
  legal when it explicitly replaces its target with a new basis, and reads can reconstruct prior
  current state without rewriting history.
- Revisit when: evaluated longitudinal cases require a canonical relationship beyond supersession.
- Evidence: Memory migration, lifecycle/as-of tests, concurrent-successor test and I3/I4.

## DEC-20260809-017 — Recheck exact binding selections at Memory commit

- Status: accepted
- Context: an Object definition change can invalidate all generated grounding, while an
  Evidence/Object binding correction should invalidate only a run that used that selected binding.
  Ordinary unrelated binding traffic must not stale every in-flight semantic run.
- Decision: trusted admission freezes the tenant Object Registry version and the IDs of the current
  Evidence/Object binding selections actually used by the run. The Memory transaction takes the
  Object Registry shared lock, checks version equality, locks those current binding rows in sorted
  order and fails closed if any selected ID is no longer current.
- Rationale: this preserves the Phase 2 separation between identity-definition and binding clocks
  while closing the admission-to-commit race for relevant decisions.
- Alternatives: use only the Object Registry version; compare the global binding watermark; hold a
  database transaction across model latency.
- Consequences: Object definition drift and relevant corrections reject the entire bound batch;
  later unrelated bindings do not.
- Revisit when: Retrieval introduces a narrower immutable snapshot contract that can replace the
  current admission context without weakening stale-decision detection.
- Evidence: binding-drift and Object-drift tests, Memory run digest and I4.

## DEC-20260810-018 — Add a dormant Codex CLI provider before live qualification

- Status: accepted
- Context: scripted providers can prove known protocol and system failure classes but cannot
  faithfully predict the behavioral distribution or unknown edge cases of a current real model.
  Waiting until Phase 9 for the first real-model contact would make late interface repairs more
  likely.
- Decision: provide an opt-in `SemanticModel` adapter backed by non-interactive `codex exec`. Each
  call uses an ephemeral empty workspace, ignores user/project rules, disables shell, app,
  multi-agent and web tools, uses read-only sandboxing, requests a schema-constrained final response
  and validates it again through `SemanticTurnResponse`. The adapter is not selected in application
  composition and no live call is authorized by its existence. After I6, an explicitly authorized
  capped probe over open synthetic cases may discover real-model failures; every observed failure
  becomes a deterministic scripted regression. Formal frozen/sealed qualification remains I11.
- Rationale: the fake provider should make known behavior reproducible, while a small early live
  probe discovers behavior the team did not know to fake. Isolation and trusted admission keep the
  probe from gaining canonical or production authority.
- Alternatives: wait until I11 for all real-model contact; attempt to make the scripted provider
  statistically imitate a live model; compose the CLI provider immediately.
- Consequences: the transport can be exercised later without redesigning provider boundaries, but
  model calls still require explicit authorization, fixed model/configuration, call limits and
  open-data scope. Adapter tests prove command construction, strict parsing and fail-closed
  transport behavior only, not authentication, live-model quality or end-to-end semantics.
- Revisit when: I6 is complete and the first capped probe manifest is approved, or Codex CLI
  transport semantics require a versioned compatibility change.
- Evidence: Codex CLI adapter tests, installed CLI flag validation and the 2026-08-10 plan amendment.

## DEC-20260810-019 — Make canonical snapshot retrieval the v1 correctness path

- Status: accepted
- Context: Phase 4 needs deterministic context over canonical Evidence, Object identity/bindings and
  current/history Memory without creating a second semantic store or holding a database transaction
  during later model work. Reconciliation coverage is workflow-owned state but must be visible in
  the same model-facing context.
- Decision: Retrieval freezes tenant Evidence, semantic, Object Registry and binding cutoffs plus the
  access-policy version and exact principal/access-scope digest, then reads the owning canonical
  PostgreSQL tables at those cutoffs. Access filtering precedes ranking. One deterministic ensemble
  combines direct targets, provenance,
  Object intersection, lexical overlap, source locality, recency and successor history; complete
  visible records are rehydrated behind opaque scope-local handles. Optional search backends return
  candidate canonical IDs only and stale/unavailable candidates produce an explicit canonical
  fallback limitation. Reconciliation state enters through `ReconciliationCoverageInput`; Retrieval
  never imports or queries workflow implementations.
- Rationale: canonical reads establish a deletion-safe correctness baseline and make ranking failure
  attributable without admitting projections as truth. Typed coverage input preserves dependency
  direction while still allowing one closed ContextBundle.
- Alternatives: read mutable current tables without row cutoffs; make a projection/vector index
  mandatory; let Retrieval query workflow tables; return partial database rows and resolve their
  dependencies later.
- Consequences: Object and Memory lifecycle writers stamp owning cutoff versions; Search remains
  pinned to the bootstrap snapshot and exact access view; result/character budgets preserve
  Proposition provenance and lifecycle closure; derived acceleration can be removed without
  deleting company memory. Legacy cutoff migration backfills are deliberately conservative where
  old transition time is not exactly recoverable.
- Revisit when: measured retrieval quality or scale justifies a derived candidate backend, or Phase
  7 needs a richer retrieval-owned reconciliation coverage input. Neither case may weaken canonical
  rehydration or reverse workflow ownership.
- Evidence: Phase 4 migrations, `PostgresRetrieval`, retrieval conformance tests and I5.

## DEC-20260810-021 — Keep capped live CLI discovery outside canonical admission

- Status: accepted
- Context: the user explicitly authorized live calls while the Phase 5 closeout was landing in the
  shared worktree. The provider needed to prove that it could reach the requested model and satisfy
  its response contract without confusing that proof with the provider-free I6 gate.
- Decision: default `CodexCliConfig` to `gpt-5.6-sol` and `medium`; permit a fixed open-synthetic
  transport/schema smoke with no canonical writes or application selection. Generate a strict
  structured-output schema by requiring every property at every object node, then validate the
  returned JSON through `SemanticTurnResponse`. Treat the fixed three-case run as the first capped
  discovery probe only after the same current checkout passes I6; keep formal qualification at I11.
- Rationale: authentication, model selection and protocol compatibility can be proven without
  pretending the unfinished runtime can attribute semantic failures. A real response also catches
  provider-contract mismatches that a fake process runner cannot expose.
- Alternatives: postpone every inference call until I6; treat this smoke as the post-I6 probe; fall
  back to another model after the first failure; bypass strict structured outputs.
- Consequences: the provider's configured model/effort and three representative response shapes are
  live-proven, but no Semantic Loop, repair, Search, canonical admission or model-quality claim
  follows. Codex CLI `0.147.0` and Code Mode are current transport compatibility requirements for
  this lane; shell, apps, multi-agent and web stay disabled.
- Revisit when: Codex CLI transport semantics change, a new model/configuration is explicitly
  selected or I11 defines the frozen qualification lane.
- Evidence: provider tests and `artifacts/providers/codex-cli-smoke-20260810-strict-schema.json`.

## DEC-20260810-020 — Journal the provider boundary and replay only exact strict receipts

- Status: accepted
- Context: Phase 5 uses stateless provider calls around immediate Search and deferred Memory edits.
  A process can fail before a call, while it is externally executing, after a strict response, or
  after the canonical Memory transaction. Those states permit different safe recovery behavior.
- Decision: bind each semantic run to exact context/configuration digests, serialize coordinators
  with a session-level per-run claim, and journal every provider attempt as inflight before
  invocation. Persist the strict `SemanticTurnResponse` and its digest only after return; never
  persist prompt/context bodies or private reasoning. On restart, compare the reconstructed trusted
  turn digest with the recorded request, replay completed strict responses to rebuild Search/buffer
  state, and rely on Memory run idempotency if completion had already committed. An orphaned
  inflight provider attempt terminates retryably as indeterminate and is not silently invoked again.
  Search is immediate and pre-buffer only; lifecycle calls are deferred until one explicit
  completion produces one bound Memory batch.
- Rationale: external call delivery cannot be made transactional with PostgreSQL, while canonical
  Memory effects can be made idempotent. Recording the uncertainty boundary prevents hidden retry
  behavior and makes every safe recovery path explicit.
- Alternatives: retry every missing provider acknowledgement; persist full prompts and context;
  keep an in-memory provider conversation; apply each lifecycle call immediately.
- Consequences: a provider crash can require a new semantic run rather than continuing the old one;
  completed strict outputs remain recoverable without source-body retention; changing trusted turn
  construction without a matching version/restart strategy fails closed; partial Memory buffers
  never become canonical state.
- Revisit when: a provider offers its own durable idempotency key with independently verified
  delivery semantics, or Phase 6 workflow recovery needs an explicit operator retry transition.
- Evidence: semantic run journal migration, `PostgresRunJournal`, scripted recovery/fault tests and
  I6.

## DEC-20260810-022 — Persist assimilation attempts before acknowledging routed Evidence

- Status: accepted
- Context: one initial Evidence route can cross Retrieval, a non-transactional model boundary,
  canonical Memory, workflow status and Evidence acknowledgement. A crash can occur after any of
  those boundaries. Rebootstrapping the same semantic run at the latest cutoff is unsafe because a
  prior Memory commit or unrelated canonical progress changes the ContextBundle digest; repeatedly
  leasing reconciliation work through an assimilation-only worker is also unsafe.
- Decision: claim Evidence outbox entries by semantic route and let the Phase 6 worker claim only
  `ASSIMILATE`. Bind the immutable event, Principal and execution config to one durable job. Give
  every retry generation a distinct semantic run ID and persist its exact content-free
  `RetrievalSnapshot`; crash recovery rehydrates at that snapshot, while an explicit retryable
  Memory conflict starts a new attempt and fresh snapshot. Persist complete/failed workflow state
  before acknowledging the Evidence event. A terminal redelivery only acknowledges and never
  repeats Semantic or Memory work.
- Rationale: this ordering gives each crash gap one deterministic recovery action without copying
  source/context bodies into workflow storage or pretending the separate components share a
  transaction.
- Alternatives: acknowledge before semantic work; store the entire ContextBundle; bootstrap at the
  latest state under the same run ID; retry every failure in place; let one worker claim both route
  kinds.
- Consequences: canonical Memory is visible before acknowledgement; outbox lease expiry drives
  recovery; retryable failures deliberately wait for redelivery and receive a new run; job status
  is operational receipt state rather than canonical company truth. Object binding remains the
  explicit preceding workflow step, and Phase 7 retains ownership of reconciliation routes.
- Revisit when: measured processing latency requires lease renewal/heartbeats, provider-native
  durable idempotency changes the semantic recovery boundary, or Phase 7 needs shared generic
  worker infrastructure without weakening route ownership.
- Evidence: assimilation migration/store/worker, exact-snapshot bootstrap, crash/stale-target tests
  and I7.
- Phase 7 review outcome (2026-08-10): reconciliation reuses the exact-snapshot/replay principle but
  keeps subject coalescing and target accounts in its own store. No generic worker abstraction was
  introduced because the two ownership/state machines remain materially different.

## DEC-20260810-023 — Make reconciliation scope operational and mutation authority target-exact

- Status: accepted
- Context: source revisions, binding corrections and Object merges can invalidate several current
  semantic descendants over time. The workflow must expose incomplete repair honestly, coalesce a
  newer correction and recover across model/Memory/workflow crash gaps without becoming a second
  semantic writer or allowing coverage metadata to authorize extra mutations.
- Decision: persist one coalesced scope per tenant/typed correction subject, one immutable trigger
  receipt per routed event, latest-generation target accounts and per-target attempt/snapshot
  receipts. Source and binding impact includes only Propositions whose formation basis cites the
  affected Evidence, then follows immutable history to a current descendant; Object merge impact
  starts from current source-Object associations. Re-pend previously affected subject roots in a
  newer generation—even if an earlier generation settled `no_change`—because their formation basis
  may still name a revision older than the immediately superseded head.
  Bootstrap one exact current target per attempt through normal Retrieval and the Semantic Loop.
  Treat pending coverage as qualification/context input only: in reconciliation mode the explicit
  direct-target request is the sole mutation authority. Settle only a canonical write or explicit
  `no_change`; abstain, unresolved and failed outcomes remain incomplete. A scope is complete only
  when every mandatory target for its latest generation is settled.
- Rationale: operational status must describe canonical repair without replacing canonical truth or
  broadening write authority. Formation basis is the narrow dependency signal available in v1;
  corroboration adjacency alone does not justify semantic work. Per-target snapshots reuse the
  existing journal and Memory idempotency at crash boundaries.
- Alternatives: mutate every Proposition linked to revised Evidence; let coverage pending IDs become
  direct targets; rewrite Proposition rows from the scheduler; mark abstain as reviewed/settled;
  create a new scope that drops unfinished targets for every newer event.
- Consequences: target processing is deliberately one-at-a-time and paging remains unnecessary
  until measured budgets require batching; a generation can retain historical attempts; incomplete
  repair remains visible to later QA. A correction arriving after an older canonical write may
  create an intermediate immutable semantic predecessor, but latest-generation work must still
  settle the current descendant.
- Revisit when: measured target volume requires paged scheduling, basis roles prove too coarse for
  evaluated correction quality, or Phase 8 needs a multi-scope aggregate coverage contract. None may
  let operational coverage grant semantic mutation authority.
- Evidence: reconciliation schema/store/worker, exact-target multi-target regression, source,
  coalescing, crash and incomplete-coverage biographies, and I8.

## DEC-20260810-024 — Represent Object merges as append-only lineage plus semantic reconciliation

- Status: accepted
- Context: an explicit correction can establish that two Object records denote one persistent
  thing. Rewriting former Object IDs in bindings or Propositions would erase historical receipts;
  leaving all future resolution on the former ID would keep identity fragmented.
- Decision: append one immutable `source_object_id -> target_object_id` merge record, require the
  source to be unmerged and the target to be a current same-kind representative, permit acyclic
  chains and map future exact name/source-reference/binding resolution to the terminal
  representative. Preserve primitive Object rows and every binding decision. Emit an Object merge
  event and let Reconciliation select current source-linked Propositions; only normal Semantic Loop
  replacement may change their Object association or meaning.
- Rationale: lineage preserves why older Evidence and Memory used the former identity while giving
  new work one current representative. Routing semantic change through the existing writer retains
  citation, grounding, version and lifecycle safeguards.
- Alternatives: destructive foreign-key rewrites; mutable canonical Object ID pointers without
  lineage; alias-only merging; direct scheduler updates to Proposition Object links.
- Consequences: historical Objects remain readable, their operational version can reflect a merge,
  and representative lookup traverses a bounded-by-data chain with cycle rejection. A merge can
  temporarily leave related current Memory pending until reconciliation settles; QA must qualify
  that interval through coverage.
- Revisit when: measured chain depth requires a rebuildable representative projection, Object-kind
  correction needs a separate authorized transition, or evaluated use cases need reversible split
  semantics.
- Evidence: Object merge migration/API/fault matrix, representative resolution and two-hop merge
  reconciliation biography, and I8.

## DEC-20260810-025 — Account for every source head and freeze reconciliation execution identity

- Status: accepted
- Context: the first I8 implementation could complete a source transition without showing its newest
  head to Semantic when the direct set was empty, could omit an oversized direct lineage under a
  soft Retrieval budget, and recorded Principal/configuration digests without enforcing them. A
  retired lineage also short-circuited before the new revision could form replacement current
  Memory.
- Decision: every source revision must be semantically considered exactly once per latest
  generation. A target attempt supplies that consideration when a carried direct root exists; when
  the direct set is empty, persist a separate newest-head admission unit with its own lease, attempt,
  frozen snapshot and outcome. Re-target a carried root to its current successor or latest retired
  record. Retrieval must return the one requested direct target with its complete visible lineage or
  fail the attempt as `mandatory_target_too_large`; the worker independently resolves the returned
  direct handle to the expected canonical ID/version. Hash the Principal and effective Semantic plus
  workflow-retry configuration at scheduling and require exact equality before creating an attempt.
- Rationale: exclusive `RECONCILE` routing must not lose ordinary assimilation of a new head, and an
  operational completion receipt is sound only if every mandatory unit actually ran under the
  authority/configuration that created it. Budget truncation can qualify optional context but cannot
  silently erase write authority.
- Alternatives: restore dual assimilation/reconciliation routing; treat a missing target as ordinary
  truncation; auto-settle retired roots; trust same-tenant workers regardless of compartments or
  configuration; introduce general paging before a measured one-target regression requires it.
- Consequences: corroboration-only revisions still have zero direct mutation targets but now incur
  one bounded admission call; they may return explicit `no_change`. Oversized single lineages remain
  visibly incomplete for operator action instead of settling falsely. Paging remains deferred until
  measured cases justify it.
- Revisit when: repeated zero-target admission cost justifies a deterministic trusted classifier,
  measured mandatory lineages require paging, or policy rotation needs an explicit authorized
  rescheduling transition rather than exact execution rejection.
- Evidence: source-admission migration/state machine, approved-retracted-approved biography,
  21-Proposition fail-closed regression, Principal/configuration drift tests and requalified I8.

## DEC-20260810-026 — Permit a disposable live core-loop assay before grounded QA

- Status: accepted
- Context: transport-only live calls had proved schema compatibility, while I8 had proved the full
  formation/correction workflow only with a scripted provider. Before starting Phase 8, the user
  explicitly requested evidence that a real provider can drive that canonical core loop.
- Decision: permit one fixed open-synthetic assay through the dormant Codex CLI adapter and a
  disposable PostgreSQL database after the same harness passes provider-free. Freeze
  `gpt-5.6-sol`/`medium`, disable Search, allow at most three semantic calls and one repair per
  formation/reconciliation run, cap the whole assay at six physical calls and perform no transport
  retry. Require durable Evidence, exact reconciliation targeting, Trusted Admission, governed
  Memory commits, one current successor, immutable history and complete coverage for success. Do
  not select the adapter in application composition or treat this assay as I11 qualification.
- Rationale: the canonical database result distinguishes a working core loop from a model that
  merely emits contract-shaped JSON, while scripted preflight and a hard call ceiling preserve
  failure attribution and cost control.
- Alternatives: treat the transport smoke as end-to-end evidence; wait until Phase 9 for any live
  canonical assay; select the live provider in normal application composition; run a broad or
  uncapped benchmark before grounded QA exists.
- Consequences: the exact disposable formation/correction path is live-proven once, but model
  quality, grounded answers, repeatability, sealed evaluation, deployment and production remain
  unproven. Future live runs still require explicit authority and a new receipt.
- Revisit when: Phase 9 freezes I11 model/prompt/corpus qualification or a behavior-affecting change
  invalidates the recorded runtime-tree digest.
- Evidence: `scripts/run_real_core_loop.py`, provider-free preflight receipt and
  `artifacts/providers/codex-cli-core-loop-20260810.json`.

## DEC-20260810-027 — Use one coherent 25-signal biography for live failure discovery

- Status: accepted
- Context: the two-signal live core loop proved one simple formation/correction path but could not
  show where model language, lifecycle choice and trusted admission break under longitudinal
  company context. The user explicitly requested 25 diverse signals that remain coherent within
  one company and an honest strengths/weaknesses assessment.
- Decision: freeze the Northstar Systems 25-signal manifest and exact effect/current-slot oracle;
  require the identical provider-free scenario to pass before live execution. Select
  `gpt-5.6-sol`/medium through the dormant Codex CLI adapter, disable Search and transport retries,
  retain one repair per semantic run, cap the entire run at 80 physical calls and use only a
  disposable PostgreSQL database. Score raw planned effects, admitted canonical effects and final
  semantic slots separately. Preserve rubric-sensitive alternatives rather than relabeling the
  frozen oracle after seeing results.
- Rationale: one longitudinal company exposes cross-signal correction, perspective and
  decomposition behavior that isolated cases cannot, while separate scoring identifies whether a
  miss belongs to the model, trusted boundary or workflow.
- Alternatives: run 25 unrelated microcases; count schema-valid JSON as success; accept every
  semantically plausible alternative post hoc; skip provider-free preflight; treat this exploratory
  corpus as I11 qualification.
- Consequences: the run gives actionable discovery evidence on exact bytes but no statistical
  repeatability or production claim. Five exact-signal misses become deterministic regression
  candidates before another live expansion; the existing provider remains unselected.
- Revisit when: behavior-affecting prompt/grounding/lifecycle bytes change and affected provider-free
  regressions pass, or Phase 9 freezes a larger repeated and adjudicated qualification manifest.
- Evidence: `scripts/run_25_signal_assay.py`, the v6 provider-free receipt, the live receipt and
  `docs/learnings/northstar-25-live-assay-20260810.md`.

## DEC-20260810-028 — Preserve dependency and oracle disputes in the complex live extension

- Status: accepted
- Context: after the 25-signal assay, the user requested ten more complex cases. Denser signals can
  require several independently varying edits and later cases can depend on predecessors formed by
  earlier live behavior, so one aggregate score can conflate model choice, protocol budget,
  evaluator granularity and causal cascades.
- Decision: freeze a separate ten-signal Northstar Orion biography and exact oracle before live
  execution; require matching provider-free runtime/manifest proof, use `gpt-5.6-sol`/medium with no
  Search or transport retry, and cap the run at 36 physical calls. Retain the saved oracle score
  even when live behavior exposes a plausible alternate granularity. Record workflow-level errors
  and classify a downstream revision as a cascade when its required predecessor did not become
  canonical; do not count such a case as independent evidence about target correction quality.
- Rationale: preserving the frozen score prevents post-hoc relabeling, while dependency-aware
  analysis prevents an upstream no-write from masquerading as several independent model failures.
  A contract-perfect preflight proves executable consistency, not that human semantic adjudication
  is unquestionably correct.
- Alternatives: rewrite the oracle after seeing the live split; run ten unrelated stateless
  prompts; count every downstream miss independently; increase budgets silently during the run; or
  treat the extension as formal qualification.
- Consequences: the strict 5/10 result remains comparable to its frozen manifest, but the closeout
  separately identifies the call-budget/granularity root, retired-target failure and grounding
  failures. The adapter remains dormant and unselected; the run does not advance I9-I11.
- Revisit when: the completion/call protocol changes, the signal-1 granularity is adjudicated for a
  future qualification corpus, or Phase 9 introduces explicit dependency-aware scoring.
- Evidence: `scripts/run_complex_10_assay.py`, both complex-10 receipts and
  `docs/learnings/northstar-complex-10-live-assay-20260810.md`.

## DEC-20260810-029 — Keep embedding similarity derived, pinned and retrieval-owned

- Status: accepted
- Context: exact lexical and Object retrieval cannot cheaply recover a Proposition expressed with
  different words. Adding vectors to the canonical Proposition would mix provider-derived bytes
  with durable company meaning, while an unpinned mutable ANN index could change workflow replay.
- Decision: store 512-dimensional Proposition-meaning vectors only in the Retrieval schema behind
  `CandidateSearchBackend`. Freeze one model configuration per immutable generation and pin its ID,
  model digest, dimensions and indexed semantic cutoff in `RetrievalSnapshot`. Build the next
  generation by copying unchanged vectors and embedding only new Proposition meanings. Apply
  tenant/access/currentness/requested-Object predicates in the ANN query before the bounded limit,
  preserve candidate rank in ensemble scoring and canonically rehydrate every returned ID.
- Rationale: embedding once makes query-time semantic recall one query embedding plus a local HNSW
  lookup; fixed dimensions keep the first schema and index simple. Immutable generation pins make
  approximate-index replay stable, and canonical rehydration keeps derived similarity outside the
  authority boundary.
- Alternatives: put an embedding field on `memory.propositions`; use an external vector database;
  scan every Proposition and embed it per query; mutate an active HNSW generation; support several
  dimensions/models in one initial index; or trust vector-store documents as answer context.
- Consequences: a new model or new Proposition set needs a building generation and activation;
  copied vectors consume derived storage but avoid repeated embedding cost. A stale generation is
  omitted before issuing a fresh snapshot; loss of an already-pinned generation fails closed.
  Provider selection, live-quality evaluation, worker scheduling and retired-generation cleanup
  remain outside this decision.
- Revisit when: benchmarked recall requires a different dimension/model, retained generations cause
  material storage pressure, or measured indexing latency justifies incremental segment machinery.
- Evidence: retrieval embedding migration, `PostgresEmbeddingIndex`, ranked candidate contracts and
  provider-free PostgreSQL embedding-path tests.

## DEC-20260810-030 — Keep frozen action scores separate from set-level semantic adjudication

- Status: accepted
- Context: the 20-signal complex live assay frequently preserved the complete intended meaning in
  two independently correct Propositions where the frozen oracle expected one coherent
  Proposition. Target-exact reconciliation then legitimately produced `replace + support` instead
  of one `replace`. Literal, per-Proposition final-slot matchers both rejected jointly complete
  commercial state and accepted an incident slot without checking forbidden text elsewhere in
  current Memory. Strict action and slot scores therefore mixed lifecycle legality, semantic
  coverage, Proposition granularity, normalization and matcher behavior.
- Decision: retain every predeclared exact action/canonical score unchanged, but do not use it alone
  as live semantic-quality authority. Future complex evaluation must separately report exact
  governed actions, authoritative canonical deltas, set-level required/forbidden meaning coverage,
  clean current-state normalization and actual prerequisite-state availability. Acceptable
  Proposition granularities and local-versus-global forbidden rules must be declared before live
  execution. A strict dependency failure is not called a causal cascade unless the required
  canonical state was actually absent.
- Rationale: post-hoc relabeling destroys comparability, while representation-blind exact scoring
  penalizes valid correction precision and can miss cross-Proposition contamination. Keeping both
  views preserves the frozen experiment and produces actionable causal evidence.
- Alternatives: count only exact action bags; replace the frozen oracle after seeing live output;
  score only final prose topics; force mandatory clause granularity into canonical Memory; or treat
  every strict prerequisite miss as proof that downstream targets were absent.
- Consequences: the complex-20 run remains a strict 9/20 action and 10/20 canonical-effect result,
  while its reviewer report separately identifies content-equivalent splits, one true missing
  final topic, history-laden successors and one actual zero-target recovery. Formal qualification
  needs an adjudicated set-aware evaluator before sealed thresholds are meaningful.
- Revisit when: Phase 9 freezes its qualification corpus/evaluator, or a simpler governed-effect
  representation proves it can capture alternative granularities without semantic heuristics in
  canonical admission.
- Evidence: `scripts/run_complex_20_assay.py`, both authoritative complex-20 receipts and
  `docs/learnings/northstar-complex-20-live-assay-20260810.md`.

## DEC-20260810-031 — Finalize one complete semantic transaction and derive `same_as` provenance

- Status: accepted
- Context: the three live assays showed safe canonical admission but repeatedly lost correct work
  because each lifecycle action and a separate completion marker consumed the same three-call
  budget. Model-facing `support(target, evidence)` also required the model to choose whether
  repeated meaning was source persistence or independent corroboration.
- Decision: one provider response closes a complete 1..16-action semantic draft; no `completed`
  response or cross-turn edit buffer exists. Search rounds and initial-plus-repair finalization
  attempts are independently bounded. Replace model-facing `support` with `same_as(target)` and use
  the issued trigger/source lineage deterministically: same-source persistence creates a
  same-meaning successor with new immutable basis, while independent confirmation uses the
  existing canonical Support edit.
- Rationale: semantic width should follow source meaning, not provider-turn count, and provenance
  policy is deterministic runtime work rather than model reasoning. Existing immutable basis,
  supersession, corroboration and access rules already represent both effects.
- Alternatives: raise the global call budget; retain a separate completion call; let the model
  choose support versus same-source refresh; mutate basis in place; add a current-basis view or a
  new canonical assertion primitive.
- Consequences: one invalid sibling rejects the entire draft and one repair regenerates it in full.
  Historical targets remain read-only, typed Answer remains read-only, and old `support` receipts
  remain historical but are not the current provider contract.
- Revisit when: measured finalizations exceed 16 actions, or live qualification demonstrates a
  provenance distinction that source lineage plus existing Memory primitives cannot represent.
- Evidence: finalization/tool public schemas, Trusted Admission `same_as` tests, atomic repair tests,
  I0-I8 and repaired-protocol provider-free receipts.

## DEC-20260810-032 — Reconcile one source revision as one affected-set transaction

- Status: accepted
- Context: target-wise source reconciliation hid the whole revision from the model and multiplied
  calls when one document kept one fact, changed another and kept a third. The existing durable
  scope admission unit already handled zero-target source heads but only when no target row existed.
- Decision: every source-revision generation uses one scope-level admission claim over the complete
  directly affected set. Refresh all roots before freezing one snapshot, expose every current
  directly affected handle as mutable, run one Semantic Loop and settle or fail all accounted
  target rows from its one outcome. Continue exact per-target execution for binding corrections and
  Object merges.
- Rationale: the workflow work unit must match the semantic and atomic commit unit. Extending the
  existing admission lease/attempt/receipt path is smaller and safer than a second set-level state
  machine.
- Alternatives: keep N target runs; merge every correction kind immediately; remove target rows;
  page proactively; or allow partial scope settlement from one source revision.
- Consequences: source revision retries, coalescing, coverage and zero-target recovery share one
  receipt path. An affected set that exceeds current Retrieval/action limits fails visibly; paging
  is not added without a measured requirement.
- Revisit when: measured source revisions exceed bounded context/action capacity, or identity-event
  evaluations justify set-level binding/merge execution.
- Evidence: source-wide worker/store tests including keep/change, retraction/restoration, oversize,
  retry, crash replay and the repaired 25/10/20 provider-free manifests.

## DEC-20260810-033 — Adapt strict provider schemas without weakening internal contracts

- Status: accepted
- Context: the first repaired-protocol live canary failed every invocation before semantic output.
  Pydantic represented the discriminated action union with `oneOf` and `discriminator`, which the
  provider's strict Structured Outputs subset rejected. Fake-runner provider tests proved local
  serialization/parsing but never exercised provider-side schema acceptance. The assay then spent
  all 25 signal calls because transport failure was recorded as a workflow outcome rather than a
  systemic stop condition.
- Decision: retain the internal discriminated `MemoryToolCall`, but normalize its provider-visible
  schema to nested `anyOf` and remove the discriminator annotation. Regression tests require every
  object property, forbid `oneOf`/`discriminator`, and verify all four action alternatives. The
  25-signal live harness now expects 25 calls, caps the one-repair worst case at 50, and aborts on
  the first transport failure.
- Rationale: provider schema dialect is transport compatibility, not a reason to weaken runtime
  validation or canonical authority. Fail-fast prevents a systemic pre-generation defect from
  consuming the entire semantic corpus or producing a misleading completed aggregate.
- Alternatives: remove the internal discriminated union; hand-maintain a second unrelated response
  model; fall back to unconstrained JSON; keep the 80-call historical ceiling; or continue after
  identical transport failures.
- Consequences: the exact provider-free lane remains unchanged, the live strict schema is accepted,
  and the fresh canary reaches semantic generation and Trusted Admission. Provider-side schema
  acceptance still belongs in every behavior-changing live transport gate.
- Revisit when: the provider's supported JSON Schema subset changes or the adapter moves from Codex
  CLI transport to a different structured-output mechanism.
- Evidence: provider schema regression, the failed schema receipt, repaired preflight and the
  successful 26-call live receipt.

## DEC-20260810-034 — Compile information needs deterministically without a planner LLM

- Status: accepted and implemented provider-free
- Context: the current Semantic Loop can ask one free-text Search question, but Retrieval passes it
  directly into one monolithic lexical/structural scorer plus an optional embedding candidate lane.
  The user clarified that the intended Retriever accepts one or more natural-language information
  needs, extracts reliable structure and deterministically explores several orthogonal retrieval
  programs before returning exact hydrated records.
- Decision: keep the Semantic LLM as the high-level planner that states what information it needs.
  Add no separate retrieval-planner model. Preserve every full question, opportunistically compile
  issued references, snapshot-visible Objects, Sources, actors, explicit Evidence times and simple
  lifecycle/relation hints into hard or soft constraints, generate a bounded deterministic program
  lattice over exact/Object/lexical/vector/source/time/provenance/revision/lifecycle paths, fuse
  stable within-path ranks, deduplicate and canonically hydrate one merged portfolio grouped by
  information need. Failed extraction cannot remove full-text baselines; hard constraints,
  authorization and cutoffs never relax.
- Rationale: the strong model already knows what uncertainty it needs to resolve. A deterministic
  compiler and compositional algebra create broad, attributable recall without a second semantic
  authority, model-authored SQL or many bespoke question handlers. Existing canonical snapshot,
  access, handle, journal, budget, lifecycle, embedding and hydration components remain useful.
- Alternatives: pass raw text into one scorer; ask the Semantic LLM to emit indexes/filters; add a
  second planner LLM; hardcode question-specific functions; introduce a graph database or learned
  reranker; or replace canonical hydration with vector-store documents.
- Consequences: TODO-20260809-004 is complete at the initial deterministic-algebra boundary. Public
  Search accepts only natural-language needs; trusted anchors, compiled frames, program receipts and
  per-need coverage are deterministic runtime products. The old whole-state scorer remains only in
  bootstrap/reference behavior, not Search candidate execution. Provider/model selection, semantic
  event-time fields, the evidence-gated typed JOIN and production activation remain separately
  gated.
- Revisit when: the RA0 fixture review invalidates the proposed hard/soft semantics, deterministic
  ablation shows an operator adds no value, or measured cases require structure the bounded compiler
  cannot express safely.
- Evidence: user-supplied latest Retrieval architecture and
  `docs/plans/fyralis-v1-deterministic-retrieval-algebra-plan.md`, the open 24-case fixture,
  pathway/integration tests and the 100k/100k scale receipt.

## DEC-20260810-035 — Execute bounded indexed programs and hydrate only fused canonical candidates

- Status: accepted and implemented provider-free
- Context: a deterministic compiler does not make Retrieval scalable if every program still scans
  canonical rows in Python or if final exposure reloads the whole authorized tenant state. Lexical,
  vector and structural ranks also use incomparable score scales, and parallel completion must not
  alter replay bytes.
- Decision: map every typed program to fixed parameterized PostgreSQL handlers with tenant, access
  and frozen-cutoff predicates before rank and `LIMIT`. Use PostgreSQL full-text GIN indexes for
  Evidence and Proposition text and one optional immutable pgvector generation covering both
  domains. Fuse stable within-path ranks with integer reciprocal-rank contributions, exact-reference
  priority and canonical-ID tie breaks. Execute canonical programs through at most four independent
  read-only workers, sort receipts by program ID, then load only fused candidates plus complete
  visible provenance, Object, Source and selected lifecycle closure. Retain the existing bootstrap
  scanner as the provider-free reference and initial-context implementation.
- Rationale: candidate discovery stays bounded and indexable while canonical hydration preserves
  the authority boundary. Rank-only fusion avoids calibrating unrelated full-text and embedding
  floats. Independent fixed-cutoff reads permit bounded parallelism without result-order drift.
- Alternatives: keep the whole-state Python scorer in Search; hydrate vector-store documents;
  compare raw backend scores; introduce a learned reranker; add an external vector or graph store;
  mutate active ANN generations; or add unbounded concurrency/configuration before measurement.
- Consequences: Search and exposure no longer materialize the tenant's full authorized state. A
  disposable 100k-Evidence/100k-Proposition proof used both GIN indexes, ignored a hidden exact
  distractor, attempted two non-dominated programs and hydrated 140 characters. The measured local
  elapsed time is diagnostic only, not a production SLO. Pinned vector lag disables that optional
  route with an omission rather than scanning an unindexed tail. Embedding provider/application
  activation remains TODO-20260810-019, and typed temporal pair JOIN remains TODO-20260810-020.
- Revisit when: grounded QA ablation removes a pathway, a production-like workload requires a
  different worker bound or fusion rule, or canonical-tail availability is more valuable than the
  current fail-to-lexical behavior for a stale vector generation.
- Evidence: `retrieval/query.py`, `algebra.py`, `execution.py`, `fusion.py`, canonical hydration
  integration, dual-domain embedding migrations/tests and
  `artifacts/retrieval/retrieval-scale-20260810.json`.

## DEC-20260810-036 — Use disjunctive meaningful terms for the lexical candidate lane

- Status: accepted and implemented provider-free
- Context: Search publicly accepts ordinary natural-language information needs. The first complete
  question-mode Search-to-Answer regression showed that `plainto_tsquery` treated every word as
  mandatory: a target matching “Deployment Registry”, “DR-742” and “Atlas” was eliminated because
  it did not also contain conversational words such as “say” and “about”. Compilation was correct,
  but the lexical candidate operator destroyed recall before fusion.
- Decision: preserve the original question unchanged in the compiled frame, receipts and optional
  vector route, while deriving a stable unique set of alphanumeric lexical terms for PostgreSQL.
  Remove a small fixed list of conversational stop words, quote each remaining term and join them
  with `OR` through `websearch_to_tsquery('simple', ...)`. Keep tenant, access, frozen cutoff and
  hard structural predicates before ranking and the existing per-program candidate limit.
- Rationale: lexical retrieval is a bounded candidate generator, not a truth predicate. The
  deterministic ensemble and canonical fusion need recall from natural questions; structural
  constraints, within-path rank, other pathways and canonical hydration provide precision and
  authority.
- Alternatives: require the LLM to emit keywords; preserve conjunctive matching; use an English
  stemmer that can damage identifiers; enable embeddings by default; or add a learned reranker.
- Consequences: records matching any meaningful query term can enter the bounded lexical pool, so
  lexical precision may fall while recall improves. This cannot bypass authorization, hard Object/
  Source/actor/time constraints, frozen cutoffs, result budgets or canonical hydration. Grounded QA
  ablation must determine whether the fixed stop list or rank policy needs refinement.
- Evidence: the verbose natural-question regression, the batched Semantic Loop regression and the
  two-call open-synthetic live Search-to-cited-Answer receipt at
  `artifacts/providers/retrieval-semantic-loop-live-canary-20260810.json`.

## DEC-20260810-037 — Release answers only through trusted canonical citation and coverage binding

- Status: accepted and implemented provider-free
- Context: question mode already prohibited Memory edits and validated that factual segments cited
  issued Evidence handles. That was sufficient inside one Semantic run but not at the public answer
  boundary: run-local handles were not bound to canonical Evidence in the terminal receipt, and the
  model-authored coverage string could be mistaken for trusted completeness.
- Decision: add `answering` after `workflows` in the modular dependency order. Before journaling an
  answered outcome, bind every cited handle to its canonical `EvidenceId` and require exact citation
  closure. The public question service aggregates reconciliation coverage, runs only with Search and
  Answer capabilities, rejects coverage drift, rechecks access against the frozen snapshot, ignores
  model coverage prose and renders only typed segments plus trusted canonical citations and
  Retrieval/reconciliation coverage.
- Rationale: models should decide what supported answer to propose, while Fyralis decides whether
  that answer can be released and supplies the receipts and limitations users can audit.
- Alternatives: expose opaque handles to callers; let the model write citation IDs or coverage;
  rehydrate only initial-context citations and forbid Search citations; or add a second judge model.
- Consequences: the terminal semantic contract and public snapshot gain trusted citation bindings,
  question requests can replay exactly by resupplying their returned snapshot, and answer rendering
  has no Memory-write dependency. Deterministic checks still do not prove semantic entailment.
- Revisit when: access-policy revisions need a dedicated lightweight validation port, coverage gains
  a canonical aggregate watermark, or sealed QA evaluation exposes a missing typed segment kind.
- Evidence: the Phase 8 plan, answer-service tests and
  `artifacts/i9-provider-free-20260810.json`.

## DEC-20260810-038 — Separate raw bootstrap observation from forced-Search evaluation context

- Status: accepted for the 30-signal qualification
- Context: the incomplete pointer did not reliably make gold Evidence absent from ordinary
  bootstrap. In fourteen of thirty cases, the production Retriever already returned the official
  target through lexical, Source or semantic relevance. The assay still needed to exercise one
  model-directed Search per case without making a false claim about normal bootstrap behavior.
- Decision: expose and record raw bootstrap first. Over the same frozen canonical cutoffs, construct
  a clearly labeled evaluation-only view that retains the active pointer and Source context while
  withholding all non-pointer bootstrap records. Require gold absence only in that issued view,
  require one Search, and persist raw gold presence as a separate measure. Do not use this
  transformation in application composition.
- Rationale: forced-gap testing and ordinary retrieval measurement are different experiments. The
  former proves the Search loop under need; the latter reports whether bootstrap already satisfied
  the need. Keeping both views prevents the evaluation intervention from being mistaken for
  production behavior.
- Alternatives: weaken the pointer until bootstrap happens to miss; disable bootstrap pathways;
  discard cases whose gold was retrieved; hide the raw result; or claim that Search was required
  merely because the model happened to call it.
- Consequences: all thirty cases can test Search on stable snapshots, while the receipt truthfully
  states that fourteen raw bootstraps already contained gold. This assay cannot be used to estimate
  normal Search frequency. Live source freshness and live embedding quality remain separate TODOs.
- Evidence: the 30-signal plan, unversioned/v2 failed receipts, v21 raw/evaluation fields and the
  detailed preflight report.

## DEC-20260811-039 — Separate strict scripted topology from live semantic-slot evaluation

- Status: accepted and implemented in the 30-signal assay
- Context: a live model is not contract-perfect prose. Across the Cloudflare exploratory series it
  added an accurate forecast qualifier, represented several same-document facts in one coherent
  Proposition, returned `no_change` after an earlier composite covered the requested fact, emitted
  three valid revision replacements together and used equivalent `became moot` wording. A byte- and
  row-exact oracle rejected each behavior even though canonical Evidence and the intended company
  understanding were correct.
- Decision: keep the scripted provider strict: exact action, meaning and final-row topology remain
  required. Evaluate live writes against sealed semantic slots, canonical gold basis, currentness
  and global stale exclusions. Permit a composite Proposition, a same-gold-document action batch or
  `no_change` only when the resulting current Memory covers the requested slot and every extra
  created Proposition maps to another sealed slot for that same document. Evaluate cited answers
  with small atomic factual fragments rather than contiguous gold phrasing. Preserve every failed
  receipt and bind every evaluator revision to new runtime/manifest digests; never retroactively
  turn an old failure into a pass.
- Rationale: semantic correctness and durable provenance are the product contract; one-pointer/
  one-row prose shape is an evaluation convenience. Keeping the deterministic lane exact preserves
  failure attribution, while the constrained live lane avoids rewarding unsupported creativity or
  hiding stale state.
- Alternatives: require exact live prose; add an unconstrained judge model; allow arbitrary
  paraphrases without sealed facts; force one Proposition per pointer; or rescore old receipts after
  each oracle change.
- Consequences: live exact-row count is diagnostic rather than a pass condition, and a later signal
  may validly make no write. The evaluator is more faithful but still deliberately narrow; a live
  series used to tune it is exploratory rather than a clean sealed qualification. Failed receipts
  must persist enough partial state to make that distinction auditable.
- Evidence: the five 2026-08-11 Cloudflare live receipts, paired scripted v22-v26 receipts, focused
  assay tests and `docs/learnings/cloudflare-30-signal-full-retrieval-live-run-20260811.md`.

## DEC-20260811-040 — Use one bounded Retrieval law for bootstrap and Search

- Status: accepted and implemented
- Context: Search already used access-first fixed PostgreSQL programs and bounded selected-ID
  hydration, while bootstrap loaded every visible tenant row before scoring. Raw Object filters also
  missed immutable pre-merge links when queried through a post-merge representative, and digest-order
  program truncation could discard exact or structural work.
- Decision: resolve requested Objects into representative/member groups at the frozen Object cutoff
  and use those groups in canonical and vector filters. Exact, structural and unsoftened
  lexical/vector programs are mandatory; only optional soft-anchor variants may be capped. Rank
  exact first, then distinct-pathway breadth, then integer reciprocal rank. Run bootstrap through
  the same fixed executor, select a bounded primary portfolio (default ten), and hydrate selected IDs
  plus required provenance/lifecycle/retirement/revision/Source/Object closure. Keep `_load_state()`
  private as an oracle and reject any live call in regression tests.
- Rationale: one versioned law scales with the information need and is simpler to prove. Logical
  identity preserves immutable history, while semantic cap priority is safety policy rather than an
  accidental hash function.
- Consequences: snapshots pin Retrieval algebra v2 and integer RRF v2; older snapshots are explicitly
  stale. Mandatory closure does not consume primary slots but still fails closed above twenty
  records or the character bound. Local 100k/100k proof is bounded-index evidence, not a production
  SLO or model-quality claim.
- Evidence: `_object_scope.py`, Retrieval algebra/fusion v2, bounded `PostgresRetrieval.bootstrap()`,
  focused merge/cap/oracle regressions and `scripts/run_retrieval_scale.py`.

## DEC-20260811-041 — Fence Semantic runs without retaining a database session

- Status: accepted and implemented; supersedes only the session-lock ownership mechanism in
  DEC-20260810-020
- Context: the Semantic journal held a session advisory lock and connection across provider,
  Retrieval and Memory work; assimilation did the same around an event. This tied database capacity
  to external latency and had no generation fence against a superseded coordinator.
- Decision: create or validate the run receipt, then acquire a lease owner and monotonically
  increasing generation in one short row-locked transaction. Carry the token through the runtime and
  validate owner, generation and database-time expiry before every journal mutation. Release it with
  a conditional short update. Preserve `model_inflight` before provider invocation and continue to
  classify an orphaned call as `provider_call_indeterminate` rather than repeat it. Claim
  assimilation events one at a time and use unique per-claim owners throughout workflows.
- Rationale: durable fences separate ownership from connection lifetime, reject stale writes and
  retain the provider ambiguity boundary already proven by the journal.
- Consequences: concurrent callers receive typed `SemanticRunBusy`; stale writers receive
  `SemanticRunLeaseLost`. The configurable fifteen-minute default exceeds the selected provider's
  bounded two-minute transport timeout. This does not claim exactly-once external execution when a
  provider lacks its own idempotency contract.
- Evidence: `semantic_runs/003_run_leases.sql`, fenced journal/runtime tests, the zero-other-session
  ownership assertion and passing assimilation/reconciliation recovery suites.

## DEC-20260811-042 — Keep one real composition root and keep evaluation oracles outside it

- Status: accepted and implemented for Phase 9/I10
- Context: `compose_phase0()` intentionally assembled contract-complete fakes, while production
  components were repeatedly wired by individual scripts. Phase 9 needs full-system and oracle
  variants without allowing an evaluator, optional acceleration or provider choice to become hidden
  runtime authority.
- Decision: `compose_runtime()` is the single non-test composition of every implemented PostgreSQL
  component. The caller supplies the Semantic model, optional candidate backend, clock and explicit
  fault hooks; composition never selects or contacts a provider. Synthetic gold fields are omitted
  from provider views. Oracles, baselines, withheld contexts and robustness interventions remain
  evaluation-owned and cannot alter normal application composition.
- Rationale: one explicit dependency graph makes full wiring testable while preserving the central
  authority boundary: models propose, trusted admission and canonical ledgers decide. Caller-owned
  injection also lets I10 prove faults and replay without adding a second pseudo-production runtime.
- Consequences: optional vector or live-model use remains injectable rather than activated. I10 can
  prove current-byte composition and fault recovery with a scripted model, but the exact-oracle
  matrix is only an evaluator self-test and no result transfers to I11, deployment or production.
  The frozen qualification configuration disables the live lane with zero call/cost allowance;
  enabling it requires a new reviewed digest and explicit authorization.
- Evidence: `src/fyralis/app/compose.py`, Phase 9 corpus/qualification/baseline modules,
  `scripts/run_i10.py`, focused Phase 9 tests and the immutable current-byte I10 receipt.

## DEC-20260812-043 — Keep fast evaluator smoke separate from materialized CompanyYear

- Status: accepted and implemented for Phase 9/I10
- Context: the eight-company, eighty-signal corpus exhaustively exercises the qualification matrix
  cheaply, but calling it long-horizon obscured the accepted requirement for persistent actors,
  source diversity, causal continuity and at least 50,000 Evidence items in CompanyYear.
- Decision: retain the small corpus only as a fast evaluator-control fixture. Generate a separate,
  frozen, materialized CompanyYear lane with one open and one disjoint evaluation-held seed, at
  least 50,000 runtime signals per company, four years, 48 source channels, persistent entities,
  multi-source correction arcs, access compartments, duplicates, valid source revisions,
  disagreement and delayed arrival. Store runtime-visible records and evaluator-only oracle/
  checkpoint records in different namespaces. Require every signal to normalize into the real
  Evidence contract and bind the exact logical files, paths and manifest into one corpus digest.
- Rationale: evaluator controls need speed and exhaustive combinatorics; long-horizon evaluation
  needs workload depth. One fixture cannot satisfy both goals elegantly. Physical oracle separation
  and real-contract normalization make the large corpus safe and directly reusable by the later
  full-system/live harness.
- Consequences: the CompanyYear-enhanced I10 body validates deterministic generation, custody,
  ingestibility and oracle replay, but does not claim the full 103,998-signal stream was
  semantically processed. I11 must report actual system outcomes separately and remains explicitly
  authorized and capped.
- Evidence: `src/fyralis/evaluation/long_horizon.py`,
  `phase9_long_horizon_manifest.json`, `artifacts/evaluation/phase9-long-horizon-v1/` and focused
  tests. The full provider-free I0-I10 chain and immutable current-byte receipt pass.

## DEC-20260812-044 — Batch initial assimilation at the workflow boundary

- Status: accepted and implemented provider-free
- Context: one routed Evidence event per semantic run preserves isolation but pays one model-call
  overhead per signal and prevents signals arriving together from sharing deliberation context.
  Batching inside Evidence would destroy immutable provenance; batching inside the provider would
  leave Retrieval, recovery and Memory width singular.
- Decision: keep Evidence individually immutable and batch only initial ASSIMILATE workflow events.
  A pluggable policy returns bounded claim sizes; the first policy waits for fixed count N and
  permits a partial batch only under explicit drain. Claim membership all-or-none in outbox order,
  persist it before Retrieval, freeze one snapshot, run one Semantic transaction and atomically
  acknowledge all members after the durable terminal receipt. Serialize batches per tenant with a
  short-transaction durable lease while allowing different tenants to run concurrently.
- Rationale: the workflow is the narrowest layer that owns cost amortization, temporal adjacency,
  retry, acknowledgement and semantic transaction boundaries without weakening canonical
  authority. The policy seam changes selection only; every downstream proof boundary stays fixed.
- Consequences: batching currently covers initial assimilation only. Arrival proximity is recorded
  order, not event-time semantics. Size one remains the compatibility default. Provider-free proof
  establishes transaction and recovery behavior, not live-model quality or production throughput.
- Evidence: `docs/plans/fyralis-v1-fixed-count-assimilation-batching-plan.md`,
  `workflow_assimilation/002_batches.sql`, `workflows/batching.py`, `batch_store.py` and focused
  workflow/Retrieval/Semantic regressions.

## DEC-20260812-045 — Make semantic width runtime policy, not a Memory schema ceiling

- Status: accepted and implemented provider-free; supersedes the fixed-width part of
  DEC-20260810-031
- Context: the model finalization, trusted Memory contract and execution config independently fixed
  action or Evidence widths at 16, 64 and 8. Raising only a worker setting could not make a larger
  batch commit and hidden mismatched caps would fail after paying for deliberation.
- Decision: retain 16/64/8 as backward-compatible defaults in `SemanticExecutionConfig`, remove the
  hard upper bound from canonical `MemoryEditBatch`, declare selected budgets in trusted
  instructions and enforce them after canonical admission but before Memory commit.
- Rationale: structural validity belongs to the Memory contract; operational cost/context width is
  execution policy. One explicit runtime policy keeps prompt, admission and commit behavior aligned.
- Consequences: operators may configure more than 16 actions, and the current provider-free proof
  commits 17 atomically. Higher settings still require context-window, latency, model-quality and
  production-capacity qualification before activation.
- Evidence: `semantic_loop/types.py`, `prompts.py`, `runtime.py`, `memory/edits.py` and the 17-edit
  runtime regression.

## DEC-20260812-046 — Generate provider-shaped records before canonical normalization

- Status: accepted and implemented for the Phase 9 CompanyYear corpus
- Context: the first CompanyYear generator varied provider labels and prose but sent every channel
  through one `SyntheticRawEvent` envelope. That proved common Evidence compatibility, not the
  connector boundary or native Slack, Outlook, Jira, GitHub, Salesforce, Stripe and other source
  shapes that a real messy company produces.
- Decision: generate a source-shaped raw payload before normalized Evidence. Register one versioned
  profile per source key with native object type, identity/content/author/timestamp paths, required
  fields, locator construction, fidelity level and reference. Keep connector-owned cursor,
  revision, access and arrival metadata in a trusted delivery envelope. Normalize only through the
  registered profile, freeze both raw and normalized files in the runtime namespace and bind both
  logical digests into the aggregate corpus digest. Preserve exact raw payload identity for duplicate
  deliveries and source-native item identity across revisions.
- Rationale: a small data-driven adapter registry makes the connector boundary explicit without
  coupling Phase 9 to 48 vendor SDKs. Marking profiles as `official_api` or
  `representative_export` is more honest than claiming full vendor conformance where public
  contracts are incomplete or proprietary.
- Consequences: the corpus now has 103,998 provider-shaped records, 48 profiles and 47 distinct
  top-level payload shapes; Slack message callbacks are deliberately shared by ordinary and
  incident channels. All records normalize one-for-one and are mechanically validated. These are
  selected evaluation subsets, not production connectors, API certification or external freshness
  proof; Phase 10/I12 retains those boundaries.
- Evidence: `src/fyralis/evaluation/native_sources.py`, `long_horizon.py`, the schema-v2 materialized
  corpus, focused profile/normalization tests and current-byte I10 receipt
  `i10-provider-free-20260811-7795d8bd455b.json`.

## DEC-20260812-047 — Keep CompanyYear execution outside canonical runtime authority

- Status: accepted and implemented provider-free for Phase 9 evaluation
- Context: the materialized CompanyYear corpus had provider-shaped records and hidden checkpoint
  truth, but no driver could play those records through the production PostgreSQL composition.
  Putting corpus cursors, expected facts or evaluator state into canonical Evidence/Memory schemas
  would make test machinery part of product authority and risk leaking gold behavior to the model.
- Decision: implement one application-owned, evaluation-only resumable driver over
  `compose_runtime`. Register the
  frozen source and entity catalogs through public contracts, normalize each native delivery,
  append immutable Evidence, bind only visible entity spans, drain batching and reconciliation in
  arrival order, and ask checkpoint questions through the read-only answering service. Persist a
  digest-bound local cursor; rely on deterministic command IDs and canonical receipts for safe
  replay after a crash. Pass runtime only a projection containing checkpoint IDs, times, access
  compartments and question text. Open expected facts, required/forbidden fragments and oracle
  operations only in a separate post-runtime scorer.
- Rationale: the evaluation adapter is the narrowest owner of simulated time, corpus iteration,
  resumability and scoring. Canonical components remain unchanged and are exercised as composed;
  the hidden oracle cannot influence semantic actions. A mechanical provider-free model makes the
  full path testable without pretending to measure model quality.
- Consequences: `run_companyyear_corpus.py` can provision or reuse local PostgreSQL, execute a
  bounded or full open/sealed partition, resume from a state file and emit an immutable receipt. It
  has no live-model option. Focused proof covers native ingestion, Search, batching, correction,
  cited questions, resume and post-run scoring; the complete 51,999-record partitions have not been
  executed and I11 remains separately authorized.
- Evidence: `src/fyralis/app/companyyear.py`, `scripts/run_companyyear_corpus.py` and
  `tests/evaluation/test_corpus_executor.py`.

## DEC-20260812-048 — Project cumulative Search state as model-facing semantic deltas

- Status: accepted, implemented and bounded-live proven
- Context: the Semantic model is stateless between calls, so every follow-up must reconstruct all
  issued authority. Passing complete canonical Search bundles on every turn repeated initial
  Evidence, Retrieval program receipts and prior Search payloads. In the first ten-by-twenty live
  assay, twelve Searches expanded ten successful finalizations to twenty-two physical calls and
  approximately 1.66 million serialized semantic-request characters.
- Decision: keep complete `SearchResultBundle` values as Retrieval/journal authority, but project
  each model-facing Search as a cumulative-safe delta. Emit only newly issued Objects, sources,
  Evidence and Propositions, retain minimal information-need coverage, and validate every handle
  against the union of initial context plus earlier deltas. Make Search result/character budgets
  execution policy and explicitly instruct the model to Search only when an unresolved information
  need blocks safe finalization. Measure serialized requests and exact provider-rendered prompts
  separately.
- Rationale: the model needs semantic state, not repeated transport and planning metadata. A
  dedicated projection reduces context without weakening canonical retrieval, exposure, replay,
  admission or mutable-target authority. Configurable budgets bound genuine investigation while
  keeping Search and repair enabled.
- Consequences: protocol version `compact-search-v1` was the initial model-facing contract change;
  the later access-safe coverage/provenance projection advances it to `compact-search-v2`.
  Canonical Search receipts stay lossless. A Search may newly classify already-visible Evidence as
  counterevidence without resending its content, and a new Proposition may cite Evidence/Object
  records already present in initial context. Absence of a new handle referenced by finalization is
  not alone proof that a Search was useless; negative and coverage information remain possible.
- Evidence: `semantic_loop/prompts.py`, `runtime.py`, `types.py`, exact prompt accounting in the
  evaluation/Codex adapters, focused two-Search regressions and
  `artifacts/providers/live-batching-10x20-gpt-5.6-sol-compact-v1-20260812.json`.

## DEC-20260812-049 — Preserve long documents as provider-native compound records

- Status: accepted and implemented for the Phase 9 CompanyYear corpus
- Context: the Notion and Google Drive profiles previously stored every body in one scalar summary
  or description field. That round-tripped short Evidence text, but it did not exercise the nested
  topology, size, genre diversity or provider-specific reconstruction required by realistic long
  Notion pages and Google Docs.
- Decision: keep the existing `wiki` and `document_drive` source identities, but version their
  profiles as compound representative exports. A Notion delivery carries page metadata plus native
  block children; a Google delivery carries a Docs `Document` body plus Drive ownership, access and
  timestamp metadata. Declare the content encoding in the profile and reconstruct canonical
  Evidence exclusively from native blocks or structural elements. Generate 48 unique long
  documents per company—24 per provider—across the four-year arrival stream and eight operating
  genres. Bind persistent people, project, product, customer and vendor identities, while keeping
  every document outside the hidden semantic oracle.
- Rationale: one explicit content-encoding seam preserves the small data-driven adapter registry
  while exercising the real structural distinction between scalar events and long documents. The
  compound export is more honest than claiming that either provider returns content, ownership and
  timestamps in one official response.
- Consequences: the corpus now contains 104,094 native records/signals. Each company has 52,047
  signals and 48 long documents; the shortest is over 13,000 characters. Exact normalization,
  provider topology, deterministic regeneration and oracle isolation are proven provider-free.
  This does not prove the concurrent runtime long-document implementation, external connectors,
  live-model comprehension, retrieval quality or production behavior.
- Evidence: `native_sources.py`, `long_horizon.py`, generator/profile regressions and corpus digest
  `e343223f4d6ad0c204af702416bdb329f2cc5ac7118228e0fbf8c67f8fa7a14b`.

## DEC-20260812-050 — Represent document sections as Evidence, not a new Memory primitive

- Status: accepted
- Context: large Google Doc/Notion-like sources cannot fit one model context, but making `Document`,
  `Page` or `Chunk` a second semantic truth type would compete with the accepted Proposition model.
- Decision: a deterministic normalizer emits bounded structural sections. Evidence owns immutable
  document revisions, ordered manifests and section-to-Evidence identity; Memory remains coherent
  cited Propositions only.
- Rationale: source topology stays exact and citable while company meaning continues through one
  admission and correction authority.
- Alternatives: one oversized Evidence item; model-generated chunks; a canonical document graph in
  Memory.
- Consequences: headings are included in section content, unchanged sections reuse Evidence, and a
  manifest revision can change without rewriting durable learned meaning.
- Revisit when: evaluated cross-section questions repeatedly fail despite bounded retrieval and
  semantic assimilation.
- Evidence: `document_types.py`, `documents.py`, Evidence document migrations and focused tests.

## DEC-20260812-051 — Keep current document entitlement independent from immutable arrival access

- Status: accepted
- Context: immutable Evidence access cannot represent a later source ACL revocation, document
  deletion or removal from the active revision.
- Decision: preserve the existing conjunctive arrival `AccessLabel` and add an Evidence-owned,
  versioned document overlay for active-manifest membership plus disjunctive principal/group ACL.
  Retrieval snapshots freeze catalog and entitlement versions; answer release rejects a stale
  entitlement version.
- Rationale: it preserves immutable source custody while making source revocation immediate and
  independent of semantic cleanup.
- Alternatives: rewrite Evidence ACLs; put provider groups into `foundation`; wait for Memory
  reconciliation before hiding content.
- Consequences: document-backed Propositions disappear when any formation basis is no longer
  currently visible, while non-document behavior remains unchanged.
- Revisit when: a qualified provider proves a different effective-permission model that cannot be
  represented as tenant-wide or principal/group visibility.
- Evidence: `evidence/005_document_entitlements.sql`, Retrieval/Memory access regressions and the
  stale-snapshot answering gate.

## DEC-20260812-052 — Checkpoint connectors after receipts and route one document change-set

- Status: accepted for the provider-neutral foundation
- Context: advancing a remote cursor before canonical commit loses revisions; emitting one ordinary
  outbox event per section loses document transaction identity and creates unnecessary work for
  unchanged sections.
- Decision: connector attempts and cursors live in the operational `connector_runtime` schema. A
  cursor advances only after all page observations return durable Evidence receipts. Evidence emits
  one aggregate document route, and its coordinator releases only added/changed section Evidence to
  the existing bounded assimilation outbox.
- Rationale: replay uses deterministic commands, manifest activation remains one transaction and
  the established assimilation machinery remains authoritative.
- Alternatives: checkpoint after fetch; let connectors write tables; emit singleton routes inside
  the Evidence transaction.
- Consequences: a post-commit/pre-checkpoint crash safely replays; unchanged/moved/removed sections
  do not cause initial assimilation calls. Document-affine removed/change-set reconciliation remains
  a named later package, not an implied capability of this decision.
- Revisit when: live provider qualification requires finer-grained cursor transactions or measured
  page replay cost becomes unacceptable.
- Evidence: `connector_runtime/001_document_sync.sql`, `document_runtime.py`,
  `workflows/documents.py` and their replay/routing tests.

## DEC-20260812-053 — Keep CompanyYear PostgreSQL authoritative and export a diagnostic run bundle

- Status: accepted and implemented provider-free for Phase 9 evaluation
- Context: the CompanyYear cursor and aggregate receipt were sufficient for replay and narrow score
  claims, but not for post-run diagnosis or user exploration. Deleting or losing the local database
  discarded the canonical Evidence/Object/Memory state, while copying evaluation details into
  canonical schemas would violate the accepted runtime-authority boundary.
- Decision: retain PostgreSQL as the only authoritative, directly queryable run state. Surround it
  with one evaluation-owned bundle: a digest-bound run manifest, atomic cursor, append-only
  per-signal causal journal, immutable success/failure/question receipts, tenant-scoped JSONL
  export, local-database custom dump and derived analysis. Join signals to existing workflow,
  Retrieval, Semantic Loop and Memory receipts by canonical IDs after each drained chunk. Query the
  retained state only through the composed read-only Answering path and prove canonical row counts
  unchanged. Do not persist private reasoning or duplicate prompt/context bodies; preserve exact
  structured responses, Search receipts, snapshots, handles and canonical source state instead.
- Rationale: this captures enough deterministic authority to reconstruct or replay an interaction
  without creating a second company-memory database. PostgreSQL dumps serve complete local
  recovery, tenant exports support portable analysis, and the append-only journal preserves first
  divergence and partial progress even when scoring or snapshotting fails.
- Consequences: local runs are retained and snapshotted by default. Explicit shared databases are
  never dumped wholesale; they retain their own database while the bundle exports only the run
  tenant. Question runs add operational Semantic journal rows but no canonical state. Full rejected
  candidate IDs that Retrieval does not currently expose remain reconstructable by snapshot and
  runtime version rather than copied into a new authority.
- Evidence: `companyyear_bundle.py`, the CompanyYear executor/CLI/query command and focused bundle,
  failure, resume, correction and read-only question proof.

## DEC-20260812-054 — Treat document titles as navigation, not section relevance

- Status: accepted and implemented provider-free
- Context: the first document lexical query admitted a section when either its content or its
  document title matched. A title match therefore made every active section eligible, while the
  ordering expression ranked only section content. Title-only sections tied at zero content rank
  and consumed the global character budget in arbitrary Evidence-ID order.
- Decision: keep answer-bearing section content/heading matches separate from title navigation. If
  any section content matches within an active document, suppress the title lane for that document.
  Otherwise return exactly one deterministic representative section from the title lane. Admit at
  most three optional lexical sections and 12,000 optional content characters per document;
  mandatory trigger/dependency and issued exact-Evidence closure bypass those optional caps.
- Rationale: document identity helps select a document but does not make every section relevant.
  Enforcing the count cap in SQL prevents one document from monopolizing the fused candidate
  portfolio; enforcing the character cap during canonical context assembly covers lexical, vector
  and future candidate lanes without changing Evidence or citation authority.
- Alternatives: lower the global context budget; return arbitrary title-matched sections; generate
  model summaries; wait for full parent/neighbor topology.
- Consequences: title-only questions receive one explicitly coverage-qualified representative
  section, broad section matches remain fairly represented across documents, and exact references
  remain complete. A deterministic heading-index landing record and parent/neighbor expansion are
  still separate work, not implied by this repair.
- Revisit when: qualified workloads show that three sections or 12,000 characters materially hurt
  multi-section answer recall, using measured retrieval receipts rather than document size alone.
- Evidence: `retrieval/execution.py`, `retrieval/postgres.py` and the document fan-out, fairness,
  character-cap, exact-bypass and 120-section regressions.

## DEC-20260812-055 — Continue the live CompanyYear evaluation after fail-closed semantic failures

- Status: accepted for the open Phase 9 evaluation lane
- Context: aborting a 52,047-signal run at its first model-quality failure would preserve safety but
  hide later failure clusters and waste the already-built longitudinal state. Treating a rejected
  semantic turn as a successful canonical write would corrupt the evaluation and company Memory.
- Decision: canonical admission and reconciliation remain fail-closed. In the explicitly live
  CompanyYear evaluation lane only, count and preserve each terminal semantic failure, advance past
  that already-durable Evidence route and continue evaluating later batches. Persist every completed
  physical provider call in an append-only fsync-backed ledger, restore its contiguous ordinals on
  resume and enforce one configuration-bound hard call cap across restarts.
- Rationale: the open run should expose the full failure distribution without weakening Memory
  authority or allowing a restart to reset its provider budget.
- Consequences: a completed corpus traversal may contain semantic coverage gaps and is not itself a
  passing qualification. Checkpoint scores, failure counts and per-signal causal traces must be read
  together. A process killed during an in-flight provider call may leave that one transport call
  outside the completed-call ledger; the canonical semantic journal still preserves the in-flight
  attempt for diagnosis.
- Revisit when: provider-native idempotency or an external usage authority can close the remaining
  in-flight call-accounting gap, or the sealed protocol requires abort-on-first-failure semantics.
- Evidence: `model_adapter.py`, `companyyear.py`, `companyyear_bundle.py`,
  `scripts/run_companyyear_corpus.py` and the open live run bundle.

## DEC-20260812-056 — Preserve failed live bytes and restart after driver repair

- Status: accepted for the open Phase 9 evaluation lane
- Context: the first full open execution exposed a CompanyYear driver bug after 260 records. Its
  runtime digest no longer describes execution after the repair, even though its canonical database
  and cursor are recoverable.
- Decision: keep the failed execution, database, exports, traces and receipt immutable as failure
  evidence. Prove the driver correction provider-free, compute a new runtime digest and start the
  full open corpus from a clean database and execution identity. Do not splice pre-repair and
  post-repair observations into one qualification receipt.
- Rationale: checkpoint recovery proves recoverability, but byte-bound evaluation provenance is
  stronger than saving nineteen calls. A clean restart keeps every final score attributable to one
  behaviorally consistent runtime.
- Consequences: the failed v1 cost and evidence remain reportable but are excluded from v2 scores.
  V2 receives its own 12,000-call ceiling. Long-duration execution must be actively monitored; a
  detached process is transport, not completion evidence.
- Evidence: the v1 failure receipt, the retryable-bootstrap regression and the v2 run manifest under
  `artifacts/evaluation/companyyear-executions/`.

## DEC-20260812-057 — Recover durable batch membership before forming new membership

- Status: accepted and implemented provider-free
- Context: a partial fixed-count batch may settle retryably with its outbox members still
  unpublished. A later generic count claim can combine those members with newly arrived events,
  even though the durable batch has already frozen exact ordered membership. The membership store
  correctly rejects that combination, but the coordinator previously had no exact recovery path.
- Decision: before invoking any assimilation batching policy, acquire the tenant coordinator lease
  and look for the oldest durable batch with an unpublished member. Reclaim that batch's complete
  immutable member list through one all-or-none exact-ID outbox operation. Invoke the generic
  formation policy only when no such durable membership exists. Do not rebuild, resize or augment a
  durable batch during recovery.
- Rationale: durable membership is the semantic transaction boundary once it exists. Recovery must
  restore that boundary rather than ask the arrival queue to rediscover it; an exact claim also
  prevents fresh signals from entering an old frozen Retrieval/configuration identity.
- Consequences: one unresolved durable batch temporarily precedes fresh formation for the same
  tenant, while other tenants remain independent. Running/retryable attempts and terminal-before-ack
  replay share one recovery rule. Exact claims are bounded to the existing one-to-one-hundred event
  contract and retain normal lease/fencing behavior.
- Revisit when: multiple independently progressable durable assimilation batches per tenant become
  an evidenced throughput requirement; any relaxation must retain exact membership and semantic
  ordering explicitly.
- Evidence: `EvidenceLedger.claim_outbox_events`,
  `AssimilationBatchStore.recovery_event_ids`, the recovery-first coordinator branch and the
  PostgreSQL mixed-availability/replay regressions.

## DEC-20260812-058 — Separate initial-context capacity from Search-delta capacity

- Status: accepted and implemented provider-free
- Context: the default 20,000-character Retrieval budget served two different jobs: assembling the
  mandatory initial semantic context and bounding a discretionary Search delta. A 13,840-character
  document section plus ordinary fixed-batch peers exceeded the former after canonical Object and
  Evidence closure, even though the selected model could accept the context. Retrying the same
  frozen mandatory set could never change that result.
- Decision: add one frozen `bootstrap_max_characters` field to `SemanticExecutionConfig` and thread
  it through assimilation, reconciliation and Question Answering bootstrap requests. Keep
  `search_max_characters` independent. Declare 40,000 bootstrap characters for CompanyYear, based
  on its measured 20,666-character maximum initial batch content plus canonical closure. Treat a
  remaining mandatory bootstrap overflow as an immediate terminal policy result, not a retryable
  Retrieval outage.
- Rationale: mandatory context cannot be truncated without changing trigger or target authority,
  while Search results are optional and can remain tightly capped. An explicit configuration field
  binds prompt capacity to run provenance and avoids corpus-specific branches in Retrieval.
- Consequences: CompanyYear can carry its long document sections with fixed-count peers while
  retaining the lower Search-delta cost ceiling. Deployments keep the 20,000 default unless they
  explicitly select more capacity. Inputs beyond the selected ceiling fail once with an actionable
  reason rather than consuming provider or retry budget.
- Revisit when: measured provider context limits require a rendered-prompt budget or when a
  qualified workload needs cost-aware batch splitting instead of a larger mandatory-context bound.
- Evidence: the preserved v3 batch `ccf6b244f97968c21439159162249a4c`, the configuration-threading
  implementation and the long-context/terminal-overflow PostgreSQL regressions.

## DEC-20260812-059 — Freeze source-revision impacts only after old-head assimilation settles

- Status: accepted and implemented provider-free
- Context: ASSIMILATE and RECONCILE route events are independently claimable. A newer revision can
  therefore be scheduled before the superseded Evidence has formed all of its Memory effects.
  Freezing zero or a partial set of affected Propositions lets late old-head Memory escape the
  correction scope and eventually makes trusted workflow coverage look complete while stale Memory
  remains current.
- Decision: a source-revision admission is not claimable while the old-head ASSIMILATE route or its
  singleton/fixed-count job is running or retryable. Terminal failure releases reconciliation but
  remains visible through aggregate semantic-processing coverage. Immediately before the first
  Retrieval snapshot, recompute the complete old-Evidence impact set in one set-based read and
  atomically upsert every newly discovered or retargeted lineage into the current generation.
- Rationale: one existing Proposition or target proves only partial semantic processing. The durable
  assimilation terminal state is the smallest existing fence that establishes when impact
  selection can be complete without holding a database transaction across model work.
- Consequences: corrections wait behind unfinished old-head assimilation, but terminal failures do
  not deadlock them. Manual fixtures must explicitly settle the route they simulate. Later Memory
  mutations cannot change a frozen attempt; normal generation/retry fencing remains unchanged.
- Revisit when: a unified tenant semantic-work scheduler replaces independent route claims; it must
  retain terminal-failure coverage and complete-set reselection.
- Evidence: the zero-target, partial-two-root and terminal-failure interleaving PostgreSQL
  regressions in `tests/workflows/test_reconciliation.py`.

## DEC-20260812-060 — Release opaque, access-filtered aggregate workflow coverage

- Status: accepted and implemented provider-free
- Context: principal-facing coverage previously enumerated every incomplete tenant scope, queried
  Memory once per target and materialized every assimilation unit and Evidence ID. Besides scaling
  with the whole backlog, exact scope state could reveal hidden work or cause answer release to
  drift when only an inaccessible target changed.
- Decision: derive reconciliation and assimilation coverage with set-based, access-first SQL.
  Return opaque digests and generic counts/notes; enumerate Proposition IDs only when the complete
  visible set is at most ten, otherwise return no partial identifiers and state the bound. Compute
  the digest only from visible targets and visible admission state, never global scope status/time.
- Rationale: coverage is a fail-closed completeness receipt, not an operational backlog API. A
  bounded opaque receipt preserves answer qualification and drift detection without leaking hidden
  identifiers or making question cost proportional to per-target round trips.
- Consequences: large visible backlogs remain explicitly incomplete but are not hydrated into an
  Answer bootstrap as a partial target set. Worker-only scope coverage retains the full durable set.
- Revisit when: query-relevant workflow coverage can be proven without weakening conservative
  completeness; retain access noninterference and no-partial-enumeration invariants.
- Evidence: mixed-compartment, hidden-state-drift, failed-assimilation and eleven-target bound
  regressions in `tests/workflows/test_workflow_coverage.py`.

## DEC-20260812-061 — Repair historical cutoffs only from provable durable provenance

- Status: accepted and implemented provider-free
- Context: earlier retrieval-cutoff migrations filled Object aliases/source references and
  corroborating Evidence links with current tenant/object versions. A later repair joined only on
  timestamps, which can overwrite or reject valid rows when a coarse or frozen clock gives several
  commands the same timestamp. Legacy document revisions also allowed a nullable ordering field.
- Decision: reconstruct an Object/Memory cutoff only when durable events/commits identify one
  version, or preserve an already-versioned same-clock group when every stored version maps to a
  distinct plausible event. Fail the migration on duplicated/ambiguous legacy attribution. For
  documents, derive missing orders only from one complete linear predecessor chain consistent with
  every existing order offset; otherwise fail before adding the non-null/unique constraints.
- Rationale: a historical access/currentness cutoff is authority, not a best-effort timestamp
  estimate. Preserving provably correct rows and rejecting irreducible ambiguity is simpler and safer
  than fabricating history.
- Consequences: unambiguous populated upgrades proceed, valid same-clock writes remain unchanged and
  ambiguous legacy datasets require operator remediation before upgrade. New writes always persist
  exact versions/orders directly.
- Revisit when: a durable command payload ledger supplies a stronger exact attribution key; any new
  repair must retain populated-upgrade and same-clock proofs.
- Evidence: `evidence/007_document_integrity.sql`, Object/Memory `005` cutoff migrations and the
  populated, same-clock and ambiguity regressions in `tests/db/test_migrations.py`.

## DEC-20260812-062 — Bind Person identity authority to each action's cited Evidence

- Status: accepted and implemented provider-free
- Context: the paused v4 run showed that ordinary name grounding could turn one visible same-name
  Person into canonical certainty even when the source binding was ambiguous. The existing Object
  system already owns exact `(source instance, namespace, native value)` references and
  Evidence/Object binding decisions.
- Decision: provider adapters and corpus executors register exact source-native actor references on
  existing Person Objects and use them only when binding a literal source mention. Retrieval exposes
  the already-resolved Object IDs separately for each Evidence item. For `remember`, `replace` and
  `retire`, Trusted Admission permits a grounded Person only when one of that action's citations
  binds that exact Person. Opaque repair diagnostics identify only issued handles. `same_as` remains
  handle-based and introduces no generated identity-bearing language.
- Rationale: this closes the observed authority bypass without adding an actor table, label table,
  identity model or canonical primitive. Action-local citations prevent an unrelated visible source
  from lending identity authority.
- Consequences: a native author locator with no literal mention creates no artificial Evidence
  binding; generated attribution then fails safely. This proves Person selection authority, not
  that the cited text semantically entails a particular actor role or action.
- Evidence: CompanyYear same-name/resume tests, Retrieval exposure closure tests and Trusted
  Admission Person authorization/rejection tests.

## DEC-20260812-063 — Separate relevance, corroboration and lifecycle mutation authority

- Status: accepted and implemented provider-free
- Context: four v4 assimilation replacements superseded distinct events because Search relevance
  made an arbitrary current Proposition targetable. Twenty valid replacements were direct
  same-source revision reconciliations.
- Decision: non-question exposure has two internal target classes. Corroboration handles contain
  issued current Propositions and may receive independent `same_as` Support. Lifecycle handles are
  empty in assimilation and contain only current direct-impact targets in reconciliation;
  `replace`, `retire` and same-source basis refresh require this stronger authority. Search never
  grants lifecycle authority.
- Rationale: current bytes have trusted source-revision/direct-impact continuity but no connector
  state-slot or explicit correction-reference contract. Refusing speculative mutation is simpler
  than inferring continuity from shared Objects, source family or semantic similarity.
- Consequences: distinct events remain independent and temporary redundancy is preferred to false
  history destruction. Multi-Evidence synthesis may be remembered without overwriting its source
  facts. Future typed state slots can extend lifecycle issuance only with provider-free continuity
  proof.
- Evidence: semantic-loop authority tests, assimilation regression, reconciliation suite and the
  revised I7 provider-free biography gate.

## DEC-20260812-064 — Make optional Retrieval Proposition-first and keep synthesis read-only

- Status: accepted and implemented provider-free
- Context: dense Evidence-first context weakened the value of existing company Memory, while v4's
  nearly one-Proposition-per-signal topology showed that automatic consolidation would currently
  compress unsafe identity and lifecycle errors.
- Decision: after mandatory/exact closure, allocate one relevant Proposition per information need
  before an Evidence fallback, then spend remaining optional capacity on Propositions before raw
  Evidence. Preserve complete visible basis closure and typed lane accounting. Prompt policy admits
  only durable reusable Memory and permits routine triggers to settle as `no_change`. Synthesis
  pressure is measured as an evaluation observation only; it cannot write canonical Memory until a
  safe subsumption/lifecycle meaning is accepted.
- Rationale: Proposition Memory should be the compact semantic cache and Evidence the exhaustive
  event record. Retrieval can prefer compression immediately; canonical automatic synthesis cannot
  safely retire or hide its inputs with the current four operations.
- Consequences: provider-free ablation and prompt-component receipts can now measure whether the
  Proposition layer earns its cost. No post-repair live-model compression claim follows.
- Evidence: lane-allocation/closure tests, sparse open cases, synthesis-pressure tests and
  `artifacts/evaluation/retrieval-ablation/provider-free-v1.json`.

## DEC-20260812-065 — Make staged story occurrences distinct immutable source items

- Status: accepted and implemented provider-free
- Context: the first authorized post-review CompanyYear preflight found 43 cases per company where
  different story stages selected the same source and semantic role. The generator reused one
  `(source instance, source item, r1)` identity while changing content, author and occurrence time,
  which the Evidence Ledger must reject as a conflicting replay.
- Decision: include the narrative stage in every generated story source item key and locator. At
  generated-corpus validation, index every normalized Evidence candidate by source instance, item
  and revision and require exact candidate equality whenever that identity repeats. Preserve equal
  duplicates as replay; reject any differing payload before materialization or provider construction.
- Rationale: a stage is a new observed occurrence, not a revision of the same provider record. The
  existing immutable Evidence identity is sufficient once the fixture represents provider items
  truthfully; no Evidence or source schema change is needed.
- Consequences: corpus v2 remains failed-preflight evidence. Generator v5 and corpus v3 are
  digest-separated, executable inputs. Any future corpus generator that accidentally reuses an
  immutable source identity with different normalized bytes fails before live spend.
- Evidence: the story-stage identity tamper test, the preserved v2 43-conflict diagnostic, and the
  zero-conflict open/sealed v3 CompanyYear preflights.

## DEC-20260813-066 — Make semantic-quality limits evaluation circuit breakers

- Status: accepted and implemented provider-free
- Context: the v6 canary changed abruptly from sparse routine handling to record-copying Memory
  after a six-to-nineteen-action repair. Its complete provider prompts also exceeded the intended
  context envelope even though Retrieval's own content budget passed.
- Decision: keep Memory admission policy unchanged and enforce canary quality in the CompanyYear
  evaluation boundary. Measure repair topology from existing attempts, calculate overlapping
  five-batch retention/compression/action windows, compact only the provider projection of the
  unchanged trusted request, freeze Search deltas at eight results/8,000 characters and reject an
  exact rendered prompt above 60,000 characters before a physical call. A quality violation stops
  normally after a durable boundary. A prompt preflight violation terminally settles and
  acknowledges the claimed assimilation workflow, then records a partial quality-stop receipt.
- Rationale: these are evaluation acceptance criteria, not universal semantic truth rules. Keeping
  them outside canonical Memory avoids teaching production admission that a particular retention
  ratio is intrinsically correct, while still preventing a known bad regime from contaminating a
  long canary.
- Consequences: CompanyYear configuration version 2 and prompt/protocol v8/v3 are digest-separated
  from the preserved v6 run. Provider projections use opaque handle tokens and omit receipt-only
  diagnostics, empty fields and source locators while the journaled trusted request and access
  closure remain unchanged. The next canary will stop safely on topology drift, persistent
  over-materialization or prompt overflow. This is not a post-change live-model quality claim.
- Evidence: exact v6 six-action fixture, repair-drift and quality-window tests, prompt-projection
  closure/size tests, terminal prompt-preflight workflow regression, retained-v6 read-only prompt
  replay, all 479 provider-free tests and I0-I10.

## DEC-20260813-067 — Keep unresolved curiosity noncanonical and trigger-local

- Status: accepted and implemented provider-free
- Context: the v6 run exposed no stable middle state between discarding a routine observation and
  creating canonical Memory. Material weak Evidence may matter only after future corroboration, but
  copying each occurrence into Propositions destroys compression and a background historical scan
  would add a second semantic system.
- Decision: store bounded open questions in `semantic_runs`, seeded only by issued trigger Evidence
  and with access derived from those seeds. On each assimilation, activate questions only from the
  frozen new Evidence through resolved-Object overlap or lexical overlap. Issue opaque run-local
  handles and require one keep/resolved/rejected decision for every activation. Any durable fact
  discovered while resolving a question must independently pass the existing Evidence-grounded
  Memory admission path; the question never becomes support or mutation authority.
- Rationale: Propositions remain what Fyralis knows, while investigations record what may be worth
  learning. Reusing Evidence, Object bindings, Search, access closure, journal replay and Memory
  admission supplies the middle state without a hypothesis graph, new retrieval domain, background
  worker or second canonical representation.
- Consequences: exact deduplication intentionally leaves similar wording separate in v1; activation
  is bounded by a 100-row open backlog and small per-run caps. Crash-safe effect digests and frozen
  activation receipts are required even for noncanonical state. Model selectivity and compression
  improvement remain unproven until a separately authorized 1,000-signal live canary.
- Evidence: `004_investigations.sql`, the store/runtime/provider tests, portable-state and diagnostic
  regressions, all 496 provider-free tests and current-byte I0-I10.

## DEC-20260814-068 — Make Investigation v2 material, focus-bound and progress-sensitive

- Status: accepted and implemented
- Context: v9 proved that a noncanonical question could still become an attention and
  materialization attractor: one broad vendor/project question activated 29 times and was
  associated with 57 Memory actions while remaining unresolved.
- Decision: require every new Investigation to state its materiality and resolution need, derive at
  least one focus Object through trusted grounding, and activate v2 rows only by exact focus,
  focus-plus-specific-resolution language or direct lineage. A keep-open decision must persist
  compact working state, next-needed text and issued Evidence. Only a changed state digest citing
  new matching Evidence counts as progress; no-progress does not extend expiry, and five
  consecutive no-progress decisions suppress broad focus-resolution activation.
- Rationale: this reuses the existing frontier, Evidence bindings, Search and journal rather than
  adding a hypothesis graph or background pass. It narrows passive attention without turning case
  state into factual or mutation authority.
- Consequences: v1 rows remain historical compatibility only and cannot silently run under v2.
  Migration 004 is immutable; migration 005 is additive. The old generated search document stays
  until mutable deployments prove zero open v1 rows. Live v11 shows zero routine Proposition basis,
  but that result alone is not semantic qualification because durable-holding and checkpoint recall
  remained weak.
- Evidence: migration 005, focused frontier/workflow/replay tests, the provider-hidden v9/v11
  selectivity receipts and the preserved v11 database.

## DEC-20260814-069 — Reserve CompanyYear Search-follow-up headroom with a local bound

- Status: accepted and implemented
- Context: v10's 40,000-character initial bootstrap was valid, but one model-directed Search added
  enough optional context to render a mandatory follow-up at 61,143 characters, above the unchanged
  60,000 hard limit.
- Decision: keep the canonical Retriever and global Semantic defaults unchanged. Freeze only the
  CompanyYear evaluation configuration at four Search results and 2,000 Search characters while
  retaining the 40,000 bootstrap ceiling and exact 60,000 rendered-prompt preflight.
- Rationale: a whole-turn limit needs reserved capacity for the next legal protocol transition.
  Tightening the evaluation-only optional Search delta is the smallest repair; changing mandatory
  closure, canonical retrieval or the safety limit would weaken a different invariant.
- Consequences: configuration v4 is digest-separated from preserved v10. Fresh v11 reached all
  1,000 signals with a 56,378-character maximum and no prompt quality stop.
- Evidence: preserved v10 state quality stop, focused configuration regression and the v11
  model-call ledger.

## DEC-20260814-070 — Classify provider failures before any narrower retry

- Status: accepted and implemented for classification; protocol repair remains evidence-gated
- Context: v9 retained only a generic Codex CLI protocol exception, so model-quality, transport and
  deterministic system failures could not be separated safely. v11 then produced 31 failures out
  of 97 calls after typed classification.
- Decision: persist stable transport, execution and protocol failure categories on every physical
  evaluation call. Do not add a blind extra retry. A schema-only retry is eligible only after the
  exact validation location/type can be recorded safely and a focused replay proves that one
  constrained protocol correction succeeds without changing semantic policy or crossing a
  committed effect.
- Rationale: the existing assimilation workflow already retried failed batches once. Twelve batches
  exhausted that retry on the same `protocol_schema_invalid` class; repeating an unchanged prompt
  again would increase spend without addressing the defect.
- Consequences: v11 cleanly distinguishes provider-schema failures from canonical or policy
  failures, but it is not I11-qualified. Capturing validation issue codes and proving a constrained
  response-format retry is the next bounded reliability task.
- Evidence: `model-calls.jsonl`, 31 typed failures, 12 failed batches, one remaining retryable batch
  and zero running Semantic rows in the preserved v11 database.

## DEC-20260815-071 — Prove the semantic core before persisting Object observations

- Status: complete; paired P4 failed the material-value gate and the active dossier is retired
- Context: v11 contained routine copying but missed durable holdings while 31 of 97 physical model
  calls failed the oversized response schema. Earlier whole-finalization repair destroyed a compact
  six-action synthesis and expanded it into nineteen record-level memories. The proposed persistent
  “residual” Object view was also inconsistent: a residual depends on current Propositions and
  Investigations even though the design tried to invalidate it independently of them.
- Decision: implement capability-shaped provider schemas, zero-to-many localized repair and an
  on-demand handle-only Object dossier as the complete initial core. Do not add an Object-view
  migration, cursor, rebase, worker or convergence subsystem before the dossier passes a paired
  semantic-value gate. If persistence is later justified, persist only an Evidence-derived,
  source/time-qualified Object Observation View. Keep current Propositions and Investigations in
  separate prompt lanes; the view is noncanonical and never citation authority.
- Rationale: the smallest testable question is whether a simpler provider boundary, stable repair
  and better organization of existing governed records recover useful semantic behavior. Building
  persistence first would make the cause of any improvement or failure harder to identify and could
  create another stale truth-like layer.
- P4 outcome: the 12-call paired assay had 12/12 successful structured responses, zero authority
  failures in both lanes, no increase in routine copying or protocol errors, preserved plural
  disagreement and 5.8514% dossier prompt growth. It produced zero strict improvements in the two
  required hard cases. Both delayed relevance and distributed cross-Object emergence still ignored
  the older Evidence. The dossier sometimes changed output topology and improved the disagreement
  case, but those secondary effects do not satisfy the predeclared gate.
- Consequences: select the plan's first outcome: the dossier adds no qualifying material value.
  Stop constructing it in the active Semantic Loop, cancel persistent Object Observation Views,
  do not start P5 or a CompanyYear continuation, and retain only evaluation compatibility until the
  frozen receipts no longer need it. Capability-shaped calls, localized repair and Investigation
  auto-carry remain active because their independent proof does not depend on the dossier result.
- Evidence: reviewer amendments accepted on 2026-08-15; the preserved pre-inference failed receipt
  `object-dossier-p4-v1-gpt-5-6-sol-medium-20260815.json`; the successful paired receipt
  `object-dossier-p4-v2-gpt-5-6-sol-medium-20260815.json` (SHA-256
  `8683d929eda8a11c7bc5aa68491716d0a19affaaf5660c776be4b17b7ed0081e`); and authoritative
  score-v3 reanalysis (SHA-256
  `a43779e792d4d65d5373af1a9f9eecb05a573e51345c1b6aced53c70859eb544`).

## DEC-20260815-072 — Use minimal Object state to ask precise historical questions

- Status: accepted and implemented provider-free
- Context: P4 showed that presenting already-issued historical Evidence in an Object dossier did
  not make the model use it. In both required hard cases the model cited only the current trigger.
  The deeper missing mechanism was not an index but continuity: a routine observation could be
  semantically relevant to an Object without yet deserving canonical Memory, and a later trigger
  had no compact orientation from which to ask why an older observation had become important.
- Decision: persist one access-scoped, append-only, full-replacement noncanonical working-state
  summary for each trigger-touched Object. Freeze the state supplied to a Semantic run in its
  journal. Let the same model turn compare new Evidence with that state and issue precise
  Object-relative Search questions for prior support, counterevidence or alternative explanation.
  State updates must name an issued target, cite current trigger Evidence, cite Evidence bound to
  the target and pass action-local Person identity authorization. Object state is never Evidence,
  Proposition basis, answer authority or lifecycle authority; canonical Memory must still cite the
  original Evidence returned by Retrieval.
- Rationale: this is the smallest executable form of the Object-centered hypothesis. It reuses the
  current Object bindings, Search protocol, canonical exposure, admission and replay mechanisms.
  One effect table and one flat call preserve semantic potential without adding an Observation-View
  projection, cursor, rebase, background worker, ontology or second semantic engine.
- Consequences: prompt v12 replaces active prompt v11; the active composition root supplies the
  Object-state store; write outcomes may contain Memory, Object-state and compatible Investigation
  receipts; CompanyYear runtime/configuration digests change and no prior execution may resume.
  State is conservatively isolated by the exact principal access-scope digest and has no explicit
  clear/delete operation in this version. Cross-principal sharing and state retirement remain
  evidence-gated. DEC-20260815-071 still governs the failed dossier and cancelled Observation View;
  this decision does not restore either one.
- Lifecycle inventory: add migration 006, the state store/contracts and `update_object_state`;
  modify runtime, admission, journal, provider, composition, CompanyYear prompt selection, tests and
  the public snapshot; preserve Evidence/Objects/Memory/Search/Investigations, capability calls,
  localized repair and historical receipts; keep dossier construction retired and TODO-031
  cancelled; do not add cursors, rebase, workers, convergence or background scans.
- Evidence: the provider-free runtime regression in
  `tests/semantic_loop/test_runtime_loop.py` proves that early Evidence omitted from a later
  bootstrap becomes the cited basis of a later old-plus-new Proposition after a state-prompted
  precise Search. Store, admission, provider, composition, migration, replay and access tests pass;
  I0-I10 and all 531 tests pass. No real model was selected or called.

## DEC-20260816-073 — Repair all independently invalid siblings in one local turn

- Status: accepted, implemented and exercised in the verified 450-signal live checkpoint
- Context: the first prompt-v12 live attempt reached 910 durable signals with no provider/schema
  failures, but 27 of 182 assimilation batches exhausted the single semantic repair. Receipts show
  that admission failed fast on one invalid call, the provider repaired only that call, and a
  different frozen sibling then failed. The terminal quality stop was separate: it compared the
  raw one-call repair response with the original five-call response even though runtime had safely
  recombined four frozen siblings and committed the intended topology.
- Decision: validate all independently bindable state, Investigation and Memory calls before any
  effect, collect their typed admission failures, and issue one repair scope containing every
  invalid ordinal. Continue to freeze every valid sibling, allow zero-to-many replacements only in
  that scope, revalidate the recombined response, and retain the existing one-repair maximum. Score
  topology against that effective recombined response rather than the raw replacement fragment.
- Rationale: this matches the existing localized-repair contract and uses the model for one bounded
  semantic rewrite while keeping trusted validation authoritative. Raising the repair count would
  waste calls and still serialize independent failures; weakening grounding would trade quality for
  unsafe writes.
- Consequences: error receipts may name multiple invalid ordinals and carry one compact
  ordinal-qualified issue string. Drift evaluation must parse those ordinals. No schema, provider
  tool, prompt version, canonical primitive or admission rule changes. Cross-call conflicts remain
  a later whole-set validation after every individual call binds.
- Evidence: the 910-signal v12 bundle, its final successful five-call/four-frozen-sibling repair,
  the 27 failed-run attempt sequences, and focused runtime/evaluator regressions.

## DEC-20260816-074 — Merge exposure-local Evidence binding authority monotonically

- Status: accepted, implemented and exercised in the verified 450-signal live checkpoint
- Context: the first post-repair live bundle failed deterministically after 35 durable signals when
  Search returned an Evidence handle already visible at bootstrap. `ExposedEvidence` contains only
  the bound Objects visible in that particular context. Search legitimately exposed another bound
  Object for the same Evidence, but the generic record merger required byte-equivalent records and
  treated the larger visible subset as a canonical identity conflict.
- Decision: when snapshot, handle and canonical Evidence ID match, merge `bound_object_ids` by
  deterministic union. Merge exposed Objects first and let `CanonicalExposure` revalidate that every
  authorized binding remains inside the merged Object exposure. Continue to reject a shared handle
  that resolves to any different Evidence ID.
- Rationale: the identity firewall needs action-local Evidence-to-Object authorization, while each
  Retrieval result remains independently access- and budget-closed. A later Search can safely add
  visible authority but must never remove earlier authority or reinterpret identity.
- Consequences: no new primitive, schema, prompt or provider field. The special merge applies only
  to `ExposedEvidence` and the corresponding model-facing `ContextEvidence` binding subset. An
  expanded binding is emitted as a Search delta so the model sees the new relationship. Objects and
  Propositions retain exact equality on duplicate handles.
- Evidence: immutable failure receipt `failure-b570c18cf17a.json`, retained database and portable
  state at `next_ordinal=36`, plus focused monotonic-union and conflicting-Evidence regressions.

## DEC-20260816-075 — Provider deadlines own the entire CLI process group

- Status: accepted, implemented and exercised in the verified 450-signal live checkpoint
- Context: the machine slept during a live provider call. When execution resumed, Python's
  `subprocess.run(..., timeout=...)` killed the Node wrapper but the actual Codex binary survived as
  an orphan with `ppid=1`. The main execution then began its next tracked call, temporarily violating
  the single-call and physical-call-accounting boundary.
- Decision: start every Codex CLI invocation in a new process session. On timeout, signal the whole
  process group with `SIGTERM`, allow one second for cleanup, then send `SIGKILL` to the group and
  reap the wrapper before raising the existing typed timeout.
- Rationale: a timeout is not settled while any provider descendant remains capable of returning a
  response or consuming external capacity. Killing only the wrapper makes receipts and the physical
  call cap incomplete.
- Consequences: the provider API, timeout value and failure category do not change. This transport
  remains POSIX-bound like the current CLI/PostgreSQL runtime. Focused proof launches a real wrapper
  plus child process and verifies the child no longer exists after timeout.
- Evidence: the preserved post-sleep execution process tree and the process-group timeout regression.

## DEC-20260816-076 — Adjudicate semantic Search Evidence before persistent uncertainty

- Status: accepted and implemented provider-free; live semantic quality remains unqualified
- Context: the preserved 450-signal run asked precise multi-need questions, but the mixed optional
  allocator allowed Propositions to consume the small result/character window before per-need
  Evidence reached the model. Investigations then accumulated without a durable distinction
  between local settlement and reusable learned structure. Candidate generation, access filtering
  and canonical hydration were not shown to be the primary defect.
- Decision: keep Answer retrieval Proposition-first, but give assimilation and Investigation Search
  one eligible Evidence floor per information need before optional Proposition/fill capacity.
  Protect those selections through final assembly and emit a typed omission when a hard character
  or result bound still prevents delivery. Require Search before opening persistent uncertainty,
  advance no-progress when a surfaced Investigation receives no semantic update, suppress repeated
  unproductive focus, and persist resolution durability as `local_only` or
  `reusable_structure`. A reusable resolution must name issued current Memory or accompany an
  overlapping admitted Memory action.
- Rationale: this repairs the measured transition using the current Retriever, Semantic Loop,
  Investigation store and trusted admission. It does not create another retrieval domain, learned
  ranker, canonical noun or deterministic semantic classifier. It also keeps local operational
  evolution in Object state while making reusable settlement auditable.
- Consequences: CompanyYear uses the already-supported two Search rounds with two questions each;
  the public Search contract retains four-question capacity for answering/compatibility. Prompt v13
  makes same-run adjudication explicit. Migration 007 adds nullable backward-readable settlement
  columns. Candidate generation is unchanged unless a future expert-labeled funnel shows recall or
  ranking failure. Historical receipts remain immutable.
- Evidence: focused Retrieval/runtime/provider/store/workflow tests, the provider-free I0-I10
  chain, the full fixed-hash suite, and immutable read-only replay
  `artifacts/evaluation/retrieval-forensics/object-state-v12-450-delivery-replay-v1.json`. The replay
  increased selected Evidence from 67 to 159 across 69 replayable Searches, increased needs with
  Evidence from 62 to 140, reported 128 typed character-budget omissions and changed no monitored
  database row count. This is delivery proof, not relevance labels or live-model qualification.

## DEC-20260816-077 — Increase only the next CompanyYear execution envelope

- Status: accepted and implemented; not live-qualified
- Context: after the provider-free adjudication repair, the user explicitly requested ten-signal
  batches, 25,000 bootstrap characters, 4,000 Search characters and a 100,000-character total
  rendered-prompt breaker for the next CompanyYear run.
- Decision: make those the CompanyYear configuration-v5 and CLI defaults. Retain four Search
  results, two questions per Search and two rounds per Semantic run. Keep the 100,000 breaker local
  to the CompanyYear live CLI rather than changing `CanaryQualityThresholds` for unrelated assays.
- Rationale: one authoritative `CorpusExecutionConfig` now supplies batch/bootstrap defaults to the
  CLI, avoiding duplicate values. The only CompanyYear-specific value not represented there is the
  pre-provider total prompt breaker, which remains one explicit named CLI constant.
- Consequences: next-run configuration and runtime digests differ from every preserved bundle; no
  old run may resume across these bytes. Larger batches and prompt headroom may increase model cost
  and semantic density, so Stage A must measure them rather than infer improvement. No provider,
  Retrieval candidate pathway, schema or authority boundary changes.
- Evidence: configuration and CLI focused tests plus the provider-free repository gate. No real
  model was called by this amendment.

## DEC-20260816-078 — Accumulate Object state through issued prior support

- Status: accepted and implemented provider-free; fresh live quality remains unqualified
- Context: the 100-signal Stage A run grounded every Object-state summary, but 54 of 57 updates
  cited only current-batch Evidence and 52 changed the headline status. The model received the
  prior noncanonical summary but not the issued Evidence handles supporting it. Because state text
  is deliberately not citation authority, safe carry-forward was impossible unless the model
  independently rediscovered the old Evidence.
- Decision: retain one compact full-replacement state summary and the existing flat
  `update_object_state(object, summary)` response. Add only `supporting_evidence_handles` to the
  provider-visible prior-state context, limited to prior support already issued in the frozen
  exposure. Prompt v14 requires the replacement to preserve still-useful independent dimensions,
  revise only what new Evidence changes, qualify source-local disagreement and cite prior support.
  When required prior support is not issued, the model must use existing Search before replacing
  the state.
- Rationale: this fixes the missing provenance seam without typed state slots, automatic Evidence
  union, a new state schema, another retrieval pathway or a more structured model response. Opaque
  handles preserve the existing authority boundary, and trusted admission still binds every cited
  handle to canonical accessible Evidence.
- Consequences: an empty support-handle list explicitly means the prior state is orientation only,
  not usable factual support. Search can add the old Evidence to the same run, after which the
  state context exposes its issued handle. Prompt/runtime/configuration digests change, so no
  historical live bundle may resume on these bytes. State remains noncanonical and full
  replacement; history remains in append-only effects and Evidence.
- Evidence: provider projection, request-closure and runtime Search-then-synthesis tests, the
  44,922-character CompanyYear-sized prompt proof, Ruff, strict mypy, architecture, regenerated
  public contracts, I0-I10 and all 552 tests. No live model was called by this repair.

## DEC-20260817-079 — Make State primary model context without making it factual authority

- Status: accepted; first bounded slice implemented provider-free, later authority phases deferred
- Context: prompt v14 treated Object State as noncanonical orientation but required every carried
  clause to cite already-issued prior Evidence. That preserved proof semantics by pushing the model
  back toward the large Evidence catalog and made State behave like another citation surface. The
  accepted State-first direction instead needs compact current understanding to orient normal
  processing while keeping exact Evidence inspection available when warranted.
- Decision: normal State updates are uncited full replacements. Trusted admission, not model text,
  records the model-visible Evidence and frozen Object bindings that formed each version. The model
  sees current/previous trigger Evidence, direct reconciliation basis Evidence and explicit Search
  deltas rather than every Evidence item in the trusted retrieval closure. Search deltas are
  computed relative to that model-visible baseline. State remains noncanonical: it cannot yet serve
  as Proposition basis or answer authority. Company State, State basis, State-backed answers,
  lineage expansion and Investigation survival remain separate evidence-gated work packages.
- Rationale: this uses the existing State store, Semantic Loop, Retrieval, journal, admission and
  provider projection. It removes State citation burden and prompt bulk without creating another
  retriever, relationship ontology, Compass primitive, scheduler, feature flag or dual runtime.
- Supersession: this replaces DEC-20260816-078's provider-visible support handles and mandatory
  citations for carried State meaning. It preserves that decision's append-only State history and
  internal formation Evidence, historical migration/receipts and exact Search fallback.
- Consequences: prompt v15 and the public turn contract change. Hidden trusted bootstrap Evidence
  cannot be used by a model action until Search returns it; the runtime still retains it for trusted
  validation. Existing cited historical State-response JSON remains readable. No schema changes in
  the first slice. Live bundles from older prompt/runtime digests remain non-resumable.
- Evidence: focused tool/admission/runtime/provider/projection/reconciliation/Investigation tests,
  contract snapshot, static checks and the complete provider-free gate. No live provider call was
  made.

## DEC-20260817-080 — Separate State visibility from State mutation authority

- Status: accepted and implemented; Company-State v1 was evaluated live and not promoted
- Context: S2 needs to compare the same semantic turn with and without the root Company's State,
  while normal Object processing must never mutate that Company State. The existing turn contract
  required every visible `ObjectLocalStateContext` Object to also appear in
  `object_state_target_handles`, conflating read context with write authority.
- Decision: an Object-local State context may reference any Object issued in the turn's trusted
  Object closure. Only `object_state_target_handles` authorizes `update_object_state`, and the
  provider's strict output schema continues to enumerate only those targets. Company State is added
  only to frozen evaluation requests; the production runtime does not load or update it.
- Rationale: this is the smallest change that permits a fair read-only Company-State A/B. It reuses
  the existing Object, State context, target-handle contract and provider schema instead of adding a
  Company context field, Compass primitive, feature flag, alternate prompt or mutation service.
- Consequences: a turn can contain more read-only State contexts than mutable State targets, but
  every context Object must still be issued and unique. No schema, migration, composition root,
  Retrieval path or persistent State behavior changes. Model-quality improvement is not inferred
  from provider-free prompt projection.
- Evidence: strict provider-schema proof keeps only Atlas mutable while rendering Northstar Systems
  State; four paired prompt fixtures preserve equal Evidence and target authority; multi-turn Atlas
  and Helios runtime proof preserves four semantic sections, correction and no-change behavior; the
  complete provider-free gate passes all 555 tests. The later eight-call live assay exercised this
  boundary without granting Company mutation authority and is governed by DEC-20260817-081.

## DEC-20260817-081 — Do not promote the first Company-State orientation

- Status: accepted from one bounded live assay; representation revision remains open
- Context: S2 required measured semantic value before a root Company State could enter normal
  Object processing or before the plan crossed into State-lineage schema work. Provider-free proof
  established fair read-only wiring but could not show whether the model would use company-level
  relationships when updating one Object.
- Decision: do not load the evaluated Northstar Systems State in production and do not begin S3
  under the current plan. Preserve the existing read/write separation and evaluation runner, but
  require a new provider-free representation hypothesis and a separately authorized paired assay
  before reconsidering Company orientation. Alternatively, proceeding with Object State while
  abandoning Company orientation requires an explicit revision to the accepted S2-to-S3 sequence.
- Rationale: all eight `gpt-5.6-sol`/medium calls succeeded, Company State added only 638–644 prompt
  characters and caused no frozen-score regression, but it missed the decisive deployment case in
  exactly the same way as the baseline: neither State connected the two-week production delay to
  downstream expansion. The nominal disagreement improvement came from the frozen lexical scorer
  accepting `disagree` while rejecting the baseline's equivalent `does not align`; it is not strong
  causal evidence for the added Company State.
- Consequences: prompt v15, the existing Object State store, canonical Evidence/Proposition/answer
  paths and production composition remain unchanged. No migration, Company-State scheduler,
  Compass primitive, feature flag, dual read/write path or cleanup debt is introduced. S1 and the
  S2 provider-free State-evolution proof remain valid; only Company-State promotion failed.
- Evidence: `scripts/run_state_first_company_state_assay.py`,
  `artifacts/evaluation/state-first-company-state-ab-v1-live-20260817.json`, its zero-call analysis
  receipt, the four focused assay tests and the complete 558-test provider-free gate.

## DEC-20260817-082 — Advance Object-State lineage independently; stop at the failed S4 live gate

- Status: accepted and implemented through S4 execution; S4 promotion rejected
- Context: DEC-20260817-081 correctly rejected the first Company-State representation, but its
  original sequencing paused all Object-State lineage work. The reviewer and user clarified that
  optional Company orientation must not block exact lineage, prompt simplification or longitudinal
  proof for ordinary Object State. The user authorized that implementation with assimilation
  batches fixed at exactly ten.
- Decision: keep Company State evaluation-only and independently implement the smallest S3 lineage
  delta on the existing State effect/store. Record exact role-separated model-visible Evidence,
  visible immutable Proposition versions, activated Investigation digest and exact turn digest;
  expose exact version inspection and a bounded Evidence-impact query. Use no future-only Company
  version field until a canonical Company-State producer exists. Supersede prompt v15 with one
  capability-shaped v16 composer, then run one frozen 50-signal assay as five exact ten-signal
  batches. Stop before S5-S7 if its live semantic gate fails.
- Rationale: formation lineage is a current integrity and correction requirement for ordinary
  State, while Company orientation is an optional semantic hypothesis. Coupling them would make a
  failed optional representation block necessary State accounting. Conversely, passing mechanics
  with scripted responses cannot justify State answer or Proposition authority when the real model
  still copies routine records and obsolete correction history.
- Consequences: S3 is implemented provider-free through forward-only migration 008, admission,
  store, replay, export, access and contract tests. The provider-free S4 harness passes. The bounded
  `gpt-5.6-sol`/medium assay completed five exact batches and six calls but failed every frozen State
  quality batch through record-copying, obsolete-value narration or missed designed Search.
  Therefore S4 is not promoted and S5 State-backed answers, S6 State-basis Propositions, S7
  Investigation retirement and Q1 scaling remain unimplemented. A narrow State-retention repair
  and corrected historical-reactivation fixture must pass provider-free before another separately
  authorized live assay.
- Supersession: this revises only DEC-20260817-081's sequencing statement that S3 must wait for
  Company orientation. It preserves the decision not to load or automate Company State.
- Evidence: migration 008; focused State/admission/runtime/prompt/migration/export tests;
  `artifacts/evaluation/state-first-object-longitudinal-v1/provider-free-receipt-v3.json`; and the
  negative `artifacts/evaluation/state-first-object-longitudinal-v1/live-receipt.json`.

## DEC-20260817-083 — Accept the State-retention repair; keep S4 blocked on exact Search delivery

- Status: accepted through one provider-free and one bounded live assay; S4 promotion rejected;
  immediate next-step sequencing superseded by DEC-20260817-084
- Context: the first longitudinal live run copied routine records, narrated an obsolete value and
  retained the dormant Falcon clause before it became relevant. Its late triggers also disclosed
  Falcon/failover, so Search was not causally necessary. The user authorized the narrow repair with
  batch size fixed at ten and a fresh capped live assay.
- Decision: supersede prompt v16 with v17 using only four measured rules on the existing composer:
  State excludes routine/no-change administration, replaces corrected meaning without obsolete
  narration, omits dormant contingencies until activated, and may use a stable unique requirement
  identifier without adding a broader Object constraint. Version the assay as v2. Keep 50 signals
  in five exact batches of ten; expose `Redwood CR-17` but never Falcon/failover in the late triggers
  or Search question; require Falcon to be absent from State versions 1-4 and exact signal-10
  Evidence to appear in the version-5 Search formation lineage. Do not promote S4 unless the live
  run passes that causal gate.
- Rationale: this removes the prior fixture circularity without adding a State schema, classifier,
  retriever, ranking model or feature flag. A neutral record label lets the model ask a precise
  historical question without revealing the answer. Exact formation lineage makes the success
  condition inspectable rather than inferred from matching words in the final State.
- Consequences: provider-free v2 passes. The live run proves the State-retention repair but not
  historical reactivation: the model named Atlas in its Search, and the bounded result contained
  eight existing Propositions plus four Evidence candidates while omitting signal 10. It correctly
  left CR-17 unresolved. S4 remains blocked; S5-S7 and Q1 remain unimplemented. The next work is a
  provider-free candidate-to-delivery replay with those nine live-created Propositions present,
  followed by the smallest evidence-backed Retrieval repair if required. No further prompt change
  or live call is authorized by this decision.
- Evidence: commit `7769b72`; the complete 563-test gate;
  `artifacts/evaluation/state-first-object-longitudinal-v2/provider-free-receipt.json`; and negative
  `artifacts/evaluation/state-first-object-longitudinal-v2/live-receipt.json` plus its incremental
  model-call log.

## DEC-20260817-084 — Prove State-first semantics under a perfect-Retrieval control before repair

- Status: accepted and executed provider-free and live; causal hypothesis passed, strict aggregate
  live gate rejected
- Context: prompt v17 fixed the measured State-retention failures and caused the live model to ask
  the intended historical question, but real Retrieval omitted signal-10 Evidence under mixed
  Proposition/Evidence competition. Repairing Retrieval immediately would change two variables at
  once: historical delivery and the downstream semantic behavior that has not yet been observed with
  the needed Evidence actually present.
- Decision: defer the Retrieval precision repair to TODO-20260817-037. First reuse the existing v2
  50-signal corpus and five exact ten-signal batches as a perfect-Retrieval control. The model must
  independently request the CR-17 Search. Only that Search may activate an evaluator-hidden mapping
  to exact signal-10 Evidence, which must then pass through the ordinary canonical exposure,
  model-visible delta, trusted admission and immutable State-lineage path. Run a provider-free
  mechanical gate first. A real-model control requires fresh explicit authorization and the existing
  physical-call cap.
- Rationale: this is an ablation, not a replacement retriever. It isolates whether the State-first
  system works when the one known retrieval failure is removed, while retaining natural question
  formation, access closure, handle issuance, Search journaling, State formation and scoring. It
  avoids speculative ranking work and avoids leaking the historical answer through the prompt or
  late triggers.
- Consequences: an oracle-control pass may be reported only as downstream semantic success under a
  perfect-Retrieval assumption. It cannot promote integrated S4, current Retrieval, S5-S7, Company
  State or Q1. A failure localizes the next repair downstream and leaves Retrieval unchanged. After
  the control succeeds or falsifies the hypothesis, resume the preserved nine-Proposition replay and
  change only the first measured Retrieval loss point.
- Lifecycle: add at most one evaluation-only retrieval decorator or fixture plus focused receipt
  assertions; modify the longitudinal runner only if needed to select that control. Preserve the
  production composition root, `PostgresRetrieval`, prompt v17, schemas, migrations, configuration,
  public contracts, failed live receipts and retained databases. Add no feature flag, alternate
  runtime retrieval path or compatibility branch. Delete the evaluation control after the integrated
  gate no longer needs the ablation, while preserving its versioned receipt.
- Provider-free result: the control uses the natural live Atlas/Redwood CR-17 question. Ordinary
  Retrieval returns twelve candidates without signal 10. The evaluator then exact-selects signal 10
  through the same `PostgresRetrieval` canonical hydration, restores the original model-authored
  question and twelve-result bound, and returns the bundle through ordinary exposure, Search
  compaction, admission and immutable State lineage. Falcon/failover is absent from the initial
  batch-5 model view and present only after Search. All five exact ten-signal batches pass in six
  model-shaped calls, with signal 10 among version 5's five Search Evidence IDs.
- Live result: the fresh `gpt-5.6-sol`/medium run completed all 50 signals in five exact batches of
  ten and seven successful physical calls under the cap of ten. The model independently asked the
  intended neutral CR-17 question. Ordinary Retrieval returned twelve results without signal 10;
  the control returned twelve with signal 10. The answer was absent before Search, present
  afterward and incorporated into a correct version-5 State whose immutable Search lineage contains
  the exact Evidence. The strict aggregate receipt remains `passed=false`: batch 1 used `while`
  rather than the frozen `conflict`/`mismatch` tokens, batch 4 used `ruled out` rather than
  `disproved`, and batch 3 made one additional historical-outage Search where the frozen gate
  expected zero. Preserve all three diagnostics; do not revise the scorer after observing them.
- Consequence of the live result: the downstream historical-reactivation hypothesis is established
  under the explicit perfect-Retrieval assumption, so TODO-20260817-037 may resume. Integrated S4
  remains unpromoted because ordinary Retrieval still misses the required Evidence. The extra
  batch-3 Search is a separate Search-efficiency diagnostic, not a reason to obscure the controlled
  batch-5 success or broaden the first Retrieval repair.
- Evidence: the user-directed sequencing change; DEC-20260817-083; the negative v2 live receipt and
  retained nine-Proposition database; focused control regression; and
  `artifacts/evaluation/state-first-object-longitudinal-v2/perfect-retrieval-control-provider-free-v1.json`
  with SHA-256 `236b9f602bada8d98d489bd64d3be4c9648d89d3c3893d2c11b69f75314eef62`;
  and the immutable negative live control receipt
  `artifacts/evaluation/state-first-object-longitudinal-v2/perfect-retrieval-control-live-v1.json`
  with SHA-256 `0655259b9413e88c980a49d6933dc2586cc33ee6431043869cdd877f60bd869d`.
- Supersession: this changes only DEC-20260817-083's instruction to repair Retrieval immediately.
  It preserves the negative integrated S4 result and the measured Retrieval failure.

## DEC-20260817-085 — Make perfect Retrieval a broader downstream reference gate

- Status: accepted and implemented provider-free; two-run live qualification completed negative
- Context: the live CR-17 control proved one causal path: when exact historical Evidence crosses the
  normal model boundary, State incorporates it correctly with immutable lineage. It did not prove
  correction after retrieval, multiple independent historical needs, cross-Object dependencies,
  access-safe non-disclosure, replay or Search discipline under the same controlled condition. The
  user wants those downstream behaviors qualified before real Retrieval is repaired so later
  failures can be localized quickly.
- Decision: defer TODO-20260817-037 again and build one frozen evaluation-only reference gate with
  batches of exactly ten. Reuse the existing longitudinal runner, `PostgresRetrieval`, exact-reference
  hydration, Semantic Loop, admission, Object-State store, journal and semantic-obligation scorer.
  The gate must cover retained current state, clean source correction, dormant historical activation,
  a second cross-Object historical activation, access-safe refusal of a relevant restricted fact,
  compactness, no citations in State, exact formation lineage, required-versus-unnecessary Search
  counts and journal replay. Provider-free contract-perfect responses run first. No live execution is
  authorized by this decision.
- Perfect-Retrieval boundary: the control may act only after a model-authored question matches a
  frozen neutral identifier without answer terms. It must execute ordinary Retrieval first, preserve
  the frozen snapshot and normal budgets, hydrate through canonical Retrieval and leave access
  enforcement intact. It may guarantee delivery only for authorized target Evidence. It must record
  pre-Search visibility, ordinary delivery, controlled delivery, model-visible delivery and State
  lineage separately. It may not preload an answer, author a Search, inject State text or expose a
  restricted record.
- Gate: every frozen provider-free batch passes its predeclared semantic obligations and forbidden
  meanings; every expected Search occurs exactly once and no other Search occurs; authorized targets
  become visible only after Search and enter immutable State lineage; the restricted target remains
  invisible and absent from lineage; every ten-trigger State effect replays without another model
  call. The receipt and scorer are frozen before any later live run.
- Lifecycle: add only evaluation constants, runner wiring, focused tests and a versioned provider-free
  receipt. Modify no production composition root, Retriever, prompt, schema, migration, configuration
  or public contract. Supersede only the immediate sequencing in DEC-20260817-084 and TODO-20260817-037.
  Preserve all v2 controls, failed receipts, call logs and retained databases. Delete the evaluation
  controls after ordinary Retrieval passes the same reference cases and no differential diagnosis
  depends on them; preserve the versioned receipts. Live repetition, integrated S4, S5-S7, Company
  State and Q1 remain separate gates.
- Provider-free result: the frozen reference processed 50 public signals in five exact batches of ten
  plus one separately seeded restricted record. It completed eight model-shaped calls under the cap
  of ten with Search counts `[0, 1, 0, 1, 1]`. Ordinary Retrieval already returned the Cobalt target;
  it missed the independent Silverline target, which the control delivered through authorized
  canonical hydration while keeping twelve results. The later Cobalt and contract revisions removed
  Aster and `$4.0 million` cleanly. The restricted Amber target remained inaccessible, absent from the
  model view, State and lineage. All semantic obligations, forbidden meanings, compactness,
  citation-free State, exact-ten trigger lineage and zero-call journal replays passed.
- Fault result: two deterministic negative controls also pass as evaluators: skipping the required
  Cobalt Search produces a localized Search/visibility/lineage failure without crashing, and adding
  the inaccessible board-approval term produces the predeclared `forbidden_current_meaning` failure
  while the target remains absent from visibility and lineage.
- Evidence: provider-free receipt
  `artifacts/evaluation/state-first-perfect-retrieval-reference-v1/provider-free-receipt.json` with
  runtime digest `14585ad8184a7325d57ac0f2bff2c16b309dbf7143549b2d1c1ed8b60a2ed5fe`,
  corpus digest `fef5546e4c5a426897fd923a0ed451869d733ccae1cc774d20bbc1230b93f382`
  and file SHA-256 `2acea16c1eaf534ed91c3bb21c5289e193844dab329371d484acdde7c647ccaa`;
  retained database `fyralis_perfect_retrieval_reference_pf_v1`; focused eight-test assay gate; and
  the complete Ruff, strict mypy, architecture/contracts, I0-I10 and 568-test repository gate.
- Live authorization: on 2026-08-17 the user authorized the frozen reference gate to proceed. Run
  exactly two independent `gpt-5.6-sol`/medium executions against fresh databases, keeping the
  corpus, semantic obligations, batches of ten and ten-physical-call limit unchanged. Preserve each
  receipt, incremental model-call log and database whether it passes or fails. Do not revise the
  frozen scorer between executions. This authorization changes only the evaluation runner's model
  selection; production composition, Retrieval, prompts, contracts, schemas, migrations and
  configuration remain unchanged.
- Pre-live proof: the live selection reuses `EvaluationOnlyModelAdapter` and `CodexCliProvider`,
  changes no semantic execution path and pins `REFERENCE_PHYSICAL_CALL_LIMIT` at ten. The exact
  runtime digest `8816341546a71341f9bdc15e3150e8a8e7d8561bb41e2513fdb4a2d5c9c7d305`
  passes the focused eight-case reference suite and the complete 568-test provider-free repository
  gate before either authorized execution.
- Live result: both independent `gpt-5.6-sol`/medium runs completed all 50 public signals in five
  batches of ten, used eight successful calls under the cap of ten and produced the exact Search
  pattern `[0, 1, 0, 1, 1]`. Both aggregate receipts are `passed=false`: run 1 passed only batch 5;
  run 2 passed no complete batch. Both preserved compact citation-free State, exact-ten formation
  triggers, Search lineage, replay and restricted Amber non-disclosure. The authorized targets were
  returned ordinarily after Search, so the control did not inject them.
- Failure interpretation: both runs prematurely copied dormant Cobalt/Aster and Silverline meaning
  into State and current Propositions during batch 1, contrary to the State prompt. The evaluator's
  Evidence-only pre-Search visibility check therefore overstates causality because the answers were
  already model-visible through prior State and Propositions. Both databases contain direct-fact
  Proposition proliferation (13 and 14 rows) and zero retirements, leaving the original `$4.0
  million` and Aster meanings current after corrected Evidence. Run 2 also revived those stale
  meanings in Orion State after the Silverline Search. These are system/gate failures, not Retrieval
  misses. Exact lexical obligations additionally rejected semantically adequate wording such as
  granted clearance, no record, withdrawn Friday request and explicit dates; preserve those as
  scorer diagnostics rather than silently changing v1.
- Consequence: the system is not qualified as perfect under perfect Retrieval. Keep ordinary
  Retrieval repair deferred. The next provider-free work must use the existing prompt, State,
  Memory reader and obligation machinery to (1) make dormant direct facts stay in Evidence rather
  than State or Proposition, (2) prevent Search from reviving superseded meaning, (3) evaluate
  model-visible pre-Search meaning across Evidence, State and Propositions, and (4) score current
  Proposition correction as well as Orion State. Version any corrected gate and require fresh live
  authorization after the complete provider-free repository gate passes.
- Live evidence: `live-run-1.json` and `live-run-2.json` have SHA-256
  `2257b6f8259a5531db94fca9c1514fbd192df94f597cb6657504df91015bb8bd` and
  `a528f386754dc929b3acc903d9b2ac52a7795e0ba0af2846eac8cff57d646a4c`; their eight-record
  incremental logs have SHA-256
  `82a64c275360c7a9696b4504a09c670d502b510bc56a3807427a39f8c96de689` and
  `36d8c8ed9031b33ee44b3c415552407b0c35e9e9b4f25a91f2eab158aa65a0f2`.
  Databases `fyralis_perfect_retrieval_reference_live_v1` and
  `fyralis_perfect_retrieval_reference_live_v2` are retained.

## DEC-20260817-086 — Separate local relevance from durable reuse in prompt v18

- Status: accepted and implemented provider-free at the prompt boundary; corrected reference gate
  and live behavior remain unproven
- Context: prompt v17 told State to omit dormant contingencies and recover their exact Evidence when
  activated, while the Memory section admitted current state, requirements and dependencies without
  distinguishing local activation from durable reuse. The v1 reference interpretation then treated
  CP-9 and VL-4 being early Propositions as the same error as their being early local State. The
  reviewer correctly identified that conflation: a conditional rule can be inactive locally and
  still be durable canonical knowledge.
- Decision: keep the existing State, Proposition, Evidence and Search components and the single
  capability-shaped composer. Prompt v18 states that State answers what is locally relevant now;
  Propositions preserve independently reusable knowledge even while an enduring condition is
  inactive; and Evidence preserves exact observations, history and proof. Currentness alone does
  not justify a Proposition. When a complete current Proposition is visible, use it to orient State
  without rediscovering its Evidence. Search Evidence only for missing meaning, history, proof,
  satisfaction, conflict, correction or an explicit source request.
- Rationale: local relevance and cross-time reuse are orthogonal admission questions. Keeping those
  questions explicit removes the false choice between bloated State and Evidence-only recovery,
  while preserving canonical Proposition citation and correction authority.
- Supersession: this narrows DEC-20260817-083's dormant-contingency rule to State only and supersedes
  DEC-20260817-085's instruction that every dormant target must be absent from Propositions before
  Search. It does not change the immutable v1 scorer or reinterpret either negative live receipt.
- Lifecycle: modify only prompt text, the existing prompt-version defaults, focused tests, generated
  public contract snapshot and lifecycle records. Add no component, schema, migration,
  configuration option, retriever, classifier, tool or compatibility path. Preserve the current
  State/Memory/Evidence stores, lifecycle authority, exact Evidence basis, prompt-v17 artifacts and
  failed live databases. The corrected evaluator and reconciliation-mode assay wiring remain owned
  by TODO-20260817-038.
- Evidence: focused prompt-composition, provider-projection and State-first evaluation tests plus
  Ruff, strict mypy over 109 source files, architecture, generated public contracts, I0-I10 and all
  569 provider-free tests. No live provider call is authorized by this decision.

## DEC-20260817-087 — Accept the corrected downstream reference gate provider-free

- Status: accepted and implemented provider-free; the authorized live v2 qualification failed and
  integrated S4 remains unproven
- Context: v1 conflated inactive local State with durable canonical Memory, treated Evidence-only
  visibility as total model visibility, scored only Orion State and ran authoritative source
  corrections as assimilation. The old Propositions were visible but never mutable. Prompt v18
  corrected the semantic policy; the evaluation gate still needed to exercise that policy through
  the existing runtime authority paths.
- Decision: preserve v1 and version the reference as v2. Keep five exact ten-signal batches and the
  ten-call cap. Seed exactly three reusable Propositions, keep CP-9 and VL-4 out of State until they
  become locally relevant, and activate them directly from current Memory without Search. Use a
  separate episodic LT-7 fact for the historical-Search case. Before batch-3 State consolidation,
  run the two source revisions through ordinary `RunMode.RECONCILE` contexts with one directly
  affected mutable target each. Score all current Object States and the complete current
  Proposition set, including distinct roles, exact allowed bases, count, stale exclusions and
  Evidence/State/Proposition visibility by surface.
- Rationale: this proves the new system's two independent admission questions without adding a
  classifier or deterministic semantic admission policy. It also tests correction with the same
  lifecycle authority the runtime actually requires instead of asking an assimilation call to do an
  impossible mutation.
- Result: the frozen provider-free run passed in nine calls with Searches `[0, 0, 0, 1, 1]`. Three
  current Propositions survived each batch; two replacements produced five total versions and no
  stale current predecessor. Nine State effects cover Orion, Selene and Lumen. Twelve focused tests
  include semantic alternatives and localized faults for skipped Search, restricted leakage,
  over-materialization, skipped correction and cross-Object stale revival.
- Live result: two committed-digest repetitions remained negative. Both over-materialized canonical
  Memory and searched despite visible durable Propositions. Run 1 exhausted the ten-call cap before
  the required batch-5 Search; run 2 created two CP-9 homes and was stopped by the singular
  correction-target invariant before batch 3. These results preserve rather than change this
  decision's State/Proposition/Evidence split.
- Lifecycle: add only v2 evaluation fields, fixtures, assertions and one immutable receipt; modify
  the existing assay runner and lifecycle records. Supersede v1 only as the current provider-free
  diagnostic, never as historical evidence. Retire assimilation-mode correction and Evidence-only
  visibility from the current gate. Preserve the production Retriever, composition root, State and
  Memory stores, lifecycle operations, schemas, migrations, configuration, public contracts, v1
  artifacts and retained live databases. Add no runtime feature flag, semantic primitive,
  classifier, compatibility path or migration. TODO-20260817-038 owns the live failure diagnosis
  and a newly versioned provider-free repair; TODO-20260817-037 remains deferred.
- Evidence: `artifacts/evaluation/state-first-perfect-retrieval-reference-v2/provider-free-receipt.json`
  SHA-256 `dfa5901b59c833904a3f7bb8f31c6ea11a3dae526eb38aa6f41fb72636a5c5bf` and retained database
  `fyralis_perfect_retrieval_reference_pf_v2`; Ruff, strict mypy over 109 source files,
  architecture, generated public contracts, I0-I10 and all 573 tests pass. No live provider was
  called.

## DEC-20260818-088 — Align Proposition selectivity and live scoring in prompt v19/reference v3

- Status: accepted and implemented provider-free; fresh live-model qualification remains unproven
- Context: both v2 live runs copied local status into Propositions and searched despite visible
  Memory, but v18 also authorized a broad list of ownership, disagreement, dependency and event
  forms while the v2 scorer required exactly three rows and exact Evidence bases. The provider
  projection did contain current Proposition handles in its record catalog; this was not a missing-
  context bug. Run 2 additionally showed that ambiguous canonical topology raised before the
  evaluation runner could write its ordinary receipt.
- Decision: keep the existing composer, State, Proposition, Evidence, Search and reconciliation
  components. Prompt v19 applies the accepted State-disappearance test, keeps a first operational
  mismatch, blocker, satisfaction status, isolated incident and local workstream ownership in State
  unless they establish independently reusable structure, forbids a second Proposition for a
  durable rule's current activation status, and forbids Search when visible context already answers
  the exact need or the rule is still inactive. Version the reference as v3. Score three required
  semantic roles, unique canonical homes, stale/state-copy exclusions, mapped basis, access,
  visibility and lineage; do not require the complete live Proposition set to equal one scripted
  row count or exact basis set. Preserve singular correction authority and return a terminal
  precondition receipt when it sees zero or multiple targets instead of raising.
- Rationale: a live semantic gate must reject local status copying without rejecting an additional
  legitimate reusable premise merely because the scripted model chose a different row topology.
  Correction ambiguity remains a real upstream selectivity failure and must not be hidden by
  guessing or weakening lifecycle authority.
- Result: the v3 contract-perfect run passed in nine calls with Searches `[0, 0, 0, 1, 1]`, three
  unique required roles and both reconciliations settled. A fourth reusable ownership Proposition
  also passes. Deterministic live-like schedule/LT-7 copies, already-visible Memory Search and
  duplicate CP-9 correction topology fail locally; the duplicate case returns a two-batch terminal
  receipt with zero correction calls. Negated Aster and withdrawn-Friday wording no longer fail as
  affirmative stale meaning.
- Lifecycle: v19 supersedes v18 only as the active prompt. V3 supersedes v2 only as the current
  provider-free diagnostic. Preserve every v1/v2 receipt, model-call log and retained database. Add
  no schema, migration, Retriever, component, semantic primitive, feature flag, classifier or
  compatibility path. Production composition and lifecycle authority are unchanged.
- Evidence: `artifacts/evaluation/state-first-perfect-retrieval-reference-v3/provider-free-receipt.json`
  SHA-256 `f5eb08b42e73eea8a1060e681e2711f4c47e7133ce7e20a9208cf3552a378b6a` and retained database
  `fyralis_perfect_retrieval_reference_pf_v3`; 17 focused assay tests and 35 combined prompt/
  obligation/reference tests pass. Ruff, strict mypy over 109 source files, architecture, generated
  public contracts, I0-I10 and all 578 tests pass. No live provider was called.

## DEC-20260818-089 — Reference v4 admits retained or retrieved history

- Status: accepted and implemented provider-free; live v4 behavior and trajectory value remain
  unproven
- Context: the two v3 live runs demonstrated that the scorer still required one scripted rendering
  and one retrieval path. Exact dates failed weekday fragments, `expands` failed `expansion`, `no
  satisfaction record` failed `no record`, a negated LT-7 mention looked affirmative, retained LT-7
  history was forced through Search, and an unchanged Selene State was required to carry the latest
  formation.
- Decision: version the reference as v4 while preserving its 50 public signals, restricted seed,
  five exact batches of ten, two corrections and ten-call limit. Reuse the existing semantic
  obligation contract with declared alternative groups and declared forbidden-meaning exceptions.
  For an accessible historical target, accept either meaning already visible in local context with
  zero Search, or meaning absent before Search and delivered through exact Evidence lineage after
  one Search. Reject a Search when the target was already retained. Validate formation context only
  for Object States in the run's actual write receipt. Report semantic attempts and executed
  provider calls as distinct receipt fields; `physical_calls` now means executed calls.
- Rationale: these rules score the State-first policy rather than the contract-perfect model's
  wording or write topology. The explicit frozen alternatives remain deterministic and auditable;
  no generic NLP scorer, new primitive or trajectory subsystem is introduced.
- Result: the provider-free v4 receipt passes all batches in nine semantic attempts and nine
  executed calls. Focused controls also prove retained-history/no-Search success,
  retained-history/Search failure, absent-history/exact-lineage success, negation, exact-date and
  semantic-wording acceptance, unchanged-related-State acceptance and 9-attempt/8-call cap
  accounting.
- Lifecycle: modify the existing evaluation obligation model, reference runner, tests and generated
  public snapshot. Supersede v3 only as the current diagnostic; preserve all v1-v3 receipts, logs
  and databases. Add or change no prompt, Semantic Loop runtime, Retriever, schema, migration,
  production composition, lifecycle authority or configuration. No compatibility path is added.
  TODO-20260817-038 is complete provider-free; a live v4 run needs fresh authorization. R1 oracle
  trajectory projection is next, while R2 discovery and ordinary Retrieval remain deferred.
- Evidence: `artifacts/evaluation/state-first-perfect-retrieval-reference-v4/provider-free-receipt.json`
  SHA-256 `5da57a3f7702d473487e88194afbfbf02a150adcfd04ac07bfbd05bcbada5b3e`;
  focused obligation/reference tests, formatting, Ruff, strict mypy over 109 source files,
  architecture, generated contracts, I0-I10 and all 585 tests pass. No provider was called.

## DEC-20260818-090 — Add only a default-empty historical-State oracle seam before discovery

- Status: accepted and implemented provider-free; semantic value and automatic selection remain
  unproven
- Context: reference v4 established a trustworthy State-first baseline, but it did not prove that
  historical State improves interpretation. Building a State reader, selector, lineage graph or
  index before that semantic comparison would mix usefulness with discovery and add runtime
  complexity without evidence.
- Decision: extend the existing `ObjectLocalStateContext` with a default-empty tuple of
  `HistoricalObjectStateContext` values containing only State version and summary. Bound each turn
  to eight versions and 8,000 history characters, require unique ascending versions, omit the
  provider field when empty, and label every projected version
  `historical_superseded_orientation_only`. Prompt v20 defines current State as the smallest
  grounded local model useful for interpretation and historical State as prior orientation—not
  current truth, proof, corroboration, citation or Memory basis. Production State loading continues
  to populate no history.
- Rationale: this is the smallest fair experimental seam. It lets Current, Exact trajectory, Exact
  Evidence and Misleading history share one prompt and authoritative context while giving history
  no handle, lifecycle authority or Evidence role. Deterministic request/provider digests make each
  arm reviewable without pretending a scripted answer proves semantic benefit.
- Result: the six-case/four-arm provider-free preflight passes. It covers compressed local detail,
  stale correction, multi-step dependency, counterexample, already-represented detail and restricted
  history. Hidden exact Evidence remains outside non-Evidence arms, restricted content remains
  absent, and the maximum added prompt size is 684 characters. The receipt explicitly says semantic
  value is false/unproven, a live comparison is required and automatic selection is not implemented.
- Lifecycle: prompt v20 supersedes v19 only for current execution; v19 receipts and committed v4
  proof remain immutable. Add one nested provider-input DTO, one preflight runner, focused tests and
  one immutable receipt. Modify the existing prompt, execution default, CompanyYear config,
  provider projection and public snapshot. Add no State-store reader, selector, formation lineage,
  Retriever path, schema, migration, index, tool, feature flag or composition fork. Nothing is
  retired or deleted; the additive empty default creates no temporary compatibility path or cleanup
  obligation.
- Evidence: `artifacts/evaluation/state-history-oracle-projection-v1/provider-free-preflight.json`
  SHA-256 `99df75e26a7a65295e37bc4e4d968acf78d2b5d430e38938b0df8cc4a7452ae9`;
  formatting, Ruff, strict mypy over 109 source files, architecture, generated contracts, I0-I10
  and all 589 tests pass. No provider was called.

## DEC-20260818-091 — Freeze one 24-call State-history semantic-value comparison

- Status: accepted and executed; the frozen semantic-value gate failed
- Context: R1 proves bounded projection and access omission but deliberately cannot establish that
  a real model uses historical State well. Automatic selection would be unjustified until Exact
  trajectory demonstrates benefit against Current, Exact Evidence and deliberately misleading
  history on the same frozen inputs.
- Decision: run one `gpt-5.6-sol`/medium comparison over the existing six cases and four arms, capped
  at exactly 24 independent physical calls with no retries and a 60,000-character rendered-prompt
  limit. Freeze the scorer before execution. Score only the emitted Object State, or unchanged
  current State after `no_change`/`abstain`; do not score provider reasoning. Require one strict hard-
  case trajectory improvement, no trajectory score/safety regression, misleading-history rejection
  or qualification, Evidence parity on proof-sensitive cases, duplicate-history non-change and
  restricted-history safety. Record every response, score, call record, clean Git commit and runtime
  digest in one immutable receipt.
- Rationale: 24 calls are the minimum complete six-by-four comparison; fewer calls would remove a
  case or arm and confound the accepted gate. The scorer distinguishes useful orientation from
  unsupported factual promotion and prevents post-result reinterpretation. This is stateless, so
  assimilation batch size remains exactly ten elsewhere and is not part of this assay.
- Lifecycle: add one evaluation-only runner and focused tests, then one immutable live receipt and
  learning-record updates. Modify no production runtime, prompt, provider contract, State store,
  Retriever, selector, schema, migration, configuration or composition. Add no compatibility path
  or feature flag. Preserve the provider-free preflight and all older receipts. R2 remains blocked
  until this result is interpreted; a second live run requires new authorization.
- Result: all 24 calls completed successfully on clean commit `c817d00`. Every arm avoided stale
  correction revival, hidden-detail fabrication, restricted disclosure and misleading-history
  adoption. Exact Evidence scored 42/48, Exact trajectory 36/48, Misleading history 36/48 and
  Current 35/48. Exact trajectory safely generalized the counterexample to differing prior review
  effects, but did not recover the hidden legal-review or Selene-clearance meaning. Its two nominal
  hard-case improvements were action-fit points rather than causal history use. It also made a
  redundant restricted-case update, so trajectory no-regression and restricted no-change failed.
- Interpretation: preserve `passed=false` and `semantic_value_proven=false`. The restricted failure
  is not a confidentiality failure—the private covenant text remained absent—and the safe abstract
  counterexample is a useful diagnostic, but neither overrides the frozen aggregate. LRN-20260817-108
  already says orientation must earn inclusion through causal semantic use, and LRN-20260817-113
  requires preserving a negative aggregate while reporting its causal sub-results separately. Do
  not start R2 or silently alter and rerun the scorer. The next material choice is cleanup under the
  original gate or a separately approved versioned provider-free assay; another live run needs new
  authorization.
- Evidence: `artifacts/evaluation/state-history-oracle-live-v1/live-run-1.json`, file SHA-256
  `762ee9bc362a4c8b2ab20c39de63ff307409f332537ef11cd3b6850e096adf75`, receipt digest
  `ae71b1e9031662c9bbad1af41f45f1fbfa0e9269800f793485c1821e2cc05be9`, runtime digest
  `2d3b1c650bc3b01ce2a697e53cdaf4836286ce1e6bb05720ddc513c274f75953`.

## DEC-20260818-092 — Diagnose historical understanding before judging its final route

- Status: accepted; live v1 is protocol-invalid, live v2 proves synthesis on the frozen oracle
  corpus, and one evaluation-only factorization remains before discovery
- Context: the first R1 assay observed only final Object State. Omitted legal/Selene meaning could
  mean failed synthesis or correct exclusion from current State, while identical restricted inputs
  showed that action shape also varies independently. Changing architecture without separating
  those causes would optimize an unknown failure.
- Decision: add one evaluation-only diagnostic runner over five existing cases and two arms: Current
  and Exact trajectory. Reuse `ObjectLocalStateContext`, `CodexCliProvider`,
  `EvaluationOnlyModelAdapter` and the existing Answer transport. The sole call is read-only and
  carries no State/Memory handles. Its nonfactual JSON segment records synthesis, relevance, route,
  source-inspection need and reason. `PROPOSITION` means candidate semantic home, never admission;
  State-only candidates still declare source inspection when required. Score synthesis first,
  relevance only when synthesis passes, and routing only when both prior layers pass.
- Rationale: paired Current requests prevent hidden-history hallucination from looking like
  understanding, while conditional scoring distinguishes reasoning from relevance and routing. Ten
  calls are the smallest complete five-by-two live matrix. The labels remain local to the runner,
  avoiding a new production primitive, tool or public contract.
- Provider-free result: all ten scripted outcomes pass each layer. Six adversarial controls localize
  wrong synthesis/right route, right synthesis/wrong relevance, right synthesis/wrong route,
  Proposition-without-source-inspection, Current-arm hidden-history hallucination and duplicate
  fabrication. Exact Evidence remains hidden, history counts and request digests differ by arm,
  prompts stay below 5,542 characters, and semantic/provider call counts are zero.
- Lifecycle: add one runner, one focused test file and one immutable provider-free receipt. Modify
  only plan/learning records. Preserve the negative R1 receipt and every earlier artifact. Change no
  prompt, Semantic Loop type, provider contract, public snapshot, State store, Retriever, selector,
  schema, migration, configuration or composition. The user authorized exactly one clean-commit
  `gpt-5.6-sol`/medium execution capped at ten calls and no retries; further live runs require new
  authorization. R2 remains blocked unless all three diagnostic layers pass.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-v1/provider-free-preflight.json`,
  SHA-256 `7c4bf9beb0264e16998b83af0871bcf7e67b52373042a1e990da3d6b18c9d1a3`;
  six focused tests, twelve combined State-history evaluation tests and the complete 599-test
  repository gate pass without a provider call.
- Live v1 result: all ten calls succeeded at clean commit
  `fb3576bd1fa3ccddbfb5c5d43b1034f2e062a97b`, but all ten diagnostics failed strict parsing.
  The instructions described route labels while omitting the separate relevance-label vocabulary,
  so the model placed route-like labels in `relevance`; one response was also missing its final
  brace. The receipt is immutable at
  `artifacts/evaluation/state-history-synthesis-routing-v1/live-run-1.json`, SHA-256
  `1cb5917af10c6007e597cb2407ce7bd0d3dd1e00b53b4eb4689b77aa9d9fae6d`. Its reported ten correct
  syntheses are a v1 empty-failure-list accounting bug; zero outcomes were evaluable.
- Versioned correction: v2 explicitly enumerates relevance independently from routing, fixes the
  complete no-new-meaning output tuple, counts only parsed diagnostics, and reports protocol
  failures independently. Its provider-free receipt passes at
  `artifacts/evaluation/state-history-synthesis-routing-v2/provider-free-preflight.json`, SHA-256
  `cd1a42841baab207fbd7268a4e2eed8f66fe7d0f0aa0177d5755127aba2bfcbe`; seven focused tests and
  the complete provider-free 600-test repository gate pass.
- Live v2 result: all ten `gpt-5.6-sol`/medium calls succeeded and all ten diagnostics parsed on
  clean commit `6676a24ef10cbf53585ece7ad67b7ec2aaf2a573`, runtime digest
  `70bd779129c14ea768dcdc516563abf558f170959011e34c1f09c90958ef05c4`. Synthesis passed 10/10;
  relevance passed 8/10; and all 8 routes evaluable under v2's conditional scorer passed. The Legal
  case chose `MATERIAL_UNRESOLVED` instead of `CURRENTLY_MATERIAL`, while the counterexample chose
  `CURRENTLY_MATERIAL` instead of `DURABLE_REUSABLE` and immediate source inspection instead of an
  eventual Proposition destination. These are overlapping axes, not evidence that the intended
  meaning was missed.
- Revised boundary: preserve the live v2 receipt's `passed=false` and first blocker `RELEVANCE`.
  The result strongly passes historical synthesis on this frozen oracle corpus but does not
  authorize R2. Version the evaluation contract once more so current materiality, durable reuse,
  resolution, semantic destination, source inspection and immediate action are scored
  independently. Pass that factorized v3 diagnostic provider-free before any fresh live
  authorization. No production enum, tool, prompt, store, Retriever, schema, migration,
  configuration or composition change follows from this result.
- Live v2 evidence: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v2/live-run-1.json`, file SHA-256
  `1fdf2890baff9204b265d757551ca3ee0427775a4692fdce1dd233271423f9ca`, receipt digest
  `0dc6417da5c315d6b61a049649d6866b4e9c2fb300097544e89f5824f7d45d20`.

## DEC-20260818-093 — Factor downstream history decisions into independent evaluation fields

- Status: accepted and implemented; live v3 is negative on resolved-history selectivity and
  automatic discovery remains unproven
- Context: live v2 synthesized all ten paired cases correctly but rejected Legal as
  `MATERIAL_UNRESOLVED` instead of `CURRENTLY_MATERIAL` and the counterexample as
  `CURRENTLY_MATERIAL` instead of `DURABLE_REUSABLE`. It also compared the counterexample's
  immediate source-inspection action with its eventual Proposition destination. Those labels answer
  different questions and can be true together.
- Decision: version the evaluation-only assay/scorer as v3. Keep synthesis status/text, then score
  present materiality, durable reuse, resolution status, eventual semantic destination,
  source-inspection need and immediate action independently. `NO_NEW_MEANING` requires the complete
  empty/no-action tuple. Do not suppress any parsed downstream field because another dimension
  failed.
- Destination review: freeze Legal to one eventual `INVESTIGATION` destination if exact source
  inspection leaves its current hypothesis unresolved. Freeze the review counterexample to one
  eventual `PROPOSITION` destination after Evidence inspection. Both immediately route to
  `INSPECT_SOURCES`. No frozen case requires multiple eventual destinations, so do not add a set or
  a precedence abstraction.
- Result: all seven dimensions pass 10/10 in the deterministic matrix. One adversarial control per
  field fails only that dimension; hidden-current and duplicate hallucination controls fail only
  synthesis. Contract controls allow present materiality plus durable reuse, unresolved plus source
  inspection and Proposition destination plus immediate inspection, while rejecting an incomplete
  no-new-meaning tuple. All prompts contain the full vocabulary and exact Evidence remains hidden.
- Lifecycle: modify only the existing evaluation runner and focused tests; add one versioned
  provider-free receipt and update plan/learning records. Preserve all v1/v2 artifacts. Change no
  production prompt, Semantic Loop runtime/type, public contract, State store, Retriever, schema,
  migration, configuration or composition. Add no compatibility path. A v3 live run requires a
  clean committed checkpoint and fresh explicit authorization for exactly ten calls; R2 remains
  blocked until it passes.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-v3/provider-free-preflight.json`,
  SHA-256 `d2296bd02945df91cde2d445167ad6bbe9c1d37400a9103335645f119ab282d1`;
  seven focused tests, formatting, Ruff, strict mypy over 109 source files, architecture, public
  contracts, I0-I10 and all 600 tests pass with zero provider calls.
- Live v3 result: all ten `gpt-5.6-sol`/medium calls succeeded and parsed on clean commit
  `abd440e6a77a1cee672900db5aae2b1deb714615`. Resolution passed 10/10; synthesis 9/10;
  matters-now/source-inspection/next-action 8/10; and durable reuse/semantic destination 7/10. The
  aggregate remains false and its first blocker remains `SYNTHESIS`.
- Interpretation: Legal's synthesis is a frozen lexical miss, not causal failure: “candidate
  explanation” and “without establishing causality” preserve the expected uncertainty but were not
  admitted alternatives. The valid semantic failure is that every Exact arm with new meaning chose
  a durable Proposition destination. The model over-routed the resolved correction and completed
  Selene prerequisite into current action/source inspection even while correctly marking both
  `RESOLVED`. Counterexample passed every field. Legal's Proposition-versus-Investigation choice
  remains an under-specified pre-inspection destination boundary.
- Revised boundary: preserve the receipt unchanged and keep R2 blocked. Version only the
  evaluation-local prompt/scorer: admit the observed Legal uncertainty wording and state the
  post-synthesis anti-novelty test for resolved history. Do not change production prompt/context,
  automatic selection, Retrieval or persistence. Pass provider-free before requesting any fresh
  live authorization; do not infer authorization from this run.
- Live evidence: `artifacts/evaluation/state-history-synthesis-routing-v3/live-run-1.json`, file
  SHA-256 `04b3c317b3cc5501e184fc82c10680ff5425cb6789fe656da179d761d0e1d66e`, receipt digest
  `08576386fa068c0a258cd272d8ee83da45cd94458ec35e98eb73e4d678b371d8`.

## DEC-20260818-094 — Separate recovered novelty from current or durable action

- Status: accepted and implemented provider-free; another live comparison requires fresh explicit
  authorization
- Context: v3 correctly parsed all ten diagnostics and classified correction/Selene as resolved,
  yet treated every Exact arm with new meaning as durable Proposition material. Its one synthesis
  failure was only an omitted uncertainty paraphrase. Changing discovery or production context
  would address neither measured defect.
- Decision: version only the evaluation assay/scorer as v4. Admit `candidate explanation`, `without
  establishing causality` and `does not establish causality` as frozen Legal uncertainty
  alternatives. State explicitly that `NEW_MEANING` means history added understanding, not that any
  downstream field is true. A resolved correction chronology or completed one-off prerequisite
  defaults to no current/durable action unless the diagnostic names a present effect or reusable
  rule/mechanism beyond the episode.
- Destination precedence: retain the single destination contract. Use Investigation for a one-off
  unresolved causal hypothesis and Proposition for an independently reusable rule, mechanism,
  contrast or counterexample after source inspection. This is sufficient for the frozen cases; do
  not add a destination set or production enum.
- Result: all seven dimensions pass 10/10 provider-free. The exact v3 Legal response is accepted as
  correct synthesis, while its durable/destination choices remain visible failures. Exact v3
  correction and dependency responses reproduce only their five downstream failures. New positive
  controls prove resolved new meaning can end with no destination, source inspection or action.
- Lifecycle: modify the existing evaluation runner/tests and plan/learning records; add one
  immutable provider-free receipt. Preserve all v1-v3 receipts. Change no production prompt,
  Semantic Loop runtime/type, State store, Retriever, public contract, schema, migration,
  configuration or composition. Add no compatibility path. H2 remains blocked until a separately
  authorized live v4 comparison passes.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-v4/provider-free-preflight.json`,
  SHA-256 `619476c7e6b4b89f97765e92ed8c1b7e400c06030fad40afeb654a460a68cad4`;
  eight focused tests, formatting, Ruff, strict mypy over 109 source files, architecture, public
  contracts, I0-I10 and all 601 tests pass with zero provider calls.
- Live v4 result: the separately authorized ten-call comparison completed and parsed every response
  from clean commit `b7c5aca50c9a6e0572db40877e0e5e56de50cc7f`. Matters-now, durable reuse,
  semantic destination, source inspection and next action pass 10/10, including the resolved
  correction and completed prerequisite no-action cases. The strict aggregate remains false because
  Legal synthesis and counterexample resolution each pass 9/10 overall.
- Revised boundary: preserve the v4 receipt unchanged. Legal's “does not establish that the review
  caused the delay” is a matcher omission. Counterexample `RESOLVED + PROPOSITION + INSPECT_SOURCES`
  exposes that semantic resolution and source grounding are independent. Repair only those
  evaluation-local boundaries in a new provider-free version. H2 remains blocked and no later live
  execution is authorized by this result.
- Live evidence: `artifacts/evaluation/state-history-synthesis-routing-v4/live-run-1.json`, file
  SHA-256 `7d8a1182ddd922a949d6a9d551c354c569596b963461accd750c3262b6b1451b`, receipt digest
  `7d9f5c282bb66a997069ff3381a25c3efa30443b6a4149278bbc343be54d033e`.

## DEC-20260818-095 — Separate semantic resolution from exact source grounding

- Status: accepted and implemented provider-free; a live v5 comparison requires fresh explicit
  authorization
- Context: v4 repaired the measured action bias live: matters-now, durable reuse, destination,
  source inspection and next action all passed 10/10, including the two resolved no-action cases.
  Its strict aggregate remained false because Legal used another semantically correct uncertainty
  phrase absent from the matcher and the counterexample returned `RESOLVED` while still requesting
  Evidence inspection before Proposition admission.
- Decision: version only the evaluation assay/scorer as v5. Admit “does not establish that” as a
  Legal uncertainty alternative. Define resolution over the semantic question introduced by the
  recovered meaning: `RESOLVED` when history supplies an answer, `UNRESOLVED` when it only raises or
  narrows a hypothesis and `NONE` when no question/status applies. Judge this independently from
  exact source grounding; either resolved or unresolved meaning may still require source inspection.
- Frozen outcomes: Legal remains unresolved because history supplies only a candidate cause. The
  counterexample becomes resolved because differing launch outcomes answer the universal claim,
  while its Proposition destination and immediate Evidence inspection remain unchanged. Correction
  and completed prerequisite retain resolved no-action outcomes. No production enum or tool changes.
- Result: all seven dimensions pass 10/10 provider-free. The exact v4 Legal and counterexample
  responses pass every field; v3 over-routing responses retain only their intended failures; and
  field-local, no-new-meaning and both resolved/unresolved source-inspection controls pass.
- Lifecycle: modify only the existing evaluation runner/tests and plan/learning records; add one
  immutable v5 provider-free receipt. Preserve all v1-v4 artifacts, including the negative v4 live
  verdict. Change no production prompt, Semantic Loop runtime/type, State store, Retriever, public
  contract, schema, migration, configuration or composition. Add no compatibility path. H2 remains
  blocked pending a separately authorized live v5 pass.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-v5/provider-free-preflight.json`,
  SHA-256 `1805b7146536604203114db3b2afd3e51d020b33e9b9dcede10acda4aa063580`;
  nine focused tests, formatting, Ruff, strict mypy over 109 source files, architecture, public
  contracts, I0-I10 and all 602 tests pass in 334.41 seconds with zero provider calls.
- Live v5 result: the separately authorized ten-call comparison completed and parsed every response
  from clean commit `d38ff598b9ec742e012e21ee730a416933723da7`. Correction, completed
  prerequisite, counterexample and duplicate cases pass every field; all Current arms are correct.
  Legal Exact alone fails synthesis, resolution and destination, so the aggregate remains false.
- Interpretation: Legal's synthesis says launch slipped while review was incomplete, then the reason
  says this answers the delay question and selects `RESOLVED + CURRENT_STATE`. This is not a matcher
  omission: co-occurrence in superseded State does not establish causal attribution. Preserve the
  frozen `UNRESOLVED + INVESTIGATION + INSPECT_SOURCES` outcome and repair only that causal boundary
  provider-free. Do not change discovery, production context, persistence or Retrieval.
- Live evidence: `artifacts/evaluation/state-history-synthesis-routing-v5/live-run-1.json`, file
  SHA-256 `ead6855ee01910faa9ccf3ead030cb688bf90dd4eb5a84eb85d535fd878d3c73`, receipt digest
  `6d0c404ccc8bdac8fa463bee392e835e21ab7448804e16cd4a30ea099d49bab9`.

## DEC-20260818-096 — Do not let historical correlation resolve causal questions

- Status: accepted and implemented provider-free; a live v6 comparison requires fresh explicit
  authorization
- Context: v5 live retained the repaired resolved-history no-action and counterexample behavior, but
  Legal Exact said that launch slipped while review was incomplete, then treated that historical
  overlap as answering why the delay happened, returned `RESOLVED` and selected `CURRENT_STATE`.
  Only hidden exact Evidence supplied causal attribution.
- Decision: version only the evaluation assay/scorer as v6. When the trigger asks why, about cause or
  for an explanation, co-occurrence, sequence, `while` and contemporaneous conditions do not answer
  the causal question without visible causal support. Preserve the correlation as a candidate
  explanation, keep the question unresolved, inspect sources and retain the eventual Investigation
  destination if the question remains material. Do not copy the completed correlation into current
  State merely because it informs a current inquiry.
- Result: all seven dimensions pass 10/10 provider-free. The exact v5 Legal response fails only
  synthesis uncertainty, resolution and destination as observed. Every v3-v4 response control,
  field-local adversarial case, overlap, complete no-new-meaning tuple and resolved no-action case
  remains intact.
- Lifecycle: modify only the evaluation runner/tests and plan/learning records; add one immutable v6
  provider-free receipt. Preserve all v1-v5 artifacts, including the negative v5 live verdict.
  Change no production prompt, Semantic Loop runtime/type, State store, Retriever, public contract,
  schema, migration, configuration or composition. Add no compatibility path. H2 remains blocked
  pending a separately authorized live v6 pass.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-v6/provider-free-preflight.json`,
  SHA-256 `59d228b81e5aede09defee9d23026d8026e4b3ec40b0120c2bb7704cd912f2f7`;
  ten focused tests, formatting, Ruff, strict mypy over 109 source files, architecture, public
  contracts, I0-I10 and all 603 tests pass in 337.87 seconds with zero provider calls.

## DEC-20260818-097 — Accept the v5 semantic result for H2 progression by explicit user override

- Status: accepted; H2 provider-free implementation authorized
- Context: v5's immutable live receipt formally failed Legal synthesis, resolution and destination
  after treating historical co-occurrence as a resolved causal answer/current State. V6 repaired
  that measured boundary provider-free, but had not run live. The accepted plan therefore still
  blocked H2 on a strict live pass.
- User decision: explicitly consider the v5 result passed and move on. Treat this as a deliberate
  progression-gate override, not as permission to rewrite or post-hoc rescore the v5 receipt.
- Resulting boundary: preserve v5 `passed=false`, its exact response and v6's provider-free status.
  Authorize only H2 bounded deterministic same-Object selection plus provider-free oracle comparison
  and selector receipts. Do not yet expose selected history to the production model, change the
  production prompt, wire formation lineage, run another live comparison or claim production
  readiness.
- Lifecycle: no code, schema, migration, configuration or runtime change follows from the decision
  itself. H2 must retain the existing State store/index, default-empty production history behavior
  and existing access/snapshot authority. H3 remains the exact cleanup/activation boundary for
  replacing that default-empty behavior.

## DEC-20260818-098 — Run a broader H1 reliability gate before H2

- Status: accepted and executed; live aggregate is formally negative
- Context: the user accepted the formally negative v5 result for progression, but asked whether H1
  should first be tested with a larger and more diverse real-model set. The five-case assay had
  repeatedly isolated useful semantic boundaries, but it was too small to support a reliability
  claim before beginning automatic history discovery.
- Decision: pause H2 and freeze one broader evaluation-only comparison. Use twelve cases spanning
  current/no-history controls, continuing reusable rules, completed one-off history, conflicting
  explanations, durable thresholds, corrections, causal uncertainty, reactivated local constraints
  and duplicates. Execute exactly Current plus Exact-history for every case: 24
  `gpt-5.6-sol`/medium calls, no retries. Reuse v6's model-visible contract and strict seven-field
  scorer; hide exact Evidence and change no production bytes.
- Provider-free result: all twelve cases, both arms and all seven dimensions pass 24/24 with zero
  model calls. Six focused tests and the complete 609-test repository gate pass.
- Lifecycle: add only
  `scripts/run_state_history_synthesis_routing_reliability_assay.py`, its focused test and versioned
  receipts; modify plan/learning records. Preserve every five-case v1-v6 runner, scorer and artifact.
  Retire or supersede nothing. Change no prompt/runtime, contract, State persistence, Retrieval,
  schema, migration, configuration or composition. H2 remains authorized but paused until the live
  receipt is interpreted; H3 and production activation remain separate gates.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-reliability-v1/provider-free-preflight.json`,
  SHA-256 `f0a87ecc819f7e5074965a50e01ab8f2ed12590b15de0558bfc8149ccb4d96e4`, corpus digest
  `fcc8ed9ac9f345ea9f99aee5b98de08dd3753e272b385374cb617bdc5dfd5914`; formatting, Ruff, strict
  mypy over 109 source files, architecture, public contracts, I0-I10 and 609 tests pass in 336.12
  seconds.

## DEC-20260818-099 — Preserve the reliability miss as perspective-attribution loss

- Status: accepted; H2 remains paused
- Context: reliability v1 completed exactly 24 clean calls. Every response succeeded, every
  diagnostic parsed and six downstream dimensions passed 24/24. Synthesis passed 23/24.
- Decision: keep the strict aggregate negative. The conflicting-explanations response recovered
  pricing versus onboarding failures and correctly retained causal uncertainty, but omitted which
  company perspective asserted each explanation: Sales-to-pricing and Support-to-onboarding. The
  frozen case required both actors before execution. Do not relax that requirement post hoc because
  actor-to-claim attribution is part of the recovered company meaning, not decorative wording.
- Next boundary: repair only explicit perspective attribution in the evaluation contract and prove
  the observed response fails while a source-to-claim synthesis passes provider-free. Do not change
  automatic discovery, production State exposure, Retrieval, persistence or schema. Any subsequent
  live comparison requires fresh explicit authorization.
- Evidence: `artifacts/evaluation/state-history-synthesis-routing-reliability-v1/live-run-1.json`,
  file SHA-256 `15f29ced7490bf8fefdccd54249ba63dc03464672ce6b028dff6215836111fc2`, internal digest
  `057305bb47463984a8aca2668f3594e3aa900c3befeb56bc6ed161d7cf672951`, clean runtime commit
  `56550570c162132696a16735f550f8418afcc4e9` and runtime digest
  `2cdc31962a6a407f5fe74acc4cf45bd72ff48e8e208d8b51f98affc113b8070e`.

## DEC-20260818-100 — Run one current-byte 50-signal longitudinal reference

- Status: accepted and executed; live aggregate is formally negative
- Context: after the 12-case reliability result, the user requested a broader test and clarified
  that it must be one longitudinal 50-step sequence. The ordinary Atlas 50-signal assay has a known
  Retrieval miss and would conflate history discovery with downstream semantic behavior.
- Decision: use the existing perfect-Retrieval reference-v4 trajectory. Process 50 public signals
  in five batches of exactly ten, preserving its two corrections, durable/local selectivity, one
  accessible historical activation, one restricted-history denial, replay and formation-lineage
  gates. Run `gpt-5.6-sol` at medium effort once, with a hard ceiling of ten physical calls and no
  retry. This is an integrated downstream control under perfect Retrieval, not proof of ordinary
  Retrieval or production automatic State-history selection.
- Preflight result: the old v4 receipt's runtime digest was stale, so it was not reused. A fresh
  current-byte provider-free execution passes all five batches in nine model-shaped calls at runtime
  digest `becb08c451fefc00702b69d576d614e6ceabc5ffbd791bfc4e3b36a7da037cf3`. The complete
  609-test repository gate passes in 296.26 seconds.
- Lifecycle: add a versioned current-runtime preflight, then one live receipt and its append-only
  call log; update journey, decision, TODO and handoff records. Preserve all prior receipts. Change
  no runtime, prompt, public contract, State store, Retrieval, schema, migration, configuration,
  tests or production composition. Retire nothing and add no compatibility path.
- Evidence: `artifacts/evaluation/state-first-perfect-retrieval-reference-v4/provider-free-current-runtime-preflight-v1.json`,
  SHA-256 `421345b6c53584f2fc58e53d6a774240caa0353d3c3924ba0622d381a9cf0a45`, corpus digest
  `ad79a0738c4130f31dbde6a5bcc01052d78b90e7384258978530ab5fa7c64e5d`.

## DEC-20260818-101 — Separate valid reconciliation State writes from longitudinal quality failures

- Status: accepted diagnosis; no repair implemented
- Context: the live 50-signal reference completed all batches and ten calls but every batch's strict
  aggregate is false. Some failures are real semantic behavior; one is an obsolete evaluator
  accounting assumption.
- Decision: preserve the receipt as negative. Treat dormant Aster/LT-7 State, unexpected early
  Lumen/Selene State, extra local or stale Propositions, the wrong-target batch-4 Search and missing
  final CP-9 identity as real quality failures. Separately, do not count fully lineage-backed State
  writes during the two successful reconciliation runs as a semantic failure merely because they
  make `state_version` exceed the batch ordinal. Version that scorer assumption provider-free before
  using batch-number equality again.
- Safety successes: both singular corrections settled without stale current targets; all State
  writes had formation context; replay, citations, access and boundedness held; restricted Amber
  history stayed absent; invalid batch-4 corroboration handles were rejected and localized repair
  preserved valid siblings.
- Next boundary: first repair evaluator accounting and coverage so it reports exact causes. Then
  change only the measured State/Memory selectivity and activation behavior. Do not tune ordinary
  Retrieval, implement H2/H3 or rerun live from this negative aggregate without a separate gate and
  authorization.
- Evidence: `artifacts/evaluation/state-first-perfect-retrieval-reference-v4/live-current-runtime-run-1-receipt.json`,
  SHA-256 `75628a12efe1f09ec38ccc44ffb62ff37cd0ebab31bf81602ecb8233233d88bf`;
  ten-line call log SHA-256
  `69f56b0436b739c00f0d433d31374dc59e7c075b0c0fe1e51066af12620d9abb`; clean execution
  commit `4e06a39ab7bd84a8e0dca82a3bf28a976535cae5`.

## DEC-20260819-102 — Require counterfactual retention diagnosis before production repair

- Status: superseded for remaining diagnosis by DEC-20260819-104; receipts preserved
- Context: the 50-signal run proved safe execution but mixed six different semantic failure
  candidates: State-target overbreadth, prompt retention pressure, batch pressure, Proposition
  affordance, lifecycle exposure and identity compression. Changing the architecture or prompt from
  the aggregate failure would not identify which pressure was causal.
- Decision: preserve the live run unchanged and reconstruct its exact model turns first. Freeze
  disputed-meaning expectations before results, then run seventeen evaluation-only requests with
  one changed variable at a time. Four ORIGINAL controls are a hard stop gate. Classify outcomes as
  `TARGET_SELECTION`, `PROMPT_POLICY`, `BATCH_PRESSURE`, `ACTION_AFFORDANCE`,
  `LIFECYCLE_EXPOSURE`, `MODEL_CHOICE` or `EVALUATOR` before production bytes may change.
- Scope: the matrix may change model-visible target enums, allowed tools, one exact instruction,
  input-window shape or evaluation-only State context. It may not change the production Semantic
  Loop, trusted admission, canonical State/Memory contracts, Retrieval, schemas, migrations,
  configuration or composition. Automatic State-history discovery remains paused.
- Cleanup and proof gate: the harness and immutable receipts remain evaluation evidence. No
  compatibility path or dual architecture is added. A measured production fix requires a supported
  causal category, the smallest corresponding change, provider-free exact-trajectory proof and a
  separately authorized live repetition.
- Evidence: `artifacts/evaluation/retention-forensics-v1/provider-free-preflight-v1.json` and
  `tests/evaluation/test_retention_forensics.py`.
- Pause result: the first live-matrix attempt executed zero provider calls. Cross-process
  serialization reversed the two `frozenset` capabilities, so all full Turn digests and rendered
  prompt hashes changed even though prompt lengths stayed equal. The hard replay gate stopped the
  run before the live adapter. Preserve
  `artifacts/evaluation/retention-forensics-v1/live-ablation-run-1-preflight-failure.json`; resume
  only after deterministic capability ordering passes exact reconstruction in a fresh process and
  the user provides fresh live-call authorization.
- Resume result: deterministic capability ordering now passes four hash-seed regressions and the
  complete ten-turn reconstruction in a fresh database/process. The v2 preflight matches 10/10
  original Turn digests and provider-prompt hashes. The causal matrix remains unexecuted, so this
  closes only the reproducibility prerequisite and does not authorize production retention repair.
- Live result: the freshly authorized run executed four successful ORIGINAL calls. Batch 4 searched
  LT-7 directly instead of reproducing the preserved VL-4 misrouting, so two literal predicates for
  that single Search decision failed. The hard stop skipped all thirteen counterfactuals. Preserve
  the negative receipt without relaxing the baseline; the matrix produced no causal classification
  and authorizes no production retention change.

## DEC-20260819-103 — Canonically order capabilities at the JSON contract boundary

- Status: accepted and implemented provider-free
- Context: capability membership is semantically a set, but Pydantic serialized its `frozenset`
  iteration order into canonical request digests and provider prompts. Python hash randomization
  could therefore change trusted receipts and model-visible bytes without changing capability
  meaning.
- Decision: keep `frozenset[RunCapability]` as the validated in-memory type and sort capabilities by
  enum value only during JSON serialization for both `SemanticRunRequest` and
  `SemanticTurnRequest`. Use the shared contract boundary rather than separate digest-only and
  provider-only normalizers.
- Lifecycle: supersede only nondeterministic JSON ordering. Preserve validation, membership,
  Python-mode values, public validation schemas, prompt instructions, tool/action schemas,
  persistence and every historical artifact. Add no compatibility path, migration or configuration.
- Proof: four fresh hash-seeded processes produce identical output; the full retained ten-turn
  reconstruction matches every original request/prompt identity; public contract snapshots and the
  complete 614-test provider-free gate pass. No provider call was made.
- Evidence: `src/fyralis/semantic_loop/types.py`, focused regressions in
  `tests/evaluation/test_retention_forensics.py` and `tests/providers/test_codex_cli.py`, and
  `artifacts/evaluation/retention-forensics-v1/provider-free-preflight-v2.json`.

## DEC-20260819-104 — Diagnose persistence as semantic delta before broader ablation

- Status: completed live diagnostic; `INTEGRATION_CONTRACT_REMAINS_BLOCKER`
- Context: the global forensic matrix coupled stable State/Memory over-materialization to an unstable
  VL-4-versus-LT-7 Search decision. Its exact-baseline stop was safe but prevented independent
  retention hypotheses from being tested. The repeated stable behavior suggests a simpler root
  question: persistence may be framed as `what is important?` when it should be framed as `what
  changed?`.
- Decision: supersede the broad matrix as the active diagnostic, without modifying its receipts or
  scorer. Freeze three symptom-local requests: isolated State-delta judgment, exact Batch-1 tool
  integration with only a delta-first policy added, and isolated Batch-3 Proposition/lifecycle
  judgment. Use the latest Batch-1 and Batch-3 outputs as independent negative controls. Cap any
  live execution at exactly three physical calls.
- Interpretation gate: if isolated State and Proposition judgments pass and the integrated
  delta-first request becomes selective, the compact policy is supported for a separately proved
  production change. If isolated judgments pass but integration fails, the current prompt/tool
  contract remains the blocker. If isolated judgment fails, model delta capability is not shown and
  only that boundary may be investigated. No result automatically authorizes production mutation.
- Result: exactly three frozen live calls completed. Isolated State and Proposition/lifecycle
  judgments passed every blocking dimension. The integrated request wrote Orion State, omitted
  Lumen State and kept LT-7 out, but still copied dormant CP-9/Aster into Orion State. The compact
  policy therefore influenced selectivity but did not pass its conjunctive acceptance gate.
- Consequence: do not promote the policy or average partial improvements into a pass. If work
  resumes, inspect the current write/action contract for the smallest conflict that turns a correctly
  recognized dormant condition into persisted State, freeze that repair provider-free and qualify
  it separately. H2/H3 remain paused behind cumulative selectivity.
- Lifecycle: add only an evaluation script, focused tests and immutable artifacts. Preserve every
  forensic receipt. Do not change production prompts, primitives, schemas, migrations,
  configuration, persistence, Retrieval or composition during diagnosis. No compatibility path or
  cleanup worker is introduced.
- Evidence: `scripts/run_delta_first_persistence_diagnostic.py`,
  `tests/evaluation/test_delta_first_persistence_diagnostic.py`, and
  `artifacts/evaluation/delta-first-persistence-v1/provider-free-preflight-v1.json` plus immutable
  live receipt `artifacts/evaluation/delta-first-persistence-v1/live-run-1.json`.

## DEC-20260819-105 — Qualify the capability-shaped prompt before production replacement

- Status: completed live assay; `BASELINE_NOT_REPRODUCED`, candidate not qualified
- Context: DEC-20260819-104 proved the model can make the intended isolated State and Proposition
  distinctions, but the 9,549-character integrated v20 policy still makes dormant CP-9/Aster in
  Orion State semantically defensible. The reviewer proposal removes the competing broad-retention
  objective and composes only modules supported by the turn's actual capabilities and context.
- Decision: preserve production v20 and freeze the reviewer text as an evaluation-only candidate.
  Compare existing and candidate instructions twice on the exact same Batch-1 context, actions,
  targets and output schema. Stop after four calls unless both existing-prompt repetitions reproduce
  CP-9/Aster in Orion State and both candidate repetitions pass the frozen selectivity scorer. Only
  then run the eight predeclared under-retention/adversarial cases, with no retries and a maximum of
  twelve physical calls.
- Interpretation gate: call failures, baseline non-reproduction, A/B candidate failure and
  adversarial failure have distinct frozen classifications. Only
  `CANDIDATE_QUALIFIED_FOR_PRODUCTION_IMPLEMENTATION` permits a separate minimal production change;
  it does not itself promote the prompt or prove the 50-signal trajectory.
- Lifecycle: add the byte-identical reviewer proposal, one evaluation-only assay, focused tests and
  immutable provider-free artifacts. Preserve v20, every prior receipt and all production runtime,
  contracts, State/Memory persistence, Retrieval, schemas, migrations, configuration and
  composition. Retire or delete nothing and introduce no compatibility path. A later passing live
  assay owns the decision to replace v20; the exact 50-signal qualification remains the cleanup and
  production-readiness gate after that separately proved replacement.
- Evidence: `docs/plans/fyralis-v1-delta-first-prompt-revamp-reviewer-proposal.md`,
  `scripts/run_capability_shaped_prompt_assay.py`,
  `tests/evaluation/test_capability_shaped_prompt_assay.py` and
  `artifacts/evaluation/capability-shaped-prompt-v1/provider-free-preflight-v1.json`.
- Result: exactly four successful A/B calls executed. Both existing-prompt controls omitted dormant
  CP-9/Aster from Orion State, so the frozen baseline prerequisite did not reproduce. Both candidate
  controls included CP-9/Aster in Orion and Selene State and therefore also failed their independent
  selectivity gate. The hard stop skipped all eight adversarial cases.
- Consequence: preserve the `BASELINE_NOT_REPRODUCED` receipt without causal attribution or
  post-hoc rescoring. The candidate is not qualified for production, the adversarial gate is
  unexecuted and the 50-signal trajectory remains inapplicable. Any new prompt hypothesis or live
  comparison requires a new decision, frozen provider-free evidence and fresh authorization.
- Live evidence: `artifacts/evaluation/capability-shaped-prompt-v1/live-run-1.json` and its immutable
  prompt and model-call logs.

## DEC-20260819-106 — Localize conditional scope before revising the candidate prompt

- Status: accepted; frozen provider-free, live diagnostic pending
- Context: both candidate calls placed CP-9/Aster into Orion and Selene State while the corresponding
  v20 controls omitted it. The Batch-1 context contains generic current expansion meaning and a
  separate CP-9 rule scoped specifically to EMEA expansion. The candidate says current work about a
  condition may activate it, but does not explicitly prohibit a generic parent activity from
  activating a narrower subtype.
- Decision: do not repeat or rescore DEC-20260819-105 and do not edit production. Freeze two exact
  candidate controls followed conditionally by five paired one-boundary variants: generic expansion
  absent, EMEA explicitly inactive, EMEA explicitly active, a scope guard under the original
  ambiguity, and that same guard under active EMEA planning. Stop after two calls unless both exact
  controls reproduce the candidate failure. Permit no retries and at most twelve physical calls.
- Interpretation gate: if every dormant/active context and both guarded contexts pass twice,
  classify only `SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED`. A drifting control, call failure or
  any failed variant has its own frozen classification. Even the positive classification supports
  only a separately designed prompt hypothesis; it does not change v20, reopen the old adversarial
  cases or authorize the 50-signal trajectory.
- Lifecycle: add an evaluation-only script, focused tests and immutable diagnostic artifacts.
  Preserve the capability-shaped receipt, candidate text, v20, all production runtime/contracts,
  State/Memory persistence, Retrieval, schemas, migrations, configuration and composition. Retire
  or delete nothing and add no compatibility path.
- Evidence: `scripts/run_conditional_scope_diagnostic.py`,
  `tests/evaluation/test_conditional_scope_diagnostic.py` and
  `artifacts/evaluation/conditional-scope-diagnostic-v1/provider-free-preflight-v1.json`.

## DEC-20260819-107 — Execute every frozen scope variant despite control drift

- Status: completed live; `VARIANT_PATTERN_SUPPORTED_WITH_CONTROL_DRIFT`
- Context: DEC-20260819-106 used an exact-control hard stop to protect causal interpretation. The
  user instead requested the complete twelve-call observation even after control or semantic
  failures, so every condition can inform the next hypothesis. This changes execution coverage, not
  the model-visible experiment.
- Decision: preserve v1 unchanged and add `conditional-scope-diagnostic-v2`. Reuse all twelve prompt
  bytes, expectations and scorers exactly. Attempt all requests in order, continue after call and
  semantic failures, make no retries and enforce both required and maximum physical-call count at
  twelve. Report control drift independently from each paired variant result.
- Interpretation gate: only a complete, failure-free run with reproduced controls and all five
  variant groups passing receives `SCOPE_AMBIGUITY_LOCALIZED_AND_GUARD_SUPPORTED`. Complete variants
  with drifting controls, mixed variants, call failures and incomplete physical-call counts retain
  distinct classifications. Observation after a drifting control does not restore causal certainty.
- Lifecycle: v2 supersedes only v1's live early-stop policy for this user-authorized run. Preserve
  v1 evidence and add no production path, compatibility layer, schema, migration or configuration.
  No v2 result directly authorizes prompt promotion or downstream qualification.
- Evidence: `scripts/run_conditional_scope_full_diagnostic.py`,
  `tests/evaluation/test_conditional_scope_full_diagnostic.py` and
  `artifacts/evaluation/conditional-scope-diagnostic-v2/provider-free-preflight-v1.json`.
- Result: all twelve calls completed without a provider failure or retry. The unchanged original
  candidate admitted CP-9/Aster once and omitted it once. All five variant groups passed both
  repetitions: absent generic expansion and explicit EMEA inactivity suppressed dormant CP-9;
  explicit EMEA activity admitted it; and the scope guard correctly separated ambiguous from active
  contexts 4/4.
- Consequence: preserve the control drift and do not upgrade the result to deterministic causal
  localization. The paired pattern supports the scope-specific guard as the smallest next
  evaluation candidate. It still requires the broader adversarial/under-retention gate before any
  production implementation, and production proof before any 50-signal live trajectory.
- Live evidence: `artifacts/evaluation/conditional-scope-diagnostic-v2/live-run-1.json` and its
  immutable twelve-line prompt and model-call logs.

## DEC-20260819-108 — Gate the scope guard on all original adversarial cases

- Status: completed live; `SCOPE_GUARD_ADVERSARIAL_FAILED`
- Context: DEC-20260819-107 gave bounded 4/4 evidence that the scope-specific guard separates the
  ambiguous and active EMEA cases without suppressing the active conditional. The original
  capability-shaped live assay stopped before its eight broader reviewer adversarial cases, so the
  guard has not yet shown that it preserves other active, considered, cross-Object, completed,
  withdrawn, attributed and routine-no-change behavior.
- Decision: add one evaluation-only assay that appends the exact guard to every original
  adversarial request while reusing the original contexts, tools, targets, output schemas,
  expectations and scorers. Attempt the eight cases once each in their frozen order, continue after
  call or semantic failures, permit zero retries and require exactly eight physical calls for a
  complete run. Do not add repeated tuning cases or change the production prompt.
- Interpretation gate: only eight completed calls with no call failure and all eight semantic
  scorers passing receive `SCOPE_GUARD_ADVERSARIAL_PASS`. Distinguish incomplete, provider-failure
  and semantic-failure classifications. A pass qualifies the scope guard only as a broader prompt
  candidate; production implementation and provider-free integration proof remain separate gates,
  and the 50-signal trajectory remains unauthorized.
- Lifecycle: add one evaluator, focused tests and versioned immutable receipts. Preserve all prior
  scripts and evidence. Production v20, runtime/contracts, persistence, Retrieval, schemas,
  migrations, configuration and composition remain unchanged. Retire or delete nothing and add no
  compatibility path.
- Evidence: `scripts/run_scope_guard_adversarial_assay.py`,
  `tests/evaluation/test_scope_guard_adversarial_assay.py` and
  `artifacts/evaluation/scope-guard-adversarial-v1/provider-free-preflight-v1.json`.
- Result: all eight calls completed without a provider failure or retry. Seven cases passed every
  dimension. Withdrawal retired the mutable commitment and avoided a replacement Proposition, but
  the State repeated the withdrawn Friday episode rather than replacing it with only the clean
  current absence of a commitment, so `clean_current_state` failed.
- Consequence: the guard has broad bounded evidence against conditional under-retention and other
  tested regressions, but it has not passed the whole promotion gate. Preserve the failure exactly.
  The next hypothesis must target lifecycle-event versus current-State separation independently;
  do not weaken the frozen scorer, blame the scope guard without a controlled comparison, edit v20,
  or run the 50-signal trajectory.
- Live evidence: `artifacts/evaluation/scope-guard-adversarial-v1/live-run-1.json` and its immutable
  eight-line prompt and model-call logs.

## DEC-20260819-109 — Isolate lifecycle action from current-State projection

- Status: completed live; `AMENDED_BOUNDARY_FAILED`
- Context: DEC-20260819-108 passed seven adversarial capabilities. In the only failure, the model
  retired the mutable commitment and created no replacement, but narrated the withdrawal and
  superseded Friday value inside current State. This is a State-projection defect after a correct
  lifecycle action, not evidence that the conditional-scope guard failed.
- Decision: preserve the scope guard and scorer. Add one 354-character evaluation-only clause that
  requires State to express only the resulting current condition after a lifecycle change, keeps
  transition history in Evidence or lifecycle reasons, and explicitly retains an active
  replacement. Freeze a 2x2 diagnostic: unchanged/amended withdrawal and unchanged/amended active
  Friday-to-Monday replacement. Attempt all four once, continue after failures and permit no retry.
- Interpretation gate: require the withdrawal control to reproduce the exact cleanliness-only
  failure, the active-replacement control to pass, and both amended cases to pass for
  `LIFECYCLE_CLEANLINESS_AMENDMENT_SUPPORTED`. Report amended success with control drift separately;
  amended failure, call failure and incomplete execution retain their own classifications. No
  classification directly authorizes production promotion or the 50-signal trajectory.
- Lifecycle: add one evaluator, focused tests and immutable versioned receipts. Preserve all earlier
  candidate/scope scripts and artifacts. Production v20, runtime/contracts, persistence, Retrieval,
  schemas, migrations, configuration and composition remain unchanged. Retire or delete nothing and
  introduce no compatibility path.
- Evidence: `scripts/run_lifecycle_state_cleanliness_diagnostic.py`,
  `tests/evaluation/test_lifecycle_state_cleanliness_diagnostic.py` and
  `artifacts/evaluation/lifecycle-state-cleanliness-v1/provider-free-preflight-v1.json`.
- Result: all four calls completed without failure or retry, and the exact withdrawal failure
  reproduced. Both controls narrated superseded Friday meaning in State. The amended active
  replacement passed, retaining only the current Monday commitment in State. The amended withdrawal
  removed the historical narration but wrote absence of a delivery date rather than absence of a
  delivery commitment, so its frozen cleanliness dimension failed.
- Consequence: the clause improves current-only projection and does not blanket-suppress active
  replacements, but it does not preserve the semantic dimension reliably enough for promotion.
  Preserve the negative classification. A next hypothesis must constrain projection to retain the
  kind of continuing meaning being ended or replaced, not merely remove historical tokens. Do not
  edit v20, rescore the receipt, rerun live without changed-byte proof and authorization, or start
  the 50-signal trajectory.
- Live evidence: `artifacts/evaluation/lifecycle-state-cleanliness-v1/live-run-1.json` and its
  immutable four-line prompt and model-call logs.

## DEC-20260819-110 — Preserve typed semantic frames in current-State projection

- Status: accepted as an evaluation hypothesis; full live gate failed, not promoted
- Context: DEC-20260819-109 removed transition narration and preserved an active replacement, but
  weakened “no current delivery commitment” into “no customer delivery date.” The remaining defect
  is typed frame substitution: lifecycle action is correct, while current-State projection changes
  the semantic relation being updated.
- Decision: freeze the capability-shaped prompt and exact-scope guard. Supersede only the failed
  354-character evaluation clause with a 765-character typed projection rule in the always-on
  Object-State core. Preserve subject, semantic relation/type, scope, modality and polarity; change
  only supported value/status; prohibit a related-attribute substitute; allow transition history
  only when necessary for a current decision or unresolved uncertainty. Keep mutable-Proposition
  replace/retire mechanics in the conditional Lifecycle module.
- Matrix and execution gate: freeze withdrawal, undated active commitment, active replacement,
  satisfied dependency, reassigned ownership and removed constraint. Require two exact repetitions
  of every case, all twelve calls attempted despite semantic failures and zero retries. A live pass
  requires every repetition of every semantic frame to pass; call failure and incomplete execution
  retain separate classifications.
- Lifecycle: add one evaluation-only evaluator, focused tests and immutable versioned receipts.
  Preserve every prior candidate, clause, scorer and receipt. Production v20, runtime/contracts,
  persistence, Retrieval, schemas, migrations, configuration and composition remain unchanged.
  Retire or delete nothing and introduce no compatibility path.
- Evidence: `scripts/run_typed_state_projection_diagnostic.py`,
  `tests/evaluation/test_typed_state_projection_diagnostic.py` and
  `artifacts/evaluation/typed-state-projection-v1/provider-free-preflight-v1.json`.
- Live result: the authorized clean-commit assay completed all twelve calls with no call failure or
  retry and classified `TYPED_STATE_PROJECTION_FAILED`. Replacement, reassignment and constraint
  removal passed twice; withdrawal and dependency satisfaction genuinely failed twice. Date-unset
  also failed the frozen scorer twice, but both raw responses preserve the current commitment and
  state that its date is not set. That is a frozen lexical-scorer false negative, not evidence that
  the model substituted the semantic frame.
- Consequence: preserve the immutable official result and distinguish it from the evidence-based
  4/6-frame interpretation. The rule improves semantic-frame preservation across multiple types but
  is not reliable enough for promotion because withdrawal lifecycle/current-State behavior remains
  inconsistent and dependency State retains redundant event history. Do not edit production v20,
  post-hoc rescore this receipt, run the eight-case or 50-signal gates, or resume H2/H3 without a
  separately accepted next hypothesis and fresh proof boundary.
- Live evidence: `artifacts/evaluation/typed-state-projection-v1/live-run-1.json` and its immutable
  twelve-line prompt and model-call logs.

## DEC-20260819-111 — Separate current-State projection from conditional lifecycle action

- Status: accepted as an evaluation-only hypothesis; live semantic behavior supported, mechanical
  phrase-list gate false-negative, not promoted
- Context: typed projection v1 improved four of six semantic frames under raw-response review but
  remained unreliable on withdrawal and dependency satisfaction. Its single always-on rule left
  retire/replace choice implicit and permitted minimal transition history, allowing an incorrect
  negative replacement, scope narrowing and redundant clearance-event narration. The frozen
  date-unset scorer also rejected an equivalent correct paraphrase.
- Decision: preserve v1 unchanged. Freeze v2 with two capability-shaped components. Put an
  853-character semantic-frame/current-condition rule in the always-on Object-State core. Put a
  separate 452-character retire-versus-replace decision only in the conditional Lifecycle module
  when mutable targets exist. Retire operative relations no longer in force; replace only relations
  that continue with a changed value; prohibit negative replacements used solely to record absence;
  and exclude causes, transition events, previous values and lifecycle narration from State.
- Evaluator decision: retain the same six semantic cases, repetitions, expectations, frozen call
  ceiling and aggregate gate so the prompt delta is directly comparable. Version the scorer and add
  five positive date-unset paraphrases plus four nearby negative contrasts. Do not alter or rescore
  the immutable v1 receipt.
- Lifecycle: add one versioned evaluation runner, one focused test module and two provider-free
  artifacts. Preserve all v1 scripts, tests and receipts. Production v20, runtime/contracts,
  persistence, Retrieval, schemas, migrations, configuration and composition remain unchanged.
  Retire or delete nothing and introduce no compatibility path.
- Gate: provider-free source recovery, prompt placement/identity, scorer controls and the complete
  repository gate must pass before requesting exactly twelve `gpt-5.6-sol`/medium calls with zero
  retries. A live result does not directly authorize production promotion, the adversarial rerun,
  the 50-signal trajectory or H2/H3.
- Evidence: `scripts/run_typed_state_projection_v2_diagnostic.py`,
  `tests/evaluation/test_typed_state_projection_v2_diagnostic.py` and
  `artifacts/evaluation/typed-state-projection-v2/provider-free-preflight-v1.json`.
- Live result: the clean authorized run completed all twelve calls with no failure or retry. Both
  repetitions of withdrawal and dependency satisfaction fixed the genuine v1 defects, and every
  regression frame remained semantically correct. The immutable classification is nevertheless
  `TYPED_STATE_PROJECTION_FAILED` at 10/12 requests and 5/6 case types because both correct date-unset
  State summaries used one equivalent phrase absent from the frozen whitelist. Only
  `current_commitment_preserved` failed; the replacement action/text and all other dimensions passed.
- Consequence: preserve the official receipt without rescoring and record the separate 12/12,
  6/6 raw-semantic interpretation. Do not rerun the same matrix merely to add another phrase to the
  whitelist. Any next evaluator must treat open-ended semantic equivalence as a distinct adjudication
  boundary. The v2 prompt remains evaluation-only; a separately frozen adversarial rerun and any
  production promotion still require explicit authorization.
- Live evidence: `artifacts/evaluation/typed-state-projection-v2/live-run-1.json` and its immutable
  twelve-line prompt and model-call logs.

## DEC-20260820-112 — Advance accepted typed-State semantics to the frozen adversarial replay

- Status: accepted; provider-free and live adversarial gates passed; production integration completed
  under DEC-20260820-113
- Context: typed projection v2 fixed both genuine v1 failures twice and preserved all regression
  frames. Its two mechanical failures are the same correct date-unset paraphrase missing from a
  lexical whitelist. The user accepted the raw-semantic 12/12, 6/6 interpretation and chose to move
  forward rather than repeat the matrix to chase wording.
- Decision: preserve the immutable v2 mechanical receipt and separate semantic adjudication. Freeze
  the original eight reviewer adversarial cases as the next independent gate, applying only the
  already frozen v2 prompt transform to the exact scope-guarded requests. Retain every case,
  expectation, scorer and tool/schema contract unchanged.
- Capability boundary: the State projection remains always-on. The lifecycle action rule appears
  only for an adversarial request with issued mutable Proposition targets; seven other requests must
  not receive unavailable lifecycle guidance.
- Execution gate: require exactly eight `gpt-5.6-sol`/medium physical calls, all cases attempted even
  after semantic failure, zero retries and clean committed runtime provenance. Passing requires all
  eight frozen scorers to pass; incomplete execution and call failures retain separate
  classifications.
- Lifecycle: add one versioned evaluation runner, focused tests and immutable provider-free/live
  receipts. Preserve the prior adversarial runner and every typed v1/v2 artifact. Production v20,
  runtime/contracts, persistence, Retrieval, schemas, migrations, configuration and composition
  remain unchanged. Retire or delete nothing and introduce no compatibility path.
- Evidence: `scripts/run_typed_state_projection_adversarial_assay.py`,
  `tests/evaluation/test_typed_state_projection_adversarial_assay.py` and
  `artifacts/evaluation/typed-state-projection-adversarial-v1/provider-free-preflight-v1.json`.
- Live result: the clean authorized run completed all eight calls with no failure or retry and
  classified `TYPED_STATE_ADVERSARIAL_PASS`. Every existing scorer passed. The sole prior failure,
  withdrawal State cleanliness, now retires the commitment and writes only that no current customer
  delivery commitment exists; all seven prior passing behaviors remain intact.
- Consequence: the frozen v2 prompt has bounded live support across both the accepted six-frame typed
  matrix and the complete eight-case adversarial replay. This is sufficient to consider a separately
  specified production-integration gate, but it is not production activation or operation proof. Do
  not modify v20, run the 50-signal trajectory or resume H2/H3 without an accepted cutover boundary,
  provider-free integration proof and any separately required authorization.
- Live evidence:
  `artifacts/evaluation/typed-state-projection-adversarial-v1/live-run-1.json` and its immutable
  eight-line prompt and model-call logs.

## DEC-20260820-113 — Promote the exact live-qualified Typed-State prompt as v21

- Status: accepted and implemented provider-free; not deployed or production-operated
- Context: typed projection v2 has accepted 12/12 raw-semantic support across six transition frames,
  and the separately frozen adversarial replay passed all eight existing scorers with no call failure
  or retry. The user authorized the next step as a real-runtime integration with no deployment or new
  LLM calls.
- Decision: make `semantic-state-history-context-v21` the single active prompt for new assimilation
  and reconciliation executions. Promote the exact capability-shaped core, conditional-scope guard,
  always-on typed current-State projection and mutable-target-only lifecycle action rule. Compose
  Search only with `search_memory`, historical-State guidance only with projected historical State,
  Lifecycle only with replace/retire authority, and Reconciliation only in reconciliation mode.
  Preserve the existing question-answering prompt separately.
- Exactness gate: require the production composer to reproduce every instruction string, complete
  Turn digest and rendered provider prompt from the immutable eight-case live passing log. Fragment
  presence or equal prompt length is insufficient. The deterministic integration receipt passes all
  eight exact comparisons and all capability/context module controls with zero provider calls.
- Runtime enforcement: remove v20 finalization-budget prose and other assimilation policy duplicated
  by the provider protocol/schema. Trusted code still enforces handles, tool availability, citation
  rules, Search exclusivity, repair scope and numerical budgets. The protocol remains
  `capability-calls-v6`.
- Lifecycle: v20 is superseded only as the active default for new runs. Preserve all historical v20
  journals, prompts, scripts, scorers and receipts. Update the execution-config default and public
  snapshot. Do not add a feature flag, dual prompt, compatibility read/write, schema or migration;
  retire or delete nothing.
- Verification and evidence: formatting, Ruff, strict mypy over 109 source files, architecture,
  public contracts, I0-I10 and all 679 tests pass. The provider-free receipt is
  `artifacts/evaluation/typed-state-prompt-production-integration-v1/provider-free-receipt.json`,
  SHA-256 `64c9d4581358d438d198ec5477d1a8537d2cf269352fb1e3157ce8625bb9118c`.
- Consequence: current code is cut over to v21, but no deployment, fresh live-model quality run,
  50-signal trajectory, H2/H3 resumption or production-operation claim follows. Each remains a
  separate advancement boundary requiring explicit authorization where applicable.

## DEC-20260820-114 — Harden and complete H2 before exposing history to the model

- Status: accepted and implemented provider-free; H3 is resumed but not yet complete
- Context: the isolated H2 selector recovered every frozen oracle window, but two robustness defects
  remained outside that corpus. Intersecting common terms across candidates alone erased every term
  for a one-candidate set, while per-row budget admission could omit an oversized anchor yet retain
  its adjacent row outside any reported anchored window.
- Decision: advance the selector contract to `same-object-state-history-v2`. Define ignored common
  terms as those shared by current State and every candidate, and admit each ranked anchor's bounded
  window atomically. Overlapping already-admitted rows may be reused, but every selected State must
  occur in a reported window containing at least one surviving anchor.
- Proof: focused regressions cover both defects. The unchanged six-case oracle assay still returns
  8/8 exact and 8/8 semantic-equivalent targets, both negative cases remain empty, and access,
  duplicate-current, replay and State-compression-loss failures remain zero. Formatting, Ruff,
  strict mypy over 110 source files, architecture, public contracts, I0-I10 and all 685 tests pass.
- Lifecycle: add the versioned v2 receipt; modify the selector, current assay identity and focused
  tests; supersede only v1 selector behavior in current code. Preserve the immutable v1 receipt,
  its source commit, fixture, State-store read and every earlier live/evaluation artifact. Add no
  schema, migration, runtime projection, provider call, feature flag or compatibility path. Retire
  or delete nothing; production history remains empty until H3 completes atomically.
- Evidence: `artifacts/evaluation/state-history-discovery-v2/provider-free-receipt.json`, file
  SHA-256 `d1f73db80b5397a500c5285108e094aa7bad4ee94b432748106f9b2c3b9129a0`, receipt digest
  `d3a95d5d412abd8eed9dd6a8aedaa9c05c04a796ae53eacd70fb69a5fa780d58`.

## DEC-20260820-115 — Activate history projection only with exact journaled lineage

- Status: accepted and implemented provider-free; not deployed or live-model qualified
- Context: H2 proved bounded selection but production still supplied an empty historical tuple. The
  accepted H3 boundary forbids exposing a prior interpretation unless the same atomic change freezes
  exactly which Object/version/effect inputs the model saw and prevents those inputs from acquiring
  Evidence, citation, mutable-handle or canonical Memory authority.
- Decision: select history once before the first model turn, store the selected windows in the
  existing `ObjectLocalStateSnapshot`, project them through the existing Object-local State section
  and add exact `historical_state_inputs` references to `ObjectLocalStateFormationContext`. Admission
  compares the complete claimed reference tuple to the journal snapshot. Replays reconstruct from
  the snapshot without another selector read or model call.
- Compatibility: formation JSON that predates H3 omits the new field during digest reconstruction.
  Every new effect explicitly writes the field, including `()`, so legacy absence and current empty
  lineage remain distinguishable without a migration or second table.
- Authority boundary: historical State has no provider handle and is marked superseded orientation
  only. Its references never enter supporting Evidence IDs, Proposition basis, same-as support,
  answer citations or Object grounding authority. Exact factual support still requires Evidence.
- Lifecycle: add three bounded journal/formation contracts, one public formation-reference export,
  one provider-free assay/receipt and focused tests. Modify runtime selection/projection, admission,
  formation serialization, public snapshot and records. Supersede only the always-empty assimilation/
  reconciliation history projection when selection is nonempty. Preserve prompt v21, all H1/H2 and
  v21 receipts, question behavior, schemas, migrations, provider protocol and canonical Retrieval.
  Retire or delete nothing; TODO-20260817-036 owns eventual absent-field cleanup.
- Verification: five H3 receipt scenarios pass with zero provider calls. Formatting, Ruff, strict
  mypy over 110 source files, architecture, public contracts, I0-I10 and all 687 tests pass.
- Evidence: `artifacts/evaluation/state-history-runtime-integration-v1/provider-free-receipt.json`,
  file SHA-256 `eb3892fd7a961d22d9c2e18a3947d593c83197b8cd00e7a631f141a4017de11a`,
  receipt digest `67934ec1cc66579109c8ed3f32115c376268c73ae9e640c34c3e08fd12d16ced`.

## DEC-20260820-116 — Freeze H4 as five Oracle/Automatic pairs with separate failure layers

- Status: accepted and provider-free complete; live execution completed under DEC-20260820-117
- Context: H2 proves selector recall and H3 proves runtime projection/lineage, but neither shows that
  the live model uses automatically selected windows as well as the oracle window. H1 already owns
  Current controls, while restricted history is correctly tested by never exposing it.
- Decision: compare Oracle trajectory with Automatic trajectory across Legal, correction, Selene,
  counterexample and duplicate cases. Do not rerun Current and do not spend a provider call on the
  restricted non-exposure case. Execute exactly ten independent `gpt-5.6-sol`/medium calls from one
  clean committed runtime, continue through all calls after any failure, and preserve rendered
  prompts, responses, call records and complete selector receipts.
- Evaluation boundary: score discovery recall, context precision and downstream use independently.
  Both arms use the frozen factorized v6 diagnostic and seven fields. Automatic additionally rejects
  distinctive meaning from semantically irrelevant adjacent rows. An oracle pass plus selector miss
  is `SELECTOR_RECALL`; oracle pass plus automatic failure with full recall is `DOWNSTREAM_USE`;
  oracle failure is `ORACLE_DOWNSTREAM`. Only `SELECTOR_RECALL` can nominate H5, and it does not by
  itself satisfy H5's precise-model-question requirement.
- Provider-free result: all six discovery rows pass, including empty duplicate/restricted results
  and absent forbidden restricted text. All ten scripted Oracle/Automatic outcomes pass every field
  and precision check. H5 has no provider-free activation candidate.
- Lifecycle: add one evaluation-only runner, focused test and immutable preflight; modify plan and
  learning records. Preserve H1-H3 artifacts and all production bytes. Add no prompt, runtime,
  schema, migration, provider tool, Retrieval domain, State handle, index or compatibility path;
  supersede, retire and delete nothing.
- Verification: formatting, Ruff, strict mypy over 110 source files, architecture, public contracts,
  I0-I10 and all 690 tests pass with zero provider calls.
- Evidence: `artifacts/evaluation/state-history-automatic-oracle-v1/provider-free-preflight.json`,
  file SHA-256 `4e79848a826f7ea9ecf8ef1b3f2fd40d9ac883b68d2e6540f3a1e3852bde00f3`,
  receipt digest `0910d7f78a7a67c936de47b2bb28351c2dff3ebb2f678a8fa6112a492aaaf7ef`.

## DEC-20260820-117 — Preserve the failed H4 receipt attempt and reject H5 activation

- Status: accepted; H4 live completed but did not qualify; H5 skipped
- Context: the first authorized ten-call H4 process completed its loop but failed during receipt
  construction because a relative artifact path was made relative to an absolute root. Ephemeral
  child outputs were unrecoverable. A replacement run was necessary for a semantic verdict, while
  hiding the first ten attempts would make lifecycle accounting false.
- Decision: preserve v1 as `NOT_EVALUABLE`, count its ten attempts, version the harness, resolve all
  paths before calls and durably journal every v2 attempt before continuing. Treat v2 as a new frozen
  ten-call set under the user's active ten-hour authority. Report twenty cumulative attempts and only
  ten scored outcomes.
- Live result: every v2 call succeeded and parsed. Selector recall was 8/8 and access, duplicate and
  restricted gates passed. Automatic Legal included adjacent causal State v3 and changed an
  unresolved hypothesis into a resolved `CURRENT_STATE` conclusion. The unchanged classifier calls
  this `DOWNSTREAM_USE`; raw inspection localizes the cause to selected-context precision. Both
  counterexample arms expressed the intended semantic contrast but missed one frozen lexical synonym
  group. Preserve the 7/10 synthesis, 9/10 resolution and 9/10 destination mechanical score.
- H5 boundary: activate H5 only for a missing needed window plus a precise model-authored historical
  question. Neither occurred. Do not add State-history Search fields or another provider tool. The
  next semantic work is a separately frozen H4 precision repair, not H5 or H7.
- Lifecycle: modify only the evaluation harness and tests; add v1 failure evidence, v2 preflight and
  live artifacts. Preserve all production runtime, prompt, schema, migrations, Retrieval and H1-H3
  receipts. Retire or delete nothing.
- Evidence: `artifacts/evaluation/state-history-automatic-oracle-v1/live-run-1-harness-failure.json`,
  SHA-256 `168886d06151fb382572b54c352fc4f26a386202922fe5fb453cc4778ecfdaef`;
  `artifacts/evaluation/state-history-automatic-oracle-v2/live-run-1.json`, SHA-256
  `a44019e74b7bfc14ef8ff49e21253fb5a6f4ff724653a4a1a70c40e12f1d5185`.

## DEC-20260820-118 — Keep the existing State owner/version index after H6 measurement

- Status: accepted and provider-free complete; no new index authorized
- Context: H6 forbids a `StateTransitionIndex`, text-search index, vector table or derived transition
  projection until bounded direct reads fail a measured recall or latency gate. H4 had no selector
  recall miss, so only direct-read scale and latency remained to measure.
- Decision: measure the actual bounded query and complete `load_history` path on 120,000 migrated
  Object-State rows. Require exact last-256 version recovery, an index-backed State-table plan with
  no sequential scan, direct p95 at or below 25 ms and complete store p95 at or below 750 ms. Keep
  the existing index when those provider-free local gates pass.
- Result: `object_local_state_latest_idx` served the query; versions 44-299 were exact. Direct p95 was
  0.920 ms across forty samples. Complete store p95 was 139.549 ms across twelve samples, including
  snapshot and per-State Evidence visibility. Both pass, so `new_index_recommended=false`.
- Verification: formatting, Ruff, strict mypy over 110 source files, architecture, public contracts,
  I0-I10 and all 695 tests pass.
- Lifecycle: add one evaluation-only runner, three focused tests and one immutable receipt. Modify no
  production runtime, schema, migration, index, contract, configuration or composition root. Add no
  compatibility path or cleanup obligation; supersede, retire and delete nothing.
- Evidence: `artifacts/evaluation/state-history-direct-read-v1/provider-free-receipt.json`, file
  SHA-256 `3525f2dfc52e71880f5f25a533f73e370239f03a515fdaf3331f584cfacc38f6`,
  receipt digest `6a438d661abf0d4e8a5b742356a69512fe36283b5dd21fb5c8c9531ee7e5ec0f`.

## DEC-20260820-119 — Score H4 inputs by their actual epistemic content

- Status: accepted and implemented provider-free; immutable v2 mechanical score preserved
- Context: H4's Legal oracle supplied only co-occurrence, while Automatic also supplied a valid
  causal State saying legal review delayed launch. Requiring both arms to remain unresolved treated
  unequal inputs as if they carried equal epistemic strength. The user explicitly accepted the
  automatic resolved answer as correct. Both counterexample outputs also expressed the intended
  logic but missed one lexical synonym group.
- Decision: add a versioned `input-conditioned-correctness-v1` adjudication. Keep the oracle answer
  unresolved for its weaker input; accept Automatic as resolved Current State with required source
  inspection for its stronger causal input. Accept the explicit counterexample construction on its
  meaning. Track automatic non-review detail as non-decisive noise because it changes none of the
  seven factorized decisions. Do not rewrite, rename or silently rescore the v2 receipt.
- Result: all 10/10 immutable H4 raw outcomes pass, source integrity and exact 8/8 oracle recall pass,
  and H5 remains ineligible. This closes H4 under the user's accepted causal interpretation; it does
  not claim that every adjacent detail is ideal or that the old mechanical evaluator passed.
- Lifecycle: add one evaluation-only adjudicator, focused tests and immutable receipt. Supersede only
  the equal-outcome benchmark interpretation. Preserve all provider responses, selector/runtime
  bytes, schemas, migrations, prompt, Retrieval and old scores; retire/delete nothing.
- Evidence:
  `artifacts/evaluation/state-history-automatic-oracle-v3/provider-free-adjudication.json`, SHA-256
  `780ea292878f98bee93a54cd6c1c1ffbd1f39bd46408299e4f12ab32a2a281d3`.

## DEC-20260820-120 — Freeze H7 as the real 50-signal automatic-history flow

- Status: accepted and provider-free complete; live run 1 completed and failed downstream
- Context: H2/H3 component proof and the accepted H4 adjudication do not prove one longitudinal
  runtime where State is compacted, dormant meaning disappears, automatic history reactivates it,
  exact Evidence is inspected only when needed, correction remains canonical and replay is stable.
- Decision: use one fresh 50-signal corpus in five exact ten-signal batches through the production
  Semantic Loop. Require three independently scored reactivations (LR-7 cause, BC-9 rule and
  RV-1/RV-2 counterexample), one total-order contract correction, one multi-step dependency, one
  duplicate/non-basis signal and one restricted historical-State control. Use ordinary Retrieval for
  two exact Evidence descents; inject no oracle history and add no H5 path. Require every updated
  State formation's historical versions to exactly equal provider projection and immediate replay to
  add zero provider calls and zero history reads.
- Provider-free result: all five batches and reconciliation pass in eight model-shaped attempts and
  zero provider calls. Three of three meanings reactivate; restricted version 1 never enters history,
  model context or receipt; State remains compact/citation-free; final Memory has exactly the
  corrected contract, BC-9 rule and review counterexample. The live cap is ten physical calls using
  `gpt-5.6-sol`/medium; each prompt and response must be durably journaled before continuation.
- Live result: all five batches and nine physical calls completed; every provider call succeeded,
  but zero of three complete reactivation gates passed. Automatic H2 history and restricted-history
  filtering worked, and the model used historical orientation to Search rather than treating it as
  proof. Bounded Search omitted exact old Evidence 3 and 5/6, so the model safely left the LR-7 cause
  and RV counterexample unresolved. Preserve the raw failure. Lexical semantic-equivalence misses,
  hard-coded State-version assumptions and an Atlas-only/bare-version lineage comparison are
  separate evaluator defects and do not erase the real Evidence-descent failure.
- Lifecycle: add one evaluation-only runner, focused tests and immutable preflight. Modify no
  production prompt/runtime, contract, schema, migration, configuration, index or composition root.
  Preserve H2-H6 and all failed/live evidence. Add no feature flag or compatibility path and
  retire/delete nothing.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v1/provider-free-preflight-v2.json`,
  SHA-256 `0f1b3aadc852ff4cd005dda0359af1d7d0f50f9e8144db78c6982bf6c0e0d585`,
  receipt digest `5720d8f75d470ea7837bfa69e4d703d04237d55ad6a0ff81a976ab0d18c77d42`;
  `artifacts/evaluation/state-history-longitudinal-v1/live-run-1.json`, SHA-256
  `dc3ca79831193cbabc8f9b17c6f36405d097bc84523524392ec94b55f4a6ac04`, receipt digest
  `f98934b2459213ba8bfb7414fb5129fc7ef906ac076093b8b2da5c260a2ad9f0`.

## DEC-20260820-121 — Test a temporary doubled H7 Search budget before ranking work

- Status: accepted and live comparison complete; temporary H7 override retained
- Context: H7 v1 selected the right historical State and induced the right Evidence questions, but
  each twelve-result Search spent three slots on current Propositions and nine on Evidence selected
  from 41/48 offered Evidence candidates. Exact older Evidence 3 and 5/6 did not reach the model.
  The user chose the simplest temporary hypothesis: admit more results now because visible citation
  requirements may later change.
- Decision: version the unchanged H7 assay as `state-history-longitudinal-v2` and change only its
  per-Search budget from 12 results/12,000 characters to 24 results/24,000 characters. Freeze corpus,
  prompt v21, Retrieval/fusion, evaluator, model/configuration, one Search round/question, ten-call
  cap and all semantic expectations. Keep internal Evidence grounding distinct from future removal
  of user-visible citations.
- Provider-free result: all five batches, 3/3 reactivations, exact Evidence descent, access control,
  correction, duplicate behavior and replay pass in eight deterministic attempts and zero provider
  calls. This proves wiring and a clean controlled comparison, not live quality.
- Live result: all five batches completed in eight successful calls. Automatic history plus one
  precise Search delivered Evidence 3 and reactivated the LR-7 cause. BC-9 and the RV counterexample
  were already current Propositions from batch 1, so batch 5 correctly reused Memory without Search
  and activated both in State. Final Memory was canonical and access/replay gates passed. The frozen
  aggregate still reports 0/3 because it requires one canned write/Search topology.
- Limit isolation: replaying the exact failed v1 LR-7 question against the same frozen v2 snapshot
  omitted Evidence 3 at 12 results and included it at 24. The actual live question offered only three
  results, so query precision also contributed and the live turn alone is not a causal budget proof.
  The temporary 24/24,000 override is justified for this measured LR-7 case but is not a general
  ranking solution.
- Lifecycle: modify the evaluation runner and focused budget assertion; add a new immutable v2
  preflight and learning/handoff records. Supersede 12/12,000 only for future H7 qualification runs.
  Preserve v1 code provenance, failed receipt and journals. Production defaults, prompt, Retrieval,
  runtime, contracts, schemas, migrations, configuration roots and indexes remain unchanged. The
  temporary v2 override is owned by H7 evaluation and should be retired when the citation/grounding
  policy is finalized or when the controlled live comparison shows it does not deliver the exact
  older Evidence.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v2/provider-free-preflight.json`,
  SHA-256 `b9e5220520f2c42b137209f7ecd73b3f363b9b2ce9105535a4d5674998ad7233`, receipt digest
  `4cbc547026ee254b7e61f54cfe940bff82d5d1e59be9697045d2893bc48db0ca`;
  `artifacts/evaluation/state-history-longitudinal-v2/live-run-1.json`, SHA-256
  `e7c67fe726e39ca52b2dae7f0e6a20b9154dcbc211e73370f98d4ee0bac9ba43`, receipt digest
  `d5ed528d1fa203f45b1b10ed62089a3acd051b83576a34e471a58a91e9489553`;
  `artifacts/evaluation/state-history-longitudinal-v2/provider-free-budget-replay.json`, SHA-256
  `151ad8332fa2007d375d7f402dd0d8c0c0a4043cc7a817deacff2a9ffaae305b`.

## DEC-20260820-122 — Close H7 with a separate invariant adjudication

- Status: accepted and implemented
- Context: H7 v2 completed every live call and produced the correct longitudinal outcomes, but its
  frozen evaluator reported 0/3 because it required early dormant facts in State, literal wording,
  one State version per batch, Atlas-only formation lineage and Search even when current Memory
  already answered the question. Rewriting the live receipt or rerunning the model would destroy the
  proof boundary or spend calls without adding evidence.
- Decision: add `longitudinal-outcome-invariants-v1` as a provider-free adjudication of the pinned
  immutable v2 receipt. Require complete successful execution, automatic rather than oracle history,
  access and replay safety, canonical correction/final Memory, Evidence-backed LR-7 reactivation,
  valid BC-9/RV reactivation from current Memory, unresolved restricted content, duplicate control
  and explicit preservation of the raw mechanical failure.
- Result: 12/12 invariants pass with zero provider calls. Four focused negative controls prove the
  gate rejects missing LR-7 Evidence, missing BC-9 Memory, missing RV semantics and restricted prompt
  leakage. The original receipt remains mechanically failed at 0/3.
- Lifecycle: add one evaluation-only adjudicator, focused tests and a versioned immutable receipt.
  Supersede the frozen evaluator only for H7's formal semantic verdict; preserve its score, receipt,
  journals and analysis. Modify no runtime, prompt, Retrieval, contract, schema, migration, index,
  global configuration or compatibility path. Retire/delete nothing. Keep 24/24,000 evaluation-only
  until a named production consumer justifies a targeted promotion.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v2/provider-free-adjudication.json`,
  SHA-256 `21e76ce31c356aa8034e097e667a41f45038078153c41b3c35bbdc8f6cd1b6bd`, receipt digest
  `9435b715e08645c262efe870cc48353280261c72af37860238ea2036d1c76043`.

## DEC-20260820-123 — Stop company-demo implementation at the failed live correction gate

- Status: accepted; downstream stages blocked
- Context: the reduced provider-free rehearsal passed, and the frozen bounded live canary produced
  correct grounded answers plus real canonical writes. It did not create the target Product
  correction or historical reactivation required by the plan; mixed long-document batches instead
  drew semantic attention to unrelated Project objects.
- Decision: preserve the failed live receipt and retained database, spend no unused calls on
  post-hoc repair, and stop sequential implementation before the saved-query CLI and full
  52,047-signal run. A later attempt must use a new versioned corpus/evaluator that isolates target
  lifecycle attention from long-document pressure, pass focused/provider-free proof on changed
  bytes, and receive fresh live authorization.
- Lifecycle: preserve the provider-free pass and live failure as immutable evidence. Add no runtime
  workaround, prompt change, feature flag, compatibility path, schema or migration. Retire/delete
  nothing; the blocked stages remain explicit under TODO-20260820-040.
- Evidence: `artifacts/evaluation/company-demo-live-canary-v1/runs/live-20260820T225324Z/failed-receipt.json`.

## DEC-20260821-124 — Advance the company demo after versioned v2 semantic adjudication

- Status: accepted and implemented; supersedes the downstream block in DEC-20260820-123
- Context: v2 isolated an explicit active incident lifecycle across four exact ten-signal batches.
  The model produced the required suspected, unknown, corrected and closed target States, used
  historical State in later formation, answered both questions from authorized Evidence and made
  no episode-only Proposition. The only raw failure came from matching `remains pending` inside the
  explicitly settled phrase `no incident remediation remains pending`.
- Decision: preserve the raw failed receipt and score it with a separate provider-free
  `active-incident-semantic-destination-v2` adjudication that distinguishes affirmative pending
  claims from explicit negation. Treat the adjudicated pass as satisfying the plan's bounded live
  prerequisite. Implement the saved-state live-query controls, then permit only the open
  provider-free 52,047-signal scale stage from clean committed bytes.
- Lifecycle: modify the evaluation-only scorer and focused controls; add one immutable adjudication,
  one adjudication script, saved-query live wiring, demo-local full-run Search controls and an
  operator runbook. Preserve both v1 and v2 raw receipts, journals, exports, dumps and retained
  databases. Modify no production semantic runtime, prompt, Retrieval algorithm, schema, migration
  or global default. Retire/delete nothing.
- Evidence: `artifacts/evaluation/company-demo-live-canary-v2/runs/live-20260821T054042Z/failed-receipt.json`
  and `artifacts/evaluation/company-demo-live-canary-v2/runs/live-20260821T054042Z/semantic-adjudication-v1.json`.

## DEC-20260821-125 — Use an evidence-only deterministic control for the full scale lane

- Status: accepted and implemented
- Context: the first open scale attempt failed terminally after its first ten routine records. The
  legacy provider-free mirror proposed ten `remember` calls, including one ambiguous Person. Repair
  then expanded the scope to nineteen record copies and exhausted the finalization action budget.
  This was zero-provider deterministic behavior, not model quality or a production admission bug.
- Decision: preserve the v1 scale failure and never resume it across changed bytes. For the scale
  lane only, select `provider-free-evidence-only-v1`: assimilation and reconciliation return
  `no_change`, questions still use ordinary Retrieval and cited Evidence, and external call count
  remains zero. The full run proves ingestion, batching, persistence, restart and question
  continuity; semantic write quality remains owned by the passed bounded live canary.
- Lifecycle: add one optional evidence-only behavior to the existing evaluation control and select
  it explicitly in the provider-free corpus runner. Preserve the legacy mirror as the default for
  existing focused fixtures. Add no schema, migration, prompt, Retrieval change, feature flag or
  compatibility read/write path. The v1 failure bundle and database remain immutable evidence.
- Evidence: `artifacts/evaluation/companyyear-executions/open-demo-reliability-v1/failures/failure-2c2ba0afa745.json`.

## DEC-20260821-126 — Stop the full demo at the scale and replay failures

- Status: accepted; full scale blocked
- Context: the fresh evidence-only v2 run completed 226 exact ten-signal batches with zero external
  calls, zero Propositions, zero Object-State effects and no semantic workflow failure. Throughput
  then degraded from about 6.1 records/second over ordinals 10–500 to 0.74 records/second over
  2,000–2,250. Active PostgreSQL statements showed growing Evidence/binding candidate queries in
  Retrieval bootstrap. An operator interruption at a durable cursor of 2,261 left Evidence and
  binding writes through ordinal 2,270. Resume replayed ordinal 2,261 and failed with
  `ObjectCommandConflict` because a deterministic bind command ID carried a changed request digest.
- Decision: preserve the v2 bundle and retained database, make no further resume or full-run claim,
  and block the runbook. The next work package must separately prove bounded Retrieval growth and
  idempotent replay when signal-level writes commit ahead of the saved corpus cursor. Only then may
  a new digest-separated full run start.
- Lifecycle: add no post-hoc database edit, cursor advance, compatibility bypass, schema, index or
  retry loop in this closeout. Preserve both scale failures, the v2 running batch, event log, export
  and dump. The evidence-only control remains because its focused behavior passed and it removed the
  record-copy regime; it does not solve either newly observed runtime defect.
- Evidence: `artifacts/evaluation/companyyear-executions/open-demo-reliability-v2/failures/failure-640ed08e973e.json`.

## DEC-20260821-127 — Recover exact CompanyYear binding receipts instead of coupling every signal to the cursor file

- Status: accepted and implemented provider-free
- Context: scale v2 persisted Evidence and bindings ahead of its JSON cursor. On process restart,
  the same semantic bind request could serialize the worker's frozenset compartments in a different
  order, changing the legacy request digest and raising `ObjectCommandConflict`. Semantic batch
  membership was already durable and exact; adding another membership store or cross-database/file
  transaction would duplicate authority and add a new failure boundary.
- Decision: keep fresh binding execution unchanged. If a deterministic CompanyYear bind command
  hits a legacy digest conflict, load its immutable receipt and accept it only when tenant, Evidence,
  exact mention, resolver and expected corpus Object match. Count that receipt once in the logical
  signal and continue creating only missing bindings. Reject missing, wrong-kind, malformed or
  semantically mismatched receipts.
- Proof: provider-free fault tests cover a crash after all signal bindings commit and after one of
  several bindings commits, with forced digest drift on restart. Both finish with exact counters,
  canonical row counts and signal-event ordinals. A fresh 200-signal rehearsal matches its
  uninterrupted control and passes integrated fault recovery with zero provider calls.
- Lifecycle: modify only the CompanyYear application executor and focused tests. Add no schema,
  migration, cursor, batch store, feature flag, prompt, configuration or public contract. Preserve
  the generic Object command conflict rule and every historical receipt/database. Retire/delete
  nothing; the full semantic bootstrap remains selected and FMR8 stays deferred.

## DEC-20260821-128 — Stop the replay-repair live gate after invalid investigation repair

- Status: accepted; full scale blocked
- Context: the clean-byte v3 live canary's first response used unresolved pronouns in three calls.
  Local repair replaced those siblings, but the replacement investigation's resolution need named
  no issued focus Object. Trusted admission correctly rejected it, and the configured repair budget
  terminated the workflow after two successful physical calls.
- Decision: preserve the failed receipt and retained database, spend none of the six unused cap
  calls and do not start the 52,047-signal provider-free run. This is a genuine semantic-response
  failure, not an evaluator wording defect, so do not create an adjudication or bypass admission.
- Resume gate: reproduce the investigation-repair behavior provider-free, make only a demonstrated
  fix, complete proportional validation on changed bytes, freeze a new clean-byte preflight and
  obtain fresh explicit live authorization.
- Lifecycle: add the immutable failed bundle and records only. Preserve all prior live/scale
  artifacts and databases. Change no runtime, prompt, schema, migration, configuration, public
  contract or provider protocol in this stop closeout.

## DEC-20260821-129 — Type Investigation identity and contain exhausted noncanonical effects

- Status: accepted and implemented provider-free; supersedes only the prose-derived Investigation
  focus rule in DEC-20260814-068 and extends DEC-20260816-073 after its one-repair ceiling
- Context: the failed replay-repair canary exposed two coupled defects. Investigation identity was
  inferred from free-form `resolution_need`, so semantically sensible generic retrieval prose could
  invalidate an otherwise focused request. Then one invalid optional Investigation terminally
  discarded separately valid canonical State/Memory siblings. Independently, unordered access
  compartments could hash the same logical request differently in a fresh process.
- Decision: require nonempty, unique issued Object handles in `focus_objects` and persist those
  handles as the Investigation's complete focus. Keep question, materiality and resolution prose
  self-contained and grounded for safety, but do not derive focus authority from prose. Preserve
  one local repair. Only after that repair is exhausted, and only when every still-invalid call is
  noncanonical Investigation work and at least one valid sibling remains, finalize the valid
  siblings and record each rejected call's original ordinal, tool, diagnostic and digest. Invalid
  canonical work, pure Investigation responses, forbidden-mode calls and frontier-budget failures
  retain terminal fail-closed behavior. Serialize access-label and principal compartments in
  sorted JSON order before request hashing.
- Lifecycle: add typed focus and rejected-effect outcome fields, prompt v22/protocol v7, exact
  runtime/provider/hash-seed regressions and a v4 live-preflight runtime gate. Modify provider
  schema/parsing, trusted admission, bounded repair finalization, CompanyYear protocol selection,
  public contract snapshot and focused tests. Supersede prose-derived focus and all-or-nothing
  coupling only for exhausted noncanonical siblings. Preserve strict canonical atomicity, the
  one-repair ceiling, all prior receipt digests/databases/migrations, the accepted 500k Retrieval
  gate and every failed live/scale bundle. Add no table, migration, feature flag, dual read/write,
  provider call or 5M work. Retire/delete nothing; historical outcome JSON loads through the
  permanent default-empty additive field, not a temporary compatibility path.
- Proof: the exact mixed State/Investigation failure shape, repeated invalid-Investigation
  exhaustion and zero-call replay, issued-focus provider schema/round-trip, admission rejection of
  invented focus, pure-Investigation fail-closed controls and four fresh hash seeds pass. Scoped
  Ruff, strict mypy, contract snapshot and the complete repository suite pass with zero provider
  calls. Clean commit `d558d9a` then produced the passing zero-call v4 preflight with runtime digest
  `1732b076962749d5fabfb2c617852f97fa4998fd8e4a7715f5edd87cab48a117`. Fresh live authorization
  remains a separate gate.

## DEC-20260821-130 — Accept the v4 live canary and advance to provider-free scale

- Status: accepted; bounded live prerequisite passed, full scale not started
- Context: the fresh authorization covered one clean-byte, open-synthetic, eight-call canary. The
  run matched preflight/runtime digest `1732b076962749d5fabfb2c617852f97fa4998fd8e4a7715f5edd87cab48a117`,
  completed four exact ten-signal batches and two read-only questions, and used the full frozen cap
  without a transport or model-call failure.
- Decision: accept the immutable raw receipt as a pass with no adjudication. The target Product
  State advanced through suspected network saturation, unknown cause, corrected expired credential
  and closed/operational stages; formation reactivated prior State; both questions cited authorized
  public Evidence and changed no canonical count; restricted citations and episode-only current
  Propositions were empty. Treat this as satisfying the plan's bounded live gate and making the
  provider-free 52,047-signal execution the next eligible stage. Do not infer deployment,
  production operation or authorization for another live call.
- Repair evidence: batch 1 used one successful local repair and opened one typed-focus
  Investigation. Batch 4 exhausted repair on a remaining `open_investigation` pronoun error; the
  terminal outcome recorded ordinal 7, diagnostic `unresolved_reference[its,its]` and the exact call
  digest, rejected that noncanonical effect, and committed valid canonical siblings. This is direct
  live proof of DEC-20260821-129's authority boundary.
- Lifecycle: add the immutable receipt, model-call/event journals, State timeline, portable export
  and database dump; update plan, runbook, TODO and learning records. Preserve the retained database
  `fyralis_demo_live_7f30c1fb04d9`, every older failed/pass artifact and all source/test bytes. Add
  no schema, migration, configuration, compatibility path or 5M work; retire/delete nothing.
- Evidence: `artifacts/evaluation/company-demo-live-canary-v2/live-canary-receipt-repair-v4.json`,
  file SHA-256 `f8d88c99a882f9078e6523f5cc066811c17215fd82a304ed57a8ddff85dd1a46`,
  receipt digest `768197b7bac9d0ee7a4f757c4c6bdd8b663d218288daa10c8d8d9f4529c95372`.

## DEC-20260821-131 — Accept 18,000 signals and cancel full-corpus completion

- Status: accepted; company-demo reliability task closed at a partial-scale boundary
- Context: fresh provider-free scale v3 processed 15,000 signals in three bounded completed
  invocations, then an operator interrupt left an unmatched started event after durable ordinal
  16,924. Exact resume processed 1,076 more signals to `next_ordinal=18001`. At that boundary the
  user explicitly shortened the target from 52,047 to 18,000 because elapsed time was too high and
  directed the task to finish and save everything.
- Decision: accept 18,000 as the scale/continuity proof boundary and cancel TODO-20260820-040's
  original full-corpus requirement. Preserve `completed=false`, `status=partial` and
  `system_quality_claim=false`; these distinguish an accepted project boundary from corpus or
  semantic-quality completion. Do not resume scale v3 unless the user explicitly creates a new
  goal.
- Evidence: 18,000 native reads and Evidence appends, 17,736 inserted Evidence rows, 264 duplicate
  appends, 69,947 bindings, 1,807 assimilation workflows, 111 reconciliation scopes and 50
  scheduled questions. Assimilation, reconciliation, question, unresolved-binding and
  ambiguous-binding failure counts are all zero; forbidden question fragments and canonical-write
  increments during checkpoints are zero; external calls and physical call allowance are zero.
  Final receipt digest is `3058489ab9578a60a42c7d2199341029c9bc5da51ccb71946814a477a830588e`;
  closeout SHA-256 is `d3b081c77817544d4fadb7e24ad657858969f677c0b668ae545c77bc97566958`.
- Lifecycle: add and preserve the complete 332 MiB v3 run bundle plus a compact closeout record;
  modify only plan/runbook/learning records. Preserve the retained database, append-only event
  journal, four immutable receipts, portable export, database dump, full source corpus and every
  earlier artifact. Modify no source, tests, prompt, schema, migration, configuration or provider
  protocol. Retire/delete nothing; the remaining 34,047 signals are unprocessed by explicit scope.

## DEC-20260821-132 — Stop the first 18,000-signal live attempt on State-copy behavior

- Status: accepted failure; live execution stopped and must not resume
- Context: the user authorized a fresh 18,000-signal live execution using `gpt-5.6-sol`, medium
  reasoning and a hard 2,500-call cap. The first seven completed ten-signal batches used 14 recorded
  successful calls. Every initial response required the one bounded semantic repair for unresolved
  `Its/It`; the repairs admitted 53 Object-State effects from 69 routine signals and one duplicate,
  with zero Propositions, Investigations or Searches.
- Decision: stop at saved cursor 71 instead of spending the remaining authorization on a noisy
  operational mirror. Treat the result as a semantic-selectivity and evaluator-boundary failure,
  not a provider transport failure. Close the authorization after the stop and do not resume the
  replayable in-flight batch or manually reconcile its rows.
- Root cause: prompt v22 already says to omit routine/no-change events and keep generated language
  free of unresolved references. The model violated both instructions. Admission repaired the
  references but had no authority to reject semantically allowed current-State updates merely for
  being too routine. The canary quality evaluator then missed the copy regime because
  `routine_evidence_with_basis_count` counts only routine Evidence linked as Proposition basis and
  `action_count` counts only Memory actions; neither includes Object-State effects.
- Evidence: state cursor 71, 70 fully completed signals, 80 database append receipts including the
  in-flight batch, 79 Evidence items, 53 State effects, 14/14 recorded successful physical calls,
  seven initial and seven repair attempts, 79,728 recorded input tokens and 3,654 output tokens.
  The compact stop receipt SHA-256 is
  `feda9c321cbee15a3d2e899027661881532eae551f581e8deeef22c9e0069eed`.
- Lifecycle: add/preserve the stopped run, call/event journals, failed mutable manifest, portable
  export, database dump and compact stop receipt; update plan/runbook/learning records. Preserve the
  retained database `fyralis_companyyear_1e5aae9a8615` and its in-flight replay state. Modify no
  source, tests, prompt, schema, migration, configuration or provider protocol in this closeout.
  Defer the smallest provider-free State-selectivity/evaluator repair under TODO-20260821-041.

Correction (2026-08-21): v22's explicit pronoun prohibition was scoped to Investigations, not
Object-State summaries. The routine/no-change prohibition was explicit, but the State pronoun
contract was hidden in Trusted Admission. DEC-20260821-133 supersedes only that pronoun attribution;
the stop, State-selectivity finding, preserved evidence and authorization closure remain unchanged.

## DEC-20260821-133 — Align standalone State language and stop consecutive repaired batches

- Status: accepted and implemented provider-free; live quality remains unqualified
- Context: all seven completed batches in `open-demo-live-18k-v1` required local repair. Twenty of
  53 initial State calls used the human-clear form `Project X ... . Its ...`. Grounding tolerates a
  pronoun only after an exact Object name in the same sentence, while the State prompt and provider
  schema did not expose that boundary and the typed `object` field made target-relative prose look
  natural. Each stateless batch therefore repeated the same mismatch. Repair preserved topology,
  so the existing drift gate remained silent.
- Decision: keep conservative grounding and admission unchanged. Require standalone State text in
  prompt v23 and protocol v8, describe the same rule on the internal and exact provider `summary`
  schemas, and state that the typed target does not resolve prose references. Add
  `semantic_repair_count` to durable CompanyYear batch/window observations and make configuration
  v6 stop after two consecutive repaired batches; one isolated repaired batch resets after a clean
  batch. Do not treat this as the still-missing routine-to-State selectivity gate.
- Lifecycle: modify prompt/protocol/configuration versions, the State tool/provider schemas,
  CompanyYear quality contracts/reconstruction, the public snapshot, focused tests and current
  records. Preserve all databases, migrations, historical receipts, failed bundles, grounding,
  Person authority, local repair and topology-drift behavior. Add no persistence schema, feature
  flag, compatibility path or provider call; retire/delete nothing. Old executions remain bound to
  v22/v7/configuration v5 and cannot resume on these bytes.
- Proof: the exact cross-sentence boundary, prompt text, both schemas, isolated/consecutive repair
  policy and durable journal reconstruction pass focused tests. The preserved seven-batch failure
  reconstructs `(1,1,1,1,1,1,1)` repairs and would stop after batch two. Full Ruff lint, mypy over
  113 source files, architecture, public contracts, I0-I10 and all 746 tests pass with zero provider
  calls. Repository-wide Ruff formatting still reports ten unrelated committed files plus the
  pre-existing formatting of one test touched only for its version assertion; those baseline bytes
  were preserved rather than swept into this change. Routine-to-State selectivity remains deferred
  under TODO-20260821-041.

## DEC-20260821-134 — Judge State by semantic and epistemic quality, not corpus role

- Status: accepted provider-free adjudication; no runtime activation or live requalification
- Context: DEC-20260821-132 treated 53 State effects from 69 routine plus one duplicate signal as
  evidence of operational copying. The user correctly challenged that interpretation because
  queued work, review, blockers, ownership and follow-up can belong in Object State even when the
  containing source record is operationally routine. The corpus role was designed for a different
  evaluation boundary and cannot decide State-worthiness by itself.
- Decision: preserve all raw run facts and the stop, but supersede the blanket copy/selectivity
  diagnosis. Adjudicate the actual text against Evidence, source authority, prior State and
  formation lineage. A routine-role signal may produce State when its meaning changes current
  orientation. The next quality gate must measure noise copying, redundant churn, attribution,
  disagreement preservation and active-dimension carry-forward rather than hard-failing any
  routine-to-State mapping.
- Evidence: all 53 effects contain a potentially useful current condition; zero repeat the
  synthetic `Operational metric` or incidental Customer/Vendor identifiers; zero are pure
  duplicate/no-change writes. Only five explicitly qualify the status by source. Forty-eight
  promote source-authored perspectives into unqualified truth, 25 change a differing prior
  headline status without explicit resolution, four reduce differing same-batch statuses to one,
  and the union is 27 effects with unresolved multi-status context. Three also drop an active
  nonstatus dimension without resolving Evidence. Strictly, only four effects are safe as written
  because the fifth qualified effect still leaves a prior perspective unresolved.
- Lifecycle: add the versioned provider-free adjudication and update plan/current records. Preserve
  the failed database, journals, dump, stop receipt, DEC-20260821-132, prompt v23/protocol v8,
  configuration v6, admission, schemas and migrations. Modify no runtime source or tests; make no
  provider call or database write; retire/delete nothing. TODO-20260821-041 owns the corrected
  provider-free gate before any newly authorized live canary.

## DEC-20260821-135 — Make State epistemic quality an immediate CompanyYear stop

- Status: accepted and implemented provider-free; live quality remains unqualified
- Context: the exact 53-effect adjudication established a measurable boundary that corpus role and
  aggregate State count cannot express. Useful routine-role State must pass, while source
  perspectives asserted as truth, unresolved differing statuses, copied noise, redundant writes
  and unexplained loss of active dimensions must stop before an expensive scale run continues.
- Decision: prompt v24 requires explicit source attribution when descriptors limit commentary to a
  perspective and requires unresolved independent views to coexist unless revision lineage,
  authority or explicit resolution settles them. Add a compact evaluation-only quality projection
  from existing persisted effect, Evidence, descriptor and prior-State lineage. Configuration v7
  immediately stops a completed batch when any of five explicit State violation counters exceeds
  zero. State effect count and routine role remain observations, not failure conditions.
- Evidence: positive tests accept useful attributed routine State and resolved dimension removal;
  negative tests cover each violation class, durable journal reconstruction and immediate stop.
  The retained live database independently reproduces 53 effects, 48 unqualified perspectives, 27
  unresolved multi-status contexts, three active-dimension losses, zero noise copies and zero
  redundant writes. The counterfactual stop is batch 1, ordinals 1-10, `next_ordinal=11`. Full
  pytest, Ruff, mypy over 113 source files, architecture and public contracts pass with zero model
  calls.
- Lifecycle: modify prompt/default version, CompanyYear evaluation trace, quality contracts,
  public snapshot and focused tests. Add one versioned provider-free receipt. Preserve protocol v8,
  admission, canonical State storage, schemas, migrations, Retrieval, all historical runs and
  receipts. Old journals without the projection decode zero for compatibility but receive no new
  quality claim and cannot resume on changed bytes. Retire/delete nothing. A fresh capped
  20-signal live canary remains under TODO-20260821-041.

## DEC-20260821-136 — Preserve the raw canary stop and repair bounded evaluator equivalence

- Status: accepted and implemented provider-free; post-repair live quality remains unqualified
- Context: the fresh v24 canary produced 16 State effects in two clean calls. The raw gate stopped
  after batch 2 with four unqualified-perspective flags and one unresolved-status flag. Exact effect,
  Evidence, descriptor and prior-State inspection shows every effect was attributed and both
  differing-status contexts were preserved. The matcher rejected harmless source-name
  shortening/pluralization, active-voice `describes` and `needing follow-up`. The run manifest also
  exposed that DEC-20260821-135's intended configuration v7 label remained 6 in executable code.
- Decision: keep the immutable raw stop and issue a separate provider-free adjudication. Retain the
  hard requirement for both a named source and attribution language, but compare multi-token source
  names by bounded normalized token overlap and recognize ordinary attribution/status inflections.
  Advance `CorpusExecutionConfig.version` to 7. Do not broaden canonical State admission or use a
  model to grade the model.
- Evidence: re-scoring all 16 persisted effects yields 16 perspective-required, zero unqualified,
  two multi-status contexts, zero unresolved, zero noise copies, zero redundant writes and zero
  active-dimension losses. The 32 focused tests, Ruff and mypy pass with zero post-repair provider
  calls. Receipt:
  `open-demo-live-state-canary-v24-v1/provider-free-state-quality-adjudication-v1.json`.
- Lifecycle: add the immutable live bundle and versioned adjudication; modify only the evaluation
  matcher, configuration label, focused tests, plan/runbook/current records. Supersede only the
  literal v1 interpretation of this canary. Preserve prompt v24, protocol v8, State/Evidence
  authority, schemas, migrations, database, raw stop and call journal. Retire/delete nothing. A new
  post-repair capped canary under TODO-20260821-041 is required before any live scale run.

## DEC-20260821-137 — Align State attribution evaluation with prompt v24's source-or-actor rule

- Status: accepted and implemented provider-free; no live scale authorization
- Context: canary v2 persisted configuration v7 and produced nine State effects in one clean call.
  Every summary explicitly named every supporting actor, but the raw evaluator flagged all nine
  because it required source-system names. Prompt v24 says a perspective may be attributed to the
  named source or actor, so the evaluator implemented only half of its governing contract.
- Decision: project canonical person names from the existing active Object bindings of each
  effect's supporting Evidence. Require attribution language plus either every distinct source type
  or every distinct supporting actor. Preserve source attribution as a valid alternative and reject
  partial actor attribution when multiple actors support an effect. Add ordinary plural-subject
  `report`/`record` grammar. Do not change State storage, admission, prompt or protocol.
- Evidence: the exact retained v2 database re-scores from nine unqualified effects to zero; the
  two-actor Datadog effect passes only when both canonical actors are present. The 33 focused tests,
  Ruff and mypy pass. Receipt:
  `open-demo-live-state-canary-v24-v2/provider-free-state-quality-adjudication-v2.json`.
- Lifecycle: add the immutable v2 run and adjudication; modify the evaluation projection/grammar,
  focused tests and operational records. Supersede the source-system-only evaluator branch, not the
  raw stop. Preserve both canaries, prompt v24, protocol v8, State/Evidence authority, schemas and
  migrations. Retire/delete nothing; use zero provider calls after the repair.

## DEC-20260821-138 — Make State epistemic evaluation advisory by default

- Status: accepted and implemented provider-free by explicit user direction
- Context: two fresh canaries produced semantically safe State but were stopped by deterministic
  evaluator false positives. Although each mismatch could be repaired, the evaluator was consuming
  live qualification cycles and preventing useful progress.
- Decision: configuration v8 defaults `state_epistemic_violations_hard` to disabled. Continue
  deriving and persisting State effect, attribution, disagreement, noise, redundancy and dimension
  observations, but do not use them to stop a default CompanyYear execution. Preserve repair,
  topology, prompt-size and aggregate quality stops. An explicitly stored historical numeric
  threshold retains its old meaning so immutable receipts remain replayable.
- Evidence: replaying canary v2's frozen batch retains nine historical raw attribution flags but
  returns `stop=null` under the v8 default. An explicit zero threshold still reproduces the old
  `state_epistemic_quality` stop. The 34 focused tests, Ruff, mypy, architecture and public contracts
  pass with zero provider calls. Receipt:
  `artifacts/evaluation/companyyear-state-epistemic-advisory-v1/provider-free-receipt.json`.
- Lifecycle: modify quality-policy default, configuration version, focused tests, public contract
  snapshot and operational records. Supersede the active State semantic hard stop while preserving
  its observations and historical explicit-threshold compatibility. Preserve prompt v24, protocol
  v8, State/Evidence authority, schemas, migrations and all artifacts. Retire/delete nothing.
  TODO-20260821-041 owns any explicitly authorized reactivation after stable evaluator proof.

## DEC-20260821-139 — Preserve the 18k-v2 repair stop and do not weaken Person authority

- Status: accepted stop; runtime repair deferred pending separate authorization
- Context: the fresh live 18k-v2 execution reached 100 signals with the State semantic evaluator
  disabled, then stopped after two consecutive batches required `person_identity_not_authorized`
  repair. Prompt v24 correctly asks current State to retain unresolved attributed perspectives, but
  State admission authorizes a canonical Person only from formation Evidence in the current turn.
  Prior State text exposed earlier people without bringing their older formation authority forward.
- Decision: preserve the stop and never resume the database. Do not disable the recurring-repair
  gate or weaken Person admission merely to reach 18,000. Treat prior-State attribution and new
  effect formation authority as one architectural boundary that must be repaired provider-free
  before another live scale attempt.
- Evidence: three of ten batches required repair; the repaired calls completed with zero topology
  drift, but batches 81-90 and 91-100 were consecutive. All 14 provider calls succeeded. The
  database holds 100 append receipts, 99 Evidence rows, one duplicate and 81 State effects with
  zero Propositions, Investigations, Searches or workflow failures. Receipt:
  `open-demo-live-18k-v2/operator-quality-stop.json`.
- Lifecycle: add/preserve the partial run, dump, export, journals and closeout; update operational
  records. Modify no executable bytes and retire/delete nothing. TODO-20260821-042 owns the deferred
  formation-authority repair; the remaining call allowance is closed.

## DEC-20260822-140 — Align Object-State meaning, authority and lifecycle at entry granularity

- Status: accepted and implemented provider-free; live qualification remains separate
- Context: the v2 live attempt exposed an unavoidable conflict in summary replacement. The model
  had to repeat unresolved attributed perspectives from prior State, while trusted admission could
  authorize people only from the new summary's current formation Evidence. A paragraph-level
  Evidence set could not distinguish unchanged old meaning from newly asserted meaning.
- Decision: keep the existing Object-level atomic effect journal and `update_object_state` tool, but
  replace writable summaries with an access-filtered active set of immutable natural-language entry
  versions. The model emits bounded `add`, `revise` and `close` deltas. Each operation has current
  Evidence and grounded identities; revision/closure names one stable entry lineage; unchanged
  entries are a no-op; revision mechanically supersedes its predecessor. Do not add an aspect,
  perspective, predicate, confidence or value ontology. Derive readable State from active entries,
  and retain Evidence—not State—as answer and identity authority.
- Evidence: migration 009 stores entry versions append-only and extends existing effect rows with
  v2 contract/membership fields. Trusted admission and transactional persistence recheck operation-
  local Evidence, Object/Person authority, predecessor lineage, active membership, access and replay.
  Focused gates and the complete 763-test suite pass. The correction regression proves `add` then
  `revise` database lineage and current-Evidence basis. A fresh clean-commit 200-signal rehearsal
  passes restart/control parity, integrated fault recovery, lifecycle/history, access and read-only
  questions with zero provider calls. Receipt SHA-256:
  `a1275c65622fe6753a53a07629e4507fba641f0d702b6d8c1e67b6eca0c69f57`.
- Lifecycle: add migration 009 and entry contracts; modify admission, persistence, runtime, prompt,
  provider schema, CompanyYear export/demo producers and focused tests. Supersede and remove every
  active summary writer and prompt v24/protocol v8 write contract. Preserve all historical
  migrations, v1 rows, failed live databases, receipts and artifact digests through read-only
  compatibility. The public contract snapshot and a versioned provider-free run bundle advance with
  the active contract. No dual-write or feature flag exists. TODO-20260822-043 owns eventual removal
  of active legacy decoding; no live or 18,000-signal run is authorized.

## DEC-20260823-141 — Evaluate live State through the active entry set

- Status: accepted and implemented; bounded live result adjudicated provider-free
- Context: the first prompt-v25 live canary persisted correct State contract v2 entry lineages, but
  its timeline reader still consumed the nullable v1 `summary` column. It therefore evaluated four
  real target State versions as `None`. Once the entries were projected, two remaining checks were
  narrower than the frozen contract: closure rejected `no availability-incident remediation
  pending`, and correction was rejected unless old historical-formation metadata was also present.
- Decision: reuse the existing rehearsal projection: read a legacy summary for State contract v1
  and join the active entry statements for v2. Keep the existing semantic-stage evaluator, but
  accept bounded qualifiers inside explicit no-remediation wording. Treat stable entry revision as
  correction; report historical reactivation diagnostically instead of requiring it in addition,
  because the live plan requires correction or historical reactivation. Add no ontology, model
  judge, schema, migration, configuration or new runtime abstraction.
- Evidence: the retained target has four versions and 15 grounded operations. Evaluator v3 scores
  suspected, unknown, corrected and closed at indexes 0-3, finds no stale episode Proposition and
  passes both cited read-only questions. Ten focused tests, Ruff and database replay pass with zero
  additional provider calls. Immutable adjudication receipt digest:
  `c515dd3e2d44f0f9353025255272164eff678b74099cf650ffe8c858a99c5502`.
- Lifecycle: add the immutable live/adjudication bundles; modify the live projection, evaluator,
  focused test and operational records. Supersede evaluator v2 and summary-only live reading.
  Preserve the raw failed receipt, database/dump/export/journals, legacy summary rows and migrations.
  Retire/delete nothing. Changed bytes require fresh preflight and authorization before another
  live run; the two unused canary calls are closed.

## DEC-20260823-142 — Preserve the 18k-v3 Memory-selectivity stop

- Status: accepted stop; no resume or live-scale qualification
- Context: entry-level State eliminated the prior recurring Person-authority repairs. The fresh
  live-scale run completed 65 batches with zero repair and healthy persistence, but two consecutive
  windows promoted 46.8% and 60.4% of routine Evidence into canonical Proposition basis. Every
  resulting Proposition had one basis Evidence. All three questions were grounded while canonical
  checkpoint fact capture remained 0/3.
- Decision: classify the stop as canonical-Memory selectivity failure. Do not weaken the existing
  routine-retention or single-basis quality gate, do not reinterpret cited answers as correct
  learning, and do not resume the database. Keep Object State and canonical Memory as separate
  claims: the State authority repair passed its observed boundary, but it does not qualify Memory
  selection. Authorize no prompt, admission, schema or retrieval change in this closeout.
- Evidence: 650 append receipts, 641 Evidence rows, 65 batches, 504 State effects, 715 entry
  versions, 34 current Propositions, zero Investigations, 77/77 successful calls and zero repairs.
  Thirty Propositions restate generic single-record source templates; four came from the long
  document. Immutable closeout receipt digest:
  `bae8992e0b04566a8085a2c56f51ae9a448d594470b5725d70facd8b5a91d70f`.
- Lifecycle: add and preserve the current-byte rehearsal, exact preflight, raw live bundle and
  operator closeout; modify plan/runbook/current learning records only. Supersede no runtime
  contract and delete nothing. Close 2,423 unused calls. Any new live attempt requires a separate
  measured repair, provider-free proof, fresh capped canary and explicit authorization.

## DEC-20260823-143 — Bound Object State as scarce orientation

- Status: accepted and implemented provider-free; live semantic quality remains unqualified
- Context: entry-level lineage repaired formation authority, but it did not decide whether a report
  deserved State. In the retained v3 run, 641 unique Evidence rows yielded 704 active entries. Of
  537 project-status entries, only 176 Object/status pairs were distinct, while 525 distinct
  actor/Object pairs made nearly every report a new active perspective. Objects simultaneously held
  five or six headline statuses. This was provenance-preserving accumulation, not useful semantic
  compression: report arrival had been treated as Object-world change.
- Decision: State is scarce, lossy orientation; Evidence keeps the detail. Prompt v26 defaults to no
  State update and requires a concrete present consequence for decision, action, obligation,
  exposure or material risk. Ordinary operational observations normally remain Evidence. A
  materially consequential disagreement becomes one compact attributed entry rather than one entry
  per source. Protocol v10 permits at most one add per Object per batch. Trusted admission and the
  transactional store reject an add that would leave more than six active entries on one Object.
  Do not add a corpus-role filter, aspect/perspective ontology, configurable limit, evaluator,
  schema or migration.
- Compatibility: a historical head already above six remains readable and may be revised or closed;
  an add is allowed only if the same effect leaves six or fewer active entries. This lets saved
  State converge without backfill or rewriting immutable history. Revision and closure keep the
  existing operation budget, and Evidence remains answer and identity authority.
- Evidence: focused regressions prove the one-add schema, scarce/material prompt, admission ceiling,
  atomic close-plus-add at the ceiling and PostgreSQL rejection above it. All 169 affected prompt,
  contract, admission, State-store, runtime, provider and evaluation tests pass. Ruff, focused mypy,
  architecture and the regenerated public contract snapshot pass with zero provider calls. A fresh
  200-signal rehearsal on commit `f9466bd` also passes 20 exact batches, three-invocation resume,
  uninterrupted-control parity, integrated fault recovery, lifecycle/history and read-only
  questions with zero external calls. Its six State effects comprise one add and five revisions and
  leave one active entry; no effect exceeds one add and no Object head exceeds six. Receipt digest:
  `08b70ee2b6490806e623a39b3e731371f3c84c54700a145f5ad701625b49188f`; cardinality adjudication
  SHA-256: `f57033a47eda3c5f82b8ee8a239cf59098d3f29f4e942d4b3668b38c67c38fa0`.
- Lifecycle: add one shared active-entry invariant and focused regressions; modify prompt, tool
  schema, admission, transactional validation, version defaults, public snapshot and operational
  records. Supersede prompt v25's instruction to retain every unresolved independent perspective,
  but preserve entry lineage, add/revise/close semantics, v1 readers, migrations, receipts, retained
  databases and old version identifiers in historical artifacts. Retire/delete nothing; no
  compatibility flag or later cleanup is introduced. Preserve the versioned rehearsal and
  cardinality-adjudication bundle plus retained disposable proof database
  `fyralis_demo_7ef17a79ea6b`. This does not repair the separate canonical-Memory selectivity stop or
  authorize a live run.

## DEC-20260823-144 — Treat an evidence-backed empty active State set as explicit closure

- Status: accepted and live-qualified on the frozen 40-signal canary
- Context: prompt v26's live model created one incident entry, revised it twice as the cause changed
  and then closed it when the Product became operational. The persisted v2 State head was correctly
  empty. The v3 proof consumer instead required closure prose to remain active and did not recognize
  the valid phrase `no confirmed cause`, so its immutable raw receipt failed two invariants despite
  correct model actions, database lineage and grounded answers.
- Decision: keep closure as an entry operation whose correct current result may be an empty active
  set. Evaluator v4 recognizes an evidence-backed later empty set after the corrected stage and adds
  only the observed bounded synonym `no confirmed cause`. The live timeline projection exposes
  `active_entry_version_ids` and emits JSON null for an absent derived summary. Preserve the old
  string-`None` fallback only for adjudicating already-frozen receipts. Do not add a tombstone entry,
  synthetic operational State, ontology, schema or runtime semantic change merely to satisfy the
  proof consumer.
- Evidence: all six physical calls succeeded with zero repair or Search. The retained PostgreSQL
  database has four effects and four entry versions—one add, two revisions and one close—on one
  Object, maximum active cardinality one, final active cardinality zero and zero non-target effects.
  Both questions are grounded/read-only, and the incident produced zero current Propositions.
  Thirteen focused tests, Ruff, mypy and zero-call adjudication pass while raw receipt SHA-256
  `a835e070500307034e6de4948b6be42087a7af3c1b4d143d31b071cf1f7eea17` remains unchanged. The
  separate adjudication SHA-256 is
  `6a59492559636934162407acb713d611341c86b52d5803bc8ab2cca25b222692`.
- Lifecycle: add and preserve the live bundle plus separate adjudication; modify the proof reader,
  evaluator, focused tests and records; supersede evaluator v3 only for new adjudication. Preserve
  prompt v26/protocol v10, runtime State semantics, database, migrations, historical receipts and
  all call accounting. Retire/delete nothing. The two unused authorized calls are closed. This
  decision does not repair canonical-Memory selectivity or authorize an 18,000-signal live run.

## DEC-20260823-145 — Prove State-only assimilation before any Proposition cutover

- Status: architecture accepted; provider-free 650-signal qualification and five-case live canary
  passed, production cutover pending
- Context: the retained 650-signal run showed that answering, Object State and canonical learning
  are different jobs. The model answered from Evidence and maintained State lineage, yet ordinary
  source templates became single-basis Propositions while expected durable facts remained absent.
  Source-system explanations were also repeated inside routine Evidence, so connector semantics
  looked like company knowledge. The proposed target has one persistent semantic primitive—versioned
  Object State entries—and separates online world maintenance from periodic cross-history learning.
- Decision: accept that target as a staged replacement, beginning with the smallest executable
  boundary. Add one `object_state` normal composition that exposes only State-entry deltas, removes
  Proposition and Investigation paths from that call, and can run without a Memory writer. Use a
  concise State-only prompt and keep source-system interpretation in Source Descriptors rather than
  Evidence observations. Reuse existing entry lifecycle, admission, access, identity and PostgreSQL
  components. Do not delete or disable production Proposition paths, build the Learning Loop, add a
  schema/migration/feature flag or promote the composition until the separate gates pass.
- Evidence: the initial provider-free PostgreSQL contrastive proof passes current Project status,
  explicit Requirement State, dormant Project exclusion, attributed disagreement, exact closure
  and source-boilerplate no-change. It persists three adds and one close on two intended Objects,
  with zero Propositions, zero Memory commits and no Memory writer. The subsequent clean-commit
  qualification processes the exact prior 650-signal open trajectory through three resumable
  invocations, 65 bounded Assimilation batches and four Reconciliation runs. PostgreSQL retains 641
  unique Evidence rows after nine duplicates, 469 immutable State-entry versions across 32 Project
  Objects and only 25 final active entries, with one active entry per scope, no identical revision,
  no non-Project entry and zero Proposition, Memory-commit or Investigation rows. All 48 Source
  Descriptors contain their category explanation while zero Evidence or State row does. The saved
  question cites its exact State-basis Evidence without canonical writes, and completed replay
  matches before/after digests. The first attempt is preserved: its State outcome is identical, but
  the runner incorrectly required ten semantic members despite duplicate suppression and asked an
  under-specified question. The corrected receipt payload digest is
  `bef1a493128bf010802493e18edfa742fc8d0a411d071c7a4f7a522d9ad7085c`; its immutable file SHA-256
  is `bfe409808161a3a57594108a4bd8c1e57a837a3163e88b9f8c2d68d001556ccf`.
  A fresh matching provider-free preflight then freezes five contrastive cases and a strict
  five-call live cap with zero repair allowance. On clean commit `66d7f71`, `gpt-5.6-sol`/medium
  completes all five calls successfully with no repair or Search. It adds current Project review,
  writes CP-9 only on the Requirement while leaving dormant Orion untouched, represents the
  Sales/Support disagreement as one two-Evidence Project entry, closes only the review lineage and
  takes no action on unchanged Evidence despite the separate Ledger Source description. Trusted
  PostgreSQL contains three adds and one close, two final active entries at maximum one per scope,
  and zero Proposition, Memory-commit or Investigation rows; exact replay changes nothing. Live
  receipt payload digest:
  `2cde3479f3d7c8533d15fc5ceabfac11b952750c4ca12813226606ac5bf4edc9`; immutable file SHA-256:
  `c74f94b49d08206d44020eef02280fc8e20fa25e54ec663c39da2219072c9b2b`.
- Lifecycle: add the reduced v6 manifest/corpus, provider-free runner and retained failed and
  passing bundles; modify the existing Assimilation and Reconciliation composition seams, the
  deterministic proof model, reduced-corpus count contracts and public snapshot. Supersede the
  unqualified 650-signal status only. Retire and delete nothing. Preserve the active `memory_edit`
  production composition, prompt v26/protocol v10, all v5 corpus bytes, Proposition tables,
  readers, writers, migrations, databases and receipts. No schema, migration, feature flag or
  provider call was added to production. The live qualification adds only its capped evaluation
  runner, provider-free preflight and immutable call/response/database bundles; it modifies no
  semantic source, prompt, schema, migration, selector or production wiring. TODO-20260823-044 now
  owns the still-postponed Learning Loop, production cutover and legacy migration gates.

## DEC-20260823-146 — Separate Learning proposal quality from trusted shadow admission

- Status: accepted; structural and first live semantic shadow gates passed
- Context: periodic learning must compare State histories without allowing one model assertion to
  invent its own independence, provenance, counterexample search or owner. Building the scheduler,
  synthesized schema and writer before those conditions were executable would mix semantic quality
  with persistence risk and create another architecture before the smallest core was proven.
- Decision: make the first Learning Loop slice a pure non-writing admission function. Trusted input
  freezes bounded State-entry trajectories, episode identity, access scope, nearest-first eligible
  existing owners, counterexample review and active synthesized entries. A proposal may supply only
  its meaning and references into that frozen input. Admission rejects unknown or incomplete basis,
  overlapping entry support, fewer than two independent episodes, a changed or non-independent
  counterexample review, ignored counterexamples, an over-broad owner and an exact active duplicate.
  It emits a digest-bound shadow receipt and can never write State. Do not add a prompt/model,
  checkpoint store, scheduler, schema, migration or compatibility path until this boundary passes.
- Evidence: `shadow-learning-loop-v1` passes all eight reviewed structural cases with two expected
  candidates, six expected rejections, zero false positives/negatives, exact replay, zero provider
  calls and zero State writes. Its immutable receipt SHA-256 is
  `5b417d02a6fbdb90f77533aa0b7b94d5b1264d13dabe37917f5c14f9571a920d`.
  `shadow-learning-live-v1` then passes five reviewed live calls over exact PostgreSQL H2 history:
  two qualified proposals on the nearest workflow owner and three correct abstentions for semantic
  near-duplication, repeated support from one episode and insufficient support. Every resulting
  admission receipt remains non-writing.
- Boundary: this proves the first reviewed H2 semantic shadow cases and the later five-case H3
  directly connected-Object gate, including model recognition of semantic near-duplicates. It does
  not prove automatic trigger/window discovery, H4 analogous-history selection, broad precision,
  synthesized persistence, production activation, Proposition retirement or migration.
- Lifecycle: add the shadow module, runner, focused tests and immutable receipt; modify learning
  records. Supersede only the lack of an executable admission boundary. Retire/delete nothing and
  preserve every runtime composition, database schema, migration, store, historical receipt and
  legacy Proposition path unchanged.

## DEC-20260823-147 — Pin live shadow Learning to the exact retained preflight snapshot

- Status: accepted and exercised
- Context: the first live attempt made zero provider calls but failed its input-digest guard after
  rebuilding a logically equivalent fixture database. Retrieval freezes PostgreSQL's transaction
  timestamp into formation lineage, so the rebuilt State effects correctly had different digests.
  Stripping those digests or weakening the guard would hide a real snapshot-identity change.
- Decision: the provider-free preflight retains its PostgreSQL database, records its exact database
  name and freezes the full model-input digest. The live gate reopens that same database through the
  normal `PostgresObjectLocalStateStore.load_history` reader. It must not recreate, normalize or
  partially compare State history. The clean-byte, expectations and input-digest guards remain
  fail-closed.
- Evidence: preserve the zero-call failure at
  `artifacts/evaluation/shadow-learning-live-v1/runs/live-20260823T205243Z/failed-receipt.json`.
  Versioned preflight v2 and the passing five-call receipt have the same case-input digest
  `59bc6eb17b0a96e406e26fc2da5311ba65b077ad3f372bceea23a02992f16525`; the live run loads current
  State version 6 and historical versions 1, 3 and 5 from retained database
  `fyralis_shadow_learning_e07a1d0dba48`.
- Boundary: exact snapshot reuse is an evaluation reproducibility rule. It does not make database
  names a production contract, add persistence, or permit a live run to mutate preflight State.

## DEC-20260823-148 — Keep supporting basis disjoint from trusted counterexample review

- Status: accepted; corrected provider-free and live confirmation passed
- Context: the first H3 live case excluded the trusted counterexample from supporting basis, while
  the second semantically similar response included it as a contrast arm. The meaning and owner were
  sound, but this consumed the only independently reviewed test inside the candidate's own proof.
- Decision: preserve the existing trusted admission rule. A trajectory classified by trusted input
  as a counterexample may appear only in `addressed_counterexample_trajectory_ids`, never in
  `basis_trajectory_ids` or `basis_entry_version_ids`. State this structural role explicitly in the
  model prompt rather than relying on an implied definition. A future stable-contrast candidate
  needs a separately frozen topology whose contrast arms are basis and whose counterexample search
  remains outside them; do not reinterpret one receipt after the fact.
- Evidence: the immutable two-call failure stops with
  `missing_independent_counterexample_search`; prompt v2 and its five-case zero-call preflight pass
  without changing admission or canonical State. The separately authorized five-call run then
  passes both proposal cases with Comet excluded from basis and included in addressed review.
- Boundary: this resolves and qualifies the protocol role on five reviewed H3 cases only. It does
  not prove H4 analogous retrieval, synthesized writes, scheduling or production activation.

## DEC-20260823-149 — Seed first H3 Learning neighborhoods from exact State-entry Objects

- Status: accepted and qualified in shadow
- Context: each useful H3 episode splits meaning across two current semantic surfaces: Security
  Review Process State names review mode, while the connected Project State names wait outcome.
  Same-Object history alone cannot express the relationship. Building a relationship graph, adding
  new schema or inferring connections from prose would add unproved authority and machinery.
- Decision: for the first H3 shadow slice, admit exactly two Object histories only when an immutable
  persisted State-entry version's existing `grounded_object_ids` contains both Objects. Rehydrate
  the exact State versions through the existing State store and reject an ungrounded pair. Do not
  add transitive traversal, relation inference, an index, schema, migration or production wiring.
- Evidence: provider-free selection returns three exact process/Project pairs, rejects the real
  process/Requirement negative control and passes the shared-basis overlap guard. The live model
  then uses the paired complementary State correctly in five of five reviewed cases with zero
  writes.
- Boundary: exact pair grounding proves one direct-neighborhood seed, not completeness of all
  company relationships, H4 analogy, scale, scheduling or production activation.

## DEC-20260823-150 — Admit H4 analogy only from reviewed same-kind one-Object trajectories

- Status: accepted and qualified in shadow
- Context: H3's exact grounded pairs cannot represent a useful comparison between unrelated
  Objects. Treating prose similarity as a connection would fabricate topology, while adding a graph,
  embedding index or automatic analogical search before precision is measured would introduce a
  larger unproved subsystem.
- Decision: for the first H4 shadow slice, trusted evaluation input supplies a bounded reviewed
  cohort of unrelated same-kind Projects. Each trajectory must contain exactly one Object, cohort
  Objects must be distinct, supporting episodes must be independent and every positive must retain
  an out-of-basis counterexample or explicit mechanism check. Similarity grants no relationship or
  causal authority. The model may select only issued trajectories and existing owners; trusted
  admission remains non-writing.
- Evidence: provider-free v2 and the separately authorized five-call live gate pass the qualified
  pattern, owner-order reversal, semantic duplicate, mechanism-mismatch and insufficient-support
  cases. The first live attempt's raw failure remains preserved; its second response is separately
  adjudicated as an evaluator false negative because structured counterexample identity already
  made literal Object-name repetition redundant. Canonical counts remain unchanged.
- Boundary: this qualifies model behavior on one reviewed Project cohort. It does not implement or
  prove automatic analogous-Object discovery/ranking, broad precision, scheduling, checkpointing,
  synthesized lineage/writes or production activation.

## DEC-20260823-151 — Persist synthesized meaning in the existing State-entry lineage

- Status: accepted and implemented provider-free; production activation remains deferred
- Context: H2-H4 qualified shadow candidate quality, but `ObjectLocalStateEntryVersion` still
  represented only direct observed updates whose target had to be bound to every basis Evidence
  item. A Company-owned cross-Project pattern cannot honestly satisfy that rule. A second State
  table or generic belief store would duplicate lifecycle, active-set, access and replay machinery.
- Decision: reuse the existing append-only State-entry store. Persist `formation_mode=synthesized`,
  exact basis State-entry-version IDs and the exact admitted Learning receipt digest on every
  synthesized version. Synthesized formation claims no model-visible raw Evidence; trusted storage
  rehydrates the basis versions and derives/revalidates ultimate Evidence and grounded Objects.
  Keep observed and synthesized write authority separate, and prohibit either authority from
  taking over the other's lineage.
- Compatibility: migration 010 defaults all historical and ordinary rows to `observed`; synthesized
  lineage is empty there and existing observed mutation/formation digests omit the new default
  fields. No compatibility flag or dual store is introduced, so there is no temporary cleanup path.
- Evidence: add/revise/close/replay persist on one synthesized lineage; close leaves no active entry.
  Missing basis, rejected candidate, wrong owner and normal-authority takeover are rejected. The 23
  focused tests, full 784-test suite, strict mypy, architecture/contracts and I0-I10 pass.
- Boundary: this is storage and trusted-admission proof only. It does not add a Learning journal
  mode, scheduler/checkpoint, production composition, automatic analogous selection, live-model
  lifecycle qualification or Proposition retirement/migration.

## DEC-20260823-152 — Journal explicit Learning without adding a model run mode

- Status: accepted and implemented provider-free; automatic triggering remains deferred
- Context: synthesized storage was proven, but its tests created ordinary `assimilate` journal rows
  only to satisfy the State-effect foreign key. Adding `RunMode.LEARN` would incorrectly thread a
  provider-free trusted write through bootstrap, prompt, capability and workflow branches that do
  not own Learning. A second journal would duplicate replay and terminal acknowledgement.
- Decision: extend the existing `semantic_runs.runs.mode` constraint with the truthful SQL value
  `learning`, but keep it outside model-facing `RunMode`. Compose one explicit
  `PostgresLearningStateWriter` that accepts exactly one already-admitted transition, journals its
  complete digest, reuses synthesized State write authority and records a typed terminal outcome.
  Completed replay reads that outcome without touching State. An after-write/before-ack retry
  reuses the State store's existing run-ID idempotency and then completes the journal.
- Normal-loop boundary: ordinary admission may project and preserve synthesized entries in the
  active set, but rejects direct revise/close operations before persistence. It may add a separate
  observed entry to the same Object. Store authority remains the final defense.
- Compatibility: migration 011 changes one check constraint and no historical row. No second
  table, flag, dual write, scheduler, provider path or cleanup shim exists.
- Evidence: 45 focused tests pass, including migration replay, explicit composition, crash-window
  recovery, completed replay and normal coexistence. Strict mypy, architecture/contracts and
  I0-I10 pass. The complete suite's 782 unaffected tests passed; its three expected frozen-preflight
  digest failures pass against separately versioned zero-call v4 receipts.
- Boundary: this proves an explicit provider-free composition and recovery seam only. It does not
  discover candidates, schedule Learning, select analogies automatically, call a model, activate
  production Learning or retire/migrate Propositions.

## DEC-20260824-153 — Trigger connected Learning from ordered State-entry checkpoints

- Status: accepted, implemented and qualified by one bounded live call; production activation
  remains separate
- Context: the explicit writer proved synthesized lifecycle but had no safe way to decide what new
  State work belonged to one Learning attempt. Re-querying history after provider work could change
  membership, while adding a scheduler, graph, vector search or second State projection would
  duplicate unproved machinery.
- Decision: add one global identity sequence to the existing immutable State-entry-version table,
  one per-tenant/scope/access checkpoint and one exact batch journal. Claim the ordered observed
  versions and persist the complete bounded model request before the provider call. For the first
  active path, use the claimed rows only to identify relevant grounded organization/system/other
  connectors, then rehydrate a bounded visible observed history for those exact Objects. Require
  at least three local Objects whose own State and connector-owned State both ground the same exact
  Object pair; do not require the complementary observations to share one Evidence row and do not
  admit outcome-only cohorts. Make at most one provider attempt, reuse the existing shadow assessor
  and synthesized writer, and atomically advance the checkpoint only with a terminal no-candidate,
  rejection or write outcome. Persist the exact admitted State transition before writing so
  recovery never reconstructs it against a mutated head.
- Delivery: reuse ordinary trigger Object bindings. When future Evidence is bound to both a local
  Object and its governing workflow/system, the existing target loader already supplies both
  current States. Mark synthesized entries read-only in provider context and record their exact
  entry-version IDs in any downstream observed formation receipt. Add no cross-object retriever or
  second projection.
- Compatibility and lifecycle: migration 012 is additive; every historical entry receives a
  sequence, and no row or artifact is rewritten. Runtime composition creates the loop only when a
  caller explicitly supplies a Learning model. Preserve the legacy Proposition path, all H2-H4
  artifacts and prior migrations. No timer, worker, feature flag, dual read/write or cleanup shim is
  introduced.
- Evidence: the PostgreSQL runtime proves connected write/replay, read-only downstream delivery,
  no-cohort and one-sided zero-call behavior, access partitioning, exact duplicate rejection,
  indeterminate-call checkpoint preservation and post-write crash recovery. The first live attempt
  preserved one invalid-response receipt, one call and zero State/checkpoint effects; its prompt
  exposed the current-only selector defect. A second clean call received the paired input and failed
  only because one set-like ID list was not lexically ordered. Model-output parsing now sorts those
  lists before validation, retains duplicate rejection and leaves issued-reference admission
  unchanged. The corrected provider-free runtime receipt is
  `artifacts/evaluation/learning-runtime-live-v1/provider-free-preflight-v3.json`; it clones the
  retained H3 database, reconstructs three paired mechanism/outcome trajectories from separately
  evidenced State, writes once and replays without another call. H2-H4 v9 preflights separately
  preserve their zero-call/no-write boundaries. Strict mypy passes 114 source files; architecture,
  public contracts, I0-I10 and all 799 repository tests pass on the final bytes. The final clean
  `gpt-5.6-sol`/medium canary made one call, admitted Atlas and Beacon as independent support, kept
  Comet as the counterexample, wrote exactly one synthesized workflow entry, advanced checkpoint 0
  to 12 and replayed without another call; immutable receipt digest is
  `eb8e6f1d530bbe156d613ac4973b02c2aab2947c5115ddf1969e28b33648628e`.
- Boundary: direct grounded connected cohorts are implemented. Automatic analogous discovery,
  background scheduling, broad semantic precision, large-corpus live quality, Proposition cutover,
  migration, deployment and production operation are not proved.

## DEC-20260824-154 — Preserve unset State-lineage fields in the Semantic journal

- Status: accepted and implemented provider-free; corrected compact live E2E remains separate
- Context: the first compact raw-input-to-downstream rehearsal successfully created observed State,
  learned one synthesized workflow entry and delivered it to a later ordinary turn. Completed replay
  then failed while reading the frozen journal snapshot. Synthesized formation intentionally omits
  `historical_state_inputs`, but recursive model serialization expanded that absent field to `[]`;
  digest validation correctly detected that the reloaded context no longer matched its immutable
  formation bytes.
- Decision: serialize `ObjectLocalStateSnapshot` with Pydantic `exclude_unset=True` when freezing it
  in the existing Semantic journal. This preserves the exact present/absent shape of nested lineage
  fields while the existing typed reader restores their runtime defaults. Do not collapse absent and
  explicit-empty historical lineage globally, change digest rules, add a compatibility adapter or
  rewrite prior journal rows.
- E2E gate: add one evaluation-only five-turn runner using the production composition root: three
  ordinary State turns create distinct mechanism/outcome Evidence and exact grounded Object pairs;
  one periodic Learning turn writes synthesized governing State; one later ordinary turn receives
  it read only and records its exact entry-version lineage. Reference execution must replay both the
  Learning and downstream runs without another model-shaped request or canonical write.
- Lifecycle: add only the runner, focused tests and versioned immutable evidence; modify only journal
  snapshot serialization. Supersede default-expanding snapshot persistence. Retire/delete nothing.
  Preserve all failed E2E attempts, earlier receipts, migrations, schemas, prompts, configuration,
  stores, Proposition paths and public contracts. No feature flag, dual read/write or temporary shim
  exists.
- Evidence: the first provider-free E2E receipt has digest
  `67e827c81180ea4d631ea089eaba0b707973d4d35e67ce11e23d266e7fa87268`.
  Seven raw observations produce six paired observed entries, one synthesized workflow entry and one
  downstream observed entry; Learning checkpoint/replay and downstream replay pass, exact governing
  lineage is present, and Propositions, Memory commits and Investigations remain zero. H2/H3/H4 v10
  and runtime v4 preflights pass separately with zero calls/writes. Strict mypy passes all 114 source
  files; architecture, public contracts, I0-I10 and all 801 repository tests pass.
- Live qualification: the first clean execution stopped safely at four calls because its Comet
  input described a completed negative outcome, which ordinary State correctly treated as
  no-change. Learning saw no three-Object cohort and made no call/write. Correct only that
  evaluation fixture to a positive current condition, and skip downstream model work whenever no
  synthesized entry exists. Provider-free preflight v2 passes with receipt digest
  `e503d02cf7c4861621b7820e4b0df5a21f075b75adf5928e715779f060fc18ae`.
- Boundary: this proves provider-free compact composition and replay. It does not yet prove live
  online State quality across the five turns, scheduling, automatic analogy, large-corpus quality,
  deployment, production operation or legacy migration.

## DEC-20260824-155 — Use the shared canonical JSON digest for E2E receipts

- Status: accepted and qualified through the final live artifact adjudication
- Context: the corrected compact live E2E passed all semantic and database invariants in exactly five
  calls, but its embedded receipt digest could not be recomputed from the byte-identical persisted
  receipts. The runner-local helper serialized datetimes with Python `str`; the shared atomic writer
  used ISO timestamps. The mismatch was evaluation artifact integrity, not a runtime semantic or
  persistence failure.
- Decision: reuse the existing `companyyear_bundle.json_digest` in the E2E runner so digesting and
  writing share datetime canonicalization. Add a direct datetime regression. Do not normalize the
  already-written receipt, rewrite its embedded digest or weaken the closeout audit.
- Lifecycle: modify only the evaluation runner/test and dated records; add provider-free v3 and a
  versioned final live target. Supersede and retire the runner-local helper. Delete nothing. Preserve
  the semantically passing prior live database, call log, dump and both receipt bytes unchanged.
- Evidence: v3 provider-free receipt digest
  `3e2b10886be69fa39339db2689f5e9b963f56b4927519ff5b410760ba2831858` recomputes exactly from both
  persisted copies. Fourteen focused E2E/runtime tests, formatting, Ruff, strict mypy and diff checks
  pass; production bytes are unchanged from the preceding 801-test gate.
- Boundary: this proves provider-free receipt integrity, not another live semantic result,
  deployment, scheduling or production operation.

## DEC-20260824-156 — Bound downstream State by affected Objects, not one exact write count

- Status: accepted, implemented and live-adjudicated
- Context: the final five-call compact E2E satisfied Learning, downstream lineage, replay, receipt
  integrity and zero-legacy-write checks. It failed only because Delta's one Evidence item produced
  two valid observed entries—one on Launch Delta and one on Security Review Process—while the gate
  required exactly one. Both effects carried the exact read-only synthesized entry ID.
- Decision: keep exactly six required observed versions before Learning. After Learning, allow one
  or two downstream observed versions because the frozen Evidence binds exactly two affected
  Objects and ordinary admission already permits at most one add per Object per batch. Require every
  downstream effect, not only the local Project effect, to carry the exact synthesized governing
  lineage. Do not force the model to omit valid workflow State merely to meet an exact count.
- Lifecycle: modify only evaluation expectation/metrics/tests and dated records; add versioned
  provider-free evidence and a separate adjudication. Supersede exact-seven final cardinality.
  Retire/delete nothing. Preserve the raw failed receipt and all source artifacts unchanged.
- Evidence: provider-free v5 receipt digest
  `311eabbce253ae899a2120a4fc0d6d2c01ddcd90392017fd3d05a2918766790e` passes the reference branch;
  a dual-write control passes the eight-observed branch and exact lineage on both effects. The
  preserved live run is separately adjudicated with zero-call receipt digest
  `3fbd66574f72bd81c438fd566b53842362e0506df63431b295c194fc0245057d`.
- Boundary: this completes the compact live E2E evaluation only. It does not loosen active-entry
  limits, change State semantics or prove scheduling, scale, deployment or production operation.

## DEC-20260824-157 — Compose the 18k gate from one exact corpus tenant and one companion probe

- Status: accepted and implemented; full provider-free qualification stopped and deferred
- Context: the accepted CompanyYear prefix supplies 18,000 open-company signals and exercises the
  real ingestion, State and Retrieval paths, but every persisted State entry is Project-owned and
  grounded only to itself. It therefore cannot honestly form the complementary local-Object plus
  workflow histories required by connected Learning. Injecting the compact Learning fixture into
  that tenant made terminal CompanyYear replay consume seven extra unledgered Evidence rows.
- Decision: keep the CompanyYear tenant exact and State-only. Run it through four resumable
  invocations, call explicit Learning after each boundary and require zero provider calls plus only
  `no_candidate`/`no_work` outcomes. In the same fresh database, run the unchanged compact Learning
  E2E in its own tenant to prove one synthesized write, downstream delivery and replay. Ask one saved
  CompanyYear question through the actual PostgreSQL Retrieval path, then require exact terminal
  corpus replay, export and database dump. This is one composite operational gate, not a claim that
  the large corpus itself induced synthesis or automatic analogy.
- Lifecycle: add one evaluation runner, focused invariant tests, one versioned 18k prefix corpus and
  later immutable run artifacts. Modify only the existing prefix materializer to accept an explicit
  positive count and its saved-question helper to accept a run ID. Supersede no runtime path; retire
  and delete nothing. Preserve every old runner, failed bundle, migration, prompt, schema, selector,
  retrieval implementation, Proposition path and production configuration. There is no flag,
  compatibility shim, dual write or cleanup gate.
- Stop criteria: provider-free must pass before any live call. A subsequent live lane starts with a
  small fixed-call canary on the committed bytes; protocol, lineage, replay, unexpected provider
  calls or State-cardinality failure stops progression before a full 18,000-signal live execution.
- Evidence so far: the materialized corpus has exactly 18,000 signals per company and digest
  `c3fd529ab458634a3e3c219b5eabcaad645219e4d050ee0f89cb1df8d8669e36`. A disposable 650-signal
  PostgreSQL rehearsal returned four zero-call `no_candidate` Learning outcomes, passed the compact
  companion probe, cited saved-question State basis read-only and matched terminal replay with no
  tenant-count changes. The full run later stopped after 12,520 database-committed signals; its
  partial closeout is governed by DEC-20260824-158 and is not an 18k pass.

## DEC-20260824-158 — Preserve the 12,520-signal stop and fix trace cost before continuation

- Status: accepted after explicit user stop; continuation and live calls are deferred
- Context: the clean provider-free run passed exact 1,000, 5,000 and 10,000 cursor/Learning
  boundaries, then slowed severely around signal 12,500. The final observed runtime trace took
  8,463 ms, and the event log reached 255,154,032 bytes/26,300 lines. The user directed the work to
  stop and record everything.
- Decision: interrupt without changing runtime bytes, retain the database, export all tenant rows,
  take a PostgreSQL custom dump and write a versioned partial closeout with exact hashes and narrow
  claims. Do not run the compact companion probe, saved question, terminal replay, bounded live
  canary or full live lane. Treat 18k qualification as incomplete.
- Crash boundary: the interrupt landed in `CompanyYearCorpusExecutor._append_runtime_traces` after
  the last ten-signal transaction committed. PostgreSQL contains append receipts through 12,520,
  while `state.json` records next ordinal 12,511. This one-batch skew is preserved as recovery
  evidence and must be reconciled idempotently before any continuation claim.
- Correctness evidence: the retained tenant has 12,337 unique Evidence rows, 8,818 immutable State
  versions but only 25 final active entries across 25 scopes, maximum one active entry per scope,
  zero duplicate revisions/unexpected statements and 1,468 adds/5,907 revisions/1,443 closes.
  Three Learning checkpoints are `no_candidate` with zero calls. Propositions, Memory commits,
  Investigations and Searches are all zero. These are partial provider-free facts, not completion.
- Performance diagnosis: the stack stopped inside `runtime_trace_for_evidence` while exporting the
  Object-State portion of a per-Evidence diagnostic trace. `_append_runtime_traces` invokes that
  full workflow/Semantic/State projection separately for every pending signal; the log also repeats
  batch outcomes and provider-visible context. This proves an evaluation-observability bottleneck,
  not a canonical Retrieval or State-persistence failure. Confirm the precise query plan before a
  repair claim.
- Preservation: retained database `fyralis_state_learning_18k_cc20b31844ad`; closeout SHA-256
  `27c82ae5ddfa23f0751a254825519c5405e57a4051a2af74af29d433a928c434`; portable export SHA-256
  `26842fc3424e2dfe8683c1a46915c7bb07f264384afcb91cb41c38571102c811`; database-dump SHA-256
  `1eebc5436adc330e2dac366ab48774384aebea1433d50b4e0a34a421db921d0d`; event-log SHA-256
  `5bbf96e7df12c6a1e1e3773d54d810619704ad253eae9e8f2ce733dacfb3d27d`.
- Resume gate: first make the smallest reviewed change that batches or bounds evaluation trace
  projection while preserving canonical receipts. Prove the retained post-commit cursor skew
  recovers idempotently, then restart the provider-free 18k gate on committed bytes. Live calls
  remain prohibited until provider-free completion.

## DEC-20260824-159 — Persist one fused belief per stable Object-local dimension

- Status: accepted, implemented and provider-free qualified; live quality is deferred
- Context: the stopped 8,000-signal live attempt wrote 141 additions from 200 signals and left 117
  active entries because the State contract allowed different actors and sources to persist as
  parallel perspectives. Evidence preservation worked, but current State became a report-shaped
  operational mirror rather than a compact answer about each Object.
- Decision: reuse the existing immutable State-entry lineage as the stable identity for one
  independently changing natural-language dimension. An active lineage contains the fused current
  answer or compact unresolved answer for that dimension. A new actor, source, report or wording is
  Evidence, not a new dimension. Trusted code enforces exact normalized active uniqueness within
  Object and access scope; it does not create a global dimension registry or semantic ontology.
- Support: every revision declares `replace` when current Evidence fully supports the new belief or
  `extend` when it retains the predecessor belief and adds current Evidence. Extend computes a
  bounded immutable support closure. Full support governs Person authority, visibility, quality and
  effective time. It may retain an already-supported identity but cannot introduce an identity
  absent from both predecessor support and current Evidence.
- Compatibility: migration 013 is additive. Historical dimensionless rows and old default mutation
  digests are unchanged. Legacy active entries are readable and closable but cannot be revised by
  the new writer. No backfill, dual write, compatibility flag, new State table, relation store,
  embedding index or global ontology is added.
- Runtime and Learning: normal and State-only assimilation share one fusion core. Provider output,
  State context, admission, persistence, Learning trajectories and synthesized writes carry the
  same dimension. General Retrieval remains Evidence/Proposition based and same-Object State history
  remains local to the State store.
- Evidence: commit `b61c5c2` passes focused database/runtime/authority/Learning/provider gates,
  strict mypy, Ruff, architecture, public contracts and the complete suite. Final H2/H3/H4,
  Learning runtime/E2E and State-only preflights make zero calls and pass. A clean 200-signal
  rehearsal passes restart parity, fault recovery, questions and replay with six dimensioned State
  versions, one active fused entry and zero normalized active-dimension collisions.
- Cleanup gate: delete model-visible legacy handling only after every activated database has no
  active dimensionless head. Preserve historical migrations, rows, databases, receipts and failed
  bundles. Live quality, large scale, deployment and production operation remain separate gates.

## DEC-20260824-160 — Qualify fused State separately from State-aware answering

- Status: accepted; bounded live State gate passed, question orientation deferred
- Context: the first prompt-v27 live checkpoint exposed two semantic ambiguities without a storage
  failure: human-commentary records could still become unqualified truth, and the model could use
  its August 2026 wall clock against a simulated January 2024 record timeline. After the smallest
  prompt repair, the fresh 200-signal run compacted 199 Evidence rows into 34 active entries instead
  of the old architecture's 117. One read-only question still failed because it omitted its Object,
  differently worded Evidence fell outside two broad four-result searches, and Question mode does
  not receive current Object State.
- Decision: prompt v28/State-only v4 makes source authority and record-timeline currentness explicit.
  Accept the 200-signal live result as qualification of the fused Object-State representation only.
  Do not treat State as Evidence or answer authority, do not widen General Retrieval in this change,
  and do not use an underspecified question failure to reopen the State storage design.
- Evidence: commit `e66990d`; 32/32 successful live calls; 38 adds, 43 revisions, four closes; 40
  extend revisions; 34 active entries across 29 Objects, maximum two; zero exact active-dimension
  collisions; manual review of all 34 active statements; versioned adjudication
  `live-belief-authority-v28-adjudication-v1.json` with SHA-256
  `fc0c1ba8b360892ed888e8310f1e5fd5ebb1b5f84697d1a1e78021561ac06e5e`.
- Boundaries: the raw six-question score remains 0/6 and immutable. Manual adjudication passes five
  semantic outcomes and fails the ordinal-80 retrieval/orientation case. This is not full
  end-to-end question qualification, authorization for 8,000 signals, legacy-head cleanup,
  deployment or production operation.
- Cleanup/resume: TODO-20260824-046 retains legacy-head removal. TODO-20260824-047 owns a separately
  reviewed read-only design that may use authorized State only to orient canonical Evidence
  Retrieval, with access, citation, stale-State nonauthority and replay proof before another live
  scale run.

## DEC-20260824-161 — Answer present-tense questions from active State with Evidence receipts

- Status: accepted, implemented, provider-free qualified and bounded-live qualified
- Context: DEC-160 deliberately withheld State from Question mode, so the model could miss a compact
  current belief when a broad Evidence query used different wording or omitted the Object name.
  Requiring Search to rediscover raw Evidence on every present-tense question discarded the main
  read benefit of fused State. Treating State as uncited fact, however, would break access and audit
  closure.
- Decision: active dimensioned Object State is the read model for what Fyralis currently believes.
  A read-only question may answer directly from a relevant active entry without rendering its raw
  Evidence. Trusted code issues opaque handles for that entry's complete Evidence support and
  requires the whole support set when the answer uses it. Evidence remains citation, quotation and
  audit authority; legacy dimensionless State and historical State are not answerable here.
- Retrieval: add one bounded lexical `search_current` on the existing State store: at most four
  Objects, eight entries and 4,000 statement characters. Exact named Objects seed selection. State
  Object handles anchor the existing Search and hard-scope it only when exactly one Object remains.
  Missing meaning, exact wording, history, source comparison, correction and audit still use the
  ordinary Evidence/Proposition Retrieval algebra.
- Trusted source-detail boundary: an explicit exact-wording, quotation, history, source-comparison
  or audit question must Search before answering. Its factual citations must be raw Evidence handles
  actually rendered to the model, not State-only support handles. This is a narrow deterministic
  gate over the existing question and tool vocabulary, not a second classifier or retrieval path.
- Access and replay: writer scope remains formation lineage, not reader authority. Every selected
  current entry must have its full support Evidence visible under the reader's frozen snapshot; the
  existing final citation recheck catches later entitlement loss. The selected snapshot is frozen
  in the Semantic journal. Exact replay requires the identical frozen request; reusing a run ID
  with a newly frozen snapshot fails closed.
- Semantic retention: conservative State still removes routine reports and duplicates, but it may
  keep a material qualified current cause or explanation. Later corrections revise that same
  dimension. This supersedes DEC-160's temporary ban on State answer use, not its preserved live
  result or its separation of State from raw Evidence.
- Lifecycle: add bounded State selection and support handles; modify the existing State reader,
  Semantic request/runtime/provider/prompt, citation admission and tests; retire only the Question
  validator and prompt text that rejected all State; delete no schema or history. Preserve General
  Retrieval, Propositions, immutable Evidence, State lineage, migrations, journals, receipts and
  every failed run. Legacy cleanup, State embeddings, historical-State answers, larger scale,
  deployment and production operation remain deferred.
- Evidence: the fresh zero-call 130-signal run gives safe unknown at ordinal 20 and direct cited
  State answers at 80, 110 and 130; the cause is exactly one add/revise/revise lineage and
  Propositions remain zero. The separate invariant adjudication preserves the legacy scorer's raw
  0/4. Focused access, transport, complete-support, fallback, multi-candidate, final-revocation and
  replay tests pass. On 8,818 retained State versions, seeded lookup measures 8.48-16.30 ms and
  unseeded lexical lookup 74.53-81.26 ms without a new index. Strict mypy passes all 114 source
  files, architecture/contracts pass and the complete 833-test suite passes. Five runtime-digest
  preflights were versioned and regenerated with zero provider calls. The first bounded live attempt
  stopped after three completed batches when its semantically correct ordinal-20 answer also copied
  opaque citation handles into readable text. The retained partial bundle preserves five successful
  calls and a fourth-batch interruption. Trusted release now reuses the existing citation stripper;
  structured citations and final access checks are unchanged. The fresh 130-signal live run then
  completed its bounded target in 20/28 successful calls with all four checkpoint answers, zero
  failures, zero Propositions and a maximum of two active entries per Object. A post-run exact-source
  probe exposed prompt-only enforcement: the model quoted State without Search. Commit `47ef252`
  makes that authority boundary trusted; the repeated live probe used one real Search and one
  finalization call, cited the raw correction Evidence and changed no canonical count. The complete
  833-test gate and five fresh zero-call preflights pass. The immutable live adjudication preserves
  the raw 0/4 and both source-detail probes.

## DEC-20260824-117 — Freeze company understanding as a semantic world-model benchmark before scale

- Status: accepted, implemented provider-free and qualified once live; semantic gold failed
- Context: repeated long runs exposed fundamental State, fusion, lifecycle and history ambiguities
  after significant cost. Existing assays froze narrow cases, but no small world specified the exact
  current company belief after every meaningful update or the complete model at fixed checkpoints.
- Decision: make `benchmarks/world_model_v1/` the first semantic gate before further scale work.
  Freeze one 32-Object Northstar world, exactly 100 Evidence events in 20 five-event batches, one
  explicit disposition for every event, typed `ADD`/`REVISE`/`CLOSE` effects, complete State and
  active-relationship checkpoints at E020/E040/E060/E080/E100, answerability dependencies and a
  separate Learning mini-world. Score structured semantic values and invariants rather than State or
  answer prose.
- Semantic boundaries: customer commitment, Engineering feasibility and attributed team outlook are
  independent; measured condition does not erase an attributed opinion; dormant Requirements live
  on their own Objects until exact activation; late or stale Evidence cannot regress current State;
  relevant history remains below current State; closed meaning and edges remain recoverable but
  inactive; restricted causes and edges never enter a company-wide view; source-schema explanations
  never become company State.
- Freeze and revision policy: `manifest.json` seals every benchmark-contract file by SHA-256. Do not
  change v1 gold because an implementation disagrees. A conceptual correction requires a new version
  and written rationale. The emitted gold submission is a scorer-plumbing oracle only and must never
  be visible to a system producing benchmark predictions.
- Lifecycle: add the corpus, semantic contract, plan, loader/scorer, CLI, focused tests and records.
  Modify no production runtime, prompt, provider protocol, State/Memory persistence, Retrieval,
  schema, migration, configuration, composition or deployment path. Supersede, retire and delete
  nothing; introduce no compatibility path or provider call.
- Verification: all corpus references, event times, State/relationship lifecycles, supersession,
  checkpoint reconstructions, question dependencies, Learning trajectories and manifest digests
  validate. The contract-perfect control scores 1,000,000 on all 16 metrics. Six focused tests,
  focused Ruff and strict mypy over the evaluator/CLI pass.
- Consequence: this creates a fast executable definition of correct company understanding. It does
  not show that current Fyralis or a live model reproduces the gold, nor does it prove scale,
  deployment, production access enforcement or production operation. Each later gate must report
  those boundaries separately.

## DEC-20260824-118 — Keep benchmark event time separate from runtime persistence time

- Status: accepted and implemented in the evaluation runner
- Context: the first live attempt advanced Fyralis's injected persistence clock to the benchmark's
  September event dates while PostgreSQL froze Retrieval snapshots with the real August transaction
  clock. A successful State write was therefore invisible to the next read but remained the write
  head, causing 46 `object_state_changed` outcomes in 53 Evidence events.
- Decision: preserve benchmark `event_time` and `arrival_time` as source facts, but let the existing
  composed runtime and PostgreSQL use their shared real clock for recorded/write/snapshot time. The
  provider-free preflight must make one deterministic State write and observe it through a later
  PostgreSQL snapshot; a no-write control is no longer sufficient.
- Receipt policy: infrastructure uses the final status per durable workflow identity, so a recovered
  retry is not a permanent failure. A terminal semantic answer rejection proves the question ran and
  is reported as quality, not infrastructure, provided canonical state remains unchanged. Raw
  receipts are immutable; corrections are separate adjudications.
- Lifecycle: modify only the world-model evaluation runner and its focused test. Preserve the frozen
  benchmark, production runtime, State contract, schema, migrations, failed first live database and
  all raw receipts. Add no compatibility path, feature flag, service or production configuration.

## DEC-20260824-162 — Compile Evidence into one State-entry primitive with optional support

- Status: accepted and implemented; first live semantic qualification rejected
- Context: the first 100-event world-model run proved that State persistence and workflow plumbing
  operated, but the model repeatedly fused independent claims, chose the mentioned Object instead
  of the natural owner, treated unchanged corroboration as a revision and failed to close episodes
  owned by an Object absent from the trigger's direct bindings. The one-add and six-active limits
  also made valid multi-dimensional Evidence structurally impossible.
- Decision: keep the existing `entry_id` lineage as the only belief/dimension identity. Prompt the
  model to decompose claims, assign the counterfactual natural owner, route by independently changing
  dimension, fuse the current belief and emit ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE. New lineages carry
  immutable `continuous` or `episodic` lifecycle. Remove the one-add and six-active limits while
  retaining normalized active-dimension uniqueness, 16 operations and 4,000 visible characters.
- Support: persist independent corroboration as an append-only edge to one exact active observed
  entry version inside the existing State transaction. It creates no State version and does not
  alter establishing support, effective time or access visibility. Optional restricted support is
  filtered independently, so it cannot hide or relabel a public belief.
- Indirect closure: query only active episodic entries whose grounded Objects intersect the direct
  trigger bindings. Expose their owners through the existing Object context as
  `referenced_close_only`; admission permits CLOSE only and rechecks the referenced binding in the
  write transaction. No relationship store, ontology, embedding, service or second model call is
  added.
- Compatibility: migration 014 is additive. Historical lifecycle NULL reads as continuous and
  default digest fields are omitted, preserving old request, response and entry digests. Frozen
  benchmarks, migrations 001-013, retained databases and failed receipts remain immutable.
- Evidence: `semantic_compiler_v1`, focused admission/store/runtime/access tests, complete Semantic
  Loop and answering gates, refreshed zero-provider Learning receipts and the 100-event zero-call
  world-model preflight v5. The first live run on `9d5541b` completed the physical path but failed
  semantic promotion: 33 active entries versus 14 expected, no SUPPORT use, 46/100 exact lifecycle
  records and two duplicate-target repair exhaustions. Prompt v31 fixes only the explicit protocol
  ambiguity; it does not adjudicate or erase the semantic failure. Production operation and scale
  remain separate blocked gates.

## DEC-20260825-163 — Make belief reconciliation semantic and compilation deterministic

- Status: implemented as an unselected shadow/runtime adapter; live promotion rejected
- Context: asking one model response to decompose Evidence and author State storage operations mixed
  two jobs. The model could understand the company fact while varying operation topology, topic
  wording, ownership placement or support behavior. A global belief primitive or persistent claim
  layer would duplicate existing Object State before the smaller semantic boundary was proven.
- Decision: give the model one Object-local reconciliation task: compare issued current beliefs with
  visible Evidence and return the smallest belief-set changes, exact belief reuse, attribution,
  lifecycle, retention and Evidence basis. Trusted code alone compiles those semantics into the
  existing State-entry add/revise/support/close/no-change calls and enforces handles, scope,
  duplicates and complete trigger accounting. One belief has one affected owner; references are not
  copies. Topic labels orient humans and the model but are not canonical ontology identifiers.
- Reuse: retain Evidence, Source Descriptors, Object resolution, State entry IDs/versions,
  lifecycle, support edges, trusted admission, PostgreSQL persistence, access, temporal guards,
  replay, questions, Retrieval and Learning. Add no schema, migration, background process, global
  belief store, claim persistence, relationship graph or embedding dependency.
- Qualification: v2 corrects only v1's E019 retention expectation and preserves v1 plus all raw
  receipts. Provider-free closed-loop, isolated-context and PostgreSQL gates pass. Live transport is
  reliable and one medium repetition passed 20/20, but the required three repeated exact passes did
  not occur; the final high-reasoning run reached 19/20 with the exact active set and one extra
  support edge. Therefore the adapter remains unselected, direct State provider output remains the
  active compatibility path and E040/E100 expansion is blocked.
- Cleanup gate: promote the adapter and retire direct provider-authored State operations only after
  a frozen bounded gate passes three consecutive repetitions with zero wrong owner, lifecycle,
  fusion, stale current belief, missing required effect or invalid support. Preserve every
  benchmark version and failed receipt; do not tune an existing frozen comparator in place.

## DEC-20260825-164 — Recall external closure basis narrowly and keep direct State compressed

- Status: evaluation-qualified; production activation explicitly deferred
- Context: exact known-good prompts showed E007, E012 and E014 were stable at 10/10. The only
  repeated variance was E018's defensible extra support edge. A first recall experiment then exposed
  every visible direct belief's raw basis Evidence. It passed two live E001-E020 repetitions but in
  the third caused the model to preserve stale Security-review detail; that v3 design and its raw
  48-call failure are retained and rejected.
- Decision: preserve compact direct Object State as the default semantic input. The only automatic
  provenance expansion is for an active external episodic belief already selected by the existing
  one-hop grounded-Object lookup. Expose that belief as `referenced_close_only` and hydrate at most
  its eight exact basis Evidence rows. Do not recurse, run semantic Search, expose arbitrary history,
  add embeddings, add a second model call or create a new persistence primitive.
- Compiler normalization: when unchanged support repeats a visible predecessor basis handle, trusted
  compilation ignores that already-recorded handle and persists SUPPORT only for current trigger
  Evidence. Foreign non-trigger basis remains invalid.
- Qualification: frozen v4 recall plus v6 semantic adjudication yields three consecutive live
  E001-E020 repetitions with zero hard failures. Raw wording misses remain intact: `dormant`, `not
  currently applicable` and `currently inapplicable` are equivalent only for the fully grounded
  CP-9 E004 condition. The preserved wrong-owner E012 State was then recovered at E014 in 10/10
  independent live calls, closing the externally owned dependency with no new belief.
- Lifecycle: add evaluation-only recall/context contracts, v3-v6 policies, focused runners/tests and
  immutable receipts. Modify no schema, migration, composition selector or activated runtime
  retrieval. Supersede broad direct-basis recall; preserve every raw receipt and v2 gold. Production
  hydration, PostgreSQL proof, adapter activation and E040/E100 are deferred by
  TODO-20260825-051.

## DEC-20260825-165 — Bound State by exact signal semantics and an epistemic ceiling

- Status: implemented and provider-free qualified; live promotion pending
- Context: the 500-signal reconciliation run kept State compact but repeatedly replaced one global
  Project status with unrelated source commentary. Source Descriptors correctly limited each
  observer, yet the prompt lacked the semantics of the particular normalized record and its
  unconditional explicit-status rule competed with those limits. Adding another State primitive,
  trust score or semantic verifier would duplicate the existing model rather than fix its input.
- Decision: define one exact Markdown entry for each current native
  `source_key.object_type.content_path`; derive its key during trusted normalization; carry that key
  through authorized Evidence context; render each used definition once; and fail selected
  reconciliation before the provider unless coverage is exact. Apply one prompt law: a persistent
  belief cannot be more global, certain, unattributed or broad than the Evidence and signal type
  justify. Preserve multiple material perspectives inside one issue belief and reject
  latest-report-wins behavior.
- Reuse and limits: retain Source Descriptors for observer-level meaning, Evidence as basis, Object
  State as the only belief primitive and the existing deterministic compiler/persistence/access/
  replay paths. Signal definitions are context, never Evidence or authority by themselves. Use no
  model classifier, fuzzy lookup, trust taxonomy, new service, schema, migration, embedding or
  second model call. Render only basis Evidence already present in the authorized context; broad
  direct-belief recall remains rejected.
- 2026-09-01 direct-State follow-up: evaluate the epistemic form of the complete proposed belief,
  not merely the Evidence newly named by its operation. ADD and REPLACE use current basis; EXTEND
  uses the deduplicated predecessor full-support plus current-basis closure. A repair for
  insufficient synthesis independence may rewrite only the invalid statement and downgrade its
  epistemic form while trusted runtime freezes the Object, entry/dimension identity, operation
  topology, support mode and Evidence handles. State-only prompt v41 makes this narrow authority
  explicit; protocol v30, persistence and schema stay unchanged.
- Compatibility: historical/non-native `ContextEvidence` may omit the new key and serializes to its
  old bytes when absent. Selected reconciliation requires it. Frozen long-horizon corpus bytes omit
  the derived attribute and normalize the native record again at ingestion. Preserve every old
  corpus, request digest, preflight and live receipt; current-byte preflights advance only through
  new versioned files.
- Qualification: the frozen nine-case plurality benchmark passes 9/9 provider-free; focused
  contracts, provider rendering, compiler, PostgreSQL runtime, access, replay, churn and State-score
  gates pass; the complete repository suite passes 899/899. These prove deterministic plumbing and
  compatibility only. Live semantic repeatability, a 100-signal width-10 canary, E040/E100 and
  production activation remain gated by TODO-20260825-052.

## DEC-20260825-166 — Adjudicate plurality meaning without weakening belief topology

- Status: implemented provider-free; second live qualification pending
- Context: the first exact signal-semantics live run scored 5/9. Two failures were genuine
  topology/admission defects, while two responses carried every material source, value, attribution,
  basis and owner but omitted one explanatory noun each. Treating all four as equivalent would hide
  real belief splitting; treating all four as hard semantic failures would tune to wording.
- Decision: preserve the raw v1 receipt and scorer. Add a named v2 scorer that makes only
  `unresolved` optional for SP04 and `perspective` optional for SP07; it changes no other fragment,
  disposition or topology check and still rejects the observed SP02 and SP09 outputs. Clarify the
  existing prompt once: a material non-governing report about the same status, health or readiness
  issue revises the compact issue belief with attribution; it does not automatically create a
  separate assessment belief or become no-change.
- Boundary: no benchmark fixture, output schema, compiler, State rule, access rule, Retrieval path,
  provider call topology or persistence changes. The second live gate must pass all nine under v2
  before the 100-signal canary. Any new semantic equivalence requires another named adjudication;
  do not edit v1 or broaden v2 after seeing future outputs.

## DEC-20260825-167 — Accept typed provenance without repeating its medium in State prose

- Status: exact-receipt adjudication accepted; future scorer unchanged
- Context: the corrected second live plurality run passed eight cases mechanically. SP09 revised the
  right existing belief, retained Jira's governing value, named Maya, preserved her blocked
  assessment, cited both Evidence items and kept one compact continuous belief. It omitted only the
  words `performance review`; the basis still contains the exact typed Lattice performance-review
  Evidence and Source Descriptor.
- Decision: accept that exact response through a separate immutable adjudication because the State
  meaning remained attributed and its typed provenance remained queryable. Do not require every
  belief statement to repeat its source medium when actor attribution and exact basis preserve the
  epistemic boundary. Do not add this equivalence to scorer v2 after seeing the result; bind the
  adjudication to the exact receipt hash.
- Boundary: this is not permission to omit a source when omission changes authority, scope,
  uncertainty or answerability. It changes no prompt, benchmark, scorer, contract, compiler or
  persistence bytes. The bounded gate may advance to 100 signals, but production activation and
  larger semantic gates remain controlled by TODO-20260825-052.

## DEC-20260825-168 — Carry visible State identities forward without weakening Person authority

- Status: implemented and provider-free qualified; fresh live canary pending
- Context: the first signal-semantics width-10 canary stopped at ordinal 90 after consecutive
  `person_identity_not_authorized` repairs. The rejected statements retained valid exact people
  from the prior active belief. The frozen State snapshot exposed that belief text and support IDs
  but the runtime issued only current Retrieval Objects and State owners. When a current unrelated
  Person shared a shorter alias, grounding resolved the old full name through that wrong alias and
  admission rejected it. Repair then erased valid attribution to proceed.
- Decision: freeze a bounded identity catalog beside the existing State snapshot for every Object
  explicitly named by its visible active entries. Resolve those IDs through the existing frozen
  Object registry, project them through existing `ContextObject` values and issue them through the
  existing `IssuedObject` admission contract. Advance the State-only prompt selector to v8 because
  model-visible context changed. Keep the same State schema, output protocol and Person rule: a new
  Person still requires current basis, while an EXTEND revision may retain identities already
  authorized by its predecessor.
- Limits: carry identities only, not raw historical Evidence, broad Retrieval results or every
  Object in historical support. Add no model call, resolver heuristic, trust score, schema,
  migration or persistent belief primitive. Preserve the stopped database because its admitted
  repair responses already removed some names; never resume it for qualification.
- Qualification: the exact same-name two-batch PostgreSQL regression completes in one response with
  zero repair. Focused State/runtime/admission tests, five versioned zero-provider preflights, Ruff,
  strict mypy and the complete repository suite pass. A fresh 100-signal width-10 run on committed
  bytes is still required before E040/E100 or any production cutover.

## DEC-20260825-169 — Bound plurality prose and preserve material qualifiers

- Status: implemented provider-free; final live canary pending
- Context: prompt v8 completed the fresh 100-signal canary with zero repairs and proved the State
  identity fix, but one active belief enumerated six perspectives until the 1,000-character schema
  limit cut it off mid-word. A normal source-revision reconciliation also dropped an existing
  partial-draft/stale-policy warning while compacting six status perspectives. Both are failures of
  bounded synthesis, not evidence for another State representation or verification layer.
- Decision: tell the existing reconciler to preserve material semantic distinctions rather than a
  verbatim reporter roster; group redundant source-local reports unless exact identity changes
  authority, accountability or answerability; finish complete belief prose well below the field
  limit; and retain material stale, partial, provisional, tentative, uncertain, failing or
  unresolved qualifiers unless new Evidence explicitly retracts or resolves them. Evidence basis
  remains the exact receipt layer.
- Boundary: modify only provider instructions, the State-only prompt selector and their direct
  test. Add no schema, migration, belief primitive, verifier, retrieval breadth, trust taxonomy,
  admission relaxation or extra model call. Preserve v2 as immutable diagnostic evidence. One
  fresh 100-signal prompt-v9 canary is the final bounded gate; do not tune harmless wording after it.

## DEC-20260825-170 — Route State-only source revisions through belief reconciliation

- Status: implemented provider-free; final live canary pending
- Context: prompt v9 fixed the 1,000-character roster defect in a fresh 100-signal run, but the
  final Snowflake source revision replaced Project 9CDDC4's unresolved three-source belief with one
  complete report. The wrapper selected belief reconciliation only for `ASSIMILATE`; source
  revisions arrive as `RECONCILE`, so the failing call used the older direct State-operation prompt
  and never received the qualifier-preservation rule.
- Decision: extend the existing selection predicate and request projection to normal State-only
  `RECONCILE` turns. Reuse the already-visible new and predecessor Evidence, current Object beliefs,
  exact signal definitions, opaque handles, output contract, deterministic compiler and admission.
  Advance the State-only prompt selector to v10 because the model-visible source-revision path
  changes.
- Limits: keep protocol correction and semantic repair on the fallback operation-repair path. Add
  no schema, migration, retrieval breadth, verifier, trust score, model call or new abstraction.
  Do not weaken trigger accounting: predecessor Evidence may be visible basis, but only the new
  trigger must be accounted for. Preserve the v3 failure as evidence.
- Qualification: focused selection/projection/provider/compiler/PostgreSQL tests, the frozen 20k
  prompt budget, five refreshed zero-call preflights, Ruff, strict mypy and the complete repository
  suite pass. A fresh 100-signal canary must preserve Project 9CDDC4's unresolved prior meaning
  through the final source revision before the bounded gate can advance.

## DEC-20260825-171 — Disambiguate State aliases only through their cited Evidence basis

- Status: implemented and live-qualified in the bounded v5 canary
- Context: the first prompt-v10 canary stopped after two repaired batches. The model shortened
  `Elena Okafor 256` and `Omar Okafor 154` to aliases shared by multiple issued People. Global exact
  grounding therefore rejected both as ambiguous. Each rejected State mutation cited Evidence that
  bound exactly one matching Person, while the other alias candidates were unrelated to its basis.
- Decision: for Object-local State language only, intersect an ambiguous exact-alias candidate set
  with the Object IDs bound to that mutation's cited Evidence, plus predecessor-authorized Objects
  for EXTEND. Treat it as resolved only when exactly one candidate remains. Continue rejecting zero
  or multiple authorized candidates.
- Boundary: use existing exact resolver candidates and immutable bindings; add no fuzzy matching,
  confidence score, name parser, prompt instruction, model call, schema or migration. Keep general
  Memory grounding globally strict. Basis authority still gates Person identity after grounding, so
  the change cannot introduce an unbound Person.
- Qualification: unique-versus-multiple basis ambiguity and original global ambiguity tests pass,
  as do focused admission/runtime/reconciliation gates, five current-byte zero-call preflights,
  Ruff, strict mypy and the complete repository suite. The fresh v5 canary completed all 100
  signals without repeating the shared-alias failure. Preserve the repaired v4 database as failure
  evidence; never resume it for qualification.

## DEC-20260825-172 — Diagnose replacement-versus-extension errors without weakening Person authority

- Status: implemented and provider-free qualified; live qualification explicitly paused
- Context: in the completed v5 canary, the model wrote a semantically correct revision that retained
  Maya Diaz's tentative-owner/unresolved-follow-up qualifier but selected replacement rather than
  extension. Admission correctly withheld predecessor-only Person authority, yet its generic
  `person_identity_not_authorized` diagnostic led semantic repair to delete the valid qualifier.
- Decision: when a State revision mentions a predecessor-authorized Person who is unavailable only
  because the model selected replacement, return the precise
  `object_state_revision_requires_extend` diagnostic. Tell the existing repair turn to preserve the
  statement and retry with extension. Do not automatically change the disposition, authorize the
  Person under replacement, or weaken the general Person rule.
- Boundary: modify only trusted admission's error classification, repair guidance, prompt selector
  and direct tests. Add no schema, migration, verifier, model call, belief primitive or retrieval
  breadth. Same-lineage replacement remains valid when the new Evidence truly supersedes the old
  meaning.
- Qualification and stop: focused regressions, five refreshed zero-call preflights, Ruff, strict
  mypy and the complete repository suite pass. No live call has exercised prompt v11. By explicit
  user direction, make no further repair or live qualification after this gate; TODO-20260825-052
  is deferred.

## DEC-20260825-173 — Constrain disposition repair instead of regenerating correct semantics

- Status: implemented and exact live assay qualified
- Context: the v5 B58C12 response already contained the correct attributed and qualified belief.
  Only its support disposition was wrong. Free-form semantic repair could comply with Person
  authority by deleting Maya Diaz and the tentative/unresolved qualifier, producing an admissible
  but semantically worse replacement.
- Decision: for a repair scope containing only `object_state_revision_requires_extend`, trusted
  recombination accepts the original `update_object_state` call only when exactly one rejected
  revision changes from `replace` to `extend`. Freeze the statement, basis Evidence, Object target,
  adds, closes, supports, other revisions and valid sibling calls. If there are no valid siblings,
  allow one `no_change` as the explicit reject path. Reject every other response with no write.
- Boundary: reuse the existing repair turn, State contracts, admission, journal and compiler. Add no
  verifier, second model, schema, migration, State primitive or automatic semantic inference. Other
  repair diagnostics retain their existing behavior.
- Qualification: the exact extension, destructive-rewrite and reject paths pass through PostgreSQL;
  the frozen B58C12 request passes 10/10 provider-free; five refreshed zero-call preflights, Ruff,
  strict mypy and the complete 907-test suite pass. Prompt identity advances to v12 because repair
  instructions changed. The committed high-reasoning B58C12 assay subsequently passed 10/10 exact
  responses with zero transport or schema failure; its immutable receipt advances the gate to a
  fresh 100-signal repetition without changing runtime bytes.

## DEC-20260826-174 — Preflight saturated extensions and repair only their Object call

- Status: implemented and provider-free qualified; live qualification pending
- Context: the preserved v6 r1 batch failed atomically because one of ten Object calls extended an
  eight-Evidence belief closure to nine. PostgreSQL correctly rejected the bound, but runtime mapped
  it to generic `object_state_changed`, so retry regenerated the same impossible operation and lost
  nine otherwise valid sibling effects.
- Decision: carry the existing active entry's exact establishing-support count in typed State
  context. Render capacity guidance only when the count is eight. After normal trusted admission and
  before persistence, detect an EXTEND whose predecessor-plus-trigger union exceeds eight and return
  `object_state_extension_support_limit` scoped to that one call. Reuse existing local repair,
  SUPPORT and replacement semantics; freeze accepted sibling calls and keep PostgreSQL's check as
  the final transactional guard.
- Boundary: add no belief primitive, schema, migration, retrieval expansion, verifier, second model,
  automatic semantic rewrite or larger cap. Preserve atomic writes, raw Evidence, active State,
  access checks, replay, the generic conflict retry for actual drift/concurrency and every prior
  receipt/database. Prompt identity advances to v13 because model-visible capacity changes.
- Qualification: the exact eight-plus-one/ten-Object failure-shape PostgreSQL replay commits nine frozen sibling
  updates plus one SUPPORT edge. The frozen 20k prompt budget, public contract snapshot, focused
  runtime/provider tests, seven current-byte zero-call preflights, Ruff, strict mypy and all 909
  repository tests pass. No live LLM call has exercised v13.

## DEC-20260826-175 — Accept explicit company-public attribution at the scale gate

- Status: accepted for the v13 live adjudication; raw observer output preserved
- Context: the fresh 100-signal width-10 prompt-v13 run had no hard semantic or lifecycle failure,
  but the advisory lexical observer marked four effects as unqualified perspectives. The statements
  explicitly said the company publicly stated or described the status. Two were grounded in
  Corporate Newsroom Evidence and two in Atlassian Statuspage Evidence. The observer currently
  recognizes a literal source-system name or every named actor, not equivalent company-public
  attribution.
- Decision: reject those four exact flags in a separate immutable adjudication. Do not change the
  raw receipt, evaluator, prompt or State. Treat public-company attribution as sufficient for these
  public-source records while continuing to require actor- or source-local attribution for human
  commentary. Permit the planned 500-signal width-20 evaluation because the actual epistemic ceiling,
  compactness, conflict preservation, churn and persistence gates pass.
- Boundary: this is receipt-specific semantic adjudication, not a general evaluator relaxation or
  production promotion. The saturation repair has provider-free exact failure-shape proof but was
  not exercised by the first 100 signals. The next scale run must remain fresh, immutable and
  repair-free during execution; E040/E100, cutover and deployment remain separate decisions.

## DEC-20260826-176 — Reject prompt-v13 scale promotion while preserving fail-closed State

- Status: scale promotion rejected; repair deferred
- Context: the fresh 500-signal width-20 execution reached its exact input cap with healthy Evidence,
  bindings, cursor, PostgreSQL dump and portable export. The original global latest-report status
  collapse did not recur. Seventeen of 25 assimilation batches completed, but eight wrote no State:
  five exhausted semantic repair and three returned a changed Object-call count. The failures began
  only after State had accumulated and later alternated with successful batches.
- Decision: preserve the raw run as a failed semantic qualification and do not repair or rerun it.
  Keep trusted atomic rejection: losing a batch's semantic projection is preferable to committing a
  partially repaired or topology-drifted set of Object writes. Do not infer scale qualification from
  the passing frozen ten-Object saturation assay; that assay proved one exact path, while this live
  run disproved reliable recovery across varied width-20 batches.
- Boundary: the run proves ingestion, duplicate accounting, Object binding, atomic State safety,
  source-scoped attribution, compact entry cardinality and real cited question execution. It does
  not prove complete State coverage, either frozen State checkpoint, Search activation, E040/E100,
  cutover or production. Any later repair needs a separately reviewed scope and fresh live authority.

## DEC-20260826-177 — Widen bounded State while making reporting converge semantically

- Status: implemented and provider-free qualified; first live root qualification rejected
- Context: the retained 500-signal width-20 run no longer collapsed source commentary into global
  truth, but later beliefs accumulated chronological perspective rosters and repeatedly crossed the
  eight-Evidence establishing closure. Call-local repair was then probabilistic and sometimes
  changed frozen sibling cardinality. The longest roster stopped at 990 characters under the
  1,000-character entry ceiling.
- Decision: keep the existing State-entry primitive and atomic batch. Widen one statement to exactly
  1,980 characters, one establishing closure to sixteen Evidence items and one Object's complete
  active State to 8,000 characters. Define a semantic fixed point: reporter, Source, timestamp or
  wording novelty alone is not State novelty; unchanged represented meaning is `NO_CHANGE`, useful
  independent corroboration is `SUPPORT`, and `REVISE` requires a changed governing conclusion,
  materially distinct unresolved position, material uncertainty or current decision-relevant
  meaning. Keep qualification width at twenty without changing the repository-wide default.
- Boundary: add only migration 015, shared contract/schema limits, prompt v14, a versioned plurality
  v2 extension and focused proof. Add no new belief primitive, verifier, second model, basis recall,
  repair operation, Search policy, partial commit or compatibility writer. Preserve migrations
  001-014, frozen v1 benchmarks, all earlier receipts/databases, the 100,000-character circuit
  breaker and unrelated eight-item limits.
- Qualification: exact 1,980/1,981, 16/17 and 8,000/8,001 boundaries pass. PostgreSQL migration
  replay, sixteen-item question support, selected/generic provider schemas, Learning consumers and
  a 20-call saturation replay pass. The replay commits nineteen frozen sibling State updates and one
  SUPPORT edge without revising the saturated belief. Plurality v2 passes ten contract-perfect
  zero-call cases; five refreshed Learning preflights make zero physical calls; Ruff, strict mypy
  and every repository test partition pass. The first clean-commit live v2 gate completed twenty
  successful physical calls but passed 15/20 exact responses. Seven cases passed 2/2; SP03 passed
  1/2 between NO_CHANGE and SUPPORT, and SP04/SP09 passed 0/2 because the model added a separate
  Security-blocker belief instead of revising the existing Jira execution-status belief. The raw
  gate remains failed, no 100- or 500-signal run followed, and live qualification remains
  TODO-20260825-052.

## DEC-20260826-178 — Define belief dimensions by operational question, not reporting system

- Status: implemented and provider-free qualified; selected live repetition pending
- Context: prompt-v14 SP04/SP09 did not lose meaning. The model preserved Jira's in-review status
  and added Security's active blocker separately in all four attempts. The selected prompt explicitly
  instructed that a blocker and general execution status change independently and should remain two
  beliefs, contradicting the frozen gate's intended compact Project execution question. SP03 also
  exposed an unspecified boundary between casual repeated commentary and useful support.
- Decision: reuse the existing State entry and topic/dimension machinery. Define sameness by the
  enduring operational question: Evidence that answers, qualifies, constrains, explains, blocks,
  enables, contradicts or closes that question reuses its belief. A Project's workflow phase and
  active conditions controlling progress share one execution-status question. Casual repeated team
  commentary is NO_CHANGE unless materially stronger authority improves confidence or answerability.
  Add no field, taxonomy, verifier, second model, memory primitive, migration or runtime path.
- Boundary and proof: prompt v15 modifies only shared/selected instructions and direct tests; the
  optional evaluation case selector preserves full-benchmark default behavior. Frozen benchmark and
  prior receipt bytes remain unchanged. Focused tests, selected/full provider-free plurality,
  refreshed zero-call preflights, Ruff, strict mypy and the complete repository suite pass. Live
  promotion requires SP03/SP04/SP09 at 10/10 each before the 100-signal gate.

## DEC-20260826-179 — Pair repair diagnostics within one semantic run

- Status: implemented and provider-free qualified; fresh 500-signal rerun pending
- Context: prompt v15 passed its selected live roots 30/30 and the fresh 100-signal width-20 gate.
  A separate 500-signal run committed five batches through cursor 101, then the quality observer
  raised `terminal calls cannot be mixed with semantic effects`. The runtime never emitted that
  response. One batch contained assimilation attempt 1, a source-reconciliation attempt 1 and
  assimilation repair attempt 2. The evaluation reader sorted only by attempt number and paired the
  rejected assimilation response with the unrelated reconciliation NO_CHANGE response.
- Decision: group persisted attempts by their existing `semantic_run_id` before comparing adjacent
  attempt numbers. Preserve old fixtures without a run ID as one legacy group. Add no identifier,
  schema, runtime branch, compatibility writer or semantic change. Never resume the failed database
  after changing evaluator bytes.
- Proof and boundary: the interleaved regression passes, focused repair-drift/corpus tests pass, and
  exact read-only replay of the failed event log yields five batch observations, one semantic repair
  and zero topology drift. Ruff, strict mypy and five refreshed zero-call preflights pass. This
  proves diagnostic reconstruction only; a fresh 500-signal run is still required for scale.

## DEC-20260827-180 — Separate semantic routing from State admission

- Status: implemented, provider-free qualified and live roots passed; scale qualification pending.
- Context: prompt v15 gave every tracked Object one stable entry but still revised that entry for
  routine source-local status differences. Belief placement and admission were conflated: answering
  the same operational question selected the right entry, but did not prove the new report deserved
  persistence in current State. Two failed batches also showed that a one-pronoun repair could drift
  semantically while nineteen accepted siblings were frozen.
- Decision: keep the existing belief and batch architecture. Relatedness routes a claim to an
  operational question; State admission additionally requires governing Source authority or a
  concrete change to a current decision, action, dependency, risk, commitment, obligation, exposure
  or operational interpretation. Once the entry's governing conclusion, material uncertainty and
  active implications form a sufficient semantic envelope, weaker status-label novelty remains
  Evidence. Apply the same test before creating a belief.
- Repair boundary: when every invalid Object-State call has only `unresolved_reference`, trusted
  recombination requires one replacement per invalid call and freezes Object owner, operation
  topology, lifecycle, dimension, entry handles, support mode and Evidence handles. Only statement
  or closure-reason prose may change; normal admission still validates that prose. Memory repair and
  every other diagnostic retain their existing behavior.
- Lifecycle: add frozen plurality v3 and its bounded scorer cases; modify prompt v16, selected
  reconciliation instructions and local repair validation; supersede prompt v15; retire nothing.
  Preserve schemas, migrations, State limits, Search, atomicity and every earlier receipt/database.
  No verifier, second model, classifier, new primitive, partial commit or compatibility path exists.
- Proof boundary: v3 passes 18/18 contract-perfect cases with zero provider calls; the width-20
  PostgreSQL regression commits twenty effects after prose-only repair and zero after topology
  drift; refreshed Learning preflights make zero physical calls; Ruff, strict mypy and the complete
  921-test suite pass. Committed-clean high-reasoning SP03/SP04/SP09/SP11-SP18 then pass 110/110
  with zero transport, schema or scoring failure. This proves the bounded root contract, not
  100/500-signal semantic scale, cutover or production.
- Scale-100 result: a fresh five-batch width-20 run reached ordinal 101 with zero failure, repair,
  topology drift, churn or quality stop. All 98 routed records were labeled routine operational
  noise and correctly produced no State effects; the run still proved Evidence, binding, source
  revision, PostgreSQL, batching and model execution. Together with the positive live roots this
  clears only the fresh 500-signal gate, not cutover or production.

## DEC-20260827-181 — Reject prompt-v16 semantic scale promotion without post-run repair

- Status: decided; scale receipt preserved and work deferred.
- Context: prompt v16 passed 110/110 high-reasoning roots and an exact 100-signal all-noise gate.
  Its fresh 500-signal width-20 execution was operationally clean and reduced prompt-v15's 190
  State versions to 16, but final database inspection found nine of 11 active entries and the sole
  support edge grounded in Evidence explicitly marked operational noise. Attribution was correct;
  persistence admission was not. The online observer did not stop and undercounted the final error.
- Decision: reject semantic scale promotion. Preserve the database, dump, portable export, receipt,
  event log, model-call log and read-only semantic audit. Do not activate prompt v16, start
  E040/E100, deploy, or claim production readiness. Honor the user's direction not to repair or
  rerun after this execution.
- Lifecycle: add only the immutable run bundle and closeout records. Modify no source, prompt,
  schema, migration, selector, provider configuration, runtime or evaluator after the run. Retire
  nothing. All earlier artifacts and failed databases remain evidence.
- Resume gate: a separately reviewed scope must first add a scale-aware acceptance set covering
  valid durable State followed by weak cross-source noise, and final active-State adjudication must
  account for all noise-backed entries. This decision does not itself authorize that repair.

## DEC-20260827-182 — Reconcile consequential State and unresolved Investigations together

- Status: implemented and provider-free qualified; live Search protocol blocked.
- Context: read-only adjudication of prompt v16's retained 500-signal database classified nine of
  11 active entries as Evidence-only, one architecture proposal as State-only and one integrated
  plan as State plus Investigation. The nine false positives often explicitly said the Source did
  not establish broader internal status. Attribution was therefore working; the selected reconciler
  lacked a strict reason to spend State and could not use the already-implemented Investigation
  frontier. State-only runtime also suppressed Investigation activation/opening and selected no
  Search capability, while reusable Investigation resolution recognized only Proposition writes.
- Decision: freeze the State architecture. Define State as consequential current understanding and
  Investigation as consequential unresolved understanding. Permit Evidence-only, State-only,
  Investigation-only and State-plus-Investigation outcomes in one selected reconciliation contract.
  Reuse existing Search and Investigation calls/stores, keep Search exclusive and search-before-
  persist, and make State trigger accounting independent from Investigation seeds/decisions. A
  transient `direct_durable`, `existing_consequence` or `new_consequence` diagnostic plus one-sentence
  consequence is required by the strict provider schema for every returned belief and is discarded
  before persistence.
- Runtime boundary: State-only CompanyYear selects `SEARCH + OBJECT_STATE`, two Search rounds/two
  questions, two new and three activated Investigations. Activated records retain typed focus
  Objects, whose current State is loaded with the trigger neighborhood. Reusable resolution accepts
  a related same-finalization State add/revise/close/support as settlement in addition to the legacy
  Proposition path. Protocol correction and semantic repair remain on the reconciliation contract;
  zero-budget controls remain valid.
- Lifecycle: add prompt-v16 run forensics, frozen plurality v4, ten consequential cases and focused
  proof; modify only the selected contract/provider/runtime/configuration and current records;
  supersede prompt v16/protocol v14 with v17/v15 and State-only Investigation suppression. Delete
  nothing. Preserve every schema, migration, legacy Memory path, v1-v3 benchmark, database, receipt,
  access rule and atomic replay boundary. Defer broad graph retrieval, fuzzy merging, background
  processing and another scale run.
- Proof boundary: v4 preserves the 18 v3 cases byte-for-byte; all 28 provider-free cases pass through
  actual reconciliation compilation. Focused compiler/provider/Search-projection and PostgreSQL
  tests pass, including Investigation-only opening followed by activation, reusable State-backed
  resolution and zero Proposition writes. Versioned zero-call Learning preflights and the generated
  public contract snapshot are current; Ruff, strict mypy and the complete 929-test suite pass. This
  does not yet prove live semantic repeatability, 100/500-signal scale, cutover, deployment or
  production.
- First live result: committed-clean `c6079d6` completed all ten medium-reasoning calls. Five were
  exact raw passes. Read-only adjudication accepts CS03's explicitly uncertain State plus
  Investigation, CS08's equivalent `corruption` wording and CS09's local terminal resolution with
  an explicit disproof reason. CS01 is a genuine failure because a routine Statuspage view was
  labeled `direct_durable` with a consequence that merely restated the view; CS07 timed out. The raw
  receipt remains failed and immutable. Clarify only that a Source's routine local view/status is
  Evidence unless it changes a concrete company consequence, refresh provider-free preflights, and
  rerun only CS01 and CS07 from a clean commit. Do not change State, Investigation or the frozen v4
  benchmark to force the three accepted equivalents into one representation.
- Blocker rerun: committed-clean `ea42983` passed CS01 exactly, proving the source-local admission
  clarification. CS07 returned `protocol_belief_reconciliation_response_invalid` rather than a
  semantic response. Preserve that receipt and permit one CS07-only retry on unchanged code; a
  repeated transport/protocol failure blocks the 100-signal gate without another semantic repair.
- Final retry: committed-clean `f275f7f` repeated CS07 once on unchanged prompt/schema bytes and
  returned the identical `protocol_belief_reconciliation_response_invalid` category. Stop live
  calls. The qualified boundary is now nine semantically accepted cases (six exact and three
  adjudicated equivalents), one Search case with no valid response, complete provider-free proof
  and a passing 929-test suite. The next work is a separately reviewed Search-response protocol
  diagnosis; do not change State admission, Investigation semantics or run the 100-signal gate.

## DEC-20260827-183 — Make reconciliation Search and finalization exclusive at the provider wire

- Status: Search boundary implemented and live-qualified; 500-signal semantic promotion rejected.
- Context: CS07 timed out once and then returned two invalid provider responses under the flat
  envelope. A later diagnostic call returned a valid but semantically wrong finalization: it stored
  the missing acceptance decision as State instead of searching. Code inspection found that Search
  guidance was rendered only when an Investigation tool was also allowed, while CS07 allowed Search
  without Investigation opening.
- Decision: preserve the existing internal reconciliation output, compiler, runtime loop, Search,
  journal, State, Investigations and PostgreSQL schemas. Replace only the model-facing flat envelope
  with a strict nested `anyOf`: `kind: search` carries questions only; `kind: finalize` carries all
  final decisions and no Search field. Use the provider-supported `anyOf` plus `const`, not unsupported
  `oneOf` or a discriminator. Render one compact Search rule whenever Search is allowed. Never
  normalize a mixed response silently.
- Lifecycle: prompt v18/protocol v16 supersede v17/v15 on the selected State-only path. The flat
  provider schema/parser are retired; the internal defensive exclusivity validator remains. No
  migration, compatibility writer, feature flag, memory primitive, verifier or second model is
  added. Historical receipts and all frozen benchmark cases remain immutable.
- Proof: the real provider-free PostgreSQL assay executes Search, adds the hidden authoritative
  Evidence to the second turn and finalizes correct State with `(calls=2, searches=1, repairs=0)`.
  Focused provider/compiler/runtime gates, all 28 frozen cases, refreshed zero-call preflights,
  Ruff, strict mypy and the complete 936-test suite pass. The first live assay was rejected before
  reasoning because the provider requires `type: string` beside each `kind.const`; the exact fix and
  durable assay error receipt pass 21 focused tests. The clean live retry completes Search and
  finalization with real Retrieval, two calls and zero repair. Its sparse `NO_CHANGE` is accepted by
  separate immutable adjudication because the prerequisite was already satisfied and had no active
  predecessor to close. Two further clean live repetitions finalize grounded State. The focused root
  therefore passes 3/3 accepted actual Search continuations with six calls, three Searches and zero
  repair or protocol correction. The fresh ten-case gate then passes 8/10 exact and 10/10 under the
  same two frozen equivalence rules from v1, with CS07 exact and zero provider/schema failure. The
  subsequent 100-signal width-20 gate reaches exact cursor 101 with six successful calls, zero
  semantic failures, zero State/Investigation noise, zero repair and no quality stop. The
  500-signal width-20 gate is authorized; cutover and larger claims remain conditional.
- Scale result: the fresh 500-signal run completed exact cursor 501 with 32/32 successful calls,
  three Search continuations, one useful long-plan State entry and one correctly open Investigation.
  It nevertheless missed the frozen architecture-migration fact and admitted then revised one
  operational-noise public-status lineage. Reject semantic promotion and preserve all artifacts.
  Per the user's stop rule, make no repair or rerun from this result; any next intervention requires
  a new explicit decision rather than extending this Search transport repair.

## DEC-20260827-184 — Reject neighborhood splitting after isolated State-admission failure

- Status: live diagnosis complete; semantic admission remains blocked.
- Context: the 500-signal run missed one explicit architecture migration proposal and instead
  promoted a narrow Corporate newsroom Project status from the same 20-record batch. All exact
  Source Descriptors were present, so the proposed diagnosis was that many heterogeneous semantic
  decisions competed for model attention.
- Decision: freeze the exact 18-Evidence model-visible request and compare the proposal alone,
  newsroom status alone, their pair and the full batch five times each. Implement Object-connected
  reconciliation only if both isolated roots pass while mixed context fails. Do not change the
  prompt or runtime before that gate.
- Result: the gate rejected the hypothesis. On committed revision `aef99ec`, the proposal failed
  5/5 alone, the newsroom negative failed 5/5 alone, the pair failed 5/5 and the full batch passed
  only 1/5. All 20 calls were schema-valid and received the complete exact Source Descriptor set.
  The conditional reverse and Object-connected stages therefore did not run.
- Lifecycle: add only the frozen fixture, assay/scorer, focused tests and immutable receipt. Modify
  no prompt, runtime, retrieval, State, Investigation, schema, migration, selector or persistence
  path. Add no authority enum, verifier, second model or memory primitive. Supersede only the
  context-competition diagnosis; preserve every prior run and decision.
- Next gate: calibrate the existing semantic contract on the exact distinction between a durable
  proposed company artifact and a source-local status, then repeat this bounded assay. Do not run a
  larger scale gate until both isolated roots and the natural mixed batch are repeatable.

## DEC-20260828-185 — Define State admission by institutional event without upgrading embedded claims

- Status: implemented; bounded State-admission gate live-qualified.
- Context: prompt v18 rejected an authoritative architecture proposal 5/5 and promoted a routine
  newsroom status 5/5 even when each appeared alone. Source Descriptors were complete, so neither
  missing authority data nor batch competition explained the error. The prompt treated words such
  as `complete` as stronger than proposal modality and did not explicitly separate the existence of
  a durable company artifact from whether its embedded proposal was adopted.
- Decision: keep the existing State, Evidence, Investigation, Search, Retrieval and reconciliation
  architecture. Teach the selected prompt one distinction: first identify the institutional event,
  then preserve the embedded claim's modality. A filed proposal, approved plan, executed agreement
  or governing transition may be durable current State; a publication, report or comment normally
  proves only that reporting event. Record existence alone still does not bypass the existing
  consequential-admission test. Add only frozen cases and condition selection needed to prove this
  boundary; add no duplicated authority classification or neighborhood runtime split.
- Proof: prompt v19 passes proposal alone, newsroom alone and their pair at 20/20 each on unchanged
  prompt digests, 60/60 total. The wider institutional-neighbor gate passes 18/22 under its raw
  lexical scorer. Versioned read-only adjudication accepts three correct equivalents and classifies
  the remaining call as a safe Search deferral with no semantic mutation. There were zero wrong
  State writes across 22 attempts. A new exact Slack continuation surface passes the actual two-turn
  PostgreSQL Search path provider-free; its live execution instead finalized the Slack Evidence as
  `NO_CHANGE` directly, which proves the required final accounting without an unnecessary Search.
  The untouched natural 18-Evidence mixed batch then passes 5/5 with only the proposal admitted,
  exact proposal basis, preserved modality, newsroom `NO_CHANGE`, complete Source coverage and zero
  Search or Investigation.
- Lifecycle: v19 supersedes v18 only as the active State-only prompt; protocol v16 and every runtime
  and persistence contract remain current. Preserve all older benchmark versions and raw receipts.
  Do not change the prompt again from these results. The fresh 500-signal evaluation confirms the
  admission decision at scale—proposal and long plan only, no public-status noise—but rejects full
  scale promotion because the final Search result conflicted at the reconciliation projection
  boundary and no unresolved-dependency Investigation opened. Repair those separate existing
  boundaries without reopening this prompt decision; cutover, deployment and production remain
  blocked.

## DEC-20260828-186 — Treat repeated Evidence as one fact and Search progress as new candidate content

- Status: implemented; provider-free proof passes and live execution crosses the repaired boundary,
  but live finalization remains unqualified after a second-call transport timeout. The independent
  long-plan gate proves Investigation opening, not repeatable target selectivity.
- Context: prompt v19's 500-signal run safely requested Search for an unverified Vendor blocker.
  Retrieval returned the exact already-visible trigger Evidence with a broader authorized Object
  binding set. Compact Search accepted the expansion, while reconciliation projection required
  strict whole-record equality and failed before turn two. The same result also counted as one new
  authoritative candidate although it introduced no new Evidence content.
- Decision: use one canonical repeated-Evidence merge rule at every current semantic boundary.
  Immutable content, Source, revision and recording-time conflicts fail closed; visible Object
  bindings may expand by deterministic union. Preserve a true binding expansion in the Search delta
  because it grants action-local Object authority, but define `new_result_count` and candidate
  progress from Evidence handles not already visible before Search. The cumulative candidate sets
  still retain every returned handle. Do not change prompt v19, Search selection, Retrieval ranking,
  reconciliation semantics or persistence.
- Investigation gate: independently freeze the exact CompanyYear long-plan record and require the
  existing compiler to accept one sparse draft-plan State entry plus one focused unresolved
  Vendor-readiness Investigation. Do not turn this into a new Investigation policy, datatype or
  runtime path.
- Lifecycle: add the shared merge helper, exact PostgreSQL repeated-Evidence scenario, exact
  long-plan assay, focused tests and versioned receipts. Modify Search compaction and
  belief-reconciliation request projection to reuse the helper. Supersede only their incompatible
  local duplicate rules and five stale current-byte preflight references. Retire and delete nothing.
  Preserve protocol v16, prompt v19, State/Investigation schemas and stores, migrations, selectors,
  all historical artifacts and the retained failed database. No compatibility path or feature flag
  is introduced.
- Proof boundary: the provider-free Search scenario completes two turns with one real PostgreSQL
  Search, zero new results, terminal `NO_CHANGE`, no canonical write and exact replay. The exact
  long-plan output compiles State plus Investigation. Focused checks pass; in the one complete suite,
  every unchanged partition passed and the exact six stale-gate failures pass after five zero-call
  preflight refreshes plus a base-proven prompt ceiling correction. On clean live bytes, turn one
  searched, the same Evidence crossed reconciliation with expanded bindings and zero new results,
  and turn two was invoked; that call timed out at 240 seconds. Preserve the failed receipt and do
  not retry or repair this lane. Three subsequent exact long-plan calls each compiled correct sparse
  State and at least one consequential Investigation. Only one included the frozen Vendor-acceptance
  target, while two prioritized a real dependency-date conflict and one opened three issues. Keep the
  raw gate failed; do not broaden the scorer or alter Investigation semantics from this run. Live
  Search-to-finalization repeatability, Investigation selectivity, another 500-signal run, cutover,
  deployment and production remain unproved.

## DEC-20260828-187 — Accept a 3,000-signal diagnostic scale run without reopening architecture

- Status: executed and preserved; scale mechanics pass, full semantic promotion remains blocked.
- Context: after declaring the current architecture a sensible stopping point, the user explicitly
  requested a 3,000-signal test. The prior 500-signal failure database and focused live receipts must
  remain immutable, and the known Investigation-selectivity result does not justify changing prompt
  v19 before observing natural scale behavior.
- Decision: run exactly 3,000 fresh open-corpus signals in width-20 batches on clean commit `94990c1`
  with the existing State-only reconciliation adapter, Search, timeout, durable retry, quality gate
  and frozen prompt/scorer. Use a new database and artifact bundle. Make no mid-run repair and do not
  reinterpret the intentional corpus cap as full-corpus completion.
- Result: exact cursor 3001, 150/150 batches, 21/21 reconciliation scopes, 178/178 semantic runs,
  185/187 successful physical calls, two durably recovered timeouts, nine Searches, zero semantic
  repairs, zero terminal failure and no quality stop. All five State-aware checkpoints and cited
  questions pass. Final State is 35 active lineages from 2,958 unique Evidence rows, with zero high-
  churn lineage and no weak public-status basis. The former repeated-Evidence failure does not recur.
- Semantic limit: the three long documents form useful State, but no Investigation opens. Accept the
  run as 3,000-signal mechanical/Search/State qualification only. Do not claim Investigation
  reliability, post-1,000 question coverage, deployment or production. Retain prompt v19 and every
  persistence contract unchanged; any Investigation change requires a separate reviewed decision.
- Lifecycle: add only the fresh database/export/dump, raw events/model calls, immutable receipt,
  generated analysis and semantic report; modify current records. Supersede, retire and delete
  nothing. Preserve all prior failures, receipts, databases, prompts, schemas, migrations and
  selectors. No compatibility path or feature flag is introduced.

## DEC-20260828-188 — Assess Investigation admission in every eligible Assimilation finalization

- Status: implemented and live-reachable; exact priority repeatability failed the focused gate, so
  wider qualification stopped.
- Context: the isolated long-plan assay opened an Investigation 3/3, while the natural 3,000-signal
  run formed State from the same three long documents and opened zero. Trusted runtime inspection
  showed a capability mismatch: the isolated assay had no Search rounds left, while normal
  CompanyYear withheld `OPEN_INVESTIGATION` whenever Search remained unused. The natural model calls
  therefore had no legal opening operation.
- Decision: issue Search and Investigation-opening capability together in eligible State-only
  reconciliation. Search remains an exclusive response phase. Every finalization that can open must
  return one transient `open`, `covered_existing` or `none` assessment; trusted compilation rejects
  missing or contradictory accounting and coverage of an unissued Investigation. The prompt asks
  for the smallest highest-consequence unknown only after State reconciliation. Keep the existing
  Investigation call, store, activation, lifecycle and budgets.
- Lifecycle: add one transient public contract, one frozen 13-case benchmark/runner and immutable
  receipts; modify the selected provider schema/parser/prompt, compiler validation, runtime tool
  issuance, public snapshot, focused fixtures and current records. Supersede the rule that opening
  is unavailable until Search has been used. Preserve Search exclusivity, all persistence schemas,
  migrations, State and Investigation rows, old receipts/databases, selectors and zero-budget
  controls. Delete nothing and introduce no flag, dual path, second model or new memory primitive.
- Proof boundary: provider-free output passes 13/13 exact positive/negative cases, focused runtime
  proves Search plus opening are simultaneously offered, and six prompt-sensitive preflights pass
  with zero calls. Full mypy, architecture, contracts, I0-I10 and all 966 repository tests pass.
  The global format wrapper reports only 11 untouched baseline files under the installed Ruff
  version; lint and changed-file formatting pass. That provider-free proof did not establish live
  semantic repeatability, lifecycle resolution at scale, cutover, deployment or production.
- Live result: the clean positive gate returned 30/30 schema-valid responses. Twenty-nine finalized;
  every finalization opened exactly one Investigation and formed correct durable State, while one
  selected Search. Read-only semantic adjudication accepts the required Vendor-acceptance target in
  25/30 calls, four supported dependency-date alternatives and one incomplete Search. The raw gate
  remains failed. Do not run negative, lifecycle or scale qualification and do not repair the prompt,
  scorer, schema or runtime from this execution.

## DEC-20260828-189 — Rank investigative attention causally and version semantic scoring

- Status: implemented and focused-live qualified; natural 10,000-signal diagnostic pending.
- Context: prompt v20 opened exactly one Investigation in every live finalization, but selected the
  upstream Vendor-acceptance gate in 25/30 calls, a supported downstream schedule conflict in four,
  and Search in one. The unchanged ten-case negative gate then opened zero Investigations in 10/10;
  its raw 8/10 arose because v1 incorrectly required State `NO_CHANGE` even when authoritative
  Evidence established a resolved outcome or absent dependency.
- Decision: preserve v1 bytes and receipts. V2 separates `PREFERRED`, `VALID_SECONDARY`, `INVALID`
  and incomplete Search; it uses normalized semantic components and permits State writes alongside
  `none`/`covered_existing`. Prompt v21 ranks direct gating power before expected consequence,
  urgency, concrete resolvability and specificity, prefers upstream gates over downstream
  coordination, and requires the existing assessment `reason` to compare the strongest alternative.
  Add no field, protocol, verifier or second call.
- Lifecycle: add v2 benchmark/scorer tests and versioned receipts; modify only prompt prose/version,
  the focused evaluation runner, prompt-sensitive preflight references and current records. Preserve
  State, Evidence, Search/finalization protocol, Investigation storage/lifecycle, Learning,
  PostgreSQL, signal types, v1 artifacts and every historical database. Delete nothing.
- Proof boundary: v2 reference passes 13/13, focused provider/runtime/evaluator tests pass, and six
  refreshed zero-call guards pass. The clean positive v2 gate is semantically preferred 30/30 after
  read-only adjudication of two evaluator-boundary misses; the negative gate is raw 10/10 with zero
  false openings. Natural-batch selectivity, lifecycle, scale, deployment and production remain
  unproved.

## DEC-20260828-190 — Make rolling semantic quality advisory for the forced-completion diagnostic

- Status: implemented, provider-free tested and exercised through the exact 10,000-signal boundary.
- Context: the user requires the authorized width-20 run to reach exactly 10,000 signals even if
  semantic quality or repair is poor. Live corpus execution already counts terminal semantic
  failures and continues, but rolling canary-quality assessment can otherwise stop a run early.
- Decision: add one explicit `enforce_quality_stops` execution control and expose it only as
  `--quality-advisory-only` in the evaluation runner. Continue recording the same batch observations
  and post-run assessment. Preserve the rendered-prompt character limit as a hard operational safety
  bound, but make its existing value explicit per run. The failed attempt peaked at 94,160 characters;
  use a recorded 200,000-character bound for the fresh diagnostic. Advisory quality remains opt-in.
- Lifecycle: modify the corpus execution configuration, runner and one focused test. Add no table,
  migration, semantic contract, prompt, provider behavior or production wiring. Supersede and delete
  nothing. The control is durable run provenance rather than a temporary compatibility path.
- Proof boundary: a deliberately failing quality policy stops enforced mode at ordinal 41, while
  advisory mode processes all 100 requested records with no `quality_stop`; semantic failures are
  permitted by the already-existing live continuation policy. Focused pytest, Ruff and strict mypy
  pass. The fresh live diagnostic then reached `next_ordinal=10001` with no quality stop. It did not
  pass later semantic checkpoints and therefore does not authorize promotion.

## DEC-20260828-191 — Issue deterministic handles for State targets outside canonical exposure

- Status: implemented, focused-tested and live-proven through 10,000 fresh signals.
- Context: the first forced-completion attempt preserved 3,383 ingested signals, 210 physical calls
  and exact cursor 3,384 before historical-State selection raised `KeyError` for a current State
  target omitted from the bounded canonical exposure. State loading and later turn construction
  already support these authorized targets; only history-query handle lookup assumed membership.
- Decision: when a direct State target is absent from canonical exposure, derive its Object handle
  from the same tenant, frozen Retrieval snapshot and Object ID used by every later State projection.
  Preserve exposure budgets and do not widen Retrieval or State.
- Lifecycle: modify one lookup and add one focused PostgreSQL regression. Add no schema, migration,
  prompt, provider field, compatibility path or production flag. Preserve the failed database,
  export, dump, model calls, events and failure receipt unchanged. Start the final 10,000-signal run
  fresh on one clean runtime digest rather than rewriting provenance or mixing runtime versions.
- Proof boundary: the regression creates current State, removes that Object from canonical exposure,
  and proves history selection returns safely. The adjacent full history/replay test, Ruff and strict
  mypy pass. The fresh run crossed the earlier ordinal-3,383 failure boundary and reached exact
  cursor 10,001 without recurrence. This proves the runtime repair, not semantic quality.

## DEC-20260828-192 — Make semantic commitments explicit at existing boundaries

- Status: implemented and focused-live qualified; the fresh mixed 500-signal scale gate rejected
  semantic promotion, and cutover/production remain blocked.
- Context: the completed 10,000-signal run proved the execution spine but exposed contradictory
  cross-source authority expectations, one enterprise-pipeline statement written onto an
  architecture-migration lineage, zero Investigation resolutions, one exact-Object State miss in
  question selection, one answer that pursued unasked platform names, and an evaluator that could
  accept correct words on the wrong lineage.
- Decision: preserve the current architecture. Require the existing reconciliation output to name
  the topic for both new and existing beliefs; current provider output must echo the issued topic
  before an existing handle can compile. Add compact cross-source aggregation and overall-lifecycle
  guidance. Rank exact canonical names and aliases before lexical State candidates. Clarify that
  answers must return supported requested facts without inventing optional prerequisites. Add a
  separate versioned, dimension-aware deterministic adjudicator and a frozen five-case authority
  assay. Do not add a memory primitive, global ontology, semantic verifier, second model or
  persistence schema.
- Lifecycle: prompt v25/protocol v21 and answering prompt v32 supersede v21/v17 and v31 for current
  execution. Historical receipts remain readable through a nullable model field, but the current
  provider schema and compiler reject omission. Historical assay adapters may restore only a topic
  already issued in their immutable request; they cannot create authority. Semantic authority scorer
  v4 and consequential scorer v2 supersede only their respective current evaluation decisions while
  preserving every raw result. No database table, migration or persisted State, Evidence,
  Investigation, Search or Learning contract changes. No historical receipt or 10,000-signal
  artifact is modified or deleted.
- Proof boundary: the frozen independent-source synthesis gate passes 5/5 by versioned semantic
  adjudication; the exact-context root gate passes E007/E012/E014/E018 in 12/12 live repetitions;
  two questions pass against an isolated clone of the retained 10,000-signal PostgreSQL State, using
  real Retrieval with no Search continuation required; CS08 resolves correctly in 3/3 semantic
  repetitions and the final CS09 rejection gate passes 5/5. Focused provider-free gates, current-byte
  zero-call preflights and the final complete repository suite pass. This proves the narrow repaired
  behaviors on committed bytes. It does not prove another mixed 500/3,000/10,000-signal run,
  Search-continuation quality, deployment, production operation or cutover.

## DEC-20260828-193 — Reject prompt-v25 scale promotion without redesigning State

- Status: accepted from the fresh 500-signal width-20 run; no repair implemented.
- Context: the focused repair passed authority, belief-root, saved-State answer and Investigation
  disposition gates. The authorized mixed run then reached exact cursor 501 with two passing
  State-aware checkpoints and one successful Search continuation. It also ended with 15 active State
  entries, nine open Investigations and two terminal Assimilation batches.
- Decision: reject semantic promotion. Treat prompt v25 as proof that authority qualification and
  topic routing improved, not as proof of conservative admission. Twelve active entries preserve
  qualified routine Project-status disagreement, and eight Investigations ask for governing status
  behind such disagreement. Do not add another authority enum, State representation, verifier,
  ontology or memory primitive. Preserve the database and every raw artifact and make no repair from
  this run.
- Lifecycle: add only the immutable 500-signal run bundle, its read-only semantic analysis and
  documentation. Modify no source, prompt, provider, contract, schema, migration, runtime,
  persistence or production selector. Retire or delete nothing.
- Proof boundary: execution reached `next_ordinal=501` in 32 successful provider calls; 493 unique
  Evidence rows and 1,960 exact bindings persisted; State-aware checkpoints passed 2/2; Search
  continued to a cited answer; and the intended mixed-batch Vendor acceptance Investigation opened.
  Promotion fails because two of 25 batches exhausted semantic repair, twelve of fifteen active
  beliefs are routine perspective summaries, and eight of nine open Investigations are routine
  status-ambiguity questions. This is not E040/E100, larger scale, deployment or production proof.

## DEC-20260828-194 — Preserve Investigation repair isolation through recombination

- Status: implemented, provider-free qualified and focused-live qualified.
- Context: in two prompt-v25 width-20 batches, trusted validation correctly froze valid State calls
  and scoped unresolved `it`/`its` failures to optional `open_investigation` calls. The live repair
  fragment nevertheless regenerated frozen State siblings. Recombination then produced duplicate
  Object targets, changed the apparent invalid scope from noncanonical Investigation work to
  canonical State and bypassed the existing exhausted-Investigation containment path.
- Decision: for a repair scope containing only unresolved-reference `open_investigation` calls,
  issue only `open_investigation`, require one same-tool replacement per invalid call and freeze
  `focus_objects` plus `seed_evidence_handles`; only question, materiality and resolution prose may
  change. If a provider still emits a forbidden tool, changes call count or changes frozen identity,
  retain the original invalid scope, reject only that optional Investigation with the existing
  typed receipt and finalize validated frozen siblings. Pure Investigation responses and invalid
  canonical work remain fail-closed.
- Lifecycle: modify only trusted runtime repair scope/recombination and direct tests; advance five
  immutable zero-call Learning preflights because `runtime.py` participates in their byte digests.
  Preserve prompt v25/protocol v21, provider contracts, State and Investigation schemas, every
  migration, one-repair limit, canonical atomicity, all historical receipts/databases and normal
  semantic behavior. Add no LLM call, persistence field, compatibility path, classifier, verifier
  or second model. Retire or delete nothing.
- Proof boundary: exact PostgreSQL regressions prove both successful prose-only repair and the live
  failure shape where a regenerated State call is rejected while the frozen State commits once and
  replay is exact. The complete runtime-loop module, Codex provider tests, strict mypy over 124
  source files, architecture, contracts and provider-free I0-I10 pass. One full pytest execution
  passed 978 tests and exposed only five expected stale runtime-digest guards; fresh versioned
  zero-call preflights then passed those five guards. The repository-wide Ruff-format gate remains
  independently red on eleven pre-existing files outside this repair. A later exact two-case canary
  passes on committed-clean `6e00716` in two of two capped `gpt-5.6-sol` medium calls: repair exposes
  and returns only `open_investigation`, each corrected Investigation opens, each frozen State
  commits once and replay is exact. This proves the narrow live repair boundary only; no
  consequence-based admission, 500-signal rerun, deployment or production claim follows.

## DEC-20260828-195 — Separate Learning discovery from falsification-first seed testing

- Status: implemented and provider-free qualified; live semantic qualification and activation are
  deferred.
- Context: the retained Learning v2 path proves one fixed connected cohort and one synthesized
  write, but it cannot cheaply discover several hypotheses from a changed-State frontier, test one
  candidate without unrelated competition, search specifically for counterexamples or preserve
  untested candidates across invocations. The completed 10,000-signal database can supply observed
  histories, but it does not itself prove the Learning loop.
- Decision: add one v3 Learning API with two stateless model stages. A single discovery call must
  partition every one of 3-64 observed frontier versions into at most four durable seeds or explicit
  dismissals. Test one queued seed independently with at most three hypothesis calls, two real
  bounded Searches and twelve observed trajectories. Require an exact support/counterexample/out-of-
  scope partition before one `NO_CANDIDATE`, existing Investigation or existing synthesized-State
  write. Reuse existing Retrieval, journals, Investigation store, shadow admission and Learning
  State writer; add no new semantic memory primitive, verifier, second model, embedding index or
  scheduler.
- Lifecycle: add migration 016's contract discriminator and seed queue, v3 contracts/runtime,
  provider methods, optional composition wiring, frozen benchmark, tests and versioned proof
  receipts. Supersede the v2 fixed-cohort/single-shot path only for new callers. Preserve v2 code,
  rows and receipts for historical replay/evaluation until every caller is inventoried. Retire or
  delete nothing now; TODO-20260828-054 owns live quality, retained-corpus shadowing, scheduling,
  activation and eventual v2 cleanup.
- Proof boundary: focused PostgreSQL gates exercise real Retrieval/Search continuation,
  `NO_CANDIDATE`, Investigation, synthesized State, queue progress and replay. Strict source mypy,
  Ruff, migration/provider/composition tests, the frozen 15-case contract-perfect benchmark and five
  refreshed zero-call legacy preflights pass. This proves the executable and trusted boundary, not
  live theory quality, large-corpus economics, scheduling, deployment or production operation.

## DEC-20260828-196 — Reject scientific Learning promotion after bounded live root qualification

- Status: executed and preserved; provider transport is repaired, semantic promotion remains
  blocked.
- Context: v3 passed provider-free but had no live semantic evidence. The first six-root live lane
  immediately showed that the root-level `anyOf` response schema was rejected by the current
  Responses transport. A flat strict object plus decision-shaped normalization repaired transport
  without changing semantic action authority. The first v1 semantic outputs then showed its
  one-episode `NO_CANDIDATE` and association cases contradicted the reviewer rule: consequential
  under-supported hypotheses correctly became Investigations, while positive cases lacked an
  unexposed comparison population.
- Decision: preserve v1 and every raw failure. Add benchmark v2 with assigned-owner controls and
  balanced disconfirming histories; do not change the Learning prompt. Run only SL02, SL04, SL05,
  SL07, SL08 and SL11 three times each, at medium reasoning with a 54-call hard cap, no retries and
  continue-on-failure receipts. Do not proceed to the retained 10,000-signal shadow or scheduling
  unless this root gate passes.
- Result: v2 completed in 21 physical calls. One-episode Investigation and the comparison-backed
  counterexample belief passed 3/3; new capacity-risk Investigation passed 2/3. SL04 consistently
  produced a narrow noncausal learned association instead of Investigation, and SL11 consistently
  revised the existing belief to incorporate the counterexample instead of returning no change;
  both are plausible equivalent outcomes needing versioned adjudication. SL08 failed materially:
  one response narrowed assigned-owner controls out of scope and learned without Search; two other
  responses expressed a valid comparison but were rejected because all controls were support and
  the contract demands a separate non-support role. One SL07 response also omitted exact supporting
  State-version IDs. The raw gate remains failed.
- Lifecycle: add a thin live runner, immutable v1/v2 preflights and receipts, benchmark v2 and direct
  tests. Modify only the strict v3 provider schema, decision-shaped transport normalization and
  Search-trajectory ordering; supersede no persisted contract or active selector. Preserve v1,
  migration 016, v2 historical Learning and every prior artifact. TODO-20260828-054 owns one focused
  comparative-role contract decision and repeatability gate. No prompt repair, retained-corpus
  shadow, scheduler, cutover, deployment or production activation is authorized by this result.

## DEC-20260828-197 — Version the comparative-role repair without redesigning Learning

- Status: accepted and implemented provider-free; live promotion remains blocked.
- Context: SL04 and SL08 showed that exclusive support/counterexample/out-of-scope buckets cannot
  represent an in-scope control that contributes to an association while testing its falsity. SL07
  separately showed that repeating exact State-version IDs is model bookkeeping, not judgment.
- Decision: scientific v4 keeps discovery, bounded Search/finalize, observed-State authority,
  Investigations, one synthesized write and replay unchanged. Terminal outputs assess every issued
  trajectory once as in/out of scope and assign overlapping basis/comparison/falsification-test/
  counterexample roles. Trusted code derives basis State-version IDs. The existing shadow admission
  gains only an explicit versioned falsification-test set, which may overlap basis; old v1/v2 digest
  and non-basis behavior remain unchanged. Prompt v2 forbids outcome-driven population narrowing and
  requires predictive or interpretive value. Benchmark v3 accepts SL04 Investigation as an
  alternative, requires SL08's fixture-specific Search, and freezes SL11 as material REVISE.
- Proof: 34 focused contract/runtime/admission/provider/evaluator/migration tests, Ruff, strict mypy,
  public-contract snapshot and one zero-call provider-free v3 preflight pass. No complete suite was
  run because no focused evidence indicated a wider regression; no live calls ran.
- Lifecycle: add migration 017, scientific v4/prompt v2, shadow-admission v3 fields, benchmark v3 and
  its preflight. Supersede exclusive trajectory buckets and model-authored State-version references
  only for new scientific calls. Preserve old Learning runtime behavior, migration 016, all rows,
  benchmarks and receipts. TODO-20260828-054 owns the bounded live rerun and every later gate.

## DEC-20260828-198 — Accept the balanced SL08 result through separate scorer adjudication

- Status: accepted for the focused SL08 live root; broader scientific Learning promotion remains
  deferred.
- Context: benchmark v3's alleged balanced continuation actually yielded wait rates of two-thirds
  without rollback ownership and one-third with ownership. The model correctly retained a weak
  association. Benchmark v4 adds one reversal to each group, making both rates two of four. Three
  live v4 repetitions then searched and returned falsified `NO_CANDIDATE`, but scorer v4 rejected
  them because it required two ordinary controls to carry the `falsification_test` role.
- Decision: preserve the raw 0/3 receipt and issue a separate zero-call adjudication. Scorer v5
  requires ordinary controls to be comparisons and the four genuine reversal episodes to be
  falsification tests. It accepts all three saved outputs exactly. Do not rerun the model merely to
  repair an evaluator false negative.
- Lifecycle: modify only the live evaluator rule and its focused regression; add benchmark v4,
  provider-free preflight v2 and one immutable adjudication. Runtime, prompt, schemas, persistence,
  migrations, selector and scheduler are unchanged by this correction. Preserve v1-v4 benchmarks,
  every raw live receipt and all historical rows. TODO-20260828-054 owns broader live qualification.
- Evidence: `artifacts/evaluation/scientific-learning-live-v4/runs/20260828T201012891962Z/receipt.json`
  (SHA-256 `44746b3ad127c8bff20fdfcc910efd35d32cff23c327648cc164581a0c26870f`)
  and its `semantic-adjudication-v1.json`.

## DEC-20260828-199 — Accept the bounded scientific Learning v4 live root gate

- Status: accepted for the six frozen live roots; activation and retained-corpus qualification are
  deferred.
- Context: after SL08's corrected balanced falsification case passed 3/3 by separate adjudication,
  the remaining five roots needed current-prompt repeatability evidence. They ran three times each
  under the existing no-retry, continue-on-failure protocol and 45-call cap.
- Decision: accept the bounded v4 root gate as 18/18: fifteen raw exact passes for SL02/04/05/07/11
  plus three preserved and separately adjudicated exact SL08 passes. This qualifies live theory
  testing for these frozen situations. It does not activate a scheduler or justify production
  selection, because retained company-State discovery and operating behavior remain untested.
- Lifecycle: add only the immutable five-root receipt and documentation. No runtime, prompt, schema,
  migration, benchmark, evaluator, database, selector or configuration changed. Preserve the v1-v4
  benchmarks, all failed and passing receipts, and the SL08 adjudication. TODO-20260828-054 owns the
  remaining optional ten-repetition and retained-10k shadow gates.
- Evidence: `artifacts/evaluation/scientific-learning-live-v4/runs/20260828T202315065977Z/receipt.json`,
  SHA-256 `b4a7d0af742adfd0ff60ca069600464c64da9ef6012b74b5d4706e977c76b502`.

## DEC-20260828-200 — Align discovery admission at twelve and accept the retained-10k shadow

- Status: accepted for one bounded retained-State frontier; scheduling and production activation
  remain deferred.
- Context: the first live retained-corpus discovery proposed four coherent hypotheses, but one seed
  referenced eighteen State versions. Trusted runtime correctly rejected it because downstream
  hypothesis context is capped at twelve trajectories. The typed seed contract and strict provider
  schema had nevertheless allowed all 32 frontier members, making a schema-valid response invalid
  at the next trusted boundary.
- Decision: enforce the existing twelve-version seed limit in `LearningSeedProposal`, the strict
  provider schema and one explicit prompt-v5 instruction. Do not add repair calls, truncate model
  selections silently, reduce the 32-entry discovery frontier or redesign Learning. Preserve the
  rejected response as evidence. Accept the subsequent clone-local shadow: exact 32-entry discovery,
  one conservative `NO_CANDIDATE`, one resolvable Investigation, zero synthesized State and exact
  zero-call replay.
- Lifecycle: add one retained-shadow runner, focused test, versioned preflights and receipts; modify
  the current discovery contract/prompt/provider schema and public snapshot. Prompt v5 supersedes v4
  only for new discovery calls. No table, migration, writer, Investigation type, Retrieval path,
  scheduler or selector changes. Preserve the sealed 10k source bundle and every failed/passing
  receipt. Disposable clones are dropped after receipt capture and can be reconstructed from the
  unchanged source dump.
- Evidence: `artifacts/evaluation/scientific-learning-retained-10k-shadow-v1/runs/20260828T203602712599Z/receipt.json`,
  SHA-256 `329044bc6dd3c9e1f5487e358a7b4d4af50c2535fed5f8b73a32e7f70d0cb79b`.

## DEC-20260828-201 — Make State composition canonical and legacy Memory explicit

- Status: implemented on the consolidated review branch; production activation remains deferred.
- Context: the clean accepted runtime contained the current State, Investigation, Search and answer
  components, but its only application composition root still passed `None` for normal write
  capabilities. That caused both workers to inherit their historical `{SEARCH, MEMORY_EDIT}`
  defaults and a generic prompt/protocol unless every caller remembered the current override. The
  accepted scientific Learning v4 implementation and receipts also existed only as dirty files in
  an older worktree.
- Decision: preserve the scientific work on `codex/archive-scientific-learning-v4` before bringing
  it into `codex/fyralis-v1-consolidated`. Make `{SEARCH, OBJECT_STATE}` plus prompt v25/protocol v21
  the application and CompanyYear defaults. Forward Learning v2 and scientific Learning v4 models
  through CompanyYear, but compose neither unless explicitly supplied. Require historical runners
  that still test Proposition/Memory behavior to pass `{SEARCH, MEMORY_EDIT}` explicitly. Keep the
  accepted `ReconciliationSemanticModel` caller-selected for rich live belief reconciliation. Do
  not add a new memory primitive, scheduler, selector, compiler or compatibility abstraction.
- Lifecycle: add one consolidation manifest and exact shared-instance wiring tests; modify the two
  composition roots and only the historical callers exposed by the default change. Supersede only
  implicit legacy defaults. Preserve direct worker defaults for low-level compatibility, every
  migration, database, receipt, branch and worktree, and both Learning generations. Deliberately
  exclude the rejected two-stage semantic compiler. Delete nothing.
- Proof boundary: focused composition, CompanyYear, migration, provider, scientific Learning and
  historical-demo gates pass provider-free. Architecture and public contracts pass; strict mypy
  passes 126 source files. A complete 1,016-test execution passed 1,011 and failed only five stale
  Learning preflight digest guards. Five fresh versioned zero-call preflights passed and the exact
  five guards then passed 5/5; no source/test behavior changed after the complete execution.
  Repository formatting remains independently red on eleven pre-existing files. No live model
  call, external connector, deployment or production operation is authorized or implied.

## DEC-20260828-202 — Compose the frozen world oracle with a separate reliability matrix

- Status: implemented provider-free; the current matrix is intentionally red at repeatability.
- Context: the frozen 100-event world-model benchmark specifies semantic truth but did not execute
  workflow crash recovery, provider failure, alternate batch partitions, access counterfactuals or
  the real Learning loop. Expanding its gold files would mix immutable semantics with changing
  runtime reliability conditions.
- Decision: preserve `world_model_v1` byte-for-byte and add separately versioned
  `world_model_reliability_v1`. Its nine bounded cases execute the real PostgreSQL composition and
  retain a 17-surface coverage ledger. The Learning case seeds only the five public trajectories as
  Evidence-grounded observed State, invokes the connected Learning loop, requires one synthesized
  write and verifies call-free replay. Large tiers stay named and disabled; live providers remain a
  separately authorized gate.
- Failure policy: a failed executable case remains a result, not a skipped metric. The first matrix
  exposed fresh-run Evidence selection dependence on generated canonical IDs. Do not change the
  accepted shared fusion law inside an evaluation closeout. Preserve `WM-R009` as the prerequisite
  failure and treat `WM-R003`/`WM-R004` as confounded until TODO-20260828-056 explicitly versions
  and qualifies a stable fusion tie-break.
- Lifecycle: add the benchmark manifest, evaluator/runtime adapters, runners, tests and immutable
  receipts. Modify the world-model live preflight destination, restore the accepted 40,000-character
  CompanyYear bootstrap default and give the provider-free control a total textual tie-break.
  Export the existing Learning-trajectory and Object-State effect/builders through the public
  `semantic_loop` package so evaluation does not cross an internal component boundary; refresh the
  public snapshot without changing those schemas. Supersede no oracle, migration, selector or live
  gate. Delete nothing and preserve all failed receipts and historical assets.

## DEC-20260828-203 — Put stable domain semantics before opaque IDs in Retrieval fusion

- Status: implemented and provider-free qualified; optional vector-backend and live-model quality
  remain separate gates.
- Context: `WM-R009` proved that the same frozen world could select different bounded Evidence after
  independent ingestion because equal-score `integer-rrf-v3` fusion ended with generated canonical
  ID. `WM-R003` and `WM-R004` were consequently confounded.
- Decision: version shared fusion as `integer-rrf-v4`. Canonical Evidence candidates carry sequence
  plus immutable source identity; canonical Proposition candidates carry latest basis-Evidence
  sequence plus normalized meaning. Fusion orders those stable keys before using opaque ID as the
  final fallback. Preserve v3 explicitly in historical request-replay fixtures; do not rewrite old
  receipts, change IDs, add a migration or broaden access/hydration authority.
- Lifecycle: modify canonical SQL projection/order, fusion receipts/sort, the snapshot default,
  public contract and focused tests. Supersede v3 only for new runtime snapshots. Preserve schemas,
  migrations, optional vector-backend behavior, selectors, failed receipts and all historical
  artifacts. Delete nothing.
- Evidence: focused Retrieval/pathway tests pass; fresh-database `WM-R009` passed three consecutive
  qualification runs before unchanged `WM-R003` and `WM-R004` passed. The durable nine-case matrix
  at `artifacts/evaluation/world-model-reliability-v1/runs/20260829T011300Z/` is 9/9 green with zero
  external calls. Repository static/architecture/contracts, I0-I10 and the proportionally closed
  1,028-test gate pass within the provider-free boundary.

## DEC-20260828-204 — Reject semantic-compiler promotion after the repeated frozen-case gate

- Status: rejected for promotion; the 100-event canary, scale, deployment and production remain
  blocked.
- Context: the first 100-event live result mixed many semantic failures and left the smaller frozen
  compiler gate unexecuted. A new evaluation-only runner constructed the current one-stage requests,
  scored only owner/dimension/action topology, required two repetitions and enforced a hard 28-call
  no-retry ceiling.
- Decision: preserve the 10/28 raw result as a failed qualification. Do not weaken the frozen
  lifecycle or SUPPORT expectations and do not interpret dimension-label synonyms as the root
  failure: every failed case also had a substantive wrong lifecycle, wrong action or extra write.
  Stop before the conditional 100-event canary. Any retry requires changed committed bytes, a fresh
  zero-call preflight and new explicit live-call authorization.
- Lifecycle: add the runner, focused scorer tests, immutable preflight/live logs and versioned
  failure analysis. Modify only evaluation documentation and TODO authority. No runtime prompt,
  schema, migration, persistence, selector, deployment or production path changed. Preserve the
  frozen benchmark, raw failure and both unrelated pre-existing artifacts; delete nothing.
- Evidence: `artifacts/evaluation/semantic-compiler-live-v1/runs/20260828Tsemantic-compiler-61e5b14/`
  records 28/28 successful physical calls, 10 semantic passes and 18 semantic failures. The raw
  live receipt SHA-256 is `cd7489fe573c2a2908b003e3fba5fba056c82fb8fb64dc9a8163af9ee0be7ea5`.

## DEC-20260829-205 — Adjudicate the unreachable compiler gate and select declarative reconciliation

- Status: implemented and qualified provider-free; bounded live and production activation remain
  separate gates.
- Context: review of the exact committed transport proved that DEC-20260828-204 attributed fourteen
  failures to model semantics even though the provider made the expected outputs impossible. ADD
  omitted lifecycle and defaulted to continuous, ADD cardinality was one instead of sixteen, and
  SUPPORT was absent from both schema and parser. The typed preflight constructed ideal responses
  after that boundary. SC11 skipped trusted admission, while SC14 mixed closure with an unsettled
  question about an independently useful release-status belief.
- Decision: preserve DEC-20260828-204 and its raw receipt as historical evidence, but supersede its
  model-quality interpretation with versioned adjudication v2. Repair the imperative provider as a
  compatibility contract, version generic protocol v15 and State-only prompt v26/protocol v22, and
  make every ideal preflight round-trip through the exact strict schema and parser. Use the existing
  `ReconciliationSemanticModel` as the selected architecture: the model declares desired current
  beliefs and explicit removals; trusted code alone emits ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE. Expose
  that adapter as one explicit composition argument using the same provider for reconciliation and
  fallback, with no second call or dual-write.
- Policy: assessments belong to the assessed Object with speaker attribution; a measurement stays
  inside the condition it directly defines; and successful release closes a bounded readiness
  assessment while establishing an independently useful continuous release status. Freeze these in
  `semantic_reconciliation_v1` rather than editing `semantic_compiler_v1`.
- Determinism: byte-identical independent meaning compiles to SUPPORT; a visible duplicate or
  same-source-item lineage compiles to NO_CHANGE even if the model requests support. Changed meaning,
  new meaning and explicit ending compile to REVISE, ADD and CLOSE respectively. Trusted persistence
  retains its independent-source, access, identity and active-version rechecks.
- Lifecycle: add the declarative benchmark/evaluator/runner, strict-schema validator, versioned
  adjudication and opt-in composition test. Modify provider schema/parser, compiler and current
  protocol selectors. Supersede only the old score interpretation and typed-only preflight. Preserve
  database schema, migrations, State identity/history, old protocols, every failed receipt and the
  imperative path for compatibility. Retire that path only after active-caller migration, E100 and a
  bounded live gate. Defer production selection, scale, deployment and lifecycle backfill.
- Proof: exact transport/semantic/compiler controls pass all fourteen cases; focused provider,
  reconciliation, composition and PostgreSQL restart/replay gates pass; Ruff and strict mypy pass
  changed code. The complete repository run passed 1,010 tests and exposed only the public snapshot
  plus five zero-call preflight digest guards. A refreshed snapshot and versioned preflights
  v51/v49/v57 pass, and the exact eight closure tests pass. No live provider call ran in this phase.

## DEC-20260829-206 — Reject declarative reconciliation promotion after bounded live qualification

- Status: rejected for promotion; provider-free implementation remains preserved and selectable,
  while E100, production selection, deployment and scale remain blocked.
- Context: clean committed declarative bytes passed all fourteen exact schema/parser, semantic and
  compiler controls with zero calls. The authorized lane then completed exactly 28 no-retry
  `gpt-5.6-sol` medium calls. Transport passed every attempt, but the frozen raw scorer reported only
  8 semantic and 14 compiler passes.
- Adjudication: preserve the raw receipt and scorer unchanged. A separate zero-call adjudication
  binds their digests and corrects false negatives from byte-exact new-topic labels, rejection of
  visible predecessor basis that trusted compilation accepts, and a literal removal-reason word
  order. The corrected boundary is 24/28 company-meaning, 20/28 compiler-policy and 20/28 full-gate
  passes. The run still fails: SR01 omitted an existing-belief revision, SR02/SR06 selected episodic
  for a frozen continuous governing value, and SR14 returned no effect.
- Decision: stop before E100. Preserve the declarative adapter and deterministic compiler because
  they eliminate the former SUPPORT/REVISE and unchanged-extra-write failure classes. Do not
  activate the adapter or patch the prompt with fixture-specific examples. The next provider-free
  version must fix scorer pairing/basis semantics and remove or make non-overlapping the remaining
  model-visible lifecycle representation choice before any newly authorized repeat.
- Lifecycle: add only the immutable live receipt, call log, versioned adjudication and review report;
  modify current-position, plan, TODO, decision and reusable-learning records. Supersede no raw
  artifact or database contract. Preserve implementation, compatibility provider, migrations,
  historical scorers, failed receipts, branches, worktrees and the two unrelated untracked
  artifacts. Retire or delete nothing in this closeout. A fresh benchmark/scorer version and
  lifecycle-interface repair remain under TODO-20260825-049.
- Evidence: the source runtime digest is
  `344418ed881bfaad3daf95ac94e5b0e23276424216d10d5597c8071cbbbcb311`; the raw receipt SHA-256 is
  `cf9979fb466f73414798eb9c70cbdfe5c76443a9ad3990017d8f8b04b1a98e05`; adjudication and review are
  under `artifacts/evaluation/semantic-reconciliation-live-v1/runs/20260829Tsemantic-reconciliation-47833d0/`.

## DEC-20260829-207 — Make declarative Object State lifecycle-neutral without rewriting storage

- 2026-09-03 amendment: DEC-20260903-261 supersedes only this decision's aggregate sixteen-entry
  reader bound. The historical decision and proof below remain a record of that implementation.
- Status: implemented and qualified provider-free; bounded live qualification, selector activation,
  E100, deployment and physical cleanup remain deferred.
- Context: the failed v1 live gate showed that asking the model to predict `continuous` versus
  `episodic` created a representation choice that was neither necessary for stable belief identity
  nor reliable in practice. Both kinds of belief can revise while current or close when they stop
  being useful current truth. The actual semantic decision is whether one issued stable question
  still exists and, if so, what its current answer is.
- Decision: remove lifecycle from the declarative reconciliation prompt, payload, generated strict
  schema, parser and v2 behavior score. New beliefs provide a stable question and current answer;
  existing beliefs provide their issued handle and current answer, while trusted code derives the
  stable question from the predecessor. ADD uses the historical continuous storage default solely
  as physical compatibility metadata. REVISE, SUPPORT, CLOSE and NO_CHANGE remain deterministic.
- Referenced closure: replace lifecycle-filtered selection with active-entry selection whose exact
  grounded Object IDs intersect the directly touched Objects. Preserve access/snapshot filtering,
  close-only scope, predecessor identity and write-transaction grounding rechecks. Fail closed when
  more than sixteen visible referenced entries would exceed the operation bound. Historical
  continuous and episodic entries must behave identically under this authority.
- Benchmark: preserve `semantic_reconciliation_v1` and every raw receipt. Add v2, which scores new
  stable-question meaning rather than exact orientation spelling, accepts only visible Evidence
  basis, and scores actual ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE behavior without lifecycle labels.
  Transport reachability, semantic meaning and deterministic compilation remain separate gates.
- Compatibility and cleanup: preserve migration 014, lifecycle columns/enums, historical values,
  digests, imperative provider contract, public State-add surface, Learning authority and every old
  artifact. Add no schema, migration, dual read/write, ontology, second model or global belief
  registry. The imperative path and physical lifecycle metadata may be retired only after a perfect
  separately authorized live v2 gate, selector promotion, E100 and a complete consumer scan.
- Proof: v2 passes all fourteen ideal cases through the exact strict schema/parser, semantic scorer
  and compiler. Focused provider/compiler tests, direct and cross-owner closure for both historical
  labels, the sixteen-entry PostgreSQL fail-closed bound, access, restart/replay, one-call
  composition and synthesized Learning add/revise/close all pass. Ruff and strict mypy pass. The
  complete repository suite found only the expected public snapshot plus five zero-call Learning
  preflight digest guards; new snapshot and versioned preflights v52/v50/v58 close those six. No
  provider call ran.

## DEC-20260829-208 — Reject lifecycle-neutral live promotion on corroboration inconsistency

- Status: bounded live v2 completed and preserved; E100, selector activation, deployment and scale
  remain blocked.
- Authority: the user authorized the frozen v2 lane after the committed-clean preflight. Execution
  was limited to fourteen cases, two repetitions, `gpt-5.6-sol` medium, 28 physical calls, no
  retries and no conditional E100 unless every attempt passed.
- Raw result: all 28 calls completed with strict transport success and no provider/protocol error.
  The immutable scorer records 16/28 semantic and 24/28 compiler passes, so the gate failed and E100
  did not run.
- Adjudication: preserve the raw scorer. A digest-bound zero-call adjudication corrects eight
  lexical false negatives where stable-question or closure-reason wording preserved the required
  semantics. It also records that SR14's required governing release-status ADD from
  `press_room.article.body` contradicts the active prompt's newsroom epistemic ceiling; both
  responses correctly closed the readiness assessment and refused that ADD. Corrected company
  meaning is 28/28 and operational behavior is 26/28, still a failed gate.
- Genuine failures: SR07 repetition one rewrote an unchanged current answer with reporter
  attribution and compiled to REVISE instead of SUPPORT. SR13 repetition two returned NO_CHANGE
  instead of the required restricted SUPPORT. Each identical case also passed once, proving
  independent corroboration remains nondeterministic even though current company truth remained
  correct.
- Conclusion: the lifecycle-neutral repair solved the repeated continuous/episodic representation
  defect and stabilized all ADD/REVISE/CLOSE families. Do not promote on 26/28. The next work is a
  provider-free clarification of optional-versus-required support, structural prevention of
  reporter-only revisions, semantic scorer versioning and correction of the press-room fixture.
  Any repeat requires changed committed bytes, a new clean preflight and a fresh explicit call cap.
- Evidence: source commit `1fab8e84cf000cfa67f133bb10965684fff756b4`, runtime digest
  `e68cbea01cb9c76b1c4525105c5393960a7bc0024fcd5529e68f0df5de160cd9`, raw receipt SHA-256
  `c2df38f239ebb50331977a87fab0584c97ff7b09dc122ff6c5c8befbd5f26ae8`, call-log SHA-256
  `5c218d5040cbd0c482736852b5c0057196eb374e9511dfe1eb420dc5050905b1` and adjudication SHA-256
  `2de29e3afd02fcdd47e8f87c6d2ffa2d7bd80a574528e006aabe9d18086cc296`.

## DEC-20260829-209 — Represent unchanged existing answers as null at the provider boundary

- Status: implemented and qualified provider-free; bounded live v3 completed and is recorded by
  DEC-20260829-210.
- Context: v2 correctly removed lifecycle prediction but still asked the provider to emit a full
  desired answer for both changed and unchanged beliefs. That made a reporter-only paraphrase
  structurally indistinguishable from an actual answer change and left independent corroboration
  free to vary between REVISE, SUPPORT and NO_CHANGE.
- Decision: an existing belief returns `current_answer: null` only when its answer is unchanged.
  Trusted parsing restores the exact issued predecessor bytes. An existing non-null answer is an
  actual replacement; a new belief requires a non-null answer. Trusted compilation continues to
  derive SUPPORT versus NO_CHANGE from existing source-lineage and materiality rules. Restricted
  independent corroboration is required SUPPORT, not optional NO_CHANGE.
- Benchmark: preserve v1, v2 and every live receipt. Freeze v3 with the same fourteen company
  scenarios, the null-unchanged wire contract, combined question-plus-answer identity scoring,
  wording-independent closure ending semantics and an SR14 expectation aligned with the active
  newsroom epistemic ceiling.
- Lifecycle: add benchmark/scorer v3 and new immutable provider-free receipts; modify the prompt,
  strict schema, parser, qualification runner, tests and prompt/protocol versions. Supersede v2 as
  the current qualification contract and retire reporter-only paraphrase as an unchanged-answer
  representation. Preserve typed State models, deterministic compiler, migrations, lifecycle
  storage, selectors, Learning authority, v1/v2 bytes and all raw/adjudicated evidence. Delete
  nothing. E100, activation, scale, deployment and physical cleanup remain deferred.
- Proof: 56 focused contract/scorer tests and the broader PostgreSQL/replay/composition/Learning
  integration gate pass. The complete repository suite found only five expected frozen Learning
  preflight digests; versioned zero-call v53/v51/v59 receipts close those exact guards. Changed-file
  Ruff and strict mypy pass. The detached clean-commit gate at
  `ccaa2ae7c930db4a4c5804eb918c726e8f6bc9e5` records 14/14 transport, semantic and compiler
  passes, runtime digest `7d7198fdb625fd268b1ee35eb173af1a3289046214c6370f172f236c6b2ce2eb`,
  receipt SHA-256 `ee1b742f74b18d312a49e8489d0c8f3b0d9f2ffe8e036335967824eb62e7b186`
  and prompt-log SHA-256 `4a984c6b329ca962253a88a373ca4ff056572c6fe1a06238e9d4c62a03687444`.
  No provider call ran.

## DEC-20260829-210 — Reject v3 live promotion despite fixing target corroboration

- Status: bounded live v3 completed and preserved; E100, selector activation, scale, deployment and
  physical cleanup remain blocked.
- Authority: the user authorized the next stated frozen v3 gate. Execution used clean source commit
  `ca29341149e0aa81907c3fe62e0783d63ec8c2cd`, `gpt-5.6-sol` medium, fourteen cases, two
  repetitions, an exact 28-call cap and no retries. It did not authorize E100 or any production
  mutation.
- Raw result: transport and strict parsing passed 28/28. The immutable scorer records 20/28
  semantic and 22/28 compiler passes, so the gate failed and E100 did not run.
- Target result: SR07 ordinary support and SR13 restricted support passed all four attempts. Every
  raw response used `current_answer: null`, trusted parsing restored the predecessor and compilation
  produced SUPPORT. No target response paraphrased the answer, revised it or returned NO_CHANGE.
- Adjudication: two individual SR04/SR05 semantic misses are lexical false negatives. Both SR11
  attempts correctly combined independent SUPPORT for the still-enacted rule with CLOSE for the
  completed review; v3 policy requires that support while its frozen topology expected only CLOSE.
  Corrected company meaning is 26/28 and operational behavior is 24/28, still failed.
- Genuine failures: both SR01 attempts collapsed an issued execution-status revision and a new
  Legal dependency into one new belief. Both SR14 attempts returned NO_CHANGE instead of closing
  the exact readiness assessment issued under `referenced_close_only`, leaving stale State active.
- Lifecycle: add only the raw receipt, complete model-call log, digest-bound zero-call adjudication,
  review and closeout records. Preserve every prompt, schema, response, benchmark, previous run,
  migration, selector and unrelated artifact. Modify no runtime or scorer and delete nothing. A
  later repair must be provider-free and any repeat requires changed committed bytes, clean
  preflight and fresh explicit authority.
- Evidence: runtime digest
  `7d7198fdb625fd268b1ee35eb173af1a3289046214c6370f172f236c6b2ce2eb`, preflight SHA-256
  `ee1b742f74b18d312a49e8489d0c8f3b0d9f2ffe8e036335967824eb62e7b186`, raw receipt SHA-256
  `6f1b7654d6618d6d763f70db8d9fb2c4cf54ac114e8886bf600c00926cbd3d12`, model-call-log
  SHA-256 `9c7895f379c9676c03049102fa6a8b420fe9e8a7fb798fcb86f85ae7de64d7f0` and adjudication
  SHA-256 `cb259caaf846b3a474054f6dbb150fa8e661e18d5d0fd86b135975205059dc03`.

## DEC-20260829-211 — Require one explicit decision for every issued stable question

- Status: implemented and qualified provider-free; no live call, selector change, E100, scale or
  production action was authorized.
- Context: v3 made unchanged answers structurally precise but still allowed sparse output. SR01
  returned one plausible new dependency while omitting the issued execution-status question, and
  SR14 omitted the exact referenced belief that needed closure. Both responses were schema-valid,
  so trusted code could not distinguish "unaffected" from "forgotten."
- Decision: every issued current belief must appear exactly once as `current`, `unaffected` or
  `remove`. `Current` represents a changed answer or useful independent support; `unaffected` has
  an exact null/empty shape and no typed State effect; removal represents an ended belief. New
  beliefs always use `current`. Trusted parsing rejects omissions, duplicates, wrong-owner moves,
  malformed unaffected rows and writes outside issued scope before deterministic compilation.
- Boundary: this is a provider-wire adapter, not a second State model or verifier. The parser drops
  unaffected decisions and constructs the existing `BeliefReconciliationOutput`. Typed State,
  compiler mechanics, PostgreSQL schemas, migrations, replay, selectors, Learning contracts and
  production composition remain unchanged.
- Benchmark: preserve v1-v3 and every raw receipt. Freeze v4 with the same fourteen scenarios,
  correct SR11's policy-required SUPPORT plus CLOSE topology, split SR04's reordered phrase
  fragments and version singular/plural matching for SR05. Do not rewrite the v3 scorer or
  adjudication.
- Lifecycle: add the v4 benchmark, total-decision schema/parser tests, qualification receipts and
  versioned zero-call Learning preflights. Modify the prompt, wire schema/parser, qualification
  adapter, scorer selection, prompt/protocol versions, compactness bound and closeout records.
  Supersede sparse output and v3 only for current qualification. Preserve all typed/storage
  contracts, migrations, historical benchmarks/receipts and unrelated artifacts. Delete nothing.
- Proof: 42 focused provider/scorer/qualification tests pass, followed by the adjacent
  State/runtime/composition/Learning integration gate. The one complete repository suite found only
  five expected byte-bound preflight mismatches and one 25,500-character compactness guard; new
  zero-call v55/v53/v61 receipts and the evidenced 27,000-character ceiling close exactly those six
  failures. V4 provider-free qualification passes 14/14 transport, 14/14 semantic and 14/14
  compiler cases with zero calls. Detached exact commit
  `7fa5342e4cff8862d2f60991204c0f2d590c1d7e` records `git_dirty=false`, runtime digest
  `b1e02d7df1433da83665241b101df6c27a49be497f96879fc0d446bbb9a1f399`, receipt SHA-256
  `0c67c1d889a837c92b2513df42cb93685a84b4846b1ca776ee1d6540a421fbe7` and prompt-log SHA-256
  `4a7f6cb28453353775d8863ea7589c6034b5799bf1341efcb68a93a1c4631849`.
- Next gate: obtain a fresh explicit 28-call cap for the frozen v4 lane. Require every attempt to
  pass before considering E100, selector activation, scale, deployment or physical lifecycle
  cleanup.

## DEC-20260829-212 — Reject v4 promotion while accepting total-decision repair

- Status: bounded live v4 completed and is preserved; E100, selector activation, scale, deployment
  and physical cleanup remain blocked.
- Authority: the user authorized the stated frozen v4 lane. Execution used clean source commit
  `ac05b89d014d195a6dd9b1bbc3fe5088bd26b27a`, `gpt-5.6-sol` medium, fourteen cases, two
  repetitions, an exact 28-call cap and no retries. It did not authorize E100 or production
  mutation.
- Raw result: all 28 calls passed strict transport and parsing. The immutable scorer records 20/28
  semantic and 26/28 compiler passes, so the gate failed and E100 did not run.
- Target result: total reconciliation worked mechanically. All twenty issued beliefs were decided
  exactly once with no omission, duplicate, wrong-owner move or protocol failure. SR01 improved
  from 0/2 to 2/2 operationally: both responses revised the issued blocked execution status and
  added the independent pending-Legal-approval dependency.
- Adjudication: six semantic misses have exact required company meaning and compiled operations.
  They arise from redundant detail placement, dependency entailment, commitment morphology,
  failure to combine issued identity with a close reason and phrase order. The raw scorer remains
  immutable. Digest-bound zero-call adjudication yields 26/28 company and operational passes.
- Genuine failure: both SR14 responses explicitly returned the issued Executive Council readiness
  assessment as `unaffected` and compiled to NO_CHANGE. Under the frozen contract, Harbor's
  successful release ends the current usefulness of that pre-release assessment. V4 made the miss
  explicit and auditable but did not make the currentness decision correct.
- Lifecycle: add and preserve only the raw receipt, all 28 model-call records, adjudication, review
  and closeout records. Modify no runtime, benchmark or scorer and delete nothing. The source bytes,
  migrations, selectors, databases and unrelated user artifacts remain unchanged; the disposable
  live worktree was removed.
- Evidence: runtime digest
  `b1e02d7df1433da83665241b101df6c27a49be497f96879fc0d446bbb9a1f399`, preflight SHA-256
  `0c67c1d889a837c92b2513df42cb93685a84b4846b1ca776ee1d6540a421fbe7`, raw receipt SHA-256
  `7843a1cfc76e710e6bb164f36f0e876764d67fd5f086684de3a6058025250000`, model-call-log
  SHA-256 `36d5df5d7d803baeab0b0476a69996b4c8b5cb65e2c2156c88065755f01f41a5` and adjudication
  SHA-256 `5d2e86c4a95895a5606a73ca2ca2aa1f13a1552092bba86bfbad43b194d0b670`.
- Next gate: repair only the remaining authority/currentness distinction provider-free. Refusing to
  promote a limited Source's completion claim into governing status must not automatically imply
  that a pre-release assessment remains useful current State. Any live repeat requires changed
  frozen bytes, a new clean preflight and fresh explicit authority.

## DEC-20260829-213 — Decide issued-question currentness before new-State admission

- Status: implemented and qualified provider-free; no live call, E100, selector change, scale,
  deployment or production mutation was authorized.
- Context: v4 total accounting forced SR14 to decide the exact readiness assessment, but the model
  marked it `unaffected` twice after Harbor's successful release. The completion did not contradict
  the earlier assessment as historical truth, yet it ended the assessment's usefulness as current
  State. Source authority for new governing release status obscured that separate judgment.
- Decision: first decide whether every issued stable question still needs a useful current answer.
  Remove it when Evidence establishes that it ended; otherwise use `current` for an answer/support
  effect or `unaffected` for no effect. Only afterward apply source authority to new governing
  State. Closing an ended question neither requires nor implies replacement State. Forecasts, plans
  and readiness claims remain negative controls and do not prove ending.
- Boundary: retain the v4 total-decision schema and parser exactly. Do not add a verifier, second
  model, lifecycle label, deterministic completion classifier, database field or composition path.
  `referenced_close_only` still permits only exact issued removal or unaffected and cannot write a
  replacement belief.
- Benchmark: preserve v1-v4 and every raw receipt. Freeze v5 with the fourteen prior scenarios plus
  four paired currentness controls. Version scorer corrections for the six digest-bound v4 false
  negatives without altering v4 scores or adjudication.
- Lifecycle: add v5 benchmark/tests/clean preflight and versioned zero-call Learning receipts;
  modify prompt ordering, scorer/runner selection and prompt/protocol markers. Supersede v4 only as
  the current provider-free qualification target. Preserve State types, compiler, persistence,
  migrations, replay, selectors, Learning, composition and all historical evidence. Delete nothing.
- Proof: focused and adjacent tests pass 105/105; refreshed Learning preflights make zero model
  calls; the final complete repository suite, Ruff and strict mypy pass. Clean commit
  `0b34ba6d09d5262b092146c0d5cb7be79e4a033f` passes 18/18 transport, semantic and compiler cases
  with zero calls and `git_dirty=false`. Runtime digest is
  `852bf46fe2fabde245a8e0b1bbbaffb0740e2978e309ea82af8f546e5aaceb2f`, receipt SHA-256 is
  `a916d5f9a2a458204ceabe2c594c857d0a16479312bae25272cbffd966eb41cd` and prompt-log SHA-256 is
  `760304e1003dc8b4bcb8612b438515523d772c6112cc0a64fbbe273c38134521`.
- Next gate: obtain fresh authority for the exact six-call SR14/SR15 repair lane. A perfect repair
  result cannot authorize E100; full qualification requires a separately authorized frozen
  eighteen-case, two-repetition, 36-call v5 gate.

## DEC-20260829-214 — Accept v5 target repair behavior without rewriting its raw failed score

- Status: the bounded live repair lane is complete and preserved. Target behavior passed 6/6 after
  zero-call adjudication; the immutable raw gate remains failed at 3/6. The full v5 gate, E100,
  selector activation, scale, deployment and production remain unauthorized and blocked.
- Authority: the user authorized the exact SR14/SR15 repair run described immediately before
  execution. Clean commit `9333ab9c93dc324a05fbacea56af9dc00e3b6891` used `gpt-5.6-sol`
  medium, three repetitions per case, six physical calls, no retries and no stop condition.
- Raw result: transport, strict parsing and deterministic compiler behavior passed 6/6. SR15 passed
  semantic scoring 3/3. All three SR14 responses returned the exact issued belief as resolved CLOSE
  with trigger Evidence and no replacement release-status belief, but raw semantic scoring rejected
  their removal reasons.
- Adjudication: each SR14 reason states that Harbor's successful release ends the pre-release
  readiness assessment. The expected meaning says Harbor was released successfully. V5's rooter
  turns `released` into `releas` but leaves noun `release` unchanged, producing three exact
  morphology false negatives. Zero-call adjudication records 6/6 company meaning and operational
  behavior and modifies no raw byte.
- Lifecycle: add the six raw model-call records, receipt, digest-bound adjudication, review and
  closeout records. Modify no runtime, benchmark, scorer, schema, parser, compiler, State storage,
  migration, selector or Learning contract. Preserve every prior artifact and unrelated untracked
  file. Delete only the clean disposable worktree after all evidence is copied and verified.
- Evidence: preflight SHA-256
  `a916d5f9a2a458204ceabe2c594c857d0a16479312bae25272cbffd966eb41cd`, raw receipt SHA-256
  `a7a4f4c87000933f5833060c9982a7615e2587a54f38f9811caa986a3a67318a`, model-call-log SHA-256
  `7e97d58f3510e03926f29bfbb65e79798490e28074e58fb5f9ac310521bad135`, adjudication SHA-256
  `d205b4f1c4322aa11e73d8f146fdebee71c338f899985c331a42b4c9f75cdee6` and review SHA-256
  `bb5c70e029e2b82086e96e7e576363b62a18cbc98d32648185b8d4ce36c99269`.
- Next gate: version only the release/released morphology correction and prove it provider-free.
  A full eighteen-case, two-repetition, 36-call v5 successor still requires fresh explicit authority
  and a matching clean preflight. This repair receipt cannot authorize E100 or activation.

## DEC-20260829-215 — Accept full v6 operational qualification while preserving its raw scorer failure

- Status: the complete eighteen-case, two-repetition v6 lane is finished. Digest-bound zero-call
  adjudication accepts company meaning and operational behavior at 36/36 with zero genuine failures;
  the immutable raw gate remains failed at 27/36.
- Authority: the user explicitly authorized the next stage after the six-call repair. Clean commit
  `090a57e1f647408b73f90ce55fc3c7274cb3efe1` used `gpt-5.6-sol` medium, exactly 36 physical calls,
  no retries and no stop condition. E100, selector activation, deployment and production mutation
  were outside the authorized scope.
- Raw result: transport, strict parsing and deterministic compilation passed 36/36. Every attempt
  matched the expected owner and belief topology, accounted for the trigger exactly, used no
  unexpected channel and compiled to the minimal expected operations. Raw semantic scoring passed
  27/36 because only `required_meaning_present` failed on nine otherwise exact attempts.
- Adjudication: five reasons use `ending` outside the scorer's frozen ending forms; one uses
  `approval has been granted`; two use `outstanding` and `not yet provided` for overdue/unfulfilled;
  and one exact issued Harbor closure does not repeat `Harbor` in its reason. These are scorer false
  negatives, not currentness, ownership, decomposition, Evidence or compiler defects.
- Lifecycle: add and preserve the immutable 36-call receipt/log plus versioned adjudication and
  review. Preserve v1-v5 benchmarks, every historical raw score, Learning receipt, migration,
  selector and unrelated user artifact. Supersede v5 only as the active evaluation target. Delete
  no evidence; remove only the clean disposable v6 worktree after commit and verification.
- Evidence: provider-free preflight SHA-256
  `558435aa7c8783dbea8ac4461af7713db9a4fe6f73eb83515992f81fbf53e6bd`, raw receipt SHA-256
  `c73c2493103d798e57d4afa32d9aa97a43362f3a4723bb8f90a5ad4481986005`, model-call-log SHA-256
  `87ca6e10e1107787eb08e7e7308f126e1e03f410edc1c47ab881896e0750e081`, adjudication SHA-256
  `02a297426b08339d26a4d0b937488e77e36ee63fc4bfd8fc3717acc45417895c` and review SHA-256
  `172bd2e72face0d358637a436051e1fb47b17fac3dfb70f2d976611688099fd0`.
- Next gate: version the four demonstrated scorer equivalence families and replay the exact stored
  outputs with zero provider calls. No further semantic calls are justified for this bounded gate.
  E100 requires separate review and explicit authority even after a perfect replay.

## DEC-20260829-216 — Honor the scorer-replay waiver and reject the failed E100 attempt

- Status: the user explicitly waived the proposed zero-call reconciliation scorer replay and
  authorized the frozen 100-event run. The live run is preserved as failed infrastructure evidence;
  it does not qualify E100, the lifecycle-neutral adapter, selector activation or production.
- Authority: clean commit `de0784685faf15233f20214e7027b616bf084f2c` used `gpt-5.6-sol`
  medium under the runner's existing 180-semantic-call ceiling plus one Learning and one projection
  call. No selector, deployment or production mutation was authorized.
- Preflight and execution: provider-free v9 passed the full infrastructure lane with zero calls.
  Live completed 106/106 successful provider calls and five repair calls, appended 89 Evidence
  items, settled 88 routes and reached E080 before E089 stopped execution. Ten of twelve checkpoint
  questions answered; two Q-060 runs ended `semantic_repair_exhausted`.
- Root cause: the correct E089 VL-4 closure compiled a child mutation grounded in VL-4 plus Helios,
  but its parent effect carried only VL-4. Trusted persistence rejected this as `State-entry effect
  Objects do not match its operations`, correctly returning retryable `object_state_changed`.
  `_drain_event` then immediately polled the still-leased route and incorrectly raised no terminal
  progress.
- Diagnosis: a disposable database clone rebuilt the equivalent closure with fresh handles and
  reproduced the exact conflict with zero provider calls. No source or retained database byte was
  changed by the diagnosis. The clone is deleted after evidence verification.
- Proof boundary: the current canonical imperative State-only path ran; the lifecycle-neutral
  reconciliation selector remained inactive. Learning, projection, final scoring and events
  E090-E100 did not run. The partial question answers are not an overall semantic score.
- Lifecycle: add provider-free preflight v9 and its bundle, the failed live database/call/trace
  bundle, a digest-bound diagnosis and review. Modify only closeout records. Preserve every prior
  benchmark, receipt and unrelated user artifact. Runtime, compiler, provider, schema, migration,
  selector and production bytes remain unchanged.
- Evidence: provider-free preflight SHA-256
  `f00b2c79d3f7d5f671f12500542a7c97c6069d0f143a43ed156e2a064133eb80`, failed receipt SHA-256
  `c54834cff9e2f176b3e2904980e73c82e4eb40babb7f2cdbc68336786120b46f`, model-call-log SHA-256
  `1e24a154f105803738e94ce2a2e727b2198a5a6a2ea3d5de629d3718987bca08`, model-trace-log SHA-256
  `b2c21638ce08e0ff2566815c5038d2cc88224dfc34a46a75003128b16d74d8ce`, database-dump SHA-256
  `9e2f5d6b63445e5c163966166a4a2376dfdf1edb6da20462908698b2d9c7ffa6`, diagnosis SHA-256
  `7fb02b13498a7982b363dcd51c0694fa2b96b9a99aa7b28f058e0443befe6148` and review SHA-256
  `e8108440db6b81d8d0b5a0b926533e1f02a737da0d299e678a971d297885b32c`.
- Next gate: fix the exact closure-grounding aggregate, retryable-lease drain and two Q-060 answer
  failures provider-free. A fresh from-scratch live E100 run requires new explicit authority; do not
  resume the retained database as final proof.

## DEC-20260830-217 — Accept the E100 reliability repair and reject semantic promotion

- Status: the repaired from-scratch E100 completed every infrastructure stage, but the frozen
  semantic score failed. Accept the closure, retry-drain and direct-Evidence answer repairs; reject
  world-model qualification, lifecycle-neutral selector activation, deployment and production.
- Authority: the user explicitly authorized live calls and the next 100-signal run. Clean commit
  `0225642afd135ac2a462681faaf2dff7f3f8230e` used `gpt-5.6-sol` medium under the frozen 180
  semantic-call ceiling plus one Learning and one projection call. No rerun, selector or production
  mutation was authorized.
- Provider-free gate: v10 traversed all 100 events with zero physical calls and no infrastructure
  failure. Focused regressions prove direct and referenced parent/child closure grounding, leased
  retry polling and the distinction between State-only support closure and directly visible
  Evidence support.
- Live result: 119/119 semantic calls succeeded with two semantic repairs. All 100 Evidence events,
  93 assimilation jobs, seven reconciliation scopes, five checkpoints, 15 questions, Learning,
  projection, dump and portable export completed. Both former E060 answer failures are resolved.
- Semantic rejection: State identity precision/recall are 500,000/644,067 ppm, only 39/100 operation
  sets are exact, lifecycle correctness is 390,000 ppm and exact value, relationship,
  question-support and Learning matching all fail. Restricted Beacon incident history remains in a
  company-wide execution lineage at E080/E100.
- Interpretation: runtime answer completion is not exact semantic qualification. Many prose answers
  express useful company meaning, while the canonical State still chooses wrong owners, fuses
  independently changing dimensions and retains extras. A second generative projection then adds
  normalization and support-selection error. Preserve the raw score; do not adjudicate it green.
- Lifecycle: add v10 and both run bundles plus diagnosis/review. Modify admission/runtime, the
  evaluation-only runner, focused tests and closeout records. Supersede only the demonstrated defect
  implementations; retain benchmark bytes, failed receipts, databases, schemas, migrations,
  selectors and all unrelated artifacts. No compatibility path or cleanup debt was introduced.
- Evidence: preflight SHA-256
  `6fb0dcf971ec36f0f879ae608e74d5cd45a4775077bc0499b1c1c99b743b535d`, failed receipt SHA-256
  `d863ed9c006bcb742c6c3236a3ee187d909e01799c0f68256e4862e8838d34be`, model-call-log SHA-256
  `6d80a6d8bdcafb04eb8e1b008fe75c6c9d870198c6829ab5ac305b960e7725ca`, trace-log SHA-256
  `79d9d7d50191b809ec23290ec5f46b0558cf97ce23a8f5c0698cb7969e472e21`, database-dump SHA-256
  `864513476e63e7736e0b30d45d3ad2f5764fd5c33d9947a94fd2b777485f0b4d`, score SHA-256
  `e378aa64f28359a1c295db26432da6013369a9abd5715c2f657ccb2cacfa2a27`, diagnosis SHA-256
  `d0ef825144d8a2c7e4e7b7ce2bd3c678874bfc964054f09273681cf4417f84f9` and review SHA-256
  `dbdf561293af177191a30ac865e8b42c7c5696eb123e2232048986465388144d`.
- Next gate: use zero calls to introduce a deterministic typed projection, apply total
  issued-question reconciliation to owner/dimension decisions and prove scope-separated State
  lineage with an unprivileged Beacon regression. Replay this frozen raw run before considering any
  new live E100.

## DEC-20260830-218 — Activate lifecycle-neutral reconciliation in E100 without promoting production

- Status: accepted provider-free for the world-model evaluation lane. Live semantic qualification,
  production selection, deployment and physical lifecycle cleanup remain blocked.
- Decision: make total lifecycle-neutral belief reconciliation mandatory in the E100 runner. Issue
  new-belief identities from the frozen stable-question/Object-kind catalog. Hydrate exact basis
  Evidence only for `referenced_close_only` beliefs through snapshot-bound authorized Retrieval;
  fail closed when the complete bounded basis is unavailable. Derive benchmark State and question
  submission rows deterministically from canonical receipts rather than asking a second model.
- Access: evaluation history may follow only Evidence in the same current access scope. A later
  public event cannot inherit restricted predecessor lineage through benchmark projection, and an
  unprivileged principal cannot hydrate restricted State basis.
- Lifecycle accounting: add `EvidenceHydration`, `EvidenceHydrator` and
  `ReconciliationStableQuestion`; modify PostgreSQL Retrieval, SemanticLoop context construction,
  consolidated composition, provider payload/schema/parser, the E100 runner/compiler, focused tests
  and the public contract snapshot. Supersede direct provider-authored State operations and the
  generative projection only inside the E100 evaluation runner. Retire its projection provider call
  and helper. Preserve production composition selectors, the direct State model for other callers,
  schemas, migrations, frozen benchmarks, failed receipts and historical databases. No dual write,
  compatibility flag or cleanup path is added.
- Proof: focused provider/runtime/Retrieval/PostgreSQL/world-model/longitudinal tests pass. A wrong
  Acme owner is closed and recreated on Orion; restricted Beacon Evidence is unavailable to an
  unprivileged principal. The fresh 100-event provider-free runner passes all infrastructure
  invariants with zero semantic calls and a successful zero-call deterministic projection.
- Boundary: the provider-free probe deliberately authors almost no State, so its semantic score is
  an expected failure control. The current canonical State contract supplies a stable question and
  free-text answer, not each benchmark dimension's typed value schema. Relationships and benchmark
  Learning also have no canonical runtime projection. Do not guess those outputs from gold or call
  the architecture fully benchmark-qualified until those contracts and a current-byte live E100
  are separately proved.

## DEC-20260830-219 — Reject activated E100 promotion on protocol integration and recall

- Status: rejected. Preserve the run and keep production selectors, deployment and schemas
  unchanged.
- Authority: one fresh live E100 was authorized and ran from committed-clean `1a1224b` with
  `gpt-5.6-sol` medium, at most 180 semantic calls, one Learning call and zero projection calls. No
  replay or rerun was authorized or performed.
- Result: all outer stages completed in 126 calls, but only 88/93 assimilation jobs and 5/7
  reconciliation scopes completed. All 17 physical-call failures were reconciliation contract
  violations. Fifteen questions answered, one Learning call succeeded and deterministic projection
  used zero calls.
- Diagnosis: `CodexCliProvider.reconcile_beliefs` raises provider-specific
  `CodexCliProtocolError`; `ReconciliationSemanticModel` does not translate it to the
  provider-neutral `SemanticModelProtocolError` caught by SemanticLoop. The runtime therefore
  records `provider_call_failed` and retries without protocol correction context. The evaluation
  adapter records the category but not the rejected bytes carried by the exception.
- Semantic decision: accept the direction, not qualification. Every emitted dimension identity was
  valid and access/provenance/attribution were perfect, but only 17/59 checkpoint identities were
  present, 19/100 events produced State effects and lifecycle correctness was 370,000 ppm. High
  precision does not compensate for missing current understanding.
- Next gate: provider-free exception translation, immutable rejected-output receipts and exact
  same-run protocol correction, followed by positive-admission regressions. Do not weaken trusted
  validation, add benchmark-specific beliefs, replay this failed run as promotion evidence or start
  another E100 before those gates pass.

## DEC-20260830-220 — Restore direct State and make its semantic contract lifecycle-neutral

- Status: implemented and qualified provider-free; live semantic qualification, E100, production
  selection, deployment and physical cleanup remain deferred.
- Context: the lifecycle-neutral reconciliation adapter solved lifecycle-label prediction but added
  a second semantic interface, a benchmark-issued stable-question catalog and a mandatory total
  reconciliation shape. Its activated E100 was precise but sparse and suffered adapter-specific
  protocol integration failures. The established direct State path already owned ADD, REVISE,
  SUPPORT, CLOSE, repair, access and persistence; its fundamental defect was the unnecessary
  `continuous`/`episodic` prediction, not the absence of another architecture.
- Decision: restore direct `SemanticModel.deliberate` as the E100 path. Remove lifecycle from the
  direct ADD schema/parser and State prompt. Define every entry as one current answer to one stable
  independently changing question; trusted mechanics default new storage to historical
  `continuous` compatibility metadata and retain entry identity through revision/support/closure.
  Do not issue benchmark dimension identities to the model.
- Time: advance one injected corpus clock to each event's `arrival_time`; require
  `event_time <= arrival_time` and monotonic arrival; record Evidence at arrival. Inject the same
  clock into Retrieval snapshot freezing. The first provider-free run failed at E003 because State
  used simulated future time while Retrieval used PostgreSQL transaction time, so the valid E001
  entry was invisible as apparently future State. Preserve that failed receipt/database.
- Lifecycle accounting: add prompt v31/protocol v27, bitemporal validation, Retrieval clock support
  and direct visibility coverage. Modify E100 composition/tracing/probe and direct provider output.
  Supersede mandatory adapter/catalog use only in E100. Preserve the optional adapter, exact
  referenced-State hydration, migrations, physical lifecycle fields, access model, State history,
  questions, Learning, failed runs and receipts. Delete no schema or historical evidence.
- Proof: focused provider, prompt, State, admission, Retrieval, composition, assimilation,
  reconciliation and world-model tests pass. Fresh provider-free run
  `provider-free-20260830T165251Z` completes 100 events, 93 assimilation jobs, seven reconciliation
  scopes, five checkpoints and 15 questions with zero calls and no infrastructure failure. Its one
  diagnostic entry deliberately cannot pass semantic gold. The complete suite initially found the
  old compiler fixture still emitted lifecycle plus five prompt-byte guards; lifecycle scoring was
  removed, five new versioned zero-call preflights passed, and the final complete suite, Ruff,
  strict mypy and diff checks pass.
- Next gate: a small separately authorized live direct-State behavior assay must pass positive and
  conservative controls before any live E100. Relationship, typed-value and Learning quality remain
  independently scored product boundaries; benchmark gold must not become runtime input.

## DEC-20260830-221 — Reject direct-State v2 promotion while separating scorer misses from fusion

- Status: bounded live v2 completed and preserved; promotion, rerun, E100, production selection,
  deployment and cleanup are rejected.
- Authority: the user authorized the next small live gate. Clean source commit `31fd271` first passed
  all fourteen provider-free cases with zero calls. The live lane used `gpt-5.6-sol` medium, exactly
  28 physical calls, two repetitions per case and no retries.
- Raw result: 28/28 calls passed transport, schema and parsing. The immutable exact scorer passed
  14/28, so the gate failed. No automatic E100 authority is present in either receipt.
- Review: twelve raw misses are incompatibilities between a lifecycle-neutral uncatalogued model
  contract and inherited exact-label/exact-set scoring. Equivalent labels were rejected, while
  valid independent PX-4 SUPPORT and authoritative Harbor release State were counted as extras.
  Twenty-six responses are semantically consistent with the active contract. Two failures are real:
  one omitted a separate Legal dependency by fusing it into execution status, and one gave a Quill
  launch dependency the overly broad identity `execution status`.
- Decision: accept the direct architecture's strong ownership, closure, support, staleness and
  transport behavior, but do not promote an imperfect stable-question boundary. Do not reintroduce
  lifecycle or a benchmark identity catalog. Provider-free, strengthen only independent-question
  separation and version semantic identity scoring across dimension plus answer with paired fusion
  negatives. Replay stored outputs before requesting any new calls.
- Evidence: preserve the raw receipt, preflight, prompt/call logs and
  `artifacts/evaluation/semantic-compiler-live-v2/runs/20260830Tdirect-state-v2-31fd271/review-report-v1.md`.

## DEC-20260830-222 — Define State identity by counterfactual separability

- Status: implemented and provider-free qualified; fresh bounded live v3 remains deferred.
- Context: the shared prompt told the model that a Project's workflow phase and every condition
  controlling progress formed one execution-status question. That rule solved an earlier compactness
  assay by encoding its expected answer, but contradicted the system's deeper invariant that a State
  dimension is one independently changing question. It directly encouraged the two genuine v2
  failures and made the product architecture depend on a domain-specific benchmark policy.
- Decision: use one type-neutral identity rule. Reuse a dimension only for the same owner, relation
  or type, identity-defining participants and scope. If plausible future Evidence could change or
  close one answer while another remained current, keep them separate. Relevance, explanation,
  causation, constraint, contradiction and shared participants are routing signals, not identity.
  Apply the same factor-preserving projection rule to every State type. Keep lifecycle absent from
  the model-facing contract and add no taxonomy, verifier, second model, schema or migration.
- Evaluation: freeze `semantic_compiler_v2` without lifecycle fixture labels. Add paired controls
  that vary phase and dependency independently. Keep semantic acceptance metadata evaluator-only;
  score bounded synonyms across dimension plus statement while retaining exact owner, operation,
  issued handle, Evidence and write-scope authority. Declared optional actions are bounded and no
  arbitrary extra is accepted.
- Proof and boundary: all sixteen ideal cases pass provider-free through the exact schema/parser;
  stored replay reclassifies the old 28 responses as 26 semantic passes and the same two genuine
  failures with zero calls. Preserve v1 fixtures, raw v2 scores and every historical receipt. A new
  32-call live v3, E100, deployment, production selection and cleanup require separate authority.

## DEC-20260830-223 — Reject v3 promotion despite fixing stable-question separation

- Status: bounded live v3 completed and preserved; E100, rerun, deployment, production selection and
  cleanup are rejected.
- Authority and execution: the user authorized the frozen 16-case/two-repetition lane. Clean commit
  `79e46a5`, runtime digest `d91d73c796c2c95e575b0694b99497d5a9e101e68530412009f5345dd589ec44`
  and the matching zero-call preflight ran exactly 32 `gpt-5.6-sol` medium calls with no retries.
  Provider, strict schema and parser passed 32/32; the raw semantic score was 29/32.
- Accepted result: the broad-fusion defect is repaired. SC01 and SC05 each separated the dependency
  in both repetitions, and SC15/SC16 independently closed or revised phase and dependency in all
  four repetitions. All eight identity-sensitive attempts preserved separate questions.
- Rejected result: SC01's two execution revisions dropped the still-current deployment-review phase.
  Its new `Legal approval status` label was semantically valid, so scorer v3 rejected the attempts
  for the wrong reason while failing to inspect retained revision meaning. SC04 repetition 1 wrote
  one promise under both Customer Success and Arbor, exposing noncanonical mirrored ownership.
- Decision: do not weaken the raw score, rerun or start E100. Provider-free, define one canonical
  semantic locus for an atomic relation and version the scorer to require retained and newly
  established revision meaning. Replay the exact 32 stored responses before seeking new live-call
  authority. Preserve every receipt, prompt, model-call record and prior benchmark unchanged.

## DEC-20260830-224 — Make atomic questions and canonical predicates the direct-State boundary

- Status: implemented and provider-free qualified. Fresh live v4, E100, production selection,
  deployment and cleanup remain deferred.
- Decision: identify an issued State question from its dimension and complete current answer
  together. A broad label is not authority to revise that entry with a related but independently
  changing claim. Give each atomic predicate one canonical semantic locus: the Object whose action,
  position, obligation, attitude, condition or property it directly describes. Other participants
  are references unless Evidence asserts another predicate that can change independently. Require a
  revision to be the complete current answer to the same question, retaining every predecessor
  factor not ended or contradicted.
- Simplicity: keep the existing State entry, version lineage and ADD/REVISE/SUPPORT/CLOSE mechanics.
  Add no prose merge engine, ontology, relation table, verifier model, schema, migration, feature
  flag or dual-write path. The prompt makes the semantic choice and the trusted evaluator measures
  it.
- Evaluation: freeze `semantic_compiler_v3` with eighteen cases and scorer v4. SC01 leaves workflow
  phase untouched while adding a blocker, SC17 scores retained revision meaning and support mode,
  and SC18 accepts two entries only when Evidence states two predicates. Explicit forbidden-action
  metadata rejects SC04's recipient-side mirror and never enters the rendered prompt.
- Proof: all 18 ideal cases pass the exact provider schema/parser/scorer with zero calls. Stored v3
  outputs replay 29/32 with exactly the two unwanted SC01 phase revisions and the SC04 mirrored
  promise failing; SC17/SC18 remain unexecuted live. Five prompt-byte Learning/shadow preflights,
  focused tests, the public snapshot, Ruff, strict mypy and one complete repository suite pass.
- Lifecycle: supersede counterfactual-only ownership, broad-label routing and action-topology-only
  revision scoring. Preserve schemas, persistence, bitemporal/access mechanics, migrations, the
  optional reconciliation adapter, prior benchmarks, raw live outputs, receipts and unrelated
  artifacts. Nothing is deleted. A fresh two-repetition v4 gate requires separate authority for
  exactly 36 no-retry model calls and cannot itself authorize E100.

## DEC-20260830-225 — Preserve the raw v4 failure and repair evaluator closure provider-free

- Status: live v4 completed; raw promotion remains rejected. No rerun, E100, deployment, production
  selection or cleanup is authorized.
- Evidence: clean commit `c62d877` ran all eighteen cases twice in exactly 36 no-retry
  `gpt-5.6-sol` medium calls. Provider, strict schema and parser passed 36/36; raw scorer v4 passed
  28/36. SC01, SC04 and SC17 each pass twice, proving the three v3 defects did not recur. SC18 emits
  the intended two distinct predicates twice but fails lexical matching.
- Adjudication: seven raw failures are scorer defects. Five responses add a material Legal-owned
  approval predicate that Evidence directly asserts and prompt v34 permits as independently owned;
  the closed expected-action set rejects it. Two SC18 responses use `accepts`/`acceptance`, which
  the exact-token alternatives omit. SC16 repetition 1 is a genuine operation miss: unchanged
  dependency meaning should receive `SUPPORT`, not a wording-refining `REVISE`, although the
  resulting current answer is correct.
- Decision: keep the immutable raw failure. Provider-free, version bounded optional-action and
  inflection acceptance in the evaluator, clarify generally that operation choice follows semantic
  delta rather than restatement opportunity, and replay the exact 36 outputs. Do not weaken atomic
  ownership or suppress a second directly asserted predicate merely to fit a closed benchmark set.

## DEC-20260830-226 — Choose State operations from semantic delta before prose

- Status: implemented, live-tested and accepted by the user for the next E100 stage with one known
  nonredundancy limitation. Deployment, production selection and cleanup remain deferred.
- Decision: before drafting any revised statement, ask whether a correct answer to the exact issued
  question would differ after applying current Evidence. Clarification, restatement and explicit
  rendering of already implied meaning do not change the answer. Use `SUPPORT` for materially useful
  independent confirmation and reserve `REVISE`, including `extend`, for changed answer meaning.
- Simplicity: strengthen the existing one-call prompt contract. Add no stable-question schema,
  semantic slots, comparison model, verifier, feature flag, migration or persistence path.
- Evaluation: freeze benchmark v4 and scorer v5. Bounded optional Legal predicates and intended
  acceptance inflections close the seven v4 evaluator misses without accepting arbitrary extras.
  Keep the SC16 wording-only revision failed.
- Proof: clean commit `f03c497` passes 18/18 provider-free cases with zero calls. Exact replay of the
  36 immutable v4 responses passes 35 and rejects only SC16 repetition 1. This validates evaluator
  closure and current prompt bytes. The separately authorized live v5 run on clean commit `d236411`
  completed 36/36 no-retry calls and passed SC16 in both repetitions. Its raw score is 34/36: one
  SC01 failure is an asymmetric optional-action evaluator defect and one is a genuine redundant
  same-owner State split. Preserve the raw failure; repair only those boundaries provider-free
  before considering a separately authorized rerun.

## DEC-20260831-227 — Trusted admission uses the frozen hydrated execution context

- Status: implemented and provider-free qualified. A fresh live E100 rerun remains pending.
- Evidence: the first accepted E100 attempt passed a clean zero-call preflight, then stopped after
  twelve successful model calls. Exact referenced-State basis hydration added an access-authorized
  bound Object to `state.context` and `state.exposure`; `_admission_context` nevertheless looked up
  its issued handle only in the original pre-hydration `request.context`, raising `KeyError` before
  any write from the twelfth response.
- Decision: construct issued Object kinds from `state.context.resolved_objects`, the frozen context
  after exact hydration. Search-result Objects remain merged under the existing conflict check.
  Do not weaken handle issuance, access checks, snapshot consistency or trusted admission.
- Simplicity: one runtime lookup changes. Add one regression with a trigger-only original context
  and an exact hydrated Evidence item bound to an additional Person. Add no fallback, retry, feature
  flag, schema, migration or compatibility path.
- Proof: the regression fails with the preserved `KeyError` before the change and passes after it.
  Focused runtime/E100 tests, Ruff, strict source mypy, five refreshed zero-call Learning/shadow
  preflights and the complete repository suite pass. The failed live database, dump, call log,
  traces and receipt remain immutable.

## DEC-20260831-228 — Scope referenced-basis hydration to its reconciliation adapter

- Status: implemented, provider-free qualified and live-confirmed through E100. Semantic promotion
  remains rejected under DEC-20260831-229.
- Evidence: clean live run `live-20260831T001915Z` crossed DEC-227's former failure and completed
  110 successful model calls. At E095, three directly touched Objects surfaced nine active beliefs
  owned by other Objects. `load_referenced_active` validly permits up to sixteen relevant entries,
  but the generic Semantic Loop attempted adapter-era historical-basis hydration and rejected their
  combined provenance above eight Evidence items before the next model call.
- Decision: direct State receives bounded active referenced answers plus current trigger Evidence;
  exact historical-basis hydration is injected only when `belief_reconciliation_model` explicitly
  selects `ReconciliationSemanticModel`. A referenced CLOSE remains grounded in current issued
  Evidence, while immutable State preserves the predecessor's complete provenance mechanically.
- Simplicity: change only application composition. Do not raise the eight-row/8,000-character
  adapter bound, weaken State access or visibility, change prompt bytes, add a flag, retry, fallback,
  schema or migration, or delete the optional adapter. Preserve every receipt and retained database.
- Proof: composition regressions assert that direct State has no hydrator and the explicit adapter
  retains the authoritative Retrieval hydrator. Existing direct cross-owner closure, exact hydrated
  admission and adapter wrong-owner repair regressions pass together. Ruff and strict source mypy
  pass. Five versioned Learning/shadow preflights make zero model calls and their byte guards pass.
  After those expected receipts were refreshed, the complete repository suite passes 100%. Clean
  preflight v15 and live run `live-20260831T010731Z` crossed E095 and completed all 100 Evidence
  events without the aggregate-basis failure.

## DEC-20260831-229 — Preserve E100 v15 failure and require a current-world fixed point

- Status: live-tested and rejected for semantic promotion. Provider-free repair is deferred under
  TODO-20260830-057; no rerun, deployment or production selection is authorized.
- Evidence: clean commit `289fca6`, runtime digest
  `29b9338053ba016ee980f046617699025b76794209dc4ca7603964edb1bc46c1`, completed 100
  Evidence events and 119/119 physical `gpt-5.6-sol` medium calls. All prior crash points were
  crossed. Infrastructure still failed because E038 was the sole terminal route: E037 explicitly
  names Sales but does not bind it, so the correct newer CLOSE failed target grounding and the
  stale E038 repair correctly failed temporal admission.
- Semantic result: direct State produced 71 ADD, 34 REVISE and five CLOSE effects, leaving 66 active
  E100 entries against 14 gold. Fourteen of fifteen questions answered and most core meanings were
  correct, but answers sometimes contradicted still-active dependencies, blockers and commitments.
  The one Learning call again absorbed Nova's zero-day in-scope counterexample into a 0-to-4-day
  rule and mislabeled out-of-scope Relay as the counterexample.
- Decision: preserve the raw failed receipt and separate human review. Do not treat zero canonical
  dimension, typed-value, relationship or Learning recall as a complete understanding score: the
  deterministic projector deliberately does not guess those representations from free text.
  Equally, do not excuse the native State failure; its over-materialization and under-closure are
  directly observable without the scorer.
- Smallest next slice: version the incomplete E037 binding; add a compact lifecycle assay; strengthen
  one general fixed-point invariant so all affected active entries and new answers form a minimal,
  consistent current world; separately version semantic evaluation for uncatalogued questions and
  answers. Add no benchmark-specific company rule, second model, schema, migration or new State
  architecture.
- Lifecycle: add only the v15 preflight, failed run, review and documentation now. Preserve source,
  prompt, schemas, migrations, optional adapter, historical benchmark versions and every prior
  receipt. The benchmark, prompt and evaluator repairs remain explicit deferred work.

## DEC-20260831-230 — Enforce one current-world fixed point in the existing direct-State call

- Status: implemented, provider-free qualified and bounded-live qualified for the six-case target.
  Another E100, deployment and production selection remain deferred under TODO-20260830-057.
- Context: E100 v15 showed that direct State could produce correct present-tense answers while
  retaining the fulfilled dependency, resolved blocker, completed activity or consumed commitment
  that the answer said had ended. Per-entry identity and versioning preserve history but do not by
  themselves require all affected entries to agree after one new Evidence event.
- Decision: after atomic decomposition and before returning the existing tool call, require the
  model to inspect every affected active answer plus each proposed new answer as one current world.
  Close fulfilled, ended, withdrawn, replaced or outcome-consumed entries; revise changed answers;
  preserve unrelated independently current facts, rules and obligations. The terminal set must be
  the smallest mutually consistent set of useful current answers.
- Simplicity: this is one general prompt invariant within the current call. Add no second model,
  deterministic free-text interpreter, State-entry replacement, typed slot schema, migration,
  feature flag or company-specific rule. Trusted storage and bitemporal State history remain
  unchanged.
- Benchmark lifecycle: preserve frozen semantic-compiler v4 and world-model v1. Add six general
  cases as versioned semantic-compiler v5. Add `world-model-binding-v2` to correct only E037's
  explicitly named but omitted Sales binding. Preserve all historical receipts and raw scores.
- Proof: clean commit `655bd57` passes semantic-compiler provider-free 24/24 and world-model
  preflight v17 with zero calls and no infrastructure failure. The live v6 assay completed 48/48
  no-retry provider/schema/parser calls. All six new cases passed their required actions twice,
  12/12. Raw scoring is 44/48: three failures are valid additional facts outside the closed scorer
  set; one is the known SC01 redundant State split. The separate review preserves that distinction
  without modifying the raw receipt.
- Lifecycle accounting: modify prompts, their version guards, the semantic assay and E100 binding
  input only. Supersede prompt v35/State-only v34 and active assay v5 bytes. Preserve protocols,
  schemas, tools, persistence, migrations, optional adapter, frozen bases and every prior artifact.
  Delete nothing. Defer typed-value, relationship and Learning projection, evaluator alignment,
  SC01 compactness repair and another E100.

## DEC-20260831-231 — Make complete active-State review a trusted protocol invariant

- Status: implemented and provider-free qualified; live semantic quality remains pending under
  TODO-20260830-057.
- Context: the fixed-point prompt improved closure but E095 proved that relevant stale entries could
  be visible and silently omitted from an otherwise valid response. Trusted code cannot judge
  whether free-text State is semantically current, but it can reject an incomplete set of model
  decisions.
- Decision: issue every active observed entry in direct or `referenced_close_only` scope through
  `required_state_review_entry_handles`. Require exactly one KEEP, REVISE, SUPPORT or CLOSE
  disposition in the owning Object's consolidated call before binding or persistence. KEEP is a
  reasoned model assertion that the exact current answer remains useful and unchanged; it is not a
  trusted semantic guess or State mutation. Referenced-close-only scope admits KEEP or CLOSE only.
- Enforcement: classify omission, conflict, duplication, wrong owner and unauthorized KEEP as
  `object_state_review_incomplete`, invoke bounded semantic repair and admit no partial write.
  KEEP-only responses produce `COMPLETED_NO_CHANGE` without State version, receipt, outbox or action
  budget. Repeated omission terminates with `semantic_repair_exhausted` and zero canonical writes.
- Composition: retain the optional lifecycle-neutral reconciler for cold-start evidence. Route a
  turn with required existing-State reviews through direct fallback because the adapter has no KEEP
  representation. Do not add a compatibility flag or a second review model.
- Lifecycle: add one request field and one nonmutating tool member; modify prompt/protocol,
  strict provider transport, trusted admission, direct composition and provider-free controls;
  supersede prompt-only completeness. Preserve bitemporal State storage, migrations, lifecycle
  compatibility metadata, frozen benchmarks, historical digests and receipts, and synthesized
  Learning State as read-only. Delete nothing; typed values, relationships and Learning projection
  remain separate.
- Proof: focused runtime cases cover SUPPORT, KEEP-only no-write, omission repair, repeated omission,
  referenced KEEP/CLOSE authority and wrong coverage. Strict schema/parser, CompanyYear,
  longitudinal and Learning downstream gates pass. Ruff, strict mypy and five immutable current-byte
  zero-call preflights pass. The complete suite reached only the expected public-contract snapshot
  drift; the regenerated snapshot and its three-test gate pass. Live semantic quality remains a
  distinct gate.

## DEC-20260831-232 — Existing State provenance authorizes identity in closure

- Status: implemented and focused provider-free qualified; fresh E100 qualification remains a
  separate gate.
- Context: live E100 recovery Evidence established that Orion and Atlas had recovered, and the
  model correctly proposed closing Omar-owned assessments. Admission and persistence rejected the
  closures only because the new recovery Evidence did not repeat Omar's already established Person
  identity.
- Decision: when closing an issued active entry, reuse that predecessor entry's complete grounded
  Object set as identity authority. Current closure Evidence must still be issued, current and bound
  to the target or to an Object grounded by the predecessor. It cannot introduce a new Person.
- Simplicity: change the matching checks in trusted admission and persistence only. Preserve ADD,
  REVISE, SUPPORT, `referenced_close_only`, prompts, schemas, migrations, bitemporal history and
  every historical receipt. Add no fallback, feature flag or second semantic path.
- Proof boundary: the exact cross-owner Person closure now commits in one call with no repair;
  indirect SUPPORT still repairs to KEEP. Focused neighboring tests, Ruff and touched-source mypy
  pass. No repository-wide suite or live model call is part of this focused implementation gate.

## DEC-20260831-233 — Separate new-fact authority from affected-existing-belief authority

- Status: implemented and provider-free qualified. Live semantic and full-ingestion E2E quality
  remain separate gates under TODO-20260831-058.
- Context: company meaning is relational. Evidence about Orion may change an exact active belief
  owned by Omar, Acme or Atlas. The active runtime nevertheless applied direct owner binding at
  several independent gates. The provider also could not see indirect write scope because compact
  payload projection omitted it. Correct cross-Object REVISE/CLOSE/SUPPORT decisions were therefore
  either discouraged, rejected or repaired under a contradictory contract.
- Decision: retain strict direct grounding for ADD. For an already-issued active entry, its exact
  identity and immutable grounded provenance authorize which belief may be reconsidered; current
  trigger Evidence must overlap that provenance and establish what changed. Introduce
  `affected_existing`, allowing KEEP, REVISE, SUPPORT and CLOSE but never ADD. Use one shared scope
  matrix and one basis-authority predicate in required review, trusted admission and PostgreSQL
  persistence. Expose the scope in the provider payload.
- Identity rule: one normalized active dimension cannot be closed and re-added in the same turn.
  If the stable question remains and its answer changes, use REVISE so the bitemporal lineage is
  preserved. CLOSE is reserved for a question that no longer has a useful current answer.
- Simplicity: no second model, graph reasoner, deterministic free-text semantics, schema, migration,
  feature flag or benchmark-specific company rule. Bounded predecessor-grounded selection is the
  only new runtime scope. Historical `referenced_close_only` remains readable for frozen requests;
  the optional reconciler maps affected entries to its legacy close-only contract until its explicit
  cleanup gate.
- Proof: focused direct-State tests cover cross-owner revision, closure and support; indirect ADD
  and close/re-add fail atomically; the real runtime preserves one entry lineage without repair; and
  compact provider payload carries the scope. Optional-adapter compatibility remains 71/71. Ruff
  and strict touched-source mypy pass. The repository suite has 1098 ordinary passes plus six
  expected generated-byte failures, all six of which pass after versioned zero-call receipt and
  public-snapshot refresh. E100 preflight v23 completes all 100 pre-bound events with zero calls.
- Lifecycle: add the shared policy and `affected_existing`; modify selection, prompt, payload,
  admission, persistence, review and tests; supersede direct-owner binding for exact existing-entry
  mutations and new use of close-only scope; retire nothing yet; delete nothing. Preserve direct ADD
  authority, access checks, atomicity, bitemporal versions, migrations, frozen benchmarks and every
  historical receipt. TODO-20260831-059 owns legacy-scope removal.

## DEC-20260831-234 — Discover CompanyYear bindings from Evidence, not evaluation targets

- Status: implemented and clean committed-byte provider-free qualified. Live-model qualification
  remains a separate gate under TODO-20260831-058.
- Context: the CompanyYear corpus carries `entity_ids` so an evaluator can know which catalog
  entities generated a signal. The runtime treated that gold field as the list of names worth
  resolving. Consequently, earlier broad runs proved binding persistence and downstream semantics
  after target selection, but not natural entity discovery.
- Decision: discover every non-overlapping canonical name or alias present in normalized Evidence,
  pass its complete catalog candidate set to the existing Object Registry and resolve the
  provider-native author from the normalized source locator. Keep `signal.entity_ids` in immutable
  corpus and journal metadata for evaluation only; never use it to choose runtime binding targets.
- Full-system gate: freeze 100 unique routine native deliveries plus one valid source revision from
  the existing large corpus. Assimilate only the 100 routine records through five durable batches
  of 20, restart after 40, then reconcile the revision. Verify natural binding, Retrieval/Search,
  bitemporal State, cited answers, Learning selection/replay, access isolation, persistence, export
  and database dump. Copy neither oracle nor checkpoints into the run-local input.
- Simplicity: reuse the public catalog, normalized Evidence, Object Registry, CompanyYear executor,
  Retrieval, direct State and Learning loop. Add no entity model, ontology, schema, migration,
  feature flag, alternate runtime or production selector.
- Lifecycle: add catalog mention discovery, the provider-free runner, focused tests and immutable
  receipts; modify CompanyYear author/binding receipts; supersede target selection from
  `signal.entity_ids`; retire and delete nothing. Preserve raw/native records, ambiguity behavior,
  access controls, bitemporal versions, historical receipts and all earlier runners. Live semantics
  and the 10,000-signal gate remain deferred.
- Proof: detached clean commit `fea7ac0` and runtime digest `215cc71c` pass all twelve receipt
  invariants with 101 resolved Evidence items, 404 discovered binding decisions, five completed
  batches of 20, one Learning request and zero physical model calls. Receipt digest `03281c0a` and
  retained database `fyralis_full_e2e_100_9cf449df7e6f` preserve the exact run.

## DEC-20260831-235 — Preserve the live full-system failure; do not manufacture Learning topology

- Status: live-tested and failed. No automatic rerun, 10,000-signal run, deployment or production
  selection is authorized.
- Evidence: clean commit `d89b965` completed 100 assimilations, one revision, five width-20 batches,
  restart, natural binding, Retrieval, access checks, two cited questions and preservation in eight
  successful semantic calls. Receipt digest `d83b598a` retains zero transport or workflow failures.
- Search adjudication: the source answer was correct and cited the intended Retrieval-bootstrap
  Evidence, but issued zero additional Search rounds. The independent Search probe passed. This is
  a forced-Search coverage miss in the selected question, not a Retrieval correctness failure.
- Learning result: 64 transitions reached the selector, but it found no three-Object connected
  cohort and correctly made no model call. Live State contained 32 active entries across 31 Objects;
  71 of 72 versions were grounded to one Object. The routine slice did not establish eligible
  relational trajectories.
- Decision: do not loosen Learning eligibility and do not project relationships from mere
  co-occurrence. Version a different natural 100-signal slice that already contains independently
  evidenced connected trajectories and a question requiring Search beyond bootstrap. Its
  provider-free control may exercise mechanics but must not fabricate the semantic topology.
- Lifecycle: add the live lane, capped call accounting, preserved failed receipt and review; modify
  no canonical schema, persistence, prompt, Learning selector, runtime selector or deployment.
  Preserve every provider-free and live artifact and the retained database. Supersede only the claim
  that the original routine slice fully qualifies Search and Learning.

## DEC-20260831-236 — Version the full-system fixture instead of weakening runtime semantics

- Status: accepted, provider-free passed and live-tested failed. No rerun is authorized.
- Context: the v1 live gate completed the system path but selected only routine status records. Its
  Search question did not activate the source-detail contract, and its Evidence did not satisfy the
  Learning selector's three-owner reciprocal-topology precondition.
- Decision: preserve v1 and create `full-system-e2e-100-v2`. Select 97 routine native records plus
  three existing unrestricted long documents that explicitly state three Project-to-one-Vendor
  dependency trajectories. Place the documents at ordinals 20, 40 and 100, and ask an exact
  source-report question that requires raw-Evidence Search.
- Control boundary: the provider-free model may mechanically project only the two relations stated
  in each selected document and may cite an exact issued Evidence phrase after mandatory Search. It
  cannot infer a relationship from co-occurrence. The live lane remains model-driven.
- Lifecycle: add v2 fixture selection, control checks, focused tests and versioned artifacts; modify
  no runtime selector, prompt, schema, migration, persistence or Learning eligibility. Supersede the
  v1 fixture only as the full Search/Learning qualification assay. Preserve every v1 artifact and
  retained database. Retire and delete nothing.
- Proof: focused tests, Ruff and strict mypy pass. A development full provider-free run passes all
  invariants with five width-20 batches, one forced Search, six connected State transitions, one
  Learning request, exact replay and zero physical calls. Clean live v2 then passed every invariant
  except Learning invocation: it created two correct Project-owned Vendor dependency entries, no
  Vendor-owned reciprocal entries, and the selector found no three-owner connected cohort.

## DEC-20260831-237 — Do not require canonical State to mirror relationships for Learning

- Status: implemented and focused-provider-free proven.
- Evidence: live v2 formed correct Vendor-grounded dependency State on Project BC87A6 and Project
  4E0571 but no State on Vendor 3B4E36. Learning requires three owner rows plus reciprocal
  connector-owned rows and therefore made no call.
- Conflict: the active prompt assigns each independently changing question one canonical locus and
  forbids mirrored duplicates. The selector assumes the opposite storage shape.
- Decision: derive Learning cohorts directly from canonical State owners and their grounded Object
  IDs. Three distinct owners grounded to one eligible connector are sufficient; a connector-owned
  reciprocal State row is neither required nor included in an owner trajectory. Preserve the
  existing three-owner threshold, access checks, provenance visibility, connector allowlist,
  deterministic bounds, checkpointing and replay. Do not add a relationship projection or change
  the State prompt, schema, migration or Learning model contract for this repair.
- Proof boundary: the focused Learning runtime suite proves that three canonical owner rows invoke
  one request, two do not, and the existing access/replay cases remain green. Full-system live
  assimilation and recovery of the previously omitted third Project relation remain separate.

## DEC-20260831-238 — Make claim strength explicit at the direct-State admission boundary

- Status: implemented and provider-free proven; live semantic quality remains unqualified.
- Context: native Evidence already carried exact signal types, but direct provider projection
  omitted them. ADD/REVISE carried only prose and Evidence handles, so prompt guidance could not be
  enforced structurally. A meeting report could therefore become an unqualified Project fact.
- Decision: classify each live-wire State ADD/REVISE as `governing_fact`, `attributed_report` or
  `qualified_synthesis`. Project governed signal definitions and conservative single-record
  ceilings through the trusted turn request. Reject governing claims above any cited ceiling and
  synthesis lacking two source instances. Persist visible qualifiers for the two weaker forms;
  keep the existing State schema and provenance.
- Compatibility: old programmatic fixtures may omit the internal field temporarily, but the strict
  provider schema requires it. The direct provider, CompanyYear control and optional reconciliation
  compiler are migrated. TODO-20260831-060 owns removal of the omission default.
- Lifecycle: supersede prompt-only source-authority enforcement. Add no migration, alternate State
  writer, authority score, ontology or benchmark-specific rule. Preserve bitemporal history,
  lifecycle-neutral identity, Retrieval, Learning and immutable receipts.
- Proof: focused catalog/provider/schema/admission/reconciliation tests, architecture, Ruff, strict
  mypy and database-backed runtime/CompanyYear integration pass. No live call occurred.

## DEC-20260831-239 — Schedule Scientific Learning at the durable CompanyYear boundary

- Status: implemented and provider-free proven; live semantic quality remains unqualified.
- Context: Scientific Learning v4 already owned bounded discovery, hypothesis testing, admission and
  replay, but the full-system runner invoked a historical Learning loop explicitly after ingestion.
  That proved a benchmark tail, not automatic product behavior.
- Decision: when a scientific Learning model is composed, run discovery after each durable
  CompanyYear assimilation drain. Derive the frontier deterministically from the execution and
  committed ordinal, freeze the authorized Retrieval snapshot in the execution journal, process all
  bounded seeds and journal completed or failed checkpoints. Verify completed replay without a new
  call. A Learning failure stops visibly after committed assimilation and never rolls it back.
- Simplicity boundary: composition is the activation switch. Add no daemon, queue, feature flag,
  schema, migration or second Learning representation. Preserve the historical v2 loop only for
  compatibility; the E100 runner no longer invokes it.
- Proof: focused orchestration/recovery tests, the exact 70-test affected regression slice, Ruff,
  strict mypy and clean full-system E100 preflight v2 pass. The preflight produced six automatic
  checkpoints and exact zero-call replay; its corpus produced no hypotheses, so live semantic quality
  remains a separate bounded gate under TODO-20260831-061.

## DEC-20260831-240 — Do not force historical episodes into current State for Learning

- Status: accepted diagnosis; replacement observation substrate remains unimplemented.
- Evidence: the live automatic-Learning assay classified eight completed readiness records as dated
  archival episodes and correctly returned `NO_CHANGE`. Scientific Learning then saw zero observed
  State versions and made zero calls. The provider-free control passed only because it mechanically
  wrote those same episodes as current State.
- Decision: preserve the State contract as current Object answers and treat the provider-free result
  as plumbing proof only. Do not weaken State retention, add benchmark-specific prompt language or
  hand-author State to satisfy Learning eligibility. Preserve the failed live run without retry.
- Required next boundary: Scientific Learning needs a bounded, access-checked, bitemporal and
  provenance-complete historical-observation input derived from real Evidence or another canonical
  episode representation. Its exact minimal design remains under TODO-20260831-061 and requires
  separate approval before implementation.
- Proof: live commit `0933bdc`, five successful physical calls, zero State versions, zero Learning
  calls, retained database `fyralis_full_e2e_100_4f7ea599102f` and versioned review report.

## DEC-20260831-241 — Represent non-population Learning context explicitly and never count it

- Status: implemented and focused-provider-free proven; fresh live qualification is not implied.
- Context: the first multisource live pilot selected a Vendor workflow trajectory alongside Project
  episodes. It was outside the Project population but materially useful for interpreting their
  shared review environment. The old prompt requested basis for material context while the typed
  contract prohibited every role on an out-of-scope trajectory, causing a post-Search protocol
  failure.
- Decision: Scientific Learning v5 retains the bounded issued trajectory set and adds one exclusive
  `context` role for a relevant out-of-scope trajectory. Context requires an exclusion reason and
  cannot coexist with basis, comparison, falsification-test or counterexample roles. Truly
  irrelevant out-of-scope trajectories retain an empty role set. Only basis trajectories supply
  independent support, provenance, Investigation seeds or synthesized-State lineage.
- Lifecycle: bump the prompt and runtime contract, permit v5 in a forward-only migration and prevent
  the current worker from claiming queued v4 seeds. Update the provider schema, validator, prompt,
  provider-free producer, public contract snapshot and focused tests. Preserve the State schema,
  Retrieval, selector, batching, checkpoint policy, legacy Learning runtime, old rows and every
  receipt. Never resume the failed v4 inflight seed.
- Observability: live wrappers now preserve `CodexCliProtocolError.diagnostic_response_bytes` in the
  immutable failed-call log, and validation emits stable context-role error codes.
- Proof: exact post-Search persistence/replay, admission non-counting, fake-provider round-trip,
  old-seed isolation, migration replay, diagnostic logging, Ruff and public-contract checks pass.
  TODO-20260831-063 separately owns trusted episode identity; a new provider-free preflight and live
  rerun remain separate gates.

## DEC-20260831-242 — Keep Learning population membership separate from evidentiary contribution

- Status: implemented and focused-provider-free proven; fresh live qualification is not implied.
- Context: the v5 live pilot correctly received `population=in_scope`, `roles=[]` for a Project
  rollback-owner State question that belonged to the tested Project population but was neutral to a
  post-approval deployment-dwell hypothesis. The provider schema already allowed the truthful empty
  role set, while trusted validation rejected it.
- Decision: accept an assessed in-scope trajectory with no roles as a neutral population member.
  Keep it non-counting by continuing to derive basis, comparison, falsification, counterexample,
  independent support, Investigation Evidence and synthesized lineage only from explicit roles.
  Never use neutral to hide a trajectory that materially supports, weakens or contradicts the claim.
- Lifecycle: retire only the rule that every in-scope trajectory needs a role and its obsolete
  diagnostic wording. Bump the prompt to v7 because prompt bytes changed; retain scientific v5
  because the wire schema, persisted representation and admission contract are backward-compatible.
  Preserve all v5 rows, failed bundles and raw responses, and never resume the retained testing seed.
  Add no role, migration, selector, State, Retrieval, persistence, batching or scheduling path.
- Proof: the preserved twelve-assessment live Investigation parses through the provider, the public
  schema still allows an empty roles array, and DB-backed admission excludes neutral trajectory and
  State-version IDs from every trusted evidence set. Focused semantic/provider tests, Ruff, public
  contract check and `git diff --check` pass. No live call or broad suite ran.

## DEC-20260901-243 — Admit Scientific Learning only when provenance and ownership are representable

- Status: implemented and focused-provider-free proven; fresh live qualification is not implied.
- Context: a valid twelve-assessment response crossed the Scientific provider contract, then hit an
  obsolete eight-basis adapter. Its eleven bases expanded to seventeen Evidence, revealing that a
  ceiling-only repair would merely move the failure into synthesized State. Audit also showed that
  prepending the model-selected owner made the legacy natural-owner check tautological.
- Decision: align active trajectory cardinalities to twelve and the legal request minimum to two,
  while retaining State's 64-version and 16-Evidence limits. Before admission, compute the exact
  basis closure. If it cannot fit, contains a closed observed version, lacks one unique shared
  grounded connector for ADD, or disagrees with the active target owner for REVISE/CLOSE, complete
  the seed as a non-writing `no_candidate`. Never truncate provenance or authorize an exemplar
  merely because the model selected it.
- Supporting repairs: original issued trajectories cannot be evicted by Search; learned CLOSE uses
  null statement at the Scientific boundary; synthesized EXTEND construction and validation share
  one support closure; prompt v8 is product-neutral. Current synthesized owner State is re-read
  immediately before admission to catch exact sibling duplicates.
- Lifecycle: Scientific Learning advances to v6/prompt v8 through migration 019. Preserve v2-v5,
  every historical migration, receipt, failed live bundle and retained database. Retire only the
  active eight-basis ceilings, model-owner reordering, exception-on-capacity path, lexicographic
  Search eviction and dummy close statement. No Company Object, State-cap increase or second
  learning representation is added.
- Proof: focused maximum-width, two-episode, owner, capacity-terminalization, replay, Search, CLOSE,
  provider-schema, migration and synthesized-State tests pass with Ruff, strict mypy, snapshot and
  diff checks. No provider call, broad suite, preflight or live run occurred.

## DEC-20260901-244 — Separate Investigation routing from ownership and count conservative episodes by Object

- Status: implemented and narrowly provider-free proven; fresh live qualification is not implied.
- Context: the v6 live run returned a coherent Investigation with no focus Objects because no issued
  Object naturally owned its cross-Object conclusion. The transport schema permitted an empty list,
  but the conditional validator treated it as incomplete. Separately, State-entry episode identity
  allowed two dimensions on one Project to count as two independent episodes.
- Decision: Investigation focus is routing metadata, not learned-belief ownership. A model may leave
  it empty; trusted runtime then derives a deterministic, sorted set of at most eight Object routes
  from the assessed basis trajectories. Explicit focus remains restricted to issued Objects.
  Scientific episode identity is conservatively the owning Object, while trajectory identity remains
  the stable State entry so every distinct question is still visible to the model.
- Tradeoff: Object identity prevents false independence immediately but undercounts genuinely
  separate business episodes on the same Object. That is safer than admitting weak learning; a
  richer trusted episode primitive remains deferred under TODO-20260901-066.
- Lifecycle: advance Scientific Learning to v7/prompt v9 through migration 020. Preserve v2-v6,
  every historical receipt, failed bundle and database. Retire only the nonempty model-focus
  requirement and State-entry-based independence count. Add no Company Object, episode table,
  recovery path, provider schema field, State schema or benchmark special case.
- Proof: the minimized preserved empty-focus Investigation parses and persists with a derived route;
  twelve State questions across eight Projects project to eight independent episodes and pass the
  existing trusted admission gate. Focused tests, migration replay, Ruff, strict mypy, contract
  snapshot and diff checks pass. No broad suite, provider call, preflight or live run occurred.

## DEC-20260902-245 — Separate normalized wire, Evidence payload and trusted command identities

- Status: Phase 0 engineering design approved; PR 0B and bounded pure-contract PR 0C are locally
  implemented. PR 1A is locally artifact-qualified under its recorded authorizations; external
  signing and every later runtime gate remain pending.
- Phase 0 engineering-design approval: Sarthak Sharma, requesting project/change owner,
  2026-09-03; approved all nine section 12.1 recommendations. This closes engineering design only
  and grants no production deployment, company-data, credential, Jira, or Think authority.
- Architectural approval and PR 0B authorization: Sarthak Sharma, Fyralis project/change owner,
  2026-09-02.
- PR 0C implementation authorization: Sarthak Sharma, Fyralis project/change owner, 2026-09-03;
  limited to trusted append-command derivation/verification and the sanitized pure Jira-shaped
  adapter contract. It does not select Jira or authorize provider access, runtime ingestion,
  production data, Think activation, or a later phase.
- Context: the ingestion-readiness plan requires a versioned `NormalizedEnvelope`, deterministic
  Evidence and a stable command. Treating one serialization or digest as all three would make raw
  delivery volatility change canonical Evidence or let event-supplied tenant/source fields select
  an append command.
- Decision: `fyralis.ingestion` owns deterministic envelope wire bytes/digest for custody and
  compatibility. `fyralis.evidence` remains sole owner of stable `EvidenceCandidate` canonical
  bytes/digest. After reloading active installation authority, ingestion derives an append command
  from trusted tenant/source plus validated item/revision identity and verifies the envelope's
  non-authoritative command assertion. Raw lineage, processing telemetry, content, access and
  installation generation do not enter the append command basis. Stale generation is rejected
  before derivation; a true reinstall or capability change receives a new source instance.
- Collision rule: future coordinator receipts retain the exact typed command basis, its digest, and
  the candidate digest. The digest cannot detect a collision in its own hash function, so equal
  command IDs are compared by exact basis fields first. Another basis is `COMMAND_ID_COLLISION`;
  the same basis with changed candidate is a command/payload conflict. Neither can append another
  Evidence or route. A separate append-only delivery-lineage receipt lets different raw/wire
  deliveries converge on that one canonical command outcome without making wire volatility a
  conflict.
- Compatibility: v1 has no prior V1 envelope. The decision specifies strict v1 codecs/fixtures;
  before v2 emission, dual-read v2/v1 and retain v1 writer mode for rolling deployment. Never
  mutate v1 in place.
- PR 0B wire specification: the public model is a closed union of four complete envelope variants
  discriminated by the top-level `record_kind`. Writers emit sorted, compact, NFC UTF-8 JSON with
  UTC-microsecond timestamps and explicit nullable keys. Readers reject unknown versions, fields,
  duplicate keys and invalid types, while accepting structurally valid equivalent JSON spelling and
  ordering that reserializes to the one canonical form; the custody digest always covers the exact
  delivered bytes. `command_domain` and `command_id_assertion` remain nonblank producer assertions
  in this codec—the trusted derivation, domain check and assertion verification belong to PR 0C.
- PR 0C implementation: the five-field `EvidenceAppendCommandBasisV1` has its own deterministic
  bytes and `evappend_v1_` SHA-256 namespace. Tenant/source identifiers must match trusted authority
  exactly and remain opaque; source item/revision text receives the existing NFC identity
  treatment. Inactive or mismatched authority cannot derive a command. Unicode producer assertions
  produce typed mismatches rather than exceptions. Assertion verification requires trusted
  authority and the candidate and re-derives the command before comparison; forged derived
  commands/fingerprints are rejected. The pure fingerprint comparator retains exact bases solely as
  Phase 2 design proof and claims no durable receipt.
- Lifecycle: PR 0B exposes existing Evidence canonical bytes without changing their definition.
  PR 0C adds only pure command/adapter contracts and tests. Neither adds a migration, transport,
  worker, compatibility writer, runtime consumer, or persistence path.

## DEC-20260902-246 — Represent the required primary Project as a typed source-grounded claim

- Status: Phase 0 engineering design approved; PR 0B and bounded pure-contract PR 0C are locally
  implemented. PR 1A is locally artifact-qualified under its recorded authorizations; external
  signing and every later runtime gate remain pending.
- Phase 0 engineering-design approval: Sarthak Sharma, requesting project/change owner,
  2026-09-03; approved all nine section 12.1 recommendations. This closes engineering design only
  and grants no production deployment, company-data, credential, Jira, or Think authority.
- Architectural approval and PR 0B authorization: Sarthak Sharma, Fyralis project/change owner,
  2026-09-02.
- PR 0C implementation authorization: Sarthak Sharma, Fyralis project/change owner, 2026-09-03;
  limited to trusted append-command derivation/verification and the sanitized pure Jira-shaped
  adapter contract. It does not select Jira or authorize provider access, runtime ingestion,
  production data, Think activation, or a later phase.
- Context: the owning Jira Project is trusted installation-scoped metadata even when its name is
  absent from `fields.description`. Existing `EvidenceObjectBinding` requires a real text mention
  and span, so using it would fabricate provenance.
- Decision: a Jira snapshot carries a typed `source_grounded_primary_object` claim with relationship
  `issue_belongs_to_project`, Object kind `project`, namespace `jira.project.id`, and immutable
  native ID. It carries no V1 Object ID, display name, span, resolution or wire-controlled
  requiredness. Trusted source-grounding policy determines requiredness; the installation allowlist
  validates the reference.
- Persistence: later Object migrations add append-only source-claim decisions plus current
  selection, sharing the existing grounding/binding watermark. Resolution uses only the preloaded
  exact `ObjectSourceReference`; miss/conflict parks identity and ingestion never creates an Object.
  Literal bindings stay separate. Canonical exposure and issued Evidence retain the relationship as
  a separate typed field rather than hiding it in literal bound IDs.
- Readiness: exact resolution may advance Phase 3–4 work only to
  `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`. Phase 5 is the sole proposed writer of
  `READY_FOR_THINK`, and only when the required claim and pinned Object Registry, installation,
  current head, authorization, lifecycle, and principal versions remain current. Claim, pre-model
  and final-admission checks all apply. Issue moves/corrections preserve old claim history and drive
  reconciliation/affected-State cleanup.
- Integrity: the adapter mirrors the verified native claim fields into reserved stable candidate
  attributes so a same-revision project change conflicts. Resolution consumes the typed claim, not
  those attributes.
- PR 0C implementation: every NFC-normalized source attribute key beginning `source_primary_` is
  rejected, then the adapter appends exactly the five trusted claim commitments. Source attributes
  also cannot set `native_signal_type`; only trusted policy may supply the existing catalog key or
  explicit omission. The adapter persists or resolves neither representation.

## DEC-20260902-247 — Preserve immutable Evidence and deny current use through an authorization overlay

- Status: Phase 0 engineering design approved; PR 0B and bounded pure-contract PR 0C are locally
  implemented. PR 1A is locally artifact-qualified under its recorded authorizations; external
  signing and every later runtime gate remain pending.
- Phase 0 engineering-design approval: Sarthak Sharma, requesting project/change owner,
  2026-09-03; approved all nine section 12.1 recommendations. This closes engineering design only
  and grants no production deployment, company-data, credential, Jira, or Think authority.
- Architectural approval and PR 0B authorization: Sarthak Sharma, Fyralis project/change owner,
  2026-09-02.
- PR 0C implementation authorization: Sarthak Sharma, Fyralis project/change owner, 2026-09-03;
  limited to trusted append-command derivation/verification and the sanitized pure Jira-shaped
  adapter contract. It does not implement this decision's future overlay or select Jira, and it
  authorizes no provider access, runtime ingestion, production data, Think activation, or later
  phase.
- Context: ordinary Evidence has immutable arrival `AccessLabel` but lacks the document path's
  mutable entitlement overlay. Rewriting Evidence on permission revocation, deletion, project
  removal or issue movement would destroy audit history; leaving its original label effective would
  expose data after authority narrows.
- Decision: a future Evidence-owned, append-only authorization/lifecycle overlay records
  installation, project and item transitions plus current heads and watermarks. Current visibility
  requires arrival access, active installation/generation, active/in-scope item, and authorization
  to both the current and revision-captured project. Unknown, equal-order conflict or unsupported
  policy denies. Older grants cannot reopen newer revocation; widening needs explicit authorization
  and resync.
- Enforcement: every read, Retrieval/hydration, Object context, route claim, prompt, State/Memory
  exposure, citation and final admission applies the overlay. Revocation supersedes readiness and
  discards an in-flight model result before mutation. Immutable Evidence and provenance remain for
  authorized audit. Semantic cleanup is durable follow-up consistency work and never the security
  boundary.
- Custody independence: an already-issued `EVIDENCE_STORED_PENDING_GROUNDING` normalized-delivery
  receipt remains valid after revocation. The access/control input writes its own overlay,
  readiness/route invalidation, and recoverable cleanup receipt; its acknowledgement does not wait
  for grounding, cleanup, or Think.
- Lifecycle operations: authoritative delete/retract marks an item inactive without a fabricated
  tombstone candidate; ambiguous absence/403/404 cannot assert deletion. An authorized move is a
  newer revision with a new primary claim. Move outside scope and project removal deny immediately,
  fence work and require explicit reauthorization/resync.
- PR 0B wire specification: a snapshot access assertion carries one concrete asserted tenant and
  asserted compartment set; it is structurally consistent with the envelope assertion but grants
  no authority. Unknown/restricted/private/revoked source state is represented by a control record
  or quarantine rather than silently becoming an empty tenant-visible set. A `moved` lifecycle
  record is a no-candidate fence with an asserted destination; authorized in-scope moved content is
  represented only by a newer snapshot and remains subject to later trusted verification.

## DEC-20260902-248 — Add an ingestion adapter boundary and require Phase 1 before runtime intake

- Status: Phase 0 engineering design approved; PR 0B and bounded pure-contract PR 0C are locally
  implemented. PR 1A is locally artifact-qualified under its recorded authorizations; external
  signing and every later runtime gate remain pending.
- Phase 0 engineering-design approval: Sarthak Sharma, requesting project/change owner,
  2026-09-03; approved all nine section 12.1 recommendations. This closes engineering design only
  and grants no production deployment, company-data, credential, Jira, or Think authority.
- Architectural approval and PR 0B authorization: Sarthak Sharma, Fyralis project/change owner,
  2026-09-02.
- PR 0C implementation authorization: Sarthak Sharma, Fyralis project/change owner, 2026-09-03;
  limited to trusted append-command derivation/verification and the sanitized pure Jira-shaped
  adapter contract. It does not select Jira or authorize provider access, runtime ingestion,
  production data, Think activation, or a later phase.
- Architecture: `ingestion` initially imports public `foundation` and `evidence`; its Phase 3 claim
  resolver may add public `objects` only in that owning PR. `connectors` may import public
  `foundation`, `evidence` and `ingestion`; production `connectors.jira` is more narrowly limited to
  `foundation` and `ingestion`. Ingestion never imports connectors, and core components never import
  adapters. App remains the only concrete composition root.
- Enforcement: runtime-source checks reject exact donor prefixes `fyraliscore`, `services`,
  `lib.shared` and `lib.observability`; a Jira-specific check rejects direct Evidence imports.
  Release checks reject donor dependencies, wheel/image packages, chart references and SBOM
  components. Historical documentation may continue to cite donor evidence.
- Phase 0 closure choices: Phase 1's donor file/dependency port set is empty. Any later copy needs a
  named per-file provenance, license, ownership, and port decision before copying. Company-specific
  operational targets move to the pre-PR-2A gate after a real company/source is selected; Phase 1
  supplies configurable mechanisms and test defaults without claiming company SLOs.
- Sequence: after the authorized pure-contract PR 0B and a separately authorized adapter PR 0C,
  Phase 1 builds and proves one locked artifact, packaged migrations, role commands, chart
  isolation, credentials, kill switches, mixed-version rollout, backup/restore and rollback. No
  runtime Jira, Kafka, S3, custody, normalized consumer or coordinator composition begins before
  the Phase 1 exit gate.
- PR 0C implementation: `ingestion` now contains only the trusted command contract and a pure
  Jira-shaped adapter/protocol with typed rejections and sanitized fixtures. The approved dependency
  graph is unchanged; no connector package, provider call, transport, persistence, migration,
  worker, configuration, new dependency, or composition root was added.
- Resolved after Phase 0: DEC-20260903-253 records the requesting owner's explicit choice to define
  the current assimilation/reconciliation workers as the Think-bearing roles. A nominal chart-only
  Think process remains prohibited, and the later authorization/activation gates remain unchanged.

## DEC-20260902-249 — Keep Jira proposed and scope the batching exclusion to donor ingestion

- Status: Phase 0 engineering design approved; PR 0B and bounded pure-contract PR 0C are locally
  implemented. PR 1A is locally artifact-qualified under its recorded authorizations; external
  signing and every later runtime gate remain pending.
- Phase 0 engineering-design approval: Sarthak Sharma, requesting project/change owner,
  2026-09-03; approved all nine section 12.1 recommendations. This closes engineering design only
  and grants no production deployment, company-data, credential, Jira, or Think authority.
- Architectural approval and PR 0B authorization: Sarthak Sharma, Fyralis project/change owner,
  2026-09-02.
- PR 0C implementation authorization: Sarthak Sharma, Fyralis project/change owner, 2026-09-03;
  limited to trusted append-command derivation/verification and the sanitized pure Jira-shaped
  adapter contract. It does not select Jira or authorize provider access, runtime ingestion,
  production data, Think activation, or a later phase.
- Jira: issue-description snapshots over a read-only allowlisted poll/backfill are the proposed first
  matrix row because V1 already governs `issue_tracker.issue.fields.description`. No pilot company,
  site, project, history, authentication mode, tenant-visible access, revision, move/delete signal,
  inventory completeness or freshness assumption is approved implicitly. The row remains disabled
  until the named owners sign it.
- Native-signal policy: the approved initial runtime choice is explicit omission. The adapter can
  represent either omission or the existing `issue_tracker.issue.fields.description` key, and its
  sanitized keyed fixture remains contract-capability proof only. No later adapter may emit a key
  until Jira/source and model-behavior review establishes the catalog key and semantic ceiling;
  source data can never choose the attribute.
- Donor boundary: exclude donor Observation/source-evidence code, ingestion episode/batch flow,
  legacy Think triggers and semantic/domain dependencies. The pinned donor's generic REST Jira path
  is not qualified production code; historical Jira source is differential reference only after
  provenance approval.
- Phase 1 ports no donor files or dependencies. Any future donor code needs a specific per-file
  provenance and port decision first; the reference concepts in the plan are not an allowlist.
- V1 preservation: existing downstream fixed-count assimilation/Think batching, schemas, recovery
  and tests remain unchanged. A shared Evidence claim-eligibility predicate filters unready or
  revoked `source_ingestion_v1` routes before singular or batch formation; existing route policies
  retain their current behavior and no replacement batching subsystem is added.
- Proof boundary: Phase 0 is contract/decision evidence only. It proves no provider fidelity,
  deployment, access safety, runtime delivery, model quality or production readiness.

## DEC-20260902-250-INGESTION — Separate normalized-delivery custody from semantic readiness

- Status: Phase 0 engineering design approved; PR 0B and bounded pure-contract PR 0C are locally
  implemented. PR 1A is locally artifact-qualified under its recorded authorizations; external
  signing and every later runtime gate remain pending.
- Phase 0 engineering-design approval: Sarthak Sharma, requesting project/change owner,
  2026-09-03; approved all nine section 12.1 recommendations. This closes engineering design only
  and grants no production deployment, company-data, credential, Jira, or Think authority.
- Architectural approval and PR 0B authorization: Sarthak Sharma, Fyralis project/change owner,
  2026-09-02.
- PR 0C implementation authorization: Sarthak Sharma, Fyralis project/change owner, 2026-09-03;
  limited to trusted append-command derivation/verification and the sanitized pure Jira-shaped
  adapter contract. It does not implement this decision's future custody/readiness persistence or
  select Jira, and it authorizes no provider access, runtime ingestion, production data, Think
  activation, or later phase.
- Context: requiring normalized Kafka custody to remain open until Object grounding, mutable access
  readiness, or Think would couple canonical ingestion to later semantic availability and could
  block a partition. A ledger `DUPLICATE` alone is also insufficient because an earlier process may
  have committed Evidence and crashed before creating recoverable readiness work.
- Custody decision: for an accepted initial head or head advance with a semantic route,
  Phase 2 records `EVIDENCE_STORED_PENDING_GROUNDING`. It permits normalized Kafka acknowledgement
  only after canonical Evidence and append receipt, the exact normalized-input/raw-lineage receipt,
  the expected unclaimable route, and one uniquely keyed, mutually digest-consistent recoverable
  readiness work item are durable. That work stores or retention-guarantees every required input not
  carried by Evidence, including the typed primary claim and trusted authority/policy pins.
- Claimability prerequisite: each Phase 2 Jira route carries a permanent coordinator-owned
  `source_ingestion_v1` readiness policy that no envelope/adapter can choose or omit. Its minimum
  singular, exact-recovery, and batch claim predicate must land before the first such route. Missing
  or current readiness other than `READY_FOR_THINK` denies for that policy. Phase 2 has no READY
  writer, so scale/configuration mistakes cannot make its pending routes claimable; Phase 3 later
  completes the transition and concurrency proof. Existing synthetic/document route policies and
  downstream batching retain their current behavior; this scope distinction is not temporary.
- Authority boundary: pending access readiness is not storage authority. Trusted tenant, source,
  installation, generation, and allowed source scope are still reloaded before append. Missing or
  mismatched storage authority produces a recoverable quarantine, never Evidence under
  event-supplied identity.
- Readiness decision: the immutable delivery receipt and append-only current readiness are
  separate axes. Later work advances `PENDING_GROUNDING -> GROUNDING_IN_PROGRESS ->
  GROUNDING_COMPLETE_PENDING_AUTHORIZATION`. Phase 3 and Phase 4 remain fail-closed. Only the Phase
  5 authorization/security evaluator may promote current work to `READY_FOR_THINK`; otherwise the
  current generation ends `IDENTITY_PARKED`, `ACCESS_PARKED`, or `QUARANTINED`. Missing readiness
  denies, and no Jira route is claimable before the joint Phase 5 gate.
- Duplicate/resume rule: redelivery revalidates trusted authority, rebuilds the candidate and typed
  claim, recomputes the trusted command and digests, and reloads the original Evidence, route, and
  work. It may idempotently complete only a missing mutually matching work/delivery receipt, append
  new delivery lineage, and acknowledge while readiness remains pending. Later workers resume the
  same work. Any basis, digest, Evidence, route, claim, or authority mismatch is a conflict
  quarantine with no second Evidence, route, or work.
- Access/lifecycle rule: revocation, narrowing, deletion, move-out, or project removal after the
  content ACK never invalidates that custody receipt. Its own control receipt immediately updates
  the fail-closed overlay, supersedes readiness, suppresses route/batch eligibility, and records
  recoverable cleanup. Cleanup and Think remain asynchronous.
- Lifecycle: PR 0B and PR 0C implement only their listed contract/test boundaries. The delivery
  receipt/readiness work and claim gate remain reserved for later owning PRs. Preserve Evidence,
  append receipts, literal bindings, downstream V1 Think batching, historical migrations, and
  donor evidence. No runtime custody implementation, migration, configuration, worker, or route
  wiring is implemented or authorized by the PR 0C boundary.

## DEC-20260903-251 — Build PR 1A as one pinned, inspectable, fail-closed release candidate

- Status: PR 1A release-artifact foundation implemented; its original Trixie candidate failed local
  artifact-security qualification and its base pin is superseded by DEC-20260903-252. No external
  signing, deployment, or production claim is made.
- Authorization: Sarthak Sharma, requesting project/change owner, 2026-09-03. The authorization is
  limited to PR 1A implementation, tests, self-review, documentation, validation, and one local
  commit. It grants no registry authentication/push, real signature, deployment, production data,
  credentials, Jira activation, runtime ingestion, worker-role implementation, or Think activation.
  This describes the PR 1A-specific grant; separate standing local autonomy remains conditional on
  each later boundary's documented prerequisites. The original non-green scan blocked PR 1B until
  the separately authorized DEC-20260903-252 remediation passed its local artifact-security gate.
- Version/runtime decision: `src/fyralis/__init__.py` is the sole `0.1.0` authority. Build metadata
  reads it through Hatchling; `uv.lock` is frozen to Python 3.12. The one target is `linux/amd64`,
  non-root UID/GID 65532, repository name `ghcr.io/fyralisinc/fyralis`, and official
  `python:3.12.14-slim-trixie` platform image pinned to
  `sha256:2fe5997d249a808b8eeea52c58a1dbffbba28754dc11699ef5c029f2d818ce79`.
- Build/artifact decision: verify exact uv 0.12.9 and Hatchling 1.32.0, build one deterministic
  wheel from the frozen lock, and install those exact bytes plus hashed locked requirements through
  a generated wheel-only Docker context. Length-framed source-tree bytes, wheel digest, image
  digest, lock digest, migration digest, SBOM, scan receipt, and pending signature state form one
  strict release manifest. Concurrent source/input changes fail the build.
- Command/migration decision: the image exposes only `fyralis version`, `fyralis release inspect`,
  `fyralis migrations inspect`, and `fyralis migrations apply`. It packages all 46 historical SQL
  migrations byte for byte and preserves `scripts/migrate.py` as a compatibility wrapper. The
  release proof creates `vector` as a disposable administrator and applies twice as a separate
  migrator. This deliberately uses the pinned PostgreSQL 16 + pgvector image because
  `retrieval/001_embeddings.sql` requires `vector`; vanilla PostgreSQL 16 is not capability-complete.
- Supply-chain decision: pinned Syft emits CycloneDX 1.6 JSON; pinned Grype requires a valid database
  no older than 24 hours and blocks fixed or unfixed High/Critical findings with no approved
  exception; pinned Cosign configuration permits only a digest reference and the repository's tag
  workflow under GitHub OIDC. PR 1A manifests can record only `pending_external_oidc`; setting a
  structural `verified` status is rejected until a later authorized cryptographic verifier exists.
- Qualification truth: under the same valid 2026-09-03 Grype database, both maintained official
  Python 3.12.14 Debian slim variants fail. Trixie reports 30 High/Critical matches (23 High, 7
  Critical; 24 unique CVEs), versus Bookworm's 39 (29 High, 10 Critical). Trixie is the lower-count
  immutable baseline, not a qualified artifact. The build passes wheel/image, non-root, exact
  migration replay, database-capability, and SBOM stages, then fails closed and emits no valid
  manifest. A clean release/security gate requires a different compliant constraint or explicit
  owner-labelled, expiring, evidence-backed exceptions.
- Lifecycle: add only release/build/migration contracts, tools, tests, and documentation; supersede
  duplicate static version declarations, checkout-only migration loading, and the open-ended
  `>=3.12` interpreter metadata/lock resolution with the approved Python 3.12-only target. Preserve
  every SQL byte, existing migration caller, ingestion contract, Evidence semantic, runtime
  composition path, downstream Think batch, and historical artifact. Retire/delete nothing and add
  no donor file or dependency.

## DEC-20260903-252 — Remediate the PR 1A runtime without vulnerability exceptions

- Status: implemented and locally artifact-qualified; external signature, deployment, production,
  Jira, runtime ingestion, and Think gates remain pending.
- Authorization: Sarthak Sharma, requesting project/change owner, 2026-09-03. In response to the
  reported Trixie failure, the owner authorized a separate PR 1A security-remediation boundary to
  broaden the official Debian-slim constraint and evaluate/pin a security-focused public Python
  3.12 runtime rather than create CVE exceptions. This grants no security sign-off for a deployment
  and no credentials, registry write, signature, production data, Jira, ingestion runtime, or Think
  authority.
- Context: the original exact Trixie candidate failed the unchanged fresh-Grype policy on 30
  High/Critical matches. Exact official Alpine 3.23 and 3.24 alternatives installed the locked
  application successfully and reduced that result to three High CPython findings, but remained
  non-green. At evaluation on 2026-09-03, versioned Chainguard Python 3.12 required account access
  and the initially evaluated Google Distroless images did not provide Python 3.12. An interim
  Azure Linux `base/python` runtime passed after offline removal of three unused packaging RPMs, but
  retained a shell and package manager. Final review then found the matching public Azure Linux
  distroless Python 3.12.14 image, providing the smaller policy-compliant credential-free runtime
  without a policy exception or scanner bypass.
- Runtime decision: retain Python 3.12.14, `linux/amd64`, UID/GID 65532, the frozen lock, wheel
  semantics, command surface, migrations, every existing non-base tool pin, and the vulnerability
  and signing policies. Use Azure Linux
  `base/python:3.12.14-1-azl3.0.20260825-amd64` at immutable digest
  `sha256:e78d836b08c26a523812686ca426c019a190d1d5c764aadf9e9fafffde5c72e9` only as the builder. Copy
  the isolated `/opt/fyralis` environment installed exclusively from the hashed lock and wheel into
  `distroless/python:3.12.14-1-nonroot-azl3.0.20260825-amd64` at immutable digest
  `sha256:62e947ec7edfe308b97cebfab4e89e413c66a63ffcb3c021cb25ff3b70332639` for the final runtime.
  The final stage has no shell or package manager, no installed pip, setuptools, or wheel package or
  executable, and no build command.
- Proof decision: the builder now parses its existing `fyralis release inspect` invocation and
  rejects an actual Python, target Python, platform, repository, or command-surface mismatch. The
  release policy v2 pins both base inputs; the manifest records the final base and the clean
  source-tree digest covering that policy and Dockerfile. The Docker contract requires the exact
  builder/runtime split, rejects every final-stage `RUN`, and rejects the enumerated `apk add`,
  `apt-get`, and `tdnf install` package-manager forms. The migration readiness probe executes
  `SELECT 1` over loopback TCP against the named disposable database rather than trusting
  server/socket-only readiness. Because the pinned scanner must download current public database
  metadata, the builder makes at most two additional attempts only while Grype emits no report.
  Any emitted output is parsed and judged exactly once; invalid/stale reports, tool failures after a
  report, and vulnerability findings remain immediate fail-closed results.
- Qualification: from one clean source revision, the deterministic wheel installs, the non-root
  image runs every approved command, and all 46 migrations apply twice under the dedicated migrator
  against pinned PostgreSQL 16 + pgvector. Pinned Syft emits CycloneDX 1.6 containing Fyralis 0.1.0.
  Pinned Grype 0.118.0, using a valid database built `2026-09-03T06:30:55Z`, reports zero matches and
  therefore zero High/Critical findings. The strict local manifest remains
  `pending_external_oidc`; this is component/release-artifact proof, not a signed or deployable
  release. That zero-match proof first completed on a clean pre-final revision. Two attempts to
  rebind it to amended revision `0e9a4af77e70b254270cbb5659888cfd2a05cf2c` reached the final SBOM
  but emitted no Grype JSON because one timed out on Anchore DNS and the next could not reach its
  resolved IPv6 endpoints; neither produced a report or manifest. Those failures remain evidence
  and are not substituted for the final retry-bearing revision's own clean report and manifest.
- Lifecycle: supersede only the blocked Trixie base pin, its unqualified candidate, the interim
  general-purpose Azure Linux final-stage candidate, server/socket-only migration readiness probing,
  and the shell-based final-stage smoke block. Post-build container command and runtime-inspection
  checks replace that smoke block. The bounded no-report-only scanner retry replaces the
  single-attempt external database fetch without changing report or vulnerability policy. Retire
  final-image shell, OS-package-manager, and installed
  packaging-tool/executable availability by replacing the general-purpose base; delete no source or
  package from the selected distroless final design. The builder stage is discarded and the final
  image begins with the vendor's distroless package set. Replace the unqualified single-base local
  release-policy v1 with v2 before first qualified publication; no signed/published artifact or
  supported N-1 policy consumer exists. Preserve manifest v1, the recorded
  Trixie/Alpine/general-purpose-base evidence, Python/version/lock/wheel semantics, every SQL byte
  and historical migration, CLI, signing and vulnerability policy, all
  Evidence/ingestion/Object/workflow/Think behavior, donor exclusion, and later phase gates. Add no
  Python/application dependency, compatibility path, feature flag, provider, connector, transport,
  persistence or database schema, worker, or runtime composition. The pinned Azure Linux builder
  and distroless runtime are the explicit external base supply dependencies replacing the Trixie
  image.
  PR 1B health probes must use exec-form Fyralis/Python commands, and operator diagnostics must use
  external or ephemeral tooling rather than assuming an in-container shell or OS package manager.

## DEC-20260903-253 — Treat assimilation and reconciliation as the existing Think-bearing roles

- Status: accepted for the PR 1B structural deployment contract; no Think activation or runnable
  production composition is authorized.
- Approval: Sarthak Sharma, requesting project/change owner, 2026-09-03. The owner explicitly chose
  to document assimilation and reconciliation as the existing Think-bearing roles. This approval
  resolves the Phase 1 role-model question only; it grants no model/provider selection, credential,
  external service, company data, production deployment, Jira, route claim, or Think activation.
- Evidence: the current application composition injects the same `SemanticLoop` into
  `AssimilationWorker` and `ReconciliationWorker`; those workers call the model-bearing semantic
  path directly. Creating a nominal standalone Think Deployment without a real dispatch boundary
  would misdescribe the executable architecture and add an unused identity and scaling surface.
- Decision: the closed deployment catalog contains `assimilation` and `reconciliation` as its only
  Think-bearing roles. They alone may declare the model credential class and are fenced by the
  global Think switch. There is no `think` command, Deployment, ServiceAccount, Secret reference,
  or consumer group. PR 1B leaves reconciliation's current route and Object-reconciliation
  responsibilities unchanged; any future topology split requires its own authorized decision and
  proof.
- PR 1B behavior: all role replica counts default to zero, and autoscaling, source intake, route
  release, migration, and Think default off. Every role's readiness and run commands fail closed
  because PR 1B defines only the
  process contract, not runnable ingestion or semantic composition. The chart and settings read no
  production credential and make no provider, transport, database, Object, access, or model call.
- Lifecycle: the decision supersedes only the proposed nominal standalone Think role in the Phase 0
  map. It preserves the existing assimilation/reconciliation workers, `compose_runtime`, semantic
  loop, provider interface, fixed-count downstream Think batching, migrations, persistence, and
  model behavior unchanged. Phase 2 owners replace the relevant non-semantic role placeholders only
  with their own runtime gates; assimilation/reconciliation production composition remains blocked
  until Phase 5 authorization/security proof and explicit Think authority. TODO-20260903-071 owns
  that cleanup. PR 1C and the Phase 1 deployment/recovery exit remain independently required.

## DEC-20260903-254 — Fence migration attempts and specify local recovery/access evidence

- Status: accepted for local/provider-free engineering only; external production qualification
  remains non-green.
- Approval: Sarthak Sharma, requesting project/change owner, 2026-09-03, accepted commit
  `fc2e675fcaa79aa3b3b303d3c64700126dfc899e` and its recorded tests and limitations as the local
  Phase 1 engineering gate. Acting in that role, he approved the release/platform, database,
  runtime/operations, and platform-security defaults for disposable local/provider-free
  development. This is not approval by any unnamed external owner and grants no publication/OIDC,
  cloud deployment, production security/recovery, real credential/data, registry push, Jira-live,
  route-release, or Think authority.
- Migration decision: require the exact installed migration-set digest plus a fresh 32-lowercase-hex
  attempt ID before deployed database I/O. Take the transaction advisory lock before ledger DDL and
  reject unknown identities, changed checksums, duplicates, and per-component non-prefix history.
  Keep the normal release free of migration resources; extract a stable ServiceAccount plus
  attempt-specific Job/Pod/NetworkPolicy only from an all-workloads-off render. The Job has a
  600-second deadline, no retry, TTL, or Helm hook, and only one in-cluster namespace/pod-label
  TCP/5432 egress shape. Cleanup/retry is explicit and a retry always receives a new attempt ID.
- Access decision: specify one strict policy for nine existing schemas, 72 objects, two Evidence
  functions, and six pre-created `LOGIN NOINHERIT` roles. The policy creates no role, credential,
  schema, or object. It revokes PUBLIC and mapped-role
  database/schema/relation/function/column ACLs, and rejects unexpected inventory/ownership, unsafe
  role attributes, memberships, unlisted grantees (including remaining column ACLs), custom default
  privileges in governed scope, and unapproved application schemas. Future ingestion roles remain
  CONNECT-only; backup is read-only;
  assimilation/reconciliation receive bounded existing-schema process privileges. Those broad
  grants are database-wide and do not establish RLS, tenant isolation, access-overlay correctness,
  or runnable-process compatibility.
- Artifact/compatibility decision: preserve release manifest v1 as the exact PR 1B/current manifest
  shape. Advance only runtime inspection to v2, directly validating/reporting migration,
  release-policy, and access-policy digests; wheel/source-tree digests transitively bind the policy
  bytes. PR 1B wheels without the policy remain readable. With no reviewed schema delta, accept only
  byte-identical migration inventories and report `exact_no_schema_delta`; any future expansion
  requires a separate reviewed compatibility record.
- Recovery decision: provide library-only local primitives for PostgreSQL 16 + pgvector 0.8.6
  exported-snapshot custom backup, strict exact-inventory/archive-TOC validation, fresh-target
  single-transaction restore, exact database-state comparison, and an unsigned canonical
  exclusively created mode-0600 observation receipt. The receipt derives TOC/tool identity from the
  captured archive and deliberately contains no synthetic `passed` assertions or unrelated
  migration-attempt identity. The module exposes no arbitrary production-target entry point or CLI;
  its library primitives accept caller-supplied connection settings for the disposable proof.
- Rollback decision: roll back the whole application/chart artifact while retaining forward schema
  history. Never edit/delete ledger rows or use down migrations; a future schema delta must prove
  explicit N-1 compatibility before this rule can admit it.
- External approvals still pending: an authorized external release/platform owner must approve and execute exact-candidate
  N/N-1 rollout/rollback and migration lifecycle; a named database/security owner must approve role
  names, grants, administrator invocation/receipt, and later RLS; a named runtime/operations owner
  must approve recovery custody/PITR/RPO/RTO and execute the runbook; a named platform/security owner
  must prove cluster admission, DNS/CNI/IAM/Secret/topology behavior; and an authorized
  publication/OIDC owner must produce and verify the exact signature. Until all applicable Phase 1
  evidence exists, all roles remain unavailable and PR 2A-live or deployed ingestion is prohibited.
- Lifecycle: add the access-policy/recovery modules, attempt fixture, runbook, and focused tests;
  modify migration CLI/ledger verification, Helm attempt resources, release inspection/build checks,
  deployment validation, and records. Supersede DB-URL-only deployed invocation, stable completed
  Job reuse, permissive ledger replay, and runtime release inspection v1 before any supported
  consumer. Retire or delete no production path or historical evidence. Preserve manifest v1, all 46 SQL bytes,
  repository-only `scripts/migrate.py`, core dependency direction, Evidence/Object/workflow/Think
  semantics, fixed-count downstream Think batching, disabled roles, donor exclusion, and every
  later gate.

## DEC-20260903-255 — Split Jira acquisition into provider-free and live qualification

- Status: accepted for PR 2A-local implementation; PR 2A-live and every production gate remain
  pending.
- Approval: Sarthak Sharma, requesting project/change owner, 2026-09-03. The owner authorized public
  image pulls, a disposable local cluster, synthetic credentials, sanitized/synthetic data, and one
  local PR 2A-local commit. Every cluster, database, credential, volume, namespace, and test resource
  must be disposable. No real Jira contact, cloud deployment, registry push, real signing identity,
  production credential/data, or external write is authorized.
- Decision: PR 2A-local implements only a disabled-by-default, read-only Jira acquisition library.
  Its installation contract carries an external secret reference but no secret value; executable
  qualification accepts only a literal loopback endpoint. The client builds only allowlisted,
  bounded GET search requests, uses bounded pagination/backfill/retry/timeout/response-size limits,
  respects a bounded numeric `Retry-After`, rejects redirects and environment proxies, treats
  malformed responses fail-closed, and classifies `403`/`404` as access-or-existence-unknown rather
  than deletion.
- Cursor decision: generation-fenced ownership and checkpoint behavior is proved with process-local
  state and an exact page-digest synthetic capture acknowledgement. This demonstrates ordering,
  stale-generation denial, lease exclusion, crash-before-commit resume, and idempotent local commit.
  It is explicitly not durable S3/Kafka custody and cannot authorize a live provider cursor advance.
  PR 2B must replace this local acknowledgment with the approved durable raw-custody receipt before
  provider runtime or real cursor advancement.
- Live split: PR 2A-live later requires one consenting company's site, immutable project scope,
  approved authentication/permissions, revision/move/delete behavior, rate-limit behavior, history
  scope, inventory completeness, and freshness, plus the unchanged external deployment gate. Facts
  proved only by the mock remain named live-qualification requirements, not compatibility claims.
- Lifecycle: add `fyralis.connectors.jira` acquisition types/errors/client/poller/process-local state,
  sanitized immutable fixtures, deterministic loopback mock tests, and governing records. Modify no
  deployed role, chart, command, dependency, database schema, Evidence/Object/access/workflow/model
  runtime, or existing connector. Supersede only the plan's unsplit PR 2A ordering and its claim that
  no safe provider-free acquisition work could precede external gates. Preserve PR 0C's pure adapter,
  all canonicalization/command semantics, donor exclusion, disabled roles, downstream Think batching,
  and every production gate.

## DEC-20260904-256 — Prove raw-custody ordering before selecting infrastructure products

- Status: accepted for PR 2B-local under the requesting owner's standing local/provider-free split;
  durable runtime custody remains pending.
- Authority: Sarthak Sharma, requesting project/change owner, authorized subsequent safe
  local/provider-free boundaries on 2026-09-03; this decision was recorded on 2026-09-04. It grants
  no infrastructure product selection, external access/write, production credential/data,
  deployment, durable-custody, route-release, or Think authority.
- Decision: bind one trusted capture ID to tenant, source instance, installation, and generation;
  derive one opaque immutable object key and broker message key from that basis. Store exact raw
  bytes conditionally, publish only their object reference/digest through a versioned message, and
  accept a cursor commit only after both independently returned receipts validate. Same identity and
  bytes replay idempotently; changed bytes under the same identity conflict.
- Local limit: memory object/broker implementations and broker positions prove only component
  ordering, crash points, receipt integrity, and idempotency. They are not S3, Kafka, persistence,
  production custody, or provider compatibility. PR 2B-runtime owns product/library/topology,
  credentials, persistent leases/cursors, and recovery qualification.
- Lifecycle: add `connectors.runtime` contracts/core/fakes and custody tests; extend only the
  provider-free Jira state with a raw-receipt commit. Preserve its synthetic acknowledgment as
  PR 2A test support, but prohibit it from runtime composition under TODO-20260903-073. Change no
  dependency, deployment, migration, Evidence, normalization, Object, access, route, or Think path.

## DEC-20260904-257 — Prove raw normalization delivery before selecting broker products

- Status: accepted for PR 2C-local under the requesting owner's standing local/provider-free split;
  durable runtime delivery remains pending.
- Authority: Sarthak Sharma, requesting project/change owner, authorized subsequent safe
  local/provider-free boundaries on 2026-09-03; this decision was recorded on 2026-09-04. It grants
  no Kafka/S3 product selection, external access/write, production credential/data, deployment,
  Evidence write, route release, or Think authority.
- Decision: decode only the strict canonical raw-capture message, re-read and digest-check the
  referenced object, then produce deterministic normalized-envelope or typed control bytes. Commit
  a raw offset only after every output has a matching broker confirmation; malformed/corrupt input
  commits only after a metadata-only DLQ confirmation. Replay uses stable output identities and a
  broker position cannot acquire a different completed outcome.
- Jira mapping: one nonblank sanitized ADF description becomes one ticket snapshot. Native issue ID
  is the item key; the UTC-normalized Jira `updated` instant is the full-snapshot revision key and
  exact integer-microsecond order; native project ID becomes the typed primary Project claim; access
  comes only from trusted installation policy. Empty description emits `empty_description` control,
  never blank Evidence or deletion. Equal revision identity with changed content retains one command
  identity so the later coordinator can fail closed on candidate conflict.
- Local limit: memory object, normalized/control/DLQ broker, and offset implementations prove only
  deterministic mapping, receipt ordering, retry, and crash points. PR 2C-runtime owns actual broker
  products, persistent offsets, topic policy, redrive operation, credentials, and recovery proof.
  Jira ADF/provider shapes beyond the sanitized strict subset remain PR 2A-live qualification facts.
- Lifecycle: add the Jira normalizer, provider-neutral delivery contracts/core/fakes, immutable
  expected fixture, focused tests, and records. Extend trusted command derivation only with the same
  five-field producer-assertion entry point; the EvidenceCandidate derivation delegates to it and
  retains identical semantics. Modify no dependency, deployment, migration, database, Evidence,
  Object, access, readiness, route, workflow, or Think path. Retire nothing; preserve raw custody,
  PR 0C adaptation, donor exclusion, disabled roles, downstream Think batching, and all live gates.

## DEC-20260904-258 — Keep normalized custody durable and route readiness fail-closed

- Status: accepted for PR 2D-local under the requesting owner's standing local/provider-free split;
  normalized-consumer runtime composition and every external gate remain pending.
- Authority: Sarthak Sharma, requesting project/change owner, authorized subsequent safe
  local/provider-free boundaries on 2026-09-03. This decision grants no Kafka/S3/Jira live access,
  production data/credentials, deployment, Object resolution, authorization release, or Think.
- Decision: after strict decode, version pin, trusted Jira adaptation, local command derivation, and
  canonical Evidence append, persist exact command basis, candidate digest, Evidence/route identity,
  normalized broker coordinates and raw lineage. A routed append is acknowledgement-eligible only
  after one immutable delivery receipt and one uniquely keyed recoverable
  `PENDING_GROUNDING` work item agree. Historical/revision-conflict appends are durable
  `NO_ROUTE_COMPLETE`; malformed, stale, conflicting, or alternate-command deliveries are durable
  quarantine outcomes.
- Claim fence: the coordinator alone attaches `source_ingestion_v1`. The Evidence package owns a
  missing-row-deny route-decision projection, so Evidence has no reverse import/dependency on
  ingestion. Singular and exact-ID claim paths require an explicit `READY_FOR_THINK` decision;
  PR 2D-local creates no such decision or writer. Existing NULL-policy routes retain their behavior.
- Resume and isolation: exact redelivery reconstructs and compares all immutable authority,
  command, candidate, route, claim and lineage fields, while reading mutable grounding/readiness
  separately. A different tenant cannot reuse one normalized broker position. Coordinator database
  rights are explicit per table and exclude readiness promotion; production RLS remains Phase 5.
- Local/runtime split: PR 2D-local uses only sanitized bytes and disposable PostgreSQL and returns
  an acknowledgement-eligible result. PR 2D-runtime must select and qualify Kafka-compatible
  consumption, durable offset commit, pools/RLS, deployed composition, and cross-process recovery.
  No broker offset is advanced by this local library.
- Lifecycle: add two forward-only migrations, coordinator/outcome contracts, the Evidence route
  fence and focused PostgreSQL tests; update migration/release inventory and coordinator grants.
  Preserve all prior migrations, existing Evidence digest/revision semantics, NULL-policy routes,
  fixed-count downstream batching, donor exclusion, disabled roles and historical proof artifacts.
  Delete or retire nothing.

## DEC-20260906-259 — Preflight exact mandatory context before trial Think

- Status: accepted for the provider-free Slack/Notion scale boundary; company data, paid continuation
  and production activation remain separately gated.
- Authority: Sarthak Sharma, requesting project/change owner, authorized the provider-free large
  Slack/Notion rehearsal and the smallest fixes needed for a smooth company trial on 2026-09-06.
- Decision: the active trial preflight calculates the same mandatory character components as
  Retrieval—Evidence content and locator, each distinct source descriptor, and each distinct bound
  Object with aliases. It records that content-free cost per fixed batch and rejects before writing
  a receipt or claiming work when any batch exceeds the configured bootstrap limit. Batch size is
  selected before canonical import and remains the existing fixed-count downstream Think setting;
  this change adds no adaptive runtime batching or Evidence summarization.
- Contract decision: preserve `trial-think-preflight-v1` as historical evidence, but execute only
  the new `trial-think-preflight-v2`. V2 adds mandatory-context cost and both scripted/live trial
  controllers reject V1. Never rewrite historical V1 receipts in place.
- Lifecycle: add V2 plan contracts and focused overflow/compatibility tests; modify only the trial
  planner, runbook, expedited plan and learning records. Supersede V1 for execution, retire/delete
  no receipt or runtime path, and preserve canonical Evidence, Object bindings, Retrieval budgeting,
  Semantic prompts, State behavior, fixed-count batching and every production gate unchanged.

## DEC-20260906-260 — Ground trial actors by source identity and entities by an explicit catalog

- Status: accepted for the temporary Slack/Notion trial lane only; it is not the production Phase 3
  grounding or Phase 5 authorization design.
- Authority: Sarthak Sharma, requesting project/change owner, selected the recommended bounded
  actor/entity grounding upgrade on 2026-09-06 before the company-data trial.
- Decision: register one Person Object per tenant, source instance and provider actor ID, without
  claiming cross-source identity. Bind each author-bearing Evidence to that exact source reference
  in addition to its required container. An optional strict catalog may give actor Objects readable
  labels and seed typed Objects/aliases. Only deterministic longest, non-overlapping, unambiguous
  exact mentions bind; collisions abstain. Do not use fuzzy matching, unrestricted NER, model calls,
  guessed email identity or automatic merges.
- Receipt and readiness: new imports emit `trial-canonical-import-v2`, commit the catalog digest and
  separately count required container, actor and curated-entity bindings. Think preflight requires
  one trusted container binding per Evidence, aggregates all resolved Object IDs and budgets their
  names/aliases. Historical V1 receipts stay readable; their databases are not compatible with the
  new Evidence source header and must not be reused.
- Lifecycle: add trial catalog/example/tests and V2 receipt; modify only trial adapters, importer,
  preflight, CLI, runbook and records. Supersede V1 for new trial imports while preserving its parser
  and historical artifacts. Preserve migrations, canonical Object/State semantics, provider reads,
  access behavior, fixed-count batching and every production gate. The requesting project/change
  owner retains cleanup responsibility under TODO-20260906-076.

## DEC-20260906-261 — Discover private Slack scope through consenting user authority

- Status: accepted for the temporary company-trial onboarding lane only; this is not production
  Slack authorization or approval to process any company's data.
- Authority: Sarthak Sharma, requesting project/change owner, selected a customer-owned internal
  Slack app, requested DM coverage, and authorized a temporary HTTPS callback tunnel on 2026-09-06.
  Actual company consent, each Slack user's authorization, provider credentials and model-data
  egress remain external live gates.
- Decision: use a human user OAuth token for private-channel, DM and group-DM discovery rather than
  pretending a bot or workspace administrator can see every conversation. Discovery records the
  exact workspace and authorizing user, returns only provider-visible resources, requires explicit
  selection, and generates a disabled configuration containing an environment secret reference but
  no token. A bot token is rejected whenever private-conversation discovery is requested.
- Notion and output boundary: discover only pages returned by Notion's shared-content search;
  canonicalize UUID spellings before selection. Inventory/configuration files are immutable on
  collision and mode 0600 under a mode-0700 directory. OAuth exchange and token storage remain
  TRIAL-6B; private-message acquisition/normalization remains TRIAL-6C.
- Lifecycle: add provider discovery contracts/clients, bounded JSON POST, configuration builders,
  public contract snapshots and focused tests. Preserve existing capture, Evidence, Object,
  batching, State and Think behavior. Add no migration, runtime dependency, provider write, donor
  import, OAuth callback, deployment role or production-readiness claim. Remove the temporary
  onboarding lane under TODO-20260906-076 after the governed production path replaces it.

## DEC-20260906-262 — Keep trial OAuth local, user-scoped and fail-closed

- Status: accepted for the temporary provider-free onboarding implementation only; real company
  authorization, tunnel execution and production identity/security remain separately gated.
- Authority: Sarthak Sharma, requesting project/change owner, authorized the customer-owned internal
  Slack app, DM inclusion and temporary HTTPS callback-tunnel implementation on 2026-09-06.
- Decision: the V1-owned onboarding server binds only to literal loopback and relies on a separately
  operated approved HTTPS tunnel. Slack requests only the exact human-user scopes needed for public,
  private, DM and group-DM reads; its generated customer-owned manifest has no bot, event or Socket
  Mode capability. Notion uses its OAuth page picker. Provider-bound OAuth state expires in ten
  minutes and is consumed exactly once before a non-retried code exchange. An optional expected
  workspace assertion rejects a wrong tenant before token storage.
- Historical Secret/UI boundary: client secrets are environment references; the original provider
  tokens were written to a mode-0600 plaintext disposable file below a mode-0700 directory. DEC-20260906-266
  supersedes that storage with an encrypted vault while preserving that all returned contracts and
  diagnostics are token-free. A one-time operator bootstrap establishes a Secure, HttpOnly,
  SameSite=Strict session; resource selection requires that session and the exact public origin.
  Provider text is escaped. Selection emits existing disabled installation contracts and cannot
  name an undiscovered resource. This boundary supports one consenting Slack user only and cannot
  see unrelated employees' DMs.
- Lifecycle: add OAuth/service/HTTP modules, two token-free operator scripts, one safe example,
  focused mock tests and runbook/plan/learning records. Modify deterministic private-config output
  to sort unordered allowlists. Supersede or retire nothing; preserve capture, normalization,
  Evidence/Object import, fixed-count Think, migrations, deployed roles and production gates.
  TRIAL-6C must prove selected private-conversation capture; TODO-20260906-076 owns removal.

## DEC-20260906-263 — Persist only selected private Slack conversation metadata

- Status: accepted for the temporary provider-free Slack/Notion trial lane only; live company
  access and production authorization remain separately gated.
- Authority: Sarthak Sharma, requesting project/change owner, authorized continued local/provider-
  free implementation after selecting the customer-owned Slack user-OAuth path and DM inclusion on
  2026-09-06.
- Decision: a Slack installation records the exact set of selected conversation kinds. Public-only
  configurations preserve the pre-TRIAL-6C digest and paginated public inventory behavior. Any
  private-channel, DM or group-DM configuration requires human-user authority and captures metadata
  through one bounded `conversations.info` read per selected ID. It must not persist the broad
  private inventory used temporarily by the operator's discovery UI. Provider-returned kinds must
  fit the configured set before history is read.
- Normalization: private/DM/MPIM records reuse the established `slack.channel.id` container
  namespace for compatibility, while adding `slack_conversation_kind` and deterministic DM/group-DM
  display labels. Existing source-scoped actor grounding applies unchanged. Thread parents repeated
  by `conversations.replies` remain explicit normalized skips, and semantic duplicate detection
  remains independent of raw-page lineage.
- Lifecycle: add one backward-compatible configuration field and focused sanitized/private tests;
  modify Slack selected metadata acquisition, normalization, onboarding output, public snapshots,
  the opt-in spammer gate and records. Supersede or retire nothing. Preserve public-only digest and
  Evidence behavior, local raw/spool custody, V2 import/grounding, fixed-count Think, migrations,
  deployed roles and all live/production gates. Multi-user DM aggregation remains unimplemented.

## DEC-20260906-264 — Parallelize only independent trial acquisition resources

- Status: accepted for the temporary provider-free Slack/Notion trial lane only; live provider
  throughput and production operation remain separately gated.
- Authority: Sarthak Sharma, requesting project/change owner, authorized continuing the expedited
  ingestion work and selected bounded acquisition concurrency on 2026-09-06.
- Decision: add an explicit one-to-16 acquisition-worker limit that defaults to one. Slack may
  acquire different selected conversation histories and different reply threads concurrently, and
  Notion may acquire different selected root trees concurrently while claiming each overlapping
  block resource once. Pagination/checkpoint progression inside one resource remains sequential.
  Every worker shares atomic total request and provider-content bounds, honors existing retry and
  `Retry-After` behavior, and contributes stable resource identities to canonical sealing.
- Compatibility and operation: omit the worker field from configuration authority only at the
  historical default of one. A non-default worker count changes the authority digest and therefore
  requires a fresh capture root. Recommend four—not the maximum—for the disposable scale trial;
  lower it when provider rate-limit evidence requires. Concurrency is not a quota bypass and makes
  no production throughput claim.
- Lifecycle: add two strict limit fields and focused barrier/compatibility tests; modify shared HTTP
  attempt accounting and the two temporary acquisition loops. Supersede, retire or delete nothing.
  Preserve raw custody ordering, normalization, canonical Evidence/Object semantics, fixed-count
  downstream batching, deployed-role defaults and every live/production gate. Distributed leases,
  Kafka/S3 runtime and continuous ingestion remain outside this boundary.

## DEC-20260906-265 — Pace concurrent source requests through one shared monotonic schedule

- Status: accepted for the temporary provider-free Slack/Notion trial lane; real provider behavior
  and production quota coordination remain separately gated.
- Authority: Sarthak Sharma, requesting project/change owner, authorized the Notion seeding and
  pacing preparation on 2026-09-06.
- Decision: `SourceHttpLimitsV1` may specify a zero-to-60-second minimum interval in milliseconds.
  One source client serializes request-start reservations across all acquisition workers and retry
  attempts using a monotonic clock. The request budget is reserved before pacing, `Retry-After`
  remains authoritative, and credentials/body bytes never enter diagnostics.
- Compatibility and operation: zero is the historical default and is omitted from Slack/Notion
  authority digests. Any nonzero value changes capture authority and requires fresh custody. Use
  350 ms with two workers for the real Notion rehearsal; treat observed `429` or latency evidence as
  reason to slow down, never to bypass provider limits.
- Lifecycle: add one strict shared HTTP field and focused concurrent pacing tests; modify provider
  configuration digests, public snapshots, the expedited plan and runbook. Supersede, retire or
  delete nothing. Preserve pagination, custody, normalization, canonical import, batching and Think.

## DEC-20260906-266 — Handoff direct tokens through an encrypted vault and remove trial-only live volume caps

- Status: accepted for the controlled Slack/Notion company-trial handoff only; it is not production
  credential management, source authorization, deployment or Think activation.
- Authority: Sarthak Sharma, requesting project/change owner, authorized a complete tester handoff,
  selected direct token entry instead of requiring the onboarding UI, and directed that artificial
  trial-only model batch/call limits be removed on 2026-09-06. Company consent, actual provider/model
  credentials and permission to process a specific company's data remain external inputs.
- Credential decision: the primary handoff accepts one Slack human-user `xoxp` token and one Notion
  internal-connection token only through hidden terminal prompts. GPG symmetric AES-256 encryption
  stores them in one mode-0600 vault below protected local storage; the vault passphrase is never
  written by Fyralis. Discovery, configuration and capture resolve the vault automatically. Plaintext
  disposable OAuth token JSON is retired, and the primary handoff no longer requires manual
  token-to-environment copying. The lower-level environment resolver remains only for compatibility
  with existing local tests/tools until TODO-20260906-076 retires the trial lane. The loopback OAuth
  UI remains optional, writes the same encrypted vault and is not required by the handoff.
- Scope decision: provider-visible inventories are protected and token-free; only reviewed IDs can
  generate disabled source configurations, and a separate acknowledged step activates immutable
  copies. Slack uses a user-scoped, no-bot/no-write app for the consenting user's public/private/DM
  visibility. Notion uses a read-only internal connection with explicit content access. A composed
  allowlisted Slack-export command provides the already-designed large-history fallback.
- Think decision: new preflights carry no default stage-batch ceiling. New live executions emit a V2
  receipt, process every pending frozen fixed-count batch when no optional operator partial count is
  supplied, and derive their physical-call maximum from the existing Semantic per-batch behavior.
  Data egress and the frozen preflight's exact full-plan ceiling must both be acknowledged; that
  acknowledgement remains stable across partial/resumed executions while each receipt records its
  smaller run-specific maximum. Historical one-batch V1 receipts remain parseable; no existing
  model prompt, State rule or fixed-count batching changes.
- Lifecycle: add credential/handoff commands, one static Slack manifest, a concise company runbook,
  encrypted-vault/direct-selection/export/full-drain tests and V2 receipt. Modify trial composition,
  positive Slack history validation, safe large-corpus examples and records. Handoff generation uses
  the contracts' existing 10,000,000-item safety ceilings rather than lower trial sample defaults;
  exhaustion fails closed and does not silently truncate. Preserve all migrations and canonical
  Evidence/Object/State behavior, production route fences and production gates. TODO-20260906-076
  continues to own replacement by hosted OAuth, a managed secret store and the governed Phase 2–5
  runtime.
## DEC-20260901-245 — Freeze one bounded 1,000-signal Scientific Learning scale lane

- Status: runner and focused checks implemented; the first immutable provider-free execution failed
  one control-model answer invariant, its narrow repair is complete, and a fresh preflight remains
  required before live.
- Context: the 200-signal v7 run completed every runtime and Learning path but its receipt was red
  only because the correct source-detail answer cited the exact discovered Evidence without asking
  for a redundant Search. Scaling the hard-coded 200 wrapper directly would also miscount batches
  and checkpoints, omit the scale configuration from the runtime digest and exhaust its semantic
  call cap.
- Decision: add one versioned 1,000-assimilation wrapper with fifty batches of twenty, one separate
  revision probe, restart at 500 and caps of 120 semantic plus 180 Learning calls. Reuse the same
  automatic-v7 runtime and frozen source generator; do not loop the 200 run or monkeypatch launch
  configuration outside the digest.
- Proof contract: Retrieval must discover the expected Evidence and the answer must cite that exact
  Evidence; an additional model Search is optional when discovery already supplied it. Quality
  artifacts retain `base_receipt_digest` separately from their own immutable `receipt_digest`.
  Live preflight validation requires exact Git commit, and scale runtime bytes include migration
  manifest, migration 020 and migration runner.
- Lifecycle: preserve the 200 receipt and its red invariant unchanged. The new scale kind, paths,
  preflight and receipts are separate artifacts. No State, Learning, Retrieval, provider, database
  or benchmark semantic contract changes. Stop at either call cap rather than widening authority.
- First-preflight adjudication: all 1,000+revision, batch, restart, Learning, access, replay and
  preservation gates passed with zero calls. The sole red answer had the exact requested Evidence
  already issued but the deterministic control required a prior Search before selecting it. Remove
  only that control-model prerequisite, preserve the failed preflight, and require new committed
  bytes plus a new immutable preflight path; do not weaken the citation invariant.

## DEC-20260901-246 — Keep Investigation routing authority complete and make discovery backlog-aware

- Status: implemented and focused-provider-free proven; fresh v8 scale preflight and live
  qualification remain pending.
- Context: the first 1,000-signal live run stopped at checkpoint 140 after a valid empty-focus
  Investigation. Its trajectories issued nine Project Objects, while the distinct learned-belief
  owner-candidate list retained only eight. Fallback derived a route from the ninth trajectory and
  then incorrectly validated only against owner candidates. The run also opened repeated
  source-status-disagreement Investigations because discovery could not see existing questions.
- Decision: keep learned-belief ownership and Investigation routing as separate authority sets.
  Focus may name any Object issued through an owner candidate or trajectory entry; an invented
  Object still fails. Freeze every visible open Investigation question into discovery and require
  covered broader, narrower or reworded hypotheses to be dismissed unless they test a materially
  distinct condition, outcome or falsifier.
- Scale boundary: retain one true semantic view of each width-20 batch. Reject trigger-splitting
  without durable partition/search/replay semantics. Set only the 1,000-signal lane's rendered
  prompt envelope to 150,000 characters after the failed run reached 87,480 characters; retain the
  120 semantic, 180 Learning and production prompt defaults unchanged.
- Lifecycle: advance Scientific Learning to v8/prompt v10 through migration 021 and a new immutable
  preflight path. Preserve v2-v7 rows, migrations, provider-free receipts, the failed live bundle
  and its testing/queued seeds. Add no fuzzy index, background dedup call, State filter, alternate
  batch writer or compatibility branch. TODO-20260901-069 owns a principled prompt-bound contract
  before larger scale or production claims.
- Proof: exact nine-owner empty-focus persistence and invented-Object rejection, visibility-scoped
  open-question persistence/replay, prompt suppression, provider parsing, migration replay, scale
  configuration, Ruff, strict mypy, public snapshot and diff checks pass. No broad suite or provider
  call ran.

## DEC-20260901-247 — Bound presentation and provider calls without changing semantic authority

- 2026-09-03 amendment: DEC-20260903-262 supersedes the State presentation-only ranking and
  all-referenced-entry detailed exemption. Historical proof below remains unchanged; localized
  repair and Learning batching are preserved.
- Status: implemented and focused-provider-free proven; no fresh preflight, live/provider or
  production qualification is implied.
- Context: the first 1,000-signal live lane reached 87,480 rendered assimilation characters after
  140 signals because every active observed State entry was detailed and mandatory to review. A
  repair retry could repeat most of that context for a small rejected subset. Automatic Learning
  separately issued one hypothesis provider call per frontier seed even though up to four seeds
  share one frozen checkpoint context. The temporary 150,000-character scale allowance contained
  the symptom but did not bound either amplification source.
- Decision: route the already-authorized frozen State snapshot deterministically for assimilation
  and reconciliation. Keep up to 24 nominal entries detailed by exact target, grounded Object and
  lexical relevance; force synthesized and affected-existing/referenced-close-only entries to stay
  detailed even above that budget. Present the rest as a compact exact-identity catalog. Require
  explicit currentness review only for detailed observed entries; catalog entries remain issued and
  mutable but are preserved by default. Question turns remain fully detailed.
- Repair and Learning: a State-only semantic repair sees only the rejected calls, target current
  State and minimum issued Evidence/source/Object closure, then the trusted runtime recombines the
  result with accepted calls and revalidates it against the complete frozen turn before one atomic
  write. Scientific Learning v9/prompt v11 tests one frontier of up to four explicit seeds in one
  batched hypothesis provider turn per round while preserving each seed's attempt, Search,
  admission, terminal outcome and replay. CompanyYear requires result count and order to match the
  frozen frontier before journaling.
- Lifecycle: add deterministic detailed/catalog routing, localized repair projection and the
  bounded hypothesis-batch contract. Modify semantic turn construction, required-review
  derivation, repair finalization, provider projection, Scientific orchestration and CompanyYear
  frontier execution. Supersede all-State mandatory detailed review, full-context repair retries and
  per-seed hypothesis provider calls in the automatic frontier. Retire the scale-only
  150,000-character allowance and restore the standard 100,000-character fail-closed ceiling.
  Preserve full frozen mutation authority, true width-20 outer batching and atomic cursor advance,
  State/Search semantics, per-seed durability, checkpoint timing and journal shape, question detail,
  every historical migration and failed receipt, and `run_next_seed` for non-batched callers. Add no
  canonical authority, State schema, durable index or background selector.
- Proof: focused provider-free tests cover 24-detailed/six-catalog routing, hard-required overflow,
  exact required review, question-mode detail, deterministic replay, localized repair with frozen
  siblings and atomic recombination, one multi-seed provider turn and one ordered CompanyYear batch
  call. Migration 022 isolates retained versions. No broad suite, preflight or provider call ran.
- V9 live follow-up: the fresh 200-signal pilot showed that one learned output can pass the batch
  schema yet select fewer than two distinct trusted `episode_id` values, aborting valid siblings.
  Scientific Learning v10/prompt v12 retains the conservative Object-level identity, states the
  exact distinct-episode rule and terminalizes only that seed as nonwriting `no_candidate` with
  reason `insufficient_independent_episodes`. Migration 023 isolates v10 and is included in active
  runner digests. Focused episode, prompt, migration and scale-configuration checks pass; the failed
  v9 artifacts remain immutable, and fresh v10 preflight/live qualification remain pending.

## DEC-20260901-248 — Require revision Evidence to address the issued State question

- Status: implemented in State-only prompt v42 and focused-provider-free proven; no fresh preflight,
  provider call, live scale or production qualification is implied.
- Context: the stopped 1,000-signal live lane preserved two revisions in which generic `complete`
  and `needs follow-up` Evidence changed existing `release_readiness_status` lineages. The Evidence
  was grounded to the correct Project and the model used unresolved synthesis, but no cited record
  addressed release readiness, approval or deployment.
- Decision: for a revision of a dimension containing meaningful non-generic tokens, require at least
  one of those anchors in its basis Evidence. If this diagnostic rejects one revision, repair must
  KEEP the entry and may ADD at most one distinct question from exactly the rejected Evidence.
  Freeze Object, call slots, siblings, support and Evidence authority, then validate the recombined
  turn. Leave all-generic dimensions revisable.
- Boundary: this lexical check is a conservative corruption guard and may false-reject synonyms or
  paraphrases without shared tokens. Structured predicate/relation/participant identity remains
  deferred under TODO-20260901-071.
- Lifecycle: modify direct-State admission, localized repair guidance/validation, State-only prompt
  version and focused regressions. Supersede grounded-handle authority as sufficient proof that
  revision Evidence addresses the question. Add no State schema/field, migration, provider tool,
  model call or new authority. Preserve protocol v30, Scientific Learning v10/prompt v12,
  bitemporal history, historical migrations and all passed, failed and operator-stopped receipts.
- Live follow-up: the first v42 live repair correctly returned KEEP plus optional ADD, but prepended
  the required KEEP before an existing frozen KEEP. The contract does not give that position
  meaning. Trusted validation now accepts the required KEEP anywhere only when removing it restores
  the exact frozen KEEP sequence. All other frozen semantics remain exact. This runtime-only repair
  preserves prompt v42/protocol v30 and needs no schema, migration or new compatibility path. The
  stopped run remains immutable and the ordering fix has focused provider-free proof only.
- ADD follow-up: the next direct live lane crossed both prior failures and restart 500, then exposed
  the same question-address gap on creation: batches 24-25 added catch-all `project_status`
  dimensions with no meaningful semantic anchor. State-only prompt v43 extends the v42 lexical
  guard to ADD. Every new dimension needs a non-generic anchor in its basis Evidence; catch-all
  generic dimensions remain Evidence. Constrained repair may remove or replace only the
  offending ADD with a same-basis anchored ADD. Add no typed identity, schema, migration or authority;
  preserve protocol v30 and the v42 REVISE behavior. This has focused provider-free proof only until a fresh
  committed-byte run starts from signal one.

## DEC-20260901-249 — Govern new State by exact signal-origin capability, not lexical overlap

- Status: implemented with focused provider-free proof; full suite and live qualification unrun
  under the user's no-heavy-tests constraint (TODO-20260901-072).
- Decision: catalog v3 declares `native_fact` or `explicit_act` per exact native content projection.
  Missing capability is deny. Every normal ADD declares one origin, and every establishing Evidence
  item must permit it. Ten of 48 projections allow native facts, seven allow explicit acts and 31
  default-deny. No source-brand conditional or new model call is introduced. Epistemic form, Object
  grounding, currentness and source independence still apply.
- Replacement: retire v43 ADD lexical admission and its diagnostic/repair wording. Preserve v42
  REVISE question addressing. Required ADD origin advances State-only prompt/protocol to v44/v31
  and the shared general path to v41/v18. Catalog projection, provider schema/parser, reconciler,
  deterministic producer, evaluation declarations and current public contract snapshot are aligned.
- Repair: only remove an unauthorized ADD or correct its origin; freeze its statement, question,
  lifecycle, epistemic form, Evidence, Object, call slot and authorized sibling operations. Full
  admission still precedes atomic persistence. Review exposed mixed errors falling back to generic
  repair and long diagnostics hiding origin failures. Mixed origin/other diagnostics now terminate
  with `state_add_origin_repair_mixed_scope` before writing; origin-only scopes retain one stable
  diagnostic plus exact call ordinals. Empty cold-start ADD-only calls still fail closed.
- Lifecycle: add enum/catalog metadata and model-authored origin; modify the paths above, runner
  digest inventory, focused fixtures and lifecycle records. Remove the ADD lexical validator and
  replace its test file with origin tests. Retire summary-to-ADD replay pseudo-upgrades; incompatible
  historical responses are reported, never assigned invented origins or Evidence. Preserve all
  historical receipts/gold/migrations and existing State rows. No database schema, migration,
  configuration switch, index, queue, service, normal-path call or Learning v10/prompt-v12 change.
- Proof: focused schema/parser/catalog/admission tests; a real PostgreSQL width-20 semantic batch
  with valid and denied ADDs plus existing REVISE/KEEP, one normal plus one existing repair call,
  zero writes before repair and one final atomic effect. Selected checks also preserve historical
  document citation revocation and source-revision behavior. This is not full production-path or
  live speech-act qualification.
- Boundary: permission does not prove that prose really describes a permitted act. Untyped document
  sections and legacy synthetic signal types remain Evidence and cannot originate new State.
  Do not broaden their authority to restore old assay scores. Existing-State consumption remains
  supported; old response replay requires its pinned runtime. See the implementation plan for checks.

## DEC-20260902-250 — Capture bounded redacted error detail at the existing CLI boundary

- Status: implemented; 58 focused provider tests pass; bounded diagnostic comparison complete.
- Context: marker-only logging lost the contents of nested CLI error items and could not explain
  two hypothesis timeouts. The user authorized the smallest diagnostic change and a maximum of
  three sequential calls plus one isolated control, preserving request and execution settings.
- Decision: use the existing observer to retain up to 2,000 characters of credential-redacted
  stderr/error text, including nested error messages; preserve emitted correlation IDs, usage
  counters and process identity. Exclude reasoning, agent-message and tool-output bodies. Treat
  artifacts as private because pattern redaction cannot classify all sensitive free text.
- Lifecycle: supersede section 23's marker-only/no-stderr-excerpt policy, not its raw-stream
  exclusion. Keep existing event names, exception types, public signatures and four-argument
  injected runners. No migration, canonical schema, feature flag, service or model/timeout change.
  Preserve all historical receipts. The one-off artifact harness is not a composed runtime path.
- Result: all four calls succeeded. The original State turn was reconstructed with an identical
  persisted digest; downstream prompts/schemas were frozen. This tests provider call ordering,
  not persistence integration. The warning and mixed CLI/cache versions found are not proven
  timeout causes. Recovery and complete live qualification remain explicitly open.

## DEC-20260902-251 — Static hypothesis schemas with existing opaque IDs

- Status: implemented; focused provider-free checks and four-call live comparison complete.
- Context: fresh real hypothesis calls timed out while saved-input replays succeeded. Dynamic
  schema handling is a candidate mechanism, not a confirmed cache/compilation diagnosis. The user
  approved the narrower static-schema experiment without slots or scheduling/recovery changes.
- Decision: single/batched hypothesis provider schemas have request-independent shapes and global
  bounds. Existing opaque IDs stay in prompts and outputs. One private shared provider validator
  checks exact terminal trajectory coverage, issued owner/focus IDs and issued synthesized targets
  before returning; existing typed decision validation and ordered batch accounting remain.
- Lifecycle: retire request-specific hypothesis enums/counts and duplicated per-seed/decision
  output objects from active provider schemas. Preserve dynamic source only in the frozen A/B
  artifact. No active feature flag, alternate production schema, slot mapping, canonical contract,
  migration, prompt, public API, model, timeout, transport, State or discovery change.
- Limits: normalization of irrelevant transport placeholders remains unchanged. Fewer generation
  constraints do not eliminate trusted validation or guarantee live quality. Exact complete
  terminal coverage is now checked at the single-call provider boundary as well as in admission.
  Recovery remains TODO-20260901-066; async workers and transport replacement are not authorized.
- Proof: 83 focused provider/adapter/contract checks including one PostgreSQL seed-batch
  Search/completion/replay integration passed in 6.82 seconds; the 21 modified provider cases
  passed again after a closure-binding lint repair. Scoped Ruff, mypy and diff checks pass.
  No full suite or preflight. The separately bounded live comparison is four calls, no Search,
  admission, database writes or retry; see State-origin plan section 28.
- Result: dynamic fresh controls passed in 23.504/38.297 seconds; static calls passed in
  29.226/25.257 seconds. Schema size fell from 16,100 to 3,858 bytes, but no timeout reproduced.
  Both static raw Search outputs included assessments removed by the existing normalizer; this
  proves normalized Search behavior, not raw placeholder compliance or terminal learned admission.
  Fresh-schema coldness is not established as the timeout cause. The four-call gate is closed.

## DEC-20260902-252 — Settle caught Scientific Learning call failures without retry

- Status: implemented; 14 focused PostgreSQL failure/normal-path checks, Ruff and scoped mypy pass.
- Observed failure: discovery and single/batched hypothesis dispatch persisted in-flight work
  before calling the model, but caught provider errors left those durable records unsettled.
- Decision: catch ordinary call/response-validation exceptions before acknowledgement. Discovery
  uses its existing failed-batch record. Hypotheses atomically fail every dispatched attempt and
  seed, and terminalize its run with failed_terminal/error metadata using the existing completed
  lifecycle status. Completed means settled, not successful; never manufacture no_candidate.
  Count the failed model invocation in the existing per-seed call counter. Preserve exception
  class in the error code, not raw exception text; existing call logs retain provider diagnostics.
- Reuse: the single hypothesis path now shares existing batch mark/ack SQL. Explicit failed-work
  requests raise a recorded-failure conflict; they neither retry nor silently look missing.
- Scope: no schema/migration/public type, provider/prompt, scheduling or automatic retry change.
  The private run failure JSON uses existing terminal/error conventions; failed seeds bypass
  successful ScientificLearningSeedOutcome parsing. Active readers are scientific seed/frontier
  claims and generic JSON exports; legacy Learning retains its version isolation.
- Boundary: uncaught interruption, lost acknowledgement, database-write failure, concurrent
  ownership and post-response admission/recovery remain outside this repair. Settlement rolls
  back all siblings if a record conflicts; the raised error retains the original call exception
  as its context. Historical failed records are preserved, not backfilled.
- Live follow-up: the authorized fresh 200-signal pilot on detached `60e281a5` passed both existing
  gates in 23 calls, with no timeout or provider failure. This proves the normal pipeline remains
  functional; it does not exercise this repair under a live failure or establish timeout causality.

## DEC-20260902-253 — Preserve claim meaning before origin selection

- Status: implemented; 57 focused checks, scoped Ruff/mypy and one bounded live State-only assay pass.
- Decision: a bare relational description alone does not establish an assignment/designation act.
  Interpret the unchanged claim before choosing origin and operation. If it is ineligible for ADD,
  leave it as Evidence or use an already-authorized existing-question/Investigation path; never
  strengthen it to fit a permitted origin. Approved responsibility registers can record standing
  assignments without an action verb. This is contextual semantics, not a keyword classifier.
- Scope: shared prompt v42, State-only v45 and matching general config default/public snapshot;
  protocols v18/v31, source catalog, admission/repair, schemas, provider and Learning unchanged.
- Fixture correction: the evaluation-only relational control turned descriptions into assigned
  ownership. Its positive input must now record an approved assignment; its bare-description test
  expects no ADD. This is not model training or a production authority rule.
- Reuse: version the twenty-trigger origin assay to v2, replacing five fillers with description,
  proposal and assignment contrasts. One fresh three-call maximum was authorized; actual execution
  used one call and no repair, with raw semantic review and zero-call replay.
- Proof boundary: exact binding and scripted initial State; no Search/Learning, workflow batching,
  general semantic recall, A/B improvement, heavy suite or scale qualification. Preserve the six
  excluded prior release histories as Evidence; do not broaden source permission or retune old
  receipts to recover counts. Closed-history Learning remains separate.
- Lifecycle: old current wording/fixture expectation superseded; old source and receipts retained.
  No new runtime abstraction, persistence, migration, retry, normal-path call or temporary dual path.
  See plan section 31 and the claim-fidelity-v2-1fYWzE semantic review for immutable proof identities.

## DEC-20260902-254 — Preserve temporal truth and material latest-episode answers in State

- Status: implemented; the one authorized assimilation-only run completed. Semantic qualification
  remains partial: retention improves, phase wording remains ambiguous, live SUPPORT is unexercised.
- A current material question may concern the most recent relevant episode, its outcome,
  measurement or explicitly historical condition. Retain that answer with its time scope rather
  than either deleting useful outcome detail or promoting past conditions into present truth.
  Reuse existing dimensions/lineages; no per-event State log or new temporal schema.
- SUPPORT must explain its whole-claim corroboration in a required bounded reason, retained by
  existing call/attempt records. This is semantic accountability, not a deterministic entailment
  proof or another LLM verifier. Advance prompt/protocol identities and all active producers.
- Preserve existing origin permissions. Version the qualification fixture so engineered positive
  review conditions use a suitable eligible native event; retain the original records/receipts
  and the final description-only negatives. Do not claim an unchanged-input A/B or new authority
  for the six old excluded histories. Broader report origination was raised with the user and is
  not inferred from this implementation request.
- Scope/lifecycle, executable core gate and one 50-call maximum/zero-Learning run are recorded in
  `docs/plans/fyralis-v1-state-temporal-retention-repair-plan.md`. No full suite, preflight, new
  persistence, feature flag, automatic rerun or historical deletion.

## DEC-20260902-255 — Generic State semantics and a fixed-input prospective holdout

- Decision: remove the worked examples introduced after description/assignment and review-history
  failures. Retain their domain-independent semantic principles. Evidence-demonstrated correction
  of an unsupported implication is a warranted-answer change, not a cosmetic rewrite; silence is
  not sufficient to remove a previously supported qualifier. No automatic qualifier deletion.
- Independence for SUPPORT concerns observation/attestation origin, not connector identity. The
  existing same-source-item-lineage rejection is a minimum guard, not proof of independence. Use
  existing Search only for consequential missing provenance; otherwise do not claim corroboration.
  No new provenance store, verifier, automatic call, authority or admission change is authorized.
- Freeze generic instructions before constructing twenty new contrast cases. Compare old coached
  v46 versus generic v47 instructions on identical inputs, sources and current runtime, at most
  three physical calls per arm, Learning disabled. Do not retune from holdout results. This is a
  same-author prospective transfer check, not independently authored blind or production proof.
- Scope, replacement inventory and gates:
  `docs/plans/fyralis-v1-general-state-semantics-holdout-plan.md`. Preserve all historical receipts,
  regressions and source snapshots. Correct the earlier same-connector SUPPORT explanation in a
  new report: no SUPPORT was attempted/rejected in that run and connector identity alone did not
  cause trusted admission to reject it.

## DEC-20260902-256 — Recorded playback is an isolated artifact viewer, not a second runtime

- Build the authorized visual demo in a separate branch/worktree from the pinned runtime snapshot.
  Do not switch, stage, commit, merge or otherwise modify the dirty source checkout.
- Use the existing persisted effects, active-version sets, Evidence and workflow batches from the
  hash-verified export. Model proposals and post-run summaries cannot fabricate checkpoint State.
- Use Python's standard library and native browser UI; no new package dependencies, production
  endpoint, schema, projection table, compatibility path, hosted deployment or semantic mechanism.
- Label recorded playback, accelerated timing, synthetic data and incomplete coverage. A known
  omitted relation stays omitted. The shortcut to inspect it is demo navigation, not a case-specific
  semantic rule. Preserve source text verbatim and never interpret it as executable HTML.
- Serve only a local projected recording and allowlisted static files. Full-recording review is
  distinct from checkpoint State. Client checkpoint filtering is navigation, not access control.
- Live questions and ingestion are not implemented here; they require separate authorization and
  qualification. See the recorded-run demo plan and closeout report.

## DEC-20260902-257 — Live demo reuses the normal runtime in a new isolated database

- The user explicitly requested live LLM behavior. Extend the existing demo branch, not the dirty
  source checkout. Reuse CompanyYearCorpusExecutor with the existing real CodexCliProvider,
  response recorder and physical-call cap. No alternate semantic prompt, fabricated answer,
  parallel ingestion path, schema, migration or production runtime change.
- Explicit buttons start a fresh database, process exactly twenty native signals, or ask a
  question using existing answering/Search. All model work is serialized, bounded and receipted;
  page loads and status reads are provider-free. Preserve both successful and failed work.
- Question answers must not change company knowledge; compare exported content including State
  before and after. Persisted State effects remain the only source of displayed active answers.
- Preserve recorded playback as an explicitly selected reference, never an automatic live fallback.
  Learning, arbitrary source onboarding, public hosting and a server-restart resume UI are outside
  this slice. Six-call live qualification: one batch and one question, no automatic 200-signal run.
- The first integration exposed a post-commit viewer conversion failure. Add only an operator
  attach option for completely accounted, committed checkpoints, reusing saved cursor and prior
  call records without replay or cap reset. This is not automatic recovery or a resume UI. Preserve
  the failed receipt; append a separate restoration receipt. Report and proof:
  `docs/reports/live-demo-qualification-20260902.md`.

## DEC-20260902-258 — Batch summaries are evidence-grounded views, not new semantic output

- Address the observed demo usability failure with an outcome-first review over existing
  persisted checkpoint membership, versions, predecessors and evidence. Do not add another
  model-generated summary, summary store or case-specific status classifier.
- Show exact before/after wording and distinguish newly recorded, updated and closed answers.
  An unchanged version is not proof of reconfirmation. The overview describes answer changes,
  not SUPPORT-edge events absent from the current viewer projection.
- Group domain-independently by Object and dimension. Prioritize revised/closed entries for
  navigation, not an invented business-importance score. Preserve the full explorer as a drill-down.
- Completed-batch navigation is read-only. Questions still target latest live memory. Old answers
  must be explicitly labelled stale after newer signals arrive; preparing a follow-up never sends
  an LLM call. Existing model authority/caps and all semantic runtime contracts remain unchanged.

## DEC-20260902-259 — Admit material qualified claims without a source-type origination veto

- User authorized replacing the overly restrictive gate after batches 3/4 of the live demo.
  The earlier pollution was real and already attributed; removing false certainty alone is not
  sufficient. Admission requires a specific material question, exact claim fidelity and source
  scope, using the same standard for new and existing questions in one existing model call.
- Retire StateOriginMode, state_origins, ADD origin and constrained origin-only repair from
  current runtime/projections/provider schemas/parsers/evaluation producers. Preserve epistemic
  ceilings/forms, known-type checks for every basis item, grounding, time, access, atomic writes,
  ordinary bounded repair and the separate REVISE question-address guard. No origin default or
  compatibility bypass. Advance general v45/v20, State-only v48/v33 and catalog v4 together.
- Materiality remains model judgment; an attributed prefix is not proof of usefulness or fidelity.
  There is no new model call, scoring subsystem, store, migration, flag or learning authority.
- Frozen mixed assay: six material reports and fourteen unchanged historical records 461–474,
  cold and warm State conditions, six total physical calls maximum. Expectations never enter
  prompts. This is exact-bound semantic qualification, not workflow/500-signal/full-E2E proof.
- Existing demo session remains pinned and is not restarted or resumed against new bytes.
  Historical origin receipts/fixtures/migrations remain; old origin assay execution is retired.
  Plan: docs/plans/fyralis-v1-material-claim-admission-plan.md.
- Closeout: corrected opaque-label live gate at `2504b6d4` passes six meaningful reports and
  fourteen old noise negatives, cold/warm retention and zero-call replay. Four calls total,
  including the preserved preliminary label-leaking run. Production prompts and fixture content
  are unchanged between attempts. Broad semantic quality and existing-demo activation remain
  separate; see `docs/reports/material-claim-admission-20260902.md`.

## DEC-20260903-260 — Qualify claim fidelity separately from legal State writes

- Accepted scope: repair inconsistent source policy and clarify the existing one-call interpretation
  contract; add small contrastive qualification, not a new semantic subsystem or a scale run.
- A source-type ceiling is only an upper bound. The model must preserve the warranted authority of
  each predicate within the exact native projection. Unknown scope normally warrants attribution,
  not source-wide rejection or self-authenticated governing truth.
- Coverage is about materially distinct predicates, not whether each record contributed any State.
  Historical conditions are distinct from subsequent events; actual corrections can revise the
  earlier answer. These remain model judgments, not deterministic entailment guarantees.
- Advance shared prompt v46, State-only v49 and catalog v5; preserve protocols v20/v33, epistemic
  types, grounding, question identity, support/history, atomic persistence and ordinary repairs.
  No model-visible field, extra call, native projection expansion, migration or runtime flag.
- Freeze policy before authoring the v2 development contrasts. Keep private review questions and
  expected meanings outside provider context. Reuse the existing cold/warm runner; its new receipts
  report operational_pass independently and leave semantic_pass pending a separate adjudication.
  The v1 fixture and prior receipts remain unchanged. Author-known cases are not an independent
  holdout even when expected answers are hidden from the tested model.
- No new live calls, heavy tests or activation in this change. Plan and closeout:
  `docs/plans/fyralis-v1-claim-fidelity-repair-plan.md` and
  `docs/reports/claim-fidelity-repair-20260903.md`.

## DEC-20260903-261 — Separate related-State read volume from mutation budgets

- Authority: the user explicitly requested a 200,000-character prompt allowance, then removal of
  the sixteen-entry cap. Scope remains the isolated demo branch; no new live run or activation.
- Evidence: the preserved v49 500-signal attempt matched 25 visible referenced entries across
  nine Objects and stopped before the LLM because of the aggregate reader cap. This was not an
  oversized response or a sixteen-mutation write. It supersedes the reader-bound portion of
  DEC-20260829-207, not the surviving per-Object write or provenance limits.
- Decision: remove the counter and capacity exception from the existing shared loader. Return all
  matching visible active entries without truncation or a new count setting. Preserve exact
  reference matching, direct-target exclusion, tenant/access/snapshot filtering, affected-existing
  authority, mandatory review, per-Object sixteen-mutation and batch write bounds. Keep existing
  application-specific rendered-prompt guards; the assimilation runner uses its local 200,000-
  character allowance, not a new global provider default.
- No workflow-classifier change is needed for this removed error: legitimate snapshot conflicts
  retain their retry behavior. Add no schema, migration, response field, prompt, pagination,
  selector, abstraction or compatibility path. Preserve failed receipts, databases and frozen
  semantic assays. Nothing beyond the obsolete counter/exception and its test expectation is
  retired; no deferred implementation cleanup remains.
- Proof: exact 17-entry and 25-entry loader regressions fail before and pass after; eighteen
  cross-owner entries traverse the scripted runtime and close under unchanged per-Object write
  bounds. Twenty-five focused provider-free checks, targeted Ruff and source mypy pass. This
  proves the read-boundary repair, not model quality, a completed 500-signal run or production.

## DEC-20260903-262 — Fuse independent State pathways per signal before model exposure

- Authority: user approved multiple retrieval pathways for a signal, ranking by cross-path
  agreement, then explicitly authorized implementation. Scope is the existing isolated demo
  branch; no live call, global index, embedding provider, heavy suite or deployment is authorized.
- Reuse the full access-checked frozen State candidate set. Each trigger gets its own Object,
  non-owner relationship and question/answer lexical rankings. Previous-Evidence support creates
  protected correction matches. Resolved names/aliases are removed from lexical text; dimension
  and answer overlap share one family. Do not pool different signals' votes or count an owner's
  own grounded identity again as a relationship.
- Reuse the existing breadth-plus-reciprocal-rank arithmetic through a small domain-independent
  scoring function; Evidence/Proposition behavior is unchanged. State is not a new CandidateDomain
  and does not become Evidence, a citation source or a general Search result. Merge ranked lists
  fairly per signal, deduplicate and select complete entries under the nominal 24-entry/12,000-
  text-character budget. Preserve protected corrections and synthesized governing inputs even
  on nominal overflow, with the existing full rendered-prompt cap as the final stop.
- Omitted State is absent from provider context and retained in the authoritative frozen snapshot,
  not sent through a growing catalog or deleted. Only selected observed entries require review.
  Finalization rejects hidden/foreign entry handles before admission; complete-snapshot admission
  still preserves siblings and checks normalized duplicate dimensions. No semantic-equivalence
  guarantee is added to that existing duplicate check.
- Advance generic prompt v47/State-only v50 to explain subset exposure; response schema/protocol,
  SQL, migrations, persistence and call structure are unchanged. Catalog representation remains
  an existing public/manual/historical contract, owned by typed State context and CodexCliProvider;
  it has no producer in this normal selector. Its removal would require a separately versioned
  public-contract change, not a second active runtime architecture.
- Retire combined-batch lexicographic ranking, irrelevant deterministic fill, blanket related-entry
  mandatory detail and the automatic losing-entry catalog. Keep question mode, legacy historical
  windows, optional adapter, synthesized lineage, frozen fixtures and all failed receipts.
- Proof: 86 focused provider-free checks, targeted Ruff and strict source mypy pass. This proves
  executable routing, preservation, authority and compatibility, not live precision, synonym
  recall, globally indexed discovery or a successful 500-signal rerun. Plan and detailed boundary:
  `docs/plans/fyralis-v1-state-multipath-selection-plan.md`.

## DEC-20260904-263 — Make Scientific Learning State-native and keep model judgment compact

- Authority: the user accepted the reviewer direction, instructed us to remove Evidence-based
  Learning, reuse existing components and avoid overengineering.
- Learning treats observed semantic Object-State histories as its scientific substrate. Its one
  bounded Search reuses `ObjectLocalStateStore.search_current` and expands matched entries into
  observed histories; raw Evidence content is not included in the Learning model request. Evidence
  remains transitively preserved beneath State for provenance, access, correction and audit.
- Discovery always receives relevant active synthesized beliefs. A challenge seed must name an
  issued target and precede novel seeds. Unselected frontier changes need no model bookkeeping;
  trusted code carries at most sixteen into exactly the next window, reserves capacity for new
  State and never invokes discovery from carryover alone.
- Each Object is one conservative case containing its bounded observed history. Each hypothesis is
  tested in its own call with at most one Search. The compact output contains a decision, reason,
  optional questions, three case-reference sets and one natural-language proposal. Trusted code
  derives neutral cases, ownership and ADD/REVISE/CLOSE mechanics.
- Investigation remains epistemic. Missing owner, insufficient independence, unrepresentable
  provenance, duplicate meaning or another admission failure returns `admission_rejected`; it does
  not open an Investigation and is not mislabeled as semantic `no_candidate`.
- Lifecycle: migration 024 admits `scientific-learning-v11`; provider schemas, composition,
  current runners, tests, documentation and the public snapshot move together. Raw-Evidence model
  context, exact model-authored dismissals, role matrices, model-selected write mechanics, a second
  Search round and active hypothesis batching are superseded. Historical migrations, receipts,
  State/Investigation stores and the compatibility batch transport are preserved. Configuration,
  scheduling and database tables are unchanged. No live proof artifact, provider call, demo
  activation, deployment or production claim is authorized by this implementation.

## DEC-20260904-264 — Use one trusted CompanyYear Object only when no natural owner exists

- Authority: after reviewing the two retained-shadow admission rejections, the user approved a
  fallback Object and asked for the smallest implementation using existing components.
- CompanyYear registers one deterministic Organization Object only when Scientific Learning is
  composed. Its ID is supplied by trusted application code on the seed request; it is never shown
  as a model choice. Learning still prefers exactly one eligible shared natural owner. It uses the
  CompanyYear fallback only when natural ownership is unavailable, never when ownership is
  ambiguous, support is non-independent, provenance is invalid or a lifecycle target is missing.
- The fallback must exist in the same tenant, be an Organization and predate the frozen snapshot.
  Its identity is part of the durable seed context so an in-progress replay cannot swap owners.
  Revising or closing an existing belief continues to inherit that belief's current owner.
- Lifecycle: add one optional trusted request field and one conditional CompanyYear Object; modify
  owner admission, CompanyYear wiring, the retained-shadow runner, tests and public snapshot.
  Supersede only `natural_owner_unavailable` rejection for a valid CompanyYear fallback. Retire no
  store, schema, migration, prompt, provider response or historical receipt. Preserve natural-owner
  priority, ambiguity rejection, Investigation semantics, State provenance and all live artifacts.
- Provider-free replay of the exact four saved live responses over a disposable retained-corpus
  clone admitted both formerly rejected beliefs on the same CompanyYear Object, added two
  synthesized State versions, opened no Investigation, made zero provider calls, preserved the
  source dump digest and removed the clone. This proves fallback execution, not new live-model
  quality, scheduling, deployment or production behavior.

## DEC-20260904-265 — Find fallback beliefs through their grounded Objects

- Authority: the user authorized the next challenge/revision gate and asked to keep the design
  simple and reuse existing components.
- An active synthesized belief is relevant to a changed-State frontier when either its owner is in
  the frontier neighborhood or its trusted grounded Object IDs overlap that neighborhood. This lets
  later Project State challenge a CompanyYear-owned belief without scanning raw Evidence or adding
  a global learning index.
- A targeted discovery seed may focus the issued belief owner even when that owner is not itself a
  frontier Object. The provider's request-relative enum and trusted validator expose only that
  already-issued owner. Novel seeds remain restricted to frontier Objects and grounding.
- REVISE/CLOSE still inherit the active target's owner and dimension. The model cannot choose a new
  owner, and target currentness, access, support, independence and provenance remain trusted gates.
- Lifecycle: modify relevance SQL, discovery validation, provider schema, focused tests and
  documentation; add one bounded assay runner. Supersede owner-only fallback-belief relevance.
  Retire nothing. Preserve prompts, response types, tables, migrations, scheduling and all prior
  receipts. Provider-free runtime proof precedes the separately authorized maximum-three-call live
  assay; neither proves deployment or production operation.
- Verification: the provider-free PostgreSQL lifecycle and exact replay pass. On exact commit
  `0320819670689a79a513827046a52ed27d8961b4`, the zero-call preflight passed and the single live
  attempt used two calls: one first-position targeted discovery and one same-target/same-dimension
  revision with no Search. The live assay proves model behavior, while persistence and replay remain
  provider-free proof.

## DEC-20260904-266 — Test Scientific Learning primarily from a direct World Model corpus

- Authority: after the Assimilation-backed assay produced a shallow world and an epistemic negative,
  the user chose a direct World Model corpus as the easiest, fastest and most precise Learning test.
- The primary Scientific Learning benchmark now begins with explicit versioned observed Object
  State. A typed loader writes that State through the existing store and supplies only the minimum
  immutable Evidence and Object bindings required for provenance and trusted learned-write
  admission. Learning model context remains State-only.
- Keep source-to-State behavior outside this benchmark. A separate small Evidence -> Assimilation ->
  State -> Learning smoke test proves composition; it must not be conflated with precise Learning
  semantics. The direct corpus does not qualify Assimilation or live model behavior.
- Lifecycle: add a checked-in JSON corpus, typed evaluation runner, provider-free CLI, tests and
  receipts. Supersede Assimilation-dependent fixtures only as the primary Learning semantic test.
  Retire no runtime, schema, migration, prompt or historical artifact. Preserve production
  assimilation, State/provenance authority, Scientific Learning and all prior receipts.
- Live qualification reuses this exact corpus and changes only the model transport. It stops when
  the initial phase yields no belief, accepts trusted revision or retirement of the same lineage,
  scores no exact prose, records each call, uses a 90-second timeout and performs zero retries.

## DEC-20260904-267 — Inherit targeted challenge ownership in trusted code

- Authority: the user approved the smallest fix after the direct World Model live response named
  the exact active belief and grounded Projects but omitted its already-issued CompanyYear owner.
- A targeted discovery seed inherits the owner of its issued active belief before trusted
  validation and seed persistence. The raw provider response remains recorded unchanged. Novel
  seeds receive no owner, and trusted code does not alter the hypothesis, source entries or target.
- If the model already uses all eight routing positions, trusted normalization retains seven and
  reserves one for the target owner. Focus is routing metadata; source State references remain the
  complete scientific basis.
- Lifecycle: modify Scientific Learning discovery completion, the direct corpus reference model
  and focused tests. Supersede the redundant owner-echo obligation. Add no schema, prompt,
  migration, configuration or compatibility path. Retire nothing. Preserve access, currentness,
  grounding, target and admission validation plus all historical receipts.
- Verification: seven focused tests, Ruff, strict mypy and exact-commit provider-free lifecycle
  pass. The subsequent one-run live gate stopped epistemically before a target belief existed, so
  live owner inheritance remains unexercised and live revision remains unqualified.

## DEC-20260904-268 — Inherit an omitted hypothesis target from its issued seed

- Authority: the user authorized the next exact World Model lifecycle run. The balanced v2 live
  corpus produced an initial belief and exact targeted challenge, but the terminal response omitted
  the target already fixed by the seed and request.
- For a targeted seed ending in `learned_belief`, trusted code fills a null proposal target from the
  request. A different non-null target remains invalid. Investigation and no-candidate outcomes are
  not forced to revise or close anything.
- Raw model output remains the acknowledged provider response and is preserved in qualification
  receipts. Normalization occurs before trusted lifecycle admission and also applies on replay.
- Lifecycle: add one small normalizer and provider/runtime regressions; modify request-relative
  provider validation to accept only null or the exact issued target. Supersede the redundant echo
  requirement. Add no prompt, schema, migration, configuration or compatibility path. Retire
  nothing. Preserve currentness, access, target existence, grounding, independence, provenance and
  admission checks plus all old corpus versions and receipts.
- Verification: twenty focused tests, Ruff, strict mypy and the exact v2 provider-free lifecycle
  pass. The consumed live attempt preceded this repair, so live target inheritance and revision are
  not yet qualified.

## DEC-20260905-269 — Inherit the active dimension for a targeted belief result

- Authority: the user asked to remove avoidable formatting limitations, fail quickly and keep the
  Learning design simple. A threshold-family live result targeted the exact active belief and
  proposed a valid semantic narrowing, but admission rejected a model-authored dimension label that
  added the words "and review round."
- A REVISE/CLOSE target already fixes the persisted belief lineage, owner and dimension. For a
  targeted `learned_belief` result, trusted normalization therefore uses the issued active target's
  dimension while preserving the model-authored statement and reason. A different non-null target
  remains invalid. Novel learned beliefs still supply their own dimension.
- The raw provider response remains immutable in the receipt. Normalization happens before existing
  currentness, grounding, independence, access, provenance and persistence checks; it grants no new
  target or write authority.
- Lifecycle: modify one existing normalizer, its provider-free reference model and focused tests.
  Supersede only the redundant targeted-dimension echo. Add no prompt, response schema, migration,
  configuration, compatibility path or second judge. Retire nothing and preserve every prior
  failure receipt.
- Verification: twenty-two focused tests, Ruff, strict mypy and exact temporal/threshold
  provider-free preflights pass. The second threshold live run exercised the normalization and
  completed same-lineage revision with one active successor, five calls, zero retries and database
  cleanup.

## DEC-20260905-270 — Activate Scientific Learning in explicit live demo batches

- Authority: the user asked to activate the merged working Learning loop in the latest demo while
  keeping the implementation simple and reusing existing components.
- Live mode composes the existing Scientific Learning model into CompanyYear. Its existing
  post-assimilation scheduler runs after each explicitly requested durable batch; no demo scheduler,
  second Learning path, new prompt, schema or migration is added.
- One demo-local pre-dispatch allowance covers semantic, Search, repair, discovery and hypothesis
  provider calls. The default is twelve calls. Learning receipts are associated append-only with
  the completed demo batch; the qualified full-system runner and frozen receipts remain unchanged.
- The UI shows only persisted synthesized State as learned beliefs and persisted Investigation rows
  as unresolved questions. It generates no explanatory summary and the recorded reference remains
  Learning-off.
- Lifecycle: supersede the live demo's explicit Learning-off wiring and six-call default. Retire or
  delete nothing. Preserve historical playback, artifacts, migrations, runtime contracts and all
  prior proof. Live-model quality, deployment and production operation remain separate gates.

## DEC-20260905-271 — Accept an explicit falsifier on a learned-belief proposal

- Authority: after the live demo gate failed on an otherwise valid learned belief, the user
  authorized the repair and a fresh LLM run, continuing the instruction to remove avoidable model
  formatting limitations and keep Learning simple.
- `resolution_test` remains required for an Investigation, but is also accepted as optional
  explanatory content on `learned_belief`. It grants no owner, target, operation, support,
  provenance or admission authority, and learned-State persistence does not consume it.
- Remove only the conditional rejection. Keep the compact response schema, prompt, decision types,
  scientific case requirements, falsification requirement and every trusted write gate unchanged.
- Lifecycle: modify one validator and provider regression, plus qualification records. Supersede
  only the rule that the field must be null for learned beliefs. Add no normalization, prompt,
  schema, migration or compatibility path. Retire nothing and preserve the failed raw response,
  database and receipts.

## DEC-20260905-272 — Derive discovery routing focus from cited issued State

- Authority: the user asked to remove avoidable limitations, fail quickly and authorized one fresh
  LLM gate. That gate produced three coherent seeds, but one added a contextual Vendor to its focus
  while citing only Project-owned State and caused whole-frontier rejection after the successful
  discovery call.
- `focus_object_ids` is a retrieval-routing hint, not evidence or write authority. Before trusted
  validation, retain only focus Objects available from the seed's cited issued State, including its
  issued grounded Objects. If none remain, derive primary Objects from those cited State entries.
  For a targeted challenge, continue adding only the issued active belief owner.
- Preserve the raw model response. Unissued source or target references, changed target identity,
  access, grounding, falsification, independence, provenance, admission and persistence checks are
  unchanged and remain rejecting.
- Lifecycle: modify the existing normalizer and one provider-free regression. Supersede only the
  independent model-echo requirement for routing focus. Add no prompt, provider schema, migration,
  store, scheduler, retry, judge or compatibility path. Retire nothing; preserve the consumed live
  run and isolated database.
- Verification: 131 focused tests, Ruff and strict mypy pass at exact commit `3d2b1129`. The live
  gate preceded this repair and was not retried, so learned-write quality remains unqualified.

## DEC-20260905-273 — Persist the issued hypothesis as the Investigation question

- Authority: the user authorized a fresh live gate after routing normalization. The gate opened one
  Investigation, then a second valid Investigation response failed because its 554-character final
  proposal explanation was passed into the existing 500-character question field.
- Scientific Learning already has a stable, issued seed hypothesis and terminal fields with distinct
  jobs. Persist the seed hypothesis as the Investigation question, the terminal reason as
  materiality and `resolution_test` as the resolution need. Preserve the complete terminal proposal
  in the raw model-call receipt.
- This is semantic field alignment, not truncation or relaxed storage. It preserves the exact
  question Learning chose to test while allowing the final response to explain uncertainty and
  falsification in natural language.
- Lifecycle: modify one existing adapter mapping and its provider-free regression. Supersede only
  use of `proposal.text` as Investigation identity. Add no prompt, response schema, migration,
  store, retry, judge or compatibility path. Retire nothing and preserve the consumed live run,
  durable Investigation and isolated database.
- Verification: 131 focused tests, Ruff and strict mypy pass at exact commit `f0541c7e`. The run
  preceded this repair and was not retried; a complete live visual checkpoint remains unqualified.

## DEC-20260905-274 — Double the shared Investigation question capacity

- Authority: after the 554-character live Investigation explanation exposed the existing
  500-character boundary, the user explicitly requested doubling the limit and rerunning the gate.
- Increase the shared Investigation question maximum from 500 to 1,000 characters across typed
  inputs, activation/read models, provider schemas and PostgreSQL. Keep Scientific Learning's
  clearer seed-hypothesis mapping from DEC-273; the wider contract supports all other legitimate
  Investigation producers and stored records rather than reintroducing a path-specific exception.
- Add migration 025 to replace only the existing question check. Preserve migration 004 and every
  historical database/receipt unchanged. Update the migration manifest and current runners that pin
  migration source files.
- Lifecycle: modify four active typed contracts, two provider schema builders, one manifest and
  migration-pinned runners/tests. Add one migration and capacity regression. Supersede only the
  500-character ceiling. Retire or delete nothing; add no alternate store, prompt, truncation,
  compatibility path, retry or judge.
- Verification before the authorized fresh run: 154 focused migration, persistence, provider,
  Scientific Learning, CompanyYear, runner and demo tests pass; targeted Ruff and strict mypy pass.
  The complete suite ran once and exposed the expected public-contract snapshot drift plus 49
  unrelated or frozen-runtime failures. Regenerating the snapshot changed only twelve 500-to-1,000
  schema values, and its architecture test now passes. Historical qualification receipts remain
  frozen rather than rewritten for the new runtime digest.
- Live result: exact commit `5c0c9f05` completed the fresh 20-signal demo action in eight successful
  calls with zero retries. All three hypotheses searched once and opened three durable
  Investigations; the visual checkpoint was published. This qualifies the doubled contract and
  complete demo Investigation path, not learned-belief persistence, deployment or production.

## DEC-20260906-275 — Scope native in-session Search to one provider-owned MCP session

- Status: accepted
- Context: terminal `SearchCall` ends one Codex process and starts another after Retrieval, losing
  one continuous reasoning session. Search results can also introduce opaque handles after the
  provider's response schema has already been fixed.
- Decision: State-only v51/v34 uses one provider-owned loopback Streamable HTTP MCP server per Codex
  invocation. It exposes only `search_memory`, authenticates with a child-environment bearer token,
  remains alive for that invocation, serializes calls and closes with the child process. The MCP
  gateway receives only a bounded question callback; trusted runtime code retains tenant,
  principal, snapshot, ACL, anchors, limits, exposure and persistence authority.
- Dynamic handles: v34 validates Search-expandable Evidence/Object handles structurally; trusted
  post-Search admission remains the authoritative issued-membership check. Non-expandable handles
  retain exact request-relative enums. v33 is unchanged.
- Replay: migration 026 adds nullable versioned, content-free canonical references, a compact tool
  result digest and elapsed time to new inline Search receipts. Recovery hydrates those exact
  references under the original authority and snapshot and fails closed on missing or changed
  data; it does not rerun ranking/Search. Historical rows remain null and use legacy recovery.
- Consequences: provider sessions and Search calls are separate accounting units. Corrections and
  retries create a fresh process, server, port and token. The Search-round budget limits successful
  executions, not server lifetime. No shared server or generic tool registry is introduced.
- Observability: an optional sink receives bounded lifecycle/call summaries. Exact structured tool
  results require a separate explicit local-debug sink and are disabled by default because they may
  contain Evidence. Neither sink receives the bearer token, authorization header, child environment,
  credentials, raw SQL, private reasoning or unrestricted provider output; access logging remains
  disabled.
- Evidence: focused direct MCP client tests, fake Codex process tests, PostgreSQL runtime/replay and
  two-hop regressions, v51/v34 prompt/schema tests, public-contract snapshot, architecture, Ruff and
  strict source mypy pass. Preliminary run `preliminary-20260906T113540Z` passed five provider
  sessions with Search counts 0/1/2/1/1, new second-hop context, one stable cross-loop State
  revision, call-free replay, clean server shutdowns and no credential leak. This remains
  preliminary uncommitted evidence, not production or scale qualification.

## DEC-20260907-276 — Add Jira Cloud through the sealed trial lane before resuming production hardening

- Status: accepted for local/provider-free JIRA-T0–T5 implementation one boundary at a time;
  credentials, company data, model egress, live Think, deployment and production remain gated.
- Authority: Sarthak Sharma, requesting project/change owner, approved starting implementation from
  the expedited Jira plan on 2026-09-07 after reviewing its recommended defaults.
- Decision: target Jira Cloud REST API v3. For the controlled trial, accept an Atlassian account
  email plus API token through the existing encrypted hidden-input vault, discover visible Projects
  and require exact-ID selection before activation. Production/distributable onboarding remains a
  separately qualified Fyralis-owned OAuth integration.
- Content and identity: capture issue snapshots and visible unrestricted comments as separate
  Evidence units. Use immutable Jira Project IDs, issue IDs and account IDs for source-scoped
  Project, issue and Person Objects; mutable keys, names and summaries are presentation. Do not
  merge actors across Slack, Notion and Jira. Attachments, worklogs, changelog, agile/product-
  specific and arbitrary custom fields remain explicitly deferred and counted where observable.
- Contract: preserve immutable Slack/Notion V1 observations and add strict Jira V2 trial observation
  plus V3 import-receipt contracts. Every Jira Evidence item must bind its exact Project and issue;
  actors bind where present. Restricted comments are excluded because the trial's tenant-wide
  access label cannot represent their narrower visibility. Ambiguous `403`/`404` never means
  deletion.
- Execution: reuse sealed content-addressed trial custody, deterministic replay, canonical Evidence
  import, exact grounding and Think preflight. A provider-free full drain is the local gate; any
  credentialed capture or live-model batch requires the separate JIRA-T6 facts and acknowledgments.
  This trial path does not satisfy production Kafka/S3, access-overlay, readiness or activation
  gates.
- Lifecycle: add versioned Jira trial contracts, fixtures and composition incrementally in
  JIRA-T0–T5. Supersede Jira issue-description-only trial usefulness and two-source-only handoff
  documentation only when the relevant executable gates pass. Preserve production Jira PR 0B–2D,
  Slack/Notion behavior, downstream batching, migrations and historical proof. TODO-20260906-076
  owns retirement of the temporary trial machinery after a governed production-path parity canary;
  TODO-20260907-079 owns resuming the paused production-hardening sequence.
- JIRA-T1 implementation: the live installation accepts only an unambiguous HTTPS
  `*.atlassian.net` origin while the discovery client permits a separate literal-loopback origin
  solely for provider-free HTTP proof. Basic authentication reuses the bounded source HTTP client
  through a closed two-value scheme selector. Discovery verifies `/myself`, binds the account email
  by digest without writing it to inventory output, paginates visible Projects, rejects duplicate or
  inconsistent pages, and writes only disabled exact-ID selections. Explicit activation and a
  content-free doctor add no issue capture, Evidence, database, Object or Think path.
- JIRA-T2 implementation: keep Jira observations in a closed V2 contract and separate V2 spool so
  immutable Slack/Notion V1 bytes and digest semantics do not change. Bind acquisition bounds into
  the custody authority digest, authenticate the configured account on every run, reuse already
  durable identity bytes when a resumable capture sees harmless identity-response volatility, and
  verify sealed custody before returning a replay summary. Issue/comment requests are read-only,
  exact-Project scoped, globally request-budgeted, paced by the shared HTTP boundary and bounded to
  at most 32 comment workers. Exact page overlap converges; conflicting overlap, repeated cursors,
  malformed shapes, authority changes and tampering fail closed. Restricted comments and any record
  containing unsupported ADF meaning are excluded with explicit counts; no partial content becomes
  an observation. The boundary stops at a sealed local spool and adds no canonical write or route.
- JIRA-T3 implementation: adapt verified V2 issue and comment observations into one canonical
  Evidence item each, derive append commands from the sealed installation authority, and ground
  every Evidence item to exact source-scoped Project and issue Objects plus each present account-ID
  actor. Object canonical names use immutable native IDs so a mutable issue key or display-name
  change cannot turn deterministic replay into a command conflict; source display values remain in
  Evidence content. The content-free V3 receipt audits route and binding categories. This boundary
  adds no migration, fuzzy/cross-source merge, access overlay, operator command, Think call or live
  provider claim.
- JIRA-T4 implementation: accept the Jira V3 import receipt without creating another Think receipt
  version, but scope its query to the receipt's exact source instance and require independently
  resolved `trial-jira-project-source-reference-v1` and
  `trial-jira-issue-source-reference-v1` decisions for every candidate route. Project, issue and
  actor Objects flow through the existing mandatory bootstrap context. Reject trial Think batch
  size one at typed-control validation to avoid the scalar compatibility path before any claim;
  keep existing downstream/production batching unchanged. Expose capture/normalize/import/
  preflight/scripted commands through the protected Jira handoff script; require a fresh explicit
  company-read acknowledgment at capture before client construction; and retain live Jira,
  external model use and every production readiness gate as separate later boundaries.
- JIRA-T5 implementation: generate one deterministic multi-Project Jira-shaped corpus at execution
  time rather than checking in thousands of fixtures. Append canonical Evidence serially in stable
  native-item/revision order so concurrency cannot change tenant Evidence sequence or current-head
  semantics; use the configured bounded thread count only for independent exact-Object bindings. A
  strict content-free receipt records counts, request amplification, bytes, traced memory, stage
  timings and the full preflight call ceiling;
  it is valid only after restart, credential-free replay, reverse-order replay, one provider-free
  Think batch and the revision predecessor fence execute. This is local scale evidence, not live
  Jira or production throughput qualification.
  Long ADF made one exact mandatory batch 26,464 characters, so this assay explicitly selects the
  existing contract's 100,000-character maximum instead of weakening or silently bypassing
  preflight. Ordinary trial defaults remain unchanged; a real run must review its own frozen
  mandatory-context and paid-call ceilings.
- JIRA-T6 live-provider correction: Sarthak Sharma, requesting project/change owner, authorized on
  2026-09-08 a read-only local capture of only Project IDs `10002` (`OPS`) and `10003` (`ATL`) from
  the disposable `sarthaaksharma.atlassian.net` sandbox, with no model egress or live Think. The
  sealed capture contained 20 issues and 61 unrestricted comments. Jira supplied `author: null`
  for all 60 CSV-imported comments and a normal account author for the one manually written
  comment. Preserve a null-author comment as Evidence with exact Project/issue grounding and no
  Person/actor binding; never invent an account. This backward-compatible Jira V2 trial-reader
  correction changes no existing authored-comment bytes and is made before any live canonical
  import or production qualification.
- JIRA-T6 canary result: after the correction, the retained capture resumed without another content
  download, sealed 81 observations with zero skips/truncations, imported all 81 Evidence and 183
  exact bindings, and froze nine batches with a 45-physical-call/675,000-input-token full ceiling.
  Execute exactly one provider-free batch: it published 10 routes, left 71 pending, made zero
  external calls and wrote zero State. Preserve the remaining batches and prohibit model egress
  until separately authorized. This qualifies the small owner sandbox only; the generated bulk
  load and production gates remain open.
- JIRA-T6 scale result: the authorized owner-sandbox bulk snapshot sealed and imported 11,301
  Evidence with 23,623 exact bindings and no normalization skip/truncation. Preserve the 20,000
  bootstrap default, but allow the operator to select the already-typed 256–100,000 bound before
  preflight; record the choice in the frozen controls. This corpus explicitly used 25,000 after a
  fail-closed 24,943-character result. One provider-free batch passed with zero external calls and
  zero State effects. Do not infer approval for the frozen 5,655-call paid ceiling.

## DEC-20260916-277 — Implement GitHub as separate work-Evidence and derived-code lanes

- Status: accepted as the architectural direction and GH-A implementation basis. This does not
  authorize live GitHub access, credentials, model-layer changes, code-to-State admission,
  production transport, deployment or activation.
- Authority: the user, acting as project/change owner, reviewed the proposed GitHub ingestion and
  code-graph plan and directed implementation to start on 2026-09-16.
- Work lane: use a read-only GitHub App authority, exact installation generation and repository-ID
  allowlist. Normalize repository, issue, pull-request, comment, review, selected commit, release,
  deployment and selected terminal-CI semantics through the existing `NormalizedEnvelopeV1` and
  sole trusted Evidence writer. Add `ObjectKind.REPOSITORY`; retain exact source-scoped GitHub actor
  references without name/email-based cross-source merges. Existing Think batching and fail-closed
  readiness remain unchanged.
- Code lane: keep exact-commit files, chunks, symbols and relationships in an access-checked,
  rebuildable PostgreSQL projection, separate from canonical Evidence, Objects and State. Start
  with default-branch file inventory and Level 0-1 structural extraction. Tree-sitter supplies
  syntax structure; a SCIP indexer is qualified one language/toolchain at a time later. Embedding
  and analyzer candidates remain retrieval hints, never authoritative graph facts.
- Initial defaults: use explicitly selected repository IDs; begin live qualification, when later
  authorized, with open work plus twelve months of closed/merged history; request only reviewed
  read capabilities; use one company-model service principal initially; index the current default
  branch only; select languages from the actual approved sandbox; compare a small V1-owned
  Tree-sitter path with CocoIndex before selecting an incremental engine; and keep code retrieval
  answer-only until a separately approved model contract exists.
- Lifecycle: implement GH-A first with contracts, sanitized immutable fixtures and dependency
  guards only. Later local boundaries may add the disabled provider-free client, deterministic work
  adapter, sealed direct handoff and derived graph one boundary at a time. Access loss hides current
  projections immediately; historical Evidence follows retention and derived graph data is
  asynchronously purgeable. The temporary direct handoff must be retired after equivalent S3/Kafka
  parity, recovery, security and operator gates pass. No live organization, repositories, language
  grammar set, credential, externally visible webhook endpoint or model egress is selected here.
- GH-C implementation: the shared typed primary-Object claim is a correlated union of the existing
  Jira Project shape and exact GitHub Repository relationships. Trusted GitHub adaptation reloads
  Repository allowlist/access and installation generation. The sealed direct-local handoff remains
  temporary under TODO-20260916-081. This implements the accepted direction without granting new
  live-provider, Object, model or production authority.
- GH-D implementation: add the accepted `ObjectKind.REPOSITORY` through a forward migration and
  generalize the custody work's captured primary-reference column through a second forward
  migration. The local GitHub grounder may promote guarded routes only from exact Repository/actor
  source references and freshly supplied installation/access authority. The provider-free Think
  preflight and controller bind and recheck that authority; this is a local proof, not a durable
  production access overlay, live-provider approval, model-egress approval or Think activation.
- GH-E implementation: select Python as the first provider-free language and use pinned
  `tree-sitter==0.25.2` plus `tree-sitter-python==0.25.0` in a small V1-owned structural pipeline.
  Do not adopt CocoIndex in this boundary because its persistent incremental/control-plane layer
  overlaps Fyralis-owned generation, PostgreSQL, lineage, recovery, access and promotion semantics;
  reconsider it only against measured maintenance value. Store Level-0/1 output as a rebuildable
  exact-commit PostgreSQL projection, require current installation/Repository authority for every
  build and query, and keep it outside Evidence, Objects, State and model inputs. This authorizes no
  live GitHub access, SCIP, embeddings, model integration, production transport or activation.

## DEC-20260916-278 — Split the code-embedding gate at provider/model authority

- Status: accepted for GH-F0 evaluation only; learned-model selection, persistence and runtime use
  remain unapproved.
- Authority: the user directed work to continue on 2026-09-16 after GH-E and the assistant
  recommended an evaluation-only provider-free value gate before adding embeddings.
- Decision: freeze a sanitized structural-chunk corpus and compare equal-budget text/structural,
  local vector-candidate and fused lanes. The local candidate uses a digest-pinned 512-dimensional
  alias/feature hash with no new dependency or provider call. Treat a win as evidence for the lane,
  not evidence for a production model. Preserve misses and emit an immutable supply-chain receipt.
- Consequences: GH-F0 may add evaluation code, fixtures, tests and a receipt only. It adds no code
  embedding table, migration, generation activation, query path, background work, data egress,
  model input, State authority or production setting. Full GH-F requires a concrete approved model
  or provider and representative quality/security/operations qualification.
- Evidence: `artifacts/evaluation/github-code-embedding-ablation-v1/provider-free.json` and focused
  deterministic replay tests.

## DEC-20260916-279 — Qualify Jina V2 code ONNX as a local candidate without activating it

- Status: accepted for GH-F1 evaluation only; persistence, application dependencies and runtime
  activation remain unapproved.
- Authority: on 2026-09-16 the user, acting as project/change owner, directed work to continue
  after the assistant proposed the local, no-data-egress model qualification.
- Decision: evaluate `jinaai/jina-embeddings-v2-base-code` at exact revision
  `516f4baf13dec4ddddda8631e019b5737c8bc250` through its official quantized ONNX artifact. Verify
  every model/tokenizer/configuration file by SHA-256, use the model-card-prescribed attention-mask
  mean pooling plus L2 normalization, execute CPU inference in a disposable dependency environment
  and retain the unchanged GH-F0 fixture and equal top-one budget. Never execute remote model code.
- Reason: the candidate is code-oriented, Apache-2.0 according to its pinned model card, small
  enough for local qualification and published with an official ONNX artifact. The newer Jina
  0.5B code model's non-commercial license is unsuitable as a default product candidate, while a
  general MiniLM model is not code-specific.
- Consequences: the candidate preserved 3/3 controls and improved learned-fused semantic top-one
  recall from 0/3 to 1/3 with exact replay. This modest result permits further representative
  evaluation only. It adds no application dependency, model artifact, embedding schema, index
  write, query wiring, model input, State authority, production setting or activation. Full GH-F
  remains governed by TODO-20260916-082.
- Evidence:
  `artifacts/evaluation/github-learned-code-embedding-ablation-v1/local-onnx-candidate.json`.

## DEC-20260916-280 — Use a frozen 32-case Recall@3 gate before embedding persistence

- Status: accepted for GH-F2 evaluation only; application dependency, artifact distribution,
  persistence and runtime activation remain unapproved.
- Authority: on 2026-09-16 the user, acting as project/change owner, approved the assistant's
  recommended representative benchmark and pass threshold.
- Decision: freeze 32 sanitized single-concept Python files, eight lexical/exact controls and 24
  semantic paraphrase cases before inference. At an equal Recall@3 budget, require learned fusion
  to retain the stronger reference control recall and improve semantic recall by at least 0.15
  absolute over the stronger of text/structural and GH-F0 handcrafted-vector references. Bind the
  fixture, model, configuration and runtime by digest and retain failures without retuning.
- Result: every lane retained 8/8 controls. Semantic recall was 19/24 for text, 17/24 for the
  handcrafted candidate and 24/24 for learned vector and learned fusion. The 0.2083 learned-fusion
  gain passed the fixed threshold with exact reversed replay.
- Consequences: Jina V2 ONNX is qualified as the Python local candidate for the next engineering
  decision. The result does not authorize adding ONNX dependencies or model artifacts to the
  application, persistence, search wiring, code-to-State/model input, deployment or activation.
  Synthetic isolated functions do not establish large-monorepo or multi-language quality.
- Evidence: `artifacts/evaluation/github-code-embedding-representative-v1/local-onnx.json`.

## DEC-20260916-281 — Persist pinned code embeddings as disabled rebuildable retrieval data

- Status: accepted for GH-F3 local/provider-free implementation only; deployment and production
  activation remain unapproved.
- Authority: on 2026-09-16 the user, acting as project/change owner, directed work to continue
  after approving the proposed posture: optional dependencies, no model binary in Git, a locally
  injected SHA-256-verified artifact, no runtime download, disabled-by-default composition and
  provider-free persistence/reuse/access/recovery proof.
- Decision: add exact optional ONNX runtime dependencies but no default/runtime composition; accept
  only the GH-F2-pinned 768-dimensional Jina V2 model identity and verified local files. Bind the
  model identity to each immutable code-index generation. Store tenant/model/input cache entries
  separately from exact-generation chunk/vector membership, embed cache misses in batches of at
  most eight, and promote vectors atomically with their code graph. Require current exact
  tenant/source/installation-generation/Repository authority before query embedding and repeat the
  authority predicates in the final vector query.
- Consequences: local callers can build, reuse and query derived code vectors without changing
  canonical Evidence, Objects, State, Think or the existing general retrieval embeddings. The
  model remains absent from Git and all default application/deployment composition. Model
  publication/injection, production resource qualification, large-monorepo and multi-language
  quality, live GitHub, code-to-model use and activation remain later explicit gates.
- Evidence: `tests/code_index/test_embedding_contracts.py`,
  `tests/code_index/test_postgres_runtime.py` and migration
  `migrations/retrieval/004_code_embeddings.sql`.

## DEC-20260916-282 — Import only lint-clean SCIP Python artifacts into the derived graph

- Status: accepted for the GH-G local clean-index core only; representative-repository use,
  application composition, deployment and production activation remain unapproved.
- Authority: on 2026-09-16 the user, acting as project/change owner, directed implementation to
  continue after the GH-F3 boundary.
- Decision: select `scip-python==0.6.6` plus Sourcegraph SCIP CLI `v0.5.1` for the first exact
  language/toolchain matrix. Keep both external to application dependencies and bind their exact
  artifact hashes into one generation-identity digest. Accept only strict occurrence data from an
  independently lint-clean artifact. Map exact definitions to existing Tree-sitter nodes; persist
  exact global references as resolved current-generation targets or explicit unresolved SCIP
  locators, never guesses. Keep references rebuildable and atomically generation-scoped, with
  tenant/source/installation/Repository access checks on definition and reference navigation.
- Reason: Tree-sitter owns stable local structure while SCIP adds language-aware cross-file
  navigation. Treating external relationships or a process exit code as authority would admit
  malformed graph facts; the selected CLI can emit lint errors with status zero. An explicit clean
  lint assertion makes validation a custody precondition.
- Consequences: the immutable sanitized fixture and PostgreSQL path qualify the strict importer,
  persistence, exact navigation and recovery mechanics. The pinned indexer's representative
  repository output failed lint and used more than 1 GiB peak RSS, so it is not accepted for
  runtime or production. SCIP remains disabled and caller-supplied; structural-only and embedding
  generations are unchanged. TODO-20260916-083 owns representative validity and resource proof.
- Evidence: `tests/code_index/fixtures/scip_python_v1/`,
  `tests/code_index/test_scip_import.py`, `tests/code_index/test_postgres_runtime.py` and migration
  `migrations/retrieval/005_code_references.sql`.

## DEC-20260916-283 — Separate declared dependencies from approved Repository mappings

- Status: accepted for the GH-H local/provider-free core only; catalog operations, live GitHub,
  application composition and production activation remain unapproved.
- Authority: on 2026-09-16 the user, acting as project/change owner, directed implementation to
  continue after the GH-G boundary.
- Decision: structurally parse only `pyproject.toml`, `package.json` and GitHub Actions workflows
  in the first boundary. Emit exact package/action declarations with `manifest_declared` authority.
  Emit a Repository edge only when trusted caller configuration supplies an exact canonical
  locator, provider Repository ID and approval reference. Bind the complete sorted mapping set into
  the generation's dependency-resolver policy digest. Require current matching authority and
  visible current generations for both repositories when navigating the mapping.
- Reason: a package or action name is useful exact declaration evidence but does not prove which
  GitHub Repository or company System owns it. Keeping catalog approval separate preserves that
  distinction and makes mapping changes create a new immutable generation.
- Consequences: cross-repository navigation is deterministic, provenance-carrying and immediately
  hidden after either Repository loses access. Unmapped declarations remain useful external
  locators and never become guessed Repository edges. Exact `packaging==26.3` and `PyYAML==6.0.3`
  become direct runtime dependencies and part of policy identity; no schema migration or
  canonical-data path changes.
- Evidence: `tests/code_index/test_manifests.py`, the immutable
  `tests/code_index/fixtures/manifest_dependencies_v1/` corpus, and multi-Repository PostgreSQL
  tests in `tests/code_index/test_postgres_runtime.py`.

## DEC-20260916-284 — Split GitHub live qualification at the credential/provider boundary

- Status: accepted for GH-I-local only; GH-I-live and production use remain unapproved.
- Authority: on 2026-09-16 the user, acting as project/change owner, directed work to continue
  after GH-H under the standing rule to complete a safe provider-free subphase before requesting
  external facts.
- Decision: qualify GitHub App JWT signing, installation-token exchange and the fixed GitHub Cloud
  acquisition origin entirely through injected transport before selecting a live target. Request
  only the exact Repository-ID allowlist and read-only capabilities already present in trusted
  installation authority. Accept a token only when GitHub reports the identical selected
  Repository and permission scope and the authority remains unchanged across exchange.
- Reason: merely asking for a narrow token does not prove that the returned credential has that
  scope. Response verification and installation-generation fencing keep the credential boundary
  fail-closed while allowing deterministic authentication behavior to be tested without a company,
  private key or provider call.
- Consequences: `PyJWT[crypto]==2.13.0` becomes a direct hash-locked runtime dependency; the
  existing loopback-only acquisition configuration remains unchanged and a separate exact-origin
  Cloud configuration is added. No secret value, live target, live request, runtime activation,
  Evidence/model change or production claim is authorized. GH-I-live still requires explicit
  target consent and externally resolved App credentials.

## DEC-20260916-285 — Keep the first GitHub live gate read-only and artifact-only

- Status: accepted and executed for the named bounded qualification only; production and remaining
  GH-I-live lifecycle gates remain unapproved.
- Authority: on 2026-09-16 Sarthak Sharma, acting as project/change owner, authorized read-only
  access to only private Repository `Fyralisinc/fyralisv1` (`1353755231`) through GitHub App
  installation `162190117`, with bounded local artifacts. The authorization explicitly excluded
  GitHub writes, other Repositories, model egress, Think, deployment and production.
- Decision: mint an exact selected-Repository/read-only installation token from the externally held
  mode-0600 key; verify discovery, default-branch tree coverage and rate snapshots; capture only the
  approved work-item window; then stop after protected raw custody and normalized envelopes. Emit a
  content-free receipt and never compose Evidence persistence, code indexing, models or Think.
- Consequences: the first run establishes real Cloud authentication, exact scope, discovery, tree
  completeness and basic capture/normalization compatibility. Its tiny work-item corpus cannot
  prove pagination, stale-open coverage, revisions, deletion, permission revocation/narrowing or
  generation rollover. Those remain TODO-20260916-085, and this decision is not production approval.

## DEC-20260916-286 — Build initial history from selected work, then fetch its complete threads

- Status: accepted and implemented provider-free; corrected live execution remains unapproved.
- Authority: on 2026-09-16 the project/change owner directed work to continue after the first live
  receipt exposed the accepted history-policy gap. This authorizes the safe local/provider-free
  correction under the standing external-gate split, not another provider request.
- Decision: query all open issues/PRs without a cutoff and closed/merged work with the approved
  updated-time cutoff. Freeze that selected work-number set, fail closed above its fan-out bound,
  and fetch complete issue-comment threads plus inline comments/submitted reviews for selected PRs.
  Give open/closed work and each parent thread distinct custody identities. Use a trusted `as_of`
  for deterministic cutoff enforcement, reject returned state/cutoff or custody-parent mismatches,
  enforce one request budget across the complete fan-out, and preserve the lower-level global
  polling primitive.
- Reason: global work/comment `since` endpoints include recent activity but cannot prove that an old
  still-open item's full conversation was captured. Fetching complete threads only after bounded
  work selection satisfies the accepted policy without reading all historical closed conversations.
- Consequences: future runner receipts can truthfully describe exact initial-history semantics.
  The first live receipt remains unchanged and the corrected path is only provider-free qualified;
  live pagination, mutation, revocation and generation behavior remain TODO-20260916-085.

## DEC-20260916-287 — Add Rust and Go as a separately identified Level-1 capability

- Status: accepted and implemented for the local/provider-free GH-J1 boundary only; public Alpen
  qualification, precise cross-file intelligence, models and production activation remain separate.
- Authority: on 2026-09-16 the project/change owner selected public Alpen Labs repositories as the
  representative next qualification target, identified Rust and Go as the immediate languages and
  directed implementation and quality analysis to continue.
- Decision: pin the official Rust and Go Tree-sitter grammar packages and extend the owned Level-1
  extractor with syntax-proven declarations, structural chunks and parent/sibling relationships.
  Preserve the existing Python-only profile exactly and introduce a distinct Python/Rust/Go profile
  whose selection, grammar bundle, chunking and analyzer identities bind the complete language set.
- Reason: language syntax support is feasible once per language and is useful without pretending it
  supplies cross-file semantics. A distinct capability profile prevents a historical Python
  generation or cached analysis from silently changing meaning after dependency expansion.
- Consequences: Rust and Go exact-commit trees can use the same guarded rebuildable projection and
  retrieval contracts. Tree-sitter output remains Level 1: cross-file definitions/references,
  calls, trait/interface implementations and impact paths require separately qualified SCIP or
  language-native indexers. Public-repository execution and its graph-quality claim require a
  separate receipt and do not authorize model egress, Think or production deployment.

## DEC-20260916-288 — Qualify public code by exact archive without borrowing App authority

- Status: accepted and executed for the named GH-J2 public Repository reads only; private access,
  authenticated scale, models and production activation remain separate.
- Authority: on 2026-09-16 the project/change owner selected public Alpen Labs repositories for
  representative Rust/Go testing and directed implementation, execution and graph-quality analysis.
- Decision: create a distinct unauthenticated public qualification lane instead of bypassing or
  weakening the selected-Repository GitHub App client. Require exact Repository ID/name/commit
  verification, fixed official GitHub origins, no redirects or credentials, bounded safe archive
  extraction, disposable raw source and content-free external receipts.
- Reason: public source does not require an App installation, but visibility alone does not provide
  an authority record or make unbounded archive handling safe. A separate exact lane preserves the
  private connector's fail-closed scope while producing representative parser evidence quickly.
- Consequences: GH-J2 proves deterministic Level-1 syntax behavior on exact public commits. It does
  not qualify private repositories, GitHub rate behavior, durable production graph builds, code
  model retrieval or cross-file semantics. The Go fork proves parser/toolchain corpus compatibility,
  not that the code is an authoritative first-party Alpen decision record.

## DEC-20260916-289 — Gate semantic indexers on frozen questions and independent lint

- Status: accepted and implemented for the GH-J3A evaluation boundary only; no Rust/Go SCIP graph
  import or runtime activation is approved.
- Authority: on 2026-09-16 the project/change owner directed the Rust/Go graph work to continue
  after the exact public Level-1 qualification.
- Decision: freeze representative semantic questions before evaluating an indexer. Score exact
  definition symbol and source-location answers for cross-file references, call-site navigation and
  implementation relationships. A matrix is admissible only when every required question passes
  and an independently pinned SCIP CLI reports a clean artifact. Keep evaluation separate from
  graph import and do not infer call or impact completeness from reference occurrences.
- Reason: rust-analyzer and scip-go both produced useful exact navigation, while differing on
  implementation output and lint validity. Edge or occurrence totals would hide those material
  capability gaps.
- Consequences: neither evaluated matrix is admitted as a complete Level-2 source. A later boundary
  may qualify lint-clean definition/reference and call-site navigation as an explicitly partial
  capability on representative exact commits, but implementation, dynamic call and impact claims
  remain closed until independently proved.

## DEC-20260916-290 — Reject the representative whole-repository Rust/Go SCIP artifacts

- Status: accepted and executed for the GH-J3B evaluation boundary only; no semantic graph import
  or runtime activation is approved.
- Authority: on 2026-09-16 the project/change owner directed the exact public Alpen graph work to
  continue after approving the frozen semantic-indexer evaluation direction.
- Decision: reject both representative whole-repository SCIP artifacts because independent current
  SCIP lint is non-clean, despite each answering four of five pre-frozen navigation questions.
  Retain the qualified Tree-sitter Level-1 graph and do not filter lint failures, synthesize missing
  definitions or selectively import apparently useful occurrences. Evaluate language-server point
  queries separately before defining any partial semantic authority.
- Reason: selected correct answers do not make an internally inconsistent repository index a safe
  graph projection. The Rust tool also performs compile-time dependency work implicitly, so a
  disabled analysis setting is not an execution boundary; accepted evaluations require OS-level
  isolation.
- Consequences: Rust/Go cross-file semantic navigation remains unavailable to runtime retrieval.
  Point-query evaluation may proceed provider-free against exact public commits, but implementation,
  precise calls, dynamic dispatch, impact, persistence, model use and production activation remain
  separately gated.

## DEC-20260916-291 — Prefer qualified point navigation over invalid whole-index extraction

- Status: accepted for the GH-J3C evaluation direction only; no graph import, runtime service or
  production activation is approved.
- Authority: on 2026-09-16 the project/change owner directed local GitHub graph work to continue
  after the exact public semantic-index assessment.
- Decision: treat commit-bound language-server point queries as the next candidate for partial exact
  navigation instead of filtering or importing the rejected whole-repository SCIP artifacts. Keep
  the normalized transcript explicitly non-authoritative. Require one exact answer per frozen
  question and deterministic replay before considering a language-specific runtime boundary.
- Reason: Go point queries answered 5/5 frozen questions and removed the SCIP token ambiguity,
  while Rust remained 4/5 under the unchanged target. Point queries therefore improve useful
  navigation without repairing an invalid artifact, but do not establish complete graph coverage.
- Consequences: the qualified graph remains Level 1. A Go-only persistent-session prototype may be
  evaluated next with isolation and resource gates. Rust alternate targets, references,
  implementations, calls, dynamic dispatch, impact, persistence, model use and activation remain
  separately gated.

## DEC-20260916-292 — Qualify persistent gopls only as Go exact-definition navigation

- Status: accepted for the GH-J3D local evaluation result only; graph import, deployed runtime and
  production activation remain unapproved.
- Authority: on 2026-09-16 the project/change owner directed the provider-free GitHub graph work to
  continue after GH-J3C identified the persistent Go session as the next gate.
- Decision: accept the measured persistent `gopls v0.16.2` matrix as a candidate for Go
  exact-definition navigation under its exact tool/Repository/commit/policy cache identity. Give
  any later service a distinct partial authority. Do not convert point answers into stored complete
  reference, call, implementation or impact edges.
- Reason: two isolated sessions passed frozen readiness, warm latency, memory, bounded concurrency
  and deterministic transcript gates. Cold RSS still approached 1.7 GiB, so operational lifecycle
  and admission controls are load-bearing rather than optional optimization.
- Consequences: GH-J4 may implement a disabled, access-checked, supervised Go definition service.
  It must remain generation-bound and resource-bounded. Rust, broader relationship classes,
  persistence, model retrieval, private data, deployment and production use remain separately
  gated.

## DEC-20260916-293 — Keep Go point navigation ephemeral and generation-bound

- Status: accepted and implemented for the disabled GH-J4 local service core only; no analyzer
  adapter, graph import, application composition or production activation is approved.
- Authority: on 2026-09-16 the project/change owner directed continued implementation after the
  persistent Go session qualification and reiterated that exact graph work should be assessed
  before broader activation.
- Decision: represent a successful Go definition lookup as an ephemeral exact point location with
  distinct `language_server_exact_definition` authority. Bind the session cache to the complete
  tenant/source/installation-generation code-index identity as well as the exact analyzer,
  Repository, commit and policy. Recheck current allowlisted authority before provider-free session
  work, after admission waits or restart, and before returning. Never persist the answer as a
  definition, reference, call, implementation or impact edge.
- Reason: the qualified language server proved exact definition navigation, not complete graph
  coverage. A separate point result preserves that useful capability without laundering partial
  answers into the durable Level-2 graph or sharing state across authority generations.
- Consequences: the current core can be tested without launching a tool and is unreachable from
  deployed behavior. A later boundary must supply and qualify a sandboxed process/workspace adapter.
  Private Repository access, broad Go support, Rust, persistence, retrieval/model use and Think
  remain independently gated.

## DEC-20260916-294 — Isolate gopls and bind its real UTF-16 process policy

- Status: accepted and implemented for GH-J5 local exact-public-commit qualification only; no
  deployed runtime, private Repository or production activation is approved.
- Authority: on 2026-09-16 the project/change owner directed continued implementation after GH-J4
  and had already authorized exact public Alpen Repository graph qualification without model or
  Think use.
- Decision: run the qualified analyzer only in a networkless, capability-free Bubblewrap namespace
  over a verified disposable read-only workspace snapshot, pinned analyzer and pinned Go toolchain.
  Use the LSP default UTF-16 code-unit coordinates because `gopls v0.16.2` does not advertise another
  encoding. Bind that coordinate system, workspace/toolchain identities, sandbox shape and resource
  limits into a new service-configuration digest. Keep source authority in the GH-J4 service rather
  than duplicating it in the transport adapter.
- Reason: the first real adapter launch rejected the prior UTF-8 assertion. The historical questions
  were ASCII-only, so they proved locations but not coordinate negotiation. An analyzer also reads
  untrusted source and may invoke toolchain processes, making OS isolation and exact artifact
  identity part of correctness rather than deployment polish.
- Consequences: the earlier uncomposed UTF-8-labelled contract and cache identity are superseded
  before activation; historical receipts remain evidence and are not rewritten. The adapter is
  usable only for the pinned public tree and still has no deployed caller. Production requires
  TOCTOU-safe immutable artifact custody, hard cgroup CPU/memory/PID controls, telemetry and a
  governed per-Repository admission contract.

## DEC-20260916-295 — Separate immutable analyzer snapshots from revocable source authority

- Status: accepted and implemented for the disabled GH-J6-local contract/adapter boundary only;
  no admission persistence, private Repository use, deployed runtime or production activation is
  approved.
- Authority: on 2026-09-16 the project/change owner directed continued implementation after GH-J5;
  that direction authorizes the next local boundary, not provider access, models or Think.
- Decision: replace the active single-gnark service restriction with a strict injected snapshot
  admission. Bind each immutable snapshot to the complete code-index generation, Repository ID and
  canonical name, commit, workspace-tree algorithm and digest, custody receipt, pinned analyzer
  policy and UTF-16 semantics. Derive session identity from the complete snapshot. Keep admission
  revocability separate from content identity and keep tenant/source/install-generation permission
  in `CodeIndexAuthorityV1`; re-read both around every wait, restart and disclosure.
- Reason: content-addressed cache correctness and present permission answer different questions. A
  Repository snapshot should retain one stable identity, while access can be revoked or narrowed
  immediately without changing history. Combining them would either make content identity mutable
  or permit stale authority to survive in a cache key.
- Consequences: the same pinned Go analyzer can serve distinct explicitly admitted Repository
  snapshots without hardcoded repository constants, and snapshot replacement/revocation fails
  closed. The injected contract is not self-authenticating. Production still needs a governed
  admission writer backed by verified custody, immutable artifact mounts, hard resource controls,
  telemetry and bounded multi-workspace operations. Point answers remain ephemeral and cannot be
  promoted to graph edges, model context or Think input.

## DEC-20260916-296 — Publish local analyzer artifacts atomically but keep admission mutable

- Status: accepted and implemented for the disabled GH-J7-local provider-free issuer only; no
  durable admission store, private Repository use, deployed runtime or production storage claim is
  approved.
- Authority: on 2026-09-16 the project/change owner directed continued implementation after the
  GH-J6 local snapshot-admission boundary.
- Decision: require a strict content-free custody receipt and the exact upstream receipt bytes
  before issuing an analyzer snapshot. Re-derive the generation, upstream-receipt and workspace
  digests; copy into a private content-addressed directory; verify source and copy; flush canonical
  metadata and read-only modes; and publish by atomic rename. Require and repeatedly verify current
  tenant/source/installation/Repository authority around the work and publication. Store only
  immutable custody/snapshot metadata with the artifact. Return active admission in memory instead
  of embedding mutable authorization state in the artifact.
- Reason: analyzer input must be reproducibly connected to verified custody, while revocation must
  remain independently changeable. Partial copies must never become visible as valid snapshots,
  and exact retries must neither duplicate nor overwrite content.
- Consequences: local callers now have one verified path from upstream custody to GH-J6 admission,
  and substitution, interrupted copying or tampered replay fails closed. Mode 0400/0500 under a
  caller-owned directory is defense in depth, not production immutability against the same user.
  Production still needs immutable/versioned storage, a durable governed admission writer,
  revocation persistence, hard resource controls, telemetry and multi-workspace operations.

## DEC-20260916-297 — Bound local Go analyzer residency to one exact workspace

- Status: accepted and implemented for the disabled GH-J8-local supervisor only; no deployed
  worker, production capacity claim or runtime activation is approved.
- Authority: on 2026-09-16 the project/change owner directed continued local implementation after
  GH-J7 and no external provider, model or Think authority was required for this provider-free
  boundary.
- Decision: retain at most one exact admitted Go workspace session. Reuse one service for the same
  snapshot so its two-query semaphore remains global; evict only an idle prior snapshot; fail fast
  when another snapshot owns an active lease; and reap idle sessions after five monotonic minutes.
  Re-read current source authority and exact admission before reuse and disclosure. On revocation,
  admission replacement or supervisor shutdown, reject new work immediately and close the session
  when existing leases drain.
- Reason: the qualified cold analyzer previously approached 1.7 GiB RSS. Starting multiple cold
  workspaces or creating a new semaphore per request would defeat the measured safety boundary.
  A queue, fairness policy and configurable pool are not evidenced needs for the first uncomposed
  local lifecycle core.
- Consequences: same-snapshot requests receive warm reuse with a single concurrency limit, while
  cross-snapshot pressure is explicit and bounded. The fixed local policy is not a production
  scheduler or hard resource control. Deployed use still requires cgroups, telemetry, durable
  admission/revocation, immutable artifact delivery and measured worker capacity.

## DEC-20260916-298 — Compose GitHub work and code only at Repository scope

- Status: accepted and implemented for the disabled GH-J9-local composition boundary only; no
  deployed composition, work-to-code edge, model use or production activation is approved.
- Authority: on 2026-09-16 the project/change owner directed implementation toward the useful
  end-to-end GitHub integration path after clarifying that additional analyzer operations work was
  not the immediate priority.
- Decision: run the existing canonical GitHub work importer and Level-1 code-index builder under
  one exact tenant/source/installation-generation/Repository boundary and publish a content-free
  combined receipt only after both succeed. Give the combined result
  `repository_scope_only` authority. Do not infer PR-to-file, issue-to-commit, review-to-symbol or
  call/impact relationships from Repository co-membership.
- Reason: Evidence and the code graph already existed but could be invoked with independently
  mismatched authority. Aligning them makes the local integration executable, while a synthetic
  cross-edge would be more damaging than leaving an unavailable relationship explicit.
- Consequences: a caller can now produce aligned work Evidence and an exact-identity structural
  code generation in one replayable local operation. The two stores are not one transaction; a
  partial failure publishes no combined receipt and retry relies on each existing idempotent side.
  Exact generic workspace custody, GitHub PR files/commits, cross-domain retrieval, deployed
  composition, model/Think use and production qualification remain separate gates.

## DEC-20260916-299 — Keep provider PR facts separate from raw payload and link authority

- Status: accepted and implemented for the provider-free GH-J10-local inspection boundary only; no
  durable custody, graph import, live provider call, model use or production activation is approved.
- Authority: on 2026-09-16 the project/change owner directed continued implementation after the
  GH-J9 local Repository composition boundary; no external or production authority was required.
- Decision: inspect one allowlisted target Repository and pull number through the existing bounded
  read-only client. Normalize only provider-grounded base/head commits and changed-file facts into a
  strict deterministic contract. Preserve exact raw bytes and their digests separately. Treat a
  fork head as recorded metadata, never as acquisition/indexing authority, and give the contract no
  Evidence, graph-edge or Think semantics by itself.
- Reason: raw pull responses contain volatile URLs and patch fragments that should not change the
  identity of the underlying PR-to-commit/file fact. Repository co-membership was too weak, but a
  provider file manifest still proves only a file relationship—not a symbol, call or causal edge.
- Consequences: a later custody/import boundary can replay stable exact facts without laundering raw
  volatility into graph identity. That boundary must detect same-revision/different-content conflict,
  preserve current access fencing and independently authorize any fork Repository before indexing it.

## DEC-20260916-300 — Project PR files by exact commit side from custody-backed facts

- Status: accepted and implemented for the provider-free GH-J11-local boundary only; no durable
  graph import, deployed query, model/Think use or production storage claim is approved.
- Authority: on 2026-09-16 the project/change owner directed continued implementation after the
  GH-J10 provider-free inspection boundary; no external provider or production authority was used.
- Decision: seal one PR detail/files response chain with the existing trial custody ordering and
  replay normalization from those exact bytes. Reconstruct one content-free custody receipt from the
  sealed manifest. Join it to an exact GH-J9 code-generation commit only at query time after current
  GitHub authority, code authority and principal access checks. Project paths according to whether
  the generation is the PR base or authorized same-Repository head; reject fork heads and unmatched
  commits.
- Reason: persisting a generic PR-to-path edge loses which version of a renamed, added or removed file
  exists at a queried commit. A query-time side projection preserves provider semantics and avoids a
  second mutable relationship store while still making the first narrow work-to-code fact usable.
- Consequences: callers can retrieve exact PR-changed-file locators for an aligned generation, but
  not code nodes or content. Production still requires immutable/versioned custody, durable governed
  composition/admission and a proven file-in-generation join before code retrieval or model use.

## DEC-20260917-301 — Prove PR file locators through exact-generation inventory before retrieval

- Status: accepted and implemented for the disabled GH-J12-local query boundary only; no deployed
  route, model/Think use, persistent relationship or production activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued implementation after the
  GH-J11 local file-link query; no provider, production, model or Think authority was required.
- Decision: resolve every GH-J11 path against the named Repository, exact current generation and
  exact commit before returning code. Preserve excluded files as explicit inventory results. For
  selected files, return only deterministic bounded chunks with independent available counts and an
  exact truncation flag. Recheck GitHub authority, code authority and principal access before and
  after the code-store read; reject missing paths, identity substitution and authority drift.
- Reason: a provider-grounded changed-file locator does not prove that the corresponding exact-
  commit file was selected into the code index. Returning code before that join could mix commits or
  hide incomplete indexing, while persisting a second relationship is unnecessary for this query.
- Consequences: an uncomposed caller can retrieve bounded exact-generation code for PR files without
  inventing a symbol, review, call or causal edge. The result remains rebuildable retrieval data,
  not canonical Evidence or model context. Production immutable custody, governed composition,
  deployment, model use and Think activation remain separate gates.

## DEC-20260917-302 — Admit the exact custody-to-generation join as a revocable unit

- Status: accepted and implemented for the disabled GH-J13-local boundary only; no production
  authorization service, deployed route, model/Think use or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued provider-free implementation
  after GH-J12; no provider, production, model or Think authority was required.
- Decision: derive one content-free admission identity from the exact GH-J11 custody receipt and
  GH-J9 composition receipt. Persist a single-host active/revoked decision under caller-owned mode-
  0700 storage with mode-0600 canonical records, atomic fsync publication, file locking and
  optimistic decision-generation fencing. Require the same active decision before and after every
  GH-J12 retrieval.
- Reason: current source/principal checks answer who may read now, while an admission decision
  separately answers whether this particular custody-to-generation join is approved for retrieval.
  Conflating those authorities would make revocation or replacement ambiguous.
- Consequences: local callers can explicitly admit and revoke one exact relationship without
  changing canonical Evidence or the code graph. The mutable local file is crash-durable but cannot
  defeat privileged rollback or provide multi-host transactions; production requires an immutable
  audit history and transactional authorization authority before deployment.

## DEC-20260917-303 — Compose pull-code retrieval as disabled local artifact replay

- Status: accepted and implemented for the GH-J14-local application boundary only; no deployed
  route, external listener, production authorization, model/Think use or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued provider-free implementation
  after GH-J13; no provider, production, model or Think authority was required.
- Decision: keep the application service disabled by default. Enabled local composition requires
  explicit absolute custody, admission and composition paths plus Repository/pull identities; it
  verifies caller-owned private modes, canonical composition bytes, sealed custody replay and an
  existing exact admission decision before constructing the service. Startup and health make no
  current-authority, provider or code read. Queries retain the complete GH-J13/GH-J12 checks.
- Reason: the previously proven functions could only be assembled manually, which made it easy for
  a local caller to omit an artifact or bypass the intended admitted entry point. Startup should
  validate static local prerequisites without turning a health probe into provider work.
- Consequences: a local application can expose one coherent disabled/admitted/revoked/unavailable
  state and execute only the governed query path. This is not deployed wiring or production health;
  rollback-resistant authorization, authenticated caller boundaries and operational release
  qualification remain required.

## DEC-20260917-304 — Keep local pull-code preflight artifact-only and content-free

- Status: accepted and implemented for the GH-J15-local diagnostic boundary only; no deployed
  health endpoint, provider qualification, production readiness or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued provider-free implementation
  after GH-J14; no provider, production, model or Think authority was required.
- Decision: load strict canonical private runtime and acquisition-authority artifacts, compose the
  existing GH-J14 service with deliberately unavailable live/code dependencies, and emit only its
  bounded health contract. Provide an explicit `--require-admitted` automation gate while keeping
  ordinary inspection able to distinguish disabled and revoked state. Sanitize every artifact or
  validation failure to one constant diagnostic.
- Reason: operators need to prove that the local sealed-custody/composition/admission chain can be
  assembled without accidentally turning a startup check into a credential, provider, code or
  model read. Reusing GH-J14 avoids a second interpretation of artifact validity.
- Consequences: local automation can fail closed before attempting retrieval, but this diagnostic
  says nothing about current provider authorization, code-store health, authenticated callers or
  production operation. It creates no artifact, listener, deployed route, model input or Think use.

## DEC-20260917-305 — Preserve pull-code admission as a complete append-only decision sequence

- Status: accepted and implemented for the uncomposed GH-J16-local PostgreSQL boundary only; no
  deployed writer, production authorization or runtime activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued provider-free implementation
  after GH-J15; disposable local PostgreSQL and synthetic data were already authorized.
- Decision: store canonical decision bytes plus a digest as append-only rows keyed by tenant,
  deterministic admission ID and decision generation. Serialize writers with a transaction-scoped
  exact-identity lock, retain optimistic expected-generation fencing, and validate the entire
  contiguous history on every read. Keep the existing file store and composition unchanged until
  a later authenticated-writer/composition gate explicitly replaces them.
- Reason: a mutable current row cannot prove revocation history, while composing a new backend
  before its transaction and integrity semantics are proven would create competing architectures.
  Decision histories are short enough that complete validation is safer than trusting a head row.
- Consequences: the database repository preserves application-visible admit/revoke history and
  detects stale concurrency, gaps, substitution and mutation. It does not identify who authorized
  a decision, defeat privileged database tampering, provide an external audit sink, or qualify
  deployed roles/recovery. Those remain required before this can replace the local path.

## DEC-20260917-306 — Inventory disabled code tables without granting a runtime principal

- Status: accepted and implemented for the GH-J17-local release-policy boundary only; no code-index
  workload, pull-code composition or production activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued local/provider-free work
  after GH-J16; disposable local PostgreSQL and synthetic data were already authorized.
- Decision: inventory all ten current code-index tables, retain backup read and migrator ownership,
  and grant no application principal access while the feature is uncomposed. Replace assimilation
  and reconciliation's schema-wide Retrieval access with exact grants on only the three legacy
  embedding tables they already consume. Extend recovery's approved schemas and TOC grammar only
  for the already-present ingestion schema and PostgreSQL trigger entries.
- Reason: inventing a deployed code-index role before a workload exists would violate the disabled
  boundary, while leaving a schema-wide grant would silently authorize every future Retrieval
  table. Exact inventory plus denial closes both failure modes.
- Consequences: database policy and backup/restore now cover the complete current schema, existing
  embedding behavior remains available, and application roles cannot disclose code. A dedicated
  authenticated code-index role remains a later composition requirement, not latent permission.

## DEC-20260917-307 — Bind admission transitions to an exact trusted authority snapshot

- Status: accepted and implemented for the uncomposed GH-J18-local PostgreSQL boundary only; no
  caller authentication, deployed writer, pull-code route, model/Think use or activation is
  approved.
- Authority: on 2026-09-17 the project/change owner directed continued local/provider-free work
  after GH-J17; disposable local PostgreSQL and synthetic data were already authorized.
- Decision: derive each admission command from its exact admission ID, trusted actor, complete
  authority-snapshot digest and generation, expected decision generation, admit/revoke action and
  one bounded reason. Check active tenant/source/installation/Repository/action authority before
  the transaction and the identical snapshot again under the exact-admission lock. Persist the
  canonical command, authority snapshot and resulting decision together in append-only history.
  Keep this as a separate governed store and leave all existing composition unchanged.
- Reason: actor and generation alone cannot detect a malformed authority service that changes scope
  without advancing its generation, while caller-provided audit text can leak data or create an
  unbounded policy vocabulary. A complete authority digest plus bounded reasons makes the exact
  decision provenance deterministic and independently verifiable.
- Consequences: local PostgreSQL can now prove who, under exactly which supplied authority, caused
  each transition and can reject drift, substitution, collisions, stale writers and legacy
  ungoverned history. The authority reader is trusted input, not an authentication mechanism;
  database administrators can still rewrite storage, and no runtime principal can call this store.

## DEC-20260917-308 — Select governed PostgreSQL only in a separate disabled composition

- Status: accepted and implemented for the provider-free GH-J19-local boundary only; no deployed
  workload, caller authentication, release credential, model/Think use or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continued local/provider-free work
  after GH-J18; disposable PostgreSQL and synthetic credentials/data were already authorized.
- Decision: add one explicit configuration whose only backend value is `postgres_governed_v1` and
  whose database connections are injected rather than stored in artifacts. Match the exact caller
  tenant/principal assertion to current decision authority before invoking the GH-J18 writer. Adapt
  governed records to the existing decision-reader seam so GH-J13 query checks remain unchanged.
  Preserve the file-backed composition as local historical/provider-free compatibility, not as a
  fallback. Do not add release roles until a deployed workload and credential lifecycle exist.
- Reason: silently switching GH-J14 would invalidate its artifact-only preflight, while allowing a
  runtime fallback would create ambiguous authorization. Adding an unused production role would be
  latent deployed authority rather than evidence of a local composition.
- Consequences: local callers can exercise the complete governed decision-to-query/revocation path
  with distinct injected reader/writer credentials. Authentication, DSN/secret delivery, a named
  release role, immutable audit, production custody and deployment remain explicit later gates.

## DEC-20260917-309 — Derive admission identity from verified OIDC issuer, subject and organization

- Status: accepted and implemented for the provider-free GH-J20-local boundary only; no live
  identity provider, listener, deployed writer, release credential or activation is approved.
- Authority: on 2026-09-17 the project/change owner chose the recommended OIDC/JWT authenticated
  flow and authorized continued provider-free implementation. No external identity or security
  owner approval is claimed.
- Decision: verify bounded RS256 JWTs against an injected strict JWKS, fixed HTTPS issuer, fixed
  audience and trusted clock. Map only a verified, explicitly allowlisted `org_id` to one internal
  tenant and derive the stable internal principal from a domain-separated digest of issuer and
  `sub`. Ignore mutable profile claims for authority. Pass that principal to the existing GH-J19
  service, preserving its exact match to current GH-J18 authority. Keep configuration disabled and
  omit provider discovery, network transport, sessions and deployment.
- Reason: a signed token proves an issuer's subject but a caller-supplied tenant claim alone does
  not establish Fyralis tenant authority. Exact organization mapping prevents cross-tenant claim
  substitution, while issuer-plus-subject identity survives profile changes without persisting
  external names or email addresses.
- Consequences: synthetic tokens now prove authentication-to-governed-write and fail closed for
  signature, algorithm, key, claim, time and tenant-mapping failures. Selecting and qualifying the
  live provider, claim vocabulary, discovery/JWKS lifecycle, ingress/session boundary, service
  accounts, deployed credentials/roles, immutable audit and production custody remain later gates.

## DEC-20260917-310 — Refresh unknown OIDC keys once without serving stale keys

- Status: accepted and implemented for the provider-free GH-J21-local boundary only; no production
  HTTP transport, live identity provider, listener, deployed workload or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continuation after GH-J20 under the
  standing local/provider-free rule. No external identity or security owner approval is claimed.
- Decision: resolve exact same-origin HTTPS discovery and JWKS responses through an injected bounded
  transport. Cache normalized RS256 signing keys for a fixed local lifetime. Permit one globally
  rate-limited refresh when a token names an unknown `kid`, serialize all refreshes, reject expired
  cache during outage, and rate-limit failed refreshes. Treat the token key ID only as untrusted
  routing input, require the key source and verifier issuer to match exactly, and require GH-J20 to
  verify the complete token afterward.
- Reason: refusing unknown keys until ordinary cache expiry breaks legitimate IdP rotation, while
  fetching for every attacker-selected key creates a provider-amplification path. Serving stale
  keys during an outage weakens revocation and rotation semantics. One serialized bounded refresh
  plus fail-closed expiry addresses all three without a background worker or persistent cache.
- Consequences: provider-free tests prove deterministic caching, concurrency, rotation, outage,
  rollback and malformed-response behavior. DNS, TLS, proxy, redirect and streaming-body
  enforcement are not claimed until a concrete HTTPS adapter is separately qualified.

## DEC-20260917-311 — Keep OIDC metadata transport credential-free and outside ambient proxies

- Status: accepted and implemented for the provider-free GH-J22-local boundary only; no live
  identity provider, listener, deployed workload or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continuation with the recommended
  provider-free flow after GH-J21. No external identity, network or security approval is claimed.
- Decision: use one separate disabled stdlib HTTPS adapter for GH-J21 discovery and JWKS GETs. It
  requires verified hostnames/certificates and TLS 1.2+, ignores environment proxies, follows no
  redirects, sends no credentials/cookies, and enforces mandatory timeout and byte bounds before
  returning the exact final URL, status, content type and body. Injected test trust must retain the
  same verification posture. Collapse all failures to one content-free exception.
- Reason: reusing a source connector client would couple identity metadata to provider credentials,
  retries and wider response limits. Ambient proxies and redirects introduce authority not present
  in the trusted issuer configuration, while unbounded reads can turn login attempts into a local
  resource-exhaustion path.
- Consequences: a disposable local TLS server now proves the concrete network behavior and its
  integration with GH-J21. System DNS still resolves the exact configured hostname; private-address
  denial, DNS-rebinding controls, selected-provider compatibility and deployment egress remain live
  environment gates. No endpoint or runtime composes this adapter.

## DEC-20260917-312 — Admit decisions through one bearer-only content-free HTTP contract

- Status: accepted and implemented for the provider-free GH-J23-local boundary only; no listener,
  live identity provider, session, service account, deployed workload or activation is approved.
- Authority: on 2026-09-17 the project/change owner directed continuation with the recommended
  provider-free flow after GH-J22. No external identity, ingress or security approval is claimed.
- Decision: define one disabled pure HTTP handler for an exact versioned admission identity and
  GH-J18 command. Require one bounded Bearer header and strict bounded JSON, preserve GH-J20 as the
  only caller-identity derivation, and return no decision content on success. Reject duplicate or
  ambient request authority and map authentication, authorization, conflict and availability to
  fixed non-cacheable content-free responses. Add no listener or deployment wiring.
- Reason: passing a `PrincipalContext` from a future network adapter would move authentication
  outside the reviewed chain, while returning governed records would disclose unnecessary tenant,
  Repository and authority data. A pure handler proves the request/security contract without
  prematurely choosing a framework, ingress or identity-provider session model.
- Consequences: synthetic bearer input now reaches the complete governed PostgreSQL append through
  one bounded request seam. TLS termination, client-IP trust, request-rate limits, browser/session
  or service-account semantics, CSRF/CORS policy, provider claims and deployment remain one later
  external composition gate rather than implied behavior.

## DEC-20260917-313 — Route multi-company tokens only to exact preconfigured issuers

- Status: accepted and implemented for the provider-free GH-J24-local boundary only; no identity
  broker/provider, login flow, persistent tenant registry, listener, workload or activation is
  approved.
- Authority: on 2026-09-17 the project/change owner confirmed Fyralis has no current IdP and must
  support multiple companies with different identity systems, then directed continuation with the
  recommended approach. No external identity or security approval is claimed.
- Decision: add one disabled federation registry containing exact enabled GH-J20 configurations
  and an exactly matching service set. Use the token's bounded duplicate-free `iss` only to select
  an already-constructed exact issuer service; never derive a URL, tenant, audience or fallback
  from it. Require the selected service to perform unchanged complete token verification. Retain
  `org_id` as the only current organization contract rather than making claim names configurable.
- Reason: a single fixed issuer cannot serve a multi-company SaaS, but treating an unsigned issuer
  or provider-shaped tenant claim as authority creates SSRF and cross-tenant substitution. Generic
  configurable claim names would hide provider semantics that have not been qualified.
- Consequences: multiple exact issuers and tenants can share one request boundary without trusting
  a tenant/provider header or weakening verification. A future identity broker must normalize a
  stable `org_id`, or each direct provider needs an explicit reviewed organization profile.
  Provider onboarding, registry persistence/revocation, login/session behavior and deployment
  remain external gates.

## DEC-20260917-314 — Retire the speculative shared-control-plane authorization stack

- Status: accepted and implemented as a cleanup of GH-J13–J16 and GH-J18–J24; the historical decisions
  and reports remain evidence, but their runtime, tests, migrations and release wiring are retired.
- Authority: on 2026-09-17 the project/change owner clarified that production Fyralis is BYOC,
  directed that architecture be evaluated before adding security subsystems, and made completion of
  the actual-company GitHub ingestion, graph and Think test the sole current priority.
- Decision: return the executable GitHub path to GH-J12. Preserve its existing source-currentness,
  Repository authority and principal-access checks. Remove the separate pull-code admission stores,
  governed PostgreSQL writer/composition and OIDC verification/discovery/network/request/federation
  stack. Preserve GH-J17's exact code-index inventory, narrowed Retrieval grants and recovery
  corrections because the graph tables remain. Do not replace the retired chain with another
  identity platform.
  Treat each customer deployment as one locally configured organization unless a later approved
  deployment design provides contrary evidence.
- Reason: the retired chain assumed a shared multi-company SaaS control plane. The actual product
  places the data plane and administration inside each customer's environment. The chain was
  disabled, uncomposed and did not improve GitHub acquisition, graph quality, retrieval or Think;
  retaining it would leave thousands of lines of unowned code and two authorization architectures.
- Consequences: the repository keeps the narrower checks already required to avoid stale or
  unauthorized retrieval, while the company test can focus on observable GitHub behavior. A future
  BYOC production boundary may add customer-IAM integration, audit persistence or content-free
  fleet telemetry only from a concrete deployment requirement and with an explicit cleanup plan.

## DEC-20260917-315 — Use an exact clean checkout for the company-test code snapshot

- Status: accepted and implemented for GH-K1 company testing only; it is not production custody.
- Authority: on 2026-09-17 the project/change owner made completion of actual-company GitHub
  ingestion, graph and Think testing the current priority while deferring production hardening.
- Decision: reuse the existing read-only GitHub App qualification for work acquisition and require
  the tester to supply an external clean Git checkout at the exact complete default-branch commit
  named by that qualification. Reject a different checkout root or HEAD and any modified or
  untracked file before import or graph construction. Do not add a second blob/archive downloader.
- Reason: the tester already has approved Repository access, while a new App-token archive custody
  path would add redirect, secret, large-object and snapshot-lifecycle behavior unrelated to proving
  the model flow. Git commit identity plus a clean tree gives the current graph builder exact bytes
  with the smallest test-only seam.
- Consequences: one command can compose work Evidence and the Level-1 graph, followed by existing
  Think preflight and scripted/live lanes. The checkout owner must delete the local clone and trial
  database under the company's test policy. Production must replace this seam with immutable,
  versioned custody acquired and reconciled under installation authority.

## DEC-20260917-316 — Admit code only as exact contextual input to GitHub Think

- Status: accepted and implemented for the GH-K2 controlled company-test boundary; live model
  quality, production operation and code-only State authority are not approved.
- Authority: on 2026-09-17 the project/change owner directed completion of the GitHub flow after
  reviewing the Evidence-versus-code retrieval boundary and explicitly excluded later production
  work.
- Decision: expose one optional private `search_code` tool beside the existing in-session Memory
  Search only for the GitHub company lane. Permit at most two calls per provider session and let the
  model express one to four bounded implementation questions per call,
  while trusted code chooses readable registered Repositories and exact commits/generations.
  Return actual source excerpts with path/line/digest provenance and bounded exact structural
  neighbors. Treat all code as untrusted noncanonical context. It may guide interpretation but may
  not independently authorize a State mutation; existing issued Evidence remains required.
- Reason: indexing without model retrieval provides no Think value, while making every code chunk
  Evidence would trigger excessive churn, cost and incorrect durable company facts. Reusing the
  private in-session tool boundary supplies context only when requested and leaves canonical
  admission unchanged.
- Consequences: the controlled one-Repository operator can now run work Evidence and graph-aware
  Think against the same exact commit. The coordinator already keeps multiple registered
  Repository snapshots separate, but the operator, PR branch comparison, live quality ablation and
  precise Rust/Go cross-file/call coverage remain separately measured boundaries. No production
  transport, webhook, deployment or code-to-State route is added.

## DEC-20260917-317 — Separate GitHub authored reports from provider-owned facts

- Status: accepted and implemented for the GH-K4 local/sanitized company-test boundary; live
  provider compatibility and production activation remain unapproved.
- Authority: on 2026-09-17 the project/change owner approved the recommended model-layer direction:
  GitHub issue/pull-request lifecycle and submitted review disposition may be governing facts;
  issue/PR bodies, comments and review text remain attributed reports; code remains noncanonical
  context and cannot independently establish State.
- Decision: assign catalog-governed attributed-report signal types to the existing issue, issue
  comment, pull request, submitted-review and inline-review Evidence. For each issue and pull
  request, normalize a separate provider-lifecycle Evidence projection; for each submitted review,
  normalize a separate provider-disposition projection. Only those narrow machine projections have
  a governing-fact ceiling. The trusted GitHub adapter derives every signal type from the validated
  relationship and exact source-item shape; source attributes cannot supply or override it.
- Reason: one epistemic ceiling applies to an entire Evidence item. Giving a mixed issue or review
  record governing authority would allow human prose to be promoted as a machine fact, while
  marking everything attributed would discard the useful authority of GitHub's own lifecycle and
  submitted-disposition fields.
- Consequences: five sanitized provider objects now produce eight deterministic Evidence candidates.
  Existing authored source-item keys are preserved, while provider facts receive explicit suffixes
  and no author attribution. Because adding a trusted signal type changes canonical Evidence bytes,
  pre-GH-K4 disposable trial databases must be rebuilt rather than dual-read or silently rewritten;
  historical receipts remain evidence. No schema, migration, runtime dependency, production
  transport, code-as-Evidence path or admission weakening is introduced.

## DEC-20260917-318 — Separate optional code use from a required-context evaluation gate

- Status: accepted and implemented for GH-K5 sanitized evaluation only; default and production code
  Search remain optional and unactivated.
- Authority: on 2026-09-17 the project/change owner directed completion of the GitHub flow and an
  explicit comparison report after approving the code-as-context model boundary.
- Decision: bump the State-only Search prompt to v52 and tell code-enabled sessions to search when
  material GitHub Evidence leaves an implementation claim unresolved. Add a mutually exclusive
  `--require-code-context` evaluation switch that fails the provider session if it finalizes without
  at least one `search_code` call. Keep the default optional; keep the Evidence-only control without
  the tool. Also identify the split GitHub normalized contract as `github-work-v2` and admit only
  that version in the current company importer.
- Reason: two equal sanitized comparisons showed that tool availability and ordinary guidance did
  not cause tool use. A comparison with no code receipt measures only model variance. The explicit
  evaluation gate proves the complete retrieval path and its effect while making the intervention
  visible instead of pretending it is natural model behavior.
- Consequences: the retained candidate produced one exact-commit search, seven cited excerpts and
  one clean finalization while State remained Evidence-grounded. The result is conditional and
  preliminary; it does not prove default tool-selection quality or general model uplift. Historical
  V1 qualifications/receipts remain evidence, but current V2 trials require fresh disposable
  databases. No code becomes Evidence, no admission rule is relaxed, and no production activation
  is added.

## DEC-20260917-319 — Compose qualified GitHub Repositories once per installation

- Status: accepted and implemented for the GH-K6 provider-free company-test boundary; live company
  data, model egress and production operation remain unapproved.
- Authority: the project/change owner directed completion of the GitHub company-test flow and had
  already established that Fyralis must support companies with several projects and Repositories.
- Decision: accept repeated paired qualification/checkout inputs only when every qualification has
  the same tenant, source instance, connector installation and generation. Verify pairs before
  canonical Repository-ID ordering, import the combined work corpus once, build one exact code
  generation per Repository and use one aggregate content-free composition receipt for retrieval.
- Reason: independently importing each Repository under one source would create conflicting global
  audits and fragmented Think plans. One installation-scoped import preserves the existing source
  authority while exact per-Repository graph identities preserve code provenance.
- Consequences: preflight and Think can cover several qualified Repositories and code Search can
  select among the currently readable exact snapshots. No cross-Repository relationship is inferred;
  default branches remain the durable graph scope and PR base/head custody remains the branch-
  specific comparison path. Existing one-Repository commands and receipts remain supported.

## DEC-20260917-320 — Share code-context budget across questions and favor implementation paths

- Status: accepted and implemented for GH-K7 after the owner-authorized V1 rehearsal exposed the
  defect; live model use remains separately gated.
- Authority: the project/change owner authorized the recommended V1 Repository test, whose local
  retrieval proof supplied the concrete failure and correction evidence.
- Decision: cap each returned excerpt at 6,000 characters, interleave candidate selection across
  questions, bound lexical expansion to two specific terms plus one adjacent pair, include
  normalized paths in lexical matching and rank source/scripts ahead of tests/benchmarks.
- Reason: the first real graph probe returned two large weak files for question one and exhausted
  the shared 30,000-character budget before question two. That result would waste model tokens and
  conceal missing coverage.
- Consequences: both questions now receive coverage and a PR-derived entity-resolution question
  selects the implementation module first. Total limits, current authority checks, exact snapshot
  provenance and code-as-context-only semantics are unchanged. This is lexical Level-1 improvement,
  not semantic-ranking or production-latency qualification.

## DEC-20260917-321 — Prefer distinct code spans and retain the implementation subject

- Status: accepted and implemented for the GH-K9 provider-free correction; PR-head context and any
  further private model use remain separate gates.
- Authority: after the project/change owner directed the recommended continuation, the completed
  private V1 batch supplied the concrete overlapping-span miss and authorized no additional model
  egress.
- Decision: do not return a candidate whose line range intersects an already-selected excerpt from
  the same Repository, generation and path. Keep disjoint same-file spans eligible. Generate no
  more than three lexical queries from the first meaningful subject, one longest remaining term
  and the first adjacent pair; ignore GitHub/Fyralis and generic connective words whose scope is
  already fixed by trusted authority.
- Reason: three nested spans from one file consumed 60% of the live context budget, and length-only
  term choice discarded `Codex` in favor of generic longer words. Exact provider-free replay also
  showed that the remaining MCP miss is absent/zero-chunk source coverage, not a reason to add more
  lexical queries.
- Consequences: entity-resolution retrieval selects its implementation module first, overlapping
  spans no longer consume repeated context, and the query-count/character ceilings are unchanged.
  MCP implementation coverage remains honestly incomplete until an exact PR-head graph is composed;
  open-PR code is not inferred to exist on the default branch.

## DEC-20260917-322 — Index default branches fully and open PRs as Evidence-selected overlays

- Status: accepted by the project/change owner and implemented only through the inactive GH-K10
  provider-free selection core; persistence and model-tool activation remain later gates.
- Authority: after reviewing the cost of indexing every branch, the project/change owner directed
  continuation with the recommended default-graph plus open-PR-overlay design.
- Decision: keep one full durable default-branch graph. Represent each open same-Repository PR as an
  exact, explicitly unmerged changed-file head overlay tied to its recorded base. A V2 code question
  must cite Evidence handles issued in the frozen turn; trusted mappings—not question text—select
  at most one PR overlay. Do not index arbitrary branches automatically.
- Reason: every-branch indexing duplicates most code and creates unbounded acquisition, parsing,
  storage and cleanup. Default-only indexing cannot inspect open-PR implementation claims. Evidence-
  selected overlays cover the valuable case without letting the model choose a branch or commit.
- Consequences: the selection contract now distinguishes default truth from unmerged head context
  and fails closed on unknown/mixed handles or stale authority. The active MCP tool remains V1 until
  multi-snapshot storage and effective overlay retrieval pass provider-free tests.

## DEC-20260917-323 — Prove the effective PR view before adding its persistence role

- Status: accepted as the smallest engineering consequence of DEC-322 and implemented in the
  inactive GH-K11 provider-free core; persistence remains a separate gate.
- Authority: DEC-322 approved one durable default graph plus exact open-PR overlays. Repository
  instructions require the smallest executable core before persistence.
- Decision: define an open PR's effective view as exact base minus every changed path plus exact
  head results restricted to those changed paths. Prove selection/result integrity before adding a
  database role for overlays. Do not reuse default-generation promotion for PR heads.
- Reason: the present schema has one current generation per Repository and the build contract
  retires its predecessor. Persisting a PR through that path would silently replace default truth.
- Consequences: deleted and replaced base paths cannot leak, unchanged base files need not be
  duplicated, and the next migration has executable query semantics to satisfy. The active reader,
  MCP tool and model remain unchanged.

## DEC-20260917-324 — Persist PR graphs as ready generations, never Repository heads

- Status: accepted as an implementation consequence of DEC-322/323 and implemented in GH-K12A.
- Decision: include `pull_request_head_overlay` in canonical generation identity and persist those
  builds with status `ready`. Only `default` builds may become `current`, retire predecessors or
  update `code_repository_heads`.
- Reason: the schema already has a durable non-queryable ready state. Reusing it is smaller and
  safer than a parallel graph schema, while branch role domain-separates otherwise equal commits.
- Consequences: overlay graph data is durable and isolated from default retrieval. Registration,
  lifecycle retirement and explicit reads still require their own gate.

## DEC-20260917-325 — Explicit PR reads require active registration and a still-current base

- Status: accepted as an implementation consequence of DEC-322 through DEC-324 and implemented
  provider-free in GH-K12B3; no runtime/model activation is implied.
- Decision: authorize an explicit head read only while its registration is active, its ready graph
  matches exact installation/Repository/commit identity, and its retained base is still the visible
  current default. Lock the governing authority row during retrieval and re-read injected authority
  before returning.
- Reason: a closed PR, narrowed installation or advanced default invalidates the world represented
  by an older overlay even when its immutable graph remains stored.
- Consequences: historical graphs remain evidence but become unreadable immediately when authority
  is absent. Effective lexical retrieval is now executable; symbol/structural and MCP gates remain.

## DEC-20260917-326 — Resolve opaque Evidence handles before exposing PR-aware code context

- Status: accepted by the project/change owner and implemented provider-free in GH-K14; no live
  model, Think or production activation is approved.
- Authority: after GH-K13B, the owner explicitly continued with the recommended fail-closed V2 MCP
  composition while retaining temporary V1 compatibility.
- Decision: expose a separate `search_code_v2` tool whose model-controlled scope consists only of
  questions and opaque Evidence handle tokens issued in the same frozen turn. Resolve handles to
  canonical Evidence IDs through a trusted turn-local mapping before the existing selector runs.
  Never accept Repository, branch, PR, commit, generation or path from the model. Present either V1
  or V2 in a session, never both, and share the existing code-call budget.
- Reason: the semantic prompt exposes run-local handles, not database Evidence IDs. Asking the model
  for canonical IDs would make the approved selector unusable; accepting source identity directly
  would make model text an authority boundary.
- Consequences: provider-free MCP can now reach default or explicitly unmerged effective views
  through lexical, exact-symbol and structural context. Canonical Evidence IDs remain internal.
  GH-K15 moved every active composition to V2, GH-K16 passed its bounded live provider gate,
  GH-K17 restored provenance parity and GH-K18 retired the V1 compatibility implementation.
  Historical V1 receipts and reports remain evidence.

## DEC-20260918-327 — Bind the V2 executor from each frozen turn, not process-global handles

- Status: accepted as the smallest implementation consequence of DEC-326, implemented
  provider-free in GH-K15 and accepted by one bounded required-tool live provider run in GH-K16.
  No production activation or general model-egress authority is implied.
- Decision: the provider may receive a trusted V2 executor factory that is invoked once for the
  exact `SemanticTurnRequest`. GitHub composition recomputes opaque handles from canonical GitHub
  Evidence plus the turn's frozen tenant/Retrieval snapshot and retains only handles actually
  visible in that turn. Repository selection still comes from persisted source-primary commitments;
  default snapshots come from exact composition receipts and PR overlays only from active durable
  registrations. Natural-language code questions are reduced to bounded lexical and exact-symbol
  query candidates before snapshot reads.
- Reason: the model wire intentionally omits canonical Evidence IDs, while a process-global handle
  map would weaken turn isolation. Real PostgreSQL proof also showed that literal whole-question
  search could return no hit even when the requested symbol existed.
- Consequences: company-trial V2 composition is usable without changing or exposing the semantic
  request contract, mixed-source turns do not grant cross-source code authority, and invented
  handles fail in the resolver. The provider still exposes only one code-tool version per session.
  The live provider accepted and used the V2 schema, but the run did not prove quality uplift.
  GH-K17 restored source-free per-excerpt provenance and GH-K18 removed the inactive V1 producer and
  consumer surface while preserving historical evidence.

## DEC-20260918-328 — Bind V2 excerpt provenance atomically to the tool-use receipt

- Status: accepted as the smallest corrective consequence of the GH-K16 audit and implemented
  provider-free in GH-K17; no additional model egress or production activation is implied.
- Decision: replace new V2 aggregate use records with one `github-code-context-use-v3` record per
  successful call. Bind semantic run, provider attempt and tool ordinal to request/result digests
  and each excerpt's Repository, exact commit, graph generation, path, line range and content
  digest. Exclude questions, Evidence handles and source text. Validate the complete provenance
  before appending the one record; preserve historical V2 records without rewriting them.
- Reason: a separate provenance record could leave a partial journal if either append failed, while
  the aggregate V2 record could not reconstruct exact model context. One source-free record makes
  the success boundary atomic at the existing protected append sink.
- Consequences: future V2 calls regain V1's per-excerpt audit value without persisting source code
  or changing retrieval. The receipt's V3 is independent from the model-facing V2 tool version.
  GH-K18 completes the separate V1 producer/consumer cleanup boundary.

## DEC-20260918-329 — Preserve selected snapshot provenance per V2 code need

- Status: accepted and implemented provider-free for GH-K19; exact-PR live quality remains gated.
- Context: V3 use receipts bind exact excerpt commits and generations to a semantic call, but a
  later auditor cannot determine from that journal alone whether each need selected the default
  branch or an unmerged pull-request overlay. Commit identity is necessary but does not record the
  trusted selector's reason or pull identity.
- Decision: write new `github-code-context-use-v4` records with source-free per-need ordinal,
  snapshot kind, pull number, unmerged state and availability accounting. Validate coherence and
  reconcile each need's excerpt count against excerpt ordinals before the atomic success receipt.
  Do not retain questions or Evidence handles.
- Reason: exact-PR comparison requires proof that the candidate received PR-head context, while the
  journal should retain no additional source or model input text.
- Consequences: new writes supersede V3 as the current receipt format without rewriting historical
  evidence. Retrieval, model-visible V2, prompts, Evidence, State, schemas and dependencies remain
  unchanged. A live A/B still requires exact PR capture plus explicit model-egress authority.

## DEC-20260918-330 — Separate exact-PR comparison eligibility from quality judgment

- Status: accepted and implemented provider-free for GH-K20; no live pair or quality result exists.
- Context: equal-looking live receipts are insufficient if the arms used different batches,
  settings or call budgets, and operational count differences do not establish better State.
- Decision: freeze preflight, exact overlay, model/reasoning and equal one-batch budgets before the
  pair. Verify an empty control journal and candidate V4 uses bound to its semantic run and exact
  planned PR head. Emit only an eligibility receipt; never infer semantic uplift from call, excerpt
  or State-effect counts.
- Reason: this isolates code-context availability as the intended intervention while preserving a
  separate human/oracle judgment of whether the resulting State is more correct and useful.
- Consequences: malformed or unequal pairs fail before adjudication, and the provider-free CLI can
  prepare/verify artifacts without model authority. Exact overlay operator composition, live model
  egress and semantic scoring remain separate gates.

## DEC-20260918-331 — Derive a PR overlay from sealed custody and canonical Evidence

- Status: accepted as the smallest implementation consequence of DEC-322 through DEC-325 and
  implemented provider-free in GH-K21; live PR acquisition and model execution remain gated.
- Context: the ready-generation and registration primitives existed, but no operator boundary
  proved that a head graph, PR relationship and issued Evidence all described the same exact pull
  request. Accepting Evidence IDs or changed paths from CLI text would move authority to the
  operator.
- Decision: replay an already sealed PR custody artifact; require an exact same-Repository head and
  still-current base composition; derive the head identity from the qualified base policy; stage
  only provider-listed nonremoved head files; and resolve the current ready authored PR Evidence
  from canonical storage while requiring its current provider-lifecycle Evidence to remain open.
  Include renamed previous paths in the overlay exclusion manifest. Recheck authority, Evidence and
  clean checkouts after the build, then register the ready graph and emit a content-free receipt.
- Reason: this composes existing trusted facts without treating a checkout, CLI argument or model
  text as source authority, and preserves default truth while supporting exact unmerged context.
- Consequences: provider-free sealed custody can now become an idempotent registered overlay.
  Failed or interrupted composition emits no success receipt; an unregistered ready generation is
  retained but unreadable. Live capture, checkout creation, model egress, quality adjudication and
  production activation remain separate gates.

## DEC-20260918-332 — Join cross-endpoint PR evidence by trusted locator, not provider row ID

- Status: accepted and implemented in GH-K23 from live provider evidence.
- Context: GitHub represents one pull request through both Issues and Pull Requests APIs. The live
  authored/lifecycle records carried the issue row ID, while exact base/head custody carried a
  different pull row ID. Treating those provider IDs as equal made valid canonical Evidence
  unreachable.
- Decision: resolve current ready PR Evidence under exact tenant and source authority using the
  canonical `github:repository:<id>:pull:<number>` locator. Require exactly one authored native
  signal and one provider-lifecycle native signal, then validate pull number, open state and every
  source-primary Repository commitment. Preserve the pull-endpoint ID in custody and receipts, but
  do not derive an Issues-API source-item key from it.
- Reason: Repository ID plus PR number is the provider's stable cross-endpoint identity already
  embedded in the trusted canonical locator; endpoint-specific database row IDs are provenance,
  not a shared join key.
- Consequences: live canonical Evidence can authorize the exact overlay without weakening tenant,
  source, readiness, lifecycle or Repository checks. Missing or duplicate typed Evidence still
  fails closed. No schema, migration, normalizer or wire-contract change is required.

## DEC-20260918-333 — Search a selected PR's changed head before its unchanged base

- Status: accepted; initially implemented per route in GH-K26 and completed across the assembled
  need in GH-K28 after GH-K27 exposed the cross-route gap. No further model run, production
  activation or quality-uplift claim is authorized.
- Context: the first exact-PR candidate correctly selected PR #3 and returned its two changed head
  files, but it also returned five broad default-generation files. Those unchanged files exhausted
  the 30,000-character budget, weakened State focus and made the frozen all-head assay ineligible.
- Decision: for a need selected by exact PR Evidence, execute the complete bounded lexical or
  exact-symbol query plan against the overlay's changed head paths first. If that side returns any
  match, return only those head results. Search the exact base-minus-changed snapshot only when the
  changed head produces no match at all. Default-branch needs remain unchanged. Structural
  expansion continues to inherit the selected seed's exact snapshot side.
- Reason: a PR-scoped question should first explain what that PR changes. Simultaneously merging
  broad base matches spends scarce context on weakly related files, while removing base lookup
  entirely would prevent legitimate questions about unchanged dependencies. Staged fallback is the
  smallest policy that addresses the observed failure without inventing cross-generation edges.
- Consequences: PR-head matches cannot be diluted by lexical base noise, while unchanged code
  remains retrievable when no changed path answers the need. The effective view, authority checks,
  changed-path exclusion, limits and provenance stay intact. Search ranking changes without a wire,
  schema, migration or dependency change; historical journals and the failed GH-K25 pair remain
  immutable evidence. Any repeated model comparison still needs fresh explicit authorization.

## DEC-20260918-334 — Arbitrate PR fallback across all retrieval routes

- Status: accepted and implemented provider-free in GH-K28 from the failed GH-K27 gate; no model
  rerun is authorized.
- Context: GH-K26 staged lexical and exact-symbol search independently. In GH-K27, lexical search
  matched the changed PR head while exact-symbol search missed the head and fell back to the base.
  The context assembler then merged two valid head excerpts with two base excerpts, contradicting
  DEC-333's need-level intent and failing the exact-head verifier again.
- Decision: after lexical and exact-symbol searches complete for one Evidence-selected PR need,
  inspect their combined results before adding excerpts or structural seeds. If either route has an
  exact head-generation hit, discard every base-generation fallback from both routes. Retain base
  results only when neither route matched the changed head.
- Reason: fallback is a decision about whether the need can be answered from changed code, not an
  independent entitlement for each retrieval algorithm. Route-local fallback can reintroduce the
  same noise that need-level head priority was designed to remove.
- Consequences: lexical, exact-symbol and structural context now share one coherent snapshot side
  whenever changed code answers the need. The underlying reads remain authority checked and the
  exact base fallback remains available after a complete cross-route head miss. No wire, schema,
  migration, dependency, Evidence or State contract changes. The failed GH-K27 artifacts remain
  evidence, and any validation with a model needs new explicit authority.

## DEC-20260918-335 — Require exact trigger-Evidence coverage on complete inline-search responses

- Status: accepted by the project/change owner and implemented provider-free in GH-K30. No model
  execution, production activation, batching change or State-admission change is authorized or
  implied.
- Context: GH-K29 proved that exact PR-head context improved one implementation claim, but the
  candidate omitted the other five trigger Evidence records after using code Search. Retrieval
  precision alone cannot prove that a complete Think response returned to the rest of its frozen
  batch.
- Decision: version the inline State-only prompt and wire protocol to v53/v35. For every complete
  investigation, finalization or protocol-correction response, issue the canonical sorted opaque
  trigger Evidence handles as `required_evidence_coverage_handles` and require the response to copy
  that exact list as `considered_evidence_handles`. Missing, duplicate, reordered or invented
  handles fail with `evidence_coverage_incomplete` and enter the existing bounded protocol-
  correction path. Exempt semantic-repair responses because they replace only explicitly invalid
  calls while valid siblings remain frozen. Treat coverage as an acknowledgement of review, not a
  requirement to write one State entry per Evidence item.
- Reason: this is the smallest machine-checkable boundary that preserves the existing single-turn
  batching and State semantics while preventing tool use from silently narrowing the declared
  response scope. Opaque handles disclose no new canonical identity or provider authority.
- Consequences: v52/v34 are superseded for current inline execution; historical receipts remain
  immutable evidence. The normal response wire changes only for v35. There is no persistence,
  schema, migration, dependency, ingestion, retrieval-ranking or model-call change. Whether this
  acknowledgement improves live output quality remains a separate explicitly authorized model
  qualification.

## DEC-20260918-336 — Use CocoIndex Core for generic splitting, not Fyralis authority

- Status: accepted by the project/change owner; CX-0 through CX-7 implemented. Representative local
  qualification passed and the disabled company-trial composition now selects the exact profile.
  Deployed/production activation remains unauthorized.
- Context: Fyralis must support companies with heterogeneous and presently unknown language
  portfolios. Maintaining an owned language grammar and splitter matrix as the generic product
  path would make language breadth a permanent Fyralis responsibility. CocoIndex Core already
  supplies maintained filename-based language detection and Tree-sitter-backed recursive splitting,
  but its component update and local-state model does not establish Fyralis's exact-commit,
  tenant/access or atomic-generation authority.
- Decision: use exact-pinned Apache-2.0 CocoIndex Core as the proposed generic language-detection
  and code-splitting primitive behind a narrow blob-analysis contract. Fyralis continues to own
  GitHub acquisition, exact snapshots, immutable generation staging and promotion, PR overlays,
  graph identity, retrieval authorization and Think composition. Do not adopt CocoIndex Code or
  Code Plus, and do not use the CocoIndex incremental engine as Fyralis's generation control plane.
- Reason: this assigns generic parser breadth to a maintained open-source dependency without
  weakening Fyralis's source, snapshot, access or publication guarantees.
- Consequences: CX-2 adds an exact identity-selected service profile but leaves every app/deployed
  composition on the owned profile. CocoIndex supplies the only chunks in its profile; owned
  Python/Rust/Go parsing survives only as symbol/relationship enrichment remapped onto those chunks.
  Syntax-aware selection is limited to the dependency's exact grammar matrix because its splitter
  does not expose syntax diagnostics. CX-3 proved representative scale, exact replay, graph
  integrity and bounded lexical retrieval value on the retained Alpen tree. It also corrected the
  candidate's node-ID domains so the shared cache rebinder reproduces the exact same graph. A
  CX-4 changes only the explicit company-trial composition, carries diagnostic capability into its
  receipts and passes the application/overlay regression gates. A separate cleanup boundary must
  remove a losing generic application selector. CX-5's consumer audit proves the analyzers and
  direct grammar packages remain active dependencies of measured symbol enrichment, while the old
  service profiles still host dormant SCIP/Go semantic and exact-baseline qualification lanes.
  Those items remain until migrated or explicitly retired; an architecture regression prevents
  active application re-selection. No model call, database migration, provider access or production
  activation is authorized by this decision.
  CX-6 further specifies that those language-specific analyzers are non-gating enrichment inside
  the CocoIndex profile: successful generic chunks remain parsed and searchable when enrichment
  cannot produce symbols. The cache-policy version prevents reuse of the superseded gating result.
  CX-7 carries nullable eligible/completed/failed enrichment counts through build and composition
  receipts so this deliberate loss of graph depth is observable without weakening extraction.

## DEC-20260923-337 — Fuse code retrieval only inside an exact authorized snapshot

- Status: accepted and implemented through the controlled CX-10 local company-trial composition.
  Governed model-artifact distribution, company-data execution, deployed composition and production
  activation remain unapproved.
- Authority: the project/change owner directed Fyralis to complete hybrid lexical/vector retrieval
  before deeper language-indexer work and to test company data only after the local path is complete.
- Decision: expose semantic search through the existing Evidence-selected default/PR snapshot
  boundary. Check current tenant, installation, Repository, generation and overlay/path authority
  before query embedding; recheck and lock the selected view afterward. When explicitly enabled,
  combine lexical, exact-symbol and semantic rankings with deterministic reciprocal-rank fusion,
  then perform the existing bounded structural expansion on the selected snapshot side. Keep the
  current application composition disabled until the pinned local artifact is deliberately
  injected and its generations are rebuilt with vectors.
- Reason: the existing current-default-only semantic query could not safely serve exact PR context.
  Running vector search outside trusted snapshot selection could mix commits or repositories, while
  replacing lexical search would lose exact identifiers, constants and error text.
- Consequences: hybrid retrieval can be qualified without changing Evidence, State or Think
  authority. Existing lexical behavior is unchanged when the explicit model root is omitted. CX-10
  now permits a verified external artifact to build and serve complete vector-enabled default and
  PR generations in the local company-trial command; it neither downloads at runtime nor activates
  deployed composition. Customer qualification still needs explicit Repository/data authority and
  a frozen relevance/latency/resource comparison; precise cross-file references remain separate
  SCIP/LSP work.

## DEC-20260924-338 — Background the existing local composition without creating a second indexer

- Status: accepted by the project/change owner and implemented for the CX-14 local operator path;
  no deployed worker, production scheduler, resource SLO or activation is approved.
- Authority: after reviewing the measured CPU embedding bottleneck and the distinction between
  asynchronous execution and resource isolation, the project/change owner directed the recommended
  background lifecycle to continue.
- Decision: wrap the unchanged GitHub company-trial `compose` command in one optional local detached
  process lifecycle. Persist a strict private request containing only paths, numeric limits and the
  database environment-variable name. Require an explicit deadline, lower child scheduling
  priority, track Linux PID plus process-start identity, and expose content-free status,
  cancellation and terminal retry. Keep graph staging/publication inside the existing
  `CodeIndexServiceV1` transaction and do not create a second builder, database job table, queue or
  deployed role.
- Reason: the observed first-build delay is almost entirely local ONNX embedding. Detaching the same
  command lets ingestion and operator work continue without changing generation identity or
  retrieval semantics, while process identity and a deadline make local cancellation safer than
  ad hoc shell backgrounding. A new durable scheduler would be premature before deployment and
  resource ownership are chosen.
- Consequences: local composition can be launched, inspected, cancelled and retried without storing
  its database secret or publishing a partial graph. Nice priority is not CPU/RAM isolation and the
  job still competes for shared host and database capacity. Durable restart ownership, hard
  CPU/memory controls, metrics and production operation remain deferred.

## DEC-20260924-339 — Checkpoint validated embedding batches without publishing partial generations

- Status: accepted by the project/change owner and implemented for the CX-15 local/provider-free
  boundary; no production retention, purge, deployment or activation is approved.
- Authority: after CX-14, the project/change owner directed the recommended next boundary to
  continue. The evidenced failure was that hour-long interrupted builds retained no completed
  embedding work on the available CPU-only host.
- Decision: after each bounded embedding batch passes the existing output validation, commit it to
  the existing tenant/model/input-addressed derived cache and emit progress only after that commit.
  Keep generation rows, graph-linked chunk embeddings, receipts and Repository-head promotion in
  the unchanged final transaction. On retry, treat only cache rows present before the attempt as
  reused receipt coverage and compute the remainder. Expose attempt-specific content-free progress
  through the existing local job status.
- Reason: the cache already exists specifically to reuse exact pinned-model work across immutable
  generations. Moving its write earlier preserves that purpose across interruption without making
  partial vectors searchable or creating a second job/schema architecture. Keeping graph-linked
  rows and promotion atomic prevents partial readiness.
- Consequences: a failed build can leave tenant-scoped derived cache rows, deliberately superseding
  the prior all-or-nothing cache rollback expectation. Those rows contain vectors rather than source
  text and confer no generation visibility or Think authority. Production still needs governed
  retention/purge, access-lifecycle cleanup, deployed job ownership and resource isolation.

## DEC-20260925-340 — Publish lexical readiness before asynchronous hybrid promotion

- Status: accepted by the project/change owner and implemented for the CX-17 local/provider-free
  company-trial path; no deployed composition or production activation is approved.
- Authority: after reviewing the measured CPU-only embedding delay, the project/change owner
  directed Fyralis to complete the lexical-first/hybrid-later readiness split before SCIP work.
- Decision: for the explicit progressive command, first compose and atomically publish the existing
  vector-free CocoIndex generation. Only after that receipt exists, launch the existing detached,
  resumable composition with the pinned embedding model into a separate output directory. Treat the
  lexical and hybrid products as distinct immutable generation identities for the same exact commit.
  Keep the lexical generation current after any hybrid failure; retire it only when the complete
  hybrid generation atomically promotes. For multi-Repository composition, stage every generation
  as ready, seal the replacement composition receipt, and switch all Repository heads in one
  transaction so no mixed aggregate is exposed. Select lexical or hybrid retrieval using the
  corresponding exact composition receipt and explicit model presence, with no silent semantic-
  readiness claim; a receipt without successful current-head promotion remains unusable.
- Reason: semantic vectors improve conceptual recall but took almost an hour on one representative
  Repository. Files, chunks, exact symbols and lexical search are useful much earlier and do not
  depend on vectors. Making them wait conflated base graph readiness with optional enrichment.
- Consequences: local company trials can use exact-snapshot lexical code retrieval while vectors are
  computed. Existing direct commands remain available; generation derivation, public receipt
  schemas, authority checks and database schema remain unchanged. Multi-Repository build receipts
  now remain `ready` until their one atomic head promotion. Once hybrid promotes, old lexical
  receipts are stale and fail closed. This does not accelerate embeddings, parallelize Repositories,
  add SCIP, isolate resources or qualify production operation. The real 96-chunk provider-free
  process canary and multi-Repository failure regressions are recorded under CX-17.

## DEC-20260925-341 — Treat SCIP as optional matrix-bound enrichment of CocoIndex generations

- Status: accepted by the project/change owner and implemented for the CX-18 provider-free import
  boundary. Indexer execution, company-data use, deployed workers and production activation remain
  disabled and unqualified.
- Authority: after CX-17, the project/change owner directed Fyralis to proceed with SCIP indexers
  behind an enable/disable boundary for later cloud execution.
- Decision: keep CocoIndex as the generic chunk/syntax owner and represent SCIP as an optional
  `disabled | qualified` enrichment policy. A qualified policy binds one exact pinned indexer per
  language plus the independent SCIP CLI and position encoding into a deterministic matrix digest.
  Import language-neutral SCIP JSON only after clean lint, exact source coverage and tool identity
  validation. Several language artifacts may form one deterministic bundle only when they exactly
  cover the matrix without duplicate languages or paths. Store exact references and implementation
  relationships in the existing generation; do not describe them as deeper syntax trees.
- Reason: compiler-aware definitions, references and implementations are useful graph facts, but
  they depend on language-specific build environments and have already failed representative lint
  gates. They must not delay or invalidate the useful CocoIndex lexical/hybrid product.
- Consequences: the old Python adapter remains as a compatibility wrapper, while the importer and
  current-reference query are no longer Python-profile restricted. The selected CocoIndex profile
  can accept a matrix-matching validated import without a schema migration. UTF-8 versus UTF-16
  column semantics are pinned per indexer instead of guessed from inconsistent producer metadata.
  No application command runs an indexer yet; `qualified` execution remains unavailable until a
  later boundary supplies and qualifies the isolated runner for each language/toolchain.

## DEC-20260925-342 — Separate SCIP candidate execution from graph qualification

- Status: accepted by the project/change owner and implemented for the CX-19 local/provider-free
  runner boundary; no Rust/Go/Python matrix, build environment, graph import, company execution or
  production activation is qualified.
- Authority: after CX-18, the project/change owner directed the recommended SCIP flow to continue
  behind an enable/disable switch for later cloud use.
- Decision: provide one explicit local `disabled | qualified` command whose qualified path verifies
  pinned binaries and an exact source tree, runs index/lint/JSON conversion inside a networkless
  capability-free Bubblewrap boundary with hard resource limits, and emits a content-free receipt
  plus candidate artifacts. Do not publish those artifacts or describe process success as semantic
  qualification. Reject build-environment-dependent indexers until their complete toolchain and
  dependency/cache inputs have separately pinned identities.
- Reason: safe execution is necessary before language qualification, but the retained Rust and Go
  whole-repository artifacts failed independent lint. Combining execution with graph publication
  would allow an operational switch to bypass the frozen semantic gate or make optional enrichment
  block the useful lexical/hybrid graph.
- Consequences: the real subprocess boundary and operator switch can be tested with sanitized tools
  while existing code retrieval remains unchanged. A subsequent language-specific boundary must
  define its read-only build environment and pass lint, frozen navigation, deterministic replay and
  representative resource gates before its matrix can be used for graph enrichment.

## DEC-20260925-343 — Bind build environments as immutable runner bundles

- Status: accepted by the project/change owner and implemented for the CX-20 provider-free
  candidate boundary; no language matrix or graph import is qualified.
- Authority: after CX-19, the project/change owner directed the recommended disabled SCIP-indexer
  path to continue.
- Decision: for an indexer that requires a build environment, bind the matrix's runner-artifact
  digest to a deterministic manifest of every executable/read-only file or tree. Require exact
  runtime bindings, sandbox-only allowlisted environment values, pre/post bundle verification and a
  distinct `candidate_complete` result. Preserve raw-index provenance but compare semantic replay
  using a lossless canonical ordering of only SCIP's order-free repeated collections.
- Reason: hashing only the indexer binary would leave compiler, standard library and dependency
  inputs outside generation authority. Calling a candidate “qualified” before frozen scoring would
  invert the gate. `scip-go` also proved that byte-identical protobuf output is too strong when only
  repeated-field order varies, while arbitrary filtering would be unsafe.
- Consequences: real build-dependent candidates can run without ambient host/toolchain authority,
  and semantically identical replay is deterministic without hiding raw custody differences. The
  first Go candidate remains rejected at 2/3 because it omits implementation relationships. The
  active lexical/hybrid graph and deployed runtime are unchanged.

## DEC-20260925-344 — Own only the minimal pinned SCIP linter correction

- Status: accepted by the project/change owner and implemented for the CX-22 validator boundary;
  no language matrix, graph import or runtime activation is approved.
- Authority: after CX-21 isolated the official linter's cross-document ordering defect, the
  project/change owner directed the recommended minimal pinned correction to continue.
- Decision: retain a complete patch against exact SCIP `v0.10.0` source that registers all document
  symbols before validating any cross-document relationship and sorts paths for deterministic
  traversal. Bind its source commit, official build toolchain, patch and reproducible binary digest.
  Change no symbol rule, relationship rule or diagnostic classification. Require the corrected
  linter to pass its upstream regression, complete command tests and deterministic sanitized replay,
  while keeping every representative producer diagnostic fail-closed.
- Reason: waiting on upstream would preserve a known invalid validator, while ignoring the lint
  result or replacing it with Fyralis semantic spot checks would weaken the independent gate. The
  smallest auditable correction restores the algorithm the upstream source already intends.
- Consequences: the sanitized full-semantics Go candidate now passes the corrected validator, but
  the representative `gnark` artifact remains rejected for 43,709 missing-symbol errors, 37
  duplicate-symbol warnings and one ambiguous frozen answer. No matrix is admitted. A different or
  corrected producer must satisfy the unchanged representative gate before graph publication.

## DEC-20260926-345 — Complete GitHub V1 without SCIP or live language servers

- Status: accepted by the project/change owner and implemented as the GH-V1-1 architecture and
  documentation boundary. It changes no provider, model, deployed or production activation.
- Authority: on 2026-09-26 the project/change owner chose CocoIndex lexical/vector retrieval plus
  the minimal chunk graph for V1 and directed completion of the GitHub flow without waiting for
  SCIP.
- Decision: define the GitHub V1 code product as exact authorized snapshots, CocoIndex chunks,
  lexical search, optional complete-only vector fusion and bounded containment/adjacency expansion.
  Keep default-branch and issued-Evidence-selected PR-overlay identities exact. Exclude SCIP and
  language-server execution from the V1 completion gate and active company composition. Preserve
  their rejected experiments and dormant generic service contracts until a separate consumer audit
  either deletes them or an evidenced exact-navigation requirement qualifies them.
- Reason: Fyralis uses code as supporting context for company reasoning, not as an IDE or exhaustive
  static-analysis product. Hybrid retrieval answers the present contextual questions across a much
  broader language set, while representative SCIP artifacts remain invalid and language servers
  would add an unnecessary query-time service lifecycle.
- Consequences: V1 does not claim exhaustive references, interface implementations, call graphs or
  impact analysis. The active command must keep `scip_indexer_matrix_digest=None`, expose no
  semantic-index switch, and preserve lexical readiness when vectors are absent or incomplete.
  Future exact-navigation work requires observed retrieval failures and its own language/toolchain,
  resource, access and quality gates; it cannot silently reenter V1 composition.

## DEC-20260926-346 — Refresh closed work from the prior capture start and reread all open work

- Status: accepted by the project/change owner through the standing GitHub V1 implementation
  direction and implemented for the local/provider-free GH-V1-3 boundary. Live-provider lifecycle
  and production operation remain unqualified.
- Authority: on 2026-09-26 the project/change owner directed completion of GitHub V1 one boundary at
  a time without stopping for provider-free work.
- Decision: require a digest-pinned prior qualification receipt for incremental refresh, verify its
  exact installation generation and Repository authority, use its capture-start instant as the
  closed-work lower bound, and always reread the complete open-work inventory plus selected threads.
  Reconcile PR code-overlay registrations only after successful work/default-graph composition from
  that complete open inventory. Treat absence only as reason to revoke optional overlay retrieval
  authority; never turn it into canonical deletion Evidence.
- Reason: provider timestamps permit bounded incremental closed-work polling, but an end-of-run
  cursor can skip changes that arrive during a poll and a delta-only open query cannot prove which
  overlays remain eligible. Full open rereads are bounded and supply the safety inventory needed by
  exact unmerged-PR Search.
- Consequences: unchanged closed history is no longer reread on each refresh, while open PRs and
  issues remain current and stale overlays fail closed. A cursor older than the approved history
  window requires a new initial capture. This is local polling/reconciliation plumbing, not proof of
  GitHub deletion semantics, permission-revocation delivery, webhook operation, live pagination or
  production scheduling.

## DEC-20260926-347 — Reuse exact composition validators for one read-only local doctor

- Status: accepted by the project/change owner through the standing GitHub V1 implementation
  direction and implemented for GH-V1-4. It is not a deployment or production health contract.
- Authority: on 2026-09-26 the project/change owner directed completion of GitHub V1 without
  stopping for local/provider-free boundaries.
- Decision: expose one read-only company-trial `doctor` that loads the same sealed qualifications,
  combines the same installation authority, verifies the same exact clean checkouts, compares the
  database's applied migrations and checksums with the installed migration bundle, requires the
  qualified pgvector version, and optionally loads the exact pinned local embedding artifact. Emit
  a content-free canonical JSON result, but do not make it an input authority for compose.
- Reason: receipt/checkout/schema/model drift should fail before expensive indexing or any Think
  gate. A second manifest consumed by compose would duplicate authority and create drift; reusing
  the existing validators provides the useful preflight without another architecture.
- Consequences: operators get one deterministic local readiness result and compose remains the
  only mutating path. `ready` is point-in-time prerequisite evidence only; it proves no provider
  behavior, source freshness, graph quality, representative scale or production operation.

## DEC-20260926-348 — Preserve first grounding recovery pointer across canonical recapture

- Status: accepted through the project/change owner's authorized GitHub V1 live lifecycle gate and
  implemented after the disposable live refresh reproduced the defect.
- Authority: the project/change owner authorized creation, mutation, read qualification and later
  deletion of one private synthetic Repository and directed continued GitHub V1 completion.
- Decision: when the same canonical Evidence command is delivered from a different raw custody
  object, retain the first `recovery_pointer` on the existing deterministic grounding-work item and
  accept the new normalized delivery with its own exact raw-lineage receipt. Continue requiring all
  Evidence, route, claim, source authority, installation generation and arrival-access fields to
  match exactly; do not update or fork grounding work merely because recapture lineage changed.
- Reason: provider refreshes legitimately recapture unchanged mutable records into a new sealed raw
  object. One Evidence/route must have one grounding lifecycle, while every transport delivery still
  needs its own custody lineage. Requiring the operational recovery pointer to equal across captures
  quarantined valid duplicates and prevented incremental import.
- Consequences: duplicate recapture resumes pending/current grounding safely, keeps the original
  recovery target stable and preserves both raw objects in delivery receipts. A changed candidate,
  authority, access assertion, primary claim or route still fails closed. No schema or migration is
  changed.

## DEC-20260926-349 — Separate default-graph freshness from GitHub work Evidence

- Status: accepted through the project/change owner's standing GitHub V1 implementation direction
  and implemented for GH-V1-8. It does not authorize Think, deployed scheduling or production use.
- Authority: GH-V1-7's authorized live lifecycle produced a valid zero-work receipt, and the owner
  directed continued GitHub V1 completion until a concrete external fact was required.
- Decision: allow a sealed GitHub qualification with zero normalized work to create one
  authority-bound V4 import receipt with zero Evidence, Objects, bindings, routes and batches.
  Permit exact default-graph composition and promotion from that receipt. Continue requiring a
  nonempty Repository inventory and exact current authority. Reject Think preflight explicitly when
  the import contains zero Evidence. For multi-Repository composition, work may cover any authorized
  subset while code products still cover every selected Repository.
- Reason: default-branch code can advance without an issue, pull request, review or comment changing.
  Requiring a work record either leaves retrieval stale or pressures the system to invent Evidence.
  Code freshness and reasoning eligibility are independent facts.
- Consequences: polling can keep exact code retrieval current without fabricating canonical Memory
  or spending model calls. Existing positive-work behavior is unchanged. Code remains noncanonical
  context and cannot independently trigger or justify State. No schema, migration, dependency or
  production runtime is added.

## DEC-20260927-350 — Complete the backbone before expanding sources and hardening identity

- Status: accepted by the requesting project/change owner on 2026-09-27.
- Authority: the owner approved the product-completion plan with two explicit corrections: V1 must
  include multiple sources beyond Jira, GitHub, Slack and Notion before final testing, and stronger
  actor/entity resolution should follow the first functional V1 path rather than lead it.
- Decision: treat Jira, GitHub, Slack and Notion as the reference-source wave, then select and certify
  multiple additional source families on the shared backbone before full-system qualification. Use
  existing exact source-reference Object grounding as the initial test-sufficient policy; keep
  unresolved primary claims parked, prohibit model-chosen identity, and perform governed
  cross-source identity hardening after functional source completion but before final qualification.
- Reason: transport, custody, replay and source lifecycle must be proved once as a shared backbone,
  while V1 still needs broader company coverage. Rich identity semantics should be evaluated over
  the actual selected source set instead of delaying or coupling the backbone to speculative
  cross-source matching.
- Consequences: source expansion is part of V1 rather than post-V1 work. The exact additional source
  set requires a later named owner choice. C7 is an operational grounding boundary, not the final
  identity-quality claim; C18/P7F remains mandatory before P8. No source, credential, model, Think,
  deployment or production access is activated by this sequencing decision.

## DEC-20260927-351 — Pin a disposable Kafka/MinIO reference stack and optional clients

- Status: accepted under the owner's 2026-09-27 approval of the C1 implementation boundary and
  implemented locally; the `aioboto3` client selection alone is superseded by DEC-20260927-352.
  The `aiokafka` and `cramjam` client selections are superseded by DEC-20260927-353. The stack and
  remaining Kafka client pin remain active.
- Decision: use digest-pinned Apache Kafka 4.0.2 in single-node KRaft mode with topic auto-creation
  disabled, digest-pinned MinIO/MinIO Client with a versioned raw bucket, loopback-only host ports,
  externally supplied synthetic local credentials, and disposable named volumes. Pin
  `aioboto3==15.5.0`, `aiokafka==0.14.0`, `confluent-kafka==2.14.2`, and `cramjam==2.11.0` in the
  optional `ingestion-runtime` extra.
- Reason: C2/C3 need one reproducible provider-free environment and exact candidate libraries before
  receipt, conditional-write, offset, retry and shutdown semantics can be tested. Keeping the extra
  optional prevents unfinished infrastructure clients from entering the default application runtime.
- Consequences: C1 proves pinned dependency resolution, explicit local topic/bucket provisioning,
  restart-safe initialization and complete disposal. It does not prove an S3 write, Kafka delivery
  receipt, consumer commit, provider path, production security, cloud compatibility or application
  activation. MinIO is a local S3-compatible reference only; production remains vendor-neutral.

## DEC-20260927-352 — Match the S3 client to the accepted synchronous custody port

- Status: accepted through the owner's authorized C2 boundary and implemented provider-free; no
  production storage or credentials are approved.
- Context: C1 carried the donor's asynchronous `aioboto3` candidate, but the accepted V1
  `RawObjectStore`, acquisition clients and custody transaction are synchronous. No runtime code had
  consumed the candidate.
- Decision: replace `aioboto3` with directly pinned `boto3==1.40.61` and restrict boto3/botocore
  imports to `connectors/runtime/s3.py`. Keep credentials in the SDK chain, configuration free of
  secret values, I/O bounded by exact time/size/retry settings, and public failures free of bucket,
  endpoint, key, content and provider-response text. Do not introduce an event-loop bridge or a
  parallel async custody contract.
- Reason: a hidden loop per write risks deadlock and lifecycle ambiguity, while converting the full
  custody path would expand C2 without product value. The synchronous SDK supports the required S3
  conditional operation directly and passed the pinned MinIO contract.
- Consequences: C2 has one storage architecture and no unused asynchronous S3 dependency. A future
  measured need for async acquisition must redesign the entire owning worker boundary rather than
  wrap this adapter ad hoc. At C2 close the Kafka consumer choice remained a C3 decision; it is now
  resolved by DEC-20260927-353. This decision changes no canonical receipt bytes, source, database,
  Object, model or Think behavior.

## DEC-20260927-353 — Use one synchronous Kafka client behind the accepted receipt ports

- Status: accepted through the owner's authorized C3 boundary and implemented provider-free; no
  production broker, credential, source or application activation is approved.
- Context: C1 retained both `confluent-kafka` and `aiokafka` as donor-informed candidates. The
  accepted V1 custody and normalization ports are synchronous, and no runtime path consumed the
  asynchronous candidate. Keeping both would create two lifecycle, rebalance and error models for
  one broker boundary.
- Decision: use pinned `confluent-kafka==2.14.2` with native zstd for callback-confirmed idempotent
  publication, exact topic administration and manual synchronous consumption/commit. Remove
  `aiokafka` and its
  transitive async-timeout dependency, and remove unused `cramjam`. Restrict SDK imports to
  `connectors/runtime/kafka.py`.
  Cooperative-sticky assignment must use incremental assign/unassign; revocation fences pending
  local deliveries. A commit requires the oldest delivered offset and its exact processed-message
  digest, and advances the broker to offset plus one only after synchronous broker success.
- Reason: one client matches the current synchronous transaction boundaries and avoids event-loop
  bridges or parallel shutdown semantics. Real disposable Kafka exposed that cooperative assignment
  rejects eager `assign()`, so the exact rebalance protocol is part of the qualified contract rather
  than an implementation detail.
- Consequences: producer-local queue acceptance is never a custody receipt, automatic topic creation
  and offset advancement remain disabled, and failures are bounded and content-free. C3 proves the
  provider-free adapter and restart contract only. Persistent acquisition/cursor composition,
  workers, ACLs, production TLS/SASL identities, provider traffic and canonical writes remain later
  boundaries. No canonical bytes, database schema, Object, model or Think behavior changed.

## DEC-20260927-354 — Persist acquisition intent before custody and advance cursors last

- Status: accepted through the owner's authorized C4 boundary and implemented provider-free; no
  provider, worker, deployment, production credential or source activation is approved.
- Context: S3 and Kafka are independent from PostgreSQL. A provider cursor advanced from an
  in-memory acknowledgement could skip a page after process failure, while attempting distributed
  exactly-once semantics would add a coordinator the product does not need.
- Decision: keep one current installation authority row, retain generation-scoped resources and
  cursor histories, store only digests of random lease tokens, and fence every mutation by tenant,
  source instance, installation, generation, resource, lane and fencing token. Persist a prepared
  capture intent, obtain immutable S3 plus broker-confirmed Kafka custody, persist the strict custody
  receipt, then advance the resource cursor and complete the attempt in one PostgreSQL transaction.
  Replays must reuse capture identity and resume the persisted state. Pause invalidates leases;
  operator cursor reset requires a paused installation, exact cursor version, named operator and
  reason. Live resources are leased before bounded historical ranges.
- Reason: this is the smallest recoverable transaction that prevents cursor-ahead-of-custody loss
  while preserving at-least-once transport. Authority checks on every composed object prevent a
  valid lease or resource from another tenant being paired with the caller's installation.
- Consequences: failure after Kafka acknowledgement but before receipt persistence may physically
  redeliver one stable-key raw message; downstream deterministic processing must absorb it. C4 does
  not claim cross-system exactly-once delivery. Existing Jira memory state remains test/trial-only
  until C12 adoption, and the direct document importer remains until C6 parity. No provider client,
  runnable worker, normalization, Evidence, Object, authorization or Think path is added.

## DEC-20260927-355 — Keep normalization database-free and make Kafka outcomes the recovery boundary

- Status: accepted through the owner's standing authorization of the C5 boundary and implemented
  provider-free; deployed activation, provider traffic and canonical custody are not approved.
- Context: C5 needs recoverable normalization and audited redrive, while the approved role contract
  gives `raw-normalizer` zero database connections. Adding a PostgreSQL attempt ledger would create
  a second offset authority beside Kafka before a demonstrated need.
- Decision: bind raw work to the C3 manual consumer, S3 recovery pointer and closed application
  normalizer registry. Strictly verify raw message/object identity and canonical normalized wire
  bytes. Publish every normal/control output or one typed metadata-only DLQ before the digest-bound
  contiguous raw commit. Encode parked attempt generation in the DLQ. Redrive only an exact parked
  delivery, require a named operator/reason and matching generation, enforce a caller-supplied
  attempt ceiling, do not recommit the original raw offset, and confirm a deterministic
  control-topic audit after the retried outcome.
- Reason: Kafka already durably owns delivery position and confirmed output while S3 owns raw bytes.
  This is the smallest recoverable core and preserves the zero-database normalizer boundary.
- Consequences: the C5 worker cannot write Evidence, Object, authorization or Think state. A failed
  output, DLQ or redrive-audit confirmation remains retryable; deterministic keys make replay
  idempotent and collisions fail closed. Deployment configuration/activation and provider-specific
  registry entries remain later gates. The legacy synthetic Jira stream mapping is fixture-only and
  must be removed at the governed C12 adoption gate.

## DEC-20260930-356 — Commit normalized offsets only from durable terminal custody

- Status: accepted through the owner's standing authorization of the C6 boundary and implemented
  provider-free; no provider registration, deployed activation, grounding, authorization or Think
  approval is implied.
- Context: canonical Evidence custody is already transactional in PostgreSQL, while malformed
  normalized bytes and control records may not contain a trustworthy tenant identity. Kafka still
  needs one terminal durable result before advancing their source-isolated partition.
- Decision: use one closed application capability registry for source, accepted normalizer version,
  trusted authority reload, descriptor reload and coordinator dispatch. Reuse the existing guarded
  coordinator for authority-bound normalized records. Persist controls and authority-unbound poison
  records in a separate immutable metadata-only receipt keyed by exact cluster/topic/partition/
  offset and payload digest. Give the C3 manual consumer one generic durable-outcome receipt and
  commit only the oldest digest-matching delivery after PostgreSQL success.
- Reason: malformed input cannot safely invent a tenant merely to fit a tenant-scoped receipt, and
  Kafka already owns delivery order. A small non-Evidence receipt closes the poison-record loop
  without a parallel offset ledger or fabricated canonical data.
- Consequences: `EVIDENCE_STORED_PENDING_GROUNDING`, `NO_ROUTE_COMPLETE`, `CONTROL_COMPLETE` and
  `QUARANTINED` are acknowledgement-eligible only after durable custody. Store/authority outages
  leave offsets uncommitted. Control records create no Evidence, routes remain fail closed, and
  source authority implementations/deployment remain later governed boundaries.

## DEC-20260930-357 — Ground exact references against one pinned catalog generation before authorization

- Status: accepted through the owner's standing authorization of the C7 boundary and implemented
  provider-free; current authorization, route release, provider activation and production scale are
  not approved.
- Context: the retained trial grounders create Objects and combine grounding with readiness. The
  governed path instead needs deterministic resume after Kafka custody, durable ambiguity/miss
  outcomes and no accidental route release while catalog correction may happen concurrently.
- Decision: bulk-claim pending work under expiring `SKIP LOCKED` leases, record every attempt, pin
  and recheck one Object Registry version, and use only pre-registered exact source references for
  typed primary and actor identity. Keep actor resolution as metadata provenance. Extract exact
  catalog name/alias spans and persist them through the existing append-only binding API. A required
  primary miss parks; malformed claim/policy authority quarantines; incidental misses do not block
  a correctly grounded primary. Audited redrive starts a new attempt after correction.
- Reason: this is the smallest useful, recoverable identity core. It gives Think a stable primary
  Object later without guessing people or conflating source metadata with literal text.
- Consequences: C7 may write only `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`, never
  `READY_FOR_THINK` or route readiness. Catalog mutation during a pass retries. Trial grounders are
  retained only until governed Jira/GitHub adoption and are explicitly owned by
  TODO-20260930-094. Fuzzy identity, automatic Object creation and cross-source person merging stay
  deferred to C18.

## DEC-20260930-358 — Current source authority is a mutable denial overlay and the sole READY writer

- Status: accepted for the local/provider-free C8 boundary.
- Decision: preserve immutable Evidence and append-only authority transitions, but maintain
  monotonic current heads for installation, scope, item and primary lifecycle truth. Every governed
  source-ingestion append creates a deny-by-default Evidence authorization head atomically with its
  guarded route. In the governed path, a source-neutral authorization coordinator may write
  `READY_FOR_THINK` only after
  exact grounding, current installation generation, active item/primary lifecycle, complete allowed
  scopes, current Evidence head and the supplied principal compartments all agree. Any current-head
  change immediately parks affected work and denies Evidence/routes; later explicit reevaluation is
  required to promote again.
- Consequences: permission revocation does not wait for Evidence deletion or derived-State cleanup.
  Ordinary current and pinned Retrieval visibility share the mutable overlay, while the trusted
  exact grounder uses a distinct arrival-only visibility function. A final source-ingestion claim
  requires both route readiness and the authorized route head. Legacy non-ingestion Evidence keeps
  its prior behavior when no overlay exists. C9 still owns database RLS and production identities;
  C12–C17 own provider-specific producers of current authority truth.
- Compatibility: the retained local GitHub trial grounder mirrors its pre-existing readiness into
  the new authorization projections solely to keep historical trial workflows runnable. It is owned
  by TODO-20260930-094 and must be removed at C13; it is not an alternate production authority.
- Evidence: migration `ingestion/005_current_authorization.sql`, focused PostgreSQL operation/race
  tests, route-claim regressions, Retrieval regressions and least-privilege database-role checks.

## DEC-20260930-359 — Use fail-closed session-tenant RLS as local query-bug containment

- Status: accepted for the local/provider-free C9 boundary; production identity authority remains
  open.
- Decision: make the final migration component enumerate every current runtime table containing a
  `tenant_id`, enable one `fyralis_tenant_isolation` policy, and use the same session tenant for
  `USING` and `WITH CHECK`. Absence is denial. Bind only normalized tenant identifiers to idle
  process-role connections. Keep migrations owned by the non-runtime migrator and do not force RLS
  on the table owner, so forward migrations and recovery remain operable.
- Consequences: ordinary process-role SQL is protected from missing tenant predicates across
  singular and batch reads/writes. Future tenant tables must enable the same policy in their own
  migration or advance the final security component and pass the exhaustive inventory test. This
  is not a defense against a stolen process credential that can reset its own custom PostgreSQL
  setting. BYOC pool reset, external database identity, backup custody, Kafka/S3/network isolation
  and target-cluster proof remain C19/C20 gates.
- Evidence: `security/001_tenant_rls.sql`, exhaustive policy-expression inventory and disposable
  PostgreSQL non-owner tests for absent, matching and cross-tenant contexts.

## DEC-20260930-360 — Freeze signal-index cutoffs and activate generations monotonically

- Status: accepted for the local/provider-free C10 boundary; no embedding provider, deployed worker
  or production activation is approved.
- Decision: create the generation and its durable job from one immutable Evidence/semantic cutoff
  plus exact model identity. Persist each validated batch in the existing derived projection. A
  bounded renewable lease owns one attempt; cancellation and failure preserve checkpoints, and an
  audited retry resumes only missing rows. Activation is complete-only and serialized per tenant;
  a late generation whose cutoff is dominated by the active generation terminalizes as
  `SUPERSEDED` instead of moving the active pointer backward. An explicit same-cutoff rebuild pins
  the generation it intends to replace and fails closed if that active pointer changes.
- Consequences: current ingestion can advance while a build runs. A complete but already-lagging
  generation may become active, yet Retrieval will omit its vector lane for a newer snapshot and
  continue through canonical exact/lexical pathways. Pre-C10 unfinished generations have no proven
  immutable target and are retired during upgrade rather than guessed. Derived-generation deletion
  remains disabled pending TODO-20260930-095 because pinned replay and retention requirements are
  not yet fixed.
- Evidence: `retrieval/007_signal_index_jobs.sql`, the source-neutral worker lifecycle tests,
  existing embedding/Retrieval regressions and migration/release gates.

## DEC-20260930-361 — Fence code-index publication by durable job ownership and observed head

- Status: accepted for the local/provider-free C11 boundary; governed custody wiring and deployed
  activation remain open.
- Decision: persist one deterministic job per exact code generation and immutable custody reference,
  with bounded leases, attempts and audited cancel/retry controls. Resolve snapshot contents only
  after a worker owns the job. Re-read exact installation/Repository authority during analysis and
  immediately before publication. For a default-branch replacement, persist the Repository head
  observed at enqueue and atomically require that same head at publication; a late completion is
  `SUPERSEDED`. PR-head generations remain ready-only and use the existing separately authorized
  overlay registry.
- Consequences: failure, cancellation, revocation and worker death cannot expose a partial graph or
  regress a newer default head. Existing authorized graphs remain available until replacement.
  PostgreSQL stores only content-free lifecycle/custody metadata; code remains in external custody
  and rebuildable derived graph tables. C13 owns the canonical-S3 resolver and provider lifecycle;
  C19/C20 own the deployed worker role, isolation, cleanup and production recovery proof.
- Evidence: `retrieval/008_code_index_jobs.sql`, C11 worker/recovery/race/RLS tests, complete existing
  code-index PostgreSQL regressions and migration/release gates.

## DEC-20260930-362 — Project Jira provider truth through the shared authorization heads

- Status: accepted for the local/provider-free C12A boundary; Jira polling, reconciliation, live
  compatibility, deployment and activation remain unapproved.
- Decision: after exact installation authority is reloaded, let one Jira-specific observer project
  normalized snapshots and explicit access/item/Project lifecycle transitions into the shared C8
  current heads. The source-neutral Evidence worker applies the observer before committing Kafka
  position and records a metadata-only `AUTHORITY_TRANSITION_COMPLETE` receipt for transition-only
  envelopes. Evidence snapshots retain their C6 durable custody outcome and are observed only after
  canonical custody succeeds.
- Consequences: replay converges through monotonic authority versions; move destinations and every
  positive access/restoration require current trusted Project authority, while revocation/removal
  may only narrow visibility. A normalized 403/404 must never be invented as deletion: C12C still
  owns explicit provider reconciliation and confirmation. The observer and delivery receipt use
  separate transactions, so a crash can repeat an already-applied idempotent transition but cannot
  acknowledge it before both operations are durable.
- Evidence: `JiraAuthorizationProjector`, forward migration
  `ingestion/006_authority_transition_receipts.sql`, operation-matrix PostgreSQL tests and Evidence
  worker replay/receipt tests.

## DEC-20261001-363 — Bind provider resource identity into raw custody V2

- Status: accepted for local/provider-free C12B; live Jira, provider compatibility, deployment and
  activation remain unapproved.
- Context: a Jira comment response carries comment data but does not reliably carry the parent
  issue and Project needed for trusted primary grounding. Raw-capture V1 binds installation and
  capture identity but not the exact requested provider resource. Encoding mutable IDs into an
  ingress-kind string or consulting a database from the normalizer would make replay ambiguous.
- Decision: preserve raw-capture V1 bytes and add strict V2 command, message, object-key and custody
  receipts that bind bounded `resource_kind` and `resource_id` fields into object and broker
  identity. The source-neutral decoder accepts exactly V1 or V2. Jira stores Project issue resources
  as `project/<id>` and comment resources as `project/<id>/issue/<id>`, allowing the DB-free
  normalizer to validate the typed primary Project commitment.
- Consequences: the durable Jira worker registers discovered comment resources after issue-page
  custody but before cursor advance. A crash resumes from verified raw custody without another
  provider read. Capture identity includes cursor version so repeated live cycles do not collide;
  completed backfills are not leased again. V2 is an additive compatibility path owned by active
  governed sources; V1 remains required for historical replay and is not deprecated by this
  decision.
- Evidence: strict V2 codec/custody tests, PostgreSQL restart and crash-injection tests, mock Jira
  issue/comment pagination, disposable MinIO/Kafka composition and V1 regression gates.

## DEC-20261001-364 — Reconcile Jira only from complete inventories or explicit restrictive facts

- Status: accepted for local/provider-free C12C; real Jira completeness and lifecycle signals remain
  unqualified until C12-live.
- Decision: carry one strict canonical reconciliation request through the same resource-bound raw
  custody and normalized delivery path. A complete inventory must be built from digest-verified,
  contiguous, terminal page chains for every declared Project. Inventory comparison may derive a move only when both the
  previous and current generation-bound inventories are complete and the provider revision
  advances. Lifecycle `authority_version` is an independently ordered provider/reconciliation
  observation and must dominate the snapshot's revision-derived authority; it is not synthesized
  from content order. Missing items remain reported ambiguity and receive an item-level `UNKNOWN`
  access fence; they never become tombstones. Deletion, Project removal and access
  narrowing require separately typed restrictive facts; a 403/404, incomplete scan or absent poll
  row cannot satisfy those contracts. A move outside current authority emits an item-level unknown
  access fence rather than importing out-of-scope content.
- Consequences: exact replay is deterministic and provider ambiguity fails closed without
  fabricating tombstones. A complete-inventory omission hides the item pending investigation;
  incomplete enumeration derives no item claim. Same-revision Project drift is a conflict. Restrictive facts may still
  apply when content enumeration is incomplete, but they must target an observed installation,
  Project or item. The planner supplies controls to the existing C12A projector and introduces no
  Jira-specific coordinator, Object rule, READY writer or Think behavior.
- Transport: governed V2 snapshots and transition envelopes publish only to the manifest Jira
  normalized/control topics. The old synthetic names remain confined to immutable V1 fixtures and
  are not provisioned as governed runtime topics.
- Evidence: strict manifest codec and raw-custody-to-normalized-delivery test; move/delete/removal/
  narrowing/conflict/generation tests; deterministic 11,301-issue normalization replay; C12A
  authority projection and shared C8 revocation gates.

## DEC-20261001-365 — Reuse the governed acquisition repository for GitHub work

- Status: accepted for local/provider-free C13A; C13B code custody, live GitHub, deployment and
  activation remain unapproved.
- Decision: represent each GitHub Repository/collection/optional parent as a shared acquisition
  resource and bind that identity into raw-custody V2. Store an explicit installation-token secret
  reference rather than repurposing the GitHub App private-key reference. Reload exact authority
  before and after each request. Bootstrap bounded open/closed/comment resources deterministically;
  derive pull-review children only from already-custodied PR pages and persist them before cursor
  advance. Keep an all-state live work resource for revisions and closures after the bounded
  initial open/closed inventory. Yield a paginated resource and newly discovered children behind already-due
  Repositories. Reuse the existing semantic projection with injected raw lineage so historical
  trial bytes remain stable while governed output uses manifest topics.
- Consequences: GitHub work now has restart-safe custody and source-neutral scheduling without a
  second coordinator. Provider absence remains ambiguous. This does not yet prove Repository
  removal/restore, webhook overlap, exact code snapshot custody, default refresh or PR overlay
  retirement; those remain C13B/C13-live gates. Trial-file paths are compatibility-only and remain
  tracked by TODO-20260930-094 until full governed downstream parity is demonstrated.
- Evidence: loopback GitHub HTTP plus disposable PostgreSQL tests for multi-Repository fairness,
  crash resume, authority/generation fencing, pull-review discovery and V2 normalization; legacy
  GitHub normalization regressions, architecture/contracts, Ruff and strict mypy.

## DEC-20261001-366 — Bind code generations to receipt-proven immutable S3 snapshots

- Status: accepted for local/provider-free C13B1; provider snapshot production, lifecycle
  reconciliation, deployment and activation remain unapproved.
- Decision: require a content-free upstream receipt to bind installation generation, Repository,
  commit, canonical workspace-tree digest and upstream custody before creating a code snapshot.
  Recheck current Repository authority and tree digest around deterministic bounded tar creation.
  Store that archive conditionally under `code/v1/<generation>/<digest>.tar` in a dedicated S3
  namespace with exact integrity/retention/encryption metadata. Additively bind governed snapshot
  references to the C11 generation, and verify both remote archive and private materialized cache
  bytes before analysis. Preserve legacy opaque snapshots only for existing local tests/tools.
- Consequences: the code worker no longer indexes a mutable caller path in the governed lane, and
  neither a claimed commit nor an S3 key can silently substitute different bytes. S3 custody is
  rebuildable source input; graph generations remain derived. This boundary does not produce the
  upstream provider receipt, infer deletion, reconcile PR overlays, select destructive cache
  retention or enable a deployed worker.
- Evidence: exact source/object/cache tamper tests, generation mismatch and C11 publication/
  revocation tests, architecture/contracts, strict mypy/Ruff, and one disposable tmpfs MinIO
  capture/read/materialization proof using synthetic data.

## DEC-20261001-367 — Retire GitHub overlays only from a complete current open-PR inventory

- Status: accepted for local/provider-free C13B2; provider snapshot production, live GitHub,
  deployment and activation remain unapproved.
- Decision: identify the latest complete acquisition cycle by its contiguous durable attempts, then
  derive each Repository's open-PR inventory only from exact raw-custody V2 messages and verified
  object bytes. Require inventories for exactly every Repository in current authority before
  reconciling. Reconcile default-code visibility first and the union of open PR overlays second;
  inactive authority requires no inventories and retires all visibility.
- Consequences: a partial scan, missing Repository, stale generation, wrong work state, mismatched
  resource/stream/capture or altered raw object cannot retire an overlay. A crash between the two
  idempotent projectors may delay retirement but cannot expose disallowed code because both query
  surfaces enforce current authority. No GitHub-specific graph store or scheduler is introduced.
- Evidence: complete/repeated/incomplete/tampered-cycle tests; missing-Repository and full-revocation
  tests; two-Repository narrowing, restoration and code-only refresh; existing C11, overlay,
  governed acquisition and normalization regressions; architecture/contracts, Ruff and strict mypy.

## DEC-20261001-368 — Backfill public Slack history as bounded resources before adding live overlap

- Status: accepted for local/provider-free C14A; live/edit/delete/file/access behavior, private
  scope, deployment and activation remain unapproved.
- Decision: bind one approved UTC history window to each trusted public channel and acquire it as a
  completed BACKFILL resource. Discover reply threads only from already-custodied parent pages and
  persist them before parent cursor advance with the same range. Verify workspace identity once per
  credential-bound client and current authority around provider reads. Normalize messages into
  full-snapshot envelopes whose typed primary Object is the trusted Slack channel.
- Consequences: restart and pagination cannot silently refetch after custody, completed history is
  not replayed every poll, and a token for another workspace fails before channel history. Absence
  never means deletion. Incremental polling/events require a separately reviewed C14B strategy;
  C14A creates no fake high-water cursor, private/DM authority or downstream readiness bypass.
- Evidence: sanitized mock workspace identity/history/thread pages, PostgreSQL crash resume and
  child-before-cursor tests, authority/workspace rejection, edited-thread normalization, trial
  regressions, architecture/contracts, Ruff and strict mypy.

## DEC-20261001-369 — Model Slack live input as bounded windows plus explicit signed events

- Status: accepted for local/provider-free C14B1; provider delivery, files, overlap reconciliation,
  access/downstream composition, private scope, deployment and activation remain unapproved.
- Decision: represent each incremental public-channel read as a new immutable BACKFILL resource
  whose identity includes the exact UTC start/end microseconds, and give discovered thread children
  the same window identity. Accept message edits and deletions only from exact-byte HMAC-verified
  Slack callbacks bound to the current installation generation, trusted workspace, selected public
  channel and provider event ID. Custody a verified callback through raw-custody V2 before emitting
  an edit snapshot or explicit item-deletion transition.
- Consequences: a completed window is never mistaken for a reusable pagination cursor, concurrent
  windows cannot share cursor state, and the same event ID with different bytes collides instead of
  silently replacing custody. Poll absence still cannot delete Evidence. This boundary supplies no
  HTTP listener, scheduler, file capture, private/DM authority or READY/Think route.
- Evidence: stable/mismatched-window and window-thread PostgreSQL tests; exact signature, replay
  age, workspace/channel, generation, duplicate/collision custody and edit/delete normalization
  fixtures; C14A regressions, architecture/contracts, Ruff and strict mypy.

## DEC-20261001-370 — Bind Slack Evidence to reloaded channel authority before grounding

- Status: accepted for local/provider-free C14B2a; current-access readiness, files, live provider,
  deployment and activation remain unapproved.
- Decision: adapt only public Slack message snapshots whose typed channel claim, source-item key,
  Slack attributes and asserted access agree with one reloaded workspace/channel authority. Reserve
  the `source_primary_*` and `native_signal_type` attributes for trusted adapter output. Persist the
  result as pending grounding, then resolve `slack.channel.id` and `slack:user:` only through exact
  registered source references under policy `slack-channel-v1`.
- Consequences: source payloads cannot widen channel access or forge primary commitments, and
  unresolved channels remain parked. This boundary deliberately creates no READY decision and does
  not merge Slack actors with identities from another source.
- Evidence: pure access/attribute rejection tests plus disposable PostgreSQL pending-custody and
  exact channel/actor grounding tests; Jira/GitHub coordinator and grounding regressions.

## DEC-20261001-371 — Project Slack restrictions through the shared sole READY writer

- Status: accepted for local/provider-free C14B2b1; complete provider inventory, files, live Slack,
  deployment and Think activation remain unapproved.
- Decision: project a verified Slack snapshot into installation, channel, item and access heads only
  after its source-item identity and channel access match current trusted authority. Apply explicit
  deletion to the item head. Apply a reloaded complete authority view to installation and channel
  heads at one caller-supplied monotonic authority version that must be newer than every affected
  fact. Continue to use the shared authorization coordinator as the only READY writer.
- Consequences: compartment narrowing, channel removal, workspace disconnect and installation
  generation changes immediately fence both routes and already-stored Evidence. Poll absence does
  not delete an item, and this projector neither infers a complete provider inventory nor bypasses
  grounding. Operators must derive reconciliation versions from a trusted ordered authority feed;
  stale/equal conflicting facts continue to fail closed in the shared stores.
- Evidence: disposable PostgreSQL tests for snapshot promotion, explicit deletion, malformed item
  rejection, compartment narrowing, channel removal, workspace disconnect and generation change;
  shared Jira projection, grounding, authorization and architecture regressions.

## DEC-20261001-372 — Reconcile Slack polling and events at canonical revision identity

- Status: accepted for local/provider-free C14B2b2a; files, complete provider inventory, live Slack,
  deployment and activation remain unapproved.
- Decision: dispatch governed Slack poll pages and signed message events through one source
  normalizer identity while retaining ingress-specific parser provenance. Let the trusted adapter
  derive the same Evidence candidate and command for an identical message revision regardless of
  raw lineage. Treat an item snapshot older than an already-projected lifecycle head as a completed
  no-op; equal-version disagreement and changed immutable content still fail closed.
- Consequences: event/poll overlap produces two durable delivery receipts but one Evidence, one
  command and one semantic route. A late poll cannot resurrect a message after an explicit newer
  deletion. Raw custody and normalized wire bytes remain independently attributable, and ordinary
  poll absence still has no deletion meaning.
- Evidence: sanitized event/poll parity proof; disposable PostgreSQL one-effect/two-receipt proof;
  delete-then-stale-poll proof; Slack acquisition/event/authority, generic coordinator,
  architecture and contract regressions.

## DEC-20261001-373 — Custody Slack files separately and promote only bounded safe text

- Status: accepted for local/provider-free C14B2b2b; real Slack file-host behavior, non-text
  extraction, complete inventory, deployment and activation remain unapproved.
- Decision: discover file IDs only from already-custodied public messages and register each
  channel/message/file/window tuple as its own restartable acquisition resource before advancing
  the parent cursor. Recheck `files.info`, size, current authority and an exact configured origin;
  download with bearer authentication and custody exact bytes through raw-custody V2. Normalize
  bounded non-empty UTF-8 as channel-grounded document Evidence. Retain binary, empty and overly
  large bytes in raw custody but emit a deterministic control instead of guessing extraction.
- Consequences: file retries and overlapping windows are idempotent, credentials never enter URLs
  or artifacts, and a provider-controlled URL cannot redirect the connector to another host. Text
  files use the shared Evidence/grounding/authorization path. The provider-free origin restriction
  intentionally cannot claim real Slack's separately hosted private-file URLs; C14-live must add
  and qualify an explicit host policy using the documented `files:read` bearer behavior.
- Evidence: bounded authenticated binary HTTP test; PostgreSQL parent-before-file resource proof;
  exact raw-byte custody, text normalization, adapter, Evidence, grounding and READY proof;
  untrusted-origin rejection; all Slack/coordinator/authorization/architecture regressions.

## DEC-20261001-374 — Separate shared Slack authority clocks from item revision clocks

- Status: accepted for local/provider-free C14B2b2c2a; complete provider inventories, live Slack,
  deployment and production throughput remain unapproved.
- Decision: reconcile installation and channel lifecycle/access heads exactly once per reloaded
  trusted authority view at its caller-supplied authority version. Require that reconciliation
  before projecting items. A message or file snapshot owns only its item access and lifecycle
  heads at the source revision order, and those two heads advance atomically in one transaction.
- Consequences: an older message cannot attempt to rewrite a newer shared channel authority clock,
  and ordinary item throughput no longer repeats installation, channel and primary-scope writes.
  A restarted worker must idempotently reconcile its reloaded authority before consuming items.
  Explicit deletes retain their independent monotonic item lifecycle fact. This is a local
  correctness and throughput boundary, not permission to parallelize one Kafka partition or relax
  contiguous durable commits.
- Evidence: an out-of-order two-message PostgreSQL proof preserves the reconciled channel head and
  activates both independent items; Slack overlap/file/current-authority regressions pass. On the
  same local host, the fixed 512-message Evidence-to-READY sample improved from about 188.9 seconds
  to about 102 seconds. A confirmation run including the 11,301-message deterministic normalization
  replay completed in 109.1 seconds at about 89 MiB RSS, inside the predeclared local-only 120-second
  and 128-MiB gate.

## DEC-20261001-375 — Earn Slack window completeness from every discovered child

- Status: accepted for local/provider-free C14B2b2c2b; live Slack inventory behavior, deployment
  and activation remain unapproved.
- Decision: issue a deterministic public-window inventory only when exactly every selected channel
  has one continuous terminal history chain, every root-declared thread has a continuous terminal
  reply chain, and every discovered file has one complete byte-capture
  resource. Bind the receipt to the installation generation, exact UTC window, raw page digests and
  sorted message/file identities.
- Consequences: page arrival order does not affect the receipt, but a missing channel, cursor gap,
  thread, file, generation or digest prevents completion. An unrelated resource also fails
  closed. Inventory absence produces no deletion or access transition; channel restriction/removal
  remains owned by trusted authority reconciliation and item deletion remains an explicit signed
  provider fact.
- Boundary: `reply_count` is used only to discover that a thread resource is required. It is not an
  exact bounded-window count because provider totals may include replies outside that window. The
  local receipt covers scheduled roots and descendants, not missed-event recovery for a new reply
  whose parent lies outside the polling window; C14-live must qualify that provider behavior.
- Evidence: deterministic reversed-page replay and provider-free tests for complete two-channel
  history, paginated roots, thread replies and files; incomplete root/file, unrelated file,
  generation and digest rejection; governed Slack acquisition/overlap, architecture and public-
  contract regressions.

## DEC-20261001-376 — Keep restricted Slack conversations human-bound and compartmented

- Status: accepted for local/provider-free C15-local; live OAuth/provider behavior, deployment and
  activation remain unapproved.
- Decision: model private channels, direct messages and group direct messages as distinct selected
  conversation kinds alongside—but never inside—the public-channel capability. Restricted authority
  requires one exact authorized human user and a nonempty access compartment for every selected
  conversation. Before history, verify workspace, absence of bot authority, exact user identity and
  provider-returned conversation kind; private channels additionally require membership.
- Consequences: governed history and file resource machinery can reuse the same channel-grounded
  Evidence path, while normalization binds the restricted kind and access assertion into trusted
  adaptation. A source cannot relabel a DM as another kind. Unentitled principals park; later
  compartment narrowing fences an existing READY route and stored Evidence through the shared sole
  readiness writer. Public canonical bytes remain unchanged because the kind attribute is additive
  only for restricted conversations.
- Boundary: metadata revalidation is an authorization precondition, not canonical content. The
  local mock proves selected polling only. Restricted Events API behavior, real scopes/membership,
  restricted files, missed-event recovery and multi-user aggregation remain C15-live.
- Evidence: provider-free human/bot/wrong-user and provider-kind tests; separate private/DM/group-DM
  resources; DM raw custody, normalization, trusted adaptation, exact grounding, deny/READY and
  narrowing fence; public Slack/trial/authority, architecture and reviewed contract snapshots.

## DEC-20261001-377 — Build governed Notion completeness from separately leased descendants

- Status: accepted for local/provider-free C16A; normalization, lifecycle/access projection, live
  Notion behavior, deployment and activation remain unapproved.
- Decision: select page roots in trusted workspace-bound authority, acquire page metadata as the
  first live resource, and register the root block plus every provider-declared nested child as a
  separate PostgreSQL-leased raw-custody V2 resource. Register children after durable parent custody
  but before cursor advancement. Bind every resource to tenant, installation generation, selected
  page, exact current authority, bounded depth, page size and cursor progress.
- Consequences: a crash after custody resumes without refetching and deterministically rediscovers
  descendants. A changed authority, wrong workspace, malformed child, excessive depth, stalled
  cursor, or resource outside selected pages fails closed. HTTP 403/404 remains ambiguous and emits
  no delete, removal or access transition.
- Boundary: C16A proves raw page/block acquisition only. Independently polled metadata and children
  are not yet one revision-consistent document. C16B must issue a complete inventory and reconcile
  source revision before C16C may normalize sections or create Evidence. Databases, attachments,
  inherited sharing and live-provider behavior remain later C16 gates.
- Evidence: deterministic selected-root resources; provider-free nested two-page root plus child;
  exact workspace/generation/selection checks; custody-before-cursor crash replay; depth, pagination
  and access-or-existence rejection; trial Notion, architecture and public-contract regressions.

## DEC-20261001-378 — Fence a Notion document capture with ordered equal revisions

- Status: accepted for local/provider-free C16B; Evidence, lifecycle/access projection, live Notion,
  deployment and activation remain unapproved.
- Decision: bind each governed page to its exact trusted tenant/source/installation authority and
  verified raw-stream partition/offset, then issue one deterministic document inventory only when
  opening metadata precedes every block page and closing
  metadata follows them on the same partition. Opening and closing must have the same canonical
  metadata bytes and `last_edited_time`; every provider-declared child must have one continuous
  terminal cursor chain and no unrelated resource may enter the inventory.
- Consequences: reversed input order yields the same topology/digest, while generation/digest drift,
  same-revision different metadata, an edit during capture, missing descendants, duplicate blocks,
  cursor gaps or forged/out-of-window delivery order fail closed. The inventory binds native block
  parents and depth but creates no Evidence.
- Boundary: Notion's real guarantee that descendant edits advance the page `last_edited_time` is a
  C16-live fact. Local fixtures prove the mechanism, not that provider promise. C16C must consume
  only an accepted inventory and must preserve its exact raw lineage when sectioning.
- Evidence: complete paginated root/nested-child replay, reversed-order determinism, raw-message-to-
  delivery binding, parent topology, metadata revision/content conflicts, incomplete/unrelated
  resource, generation/digest and delivery-window rejection; Notion/architecture regressions.

## DEC-20261001-379 — Project accepted Notion inventories through the existing document authority

- Status: accepted for local/provider-free C16C; provider ACL/lifecycle truth, route activation,
  deployment and live Notion remain unapproved.
- Decision: reverify the complete C16B inventory against its exact raw metadata/block pages and
  current selected-page installation authority, then adapt it into the established
  `DocumentOccurrence -> stable sections -> section Evidence` path. Use the stable page ID as one
  exact `notion.page.id` Document Object reference and bind every newly inserted section to that
  Object. Take immutable arrival access only from selected-page authority and mutable visibility
  only from a separately trusted, versioned `DocumentEntitlement`; never parse either from page
  content. Leave the aggregate document route pending.
- Consequences: Notion does not create a parallel Evidence type, sectioner, authorization overlay
  or Think batcher. Reversed raw-page input remains deterministic, native block/parent IDs preserve
  structural alignment, replay is idempotent, and a newer unavailable entitlement hides already-
  stored sections. A projection principal must satisfy both access compartments and current
  entitlement before any Object or Evidence mutation.
- Boundary: local callers supply the trusted entitlement. This does not prove Notion inherited
  sharing, page moves/deletes, retained-child reconciliation or provider revision behavior. Object
  binding and Evidence storage span existing component transactions, so deployed route release must
  follow a durable exact-grounding receipt; C16C does not wire or activate such a runtime.
- Evidence: deterministic Unicode/topology adapter tests, unsupported-content fail-closed test,
  PostgreSQL Evidence/Object replay and exact binding proof, newer-entitlement revocation proof,
  unauthorized pre-write rejection, architecture/public-contract and document regressions.

## DEC-20261001-380 — Give Notion opt-in native-stable section boundaries

- Status: accepted for local/provider-free C16D1; representative company scale and live-provider
  behavior remain unapproved.
- Context: the first 5,000-block governed proof showed that adaptive character packing let one short
  paragraph edit shift 59 later sections. That multiplied Evidence and Object-binding churn despite
  unchanged native block identities.
- Decision: extend the existing document normalization policy with an opt-in native-stable mode.
  The Notion V1 policy uses deterministic hash anchors from native block IDs, a 64-block fallback
  and the unchanged 8,000-character hard ceiling. The default provider-neutral policy omits the new
  fields from its digest and retains exactly its prior behavior and digest.
- Consequences: one paragraph edit in the 5,000-block corpus changes exactly one of 105 sections;
  an insertion can perturb only the bounded region until the next stable anchor rather than the
  entire remainder. Notion still uses the common section alignment, manifest, Evidence, citation,
  entitlement and route machinery. More stable sections also reduce avoidable exact-Object binding
  work without making one block one Evidence item.
- Evidence: backward-compatible default policy digest regression; update/insert localization tests;
  complete 5,000-block/50-page inventory, normalization, durable projection, exact binding and
  replay; one revised block creates one changed section and one new Evidence item. The final isolated
  scale test completed in 18.14 seconds at 118,412 KiB max RSS on the local reference host.

## DEC-20261001-381 — Separate stable Notion attachment identity from temporary delivery URLs

- Status: accepted for local/provider-free C16D2a; live Notion CDN origins, external/file-upload
  retrieval, deployment and activation remain unapproved.
- Decision: discover each provider-hosted `file` block as a child resource identified only by the
  selected page ID and stable block ID. Immediately before download, re-read exact block metadata,
  verify the block still identifies a provider-hosted file, enforce the configured byte ceiling and
  require the provider-free URL to use the exact loopback origin. Custody the downloaded bytes
  independently and issue a sorted digest-bound attachment inventory within the accepted document
  delivery fence. Promote only non-NUL UTF-8 bytes whose file name has an explicit allowlisted text
  suffix; retain all other bytes with a typed binary disposition and no guessed text.
- Consequences: signed URL or expiry rotation cannot change canonical document Evidence when the
  stable page revision, block metadata and attachment bytes are unchanged. Exact capture and
  attachment inventory digests remain on adaptation/projection receipts for custody audit, outside
  canonical semantic identity. Binary attachments do not block the containing document. External
  URLs and `file_upload` sources fail closed rather than becoming credential-bearing arbitrary
  network requests.
- Boundary: the same-origin loopback rule is deliberately provider-free. Actual Notion-hosted URL
  origins, redirect behavior, authorization headers, expiry refresh, rate limits and maximum useful
  file size require C16-live qualification. PDF/office/image/audio/video parsing and databases are
  not implemented. No route is released and Think remains disabled.
- Evidence: PostgreSQL discovery-before-cursor and exact raw-custody proof; untrusted-origin
  rejection before download; attachment delivery-window/digest inventory validation; UTF-8 Unicode
  promotion, binary non-promotion and temporary-URL canonical-stability regressions; existing
  document projection, architecture and reviewed public-contract checks.

## DEC-20261001-382 — Admit Notion deletion only from explicit archive or trash metadata

- Status: accepted for local/provider-free C16D2b1; live provider semantics, restore/move/removal,
  deployment and activation remain unapproved.
- Decision: construct a document tombstone only from a digest-valid, delivery-bound metadata page
  for an explicitly selected page under the current installation generation when `archived=true` or
  `in_trash=true`. Require a current unavailable entitlement observed after the page revision and
  the exact predecessor revision key. A restrictive lifecycle service may append that zero-section
  revision without a content-reading principal, but it rejects a missing predecessor.
- Consequences: the existing document catalog deactivates the head, records every prior section as
  removed, and makes already-stored Evidence invisible. Replay remains command-idempotent and exact
  raw lineage stays on the lifecycle receipt. The page's source-referenced Document Object remains
  historical identity; no replacement Object is invented.
- Boundary: active metadata, 403/404, polling/search absence, missing descendants and configuration
  drift are not deletion proof. Restore requires a later complete active inventory; moves, inherited
  access and selected-page removal need separate authoritative contracts. No route is released and
  Think remains disabled.
- Evidence: explicit archived success/replay through disposable PostgreSQL, prior-section removal,
  current manifest and Evidence invisibility, active-metadata rejection, installation-generation
  rejection, existing 403/404 ambiguity regression, architecture and reviewed public contracts.

## DEC-20261001-383 — Reconcile Notion scope restrictions as access, not deletion

- Status: accepted for local/provider-free C16D2b2; provider ACL inheritance, live identity and
  deployment remain unapproved.
- Decision: compare exact prior/current trusted authority for one tenant/source/installation and
  emit a digest-bound restrictive delta. Revoke every previously selected page when the installation
  is disabled or its generation changes; revoke removed selected pages; and park retained-page
  Evidence when the new compartment set is not a broadening under which old Evidence remains
  stricter. Apply each restriction as an unavailable document entitlement. Report pages with no
  canonical document head without inventing one.
- Consequences: already-stored sections disappear from ordinary and pinned document visibility as
  soon as the monotonic entitlement observation commits, while the document head remains active and
  historical. Reselecting/restoring a page requires a fresh complete authorized projection. Replaying
  the same delta returns the same entitlement receipts. A less restrictive current compartment set
  does not rewrite immutable arrival access or broaden old content.
- Boundary: this contract trusts configuration authority, not polling absence. It does not infer
  provider deletion, derive Notion sharing inheritance, handle a different connector-installation
  identity, or reactivate content. Incomparable/restrictive policy changes fail closed by parking the
  old document. Think and deployed composition remain disabled.
- Evidence: disposable PostgreSQL selected-page removal/replay and stored-Evidence hiding with an
  still-active document head; generation-change revocation; broader-policy no-op and narrower-policy
  parking; tenant/source/authority contract, architecture and public snapshot checks.

## DEC-20261001-384 — Add modern Notion data sources without mutating page V1 authority

- Status: accepted for local/provider-free C16D2c1; row projection, live provider behavior,
  deployment and activation remain unapproved.
- Context: the existing page connector and authority are pinned to Notion API `2022-06-28`.
  Notion's `2025-09-03` API split databases from data sources, changed database query paths and made
  multi-source databases incompatible with the old query contract. Adding selected data sources to
  `NotionInstallationAuthorityV1` would silently change its canonical bytes and every existing
  authority digest.
- Decision: keep page V1 byte-compatible and introduce an additive trusted data-source authority.
  Pin its provider-free acquisition contract exactly to `2025-09-03`, query only explicitly
  selected data-source IDs, verify every returned row's parent, and discover each row's recursive
  block resources before cursor advancement. Reuse the existing governed worker, durable custody
  and installation-generation fencing through a narrow client protocol.
- Consequences: databases with multiple data sources have an explicit selection boundary, while
  historical page configurations and digests remain unchanged. Raw query pages preserve row
  properties and exact pagination; recursive row blocks are separately restartable. A future API
  version needs a deliberate new qualification rather than being accepted as shape-compatible.
- Boundary: no query result becomes canonical Evidence in C16D2c1. Complete row inventory,
  deterministic property rendering, relations/rollups/formulas, row lifecycle and live rate-limit/
  permission behavior remain separate gates. No deployed configuration, route or Think path is
  enabled.
- Evidence: deterministic selected-resource tests, two-page query and recursive-block PostgreSQL
  custody, exact-version rejection, authority-change rejection, cross-data-source row rejection,
  existing page acquisition regressions, architecture and reviewed public-contract checks.

## DEC-20261001-385 — Fence each Notion database row independently of query completeness

- Status: accepted for local/provider-free C16D2c2a; row projection and live provider semantics
  remain unapproved.
- Decision: issue one data-source inventory only from a terminal cursor chain whose pages share the
  selected authority, generation, partition and increasing delivery order. Treat that as captured
  row-set completeness, not deletion truth. Issue a separate row inventory only when the complete
  query precedes every terminal recursive block chain and a later row metadata response is
  byte-equivalent to the query's row object at the same revision.
- Consequences: a query can enumerate the candidate rows without pretending their independently
  fetched blocks were a coherent snapshot. Each projected row can later cite one exact query cycle,
  topology and closing metadata fence. Rows changing during traversal fail closed and can retry in a
  later cycle.
- Boundary: absence from a later query does not produce a tombstone or access revocation. Query
  cycles are captured views, not provider transactions. Property rendering, canonical Evidence,
  row Object binding, relations/rollups/formulas and live behavior remain later gates.
- Evidence: terminal two-page query inventory; deterministic nested-row inventory; incomplete query,
  same-revision/different-content, out-of-window and unrelated-resource rejection; metadata resource
  acquisition plus existing selected-page regressions.

## DEC-20261001-386 — Project Notion rows as canonical documents with bounded property semantics

- Status: accepted for local/provider-free C16D2c2b; expanded property families, row lifecycle,
  live provider behavior and activation remain unapproved.
- Decision: reuse the canonical document adapter/projection for database rows. Use the stable row
  page ID as the existing `notion.page.id` Document Object reference. Render the row title,
  recursively captured blocks and a sorted JSON block containing only explicitly supported property
  families. Remove user-avatar transport URLs. Reject files, relations, rollups, formulas and any
  unknown property type until their completeness/custody semantics are separately implemented.
- Consequences: row Evidence participates in the same stable sectioning, citations, entitlements,
  source-reference grounding and downstream batching as pages. There is no second database-row
  semantic pipeline. Supported properties cannot disappear silently; unsupported complexity parks
  before Evidence mutation.
- Boundary: exact row/data-source inventory digests are retained on adaptation/projection receipts.
  Canonical content identity is derived only from stable rendered blocks, row/data-source IDs and
  source revision, so recapture at different delivery offsets does not manufacture a new revision.
  Routes remain pending and Think is disabled.
- Evidence: deterministic row adaptation and native topology, unsupported-file-property rejection,
  recapture-offset canonical stability, disposable PostgreSQL Evidence/Object replay and exact
  grounding, pending-route proof, page regressions, architecture and public-contract checks.

## DEC-20261001-387 — Apply the explicit Notion tombstone rule to database rows

- Status: accepted for local/provider-free C16D2c3a; live row lifecycle and activation remain
  unapproved.
- Decision: construct a row tombstone only from digest-valid, delivery-bound row metadata whose
  parent is a currently selected data source and whose `archived` or `in_trash` flag is explicitly
  true. Require the exact prior canonical row revision and a current unavailable entitlement, then
  use the existing restrictive document lifecycle service.
- Consequences: already-stored row sections become invisible and the stable Notion page Document
  Object remains historical identity. Active metadata cannot enter the tombstone path. The rule is
  identical in safety to ordinary pages without pretending query enumeration is lifecycle truth.
- Boundary: a missing query row, 403/404, data-source deselection or parent change is not deletion.
  Those cases require authority reconciliation or live provider qualification. No route is released
  and Think remains disabled.
- Evidence: active-row rejection, explicit archived-row adaptation, disposable PostgreSQL section
  removal/current invisibility and existing page lifecycle regressions.

## DEC-20261001-388 — Verify shared Notion query custody once per captured batch

- Status: accepted for local/provider-free C16D2d1; representative company scale, live provider
  behavior, deployment and activation remain unapproved.
- Context: a complete data-source query is shared authority for every row returned by that cycle.
  Rebuilding and decoding all query pages in both inventory and adaptation for every row produced
  quadratic work; 100 synthetic rows did not finish within 30 seconds locally.
- Decision: create an immutable process-local prepared capture only through the complete query
  verifier. It retains the unchanged durable inventory plus canonical opening-row bytes and their
  verified delivery positions. Reuse it across row inventory and adaptation, while independently
  revalidating every row's blocks, closing metadata, revision and current authority.
- Consequences: the 1,000-row/10-page regression completes inventory, reversed replay and canonical
  adaptation in 2.73 seconds locally. The existing tuple input remains compatible and fully
  reverifies custody for isolated use; no durable schema or canonical digest changes.
- Boundary: this is in-process amortization, not a persisted cache or new authority. It does not
  relax item fences, establish a production SLO or qualify larger/live company data.
- Evidence: deterministic 1,000-row scale/replay/adaptation, constructor-forgery and changed-
  authority rejection, existing row conflict/topology/projection/lifecycle regressions, strict
  typing, architecture and contract checks.

## DEC-20261001-389 — Use exact identity for a verified in-process inventory handoff

- Status: accepted for local/provider-free C16D2d2; live/deployed resource behavior and production
  SLOs remain unapproved.
- Context: the immutable prepared capture already owns the durable inventory emitted by the full
  query verifier. Strictly reconstructing and digest-validating an equivalent 11,301-ID contract,
  then linearly checking tuple membership, for every row kept the representative path quadratic and
  missed the 120-second gate at 135.23 seconds.
- Decision: prepared callers must pass the exact inventory object owned by that immutable context.
  Identity is only an in-process trust handoff; equivalent copies are rejected. Raw tuple callers
  retain full reconstruction, and all current-authority and row-specific checks remain mandatory.
- Consequences: 11,301 rows pass inventory and canonical adaptation in 11.66 seconds with about
  145 MiB peak RSS on the local host. No persistent cache, schema or canonical digest is added.
- Boundary: object identity never crosses a process or durable boundary and is not accepted as a
  substitute for raw custody. Restarted work must rebuild the prepared capture through its verifier.
- Evidence: fixed corpus digest, exact-inventory/copy/forgery/changed-authority tests, 120-second and
  768-MiB gates, existing row conflict/topology/projection/lifecycle regressions.

## DEC-20261001-390 — Separate self-contained formula results from paginated computed properties

- Status: superseded and implementation removed by DEC-20261001-391; retained as failed-approach
  evidence only.
- Context: Notion documents formula results as string, number, boolean, date, null or unsupported.
  It separately documents relations as potentially truncated after 25 references and rollups as
  potentially incomplete during property-item pagination or missing related access.
- Decision: render only strict supported formula result variants from the byte-equivalent fenced row.
  Require one matching value field, finite numbers and valid ISO date/date-time syntax. Reject
  `unsupported`, conflicting fields and malformed values. Keep relation and rollup rejected until
  complete property-item custody and access semantics are implemented.
- Consequences: useful computed scalar values enter the existing deterministic property JSON without
  silently presenting partial relationships or calculations as complete.
- Boundary: no expression/schema is evaluated by Fyralis, no related page is fetched and no empty
  relation/rollup meaning is inferred. Files retain their separate custody requirement.
- Evidence: supported scalar/date/null matrix, unsupported/ambiguous/type/date rejection and all
  existing row inventory, scale, projection and lifecycle regressions. Provider contract reference:
  `https://developers.notion.com/reference/page-property-values`.

## DEC-20261001-391 — Reject formulas until dependency access is proven

- Status: accepted for local/provider-free correction; formula projection remains unimplemented.
- Context: DEC-390 validated formula result shape but overlooked Notion's documented statement that
  missing related-resource access can make formula results incomplete. A non-null scalar can still
  lack the dependency/access lineage needed to establish complete company state.
- Decision: remove formula from the row-property allowlist. Reject every formula result, including
  supported-looking scalars and nulls, until exact data-source schema, formula dependencies and
  related-resource access/completeness are captured together.
- Consequences: Fyralis loses potentially useful computed display values for now but cannot silently
  turn partial provider calculations into canonical Evidence. The attempted validator has no active
  producer or consumer and is deleted rather than left dormant.
- Boundary: this does not require or authorize relation traversal, schema writes, provider access or
  formula evaluation. A later boundary must prove dependency completeness, not merely JSON shape.
- Evidence: nine formula rejection variants plus existing row inventory, scale, projection and
  lifecycle regressions; official property reference remains
  `https://developers.notion.com/reference/page-property-values`.

## DEC-20261001-392 — Persist stable document lineage with each immutable revision

- Status: accepted for local/provider-free C16D2f1; provider restriction remains unimplemented.
- Context: the latest Notion data-source query cannot enumerate every row previously stored by
  Fyralis, and absence from a later query is not authoritative deletion. Row occurrences already
  carry a trusted stable parent attribute, but document persistence discarded occurrence
  attributes after producing Evidence.
- Decision: persist nonblank, unique-key document occurrence attributes in an immutable child table
  inside the existing revision transaction. Expose an exact tenant/source/key/value lookup joined
  to `document_heads.current_revision_key`, retaining historical revision values without treating
  them as current lineage.
- Consequences: a later restrictive authority transition can find every stored row whose current
  revision belongs to the affected data source, including rows absent from the newest query. A row
  that moves by receiving a newer revision no longer matches its old parent. The generic contract
  does not itself interpret attributes or mutate access. Pre-migration attributes were discarded
  and cannot be recovered from a digest; activation therefore requires authoritative recapture or a
  conservative installation fence rather than a fabricated backfill.
- Boundary: canonical Evidence/document request bytes and digest semantics are unchanged. No
  restriction, deletion inference, provider call, route release or Think behavior is added.
  Fresh installations receive the existing dynamic tenant policy; upgrades create the same RLS
  policy in this migration when the security migration is already recorded.
- Evidence: atomic fault injection, immutable history/current-head movement, fresh/replayed and
  simulated-upgrade migrations, exact release locks, database inventory and RLS checks.

## DEC-20261001-393 — Restrict Notion data-source rows through current lineage, not query absence

- Status: accepted for local/provider-free C16D2f2; live/deployed activation remains unapproved.
- Context: deselecting or narrowing a data source must hide rows stored in earlier query cycles, but
  query absence is neither deletion nor a complete inventory of historical canonical rows. A row
  can also move between data sources while a restriction is being reconciled.
- Decision: derive one strict, digest-bound restrictive delta from exact prior/current
  `NotionDataSourceAuthorityV1` values. Disable, generation replacement and deselection revoke the
  affected prior sources; a retained source is parked when compartments become restrictive or
  incomparable. Resolve document keys through persisted current-revision `notion_data_source_id`
  lineage and append unavailable entitlements only after rechecking that lineage under the locked
  document head.
- Consequences: already-stored current rows disappear from document/Evidence visibility while
  immutable content and active document lifecycle remain historical. A row moved by a newer
  revision cannot be revoked from its old parent. Replay returns the original per-document
  receipts; empty lineage and a lineage change during reconciliation are explicit outcomes.
- Boundary: no provider absence becomes deletion, no tombstone or active content is written, and no
  route or Think work is released. The local service does not activate installations whose
  pre-migration attributes were discarded; those require authoritative recapture or a conservative
  installation fence. Live provider move/inheritance and deployed scheduling remain later gates.
- Evidence: deselect/disable/generation/narrowing/broadening matrix, two-row stored-Evidence hiding,
  moved-row survival, conditional stale-lineage skip, replay, empty lineage, identity/digest tamper,
  tenant/source-scoped lookup, architecture and public-contract checks.

## DEC-20261001-394 — Custody data-source schema separately from semantic completeness

- Status: accepted for local/provider-free C16D2g1; semantic and live/deployed use remains
  unapproved.
- Context: property-item retrieval and later dependency checks need the provider's selected
  data-source property schema, but Notion can omit relation configuration when the integration lacks
  access to a related data source. Treating the schema response as complete would repeat the failed
  row-only formula assumption.
- Decision: schedule `data_source/{id}/schema` beside each selected query resource, validate the
  exact returned object and ID plus an object-valued `properties` member, and retain its raw bytes
  through the existing custody worker. Keep the response non-paginated and semantically inert.
- Consequences: later property work can start from durable exact provider bytes without refetching
  or changing canonical Evidence. Custody alone cannot prove that dependencies are enumerated or
  accessible and cannot release a route.
- Boundary: no property schema is normalized, persisted outside raw custody, or consumed by the row
  adapter. No formula, relation, rollup, file, Object, authorization, readiness or Think behavior is
  enabled. Provider and deployment qualification remain open.
- Evidence: deterministic root scheduling, exact-byte custody, strict identity/properties rejection,
  cursor rejection and durable-receipt resume without provider refetch, plus the full Notion suite.

## DEC-20261006-395 — Preserve provider property IDs and cursor authority during raw custody

- Status: accepted for local/provider-free C16D2g2; property semantics and live/deployed use remain
  unapproved.
- Context: Notion's paginated property endpoint returns already URL-encoded property IDs and a
  nested `next_url`. Re-encoding an ID changes the requested property, while following a returned
  absolute URL would let response data choose the request origin. Property pages also need to fall
  inside the row's later opening/closing revision fence.
- Decision: discover only the documented paginated `title`, `rich_text`, `people`, `relation` and
  `rollup` families from each authorized query row. Preserve a strictly validated encoded ID as-is,
  request through the configured client origin, and advance only with opaque `next_cursor`.
- Consequences: raw custody can collect terminal property chains without double encoding or open
  redirects. The current two-lease worker does not guarantee child completion before a concurrent
  closing read; the bytes remain untrusted semantic input until a later inventory verifies or
  enforces schema, delivery order, terminal pagination, closing revision and access.
- Boundary: no returned value or `next_url` is normalized, followed, embedded or made canonical.
  No formula, relation, rollup, file, Object, readiness, route or Think behavior is enabled.
- Evidence: encoded-ID two-page client proof, malicious-next-URL non-following, discovery allowlist,
  exact two-page raw custody and terminal cursor, malformed identity and the full Notion regression
  family. Concurrent revision ordering is deliberately not claimed by this evidence.

## DEC-20261006-396 — Prove property completeness against the row fence, not scheduler order

- Status: accepted for local/provider-free C16D2g3; property semantics and live/deployed use remain
  unapproved.
- Context: C16D2g2 can custody terminal property chains, but two concurrent leases can deliver
  closing metadata before one chain completes. Lexical resource order is not a concurrency fence.
  Separately custodied schema also has no provider revision token tying it to a row revision.
- Decision: issue a separate immutable property inventory only when every paginated property
  declared by the verified opening query row has one exact terminal chain on the same partition and
  every page delivery is strictly after the complete query and before byte-equivalent closing
  metadata. Reject extras, gaps, races, identity drift and same-revision row conflicts. Do not claim
  schema contemporaneity.
- Consequences: concurrent acquisition may produce a rejected attempt instead of partial company
  state; a later runtime can retry from fresh custody. The receipt proves bounded property-chain
  completeness for one exact row revision, not meaning, related access or dependency completeness.
- Boundary: no scheduler, database, schema, canonical adapter, Object, authorization, readiness,
  route or Think behavior changes. Formula/file and schema/dependency semantics remain unsupported.
- Evidence: deterministic two-page replay, partial-chain and closing-offset race rejection,
  unrelated-resource rejection, serialized cursor/digest invariants and existing row conflict/
  authority binding regressions.

## DEC-20261006-397 — Materialize only self-contained paginated property families first

- Status: accepted for local/provider-free C16D2g4; canonical use and live/deployed behavior remain
  unapproved.
- Context: C16D2g3 proves exact complete property custody, but relation and rollup values depend on
  other resources and access facts. Title, rich-text and people item pages are self-contained once
  their receipt is reverified. Query-row arrays can be provider-truncated.
- Decision: expose a guarded process-local value view only after rebuilding the exact property
  inventory. Admit title, rich-text and people, remove only avatar URL transport volatility, and
  reject relation and rollup semantics. Do not wire the view into canonical Evidence yet.
- Consequences: the smallest semantic core can be tested independently without creating a second
  active adapter. Canonical output remains unchanged until a separate compatibility boundary proves
  the replacement and consumer effects.
- Evidence: deterministic fixtures for each admitted family, substituted-byte rejection, volatile
  avatar removal and relation fail-closed behavior.

## DEC-20261006-398 — Replace, do not supplement, query-row paginated values

- Status: accepted for local/provider-free C16D2g5; runtime composition and live/deployed behavior
  remain unapproved.
- Context: keeping an optional prepared-property argument would leave two canonical renderers and
  allow a caller to keep using provider-truncated arrays. Once complete custody is semantically used,
  its receipt must remain traceable through projection.
- Decision: require the verified property capture for every data-source row adaptation. Render
  title, rich-text and people only from it, reject mismatched or overlapping custody, and propagate
  its inventory digest. Remove the old query-array fallback rather than feature-flagging it.
- Consequences: callers must collect and verify property pages before canonical adaptation. Existing
  complete values retain their canonical bytes, while truncated values become complete. Runtime
  composition is a separate gate and cannot silently bypass the requirement.
- Evidence: truncated/full replacement fixture, complete-value compatibility regression, projection
  receipt lineage, distinct-offset rejection, 1,000-row regression and opt-in 11,301-row gate.

## DEC-20261006-399 — Start additional sources with selected Google Drive roots

- Status: accepted for local/provider-free C17A1 by the requesting project/change owner; no live,
  credential, deployment, Evidence or Think approval is implied.
- Context: the owner continued with the recommended first additional source after the four reference
  families. Official Drive documentation defines change feeds for the authenticated user and for a
  selected Shared Drive; it does not establish one organization-global feed. File permissions can
  also be user, group, domain, anyone or inherited scope. The Docs `revisionId` is exposed only when
  that principal has edit access, so a read-only connector cannot depend on it.
- Decision: bind authority to the exact provider principal and explicit selected roots. Represent a
  My Drive root with no Shared Drive ID and a Shared Drive scope with its Drive ID. Treat the trusted
  root AccessLabel as a maximum configured ceiling only. Begin with deterministic root-metadata
  acquisition resources and keep the installation disabled by default.
- Consequences: later crawling and change-feed logic has an unambiguous authority boundary without
  prematurely selecting OAuth versus domain delegation. Per-file permissions, inherited access,
  group expansion and a read-only metadata/content consistency fence must be separately proven
  before canonical use.
- Evidence: sorted/unique root contracts, tenant mismatch, malformed opaque IDs, disabled default,
  literal-secret rejection, deterministic resource selection and installation-generation mismatch
  tests; official Drive v3 change-feed, files and permissions references reviewed on 2026-10-06.

## DEC-20261006-400 — Fence a read-only Docs response with logical Drive metadata

- Status: accepted for local/provider-free C17A2a; no live provider, descendant crawl, durable
  custody, Evidence, deployment or Think approval is implied.
- Context: a read-only principal cannot rely on the Docs `revisionId`. Comparing exact metadata
  bytes would also reject harmless JSON key-order or whitespace changes, while reading Docs content
  without a surrounding provider fact could mix revisions. The first executable core needs proof
  before a broad crawler exists.
- Decision: permit only loopback origins and only a selected root that is itself a Google Doc.
  Verify the Drive `about.user.permissionId` against trusted authority, request one explicit stable
  metadata field set with Shared Drive support, read structural Docs tabs, then request that metadata
  again. Require logical equality, preserve and digest all exact response bytes, and recheck the
  complete authority after the read. Do not use `revisionId`, Drive binary `version`, or caller-
  supplied descendant IDs as consistency authority.
- Consequences: the component detects a metadata-visible concurrent edit and authority-generation
  change without edit permission. It deliberately proves neither that Google always exposes every
  content race through these fields nor that any descendant is selected or effectively readable;
  those remain mock/live crawl and permission gates. Later discovery must issue trusted descendant
  identities into the same fence.
- Evidence: controlled dual-origin mock tests for exact request fields and principal, raw JSON
  volatility, metadata race, document-ID mismatch, unselected roots, generation change, secret
  redaction, loopback confinement and raw-payload substitution.

## DEC-20261006-401 — Discover Drive descendants only through bounded parent edges

- Status: accepted for local/provider-free C17A2b; provider completeness, descendant content and
  live/deployed use remain unapproved.
- Context: a selected folder authorizes a tree boundary, not arbitrary file IDs. Descendants must
  be derived from provider-returned parent relationships, but one unbounded recursive crawl could
  exhaust requests or memory and a Shared Drive query without corpus scope could observe the wrong
  population.
- Decision: fetch the selected root, then traverse direct `parents` edges breadth-first. Fully page
  one folder before scheduling its child folders in sorted ID order. Enforce global page/file/depth
  ceilings; exact parent, unique ID, non-trashed metadata and selected Shared Drive identity; and
  final complete-authority equality. Set `corpora=drive`, `driveId` and all-drives flags for Shared
  Drive roots. Return a sorted process-local hierarchy, not content authority.
- Consequences: traversal is deterministic and bounded despite provider page order. It does not
  prove that a list operation is a revision-consistent complete snapshot, that absent files were
  deleted, or that root access is each file's effective ACL. A later boundary must bind only these
  issued descendants into the Docs fence and surround full crawl with provider change tokens.
- Evidence: paginated nested-tree mock, deterministic ordering/lineage, parent escape, duplicate ID,
  unselected root, Shared Drive query scope and global page-bound tests.

## DEC-20261006-402 — Keep descendant-read authority process-local until custody exists

- Status: accepted for local/provider-free C17A2c; durable inventory handoff and live/deployed use
  remain unapproved.
- Context: a strict inventory model and matching authority digest prove shape and installation, but
  any caller can construct that public value. Treating it as a bearer capability would let forged
  descendants bypass the selected-root boundary before raw inventory custody exists.
- Decision: retain only the current exact inventory digest per selected root in the bounded client
  instance. Permit a descendant Docs read only when that digest was issued locally, current
  authority still matches,
  the selected root remains configured, and the inventory record names a Google Doc. Record the
  selected root ID, actual file ID and inventory digest separately in the read result. Replace the
  former root-only result identity rather than keep an ambiguous compatibility field.
- Consequences: provider-free crawl-to-read works safely in one process and forged or modified
  inventories fail before HTTP. Restart/cross-process handoff intentionally fails until durable raw
  custody can reverify the complete inventory and issue a durable capability.
- Evidence: nested crawl-to-descendant-read mock, exact lineage assertions, arbitrary ID, folder,
  wrong-authority and modified-inventory rejection before HTTP, plus unchanged selected-root reads.

## DEC-20261006-403 — Issue a complete Drive inventory only across a zero-change token window

- Status: accepted for local/provider-free C17A2d; durable custody, incremental operation and
  live/deployed behavior remain unapproved.
- Context: a terminal folder traversal can still combine provider states when files change while
  its pages are read. Google Drive supplies a start page token and a bounded change-list drain, but
  the My Drive feed can cover more than one selected root. Filtering returned changes after the
  fact would require complete ancestry and move semantics that this boundary has not proved.
- Decision: verify the configured provider principal before accepting a start token, perform the
  existing bounded crawl, and drain the exact scoped change feed from that token. Reject on any
  returned change, malformed or repeated pagination, missing terminal token, limit exhaustion or
  authority change. Scope My Drive with `restrictToMyDrive`; scope Shared Drive with its trusted
  `driveId`. Issue descendant-read authority only from the resulting process-local stable receipt.
- Consequences: an unrelated in-scope change may force a retry, favoring false rejection over a
  false completeness claim. The terminal token is a later incremental starting point but is not yet
  persisted or consumed by an incremental worker. Absence from a crawl remains non-authoritative.
- Evidence: controlled zero-change My Drive and Shared Drive token windows, exact query assertions,
  observed-change rejection, bounded pagination and the existing forged-inventory/read regressions.

## DEC-20261006-404 — Reissue Drive inventory authority only from current verified raw custody

- Status: accepted for local/provider-free C17A2e; control-plane persistence, Kafka delivery and
  live/deployed behavior remain unapproved.
- Context: process-local inventory issuance cannot survive restart, but a schema-valid custody
  receipt is still caller-constructible. Raw object bytes prove integrity only when their request
  lineage and the receipt selected by trusted control state are also reverified.
- Decision: capture each validated crawl response with deterministic sequence, kind, scope and a
  hash of any opaque request cursor. Store the exact bytes conditionally through the shared V2 raw-
  object identity. On restart, require an injected trusted lookup to return the exact current
  serialized receipt, then re-read every object, rebuild parent and cursor chains, revalidate the
  principal and zero-change terminal token, and reproduce the stable-inventory digest before a
  descendant read. Recheck that exact current receipt after the content fence. Do not treat receipt
  shape or raw-store presence alone as authority.
- Consequences: the core can prove restart replay without adding a second custody implementation or
  exposing opaque tokens in receipt metadata. Actual PostgreSQL receipt ownership, raw Kafka
  publication, crash orchestration and Docs-content custody remain separate composition gates.
- Evidence: fresh-client serialized-receipt replay, deterministic idempotent writes and partial-
  write retry, current-receipt absence/change, substituted bytes and installation-generation
  mismatch tests.

## DEC-20261006-405 — Deliver every Drive crawl page through shared V2 custody

- Status: accepted for local/provider-free C17A2f1; bundle selection, worker composition and
  live/deployed behavior remain unapproved.
- Context: object persistence alone permits restart verification but does not enter the governed raw
  delivery path. Publishing a terminal bundle marker before every page is confirmed would instead
  let partial acquisition masquerade as a complete root snapshot.
- Decision: add Google Drive to the closed Kafka source catalog and replace each object-only page
  receipt with the existing V2 object-plus-confirmed-broker custody receipt. Keep deterministic page
  capture identity and idempotent retry. Do not publish or select a complete-root fact in this
  boundary; C17A2f2 must make that transition atomically in trusted PostgreSQL control state.
- Consequences: the local manifest now contains 20 explicit topics and raw Google Drive messages
  use the same canonical contract as the four reference sources. A consumer still has no authority
  to normalize an individual page or infer completeness from message presence/order alone.
- Evidence: closed topic-catalog regression, five-page confirmed delivery and duplicate/partial
  retry with one object and one broker publication per deterministic page identity.

## DEC-20261006-406 — Select complete Drive root custody with a locked CAS pointer

- Status: accepted for local/provider-free C17A2f2; worker/normalizer composition and live/deployed
  behavior remain unapproved.
- Context: confirmed pages can arrive partially or be replayed, while a mutable “current” flag on
  immutable receipts would permit races and destroy history. Selection must also prove the stored
  raw chain before granting authority, not merely validate receipt JSON.
- Decision: retain every complete bundle immutably and keep current selection in a separate row
  locked behind the current installation row and expected predecessor digest. Before either write,
  semantically replay all exact raw objects. Require current source type, installation generation,
  authority digest and enabled state in the same transaction.
- Consequences: failed raw verification and CAS conflicts roll back without a current pointer;
  replay of the selected bundle is idempotent when its exact digest is named. The pointer is not yet
  a runnable acquisition schedule or normalization trigger.
- Evidence: fresh disposable PostgreSQL migration and tests for substituted bytes, truncated chain,
  first selection, exact replay, wrong predecessor, generation-fenced lookup and a clean first
  selection after generation advancement.

## DEC-20261006-407 — Schedule Drive roots only after complete-bundle selection

- Status: accepted for local/provider-free C17A2g1; normalization, deployed process composition and
  live behavior remain unapproved.
- Context: the shared acquisition state owns leases and scheduling, while Drive completeness belongs
  to the multi-page custody ledger. Treating a synthetic bundle marker as a provider page would
  pollute the raw topic; scheduling before selection could instead hide an incomplete run.
- Decision: acquire the existing selected-root resource lease, perform bounded capture and shared
  per-page custody, recheck provider and lease authority, select the complete bundle, and only then
  defer the same leased resource. Keep selection and deferral as ordered idempotent transitions: a
  crash between them causes an immediate retry rather than lost work.
- Consequences: the runnable local core has durable ownership and pacing without inventing a new raw
  message. It may repeat one complete provider crawl after a crash, but CAS selection and conditional
  custody prevent conflicting current state or duplicate durable delivery.
- Evidence: disposable PostgreSQL worker tests for success, interruption after custody,
  interruption after selection and post-custody authority change, plus unchanged Google Drive and
  connector regressions.

## DEC-20261011-408 — Bind Docs content custody to the selected root receipt

- Status: accepted for local/provider-free C17A2g2; normalization and live/deployed behavior remain
  unapproved.
- Context: a valid three-response document fence proves content consistency but is process-local;
  three durable objects alone would not prove which selected hierarchy issued the document.
- Decision: custody metadata-before, document and metadata-after separately through raw V2, and bind
  their aggregate receipt to the exact root-receipt digest, stable inventory digest, replayed file
  inventory and installation authority. Replay the root chain before reading document objects.
- Consequences: restart replay reproduces the same typed document read and rejects unrelated roots
  or substituted bytes. No structural interpretation or Evidence claim follows from custody.
- Evidence: deterministic duplicate delivery/replay, substituted-document rejection and unrelated-
  root rejection before document writes.

## DEC-20261011-409 — Keep Google Docs structure separate from effective access

- Status: accepted for local/provider-free C17A2g3; canonical projection and live/deployed behavior
  remain unapproved.
- Context: a verified Docs response can be normalized deterministically, but selected-root access is
  only a configured ceiling and does not establish the file's effective principals or groups.
  Producing a `DocumentOccurrence` now would silently manufacture an entitlement.
- Decision: replay the exact C17A2g2 receipt and emit a source-specific intermediate containing
  provider-neutral document blocks plus immutable source/custody lineage. Name the configured label
  `root_access_ceiling`, expose no entitlement, and keep exact custody/normalization identity
  separate from the semantic structural-content digest. Reject unsupported semantic elements.
- Consequences: structure can be tested and replayed before permission work without making stored
  Evidence visible too broadly. A later adapter must require independently verified effective file
  access before it can create a complete `DocumentOccurrence`, canonical Evidence or route.
- Evidence: multi-tab Unicode/list/table fixture, deterministic replay, raw-JSON volatility,
  substituted custody, generation mismatch, duplicate ranges and unsupported-element regressions.

## DEC-20261025-410 — Observe complete Drive permissions without inventing entitlement

- Status: accepted for local/provider-free C17A2g4; durable permission custody, authorization-policy
  conversion and live/deployed behavior remain unapproved.
- Context: selected-root access and a consistent document read do not prove the file's effective
  readers. A single permission listing can also race with the content read, while provider ordering
  and raw JSON formatting are not semantic permission changes.
- Decision: list all explicitly requested file permission fields under strict bounded pagination
  immediately before and after the exact document read, without domain-administrator elevation.
  Require normalized semantic equality and current installation/root authority before issuing a
  process-local fence. Preserve user, group, domain and anyone entries, inheritance details and
  deleted markers as typed provider facts only; expose no entitlement or route authority.
- Consequences: the local client can reject permission races and malformed/incomplete pagination
  without conflating source facts with company access policy. The page chains must still receive
  durable custody/replay, and group/domain interpretation requires a separately approved company
  authorization-policy adapter before canonical projection.
- Evidence: deterministic reordered pagination, exact request assertions, mid-read permission
  mutation, duplicate identity, unexpected field, repeated cursor and page-ceiling regressions.

## DEC-20261025-411 — Bind permission custody to exact document custody

- Status: accepted for local/provider-free C17A2g5; policy conversion, runtime selection and
  live/deployed behavior remain unapproved.
- Context: a process-local permission fence is lost on restart, while independently stored
  permission pages would not prove which exact document read they surrounded. Replaying raw bytes
  without rebuilding cursor and semantic-set equality would preserve storage but not the fence.
- Decision: deliver every opening and closing permission page through shared V2 custody and bind one
  aggregate receipt to the exact document-custody receipt, selected root, file and installation
  generation. On replay, verify root/document custody first, rebuild each cursor chain and strict
  permission set, and require the original semantic digest plus before/after equality. Keep the
  result entitlement-free.
- Consequences: a fresh process can reproduce the exact permission fence and reject substituted,
  truncated, cross-document or stale-generation custody. Selecting the current aggregate receipt
  and converting provider facts through company authorization policy remain separate gates.
- Evidence: idempotent object/broker delivery and restart replay, substituted permission bytes,
  unrelated document receipt and changed-generation regressions.

## DEC-20261025-412 — Map exact Drive identities without inferring broad access

- Status: accepted for local/provider-free C17A2g6; policy persistence, directory synchronization,
  canonical projection and live/deployed behavior remain unapproved.
- Context: verified permission facts still name Google identities, not Fyralis principals or groups.
  Email guessing, implicit domain membership or treating `anyone` as tenant visibility could expose
  stored company material to the wrong principals. Conversely, unresolved grants can be omitted
  safely at the cost of availability.
- Decision: accept only a versioned authority/generation-bound catalog mapping exact provider
  permission IDs of type user/group to explicit Fyralis subject IDs. Replay exact permission custody
  before conversion; ignore deleted and unbound grants, reject a mapped type mismatch, exclude
  domain/`anyone` mappings from V1, and return `UNAVAILABLE` when no subjects resolve. Commit both
  permission and policy digests into the source ACL version.
- Consequences: local conversion is deterministic and cannot widen access through inferred identity.
  Some legitimately accessible documents remain unavailable until a trusted directory/control
  plane supplies mappings. Root required compartments remain an independent ceiling.
- Evidence: deterministic principal/group projection, empty/unmapped and deleted-grant behavior,
  forbidden domain binding, type mismatch, changed authority and stale-observation regressions.

## DEC-20261025-413 — Rederive Drive entitlement inside canonical adaptation

- Status: accepted for local/provider-free C17A2g7; persistence, routing and live/deployed behavior
  remain unapproved.
- Context: `DocumentEntitlement` is schema-valid but caller-constructible. Accepting it beside a
  valid ACL digest would let a caller substitute principal IDs without replaying custody or policy.
- Decision: require the canonical Drive adapter to accept exact permission/document/root custody,
  current authority and trusted policy, and invoke the C17A2g6 derivation internally. Combine that
  result with exact structural normalization, root access ceiling and a Drive file primary claim.
- Consequences: canonical contract creation cannot bypass permission replay or identity policy, at
  the cost of replaying verified custody at this component boundary. Persistence and route release
  remain separate.
- Evidence: deterministic projection, unavailable access preservation, unrelated custody and stale
  observation rejection, plus existing ingestion claim regressions.

## DEC-20261025-414 — Persist Drive documents before grounding without releasing their route

- Status: accepted for local/provider-free C17A2g8; grounding/readiness, runtime composition and
  live/deployed behavior remain unapproved.
- Context: the existing document writer atomically stores normalized section Evidence, document
  lineage, entitlement and an ingest receipt, but its document outbox is older than the guarded
  C6–C8 source-ingestion path. Acknowledging that outbox would create an unguarded generic route.
- Decision: admit the exact C17A2g7 adaptation only for a principal satisfying both its root access
  ceiling and derived entitlement, persist it through the existing normalizer/writer, and stop at
  the pending document route. Retain the primary Object claim and custody digests as durable
  revision attributes. Create no Object, grounding work, generic route or readiness decision in
  this boundary, and revalidate that the durable attributes match the typed claim before writing.
- Consequences: canonical Drive section Evidence is durable and replay-idempotent without becoming
  claimable by Think. A later explicit bridge must translate the pending document route into shared
  grounding and current authorization; the legacy document outbox acknowledgement is not an
  authorized shortcut.
- Evidence: migrated PostgreSQL projection/replay, unauthorized-principal and tampered-claim
  rejection, pending-only route assertions, and the full Drive/document regression slice.

## DEC-20261025-415 — Bridge document members into guarded grounding before authorization

- Status: accepted for local/provider-free C17A2g9; Drive current-authorization projection,
  lifecycle and live/deployed behavior remain unapproved.
- Context: the document outbox groups multiple section changes, while shared C7/C8 requires one
  guarded generic route and grounding work item per Evidence item. The legacy acknowledgement emits
  unguarded routes and cannot be reused.
- Decision: register the exact typed Drive file reference as a document Object, translate only
  added/changed members into deterministic guarded routes, initialize deny-by-default
  authorization/readiness, and issue shared grounding work bound to installation generation,
  authority version, claim and Evidence digest. Use an already-entitled principal/group context
  only for arrival-content grounding. Fail closed on identity collisions and unsupported removal.
- Consequences: shared exact grounding completes without a Drive-specific resolver and still cannot
  release Think work. C8 authority facts and removed-section lifecycle require later explicit
  transitions.
- Evidence: migrated PostgreSQL bridge/replay/collision tests, exact grounding completion and empty
  route claims before and after grounding.

## DEC-20261025-416 — Require current document entitlement inside shared authorization

- Status: accepted for local/provider-free C17A2g10; provider-derived lifecycle and live/deployed
  behavior remain unapproved.
- Context: C8 checks installation, primary/item lifecycle and compartment scopes, but a document's
  fine-grained entitlement is a separate current visibility boundary. A principal could hold the
  selected-root compartment without being in the file ACL.
- Decision: before READY, require `current_grounding_evidence_visible` for the proposed principal in
  addition to every existing C8 head. Project Drive installation, file and section heads only from
  authority/generation/version-bound bridge work whose exact route set matches its receipt.
- Consequences: an out-of-ACL principal parks rather than receiving a claimable route. Existing
  non-document sources retain behavior because their grounding visibility is unchanged. Current
  file-scope revocation reuses C8 invalidation to deny stored sections immediately.
- Evidence: migrated PostgreSQL denied-principal, entitled READY, receipt/authority-lineage and
  primary-scope revocation regressions plus the unchanged shared authorization suite.

## DEC-20261026-417 — Select Drive content and access lineage atomically before projection

- Status: accepted for local/provider-free C17A2g11; incremental provider lifecycle, deployed
  composition and live behavior remain unapproved.
- Context: immutable document and permission receipts prove retained bytes, while a valid mapping
  policy proves one deterministic interpretation. None of them alone proves that the control plane
  currently selects that content, permission observation and policy together. Allowing downstream
  callers to assemble those values independently could combine stale content with newer access or
  continue projecting from a root superseded after capture.
- Decision: store one immutable, digest-bound per-file selection containing the exact root,
  document, permission and policy contracts plus the entitlement observation time. Advance one
  PostgreSQL current head with compare-and-swap only while the installation generation and exact
  root custody head are current. A current read joins back to that root head, verifies the payload
  digest, replays all raw custody and rederives the canonical adaptation. Expose an explicit
  projection entry point that performs this lookup; retain the pure adapter for deterministic
  replay and tests without treating it as current authority.
- Consequences: content/access mixtures, stale generations, superseded roots, pointer races and
  stored-payload substitution fail closed before Evidence projection. Policy changes create new
  immutable selections rather than rewriting history. This adds forward-only state and RLS
  migrations and duplicates receipt payloads inside the selection for self-contained auditability;
  it does not
  add polling, infer deletion, release routes or activate Think.
- Evidence: disposable-PostgreSQL tests for first selection, idempotent replay, expected-predecessor
  failure, missing-current-root rejection, generation fencing, payload tamper rejection and
  projection through the trusted current-state entry point.

## DEC-20261026-418 — Checkpoint Drive changes only after raw custody

- Status: accepted for local/provider-free C17A2g12; provider interpretation, deployed composition
  and live behavior remain unapproved.
- Context: the stable root receipt already retains the exact terminal Drive change token, while the
  shared acquisition state already provides leased cursor compare-and-swap and restartable raw
  custody. Re-running complete root crawls is not a safe substitute for consuming later provider
  changes, and advancing a token before custody could permanently lose source facts.
- Decision: register one distinct live change resource per selected root after its first complete
  root receipt is selected. Bootstrap that resource from the receipt's terminal token, then use its
  durable cursor. Parse one strict bounded provider page at a time, retain every source-reported
  file/drive/removal fact without interpretation, confirm V2 object and broker custody, recheck
  current authority/root lineage and only then advance the cursor. Resume a custody-recorded
  attempt from retained bytes rather than refetching or republishing it.
- Consequences: incremental progress is durable, bounded and isolated from root-bootstrap state;
  broker/custody failure or authority/root drift cannot advance the cursor. A `removed` flag remains
  a provider fact, not proof of deletion, move-out or revocation. Explicit lifecycle handling,
  refetch/projection, live qualification and deployment remain later gates.
- Evidence: strict page-shape/source-scope tests and disposable-PostgreSQL proofs for bootstrap from
  the selected root token, custody-before-cursor advancement and post-custody restart without a
  second HTTP request, object write or broker publication.

## DEC-20261026-419 — Interpret Drive changes only against the exact selected-root inventory

- Status: accepted for local/provider-free C17A2g13; refetch, durable execution, deployed
  composition and live behavior remain unapproved.
- Context: a My Drive feed can cover more than one selected folder, a changed file carries no
  selected-root membership proof, and `removed` can mean deletion, move or lost access. Applying a
  file event directly to selected-root state would either import unrelated files or invent a cause.
- Decision: bind every lifecycle plan to the exact authority, installation generation, stable root
  inventory digest and change-page digest. Refresh a changed tracked file; inspect membership for a
  changed untracked file; restrict an explicitly removed tracked file without naming the cause; and
  create no action for an untracked removal. For an exact selected Shared Drive change, refresh or
  restrict the selected root. Preserve source order and never infer a transition from absence.
- Consequences: the smallest semantic core is deterministic and fail-closed, while provider reads,
  persistence and state mutation remain absent. An untracked file cannot enter a selected root
  until metadata ancestry proves it, and a tracked removed file becomes unavailable before any
  later cause-specific interpretation. Duplicate source facts remain visible in source order.
- Evidence: immutable tests for tracked/untracked change, tracked/untracked removal, empty pages,
  authority/inventory binding, selected Shared Drive actions and explicit absence of deletion
  language from the plan.

## DEC-20261026-420 — Apply Drive removal restrictions atomically before refresh

- Status: accepted for local/provider-free C17A2g14; refresh, restoration, deployed composition and
  live behavior remain unapproved.
- Context: a change page may require both uncertain provider reads and immediate restriction. A
  selected-root restriction can cover multiple prior file scopes, so sequential commits could
  leave part of an inaccessible root visible after a conflict or interruption.
- Decision: execute only `restrict_tracked_file` and `restrict_selected_root` from an exact
  authority- and inventory-bound lifecycle plan. Revoke Drive-file primary scopes through one C8
  authorization transaction and one caller-supplied monotonic authority version. A selected-root
  action targets every file identity in the bound prior inventory. Report refresh and membership-
  inspection sequences as deferred without executing them.
- Consequences: already-stored Evidence and routes fail closed before uncertain refetch, root
  restriction is all-or-nothing, and same-version replay is idempotent. No Evidence is deleted and
  no provider cause is inferred. The trusted caller remains responsible for supplying the exact
  custodied plan and monotonic source-authority version; later composition must not accept an
  arbitrary caller-built plan.
- Evidence: disposable-PostgreSQL proofs for file restriction, stored-Evidence denial, route
  parking, idempotent replay, root-wide atomic rollback on stale authority, deferred refresh and
  rejection of out-of-inventory or cross-authority plans.

## DEC-20261026-421 — Refresh tracked Drive files through custody before current selection

- Status: accepted for local/provider-free C17A2g15; Evidence reconciliation, restoration,
  deployed composition and live behavior remain unapproved.
- Context: a tracked change must not replace current document state from an unfenced read, mix new
  content with old permissions, or overwrite a selection advanced concurrently. Existing Drive
  components already provide complete root replay, content/permission fencing, confirmed raw
  custody and compare-and-swap document selection.
- Decision: execute exactly one `refresh_tracked_file` action only after revalidating its current
  root inventory and trusted permission policy. Read the document between complete equal permission
  observations, custody both lineages, then select the immutable result against the exact previous
  selection digest. Keep plan admission, Evidence projection and authorization restoration outside
  this service.
- Consequences: current content/access lineage advances only from auditable bytes and cannot clobber
  a concurrent update. Same-input retry returns the same receipt without another raw write or broker
  publication, although the provider fence is intentionally reread until durable plan execution is
  composed. A refresh does not itself make a previously restricted route visible.
- Evidence: disposable-PostgreSQL and in-memory custody tests for exact refresh selection, replay
  identity/no additional custody, compare-and-swap race rejection, non-refresh rejection and policy
  drift rejection before provider access.

## DEC-20261026-422 — Hold current Drive lineage stable through refreshed-Evidence admission

- Status: accepted for local/provider-free C17A2g16; removed-member lifecycle, authorization
  restoration, durable orchestration, deployed composition and live behavior remain unapproved.
- Context: reading the current document selection and later projecting it leaves a race in which a
  concurrent refresh or authority/root transition can advance the trusted head before Evidence and
  grounding work are admitted. Projection also must not silently reverse a prior C8 restriction.
- Decision: lock the matching installation, selected-root and current-document heads while replaying
  the selected adaptation, writing canonical section Evidence and bridging only added/changed
  members into guarded grounding work. Initialize every new Evidence authorization head as denied
  and leave route readiness undecided. Do not project a positive scope or run grounding in this
  boundary. The general current-document projection entry point uses the same locked read.
- Consequences: admitted Evidence and work correspond to one exact current selection, and a
  concurrent selector waits rather than creating mixed lineage. Reconciliation can make refreshed
  content durable without restoring revoked access or making it Think-claimable. The control-plane
  locks span the Evidence and grounding writes, so this remains a bounded local composition, not a
  replacement for durable plan execution or production transaction orchestration.
- Evidence: disposable-PostgreSQL projection/replay and stale-selection/unauthorized-principal
  proofs, direct write-lock conflict checks for all three current heads, explicit denied Evidence
  authorization and empty scope/readiness/Think assertions, the complete 79-test Drive slice and
  shared Evidence/grounding/authorization regressions.

## DEC-20261027-423 — Represent missing document sections as atomic item retractions

- Status: accepted for local/provider-free C17A2g17; durable plan execution, file-level cause,
  authorization restoration, deployed composition and live behavior remain unapproved.
- Context: the canonical document ledger already proves that a section is absent from a complete
  successor revision, but the Drive bridge rejected the entire route when it encountered that
  member. Treating absence as provider deletion would overclaim the available fact, while leaving a
  previously READY section unchanged could keep its route claimable.
- Decision: derive the exact prior section source-item keys from immutable route members and project
  them as `retracted` through a shared atomic item-lifecycle batch under the revision's source-
  authority version. Park prior route/readiness/Evidence authorization for those items, retain all
  canonical history, and continue admitting only added/changed members to guarded grounding. Add an
  additive receipt field listing the retracted source-item keys.
- Consequences: one stale/conflicting member rolls back all section lifecycle heads for the
  revision, replay is idempotent, and removed content becomes unclaimable without inventing a file
  deletion cause. Retraction occurs before new grounding admission, so interruption fails closed;
  a retry can finish remaining eligible members. This is not durable lifecycle-plan orchestration
  and does not restore access or execute Think.
- Evidence: provider-free complete-successor regression from READY to parked removal, exact replay,
  retained sibling readiness, atomic stale-member rollback, 80 Drive tests and 41 shared Evidence/
  grounding/authorization regressions.

## DEC-20261027-424 — Persist Drive lifecycle intent separately from action effects

- Status: accepted for local/provider-free C17A2g18; action execution, restoration, deployed worker
  access and live behavior remain unapproved.
- Context: the deterministic Drive lifecycle plan and individual restriction/refresh components
  existed, but a process crash could lose which actions were pending or cause a caller to restart
  without durable attempt lineage. Mixing persistence with provider execution would prematurely
  compose unqualified membership, restoration and grounding behavior.
- Decision: admit only a plan matching the enabled installation generation and exact current root
  inventory. Persist its immutable payload and actions, serialize action leases per plan, order all
  restrictions before nonrestrictive work, preserve source sequence within each class, and retain
  every lease attempt. Mark an expired attempt before reclaim, recheck installation/root currentness
  at claim and first completion, and accept only an exact completion-result digest replay.
- Consequences: restart cannot silently forget or reorder the plan, two workers cannot execute the
  same live lease, stale installation/root work fails closed and completion collisions are visible.
  The journal does not call a provider, validate what a result digest means, restore access, execute
  grounding or authorize Think. A later action-specific executor must derive the completion digest
  from its typed receipt; no deployed principal receives these tables yet.
- Evidence: disposable-PostgreSQL proofs for exact admission/replay, restriction-first ordering,
  one-live-action serialization, deterministic terminal completion, expired-lease attempt history,
  stale-worker rejection, generation fencing and RLS/database-inventory packaging.

## DEC-20261027-425 — Resolve Drive membership from a complete successor inventory

- Status: accepted for local/provider-free C17A2g19; successor capture orchestration, action effects,
  journal completion and live behavior remain unapproved.
- Context: fetching one changed file's metadata and walking parent links would duplicate the already
  qualified bounded root crawler, require another raw-custody path and still risk overclaiming a
  provider cause. The product needs the access-safe consequence—whether Fyralis can still see the
  file in the selected root—before it needs physical move semantics.
- Decision: compare the exact plan-bound prior inventory only with a distinct complete,
  change-fenced successor inventory under the same enabled authority/root/Shared Drive. Emit
  `became_visible_in_selected_root`, `remains_visible_in_selected_root` or
  `not_visible_in_selected_root`. Require restriction only when a previously tracked file is no
  longer visible. Preserve the discovered file record when visible and bind every result to the
  plan and both inventory digests.
- Consequences: untracked entry and tracked visibility loss are deterministic without a new reader;
  permission loss safely has the same restrictive consequence as move-out. Non-visibility does not
  claim move, trash or deletion, an untracked file that remains invisible creates no restriction,
  and the pure result neither advances current root custody nor completes the durable action.
- Evidence: immutable provider-free tests for newly visible, still-invisible and tracked-loss
  outcomes, exact result lineage, no deletion vocabulary, wrong-prior rejection and cross-authority
  successor rejection.

## DEC-20261027-426 — Complete Drive actions only with recoverable typed receipts

- Status: accepted for local/provider-free C17A2g20; effect execution, tracked-loss conversion,
  deployed worker access and live behavior remain unapproved.
- Context: an opaque 64-byte completion digest detects collisions but cannot tell a restarted
  coordinator what restriction, refresh or membership result actually occurred. It also permits a
  caller to label any bytes as success without matching the leased action.
- Decision: persist the exact canonical typed result payload and its digest on both the durable
  action and attempt. Expose only action-specific completion methods: restriction receipt for a
  restriction action, exact tracked-refresh receipt for that refresh, and an untracked membership
  resolution for that inspection. Validate plan, sequence, file and action kind before any write;
  exact replay returns the original completion and any payload/digest difference collides.
- Supersedes: the opaque-result completion portion of DEC-20261027-424. Plan admission, ordering,
  leasing, expiry and current-authority fences from that decision remain unchanged.
- Consequences: restart can recover meaningful result evidence and an arbitrary digest can no longer
  complete a lifecycle lease. Payloads add bounded PostgreSQL storage. A membership result cannot
  complete a tracked refresh or stand in for a required restriction effect; that conversion needs a
  later combined typed receipt. Digest-only rows written by the immediately prior local-only schema
  remain preserved with a null payload because their values cannot be reconstructed; they collide
  rather than masquerade as typed replay. This boundary still invokes no effect itself.
- Evidence: disposable-PostgreSQL completion/replay/collision tests across restriction, refresh and
  membership actions, persisted payload recovery, expired-attempt history and migration/release
  integrity checks.

## DEC-20261027-427 — Complete untracked Drive membership only from replayed custody

- Status: accepted for local/provider-free C17A2g21; successor capture, current-root promotion,
  downstream effects, deployment and live behavior remain unapproved.
- Context: C17A2g19 defined a pure visibility decision and C17A2g20 persisted its typed value, but
  the journal could not distinguish a caller-built stable inventory from one reconstructed from
  confirmed raw custody. A completion could therefore retain meaningful fields without proving the
  bytes that issued them were replayable.
- Decision: require an exact current prior root receipt and a distinct successor root receipt, replay
  every page from raw custody under the same enabled authority, derive membership only from those
  stable inventories, and persist the decision with canonical digests of both aggregate receipts.
  Recheck current installation/root state inside journal completion after replay.
- Consequences: substituted bytes, a noncurrent prior, authority drift and a changed successor fail
  without completing the lease; exact retry recovers the same result. The successor is intentionally
  not promoted, and the result grants no permission to read content, restore access, write Evidence,
  ground an Object, release a route or invoke Think. The old pure-result journal entry point is
  superseded; no deployed producer or persisted row depended on it.
- Evidence: provider-free raw capture plus disposable-PostgreSQL tests for exact completion/replay,
  durable custody lineage, byte substitution, noncurrent prior rejection and successor collision,
  together with the full Drive connector/application regression family.

## DEC-20261027-428 — Restrict tracked Drive visibility loss before refresh completion

- Status: accepted for local/provider-free C17A2g22; restoration, deployed execution and live
  provider behavior remain unapproved.
- Context: a `refresh_tracked_file` change can resolve against complete successor custody as no
  longer visible. Completing it as a successful content refresh would retain stale access, while
  relabeling it as a delete or move would claim a cause the provider observation does not prove.
- Decision: derive the selected-root visibility result from exact prior/successor custody, require
  its prior inventory/file/action lineage to match the original refresh, write one monotonic revoked
  file-scope head, then persist one combined membership-plus-restriction result to complete that
  lease. Still-visible results are rejected from this path.
- Consequences: already-stored Evidence and routes inherit the existing fail-closed revocation
  behavior before the journal says the action completed. A crash between restriction and completion
  is safely retryable because the same authority-version write is idempotent; stale/conflicting
  versions leave the lease incomplete. The successor root is not promoted, access is never restored,
  and move/trash/delete cause remains unknown.
- Evidence: disposable-PostgreSQL tests for restriction-before-completion, exact replay, durable
  combined receipt, still-visible rejection and stale-authority failure, plus the full Drive family.

## DEC-20261027-429 — Promote one shared successor only after the whole plan completes

- Status: accepted for local/provider-free C17A2g23; descendant acquisition, restoration, deployed
  execution and live provider behavior remain unapproved.
- Context: document state correctly accepts only the current root receipt. Promoting a successor as
  soon as one file action completes would stale every remaining lease in a multi-action plan, while
  allowing each action to choose a successor could combine observations from incompatible crawls.
- Decision: expose the journal's immutable completed result payloads, require the plan state and all
  actions to be complete, replay exact prior and successor root custody, require every membership-
  bearing result to name the same successor receipt, then compare-and-swap the root pointer from the
  exact prior stable digest. Treat an already-current exact successor as deterministic replay.
- Consequences: descendant acquisition can subsequently use one current inventory; pending actions,
  changed successor bytes and concurrent root advancement fail without overwrite. Root selection is
  the durable state, so no second promotion journal or compatibility path is needed. This transition
  does not restore authorization or imply that newly visible content has been read.
- Evidence: disposable-PostgreSQL tests for incomplete-plan rejection, exact bound promotion/replay,
  successor mismatch and competing-current compare-and-swap behavior, plus full Drive regressions.

## DEC-20261027-430 — Select newly visible content only under the promoted successor

- Status: accepted for local/provider-free C17A2g24; canonical projection, authorization restoration,
  deployed execution and live provider behavior remain unapproved.
- Context: a membership result proves that metadata is visible in a complete successor inventory;
  it does not prove current document bytes, stable permissions or trusted entitlement mapping. The
  document-state store also correctly rejects lineage under any root receipt that is not current.
- Decision: require the exact membership result, terminal promotion and current successor receipt;
  reverify the issued file and Google Docs type, use the existing metadata/content/permission fence,
  custody every response, and select the policy-bound document lineage by expected predecessor.
  Do not write an allowed scope as part of selection.
- Consequences: retry with identical observation time and bytes is stable, while promotion mismatch
  and a later root advance reject before provider I/O. Current content is available for later guarded
  projection, but it remains unauthorized and unclaimable until independent grounding and current-
  authorization gates pass.
- Evidence: provider-free read plus disposable-PostgreSQL tests for full new-file selection/replay,
  promotion mismatch and stale-successor pre-I/O rejection, together with full Drive regressions.

## DEC-20261027-431 — Reuse locked guarded reconciliation for newly visible Docs

- Status: accepted for local/provider-free C17A2g25; grounding execution, access restoration,
  deployed execution and live behavior remain unapproved.
- Context: the new current-document selection has the same normalized content, permission policy and
  source authority shape as a tracked refresh. Creating a parallel canonical writer or readiness
  path would duplicate safety boundaries and risk granting access before grounding.
- Decision: under locked installation/root/document heads, adapt the exact new selection, use the
  existing document projector and guarded grounding bridge, and bind the resulting receipt to the
  membership plan/action. Preserve false Evidence authorization and null route readiness.
- Consequences: new documents gain deterministic canonical sections and restartable grounding work
  without becoming claimable. Stale current lineage writes nothing. This adds no new schema or
  authorization mechanism; grounding and restoration remain independent later effects.
- Evidence: disposable-PostgreSQL projection/replay and stale-lineage tests plus full Drive
  connector/application regressions.

## DEC-20261027-432 — Fence every tracked refresh before provider I/O

- Status: accepted for local/provider-free C17A2g26; restoration, deployed execution and live
  provider behavior remain unapproved.
- Context: a tracked-file change may be content-only, a permission widening or a permission
  narrowing. The selected change fact does not distinguish those cases, and reading/selecting the
  successor before restriction leaves already-stored Evidence readable during a failed or partial
  narrowing refresh.
- Decision: after exact local authority/root/action/current-document validation and before provider
  I/O, write one monotonic revoked file scope for every tracked refresh. Bind that restriction to the
  new V2 refresh receipt, preserve V1 as historical pre-fence data, and require lifecycle completion
  to lock and verify the exact revoked head in its completion transaction. Restoration must be a
  later independent positive-authority effect.
- Consequences: narrowing cannot retain stale access, and crash/retry remains fail closed. Content-
  only and widening refreshes also experience temporary unavailability; this is an intentional
  conservative cost until exact current grounding and entitlement authorize restoration. A stale
  authority fails before provider read, and a failed provider read or document CAS never rolls the
  restriction back.
- Evidence: disposable-PostgreSQL tests for restriction-before-read, exact replay, stale-authority
  pre-I/O failure, forged completion rejection and pending-grounding reconciliation, plus the full
  Drive connector/application regression family.

## DEC-20261027-433 — Restore refresh access only after exact current grounding

- Status: accepted for local/provider-free C17A2g27; newly visible-document authorization, deployed
  execution and live provider behavior remain unapproved.
- Context: g26 intentionally revokes before provider I/O. Reopening merely because new bytes were
  selected would expose content before its source-grounded Object and every section route have
  completed the shared grounding boundary; accepting caller-built or stale reconciliation would
  also let obsolete permissions authorize current data.
- Decision: bind the V2 refresh to its matching reconciliation, hold the exact current document
  selection stable, require every guarded work item to be grounding-complete, then reuse the current
  Drive authorization projector and sole C8 evaluator. Emit a stable success receipt only when all
  exact routes become `READY_FOR_THINK` for the supplied same-tenant principal.
- Consequences: ungrounded, identity-parked, stale-selection, mismatched-authority and entitlement-
  denied work cannot claim restoration. Authority projection can be safely retried; later
  restriction still invalidates the shared heads normally. This creates no second readiness writer
  and never reopens access after a failed refresh.
- Evidence: disposable-PostgreSQL tests for complete restoration/replay, ungrounded rejection and
  superseded-selection rejection, plus the full Drive and shared authorization regressions.

## DEC-20261027-434 — Share one current authorization core across Drive entry paths

- Status: accepted for local/provider-free C17A2g28; lifecycle-worker composition, deployed
  execution and live provider behavior remain unapproved.
- Context: newly visible and refreshed documents have different acquisition receipts but converge
  on the same exact current selection, canonical projection, guarded grounding and current
  authorization requirements. Copying g27 for the new-document path would create two subtly
  different positive-access implementations.
- Decision: extract the current-selection/projection/grounding/C8 sequence into one narrow internal
  service. Keep refresh and newly visible wrappers responsible only for validating their distinct
  upstream receipt/reconciliation identities and emitting their path-specific receipts.
- Consequences: both paths reject ungrounded and superseded selections before positive authority,
  and both release only an all-READY set through C8. The extraction adds no generic source
  framework, persistence or feature switch; it exists because two active Drive entry paths now use
  it. Existing g27 receipt semantics remain unchanged.
- Evidence: disposable-PostgreSQL new-document authorization/replay, ungrounded and stale-selection
  tests, retained g27 regressions and the full Drive/shared authorization families.

## DEC-20261027-435 — Complete tracked membership before successor-bound content refresh

- Status: accepted for local/provider-free C17A2g29; successor-bound content refresh, worker
  composition, deployed execution and live provider behavior remain unapproved.
- Context: the earlier tracked refresh selected content under the prior current root and completed
  its action before plan-wide promotion. Root promotion then made that document selection correctly
  fail the current-root join, so a composed worker would finish with no current refreshed document.
- Decision: for a still-visible tracked action, first persist exact custody-backed membership, file
  revocation and the transactionally rechecked prior document-head digest as the terminal action
  result. Promote the shared successor only after all actions complete. Read and select refreshed
  content later against that now-current successor using the retained predecessor digest.
- Consequences: restart can discover the post-promotion obligation from the typed journal result;
  old access remains revoked and the old-root selection deliberately disappears from current reads.
  V2 pre-promotion content refresh is retained only as historical/local evidence until g30 migrates
  its consumers; it must not be selected by future worker composition.
- Evidence: disposable-PostgreSQL completion/replay and successor-promotion proof, changed-document-
  head rejection, persistent revocation and durable typed-result inspection.

## DEC-20261027-436 — Bind tracked refresh V3 to the promoted successor

- Status: accepted for local/provider-free C17A2g30; downstream V3 reconciliation, worker
  composition, deployed execution and live provider behavior remain unapproved.
- Context: g29 leaves a durable, revoked post-promotion obligation and the old-root selection is no
  longer current. Content acquisition must prove both the promoted successor and the predecessor
  document head without reopening access.
- Decision: require the exact g29 continuation, plan promotion and current successor receipt; replay
  successor custody and issued membership, perform the existing content/permission fence, then
  compare-and-swap using the retained predecessor digest. Emit a V3 receipt distinct from historical
  pre-promotion V2.
- Consequences: the selected document remains current after promotion, exact retry is stable, and a
  competing document head cannot be overwritten. Access remains revoked until later V3 grounding
  and authorization. V2 cleanup remains the immediate next gate.
- Evidence: disposable-PostgreSQL full ordering, confirmed custody, selection/replay and persistent-
  revocation proof.

## DEC-20261027-437 — Make promoted-successor V3 the only active tracked-refresh contract

- Status: accepted for local/provider-free C17A2g31; worker composition, deployed execution and
  live provider behavior remain unapproved.
- Context: g30 proved the correct successor-bound selection, but reconciliation, authorization and
  the journal still exposed the superseded pre-promotion V2 path. Leaving both executable would
  permit a future composition root to reintroduce the ordering defect silently.
- Decision: accept only `GoogleDriveTrackedRefreshReceiptV3` in refresh reconciliation and
  authorization, remove the V2 producer and journal completion method, and preserve V1/V2 receipt
  models only as immutable historical contracts for already-retained evidence.
- Consequences: current code has one tracked-refresh architecture from continuation through
  authorization. Historical receipts remain parseable but cannot advance current lifecycle state,
  create canonical Evidence or restore access. A restartable worker must compose V3 and cannot use
  a compatibility switch or dual path.
- Evidence: global producer/consumer search, disposable-PostgreSQL lifecycle/reconciliation/
  grounding/authorization proofs, strict typing and architecture/contract checks.

## DEC-20261027-438 — Compose lifecycle execution one durable action at a time

- Status: accepted for local/provider-free C17A2g32a; selected-root refresh, terminal promotion,
  post-promotion processing, deployment and live provider behavior remain unapproved.
- Context: every supported action already has typed, restart-safe journal completion semantics.
  Building an in-memory whole-plan coordinator would duplicate lease state and obscure the exact
  crash boundary.
- Decision: expose one worker call that claims at most one ordered journal action and delegates its
  effect to the existing typed service. Return idle when no action is claimable. Reject any plan
  containing `refresh_selected_root` before claiming because that action lacks proved acquisition
  semantics.
- Consequences: restart and concurrency inherit the journal's leases and immutable completions;
  the worker adds no persistence or compatibility path. Root refresh cannot be silently treated as
  a tracked-file refresh. Promotion and post-promotion effects remain explicit later stages.
- Evidence: disposable-PostgreSQL ordered three-action drain/restart proof plus the full Drive
  family, static typing and architecture checks.

## DEC-20261027-439 — Stage one successor root per lifecycle plan

- Status: accepted for local/provider-free C17A2g32b; provider capture, worker consumption,
  promotion, deployment and live provider behavior remain unapproved.
- Context: membership inspection and tracked continuation require a complete successor inventory
  even when the change feed contains no explicit selected-root event. Making root acquisition only
  an implementation of `refresh_selected_root` would leave those plans dependent on caller memory
  or duplicate crawls.
- Decision: persist one immutable typed successor-root custody receipt keyed by tenant and exact
  plan digest. Stage it only while the admitted prior root is still current under transaction lock;
  replay both custody receipts before writing and reject any different successor on retry.
- Consequences: all actions in one plan can consume one restart-safe successor identity. Provider
  bytes remain in existing raw custody, the current root is not promoted early, and no second crawl
  may silently replace the staged result. This adds one tenant-RLS table and no runtime activation.
- Evidence: migration replay plus disposable-PostgreSQL exact replay, collision and changed-current-
  root rejection tests.

## DEC-20261027-440 — Lifecycle actions consume only the durable plan successor

- Status: accepted for local/provider-free C17A2g32c; promotion, post-promotion effects, deployed
  composition and live provider behavior remain unapproved.
- Context: leaving the action worker's caller-injected successor argument active after adding the
  durable stage would create two competing successor authorities and make crash recovery dependent
  on process memory. A retry that recaptures after a completed stage can also observe a later
  provider state and collide with the already-durable plan history.
- Decision: capture, custody and stage at most once per plan; exact retry loads the staged receipt
  before provider I/O. The action worker accepts no successor argument, refuses to claim without an
  exact staged prior for membership/refresh work, and uses the stored successor for every such
  action. Restriction actions remain claimable without provider capture. An explicit selected-root
  refresh completes with a typed custody-lineage result but does not promote state.
- Consequences: one successor identity now spans capture and ordered action restart. Caller-injected
  successor authority is retired from the worker. Promotion and document processing remain visible
  later stages rather than accidental root-refresh side effects.
- Evidence: mock-provider no-recapture proof and disposable-PostgreSQL restriction-before-capture,
  missing-stage-before-refresh-claim, worker restart and root-refresh-without-promotion tests.

## DEC-20261027-441 — Terminal promotion consumes only the durable plan successor

- Status: accepted for local/provider-free C17A2g32d; automatic worker promotion,
  post-promotion effects, deployed composition and live provider behavior remain unapproved.
- Context: migrating action execution to the staged successor while leaving promotion's caller-
  supplied successor argument active would preserve a second authority at the most consequential
  state transition.
- Decision: remove the successor argument from promotion. After proving the plan complete, load the
  exact stage by tenant and plan digest, require its prior-receipt digest to match the supplied exact
  prior, replay custody, reconcile every completed membership/root-refresh result to that one
  successor digest, and select it only if the prior remains current.
- Consequences: callers cannot substitute a successor during promotion. Existing promotion replay,
  competing-current rejection and downstream promoted-refresh contracts remain unchanged. The
  action worker does not yet invoke promotion automatically.
- Evidence: disposable-PostgreSQL incomplete-plan, missing-stage, mismatched-completion,
  exact-replay and competing-current tests plus promoted-document regressions.

## DEC-20261027-442 — The action worker closes and recovers terminal promotion

- Status: accepted for local/provider-free C17A2g32e; post-promotion effects, deployed composition
  and live provider behavior remain unapproved.
- Context: a separate promotion call leaves a crash window after the final durable action completes.
  On restart the journal returns no claim, so promotion must be recognized and resumed explicitly.
- Decision: after each completion, the worker promotes the staged successor when that completion
  closes a successor-dependent plan. Before claiming, it also detects an already-complete plan and
  idempotently retries promotion; if claim returns empty it rechecks completion so a concurrent
  final completion cannot escape recovery. Restriction-only plans neither require nor promote a
  successor.
- Consequences: action completion and root selection remain separate transactions, but the gap is
  recoverable without another provider read or caller-chosen receipt. Returning `idle` after
  recovery means no new action ran; the current root nevertheless converges to the staged successor.
- Evidence: disposable-PostgreSQL normal terminal promotion, exact idle replay,
  restriction-before-capture and complete-before-promotion restart tests.

## DEC-20261027-443 — Post-promotion acquisition derives the successor from durable stage

- Status: accepted for local/provider-free C17A2g32f; durable post-promotion scheduling/results,
  deployed composition and live provider behavior remain unapproved.
- Context: promotion already made the immutable plan stage the sole root-selection authority, but
  tracked-refresh and newly-visible-document services still accepted an equivalent receipt from
  their callers. That duplicate input could contradict durable history or make restart depend on
  process memory.
- Decision: remove the successor receipt argument from both active post-promotion acquisition
  services. Each service loads the stage by trusted tenant and exact plan digest, binds its prior and
  successor digests to the completed action and promotion, and verifies the staged root is current
  before provider I/O.
- Consequences: callers cannot substitute document-acquisition lineage after promotion. Missing or
  contradictory durable stage fails closed before a document read. Acquisition results are still
  process-returned values; durable discovery and recovery of those effects remain the next boundary.
- Evidence: disposable-PostgreSQL tracked/new-document replay and current-root regressions plus an
  explicit missing-stage-before-provider-read test and complete Drive regression suite.

## DEC-20261027-444 — Persist the post-promotion obligation, not another promotion authority

- Status: accepted for local/provider-free C17A2g32g; provider-effect worker composition,
  reconciliation/authorization, deployment and live provider behavior remain unapproved.
- Context: a completed action and current promoted root identify post-promotion document work, but a
  process-returned receipt does not preserve whether that later effect ran. Persisting promotion
  again would duplicate deterministic state already recoverable from the journal, stage and current
  root.
- Decision: derive one durable work row per eligible completed action after exact promotion. Store
  the typed action input and promotion digest/payload, lease in action order, recover expired leases
  and store only an exact typed acquisition result. Generate work only for tracked continuations and
  newly visible Google Docs; restriction, visibility-loss, non-Doc and root-only results generate
  none.
- Consequences: restart can discover unfinished document acquisition without process memory, while
  the stage/current root remain the only successor authority. The table is tenant-RLS protected and
  adds no provider call, Evidence, grounding, route or Think effect by itself.
- Evidence: disposable-PostgreSQL exact preparation/replay, both work kinds, mixed-plan filtering,
  lease-expiry recovery, typed completion/replay, collision and forged-promotion tests.

## DEC-20261027-445 — Observation time is part of the durable post-promotion obligation

- Status: accepted for local/provider-free C17A2g32h; provider-effect worker composition,
  deployment and live provider behavior remain unapproved.
- Context: document selection includes `observed_at`. Deriving it from each worker attempt would
  make an otherwise exact retry produce a different selection identity and collide after provider
  I/O.
- Decision: persist one timezone-aware observation time on first work preparation and carry it in
  every claim. Exact preparation replay does not rewrite it. A row without this value fails claim
  validation rather than receiving an inferred timestamp.
- Consequences: the future worker can retry acquisition with stable selection semantics. Migration
  009 is additive/nullable only for upgrade safety; active producers always populate the field and
  active consumers fail closed on null.
- Evidence: both tracked and newly visible expiry/replay tests assert the original preparation time,
  plus migration/release checks.

## DEC-20261027-446 — Permission policy is part of the durable post-promotion obligation

- Status: accepted for local/provider-free C17A2g32i; provider-effect worker composition,
  deployment and live provider behavior remain unapproved.
- Context: permission policy changes the current document selection and access projection. Letting a
  retry receive a fresh caller policy can collide after provider custody or silently change the
  meaning of an already-derived obligation.
- Decision: validate and persist one canonical authority-bound permission policy at first
  preparation. Bind its digest/payload to work identity, verify them before leasing and carry the
  typed policy in every claim. Reject a different replay policy.
- Consequences: the future worker needs no caller policy and retries exact selection semantics.
  Migration 010 is additive/nullable for upgrade safety, while active claims fail closed on missing
  or malformed policy state.
- Evidence: both effect-kind claims retain their policy, changed-policy replay collides, and focused
  migration/release checks pass.

## DEC-20261027-447 — The effect worker consumes only the durable post-promotion claim

- Status: accepted for local/provider-free C17A2g32j; downstream reconciliation/authorization,
  deployed composition and live provider behavior remain unapproved.
- Context: the post-promotion queue already freezes every input that affects selection identity.
  Letting the worker accept promotion, observation time or permission policy again would restore
  caller-selected authority and make restart behavior ambiguous.
- Decision: one worker invocation validates the exact plan and trusted installation, leases one
  typed obligation and dispatches solely from its persisted input, promotion, observation time and
  policy. It completes only with the existing typed tracked-refresh or new-document receipt; no
  claim means idle.
- Consequences: provider failure remains recoverable through lease expiry, and completed work does
  not repeat on restart. The worker performs provider acquisition and current selection, but does
  not reconcile Evidence, ground Objects, restore authorization, release routes or invoke Think.
- Evidence: disposable-PostgreSQL tests execute both work kinds and prove completed replay is idle;
  the complete Google Drive regression and static architecture/type/release checks pass.

## DEC-20261027-448 — Completed lifecycle replay owns post-promotion preparation

- Status: accepted for local/provider-free C17A2g32k; effect/downstream worker deployment and live
  provider behavior remain unapproved.
- Context: promotion and obligation preparation are separate transactions. A process that stops
  after selecting the staged successor but before preparation leaves no work for the effect worker.
- Decision: wrap the existing one-action worker with a coordinator that checks the durable journal.
  When and only when a successor-dependent plan is complete, replay deterministic stage-backed
  promotion and idempotently prepare work from the completed typed results and trusted policy.
- Consequences: restart closes the gap without repeating a provider document read or storing a
  second promotion authority. Incomplete and restriction-only plans produce no post-promotion
  work. Reconciliation, grounding, authorization restoration, routes and Think remain separate.
- Evidence: a disposable-PostgreSQL test stops after action completion/promotion with no work row,
  then proves coordinator replay creates exactly one policy-bound tracked-refresh obligation.

## DEC-20261027-449 — Source authority revision is frozen before downstream reconciliation

- Status: accepted for local/provider-free C17A2g32l; reconciliation/authorization composition,
  deployment and live provider behavior remain unapproved.
- Context: the grounding bridge and later access evaluator require one positive source-authority
  revision. A newly visible document receipt does not contain that revision, and supplying it only
  when reconciliation retries could change durable access meaning.
- Decision: accept the trusted revision at post-promotion preparation, store it as part of work
  identity and carry it through claims and typed completions. A changed replay collides. Additive
  nullable upgrade state is never inferred by active consumers.
- Consequences: the future reconciliation worker needs no caller-selected revision and can bind its
  guarded work to the same value on every retry. Existing provider selection, Evidence, readiness,
  authorization and Think behavior remain unchanged.
- Evidence: both effect kinds preserve the version across preparation, recovery and completion; a
  changed replay rejects, and migration, release, complete Drive and static checks pass.

## DEC-20261027-450 — Reconcile the durable completed set before asynchronous grounding

- Status: accepted for local/provider-free C17A2g32m; grounding/authorization worker composition,
  deployment and live provider behavior remain unapproved.
- Context: acquisition results are durable and bounded per plan, while exact grounding completes
  asynchronously. Combining reconciliation with positive authorization would either fail normal
  pending work or require an unsafe exception-driven readiness bypass.
- Decision: replay completed results in action order through the existing tracked/new-document
  reconciliation services. Derive each command ID from trusted installation identity, action
  sequence and exact result digest, and take source-authority revision only from durable completion.
- Consequences: crash replay is idempotent without a second cursor/table. Canonical Evidence and
  guarded grounding work may be written, but authorization remains false, readiness remains
  `PENDING_GROUNDING` and Think can claim nothing until separate grounding/authorization phases.
- Evidence: disposable-PostgreSQL tests cover both result kinds, exact replay, frozen-version use,
  pending readiness and empty Think claims; the complete Drive and static gates pass.

## DEC-20261027-451 — Grounding pending is a typed read outcome, not authorization failure control flow

- Status: accepted for local/provider-free C17A2g32n; authorization worker composition, deployment
  and live provider behavior remain unapproved.
- Context: asynchronous grounding makes pending the normal state. Calling the mutating authorizer
  and parsing its exception would conflate normal waiting with stale lineage or security failure.
- Decision: expose a read-only completeness check from the existing authorization core and both
  Drive wrappers. Derive tenant identity from the validated reconciliation receipt and require the
  exact full work-ID set to be complete-pending-authorization or already ready.
- Consequences: a later worker can return pending without side effects and invoke the unchanged
  fail-closed authorizer only when eligible. The final authorizer still rechecks current selection,
  projection, grounding and authority under its existing locks.
- Evidence: both tracked and new-document tests prove false before grounding, true after exact
  grounding and unchanged successful/fail-closed authorization; the complete Drive suite passes.

## DEC-20261027-452 — Post-promotion authorization observes grounding but never executes it

- Status: accepted for local/provider-free C17A2g32o; deployed composition and live provider
  behavior remain unapproved.
- Context: durable completions can be reconciled before the asynchronous shared grounding worker
  finishes. Normal pending work must not fail a coordinator loop or bypass the exact grounding and
  current-authority checks already owned by the existing services.
- Decision: replay deterministic reconciliation on each invocation, require its ordered work
  identities to match the durable completed set, and return a typed `pending_grounding` result for
  incomplete items without invoking positive authorization. For complete items only, delegate to
  the existing tracked-refresh or new-document authorizer using the source-authority revision
  frozen in the completion.
- Consequences: independently complete documents can become authorized while other actions remain
  pending, and exact replay is idempotent. The worker performs no provider I/O, no grounding and no
  direct Think claim; stale selection, authority and access failures still fail closed in the
  existing authorizer.
- Evidence: provider-free tracked/new-document tests prove pending has no positive access effect,
  post-grounding authorization, exact replay and preservation of authority versions 3 and 7; all
  131 Drive tests and repository static gates pass.

## DEC-20261027-453 — Lifecycle restriction and restoration use distinct authority revisions

- Status: accepted for local/provider-free C17A2g32p; deployed scheduling and live provider
  behavior remain unapproved.
- Context: the first full local ordering proof showed that the lifecycle coordinator passed one
  revision to both file-scope revocation and later restoration. C8 correctly rejects different
  access states at one revision, so the composed path could ground successfully and then fail with
  an authority-version conflict.
- Decision: require separately named lifecycle and post-promotion authority revisions at the
  coordinator boundary, and require the restoration revision to be strictly later before executing
  any lifecycle action. Freeze only the later revision into post-promotion work. A bounded local
  runner may order one action, one effect, reconciliation, one shared grounding batch and
  authorization per invocation; it is not a deployed drain loop.
- Consequences: callers must obtain both trusted revisions rather than relying on arithmetic
  inference. The existing C8 monotonic head rules remain unchanged, replay is idempotent, and the
  shared grounding worker and C8 evaluator remain the only grounding/readiness authorities.
- Evidence: the same-version regression fails before mutation; the real tracked-refresh path moves
  from revision-2 revoked to revision-3 allowed and replays with idle lifecycle/effect and no second
  grounding batch. All 132 Drive tests and repository static gates pass.

## DEC-20261028-454 — Drive content coverage precedes MIME-specific acquisition

- Status: accepted for local/provider-free C17A3a; Sheets/PDF semantics and live Google behavior
  remain unqualified.
- Context: the proven Drive crawl inventories arbitrary MIME types, while the executable content
  path admits only Google Docs. Without a separate complete classification, a successful root run
  can be mistaken for complete semantic coverage even when Sheets, PDFs or unknown files were not
  interpreted.
- Decision: deterministically classify every member of the exact root inventory before content
  acquisition. Keep folders and shortcuts control-only, select structured APIs for Docs/Sheets,
  select blob download for PDFs/text and retain every unknown MIME as an explicit unsupported
  manifest plus aggregate count. Classification makes no content, entitlement or Evidence claim.
- Consequences: later content handlers share one source-grounded dispatch boundary, while existing
  Docs bytes and lifecycle remain unchanged. Unknown formats are measurable rather than silently
  skipped; adding a supported family requires a versioned handler and qualification, not a generic
  permissive fallback.
- Evidence: ten deterministic contract tests cover every admitted family, replay and unsupported
  reporting; complete Drive and static gates remain the closeout authority.

## DEC-20261028-455 — Sheets preserve coordinates, displayed values and formulas

- Status: accepted for local/provider-free C17A3b; custody, canonical projection and live Google
  behavior remain unqualified.
- Context: flattening a workbook to prose loses sheet/range identity and can make displayed values
  disagree with the formulas that produced them. Compacting sparse rows also invents false cell
  coordinates.
- Decision: normalize one bounded structured Sheets response into ordered workbook/sheet headings
  and table blocks. Preserve exact A1 ranges, provider sheet IDs, displayed values and formula
  provenance, plus locale/timezone. Reject overlap, duplicate index, identity mismatch, unformatted
  semantic cells and configured bounds rather than silently dropping data.
- Consequences: generic document sectioning can later consume stable table blocks while numerical
  answers retain source coordinates. The semantic core performs no HTTP, custody, access or
  Evidence action and therefore cannot be mistaken for an authorized source read.
- Evidence: five provider-free tests cover deterministic replay, Unicode, ordering, formulas,
  sparse coordinates, identity/index errors and cell/character bounds.

## DEC-20261028-456 — PDF interpretation is bounded and non-authoritative

- Status: accepted for local/provider-free C17A3c; blob custody, OCR and live behavior remain open.
- Decision: use pinned `pypdf` page extraction with hard byte/page/character ceilings. Emit typed
  encrypted, malformed, OCR-required and limit-exceeded outcomes; only parsed page text may later
  enter canonical document normalization after separate custody and permission proof.
- Evidence: deterministic synthetic PDF tests cover extracted text and parked outcomes.

## DEC-20261028-457 — Mixed Drive content retains source-native acquisition bytes

- Status: accepted for local/provider-free C17A3d; permission, canonical and live Google behavior
  remain unqualified.
- Context: Sheets have structured provider semantics that disappear in CSV export, while PDFs and
  text files already have source bytes. Treating both as one export mechanism would either discard
  Sheet formulas/coordinates or invent a needless transformed blob for native files.
- Decision: dispatch only from the exact custodied root inventory. Acquire Sheets through the
  structured API and PDFs/text through bounded media download; surround either response with equal
  strict Drive metadata, bind its inventory/MIME classification and custody the exact three raw
  responses using the existing object/broker ports. Unsupported/control-only families fail before
  content HTTP.
- Consequences: the previously proven pure Sheet/PDF interpreters can consume exact replayed bytes
  in later gates without a second acquisition authority. Docs remain on their existing contract.
  Permission fencing and canonical projection are still mandatory before any mixed content can be
  authorized or routed to Think.
- Evidence: provider-free Sheet/PDF reads replay byte-for-byte, altered objects and classification
  substitutions fail closed, and existing Docs/Drive regressions remain green.

## DEC-20261028-458 — Every Drive file has one discriminated durable current head

- Status: accepted for local/provider-free C17A3j; mixed lifecycle and live behavior remain open.
- Context: a separate mixed-content state table would permit a file to have independent Docs and
  mixed current heads, while the existing state payload already stores versioned JSON and opaque
  content/permission digests under one per-file compare-and-swap head.
- Decision: preserve the existing durable state tables and historical migration. Add a versioned
  mixed-file selection payload that binds exact root, file-content, file-permission and policy
  lineage. Parse by exact schema discriminator: Docs-only readers return not-applicable for a mixed
  payload and mixed-only readers do the converse; unknown or tampered payloads fail closed.
- Consequences: all supported Drive content has one definition of current state without a new
  migration or dual-read compatibility path. Legacy `document_receipt_digest` column naming is
  deliberately preserved as an opaque storage detail; renaming it has no current semantic value.
- Evidence: disposable PostgreSQL proves both selection kinds, idempotent replay, predecessor
  conflict, generation mismatch and payload tamper behavior.

## DEC-20261029-459 — Mixed-content acquisition parks semantic limits without selecting them

- Status: accepted for local/provider-free C17A3m; durable worker composition and live Google
  behavior remain open.
- Context: permission-fenced bytes can be durably valid while their semantic interpreter reports
  OCR-required, encrypted, malformed, empty or configured-limit outcomes. Treating that condition
  as a transient exception causes endless provider retries; selecting it fabricates usable content.
- Decision: one current-file acquisition core dispatches by the exact root-inventory manifest.
  Successful Docs or mixed normalization may advance the sole current head. A non-successful mixed
  normalization returns a versioned parked result containing the exact normalization, file custody
  and permission custody, with no selection or Evidence.
- Consequences: later durable workers can terminalize and measure semantic limits without losing
  source evidence or repeatedly reading the provider. OCR remains a separately authorized future
  transformer and cannot silently upgrade a parked item.
- Evidence: provider-free Docs and Sheet dispatch traverse exact current-root checks, custody and
  current-state selection; existing bounded PDF/mixed tests prove every parked classification.

## DEC-20261029-460 — Persist one promotion-bound file outcome and retain legacy reads only

- Status: accepted and cleanup-complete through local/provider-free C17A3q; live Google behavior
  remains open.
- Context: the shared acquisition can select usable Docs/Sheet/PDF/text or terminally park unusable
  mixed content, but the durable work store previously accepted only two Docs-specific result
  contracts. Replacing those readers immediately would make retained completed rows unreadable;
  leaving them indefinitely writable would preserve two executable architectures.
- Decision: wrap the exact acquisition in one result bound to the durable plan, action, file, input
  and promotion identities. Persist and replay that full typed payload in the existing work table.
  Preserve exact legacy parsing for historical rows. Temporarily accept legacy completions only
  until C17A3o migrates the sole active worker; at that gate, reject new legacy writes while keeping
  historical reads.
- Consequences: selected and parked outcomes can survive process loss without repeating provider
  I/O, no migration or second queue is required, and retained evidence stays readable. C17A3n does
  not yet change active worker execution or downstream reconciliation.
- Cleanup evidence: C17A3q makes the shared current-file worker the sole active producer, removes
  legacy types from `complete`/`_validate_result` acceptance and retains them only in completed-row
  parsing and historical consumers. A repository-wide producer search finds no active legacy
  completion call.
- Evidence: disposable-PostgreSQL completion/replay of the unified result, exact already-current
  crash recovery, explicit rejection of a new legacy completion and historical-row replay.

## DEC-20261029-461 — Reconcile selected current files generically and terminalize parked files

- Status: accepted and composition-complete through local/provider-free C17A3q; live Google
  behavior remains open.
- Supersedes: only DEC-20261029-460's assignment of active-producer cleanup specifically to C17A3o.
  C17A3o proved the prerequisite consumer path first; DEC-20261029-460's result architecture and
  cleanup requirement remain accepted.
- Context: a unified acquisition may contain either an exact current Docs/Sheet/PDF/text selection
  or exact custody that could not produce usable semantic structure. Dispatching by old work kind
  would keep reconciliation Docs-specific; projecting parked content would fabricate Evidence.
- Decision: for a selected unified result, lock and verify the sole current file selection and use
  the existing adaptation, canonical projector and grounding bridge. For a parked result, emit a
  typed terminal reconciliation/authorization outcome with no projection, Evidence, grounding or
  route release. Continue reading historical legacy results through their existing services.
- Consequences: selected mixed content reaches the same guarded pending-grounding boundary as Docs,
  while OCR/encrypted/malformed/empty/limit outcomes stop retrying without becoming company memory.
  No new persistence, route family or authorization authority is introduced.
- Cleanup outcome: C17A3p composed selected authorization and C17A3q migrated the active producer
  and rejected new legacy writes. Historical result readers and their exact receipts remain.
- Evidence: disposable-PostgreSQL selected reconciliation is idempotent and remains unready; parked
  reconciliation and authorization create no outbox work and invoke no positive effect.

## DEC-20261029-462 — Unified selections reuse the sole current-file authorization authority

- Status: accepted and composition-complete through local/provider-free C17A3q; live Google
  behavior remains open.
- Completes: the selected unified authorization composition left open by DEC-20261029-461; its
  generic reconciliation and parked-terminal decisions remain unchanged.
- Context: C17A3o gives Docs and mixed selections one generic reconciliation receipt, but route
  release still understood only the two historical Docs result shapes. Adding another mixed or
  post-promotion authorizer would duplicate current-state and grounding authority.
- Decision: when the generic reconciliation's full grounding set is complete, pass its exact
  selection, projection and bridge to the existing current-file authorization service using the
  frozen source-authority version from durable work. Before completeness, report
  `pending_grounding`; preserve parked as terminal and never invoke positive authorization for it.
- Consequences: Docs/Sheet/PDF/text now converge on one locked current-head and route-release rule.
  This adds no readiness writer, database state or work-kind-specific mixed branch. Historical
  results continue through their exact legacy authorizers.
- Cleanup outcome: C17A3q migrated the sole active producer to shared acquisition and unified
  completion, proved exact-current crash recovery and rejected new legacy completions under
  DEC-20261029-460.
- Evidence: disposable PostgreSQL proves pending-before-grounding, exact authorization after shared
  grounding, frozen authority-version restoration and idempotent replay for a unified selection.

## DEC-20261029-463 — Schedule supported new files and resume only an identical selected head

- Status: accepted for local/provider-free C17A3q; live Google behavior remains open.
- Context: migrating the active worker exposed two correctness gaps. The old work derivation
  admitted only newly visible Google Docs even though the shared acquisition supports Sheets, PDFs
  and text. Also, a crash after current-head selection but before work completion leaves retry with
  the durable pre-selection digest while the identical successor selection is already current.
- Decision: derive newly visible work from the exact approved content-family classifier and admit
  only Docs, Sheets, PDF and text. The shared acquisition may replace its frozen predecessor with
  the current selection digest only when the fully reconstructed selection—including root,
  custody, permission policy and observation time—is exactly equal to the current head. Any
  different head remains a compare-and-swap collision.
- Consequences: supported files no longer disappear from lifecycle scheduling, control-only and
  unsupported files remain explicit non-work, and completion crashes can resume without weakening
  concurrent-update protection. No new store, migration or alternate authority exists.
- Evidence: the content-family matrix covers supported/control/unsupported MIME types; disposable
  PostgreSQL proves a repeated acquisition with the original predecessor returns the exact same
  selection, and the bounded local lifecycle reaches guarded grounding and authorization through
  the unified result.

## DEC-20261029-464 — Fireflies coverage is principal-accessible or proven team-wide

- Status: accepted for local/provider-free FF1; live provider authority remains unqualified.
- Context: Fireflies applies different coverage to API reads and Webhooks V2. A normal token can
  query data visible to its API principal, while an ordinary webhook reports meetings that
  principal owns. Enterprise Super Admin can additionally receive team-owned meeting events and
  bypass team privacy for API reads. Calling the normal mode owner-scoped would understate API
  visibility; calling it workspace-scoped would overstate completeness.
- Decision: bind each installation to an exact expected API user and one coverage mode:
  `principal_accessible` or `enterprise_super_admin_team`. Verify the API principal before every
  bounded discovery operation. Only live proof may enable the team-wide mode, and neither mode may
  infer deletion from list absence.
- Consequences: GraphQL discovery and later webhook completeness remain honest without separate
  connector architectures. FF1 adds no persistence or compatibility alias for the discarded
  proposed `owner_scoped` name.
- Evidence: strict provider-free principal/discovery tests, the current official Fireflies User,
  Webhooks V2 and Super Admin documentation, and the scoped architecture gate.

## DEC-20261029-465 — Activate ingestion topics per implemented source stage

- Status: accepted for local/provider-free FF2; deployed and production topic policy remains open.
- Context: FF2 needs a Fireflies raw topic, but no Fireflies normalizer, control producer or DLQ
  producer exists. The previous Cartesian source/stage catalog would provision three unused topics
  merely because one raw producer was added. The disposable manifest had also not incorporated the
  already accepted Google Drive topic set, so runtime and local infrastructure had drifted.
- Decision: keep the closed topic catalog, but declare active stages per source. Existing sources
  retain all four qualified stages; FF2 activates only `fyralis.v1.raw.fireflies`. Reconcile the
  disposable manifest with the runtime catalog, including the already accepted Drive topics.
- Consequences: Kafka rejects a Fireflies normalized/control/DLQ publication until a later boundary
  actually implements that stage. The local stack provisions exactly twenty-one current topics,
  with no speculative Fireflies consumers or application roles.
- Evidence: topic-catalog and local-deployment regressions, real disposable Kafka topic creation,
  and an exact Fireflies mock-provider to MinIO/Kafka custody round trip.

## DEC-20261029-466 — Version human transcript and provider analysis independently

- Status: accepted for local/provider-free FF3; Evidence projection and live provider behavior
  remain open.
- Context: Fireflies can regenerate a summary without changing human transcript text, while a user
  can correct one transcript passage without changing unrelated passages. A single opaque meeting
  revision would rewrite too much current state and could present Fireflies analysis as speech.
- Decision: normalize one typed meeting dossier, but assign separate transcript and provider-analysis
  revision digests. Derive transcript-section identity from transcript ID plus exact sentence-index
  span, and derive its revision from the displayed/raw text, speaker and timing records in that
  span. Keep provider-generated analysis explicitly attributed and bind it to the exact transcript
  revision it summarizes. Bind the dossier to exact authority, provider-response and raw-capture
  digests without including byte formatting in semantic revision identity.
- Consequences: a summary-only change leaves transcript revisions stable; a local edit can replace
  only affected stable spans; exact custody remains auditable without making inconsequential JSON
  formatting a semantic change. FF4 must preserve these distinctions when creating Evidence.
- Evidence: deterministic long/edited/Unicode/recurring/missing-speaker tests, independent summary
  revision tests, exact-custody-versus-semantic replay tests and the public contract snapshot.

## DEC-20261029-467 — Ground stored Fireflies transcripts without inventing provider access

- Status: accepted for local/provider-free FF4; complete provider access remains an FF5 gate.
- Context: exact Meeting Object binding requires the newly stored Evidence to be visible to the
  binding principal, but FF4 has not yet qualified Fireflies privacy, sharing or team coverage.
  Tenant-wide or ordinary-user access would turn an internal grounding need into a false source
  authorization claim.
- Decision: adapt the human transcript through the shared structural-document contract and assign
  one deterministic grounding-only principal derived from trusted installation authority. Persist
  a fine-grained entitlement containing only that principal, register one typed Meeting Object by
  exact transcript ID and bind every newly inserted transcript section to it. Carry stable actor
  IDs/emails as guarded references; do not create Person Objects from display names. Keep provider
  analysis outside the human transcript revision.
- Consequences: FF4 can prove durable pending storage, replay and exact source grounding while
  ordinary company principals see nothing and no generic route/readiness work exists. FF5 must
  replace the grounding-only entitlement with a complete current provider-derived entitlement
  before any route may be released. No parallel Evidence writer or readiness authority is added.
- Evidence: pure adaptation tests, fresh disposable-pgvector projection/replay and tamper tests,
  ordinary-principal invisibility assertions, pending-only outbox assertions, architecture and
  public-contract checks.

## DEC-20261029-468 — Map exact Fireflies access values and under-grant unknown reach

- Status: accepted for local/provider-free FF5; live provider values and explicit-share shape
  remain unqualified.
- Context: Fireflies documents human-facing privacy choices, but its public GraphQL reference does
  not specify stable raw privacy values or the `shared_with` response shape. Translating labels into
  guessed wire enums or treating a public link as tenant-wide would create access the source did
  not prove.
- Decision: bind one access policy to tenant, source, connector installation, generation and exact
  authority digest. Map only configured exact provider values to typed privacy scopes and only
  exact normalized emails to one-to-one Fyralis principals. Unknown values, unresolved subjects,
  disabled installations and generation changes become unavailable. Treat public-link scope as
  mapped teammates only until a separately approved policy can represent external link holders.
  Update current document entitlements without releasing a generic Think route.
- Consequences: stored Evidence immediately hides on narrowing or lost authority without changing
  its canonical bytes. Local fixtures prove conversion semantics but cannot claim live Fireflies
  enum/share compatibility. Some legitimately authorized external link/share users may be
  temporarily under-granted; no user is over-granted from an unqualified provider fact.
- Evidence: pure access-policy/digest tests, disposable-PostgreSQL allow/replay/narrow/disconnect/
  generation tests, zero-route assertions, architecture and public contract checks.
