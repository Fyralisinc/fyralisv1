# GitHub local deployment recovery — 2026-11-14

Latest update: the automatic supervision blocker identified below is corrected and passes a fresh
supervisor-to-canonical real-transport rehearsal plus live signed delivery after pod replacement.
See `github-supervisor-recovery-20261114.md`. Remaining disaster-recovery/capacity limits still apply.
The following baseline and its failed probe are preserved historical evidence.

Local data recovery and bounded load checks pass. **Automatic production outage recovery does not
pass:** the activation supervisor converts transient infrastructure exceptions to ACTION_REQUIRED
and stops processing that generation. This is internal work, not an unavailable provider approval.
Live generation 2 remains healthy; no production retry policy was changed during qualification.

| Requirement | Affected path and executed proof | Result / remaining gap |
| --- | --- | --- |
| S3 outage preserves acquisition state | Actual S3 adapter behind a run-owned TCP fault proxy; governed GitHub worker and real PostgreSQL ledger | Failure observed, cursors stay at zero, restored endpoint completes capture. Synthetic provider response; supervisor retry is separate |
| Kafka outage preserves acquisition state | Dedicated broker stop/start, confirmed publisher, actual object custody and acquisition ledger | Failed publish does not advance the cursor; a restarted publisher completes after broker recovery |
| Database outage prevents uncontrolled acquisition | Run-owned PostgreSQL TCP proxy, actual governed worker | OperationalError occurs before another provider fetch; restored connection sees unchanged checkpoints |
| Automatic supervised recovery | Actual SourceActivationSupervisorV1 with synthetic healthy lifecycle and KafkaAdapterError, RawCustodyError and OperationalError | **Fails requirement:** all become ACTION_REQUIRED and the next iteration attempts no work |
| Database backup/restore | Four live exec roles quiesced; exported MVCC snapshot; pg_dump/pg_restore into a newly created database | Full logical-state and schema digests match; original database preserved |
| Files and credentials | Protected local archive; extraction into a fresh directory; native onboarding composed against restored files/database | Restored App credential passes native provider verification; generation 2 healthy, HTTP 200. No live Secret replacement |
| Broker/object data restore | Bounded export of actual GitHub topics and raw objects; fresh isolated broker/bucket | 1,216 records restored at original offsets; 272 objects / 1,952,987 bytes verified |
| Combined restore consistency | Marker audit reads restored database, Kafka and S3 together | Six normalized/raw/object lineages pass; marker revision remains one; Evidence/append counts 45/45 |
| Bounded mixed-shape load | Synthetic GitHub fixture-derived input, composed raw/Evidence roles, actual isolated S3/Kafka/PostgreSQL | 200 work items / 10 pages / 1,023,390 raw bytes; 480 normalized deliveries; 400 canonical records; all generated titles present |
| Duplicate/out-of-order safety under this load | Two reversed duplicate raw pages, then reverse replay of normalized deliveries | Item and append counts stay 400/400 |
| Design-partner capacity / production DR | Requires selected workload, SLO, infrastructure and operational recovery policy | Unqualified; local serial measurements are not a capacity promise |

The load path including replay took 34.954 seconds; total harness time including faults/migrations
was 58.047 seconds. Peak harness RSS was 212,244 KiB. There was no concurrent multi-company load,
provider-rate test, consumer-group rebalance, attachment workload or paid/model execution.
The bounded delivery shims feed actual broker bytes through the composed roles; this is not proof
of production Kafka consumer-group orchestration. Fault tests use the governed acquisition core,
not a deployed supervisor automatically recovering from those faults.

Backup tooling is PostgreSQL 16.15. The actual local database has pgvector **0.8.7**; the existing
signed-release rehearsal requires **0.8.6** and correctly rejects it. That gate remains unchanged.
This report uses a separate actual-development-state comparison. Archives omit ownership/ACLs;
production principals and grants have not been reapplied or qualified by this restore.

The Kafka restore requires retained source partitions to start at offset zero; this local export
satisfies that condition. It is not a general retained-log migration. Consumer-group committed
positions and topic settings were not restored. Original object-version IDs, retention locks,
cloud IAM/KMS, an encrypted off-host copy and point-in-time recovery are not qualified. Local
archives contain source data/credentials and remain outside Git under a mode-0700 directory with
mode-0600 archives. No restored acquisition worker was started against the real provider.

Failed approaches are preserved in the private recovery directory:

- Immediate Kafka restart retry exceeded a three-second harness deadline; shutdown reported an
  unconfirmed message. The passing run restarts the publisher using the normal 30-second recovery
  deadline. This changes only the isolated harness configuration.
- A temporary AdminClient was destroyed while topic-creation futures were pending. Retaining it
  until futures resolve corrected the export harness. The first attempt created no target topics.
- Strict script mypy initially followed untyped fixture modules. Scoped checks use silent imported
  fixtures; script-local typing errors were corrected. No unrelated test infrastructure was edited.

Reproduction entry points are `scripts/qualify_local_github_backup.py`,
`scripts/qualify_local_github_recovery_load.py` and
`scripts/qualify_local_github_transport_restore.py`; setup and limits are in the local runbook.
Scoped Ruff and script mypy pass. Actual executions supply behavior evidence; no runtime behavior
changed, so unrelated application suites were not repeated. Versioned receipts are:

- `artifacts/github-local-backup-restore-20261114.json`
- `artifacts/github-local-recovery-load-20261114.json`
- `artifacts/github-local-transport-restore-20261114.json`
- `artifacts/github-supervisor-outage-gap-20261114.json`

Internal next steps are transport-error classification/backoff in the real supervisor path while
preserving authority fences, followed by production-owner outage proof and operational restore of
consumer positions, topic policy, roles and secrets. External inputs are the chosen deployment,
workload identity/backup destination and a partner-approved workload/SLO. No external provider
approval blocks fixing the supervisor. Phase 6 and production readiness remain open.

Lifecycle accounting: added only qualification scripts, sanitized receipts and records. No runtime
code, schemas, migrations, permissions or feature flags changed. The original live stores and all
failed evidence remain. Isolated databases, buckets and private backup directories are retained;
the two isolated brokers are stopped after verification, preserving their local data. No temporary
compatibility architecture was introduced. Decisions need no new entry; the reusable supervision
lesson is recorded in learnings.
