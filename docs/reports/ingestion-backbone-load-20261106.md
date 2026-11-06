# Provider-free ingestion backbone load proof

Date: 2026-11-06. Scope: disposable local infrastructure; native Jira synthetic fixture input.

## Lifecycle inventory

Added: one opt-in executable integration test at `tests/e2e/test_ingestion_backbone.py`
and this versioned report. Modified runtime paths, contracts, schemas, migrations,
configuration, source acquisition, model/Think, deployment manifests: none. Superseded,
retired or deleted: none. Preserved: the existing sole canonical coordinator, all historical
receipts/migrations, source tests and the Slack/Notion trial. No compatibility path or
temporary feature flag is introduced; the environment variable only selects an integration test.
The integration owner updates shared current-position records to avoid parallel documentation edits.

## Executable gate

The test connects the production-facing S3 raw-object adapter, Kafka confirmed raw publication,
manual raw consumption, native Jira normalization, Kafka confirmed normalized publication,
manual canonical consumption and PostgreSQL Evidence coordinator. It generates 100 distinct
source records by default; `FYRALIS_BACKBONE_RECORDS` accepts 2 through 10000.

It deliberately raises after normalized publication but before raw offset commit, closes the
consumer and restarts the same group. It also raises after canonical PostgreSQL commit but before
normalized offset commit, then restarts that group. It checks exact source-custody replay,
duplicate raw capture, one Evidence/append command/route/grounding item per source record and
one durable normalized receipt per delivered Kafka position. Native empty-description control
and malformed raw input exercise the control completion and confirmed DLQ branches.

The content-free receipt contains deterministic semantic counts and a sorted stable-payload
digest. Run IDs, Kafka positions and timings are excluded so the same record population can be
compared across fresh runs. The database fixture creates a fresh migrated database and owns its
cleanup. Kafka and S3-compatible custody remain inspectable for the duration of the disposable
run. The test refuses nonempty Jira raw, normalized or control topics, making previous-run traffic
an explicit setup failure.

## Invocation

Start Kafka from the disposable stack, provide a pgvector-enabled PostgreSQL administrator and an
S3-compatible endpoint/bucket, and expose synthetic S3 credentials through the AWS SDK chain. The
current digest-pinned MinIO service in `deploy/local/ingestion/compose.yaml` could not be pulled on
the clean test host; this run supplied Moto at `FYRALIS_BACKBONE_S3_ENDPOINT` instead. Do not claim
a reproducible MinIO run until the open dependency TODO is closed. Then run:

```bash
FYRALIS_BACKBONE_INTEGRATION=1 \
FYRALIS_KAFKA_BOOTSTRAP_SERVERS=127.0.0.1:9092 \
FYRALIS_BACKBONE_RECEIPT=/tmp/fyralis-backbone-receipt.json \
python -m pytest tests/e2e/test_ingestion_backbone.py
```

Optional endpoint: `FYRALIS_BACKBONE_S3_ENDPOINT` (default `http://127.0.0.1:9000`);
bucket: `FYRALIS_LOCAL_RAW_BUCKET` (default `fyralis-v1-raw`). Enabling this test without
its services fails; ordinary test collection explicitly skips it.

## Proof status and limits

Implementation and changed-file Ruff checks pass. The focused native normalization/S3/Kafka
adapter selection passed 35 tests with four explicit integration skips. Ordinary invocation
collects and explicitly skips the service-dependent gate.

The first enabled infrastructure attempt failed during the existing PostgreSQL migration bundle,
before any Kafka publication: the disposable PostgreSQL 16 image did not contain the `vector`
extension (`vector.control` missing). The test fixture cleaned its owned database. The corrective
setup gate is a pgvector-enabled PostgreSQL image; no migration is weakened or skipped.

The next attempt reached exact S3 custody and 101 confirmed raw Kafka publications, then failed
because the initial test called a source-local normalizer directly and bypassed the existing
`StaticRawNormalizerRegistry` manifest-topic routing. Corrected the harness to resolve through
that application composition seam, preserving the native normalizer unchanged. The disposable
raw Jira topic was reset after recording the failure; S3 objects remained available for inspection
through the successful run and were later disposed with the test environment.

