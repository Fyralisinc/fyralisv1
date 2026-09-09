# State question granularity and qualification preservation

Proposed implementation and qualification plan — 2026-09-09.

Status: implementation authorized by the user's 2026-09-09 “go for it.” Execute the core and qualification gates in order; conditional restructuring remains deferred. Passing a gate requires new receipts.

2026-09-09 implementation checkpoint: the core and independent runtime repairs are present in the
demo worktree. Focused mechanical checks pass, but the semantic isolation/legacy-continuity and
consumer proof gates are not all closed. No integrated company rerun has started. After the user
questioned the elapsed time, this round was bounded to settling the current checks and reporting
the exact remaining limitations. See `docs/reports/state-question-continuity-repair-20260909.md`;
the original plan and conditional promotion criteria below remain the reference.

## 1. Objective and evidence boundary

Make Fyralis choose appropriately scoped State questions from company sources, route later information to the right questions, and preserve the qualifications that remain relevant when an answer changes. Then prove that question answering and State-based Learning can consume the resulting representation.

The confirmed failure is in the Rook demo worktree, `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-rook-demo-stage`, branch `codex/rook-demo-known-identities`. At inspection, its HEAD and local main both resolve to `4eded8255397e51eeb45d9a50bb3e15d84c701cf`; the demo has substantial uncommitted repairs and artifacts. HEAD equality is therefore not runtime equality. Freeze the actual source tree, configuration, provider protocol, inputs, and test artifacts before qualification. Do not reset, overwrite, or merge the dirty demo tree indiscriminately.

The completed run is `artifacts/evaluation/rook-v4-format-recovery-v1/live-1713e4281201`: 78 records through July 17 and 13 scheduled questions. It is not the full 238-record, two-month company story. Automatic identity discovery remains excluded; identity inputs must not supply State questions, staffing conclusions, or expected answers.

The frozen physical-060 request already required one independently changing question per entry and retention of qualifications. Anchor's `july_delivery_roles` nonetheless combined delivery ownership, review responsibility, and temporary pairing. Version 3 lost August 7, which version 2 had retained as a proposed pairing limit. Q009 also omitted that limit despite source visibility.

The core hypothesis is that clearer question formation and routing will reduce unnecessary rewriting. This is a hypothesis to test, not a deterministic semantic guarantee. The July 16 source also changes the pairing's reported status, so a properly separated pairing answer must still be revised without discarding or strengthening its proposed duration.

## 2. Contract to implement

One State entry answers one coherent, enduring question about an existing Object. Separate distinct responsibilities or situations; retain a claim's scope, temporal qualifications, conditions, attribution, and uncertainty with that claim.

Use the existing `dimension` field as a specific natural-language question or equivalent precise label. Do not add a separate question registry, fixed company ontology, mandatory claim tuples, or another Object for each question. Existing entry handles remain the stable identity.

Examples of separate questions:

| Owner | Maintained question | Meaning that stays together |
| --- | --- | --- |
| Anchor | Who owns Anchor delivery? | Delivery owner, responsibility scope, effective date |
| Anchor | Who reviews Anchor's technical work? | Reviewer and the scope of review |
| Priya, if supported by the ordinary ownership/grounding rules | What is Priya's temporary cancellation/epochs assignment? | Partner, work scope, proposed/underway status, originally proposed duration |

These are illustrative semantic boundaries, not literal labels or Object assignments injected into the runtime. The evaluator may accept another defensible single owner and equivalent questions. It must reject duplicated representations of the same relation under every participant.

Do not interpret independence as one entry per changing value. A deadline qualifies a commitment, and a workload qualifies a measurement. Separating these mechanically can make the remaining claim misleading. Conversely, a delivery owner and a technical reviewer are distinct responsibilities even when one source reports both.

Route new meaning as follows:

| Relationship to maintained understanding | Operation |
| --- | --- |
| Same question, changed warranted answer | REVISE the issued entry |
| Same question, unchanged answer | KEEP when review is required; otherwise no mutation |
| Independently sourced support for the whole unchanged answer | SUPPORT when its existing conditions are met |
| Another material question that is not represented | ADD |
| Question no longer requires an active answer | CLOSE, with the existing applicable lifecycle reason |

Ending an activity does not automatically require CLOSE: a useful answer can state that the activity ended. A renamed label does not justify a new lineage for the same question. A repeated report is not a new question.

