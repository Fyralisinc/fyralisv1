# Provider-free native source qualification — 2026-11-06

## Result

Every currently implemented native source has a provider-free executable path to its intended
canonical boundary, and the shared infrastructure has passed one concurrent all-source composition
run. This is a **provider-free all-source composition pass**, not a real-provider, production or
throughput claim.

The canonical boundary is deliberately not identical for every source:

- Jira, GitHub, Slack, Grafana, HiBob, Ashby, AWS, Figma, Miro, Telegram, Discord and Signal emit
  strict snapshots to the existing Evidence coordinator.
- Fireflies, Gmail and Google Calendar carry exact typed document-projection commands to their
  existing document/access writers.
- Notion and Google Drive retain their existing aggregate/document canonical paths.
- GitHub retains its separate code-index/code-retrieval path in addition to activity Evidence.

No model or Think call ran. No source MCP acquisition path, alternate canonical writer, dual write
or fallback was introduced.

## Executed evidence

| Gate | Result | What it establishes |
| --- | --- | --- |
| Slack / Notion / Jira / GitHub / Drive representative source suites | 199 passed | Native source semantics, replay and canonical/application behavior for those five sources |
| Fireflies / Gmail / Calendar / Grafana plus document projection/access suites | 390 passed | Exact document projection, access/lifecycle services, representative load and Grafana Evidence behavior |
| Fireflies disposable RustFS + Kafka custody | passed | Production-facing S3 custody and confirmed raw publication for one real document source |
| Telegram / Discord / Signal representative suites | 108 passed | Native message/control/DLQ/replay semantics across the three chat sources |
| New chat canonical/lifecycle boundary | 19 passed | Actual native snapshots, reloaded conversation access, PostgreSQL Evidence custody, idempotent replay and exact update/delete heads |
| HiBob / Ashby DB-backed spammer load | 131 + 132 snapshots | Native client pagination, raw custody and deterministic strict replay |
| Local RustFS object-store repair | 15 passed after fresh start and replacement; 9 after SIGKILL | Pullable dependency, versioned bucket, conditional custody and preserved versions |
| Jira full shared backbone | 100 and 1,000 record passes | S3 -> raw Kafka -> normalization -> normalized Kafka -> PostgreSQL coordinator, duplicate/control/DLQ and both commit-boundary restarts |
| Concurrent mixed shared backbone | 340 records; 20 per each of 17 sources | Eight concurrent RustFS/raw-Kafka publishers, strict DLQ plus parked redrive, 1,021 confirmed publications, exact per-source PostgreSQL control receipts and both commit-boundary restarts |

The full document selection was rerun with representative load flags and disposable S3/Kafka
endpoints enabled; it completed without skips or failures. Fireflies' current deterministic
2,000-meeting aggregate digest is
`6cc8067041e05925e4ff57bc5f4452faac4b64b844faa22784a486d888dd0a6d`.
The older committed receipt is retained as historical evidence rather than overwritten.

## Material changes and lifecycle

- Added: typed document projection transport/worker/composition; strict Fireflies/Gmail/Calendar
  raw replay; native Telegram/Discord/Signal normalized transports; trusted native-chat adapter,
  capability row and lifecycle handlers; this report and receipt.
- Modified: the closed topic catalog and local manifest; Evidence coordinator control handling;
  canonical coordinator authority union; local S3-compatible Compose stack; affected source tests.
- Superseded and removed now: raw-only shared-runtime treatment for the six sources; obsolete tests
  asserting Gmail/Calendar had no normalized/control/DLQ topics; unavailable active MinIO local
  configuration.
- Preserved: all native clients, source-specific document/aggregate writers, Evidence coordinator,
  GitHub code graph/search, historical migrations/reports/receipts and model-side MCP transports.
- No schema or migration was added. No temporary compatibility path or feature flag remains.

The work exposed one provider-shape bug: Discord `MESSAGE_DELETE` identifies the deleted message in
field `id`. Treating it as a generic resource made the deletion control non-actionable. The parser
now classifies it as a message and the control handler retracts the exact canonical item before
offset acknowledgment. A partial Discord update cannot safely fabricate a complete message, so it
retracts stale content until the native REST history read supplies the next exact snapshot. Signal
remote/admin deletes and Telegram lifecycle controls follow the same durable-before-commit rule
through their source-specific identities.

## Remaining gates

The following are still required before saying the entire ingestion system is fully end-to-end
qualified or production ready:

1. process/container termination for Kafka and PostgreSQL workers, plus backup/restore and cloud
   object-store qualification (the local RustFS SIGKILL gate covers only object custody);
2. authorized real-provider qualification where credentials/tenants are available, especially
   Google administrator DWD and unavailable HiBob/Ashby/AWS/Figma/Miro tenants;
3. separate model/Think quality, sustained throughput/backpressure sizing and production deployment
   gates.

These are independent gates. Individual source correctness must not be downgraded because the
mixed/deployed gate is open, and the individual passes must not be presented as that missing gate.

The content-free machine receipt is
[`artifacts/provider-free-all-source-20261106/source-qualification-v1.json`](artifacts/provider-free-all-source-20261106/source-qualification-v1.json).
The mixed-run receipt is
[`artifacts/provider-free-all-source-20261106/mixed-source-backbone-v1.json`](artifacts/provider-free-all-source-20261106/mixed-source-backbone-v1.json).
After the receipts were validated, the owned disposable Kafka, PostgreSQL and RustFS containers and
their three data volumes were removed. The versioned repository receipts are the retained evidence;
no disposable runtime state is required to reproduce the gate.
