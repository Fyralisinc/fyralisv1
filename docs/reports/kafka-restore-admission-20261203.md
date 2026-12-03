# Kafka restore admission and native correction — December 3

## Requirement and affected paths

Reject known unsafe archive/group inputs before creating target topics, publishing records or
changing offsets. A corrected request must then complete through native Kafka with exact record
identity, policy/topology, acknowledgments and next-offset semantics. Preserve source data,
existing application topics/groups/offsets, historical receipts and failed-run evidence.

Before the fix, `restore_records_archive` checked consumer-group safety only after creating topics
and publishing data. Key/header/timestamp decoding happened during publication, so a bad later
record could leave a partial target. Exact coverage used a set and did not prevent records being
published out of partition-offset order. Restore also trusted the exporter's zero-based contiguous
partition topology without admitting it at the consumer boundary.

| Path | Inventory / impact |
| --- | --- |
| Issuance / producer | `qualify_local_github_transport_restore.py` is the sole archive exporter/caller: complete policy snapshot, ascending per-partition JSONL with base64 binary fields and payload hashes; it is historical and is not executed |
| Decoding / admission | `local_kafka_restore_state.py::restore_records_archive` now validates all known affected fields, topology and group positions before mutation |
| Authorized reads | Native group/metadata reads require an identified target different from the source and inactive reviewed groups without prior commits for fresh-topic restoration |
| Staging / publication | Existing fresh-topic creation, exact effective-policy check, idempotent producer, original-offset callbacks, complete byte/key/header/timestamp readback remain |
| Durable recovery | Existing `restore_positions` still preflights every group and permits identical partial offset-only recovery; record restoration remains a fresh-topic operation |
| Other consumers | Managed-role qualification imports unchanged `committed`; offset-replay qualification imports unchanged `committed`/`verify_policies`. No deployed service composition invokes archive restoration |

## Implementation and lifecycle

Admit group offsets against captured ranges first. Require contiguous partition IDs, zero low
watermarks and nonnegative integer high watermarks before allocating/replaying the reviewed log.
Keep the 5,000-record bound, exact coverage and payload digests. Require ascending offsets within
each partition. Strictly decode all bodies/keys/headers and validate native timestamps before
creating any topic; reuse the admitted bytes when producing. Feedback tells the operator to
correct/reseal invalid fields or ordering. Check all groups for inactivity and absence of existing
commits before topic creation. Unknown or source-identical target cluster identity rejects.

Added: scoped regression cases and one explicitly configured native local-broker test. Modified:
only the offline Kafka recovery helper and its tests. Superseded: late group/SDK-field admission.
Removed: unchecked decode work from the publication loop. Preserved: exporter format, all prior
checks/offset-only resume, failed archives/logs, source data/receipts, configurations and limits.
No application/schema/migration/configuration/image/source-generation/credential change; no new
service, abstraction, compatibility flag or alternate runtime. No production-topic or original-group
replay. No provider/model calls, paid use, allowance/resource-configuration increase, reconnection,
paused-run continuation or release activation.

Native fixtures use two nonce-owned topics and three owned group IDs on the already running local
test broker. The existing GitHub broker is read for cluster metadata only. Original container IDs
and mounts are checked against retained identity custody; no broker is created/restarted. The
fixture creates an anchor to establish a real active group, then explicitly closes only that group.
It retires only its own topics/groups after saving receipts. Kafka internal metadata necessarily
records fixture operations; it is broker-owned bookkeeping and is not manually deleted or pruned.
There is no retained owned topic/group/database or temporary runtime path to clean up.

## Executed proof and failed approach

- Seven original new regression cases fail on the old helper after reaching the target-mutation
  boundary. After repair, **27 scoped helper checks pass, zero skips**. They retain earlier
  identity/policy/topology/offset/bound/digest controls, including identical offset-only recovery.
  Nine new cases cover active groups, existing commits, malformed later key/header/timestamp,
  out-of-order records, out-of-range offsets, shifted logs and partition gaps before creation.
- First native run reaches the exact-policy fence after all unsafe-request probes reject. Its
  synthetic manifest incorrectly included only three topic settings; native writable defaults make
  that incomplete. The guard is preserved. Capture the complete native policy, as the exporter
  does; do not relax equality or ignore defaults. Failed archive/state/log and cleanup receipts
  remain private; both owned topics and all fixture groups retire.
- Corrected native run passes. Final execution at **15:04:05 UTC** also passes after clarifying
  that cleanup receipts refer to existing application topics (not Kafka's internal group log).
  The actual SDK rejects a joined active group, pre-existing commits, malformed key, bad order and
  same-cluster request, each with the target topic still absent. Explicit group quiescence/fresh
  group use and corrected/resealed bytes then restore three synthetic records across two
  partitions. Exact effective policy, topology, body, null/empty/binary keys, duplicate/null/empty
  headers, CreateTime timestamps and original offsets read back. One partition's commit remains
  unset despite having data; the other retains next offset 1. A fresh Admin client reads those
  durable positions independently. No broker restart or sustained-operation claim.
- Independent final process rechecks target cluster identity and lists topics/groups: every nonce
  fixture is absent, no errors in the group listing. Source cluster identity remains exact.
  No company database copy is made. Final custody free space: 7,634,870,272 bytes; later managed
  observation reports 7,487,868,928 bytes while normal indexing/broker bookkeeping continues.
- Scoped Ruff lint/format and whitespace checks pass. No unrelated PostgreSQL, provider, frontend
  or broad application suites are rerun: no changed data flow reaches those boundaries.

Private custody parent:
`/home/sarthak/fyralis-live-qualification/production-foundation-20261201`.
Children `kafka-restore-admission-20261203`, `-attempt2`, `-final` retain exact original identity pins,
archives/manifests, native logs/results, cleanup receipts and final source hashes/independent absence
proof. Final native receipt SHA:
`89e9f02c83e5e16a7bbd8b21a45c02648df5014a5d293dfbd289f602ee492114`.
The three-record archive is fictional; its source cluster ID is metadata binding, not evidence of
exporting/restoring approved company events. Keep that distinction from actual workload recovery.

## Current indexing and remaining qualification

At 15:06:19 UTC current target cache is **48,118/85,181**, missing 37,063, zero published vectors.
Global model cache 94,882 is not target coverage. At 15:06:08 the pinned worker is Ready with zero
OOM/restarts observed, exact 2 CPU/2 GiB, unchanged source flags and all 56 explicit Think/release
flags false. No source scope, PR retirement or worker runtime change.

Requirement → exporter/decoder/admission/publication/offset-recovery paths → scoped denial and
successful native correction is closed for this **bounded local Kafka core**. It is not a
transactional restore: broker/configuration/transport failures may still leave an owned partial
fresh target. The operator must keep the target isolated and preserve failed evidence; this patch
does not add automatic deletion or full-record resume. Inactive-group checks are admission checks,
not an atomic fence against a concurrently started external consumer. Broker restarts, concurrent
administrative mutation, actual historic log restoration and representative load remain unqualified.
Coordinated PostgreSQL/S3/Kafka/key/credential recovery, stale restored authority, agreed backfill/
retention, measured RPO/RTO, exact release and external qualification remain open. Full GitHub
publication/input-vector/current-read/cold restart remains open. Think/release stay disabled.
