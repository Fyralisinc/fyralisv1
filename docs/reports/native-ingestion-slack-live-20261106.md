# Slack native ingestion live qualification — 2026-11-06

Branch: `codex/native-ingestion-live-testing`. Executable base: `8780be9a` plus the source-local
changes named below. This run used the existing persistent PostgreSQL, Kafka and MinIO services.
No container, topic, bucket, volume or historical row was destroyed or replaced. No Fyralis Think
or model run occurred.

## Requirement and affected paths

The requirement was to use the provided Slack `xoxp` user credential to discover every conversation
whose history is accessible to that consenting user, then carry the admitted native Web API results
through exact raw custody, confirmed broker delivery, deterministic normalization, durable delivery
and the sole canonical Evidence writer.

The violated runtime requirement was that the governed Slack acquisition client accepted only a
literal loopback origin. The older HTTPS trial client could discover Slack, but its file spool was
not the persistent V3 custody/Kafka/PostgreSQL path required here. A second observed gap was that a
current live `files.info` scope denial was classified as malformed metadata, preventing terminal
coverage of a file resource.

Affected producers, consumers and active wiring:

| Boundary | Active path exercised |
| --- | --- |
| Credential and discovery | mode-0600 external environment file -> `SlackDiscoveryClientV1` -> native `auth.test` and cursor-exhausted `conversations.list` |
| Authority and selection | every discovered membership-visible public/private/IM/MPIM conversation -> immutable Slack installation authority and per-restricted-conversation compartment |
| Acquisition and recovery | `SlackResourceClientV1` -> `SlackGovernedAcquisitionWorker` -> PostgreSQL installation/resource/lease/capture state |
| Raw custody and publication | exact provider response -> versioned `S3RawObjectStore` object -> confirmed `fyralis.v1.raw.slack` Kafka delivery -> cursor advance |
| Normalization | exact PostgreSQL-confirmed Kafka positions -> V3 object verification -> native message/thread/file-scope-control normalizer |
| Durable canonical delivery | normalized/control Kafka topics -> `EvidenceCoordinatorWorker` -> trusted Slack adapter -> sole `EvidenceLedger` writer and route outbox |

No MCP source path, connector-side Evidence shortcut, model transport or Think controller was used.

## Lifecycle accounting

Added:

- `scripts/run_slack_native_live_qualification.py`, a guarded auto-discovery/capture/replay runner;
- a provider-off replay-only branch that rejects supplied Slack credentials, reloads the exact
  persisted authority and consumes only PostgreSQL-confirmed raw Kafka positions;
- focused live-runner selection/origin tests;
- one regression for exact custody and control normalization of `files.info` `missing_scope`; and
- this report plus the content-safe receipt.

Modified:

- the governed Slack origin guard to admit only the official `https://slack.com` API origin in
  addition to literal-loopback provider-free fixtures;
- Slack file download origin handling for the official `https://files.slack.com` host; and
- durable recovery to restore the resource kind from the persisted V3 capture command.

Superseded: the governed client's loopback-only qualification limitation. It is not superseded as a
provider-free fixture client; the same loopback restriction remains for plain HTTP.

Retired or deleted: nothing. There is no fallback, feature flag, dual canonical writer, schema or
migration change.

Preserved: native history/thread/event/file contracts, exact V3 custody, authorization and canonical
Evidence behavior, historical receipts/migrations, all other source paths and the separately owned
model-side MCP transports.

## Executed proof

Credential validation and discovery completed without printing or persisting the token. Discovery
exhausted to 17 accessible conversations: 7 public and 10 restricted. The discovered count equals
the selected count; selection was automatic and required no per-conversation input. The content-safe
inventory digest is
`157fbed237f8b4d103bcfb698927d4911956698822fc9c20140d6ba03c14acee`.

The persistent acquisition state completed 35 exact V3 raw attempts covering 34 terminal resources:

| Custodied resource result | Count |
| --- | ---: |
| Channel history pages | 18 |
| Thread reply pages | 9 |
| Exact file-read scope-denial controls | 8 |

All 34 registered resources are cycle-complete and no attempt remains prepared or failed. The eight
file resources preserve the provider's exact `missing_scope` response in raw custody and emit
`file_read_scope_unavailable` controls; they do not become Evidence and are not hidden as successful
file-byte reads.

The original bounded replay read all 35 PostgreSQL-confirmed Kafka positions, verified their exact
raw messages and MinIO objects, emitted 547 normalized-or-control deliveries and durably consumed
all 547. PostgreSQL contains 477 canonical Slack Evidence items, 477 unique source-item heads and
477 pending route-outbox rows for this source instance. That run did **not** successfully complete
its controls: 12 controls from an earlier partial cluster and 70 controls from the final original
cluster were preserved as `QUARANTINED invalid_control_record`. They were not duplicate-Evidence
quarantines. This corrects the earlier report wording without rewriting those historical receipts.

### Provider-off control correction proof

