# Learning core postmortem — 2026-09-21

## Finding

**The strongest supported diagnosis is a mismatch between the intended job—developing useful explanations under incomplete evidence—and the executed job—assessing whether a broad question has enough evidence for a terminal judgment.** Learning has machinery for discovery, search, assessment, uncertainty and inquiry continuation. But in the real-company traces it jumps from a business question to a proof requirement without developing the dependency-change explanation worth investigating. More retrieval then serves that premature framing.

This is a behavioral failure before admission, reinforced by weaknesses in intermediate reasoning, temporal presentation and one inquiry-reuse path. It is not proof that a single rule, prompt line or model setting causes the failure. No new model intervention was performed in this postmortem. Claims below separate executed observations, deterministic code behavior and causal hypotheses.

The intended Koshi insight is a **provisional compatibility concern**: an earlier credit-funding requirement uses smart debt; a later report discusses Fluid's withdrawal and a tentative substitute; the demo uses a different funding route. Does the substitute preserve the required behavior, and would the demo reveal a mismatch? The supplied material does not prove that the product is broken, that the old requirement remains current, that generic “smart debt” necessarily denotes the precise Fluid mechanism, or that a founder would find this surprising.

## Evidence inspected

| Test | What it establishes | What it cannot establish |
| --- | --- | --- |
| September 19 explanatory fixture | Final candidate joined receiving rules, identity changes, authorization periods and corrections; earlier candidate favored narrow status comparisons. | General transfer to real-company uncertainty. The policy was explicitly stated in source material. |
| September 19 unseen Morrow fixture | Raw calls 05, 07 and 12 join project timelines, contrast cases and revise after a stipulated randomized routing trial. One qualification remained stale. | Source intake quality or inference from incomplete real plans: 99 verbatim observations were seeded directly into State. |
| September 20 future-evidence/inquiry review | Existing working-state and resumption mechanics can preserve and develop incomplete understanding. | That every discovery/reuse path exercises those mechanics or that real-company question selection works. |
| September 20 Alpen proxy | Eight autonomous questions; seven admitted unresolved inquiries; no synthesized State. Intake and raw-source visibility gaps were genuine. | That absence of a learned answer proves model reasoning failure: many decisive records were unavailable in the bounded slice. |
| September 21 Koshi autonomous pass | Four questions, including a real June-to-August Dynamic reversal question; intended funding connection not selected. | A blanket inability to connect time, or scheduler causality. KOSHI-112 had not completed intake. |
| Directed Koshi, before KOSHI-112 intake | Same broad business question becomes a runtime-readiness search on the first call. Four calls, three Searches, unresolved inquiry. | Reasoning with the missing credit-to-smart-debt requirement. |
| Directed Koshi, after KOSHI-112 intake | Requirement saved normally; four relevant State statements delivered verbatim; four Learning calls still omit Fluid/PropAMM from the final assessment. | Autonomous discovery, a complete dated packet, an isolated one-variable experiment, or continuation through an explicitly resumed inquiry. |

This audit reread the last two tests' eight hypothesis requests/responses and terminal receipts, physical request, relevant State/inquiry exports, autonomous discovery output, selected successful synthetic responses, and associated reports/plans/decision records. The [reproducible audit](../../artifacts/learning-core-postmortem-20260921/audit.py) revalidates all eight outputs against frozen reference validators without model calls or database writes. [Audit output](../../artifacts/learning-core-postmortem-20260921/audit.json) and [input hashes](../../artifacts/learning-core-postmortem-20260921/input-hashes.json) preserve the basis.

Core scientific-learning, assessment, investigation and response-schema files match the executed frozen bytes. Current `learning_material.py` differs only by the import location of `SearchResultBundle`; this is not a rerun of the newly repaired full application runtime. Concurrent work remains untouched.

## 1. The earliest observable failure is a change of question

The supplied question was “What could prevent Koshi’s core borrowing-to-card journey from working, despite apparent implementation progress?” It permits an evidence-grounded risk hypothesis and targeted checks of its assumptions.

Before the first Search, the earlier directed response instead emphasizes the absence of observed end-to-end execution. In the later retest, the first response again asks whether the journey composes and runs and requests a decisive runtime/acceptance observation. Subsequent searches narrow around workflow wiring, endpoints, implementation and validation. None explicitly investigates whether the smart-debt replacement satisfies the original credit-funding requirement.

The final assessment cites the requirement and demo/mainnet distinction, but not Fluid or PropAMM. Its five cases are journey stages or component statuses. It explains why component progress is not proof of a working journey, then retains the existing request for a full run. This is useful caution, but not the explanatory search requested.

