# Fyralis reviewer brief: semantic fidelity, validation failures and Learning behavior

**Prepared September 9, 2026**  
**Review subject:** completed Rook demo run through July 17, 2026  
**Purpose:** obtain an independent diagnosis and a minimal, evidence-led repair plan

## What we are asking you to review

Fyralis is intended to build an evolving, evidence-grounded understanding of a company from Slack, Jira, Notion and meeting transcripts. It should understand projects, people, changing responsibilities, dependencies, corrections, open questions and higher-order patterns. We want more than plausible summaries: an answer should retain the scope, timing, uncertainty and attribution that make it true.

We recently completed a bounded live-model test after repeated validation and recovery problems. The final answers were generally sensible, but the investigation found silent loss of qualifications, fragile repairs, attribution gaps and limited conversion of useful cross-project observations into retained knowledge.

Please challenge both our implementation and the diagnosis in this brief. In particular, distinguish a legitimate conservative rejection from a broken contract, and a genuine semantic defect from an overly demanding evaluator expectation. We want the smallest repairs that address demonstrated causes. We do not want a new ontology, universal entity creation, an unbounded retry loop, or an additional LLM review layer on every operation without evidence that it is needed.

The examples and findings below are self-contained. Repository paths and artifact identifiers are supplied for follow-up audit; access to those files is not required to understand the cases. This brief contains synthetic company material, not an export of a real company's communications.

## Summary judgment for a first read

Our leading diagnosis is **uneven enforcement of the semantic contract**: references, support eligibility and transition legality are checked precisely, while preservation of material meaning is primarily delegated to the text-producing model. Repair ordering and synchronous Learning then amplify the operational cost of some failures.

The strongest findings are:

1. An assignment end date was visible in both revision and answer prompts but omitted from the accepted State and answer.
2. One failed proposal already contained both a pronoun diagnostic and a real incorrect attribution; sequential validation exposed them on separate attempts and exhausted the repair allowance.
3. A legitimate inquiry lacked support in the required structural location; an offline probe distinguishes valid inquiry motivation from insufficient support for a learned belief.
4. Two quotation validators disagree on the same harmless capitalization change. The downstream inconsistency remains.
5. The company fallback was missing only from the demo caller and has been repaired. Other Learning refusals remain scientifically appropriate because comparative evidence is absent.
6. Optional Learning consumed about 39 minutes of provider time on the checkpoint's critical path. The completed run had no provider timeouts.

The main uncertainty is which minimal intervention reliably preserves meaning without adding excessive schemas, model calls or machinery. The report does not establish that a larger model, smaller context or independent semantic reviewer would solve the problem; those require controlled tests.

## System and terminology

The implementation is a Python/PostgreSQL application. Its relevant flow is:

`source records → immutable Evidence → Object bindings → retrieval/context → assimilation or reconciliation → versioned Object State → Learning and cited answers`

- **Evidence:** an immutable source record with source identity, timestamps, revision information, access scope and provenance.
- **Object:** a persistent referent, such as a person, project, company or recurring document. It is not intended to be created for every noun or event.
- **Binding:** an authorized link from Evidence to an Object. Being registered in the system, being the source author and being authorized as a participant in a particular claim are not interchangeable.
- **State:** compact orientation for one Object, stored as entries answering independently changing material questions. An entry can contain a coherent paragraph with several qualifications. Previous versions remain available. State is not independent source Evidence; answers cite its establishing Evidence.
- **Assimilation:** applying new source material to the current representation.
- **Reconciliation:** reassessing the representation when revision or correction material arrives.
- **Admission:** executable checks governing whether a proposed operation may be persisted, including references, identity authority, access, support and transition legality.
- **Learning:** a separate process that discovers and tests candidate relationships over observed State history. It can produce no candidate, an unresolved investigation, a learned belief or an admission rejection. An investigation is not an established fact.
- **Company fallback:** an existing mechanism allowing an appropriately company-scoped learned claim to use the company Object when individual projects are unsuitable owners. It is a candidate, not an instruction to force every claim under the company.

