# Claim-support live qualification — 2026-09-06

The fresh authorized run stopped at Q2 after forty records, two completed width-20 batches and
11 successful physical model calls. B1 passed. B2 persisted the correct bounded association with
12 explicit establishing State versions and 12 Evidence records; unrelated deployment material was
excluded and the original inquiry resolved. Q2 failed: it recovered A=3/B=4, reported a partial
3.5-day mean, and treated CCCCCC's outcome as unavailable despite current State reporting five days.
The operator stopped before batch 3. No transport failure or citation-repair attempt occurred.

## Frozen execution and evidence

- Commit: 33e3baa87d37bbcd66b3229059ba4063a82722cd.
- Runtime digest: fc9bb54b7fef9711ebbca1a4a0c79d04574e7157bafa2fc0ec41aa774aaf8907.
- Corpus v2: 611bc729e2735142d37a8e8e1e594db81c7fdd9effd0a8c7c935fc8c49b5dd7c.
- Sol medium, 180 seconds, zero transport retries, 128 physical-call ceiling, reviewed checkpoints.
- Exact-commit provider-free preflight: provider-free-20260906T135807Z; 161 records, eight normal
  batches plus revision, thirteen questions, actual Search and call-free replay, 44 scripted calls.
  The dump hash/catalog was verified and its inactive disposable database removed. Its original
  receipt remains unchanged; separate cleanup-v1.json records disposal.
- Live bundle: artifacts/evaluation/changing-company-story-v2/live-20260906T135836Z/.
- Retained database: fyralis_changing_story_41d35cd773e0.
- Dump: 359475 bytes; SHA256 ed7991db4dce282f3c5bf6d71c2a439e19043023910414f7e7126695a33e2d4c.
  Hash and pg_restore catalog verified. Normal receipt, export, prompts, schemas, raw responses,
  checkpoint reviews, runner output, separate semantic adjudication and file manifest are preserved.

## What passed

Call 1 preserved six pending review/ownership pairs and the conditional deployment relationship.
Learning calls 2–4 opened a properly unresolved six-case comparison inquiry. Q1 answered correctly.
Call 6 revised all six outcomes and locally resolved the inquiry. Discovery call 7 resumed that
same scientific question. Call 8 selected exactly the six ownership and six completed-outcome
versions, excluding the old pending versions and deployment dependency, and wrote the qualified
association. Read-only database inspection confirms the persisted lineage matches that selection.
There are twenty observed versions, one synthesized version and fifteen active entries. This is
checkpoint-level live evidence for precise Learning basis selection and handoff, not the complete
Learning lifecycle across later corrections and February cases.

## Q2 failure and directly verified wiring gap

Question calls 9 and 10 used both Search rounds. The first combined A/B/C lookup did not recover
the outcomes; the second requested only A and B. Call 11 produced a raw-Evidence answer with no
State references, omitting C's five days and the full unassigned mean of four days. No semantic
repair ran, so this is not a recurrence of the prior destructive citation-repair sequence.

The typed Question requests contained all fifteen State entries, each with entry_version_id. The
actual compact provider payload retained the statements and support handles but dropped every
entry_version_id. The schema required state_entry_version_ids and enumerated fifteen opaque
version IDs, but the payload provided no mapping from those IDs to their corresponding facts.
It exposed different durable entry handles instead. All three final answer segments used empty
State-reference lists. C's five-day statement and its legal supporting Evidence handle were present
in the actual input; missing State text, private exclusion and schema rejection of that citation
are not the cause.

The prior implementation updated the typed contract, schema and parser but missed
_compact_object_local_state in src/fyralis/providers/codex_cli.py. This is an implementation gap,
not simply model reluctance. The missing mapping is directly verified; the model's private reasoning
is unavailable, so its precise causal contribution is not independently quantified. The next bounded
fix is to forward the exact immutable identity with each exposed State entry and test the complete
serialized prompt/schema/parser path, including observed and synthesized entries. Do not guess IDs,
weaken the support validator, rewrite old receipts or automatically retry this run.

## Proof limits and lifecycle

Q1 and Q2 returned call-free individual answer replays; full-story replay was not reached. B3–B8,
February learning revision, access changes, transfer and production remain unqualified. The normal
receipt marks no_runtime_failure false because the deliberate operator semantic stop raises a
RuntimeError; all eleven provider calls completed successfully. No batch 3 began.

No source/runtime change or second live attempt was made after this failure. Original main and
all older failed bundles/databases remain unchanged. Run-only scope adds the above evidence and
updates the journey, qualification TODO, plan and reusable lesson. No new design decision is needed:
DEC-281 already requires the missing identity mapping. Registry work remains deferred.
