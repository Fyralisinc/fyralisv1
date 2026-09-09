# Rook: investigative root-cause analysis

September 9, 2026. Scope: the completed 78-record, supplied-identity run `rook-v4-format-recovery-v1/live-1713e4281201`, including inherited attempts, recoveries,13 checkpoint questions and SEARCH01. This is an investigation, not an implementation or live rerun.

## Core diagnosis

The main problem is a mismatch between what the system mechanically establishes and what the product needs to preserve. The executable checks establish access, issued references, identity authority, legal transitions and supporting-source availability. They do not establish that a rewritten State retained every still-material qualification, or that an answer covered every material part of the user's question. Those tasks remain with the same model producing the text.

Meanwhile, mechanical checks can block an entire proposal for a surface reference problem, report only the first problem inside one mutation, and consume the only repair before another independently detectable error is surfaced. Optional Learning is then executed synchronously before the ingestion checkpoint is released. The result is expensive, visible stopping on some minor defects alongside quiet acceptance of some meaning loss.

This is not one universal bug. The company fallback omission, genuine incorrect person attribution, overly literal quotation checks, incomplete inquiry support, temporal-bound loss and reasonable refusal to infer causality have different immediate causes. Treating them all as “the LLM failed” or all as “stupid mismatches” would produce the wrong repairs.

The company fallback is already implemented and its Rook caller has now been fixed. Nothing here supports inventing a new company ownership architecture.

## Evidence and proof boundaries

I inspected the saved requests and actual model responses, all11 error-marked semantic attempts, the prior semantic-review snapshots, current implementation paths, source identity metadata, and provider progress logs. I also ran a pure, provider-free grounding probe over the actual failed statement and its actual38 issued candidate names. No runtime, source fixture, database state or original receipt was changed during this investigation.

The artifact `artifacts/evaluation/rook-v4-root-cause-review-v1/diagnostics.json` preserves the error inventory, selected prompt-visibility measurements, the grounding probe, provider timings and hashes of the inspected original prompts/responses. The earlier semantic review retains the full State history and question adjudications.

Current code includes the subsequently fixed company fallback and earlier run-time recovery fixes. Saved requests establish what the live model actually received. I distinguish an observed outcome from a proposed explanation and from a verified counterfactual below.

The13 answers were not13 failures. All reached the main conclusion correctly. Six had varying degrees of missing detail under the manual rubric, some minor. In particular, “Did Mei take over Quarry?” was answered correctly; not restating every wider project-contact detail is not comparable to losing a staffing end date. The strongest evidence of a semantic defect is the State-history transition, not a percentage derived from these13 answers.

## 1. Whole-answer rewriting has no executable preservation obligation

### Exact failure chain

1. S027 proposes Priya pairing with Luis on cancellation/epochs through August7. Later records confirm the allocation's enactment and distinguish delivery from technical review.
2. Anchor `july_delivery_roles` version2 retains the August7 bound while correctly marking the proposed pairing as not yet reported enacted.
3. Physical060 receives that old State and the relevant source context. “August 7” is present in the95,958-character prompt. The model writes a new complete paragraph updating the July16 delivery arrangement and omits the end date.
4. The response triggers repair for pronouns in two calls. Physical061 corrects those reported issues but also omits the end date. The resulting version3 is accepted.
5. Physical078, answering Q009, has “Aug 7” in its104,271-character prompt through source Evidence, even though current State no longer contains it. The answer omits it too.

This rules out three easy explanations: the end date was not unavailable, the historical evidence was not deleted, and the final answer was not forced to omit it by retrieval. The loss happened first in synthesis and was independently repeated in answering.

### Why the architecture permits it

The State contract explicitly instructs the model to preserve qualifications and to write the complete resulting answer, not a patch (`semantic_loop/prompts.py`, around lines137–207). It already says the right thing in prose. Adding “preserve dates” again is therefore not a demonstrated solution.