The corrected actual 100-record gate passed in 13.36 seconds, including migration/setup time.
It produced exactly 100 Evidence items, append commands, routes and grounding entries, with
102 durable normalized delivery receipts. Both commit-boundary restart checks, native control
completion, malformed raw DLQ and exact raw replay passed. The receipt is preserved under
`artifacts/ingestion-backbone-20261106/100-records.json`. The raw/normalized/control Jira topics
were then reset for the larger bounded run; the receipt was retained and the exact S3 custody
objects remained inspectable until the disposable environment was removed.

The larger 1000-record gate also passed, in 93.30 seconds including migration/setup time. It
produced exactly 1000 Evidence items, append commands, routes and grounding entries, 1002
durable normalized delivery receipts, 1003 committed raw deliveries (including duplicate,
control and malformed input), one completed control and one confirmed DLQ. All restart/replay
assertions passed again. Its content-free receipt is preserved under
`artifacts/ingestion-backbone-20261106/1000-records.json`. These elapsed times describe a
single sequential correctness harness, not production throughput or a concurrent benchmark.

Actual services: Apache Kafka in its pinned local container, PostgreSQL 16 with pgvector, and the
production S3 adapter against a local Moto S3-compatible server. This does not qualify MinIO,
cloud S3 durability or deployed object-storage failure recovery.

Subsequent local-stack repair replaced the unavailable MinIO configuration with official
digest-pinned RustFS 1.0.4. Fresh-pull/versioning, production-adapter custody, container replacement
and SIGKILL/restart proof now pass against RustFS, and Fireflies completed a real S3 + Kafka custody
round trip through those disposable services. This newer gate does not rewrite the historical Moto
backbone receipt and does not by itself rerun the 1,000-record Jira canonical sequence. See
`local-ingestion-object-store-20261106.md`.

After preserving the receipts and reports, the disposable Kafka container/volume, PostgreSQL
container/volume, Moto process and provider-mock processes were removed. The test data itself is
therefore intentionally not a retained recovery artifact; the content-free receipts and executable
deterministic seed/harness are the retained evidence.

## Complementary multi-source acquisition load

The disposable spammer was extended and seeded idempotently under run
`8634deeb-dedd-57ab-92f8-eed335cc40da`. This is deliberately a separate gate: unchanged native
clients exercise provider-shaped HTTP, pagination, exact raw custody and deterministic replay using
memory custody; they do not silently inherit the Jira backbone result.

| Source | Inventory | Normalized in gate | Pages/windows | Boundary |
| --- | ---: | ---: | ---: | --- |
| Gmail | 2,000 messages | 2,000 | 20 listing pages | complete selected mailbox corpus |
| Google Calendar | 2,000 events | 2,000 | 20 event pages | complete selected calendar corpus |
| Google Drive | 2,000 files | 25 | 24 root pages | complete inventory; bounded hydration |
| Fireflies | 268 transcripts | 268 | 6 discovery pages | complete selected mock workspace |
| Grafana | 741 annotations | 741 unique | 516 scoped windows | overlapping windows de-duplicated by ID |
| HiBob | 131 employees | 131 | 4 raw pages | selected-profile surface only |
| Ashby | 132 jobs | 132 | 2 data pages plus terminal read | jobs surface only |

The five configurable-source result is preserved in
`artifacts/ingestion-backbone-20261106/native-configurable-sources.json`; HiBob/Ashby details are in
`native-bounded-spammer-load-20261106.md`. The spammer's complete suite passed **687 tests**. These
results qualify source contracts and paging at bounded scale, not canonical Evidence, deployed
recovery, real provider quotas, webhooks, model quality or Think.

This is a single-source transport/custody/canonical proof with synthetic provider-shaped input.
It does not prove seventeen-source provider coverage, source acquisition cursors, provider
HTTP/network faults, machine/container failure, grounding, authorization readiness, model
quality, Think execution, production operation or performance under concurrent workers.
Authority is a trusted synthetic fixture supplied through the existing capability registry;
persisted installation/authority reload and revocation stores are not qualified by this gate.
The deliberate exceptions exercise the exact durable-side-effect/offset boundary but are not
an operating-system process kill. The DLQ branch proves confirmed Kafka publication and raw
offset completion; no downstream DLQ operator/redrive is claimed.
