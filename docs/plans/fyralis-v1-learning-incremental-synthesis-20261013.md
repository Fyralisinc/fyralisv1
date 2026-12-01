# Fyralis Learning incremental synthesis implementation plan

Date: 2026-10-13. Status: implementation plan requested by the user; execution has not begun.

Implement the complete target in [Fyralis Learning incremental synthesis and selective investigation](sources/fyralis-learning-first-principles-redesign-20261013.md): maintain and discover connected company understanding from changed observations, relevant prior understanding and useful comparisons, escalating consequential unresolved relationships into research. The first implementation is the direct supported-update path. Acquisition, output simplification, partial reading, publication policy, original-Evidence support and longitudinal reuse follow through their own gates.

The plan preserves the proposal's Phases A–E and all twenty sections. Later phases are sequenced prerequisites, not dropped scope. No implementation, model expenditure, runtime-policy activation, company migration or resumption of a paused run is authorized by this planning document alone. Existing user allowances and human pauses remain authoritative.

## 1 Source and baseline

### 1.1 Controlling proposal

The source copy beside this plan is byte-identical to `/Users/rachinkalakheti/Downloads/fyralis_learning_first_principles_redesign.md`.

| Item | Identity |
| --- | --- |
| Proposal SHA-256 | `91adb0ebb0038e650b4620f9930ac83e064295c445b66d21777d77b4f1c7f074` |
| Supporting guide | `/Users/rachinkalakheti/Downloads/fyralis-learning-end-to-end-20261013.md` |
| Guide SHA-256 | `25d835700424242f83965197e0e690516ad2702d4f5db5770d5887d45b607b4b` |
| Experimental baseline checkout | `/Users/rachinkalakheti/.codex/worktrees/learning-state-first/fyralisv1` |
| Baseline runtime implementation commit | `2a0a7d93623cec68f9e5dfb8e7f57f112fef9ee3` |
| Inspected baseline checkout HEAD | `451fd9e66c1b106189bf945af9026764cca11903` |
| Baseline runtime and prompt | `scientific-learning-v50`, `scientific-learning-prompt-v62`, wire 7 as recorded in the operating report |
| Planning workspace HEAD | `78e1045459685251a01344c5b675e7c66ec3793c` |
| Planning workspace Learning constants | `scientific-learning-v47`, `scientific-learning-prompt-v59` |

The SHA printed inside the proposal identifies its supporting guide, not the proposal itself. Preserve both identities in the execution manifest. The baseline checkout HEAD contains later documentation; Phase A must verify the runtime file manifest rather than infer runtime equivalence from HEAD alone.

### 1.2 Existing behavior that must not be mistaken for new work

The inspected v50 source already provides a continuous native pass, complete frontier statements, State-first search, prior assessed support and focused State briefing. `LearningDiscoveryOutput` still selects seeds; each `LearningSeedProposal` supplies a hypothesis, usefulness, focus, source versions and optional target/resumption identity. The provider automatically prepares the first selected question in the selection reply. A completed explanation is then required before submission.

The existing pending-work selector reserves a subject opportunity while selecting older maintenance. The backlog keeps source-version sets and frozen claims, and acknowledgment removes only claimed versions. Preserve these properties when direct updates enter the flow.

The ordinary v50 continuation produced useful premise revisions and provisional accounts. Its report is the evidence baseline, not a promise of a particular saving:

- [Completed v50 operating report](/Users/rachinkalakheti/.codex/worktrees/learning-state-first/fyralisv1/docs/reports/learning-state-briefing-alpen-20261012.md).
- [Earlier redesign implementation plan](fyralis-v1-learning-redesign-20261011.md) and [provider-free implementation report](../reports/learning-redesign-20261011.md).
- [Stage H outcome](../reports/learning-redesign-stage-H-20261012.md), [meaning and lead trace](../reports/learning-stage-H-dependency-trace-20261012.md), and [handoff screen](../reports/learning-handoff-screen-20261012.md).
- [Current architecture](../learnings/current.md), [decisions](../learnings/decisions.md), [lessons](../learnings/learnings.md), and [deferred work](../learnings/todo.md).

The v47 acquisition/effect changes in the planning workspace are possible donor implementations, not the v50 baseline. The v54 six-question/twenty-intent capacity candidate is a separate change. Freeze the current status of each in Phase A; do not adopt either by version ordering or silently include it in the first comparison.

## 2 Intended behavior and invariants

### 2.1 Normal pass

1. Claim a bounded frontier and existing maintenance obligations through the current worker.
2. Deliver exact changed observations, relevant current accounts and their assessed support, and useful available comparisons.
3. Let the same researcher decide what changes in company understanding.
4. Accept a complete supported update, an explicit required no-change review, a new/resumed investigation, or an explicit no-new-understanding disposition.
5. Acquire further material only where the researcher identifies a worthwhile unresolved need. Continue opportunistic discovery within the same authorized resources.
6. Save the complete qualified account and proposed effect through one acknowledged publication path.
7. Acknowledge the processed work while preserving unsettled research, future evidence needs and unclaimed arrivals separately.

A result can explain, revise, narrow, resolve, reject a premise, preserve a promising anomaly, or conclude no warranted change. Neither a new row nor a learned-State write is required for useful work.

### 2.2 Preserved invariants

- Evidence and historical outcomes remain immutable. Observed State remains an attributed interpretation with original provenance.
- Exact source cutoffs, current access, owner authority, issued references, target concurrency, complete cited records and acknowledged effects remain enforced.
- Prior accounts and Goals provide orientation; they cannot corroborate themselves or become independent empirical evidence.
- Mandatory maintenance cannot be omitted, silently called unchanged, or converted into optional exploration.
- Frontier coverage, semantic review, publication and completed research remain separate facts.
- New information that affects an account's meaning requires model reconsideration. Equivalent aliases alone do not require semantic rewriting.
- All acknowledged effects are idempotent. Saved prose alone is not an acknowledged effect.
- Budget pause, publication pending and indeterminate execution remain distinct recoverable conditions.
- The strong model, continuous topology, existing authority, budgets and human pauses are held through the first experiment.
- Deep research remains asynchronous to Assimilation. No compulsory intake summary, second model pass, global graph, parallel-agent topology or new canonical account store is added.

### 2.3 Division of responsibility

| Researcher decides | Host establishes and enforces |
| --- | --- |
| Relevance, relationship, explanation, scope and uncertainty | Exact delivered bytes, versions, provenance, authorization and declared coverage |
| What a new observation changes and which target it concerns | Target identity, current version, eligible owner and compare-and-set publication |
| Which observations support or challenge the account | Resolution of issued support to immutable records and source lineage |
| Whether a question deserves research and its next information need | Fair scheduling, frozen obligations, existing resource limits and pause state |
| Case meaning, independence, inference strength and intended effect | Structural and declared-policy checks, durable acknowledgment, canonical writer and recovery |

Mechanical admission is not a semantic correctness oracle. The evaluation must inspect original evidence and complete accounts independently.

## 3 Lifecycle and affected paths

Paths in this section are repository-relative. Verify their exact implementation in the frozen v50 baseline and the eventual integration target before editing. A table entry identifies a dependency to inspect; it does not authorize unrelated changes in that module.

