# Working-account revision audit

2026-09-22. Saved native source-scope run only; zero new model calls or runtime changes.
Question: does the workflow revise its working explanation when evidence arrives, or merely
carry the initial account forward? This audit follows the original autonomous-explanation
objective, not the later cued decision-use test.

## Answer

The run demonstrates real but selective revision. It noticed a synchronization problem, sought
its later repair, and incorporated that repair. Therefore a general inability to revise the
initial account is not an adequate diagnosis. The missing controller-demand dependency never
appears in the externally recorded working rationales, despite being delivered in full.

The trace cannot distinguish the internal causes of that selective omission. No new causal
root cause or remedy is established by this audit.

## Revision sequence

| Point | Working account and change | Missing distinction |
| --- | --- | --- |
| Search request 3, before full sources | Compare deliberate staged retention against case-specific retention; seek full histories and later disposition | Controller-demand episode not yet acquired |
| Search result 3 | Delivers complete controller-demand failure/intervention plus separate sync warning | Evidence is now available |
| Search request 10 | Explains retention costs and treats non-durable sync state as the strongest exception; follows STR-4411 | No account of why ongoing workload demand defeats node removal |
| Search request 12 | Incorporates later declared zero-state configuration and restoration steps; seeks final lifecycle outcomes | Controller dependency still absent |
| Checkpoint 14 | Preserves broader source-supported account and uncertainty; names paused FDB and `skip=true` | Keeps the action without explaining the demand/capacity dependency |

There is substantive updating: the account moves from an initially fragile shutdown to later
verified declarative parking, explicitly following a source reference across time. It also
revises the strength of the general-policy claim. Calling this pure repetition or no learning
would erase observed progress while failing to explain the actual omission.

The remaining omission concerns a complementary prerequisite. Deliberate retention and
case-specific retention can both require removing workload demand before node reduction holds.
That dependency need not decide which retention explanation wins, but it matters to whether the
operational approach works. The selected question and all rationales emphasize the retention
comparison; their treatment of new evidence remains organized around it. This is observed
emphasis, not proof that framing caused the omission. Nor does the controller episode by itself
refute every meaning of “compute first”: compute removal can include quiescing workloads.

## What the executed code does

Inspected the campaign's frozen runtime rather than attributing later checkout changes to it.
The current checkout's `material_context` and `search_question` ASTs match those executed versions.

- The native Search callback keeps the same continuous model session and selected question.
  `search_question` executes Search, stores the model-supplied rationale and appends the new
  source/State material to the issued context. It does not calculate a new semantic explanation.
- Before the checkpoint, `working_explanation` is null. Intermediate externally visible accounts
  are the model's Search rationales. There is no host-written old draft replacing model revisions.
- `material_context` returns all prior `search_rationales`. Material delivery sends only newly
  available source bundles. The saved journal confirms: result3 returned1 rationale/1 source
  bundle; repeated prepare4 returned1/0; result10 returned2/1; result12 returned3/1. Thus the first
  rationale is echoed four times in result bodies while the initial source bundle is delivered
  once. Both also remain in ordinary conversation history. This asymmetric repetition is a
  possible reinforcement mechanism, not a demonstrated cause or a reason to resend all sources.
- The model remains able to revise its prose and choose follow-up searches; it exercised that
  ability for the sync repair. Question identity stays fixed, but that does not lock the
  explanation text or prohibit additional causal distinctions.
- The final explanation is supplied by the model, saved exactly, and followed by publication
  instructions. No continuation code strips the controller mechanism from an intermediate
  complete account: there is no such complete intermediate account in the external trace.

## Prompt evidence

The recorded investigation instructions explicitly say to revise the comparison after Search,
check consequential observations left unexplained, treat prior working state as fallible, and
allow original Evidence to revise the working explanation. They say the initial question is a
starting point, not a boundary on understanding. The checkpoint asks for a full source-grounded
account, connections, alternatives and uncertainties.

At the same time, Search rationales are organized around competing accounts, their uncertain
links and evidence that changes their ranking; the instruction singles out the most consequential
exception/warning. The model chose sync fragility and followed it successfully. Nothing in the
instructions explicitly requires omitting another prerequisite. The evidence supports a possible
priority imbalance, not a proven missing instruction or contradictory contract.

Requiring the original inquiry question to remain identifiable is compatible with revising its
answer. Treating that identity constraint as an explanation lock would misdescribe the code and
the observed sync revision.

## Diagnostic conclusion and stopping point

Established: autonomous working-account revision happened, but did not preserve all operationally
consequential source relationships. The controller omission appears before final writing and is
not introduced by storage, admission or source-body truncation. A strong “cannot revise its initial
account” hypothesis is contradicted; a weaker claim of selective fixation remains possible.

Unresolved alternatives include question-centered prioritization, repeated old rationales,
other context/history effects and response variability. Their coexistence in one trace cannot
establish which caused this omission. Prior generic mechanism guidance failed its native test;
purpose and context-exclusion diagnostics did not show consistent advantage. Those results remain
contrary evidence against simply relabeling a previous repair.

This audit reaches its stated stopping condition: the saved trace cannot isolate the causes.
It does not justify another patch. Any future causal intervention must change one native
continuation behavior while preserving the question and source evidence, without supplying the
missing mechanism, and must qualify on repeated autonomous explanations plus an untouched case.
No such intervention or new experiment is authorized or executed by this report itself.

## Evidence and records

[Trace and exact rationales](../../artifacts/learning-working-account-audit-20260922/trace.json).
Original journal:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-source-scope-20260922-01/history/shutdown/initial-events.jsonl`.
The prior [causal-omission audit](learning-causal-omission-audit-20260922.md) verifies exact source
body delivery and persistence; this report specifically examines revision and continuation.

Added report/trace, updated current/journey. No runtime, prompt, tool, schema, migration,
configuration or tests changed. No path superseded or deleted; all historical receipts preserved.
Decisions/TODO/learnings unchanged: no architecture, agreed deferral or causal remedy established.