## 3. Freeze the failing cases before changing behavior

Add one versioned evaluation fixture, proposed path `benchmarks/state_question_continuity_v1/`, using the existing qualification infrastructure. Keep immutable Rook source/gold files and previous semantic-compiler benchmark versions unchanged.

The fixture has separate source inputs and evaluator-only expectations. Reuse the fixed identity adapter, actual State admission/storage, and ordinary model context projection. Expected questions, ideal answers, required distinctions, and anticipated operations never enter provider requests.

Freeze three forms of evidence:

1. The original physical-060/061 request and response references, accepted Anchor State versions, and Q009 answer. Preserve their hashes.
2. A minimal staffing sequence beginning with the original N003 July allocation, then S027 proposal, S028 limited confirmation, and J012 July 16 update. Include required original identity-establishing inputs and source relationships without advancing the evidence clock past a checkpoint.
3. New, separately labeled control sources that vary the type of update. These are test branches, not edits to the Rook company history.

Use source-complete packets only for diagnostic ablation. The decisive sequence must create State from inputs and carry the actual persisted output into the next call. A handcrafted predecessor can test preservation mechanics but cannot prove question discovery.

Gate G0: baseline reproductions, source hashes, separate evaluator expectations, and explicit success criteria exist before the candidate is changed.

## 4. Repair formation and routing in the existing semantic call

Primary files:

- `src/fyralis/semantic_loop/prompts.py`: shared State semantics and answering policy.
- `src/fyralis/semantic_loop/tools.py`: descriptions for `dimension`, additions, and revisions.
- `src/fyralis/providers/codex_cli.py`: manually rendered schema descriptions and protocol projection.
- `tests/semantic_loop/test_semantic_topology_prompt.py`: consistency and wiring checks.

Replace the relevant question-formation and routing passages with one compact, ordered instruction. Do not append another competing block to the existing prompt.

The instruction should make the model decide, within the same call:

1. What material question the new information answers.
2. Whether an issued entry already answers that question at that scope.
3. Which complete answer is now warranted, including retained qualifications.
4. Which existing operation expresses that result.

Clarify that fusion combines reports answering the same question; it does not combine all information about an Object, topic, source document, or monthly allocation. Explicitly distinguish a different responsibility from a new value of an existing responsibility.

Use a small contrastive example set outside the Rook vocabulary: separate delivery and review roles; retain a temporary assignment's duration with the assignment; reconcile conflicting reports about the same role in one qualified answer. Keep Rook names and dates out of these examples to avoid teaching the answer key.

For revision, retain complete-answer REVISE. State the local semantic obligation: new information about one aspect does not supersede other supported terms through silence. Confirmation of an activity does not confirm every condition in its proposal. Explicit supersession, correction, withdrawal, or changed applicability must update the relevant term.

No new planning output, per-write judge, edit DSL, second model call, or mandatory final-answer checklist is part of this first implementation. Semantic decomposition remains a model responsibility; code validates issued identities, allowed operations, grounding, visibility, predecessor versions, and transactions.

Audit every active producer of observed State: initial assimilation and source-revision reconciliation. Check the selected composition path rather than updating an unused adapter. Inventory the experimental declarative reconciliation adapter separately; do not accidentally activate it. Scientific Learning's synthesized State remains governed by its own formation authority; align question wording only after the observed-State experiment succeeds, without giving normal assimilation permission to edit synthesized entries.

Gate G1: provider/schema descriptions agree, active paths use the intended contract, old receipts remain readable, and provider-free boundary tests pass. This gate establishes wiring and mechanics, not model compliance.

## 5. Prove update isolation and within-question continuity

Run the baseline and candidate with the same model, reasoning setting, context-selection policy, input timing, and ordinary admission rules. Change only the intended semantic contract. Use new isolated databases and receipt directories. Do not mix unrelated grounding, Learning, or retrieval changes into this comparison.

Required cases:

