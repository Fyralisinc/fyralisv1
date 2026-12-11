# Managed polling and canonical recovery — December 4

## Requirement and affected runtime paths

An onboarding/credential recovery pass does not establish that the recovered polling composition
can acquire, normalize, publish canonical Evidence, recover checkpoints and enforce current
read/claim authority. Prove successful restored delivery and explicit correction, alongside cold
and cached-runner pause fences, using the actual current composition roots and database roles.
Keep Think/release disabled and preserve original stores, receipts and failed-run evidence.

Added gate:
`tests/deployment/test_managed_poll_canonical_recovery.py::test_managed_poll_restore_replays_canonical_and_fences_paused_authority`.

| Producer / consumer / recovery boundary | Current owner exercised |
| --- | --- |
| Credential issuance / decoding | Seeded reviewed lifecycle/version/mount; real direct-OAuth pair and typed BYOC access-lease branches, native mounted/versioned resolver and manager |
| Polling / authorized acquisition | `compose_environment_source_poll_role_process`, actual Jira activation provider, cached native runner, governed acquisition worker/client and durable PostgreSQL resource/capture state |
| Raw custody / staging | Actual V3 capture writer; synthetic object/broker adapters return existing typed receipts |
| Raw decoding / normalization | `compose_environment_source_raw_normalizer_role_process`, strict raw dispatch, fresh typed authority and native Jira normalizer |
| Canonical publication / acknowledgment | `compose_environment_native_evidence_role_process`, real descriptor/authority projector, coordinator, Evidence/outbox/delivery receipts and post-durability acknowledgment |
| Readiness / authorized serving | Actual `ManagedSourcePreThinkWorker`, exact grounding, READY state, Evidence get/get_many/visible_ids and both outbox claim APIs |
| Durable recovery | Existing native snapshot dump/fresh-target restore, exact source/restored inventory, retained logical transport delivery and checkpoint continuation |

Actual runtime roles are source-runtime, evidence-coordinator, identity-repair-redrive and
assimilation, each asserted NOSUPERUSER/NOBYPASSRLS/NOINHERIT. Setup/restore uses the migration
owner; exact full-state inspection/backup uses the non-owner backup principal. No grants are
broadened for the test. Authority projection and canonical persistence keep separate role URLs.

## Scope, lifecycle and preservation

Add one parameterized native regression and records only. No application code, public contract,
schema, migration, configuration key, real source/credential/generation, worker image, resource or
publication-policy change. No existing implementation or witness is superseded; no historical
assertion, migration or receipt is removed. No service, compatibility path, flag or unattended
observer is introduced. Existing independent recovery tests remain current and unchanged.

Provider HTTP is a real loopback fixture. S3/Kafka transport adapters are synthetic; the native
scheduler, client, runner, role compositions, SQL owners, normalizers, canonical/readiness and
read/claim paths are retained. An active reviewed generation is seeded to focus on this boundary;
this test does not execute new provider consent. The prior managed BYOC restore/consent proof is
separate. Both this gate's already-mounted credential formats are exercised without token exchange
or refresh: explicit sentinels reject either operation. BYOC contains no refresh credential.

The bounded workload is one current live-project issue page followed by its saved known-issue
child metadata/empty-comments acquisition. It is not a complete initial backfill or company-scale
load qualification. Logical transport bytes/receipts persist across the synthetic SQL restore;
this gate does not qualify real Kafka offsets/rebalancing or S3 restoration. The separate native
transport/joint-storage proofs are not relabeled as this managed composition proof.

Each case creates only two empty owned databases and nonce roles on the identity-verified original
PostgreSQL, plus one private fixture directory and process-owned fake transport state. No company
database/object/broker copy. Preserve compact fixture hashes, SQL archives, logs and receipts;
retire only owned private files after runtime close, and DBs/roles using the existing exact-OID,
zero-client, ordinary DROP and final-catalog checks. No forced client eviction or cluster-file
removal. No owned live DB, role or private fixture remains. Keep this witness until a mapped
replacement explicitly supersedes its behavior; no temporary runtime path needs removal.

## Executed proof and retained fixture failure

First execution fails before raw custody: the scheduler correctly prioritizes its live lane,
while the fixture supplied an issue older than that lane's persisted updated cutoff. The actual
client rejects it as JiraMalformedResponse and the supervisor records action_required. Retain
that failure; do not weaken the live-window fence or alter native lane ordering. Correct the
fictional event to the frozen acquisition time, then execute successful delivery through the same
native owners. This is a fixture correction, not an observed product defect.