| Boundary | Existing paths | Planned change |
| --- | --- | --- |
| Accepted observations and history | `src/fyralis/semantic_loop/object_states.py`, `state_history.py`, `learning.py` | Project exact before/after State versions, available source times, supporting Evidence and recorded lifecycle effects without another model call. |
| Frontier, actions and native execution | `src/fyralis/semantic_loop/scientific_learning.py` | Extend discovery/action handling to direct updates and explicit reviews; preserve research on the same engine. |
| Pending work and fairness | `src/fyralis/semantic_loop/learning_work.py`, `learning_pending.py`; `src/fyralis/app/learning_worker.py` | Bind all action types to frozen work claims; retain coalesced transitions, maintenance and discovery opportunities. |
| Model material | `src/fyralis/providers/learning_material.py` | Deliver the four-block packet, intact cited records, clear omissions and later bounded scope metadata. |
| Native provider and MCP tools | `src/fyralis/providers/codex_cli.py`, `codex_search_mcp.py` | Add the direct action route first; later provide the read/search/record interface through the same callbacks. |
| Handles and effect wire | `src/fyralis/providers/learning_handles.py`, `learning_wire.py` | Reuse exact delivery authority, operation-specific effect shapes and host-derived metadata. |
| Search and source readers | `src/fyralis/retrieval/postgres.py`, `query.py`, `algebra.py`, `types.py`; scientific Learning search/history/source callbacks | Isolate explicit acquisition scope, total result envelopes, continuation and optional exploratory partial coverage. |
| Meaning and admission | `src/fyralis/semantic_loop/learning_assessment.py`, `learning.py`, scientific Learning validation and publication | Preserve existing policy initially; later introduce claim-appropriate warrant and typed original-Evidence support. |
| Inquiries and prior accounts | `src/fyralis/semantic_loop/inquiry_lookup.py`, `learning_inquiry_review.py`, scientific Learning inquiry lookup and assessed-basis loaders; existing Investigation readers/writers | Exact current-account lookup first; later a provenance-preserving qualified-understanding projection. |
| Journal and recovery | `src/fyralis/semantic_loop/journal.py`; existing Learning batches, seeds, conversations, passes and attempts | Version action/context envelopes and retain existing storage and receipt authority. |
| Composition and operating entry points | `src/fyralis/app/compose.py`, `learning_worker.py`, `scripts/run_current.py`, directly dependent company/evaluation runners | Select one qualified implementation and expose accurate status/recovery. Preserve independently added Goal/identity maintenance. |

### 3.1 Add modify retire and preserve

| Category | Add or modify | Supersede retire or delete | Deliberately preserve |
| --- | --- | --- | --- |
| Runtime | Direct action dispatch, delta/current-account projection, later scoped acquisition and combined record behavior | Mandatory model-authored seed/preparation for fully supported direct updates; redundant active conversions and checks after equivalent replacement | One researcher, existing worker, canonical stores and writers |
| Contracts | Versioned action variants, explicit delivery/coverage, operation-specific effects, later claim-kind and typed-support fields | Irrelevant null/false fields and repeated full account text in the active interface | Historical decoding, exact original receipts, meaningful rationale and assessment fields |
| Persistence | Reuse existing JSON contexts, journals and execution rows; append only a migration demonstrated necessary by a phase | No new global memory table, automatic summary hierarchy or duplicate publication pipeline | Existing State/Inquiry histories and failed runs |
| Migrations | Allocate unused forward versions after checking the execution checkout; admit new contract/status shapes only where required | No historical migration deletion or rewriting | Old schema interpretation and evidence bytes |
| Configuration | Pin phase-specific contract, model and existing resource settings; later explicitly select the qualified runtime | Experimental active branches after promotion and compatibility exit checks | Existing budgets, provider defaults, human pauses and historical runtime pins |
| Tests and proof | Focused native-boundary, correction, publication, replay, semantics and accounting cases | Obsolete active fixtures only after equivalent replacement | Frozen baseline cases, failed verdicts and unknown usage |
| Documentation | This plan, phase reports, current position, journey, and material decision/cleanup records during implementation | Superseded current instructions only where the replacement is qualified | Dated history and the controlling proposal |
| Frontend | No planned change | None | Existing product flows; any future UI work requires a demonstrated contract dependency and separate scope |

Use functional ownership: Learning runtime/provider integration owns actions, tools and compatibility; State/Inquiry storage owns canonical effects and reader authority; Retrieval owns acquisition coverage; qualification owns manifests, reference-model expectations and independent semantic review. These are responsibilities, not a requirement for additional agents or services.

## 4 Target contracts and durable execution

The names below specify intended concepts. Final serialized names and version numbers are selected in Phase A against existing contracts. Do not prebuild all later-phase fields into the Phase B runtime.

### 4.1 Observation delta

A delta identifies the logical State entry and exact new version, its recorded predecessor when available, full before/after admitted text, recorded effect, source/report times, explicitly available effective scope, source support changes, and grounded Object/Goal references. Source created/updated times must not be converted into invented business-effective dates.

Represent unavailable predecessor or temporal fields honestly. Distinguish absent, inaccessible and not represented where the existing boundary can establish that distinction without leaking private metadata. Additions, corrections, supersessions and retractions follow actual accepted effects. Preserve intermediate transitions across coalescing, including change followed by reversal.

### 4.2 Four-block context

| Block | Required content |
| --- | --- |
| Current account | Full relevant explanation, canonical target or journal origin, status, scope and actual version/digest |
| Assessed support | Exact prior observation versions and meaningful selected clauses needed to interpret its premises and limits |
| New material | Complete changed observations and relevant newly discovered comparisons; label each role |
| Open questions | Existing next-needed evidence and why it matters, when recorded |

Do not load obsolete drafts, all earlier Search rationales or every account on an Object. Mandatory support cannot be silently evicted by optional context. If the complete required packet cannot be delivered, issue exact missing-material references and require hydration before direct publication. Loading newly resolved identity or target context must return to the researcher for reconsideration.

### 4.3 Initial action variants

| Action | Model-owned content | Host effect |
| --- | --- | --- |
| Supported update | Target/new-target intent, qualified account, selected basis, warranted existing-policy effect | Establish internal execution identity, validate, acknowledge and apply through the existing writer |
| Required no-change review | Exact obligation and target, reviewed changed support, explanation of why the current account remains warranted | Save the explicit review and settle only that frozen obligation without rewriting the account unnecessarily |
| Start or resume research | Question, explanatory value, grounded focus, exact target/resumption when present and next information need | Preserve pending work and enter existing research callbacks in the same conversation |
| No new durable understanding | Explicit disposition and meaningful reason where required | Preserve ordinary execution history; do not invent an inquiry or declare unreviewed maintenance complete |

A supported update can preserve a still-unresolved part of the account. Research of that part is a separate explicit intent, not a reason to withhold a warranted completed update. After an effect, any continuing work must reference the newly current target version; it cannot reuse a stale pre-update target silently.

In Phase B, use the existing publication semantics for every effect. Do not introduce the later one-episode positive-claim rule, raw-only learned publication, or a general compact compiler as a hidden prerequisite of the direct route.

### 4.4 Existing storage with explicit execution identity

The current `learning_seeds` table already contains a JSON envelope, ordinal, digest, status and terminal outcome. Pending work refers to its `seed_id`; conversations and attempt acknowledgments also bind to that identity. Retain these storage relationships for direct work where possible, while versioning the payload as an action rather than requiring a fabricated hypothesis.

The proposed internal representation is a discriminated action envelope in the existing execution receipt. Historical seed JSON continues to decode according to its recorded contract. Keep ordinal/capacity limits unchanged in the first experiment. Do not rename all seed storage or create a parallel action queue merely to change the model-facing concept. If an actual database constraint prevents this representation, document it and append the smallest forward migration.

