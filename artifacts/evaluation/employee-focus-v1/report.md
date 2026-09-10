# Focused employee discovery — September 9, 2026

**Result: the focused objective improves employee-specific attention in these two examples, but
has not established generally better insight quality or deep employee understanding.** Both
focused and generic arms ultimately produced qualified proposals passing pure meaning assessment.
Runtime remains v22 and unchanged; no learning writes or QA were performed.

## Comparison

Same saved sequence196 checkpoint, principal and access/time cutoffs as employee-context-v1.
Luis uses the identical64-entry expanded packet; Mei uses57 entries, frozen before Luis outputs.
Each paired prompt has identical State and v22 instructions, with one seed allowed in both arms.
The focused arm adds the named employee objective and asks for a consequential connection beyond
explicit facts or a role summary, allowing no candidate. Thus subject and novelty objective change
together; this does not isolate name salience alone. Arm order reverses for Mei.

The selected model-generated question is sent through production lexical
PostgresObjectLocalStateStore.search, then production _load_trajectories under existing bounds.
Read-only connections protect the original database. Search is proactive in this evaluation adapter,
not an autonomous model tool decision or full worker/journal run. No embeddings were used. Each arm
then receives its selected question, initial histories, actual Search histories and owner options.

## Final, owner-corrected results

| Subject | Generic discovery and result | Focused discovery and result |
| --- | --- | --- |
| Luis | Temporary assignments can end while a specialist role continues and normal delivery ownership remains or resumes. Company-owned,2 assessed cases. | Examines continuity boundaries across Loom, Anchor and Harbor. Correctly rejects uninterrupted continuity: Anchor needed a fence after a reproduced defect. Luis-owned,3 assessed cases. |
| Mei | Customer-facing acceptance differs from internal readiness across Harbor and Relay. Company-owned,3 assessed cases. | Connects explicit capture/run provenance with scope-bounded interpretation across Lens/Harbor, Loom and Quarry. Mei-owned,3 assessed cases. |

All four final proposals have zero meaning-assessment rejection reasons. These are proposed learned
beliefs, not durable writes. Candidate count is not the semantic quality score.

Luis focused conclusion: across the recorded transitions, the fixed scheduling path, bounded
recovery acceptance and explicit staffing handback each had a stated boundary before the new state
was accepted. Anchor's stale-ack failure disproves the stronger claim that continuity was preserved
throughout. The model narrowed its hypothesis instead of erasing the exception.

Mei focused conclusion: three episodes involving her capture/acceptance work retained limits on the
conclusions: missing input was not engine lag, the skew replay did not establish a latency mechanism,
and QRY-32 acceptance covered the idle buffer rather than the full roadmap. This is an association
in those episodes, not proof that Mei personally caused interpretive restraint or possesses unique
expertise.

## Semantic assessment by the implementer

Focused discovery now examines the selected person's work instead of merely noticing their name
inside a company pattern. The outputs go beyond listing duties, but their explanatory depth is
modest. Luis's technical safeguards and staffing handback are different mechanisms; their comparison
is an analogy, not an established common causal process or evidence that he designed every safeguard.
Mei's conclusion is also partly a project/team practice; it cannot establish personal impact or a
counterfactual about what would have happened without her.

| Dimension,0 absent/1 limited/2 adequate | Luis generic | Luis focused | Mei generic | Mei focused |
| --- | --- | --- | --- | --- |
| Grounded bounded comparison |2|2|2|2|
| Employee-specific attention |1|2|0|2|
| Added explanatory value beyond explicit facts |1|1|1|1|
| Preserved scope/exceptions |2|2|2|2|

The scores are nonblinded, qualitative judgments over one sample per arm, not statistical evidence.
The clearest improvement is coverage of an intentionally selected employee. There is no demonstrated
increase in deep insight quality or in productivity per model call across the company. No sparse
focused-discovery control was run; willingness to decline unsupported patterns remains unqualified.

## Search contribution

Four actual State searches ran. Relative to initial history loading, new entries returned were0
for Luis generic,1 for Luis focused,5 for Mei focused and16 for Mei generic. **None of those newly
returned entries appeared in the final establishing basis.** This proves Search executed but does
not prove it improved the conclusions. Initial production history loading was already broad. We
do not claim a source-to-answer end-to-end result or causal dependence on Search.

## Evaluation faults and corrections

The initial harness populated owner candidates from focus/neighborhood Objects but omitted the
existing Rook Systems company fallback. Generic Mei generated a supported comparison but declined
solely because no appropriate company owner was offered. That is not a semantic loss to focused
discovery. The original result is preserved in mei-generic-result.json and summary.json.

Corrected assessment pairs share an identical owner pool including company and employee. Only
owner_candidates changed; hypotheses, context, Search results and instructions were preserved.
All four assessments were repeated, not just the unfavorable baseline. Generic Mei then succeeded.
Use owner-corrected/ and final-summary.json for the final comparison.

During correction, two Luis responses failed exact-quote validation. One joined source passages
across an omitted sentence; the other changed a semicolon to a period. Responses were frozen and
repaired through the reference-patch contract without changing claims. The semicolon case uses the
existing runtime repair preparer. The spliced quote used an evaluation-supplied issue permitting
only the full actual source statement; that case is not proof the current runtime automatically
repairs this splice. Original failures, patch requests and results are preserved. No validator
was weakened and no runtime fix was made.

## Cost and proof boundary

14 physical model calls:4 discovery,8 full assessment attempts (including the owner-corrected
repeats),2 quote-only repair calls. No timeout or transport retry. Provider elapsed time totals
857.683 seconds, about14.3 minutes; setup, inspection and repair handling add wall time.
There were4 actual read-only lexical State searches, zero database writes and zero assimilation.
Token/currency cost is not captured; do not infer it from call count.

Verified paired payload equality, frozen packet hashes, unchanged runtime hash, identical corrected
owner pools, owner-only request changes, and quote-only repaired output changes. No runtime suite
was rerun because this task changed only evaluation artifacts and documentation. Earlier regression
results remain historical evidence rather than a new test claim.

## Recommendation and lifecycle

Treat focused discovery as a promising way to allocate attention, not a new employee intelligence
subsystem. Do not replace general discovery: it produced useful company-wide findings here. Before
automatic activation, establish what employee-focused findings actually help answer, test a sparse
case, and exercise existing persistence/replay/retrieval with the original support. Subject selection
and how often to allocate attention remain implementation decisions, not proven by this assay.

Added only this harness, frozen packets, read-only receipts and adjudication. No runtime/schema/
migration/config/cadence/identity change, feature flag or compatibility path. Original dirty work
and databases preserved. Journey/learnings record the result and harness lesson; decisions/TODO
need no new policy or deferral change because nothing was activated.
