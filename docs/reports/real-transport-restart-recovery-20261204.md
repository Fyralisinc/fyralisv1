# Real local transport and owned-process restart recovery — December 4

## Requirement and affected paths

Reconstructed objects or synthetic transports do not prove durable canonical recovery after a
process dies between SQL commit and Kafka acknowledgment. Use actual local PostgreSQL, Kafka and
S3-compatible storage, independently observe that boundary, terminate only the owned worker, and
prove a fresh process returns the identical durable result before committing its next offset.
Preserve original application stores, receipts, source authority and worker/resource policy.

New gate:
`tests/deployment/test_real_transport_restart_recovery.py::test_real_transports_restore_and_restart_after_canonical_commit_before_ack`.
Its owned child entrypoint is `tests/deployment/native_transport_restart_worker.py`.

| Producer / consumer / recovery boundary | Executed owner |
| --- | --- |
| Source fixture / decoding | Existing fictional Jira page/capture fixture and strict supported V1 raw decoder; no real account |
| Raw custody / correction | Actual `S3RawObjectStore` SDK, versioned owned source/target buckets, metadata/digest verification and conditional copy |
| Normalized production / transport | Actual Jira native normalizer, real SDK producer/consumer and independent broker record readback |
| Log restore | Existing `capture_state` / `restore_records_archive`, complete policy, key/body/header/timestamp/position and logical source identity |
| Canonical publication | Actual `IngestionCoordinator.coordinate_jira_v1` / Evidence ledger, real non-owner evidence-coordinator role and durable receipts/outbox/grounding work |
| Process recovery | Fresh Python workers, fsynced phase receipt, independent SQL snapshot/counts, owned SIGKILL and a separate fresh recovery process |
| Acknowledgment | Actual subscribed SDK consumer/group, auto commit/store disabled, next-offset commit after canonical replay and fresh Admin-client readback |

Both original brokers already have manifest application topics. Isolation therefore uses nonce
physical topics and SDK clients, without changing the production topic contract or writing existing
topics. This worker calls the canonical owner directly; it does not run the managed environment
poll/raw/Evidence compositions or manifest-topic-restricted Kafka adapter wrappers. The prior
managed composition proof remains separate. Trusted Jira authority is synthetic; current live
provider authority, READY serving and grant refresh are not qualified by this child program.

## Lifecycle and preservation

Added one explicit native test, one test-only worker and records. No product/runtime code, public
contract, schema, migration, configuration field, real source generation/credential, deployment,
worker image/resource or Think/release setting changed. Existing tests, assertions, migrations,
failed runs and receipts remain unchanged. No implementation or compatibility path is superseded.
The helper is not shipped as a production service or scheduled observer; its current consumer is
this named test. Remove it only with retirement/mapped replacement of that witness.

The private launcher binds all four original dependency container IDs/full mounts to retained
custody before using the existing ports. Create only two empty owned SQL DBs and nonce roles,
two owned versioned buckets, and one nonce topic name on each existing broker per run. No original
company DB/object/log copy, new infrastructure container, or shared service restart. Original
stopped PostgreSQL and local-qualification remain untouched; the existing GitHub inference worker
continues unchanged as the sole managed model worker.

Synthetic target DB credentials are passed in mode-0600 private worker configs. Actual object-store
credentials remain in the private parent/child environment, never in those configs or committed
artifacts. After child exit, retain config hashes and compact receipts, then retire configs and
only owned bucket versions/buckets, topics/groups and DBs/roles. Existing exact-OID/zero-client
checks and ordinary DROP/final absence own SQL cleanup. Child process contexts finish before SQL
fixture teardown; no original client is forced off and no database files are deleted.

## Executed native proof

The initial native case passes. After combining its process/stderr context scopes to satisfy
scoped lint, rerun that same gate against the final exact test and worker pins. Final execution
passes **one native case, zero skips**, at 05:42:18 UTC:

1. Put fictional raw page bytes into the real source object store, normalize them natively,
   publish the exact envelope to the owned source topic and independently read its real position.
   Capture the complete log policy/record and unset consumer position.
2. Register the source descriptor under the identity role. The source SQL snapshot has no
   canonical append for this record. Native backup/fresh-target restore has exact full schema,
   data, capability and migration snapshots under the matched non-owner backup observer.
   Restore the actual log to the distinct target broker, retaining logical source receipt identity.