REVISE admission validates the predecessor, target authorization, grounding, basis, epistemic ceiling, temporal admissibility and transition legality (`semantic_loop/admission.py`, around lines926–1000). `support_mode=extend` retains predecessor support and identity authority; it does not splice predecessor meaning into the new sentence or verify that every continuing qualification remains. Both060 and061 used extend. Preserving evidence lineage is not the same operation as preserving its meaning in current orientation.

The new paragraph is also well below the1,980-character entry limit. A hard output-size limit did not force the omission. Prompt length may increase selection difficulty, but this run does not causally establish a context-length effect.

### Deeper cause

The unit of persistence is a coherent, independently changing question, but the unit of revision is a replacement paragraph. Several qualifications can change independently inside that paragraph. The system relies on the generator to decide which clauses remain operative, without a separately assessed preservation obligation. The user expects semantic continuity; the runtime guarantees a legal, grounded replacement.

The narrow next experiment should compare the predecessor, new sources and proposed replacement and ask which material conditions changed, survived or were explicitly superseded. It should first prove benefit on this exact transition and negative controls where a bound really changes. This does not require a permanent schema for every clause or an extra evaluator on every operation.

## 2. Reference validation confuses some grammatical form with unresolved identity—and hides independent errors

### A reproduced surface-form failure

Physical047's Loom statement includes a first sentence naming Loom, followed by: “The review requires comparison …; it permits a negative result …”. The deterministic grounder reports `unresolved_reference[it]`.

`objects/resolution.py` scans pronouns and treats one as locally harmless only when an issued name precedes it within the same punctuation-delimited sentence. “The review” is not the full issued name. The heuristic does not resolve the discourse referent.

Using the actual38 issued candidates, I reproduced the rejection. Changing just the period before “The review requires” to a semicolon removes the unresolved result. This probe tests only the grounder; it does not establish that the whole proposal should pass other admission checks. It does establish that this diagnostic changes with sentence punctuation while the relevant meaning remains the same.

### The second error was real

Physical047 also attributes S125's request for switch-time annotations to Sara Kim. Physical048 preserves that attribution. S125's native author is **U11, Ben Okafor**, and its only explicit bound person mention is Nikhil. Sara was not authorized by the cited basis. Rejecting that attribution protected the data.

The important ordering defect is in `admit_language`: unresolved references raise before unauthorized-person checks (`semantic_loop/admission.py`, around lines795–837). The runtime can collect issues across sibling calls, but this function stops at the first category within a mutation. Therefore the model receives the pronoun error, repairs it, then receives the attribution error. `max_semantic_repairs=1` makes the second rejection terminal (`app/companyyear.py:239`; `semantic_loop/runtime.py`, around lines689–725).

This was not simply a model creating a new mistake during repair: the incorrect Sara attribution was already in047. One pre-existing error hid another until the repair allowance was gone. Nine proposed calls, including valid siblings, did not become a successful batch because the unresolved State mutation remained mandatory. The eventual fresh workflow attempt049 succeeded, but regenerated the proposal rather than resolving all known problems in one informed repair.

### Deeper cause

The system's repair unit and diagnostic unit are misaligned. It spends a bounded semantic repair on whatever check happens to raise first. A sentence heuristic can consume that budget before an independently detectable identity error is reported. Increasing retries hides the ordering problem at additional model cost.

The immediate design target is to expose independent diagnostics together where possible and keep the repair within the invalid mutation. Do not fix this by allowing unsupported person attribution or blindly ignoring every pronoun.

## 3. “Supplied identities” is not complete attribution context

Automatic identity discovery was disabled, but semantic admission still grounds names and checks them against cited Evidence bindings. That is intentional and necessary. The demo did not bypass the whole identity-authority boundary.

The fixed adapter registers native authors and their source references (`scripts/rook_demo_inputs.py`, around lines105–134). However, its fixture generator adds first-person author bindings only for three reviewed messages: S004, S005 and S104 (`scripts/prepare_rook_demo.py`, around lines101–118). Author registration, a raw `author_locator`, and an authorized person binding used by State admission are different things.

Consequences visible in this run:

