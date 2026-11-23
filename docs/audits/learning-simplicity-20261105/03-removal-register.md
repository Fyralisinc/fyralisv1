# Complexity removal register

Each finding names a proposed subtraction, the requirement it must preserve and the evidence needed before removal. “Evidenced” means the repeated work/ownership is observed; it does not mean the replacement has been implemented or qualified. “Conditional” requires consumer migration or a behavioral design decision. “Policy” requires comparing product meaning, not simply passing validators. IDs link into the [micro map](04-micro-map-and-gates.md).

<a id="L01"></a>

## L01 — Historical failure payloads on the normal control path

**Judgment: evidenced waste; partially repaired in current source, not promoted.** The normal question lifecycle needs current status, profile, checkpoint and a pointer to exact past failure evidence. It does not need to decode and copy every historical failure payload each time it decides whether to continue.

Current affected paths are worker `_scoped_job`, `_inspect_job`, `_resume_locked`, `_claim`, `_execute`, public `inspect_job` and the private drain controller's before/after inspection/status write. Frozen27 repeatedly loads a large `recovery_history`; retained measurements show approximately79MB stored history and approximately157MB decoded/constructed output in the inspected shape. SQL history-concatenation timing does not measure UPDATE/WAL cost, which remains unknown.

**Subtract:** full-history reads/copies from routine control and routine checkpoint continuation. Keep one compact control projection and exact immutable failure records. Public explicit operator inspection can still load full history. Current source already excludes history for internal control and avoids archiving an ordinary pause as another failure; do not implement that again. The private controller still needs a compact native interface rather than repeated full inspection.

**Preserve/gate:** exact historical bytes and failure identity, current result/profile/principal, ordinary continuation without a growing failure archive, explicit failed-run recovery appending the original failure exactly, public inspection and cold replay. The source candidate's existing matched full-host gate did not establish speedup and remains failed; this finding does not override it. No pruning of old ledgers or receipts is proposed.

<a id="L02"></a>

## L02 — Multiple active research execution protocols

**Judgment: conditional high-value consolidation.** `run_pass_with_tools` is the ordinary worker route, but frontier-once, individual seed, standalone tool seed and batch protocols retain different model APIs, stage decoders, repair paths and consumers. This expands the number of lifecycle combinations that can drift.

**Subtract:** alternative current writers/protocols after routing their actual callers through the one native question lifecycle. Keep small explicit compatibility adapters or historical readers where needed, with a named retirement gate. Do not add an automatic fallback from native failure to an older route.

**Exact surface:** `ScientificLearningModel`, `LearningPassModel`, `LearningConversationModel`, `LearningBatchModel`; `run_frontier_once`, `run_next_seed`, `run_next_seed_with_tools`, `run_seed_batch`, `_run_native_question`, batched attempt/ACK methods, old provider hypothesis/batch methods. `run_next_seed_with_tools` has no non-test basename call candidate in this scan, but that alone is not dead-code proof. Evaluation/company-year/assay consumers still call other routes. Worker, capability-inquiry and optional workflow-teaching paths call the whole-pass route.

**Preserve/gate:** migrate each production/evaluation/assay consumer and substantive assertion, prove discovery → issuance → normal correction → accepted effect → continuation → saved replay through the replacement. Preserve old receipt decoding. The elimination unit is a reachable protocol, not a file chosen by age.

<a id="L03"></a>

## L03 — Several owners of current question and completion

**Judgment: evidenced ownership overlap; replacement conditional.** The loop prepares native closures; the provider tracks prepared/preview/current question and phase; MCP tracks current dispatch/delivery; the worker interprets aggregate results. These layers legitimately adapt execution, but jointly interpreting progress creates a broad state product.

**Subtract:** independent interpretations of native question state in adapters. The existing native loop should own the resumable question and return typed current status/next allowed commands; provider owns the physical conversation, MCP owns transport validation/delivery. An adapter may cache an exact issued projection, but should not decide durable completion.