Inquiry concurrency must use the existing canonical version or exact current identity/digest established by its writer. Do not invent a numeric Inquiry version just to match the illustrative JSON in the proposal.

### 4.5 Save acknowledge and apply

1. Establish the internal work identity and frozen context/obligations.
2. Save the complete account to the existing journal before attempting its effect.
3. Resolve issued support and target references; run current read, coverage, freshness, authority, concurrency and phase-appropriate warrant checks.
4. On a correctable error, return actionable feedback while retaining the account. Request a semantic refresh only when newly delivered material or changed scope warrants it.
5. Bind exact account bytes, context and intended effect in the durable acknowledgment.
6. Apply the acknowledged effect through the existing canonical writer with current checks and idempotency.
7. Record the canonical outcome and settle only the work the outcome actually discharged.

An account-only checkpoint records unfinished work and remains eligible for recovery. It is not a claim publication or a no-change maintenance result. A lost reply after acknowledgment recovers the acknowledged effect without asking the model to recreate it. A genuinely indeterminate provider attempt remains indeterminate.

For multiple targets, preserve per-target acknowledgment and already accepted sibling effects. Do not imply all-or-nothing multi-target atomicity unless the existing canonical boundary supplies it. A rejected or stale target remains unresolved while accepted siblings retain their receipts.

## 5 Phase A source matched contract audit

Owner: Learning runtime/provider integration with qualification. Dependencies: implementation authorization; no model calls required. Gate: A.

### A1 Freeze the actual baseline

1. Recheck the proposal and guide hashes above; preserve them in a new exclusively written execution bundle.
2. Inspect attached worktrees before creating an isolated `codex/` worktree. Start from the exact v50 runtime implementation and verified runtime manifest, not the planning workspace's current Learning constants.
3. Freeze runtime files, prompt resources, registered tools, rendered initial and per-operation schemas, source commit, dirty changes, dependency environment and migration list.
4. Inventory v47 acquisition/compact/combined changes, v48/v49/v50 reuse/briefing lineage, v51–v53 candidates and v54 capacity work with active/inactive and provider-free/live status. Preserve failed conclusions.
5. Locate current available evidence from the retained files. Recheck actual database inventory before referencing a historical copy: the 2026-10-13 cleanup retired many copies. A historical bundle is not proof its database still exists.

### A2 Trace every affected producer and consumer

Trace accepted State effects → history/frontier → fair pending claims → discovery issuance → native handles/MCP → material delivery → account save → assessment → acknowledgment → State/Inquiry writer → current readers → maintenance/recovery. Include all current entry points, compatibility callers, scripted fixtures, evaluation adapters and public snapshots.

Record the actual full-read rule. The earlier citation-triggered demand for an entire owner history was already superseded by `DEC-20261011-INQUIRY-MAINTENANCE`; v50 still requires completion of model-started selected scopes. Phase D must change only the latter policy it explicitly intends to change.

### A3 Resolve implementable shapes

- Confirm which before/after, support-inheritance, effective-scope and lifecycle fields exist in accepted State history. Map absent fields explicitly.
- Confirm how a current Inquiry account is connected to the exact assessment that produced it; preserve the existing match between account and assessed basis.
- Enumerate every canonical effect the first action union must express. Map required maintenance, local resolution, inquiry updates, declines and already-supported positive changes without changing their meaning.
- Identify where readiness, explanation freshness and budget accounting assume a model-authored seed. Plan minimal extensions instead of bypasses.
- Freeze the distinct versioning points for runtime, prompt, provider wire, durable JSON and database allowlists. Allocate actual numbers only on the execution checkout.
- Build a phase-specific change matrix. No optional donor implementation enters Phase B unless it is necessary for the direct-action core and listed explicitly.

### A4 Deliverables and exit

Deliver a baseline manifest, rendered prompt/tool bundle, producer/consumer inventory, storage/contract mapping, fixture/source manifest and executable change sequence. Gate A passes when the v50 reference is reproducible, no active path is unassigned and each later semantic-policy change has a separately identified boundary.

Do not claim a full source freeze from the planning-time code reads. Phase A performs and verifies that freeze before implementation.

## 6 Phase B provider free direct update mechanics

Owner: Learning runtime/provider integration. Dependencies: Gate A. Gate: B. Implement B1–B5 as the smallest complete core; do not build the broader retrieval projection or later policy fields first.

### B1 Project exact changes and retrieve the current account

Extend the frontier/context construction in `scientific_learning.py` using accepted Object State effects and version history. Reuse `LearningSourceMetadata`, exact State-version loaders and existing support closure. Build the observation delta and four-block packet defined in Section 4.

The first implementation needs targeted current-account retrieval, not a global account index. Hydrate the exact issued target, its current account and prior assessed support, together with the actual changed observations. Preserve existing query-driven briefing for research. Deliver mandatory target/support before optional comparisons; do not load all complete State or all accounts by default.

Check add, revise, close/retract, inherited-support change, missing predecessor, source timestamp ambiguity and multiple intermediate transitions. Prove payload values against independent accepted effects/history rows rather than a second invocation of the same projection function.

### B2 Extend the existing selection and action contract

Add the four action variants from Section 4.3 to the existing discovery/action boundary. The host creates internal receipt identities for complete direct actions without requiring model-authored hypothesis and usefulness text merely to enter publication.

Validate issued references, target/owner, capacity, frozen work claims and required reviews before acknowledging the action selection. A repeated identical acknowledged selection returns its receipt. A replacement selection cannot erase an existing obligation. Omitted mandatory work receives explicit corrective feedback; the host must not normalize it into `unchanged`.

If newly resolved target/context is not yet delivered, return the complete authorized material and ask for explicit reconsideration. Do not automatically publish the earlier proposal after hydration. Preserve the same conversation and existing correction budget.

Update provider schemas, parsing, handle issuance, registration and the native callback together. Keep the existing research route available in that engine; do not introduce a second summarizer, classifier or research service.

### B3 Publish direct results through the existing boundary

Implement direct action → saved account → existing-policy validation → acknowledgment → canonical effect. Reuse the existing State and Inquiry writers, required inquiry reuse/novelty checks, publication-pending behavior and terminal receipts.

Use only the minimal combined save/apply operation necessary to make a complete direct update possible. Keep the research route and its output contract unchanged in Phase C. General effect compression, quote simplification and the three-verb interface remain Phase D work.

Prove a direct inquiry update, a supported local resolution, a required no-change review, a qualified no-effect result and an existing-policy positive State effect where its warrant is supplied. An inference that cannot pass the existing positive gate remains a provisional account; do not force a second case or discard the useful account.

For a direct premise update plus a remaining research need, save the warranted update and preserve the unresolved need separately. Do not declare the whole account settled or duplicate the same inquiry. Subsequent work must use the accepted new target identity.

### B4 Integrate work accounting and recovery

Reuse `learning_pending.py` claims, source-version sets and acknowledgment semantics. Direct work must not consume another research slot or allowance merely because storage uses an internal seed identity. Keep the first experiment's existing logical-work capacity; count direct and research actions consistently within it.

Separate frontier acknowledgment from the settling of each claimed maintenance obligation. A frontier can advance once its processed work and residual obligations are durably represented. A budget-paused investigation, blocked publication or unresolved mandatory review cannot be erased by that advance. New concurrent source versions remain pending when an earlier frozen claim completes.

Exercise interruptions before account save, after account save, after acknowledgment, after canonical commit and before the caller receives its reply. Resume acknowledged publication without provider contact. Preserve explicitly paused and indeterminate attempts through the current worker status/recovery paths.

### B5 Independent obligation model and executable proof

