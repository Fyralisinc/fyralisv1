# Why autonomous Learning stopped at partial explanations — 2026-09-19

## Diagnosis

The existing repaired autonomous run shows a **selection and stopping problem**, not just a reading
limit. It generated many easily supported comparisons of different workstream cohorts, while the
consequential delivery mechanism received two narrower cohort investigations. Those investigations
made real cross-time connections but terminated without assembling the complete changing explanation.

This audit examines only autonomous discovery, hypotheses, assessments, publication and scheduling.
It does not use forecast accuracy to infer discovery success, run more question-answering tests,
change the fixture or make provider calls. Original receipts and runtime are unchanged.

## 1. The queue framed attention around old subject opportunities

`claim_work` selects pending candidates by oldest `first_sequence`, then `work_key`. Selected subjects
become `subject_candidates` and `required_subjects`. During backlog continuation, `new_entry_version_ids`
marks claimed source versions even though newer records are also visible as optional context.
Discovery guidance emphasizes fresh subject triggers and evaluating issued fair opportunities.

| Pass | Entries marked new | Of those: workstream status | Visible other entries | Questions selected |
| --- | ---: | ---: | ---: | --- |
| 1 | 16 | 16 | 19 | One workstream comparison |
| 2 | 24 | 19 | 23 | One workstream comparison |
| 3 | 14 | 12 | 24 | One R2 receiving comparison |
| 4 | 19 | 12 | 16 | One R2 comparison and one workstream comparison |
| 5 | 17 | 14 | 10 | One workstream comparison |
| 6 | 16 | 11 | 7 | One workstream comparison |

The first pass's four highlighted subjects were all Operations Workstreams. By pass 3, Fir became a
highlighted subject and a delivery question appeared; pass 4 similarly highlighted Juniper. This
alignment supports attention anchoring as an explanation, but does not prove the counterfactual that
another ordering would change the model's choices. Validation permits general questions using other
issued sources: the queue did **not** mechanically forbid important discovery.

The delivery Goal was present in every pass, while Gap, Next and Outcome information was absent.
Goal absence therefore does not explain the choices, and this run cannot establish whether richer
Goal context would change them. There is no recorded comparison of the expected usefulness of
candidate questions. The schema records `why_useful` for chosen questions, not reasons for rejecting
alternatives; we must not invent such reasoning.

## 2. A different cohort repeatedly counted as new understanding

Five of seven chosen questions and published findings concerned workstream status/checklist paths.
They were factually supported, but their own qualifications say status criteria and causes are
unknown. All five assessments classified their contribution as `additional_understanding`.

Their recorded justification repeatedly depends on a different population or interval:

- Call 04: existing findings cover other workstreams, so this single project's trajectory is new.
- Call 11: the same broad non-determinacy is represented, but a more tightly matched pair is new.
- Call 13: existing beliefs cover other populations, so this three-workstream comparison is new.
- Call 15: an additional workstream repeats one path while preserving the known counterexample.

The assessment gate rejects `already_represented` when the model declares it, and validates grounding,
quotes and falsification. It does not independently establish that a changed cohort offers a material
explanatory gain. The novelty instructions distinguish copied facts from new comparisons, but these
responses show that small cohort differences can satisfy that distinction without advancing an
explanation. This is an observed weakness in how value is assessed, not a reason to weaken grounding.

There were no required maintenance challenges in these six passes. Contrary to a possible explanation,
mandatory belief maintenance did not force all these selections. Only seven of the maximum 24 seed
slots were used. Raising the four-question ceiling alone would not compel broader inquiry; unused
capacity is not itself a defect and should not be filled with manufactured conclusions.

## 3. The selected question became the stopping criterion

Call 08's investigation asked whether outcomes aligned with receipt matching or event-time
authorization across five named R2 events. It independently identified missing receiver mappings and
requested two Searches. The final context contained R1, the August 1 rule boundary, name mappings,
SA-17's corrected withdrawal, SA-23's validity period and the lost-response correction.

