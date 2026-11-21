# GitHub Kafka position and policy restoration — 2026-11-14

The bounded local restore/restart/replay gate passes on real Kafka, PostgreSQL and S3-compatible
stores using archived live GitHub data. It does not qualify production disaster recovery or close
the overall onboarding plan. No provider mutation, new consent or model call was needed.

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Coordinate a recoverable cut | Four quiesced local ingestion roles → database/files backup → Kafka/S3 export | Source schema/logical digests match restored DB; source topic ranges, policies and group positions unchanged throughout export; live roles resumed afterward |
| Restore actual consumer positions | Raw group and canonical normalized/control group → explicit partition offset lookup → inactive-target offset restoration | Two groups, nine partitions; exact next offsets restored, including one genuinely unset position |
| Restore effective topic policy | Four topics → effective writable config snapshot → fresh target creation/readback | 132 settings plus partition counts/replication factors match; seven-day topic retention survives a target broker with one-hour defaults |
| Preserve archived custody | Original Kafka offsets/keys/values/headers/timestamps and raw S3 keys/digests | 2,274 Kafka records and 514 objects (3,585,605 bytes) restored and read back; cold Kafka/DB restoration also uses sealed archives without consulting live source stores |
| Resume without historical duplication | Actual subscribed manual consumers → composed raw/Evidence owners | Both real groups acquire assignments and initially read no old records; canonical items/appends stay 45/45 |
| Recover a raw commit interruption | Confirmed normalization publication → forced exit before raw commit → broker restart → same-group restart | Committed raw positions unchanged at the forced exit; all five acknowledged duplicate/reverse raw replays are read after restart |
| Recover a canonical commit interruption | Durable DB receipt → forced exit before normalized commit → same-group restart | DB receipt exists while normalized offset stays unchanged; restart drains 193 deliveries; normalized receipts grow 1,309 → 1,501 while canonical items/appends stay 45/45 |
| Preserve an unset position | Control partition 0 with no saved commit → append first record → canonical consumer | Offset-zero control reaches CONTROL_COMPLETE and next offset becomes 1; no implicit skip to the new end |
| Preserve rejection evidence | Historical quarantine and DLQ → restored stores → replay | Quarantine remains 1; no new DLQ records; existing 441 empty-page DLQ records preserved without redrive |
| Preserve the live deployment | Original kind pod, stores and exact generations | All five roles running; predecessor disconnected, successor healthy; live canonical counts 45/45; live consumer positions never reset |

There can be duplicate normalized broker publications when a worker exits before committing its raw
input. The proof establishes replay completion and duplicate-safe canonical effects, not exactly-once
Kafka publication. The explicit shutdowns are injected at real consumer commit calls after the
preceding publication/DB transaction, followed by actual broker stop/start and fresh consumer instances.
An additional restart after drainage compares both groups' complete final next-position maps,
effective policies and log ranges before/after. They match exactly; the receipt records all nine
positions. This independently checks persistence of the canonical group's completed tail as well.

The original live cut restored to broker 49092. The final passing run cold-restored the same archive
into a different cluster at 59092 and database `fyralis_github_restore_8d5ab64016de`. The restored
S3 bucket was reused read-only for this second run. Original S3 version IDs are not preserved; keys
and verified content digests are. Credentials remain in protected local storage, outside Git.

The first replay attempt timed out after partial progress; uncommitted work remained queued. The
next attempt timed out before publishing test records. Investigation found excessive metadata checks
and a non-sticky throttled shutdown predicate: PollingRoleRuntime checks shutdown more than once per
iteration, so a true idle-branch result was lost at the next loop check. Capture watermarks once per
phase, throttle committed-position queries, and latch completion. The original 60-second phase bound
is unchanged. A regression test proves repeated checks retain completion. Both failed logs and the
first target database/broker data are retained; no offsets were reset to make a test pass.

The installed confluent-kafka/librdkafka 2.14.2 also crashed natively when an empty/new group was
queried without explicit partitions. All helper calls now supply explicit topic/partition requests,
with a regression gate and no API call for an empty request. No dependency or application runtime
upgrade was introduced. The export refuses active source groups; restore refuses active target
groups, the original cluster, different existing target positions, policy/topology drift, invalid
offsets and incomplete/digest-mismatched archives. Identical existing positions allow metadata-step
retry; partially restored topic archives require a fresh target, not silent overwrite.

Inventory/lifecycle: added the local Kafka recovery helper, actual-consumer replay qualifier and
scoped tests; modified the existing transport qualifier to include metadata and share the verified
archive-restoration core. Retired the bytes-only interpretation for new runs. Production acquisition,
webhooks, supervisor, raw/normalized/control contracts, canonical writers, schemas, migrations,
credentials, feature flags and provider budgets are unchanged. Historical receipts/migrations and
failed bundles remain. No temporary dual architecture or compatibility path was introduced.

Scoped metadata and shutdown regressions pass (19 checks); Ruff and mypy pass for the three affected
scripts. Unrelated application/frontend suites were not run. The sanitized
[receipt](artifacts/github-kafka-offset-policy-restore-20261114.json) contains archive hashes, private
artifact locations, restore results and final live-state checks. The local runbook documents the
required coordinated cut and fresh-target procedure.

Remaining requirements are explicit:

- **External deployment inputs:** selected production infrastructure/identities, backup destination,
  partner workload and RPO/RTO/SLO. No new GitHub authorization is needed for the existing scope.
- **Production engineering/qualification:** managed or replicated Kafka failover, ISR/RF > 1,
  ACL/TLS/IAM and application grants, encrypted off-host/PITR backups, coordinated backup orchestration,
  retention/compaction gaps and LogAppendTime restoration, deployed role supervision and production
  recovery/load tests. The local algorithm deliberately rejects truncated/noncontiguous logs and is
  bounded to 5,000 records; it is not a general production Kafka backup service.
- **Existing internal findings:** all 441 source DLQ records point to empty JSON arrays. Preserve them;
  empty-page classification needs a separate normalizer review. This is not an external provider
  blocker and was not changed in an offset/policy task. The local pgvector 0.8.7 remains outside the
  release rehearsal's existing 0.8.6 gate; that gate was not relaxed.
- **Broader onboarding:** provider access/event lifecycles, other-source qualification and pending
  grounding remain open. Think stays disabled. Phase 4 remains active; local Phase 6 subgates advance.

The two task-owned offset brokers are stopped after qualification with their data retained. The
original live broker, database, S3 store, kind cluster and all live ingestion roles remain running.
