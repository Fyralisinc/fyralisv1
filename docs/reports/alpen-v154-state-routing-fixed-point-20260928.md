# Alpen batch 18: State routing grew on every preview

## Observed failure and cause

V153 stopped before a batch-18 model call. Its rendered initial prompt and schema
were 312,578 characters against the unchanged 300,000-character limit. The 16
original sources contained 32,203 content characters, slightly less than batch
17's 33,393. The growth came from previously saved State: batch 18's request
included 100 Object owners and 149 current beliefs, including 55 for Alpen Labs.

The State router already had a 32-entry/8,000-text-character selection budget.
The shared batch builder retained every State handle shown by a preview and
rebuilt the turn to settle its review context. Runtime routing then added the
number and text size of those retained entries to a *fresh* selection budget.
The same unchanged context could select more entries on every rebuild until
nearly all stored State was in the initial prompt. The batch-18 capture showed
149 beliefs, rather than a genuinely bounded relevant subset. This was a host
fixed-point defect, not a large source batch or model output problem.

## General correction and proof boundary

Route the current context once with the ordinary budget. Credit only retained
entries that this current-context baseline would displace. The final route
keeps those previously shown entries alongside newly relevant entries without
granting a new allowance when the same context is previewed again. Synthesized
and Search-required entries remain required; the existing rendered-prompt
guard, authorization, citations and State admission remain unchanged.

The exact provider-free batch-18 capture on a clean v152 prefix fell from
312,578 to 193,545 rendered characters including schema. It selected 12
relevant current beliefs instead of 149, with no change to the 16 source
records, prompt/schema contracts or model settings. The retained-State
regression checks both invariants: repeated previews of the same context stay
fixed, and a changed context keeps an earlier visible entry while selecting
a newly relevant one. This proves prompt capacity and retention mechanics,
not the model's eventual semantic coverage.

The frozen v154 live request matched that provider-free capture byte-for-byte.
Batch18 completed in one GPT-6 Sol/high call (226.73 seconds wall; 427,906
reported input, 346,624 cached input, 7,397 output and 3,466 reasoning output
tokens). All 16 routes published; 12 State versions and three inferred Goals
were added, with no repair or failed tool result. Original-source review checked
the technical whitepaper, conditional first-deposit gate, Jira issues, QA
transcript, benchmark report, controlled-mainnet discussion and AMM/builder
dependency against accepted ownership and wording. Five uncited sources were
metadata, general background or under-specified instructions in this bounded
review. Exact zero-call replay passed. See the batch-18 source-review and
replay receipts in the v154 bundle. This local gate does not prove full-corpus
quality or downstream answer usefulness.

## Replacement lifecycle

- Modified: the existing State route budget computation and its focused
  retention regression. The v153 mixed-source Search fix remains in the new
  runtime.
- Superseded: additive fresh selection capacity for every retained handle on
  every preview. Retired now: that same-context expansion behavior.
- Preserved: frozen v152/v153 runtimes, databases, failures and receipts; all
  historical runs; exact 26,351-source/1,313-batch membership, GPT-6 Sol/high,
  600-second deadline, 300,000-character circuit breaker, original Search and
  State selection budgets, canonical State/Goal/identity checks.
- Added: this report, provider-free captured-prompt proof and a compatible
  versioned continuation from the clean 17-batch prefix. No schema, migration,
  configuration flag, dual path, model downgrade or budget increase.
- Remaining: later source checkpoints, full membership and downstream answer
  usefulness. There is no temporary
  compatibility path to clean up.

The consumer scan found one active retained-entry budget calculation, in
`semantic_loop/runtime.py`. The shared batch persists retained handles and
rebuilds until its issued request is stable; the two-pass router now converges
under that caller. Other request producers retain the same handle contract.
No persistence reader/writer, wire field, evaluator, migration, configuration
or public snapshot consumes the retired additive budget rule.
