# Rook v2 first-18 live pilot — 2026-09-08

The authorized live qualification stopped before a model proposal. This run provides no new
semantic-quality evidence for deletion, Tidal, numerical qualifications, QA or replay.

## Scope and retained evidence

Run: `artifacts/evaluation/rook-downstream-v1/live-350fd82e6ee3`.
Database: `fyralis_rook_downstream_625de6e8d36e`.
Receipt: `receipt-668abae4471b.json`; database dump: `checkpoint-05f4360450d8.dump`.
Frozen v2 preflight: `artifacts/evaluation/rook-formation-repair-v1/preflight.json`, SHA256
`c22047d619e1aa552af9560bccafe27ff2a90b3612f778ef8e61e08dc0b4bd24`.
18 records only, July 3 cutoff, automatic identity resolution disabled; caps32 model/128 embedding.
Actual usage: 1 model attempt, 0 embeddings. Runtime fingerprint remained unchanged.
Physical packet contains exactly the18 authorized source bodies, with corrected Harbor document,
Relay channel and Mei author associations. No evaluator gold or later source records were included.

## Observed failure

The gpt-5.6-sol medium call timed out after300.021 seconds without a response. Provider progress
showed startup and turn-start events, then waiting until process_timeout. No proposal reached
admission: zero State versions, no repair or withdrawal, no QA/Learning/replay qualification.
The driver correctly refused to advance its checkpoint while assimilation remained incomplete.

The49,497-byte prompt is only about1.6% larger than the48,718-byte first prompt in prior successful
run live-a01199430ab0, which returned in116.135 seconds. Both have the same missing
supports_parallel_tool_calls cache warning and initial stderr length. These observations do not
establish the internal cause of the provider stall; the warning alone is not a diagnosis.

## Recovery issue established by code and database

The batch is retryable with provider_call_failed, current_attempt1. All18 assimilation outbox
rows remain processing, with leases ending2026-07-03T15:17:00Z. The demo MutableCorpusClock
remains2026-07-03T15:12:00Z while real time passes. claim_outbox_events in
src/fyralis/evidence/postgres.py requires processing leases to expire against that injected clock.
The retryable outcome path in src/fyralis/workflows/ingest.py does not acknowledge/release those
leases. The driver resumes the same ingest operation at the same source timestamp, so ordinary
resume cannot reclaim them. This explains the incomplete-batch stop and blocked recovery, not
why the provider failed to respond.

Next repair should give the demo an explicit bounded way to advance its worker clock through
lease expiry without advancing source membership or changing source occurrence timestamps.
Prove recovery and cap accounting without providers before attempting another live qualification.
Do not edit retained leases manually, increase the timeout, or infer semantic success from prior tests.

## Lifecycle and proof boundary

Added this report, live artifacts and a disposable retained database; updated journey, plan and TODO.
Runtime, contracts, schemas, migrations, configuration, sources and tests unchanged. No cleanup,
identity work, additional records or second live attempt. All prior failure and success bundles
remain intact. No new architectural decision; the reusable frozen-clock recovery lesson is recorded.