The model proposes operations including ADD, REVISE, KEEP, SUPPORT and CLOSE. REVISE supplies the complete resulting paragraph. Its `extend` support mode carries predecessor support forward; it does not automatically merge the old wording with the new wording.

## Test company and exact run scope

Rook Systems is a synthetic, 25-person software company doing difficult engineering and research work. The full authored fixture spans two months. **This run covered only July 1–17: 78 records**, not the full two-month corpus.

The relevant projects were:

| Name | Role in the story |
|---|---|
| Harbor | A limited shadow pilot for Juniper Fleet, conditional on acceptance and separate from the customer's operational backend. |
| Anchor | Checkpoint/restart recovery, including epoch changes, acknowledgment lifetime and fault-injection acceptance. |
| Loom | Adaptive execution research, with a corrected benchmark and poor hot-key tail latency. |
| Quarry | Storage/cold-tier work, including a measurement missing its configuration and a bounded task handoff. |
| Lens | Reproducible captures, manifests and evaluation context. |
| Relay | SDK work for Tidal Instruments, including a pagination patch initially tested in the wrong environment. |
| Cedar | A research prototype outside Harbor's delivery commitment; it shares some research interactions with Loom. |

Automatic identity discovery/resolution was intentionally excluded using supplied identities and bindings. Deterministic name grounding and binding-based admission remained active. As discussed below, supplied identity metadata did not eliminate every attribution-context limitation.

| Run characteristic | Observed setting/result |
|---|---|
| Run ID | `live-1713e4281201`, under `rook-v4-format-recovery-v1` |
| Main model | `gpt-5.6-sol`, medium reasoning, through the Codex CLI provider |
| Embeddings | OpenAI `text-embedding-3-small`, 512 dimensions |
| Provider timeout | 300 seconds |
| Records and operations | 78 records; seven data checkpoints and 13 checkpoint questions |
| Supplemental check | One exact-source Evidence Search question, SEARCH01 |
| Model accounting | 82 budget attempts: 81 external attempts and one replay of a retained actual live response |
| Embedding accounting | 143 attempts |
| Maximum authorized budgets | 128 model attempts; 256 embedding attempts |
| State | 31 final entries, 56 versions, including 25 revisions |
| Learning | 22 seed outcomes: 18 investigation outcomes, 3 no-candidate outcomes and 1 admission rejection |
| Unique Learning investigations | 16; some investigation outcomes revisit an existing inquiry |
| Published learned beliefs | Zero |
| Replay | All 14 question replays used no additional model or embedding calls |
| Timeouts in this run's recorded provider log | Zero; earlier separate attempts had timed out |

The run eventually completed after corrections and an audited retry of a failed seven-record batch. It is not an untouched first-pass success. Failed receipts and prior database snapshots were retained. A demo-only recovery wrapper contained one invalid new Learning hypothesis rather than publishing unsupported conclusions.

## What worked, and how quality was assessed

The agent manually inspected the recorded answers against source material and evaluator distinctions; this was not a separate blinded human review or an independent model grading pass. All 13 answers reached the correct main conclusion. The manual classification was seven materially complete and six partial, with very different omission severities. This small, selected set is not a general accuracy estimate.

Positive examples include:

- The 41% local compute-stage result was corrected to 7% median improvement with ±6 percentage-point descriptive variation over five seeds, without calling that variation a confidence interval.
- Pausing a performance claim did not become cancellation of Loom research.
- Accepting an Anchor test handoff did not become accepting recovery correctness.
- Evan accepting a handoff on July 15 did not make him the effective owner before July 16.
- Mei taking QRY-32 did not become ownership of all Quarry work.
- An isolated restart test producing duplicate output did not become a claim of customer production data loss.
- The Relay pinned-example check passing did not become a claim that the SDK release had been published.

The following investigation asks why these strengths coexist with the recorded failures and omissions.

## Core diagnosis

The main problem is a mismatch between what the system mechanically establishes and what the product needs to preserve. The executable checks establish access, issued references, identity authority, legal transitions and supporting-source availability. They do not establish that a rewritten State retained every still-material qualification, or that an answer covered every material part of the user's question. Those tasks remain with the same model producing the text.

