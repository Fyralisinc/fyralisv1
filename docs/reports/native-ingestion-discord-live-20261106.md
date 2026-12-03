# Discord native ingestion live qualification — 2026-11-06

Branch: `codex/native-ingestion-live-testing`; source: Discord. This report contains only counts and
SHA-256 digests. It excludes provider identities, guild/channel names, message bodies, credentials
and raw response bodies. Figma was skipped. No Fyralis Think or model run occurred.

## Final status

The qualifying rerun completed the shared native path:

```text
Discord REST
  -> immutable MinIO raw custody
  -> confirmed fyralis.v1.raw.discord Kafka positions
  -> DiscordRawNormalizerV1
  -> fyralis.v1.normalized.discord / control.discord
  -> EvidenceCoordinatorWorker + IngestionCoordinator
  -> durable normalized/control receipts
  -> canonical PostgreSQL Evidence
```

The bot credential was valid and auto-discovered its one accessible guild. No guild, channel or
message was selected manually. Exact trusted access was built from the 13 channel IDs that returned
message records during the run. One of those channels produced only non-semantic records, so the
150 admitted Evidence rows span 12 distinct access compartments.

The earlier source-local run under tenant `native-ingestion-live-discord` remains preserved as
historical evidence. It proved live REST traversal, raw MinIO/Kafka custody and direct
`EvidenceLedger` admission, but bypassed normalized Kafka and `EvidenceCoordinatorWorker`; it is
superseded for the raw-to-canonical completeness claim. Its rows and private artifacts were not
changed or deleted.

The qualifying rerun used the new tenant
`native-ingestion-live-discord-coordinator-v1`, source instance suffix `coordinator-v1`, cluster
`discord-native-live-coordinator-v1`, and private artifact directory
`/home/prajwal-adhikari/.fyralis/native-ingestion-testing/discord-20261106-coordinator-v1`.

## Requirement → affected paths → executed proof → remaining gap

| Requirement | Affected paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| Credential validation and automatic discovery | read-only Discord client; native connector identity/guild/channel/thread traversal | valid bot; one guild discovered without configured object IDs; all provider identities retained only as digests | qualification covers this installation's current permissions, not every Discord installation |
| Exact raw custody before interpretation | V3 capture, MinIO object store, raw Kafka publisher | 49 exact provider response pages; raw aggregate digest `cd9d17e022d1d22d79d6c086ecbb470aabf2a32dbf7d5c7406bc4c4f50a374ad` | no provider-wide or deleted-history claim |
| Strict normalization and controls | `DiscordRawNormalizerV1`; strict message parser; non-semantic controls | 49 raw delivery receipts produced 150 normalized envelopes and 49 controls; zero DLQ; output signature digest `31991ee6d46ef2ba0844166c55be5925482eb443aa2e3ab08d828e85dab6479c` | attachment bodies and voice media remain outside the contract |
| Durable normalized delivery | normalized/control Kafka topics, confirmed publish receipts, manual coordinator consumer | all 199 outputs consumed and durably committed; PostgreSQL has 150 normalized delivery receipts and 49 pipeline control receipts; zero quarantine | sustained load, broker restart and deployed-role recovery remain unqualified |
| Authorized canonical Evidence | exact observed-channel authority, Discord adapter, coordinator, sole Evidence ledger | one descriptor; 150 message Evidence rows; 150 append/command receipts; 150 route-readiness and grounding-work rows; Evidence digest `b2f3bcfb1f079ccd23f083853d3dfb62e4b854689f08a1e0aeb5e6bbafd1c694` | one observed channel had no semantic Evidence, correctly leaving 12 Evidence access compartments from 13 trusted message channels |
| Provider-off deterministic replay | private authority/raw-receipt manifest plus retained MinIO objects | Discord credentials absent; zero provider calls; replayed 49 raw pages to the same 199 normalized/control signatures; zero Evidence writes; database count stayed 150 | replay is a bounded qualification artifact, not production supervision |
| No Think/model execution | route/semantic database state | `semantic_runs.runs=0`; all 150 routes and grounding rows remain pending | downstream grounding/Think was intentionally not run |

## Content-safe database inventory

```text
descriptor_count=1
evidence_count=150
message_count=150
source_count=1
distinct_evidence_access_compartments=12
append_receipts=150
route_outbox.pending=150
route_readiness=150
normalized_receipts.EVIDENCE_STORED_PENDING_GROUNDING=150
command_receipts=150
grounding_work.PENDING_GROUNDING=150
pipeline_receipts.CONTROL_COMPLETE=49
semantic_runs=0
```

Coordinator outcome accounting was exactly:

```text
EVIDENCE_STORED_PENDING_GROUNDING=150
CONTROL_COMPLETE=49
QUARANTINED=0
```

Coverage retained 53 observed, eight inaccessible and four unsupported dispositions. Absence was
not interpreted as deletion.

## Artifacts

All private files are mode `0600`; the containing directory is outside Git.

| Artifact | SHA-256 |
| --- | --- |
| repository content-safe summary | `408b4c1572c82c46b53bf5fe9c100df587e0c6d998f21b79b8051e24a8e4457a` |
| qualifying live receipt | `a5a86df1de3405d9effc15cc234d9c8c2ea3823e5ee8421574b72966a77d4f0c` |
| credential-free replay receipt | `2eb2bd3c67935b23c29e29ded926e58d38252c81b8fe4d28864f2212b2b0c19d` |
| private capture/replay manifest | `8bcaeefdb8979bc78fdb434dde71fabd4a6fbb70f7c4686a9f48ac634db7d201` |

The three missing Discord topics were created non-destructively with `--if-not-exists`. Existing
PostgreSQL, Kafka and MinIO containers, volumes, prior rows and old artifacts were preserved.

## Scoped verification

```text
pytest tests/app/test_discord_v3_ingestion_capability.py \
  tests/connectors/test_discord_read_only_client.py \
  tests/connectors/test_discord_native_contracts.py \
  tests/connectors/test_discord_native_ingestion.py
37 passed

ruff check scripts/run_discord_native_coordinator_live_qualification.py \
  scripts/run_discord_native_live_qualification.py \
  src/fyralis/connectors/discord \
  tests/connectors/test_discord_read_only_client.py
passed

mypy --strict --follow-imports=silent \
  scripts/run_discord_native_coordinator_live_qualification.py \
  scripts/run_discord_native_live_qualification.py \
  src/fyralis/connectors/discord
passed
```

No schema, migration, compatibility path, alternate canonical writer or deployment activation was
added by the Discord lane. Shared capability/topic/coordinator changes were supplied by the
integration owner and were exercised without further modification here.

## Remaining qualification boundaries

- Live Gateway connection, dispatch continuity, session resume, invalid-session recovery and
  durable Gateway cursor persistence were not exercised.
- Provider rate/load behavior, permission narrowing/revocation and already-published visibility
  reconciliation were not sustained or fault-injected against the live installation.
- Complete provider history, attachment bytes, voice media and deletion truth are not claimed.
- Deployed worker supervision, production secrets, alerting and production operation remain open.
