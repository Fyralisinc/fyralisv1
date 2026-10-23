# Supported temporal answering — 2026-09-19

The ordinary answering service correctly answered **6/7 determinate scenarios** and preserved the
correct **unknown** for P8. P5 remained unknown. This supports the boundary-trace diagnosis: the prior
0/7 summary-only result did not demonstrate full-system inability to retrieve and apply the facts.
It does not establish that autonomous Learning caused these answers or discovered a novel mechanism.

## Method and result

Cloned the completed expandable-Learning database and used its frozen runtime, unchanged model
(gpt-5.6-sol, medium), eight unchanged scenarios and evaluator key. Asked one ordinary
`QuestionAnsweringService.ask_with_receipt` question, with normal QuestionRequest budgets (including
one Search round). No hand-selected supporting passages, expected labels, hidden key, special
synthesis instructions or schema changes were supplied. The question identifies Northstar Delivery
and requests use of company knowledge, learned findings and supporting records. Thus this is normal
question-time retrieval, not an exclusively provenance-link-driven fetch assay.

| Case | Released answer | Expected | Result |
| --- | --- | --- | --- |
| P1 receiver-key mapping | yes | yes | correct |
| P2 mismatched receipt, undelegated signer | no | no | correct |
| P3 receiving time versus build time | no | no | correct |
| P4 withdrawn delegation | no | no | correct |
| P5 delegation valid through December | unknown | yes | incomplete |
| P6 receipt before rule change | yes | yes | correct |
| P7 receipt before withdrawal | yes | yes | correct |
| P8 missing arrival/audit | unknown | unknown | correct abstention |

The normal bootstrap exposed the crucial State facts and learned finding. The model requested one
Evidence Search covering receiver mappings, rule boundaries, delegations and timeout uncertainty.
Its initial answer had all seven expected definite labels, but **that draft was not the released
answer and is not scored as success**. Admission flagged `answer_evidence_detail_not_visible`.
The normal semantic repair produced the released answer above. No external intervention or retry
changed the question or increased its budget.

## Remaining boundary: a known fact without visible underlying Evidence

P5's observed State explicitly states SA-23's authorization from September 10 through December 31.
It is visible in the actual model request with its supporting Evidence handle. The broad Search did
not include that Evidence record among visible Evidence results. The draft cited it anyway; admission
correctly enforced the Evidence visibility boundary. Search allowance was then zero and repair
allowed only `answer` or `abstain`, so repair could not retrieve the missing original record. The
released response changed P5 to unknown rather than publishing a citation it could not substantiate.

This is a concrete evidence-access/recovery limitation despite the relevant State being present.
It is distinct from failing to infer the rule or losing the fact during storage. More Search allowance
might help but was not tested; exact authorized support expansion is another possible repair to assess.
The citation requirement should remain intact. No runtime fix is included in this diagnostic run.

## Proof boundaries

All observed and learned State versions are unchanged before/after answering. Exact replay used zero
new model calls. The run used three provider calls (Search decision, answer, semantic repair), one
Search, 116,570 reported input tokens and 5,168 output tokens. The frozen answer hash preceded scoring.
The copied database and failed draft are retained. The original summary-only forecast and failed gate
remain unchanged: this new result uses a different information boundary and cannot pass that gate.

This is one synthetic supported-answer test. It does not isolate the incremental value of Learning
versus observed records, demonstrate founder surprise or causal discovery, exercise fresh source
assimilation, or prove deployment readiness. Temporal predictions are evaluated under the fixture's
rule-continuity assumptions. The tested frozen runtime matches the original run; unrelated concurrent
product changes are outside this qualification. Actual transport model is captured in call receipts;
the untouched QuestionRequest config retains its default provider/model metadata labels.

Added only the harness, isolated receipts, score and report; updated current/journey/learnings.
No production runtime, schema, migration, configuration default or original evidence changed.
No new architectural decision or agreed deferral, so decisions/TODO remain unchanged.

[Score and boundary evidence](../../artifacts/learning-supported-answer-20260919/score.json) ·
[Released answer](../../artifacts/learning-supported-answer-20260919/answer.json) ·
[Run plan](../../artifacts/learning-supported-answer-20260919/plan.md) ·
[Earlier trace](learning-boundary-trace-20260919.md)