Meanwhile, mechanical checks can block an entire proposal for a surface reference problem, report only the first problem inside one mutation, and consume the only repair before another independently detectable error is surfaced. Optional Learning is then executed synchronously before the ingestion checkpoint is released. The result is expensive, visible stopping on some minor defects alongside quiet acceptance of some meaning loss.

This is not one universal bug. The company fallback omission, genuine incorrect person attribution, overly literal quotation checks, incomplete inquiry support, temporal-bound loss and reasonable refusal to infer causality have different immediate causes. Treating them all as “the LLM failed” or all as “stupid mismatches” would produce the wrong repairs.

The company fallback is already implemented and its Rook caller has now been fixed. Nothing here supports inventing a new company ownership architecture.

## Evidence and proof boundaries

I inspected the saved requests and actual model responses, all 11 error-marked semantic attempts, the prior semantic-review snapshots, current implementation paths, source identity metadata, and provider progress logs. I also ran a pure, provider-free grounding probe over the actual failed statement and its actual 38 issued candidate names. No runtime, source fixture, database state or original receipt was changed during this investigation.

The artifact `artifacts/evaluation/rook-v4-root-cause-review-v1/diagnostics.json` preserves the error inventory, selected prompt-visibility measurements, the grounding probe, provider timings and hashes of the inspected original prompts/responses. The earlier semantic review retains the full State history and question adjudications.

Current code includes the subsequently fixed company fallback and earlier run-time recovery fixes. Saved requests establish what the live model actually received. I distinguish an observed outcome from a proposed explanation and from a verified counterfactual below.

The 13 answers were not13 failures. All reached the main conclusion correctly. Six had varying degrees of missing detail under the manual rubric, some minor. In particular, “Did Mei take over Quarry?” was answered correctly; not restating every wider project-contact detail is not comparable to losing a staffing end date. The strongest evidence of a semantic defect is the State-history transition, not a percentage derived from these 13 answers.

## 1. Whole-answer rewriting has no executable preservation obligation

### Exact failure chain

1. S027 proposes Priya pairing with Luis on cancellation/epochs through August 7. Later records confirm the allocation's enactment and distinguish delivery from technical review.
2. Anchor `july_delivery_roles` version2 retains the August 7 bound while correctly marking the proposed pairing as not yet reported enacted.
3. Physical060 receives that old State and the relevant source context. “August 7” is present in the 95,958-character prompt. The model writes a new complete paragraph updating the July 16 delivery arrangement and omits the end date.
4. The response triggers repair for pronouns in two calls. Physical061 corrects those reported issues but also omits the end date. The resulting version3 is accepted.
5. Physical078, answering Q009, has “Aug 7” in its 104,271-character prompt through source Evidence, even though current State no longer contains it. The answer omits it too.

This rules out three easy explanations: the end date was not unavailable, the historical evidence was not deleted, and the final answer was not forced to omit it by retrieval. The loss happened first in synthesis and was independently repeated in answering.

### Why the architecture permits it

The State contract explicitly instructs the model to preserve qualifications and to write the complete resulting answer, not a patch (`semantic_loop/prompts.py`, around lines 137–207). It already says the right thing in prose. Adding “preserve dates” again is therefore not a demonstrated solution.

REVISE admission validates the predecessor, target authorization, grounding, basis, epistemic ceiling, temporal admissibility and transition legality (`semantic_loop/admission.py`, around lines 926–1000). `support_mode=extend` retains predecessor support and identity authority; it does not splice predecessor meaning into the new sentence or verify that every continuing qualification remains. Both 060 and 061 used extend. Preserving evidence lineage is not the same operation as preserving its meaning in current orientation.

The new paragraph is also well below the 1,980-character entry limit. A hard output-size limit did not force the omission. Prompt length may increase selection difficulty, but this run does not causally establish a context-length effect.

### Deeper cause

The unit of persistence is a coherent, independently changing question, but the unit of revision is a replacement paragraph. Several qualifications can change independently inside that paragraph. The system relies on the generator to decide which clauses remain operative, without a separately assessed preservation obligation. The user expects semantic continuity; the runtime guarantees a legal, grounded replacement.

