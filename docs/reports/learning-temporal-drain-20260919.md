# Temporal Learning backlog continuation — September 19, 2026

Extra processing recovered useful cross-time understanding, but the held-out prediction gate still
failed. Eleven additional passes were attempted with the same four-slot scheduler and no new
observations. All unclaimed work was processed; two subject obligations remain claimed by one failed
investigation. This is not a successful exhaustive drain.

The saved findings answered **1/7 determinate cases correctly**, abstained on the other six, and
correctly abstained on the genuinely unknown eighth case. There were no incorrect definite answers.
This supports giving Learning more opportunity to investigate, but does not establish that increasing
per-pass capacity alone would meet the desired depth. No larger-capacity configuration was tested.

## What changed in understanding

The third extra pass (seventh overall) found the August receiving pattern: acceptance aligned with a
matching destination key or active signer/destination delegation; green builds and intact delivery
were insufficient. Two later passes revised that finding with additional deliveries. An apparent
exception was correctly resolved through the older Meadow Logistics/K-17 mapping.

The eighth extra pass connected September outcomes to the withdrawn SA-17 grant and new SA-23 grant,
but did not recover Harbor Commerce's applicable destination mapping. It therefore saved a bounded
co-occurrence and explicitly withheld the complete authorization explanation. The final forecast
likewise lacked Harbor Commerce's key and the precise R1/R2 effective-time boundary in saved findings.
The correct P1 answer used the recovered Meadow/K-17 mapping. The original observations contain the
missing bridge facts; their presence in storage did not ensure useful retrieval and preservation.

Eight learned-State writes comprised six additions and two revisions, not eight independent insights.
One investigation returned no_candidate. Ten of eleven frontier passes completed; the sixth has one
failed hypothesis. There are eleven active learned findings including the original five. Some new
findings concern irrelevant operations-status patterns. All 121 original observed-State versions
were verified unchanged, and support for several new findings spans all four input waves.

## Queue progress

| Additional pass | Remaining rows | Remaining source obligations | Result |
|---|---:|---:|---|
| Start | 31 | 182 | 104 distinct original versions, with shared obligations |
| 1 | 27 | 166 | Operations comparison |
| 2 | 24 | 142 | Operations comparison |
| 3 | 18 | 122 | August receiving rule alignment |
| 4 | 15 | 102 | Revised with Elm |
| 5 | 12 | 82 | Revised with Iris/older key mapping |
| 6 | 10 | 65 | Discovery progressed; hypothesis failed after one retry |
| 7 | 7 | 47 | No candidate |
| 8 | 3 | 29 | September grant/outcome comparison |
| 9 | 3 | 17 | Company operations comparison |
| 10 | 3 | 5 | Delivery/internal-status distinction |
| 11 | 2 | 4 | No new seed; all unclaimed work exhausted |

The two retained rows concern Kestrel and Linden and belong to failed pass 6. A source obligation
is a subject/version association, not a unique unseen fact. A claim may cover up to twelve versions;
discovery may combine subjects or clear work without publishing a finding. Thus four claim slots do
not mean exactly four findings or four rows removed. No background-worker throughput claim follows.

## Search exposed a concrete runtime defect

Three autonomous Search rounds ran. Pass 6 retrieved the April R1 ledger and July R2 release schedule,
which were absent from its initial twelve histories. This meets the original relevant historical
retrieval gate. However, its valid quotation of the returned R2 rule was rejected as an unissued
observation. The exact supported retry failed for the same reason.

The frozen runtime's `_merge_search_trajectories` only adds a new history while fewer than twelve
histories are selected (`scientific_learning.py:3666`). It nevertheless retains the full Search
results in `search_rounds`, shown to the model. `validate_learning_assessment_references` validates
basis quotations against `request.trajectories` only (`scientific_learning.py:614`). Therefore a
returned history can be visible in the prompt but ineligible for citation. Both failed responses
quoted an actual returned statement exactly; this was not fabricated support.

A read-only reproduction runs the original validator on both saved responses: both fail against the
accepted twelve histories and pass the basis check when the actually returned Search histories are
included. This is a diagnostic, not a runtime fix or admitted result. No validator was weakened, no
failed response rewritten, and no original source or learned-State write was manually inserted.
Goal audit metadata omitted from model transport was excluded only from this isolated basis-check
reconstruction; factual histories and responses were unchanged. The active checkout currently has
the same merge bound; this result qualifies the frozen standalone `run_next_seed` path, not every
production/native execution route.

Passes 8 and 10 also searched, but added no previously absent State versions. They did not recover
the missing destination mapping. Correcting the visible-versus-citable inconsistency is a concrete
next repair; retrieval/selection and saved-knowledge completeness need separate qualification.
Increasing four-slot capacity alone would not fix that inconsistency.

## Execution and proof boundary

Used the original frozen scientific-learning-v21 / prompt-v29 runtime, gpt-5.6-sol at medium effort,
the same PostgreSQL database `fyralis_temporal_adca5f6e98da`, and unchanged discovery/source limits.
Verified all 333 frozen runtime/migration files against the original manifest. Backed up the database
before continuation. The predeclared cap was twelve additional passes, 65 calls and 4M input tokens.
Stopped after eleven attempted passes because only failed claims remained.

The harness initially stopped on the sixth-pass error. A separately saved recovery plan/harness
continued independent unclaimed work without resetting or retrying those failed claims again. This
is an explicit execution deviation, not a clean uninterrupted run. Completed frontiers and completed
hypotheses replayed with zero model calls. The failed sixth hypothesis is not claimed replayable.
The forecast was frozen before host-side scoring and received only active learned statements and
unseen scenario conditions. It did not receive original State or the hidden key.

Twenty-six provider calls: eleven discovery, fourteen hypothesis calls (including Search follow-ups
and the failed retry), and one evaluation forecast. Usage: 643,242 input tokens, including 48,896
cached; 56,720 output tokens. About 23.3 minutes elapsed from the first request receipt to the final
forecast receipt, including recovery/analysis gaps; this is not a clean latency benchmark.

This is a continuation of a synthetic State-seeded Learning test, not an independent replication,
source-to-State assimilation test, full QA test, real founder-surprise result, or causal intervention
study. The complete temporal mechanism and prediction gates remain unmet, despite historical Search
and observed-State-grounded revisions now being demonstrated.

## Receipts and lifecycle

[Continuation artifacts](../../artifacts/learning-temporal-drain-20260919-01/),
[analysis](../../artifacts/learning-temporal-drain-20260919-01/analysis.json),
[forecast](../../artifacts/learning-temporal-drain-20260919-01/forecast.json),
[Search basis reproduction](../../artifacts/learning-temporal-drain-20260919-01/search-basis-reproduction.json),
[reproduction script](../../artifacts/learning-temporal-drain-20260919-01/reproduce_search_basis.py),
[original four-pass report](learning-temporal-depth-20260919.md).

Added continuation/recovery harnesses, analysis/reproduction, immutable request/response receipts,
database backup and report. Modified only the isolated test database and project current/journey/
learnings records. Production runtime, prompts, contracts, schemas, migrations, configuration,
dependencies and existing test suites are unchanged. Nothing superseded, retired or deleted;
original results, failures and receipts preserved. No new architecture decision or explicit
postponement agreement occurred, so decisions/TODO records need no change. Runtime repair and a
larger-capacity experiment are not represented as completed work.
