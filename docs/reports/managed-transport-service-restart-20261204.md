# Managed manifest transport and owned shared-service restart — December 4

## Requirement and active owners

The previous managed Jira witness replaced S3/Kafka adapters; the real transport crash witness
used SDK nonce topics and V1 normalization. Neither established the actual managed V3 role roots
sharing PostgreSQL/S3/Kafka through a service restart. Fixed Jira manifest topics already exist
on both live brokers: adding synthetic records there would contaminate existing application logs.

The new opt-in gate is
`FYRALIS_MANAGED_TRANSPORT_RESTART=1 .venv/bin/python -m pytest tests/deployment/test_managed_transport_service_restart.py -q`.
It creates empty, owned services from the exact locally installed image IDs; it does not copy or
restart a live service. `managed_transport_services.py` owns nonce labels, exact container IDs,
loopback ports, image/mount/resource pins, stopped-endpoint checks and teardown. Fixture limits
are0.5CPU each: PostgreSQL256MiB, RustFS512MiB, Kafka512MiB, with equal memory/swap caps. These
are temporary test fixtures, not changes to any existing runtime policy or worker limits.

Affected paths exercised together:

- Source lifecycle and mounted direct OAuth credential issuance/projection: native
  `PostgresSourceConnectionStoreV1`, reviewed generation3 artifact, version1 mounted unexpired
  token; actual source-runtime nonowner. Token refresh is a failing sentinel.
- Acquisition/custody: environment `compose_environment_source_poll_role_process`, native Jira
  HTTP client against a fictional local provider, persisted live resource/checkpoint, actual
  `S3RawObjectStore` and `KafkaConfirmedPublisher`. Only the HTTP provider origin is substituted.
- Decoding/staging/publication: environment raw-normalizer composition, native V3 registration
  with its actual authority/custody checks, `KafkaManualConsumer`, real S3 and confirmed Kafka
  normalized/control/DLQ publication. Four real manifest topics each have three partitions.
- Explicit correction: native `redrive_raw_message_v1`, the actual composed worker's registry,
  object reader and broker; original raw identity and attempt-generation fences remain intact.
  This is the native trusted-operator API, not a newly qualified deployed administrator route.
- Canonical/durable recovery: environment Evidence composition, evidence-coordinator nonowner,
  actual canonical/control stores and manual ACK. Native pre-Think grounding/READY under
  identity-repair-redrive; assimilation reads and outbox claim/release. Think never executes.

Nonowner factories verify NOSUPERUSER/NOBYPASSRLS/NOINHERIT. Migrations279 and current access
policy apply only to the empty owned PostgreSQL fixture. The existing exact-OID/zero-client
fixture cleanup retires both owned databases and roles before service retirement.

## Lifecycle and executed proof

Added: one opt-in integration test, its owned-service helper, private versioned receipts and this
report. Modified: journey/learnings/TODO/current closure plan. Superseded or removed: no runtime
contract, implementation, assertion, migration, schema, image or configuration. Existing managed,
SDK crash, credential and SQL recovery witnesses stay unchanged. Deliberately preserved: all real
sources, credentials, captures, receipts and historical failures, including retired PR fences.
Temporary owner is this test/helper; removal gate is compact custody plus successful proof and
exact owned-ID/label cleanup. Failed fixture resources stay stopped until compact failure custody.

The first positive-only fixture passed; its receipt is historical preparation, not the exact
final candidate gate. The next candidate incorrectly expected RawObjectMissing propagation.
The actual normalizer deliberately publishes a recoverable DLQ before committing the raw offset.
Preserve that failed assumption and its output. No product guard was changed to fit the fixture.
The corrected gate checks the native durable-DLQ contract and its existing successful redrive:

1. Actual polling captures one fictional live project page into versioned S3 and manifest Kafka.
2. An owned S3 delete marker hides its retained version. Native normalization publishes
   `raw_object_missing` DLQ, confirms publication, then commits the raw offset. Canonical items
   remain zero. The DLQ is read back from the real broker, not reconstructed from expectations.
3. Remove only that delete marker, revealing the exact retained version/bytes/metadata. Wrong
   redrive attempt generation rejects. Native redrive advances1→2, publishes normalized output
   and its audit through real Kafka, and leaves the already committed raw offset unchanged.