The narrow next experiment should compare the predecessor, new sources and proposed replacement and ask which material conditions changed, survived or were explicitly superseded. It should first prove benefit on this exact transition and negative controls where a bound really changes. This does not require a permanent schema for every clause or an extra evaluator on every operation.

## 2. Reference validation confuses some grammatical form with unresolved identity—and hides independent errors

### A reproduced surface-form failure

Physical047's Loom statement includes a first sentence naming Loom, followed by: “The review requires comparison …; it permits a negative result …”. The deterministic grounder reports `unresolved_reference[it]`.

`objects/resolution.py` scans pronouns and treats one as locally harmless only when an issued name precedes it within the same punctuation-delimited sentence. “The review” is not the full issued name. The heuristic does not resolve the discourse referent.

Using the actual 38 issued candidates, I reproduced the rejection. Changing just the period before “The review requires” to a semicolon removes the unresolved result. This probe tests only the grounder; it does not establish that the whole proposal should pass other admission checks. It does establish that this diagnostic changes with sentence punctuation while the relevant meaning remains the same.

### The second error was real

Physical047 also attributes S125's request for switch-time annotations to Sara Kim. Physical048 preserves that attribution. S125's native author is **U11, Ben Okafor**, and its only explicit bound person mention is Nikhil. Sara was not authorized by the cited basis. Rejecting that attribution protected the data.

The important ordering defect is in `admit_language`: unresolved references raise before unauthorized-person checks (`semantic_loop/admission.py`, around lines 795–837). The runtime can collect issues across sibling calls, but this function stops at the first category within a mutation. Therefore the model receives the pronoun error, repairs it, then receives the attribution error. `max_semantic_repairs=1` makes the second rejection terminal (`app/companyyear.py:239`; `semantic_loop/runtime.py`, around lines 689–725).

This was not simply a model creating a new mistake during repair: the incorrect Sara attribution was already in 047. One pre-existing error hid another until the repair allowance was gone. Nine proposed calls, including valid siblings, did not become a successful batch because the unresolved State mutation remained mandatory. The eventual fresh workflow attempt 049 succeeded, but regenerated the proposal rather than resolving all known problems in one informed repair.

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

At the July 10 checkpoint, newer Slack/Jira material was assimilated before the older corrected Notion revision was reconciled. Physical027 proposed the corrected7% interpretation using the Notion basis. Its two revisions were rejected as `object_state_temporal_regression`;028 added later supporting material and reframed the wording, then passed.

`validate_current_basis` compares reliable source timestamps, with a special case for direct source revision. This protects against stale rollback, but it does not compare the propositions expressed before and after. It can also create friction when an older document provides compatible context for an already current conclusion. “Source older” and “answer regressed” are not interchangeable propositions. The observed repair does not justify removing the guard; it identifies the need for a control that distinguishes contextual extension from replacement by stale claims.

### Literal Learning quotation

The inherited005 response failed because an exact source clause began lowercase “the” after a separator while the copied clause began “The.” The supplied observation IDs and substantive words were valid. Literal substring matching was stronger than the intended requirement of faithful quotation. The narrow whitespace/initial-case repair is already in place and retained the original bytes.

**Additional reproducible inconsistency:** that repair only changed the first scientific basis validator. `learning_assessment.py:94` still uses literal substring matching; the learned-belief path calls it at `scientific_learning.py:2787`, and `learning.py:1629` also consumes it. With the actual 005 observation references, the first validator now passes while this later assessment still reports `observation_quote_not_supported`. The original response was an investigation, so this is an alternate-path probe, not a claim that the live recovery subsequently failed. The finding demonstrates why a local formatting fix is not yet a consistent end-to-end contract. Other rejection reasons in the probe concern the original investigation lacking learned-belief proof and are expected.

Together these cases show why passing admission must not be described as a proof of complete semantic correctness: some checks approximate truth-sensitive requirements through observable syntax or metadata. They are necessary controls, but the approximation must be kept explicit.

## 5. The Learning failure mixed an inquiry's motivation with evidence proving its hypothesis

The rejected record 36 seed asks whether capture gaps can coexist with passing engine-local acceptance thresholds while failing to establish end-to-end correctness.