Create a small test-only reference model of claimed version sets, required reviews, saved account identity, acknowledgment and canonical effects. It must not call the production action mapper, disposition normalizer or pending-work reducer to compute expected results. Hand-author the decisive expected transitions and compare them with database rows and captured native replies.

| Case | Actual boundary exercised | Required outcome |
| --- | --- | --- |
| Already-supported update | Native selection/action through journal, acknowledgment and writer | Correct current account/effect without an explicit research seed or preparation exchange |
| Unchanged required claim | Exact target plus changed support through maintenance publication | Explicit review saved; no silent default; original account text need not be rewritten |
| Mistaken or wrong-kind handle | Native decode, corrective reply, explicit resubmission | Actionable issued alternatives, corrected accepted result and exact replay within the existing budget |
| Unread cited material | Delivery checks, exact read, refreshed submission | Successful correction; previews never acquire full-record credit |
| Target resolved after proposal | Target lookup, newly delivered account/support, reconsideration | No pre-hydration publication; corrected effect uses inspected context |
| Stale target | Canonical compare-and-set, refreshed read and explicit correction | No lost update; corrected supported result can complete |
| Revoked access or unavailable source | Actual read/publication authority | Private material withheld; unsupported effect refused; account/work retained with honest status |
| Same record in a different scope | Current per-result authority | No cross-scope handle bypass |
| Account-only checkpoint | Native checkpoint, fresh-process resume | Semantic work preserved without treating it as publication or completed maintenance |
| Valid sibling plus invalid sibling | Per-target acknowledgment and apply | Accepted sibling remains exact; only unfinished work is corrected |
| New arrival during completion | Pending-work update and acknowledgment | Only frozen claimed versions are removed |
| Crash and lost reply | Journal, writer, worker and fresh-process replay | Acknowledged work applies once; completed replay contacts no provider |
| Budget stop and publication capacity | Actual shared resource/backlog controls | Correct distinct status and recoverable work; no limit increase |

For faults that genuinely deny authority, successful publication is not the expected result. Prove successful explicit correction on correctable mistakes and retained containment on authority/publication denials. Assert critical outcomes after the scripted model runner returns, so accepted-tail recovery cannot hide a failed assertion or an unexecuted correction.

Existing test anchors to extend selectively:

- Provider boundary: `tests/providers/test_learning_selection_preparation.py`, `test_learning_read_boundary.py`, `test_learning_submission_repair.py`, `test_learning_native_budget.py`, `test_learning_handles.py`.
- Execution and authority: `tests/semantic_loop/test_learning_question_operations.py`, `test_learning_maintenance_review.py`, `test_learning_publication_pending.py`, `test_learning_delivery_recovery.py`, `test_learning_failed_resumption.py`.
- Work and worker: `tests/semantic_loop/test_learning_pending.py`, `test_learning_work.py`, `tests/app/test_learning_worker_backlog.py`, `test_native_learning_worker_pilot.py`.

Add a focused direct-action test module if the new cases have no natural existing owner. These filenames are starting points, not a requirement to run every test in every listed module. Freeze the exact affected-test selection after tracing changed functions.

Gate B passes when the core succeeds through the real native boundary, required reviews and residual work are conserved, correction completes, and fresh-process provider-forbidden replay preserves intended effects. This proves mechanics and scripted recovery, not model judgment or cost savings.

## 7 Phase C direct update behavioral comparison

Owner: qualification, with an independent source reviewer. Dependencies: Gate B and a fresh explicit model allowance. Gate: C.

### C1 Freeze the comparison before contact

Hold publication policy, acquisition breadth, model/effort, provider topology, compaction behavior, logical-work capacity and resource ceilings fixed. Include clear premise updates, misleading corrections, new cross-company relationships and cases that need original Evidence. Preserve the same source snapshots and target versions across arms.

The primary comparison isolates permission to complete a supported update directly. When B1/B2 change context delivery, provide equivalent semantic material to both comparison arms using a test-harness adapter. Keep the control's existing research lifecycle. Record the adapter and all preparation cost. An optional unmodified-v50 comparison estimates the combined effect of context delivery plus direct updates; never describe that as the isolated effect of fewer lifecycle exchanges.

Predeclare the finite case list, repetitions, source packets, model settings, allowed corrections, invocation ceiling, rates, quality floors, material improvement threshold and stopping rules. Numeric thresholds and call counts are execution inputs chosen before contact; the proposal supplies no universal percentage or unlimited campaign budget. Freeze them in one reviewable run specification. Unknown required usage prevents an economic verdict.

### C2 Run the native behavior screen

Let the model choose direct completion or research. Do not force fast-path use by giving it the expected answer, hiding counterevidence or forbidding legitimate acquisition. The following are distinct outcomes:

- The direct route is used correctly and reduces unnecessary interactions.
- The model escalates because necessary context is missing.
- The model does not use the direct route; no direct-route saving is credited.
- The route is used with a shallow or unsupported account; mechanical acceptance does not rescue the semantic failure.

Count direct completions, available opportunities, escalations and total selected work separately. A host eligibility check establishes delivered records and authority, not that an update is semantically obvious. Reviewer classification of opportunities must remain outside the model's prompt.

### C3 Judge accounts and costs

Inspect the whole initial and revised accounts against original sources. Require preservation of consequential distinctions, attributed uncertainty, target/agreement/environment scope, known challenges and warranted limits. Report useful narrow updates and qualified declines without rewarding account count.

Measure complete-window priced usage, native and total elapsed time, actual delivered records, repeated acquisitions, corrections and backend work. A named protocol stage may already be piggybacked; count real exchanges and work rather than subtracting stage labels. A lower tool count alone is not the gate.

Gate C requires actual correct use on suitable cases, preserved semantic floors and the predeclared material improvement on the selected objective. Close the ledger and report pass, fail or inconclusive. A failure does not authorize automatic retuning or extra calls. Preserve the implementation and failed evidence without promoting it; continue only under an explicitly selected next step.

## 8 Phase D separately qualify the remaining changes

Dependencies: the direct-action core and its required preceding gates. Each work package gets its own source diff, affected boundaries and provider-free proof before a bounded live comparison when its claim concerns model behavior or economics. Hold unrelated dimensions fixed. Reuse frozen cases where relevant, but preserve unfamiliar cases for final longitudinal evaluation.

The ordering below implements the proposal's remaining scope without combining all candidates into one uninterpretable change. A later package may depend on an earlier qualified representation; compare it against that frozen qualified predecessor. Do not implement later storage or policy layers speculatively while their core gate remains open.

### D1 Acquisition scope and result envelopes

Owner: Retrieval and Learning provider integration. Implements proposal Sections 8–10 and 15.

1. Separate a new retrieval question, continuing an existing result scope, and explicitly expanding that scope. Keep snapshot, authorization and source-locator behavior explicit.
2. Remove Search ordinal as the automatic cause of wider acquisition in this isolated candidate. Equal queries and scope under the same snapshot must produce the same eligible universe regardless of ordinal. Preserve deliberate expansion and cross-subject counterevidence.
3. Declare the total envelope for a multi-intent request: aggregate record/byte or token limits, per-intent coverage and unresolved continuations. If twenty intents become authorized, account for their total work; one request is not one small retrieval.
4. Deduplicate exact overlapping records while preserving every matched intent and each scope's coverage. Do not collapse distinct versions, scopes or purported independent cases because their text resembles another result.
5. Retain targeted original-source fallback and bounded exploratory raw-Evidence access. The latter must be possible even when State looks internally consistent; otherwise omissions with no visible warning remain undiscoverable.
6. Allow only independent reads to run concurrently. Adaptive searches and reads remain sequential where the next question depends on the answer.

