# Company Learning: intended behavior and implementation conformance

Read-only baseline,2026-10-31. This maps the product goal through current implementation and
existing evidence. It is not a completed whole-system audit or new runtime qualification.
No model/company call, test/database execution, data copy/write, paused-run continuation,
budget change or frozen-runtime edit. Documentation only.

## Product outcome

From incomplete company evidence, Fyralis should maintain useful, source-grounded understanding
of what the company can do, under which conditions, what remains unknown and who can resolve it.
Human answers and later evidence should improve that understanding and reassess affected requests
and Goals. Actual execution remains separately authorized and verified. A processed batch,
accepted inquiry, saved capability or replay receipt alone does not establish this outcome.

The complete interaction is Evidence/intake → attributed State and identity → selective retrieval
and Learning → capabilities and consequential gaps → grounded recipient/question → attributed
answer → ordinary intake/learning → capability/understanding update → request/Goal reassessment
→ separately authorized work and observed result. Background cadence, failure and recovery apply
to this entire lifecycle, not just a successful publication call.

## Requirements to inspect from highest to lowest

| Level | Required behavior | Current owners/evidence | Status of this read-only inspection |
|---|---|---|---|
| Product value | Discover useful mechanisms, capabilities and uncertainties; materially improve an assessment or decision | Learning discovery/account/effect, capability requests, Goal Gap/Next; earlier Alpen semantic cases | Mechanical receipts do not prove semantic quality. The latest61case gate was not a semantic/whole-company coverage gate. |
| Domain meaning | Preserve observation versus inference; documented design versus demonstrated operation; capability versus availability, commitment and fulfillment | CapabilityDefinition/Grounding/Episode; request assessment; execution inputs | Current types explicitly encode several distinctions. Text fields do not mechanically prove entailment, completeness or physical feasibility. Future typed physical composition requirements need their own agreed acceptance cases. |
| Intake and prior knowledge | Reuse attributed observations/history, read original details selectively, preserve qualifications and contrary evidence | Assimilation/identity/State → ScientificLearningFrontierRequest/discovery → material/source/history readers | Inspected producer/consumer contracts, not complete importer/Assimilation qualification in this pass. |
| Discovery and continuity | Rank candidates without revoking valid previously selected knowledge/providers; preserve relevant cross-subject connections | scientific_learning search/working context; LearningHandles; provider catalog/publication | Latest provider eviction fix has direct native/cold proof. This is one property, not complete discovery recall or connection quality. |
| Human learning | Ask a source-grounded appropriate person; bind their attributed answer to the inquiry; ordinary intake then reassesses | CapabilityInquiryService.review/_issued/submit_answer/process_answer; SharedIdentityBatchRunner; capability request learning | Current code explicitly verifies named-recipient authority and reuses native intake/review. Existing cement example exists in test_inquiry_loop; that file was outside the latest61case gate and was not executed here. No new defect is inferred solely from missing recent execution. |
| Knowledge over time | New information can make a saved assessment stale; authorized historical knowledge stays readable; obsolete assessments cannot authorize current execution | GoalGapService._get/history, Question coverage/authorization, current Next checks | Concrete current violation: ordinary new intake can hide an otherwise-authorized saved assessment. Existing report/red diagnostic confirms it; current code still has the restricted fallback. |
| Workflow progress | Waiting for a person, publication capacity and exhausted model time remain distinct; preserve work without blocking unrelated future Learning or silently resuming | BackgroundLearningWorker claim/execute/resume; native pass/checkpoint/publication outcomes | Inspected status/progress wiring. Full combinations of pending human questions, quota pressure, newer batches and worker restart are not newly qualified. |
| Boundary correctness | Issuance, decode, selected reads, admission, save, release and cold readers agree on identity, scope, support and versions | Provider/MCP/Loop/store/coordinator/canonical readers | Prior scoped native, correction, withdrawal, rollback and cold evidence exists. Audit must inspect all active producers/consumers rather than assume one fixture covers them. |
| Implementation and resources | Avoid duplicate acquisition/reasoning/preparation; preserve fresh rights and consistency; honor time/call/token limits and leases | Existing authorization scopes, native driver, timers, lease calculation, SQL/metadata readers | Latest complete selected read-side profile has exact-output/work evidence. Whole Learning latency, token cost and extended operating history remain separate questions. |
| User-visible operation | Requests, Goals, Ask and work show useful current/history/unknown states and real outcomes | Product readers, native HTTP, source controls, request/work bridge | Separate product proof identifies six hidden saved assessments after intake. End-to-end success must include this consequence, not only publication. |

## Concrete cross-level counterexample

Intended: a new human report arrives; the prior Goal assessment becomes stale but remains readable
if its original support is still authorized. Current execution must continue requiring fresh inputs.

Current `GoalGapService._get` catches QuestionCoverageChanged but permits historical authorization
only when supporting inquiries or relevant replies exist. Plain assessments re-raise and become
unavailable. `history` already performs complete historical authorization. The existing strict
XFAIL checks exactly current assessment → new intake → full historical authorization succeeds →
normal read incorrectly becomes unavailable. The saved product qualification observed this for
six assessments. This is an existing functional counterexample, not merely unproven performance.

Sources: [current Goal read](../../src/fyralis/app/goal_gaps.py),
[executable diagnostic](../../tests/goals/test_goal_coverage_product_gap.py),
[executed product proof](goals-ask-product-proof-20261031.md).

The requirement-derived variants are relevant/unrelated intake, linked/unlinked inquiry, actual
source withdrawal/restoration, changed Goal version and concurrent refresh. Expected outcomes
must distinguish stale history, unauthorized history and permission to execute current work.
These variants are a coverage specification, not a claim they have all been tested.

## Audit standard

For each requirement: state the intended observable behavior; identify every active producer and
consumer; inspect representation and authority; trace normal, correction, contradiction, growth,
concurrency, interruption and recovery; examine actual low-level work; identify the smallest
positive/negative test that proves the interaction. Record conforms, violates, or unproven—never
convert a passing local test into whole-system conformance.

Semantic requirements need source-backed examples and later decision consequences. Deterministic
contracts need native invariant and failure-injection checks. Resource requirements need the
complete operation on representative history. Proposals in old architecture documents are
reference material, not automatically accepted implementation mandates. Reuse existing mechanisms
unless a demonstrated requirement cannot be met by them.

This baseline changes the audit's starting point from the latest failure to the intended complete
behavior. It does not claim that the full implementation has now been inspected or made correct.

## 2026-10-31 closeout pointer

The baseline above records the read-only initial audit position. Subsequent evidenced repairs,
requirements mapping, executed native/cold proofs, compatibility decisions and remaining limits
are in [the conformance report](learning-intent-conformance-20261031.md). Original failure evidence
and the initial custody hashes are retained; this pointer does not rewrite the baseline findings.