Physical022 and023 correctly observe that there are no completed comparable reruns. They return an investigation, keep `assessment.cases=[]`, and put the relevant gap/threshold/reset-plan references in `related_entry_version_ids` and explanatory prose. The validator rejects both because an investigation requires actual observation references under its assessed cases. References in the related list do not establish an investigation's basis.

The code allows an investigation to be grounded in an observed gap without pretending the hypothesis is proven (`scientific_learning.py`, around lines 590–613). But the saved prompt heavily organizes assessment around actual comparison cases, warns against manufacturing cases, and says unresolved cases do not contribute establishing basis. It does not explain the inquiry-support distinction with the precision needed in this example. The model follows a defensible scientific intuition—do not pretend an unrun experiment is an observed case—but fails the required location and meaning of support.

This is not evidence that the proposed likelihood relationship was true. Nor should we fabricate successful reruns to satisfy the schema. It is a mismatch between the requested comparison unit and the evidence needed merely to retain an inquiry about it.

### Why retry did not repair it

The provider wraps reference/assessment validation failures as `CodexCliProtocolError`. The recovery path reissues the exact frozen request without the rejected output and a targeted diagnostic. That is a sensible shape for a settled transient transport retry; it supplies no new information for correcting a semantic contract misunderstanding. Both attempts return the same empty-cases structure.

The demo wrapper eventually contains the failure as `admission_rejected`, preserving evidence and publishing nothing unsupported. This is a valid operational containment result, not a successful semantic repair or proof that the product core already isolates all optional Learning failures.

I ran a pure counterfactual on 022: its original empty cases fail basis validation; adding the already-issued Lens gap as an observation, with grounding/falsification/counterexample all false, passes that basis validator for an investigation. Switching the same output to learned_belief fails for lack of observed establishing support. No fictitious rerun is needed. This proves the distinction at the basis boundary only, not full investigation persistence.

A focused corrective test should require a valid inquiry grounded in the observed gap while continuing to reject an empirical conclusion from that same insufficient comparison. This is a smaller and more diagnostic gate than another whole-company run.

## 6. Useful patterns were repeatedly proposed without becoming reusable knowledge

The record 36,50 and60 seeds revisit missing run context across Loom, Quarry, Relay and Anchor. These are not identical hypotheses: their populations and outcomes change. But they overlap strongly in the operational insight and repeatedly require similar inspection.

Two causes must be separated:

1. The record 60 no-candidate decision explicitly says a narrow cross-case association has support but no suitable owner. The Rook caller supplied `fallback_owner_object_id=None`, and the actual candidate list lacked Rook Systems. The normal CompanyYear path and core reserved company slot already existed. This demo wiring defect is now fixed; its live effect is not yet qualified.
2. Several other seeds ask strong comparative questions—whether something is “more likely,” predicts a p99 benefit, or reduces failed milestones—while the short history supplies only one episode or lacks a comparison group. Refusing to learn those claims is appropriate. A company fallback would not manufacture those observations.

The deeper product question is the distinction between an empirical generalization and a useful bounded observation about this company. “Three validation attempts lacked necessary run context” can be useful before proving that a proposed checklist causes higher success rates. The current prompts permit added understanding from comparisons; the review does not prove that the architecture forbids this weaker form. The observed discovery behavior nevertheless often escalates known incidents into stronger prospective comparisons that cannot yet be resolved.

This creates a feedback path: incomplete or lossy observed State limits what Learning can inspect; Learning Search retrieves observed State history, not raw Evidence; unresolved comparisons return inquiries or no-candidate; later State updates stimulate related proposals again. History can recover an omitted current clause if it existed in an earlier version, but a quiet fact never admitted into any State is outside this Learning Search path.

There were 22 outcomes: 18 investigation outcomes representing 16 distinct investigation IDs, 3 no-candidate outcomes, 1 rejection, and zero learned beliefs. These counts show work performed, not22 pieces of new company knowledge. “Zero learned beliefs” has mixed causes and is not itself a universal quality failure.

## 7. Answer omissions are a second synthesis loss, not uniformly a retrieval failure

Actual prompt checks establish:

- Q009/physical078 contains “Aug 7.”
- Q063/physical071 contains “same bad switch.”
- Q011/physical080 contains callback-lifetime diagnosis and acceptance information.
- Q002/physical012 contains Tidal material.

The model often gives a correct central answer and compresses away an available qualification or subpart. Better embeddings cannot recover a fact already visible but not used. Some missing detail can be recovered through better selection and explicit question coverage; other details in the manual rubric exceed what an ordinary concise answer must necessarily restate. Those should not all become runtime blockers.

Answer admission checks issued citations, State-basis declarations, complete supporting handles and visibility (`semantic_loop/runtime.py`, around lines 1699–1758). That establishes reference eligibility and support accounting. It does not compare the answer against a semantic checklist of the user's requested distinctions. The prompt already instructs answering every supported part and preserving dates/modality; the omission persists despite that guidance.

Late question prompts are roughly 98,000–104,000 characters. Current State repeats overlapping Anchor/Harbor/research context across entries. This is a plausible contributor to attention and prioritization load, not a proven cause: no paired smaller-context experiment has been run. Replacing the model or increasing context would not by itself establish the missing coverage behavior.

SEARCH01 remains a positive control. Its initial prompt identified the source through a State support handle but lacked the exact quoted wording. Search supplied that wording, and the answer used it with a citation. It demonstrates useful source-detail retrieval, not discovery of a previously unknown source.

## 8. Operational coupling amplifies all of the above

The completed run's progress log records **zero provider timeouts**. There were 81 external attempts plus one retained-response replay. Completed provider time totals approximately 74.6 minutes:

| Stage | Calls | Provider minutes |
|---|---:|---:|
| Assimilation, reconciliation and answering |31|35.4|
| Learning discovery |7|8.6|
| Learning hypothesis assessment |43|30.6|

These are logged provider-process durations, not total elapsed time or dollar cost. The longest completed semantic call was about 248 seconds, below the 300-second cap. Earlier separate runs did time out; attributing this completed run's delay to repeated timeouts would be wrong.

`Runtime.ingest` invokes Learning before returning the operation that advances the durable driver cursor. `_run_automatic_learning` waits for its seed outcomes, and `run_seed_batch` calls seeds sequentially. Thus roughly 39 minutes of Learning provider work sit on the same path as reaching the next data checkpoint. A single optional inquiry's protocol failure can halt the demo after assimilation has already succeeded.

The deepest operational issue is not that all work must suddenly become concurrent. It is that “new records accepted,” “derived hypothesis processing complete,” and “checkpoint released” share one completion boundary. Recovery then requires understanding several ledgers and the demo wrapper instead of simply continuing from a durable mandatory-stage result. The original data are safe, but progress becomes fragile and recovery laborious.

## Prioritized repair gates

These are proposals, not implemented changes. The newly reproduced quote inconsistency should also be closed by using one faithful-quotation rule across both validators, with changed wording, negation and numbers retained as rejection controls; do not weaken learned-belief support requirements.

1. **Complete diagnostics on the actual 047 proposal.** Surface both unresolved grammar and unauthorized Sara attribution before using a model repair. Preserve valid siblings and reject the false attribution. Do not merely enlarge the retry allowance.
2. **Preserve unchanged qualifications on 060/061.** Demonstrate retention of the August 7 bound under the July 16 update, and correct replacement when a later source actually changes it. Test meaning, not only cited IDs or version increments.
3. **Align inquiry support on 022.** The observed capture gap may motivate an inquiry; it cannot prove the proposed probability relationship. Make that distinction clear to the model and in the bounded repair feedback. Preserve original failures.
4. **Requalify company fallback only on the affected Learning cases.** The wiring is fixed. Verify actual owner candidates and the model's chosen scoped conclusion; do not force a belief because an owner now exists.
5. **Check source-author attribution as its own boundary.** Known author metadata should support correctly attributed reports without inventing mentions, confusing quotations, or assigning authors ownership of other people's acts.
6. **Measure answer completeness on selected questions with all needed facts already visible.** Separate mandatory requested distinctions from optional rubric detail. This isolates synthesis from retrieval and avoids making every terse answer a failure.
7. **Separate mandatory progress from optional Learning completion.** First prove recoverability and honest pending/rejected reporting with the existing durable records. Concurrency, new queues or background infrastructure are not prerequisites for that proof.