- S124 is authored by Farah, but the accepted Harbor State calls the respondent unidentified after an attribution repair.
- S110 is authored by Alex Chen, but its accepted feed-reconnect State uses an unidentified reporter.
- S125 carries author U11 while the model names Sara; the guard correctly rejects it.
- S106 explicitly mentions Ben, while its author is Ilya; S107 has no body bindings. Their collaboration is less well represented than the central project stories. The sparse bindings establish a plausible upstream contributor, not proof that they alone caused the missing State.

This undercuts a tempting conclusion from the test: supplied identities do not yet isolate “everything except identity” perfectly. Some who-did-what information still depends on a narrow fixture reference policy and on whether the source author is exposed as an authorized attribution subject.

The appropriate next investigation is native-author propagation into semantic attribution, with quoted speech and reported third-party acts as negative controls. Binding every “I” or granting authors ownership of all mentioned work would be wrong. Trusted source authorship should be usable as source authorship; it should not become blanket authority over the content's participants.

## 4. Other hard checks are useful proxies, not complete semantic tests

### Temporal regression

At the July10 checkpoint, newer Slack/Jira material was assimilated before the older corrected Notion revision was reconciled. Physical027 proposed the corrected7% interpretation using the Notion basis. Its two revisions were rejected as `object_state_temporal_regression`;028 added later supporting material and reframed the wording, then passed.

`validate_current_basis` compares reliable source timestamps, with a special case for direct source revision. This protects against stale rollback, but it does not compare the propositions expressed before and after. It can also create friction when an older document provides compatible context for an already current conclusion. “Source older” and “answer regressed” are not interchangeable propositions. The observed repair does not justify removing the guard; it identifies the need for a control that distinguishes contextual extension from replacement by stale claims.

### Literal Learning quotation

The inherited005 response failed because an exact source clause began lowercase “the” after a separator while the copied clause began “The.” The supplied observation IDs and substantive words were valid. Literal substring matching was stronger than the intended requirement of faithful quotation. The narrow whitespace/initial-case repair is already in place and retained the original bytes.

**Additional reproducible inconsistency:** that repair only changed the first scientific basis validator. `learning_assessment.py:94` still uses literal substring matching; the learned-belief path calls it at `scientific_learning.py:2787`, and `learning.py:1629` also consumes it. With the actual005 observation references, the first validator now passes while this later assessment still reports `observation_quote_not_supported`. The original response was an investigation, so this is an alternate-path probe, not a claim that the live recovery subsequently failed. The finding demonstrates why a local formatting fix is not yet a consistent end-to-end contract. Other rejection reasons in the probe concern the original investigation lacking learned-belief proof and are expected.

Together these cases show why passing admission must not be described as a proof of complete semantic correctness: some checks approximate truth-sensitive requirements through observable syntax or metadata. They are necessary controls, but the approximation must be kept explicit.

## 5. The Learning failure mixed an inquiry's motivation with evidence proving its hypothesis

The rejected record36 seed asks whether capture gaps can coexist with passing engine-local acceptance thresholds while failing to establish end-to-end correctness.

Physical022 and023 correctly observe that there are no completed comparable reruns. They return an investigation, keep `assessment.cases=[]`, and put the relevant gap/threshold/reset-plan references in `related_entry_version_ids` and explanatory prose. The validator rejects both because an investigation requires actual observation references under its assessed cases. References in the related list do not establish an investigation's basis.

The code allows an investigation to be grounded in an observed gap without pretending the hypothesis is proven (`scientific_learning.py`, around lines590–613). But the saved prompt heavily organizes assessment around actual comparison cases, warns against manufacturing cases, and says unresolved cases do not contribute establishing basis. It does not explain the inquiry-support distinction with the precision needed in this example. The model follows a defensible scientific intuition—do not pretend an unrun experiment is an observed case—but fails the required location and meaning of support.

This is not evidence that the proposed likelihood relationship was true. Nor should we fabricate successful reruns to satisfy the schema. It is a mismatch between the requested comparison unit and the evidence needed merely to retain an inquiry about it.

