# Ingestion production closure

Status: **halted by the human on 2026-12-07**; SAP is the next priority. Remaining cross-source
qualification is on hold, not completed. No deployed worker/source shutdown is implied. Base
`codex/fyralisv1-consolidated` at `3ae54d25` (PR #25 merged). See the
[branch and SAP carry-forward audit](../reports/production-readiness-carry-forward-20261207.md).
The ordered execution below is retained history, not an instruction to resume it.

## Phase 0 — release contract and evidence baseline

Production ready means an explicitly supported source/authentication/content profile can onboard,
capture a bounded history and fresh changes, preserve raw custody, normalize and deliver current
canonical/retrieval-ready data, recover within declared limits, and reject unauthorized operations.
Coverage, failures, incomplete indexing and external qualifications must remain visible. Internal
readiness for production qualification is distinct from qualification on a real cloud deployment.

The first pilot audience is one administrator/CEO with all explicitly approved data. Employee
login/serving ACL is deferred; administrator authentication, tenant/source scope, credentials,
revocation and stale-generation fences are mandatory. Think and route release remain disabled.
No cloud/domain setup, Google organization delegation, Ashby/HiBob live qualification or paid
model calls are authorized by this plan. Preserve existing connections and the 2 CPU/2 GiB code
worker. Closed PR snapshots remain retired; finish only the reviewed default-branch campaign.

### Provisional targets accepted December 2

The human accepted measuring the existing approved workload against15-minute ongoing freshness,
zero loss of durably acknowledged events and one-hour recovery. These are provisional test targets,
not passed gates. Backfill time and retention remain open pending inventory. No deletion, resource
increase, provider/model call or runtime policy change follows from acceptance. See
[measurement contract and partial inventory](../reports/pilot-workload-targets-20261202.md).

### Current GitHub target accepted December 3

Human selected the approved repository's current default branch for final qualification. Use the
new exact versioned pin and preserve the old pin/evidence. Current native preflight/retirement
checks pass; vector publication and full before/after restart audit remain open. See
[current-target custody and gates](../reports/github-current-default-target-20261203.md).
No scope, resource, source generation, credential or Think/release setting changes are authorized.

### December4 restart recovery observation

Original dependency identities/volumes match; approved native endpoint correction and exact
preservation/no-op checks pass. Native code attempt12 reclaims its lease on the pinned2CPU/2GiB
v3 worker; old exit255/Unknown and observer failure remain evidence. Cache55,654/85,181 with
zero vectors at03:58:18 UTC is incomplete. New-pod zero counters do not prove an uninterrupted
interval. [Recovery scope and remaining proof](../reports/ingestion-host-restart-recovery-20261204.md).

### Evidence inventory

| Profile | Strongest existing evidence | Remaining qualification / decision |
| --- | --- | --- |
| GitHub work + code | Live App lifecycle/custody/current delivery; exact code trees and PR retirement | Original current-default build has confirmed 2 GiB parent-cgroup OOM; bounded v3 candidate advances without OOM in the observed interval; full publication/restart and cloud artifact/composition remain open |
| Jira | Live broker consent, rotating refresh, restart, revoked QA grant and successor | Production broker enrollment/keys/distribution and cloud callback |
| Slack | Guided automatic app creation and live activation; prior bounded new-message delivery | Public Events edits/deletes and broader scope are separate from polling |
| Notion | Live page/table/new-row/formula/reconnect and freshness proofs | Natural expiry/revocation and representative load; arbitrary media not promised |
| Miro | Selected board capture/refresh/restart/successor | Natural expiry/revocation and broader content/load |
| Grafana | Selected dashboard annotation delivery and restart | Approved self-hosted endpoint policy; production composition/load |
| Fireflies | Administrator transcript capture and current delivery | Fresh post-activation transcript/event and enterprise visibility |
| Figma | Selected personal-token file canary | Recheck quota; full current delivery still unproved; plan visibility not implied |
| Discord | Live backfill/edit/new/delete/restart; later pending-custody retry repair | Broader lifecycle/load; do not resurrect superseded v47 custody blocker |
| Telegram | Real account/channel backfill/edit/new/delete and late-reply fixes | Pre-custody hard-death/overflow loss boundary and revoked-account recovery |
| Google Gmail/Calendar/Drive | Provider-free native document/current/recovery tests | Real Workspace/DWD unavailable; personal Gmail cannot qualify this profile |
| Ashby / HiBob | Scoped provider-free pipeline | No authorized tenants; jobs/public API scope does not mean all HR data |
| AWS | Provider-free native canonical/ARN grounding/current READY and split nonowner read/claim proof (December 2) | Real cross-account lifecycle/load and exact deployment remain unqualified; historical unconfigured work is not promoted |
| Signal | Explicitly unsupported | No connection/activation offered |

Sources: the design-partner completion plan; dated source reports and learning records through
November 23; reconciliation report December 1. The v47 matrix is historical and must be read with
later Discord/Jira/Slack/retrieval corrections, not used alone as current certification.

December 1 read-only observation: default model job RUNNING attempt 34 last updated November 23,
expired lease; 40,042 cached inputs. Current lexical head has 56,735 chunks and zero published
vectors. Cache is not publication. Code pod unready; onboarding crash-loops. Establish dependency
identity/reachability before changing job logic; expired-lease reclamation already exists.

### Steps and exit criteria

1. Bind supported profiles to current producers, consumers and receipts. Necessary to avoid
   repeating shared proofs or claiming unsupported company-wide access. Outcome: inventory above
   plus implementation-specific inventories in each change report; external rows remain open.
2. Separate superseded, executed, missing and externally blocked gates. Necessary because old
   matrix rows conflict with later fixes. Outcome: dated updates preserve old receipts and do not
   turn merged code into live qualification.
3. Before capacity/recovery qualification, agree representative history/resource sizes, freshness,
   RPO/RTO and retention. Necessary to make completion measurable. These targets are not invented
   by this baseline. December2 accepts the three provisional thresholds above; history/retention
   and executed qualification remain required before Phase4/5 readiness claims.

## Ordered execution

1. **Production operator boundary:** single-operator managed password-hash authentication with
   bounded failed attempts, expiring sessions, CSRF-protected logout/revocation and restart-safe
   re-login. Local bootstrap remains explicitly limited. Inventory hub issuance, mounted source
   routes, callbacks, runtime configuration and Helm credential projection. Prove denied and
   corrected successful login/action after expiry/logout/restart without resetting source state.
2. **Stale GitHub indexing:** diagnose exact runtime/dependency failure; recover through native
   lease/current-authority controls, preserving attempts/caches/captures and retired PR fences.
   Prove progress, full input/vector publication and managed restart at unchanged limits; report
   progress separately if full completion is not yet achieved.
3. **Source deltas:** target only remaining source-specific correction/recovery/coverage gaps;
   reuse shared custody/current-authority tests. No blanket source rerun.
4. **Capacity and operations:** agreed budgets/retention/backpressure, honest progress/failure
   reporting, consistent backup/offset/credential restore and measured RPO/RTO.
5. **Exact release:** scanned/pinned reproducible artifact, non-owner managed composition and
   delta acceptance on that build. Signing/publication remains separately authorized.
6. **External qualification:** real cloud/TLS/IAM/secrets/monitoring and provider/account approvals.
   These can reveal new internal fixes; Phase 5 means ready for this qualification, not passed.

## Hostile-path gates

Operator session theft/CSRF/brute force; OAuth replay/deployment misbinding/refresh races; forged
or replayed webhooks and acknowledgement before custody; cross-tenant object/receipt borrowing;
SSRF and credential forwarding across redirects/DNS (with explicit enrolled private Grafana
endpoints); hostile HTML/archives/oversized documents and parser exhaustion; content instructions
remaining untrusted data; queue floods/disk exhaustion; stale backups resurrecting revoked grants.
Trace existing controls before adding guards. Every intended correction must also complete through
its real boundary; rejection alone proves containment, not reliable onboarding/recovery.

## Lifecycle for the first execution slice

Add operator credential/session boundary and focused tests/documentation. Modify hub/runtime/Helm
wiring where required. Supersede unlimited bootstrap sessions for production, preserve explicit
local bootstrap and historical receipts. No planned schema/migration/provider credential/source
generation changes. Do not delete jobs or relabel cached vectors as a complete model generation.

## December 3 — Rendered environment admission slice

The recorded malformed-env normalization crash is repaired with scoped correction/publication
proof across current container producers. Existing semantic and signed-release checks remain; no
chart or runtime deployment follows. [Proof and remaining release gates](../reports/deployment-environment-admission-20261203.md).
The long-name inspection helper/historical suite targets and complete current-default vector/
read/restart qualification remain open. Passing this preflight slice is not full release readiness.

## December 3 — Original storage inventory slice

Original-ID/mount-bound read-only inventory resolves the stopped local database owner and measures
raw/code current objects, versions and physical bytes. Effective consumers confirm stale Slack/
Fresh endpoints; no recovery/start is performed. Retention markers are not lifecycle enforcement;
scoped denied policy reads remain unknown. [Proof and phase 4 gaps](../reports/ingestion-storage-inventory-20261203.md).
Representative history/retention and executed freshness/load/restore qualification remain open.

## December 3 — Approved collaboration endpoint recovery slice

Nine endpoint fields per namespace corrected with original identity/preflight/no-op checks; source
states stay intact. Fresh acquisition resumes but native Evidence rejects different bytes at a
retained control position. Physical broker identity matches; history reconciliation remains open.
No receipt/offset reset or broker namespace change. [Operational proof and unresolved recovery](../reports/collaboration-transport-recovery-20261203.md).
This does not close freshness, loss, complete recovery or production qualification.

## December 3 — Fresh custody/recovery contract slice

All 389 pinned complete raw captures pass full native object/receipt verification. Existing delivery
scope isolation has control and normalized canonical/handoff correction/replay proof; original
position fences remain. No live namespace is changed. [Exact one-field proposal and open historical recovery](../reports/fresh-broker-reconciliation-20261203.md).
A current-log boundary, if approved, must not be described as restored historical Kafka or passed
freshness/RPO/RTO. Full indexing and sustained memory remain separate gates.

## December 3 — Current-log application and Slack artifact delta

Human-approved one-field/six-consumer recovery applied with immutable historical rows, broker-bound
current receipts and accepted Jira successor after cold restart. Slack decoder drift remains in
the active image; a minimal exact-base local candidate is qualified but unpromoted. [Actual proof and single-role proposal](../reports/fresh-current-log-recovery-20261203.md).
Historical restoration, new live canonical snapshot qualification and capacity/recovery remain open.

## December 3 — Approved single-role Slack promotion completed

The exact-base decoder candidate is active only in Fresh Evidence. New scheduled Slack controls
pass full raw/control custody, broker/native acknowledgment and cold successor proof;
original quarantines, source states and limits remain. [Executed proof and remaining scope](../reports/fresh-slack-decoder-promotion-20261203.md).
No historical restoration, nonempty whole-source, performance or production readiness claim follows.

## December 3 — Retained Fresh disposition and native refresh audit

All 381 historical Fresh captures / 383 outputs have exact terminal digest witnesses and verified
raw bytes, bound to the deployed producer. This closes the fixed-set disposition audit while
preserving 263 quarantines and leaving physical historical restoration separate. Native Jira
rotation is attributed to durable/mounted version 12 and a post-refresh custody/ack chain.
[Executed proof and remaining production gates](../reports/fresh-historical-disposition-and-refresh-20261203.md).
No runtime/policy/source changes; backfill/retention and recovery qualification remain open.

## December 3 — Recovery runtime pin and native backup boundary

Exact current 0.8.7 pin is admitted with historical 0.8.6 receipts intact; 16 scoped component
checks pass. Native synthetic backup fails closed on RLS-protected Gmail state despite SELECT
and passing ACL inspection. Both synthetic DBs/roles retire with exact OID/client/final-catalog
proof; partial dump remains evidence. No live grants/RLS/runtime/source changes. Native restore,
explicit correction and consistent full recovery remain OPEN. Next inventory must cover all RLS
producers and backup principal bindings, not just the first failing table.
[Requirement, changed paths and preserved failure](../reports/recovery-runtime-pin-and-native-blocker-20261203.md).

## December 3 — RLS backup correction and complete native restore

The PostgreSQL core now passes actual two-tenant backup/correction/restore and canonical/cold
receipt proof with a non-owner, NOBYPASSRLS, SELECT-only backup role. All RLS bindings and complete
current schemas share access-inventory admission; full native TOC and expanded schema hash gates
cover the observed scope drift. Four matching scoped native cases, 17 recovery/eight access
component cases pass; earlier failures and all archives/receipts remain. All synthetic DBs/roles
retired, no live permissions/migration/deployment or source changes. GitHub is 46,406/85,181 target
inputs cached, zero vectors at14:36:44, unchanged limits/disabled Think/release. Full indexing and
coordinated production recovery/stale authority/history/retention/RPO/RTO remain OPEN.
[Requirement, paths and exact proof](../reports/rls-backup-boundary-20261203.md).

## December 3 — Bounded Kafka recovery admission and native replay

Known archive/topology/group errors now reject before topic creation/publication. Twenty-seven
scoped helper checks and actual local SDK correction/three-record/two-partition replay preserve
all binary fields, timestamps, offsets and unset positions. Exact policy guard remains after the
initial incomplete fixture is corrected to native full policy. All owned topics/groups retire;
original source broker is read only for metadata, no existing application topic/group mutation.
No runtime/resource/source change. Full coordinated recovery/stale authority/history/retention/
RPO/RTO and GitHub publication/read/restart stay OPEN. At15:06:19 target cache is48,118/85,181,
zero vectors, fixed2CPU/2GiB and Think/release disabled.
[Requirement, native proof and narrow limits](../reports/kafka-restore-admission-20261203.md).

## December 3 — Jira restored-grant corrected successor proof

The existing broker fence now has provider-free native success proof beyond rejection: fresh-
process offline CLI with connect/bind blocked, explicit generation-2 HTTP authorization/refresh,
reopened encrypted store/server, cached retry and old-generation denial. One scoped case passes;
no application/runtime/grant/source change. Compact receipts retained, all owned SQLite/key/config
fixtures retired. This does not qualify real consent/revocation or coordinated source restoration.
At15:15:42 GitHub target cache48,590/85,181, zero vectors, unchanged limits/disabled Think/release;
full indexing and production recovery/RPO/RTO remain OPEN.
[Executed proof and limits](../reports/jira-restored-successor-20261203.md).

## December3 — Object response ownership and native content restore

Both observed S3 response lifetime gaps are fixed in source;21 scoped checks and real local
raw/code correction, duplicate/conflict and cold materialization pass with8 explicit closes.
All owned native bucket versions/buckets/workspaces retire, original data untouched. Source fix
is not promoted to the pinned active worker. Full indexing/exact promotion/coordinated recovery/
RPO/RTO remain OPEN. At15:31:38 cache49,318/85,181, zero vectors; fixed2CPU/2GiB and Think/release
remain disabled. [Requirement, global readers and proof](../reports/object-stream-and-restore-20261203.md).

## December3 — Actual schema alignment and candidate prefix mechanics

Read-only original catalogs identify228/245 deployed prefixes versus279 candidate, no checksum
conflict/unknown migration. Stage wheel/requirements from clean fe34da3e with pinned tools and
exact packaged279 migrations/access policy/all864 Python bytes. No full image/model/scan build.
Two native synthetic prefix upgrades and279→279 restores pass, preserving every prior Evidence/
outbox field with the exact declared generated search addition; all owned DBs/roles retire.
No live data/schema/grant/image change. Real data-volume/runtime upgrade, exact release,
coordinated recovery and RPO/RTO stay OPEN. At16:15:15 cache51,670/85,181, zero vectors, unchanged
worker limits and disabled Think/release. [Concrete artifacts and proof](../reports/runtime-alignment-and-prefix-upgrade-20261203.md).

## December4 — Joint native storage recovery core

One new fictional SQL/S3/Kafka witness passes native dump/restore, exact raw correction and
renormalization, full record/position preservation, identical canonical lost-ack replay and
actual next-offset commit after durable success. Source SQL/objects/log remain exact; changed
bytes at the retained position still reject. Full-field identity custody and independent absence
retire all owned DBs/roles/buckets/topics/groups; first wrapper mount-order failure remains.
No live runtime/schema/source change. Real managed/key/credential/stale-authority/concurrent-cut/
representative-load/RPO/RTO gates remain open; this is not full coordinated production recovery.
At04:21:54 target cache56,942/85,181,zero vectors, unchanged2CPU/2GiB and disabled Think/release.
[Requirement, native owners and limits](../reports/joint-storage-recovery-20261204.md).

## December4 — Selected managed credential and stale-authority recovery

Jira BYOC now has native SQL/encrypted-broker/key/mount/artifact restore/correction proof beyond
its earlier broker-only gate. Actual nonowner managed writes, mismatched authority/projection
rejection, fenced refresh, explicit reconnect/consent, delayed mount correction, reviewed activation
and fresh-process read-only recovery pass. Original SQL/ciphertext and predecessor receipt prefix
remain; all owned stores retire. No live source/runtime or permission changes. Unfenced rollback,
copied bearer revocation, polling/canonical read guards, other profiles, one all-store drill and
representative production recovery remain open. At04:56:30 GitHub cache59,230/85,181,zero vectors,
unchanged2CPU/2GiB and disabled Think/release; full indexing remains open.
[Requirement, native owners, preserved failures and limits](../reports/managed-credential-recovery-20261204.md).

## December4 — Selected managed polling and canonical SQL recovery

Two native direct-OAuth/BYOC-format cases now exercise current environment polling/raw/Evidence
and nonowner readiness/read/claim owners across exact SQL restore. Canonical/ACK replay, saved
child continuation and explicit resume succeed; paused cold/cached runners and read/claim APIs
deny without readiness demotion, and changed-position bytes deny ACK. Source SQL and historical
evidence remain; all owned fixtures retire. No live/runtime change. Synthetic transports and
unexpired leases do not close real provider/transport/refresh/process restart/all-store/scale gates.
At05:29:07 cache61,526/85,181,zero vectors, unchanged2CPU/2GiB and disabled Think/release; full
indexing remains open. [Requirement, active owners and proof](../reports/managed-poll-canonical-recovery-20261204.md).

## December4 — Real local transport and owned process restart

One native SDK-level S3/Kafka/SQL gate passes missing-object correction, independently observed
nonowner canonical commit, owned SIGKILL before ACK and exact fresh-process replay/offset1 commit.
Complete target SQL stays unchanged; original source data and receipts remain. All owned test
stores/configs/processes retire; shared services/model worker stay untouched. Nonce SDK topics
isolate existing application topics, so managed manifest transport integration/service restart/
credential refresh/all-store/representative production recovery remain open. At05:44:16 target
cache62,510/85,181,zero vectors, unchanged2CPU/2GiB and disabled Think/release; full indexing open.
[Requirement, native proof and scope](../reports/real-transport-restart-recovery-20261204.md).

### December4 managed manifest integration and shared-service restart

The exact opt-in gate in `tests/deployment/test_managed_transport_service_restart.py` passes with
actual Jira V3 poll/raw/Evidence role roots and real SQL/S3/Kafka. Owned empty services protect
existing fixed-topic logs; confirmed DLQ → exact retained-version correction → fenced native
redrive → canonical/READY/read delivery passes. Full SQL/object versions/bytes/metadata and Kafka
records/policies/commits survive quiesced restart of all three shared fixtures. Fresh clients still
fence pause; explicit resume continues the saved child checkpoint. Final1 case/zero skips; no live
implementation promotion. All nine owned containers/volumes/private fixtures retire with compact
failure custody. Phase4 remains active: abrupt fleet/all-store key/credential/current-authority,
representative workload/history/retention/freshness/RPO/RTO remain open. At08:04:23 target cache
72,590/85,181,zero vectors; unchanged2CPU/2GiB,disabled Think/release and all24 deployments Ready.
[Requirement, actual owners, proof and remaining limits](../reports/managed-transport-service-restart-20261204.md).