The failure thus precedes publication. **No deep funding hypothesis was proposed and then rejected by admission in these traces.** All eight returned outputs pass the reference validators. Increasing source capacity cannot by itself correct a search already pursuing a different uncertainty. Conversely, no unseen internal reasoning is inferred: the evidence is the explicit search questions, reasons, assessments and outputs.

## 2. The contract strongly specifies judgment; developing an explanation is largely advisory

Discovery's `hypothesis` is explicitly a provisional question. `LearningHypothesisRequest` carries that question, histories, existing inquiries and prior Search results. The response contract offers search, no-candidate, investigation, learned-belief and maintenance judgments. It does not require the model to expose a working explanation, its necessary links, a plausible rival, or why the next Search distinguishes them before stopping. Such reasoning can live in existing prose, but is not required as an executable intermediate result.

The prompt already says to connect earlier/later conditions, examine competing explanations, preserve partial understanding and avoid demanding an experiment merely because a descriptive relationship is not causal. Therefore the diagnosis is **not absent deep-reasoning instructions**. The gap is that terminal validity is checked explicitly while explanatory progress remains mostly a request to the model. A generic but grounded “implementation remains unproven” inquiry can satisfy the enforced contract without exploring the important connection.

In the stateless path used here, `run_next_seed` passes `output.search_questions` into Search. `LearningSearchRound` retains questions/results, not the prior output's explanation. Original responses survive in the audit journal, but the subsequent hypothesis packet has no explicit evolving account of alternatives considered or rejected. This can impede cumulative investigation; the traces do not isolate its causal effect. Native delivery has separate conversation behavior, so this is not a universal claim about every runtime path.

Code: [seed/request/response contracts](../../src/fyralis/semantic_loop/scientific_learning.py), particularly lines 132, 273, 338, 1299 and 265; [wire schema](../../src/fyralis/providers/learning_wire.py), line 46. The smallest useful correction should first prove a better reasoning process using existing contracts, not assume a new graph, agent fleet or persistent theory subsystem is necessary.

## 3. Publication criteria fit repeated empirical cases better than some unique dependency questions

The shared prompt and `assess_learning_meaning` require at least two grounding cases for new/retained/strengthened learned claims, plus a falsification test. They do not select different warrants for an observed repeated association versus a one-off compatibility contradiction assembled from requirements and decisions.

This is a concrete representational tension. Several premises in one changing design are not necessarily independent outcome cases. Treating “can we publish a learned empirical claim?” as the starting task can favor comparisons with observed outcomes and requests for execution proof. The successful Morrow fixture supplied exactly those kinds of cases, including matched observations and a stipulated randomized intervention.

However, **this gate did not reject the missing Koshi hypothesis**, and investigations are not subject to the two-positive-case publication requirement. Existing inquiry prose can carry a tentative dependency concern. Removing grounding requirements would not follow from the evidence. The supported conclusion is a warrant mismatch worth examining, not a demonstrated single-line cause of the missed hypothesis.

Code: [assessment](../../src/fyralis/semantic_loop/learning_assessment.py), lines 94–156; [final-output dispatch](../../src/fyralis/semantic_loop/scientific_learning.py), line 4020 onward.

## 4. The temporal packet was weaker than our previous explanation implied

Four relevant statements were delivered verbatim: demo/mainnet distinction, proposed smart-debt card funding, tentative Fluid substitute and reported withdrawal rationale. But the new requirement statement omits its August 6 update date; the replacement and withdrawal statements omit the report date. `LearningStateEntryVersion` exposes statement, Object/State version, digest and lineage IDs, with no structured business-event/effective date. State version order is not business chronology: KOSHI-112 became version 4 because this test processed it late, although its source predates other records.

Thus “it had all the facts” was too strong if it meant a complete temporal account. It had sufficient semantic leads to investigate a possible relationship, but reconstructing the exact earlier-plan/later-change sequence still required source inspection. Lineage preserves access to original authority; it does not itself deliver dates or prove a link.

This does not explain why the model failed to pursue those leads. It does show another transfer weakness: synthetic dated prose made chronology explicit, whereas normal intake produced subject-oriented summaries in which some dates disappeared from the initial Learning view. The correction should preserve or recover material temporal conditions, not mistake ingestion timestamps for event dates or assume every paragraph needs every timestamp.

Code: [LearningStateEntryVersion](../../src/fyralis/semantic_loop/learning.py), line 62. Exact delivered statements and keys are in the audit output.

