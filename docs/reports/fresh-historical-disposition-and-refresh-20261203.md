# Fresh historical disposition and native refresh audit — December 3

All 381 retained pre-December-3 Fresh captures reproduce 383 outputs with exact terminal receipt
witnesses. No output/receipt digest is unmatched. The outcomes include 263 quarantines, which stay
quarantined. Separately, native Jira refresh version 12 reaches both running consumers and a
post-refresh capture passes custody/broker/acknowledgment proof. This audit makes no runtime,
source state, credential, receipt, namespace or offset.

## Requirements and affected paths

A historical coverage claim must account for the complete retained input/output set, not just raw
object existence or one recovered batch. Missing broker bytes do not establish missing raw data;
terminal quarantine is not canonical success. Inventory covers Fresh's acknowledged Jira/Slack
captures, immutable typed authority generations, scoped S3 raw custody, actual raw producer
normalizers and durable control/quarantine/canonical handoff readers. Current grant admission and
publication remain outside the offline reconstruction.

Credential preservation must distinguish operator changes from the authorized native OAuth
lifecycle. Jira's shared OAuth manager, durable version staging/confirmation, Kubernetes Secret
projection, mounted resolver and poll client form the active path. An old frozen-Secret assertion
must not be silently refreshed to ignore an unattributed credential change.

## Read-only Jira refresh attribution

The initial repeat of the promotion verifier stopped on its historical whole-Secret hash. Only
jira-token.credential differs; UID/field shape, every other Secret, ConfigMaps and source lifecycle/
generation/enabled/paused state remain exact. The controlled promotion proof at 10:28 remains
valid; a later native rotation does not retrospectively change that receipt.

Durable generation 2 version 11 is superseded by version 12: staged 10:38:30 UTC, mounted-confirmed
active 10:39:02, expiry 11:38:29, no remaining refresh lease. The current Secret digest matches
that exact active row. Both poll and onboarding mounts match it, with pod processes that started
before the refresh and have zero restarts. Generation 1's reconnect-required history remains
unchanged. No credential is manually projected, rotated, printed or reconnected by this audit.
This attributes the drift to a matching native successor using durable/mounted evidence; Secret
metadata alone would not establish that result.

At 11:09:49 all nine Fresh deployments are Ready, Evidence still runs the pinned candidate with
zero restarts, and the promotion's pinned historical rows remain unchanged. Six Jira controls
completed after version 12 activation; Slack has 10 complete controls and the same 10 retained
current-scope quarantines. No new Slack invalid-control quarantine is observed.

The selected post-refresh Jira capture at 10:43:28 commits at 10:43:29. Its 27 raw bytes pass native
S3 metadata/length/SHA256 checks; raw broker bytes/key and control bytes match native custody and
pipeline receipts at offset 14. Both native consumer groups have advanced past it (next offset 22
at observation). It belongs to the current enabled/unpaused generation. The observer performs no
provider call, publication, group join, offset storage or commit. This proves mounted refresh and
subsequent captured/durable progress; it is not an HTTP-header trace or a broad refresh-race/
provider-lifecycle qualification. The normal poller's authorized provider calls continue separately.

## Minimal core before the complete historical audit

One retained Jira capture from November 23 first proved that its verified raw bytes, reconstructed
native raw message and immutable typed authority reproduce the exact saved terminal output digest
under the frozen producer. Only after this core gate did the audit load all 381 acknowledged
pre-December-3 captures. It supplies no provider credential payload to the normalizer and invokes
no current-authority mutation API. Historical typed authority rows are hash-verified metadata,
not permission to publish old grants.

The full audit reads all 49,049 raw bytes using the existing scoped raw reader and native
read_verified. Native acquisition row/command/receipt identities, command digests, page/object
digests and exact command-versus-receipt raw-message bytes are checked across all 381 rows.
The historical normalizers run
in a read-only Docker process with network disabled, one CPU and 768 MiB; no DB connection, provider
client, publisher or runtime composition is supplied. The workload fits the 1 MiB raw-byte bound.
Raw input is passed in memory; no full database or full raw-body archive is created. Compact
private output digests, counts and input-manifest hash are retained.