## What not to conclude

- Do not disable grounding to make the run pass: it caught a real wrong-person claim.
- Do not assume more embeddings, larger prompts or a longer timeout address these evidenced failures.
- Do not infer that 16 investigations are16 validated discoveries, or that every no-candidate is a failure.
- Do not redesign ownership because this demo omitted an already-implemented fallback.
- Do not mistake preserved source evidence, legal State writes, call-free replay or passing component tests for proof of complete semantic understanding.

The next useful milestone is a small set of saved-case counterfactuals proving these boundaries work together. Another full run before those gates would mostly expose the same mismatch through different wording.


## Current fix status: do not review an obsolete problem statement

| Item | Current status | What remains unproven |
|---|---|---|
| Rook company fallback | Fixed in the demo runner. It retrieves the existing company through the adapter's idempotent registration key and supplies its ID to Learning. | No post-fix live replay of the affected Learning cases. An owner alone does not prove the hypotheses. |
| Focused fallback validation | 19 runner/owner-selection tests passed; lint and formatting passed. | These tests are not a live semantic-quality result. |
| Initial-case quotation tolerance | Added to the first scientific basis validator; the retained actual response could be reused. | A later learned-claim assessment still uses literal matching. The inconsistency is reproduced, not fixed. |
| Empty-support inquiry | Rejected explicitly by the demo wrapper; no unsupported result published. | A model-driven repair of that case and product-wide failure containment are unqualified. |
| July 15 batch failure | An audited new workflow attempt succeeded; failed attempts remain preserved. | Diagnostic ordering and repair-budget fragility remain. |
| August 7 qualification loss | Confirmed in saved input, State versions and final answer. | No repair implemented. The correct retained wording must preserve the original proposal's status as well as its end date. |
| Answer completeness | Main conclusions correct; some details omitted despite being visible. | No controlled intervention has established a remedy. |

## Primary source excerpts for the temporal case

These excerpts matter because a reviewer should not have to accept our interpretation of the assignment change on trust.

**S027, July 15 — allocation proposal:**

> Proposed for tomorrow: Priya pairs with Luis on cancellation/epochs through Aug 7. Evan takes Anchor delivery, including coordinating Hana/Tomas. Farah keeps Loom research direction. Evan, please confirm.

**S028, July 15 — Evan's reply:**

> Confirmed from July 16. I can own Anchor delivery. Need Mei to take the QRY-32 idle-buffer task so Quarry doesn't stall entirely; I'll still review its storage change.

**J012, July 16 — issue update:**

> Assignee: Priya Nair → Evan Brooks. Status: In Progress. Mina's staffing change effective today. Evan owns Anchor delivery/acceptance coordination. Priya remains technical reviewer while pairing with Luis on cancellation. This issue is not Loom leadership.

**Persisted Anchor roles, version 2:**

> Attributed report: The July allocation initially assigned Priya Nair to drive Anchor and Evan Brooks to review Anchor storage changes. Evan Brooks subsequently confirmed that Evan Brooks would own Anchor delivery beginning July 16, while the proposed temporary pairing of Priya Nair with Luis Ortega on cancellation and epoch work through August 7 was not reported as accepted or enacted.

**Persisted Anchor roles, version 3:**

> Attributed report: The July allocation initially assigned Priya Nair to drive Anchor and Evan Brooks to review Anchor storage changes. Effective July 16, ANC-41 changed assignee from Priya Nair to Evan Brooks; Evan Brooks owns Anchor delivery and acceptance coordination, while Priya Nair remains Anchor's technical reviewer and pairs with Luis Ortega on cancellation and epoch behavior. The July 16 Anchor staffing change does not assign Evan Brooks leadership of Loom.

The later sources establish current pairing but do not restate or explicitly cancel the earlier proposed end date. We regard silently losing that temporal context as a defect. We are **not** arguing that the system should turn an earlier proposed end date into an independently confirmed final commitment. A defensible repair may retain the limit with its original qualification. Please challenge this interpretation if the evidence warrants it.