**Exact surface:** `NativeLearningQuestion`, `_prepare_native_question`, `run_pass_with_tools` closures, `CodexCliProvider.run_learning_pass_with_tools`, `_register_learning_pass`, worker `_run_learning_pass`. Current large functions are evidence of concentrated responsibility, not proof every line is unnecessary.

**Preserve/gate:** same issued initial/current digests, exact pass membership, allowed phase correction, successful publication/submission, duplicate ACK/readback and checkpoint restart with adapters recreated. A file split without reducing duplicated state/decisions does not close this finding. Do not introduce another coordinator above all existing ones.

<a id="L04"></a>

## L04 — Aggregate result copies as if they were authoritative facts

**Judgment: conditional storage/control simplification.** Jobs contain nested pass results; passes summarize siblings; seeds summarize transitions; attempts and publications already retain accepted facts. Full contexts and prior prefixes are also embedded in dependent receipts. Several copies help debugging, but every new persisted copy creates another digest, replay and migration obligation.

**Subtract:** redundant mutable summaries and repeated payload copies where an exact immutable reference plus derived projection meets the existing contract. Give each fact one owner. Keep separate facts for cohort, work coverage, question disposition, publication, physical process and usage.

**Exact surface:** worker job `result`/`recovery_history`; `learning_passes.outcome`/checkpoint history; `learning_seeds.outcome`/pending transition; `runs`/`attempts`; capability publication request/context/records/conversation prefix; sealed Learning input. Audit these by fact and use, not by similar field names.

**Preserve/gate:** future versioned reference contract, exact current replay and old historical readers, body-tamper detection, failure after commit/readback and cross-process resume. This is not a recommendation to delete journals or collapse all statuses into `done`. Migration/backfill is not authorized by this audit.

<a id="L05"></a>

## L05 — Repeated complete dependency reconstruction at every small read

**Judgment: evidenced repeated work; preserve authority semantics.** Two retained native context shapes traverse96–97 distinct prior contexts,172–178 visits,362–374 edges, and47source locators. Warm authorization takes approximately5.85–6.12s and362–364SQL calls in those shapes; cold approximately12s. The operation repeats at multiple material boundaries.

**Subtract:** repeated discovery/decoding of the same immutable dependency structure and repeated independent work inside one fresh authorization operation. Reuse a content-bound dependency plan, collect the exact required union once and run fresh current checks for that union. Current source already batches snapshot/membership work inside a source-page batch; that narrower patch does not eliminate the dependency graph.

**Exact surface:** `_authorize_learning_contexts`, `_batch_learning_inputs`, `_authorize_capability_basis`, source-context/page authorization; capability `authorization_boundary`, `_prime_receipt_stamps`, `_verified_receipt`, `_get`, `authorize_views`; retrieval `reauthorize_source_pages`. Receipt fingerprints currently include wide saved input bodies.

**Preserve/gate:** withdrawal between pages and before effect/readback, uncited-but-influencing input withdrawal, exact snapshot/principal, mutation of saved receipt bodies, failed transaction/rollback, nested dependencies and cold replay. Plan caching cannot become permission caching. Changing full-input authority to cited-only authority is a separate product/security decision, not this optimization. Dependency depth and the whole-operation work count must be tested on actual retained scale.

**Deeper design boundary:** capability original-input dependencies can include previous observed questions/discovery in the same conversation prefix. If that material influenced the model, the dependency is not removable paperwork. A structurally smaller design could restrict what earlier context enters a new question, then seal that genuinely smaller exact input. That trades cross-question reuse against isolation and may increase new preparation/contact cost. It needs a matched semantic/authority comparison; the audit does not recommend dropping old prefix dependencies while leaving the same model-visible information flow.

<a id="L06"></a>

## L06 — Exact source identity mixed with discovery/compatibility resolution

**Judgment: evidenced query cost; conditional equivalent route.** One sampled exact-source query scans28,935Evidence rows to return one and removes28,934; the family repeats47times per graph. Its aggregate is roughly0.93–1.15s in the inspected warm graphs. This is a repeated access-pattern problem, not proof that all latency is PostgreSQL or all locators use the same plan.