| Case | Required result | Important failure control |
| --- | --- | --- |
| Initial allocation | Separate independent responsibilities | A broad roles paragraph must not pass because its label is stable |
| Proposal adds temporary pairing | New coherent pairing question; original proposed duration retained | No single August 7 fragment detached from its proposal |
| Evan confirms delivery | Delivery confirmation limited to its scope | Pairing and duration must not become confirmed by implication |
| July 16 reports pairing underway | Pairing status updates; original proposed duration remains qualified | Neither omission of the date nor promotion to a confirmed end date |
| Delivery-only change | Delivery answer changes; unrelated pairing and review entries retain their entry-version IDs and text | Unnecessary rewrites or duplicates |
| Explicit new pairing end date | Current planned limit changes to the supported new date | Mechanical preservation of the old operative limit |
| Pairing is withdrawn | Current answer reflects withdrawal, retaining useful history appropriately | Implying ongoing activity to preserve old wording |
| Original duration is corrected as erroneous | Erroneous meaning is removed or explicitly corrected | Treating every predecessor clause as permanently true |
| No duration was supplied | Honest absence of a known limit | Inventing a deadline learned from another test |
| Repeated or paraphrased report | Same question identity; no extra entry merely for another report | Duplicate questions with different labels |
| Conflicting accounts of the same responsibility | One scoped, attributed answer with material uncertainty | Creating one competing current truth per author |
| Measurement with workload/conditions | Coherent measured claim retains its conditions | Over-fragmentation or detached numerical claims |
| Unknown new scope | Preserve uncertainty at the correct scope | Carrying a known limit into a different assignment |
| Historical cutoff and delayed update | Answer according to availability and stated applicability | Future leakage, or source date mistaken for effective date |

For each transition, save the exact request/response, operation receipt, persisted entry versions, supporting Evidence, and replay outcome. Inspect semantic meaning, not string equality for generated prose. Use exact identity/text equality only for entries that should remain untouched.

Run at least two fresh candidate trajectories for the central staffing sequence. Keep every failure in the result; do not select the best run. Exercise structurally different held-out scenarios after prompt wording is frozen. Baseline and candidate results should be reported side by side rather than reducing a small suite to a general reliability percentage.

Gate G2: all critical formation, isolation, proposed-versus-confirmed, supersession, and access/time controls pass. The model creates its own questions; persisted successors are used downstream. No success claim rests only on scripted model output or assertions that the prompt contains the rule.

If G2 fails, identify whether the error is formation, routing, scope/modality, context selection, or admission. Change one evidenced boundary. Consider an edit adapter only if correctly scoped entries still show repeated preservation failures; any such comparison must also test correction and false strengthening, not just unchanged text.

## 6. Handle already broad State without inventing company events

The two-month demo can use a fresh isolated database, so automatic restructuring of existing databases is not needed to establish this repair. Preserve the old run and its overbroad entries as historical evidence.

Add a legacy-predecessor control using the actual version-2 Anchor answer: the current writer must not silently reinterpret its dimension, discard a qualification, or use a grounding-only repair to redesign its scope. This proves safe handling of old input; it does not certify that the old question is well decomposed.

Do not simply close the old entry as resolved/retracted and add three narrower entries. The current close dispositions are `resolved`, `retracted`, and `no_longer_current`; a representation repair must not be mistaken for a staffing change, retraction, or an activity ending. Scope-preserving revision and conversion of a compound question are different operations.

Automatic restructuring is a separately gated extension. Owner: the State lifecycle implementation. Resume only if an existing active database must be upgraded or the successful candidate still encounters a demonstrated need that fresh replay cannot address. Before implementation, specify an explicit representation-only lifecycle meaning using the existing journal/version store where possible. Prove that all resulting questions are grounded in authorized Evidence, the original history remains available, replacement writes and retirement are atomic, missing support causes no partial conversion, and downstream readers do not treat the conversion as a company event. Inventory enum/schema constraints, replay, Learning change detection, and historical readers before choosing a payload or migration.

Do not build a split tool, migration, cross-entry lineage table, or background cleanup job speculatively. This plan deliberately does not claim automatic repartitioning of all existing State.

## 7. Qualify answering and discovery over narrower State

Update the existing answer instruction to preserve qualifications that affect the practical interpretation of the requested answer: scope, effective time, proposed duration, relevant conditions, and uncertainty. Avoid demanding unrelated completeness or a visible checklist.

Use three distinct tests:

