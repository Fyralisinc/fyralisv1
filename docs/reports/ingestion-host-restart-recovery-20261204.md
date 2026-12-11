# Ingestion host restart recovery — December 4

## Requirement and affected paths

Existing approved ingestion must recover against the original retained dependencies after host
restart, without changing credentials, source generations, publication policy or worker limits.
The first observation found the former GitHub code container unready after an exit 255/Unknown
at 03:49:03 UTC, not an observed OOM. Docker addresses had changed while stored endpoints had not.
The progress observer also failed because its connection setup depended on a deleted `/tmp` helper.
Preserve both failures and the previous zero-restart observations; they do not establish an
uninterrupted overnight interval.

The active inventory is the native local endpoint recovery owner, GitHub's two database Secrets,
Slack/Fresh's seven database Secrets each, and their transport Secrets. Deployment consumers
include explicit Secret references and envFrom in containers and init containers. They cover
onboarding/authorized reads, polling/webhook acquisition, raw staging, Evidence publication,
pre-Think processing, document projection/aggregation/routes and durable code job recovery.
Source consent/issuance, canonical publication contracts and stored recovery receipts are preserved.
The stopped original database and `local-qualification` namespace are excluded.

## Lifecycle and executed correction

Reused `scripts/recover_local_onboarding_transport.py` and retained container custody. Before
mutation, all nine dependency container IDs and mounted volume identities matched the December 1
inventory; the original credential-bound object-store HEAD preflight passed for every namespace.
Read source flags directly from the identity-verified original database, using its current address.
The existing approved native recovery was then applied:

| Namespace | Corrected endpoint fields | Affected Deployment replacements |
| --- | ---: | ---: |
| GitHub | 3 | 7 |
| Slack | 8 | 8 |
| Fresh | 2 | 6 |

Every changed database URL differs only in host. All other Secret fields, ConfigMaps, Deployment
UIDs and specs apart from the rollout annotation match the before snapshot. Source lifecycle and
enabled/paused state match immediately after correction. Native post-apply dry runs report zero
remaining changes in every namespace. Fresh's approved current-log receipt identity and qualified
Evidence image remain intact. No offset reset, database migration/grant change, object deletion,
provider credential change or job-table repair was performed.

Added a versioned private self-contained read-only progress observer using registered authority
and canonical input owners. It has no `/tmp` dependency and invokes no model. A separate recovered
candidate observer checks the new pod/image/module/resource/cgroup interval without overwriting or
relaxing the old zero-restart observer. Earlier scripts and failed receipts are deliberately retained.
No repository runtime, schema, migration, configuration contract or test implementation changed.

## Executed proof and limits

At03:56:36 UTC the replacement managed code pod is Ready, one replica, exact retained v3 image
and both module hashes, limits 2 CPU/2 GiB, zero new-pod restarts and zero parent-cgroup OOM events.
All 56 explicit Think/release flags remain false; original stopped PostgreSQL remains stopped;
no owned qualification database remains. The native expired-lease path reclaims the model job
as attempt 12 at 03:57:14, without manual lease/state mutation. All seven GitHub Deployments are
Ready at the subsequent observation. The exact native read-boundary check denies 12 retired
snapshot views and keeps the current target pending.

The independent canonical-input scan at 03:58:18 UTC binds all 85,181 target chunks/unique inputs:
55,654 cached, 29,527 missing, 102,418 global cache rows, zero published target vectors, with fresh
source authority unchanged. This preserves 3,984 more target cache entries than the last recorded
December 3 scan; cache coverage is not vector publication. At03:59:46 all 24 approved Deployments are Ready with current observed/updated generations.
The 03:59:37 exact scan has the same cache coverage: no new checkpoint is yet proven after lease
reclamation. Source lifecycle/enabled/paused flags still match all three pre-recovery snapshots
at 04:00:35. Continued job progress and full publication still require follow-through. No total latency,
uninterrupted pressure-free interval, sustained freshness, zero-loss recovery, RTO or production
qualification claim follows from these bounded checks.

No application suite was run: repository changes are documentation only. Executed checks are
native identity/credential admission, selective mutation/preservation/no-op, actual managed image/
module/resource/readiness/cgroup checks, exact canonical-input coverage, native authority and
retired-view denial. Raw/canonical historical data and receipts remain under existing ownership.

Private custody: `/home/sarthak/fyralis-live-qualification/production-foundation-20261201/overnight-index-recovery-20261204/`.
It contains the pre-recovery pod/current/previous logs, source/configuration hashes, original
identities, every dry/apply/no-op receipt and versioned observer source/output. It contains no new
full database or object-store copy. Keep compact failures and receipts; retain observers while this
pinned indexing qualification consumes them. No temporary runtime compatibility path was added
or retired. Stable discovery and real coordinated recovery remain qualification gaps; this
correction reuses the existing endpoint contract.