### Why retry did not repair it

The provider wraps reference/assessment validation failures as `CodexCliProtocolError`. The recovery path reissues the exact frozen request without the rejected output and a targeted diagnostic. That is a sensible shape for a settled transient transport retry; it supplies no new information for correcting a semantic contract misunderstanding. Both attempts return the same empty-cases structure.

The demo wrapper eventually contains the failure as `admission_rejected`, preserving evidence and publishing nothing unsupported. This is a valid operational containment result, not a successful semantic repair or proof that the product core already isolates all optional Learning failures.

I ran a pure counterfactual on022: its original empty cases fail basis validation; adding the already-issued Lens gap as an observation, with grounding/falsification/counterexample all false, passes that basis validator for an investigation. Switching the same output to learned_belief fails for lack of observed establishing support. No fictitious rerun is needed. This proves the distinction at the basis boundary only, not full investigation persistence.

A focused corrective test should require a valid inquiry grounded in the observed gap while continuing to reject an empirical conclusion from that same insufficient comparison. This is a smaller and more diagnostic gate than another whole-company run.

## 6. Useful patterns were repeatedly proposed without becoming reusable knowledge

The record36,50 and60 seeds revisit missing run context across Loom, Quarry, Relay and Anchor. These are not identical hypotheses: their populations and outcomes change. But they overlap strongly in the operational insight and repeatedly require similar inspection.

Two causes must be separated:

1. The record60 no-candidate decision explicitly says a narrow cross-case association has support but no suitable owner. The Rook caller supplied `fallback_owner_object_id=None`, and the actual candidate list lacked Rook Systems. The normal CompanyYear path and core reserved company slot already existed. This demo wiring defect is now fixed; its live effect is not yet qualified.
2. Several other seeds ask strong comparative questions—whether something is “more likely,” predicts a p99 benefit, or reduces failed milestones—while the short history supplies only one episode or lacks a comparison group. Refusing to learn those claims is appropriate. A company fallback would not manufacture those observations.

The deeper product question is the distinction between an empirical generalization and a useful bounded observation about this company. “Three validation attempts lacked necessary run context” can be useful before proving that a proposed checklist causes higher success rates. The current prompts permit added understanding from comparisons; the review does not prove that the architecture forbids this weaker form. The observed discovery behavior nevertheless often escalates known incidents into stronger prospective comparisons that cannot yet be resolved.

This creates a feedback path: incomplete or lossy observed State limits what Learning can inspect; Learning Search retrieves observed State history, not raw Evidence; unresolved comparisons return inquiries or no-candidate; later State updates stimulate related proposals again. History can recover an omitted current clause if it existed in an earlier version, but a quiet fact never admitted into any State is outside this Learning Search path.

There were22 outcomes:18 investigation outcomes representing16 distinct investigation IDs,3 no-candidate outcomes,1 rejection, and zero learned beliefs. These counts show work performed, not22 pieces of new company knowledge. “Zero learned beliefs” has mixed causes and is not itself a universal quality failure.

## 7. Answer omissions are a second synthesis loss, not uniformly a retrieval failure

Actual prompt checks establish:

- Q009/physical078 contains “Aug 7.”
- Q063/physical071 contains “same bad switch.”
- Q011/physical080 contains callback-lifetime diagnosis and acceptance information.
- Q002/physical012 contains Tidal material.

The model often gives a correct central answer and compresses away an available qualification or subpart. Better embeddings cannot recover a fact already visible but not used. Some missing detail can be recovered through better selection and explicit question coverage; other details in the manual rubric exceed what an ordinary concise answer must necessarily restate. Those should not all become runtime blockers.

Answer admission checks issued citations, State-basis declarations, complete supporting handles and visibility (`semantic_loop/runtime.py`, around lines1699–1758). That establishes reference eligibility and support accounting. It does not compare the answer against a semantic checklist of the user's requested distinctions. The prompt already instructs answering every supported part and preserving dates/modality; the omission persists despite that guidance.

