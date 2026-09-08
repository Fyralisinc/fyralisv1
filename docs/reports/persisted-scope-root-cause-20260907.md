# Temporal coherence: formation, meaning and evaluation root-cause investigation

Date: 2026-09-07. Read-only investigation of runtime and retained experiments on
`codex/assimilation-persisted-scope`, HEAD `78f99a0a`, with runtime inherited from `7b74beda`.
No runtime/prompt changes, database mutations or new model calls. This report and new versioned
analysis artifacts are the only additions. Earlier receipts and adjudications are preserved.

## Finding

The deepest supported cause in this case is failure to preserve each material claim's reference
frame when turning source content into durable State. A source-relative knowledge claim is fused
with an episode outcome under one episode-specific entry. Its observer/time scope is left implicit.
Later Assimilation reinterprets that paragraph rather than operating on a single unambiguous answer.
Preserving historical truth and repairing current knowledge then suggest different operations.

This is a defect in formation and meaning preservation, with a later update symptom. It is not
established as an inability to recognize February events, a missing date comparator, or a proof
that a new storage schema is necessary. The source context remains recoverable in Evidence; the
problem is that State does not reliably express the necessary scope in its own claim wording.

## Exact origin and trajectory

Primary source run:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-assimilation-world-model-prompt/artifacts/evaluation/practical-company-story-v1/live-20260907T055245Z`.

Retained continuation:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-semantic-meaning-repair/artifacts/evaluation/practical-company-story-v1/live-meaning-checkpoint6-recovery-20260907T180312Z`.

1. Source register on January1 says BBBBBB's January review began with ownership unassigned,
   approval pending and duration unknown. Physical call1 creates an explicitly scoped answer:
   “As recorded on January 1 ... approval remained pending and review duration was not yet known.”
2. A January8 Jira description reports approval after four days and says: “This is the January 1
   review episode; no later episode has been measured.” The source content, its timestamp and its
   native source identity are all present in physical call8.
3. Physical call8 revises the same January entry to: “A Jira issue description reports that
   Project BBBBBB entered the January 1 final approval review with rollback ownership unassigned
   at entry and received approval after 4 days; no later review episode had been measured.”
   Support mode is EXTEND, so the older entry's support is retained. Admission adds the attributed
   report presentation prefix. The cutoff for the new absence clause is not stated in the answer.
4. Checkpoint2 persists that wording. Its entry version `olstev_25edf832736aaa93110b64e7c6f068cd`
   remains active through checkpoint8. This identifies the first ambiguous durable write; it did
   not originate in February or in a later repair call.
5. Checkpoint7 adds BBBBBB's separate February outcome of zero days. It also stores a company
   belief explicitly comparing January and February: BBBBBB 4 versus0 days, with corresponding
   comparisons for AAAAAA and CCCCCC. The old ambiguous January statement remains active.
6. AAAAAA provides useful within-run counterevidence. Its correction before checkpoint6 produces
   an explicit “As of the earlier January 8 Jira description” qualification. That exact corrected
   entry version survives checkpoints6,7,8. This is supportive evidence for explicit scope, not a
   randomized comparison: AAAAAA has a different correction history from the other projects.

The formation call predates the later shared temporal-guidance repair. The latest20-call screen
replayed later packets18/24 with inherited ambiguous State. It did not test whether the current
prompt would prevent the defect at its formation point. Prevention and recovery remain different
unproved questions.

The synthetic source clause itself comes from `scripts/build_changing_company_story.py:203-216`.
The model did not invent that source-level absence. It carried the clause into State without a
self-contained observation boundary.

## Why this is the wrong unit of meaning

The paragraph combines two different questions:

| Claim | Subject of the claim | What can change it? |
|---|---|---|
| January approval took four days | One January review | A correction to that episode's measurement |
| No later review was known | A particular observer's coverage at a particular time | A new observation if it means current knowledge; no later event invalidates the historical report itself |

The January question identity appropriately scopes the measurement. It does not by itself establish
who knew about other episodes, the extent of that knowledge, or its observation cutoff. Those are
independently changing properties. The current prompt itself says to separate independently
changing questions (`prompts.py:107-122`), but the saved entry violates that intention.

There are at least two reasonable readings of the stored attributed, past-perfect wording:

- Historical report: the earlier Jira description reported no later measurement at its time.
  February does not make that historical reporting fact false.
- Current knowledge: the active company model still says no later outcome is known.
  February directly invalidates that reading.

The desired product contract requires making the relevant reading explicit in State. The model
can instead select the historical reading from source context and preserve the wording. Its KEEP
reason for BBBBBB in candidate C says the statement remains an adequate source-qualified account
of the January episode. That is evidence of a scope interpretation, not proof it ignored February.

Therefore the precise defect is unresolved scope in the durable answer. Calling all five entries
proven false current beliefs overstates the evidence. The final saved comparisons and Q8 answer
show that Fyralis actually incorporated February and reasoned about the two periods correctly.
Ambiguous reusable State still matters: another consumer may interpret the same words differently.

## Why the available mechanisms do not settle it

**Representation.** `ObjectLocalStateEntryRecord` and `ObjectLocalStateEntryContext` contain one
statement, one dimension, one lineage and entry-level support/time metadata. They do not record
which clause is an event outcome versus an observer's knowledge assertion. `effective_at` is
computed from the maximum reliable source-created/updated time (`object_states.py:2675-2682`),
not a clause-specific semantic-validity interval. It is not a missing-data fix for this ambiguity.

