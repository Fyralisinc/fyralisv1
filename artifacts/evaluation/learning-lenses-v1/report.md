# Investigative lenses: discovery screen, September 9, 2026

**Decision: retain evidence-first v22.** The optional lens guide was implemented as v23, tested,
and removed from the active renderer because this screen did not establish incremental value.
The exact candidate remains in `candidate.patch` and `candidate-scientific-learning.py`.
This is an inconclusive-to-unfavorable small experiment, not proof that lenses can never help.

## What ran

Eight logical/physical discovery calls: four identical-input pairs, alternating arm order.
Model gpt-5.6-sol, medium effort, 300-second timeout, existing four-seed limit.
No timeout, retry, repair or runtime validation failure. Total recorded call time 431 seconds
(about 7.2 minutes): baseline 213 seconds, candidate 218 seconds. Baseline produced 10 questions,
candidate 11. Prompt characters were 105,369 versus 108,781; this is not a token or price estimate.
Token usage was not captured by the recorder.

65 existing focused regressions passed, including failed inquiry reservations, worker scheduling,
coherent Learning, meaning admission and Scientific Learning. Scoped Ruff and mypy passed.
An AST comparison proves all non-discovery definitions stayed unchanged during the experiment;
paired prompts had identical frontier payloads. Final runtime bytes exactly match frozen v22.

## Findings

| Packet | Baseline / candidate questions | Judgment |
| --- | --- | --- |
| Mixed people and project context, 35 entries including 19 Harbor | 4 / 4 | Candidate consolidates ownership cases and asks a documentation comparison; baseline already finds bounded help versus ownership and quieter Quarry work. Different emphasis, no clear win. |
| Cross-project acceptance, 28 entries | 4 / 4 | Essentially the same four families: inputs versus success, technical versus customer acceptance, wording/provenance, bounded task ownership. |
| Sparse repeated review, 3 observations | 0 / 1 | Baseline appropriately declines. Candidate leaves the old comparison unresolved but asks when ownership was assigned within the same single review; no answer is supplied. Plausible question, marginal extra investigation. |
| Separate company fixture, 31 observations | 2 / 2 | Both find the January/February ownership-duration change and the quieter release dependency. Both retain the corrected January duration and conditional delivery targets. |

### Concrete examples

Both cross-project outputs distinguish complete execution inputs from passing results. Each includes
Quarry QRY-38: pinned inputs and a receiver existed, but a real quota constraint still caused failure.
The guide did not uniquely recover that exception.

Candidate connects Lens's disclosed collector gap to Harbor's later “processed available input”
wording. Baseline connects the same capture-gap/display observations alongside Anchor's ambiguous
offset terminology. These are useful discoveries, but not evidence of a new capability from lenses.

The sparse candidate asks whether a rollback owner was assigned before final approval. It explicitly
recognizes that the three records describe one review and does not resume the original cross-review
comparison. Nevertheless, it introduces another missing observation. Its rationale suggests that
knowing ownership timing would clarify whether approval depended on closing the gap; timing alone
would not establish that dependency. This is a question-quality concern, not a persisted false belief.

Neither arm infers employee performance from activity volume or forces one question per lens.
There are still scope cautions: candidate mixed-context documentation question asks about improved
interpretation without a measured Anchor outcome; a baseline ownership question uses “because”
where a descriptive relationship would be safer. These issues were not unique to a lens taxonomy.

## Interpretation and limits

Evidence-first v22 already directs attention to relationships, changes, constraints and patterns.
The added guide mostly names examples of work that instruction already elicits. Breadth in a list
is not demonstrated additional discovery quality. Preserve the simpler renderer until evidence
shows otherwise. We did not tune the guide after observing outputs or spend a larger budget to
search for a favorable result.

The first two packets contain unchanged public State from the actual synthetic Rook run. The other
two are **synthetic source-record projections** from the pre-existing changing-company-v2 benchmark;
they were not assimilated and do not qualify generalization to real companies. Restricted records
were excluded before any call. Selected records and their provenance are saved with the packets.
The sparse control did not include a separate unrelated update after excluding a restricted routine
record; it tests repetition and an unchanged inquiry only. The held-out packet is untuned for this
guide, not a statistically independent blind holdout from all prior development.

Review is nonblinded implementer judgment with a rubric frozen before calls, one sample per arm.
`adjudication-v1.json` provides all 21 per-question ratings and reasons, with no aggregate score
that could conceal a serious error. Questions were not tested into conclusions. Useful admitted
insights per ten calls is **not measured**, rather than zero semantic quality.

No hypothesis testing, production Search, worker writes, QA, assimilation or database access ran.
The original Rook databases and prior receipts remain untouched. Because screening did not pass,
matched testing and persistence/answer-use qualification were not triggered. Those remain the
existing next proof boundary for evidence-first Learning; this experiment does not close them.

## Lifecycle

Removed now: experimental optional-lens paragraph and v23 identity from active runtime.
Preserved: complete v22 working baseline, v23 patch, frozen prompts/requests/raw responses, source
projections, errors from preparation, tests and separate adjudication. A/B routing exists only in
the saved evaluation script, never application configuration. No schema, migration, feature flag,
additional model, worker or cleanup compatibility path was introduced.

Updated records: implementation-worktree plan, journey, decisions and learnings. TODO receives a
status note that this lens experiment is concluded without adoption, while existing downstream
Learning proof remains unqualified. Original proposal gets a receipt pointer to avoid leaving its
status ambiguous. No unrelated code or historical records were reset.
