# Shutdown failure: saved-run trace

Date: 2026-09-22 UTC. No new model calls. Runtime unchanged.

## Finding

Two separate boundaries failed. Learning requested issue histories in prose but supplied two
individual comment locators as its exact reads. The retrieval contract uses those locators as
the first question's exact scope; it does not infer a larger scope from the prose. Later discovery
was truncated and did not recover the controller-demand comment. Separately, the model omitted
a sync-durability warning that it did receive. These observations do not isolate why it selected
that scope or omitted the warning.

## Acquisition trace

Private evidence: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-longitudinal-baseline-20260922-01/shutdown/initial-events.jsonl`.
Search tool ordinals 3 and 5 retain exact arguments and delivered results.

The first question began “Open the exact STR-4060 and STR-4409 Jira records, including authorized
comments and later updates”. Its `source_reads` instead contained:

- `jira://offline/STR-4060/comment/000f9ad766fa93c4732f4261d43bdeed22b768ce5f2270288548016cc252d475`
- `jira://offline/STR-4409/comment/01336966a6520185fdc532932ac3cdea9623c3c63f23af9835623fa3ee52139e`

`_exact_source_reads` in `retrieval/postgres.py` resolves each locator and its descendants under
`/comment/`. A comment locator is not promoted to its parent issue. Search then restricts the
first question to exact Evidence programs. Its receipt confirms one exact program with two
candidates. The other two questions remain ordinary discovery. This is the explicitly recorded
structured-source design, not newly discovered accidental compiler behavior.

Round 1 delivered four records; round 2 delivered four, with one overlap. Round 1 used an 8,000
character exploratory budget and round 2 used 16,000. Both reported truncation, including section
caps and character-budget omissions. Those receipts alone do not identify the exact ranking or
filter at which every missing comment disappeared. Do not attribute the controller miss solely
to a budget without an intermediate candidate trace.

Provider-free replay against the isolated shutdown database with the campaign's frozen runtime
reproduced both plan digests and delivered locator lists. A diagnostic request using issue roots
`STR-4060` and `STR-4409` retrieves the controller comment ending `a2277ebd...db1668` with the
existing exact-family reader. An initial generous-budget diagnostic also returned the other
issue-family comments; a second diagnostic follows Learning's existing budget-doubling behavior: 8,000 and 16,000
characters fail explicitly; 32,000 succeeds and includes the controller comment.
These diagnostics change retrieval input, not production code or model behavior. They demonstrate
availability and a working route to the missing record, not that the model will choose that route
or explain its content correctly. No new access, source import, or model stage is needed for this
record. Replay script and output are preserved in the private `shutdown-trace-20260922` folder.

## Synthesis trace

The second search delivered the STR-4409 issue snapshot, including:
“Changes must go via a values PR plus a manual sync - kubectl scale alone does not survive the
next sync.” The checkpoint at tool ordinal 7 discusses re-garbling, invalid seeds and Chainflow
allowlisting but omits this durability condition. It describes the common mechanism as separating
reversible compute savings from resources retained for recovery and recreation costs.

The checkpoint identifies final disposition as its weakest link and asks for a later Testing II
and deletion decision. That is observable prioritization: it pursued evidence about final
reclamation rather than fully explaining how compute reduction remains effective. It is not
access to the model's hidden reasoning or proof of a particular cognitive cause. A broader issue
read could fix the acquisition gap while leaving this synthesis omission untouched.

## Why completion was allowed

`scientific_learning.py`'s native `explain` callback checks that the explanation is nonempty,
authorizes source contexts and saves the text with the current search count. Submission requires
a current checkpoint, validates assessment references and applies inquiry/publication rules.
It does not establish semantic completeness against an independently known operational answer.
The run saved an open inquiry, not an admitted general belief. Its explanation explicitly notes
truncation and inconclusive absence. Two of three Search rounds were used; the unused round does
not prove that an additional search would have repaired the explanation.

Thus completion means the investigation's submission was valid and persisted. It does not mean
its operational explanation passed the evaluator. Adding a keyword checklist would confuse
those two meanings and would not establish autonomous understanding.

## Decision and next boundary

No new runtime defect has been demonstrated sufficiently to justify another production repair.
Preserve exact comment reads: silently expanding every comment to its whole issue would change
intentional direct-read behavior. Preserve the rejected reconstruction decision. Do not claim a
fix for selective synthesis from retrieval replay.

The smallest remaining hypothesis is a scope-selection problem at the existing tool boundary:
can Learning distinguish an individual comment read from an issue-history read and check that
the returned scope fulfills its own request? The current tool description says reads include
Jira comments without explicitly distinguishing these two inputs. Clearer scope guidance is a
candidate, not a proven remedy; qualify it before adoption. Independently retain the delivered
sync warning as the synthesis regression. Success must include decision-relevant use, not merely
retrieving more records.

Only this report, current/journey records and private diagnostic artifacts were added. No source,
contract, schema, migration, configuration, production prompt, or tests were modified. No items
were superseded or deleted. Decisions and TODO remain unchanged because this audit adopts no new
architecture or explicit deferral; learnings remain unchanged because the boundary distinction
is already recorded. Historical receipts remain intact.