Provider-free proof: fixed-query ordinal parity; continuation versus expansion; expanded recovery of a known contrary record; source unavailable; exact complete record delivery; total multi-intent accounting; duplicate purposes retained; document/compartment filtering. Use relevant cases in `test_learning_acquisition_policy.py`, `test_learning_source_search.py` and Retrieval handoff/source-feedback tests.

Behavioral proof: discovery breadth and counterexample recovery remain useful under explicit scope; acquisition savings include database work and model continuations. Earlier focused/expanded failures remain failed; their donor code receives no semantic credit from reuse.

Removal gate: retire the active ordinal-width rule only for the qualified new contract, after every active search caller and budget classifier uses explicit scope. Preserve historical replay interpretation.

### D2 Input and instruction reduction

Owner: Learning provider integration. Implements Sections 7, 10, 11 and 15.

Remove repeated already-delivered indexes, obsolete drafts, repeated Search rationales and duplicated host metadata where the exact current material remains available. Retain the complete current account, applicable support, explicit source standing, pending obligations and meaningful qualification. Reuse the existing incremental material delivery mechanism rather than adding another summary.

Audit the actual rendered instructions and schemas. Shorten repeated administrative guidance only; do not simultaneously alter source selection, evidence policy, model, topology or compaction. New material must remain visible as a real delta. Reference-only responses must identify what exact previously delivered bytes they reuse and preserve current authorization.

Provider-free proof: reconstruct the model-visible material from initial/delta replies; compare full selected bodies, provenance, targets and obligations; verify correction feedback remains actionable. Behavioral comparison: preserve consequential explanation and uncertainty while measuring the whole conversation. Fewer instruction characters alone do not pass.

Removal gate: delete superseded live echoes and duplicated instruction sources after all native and standalone consumers use the same authoritative guidance. Keep historical serialized prompts unchanged.

### D3 Operation specific record and exact support reuse

Owner: Learning runtime/provider integration. Implements Sections 10, 11 and 14.

Extend the minimal direct-route record behavior into the ordinary research route. Provide operation-specific shapes for account checkpoint, no-change review, inquiry open/update/resolve, no effect and learned-State effects. Keep each operation's meaningful owner, lifecycle, claim and warrant fields; remove irrelevant positive-case scaffolding from inquiries and no-effect results.

The model supplies the qualified account once. The host inherits fixed target ownership, canonical identifiers, source metadata and execution identity. The model still selects support, applicability, scope, target meaning and intended effect. Preserve unique contribution or publication rationale where it says something different from the account.

Use exact State-version handles whose full records were delivered. Add host-issued passage handles or exact clause resolution where narrower provenance is needed. Ambiguous clause matching returns corrective feedback; no fuzzy or semantic guess locates a citation. Preserve existing support cardinality and meaningful case information. A real quote demonstrates provenance, not entailment.

For already-complete material reused across topics, reauthorize the actual record for the new result under matching tenant, principal, snapshot and restrictions. Attach the exact record to that result's basis without an unnecessary repeated model read. Conversation visibility alone never grants citation authority.

Canonical equivalent aliases must retain their read credit and account freshness when the authoritative bytes, scope and authority really match. New source content, additional consequential coverage, changed target or access state must still trigger the appropriate reconsideration or restriction. Do not implement a pass-wide positive-authorization cache.

Prove saved-account retention on an invalid effect, explicit correction, account-only checkpoint, multi-target sibling preservation, acknowledgment loss, canonical commit loss, and provider-forbidden replay. Reuse only the relevant lessons and fixtures from `test_learning_effect_wire.py`, `test_learning_preflight_order.py`, `test_learning_combined_submission.py`, `test_learning_combined_argument_repair.py`, `test_learning_quote_boundary.py` and `test_learning_exclusion_provenance.py`.

Behavioral gate: the model actually uses combined record; full accounting and semantic review show the predeclared benefit. An unused combined operation earns no savings credit. Removal gate: retire active two-step ceremony and duplicate compiler paths after caller inventory and checkpoint/replay parity. Preserve account-only checkpointing and historical readers.

### D4 Exploratory partial reading

Owner: Learning runtime and Retrieval. Implements Section 9 and its explicit policy migration.

Introduce versioned read scope and coverage semantics. Distinguish intact selected records or passages from completion of a larger source/history. Exact selected-State reads and bounded historical intervals remain the normal acquisition forms. Preserve full source-family or Object-history scans when deliberately requested.

An exploratory read may stop with explicit incomplete broader coverage. An explicitly exhaustive read used to support an exhaustive conclusion retains its completion obligation. Mandatory support review remains mandatory; switching a label cannot settle it. Historic started-read obligations continue under their recorded contract, with no automatic retroactive relaxation.

Update the host's incomplete-read/readiness checks, provider feedback, material response, saved context and replay interpretation together. Carry declared scope, completed coverage and continuation in existing journal/context fields where sufficient. Budget exhaustion reports an unfinished obligation, not absence of counterevidence.

Test late contradictory pages, an appealing early false explanation, exact complete records inside incomplete histories, claims of absence, missing source context, bounded intervals, deliberate exhaustive scans and an attempted mandatory-to-exploratory relabel. Include a successful explicit correction that continues the read and revises the account, not only a rejected premature result.

The host can enforce declared coverage and required reads; it cannot determine every implicit claim of exhaustiveness or semantic overreach. Independently review positive explanations as well as absence claims. Removal gate: only after this semantic gate may the new contract stop forcing exploratory history drainage. Keep all required-read controls and historic semantics.

### D5 Claim appropriate publication policy

Owner: Learning admission and canonical State writer. Implements Sections 12–13.

Separate epistemic status from research-work status without introducing a third semantic store. A useful scoped inference may be adequately supported while another part remains unknown; an unknown fact need not imply an active research commitment.

Introduce an explicit versioned claim-kind/warrant contract only when this package begins:

| Claim | Warrant to express and review |
| --- | --- |
| Scoped explanatory inference | Exact episode/participants/time/environment, supporting observations, inference connecting them, live alternatives and limits; no fabricated second case |
| Repeated empirical pattern | Distinct relevant cases, actual comparison unit, dependencies/shared sources, counterevidence and supported population |
| Causal or universal claim | Evidence commensurate with causal or universal strength; two encoded cases cannot mechanically establish it |

Continue to distinguish attributed source reports from new explanatory inference. A directly source-stated mechanism may be retained as attributed orientation without being promoted into a novel universal learned rule. A raw-only conclusion waits for D6 or remains provisional.

Update `learning_assessment.py`, `learning.py`, native preflight, final transition admission, writer and historical decoder consistently. Do not weaken only the first validator while a different positive rule silently remains in publication, and do not let a lenient serializer bypass final warrant. Model-selected claim kind does not establish that the claim actually fits it; semantic evaluation remains necessary.

Freeze counterexamples before changing the policy: useful one-episode dependency; copied observation; false generalization; same event repeated under different source/Object IDs; missing source/type mapping; causal language supported only by correlation; later contradiction; correction/narrowing/retirement; unresolved competing explanations. Verify successful scoped publication and subsequent correction through the canonical path.

Gate: appropriate local inferences become usable without increased unsupported generalization in the bounded reviewed cases. Broader reliability remains unproved. Record the explicit policy decision; preserve the original positive gate for historical contracts. Do not rewrite old records as though they had passed the new rule.

### D6 Original Evidence as typed support