## Questions for the reviewer

1. **Meaning preservation:** Is whole-paragraph REVISE the right minimal representation if important qualifiers can change independently? What is the smallest way to establish that a revision preserves still-applicable meaning without building an ontology for every clause or calling an extra judge for every write?
2. **Independent diagnostics:** How should the runtime expose coexisting problems before a bounded repair, especially where one check normally short-circuits another? Which checks truly depend on earlier resolution, and which can be reported together?
3. **Atomicity:** When one State mutation remains invalid, what should happen to valid siblings? Please distinguish transactional safety, complete coverage of the source batch, and optional work. We do not want silent loss disguised as successful completion.
4. **Inquiry versus belief:** Is the current shared assessment structure sufficient if its semantics are clarified, or is a smaller explicit distinction between inquiry motivation and empirical establishing support justified by the empty-cases failure?
5. **Attribution:** What is the proper contract for native source author identity, first-person statements, quotations and reported third-party acts? How do we make known authors usable without granting them or their messages excessive identity authority?
6. **Temporal evidence:** How should older compatible documents contribute to current State without permitting stale rollback? Is timestamp comparison at the current boundary too coarse, or was the model's chosen basis inappropriate?
7. **Learning value:** How should the system retain bounded cross-project observations before comparative causal claims are provable? How should related unresolved investigations be reused without incorrectly merging different populations or mechanisms?
8. **Execution:** What is the smallest change that makes completed ingestion durable and visible independently of optional Learning, using existing journals and records before adding queues or concurrency machinery?
9. **Evaluation:** Which partial-answer findings are materially important, and which are overstrict rubric expectations? What small controlled cases would distinguish retrieval failure, synthesis omission, inappropriate confidence and legitimate abstention?
10. **Diagnosis:** Which claims in this report are well supported, which are only plausible, and what counterexample would change your recommendation?

## Desired reviewer response

Please return:

- A corrected diagnosis, explicitly identifying disagreements with this report.
- A prioritized list of the few root causes worth fixing first, rather than one patch per symptom.
- A minimal proposed change for each cause, identifying what existing mechanism should be reused, changed or removed.
- One decisive positive case and one negative control for each proposed change.
- The proof required before another full run, and which quality claims must remain unqualified afterward.
- Any tempting changes we should deliberately avoid because they add complexity without addressing the observed failures.

We would prefer a small repair with a strong executable gate to a broad redesign. A proposal to increase model size, context, retries, timeout or infrastructure should explain which demonstrated failure it addresses and how a controlled comparison will show that benefit.

## Audit package and navigation

The following paths are relative to the repository/worktree used for this run. Files containing full prompts and responses are intentionally referenced rather than embedded wholesale.

- `docs/reports/rook-v4-semantic-review-20260909.md`: answer-level and State-level review, with a later correction identifying the company-fallback wiring defect.
- `docs/reports/rook-v4-deep-root-cause-analysis-20260909.md`: investigation underlying this brief.
- `artifacts/evaluation/rook-v4-semantic-review-v1/question-review.json`: actual questions, evaluator distinctions, answers and manual judgments.
- `artifacts/evaluation/rook-v4-semantic-review-v1/state-history.json`: all 56 State versions.
- `artifacts/evaluation/rook-v4-semantic-review-v1/learning-outcomes.json`: all 22 seed definitions and outcomes.
- `artifacts/evaluation/rook-v4-root-cause-review-v1/diagnostics.json`: error inventory, prompt visibility, provider timings, three offline probes and hashes of selected original artifacts.
- `artifacts/evaluation/rook-v4-format-recovery-v1/live-1713e4281201/`: immutable run outputs and recovery provenance. Key physical attempts are 005/006 (quote recovery), 022/023 (inquiry support), 027/028 (temporal basis), 047/048/049 (pronoun, attribution and successful retry), 060/061 (State qualification loss), 071/078/080 (answer omissions), and 081/082 (source Search).

These are evidentiary references, not claims that the current checkout is byte-identical to the original run. The current checkout includes the later company fallback fix. Original failed attempts and receipts were not rewritten to claim they used that fix.