**Subtract:** broad alias/discovery work after the host already has a canonical exact identity, where equivalent access can be proved. Use a clear exact-resolution route and the smallest evidenced index/query correction; retain compatibility discovery at the boundary that actually needs it.

**Exact surface:** retrieval `_resolve_source_read`, exact-source helpers, `_prepare_read`, snapshot/scope checks, source/page reauthorization and locator normalization. Document body, comment, revision and section variants are distinct supported inputs.

**Preserve/gate:** equivalent bodies/metadata/access decisions for exact and compatible aliases, missing/withdrawn revisions, comments/sections, current membership, cutoff, page continuation and independent replay. Examine actual query plans before proposing a migration. No schema/index is changed in this audit.

<a id="L07"></a>

## L07 — Model-managed material assembly and repeated restoration

**Judgment: evidenced protocol burden; semantic parity conditional.** `LearningMaterialDelivery` maintains a presentation index, source counters, complete-entry cache and Goal/capability delivery state. Material pages express replace/merge/append/reuse fields. Saved traces contain70explicit restores and32exact repeated material-field pages within contacts. Some repetitions can be necessary; their semantic redundancy has not been adjudicated individually.

**Subtract:** model responsibility for reconstructing a generic host context transport. Let the host assemble the question's current view, expose a concise useful brief with explicit omissions and give direct complete-record reads where needed. Reuse already delivered complete bodies without pretending they are new reads or new permission.

**Exact surface:** `material_context`, `material_entries`, `read_material`, `fit_material_page`, `LearningMaterialDelivery.context/read/checkpoint_delivery`, provider prepared/preview state, MCP material continuations. Source count/field cursors should be host bookkeeping, not research instructions.

**Preserve/gate:** no statement clipping disguised as complete evidence, explicit omitted-history/body flags, exact eligible reference set, selected support versus mere reading, failed-delivery rollback, restored context after a new conversation and source withdrawal. All model/byte/token limits remain. A shorter brief needs matched semantic evaluation, not just smaller JSON. The existing max-six record read batching is already used heavily; “batch more” alone is not a new solution.

**Critical-path implication:** the sampled successful contacts average17.75tool pairs, with a mean7.78s pre-tool gap. Those gaps contain model/transport/unmeasured execution, not just database time. Removing a needless model-mediated restore or bookkeeping turn could avoid both its callback work and its next conversational gap. That is a hypothesis for a complete-operation test, not permission to label every gap wasted reasoning or claim a speedup from fewer calls alone.

<a id="L08"></a>

## L08 — Eligibility/version bookkeeping left to semantic submission

**Judgment: evidenced correction cost; partly already host-owned.** Nine sampled rejected submissions include five retained-capability review reference errors, one nested review/coverage error, one owner reference correction and two terminal admission rejections. Three contacts attempted cap-review corrections near the end and later checkpointed a final submission at zero work time.

**Subtract:** choices the host already knows are illegal, and model reconstruction of exact reference/version pairs. Issue only current legal choices for the requested disposition, and retain host-bound deterministic IDs/targets. Keep the model's semantic choice of whether a record is relevant and whether a change is justified.

**Exact surface:** `learning_effect_schema`, `learning_effect_phase_issues`, `decode_learning_effect`, `learning_publication_review_schema`, handle C choices, native `publication_review`, capability-read eligibility and publication handoff. Post-publication review is already host-bound; request target and selected-support identity plumbing are already host-owned. Discovery ordinals are already host-assigned.

**Preserve/gate:** mistaken handle → actionable feedback → explicit corrected eligible selection → successful publication/final submission; ineligible/stale/foreign choices still refuse. No auto-retain-all shortcut. An eligible offered record is not automatically semantically suitable.

<a id="L09"></a>

## L09 — Full semantic payload resubmission for a small correction

**Judgment: conditional simplification.** Reference repair freezes semantic content while requesting a narrow edit, yet whole-response reconstruction, normalization and stage decoding remain reachable. That forces both model and host to preserve unrelated fields across another round trip.

**Subtract:** full-payload repetition for a host-retained, explicitly correctable draft where only a named reference/field changed. Reuse existing attempt identity and correction budget; apply an explicit edit to the exact draft version and validate the final complete consumer contract. Do not invent a generic patch language unless the actual mistake requires it.

