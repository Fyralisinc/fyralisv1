# Rook downstream driver — wired, no live run

Worktree: /Users/rachinkalakheti/Documents/ChatGPT/fyralis-rook-demo-stage
Branch: codex/rook-demo-known-identities; selected main base remains 4eded825.

The driver now calls the supplied-reference adapter, ordinary assimilation/reconciliation workers,
automatic Scientific Learning and current Search/QA/State embedding composition. It imports no
automatic identity implementation and never uses the company runner's alias-binding ingestion loop.

Preflight schedules all 238 records and 66 questions in 91 operations. Exact historical cutoffs yield
25 ingestion chunks of 5–18 records. The configured assimilation target is 20, but checkpoint/access/
revision boundaries can produce smaller actual batches, whose member counts are retained. Do not
interpret this fixture as a full-batch throughput test. Source contents and gold remain unchanged.

Execution records source-to-Evidence mappings, provider input/schema/output, embedding attempts,
per-operation State and execution counters, Learning events, failed attempts, cursors and database
dumps. Failed work never advances the cursor. Completed operations skip on resume; incomplete batches
prevent checkpoint promotion. QA replays the original snapshot and verifies no new provider calls.
Model and embedding caps include failures and survive restart. Runtime/config/input drift prevents
resume. No cap expansion or silent retry configuration is added.

Validation: 11 tests pass over scheduler, full controlled 238-record/66-question execution, failure/
resume, completed replay, worker ordering, incomplete-batch rejection, QA principal/snapshot replay,
both call caps, and actual no-call runtime composition. Lint and public contract checks pass. These
are orchestrator controls with scripted backend outputs, not assimilation or semantic quality tests.
The preceding three ingestion-stage tests remain separate evidence; no production runtime changed.

No live database, assimilation, QA, Learning, model or embedding execution started during wiring.
The disposable composition-test database was cleaned up. The next gate is explicitly bounded live
execution using the CLI described in benchmarks/rook_known_identity_v1/README.md.

Updated journey, decision, TODO, plan and handoff records. No additional learnings entry was needed:
this work applies established source-cutoff, durable-replay and separate-proof-boundary contracts.
No components removed, compatibility paths added or old runs changed.

Latest offline preflight: /Users/rachinkalakheti/Documents/ChatGPT/fyralis-rook-demo-stage/artifacts/evaluation/rook-downstream-v1/preflight-1f17cae71bbb.json
Test log: artifacts/evaluation/rook-downstream-v1/driver-tests-verified.txt
