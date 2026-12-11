# Retained ingestion storage inventory — December 3

The accepted pilot targets remain 15-minute ongoing freshness, zero loss of durably acknowledged
events and one-hour recovery. Backfill duration/history and retention are still unagreed. This
read-only inventory closes the missing original-store identity and raw-size observations from
December 2; it does not qualify capacity, freshness, restore or sustained indexing.

## Requirement and affected paths

Capacity and recovery claims require the original durable stores, effective runtime consumers,
retained workload and enforcement policy to be identified. Database-name equality, Ready pods,
retention markers and cached embeddings are insufficient evidence. Inventory covered the four
existing qualification namespaces: onboarding/poll, raw custody, Evidence, Notion aggregation,
document projection/routes, pre-Think and GitHub code where present. Effective envFrom and explicit
Secret references were resolved privately for every deployed database consumer. It also covered
original PostgreSQL mounts/WAL and credential-bound raw/code object stores. No new producer,
consumer, schema, migration, configuration, compatibility path or background work was introduced.

## Executed read-only proof

At 07:30–07:36 UTC, original Docker IDs and mounts matched the retained December 1 inventory before
container-local SQL or object-store metadata reads. The three running PostgreSQL stores were read
with read-only transactions and bounded statement/connect timeouts. Existing scoped credentials
listed original object stores through their verified current local addresses; no raw object body
was fetched. Secret identities/data were unchanged after measurement. Private receipts preserve
full identity witnesses, timestamps, aggregate results and listing hashes; credentials and source
content are excluded from this report.

| Original qualification store | PostgreSQL database bytes | Current object count | Current logical object bytes |
| --- | ---: | ---: | ---: |
| GitHub raw | 3,480,722,455 | 46,800 | 655,983,398 |
| GitHub code (same PostgreSQL) | — | 18 | 741,017,600 |
| Slack onboarding | 22,748,183 | 24 | 5,328 |
| Fresh onboarding (Jira/Slack) | 24,222,743 | 381 | 49,049 |
| Local qualification | unavailable: original owner stopped | 40,011 | 60,489,827 |

These are retained qualification stores, not representative company totals, unique user-visible
records, backup sizes or an atomic cross-store snapshot. GitHub raw continued receiving captures
during enumeration. A separate 07:34:13–07:34:47 version listing completed 47 pages: 46,831 latest
versions, 656,161,051 bytes, zero noncurrent versions and zero delete markers. Its later count must
not be interpreted as a mismatch or growth forecast. Both listings were bounded at 200 pages and
completed before that cap. Object versions and physical storage are distinct measurements.

The shared original raw/code Rustfs mount occupied 2,226,388,992 bytes; Slack and Fresh mounts
occupied 417,792 and 3,383,296 bytes. Do not sum the shared mount once per bucket. PostgreSQL base
physical bytes were 3,504,578,560 / 45,604,864 / 47,095,808 (GitHub/Slack/Fresh); physical WAL was
167,821,312 / 33,570,816 / 33,570,816. None of these readings is a restore or disk exhaustion test.
Host available space moved from 7,861,248,000 to 7,859,113,984 bytes during the initial inventory and
to 7,872,876,544 at the later worker check. This does not establish a monotonic leak or safe
headroom. No image, volume, cache, database or receipt was deleted.

## Identity, availability and retention findings

The local-qualification database owner is the original stopped onboarding PostgreSQL container,
confirmed by historical recovery before/after identity/mount receipts and the original runtime
projection. It is not the same-named empty database previously inspected in the GitHub cluster.
December 1 cleanup deliberately preserved it without starting or deleting it. Current catalog,
source pause/authority state and logical size remain unavailable; it stays stopped.

All seven GitHub database consumers point to the verified original running owner. All eight Slack
and nine Fresh consumers resolve stale addresses now belonging to Kafka containers; all nine
local-qualification consumers point to an absent address. Some poll/webhook/projection deployments
still report Ready, so that status alone cannot establish dependency reachability or freshness.
Retained Slack lifecycle state is action_required; Fresh retains healthy and disconnected
generations. These rows do not authorize reconnection, source activation or paused-run recovery.
No endpoint repair, rollout, credential change or provider request was performed.

GitHub raw reports versioning Enabled and no lifecycle configuration. Its raw-30d configuration
marker also appears on the sampled object's metadata; neither marker enforces deletion/retention.
The original local-qualification raw and GitHub code buckets report no lifecycle configuration
and no versioning Status. Slack/Fresh scoped credentials deny lifecycle/versioning/default-
encryption inspection (403), so those policies are UNKNOWN, not absent. The shared buckets report
no default server-side encryption configuration; one raw HEAD sample reports no encryption field.
This is not a full object encryption or host-disk encryption audit. No broader credentials were
used and no storage policy was changed.

## Indexing observation and remaining gates

At 07:38:47 UTC the exact current-default workload has 85,181 unique canonical inputs:
17,862 cached, 67,319 missing, zero published vectors. Global cache 64,626 includes other retained
inputs and is not target coverage. Fresh authority remains unchanged. At 07:38:29 the managed v3
worker is Ready, zero restarts/OOM, 2 CPU/2 GiB, all 56 inspected Think/release flags false. Reclaim
pressure remains visible; the full publication/input-vector/native-current-read/final-restart gate
and sustained memory qualification remain OPEN. No final restart was attempted.

Remaining work: representative approved history/size and retention agreement; stopped-store state
inspection only with appropriate authorization; separately scoped endpoint recovery with current
source controls; policy evidence unavailable to scoped credentials; measured ongoing freshness,
backfill, growth/backpressure and consistent backup/cursor/credential restore against the accepted
RPO/RTO. No destructive policy can be inferred from this inventory. External source/cloud and exact
release gates remain open. The tiny Slack/Jira stores cannot establish company-scale capacity.

## Lifecycle, evidence and records

Added this aggregate report and current learning records; superseded only the unresolved physical-
owner/raw-size observations, preserving dated failures. No runtime/code/test/contract was modified;
no resources or copies were added or retired. All original data, generations, captures, caches,
paused states and receipts remain. No temporary service or observer remains from these reads.

Private proof: /home/sarthak/fyralis-live-qualification/production-foundation-20261201/
capacity-inventory-20261203/{inventory.json,github-raw-versions.json,endpoint-consumers.json}, with
bounded read scripts beside them. Worker proofs remain under current-default-memory-20261203.
Reviewed edited documentation and scoped whitespace. Application tests were not run because no
executable behavior changed. Journey/TODO/learnings changed; decisions did not require an update
because no retention, source recovery or architectural choice was made.