**Exact surface:** `LearningReferenceRepairRequest`/validation, `_prepare_hypothesis_repair`, `_resume_hypothesis_repair`, inquiry review/basis repair, provider decoders and rejected-response paths. Separate current native field feedback from legacy repair routes before removing either.

**Preserve/gate:** semantic text frozen for reference-only repair, explicit semantic revision where permitted, stale-draft/CAS rejection, all relevant phase feedback, bounded budget, successful native correction and persistence/replay. An ambiguous committed effect cannot be converted into an editable draft to permit retry.

<a id="L10"></a>

## L10 — Ordinary publication split across several finalization handoffs

**Judgment: conditional architectural change, not a safe deletion today.** Capability publication, research response acknowledgment, State/inquiry transition and seed/pass completion occur at distinct durable boundaries. This enables independent partial value and recovery, but multiplies intermediate combinations.

**Subtract:** avoidable intermediate handoffs for an ordinary planned final outcome. Prefer one native finalization command over multiple model commands, with an explicit partial-save path only when a capability is independently worth committing before the question settles. Whether the underlying writes can share a transaction must be established from actual connection/transaction ownership; a wrapper around separate transactions is not atomic.

**Exact surface:** native `publish_capabilities`/`submit` closures; capability `publish/_publish`; `submit_question`, `_apply_final_output`, `_finish_transition`, inquiry `apply_effects`, `_complete_seed`, `_finish_native_pass`.

**Preserve/gate:** accepted result and domain completeness, independent capability publication without scientific completion, atomicity where claimed, known-commit/readback failure, idempotency/CAS, explicit partial checkpoint and zero-provider saved recovery. Historical partial publications must still replay. Do not remove publication-before-research support just to reduce a tool count.

<a id="L11"></a>

## L11 — Work items, domain unknowns and human requests tangled together

**Judgment: conditional concept-boundary simplification.** A seed is a research work item; an Inquiry is a durable consequential unknown; a capability request is a controlled human interaction. They can refer to the same topic but are not the same fact. Lookup, activation, equivalence, attribution and settlement have accumulated adapters.

**Subtract:** mandatory conversions and copied meaning between these concepts when the workflow only needs one of them. Reuse the existing Inquiry identity when semantically equivalent; let ephemeral research finish without opening a durable unknown. Carry an exact reference across adapters rather than another independently mutable question text where possible.

**Exact surface:** seed resume fields and inquiry normalization, `investigations.py` activation/read/open/settle, `inquiry_lookup.py`, `inquiry_view.py`, targeted capability frontier, `CapabilityInquiryService`, capability-request work events.

**Preserve/gate:** inquiry novelty/reuse and correct resolution need, attributed answers, open-question visibility and stale-result behavior, publication of useful knowledge, and human-send authority. Do not collapse equivalence into normalized string equality or treat a model-selected recipient as approval to message them.

<a id="L12"></a>

## L12 — Scientific assessment formalism beyond the particular claim

**Judgment: product-policy question, not established redundant code.** The system requires comparison cases, exact observed clauses, separation/contribution reasoning and falsification roles for scientific claims. These protect against unsupported generalization but can impose structural work unrelated to a narrowly attributed operating account.

**Possible subtraction:** claim-relative assessment rather than every record having the same form. Keep a bounded operational description distinct from a generalized explanatory claim; require stronger comparison only when the claim actually asserts it. Current descriptive capability and flat local-inquiry branches already implement some of this separation. Do not propose their removal as an unimplemented fix.

**Exact surface:** `LearningAssessment`, case/observation validators, `validate_learning_assessment`, `LearningHypothesisOutput.decision_shape`, basis/admission validation, native local inquiry adaptation, capability semantic contracts.

**Preserve/gate:** full meaning/support/contrary evidence/uncertainty and lifecycle comparison on the same primary sources, including cases where formal counting passes but entailment fails. A product decision and semantic evaluation must precede weakening admission. Neither exact quotes nor two declared case sets prove independence; deleting those fields does not solve that problem either.

