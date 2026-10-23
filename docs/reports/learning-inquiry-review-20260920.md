# Learning inquiry review repair — 2026-09-20

The demonstrated inquiry-saving mismatch is repaired locally in `scientific-learning-v26` /
`scientific-learning-prompt-v34`. Two previously rejected questions now survive as distinct durable
inquiries. Later evidence produces a bounded learned finding for one and advances the other under
its original identity. The targeted live continuation needed one retry after a separate assessment
validation failure; this is not an uninterrupted end-to-end pass or new autonomous-discovery proof.

## What changed

The prior prompt said unrelated inquiries needed no disposition, while admission required explicit
acknowledgement of lexical lookup candidates. Shared guidance now makes that acknowledgement
mandatory without treating shared words as semantic equivalence. Stateless Learning validates an
inquiry opening before acknowledging the response, matching the existing native submission boundary.
On a review mismatch, the existing one-repair journal supplies exact authorized candidates and allows
only `reviewed_investigation_ids`, `novelty_reason` and `reuse_investigation_id` to change. The
question, assessment, evidence, reasoning and resolution test remain frozen. Correction and final
transactional admission both recheck the normal constraints. No IDs are silently filled in and no
inquiries are automatically merged because of lexical overlap.

This uses the existing durable attempts journal, provider response schema and scoped inquiry store.
Migration064 adds the new contract to the existing version allowlist; historical migrations and v25
retry accounting remain. It was applied only in isolated qualification databases. No configuration,
dependency, worker, batch-size or product change was made by this task. Concurrent company-source
import changes, including their batch settings, are outside this task.

## Local checks

183 focused tests passed: 49 core repair/native/context cases, 133 shared Learning/inquiry/provider/
background cases and one public seed-batch runtime case. New regressions replay the exact three
previously rejected outputs, reject semantic edits and forged/cross-scope reuse, persist two distinct
questions, restart before correction and after acknowledgement, preserve completed no-call replay,
and stop after an invalid correction. The provider regression exercises the real full-response wire.
Mypy (231 source files), Ruff, architecture, contract snapshot, package installation and whitespace
checks passed. This is affected-path qualification, not a new full-suite claim.

## Frozen live test and result

`artifacts/learning-inquiry-review-20260920/live/` freezes the v26 runtime, seven inputs/protocol/harness
files and known Bracken fixture before execution. The isolated database
`fyralis_review_c6f4975e87a3` clones the preserved first-cutoff database
`fyralis_qresume_24bd8fcd2f3c`; four historical seed rows and the original channel inquiry remain
byte-equivalent as JSON records. The previous failures and original databases were not rewritten.

This is deliberately a known-output repair test. Selection of the two already-discovered questions
and their exact rejected first responses is scripted. Live `gpt-5.6-sol` / medium performs the review
corrections and then assesses the same inquiries after the ten previously frozen later observations.
The 45 initial and ten later observed records are supplied through the existing test fixture path;
this does not qualify live source assimilation or repeat autonomous question selection.

| Gate | Executed result |
| --- | --- |
| Correct rejected assurance output | First correction changes only reviewed IDs and novelty reason; distinct inquiry saved. |
| Correct rejected Spindle output | First correction acknowledges both channel and newly saved assurance candidates; distinct inquiry saved without reuse. |
| Revisit assurance inquiry | Same ID resolves with a learned finding: failed extraction, one-off recovery and timely renewal. Routine extraction, durable ownership/fallback and enterprise-start effects remain explicitly unproven. |
| Revisit Spindle inquiry | Same ID advances once and stays open. Three documentation-only tasks completed without Mira, one input failed parsing; the small unmatched trial cannot settle maintenance versus documentation. Working state and next-needed retain that distinction. |
| Other inquiries and source history | Original channel row unchanged/open; observed State unchanged by each Learning pass. |
| Completed replay | Both frontiers and all four completed seeds replay with zero physical model calls. |

Five physical calls reported 127,132 input and 10,349 output tokens, below the declared 12-call /
500,000-input between-call limits. All four new seeds completed. Six pending rows remain at the
two-pass cap; this test does not claim to drain the backlog. No Search was needed in these passes.
341 runtime hashes, seven frozen input hashes and five sealed result hashes verify. The evaluator
also checks exact typed equality between each injected fixture and the rejected response, the allowed
correction fields, both resumed IDs, persisted progress and unchanged legacy records.

## Preserved failure and qualification limits

Call04's Spindle continuation marked a case as a counterexample without also marking it as an explicit
falsification test. Existing schema validation rejected it before publication. The frozen harness
called the existing failed-seed retry once with the identical prompt/schema; call05 succeeded. No
admission rule was relaxed, no runtime retry mechanism was added and both outputs remain preserved.

The frozen protocol prose said no semantic retry beyond the one-repair journal, but the frozen
harness also contained a bounded `CodexCliProtocolError`/timeout retry loop. That discrepancy is
recorded here rather than rewriting the protocol or receipts. The inquiry-saving gate passed both
first corrections; later progression is qualified with that harness retry, not as a clean protocol
pass. The separate assessment-labeling failure is not evidence that the review repair failed.

The assurance finding answers the dated renewal question. Its original evidence request also named
broader operational observations that remain absent; the close does not prove that every requested
measurement arrived or that recurring readiness is established. The saved finding states this limit.
Spindle's benefits and comparative interruption cost remain unresolved. No independent founder
review, new unseen discovery, first-attempt prompt-success rate or production deployment is claimed.

The readout's first version omitted newly supplied review IDs from its changed-field list because
serialized contracts omit default-valued fields. The corrected evaluator compares typed fields;
`live-verification-v1.json` is retained. Both versions' production frozen-meaning validator passed;
no model output or result was edited.

Five concurrent source/assimilation/retrieval files differed from the frozen runtime at closeout:
`app/source_trial.py`, `evidence/signal_types.md`, `workflows/ingest.py`, `retrieval/execution.py`, and
`semantic_loop/runtime.py`.
Learning and provider bytes for this change matched. The live proof belongs to the recorded frozen
composition, not every unrelated working-tree edit.

## Lifecycle and records

Added one repair contract, migration064, exact-output fixtures, focused tests, the lifecycle plan and
these qualification artifacts. Modified the shared Learning prompt, stateless preflight/recovery,
request snapshot, manifest and historical-v25 accounting. Superseded the contradictory current
instruction. Deleted no historical files or runtime paths; no temporary compatibility branch or
dual store was introduced. The unused private batch implementation remains unactivated; the public
batch entry point delegates to the repaired per-seed path. Full consumer inventory is retained in
`artifacts/learning-inquiry-review-20260920/consumer-inventory.md`.

Updated current position, journey, decision and reusable lesson. TODO is unchanged because no new
deferral was agreed. All earlier failed receipts, migrations, databases and concurrent edits remain.
No company database migration, commit, merge or deployment was performed.
