# Provisional pilot targets and workload inventory — December 2

The human explicitly accepted measuring the existing approved workload with provisional test
targets of 15-minute freshness, zero loss of durably acknowledged events and one-hour recovery.
Backfill completion time and retention will be proposed after inventory. Acceptance changes the
qualification contract only: no source activation, data deletion, resource increase, provider/model
call, paused-run resumption, retention configuration or runtime policy change is authorized.
Think and route release remain disabled. These targets have not passed qualification.

## Measurement contract

- Freshness target:15 minutes for ongoing eligible changes to become current and retrieval-ready
  through the source's supported path. Record start/end and any unavailable stages separately.
  Include polling/discovery delay where a trustworthy change timestamp or controlled observation
  exists; acquisition-to-ready time alone cannot establish full provider-to-ready freshness.
  Initial backfill has a separate, still-unagreed completion target. Do not substitute mean latency,
  cached inputs, latest database timestamp or a healthy pod for this end-to-end measurement.
- Loss target: zero events already acknowledged as durably captured may disappear in the tested
  failure/recovery case. Pin the native acknowledgement/custody receipt, retained raw bytes and
  recoverable cursor/handoff per path before injecting failure. An HTTP success, committed capture
  or durable handoff has its actual owner; prepared attempts are not counted as acknowledged.
  Replay must retain current authorization and revocation fences. This is not a promise of zero
  loss before custody or after destruction of all retained storage; failure domains still need
  explicit test cases and matching storage/backup evidence.
- Recovery target: within one hour of the tested failure, restore ingestion with current authority
  and make previously acknowledged custody recoverable. Pin failure time, detection, operator work,
  restart/replay and final healthy operation; do not time only the final restart. Report human or
  provider waits and missing stages instead of removing them. No failure was injected in this turn.

The acceptance authorizes using these provisional thresholds, not assuming compliance or choosing
retention/deletion policy. No new schema, migration, runtime configuration, service, database copy,
feature flag or compatibility path is introduced. Only documentation changes;
prior failed receipts and dated observations remain preserved. No cleanup or deletion was needed.

## Read-only inventory

At 13:25–13:27 UTC (19:10–19:12 Nepal), existing managed database endpoints were inspected with
read-only connections and bounded statement/connect timeouts. GitHub's endpoint was reachable;
local-qualification, Slack and fresh-onboarding endpoints were not. Separate exact aggregate SQL
reads through the existing Slack/fresh PostgreSQL containers measured retained data without
repairing endpoints, restarting deployments, resuming paused work or exposing source content.
Container-local reads do not qualify the deployed connection or current source authority.

| Existing qualification store | Retained configured workload | Retained data counts |
| --- | --- | --- |
| Slack onboarding |1 enabled/unpaused Slack installation;25 enabled backfill resource lanes; earliest configured range starts Nov 12 and latest ends Nov 19 |24 complete capture attempts,1 prepared;4 Evidence revisions/current heads;0 document heads |
| Fresh onboarding |1 enabled/unpaused Jira and 1 Slack installation; Jira 1 live/1 backfill lane (Nov 19–20); Slack 249 backfill lanes (earliest start Nov 11, latest end Nov 23) |381 complete capture attempts;4 Evidence revisions/current heads;0 document heads |
| GitHub |1 enabled/unpaused GitHub installation;28 live/1 backfill lane (Nov 7–14) |12,649 complete capture attempts;85 Evidence revisions/57 current heads;0 document heads |

Resource lanes are not unique channels, user-visible records or proof of fresh authorization.
Dates describe retained configured ranges, not a newly chosen history policy. Capture attempts
are not counts of immutable raw objects or messages. Evidence counts include retained qualification
work, not inferred company totals. The two Slack stores are separate qualification stores and must
not be summed into a distinct-company workload. PostgreSQL storage was about 22.7 MB/24.2 MB/2.63 GB
respectively, including indexes/history; these are not object-store usage or backup sizes.

The local-qualification physical database owner remains unresolved. An exploratory read against a
same-named database in the GitHub PostgreSQL container found no ingestion schema. Its 7.7 MB result
is excluded from this inventory: name equality does not establish database identity. The first
receipt preserves that failed mapping; it is not evidence that local-qualification has no data.
No further owner search, connection repair or workload mutation occurred.

GitHub's visible current code head has 4,776 file entries, of which 4,352 are not excluded; total
listed size 86,650,525 bytes and eligible size 66,621,268 bytes. These are sums of file metadata, not
unique raw-object bytes or hydrated-byte validation. There are 56,735 chunks and 0 published vectors.
At 13:26:50 UTC attempt 37 was RUNNING with a fresh lease/no current failure and 51,866 cached inputs
(up from 51,266 at 13:18:35 UTC). Cache count is not publication or a completion percentage. The prior
exit 137 remains unclassified; full input/vector/current-read audit and final managed restart are
still open. Code limits remain 2 CPU/2 GiB. All 56 explicit Think/release settings across the inspected
local deployments are false. GitHub's 7 deployments are ready; the other collaboration namespaces
have multiple desired 1/ready 0 deployments. Current availability and freshness are not qualified.

## Proof, limits and next measurements

This is an executed read-only aggregate inventory and documentation update, not a load, restore,
provider lifecycle or end-to-end freshness test. No application test suite was run because no
executable contract changed. Edited text and scoped whitespace were reviewed. No paid calls,
provider requests, migration, deployment, restart, data copy or deletion occurred.

Private bounded-query scripts/receipts remain under
/home/sarthak/fyralis-live-qualification/production-foundation-20261201:
measure-pilot-workload-20261202.py, pilot-workload-inventory-20261202.json and
pilot-native-code-observation-20261202.json. Credentials remain private; only aggregate counts and
content-free operational observations are recorded here. Historical receipts were not overwritten.

Inventory remains partial: resolve local-qualification ownership, current Notion and transcript/
Drive scope and representative desired history, then measure raw-store object bytes/age and growth
under verified service identity. Personal Gmail does not qualify Workspace. The small retained
Slack/Jira fixtures cannot establish representative capacity. Backfill duration needs an actual
bounded workload measurement at unchanged resource limits; retention needs recovery dependencies,
raw-store size/growth and a human retention choice. No numerical retention/deletion period is
proposed from PostgreSQL counts alone. Restore failure domains and end-to-end source measurements
remain open against the newly accepted thresholds.