3. First fresh worker subscribes to the real target group and reads record0. Its real S3 read
   finds the raw object missing and returns content-free actionable correction: restore the exact
   retained raw object/digest, then retry the unacknowledged delivery. It exits3 normally; original
   SQL snapshot and unset group commit remain exact. No canonical write or acknowledgment occurs.
4. Explicit verified object restoration returns the original custody receipt. The corrected
   worker starts in another fresh process, reads the same group/record and real S3 bytes, then
   renormalizes to the exact Kafka envelope before canonical publication.
5. Native canonical publication uses evidence-coordinator with NOSUPERUSER/NOBYPASSRLS/NOINHERIT
   and no ownership of evidence.items. It returns EVIDENCE_STORED_PENDING_GROUNDING. Only then does
   the child fsync a phase receipt and announce its pre-ACK hold.
6. Independently inspect SQL: exactly one Evidence item, outbox event, normalized-delivery receipt
   and command receipt. Capture the complete target snapshot. Independently read Kafka: commit
   still unset. Send SIGKILL only to that Popen-owned PID and verify returncode -SIGKILL.
7. Start a new Python process with the same target/group and retained logical identity. Native
   group recovery rereads the same record0; S3 verification and renormalization repeat through
   fresh clients. Canonical outcome, original committed timestamp/IDs, position and raw digest
   exactly equal the interrupted process's result. No warm client or in-memory queue is reused.
8. Only after successful durable replay, the actual consumer commits next offset1 and exits0.
   A fresh Admin client independently reads offset1. The full target SQL snapshot equals the
   post-first-commit snapshot, proving replay added no canonical/receipt/outbox work.
9. Original source SQL, source raw bytes and captured source log state remain exact. Each owned
   source/target object has one non-null version; physical version IDs need not match and are not
   claimed preserved. All child processes exit; no parent process/backend is terminated.

This explicitly proves the lost-ack process-death interval for a tiny fictional record; 56.049s
wrapper time is not production RTO or representative throughput. No complete system/service/host
restart, consumer fleet rebalance, concurrent recovery cut or general RPO result is inferred.

Independent fresh-process custody at 05:43:02 confirms original container/full volume identities
and original DB/role catalog equality across both runs. All four owned buckets, both nonce topic
names on both brokers, all owned group names, private configs and child processes are retired.
Free bytes:7,781,515,264. Kafka's internal bookkeeping stays under normal broker ownership;
existing application topics/groups/offsets and historical source receipts are not altered.
Scoped Ruff lint/format and whitespace pass. No unrelated application/provider/frontend/performance
suite is run; no real provider/model call or allowance increase.

## Custody, GitHub progress and remaining gates

Private parent `/home/sarthak/fyralis-live-qualification/production-foundation-20261201` retains
`real-transport-restart-20261204` and `-final`: exact test/worker pins, native output/XML/results,
SQL dumps, broker state/archive, owned-resource names, missing/interrupted/recovered process
receipts, stderr, private config hashes and cleanup. Final independent custody binds both runs'
receipts and exact candidate hashes in `-final/final-custody.json`. Original credentials, keys and
real tenant content are not committed; owned private configs are absent.

At05:44:16 GitHub exact target cache is **62,510/85,181**, missing22,671, zero published vectors;
109,274 global rows are not target coverage. Fresh authority matches. At05:43:08 pinned managed
worker/image/module/parent-cgroup checks pass, zero pod OOM/restarts observed, 2CPU/2GiB and all56
Think/release flags false. At05:43:17 current qualifier keeps default:model pending and denies
all12 retired snapshot views. All24 approved Deployments are Ready at05:44:01.

Requirement → actual local transport/canonical/acknowledgment owners → explicit missing-object
correction, observed durable commit, abrupt owned-process death and exact fresh-process recovery
is complete for this SDK-level fictional profile. Full managed V3 role roots with real manifest
transports, live grant/credential refresh, shared service/host restart, one all-store key/credential/
current-authority restore, historical Fresh broker restoration, representative history/backfill/
retention/load/freshness/RPO/RTO, exact frozen deployment artifact and external production remain
open. Canonical result is pending grounding; no READY-serving or Think/release execution claim.
Full GitHub publication/input-vector/current-read/managed restart remains open. No product
architecture/behavior choice changed; decisions.md stays unchanged.