The corrected direct-OAuth case passes. The next scoped version covers both direct-OAuth and
BYOC composition branches. Final coverage also binds the warm cached-runner path and verifies
that paused readiness stays physically READY rather than relying on a projector demotion.
Final exact candidate passes **two native cases, zero skips**, at 05:28:00 UTC:

1. Actual enabled poll-role composition uses its mounted credential, fresh reviewed lifecycle
   and scope, and makes exactly one native project request. PostgreSQL capture/checkpoint custody
   and raw object/message bytes are retained before downstream work.
2. Actual environment raw/Evidence compositions normalize that captured page and return one
   EVIDENCE_STORED_PENDING_GROUNDING result with durable acknowledgment. The identity role grounds
   it and reaches READY. The assimilation reader successfully reads it.
3. Close the source compositions, create a non-owner native SQL backup and restore into the fresh
   target. Full source/restored schema/data/capability/migration snapshots are identical.
4. Reconstruct raw/Evidence compositions on the restored DB and replay original deliveries.
   Canonical outcomes and acknowledgments are identical; all resource/cursor-version tuples match
   the captured checkpoint and no duplicate Evidence/outbox work is created.
5. Pause the restored lifecycle through its native store. The existing readiness row remains
   READY_FOR_THINK. With projectors stopped, cold polling makes no provider request; native get,
   get_many, visible_ids and both claim APIs deny immediately.
6. Explicit resume-to-ready/activate corrects the synthetic pause. Reconstructed polling continues
   its saved known-child resource: metadata then comments, without repeating the original search.
   Across acquisition there are exactly three provider requests and two raw captures. Native
   normalization/canonical/readiness processing succeeds and the original Evidence is readable.
7. The explicit outbox claim succeeds after durable recovery and is released without executing
   Think or route release. Pause again after the resumed poller has cached its runner. That same
   process performs no provider request/capture, and already-constructed readers/claimers deny.
   Native explicit resume restores visibility without rebuilding the Evidence or running a projector.
8. Valid changed bytes at the retained normalized position still raise the exact delivery-position
   conflict; no acknowledgment occurs. Target has exactly one Evidence item and one route event.
   Original source SQL snapshot remains exact throughout target recovery/correction.

The final two-case wrapper time is 61.908 seconds, not representative latency or production RTO.
Independent custody at 05:28:56 finds every owned private fixture absent across all six cases in
four retained attempts, with original PostgreSQL container/full mount identity and DB/role catalog
matching each baseline. Free bytes: 7,804,399,616. The original stopped DB stays stopped and the
local-qualification namespace is untouched. Process-owned fake transports retire with pytest.
Scoped Ruff lint/format and whitespace checks pass; no unrelated application/provider/frontend/
performance or unchanged source suites are rerun. No real provider/model call or live source change.

## Custody, GitHub progress and remaining gates

Private parent `/home/sarthak/fyralis-live-qualification/production-foundation-20261201` retains
`managed-poll-canonical-recovery-20261204`, `-attempt2`, `-profiles` and `-final`: failed/passing
logs, exact source hashes, native XML/results, fixture custody/cleanup, source dumps and snapshots.
The final exact-candidate/two-profile/six-case independent custody is in `-final/final-custody.json`.
No credential bytes, real tenant data or secret-bearing native snapshot is committed.

At 05:29:07 GitHub target cache is **61,526/85,181**, missing23,655, zero published vectors;
108,290 global rows are not target coverage. Fresh authority matches; current native qualifier at
05:29:05 keeps default:model pending and denies all12 retired snapshot views. At05:27:51 exact
managed image/module/parent-cgroup check is Ready with zero pod OOM/restarts observed, unchanged
2CPU/2GiB and all56 Think/release flags false. All24 approved Deployments are Ready at05:29:41.

Requirement → current poll/raw/canonical/readiness/read-claim owners → successful SQL recovery,
explicit correction and cold/warm native authority denial is complete for these two selected
provider-free Jira credential profiles. Actual source-account revocation, unfenced rollback,
BYOC token refresh inside polling, independent application-process/service restart, a single
coordinated PostgreSQL/S3/Kafka/key/credential drill, representative history/backfill/load/retention/
freshness/RPO/RTO, exact deployed artifact, other source profiles and production qualification
remain open. Full GitHub publication/input-vector/current-read/managed restart remains open.
No architectural/behavioral choice changed, so decisions.md stays unchanged.