4. Actual Evidence consumes the normalized output and audit, commits canonical state before ACK,
   and pre-Think grounding makes the single item READY. Its assimilation read succeeds.
5. Close roles and capture full application SQL snapshot plus dump, every raw version/digest/
   metadata, complete topic policies/log records/key/header/timestamp fields and group commits.
6. Stop all three owned services, independently verify stopped state and closed loopback ports,
   then start the same container IDs/images/mounts/caps. All retained SQL/S3/Kafka state compares
   exactly before any resumed role work. No topic-prefix or SDK alias substitution is used.
7. Recompose native roles with fresh clients. Pause denies polling, reads and explicit outbox
   claims before resumption. Explicit native resume/activate restores authority;
   the saved checkpoint continues to child metadata/comments rather than repeating project Search.
8. Native normalization/Evidence handle the empty child page/control. The original canonical
   item/outbox remain singular; read and claim/release succeed. Final logs and objects are retained.

This is a quiesced shared-service restart and client reconstruction, not an abrupt fleet/service
crash, simultaneous all-store backup cut, fresh-process managed role launch or production RTO.
The earlier owned-process SIGKILL witness remains a separate SDK-level result. Unexpired direct
OAuth is the new real-transport profile; the earlier BYOC composition proof still has synthetic
transports. Provider refresh, managed broker/key rollback and real provider calls are not implied.

Final exact candidate passed **1 native case, zero skips**,77.966s pytest suite time and86.916s
outer qualification wrapper. Those durations are neither production RTO nor throughput. Source
SHA256 `f2c99557a410f440891bc17394b60e71d890f7cf00c91dc7bfca27b092952954` and service-helper
SHA256 `7ea1a9f0f52254a1fd330ae7457e5f44a31e512ed3dec0c4158560533699535f` match fresh final custody.
Scoped Ruff lint/format and whitespace checks pass. No unrelated suite was repeated.

## Custody and remaining gates

Private evidence lives under
`/home/sarthak/fyralis-live-qualification/production-foundation-20261201/managed-transport-restart-20261204*`.
It retains native output/XML, exact final candidate pins, failure output, service IDs/mounts/caps,
SQL dump/snapshot, raw custody, Kafka archives and correction/restart/cleanup receipts. No real
credentials or tenant content are committed. Docker startup/restart/shutdown transport diagnostics
are retained, not treated as proof of data loss or silently discarded.

Independent custody at08:04:57 UTC confirms all nine owned containers and every associated
anonymous volume absent across all three runs; private source/mount fixtures are gone. The failed
fixture was compacted before retirement: exact raw versions/delete marker, Kafka raw/DLQ bytes/
policies/commits and empty owned database/role catalog remain in private receipts. Preserve the
initial standalone retirement import-path failure too; its corrected runner succeeds. Existing four
service IDs/full mounts and original database/role OIDs match; original onboarding DB stays stopped.
Free bytes:7,541,755,904. No owned working copy or service remains without a consumer.

At08:04:23 UTC GitHub exact target cache is **72,590/85,181**, missing12,591, with zero published
vectors. Fresh authority matches;119,354 global cache rows are not target coverage. At08:04:14
actual worker image/module/parent-cgroup pins pass at2CPU/2GiB, zero observed OOM kills/restarts
in the post-reboot interval, and all56 Think/release flags remain false. All24 approved deployments
are Ready at08:04:12. At07:59:57 current native qualification still has default:model pending and
denies all12 retired views; no new model call or managed restart was issued.

Requirement → managed acquisition/raw publication, native correction, canonical/ACK, grounding/
read/claim owners → real manifest transport and exact quiesced shared-service restart proof passes
for this fictional unexpired direct-OAuth profile. Full GitHub publication/exact input-vector/
current-read/managed-restart remains open. So do one
coordinated key/credential/current-authority restore, abrupt shared fleet recovery, all supported
source/authentication profiles, historical Fresh broker restoration, representative history/
backfill/retention/load/freshness/RPO/RTO, exact frozen deployment artifact and external cloud
qualification. Existing code worker remains2CPU/2GiB, Think and route release stay disabled.
No material architecture/behavior decision changed; decisions.md needs no new entry.
