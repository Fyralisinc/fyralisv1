# Joint storage recovery core — December 4

## Requirement and affected paths

Separate passing PostgreSQL, object and Kafka restore checks do not prove a recovered canonical
operation can use all three together. Prove one static synthetic cut preserves raw custody,
normalized bytes, canonical state and delivery position across distinct native recovery targets;
then replay the original durable result without duplicating canonical work. Keep acknowledgment
behind successful durable replay, reject changed bytes at a retained position, and preserve the
original stores and failed evidence.

The new explicit native gate is
`tests/deployment/test_coordinated_recovery_native.py::test_joint_database_object_log_restore_replays_canonical_receipt`.

| Affected owner / path | Executed boundary |
| --- | --- |
| Issuance / raw producer | Existing fictional Jira HTTP acquisition/capture fixture; no real provider or credential |
| Raw decoding / normalization | Existing strict capture decoder and Jira native normalizer, original authority/version fixtures and exact S3 read |
| Object staging / correction | Native `S3RawObjectStore` conditional write and verified read, separate owned versioned source/target buckets |
| Log export / restore | Existing `capture_state` and `restore_records_archive`, real SDK source/target brokers, complete effective policy and original record fields/position |
| Canonical publication / durable recovery | Actual `IngestionCoordinator.coordinate_jira_v1`, Evidence ledger, outbox/grounding work and delivery/command receipts |
| Database backup / restore | Existing migrations/access policy, inspected non-owner backup role, native exported-snapshot dump and fresh-target restore |
| Handoff / acknowledgment | Native SDK next-offset commit only after matching durable canonical outcome; independent Admin client readback |

Kafka fixture topics have nonce names to isolate every mutation from existing application topics.
The test uses SDK transport rather than the manifest-topic-restricted managed publisher/consumer
adapters. Trusted authority is an existing synthetic fixture, not a restored live credential or
managed current-source loader. Missing-object rejection is checked at the S3 read boundary;
the test sequences its correction before renormalization/replay. It does not qualify a managed
restore-admission barrier or prevent arbitrary direct canonical reads while objects are absent.
These are explicit limits of this restored-state/replay proof.

## Implementation and lifecycle

Added one opt-in native test and proof/learning records. No runtime code, contracts, schemas,
migrations, configuration keys, source states, credentials, worker image/resources or publication
policy changed. No implementation or historical migration/receipt is superseded. No runtime
compatibility path, service, background observer or automatic restore was added or retired.
The existing independent storage tests and all original assertions remain unchanged.

An identity-bound private launcher checks the four original dependency container IDs/full mount
identity against retained custody before use. It creates only two empty fictional databases and
nonce-owned roles, two versioned buckets, and one topic name on each of two existing brokers per
run. No original database/object/log copy or source reconnection. The original stopped database
and local-qualification namespace stay untouched. Two CPU/two GiB GitHub inference continues as
the only existing managed model worker; no new model process or paid/provider call.

The existing DB fixture checks exact OIDs and zero clients immediately before ordinary DROP and
final absence, then retires owned roles. Test finalizers remove only nonce-owned buckets/versions,
topics and groups. Independent fresh-process custody confirms absence across both runs and exact
original database/role catalogs. Failed and successful logs, archives and compact receipts remain;
no owned live DB, bucket, topic or group remains. Retain this witness while joint recovery consumes
it; retirement requires mapped replacement proof, not silently removing its assertions.

## Executed proof and preserved failure

First native execution passes in 28.922 seconds, including actual three-store restore and two cold
coordinator replays. Its outer custody wrapper fails because Docker returns the same complete
Kafka mount entries in varying array orders. Repeated independent inspection confirms only order
differs, with exact IDs and all mount fields intact; DB/role catalogs equal baseline. Preserve the
passing test and wrapper failure separately. Correct the wrapper to sort full mount dictionaries
by their unique destination, retaining all original history/identity checks.

