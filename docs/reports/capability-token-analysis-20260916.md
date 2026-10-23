# Capability live-03 token analysis

Scope: read-only analysis of saved requests, responses and usage events in
`artifacts/capability-full-flow-20260916-live-03/`, executed at `9692a7d2`.
No new model calls, runtime changes or tests. These are reported token counts, not dollar charges.

| Stage | Calls | Input | Output | Input share |
| --- | ---: | ---: | ---: | ---: |
| Initial ingestion, ten records | 5 | 103,495 | 1,849 | 46.6% |
| Learning discovery and two hypotheses | 4 | 55,633 | 7,823 | 25.0% |
| Initial advisory, Search then answer | 2 | 39,224 | 1,184 | 17.6% |
| First correction batch | 1 | 23,914 | 721 | 10.8% |
| Total | 12 | 222,266 | 11,577 | 100% |

Reasoning output is 4,549 tokens, included within output, not additional. Input represents
95.0% of all reported tokens. All twelve calls completed and reported usage; there was no
harness retry campaign. Initial QA replay made zero model calls. The blocked next attempt
is counted in the controller's attempt counter, not the global physical-invocation counter.

## Main cost drivers

1. Two-record batches repeatedly pay for large instructions. Each of the five initial prompts
   carries the same 30,444-character JSON-serialized instructions value plus about 4,042 characters
   of wrapper/marker text. Their identical prefix is 34,693 characters. Initial ingestion costs
   10,349.5 input tokens per source record in this small fixture. This is not a production estimate.
2. Context grows across batches. The compact record catalog expands from 2,646 to 10,996 characters,
   and Object State reaches 4,520 characters by batch five. Total prompt grows from 39,136 to
   52,699 characters; schema grows from approximately 6.3k to 8.8k characters under analysis
   serialization. Input increases from 19,753 to 23,194 tokens. Existing Evidence and State can
   be necessary for correct reconciliation; size alone does not establish redundant meaning.
3. Learning discovers a secondary question about the reporter's responsibility. Calls seven/eight
   spend 28,876 input and 3,708 output tokens on Search and an unresolved inquiry. This is 13.0%
   of total input, plus an unallocated share of discovery. It protects against unsupported role
   attribution, but did not deliver the target channel capability. Removing it would change coverage;
   28,876 is its observed cost, not a guaranteed optimization saving.
4. QA spends 39,224 input tokens across Search and answer, reissuing the same 10,996-character
   record catalog and 7,487-character State block. Two turns are justified by the required actual
   Search. Assess context selection before trying to remove this semantic step.
5. All calls report zero cached input. Repeated bytes therefore produced no reported cache benefit
   here. The receipts do not establish why. Prompt characters are not exact model tokens, and the
   saved user prompt/schema do not expose all provider framing; no precise hidden-overhead estimate
   or cache guarantee is justified.

## Recommended order

- Start with batching on a representative workload: compare the existing two-record setting with
  modestly larger batches while holding semantic coverage fixed. The present harness deliberately
  requires five batches before Learning, so changing its batch size alone would invalidate its gate.
  Do not change production Learning cadence merely to make this fixture cheaper.
- Audit the repeated ingestion instructions for actual duplicate rules and irrelevant phase content.
  Preserve evidence authority, identity, scope, contradiction and history requirements. Use focused
  before/after semantic cases; do not optimize solely for short output or fewer calls.
- Examine evidence/State selection and repeated schema enumeration. Trim only material proven
  irrelevant to the current operation. This run identifies growth, not an established selection bug.
- For goal-scoped work, evaluate prioritizing relevant Learning candidates using the existing seed
  mechanism. Keep broad company Learning intact unless changing its scope is explicitly intended.
- Improve budget predictability separately from token efficiency: the next call began at 198,352
  input tokens and completed at 222,266 before the following call was blocked. A preflight allowance
  estimate/reserve could reduce overshoot; it would not itself reduce useful work's token cost or
  create a strict in-flight cap.

Verdict: functionally productive, but not demonstrated token-optimal. Repeated input and small
batches dominate; output and reasoning are not the first optimization targets. Exact savings need
one controlled comparison, not another full campaign. This run cannot establish production-scale
cost, cache behavior in other executions, or dollar charges. No implementation changes made.
