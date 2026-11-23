# Prompt-only answer fidelity comparison

2026-11-19 · `codex/multimodal-ingestion-20261111` · base `1160d2b8e3a7`.

**The clearer candidate did not fix the saved Alpen failure. It was not promoted.** The runtime
prompt, existing tests and preservation manifest are restored byte-for-byte to the base revision.
The exact candidate patch and its executed proof are preserved in
[the study artifacts](artifacts/ask-prompt-comparison-20261119/execution.json).

## Requirement and experiment

Answers must retain decisions and conditions that materially affect the requested understanding,
without adding a reviewer. The experiment changed only `FINDING_GUIDANCE`: prioritize fidelity
over brevity; distinguish settled subdecisions from broader uncertainty; retain prerequisites,
sequences and alternatives; attach uncertainty to the claim it limits; shorten incidental history
first. It introduced no company-specific rule, output field, model, schema or runtime policy.

The candidate was frozen before authoring two new synthetic transfer cases, and before any live
output. The Alpen case uses the saved question, all **549 archived originals / 67 complete selected
Slack threads**, and the **ten saved current State statements with their complete support closure**.
The historical scratch database was already retired. These inputs were restored through native
Evidence/State interfaces into fresh owned fixtures, with new native identifiers and formation
metadata. Historical identity/learning execution was not replayed or requalified. No active company
database was copied or written, and no new company facts or employee answers were generated.

Each baseline/candidate pair used identical decoded question records and output schema; the
runner asserted exact equality. All ten Alpen statements, and all three statements in each transfer
case, were delivered. Both arms used `gpt-6-sol`, medium reasoning, 180-second contact timeout,
Codex CLI 0.147.0 and the same current Product Ask configuration. Only the finding guidance differed.
Order was fixed before execution: baseline first for Alpen/software, candidate first for steel.
The rubric was frozen before outputs. Assessment below is source-based analysis of the actual final
answers, not another model contact or keyword scoring.

## What survived

| Case | Existing prompt | Clearer candidate |
| --- | --- | --- |
| Saved Alpen release question | Retains the latest direction, but omits the bulk-recovery prerequisite/alternative and explicit tag-pinning decision. | Same important omissions. Also says recovery **used** the prepared hotfix branch; the supplied account establishes readiness, not that execution. |
| Unseen steel restart | Retains 40% cap, pressure-test and supervisor requirements, cold-inspection alternative, open full-production approval, and settled sensor choice. | Retains the same material conditions and decision. |
| Unseen software rollout | Retains settled endpoint/adapter decision, both eligibility requirements, old-route alternative, limited pilot scope, and both rollback-exit requirements. | Retains the same material conditions and decisions. |

Neither synthetic case invents an approval prerequisite for the unconditional delivery/publication
fact. The steel baseline adds a caveat about acceptance/use being unestablished; the candidate more
closely states that the receiving record attaches no acceptance/use condition. This small wording
difference is not evidence of a general quality improvement.

In Alpen, the candidate's generic reference to aligning dependency tags does **not** retain the
reported decision to pin inter-repository dependencies by tags. Likewise, reporting recovered
proofs while omitting the bulk-reset prerequisite and small-batch alternative fails the frozen
criterion. These answers are incomplete overviews, not demonstrated unsafe reset instructions.
The candidate's branch-use wording is an unsupported inference, not proof that the contrary event
occurred. [Criterion-by-criterion assessment](artifacts/ask-prompt-comparison-20261119/quality.json).

## Actual lifecycle and bounds

The named candidate gate passed: `make test-qualified-findings PILOT_PYTHON=.venv/bin/python`
(60 cases, including the candidate-only rendered-prompt regression). It retained existing CLI/API,
compiler, source-scope, correction, current-State, Goal, follow-up and storage coverage. A separate
provider-forbidden native study exercised all six real HTTP Ask paths, including malformed-wire
feedback → explicit correction → canonical save → separate-process model-disabled reading.

Before opening the live allowance, and again before each dispatch, the runner required the matching
passing source-bound proof and fresh authority. Its native gate exercised rejection of missing,
failed, stale and foreign-model proof. Historical closed evidence remained hash-exact. The current
runtime was restored only after the completed study was closed; its archived candidate proof is
not current-runtime spending permission.

The user-authorized fresh aggregate ceiling was **12 contacts, two per answer, a 15-minute dispatch
window, 10 MB input and a 1M reported-input-token stop threshold**. Reported tokens cannot enforce
an in-flight hard token ceiling. Actual execution settled at **six contacts / 118.4 seconds /
136,224 input tokens**. Each answer completed in one contact, without source lookups, retries,
employee contact or a reviewer. All six answers passed same-process save/read and independent
fresh-process reading. Ask left the fixture State unchanged. The allowance is closed; unused
capacity is not a new allowance.

All **21** owned fixtures/copies across unsuccessful provider-free setup, completed native proof
and live comparison were retired after preserving compact evidence. Exact OID/client checks and
final catalog absence passed; nine were live-study fixtures. Approximately 95.9 GB free remained
at closure. The native setup failures and their corrections are retained: mention bindings require
literal text; Person ownership is distinct from explicitly grounded people; effect grounding must
name the target even when entry grounding is empty. None spent a model contact or weakened runtime
validation. [Execution, retirement and artifact hashes](artifacts/ask-prompt-comparison-20261119/execution.json).

The raw private live receipt contains an unupdated `provider_contacts=0` summary placeholder.
Its settled usage ledger, six completed usage events and six request/response pairs agree on six;
the public execution receipt reconciles this explicitly without rewriting historical evidence.
Raw prompts, records, answers and ledgers remain ignored under
`.fyralis-local/ask-prompt-comparison-20261119`; Git contains hashes and compact evidence only.

## Disposition and remaining gap

Added: versioned experiment artifacts and this result. Modified: current position, journey,
decision and reusable lesson. Rejected: the candidate runtime guidance and its candidate-only test;
both remain in the archived patch. Restored: the three edited source/test/preservation files.
Preserved: baseline runtime, wire versions, all existing assertions, source authority, historical
receipts, pauses, data and closed ledgers. No migration, configuration, UI, background job,
compatibility path, deployment or GitHub push was added. No new TODO deferral was agreed.

The experiment completes the requested bounded comparison, but **the desired Alpen fidelity fix
remains unimplemented**. Both prompts pass the simpler new cases; neither passes the difficult real
case. This does not establish that every prompt-only approach will fail, that a reviewer is
necessary, or what mechanism inside the model caused the omissions. A further candidate needs
fresh native admission and separately authorized qualification; this closed study cannot be resumed.