1. **Synthesis isolation:** the actual source-complete Q009 packet, followed by a compact packet with the same relevant meaning. Report whether output quality differs. Context size is a hypothesis, not the established cause.
2. **Ordinary answering:** normal selection over the candidate's persisted State. Ask a broad staffing question, a delivery-only question, a person-focused pairing question, and a historical as-known question. Broad questions may compose several State answers; narrow questions should remain concise.
3. **Recovery:** withhold a material detail from initial selection while leaving it discoverable through authorized history/source Search. Let the model formulate Search, consume returned material, and cite the actual Evidence. Do not pre-inject the missing answer. Prove replay makes no extra model or embedding calls.

More entries can affect ranking and context packing. Measure selected-entry coverage, omissions/truncation, State characters, grounded cross-Object selection, and embedding work. Do not increase budgets or add another index before a measured miss establishes the need. Raw Evidence embeddings and automatic Object resolution remain outside this repair.

After G2, test that existing State-history Learning can discover the relevant narrower entries and interpret their qualifications. A representation-only change must not count as an additional independent real-world case. Do not require a learned belief when the available observations support only an investigation.

Gate G3: the relevant Q009 distinction survives normal answering; a narrow ownership question is not penalized for omitting unrelated details; person/history retrieval reaches the necessary material; a separate recovery case demonstrably depends on actual Search. Component or guided packets are not described as full source-to-answer qualification.

## 8. Independent runtime repairs before the integrated rerun

These are separate changes with their own regression fixtures. They do not validate the question-granularity hypothesis and must not be bundled into its matched comparison.

| Work package | Smallest change | Required proof |
| --- | --- | --- |
| Complete repair diagnostics | Extend existing operation-local diagnostics so independently executable checks on the same mutation report together; preserve frozen valid siblings and batch atomicity | Saved 047 proposal exposes both pronoun and unauthorized-person problems in one repair request; bad prerequisites mark dependent checks unevaluated; invalid required mutation prevents commit |
| Pronoun heuristic boundary | Test syntax diagnostics separately from actual Person authorization; do not broaden punctuation tolerance as an identity fix | Harmless non-person reference does not consume the only useful repair while wrong Sara attribution still rejects; a project name cannot authorize an unidentified female actor |
| Consistent Learning quotations | Share the existing narrow quote-matching policy across the first and downstream validators | The recorded whitespace/initial-case variation agrees at both boundaries; changed numbers, negation, and substantive wording reject |
| Inquiry basis and informed repair | Clarify where actual gap observations support an investigation, and send rejection-specific feedback for semantic repair instead of repeating an unchanged request | Recorded 022/023 gap can motivate an inquiry; the same observations cannot establish the unsupported comparative conclusion; transport retry remains distinct |
| Authorship projection | Carry authenticated native author identity through the existing attribution path, with the minimal projection extension if needed | Ben's source-authored request is attributable to Ben; quotations, other actors, and plural activity do not inherit sole-person participation |
| Older compatible Evidence | Compare the recorded rejection with a compatible-context positive case and stale-status negative control before changing time validation | Context enrichment can pass if warranted while older pending status cannot overwrite newer completion; a failed test determines whether a guard repair is needed |
| Company fallback | Requalify the already implemented Rook company fallback on affected seeds | Existing Rook Object appears where allowed; owner availability does not manufacture supporting observations |
| Mandatory versus optional completion | Reuse durable workflow/journal state to record the Learning obligation before releasing mandatory State completion; drain optional work under its own status and budget | Crash after State commit cannot lose the Learning handoff; Learning rejection does not invalidate settled State; mandatory failure remains unsettled; frozen cutoff and restart are preserved |

Primary consumers include `admission.py`, `runtime.py`, `scientific_learning.py`, `learning_assessment.py`, `learning.py`, `providers/codex_cli.py`, `scripts/rook_demo_inputs.py`, `scripts/run_rook_demo.py`, and the selected application composition. Confirm any existing worker implementation before adding scheduling machinery. Do not create a second queue/worker architecture solely for this demo.

For each package, keep the recorded failure unchanged, add one focused positive and relevant rejection controls, implement the smallest repair, then test the actual downstream consumer. Existing protocol and receipt compatibility must be explicit if a response or diagnostic shape changes.

Gate G4: the integrated runner has no known retained reproducer that deterministically blocks the intended path. Optional outcomes, unresolved semantic questions, and failed mandatory ingestion remain separately visible. This is not a promise that no unseen runtime failure exists.

## 9. Integrated run sequence and stopping rules

