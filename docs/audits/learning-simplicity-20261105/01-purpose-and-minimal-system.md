# Product purpose and the smallest sufficient Learning system

## 1. Outcome, not machinery

Fyralis should develop useful, company-specific operational understanding from the company's evidence over time. For Alpen, that means being able to explain what can be done, by whom, through which steps and prerequisites, where a process fails, what changed, what remains unknown, and how that knowledge changes a founder's next decision. An answer should distinguish reported fact, attributed claim, inferred explanation and uncertainty.

Learning's contribution is a justified change in that understanding. A read receipt, completed batch, saved investigation or capability count is not itself that contribution. A useful question may legitimately conclude that there is no new claim, that an existing explanation survives, or that a specific unknown needs a particular person's answer.

There are two different evidential demands. A bounded, attributed description of one operating episode can be useful without proving recurrence or causation. A generalized scientific claim needs stronger comparison and contrary evidence. Current code already distinguishes descriptive capabilities from learned-belief admission. Simplification must preserve this distinction rather than force every output through one evidential template.

## 2. What the current product must retain

| Requirement | Why it exists | Smallest obligation |
| --- | --- | --- |
| Accurate attribution and version identity | Sources change and different people make conflicting claims | Retain exact source/version, speaker/owner where known, dates and qualifiers; do not silently turn an account into a fact. |
| Current read and write authority | Previously readable data can be withdrawn | Freshly authorize material at exposure, effect and downstream replay boundaries, including required provenance. |
| Temporal meaning | Later evidence must not silently enter a frozen research run | Distinguish frozen observed cutoff, current visibility and explicitly allowed same-pass outputs. |
| Evidence versus explanation | Synthesis is not a new observation | Keep observed State/source support separate from model-authored inference and Goal orientation. |
| Semantic choice | Usefulness, entailment, novelty and counterexamples require judgment | The model chooses meaning; host validates scope, types, identity, admission and effect rights. |
| Useful durable unknowns | Some questions need future evidence or human attribution | Persist consequential unresolved inquiry with its basis and resolution need; do not create an inquiry for every transient tool failure. |
| Maintenance and fairness | New evidence can invalidate old understanding | Preserve exact pending source intervals and fair opportunity to revisit affected knowledge/subjects. |
| Safe interruption | Useful work can finish before the whole frontier or conversation | Preserve accepted siblings, known publications, context and checkpoint; do not rerun committed effects. |
| Honest budgets | An unknown charge cannot be guessed away | Admission before dispatch, one identity per physical call, reported usage settlement, held unknowns and bounded correction. |
| Downstream usefulness | Learning must alter Goal/Ask behavior | Expose freshly authorized completed research and distinguish it from observed/pending context. |

These are requirements, not endorsements of the present number of classes, callback layers or JSON copies.

## 3. A formal core

Represent a research obligation as `W = (scope, trigger_versions, purpose, target?, snapshot, profile)`. The existing pending-work/seed records already carry these distinctions. A question has an immutable issued identity and an evolving working context:

`Q = (id, initial_context_digest, current_context_digest, accepted_result?, checkpoint?)`.

An accepted effect must satisfy:

`accept(effect) ⇒ issued_references ∧ current_read_authority ∧ write_authority ∧ temporal_admission ∧ typed_contract ∧ evidence_policy ∧ idempotent_identity`.

Fresh permission is time-dependent. An immutable dependency plan can be reused; an old allow/deny verdict cannot be treated as current. A cached body/receipt must still meet the existing content-integrity contract. The retained proof deliberately mutates saved bodies, so caching a database row ID alone is insufficient under today's contract.

The physical call is a separate tuple:

`I = (invocation_id, reserved_budget, process_state, reported_usage?, terminal_state)`.

There is no implication `accepted_result ⇒ known_usage`. Nor does `published_capability ⇒ completed_research`. These two false implications explain why collapsing all statuses into one would reintroduce earlier failures.

For any acknowledged work interval, the coverage invariant is:

`acknowledged_trigger_versions ⊆ terminally_disposed_or_explicitly_carried_work`.

For concurrent pending work, acknowledgment subtracts the exact claimed source set, not all work currently present. New arrivals must survive.

## 4. Proposed ownership, using existing components

```mermaid
flowchart LR
  Intake[Assimilation completed observations] --> Worker[Existing worker: claim and checkpoint]
  Worker --> Question[One native question coordinator]
  Question --> Read[Authorized material boundary]
  Read --> Model[Semantic research and explicit choices]
  Model --> Finalize[Native finalization and domain writers]
  Finalize --> Journal[Accepted result or explicit partial checkpoint]
  Journal --> Worker
  Journal --> Consumers[Goal and Ask authorized readers]
  Budget[Invocation and usage owner] --- Question
```

This is a responsibility diagram, not the current number of calls or a new service deployment. Keep `BackgroundLearningWorker` as cohort/claim owner and `PostgresScientificLearningLoop` as research lifecycle owner. Make provider/MCP adapters carry a single current command contract rather than independently interpreting research progress. Existing stores remain authoritative for their domain effects. The usage owner retains physical settlement.

The proposed model interface has four conceptual responsibilities: choose a useful question, read additional authorized material, state/revise an explanation with selected support, and choose an explicit disposition/effect. These are conceptual operations, not an instruction to replace the current eleven tools with exactly four before measuring them. Capability exploration and explicit partial publication may still need separate reachable commands.

## 5. Before and after, on the same type of Alpen question

**Before, current interaction:** A question asks why a particular operational handoff is blocked. The host selects trigger State, prepares a context, transforms it into handles and material fields, and the model requests pages. Each page can reauthorize a large prior-input graph. The model looks up investigations, reads capability records and sources, maintains an explanation and evidence coverage, selects an eligible retained capability review, possibly publishes a capability, then submits a separate result. A review-reference mistake may require another submission. A deadline can preserve partial work yet require a new conversation to restore context. Finally the CLI must emit its terminal output and usage; a saved result alone does not finish that physical obligation.

**After, proposed interaction:** The existing coordinator owns the exact question and working draft. It presents the useful context with explicit omissions, issues only legal current reference choices, assembles pages itself and reuses the immutable provenance plan while performing fresh checks. The model spends its turns on the handoff explanation, contrary evidence, the right capability/unknown and the next useful question. A correction edits the retained draft through the same contract. The host finalizes the chosen domain result and records a checkpoint for anything unfinished. If an independently useful capability must be published early, that is an explicit partial-save operation with its own receipt, not an implicit completed research flag. Physical usage still settles normally within the existing limit.

The improvement sought is fewer representations, correction turns and ownership handoffs. This example does not establish a speedup or prove that a smaller brief preserves all useful reasoning. Those need matched complete-operation and semantic comparison.

## 6. Things not to simplify by decree

- Do not equate one Object history with an independent business occurrence. Removing comparison metadata must not fabricate causal confidence.
- Do not replace current authority with a session permission cache or make citations the only dependency when the result was influenced by more inputs.
- Do not silently rebase a frozen question to newer State to avoid a rejection. Pre-call eligibility may detect some impossible proposals; changing the cutoff is a different authority decision.
- Do not treat inquiry equivalence, work-item identity and an outbound human request as one thing. They have different effects and ownership.
- Do not enlarge budgets, change the model, increase concurrency or weaken evidence admission as a substitute for reducing protocol work.
- Do not rewrite everything merely because the central files are long. A file split that leaves the same state machine and contract duplication is organization, not simplification.