The strengthened final native gate passes, zero skips, at 04:19:06 UTC. The 42.371-second wrapper
interval is synthetic harness timing, not production RTO. It proves:

1. Real source S3 bytes normalize through the existing Jira normalizer; the resulting envelope
   is confirmed by Kafka and independently read from its actual original position.
2. Canonical coordination durably returns `EVIDENCE_STORED_PENDING_GROUNDING`. Its Kafka commit
   remains unset, representing a durable canonical result whose consumer acknowledgment is lost.
3. Native SQL dump/restore has identical full schema/data/capability/migration snapshots under
   the same non-owner backup observer. The missing target raw object raises `RawObjectMissing`.
4. Exact broker archive restoration on a different physical cluster preserves body, key, headers,
   timestamp, offset, topology/policies and the unset consumer position. SQL/log success cannot
   substitute for restoring raw bytes.
5. Explicit digest-verified object restoration preserves the original object receipt. A fresh SDK
   client and native normalizer reproduce the exact original normalized Kafka bytes.
6. Two newly constructed coordinators replay the restored delivery to the identical original
   canonical result, preserving Evidence, outbox, grounding work and all receipts exactly. The
   logical delivery cluster identity remains the captured source identity across physical restore;
   no live namespace field changes or historical app replay occurs.
7. Only after durable replay succeeds does an actual SDK commit next offset 1. A fresh Admin client
   reads that committed position. The source SQL, object bytes and captured log state remain exact.
8. Valid changed envelope bytes at the same retained delivery position still reject, and the full
   restored SQL snapshot remains identical afterward. No original fence or assertion is removed.

Independent final custody at 04:19:57 confirms all four owned buckets absent, both nonce topic
names absent on both brokers, all four group names absent on both brokers, exact original
container/volume identities, original DB/role catalog equality, original stopped database still
stopped and 7,801,180,160 free bytes. SDK clients close. Kafka internal bookkeeping stays under its
ordinary broker ownership. No forced client disconnection or cluster-file deletion.

Scoped Ruff lint/format and whitespace checks pass. No unrelated source, frontend, application
or performance suite was run; production behavior and existing test witnesses are unchanged.

## Custody, active indexing and remaining gates

Private parent `/home/sarthak/fyralis-live-qualification/production-foundation-20261201` retains
`joint-storage-recovery-20261204` (first native pass plus custody failure) and
`joint-storage-recovery-20261204-attempt2` (strengthened pass, sorted full identity pins,
result/source hash, final independent custody, native ownership/cleanup receipts and archives).
Only fictional proof content is captured; no real tenant data or credentials are committed.

At 04:18:44 UTC the exact target scan is 56,750/85,181 inputs cached, 28,431 missing and zero
published vectors (103,514 global cache rows). This is 1,096 new target checkpoints beyond the
post-recovery 55,654 observation. At 04:19:28 the pinned managed worker is Ready with zero pod
restarts/OOMs observed, 2 CPU/2 GiB and all 56 Think/release flags false. All 24 approved source
Deployments are Ready at 04:20:09; the original stopped DB/local namespace remain untouched.
Final exact scan at 04:21:54 advances to **56,942/85,181**, 28,239 missing, zero vectors
(103,706 global rows), with fresh authority unchanged. The current native qualifier at 04:20:15
still reports pending default:model and denies all 12 retired snapshot views. Cache is not
publication or full indexing qualification.

Requirement → joint storage/normalizer/canonical/acknowledgment owners → bounded synthetic native
success and exact denial/replay proof is complete. Real managed-runtime composition, broker/service
restart, fresh-process application replay, credential/key-store restoration, stale external
revocation/authority, concurrent recovery cuts, historic Fresh Kafka restoration, representative
history/load/retention, measured freshness/RPO/RTO, exact release and external production remain
open. Canonical custody is pending grounding; this proof does not claim pre-Think READY or execute
Think/release. Full GitHub publication/input-vector/current-read/managed-restart remains open.
No new architectural decision; decisions.md does not need an entry.