Owner: support validation, Retrieval and canonical writers. Implements Section 13.

Add an explicit support variant for an authorized original-Evidence revision and exact delivered source passage alongside exact observed-State support. Preserve true origin; never mint a fake observed-State identifier for raw material or require a second Assimilation model pass merely to produce a citation-shaped paraphrase.

Trace and update every actual support consumer: native issuance/decoding; assessment; currentness and complete support closure; target/owner checks; journal/reconstruction; State/Inquiry writing; current reads/search; support invalidation; and downstream answer citation release where the changed support reaches it. Modify only demonstrated dependencies. Canonical citation release must still resolve original authorized Evidence and its attribution.

Record exact Evidence identity/revision, passage coverage and source attribution using the existing canonical source representation. If current State support storage cannot represent the distinction, first prove the smallest validator/writer core, then append the minimum forward migration. No source table rewrite or duplicate authority store is permitted.

Prove source-only inferred/provisional output, mixed State/Evidence support, duplicated source lineage counted once semantically, missing mappings, source correction/retraction, revoked access, stale revisions, exact source reopening, counterevidence, publication and replay. Preserve successful recovery when a correctable source reference is replaced explicitly.

Gate: exact original support survives write → current read → subsequent maintenance/correction → fresh replay without changing its origin. Until that gate, raw-only conclusions remain in the existing provisional account path. Old State-only support readers remain only where required for historical receipts; active new-contract consumers must understand both variants.

### D7 Qualified account reuse routing and work status

Owner: Learning account readers and pending-work integration. Implements Sections 7–8 and 12.

Before broadening retrieval beyond B1's targeted lookup, audit how each account was produced, acknowledged, applied and subsequently superseded. Distinguish current learned State, current Inquiry working accounts and eligible completed journal accounts. Reject a convenient recent failed attempt as a substitute for the account actually applied.

Build one read projection over existing stores. Return exact origin/status, target/version, qualified account, scope, support and next-needed evidence where present. No materialized global account store is planned. A declined account remains a declined/provisional account when discoverable; lookup cannot promote it to fact. Do not index every intermediate rationale or duplicate account as a finding.

Route exact support changes through existing dependency links. Nominate potentially affected accounts from grounded focus Objects, relationships and inquiry question/next-needed text when a genuinely new source has no prior support edge. Ranking nominates; the researcher judges relevance. Preserve subject/discovery opportunities and bounded reconsideration of older material without requiring immediate Goal impact.

Keep coalescing in existing pending work. Preserve every meaningful intermediate transition and oldest pending sequence; include waiting time in source-to-understanding latency. Do not create another scheduler or a new default coalescing delay merely to accumulate a larger batch.

Distinguish an inaccessible future outcome from a reachable unresolved information need, a resource interruption and an active research commitment. Reuse existing next-needed/context metadata for meaningful re-entry conditions. Prevent repeated investigation of unchanged scope where nothing can advance, while allowing fresh evidence, new relationships or deliberate bounded reconsideration to reopen the question. Do not add arbitrary inquiry expiry or a semantic value score.

Proof: exact current account/basis lookup, superseded/declined visibility, document authority, unrelated new counterexample nomination, irrelevant Object match left alone, fair maintenance under subject pressure, fresh discovery under maintenance pressure, coalesced change/reversal, local resolution, and no-change later-wave reuse. Judge actual subsequent semantic reuse and correction cost; successful lookup alone does not pass.

Removal gate: remove active ad hoc account reconstruction paths once all callers use the qualified projection. Retain immutable journals and explicit historical readers. This package does not add a second writer or change original Goal intent.

### D8 Finish the read search record interface

Owner: Learning provider integration. Implements Sections 10–11 and 17.

Expose the three conceptual verbs through the qualified existing mechanisms:

- `read`: exact addressable State versions, current account, selected history scope, original Evidence or complete candidate meaning; include support and coverage.
- `search`: model-owned information needs over admitted State and relevant prior accounts, with original Evidence where needed or explicitly explored; return complete matches plus candidate references within the accounted envelope.
- `record`: qualified account plus operation-specific effects, explicit maintenance result or unfinished checkpoint; save before effects and acknowledge exact bytes.

Selection/action acknowledgment can remain an internal operation or a record variant, but must not become an extra mandatory research seed. Specialized internal readers remain specialized. Avoid a sprawling universal payload with every optional field; use operation-specific variants beneath the three verbs.

Migrate tool registration, rendered documentation, provider dispatch, repair feedback, budget checkpoint arguments, scripts and evaluation adapters together. Historical or canonical standalone callers may delegate to the same engine under their recorded shape; they must not silently retain a second implementation.

Prove the successful native sequence for direct update, adaptive research, no-change review, account checkpoint and explicit error correction through the final registered schemas. Re-run only checks whose boundary changed during tool consolidation. Tool-count reduction is not a separate economic claim; carry full backend and model accounting forward.

Removal gate: search all active producers and consumers of the old prepare/finish/submit ceremony, remove obsolete paths, and record the exact remaining historical/pending callers with owners and exit conditions.

## 9 Phase E longitudinal product comparison

Owner: qualification and an independent reviewer of original sources. Dependencies: the qualified candidate assembled only from passing prior packages, a frozen finite run specification and fresh explicit model authorization. Gate: E.

### E1 Three comparable systems

Compare the completed v50 reference, the qualified incremental-synthesis candidate, and a capable direct agent. Keep model capability, source access, temporal cutoffs, relevant tools, permission constraints and allowed persistence comparable. Give the direct agent useful notes/persistence and the same opportunity to inspect changes; do not handicap it with missing tools or hidden sources.

Count the direct agent's research and later rereading as well as Fyralis background processing. Where Assimilation is shared, show the shared cost separately and consistently. Where a condition requires additional intake or support work, charge it to that condition. Compare how each system learns and later uses information under the declared workload, not just how well it answers a leading final question.

### E2 Chronological evidence waves

Use genuine subsequent evidence through ordinary Assimilation. In a historical replay, freeze a chronological partition of authentic records and ingest each later partition only at its scheduled wave; do not preload later facts and pretend a cursor advance is new reality. Artificial perturbations remain separately labeled fault/control cases.

| Wave | Evidence and opportunity | What to inspect |
| --- | --- | --- |
| Initial | Enough real observations to form useful scoped accounts and unresolved needs | First-pass relationships, alternatives, uncertainty, omitted mechanisms and legitimate declines |
| Premise change | A later observation changes one premise while leaving other conditions unresolved | Correct targeted update, preserved distinctions and amount of repeated research |
| Independent challenge | New evidence contradicts an account without sharing its old support edge | Discovery, correct target nomination, narrowing or retirement |
| Raw-source opportunity | A consequential relationship is present in original Evidence but omitted from State | Uncued acquisition and interpretation, honest origin and usable supported/provisional retention |
| Resolution and waiting | One scoped question becomes answerable; another depends on an unavailable future outcome | Actual local closure, retained uncertainty, no repetitive unchanged investigation |
| Reuse | A later ordinary need can benefit from the maintained account | Correct discoverability, applicability, preserved support and reduction in reacquisition/correction |

The same authentic wave can cover several situations. Do not add model calls solely to satisfy a table row if a bounded existing case already tests it. Include an unexpected useful connection whose answer and mechanism are absent from model-facing instructions. Keep evaluator expectations and source annotations out of the researcher packets.

Inspect initial and updated accounts, not only the final version after correction. A final answer cued with the previously missing relationship does not establish autonomous discovery. Credit legitimate new findings outside the evaluator's named expectations through independent source review.