**Prompt policy.** The current policy already instructs clause-wise scope, explicit persisted
qualifications and separation of stable questions. But it also asks to avoid rewriting unchanged
meaning and to preserve historically valid answers (`prompts.py:170-184`, `391-407`). Given the
historical reading, KEEP appears consistent with those preservation instructions. Stronger repair
wording pushes some responses toward omitting all incidental absence clauses, including an already
explicit one. The instructions express the goals but do not reliably resolve which meaning the
entry owns or which contextual details must remain material.

**Admission.** KEEP validates issued entry/Evidence references; it does not interpret the reason or
prove each clause remains adequate (`admission.py:720-737`). REVISE validates authority, grounding,
claim-strength permissions and actual changed text before writing the complete replacement
(`admission.py:904-1003`). These are necessary structural checks. Neither path can infer semantic
truth from valid handles or from unequal strings.

**Candidate C.** The adapter changes the external output to a complete statement and compares it
with the original (`scripts/persisted_scope_answer_adapter.py:50-84`). The model still makes the
same semantic decision. Copying the original paragraph is enough to reproduce the original
historical interpretation. All goals, context and most prompt policy remain unchanged. This tests
one output adaptation; it does not prove that every possible formation/reconciliation design fails.

**Retrieval and scale.** The actual failed later packets include the old Jira text, January source
metadata, January State and new February facts, with writable required entries. These specific
failures are not explained by a missing embedding hit or insufficient mutation scope. Other
causal-dependency failures did have those defects; they should not be transferred to this case.

## Problems in our investigation and evaluator

1. **We worked downstream of the first defect.** The latest screen started from already ambiguous
   State. It did not isolate source-to-State scope preservation. That limits what the failed
   recovery candidates tell us about a core formation repair.
2. **One claimed semantic failure was an unfinished workflow.**
   `packets-20260907T201151Z/original-18-revised-E-1-result.json` contains only `search_memory`.
   There is no KEEP or other State decision. The one-call assay did not execute that Search and
   obtain finalization. The earlier table's “stale clause kept” label is wrong. There were19
   State-operation proposals and one Search request, all parsed, not20 completed updates.
3. **We combined different outcome categories.** An unqualified current absence, an ambiguous
   historical report, an omitted explicit historical qualifier, and no final answer are different
   results. Removing a valid cutoff fails the frozen preservation control, but is not automatically
   a false current world model or deletion of the immutable source/State history.
4. **Materiality was not independently justified for the cutoff control.** The plan permits
   omitting incidental knowledge-status clauses, yet the screen requires preserving AAAAAA's
   explicitly historical one. That can be a deliberate stricter retention policy; it is not a
   logical consequence of temporal coherence alone. We need to distinguish a factual contradiction
   from violating that retention preference. This does not justify retroactively changing the gold.
5. **The experiment is small and adaptive.** Five candidates × two source packets × two policies,
   one sample per cell, are not20 independent company situations. They establish examples of
   failure and a lack of qualification under the frozen gate. They do not establish that reliable
   temporal semantics is unattainable or identify a unique latent cause inside the model.

New analysis artifact `artifacts/evaluation/persisted-scope-root-cause-v1/adjudication-v3.json`
corrects the Search classification. V1/v2 and every raw response remain unchanged. Qualification
is still incomplete; there is no newly demonstrated passing full-story repair.

## What the diagnosis implies for the next executable core

Define what a State answer is allowed to assert before changing its operation encoding:

- Every material retained claim must have an intelligible subject, question, attribution and
  applicability scope. Its intended truth must survive being read in a later batch.
- Normalize relative source language when forming State. A dated report's “not yet known” must
  remain about that report's knowledge, or be omitted if immaterial. Its timestamp is not automatic
  proof of the company's knowledge or of the event's validity period.
- Do not attach a cross-episode knowledge claim to an episode measurement merely because the
  source presented them in one paragraph. If knowledge coverage itself matters, represent that
  question with its own explicit scope; otherwise retain the measurement and the original Evidence.
- Updates must preserve material predecessor claims while changing only what new Evidence changes.
  A changed string, an unchanged string and an Evidence handle do not prove that obligation.

Prove formation, recovery of legacy ambiguity and normal evolution separately, using the original
call8 plus contrasting new material. Continue allowed Search before grading finalization. Separate
contradiction, missing required meaning, ambiguity, retention-policy failure and incomplete workflow.
Include delayed evidence and factual corrections, and inspect saved State as well as later answers.
Only a measured core result should justify adding any new persisted fields, compiler or reviewer.

The strongest supported architectural diagnosis is loss of stable claim scope during fusion into
State. The exact minimal implementation that makes it reliable is still unproven. This investigation
narrows the repair target and corrects our evidence interpretation; it does not claim the fix exists.

## Reproducibility

`artifacts/evaluation/persisted-scope-root-cause-v1/formation-and-evolution-trace.json` contains the
exact relevant Evidence, original ADD/REVISE proposals and persisted checkpoint entries, with
source paths and original JSONL line numbers. `source-digests.json` records the read source hashes.
The investigation did not alter any of those inputs. No production code or accepted historical
receipt was rewritten. The report is a new investigation record, not a new implementation decision.