After the coordinator gained a closed validator for the exact five-field
`slack-resource-normalization-control-v1` and its seven emitted reasons, the runner replayed the same
35 confirmed raw positions with every Slack credential variable absent. Replay-only loaded the
persisted authority, constructed no discovery/acquisition provider client and made zero provider
calls. The first correction cluster durably completed 70 controls but receipt aggregation failed on
an escaped SQL wildcard after processing; that cluster remains preserved. A second fresh cluster,
`slack-live-4a9d9aca9f4e`, repeated the full proof and produced:

| Corrected durable outcome | Count |
| --- | ---: |
| `CONTROL_COMPLETE` with `slack-resource-normalization-control-v1` | 70 |
| `EVIDENCE_STORED_PENDING_GROUNDING` idempotent handoffs | 477 |
| `invalid_control_record` in correction cluster | 0 |
| duplicate-Evidence quarantine in correction cluster | 0 |

Canonical Evidence/source-head/route counts remained exactly 477. Both correction clusters coexist
with the 82 preserved failed control receipts; no historical row was deleted or rewritten. This is
the actionable correction path for the original mistaken rejection: the same exact raw custody was
re-normalized, accepted by the closed native control boundary, completed through real Kafka and the
coordinator, and retained its canonical idempotency.

The content-safe receipt now records the provider-off correction run:
[`slack-native-live-receipt.json`](artifacts/native-ingestion-live-testing/slack-native-live-receipt.json).
Its workspace digest is
`4bc6b7d08790c0975a55a9c87fceb39bc7d687f7e6a775ce726f9f3d4c5a3b69`.
The receipt SHA-256 is
`5063c183596210aec1225e45441035610c662d3d880f59bd6567db4679181348`.

Scoped executable gates:

- 88 selected Slack acquisition/normalization/adapter/authority/capability/coordinator/runner cases:
  **86 passed, 2 deliberately skipped** (`FYRALIS_SLACK_LOAD=1` three-minute load proof and
  `FYRALIS_KAFKA_INTEGRATION=1` disposable-broker integration proof);
- correction-focused provider-free set: **19 passed**;
- scoped Ruff: passed;
- configured mypy over the full Slack package and live runner: passed;
- scoped `git diff --check`: passed.

The interrupted attempts also proved rejection controls: an invalid credential-reference scheme
stopped before state mutation; a wrong existing-bucket name left one prepared attempt with no cursor
advance or Kafka record; an attempted resource range change was rejected; and the corrected run
resumed through the same installation generation and exact custodied positions. The first
provider-off correction's receipt-query failure occurred only after all 547 outcomes were durable;
the repeat used a new identity and preserved the first correction receipts.

## Remaining gaps

- The provided token lacks the exact Slack file-read scope. Eight disclosed file resources are
  terminally and honestly controlled, but their metadata/content bytes and possible file Evidence
  are not qualified.
- This is one bounded retained-history capture and credential-free durable replay. It does not
  establish sustained polling, Events API request delivery, edits/deletes after this capture,
  access revocation convergence, production scheduling, alerting or lower failure incidence.
- Slack visibility and retention bound the result. Seventeen accessible conversations are complete
  only for this consenting user's cursor-exhausted discovery response; they are not a
  provider-certified workspace inventory or arbitrary employee DM coverage.
- The optional three-minute 512-message authorization/load proof was not enabled. The live run's
  real 477-item canonical result is evidence of this bounded account, not a throughput SLO.
- The repository's preserved PostgreSQL volume has historical migration-manifest drift reported by
  another source lane. This Slack path verified and used its required existing acquisition,
  ingestion and Evidence tables without rewriting or replaying historical migrations.

## Requirement -> affected paths -> proof -> remaining gap

| Requirement | Affected paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| Validate credential and ingest all accessible conversations | secret-file loader, native discovery, authority construction | 17 discovered = 17 selected; 7 public + 10 restricted; stable inventory digest | visibility/retention bound; not workspace-certified completeness |
| Exact raw custody before progress | provider client, MinIO, Kafka, capture state/cursor | 35 complete attempts; 34 cycle-complete resources; wrong-bucket failure did not advance | no sustained crash/load campaign |
| Deterministic normalization and durable delivery | exact-position replay, V3 object reader, normalized/control topics | provider-off correction: 35 raw deliveries -> 70 `CONTROL_COMPLETE` + 477 idempotent Evidence handoffs; zero invalid controls | current file scope produces controls, not bytes |
| Canonical Evidence in PostgreSQL | trusted authority/adapter, coordinator, ledger, route outbox | 477 Evidence = 477 unique source heads = 477 route rows; replay added no duplicate Evidence | downstream grounding/Think intentionally not run |
| Preserve rejection and authorization controls | official-origin allowlist, immutable ranges, restricted compartments, scope control | hostile origins rejected; range drift rejected; 10 restricted scopes compartmented; 8 exact file denials controlled | live revocation and Events API qualification remain open |