<a id="L13"></a>

## L13 — One policy represented by prompt rewrites, schemas and decoder branches

**Judgment: evidenced maintenance complexity; consolidation conditional.** Canonical instructions, native effect instructions, phase-specific schema, generic MCP schema, decode transformations and canonical admission all represent related policy. Some differences intentionally reflect phase or transport; string replacement to derive instructions is especially difficult to audit.

**Subtract:** duplicated current policy text and obsolete current branches. Define one current native contract at the existing wire boundary, with named host transformations and typed consumer validation. Keep canonical domain checks independent; keep frozen historical prompt bytes with their runs.

**Exact surface:** `learning_hypothesis_instructions`, discovery prompt/renderers, `learning_effect_instructions`, schema functions, `learning_hypothesis_stage`, provider schema/decoder and MCP registration. The registered generic eleven-tool surface has328leaf schema alternatives; this is not328simultaneous model duties.

**Preserve/gate:** every reachable phase emits a consumer-valid schema and feedback; correction, capability publication, local settlement, no-candidate and terminal empty object all complete normally. Native and generic transport mismatches must fail before spending in a live runner. A generated schema is not by itself semantic policy proof.

<a id="L14"></a>

## L14 — Standalone Learning and shared Goal timing mixed deep inside provider logic

**Judgment: conditional adapter separation.** Standalone research, targeted capability need and shared Goal/Learning reasoning use overlapping machinery with different phase ownership and handoff contracts. Keeping those branches deep in the same physical provider makes deadline/accounting changes affect more combinations.

**Subtract:** branch-specific Goal orchestration from the common research kernel. Keep one research lifecycle and explicit adapters for independent versus Goal-owned contact/phase timing. Retire a combined path only after its actual consumers migrate, not because it is less visible in the Alpen backlog.

**Exact surface:** provider `run_learning_pass_with_tools` and its local phase/deadline callbacks, `LearningPhaseControl`, `app/goal_reasoning.py`, `app/preparation.py`, `LearningRunInput` sealing/authorization and Goal readers.

**Preserve/gate:** standalone216swork+24sterminal within240s, shared Goal phase/budget semantics, known usage, pending/completed distinction, deferred Goal handoff, successful Goal assessment/Next and saved replay. No deadline expansion or new scheduling policy is implied.

<a id="L15"></a>

## L15 — Private operational helpers becoming a parallel recovery architecture

**Judgment: evidenced operational complexity; retirement conditional.** Versioned private controllers, shape-specific preflights/ACK helpers, runtime manifests, current JSON summaries and promotion records accumulated because many failures needed independent containment. They are essential historical evidence but unsuitable as the permanent owner of research transitions.

**Subtract:** future active recovery logic duplicated outside the native worker once the equivalent scoped transition is a first-class native operation. Keep versioned receipts, retired drivers and source gates read-only. Maintain one unambiguous current entry/status pointer, not several contradictory “current” descriptions.

**Exact surface:** private `drain_learning_v27.py`, status/finished/startup receipts, shape-specific preflight/ACK scripts; native worker `inspect_job/resume_failed` and loop `preflight_pass/recovery_blockers`. Applied historical ACKs must not become general-purpose retry commands.

**Preserve/gate:** source-bound gate before allowance/provider, exact prior ledgers, no duplicate controller/lease, explicit original profile/snapshot, unknown/fault refusal, failed-recovery history, no ambiguous effect repeat. The current capacity hold is not a clean frontier boundary. Native product recovery must handle only explicitly proved safe shapes before a helper is retired.

<a id="L16"></a>

## L16 — Proof surface partly measures yesterday's execution route

**Judgment: evidenced verification mismatch; do not relax a failing gate.** The committed13call before/candidate/control proof used a fixed saved operation, not the normal `run_once` checkpoint path that benefits from the history change. It completed correctly but candidate40.557s was slower than control39.778s; no reliable speedup qualified. Repeating it until green would be invalid.