The audit uses frozen v53 producer image e4f14fe28b7987697f2e9b8ed2b4da78a40205c28524e56e84c949d15681a5ce.
Its rootfs matches the actual deployed raw worker; both actual normalizer module hashes also
match the audit. This binds the executed producer, rather than assuming current checkout code is
the active runtime. Exact saved output digests establish historical correspondence even though
this does not prove that the same image owned every historical capture originally.

## Complete retained-set result

| Reconstructed output and exact retained witness | Count |
| --- | ---: |
| Jira control, CONTROL_COMPLETE | 116 |
| Slack control, QUARANTINED invalid_control_record | 261 |
| Slack normalized record, QUARANTINED source_authority_denied | 2 |
| Slack canonical handoff, EVIDENCE_STORED_PENDING_GROUNDING receipt | 4 |
| Total | 383 |

Every one of 381 captures has all its reconstructed outputs accounted for. Every retained terminal
digest key is reconstructed; zero normalization failures, unmatched outputs or unwitnessed terminal
keys remain. All four canonical receipts reference existing Evidence and grounding work now
READY_FOR_THINK. These are exact retained witnesses, not new writes or reclassification.
Twenty-two captures belong to historical generations and 359 to the currently enabled generations;
this classification is not fresh scope/permission verification or replay authorization.

This closes the previously missing disposition *audit* for this fixed Fresh historical set. It
retains the 261 known decoder failures and two authority denials. It does not establish complete
provider acquisition coverage, restore Kafka bytes,
republish/reclassify a terminal outcome, reopen a grant, prove all canonical/serving semantics,
qualify other stores/sources, or pass the zero-loss/RTO target across all failure domains.
The old missing-log cause and any separately authorized historical correction remain open.

## Lifecycle, verification and remaining gates

Added this report and learning records; superseded only the unresolved Fresh retained-set audit.
No application implementation, schema, migration, runtime/configuration/Secret/image, source
contract, authority/publication path, compatibility flag or scheduler is changed. No database copy,
test DB, persistent observer or qualification runtime is created. Ephemeral read-only audit
containers finish automatically; all original data/images/receipts and failed diagnostics remain.
No data deletion or new retention policy follows from successful accounting.

Executed proof: native complete raw/object/wire verification; frozen normalizer reconstruction;
complete two-way terminal digest-set acceptance; actual producer rootfs/module binding; current
source-state and immutable-row checks; matching durable/mounted Jira version; post-refresh native
raw/control/ack chain. A one-off Jira adapter initially lacked its regex import and stopped before
raw-object proof; the corrected run passes and the failed attempt is not counted. The initial
historical frozen-Secret assertion remains visible rather than rewritten as a passing check.
Application suites were not rerun because executable repository code is unchanged. Edited text and
scoped whitespace are reviewed. Journey/TODO/learnings change; decisions need no new entry because
no runtime or policy choice is made.

Private evidence remains under /home/sarthak/fyralis-live-qualification/production-foundation-20261201/
fresh-broker-reconciliation-20261203: later-pin-drift, jira-current-refresh-attribution,
fresh-after-native-jira-refresh, jira-native-refresh-live-lineage and historical-disposition/
{core-proof,full-disposition-audit,audit-acceptance,terminal-classification,runtime-binding,
capture-binding-proof}.json.
Private scripts and content-free failures accompany those receipts; credentials/source content
are excluded from git. Historical restoration, nonempty live snapshot/current reads, representative
backfill/history/retention/load/restore, exact release and external qualification remain open.
Think/release stay disabled; GitHub worker stays 2 CPU/2 GiB.

GitHub at 11:21:08 UTC: 33,462/85,181 exact target inputs cached, 51,719 missing, zero published
vectors and fresh authority unchanged. At 11:20:56 the managed worker remains Ready with zero
OOM/restarts, unchanged 2 CPU/2 GiB and all 56 explicit Think/release flags false. No owned fixture
database remains; free host bytes are 7,936,794,624. Full publication/input-vector/current-read/
restart and sustained memory qualification remain open.