Late question prompts are roughly98,000–104,000 characters. Current State repeats overlapping Anchor/Harbor/research context across entries. This is a plausible contributor to attention and prioritization load, not a proven cause: no paired smaller-context experiment has been run. Replacing the model or increasing context would not by itself establish the missing coverage behavior.

SEARCH01 remains a positive control. Its initial prompt identified the source through a State support handle but lacked the exact quoted wording. Search supplied that wording, and the answer used it with a citation. It demonstrates useful source-detail retrieval, not discovery of a previously unknown source.

## 8. Operational coupling amplifies all of the above

The completed run's progress log records **zero provider timeouts**. There were81 external attempts plus one retained-response replay. Completed provider time totals approximately74.6 minutes:

| Stage | Calls | Provider minutes |
|---|---:|---:|
| Assimilation, reconciliation and answering |31|35.4|
| Learning discovery |7|8.6|
| Learning hypothesis assessment |43|30.6|

These are logged provider-process durations, not total elapsed time or dollar cost. The longest completed semantic call was about248 seconds, below the300-second cap. Earlier separate runs did time out; attributing this completed run's delay to repeated timeouts would be wrong.

`Runtime.ingest` invokes Learning before returning the operation that advances the durable driver cursor. `_run_automatic_learning` waits for its seed outcomes, and `run_seed_batch` calls seeds sequentially. Thus roughly39 minutes of Learning provider work sit on the same path as reaching the next data checkpoint. A single optional inquiry's protocol failure can halt the demo after assimilation has already succeeded.

The deepest operational issue is not that all work must suddenly become concurrent. It is that “new records accepted,” “derived hypothesis processing complete,” and “checkpoint released” share one completion boundary. Recovery then requires understanding several ledgers and the demo wrapper instead of simply continuing from a durable mandatory-stage result. The original data are safe, but progress becomes fragile and recovery laborious.

## Prioritized repair gates

These are proposals, not implemented changes. The newly reproduced quote inconsistency should also be closed by using one faithful-quotation rule across both validators, with changed wording, negation and numbers retained as rejection controls; do not weaken learned-belief support requirements.

1. **Complete diagnostics on the actual047 proposal.** Surface both unresolved grammar and unauthorized Sara attribution before using a model repair. Preserve valid siblings and reject the false attribution. Do not merely enlarge the retry allowance.
2. **Preserve unchanged qualifications on060/061.** Demonstrate retention of the August7 bound under the July16 update, and correct replacement when a later source actually changes it. Test meaning, not only cited IDs or version increments.
3. **Align inquiry support on022.** The observed capture gap may motivate an inquiry; it cannot prove the proposed probability relationship. Make that distinction clear to the model and in the bounded repair feedback. Preserve original failures.
4. **Requalify company fallback only on the affected Learning cases.** The wiring is fixed. Verify actual owner candidates and the model's chosen scoped conclusion; do not force a belief because an owner now exists.
5. **Check source-author attribution as its own boundary.** Known author metadata should support correctly attributed reports without inventing mentions, confusing quotations, or assigning authors ownership of other people's acts.
6. **Measure answer completeness on selected questions with all needed facts already visible.** Separate mandatory requested distinctions from optional rubric detail. This isolates synthesis from retrieval and avoids making every terse answer a failure.
7. **Separate mandatory progress from optional Learning completion.** First prove recoverability and honest pending/rejected reporting with the existing durable records. Concurrency, new queues or background infrastructure are not prerequisites for that proof.

## What not to conclude

- Do not disable grounding to make the run pass: it caught a real wrong-person claim.
- Do not assume more embeddings, larger prompts or a longer timeout address these evidenced failures.
- Do not infer that16 investigations are16 validated discoveries, or that every no-candidate is a failure.
- Do not redesign ownership because this demo omitted an already-implemented fallback.
- Do not mistake preserved source evidence, legal State writes, call-free replay or passing component tests for proof of complete semantic understanding.

The next useful milestone is a small set of saved-case counterfactuals proving these boundaries work together. Another full run before those gates would mostly expose the same mismatch through different wording.