**Subtract:** duplicate/historical qualification runners from current dispatch after their behavior has a named replacement; replace hardcoded old-stage identities in the current runner deliberately. Add the smallest matched ordinary-continuation operation to measure the changed boundary, while retaining publication/correction/replay coverage where affected. Do not remove a substantive guarantee simply because it prevents promotion.

**Exact surface:** complete-host qualification scripts/Makefile, source-pin verifiers, private runner gates, consolidation guarantee manifest and repair proof adapters. Keep provider-free mechanics, live semantics, latency and sustained operation separate.

**Preserve/gate:** stale/foreign/missing/failed source proof blocks before spending; exact workload and basis parity; producer/consumer corrections and full saves; work-count and cold/warm limits stated. Existing failed receipts remain immutable. Audit scripts or instructions do not constitute promotion authority.

<a id="L17"></a>

## L17 — Too much preparation before proving temporal/phase eligibility

**Judgment: one evidenced late rejection; general reduction conditional.** A sampled terminal State rejection involved a frozen cutoff10393 and15of27involved Objects with90later observed versions. The guard correctly rejected the shape. Some review eligibility mistakes also reach late submission.

**Subtract:** expensive preparation or model work for a proposal whose impossibility is already deterministically known at issuance. Make known phase/target/cutoff constraints visible and enforce eligible choices early. Do not pre-decide whether a semantically valid claim exists or silently alter its data boundary.

**Exact surface:** frontier/context preparation, `_owners_and_active`, dynamic effect schema, current target/capability review eligibility and final `_learned_basis_rejection`/State admission.

**Preserve/gate:** same final authority and temporal result, useful alternative/no-candidate/inquiry branch when allowed, and changed-source invalidation. The analysis has not proved that this specific terminal rejection was preventable from initial context, nor that all newer-State shapes must fail. Early eligibility needs its own exact failing/passing fixtures before implementation.

<a id="L18"></a>

## L18 — Confusing adjacent inactive machinery with active Learning complexity

**Judgment: keep separated; no deletion recommendation without consumers.** Generic `BudgetedModelAdapter`, optional Work teaching, capability human-request workflows and full Ask/Goal internals are adjacent to Learning but not all on the active backlog path. Removing them indiscriminately could delete product behavior without improving this latency.

**Subtract:** coupling and imports that force the native research kernel to understand optional orchestration, where concrete call tracing proves that coupling. Keep adapters at their product boundary. If a public route is truly retired, migrate its consumers/assertions before deletion.

**Exact surface:** `model_budget.py` versus active `ConversationBudget/AskCalls`, `workflow_learning.py`, `capability_requests.py`, alternate roots and evaluation consumers.

**Preserve/gate:** current composition and each active adjacent product flow. No claim of double charging, “unused” code or speed benefit is supported merely by two budget classes or Work being off. This negative finding prevents a broad cleanup from becoming another architectural detour.

## Priority and decision boundary

| Order | Work worth designing first | Why | Do not bundle into it |
| --- | --- | --- | --- |
| 1 | L01, compact native control and normal checkpoint projection | Already observed waste; narrow ownership-preserving boundary | Receipt pruning, ledger reconciliation or failed-gate promotion. |
| 2 | L08/L13, one current phase contract and legal issued choices | Observed correction turns; reduces protocol failure opportunities | Automatic semantic endorsement or weaker admission. |
| 3 | L05/L06, exact dependency/read work | Measured repeated database/graph work | Session permission cache or silent cited-only authority. |
| 4 | L02/L03/L07, one question lifecycle and simpler delivery | Largest structural reduction; callers and material semantics need migration | Generic new framework, file-splitting-only cleanup or unproved smaller context. |
| 5 | L04/L09/L10/L11/L14/L15/L16, staged storage/adapter/finalization cleanup | Valuable after one authoritative lifecycle is proved | Big-bang table rewrite or deleting failure history. |
| Product decision | L12; bounded L17 eligibility design | Changes or sharpens semantic contract | Calling a policy change a harmless optimization. |

No percentage latency target or deletion count is asserted. The observed average contact has substantial CLI time outside measured tool spans; removing database/protocol work alone cannot honestly be claimed to remove all of that remainder.