After the preceding gates, compose the final candidate, freeze its bytes, and run relevant integration/static checks once. Generate the live call budget from the actual number of checkpoints, trajectories, Search rounds, and permitted repairs; record model/embedding caps and timeout settings in the preflight. Do not run an unbounded retry loop or raise caps silently.

1. **18 records through July 3:** inspect formation from the complete first batch, including roles, deletion policy, Tidal, and numerical qualifications. This exposes context competition absent from a tiny packet.
2. **Continue the same candidate database to 78 records through July 17:** use actual evolving State, all 13 scheduled questions, normal embeddings/selection, and separately reported Learning. Check the repaired staffing sequence and earlier quiet-knowledge cases.
3. **Evaluate the 78-record output:** publish persisted-State semantic results, answer quality, actual Search evidence, operational completion, Learning outcomes, latency, and costs separately.
4. **Then extend to the 238-record two-month company:** retain source-availability boundaries, fixed identity scope, and the broader question suite. This is the next gate, not part of a claim based on the 78-record test.

At the small semantic gates, a critical failure prevents promotion. During the bounded integrated run, evaluator wording differences and noncritical quality findings are recorded without stopping ingestion. Hard admission, corruption, unauthorized identity, unknown in-flight provider state, or unsettled mandatory work use the explicit safe recovery boundary. Do not advance the ingestion cursor over mandatory failure. Do not let an optional Learning failure masquerade as either lost ingestion or completed Learning.

Original run receipts, prompts, databases, source fixtures, and gold remain immutable. Any evaluator correction produces a separately versioned adjudication. A candidate run never resumes an old journal under changed prompt/runtime bytes.

## 10. Lifecycle and consumer accounting

| Category | Planned lifecycle |
| --- | --- |
| Runtime architecture | Preserve the existing model call, State operations, transactions, source grounding, history, Retrieval/Search, and distinct Learning authority |
| Prompt/contracts | Modify the shared question-formation/routing and qualification instructions; align tool/provider descriptions; increment affected fingerprints/versions |
| Schemas/migrations | No new persisted schema or migration for the semantic core; independent protocol changes must declare their exact compatibility impact; representation conversion remains gated |
| Objects | Preserve current catalog and supplied identity contract; questions create State entries, not Objects |
| Embeddings/configuration | Preserve the configured provider, embedded units, and normal projection path; no initial model/budget/index expansion |
| Evaluation/tests | Add versioned trajectory/control fixture and persisted-output assertions; reuse existing runner/DB facilities; preserve earlier benchmarks and raw scores |
| Reporting | Record per-transition semantic verdicts, untouched entry identity, support, retrieval use, replay, latency, and call counts in evaluation artifacts |
| Superseded material | Replace ambiguous/duplicated prompt wording and tests that assert the replaced wording; no second active prompt implementation |
| Deleted material | Remove only superseded active snippets/helpers after consumer inventory; delete no historical evidence, migration, database, or receipt |
| Compatibility | Keep old dimension labels and receipts readable; do not rename existing question identities or reinterpret historical hashes |
| Documentation | On implementation, record the accepted contract in decisions, current result in journey, reusable lessons in learnings, and explicit deferrals/completions in todo |

Consumer closeout must cover model schema generation, parsers, direct assimilation, reconciliation selection, admission, store readers/writers, history, embedding projection, QA, Learning, demo scripts, evaluation adapters, and public contract snapshots. Update active consumers of changed contracts together. Preserved experimental paths must remain visibly non-selected.

## 11. Deliverables and completion definition

Deliver: the focused semantic contract repair; immutable baseline/candidate trajectories; held-out and negative controls; persisted State and QA results; separately tested runtime fixes; a fresh bounded demo receipt; and an updated reviewer report explaining what improved, what failed, and what remains unqualified.

The core is complete when Fyralis generates the right question boundaries itself, isolates unrelated updates, retains still-applicable qualifications without preserving superseded meaning, and answers from the actual resulting State/Evidence with no unsupported strengthening. Deterministic tests prove operation and recovery mechanics; live trajectories establish only the measured semantic quality. Production reliability, automatic restructuring of existing databases, and automatic identity resolution remain separate claims.

Planning closeout: this plan is the only new artifact in this turn. Runtime, inputs, databases, receipts, and learning records are unchanged; proposed choices have not been written as accepted decisions.