Its own assessment explicitly distinguished the earlier April R1 finding from its new R2 comparison.
Thus the candidate **did** notice a cross-period connection. It then justified completion by five R2
cases fitting the proposed alternatives. The published finding preserved that bounded alignment, but
not an integrated account of the rule change, dated exceptions and misleading reports. One of three
Search rounds remained unused; the stop was a semantic decision, not forced exhaustion.

Call 10 later tested another R2 cohort against the manager's green-build expectation. This adds a
useful correction, but again terminates as a cohort finding. Neither investigation asked what broader
explanation remained incomplete after its local conclusion.

On successful publication, the seed completes and its claimed work is acknowledged. Resumption is
available for explicit Investigations with resolution needs, but all seven outputs were learned
beliefs. Every subsequent discovery packet had zero open/resumable inquiries. No explicit unresolved
broader mechanism was carried forward. General later discovery was still possible; it was not chosen.

A particularly concrete missed opportunity is pass 6: Hazel's conflicting timeout report and its
correction were both visible and marked new for its subject opportunity. Discovery produced no Hazel
question and selected another workstream comparison. The runtime recorded `no_question_proposed` and
acknowledged that claimed opportunity. It did **not** record why the conflict/correction was judged
less useful, and that receipt does not prove the subject was semantically understood.

## What this establishes, and what it does not

Confirmed in receipts/code:

1. Old subject obligations shaped the highlighted work even when consequential newer facts were visible.
2. Small changes of cohort repeatedly justified new learned findings without a new explanation.
3. Important investigations stopped after answering narrow questions despite having wider mechanism
   facts and spare Search allowance.
4. No unresolved broader explanation survived as an explicit inquiry; omitted subject opportunities
   could be acknowledged without a selected investigation.

Together these identify where autonomous depth broke down: **choosing explanatory questions and
persisting beyond a locally sufficient comparison**. They do not prove an intrinsic model reasoning
limit, a single causal prompt defect, or that queue ordering alone caused the outcome. Four pending
rows remained at the six-pass cap; later autonomous success is not ruled out. No hidden rationale or
unperformed intervention is presented as evidence.

## Smallest targeted next repair

The next candidate should change the autonomous discovery/investigation objective, rather than add
reading capacity or another answering benchmark:

- Ask discovery to judge what meaningful uncertainty, explanation or consequential expectation each
  question could change. A new cohort alone should not justify another version of the same lesson.
  Keep fair subject review, but distinguish reviewing a subject from selecting the best investigation.
- Before terminating, check whether the finding resolves its meaningful explanatory question, or
  leaves a consequential, evidence-grounded connection unresolved. Preserve that particular unresolved
  need through the existing Investigation path when warranted; do not force a universal theory or
  demand stronger causal claims.

These are candidate interventions, not proven fixes. Qualify against this same existing autonomous
fixture and frozen hidden rubric. Inspect independently chosen questions, complete cross-time
explanation and resolved competing accounts; do not substitute success on prompted QA. A later unseen
fixture would be needed before generalizing, but is not a replacement for diagnosing this failure.
No source-specific keywords, hidden answers or prescribed target hypothesis should enter the runtime.

## Evidence and lifecycle

[Machine-readable audit](../../artifacts/learning-autonomous-discovery-audit-20260919/audit.json)
records all six packets, selected questions, usefulness claims, contribution explanations, terminal
reasons and input hashes. Reproduce with
`python3 artifacts/learning-autonomous-discovery-audit-20260919/audit.py`.

Relevant code paths: `learning_pending.claim_work`, `normalize_learning_discovery`,
`validate_learning_discovery`, frontier assembly/completion and seed completion in
`scientific_learning.py`, and contribution admission in `learning_assessment.py`. The captured
requests provide the actual executed instructions. All selected raw questions reached queued seeds;
there is no evidence that normalization discarded a deeper proposal.

Added only audit script/receipt and this report. Updated current position, journey and reusable
lesson. No runtime, contracts, schemas, migration, config, provider call or original receipt changed.
No architecture decision or agreed deferral occurred, so decisions/TODO are unchanged.
