# Learning EXTEND live continuation — 2026-09-06

The repaired validator successfully persists both previously rejected live Learning proposals.
The complete story remains unqualified: subsequent failures occurred in Assimilation repair
(revised policy) and question answering (old policy).

## Execution and proof boundary

User authorized the live continuation after repair `7bd57bc4`. Both arms restored their immutable
final failure dumps into separate fresh clones, preserving all original databases and artifacts.
Only runtime digest and database identity were rebound in copied execution State; original execution
identity and durable event journal were retained. Automatic Learning was explicitly resumed before
new questions/records, using its saved proposal and transition. Two separate clone preflights proved
this recovery without provider calls; their dumps were retained and preflight databases dropped.

Both live clones repeated that recovery with zero provider calls. Candidate persisted its first
belief with 12 Evidence records; baseline persisted its revised belief with 10. Before/after
comparisons prove observed State and completed batches were unchanged during this recovery.
This is successful recovery of actual live-generated proposals, not newly generated Learning output.

Both arms ran on the repaired isolated branch, retaining the prior baseline prompt/provider-wrapper
overlay from `e8cce5cf` and the candidate default policy. Model: gpt-5.6-sol, medium, 180-second
transport timeout, zero transport retries. Normal semantic/protocol repair calls count toward the
physical ceiling. Corpus remains the frozen 161 native records, width-20 batches plus correction.

| Arm | Prior calls | New calls | Total / 64 | Recovery | Later stop |
| --- | ---: | ---: | ---: | --- | --- |
| Old policy | 40 | 7 | 47 | B7 learned revision committed | Q7-discovery abstained |
| Revised policy | 11 | 13 | 24 | B2 first learned belief committed | B5 semantic repair exhausted |

20 new calls, 71 cumulative across these paired trajectories. Neither arm hit its transport ceiling.
No retry, budget increase, runtime change, or additional experiment followed the new failures.

## Revised-policy observations

B2 and B3 completed their questions and replay checks. State retained the six January outcomes,
3/4/5 versus 0/0/0, and a bounded noncausal learned association. Audit material did not double the
sample. Q3 executed Search and cited newly discovered original Jira outcomes (3 days and 0 days).

B4 preserved the accepted conditional January31 target alongside the forecast qualification, outage
block and unknown recovery. Q4 and Q4-acceptance correctly reflected these distinctions. This is a
local improvement over the baseline B4 State omission, not proof of overall prompt superiority.

B5 failed with `semantic_repair_exhausted`:

1. New-call11 proposed the restricted reschedule, naming Jordan Lee in two State revisions, and
   retained the old January31 dependency with a historical explanation only in the KEEP reason.
2. Trusted admission rejected the person references as `person_identity_not_authorized`.
3. New-call12 used the available semantic repair to remove those person references.
4. New-call13, the coherence review, correctly marked the unchanged dependency stale: KEEP prose
   does not qualify the stored statement. It requested explicit supersession of the January31 target.
5. The second semantic repair request exceeded the shared allowance. The durable outcome records
   3 semantic calls, repair count2, `failed_terminal`, no State or Investigation receipt.

Exact comparison of B4 and final active State confirms B5 committed no State changes. Cursor101
means records were ingested, not that B5 passed. Safe reviewed checkpoint is B4; B5 failed dump and
journal are also retained. No B5 questions, B6 correction, or later candidate cohorts ran.

The gate detected the stale dependency here; the pending proposal was blocked rather than accepted.
This exposes interaction between earlier admission repair and subsequent coherence repair. It does
not itself justify simply raising repair limits or prove the underlying dependency behavior solved.

## Old-policy observations

Recovered B7 Learning correctly weakened the January predictor using the February unassigned-owner
same-day outcomes. Q7-pattern conveyed that qualification and the missing February assigned-owner
comparison. However, it also described the assigned projects' January approvals as still pending,
contrary to their committed January outcome State. This answer is not a semantic pass.

Q7-discovery requested CCCCCC's original January record and comparison with February. Two Searches
returned no Evidence in the saved model context. A later response failed provider schema validation;
normal correction/repair ultimately ended in explicit abstention. The final proposed partial answer
had only a cohort-level 4–5-day January range rather than CCCCCC's exact5 days; no answer was released.
`QuestionNotAnswered: question run ended as abstained_no_write` stopped this continuation harness.
No B8 was executed. Retrieval's reason for returning no Evidence was not established by this run.

The continuation harness stops on an unanswered required question. The original broad story harness
can record abstention and proceed diagnostically; this is a stricter evaluation stop, not a claim
that abstention crashes ingestion. It preserves the failed question without launching another attempt.

## Artifacts and lifecycle

Bundle: `artifacts/evaluation/learning-extend-continuation-v1/`.

- Baseline live: `baseline/live-20260906T220251Z/`;
  DB `fyralis_learning_resume_9e4223685715`.
- Candidate live: `candidate/live-20260906T220239Z/`;
  DB `fyralis_learning_resume_2755867e8e4e`.

Bundle includes the evaluation-only runner, zero-call recovery receipts, old-source manifest hash,
exact provider requests/outputs, checkpoint reviews/dumps, final failures/dumps, recovery comparisons,
terminal journal proof and versioned adjudication. Run manifests and source hashes verified intact.
Mechanical checks cover released answers only; they do not excuse the missing question or the stale
January-status statement. Live clones remain preserved. No original source database was written.

Added evaluation artifacts and this report; updated journey, reusable learning and TODO status.
No production code, prompts, registry, schemas, migrations, configuration, or contracts changed.
Decisions unchanged: no design choice accepted. No new tests required for this evaluation-only run;
clone recovery preflight, actual receipts, replay checks and invariance provide its proof. No temporary
runtime compatibility path introduced. Full-story and prompt-promotion gates remain open.