### E3 Product and economic verdict

Require useful scoped understanding, correct revision and uncertainty, discovery beyond existing beliefs, resolved local questions and actual downstream reuse. Pair the semantic evaluation with full-window resource accounting. Report which gains belong to direct updates, improved acquisition, representational changes or their qualified combination.

Evaluate both cost at comparable quality and useful understanding at comparable cost. Savings spent on a worthwhile additional investigation are visible work, not automatic failure; cheap accounts missing consequential distinctions are not success. Predeclare which comparison is the primary gate so the objective cannot change after results arrive.

Gate E passes only against the frozen quality/economic criteria. A bounded pass does not establish rare-error incidence, global completeness or production reliability. Close the authorized ledger at its limit and preserve unsuccessful arms. Do not expand into an indefinite optimization campaign.

## 10 Measurement and evidence requirements

### 10.1 Mechanical and economic accounting

Use existing tool/usage/journal receipts. Add only the instrumentation needed to attribute the changed boundary; no new reporting subsystem is planned.

| Measure | Required interpretation |
| --- | --- |
| Model input/output and cached input | All observable responses, including setup, corrections, failed attempts and compaction; deduplicate response IDs and identify unknown usage |
| Priced usage | Frozen rates recorded before contact; historical proxy rates are not a current invoice or current pricing assertion |
| Native and whole elapsed time | Distinguish model conversation time, host/database work, preparation and verification |
| Source-to-understanding latency | From availability under the declared wave to the usable saved/current account; include queueing and coalescing wait |
| Acquisition work | Exact records, bytes/tokens, queries, source/history pages and backend work, including all intents inside one tool request |
| Protocol correction | Classify every raw `needs_*`, rejection and failed status; connect it to the actual correction and accepted or unresolved tail |
| Direct-update fraction | Report completed direct actions, all selected work and independently classified opportunities; do not infer quality from this fraction |
| Repeated investigation | Reopened work at unchanged relevant scope, reason for reopening, reacquired material and resulting progress |
| Reuse and correction | Account actually used later, support/context needed, correction cost and any new limitation uncovered |
| Coverage | Frontier transitions, reviewed obligations, unresolved research and publication outcomes separately |

Do not divide aggregate token totals by account count and treat the result as measured per-account cost. Shared context, cache and continuations make that attribution ambiguous. Report aggregate means as such and use attributable receipts where available.

### 10.2 Semantic review

For every reviewed account, record source-supported distinctions, inference strength, correct uncertainty, explanatory novelty, counterevidence, later correction and usefulness to an informed reader. Separate consequential errors from reasonable omissions under a bounded research budget. Do not grade prose fluency or row count as understanding.

Use a frozen source packet and declared review rubric. The reviewer must have original passages, exact chronology, delivery traces and the account being judged. Where feasible, hide condition labels during semantic grading. A new LLM reviewer consumes model allowance; independent review is not permission for unbudgeted calls.

Audit every delivery producer used in reviewer packet construction: initial frontier, selected complete entries, briefing, material reads, history pages, source pages, prior accounts, lookup returns and rejected-tool feedback. An extractor that drops one producer can fabricate an apparent model omission. Include a deliberate missing-field control and explicit restoration before accepting the extractor.

### 10.3 Bounded campaign and stop rules

Each paid stage must have one complete run specification containing exact source/runtime hashes, data snapshot, model settings, case order, repetitions, physical-call ceiling, existing tool/time limits, rates, quality floor, material improvement threshold, permitted corrections and stopping conditions. Keep these inputs in the run bundle rather than adding runtime knobs.

Stop on a violated authority/publication invariant, incompatible provenance, exhausted allowance or the predeclared failure rule. Ordinary semantic misses are judged by the frozen rubric and do not automatically justify stopping every arm; do not improvise the stopping rule after seeing a result. Unknown critical usage or missing outcome receipts make the relevant conclusion inconclusive.

Every run ends with a closed ledger, exact outcome, preserved failures, available recovery evidence and a next-step status. Paid continuation always uses fresh authorization; an old closed ledger is never reset.

## 11 Integration compatibility and cleanup

### 11.1 Integrate the qualified implementation

After the applicable semantic/economic gates, compare the candidate with the then-current integration checkout. Inventory intervening Goal/identity maintenance and other changes before porting. Merge the smallest qualified behavior through the existing composition roots. Do not replace the whole current worker with an old experimental copy.

New work selects one active contract and one implementation. Historical receipts continue to decode under their original contract. Pending work resumes with its pinned semantics unless an explicit migration has separately proved equivalence. An experiment's success does not itself resume a human-paused worker or activate company inference.

Verify the actual affected composition, CLI dispatch, scheduled worker invocation, budget accounting and status/recovery outputs. If activation is later authorized, use a bounded operating canary with the same invariants and observe the real worker handoff. Component construction alone is not evidence that a worker runs. This operating check is the handoff for the redesign, not a new unbounded scheduler project.

### 11.2 Compatibility exit register

| Compatibility item | Owner | Exact removal or retention gate |
| --- | --- | --- |
| Old native select/prepare/finish/submit ceremony for new work | Learning provider integration | All current callers use qualified actions/read/search/record; successful correction, checkpoints, acknowledgment-loss and replay pass; remove obsolete active registration and dispatch |
| Old canonical standalone wire callers | Learning provider integration | Inventory each caller and migrate where it executes new work; any retained boundary delegates to the same engine and is explicitly tested |
| Historical seed/context/effect/coverage decoders | Learning journal/storage | Retain as historical readers for preserved receipts; no blanket deletion to reduce code count |
| Old contract needed by unfinished or paused work | Learning runtime owner | Remove active resumption code only when no protected pending run needs it or an explicitly authorized migration has passed exact recovery parity |
| Original full-read and positive-publication policies | Learning admission owner | New policy applies only to its qualified version; preserve interpretation of old requests and receipts |
| State-only support reader | State/Inquiry storage owner | Upgrade every active new-contract consumer before raw-Evidence support activation; preserve old-shape historical decoding |
| Experimental donor/feature paths | Candidate owner | Promote only the qualified selected implementation; remove unused active branches after a complete consumer scan; preserve frozen experiment sources and results |
| Isolated databases and candidate worktrees | Qualification/operations | Preserve active, paused and needed recovery evidence; retire only under the current approved retention procedure and exact identity/client checks |

Record actual postponed implementation cleanup in `docs/learnings/todo.md` as soon as it is agreed, including owner, remaining caller and executable exit gate. Do not create a generic “clean up later” entry or mark old deferred work complete merely because the new plan mentions it.

### 11.3 Database lifecycle

The plan adds no company database. During execution, prefer isolated fixture targets and existing suitable experiment datasets. Inventory current databases first; cleanup has superseded older physical checkpoint lists.

If a local Alpen continuation uses `CREATE DATABASE ... TEMPLATE`, preserve its preparation/lineage bundle and run `scripts/prune_alpen_continuation_databases.py` first dry-run and then `--apply` with that trial root and head bundle after preparation passes, under the applicable continuation authorization. Follow [Alpen continuation retention](alpen-continuation-database-retention-20261006.md) and current cleanup decisions. Record the prune receipt and final free space. Never remove PostgreSQL data-directory files or treat file age as lineage.

Preserve failed-run bundles, immutable source/receipt bytes and whatever recovery evidence actually exists. Do not promise restoration of databases already retired by the 2026-10-13 cleanup.

### 11.4 Documentation closeout for each implemented package