## 5. The retest used deduplication, not inquiry development

A separate concrete finding: the latest harness pinned a new seed without `resume_investigation_id`. Its hypothesis request has `investigation: null`. The prior broad inquiry is delivered only in `open_inquiry_candidates`, with its old runtime resolution need. The model chooses `reuse_investigation_id`.

In this branch, `_apply_final_output` builds an opening effect. The store detects the same question, records a reused opening and returns its ID; it does not update the existing inquiry's working state. The target row is exactly unchanged between the prior and final exports: `working_state` and `next_needed` remain null, `progress_count` stays zero. The latest response remains in the attempt/outcome journal, but its additional understanding does not become the inquiry's working understanding through this path.

Explicit resumption instead calls `_decide_inquiry`, which writes reason and next-needed. That mechanism exists and was exercised successfully in earlier synthetic tests. Reuse is therefore not equivalent to resumption. The retest tested answering the same question with another fact, not genuine ongoing-inquiry development. During normal intake three other inquiries also received no-progress bookkeeping updates, so the retest was not a strict isolated one-variable comparison.

The old resolution need plausibly anchored the retest, but cannot explain the first directed run's initial shift: the exact broad inquiry did not yet exist there. This is a downstream continuity defect/mismatch and a test-design limitation, not a substitute root cause for the missing explanation.

Code: [final dispatch and explicit resumption](../../src/fyralis/semantic_loop/scientific_learning.py), lines 4033–4072 and 4320–4350; [deduplication branches](../../src/fyralis/semantic_loop/investigations.py), lines 1033–1100.

## 6. Why the testing process took so long

The tests exposed real defects—intake failures, unavailable originals, missing requirements, review admission and deadlines—but those were prerequisites, not proof of explanatory discovery. We repeatedly advanced from a repaired prerequisite to another model run without a complete stage-by-stage contract for what would count as explanatory progress. We also attributed failures too early: question selection before confirming the connecting requirement, then available-facts reasoning before checking dates and inquiry resumption.

Successful synthetic cases were genuine positive evidence, but their design favored clean cases with explicit dates, outcomes and contrasts. The real-company task asks for a useful provisional explanation before such outcomes may exist. Passing the former did not establish the latter. The Dynamic question and Morrow successes also prevent the opposite overclaim that Learning cannot make cross-time connections at all.

The future-evidence change correctly stopped treating today's answerability as the condition for question value. The real tests show that retaining valuable uncertainty alone is insufficient: a question can survive while its explanation does not develop. More open investigations and zero rejected citations are not measures of deep learning.

## Causal ranking and implications

| Finding | Confidence and boundary |
| --- | --- |
| Question becomes runtime verification before Search | Directly observed in both directed runs; strongest localization of the behavioral failure. |
| Relevant semantic leads were delivered but target connection not pursued | Directly observed; chronology and exact dependency equivalence still needed checking. |
| Reuse leaves target inquiry working state unchanged | Directly observed and explained by the executed code path. Not the cause of the initial miss. |
| Explanation development is advisory while terminal/reference validity is enforced | Direct contract/code finding; strongest architectural explanation, not an experimentally isolated model cause. |
| Empirical warrant framing and old inquiry encourage premature deferral | Plausible contributors supported by instructions and response language; no causal intervention has separated them. |
| Model capability, context load, retrieval truncation or sampling contributes | Still possible. Existing successes and in-prompt leads rule out simple impossibility claims, not these effects. |

The deepest defensible conclusion is that **the system does not reliably distinguish developing an explanation from proving a final claim**. Its implemented uncertainty path can become a destination instead of a place where explanations evolve. That is the core behavior to correct, while preserving evidence authority.

The next executable gate should require an unhinted, qualified dependency explanation from this frozen material, explicit uncertainty about dates/identity/current applicability, and searches that could reject it—for example by finding an adopted replacement or a superseded requirement. A generic request for an end-to-end run alone should fail that gate. A different defensible consequential explanation should receive credit; the goal is not keyword matching to Fluid. Replaying the same corpus after diagnosis is a targeted repair test, not unseen discovery. Separately verify actual inquiry resumption updates working understanding before claiming continued learning. Broader founder-value proof still needs real founder judgment.

No runtime fix or fresh live experiment was made here. Added only read-only audit artifacts and this report; updated current/journey and the reusable qualification lesson. No contracts, schemas, migrations, defaults, database contents, production state, paused processes or prior receipts changed. Nothing was retired or deleted. No architectural implementation decision or agreed deferral was introduced, so decisions/TODO need no new entry.