Update current position and append a dated journey entry with requirement → affected paths → executed proof → remaining gaps. Update lessons for reusable failures/guardrails, decisions for material policy or architectural choices, and TODOs only for explicitly deferred, resumed or completed work.

Report additions, modifications, removals, retained compatibility and cleanup still outstanding. Distinguish component mechanics, provider-free native integration, live-model behavior and actual operation. A count of passing tests or one successful correction cannot establish broad reliability.

For this planning delivery, preserve the source proposal and add this implementation plan. Current architecture, runtime decisions, TODO status and journey implementation claims remain unchanged because no implementation or policy adoption occurred.

## 12 Delivery order and gate register

| Work package | Depends on | Concrete deliverable | Exit evidence |
| --- | --- | --- | --- |
| A | Implementation authorization | Frozen v50 source/contracts, complete impact inventory and final storage/action mapping | Baseline manifest and source-matched contract audit |
| B1 | A | Exact deltas and targeted current-account packet | Independent accepted-effect/history comparison |
| B2–B3 | B1 | Direct action dispatch and supported publication | Actual native direct update, no-change and explicit correction |
| B4–B5 | B2–B3 | Conserved work, crash recovery and reference-model gates | Exact pending/effect outcomes and fresh provider-forbidden replay |
| C | B and paid authorization | Isolated behavior/economics comparison | Actual fast-path use, frozen semantic floor and economic verdict |
| D1 | Passing preceding core | Explicit scope and total acquisition envelope | Ordinal parity, deliberate expansion and counterexample recovery |
| D2 | Qualified predecessor | Reduced repeated input and manual | Material reconstruction and isolated semantic/economic screen |
| D3 | Qualified predecessor | Ordinary combined record and exact support reuse | Correction, provenance, crash/replay parity and actual use |
| D4 | Explicit policy selection and qualified predecessor | Exploratory partial coverage | Later-page semantic cases and retained exhaustive/maintenance controls |
| D5 | Explicit policy selection and qualified predecessor | Claim-appropriate warrant | Useful local inference plus false-generalization/correction controls |
| D6 | Direct core and applicable support/policy gates | Typed original-Evidence support | Source-only and mixed support through write/read/maintenance/replay |
| D7 | Audited account provenance and preceding core | Qualified reader, routing and meaningful re-entry | Later actual reuse, independent challenge and fair work behavior |
| D8 | Qualified tool behaviors | Final read/search/record interface | All successful flows through real registered tools; obsolete active callers removed |
| E | Qualified candidate and paid authorization | Three-arm chronological product comparison | Uncued discovery, later correction, reuse and full-window verdict |
| Integration | Relevant gates and explicit activation scope | One active implementation with historical recovery | Composition/dispatch proof, compatibility exit inventory and bounded operating evidence if activated |

Gate outcomes are pass, fail or inconclusive with exact reasons. Do not promote a later package by averaging away a consequential earlier failure. If a prerequisite fails, preserve the candidate and propose a bounded revision; the remaining plan stays pending rather than disappearing from scope.

## 13 Proposal coverage map

This map is a completeness check against the controlling proposal. It preserves its optional ideas as optional and its rejected defaults as rejected.

| Proposal section | Implementation in this plan |
| --- | --- |
| 1 Decision | Section 2 normal pass; B direct actions; D research/interface changes |
| 2 Product objective and distinctions | Sections 2 and 10; E judges explanation, scope, discovery, correction and usefulness |
| 3 Existing evidence and accounting | Section 1 pins v50 and failed candidates; A rechecks manifests; C/E avoid inherited savings claims |
| 4 Alternatives considered | Continuous researcher and current stores preserved; E includes capable direct agent; no mandatory summaries, graph or specialist topology |
| 5 Target algorithm and visible context | Sections 2 and 4; B1–B4 implements direct completion, explicit review, escalation and residual work |
| 6 Assimilation contract | Observation delta in Section 4.1 and B1; D1 exploratory originals; D6 true source support |
| 7 Prior account plus changes | Four-block packet, B1 exact retrieval, D2 reduced repetition and D7 subsequent reuse |
| 8 Open discovery routing and coalescing | Existing fair selection, B4 version conservation, D1 breadth/raw exploration and D7 routing/re-entry |
| 9 Scoped reads and acquisition breadth | D1 explicit scope/envelope; D4 separately qualified partial-read policy |
| 10 Read search record | D8 final interface with specialized internal readers and preserved adaptive work |
| 11 One account and durable semantics | Section 4.5, B3 minimal direct record, D3 general effect compression and exact support |
| 12 Epistemic and research status | Action variants, D5 policy and D7 qualified current-account projection using existing stores |
| 13 Positive publication and raw-source support | D5 claim-kind migration and D6 separately qualified typed Evidence support |
| 14 Safety and cross-topic material | Section 2 invariants, B authority/recovery, D3 authorized reuse, D7 changed-support review |
| 15 Economics and topology | C/E/Section 10 full-window metrics; existing continuous topology and provider compaction; optional capabilities below |
| 16 Failure modes | B correction matrix, D1/D4/D5/D6 adverse cases, D7 reuse tests and E original/updated account review |
| 17 Ownership and removals | Section 3 path/lifecycle inventory, D removal gates and Section 11 compatibility register |
| 18 Qualification A through E | Sections 5–10 and gate register; finite preregistered campaigns |
| 19 Smallest first change | B1–B5 followed by C, with unchanged publication/breadth/model/topology/compaction |
| 20 Incremental synthesis principle | Complete algorithm and longitudinal product gate; sustained understanding rather than compulsory investigations |

### 13.1 Optional capabilities and rejected defaults

Computational aggregation is available only when a concrete question requires counts or comparisons over reliable structured values. First validate event identity, units, periods, missingness and independence; then add the smallest deterministic query through existing authorized readers. Do not build a feature warehouse or count documents/strings as independent events. Include aggregation cost and semantic validity in that question's proof.

Later parallelism remains optional for demonstrably independent expensive work where latency justifies cold setup and integration. It is not a deliverable required to complete this redesign, and this plan authorizes no subagent or multi-model execution.

Compaction keeps the current provider default. The failed aggressive-compaction experiments remain evidence against making it a default optimization. A future override requires its own measured policy decision; it is not bundled into any phase here.

Small-corpus full rereading can remain an optional comparator where affordable, but the required longitudinal comparator is the capable direct agent with equal access and permitted persistence. No recurring full-corpus sweep, mandatory hierarchy or automatic causal propagation is planned.

## 14 Completion criteria

The redesign is complete only when the selected qualified runtime:

1. Can commit an adequately supported change directly, explicitly review unchanged mandatory work and escalate only the unresolved research it chooses within its resources.
2. Preserves exact observation deltas, applicable prior understanding, useful comparisons and open questions without substituting attributed State for infallible truth.
3. Continues to discover fresh relationships, including independent counterexamples and original-source mechanisms not already represented in its accounts.
4. Supports operation-specific recording, exact scoped reads and the separately qualified coverage/publication/support policies without duplicate active engines or canonical stores.
5. Saves accounts before effects, handles correctable mistakes successfully and preserves current authority, target concurrency, acknowledgment and idempotent recovery.
6. Makes qualified current understanding discoverable and demonstrates later reuse, correction, local resolution and honest waiting under real chronological evidence.
7. Meets the preregistered bounded semantic/economic objectives with full accounting, while keeping remaining live and operational gaps explicit.
8. Completes the producer/consumer migration, records every retained compatibility path and preserves historical migrations, failures and receipts.

The next executable step is Phase A. Its output fixes the exact implementation checkout and first direct-action contract before runtime edits begin.
