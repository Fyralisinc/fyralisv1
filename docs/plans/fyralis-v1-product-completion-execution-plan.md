# Fyralis V1 product-completion execution plan

- **Date:** 2026-09-27
- **Status:** accepted by the requesting project/change owner on 2026-09-27; implementation and
  every external/activation gate remain boundary-specific
- **Scope:** finish the customer-operated V1 product described in
  [`../architecture/fyralis-v1-ingestion-and-model-architecture.md`](../architecture/fyralis-v1-ingestion-and-model-architecture.md)
- **Initial reference-source wave:** Jira Cloud, GitHub Cloud, Slack, and Notion
- **V1 source scope:** the reference wave plus multiple separately selected and certified source
  families added after the shared backbone and before final full-system qualification
- **Authorization:** this document does not itself authorize production access, credentials, model
  egress, deployment, source/route activation, or Think

This plan replaces phase-history as the day-to-day implementation sequence. It does not weaken the
accepted contracts, security gates, or definitions of done in the
[production-readiness plan](fyralis-v1-ingestion-production-readiness-plan.md). Work proceeds one
small PR boundary at a time, tests first, with one local commit per boundary.

## 1. Completion objective

V1 is complete when one customer-operated release can:

```text
connect Jira + GitHub + Slack + Notion + the selected additional V1 sources
  -> capture live changes and historical backfill concurrently
  -> preserve exact raw bytes in S3-compatible custody
  -> deliver recoverable references through Kafka-compatible transport
  -> normalize deterministically
  -> append one canonical Evidence history
  -> ground Objects and actors
  -> enforce current access and lifecycle state
  -> form durable Think batches
  -> retrieve Evidence, State, documents, and bounded code context
  -> update cited company State through trusted admission
  -> reconcile later corrections/revocations
  -> answer questions under current authority
```

The release must also be observable, recoverable, tenant-isolated, load-qualified, signed, and
disabled by default until an exact source scope is activated.

## 2. Fixed engineering principles

1. **One shared backbone.** Sources add provider edges; they do not add separate Evidence, Object,
   Think, or serving systems.
2. **Custody before acknowledgement.** Provider cursor, raw Kafka offset, and normalized Kafka
   offset each advance only after the next durable stage confirms a recoverable outcome.
3. **At-least-once transport, exactly-once canonical effect.** Kafka may redeliver. Deterministic
   identities, receipts, PostgreSQL constraints, and compare-and-set heads prevent duplicate
   canonical effects.
4. **No model in the ingestion transaction.** Capture, normalization, Evidence, grounding, access,
   and readiness do not wait for an LLM.
5. **Current authorization is mandatory.** Immutable Evidence is not permission to retrieve, prompt,
   claim, or answer with it forever.
6. **Lexical first, vectors later.** Exact/lexical Retrieval becomes usable immediately; embeddings
   are asynchronous, rebuildable enrichment.
7. **One release, separate roles.** Components share a versioned artifact but run with independent
   identities, resources, queues, and kill switches.
8. **Donor code is reference-only.** No `fyraliscore` import, submodule, runtime service, schema,
   Observation writer, or compatibility lane enters V1.
9. **Provider qualification is capability-specific.** “Slack public channels passed” does not mean
   private channels, DMs, files, or deletes passed.
10. **Implementation is not activation.** A green local/provider-free phase leaves runtime switches
    off until its external gate is separately approved.

## 3. Current baseline

### Already present and preserved

- strict `NormalizedEnvelopeV1`, canonical wire bytes, stable `EvidenceCandidate` bytes, trusted
  command derivation, authority assertions, and immutable fixtures;
- PostgreSQL Evidence Ledger with source revision/head/conflict semantics and semantic routes;
- durable `EVIDENCE_STORED_PENDING_GROUNDING` coordinator contracts and PostgreSQL proof;
- Object Registry, exact source references, aliases, actor/entity grounding primitives, correction,
  and merge lineage;
- guarded `source_ingestion_v1` routes and current `READY_FOR_THINK` claim checks;
- existing fixed-count assimilation batching, Retrieval, Semantic Loop, trusted admission, State,
  reconciliation, Investigations, Scientific Learning, and answering;
- provider-free raw-custody and normalization ports with deterministic memory fakes;
- real S3-compatible raw-object and Kafka-compatible confirmed-delivery adapters;
- PostgreSQL installation/resource generations, live/backfill leases, rate-limit/pause state,
  cursor compare-and-set, operator reset audit and recoverable cursor-last raw-capture attempts;
- trial/live-test clients and normalizers for Jira, GitHub, Slack, and Notion;
- GitHub work Evidence plus exact code snapshots, CocoIndex chunks, minimal graph, PR overlays,
  lexical V2 Search, and optional complete-only vectors;
- fail-closed release/image/chart/migration/recovery contracts and seven disabled runtime roles.

### Missing shared product capabilities

- runnable provider acquisition roles and source-specific adoption of the durable control plane;
- durable Kafka normalization offsets and operated redrive receipts;
- runnable raw-normalizer and normalized-consumer processes;
- source-neutral adapter/normalizer registration in deployed composition;
- complete durable grounding/redrive and current authorization overlays;
- RLS and production-shaped cross-tenant denial;
- deployed signal/code index job ownership;
- production telemetry, load, restore, rollout, and recovery qualification;
- managed source onboarding and secret-manager integration.

### Missing source qualification

- Jira moves, deletes, Project removal, full history/rate/access behavior;
- GitHub deployed scheduling/webhooks, Repository access reconciliation, and company-scale indexing;
- Slack edits, deletes, files, membership changes, and separate public/private/DM certification;
- Notion block/page moves, removal, inherited access, stable section revisions, and reconciliation.

## 4. Donor repository audit and reuse policy

The read-only donor is `/home/sarthak/fyralis_with_spammer/fyraliscore`. It contains useful
production-shaped Kafka/S3 work, but its canonical model is Observation-based and incompatible with
V1 Evidence semantics.

This audit used donor code commit `04e1d466f9e378bf7c882840fcdc8d8b53651384`. Uncommitted donor
documentation/report files were not treated as implementation evidence and will not be modified.

### 4.1 Reference or selectively adapt

| Donor area | Useful part | V1 treatment |
| --- | --- | --- |
| `services/ingest/ingestion/raw_tier/s3.py` | conditional `If-None-Match` writes, idempotent 412 handling, verified reads, retention tags | Reimplement behind V1 `RawObjectStore`; retain SHA-256 V1 receipt/key contracts and verify existing-object metadata/bytes |
| `services/ingest/ingestion/kafka/producer.py` | idempotence, `acks=all`, bounded in-flight requests, zstd, shutdown telemetry | Adapt client lifecycle, but return only after delivery callback/broker metadata; local enqueue is not a custody receipt |
| `services/ingest/ingestion/kafka/topics.py` | one source catalog, auto-create disabled, source-isolated lanes/groups | Recreate from V1 static capability registry; provision only V1 raw/normalized/control/DLQ topics |
| `services/ingest/ingestion/normalizer/worker.py` | DB-free normalizer, manual commits, source isolation, bounded cross-tenant concurrency, health surface | Rebuild around V1 strict envelopes and contiguous per-partition acknowledgement; DLQ publication must be confirmed, never best-effort |
| donor worker tests | source isolation, rebalance, shutdown, concurrency, S3 idempotency, poison/retry scenarios | Port the scenarios and expectations, not donor imports or Observation outcomes |
| donor Compose/MinIO/Kafka setup | explicit topics, auto-create off, restartable local storage | Use as the provider-free reference environment after pinning immutable images and disposable volumes |
| donor connector/fetcher code | provider pagination/auth/rate-limit lessons | Review per source; reuse only algorithms proven compatible with the current V1 client and capability row |

Any copied implementation fragment requires a per-file provenance note and a V1-owned test that
expresses the V1 contract. Prefer rewriting small infrastructure adapters over copying coupled files.

### 4.2 Do not port

- `Observation`, `ObservationDraft`, `observations`, or the Observation writer;
- donor normalized envelopes, source authority, tenant context, IDs, revision logic, or handler
  registry;
- donor Think triggers, ingestion batching, embedding/summarization topics, or LLM summary path;
- inline/shadow dual-write flags and compatibility writers;
- best-effort DLQ behavior that commits an input without a confirmed recoverable outcome;
- `produce()` success defined as acceptance into the producer's local queue;
- per-tenant Kafka keys that serialize an entire large tenant unnecessarily;
- donor actor/entity resolution as canonical V1 identity authority;
- donor schemas, migrations, services, package dependencies, or runtime imports;
- a source manifest treated as proof that a provider is production-qualified.

### 4.3 Recommended local and protocol baseline

- local Kafka reference: single-node Apache Kafka in KRaft mode, auto-create disabled, disposable
  volume, explicit topic provisioning;
- local S3 reference: MinIO with versioning, encryption-compatible configuration, lifecycle tests,
  and a disposable volume;
- production protocol targets: Kafka-compatible broker and S3-compatible object storage, without
  hard-coding a cloud vendor into canonical contracts;
- initial client candidates: the donor-proven split of `confluent-kafka` for idempotent producers,
  `aiokafka` for manual-commit consumers, and `aioboto3` for S3;
- the first implementation boundary must qualify these exact dependencies against V1 receipt and
  shutdown semantics before later phases depend on them.

## 5. Dependency order and parallel workstreams

```text
P0 execution baseline
        |
        v
P1 local infrastructure + real transport/storage adapters
        |
        +-----------------------------+
        v                             v
P2 durable acquisition/cursors    source parity fixtures
        |                             |
        v                             |
P3 raw normalization runtime <--------+
        |
        v
P4 normalized consumer + Evidence custody
        |
        v
P5 grounding + authorization + RLS
        |
        +-----------------------------+
        v                             v
P6 derived-index workers          P7 reference-source promotion
        |                             |
        +---------------+-------------+
                        v
P7E additional V1 source promotion
                        |
                        v
P7F Object-resolution hardening
                        |
                        v
P8 full-system reliability, load, release, recovery
                        |
                        v
P9 shadow -> canary -> scoped activation
```

Provider fixture work, index-worker work, deployment checks, and observability can proceed in
parallel once their shared contract exists. Integration gates remain ordered.

### 5.1 Target package and file ownership

| Concern | Target location |
| --- | --- |
| S3/Kafka protocols, receipts, and low-level adapters | `src/fyralis/connectors/runtime/` |
| Provider clients and deterministic normalizers | `src/fyralis/connectors/<source>/` |
| Wire/candidate/command contracts and pure Evidence adapters | `src/fyralis/ingestion/` |
| Static capability registry, worker loops, Postgres control repositories, and multi-package composition | `src/fyralis/app/` |
| Canonical Evidence/Object/State behavior | existing owning packages; extend only where an accepted contract requires it |
| Connector/install/cursor/grounding/access schema | `migrations/connector_runtime/` and `migrations/ingestion/` |
| Embedding/code-index generation schema | existing `migrations/retrieval/` family |
| Role commands, settings, and release binding | existing `src/fyralis/app/`, `deploy/helm/fyralis/`, and release contracts |
| Tests | corresponding `tests/connectors/`, `tests/ingestion/`, `tests/app/`, `tests/deployment/`, `tests/e2e/`, and source fixture directories |

`connectors` does not write canonical Evidence. `ingestion` does not import provider SDKs,
PostgreSQL, Object, Retrieval, workflow, or model packages. `app` owns cross-package assembly.

## 6. Phase P0 — Freeze the execution baseline

### Deliverables

- record approval of this plan, the four-source reference wave, and the requirement to add multiple
  selected source families before final V1 qualification;
- approve Kafka/MinIO as the local reference products and the donor client combination as the C1
  qualification candidate; C1 pins the exact images and dependency versions before use;
- inventory every current producer/consumer of trial custody, direct imports, readiness, and code
  indexing;
- define removal gates for trial file custody, trial vaults, direct canonical importers, and dormant
  donor-shaped compatibility paths;
- reconcile the governing production-readiness plan with the post-GitHub current state;
- specify topic names, consumer-group names, partition keys, object-key contract, retention classes,
  and deployment role ownership before code consumes them.

### Recommended topology

```text
fyralis.v1.raw.<source>
fyralis.v1.normalized.<source>
fyralis.v1.control.<source>
fyralis.v1.dlq.<source>
```

Raw keys preserve order/fairness by trusted tenant + source instance + resource shard, not tenant
alone. Normalized keys use stable source-item identity where available. Source topics isolate rate
limits and poison records while the static registry prevents topic drift.

### Exit gate

Documentation, contract snapshots, architecture checks, donor-import guard, and a lifecycle
inventory pass. No runtime dependency or behavior changes in P0.

## 7. Phase P1 — Qualify real Kafka/S3 adapters and local infrastructure

### P1A: dependency and configuration contracts

- add optional/runtime dependencies only after tests define broker acknowledgements, S3 conditional
  writes, timeouts, TLS/SASL/IAM configuration, and safe diagnostics;
- reject embedded credentials and plaintext production configurations;
- add immutable local Kafka/MinIO image pins, explicit topics/buckets, health checks, and disposable
  volumes;
- keep every application role disabled by default.

C1 selected Apache Kafka 4.0.2, MinIO `RELEASE.2025-09-07T16-13-09Z`, and MinIO Client
`RELEASE.2025-08-13T08-35-41Z`, each by immutable image digest, for disposable local qualification
only. It initially selected the donor's `aioboto3` candidate; C2 rejected that unused asynchronous
client because the accepted custody port is synchronous and replaced it with direct
`boto3==1.40.61`. C3 then removed the unused asynchronous `aiokafka` candidate and retained
`confluent-kafka==2.14.2` for both sides of the accepted synchronous broker boundary. The unused
`cramjam` candidate was also removed because native librdkafka zstd compression passed the real
broker path without it. C1 selection proved installability and local infrastructure startup; the
C3 result below owns Kafka adapter semantics.

### P1B: S3 adapter

- implement V1 `RawObjectStore` over S3-compatible storage;
- perform conditional immutable writes and verify existing objects on duplicate;
- preserve V1 SHA-256 digest, content length, encryption/retention metadata, and tenant-safe key
  construction;
- support verified bounded reads and typed missing/integrity failures;
- never log object bodies, credentials, presigned URLs, or sensitive object keys.

C2 implements this port with synchronous `boto3`, matching the existing synchronous custody
transaction without an event-loop bridge or duplicate async contract. Credentials remain solely in
the SDK credential chain. Exact create/replay/collision/read behavior passed against the pinned
MinIO image before and after a storage-service restart; this is provider-free S3-API evidence, not
cloud-provider or production-storage qualification.

### P1C: Kafka producer and consumer adapters

- broker-confirmed publish returns topic, partition, offset, key, and message digest;
- producer delivery callback/future—not local enqueue—completes `publish_confirmed`;
- manual consumer commits and explicit offset receipts;
- bounded retries, delivery/flush deadlines, graceful shutdown, rebalance handling, TLS/SASL hooks,
  quotas, and content-free metrics;
- auto-topic creation disabled; topic manifests and registry must match exactly.

C3 implements one synchronous `confluent-kafka` adapter family behind the existing raw and
normalization broker ports. A publish completes only from the delivery callback and returns the
broker topic/partition/offset plus the locally verified key and content digest. The consumer has
auto-commit and auto-offset-store disabled, accepts only exact raw-stage manifest topics, tracks
delivered offsets per assigned partition, and synchronously commits only the oldest matching
processed receipt. Cooperative rebalances use incremental assign/unassign and revoke uncommitted
local deliveries. Configuration keeps SASL passwords out of the immutable public contract, restricts
explicit plaintext opt-in to loopback, and bounds message size and every publish/poll/admin/shutdown
wait. Content-free immutable metric snapshots expose only operation/failure/rebalance/pending
counts. The provisioner creates the exact sixteen source/stage topics and fails on name, partition
or replication drift. A pinned disposable Kafka run passed raw and normalized publication, manual
consumption and commit, broker-outage deadlines, and the same sequence after broker restart. This
remains provider-free local evidence; no worker, source, cursor, S3 composition or production
broker is activated.

### Required tests

- S3 create, duplicate, collision, corruption, missing object, timeout, permissions, and restart;
- Kafka delivery success/failure, duplicate key/different content, broker outage, restart, rebalance,
  poison message, shutdown with in-flight work, and offset non-advancement;
- tenant/source topic isolation and no secret/content telemetry;
- disposable real Kafka/MinIO integration, not mocks alone.

### Exit gate

The existing provider-free custody suite passes unchanged against memory fakes and the same contract
passes against disposable Kafka/MinIO. No provider client or Think worker is activated.

## 8. Phase P2 — Durable installations, leases, capture, and cursors

### Deliverables

- PostgreSQL installation/resource/generation registry with secret references only;
- lease ownership and fencing for one installation/resource/generation cursor owner;
- separate live and historical ranges with live priority and bounded provider concurrency;
- raw-custody receipt plus cursor compare-and-set in a recoverable state machine;
- capture retry that reuses identity without duplicating raw objects or messages;
- pause/resume, rate-limit state, cursor inspection/reset under explicit operator authority, and
  installation-generation fencing.

### Failure matrix

Test crashes/failures:

1. before S3 write;
2. after S3 but before Kafka;
3. after Kafka delivery but before receipt persistence;
4. after receipt but before cursor advance;
5. during lease loss or installation rotation;
6. with overlapping live/backfill pages;
7. after provider 429/5xx/timeouts;
8. with one large tenant and another small tenant competing.

### Exit gate

Every accepted provider page is recoverable from S3/Kafka before its cursor advances. Live work
meets the local latency target during synthetic backfill. No normalization or Evidence claim yet.

C4 implements the source-neutral durable core. PostgreSQL stores current installation authority,
generation-fenced live/backfill resources, hashed lease tokens, bounded ownership, pause/rate-limit
state, cursor versions, operator reset audit and a three-state raw-capture attempt. The coordinator
prepares one deterministic capture identity, obtains immutable S3 plus broker-confirmed Kafka
custody, durably records the receipt, and only then advances the provider cursor by compare-and-set.
Retry resumes at the first unfinished state; after a durable receipt it performs no external write.
A crash after broker acknowledgement but before PostgreSQL receipt persistence can still cause a
physical Kafka redelivery because Kafka and PostgreSQL are not one transaction. The stable capture
key and downstream idempotency own that at-least-once boundary; C4 does not claim cross-system
exactly-once delivery.

Memory Jira acquisition state remains a provider-free test helper until Jira adopts this repository
in C12. The existing direct document-to-Evidence connector remains a compatibility path until C6
parity and a complete producer/consumer audit. C4 adds no provider poller, runnable worker,
normalizer, canonical Evidence write, grounding, access overlay or Think behavior.

## 9. Phase P3 — Runnable normalization, DLQ, and redrive

### Deliverables

- runnable `raw-normalizer` composition using the existing DB-free normalizer port;
- static source normalizer registry in `fyralis.app`;
- strict raw-message decoding, S3 digest/length verification, deterministic source normalization,
  and strict `NormalizedEnvelopeV1` emission;
- explicit control outcomes for access/lifecycle records;
- metadata-only DLQ with exact raw recovery pointer, typed reason, attempt generation, and redrive
  state;
- per-partition contiguous offset tracking so concurrency never skips an unfinished earlier offset;
- confirmed all-output publication before raw offset commit.

### Required tests

- malformed raw message, missing/corrupt object, unknown version/field, unsupported source/resource,
  output collision, partial multi-output publish, DLQ publish failure, redrive, rebalance, and crash at
  every publication boundary;
- byte-identical normalized replay across process restarts;
- Unicode, timezone, ordering, large document, high message count, and mixed-source fairness;
- architecture test proving the normalizer has no Evidence/PostgreSQL/Object/Think import.

### Exit gate

For every raw offset, all normalized/control outputs or one recoverable DLQ are broker-confirmed
before commit. A failed DLQ publish leaves the input uncommitted.

C5 implements the provider-free executable core without adding a database to the normalizer. A
closed application registry selects a source normalizer from the exact raw topic and ingress kind,
routes its outputs onto the static C3 topic catalog, and rejects unregistered source/resource rows
to that source's DLQ. The worker verifies raw wire bytes and S3 bytes, strictly decodes and
re-serializes every normalized envelope before publish, waits for every broker receipt, and then
uses the C3 consumer's digest-bound contiguous commit. It performs no canonical Evidence write.

The versioned DLQ contains only the Kafka recovery coordinate, raw message digest, optional exact
raw-object key/digest, typed reason, attempt generation and parked state. A redrive is fenced by the
prior generation and exact delivery identity, bounded by the caller's generation ceiling, never
recommits the already-safe raw offset, and publishes a deterministic control-topic audit after the
retried outcome. An audit failure fails the redrive and is idempotently retryable. PostgreSQL
normalization state is deliberately absent: Kafka owns durable input/output position, S3 owns raw
bytes, and C6 owns canonical custody.

The executable class remains an injected provider-free composition rather than an activated Helm
role. Source authority/configuration binding and deployed process configuration are required before
activation and remain disabled. The old `raw.synthetic.v1` Jira fixture mapping is preserved only
for the pre-C3 normalization regression; exact manifest topics are mandatory in the C5 registry and
the compatibility branch is removed when Jira moves to its governed C12 path.

## 10. Phase P4 — Source-neutral normalized consumer and Evidence custody

Local/provider-free status: complete at C6. The registry and worker remain injected application
composition, not an activated deployment. Provider authority stores and registrations are adopted
source by source in C12–C17; production isolation and transport qualification remain C9/C19.

### Deliverables

- static capability registry binding source/resource row to trusted installation policy, descriptor,
  pure adapter, and normalizer version;
- runnable normalized consumer inside `evidence-coordinator`;
- trusted authority reload, adapter dispatch, command derivation, Evidence append, guarded route,
  pending-grounding work, delivery lineage, and custody receipt;
- normalized offset commit only after a durable terminal custody outcome;
- duplicate resume, crash repair, conflict quarantine, and multi-delivery lineage;
- control-record application without fabricating Evidence.

### Required tests

- authority forgery, stale installation generation, raw volatility, command collision,
  same-revision/different-content, duplicate with a new Kafka location, concurrent duplicate,
  descriptor mismatch, partial transaction crash, receipt repair, and offset replay;
- initial/head-advance/non-head/gap/conflict revision matrix;
- source adapter cannot reserve or overwrite trusted attributes;
- no route becomes claimable in P4.

### Exit gate

Normalized Kafka can acknowledge `EVIDENCE_STORED_PENDING_GROUNDING`, `NO_ROUTE_COMPLETE`, a
completed control outcome, or `QUARANTINED` only after its durable V1 receipt exists. Think claims
remain zero.

## 11. Phase P5 — Grounding, current authorization, and tenant isolation

### P5A: test-sufficient durable grounding and repair

- persist typed primary Object claims, actor references, literal mentions, policy versions, and
  attempts;
- exact source-reference resolution remains the initial operational baseline; ambiguity and unknown
  references remain explicit and fail closed;
- primary miss parks, actor/mention policy behaves as specified, and no LLM chooses identity;
- durable correction/redrive and bounded batch database operations;
- replace the sequential trial grounding bottleneck with measured bounded concurrency/bulk access.

Local/provider-free status: complete at C7. One source-neutral worker bulk-claims leased work with
`SKIP LOCKED`, pins one Object Registry version, resolves the required typed primary reference and
optional source actor reference exactly, records versioned literal-span decisions through the
existing Object Registry, and advances only to `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`.
Missing primary references park; malformed authority/claim pairings quarantine; incidental actor or
literal misses remain durable without being guessed. Operator redrive is audited. A disposable
PostgreSQL gate drains 128 routed Evidence items in four bounded 32-item batches with eight local
workers inside a 30-second worker-time ceiling. This is a test-sufficient local target, not a
production SLO or representative company-scale qualification.

This phase deliberately adds no fuzzy identity, model-chosen identity, inferred cross-source person
merge, or new Object ontology. Those semantics are hardened only after the backbone and selected V1
sources complete their functional path, in P7F. This ordering does not weaken the fail-closed rule:
unresolved primary claims remain parked and cannot enter Think.

### P5B: current authorization and lifecycle

- append-only installation/resource/item/membership/access heads;
- operation handling for permission narrowing/revocation, issue move/delete, Project removal,
  Repository removal, Slack membership/message lifecycle, Notion move/removal/inherited access, and
  already-stored Evidence after access changes;
- one sole `READY_FOR_THINK` promotion path;
- revocation denial at Evidence read, Retrieval, prompt construction, route claim, final admission,
  code graph, vector results, and answer release;
- reconciliation scheduling for old derived State without making security wait for cleanup.

Local/provider-free status: complete at C8 for the shared source-neutral boundary. Append-only
installation, scope, item and primary lifecycle transitions maintain monotonic current heads under
per-head transaction locks. New source-ingestion Evidence receives a deny-by-default authorization
projection in the same transaction as its guarded outbox row; the migration also parks existing
guarded rows. Only the authorization coordinator can promote governed grounded work to
`READY_FOR_THINK`.
Every authority change immediately parks matching work, clears route readiness, denies already-
stored Evidence and invalidates the current route head. Both current Evidence reads and pinned
Retrieval visibility consult the same mutable source authorization overlay; the grounding worker
uses a separate arrival-only visibility function and gains no ordinary read authority. Final route
claim requires both the readiness decision and an authorized route head.

Provider-free PostgreSQL tests cover permission revocation and compartment narrowing, issue
delete/retract/move, Project removal, installation-generation change, same-version/different-content
conflict, concurrent authority versions, stored-Evidence denial and route-claim fencing. Jira,
GitHub, Slack and Notion loaders must still derive these transitions from provider truth in
C12–C16; C8 does not claim provider lifecycle compatibility. Global tenant RLS and production
identities remain C9.

The retained local GitHub trial grounder is the one explicit compatibility exception under
TODO-20260930-094. It uses arrival-only Evidence while grounding and mirrors its already-existing
trial readiness decision into the new denial projections so historical demos remain runnable. It is
not a provider or production authority and must be deleted when GitHub adopts the governed path in
C13.

### P5C: RLS and production identities

- tenant RLS on every canonical/workflow/derived relation;
- least-privilege grants for each role, Kafka ACL, S3 prefix policy, and network-policy contract;
- production-shaped cross-tenant denial at singular, batch, recovery, Search, code Retrieval, Think,
  and answer paths.

Local/provider-free status: complete at C9 for PostgreSQL query-bug containment. The final migration
component enables one fail-closed `USING`/`WITH CHECK` tenant policy on every current runtime table
that owns a `tenant_id`; missing session context sees no rows and cannot insert, while a mismatched
tenant cannot read, update or create another tenant's rows. A small session binder accepts only a
normalized tenant on an idle connection. The release gate enumerates every tenant table so a future
schema cannot silently omit RLS.

This is deliberately not a hostile-credential or production-identity claim. PostgreSQL process
roles can set their own custom session parameter, the migrator/table owner and administrator retain
their documented bypass, and backup/restore still uses an environment-owned path. BYOC pool reset,
cloud identity, Kafka ACL, S3 prefix, network, target-cluster and compromised-role isolation remain
C19/C20 external qualification. Runnable roles remain disabled.

### Exit gate

The complete operation/race/access matrix passes. Only current grounded and authorized routes are
claimable. No live company scope or Think is activated automatically.

## 12. Phase P6 — Operationalize derived Retrieval and code indexes

### P6A: signal Retrieval indexing

- durable queue/job identity for Evidence/Proposition embedding generations;
- selected model/transport digest, cutoff, checkpoints, cancellation, retry, complete-only
  activation, retention, rebuild, health, and lag;
- lexical/exact canonical Retrieval remains available throughout failure.

Local/provider-free status: complete at C10 for lifecycle mechanics. A forward Retrieval migration
freezes each generation's Evidence and semantic cutoffs, retires ambiguous pre-C10 in-progress
generations on upgrade, and adds tenant-scoped jobs, attempts and audited cancel/retry controls. The
worker claims under bounded renewable leases, persists each validated embedding batch through the
existing projection, resumes missing rows after failure/cancellation, activates only complete
generations and prevents a late older cutoff from replacing a newer active generation. Health
reports content-free backlog and active-cutoff lag. Explicit rebuild pins the active generation it
will replace; ordinary exact/lexical Retrieval remains the fallback whenever no active generation
covers a snapshot.

No embedding provider/model, egress policy, deployed worker, automatic schedule or destructive
retention interval is selected. Old replayable derived generations are inspection-only retention
candidates until the C19/C20 operational policy is approved. This boundary makes no semantic-
quality, accelerator-capacity or production-activation claim and does not affect Think readiness.

### P6B: GitHub code indexing

- durable queue/job identity for Repository/default/PR generations;
- exact snapshot custody, bounded scratch, CocoIndex lifecycle, lexical publication, PR overlay
  registration/retirement, optional embedding checkpoints, and complete hybrid promotion;
- Repository access reconciliation, code-only zero-work refresh, cancellation, retry, and resource
  ceilings;
- previous authorized graph remains active until a complete replacement exists.

Local/provider-free status: complete at C11 for the durable default/PR-head generation owner and
atomic graph publication. Exact generation identity, opaque custody key/digest, queue state,
attempts, audited cancel/retry controls, fixed inventory ceilings and the head observed at enqueue
are persisted in PostgreSQL. Workers use bounded renewable leases, can reclaim an expired attempt,
resolve custody only after claim, re-read installation/Repository authority throughout the build,
and publish only from the still-owned attempt. Repository revocation reconciles the existing head
to invisible. A late default build whose expected head changed terminalizes as `SUPERSEDED`; it
cannot move the Repository pointer backward. PR-head generations retain the existing ready-only
and overlay-registration semantics.

The previous authorized graph stays visible across queued, failed and cancelled replacements.
Existing CocoIndex blob analysis and optional embedding caches remain resumable derived data; the
worker neither changes chunk/search semantics nor enables SCIP/LSP. The custody resolver is an
injected boundary: C13 must bind it to governed canonical S3 custody and provider transition
loaders. No deployed role, provider read, model/Think call, automatic scheduler, destructive cache
retention or production resource claim is enabled here; those remain C13 and C19/C20 gates.

### Exit gate

Both job classes survive kill/restart, expose content-free progress, enforce current access, and can
rebuild from canonical custody. Code and signal embeddings cannot block Evidence or Think readiness.

## 13. Phase P7 — Promote the four reference-source families

Each source first passes sanitized/mock qualification through the complete real Kafka/MinIO path,
then a consenting live-provider shadow with Think off, then its own bounded canary.

### P7A: Jira reference row

- issue descriptions and comments in allowlisted Projects;
- pagination, overlapping poll/backfill, cursor restart, rate limit, revision, comment actor/null
  author, issue move, delete ambiguity/confirmation, Project removal, access narrowing, and
  installation generation;
- repeat the 11,301-record shape with concurrent/bulk grounding and declared lag/resource targets.

Jira proves the shared structured-source path first; it does not receive a Jira-specific
coordinator.

### P7B: GitHub work and code

- move existing GitHub App, work Evidence, incremental refresh, code-only refresh, default graph,
  PR overlays, and V2 Search onto the governed transport/index roles;
- multi-Repository fairness, 100+ pagination, revisions/closure, Repository access removal/restore,
  webhook/poll overlap, default commit advance, overlay retirement, and large-Repository recovery;
- qualify lexical baseline first; vectors remain optional until the selected runtime meets its gate.

Local/provider-free delivery is split without weakening the C13 gate. C13A moves GitHub work pages
onto the shared PostgreSQL lease/cursor, timestamped raw-custody V3 and raw-normalizer path. It
retains historical V2 reads but no current V2 writes. It bootstraps a
deterministic per-Repository open/closed/comment inventory plus an all-state live refresh, discovers pull-review resources only
from already-custodied work pages, yields between pages and newly discovered children for
multi-Repository fairness, and preserves the historical trial codec. Its typed installation
authority is stored without provider credentials, derives exact per-Repository compartments and
admits current V3 work through the closed raw-normalizer/Evidence capability to durable pending
grounding. Provider-free composed-role qualification deliberately fails raw and normalized offset
acknowledgement after their recoverable effects, then proves restart produces neither duplicate
normalized records nor duplicate Evidence and always closes owned resources. C13B binds immutable default
and PR-head snapshots to canonical S3 custody and the C11 durable code-index owner. C13B2 then
binds current Repository authority, refresh/removal/restore, complete open-PR inventory and overlay
retirement. None of these sub-boundaries enables a deployed
worker, provider credential, model call or Think route.

### P7C: Slack

Promote capability rows in order:

1. public channels and threads;
2. edits, deletes, and files;
3. private channels;
4. direct/group messages.

Test history/live overlap, thread ordering, membership changes, bot/user visibility, file access,
retention/deletion, rate limits, workspace disconnect, actor mapping, and current revocation.

Local/provider-free delivery is split without weakening C14. C14A moves only bounded public-channel
history and discovered threads onto the shared PostgreSQL lease/cursor and raw-custody V2 path,
ending the approved historical window as a one-time backfill. C14B1 adds identity-bound incremental
public-channel windows and exact-byte signed edit/delete callbacks through the same custody and
normalization boundary. C14B2a adds the trusted public-channel adapter, pending-grounding custody
and exact channel/actor grounding without route release. C14B2b1 projects verified snapshots and
explicit lifecycle/current-authority changes into the shared sole READY writer, including
fail-closed deletion, access narrowing, channel removal, workspace disconnect and installation
generation changes. C14B2b2a gives poll and signed-event inputs one accepted normalizer identity,
deduplicates their canonical overlap and makes a newer explicit lifecycle fact dominate a stale
snapshot. C14B2b2b captures bounded public-message file bytes as restartable resources and promotes
safe UTF-8 text through the same channel-grounded path. C14B2b2c1 records the representative local
load split: 11,301-message normalization is deterministic and fast, but the initial 512-message
fully durable path is non-green because sequential database transitions dominate. C14B2b2c2a
separates shared authority reconciliation from atomic item projection and passes the fixed local
durable gate. C14B2b2c2b earns deterministic complete window inventories only after all selected
channel, discovered thread and discovered file resources are terminal. C14-live then
qualifies actual Slack scopes, retention, membership, rate limits and provider behavior with Think
off. C15-local admits only explicitly selected private channels and direct/group messages under a
human-user binding and nonempty per-conversation compartments; C15-live retains actual OAuth,
membership, event and multi-user behavior.

### P7D: Notion

- pages/databases and complete block pagination;
- deterministic stable sectioning, parent topology, large documents, attachments, moves, section
  boundary changes, block/page deletion, workspace disconnect, and inherited sharing;
- document-affine reconciliation and citation stability across revisions.

C16 is split without weakening that row. C16A-local moves only explicitly selected page metadata
and recursively discovered block-child pages onto the shared PostgreSQL lease/cursor and raw-custody
V2 path. It revalidates the exact workspace and current selected-page authority, registers nested
children before cursor advancement, and treats 403/404 only as unknown access-or-existence.
C16B-local issues one complete page inventory only when verified raw-stream order places every terminal
block chain between byte-equivalent opening/closing metadata at the same source revision. C16C then
owns stable sections, trusted adaptation, exact grounding and current authorization. C16C-local is
complete at that provider-free boundary: an accepted inventory is reverified, adapted into the
existing canonical document architecture, split deterministically, stored as section Evidence and
bound exactly to one Notion-page Document Object. Arrival access comes only from selected-page
authority and current visibility comes only from an explicit trusted document entitlement. The
projection does not release its pending document route or activate Think. Later C16 boundaries own
attachments, databases, moves/deletes, inherited sharing, reconciliation, load and live-provider
qualification. Raw descendant custody alone is not a complete Notion document or deletion proof.
C16D1-local qualifies the canonical path on one deterministic 5,000-block/50-page document. Its
Notion-only normalization policy uses native-ID anchors plus a bounded 64-block fallback, retaining
the existing 8,000-character hard ceiling. This prevents one edited paragraph from cascading across
later sections while leaving the provider-neutral V1 policy digest and behavior unchanged. Later
C16 boundaries still own representative company scale and provider behavior. C16D2a-local treats a
provider-hosted file block as a stable block-ID child resource: it refreshes metadata immediately
before a bounded authenticated same-origin download, custodies exact bytes, and binds them into a
separate attachment inventory inside the document revision fence. Only deterministic UTF-8 files
with an explicit text extension enter document sections; binary bytes remain custodied with a typed
non-promoted disposition. Temporary download URLs never enter canonical Evidence identity. External
URLs, Notion file-upload retrieval, non-file media, databases and live CDN origins remain later gates.
C16D2b1-local accepts deletion only from a delivered selected-page metadata response that explicitly
sets `archived` or `in_trash`. It requires the exact predecessor revision, projects a zero-section
document tombstone plus unavailable entitlement, and thereby deactivates the current manifest and
stored section visibility without requiring a content-reading principal. Access errors, inventory
absence and active metadata cannot enter this path. Move/restore/removal and inherited access remain
later provider-specific gates.
C16D2b2-local compares two trusted authority generations without consulting content or provider
absence. Installation disable/generation replacement and selected-page removal revoke every affected
known document; a compartment change parks old Evidence whenever the new policy is not a broadening
under which the old Evidence is already stricter. This writes unavailable entitlement heads rather
than document tombstones, so scope/configuration removal never masquerades as source deletion.
C16D2b3-local proves restoration without a permissive lifecycle shortcut: after an explicit
tombstone, only a later complete active document adaptation with the exact tombstone predecessor and
newer entitlement can reactivate the manifest. It reuses the stable page Object and publishes only
the newly active sections.
C16D2c1-local adds the current multi-source database read boundary without changing the historical
selected-page contract. A separate trusted data-source authority is pinned exactly to Notion API
`2025-09-03`; bounded `data_sources/{id}/query` pages and every discovered row's recursive block
children use the shared lease/cursor and raw-custody V2 worker. Query rows must identify the selected
data source, and workspace plus authority are rechecked around every read. This is raw acquisition
only: row inventory, canonical document projection, relation/property expansion and lifecycle
reconciliation remain later C16D2c boundaries.
C16D2c2a-local earns two separate completeness facts. A terminal, ordered query chain inventories
the row IDs returned by one captured data-source cycle without treating later absence as deletion.
Each row then requires all query pages to precede its complete recursive block chains and a later
byte-equivalent row metadata read at the same revision. Exact delivery partition/order, authority,
topology and raw digests are sealed into separate data-source and row inventories. C16D2c2b still
owns deterministic property rendering and canonical projection.
C16D2c2b-local projects an accepted row through the existing document architecture. The title,
supported scalar/people/date/select properties and recursive blocks become deterministic native
blocks; files, relations, rollups, formulas and unknown property families fail closed rather than
being silently incomplete. The stable Notion page ID is the Document Object reference, selected
data-source authority supplies access, current entitlement supplies visibility and exact custody
digests remain on receipts rather than canonical Evidence identity. The ordinary pending route is
not released and Think remains disabled.
C16D2c3a-local admits row deletion only from a delivery-bound metadata response for a currently
selected data source that explicitly reports `archived` or `in_trash`. It requires a newer
unavailable entitlement and exact predecessor, then reuses the restrictive document tombstone path
to hide stored row sections. Missing rows, query absence and 403/404 remain non-events.
C16D2f1/f2-local retain each row's trusted parent on its immutable document revision, select only
current heads for an affected data source and apply an unavailable entitlement after rechecking that
same parent under the document lock. Deselect, disable, installation-generation replacement and
restrictive compartment changes therefore hide already-stored rows without claiming deletion; a
row moved by a newer revision is not revoked from its old parent. Empty lineage is reported rather
than treated as proof of no historical rows. Pre-migration installations require authoritative
recapture or conservative fencing before this path can be activated.
C16D2g1-local schedules one separate non-paginated schema resource beside every selected data-source
query. The exact `data_sources/{id}` response is raw-custodied only after object, ID and properties
shape validation, and restart reuses the durable receipt without refetching. Because provider
permissions can omit related schema configuration, this custody is not dependency-completeness
proof and has no formula, relation, rollup, canonical Evidence, readiness or Think consumer.
C16D2g2-local discovers the documented paginated title/rich-text/people/relation/rollup property
families from each query row. It preserves returned URL-encoded IDs as-is, follows only opaque
cursors through the configured provider origin, and custodies every bounded response page. The
current two-lease worker does not prove descendants finish before a concurrent closing metadata read.
No property bytes enter canonical Evidence until a later inventory proves or enforces schema,
delivery, revision and access completeness.
C16D2g3-local issues a separate immutable property inventory only when every paginated property
declared by the opening query row has one terminal same-partition chain delivered after the complete
query and before byte-equivalent closing metadata. Partial chains, extra resources and two-lease
closing races fail closed. Separately custodied schema has no provider revision token and is not
claimed contemporaneous; property values remain outside canonical Evidence.
C16D2g4-local replays that exact receipt into a guarded process-local view for the three
self-contained paginated families: title, rich-text and people. It removes only avatar URL transport
volatility and rejects relation/rollup semantics. The active canonical adapter remains unchanged so
this semantic proof does not create an accidental second Evidence architecture.
C16D2g5-local replaces the old query-array renderer rather than adding an optional second path.
Canonical row adaptation requires the guarded property capture, proves it matches the block/row
revision fence, renders only title/rich-text/people from complete pages and propagates the property
receipt. Complete query values remain byte-compatible; runtime composition remains a later gate.

### Exit gate per capability row

Provider truth comparison, deterministic replay, zero unexplained loss, access/revocation proof,
backlog recovery, declared lag/resource targets, Think-off shadow, rollback, and explicit owner
approval. Passing one row does not activate another.

### P7E: additional V1 source families

After the backbone and four reference families work through the governed path, select and promote
multiple additional source families before final full-system qualification. Google Drive, Gmail,
and Google Calendar are the recommended first candidates because they extend document, mail, and
time/co-ordination coverage without requiring a new backbone. The exact set remains a named owner
choice at this boundary; no candidate is silently treated as selected.

The owner selected Telegram as the next architecture candidate on 2026-10-29 after completing the
provider-free Calendar path, accepted TG0 and authorized TG1-local. The provider-free boundary now
defines disabled installation/account authority, a closed authorization/process protocol, exact
human-account binding and automatic bulk dialog discovery rather than bot-per-chat invitation. It
does not add or approve a TDLib dependency, stored session, provider access or canonical ingestion.
Current Telegram API/content terms also make legal/provider-terms review and exact consent evidence
a hard prerequisite for any live Telegram-to-Think route. The complete proposed gate sequence is in
[`fyralis-v1-telegram-ingestion-plan.md`](fyralis-v1-telegram-ingestion-plan.md).

GF0 now proposes Grafana as an additional operational source, pending project/change-owner review.
The portable core separates alert/annotation Evidence from a small exact operational context map
and from disabled-by-default bounded telemetry retrieval. It deliberately does not ingest whole
metric/log/trace stores, infer a CMDB from labels or require Grafana Cloud-only IRM/SLO features.
The proposed source, access, lifecycle, context and proof sequence is in
[`fyralis-v1-grafana-ingestion-plan.md`](fyralis-v1-grafana-ingestion-plan.md). GF0 is documentation
only and does not yet select or authorize a Grafana implementation boundary.

Each selected source receives its own contract, fixtures, operation/access matrix, mock/load gate,
approved live shadow, and local commit. A donor connector or generic REST fetcher is audit material,
not evidence that the source is complete. Full-system P8 tests use the selected expanded set, not
only the four reference sources.

C17A1-local selects Google Drive as the first additional family and defines only its authority
root. One installation is bound to the exact authenticated provider principal and an explicit set
of My Drive or Shared Drive roots. Configured root access is a ceiling, not proof of any file's
effective permission. Deterministic root-metadata resources reuse the shared acquisition contract;
Google transport, change feeds, Docs content, permissions, Evidence and activation remain later
C17A boundaries. This reflects the official Drive change-feed limitation that changes are observed
for the authenticated user or one Shared Drive, rather than claiming an organization-global feed.
It also does not assume a Docs `revisionId`: the official resource exposes that field only to a
principal with edit access, while Fyralis intends to operate read-only. C17A must prove a read-only
metadata/content consistency fence before canonical projection.

C17A2a-local proves only the smallest executable read core against controlled loopback Drive and
Docs services. For a selected root that is itself a Google Doc, the client verifies the exact
configured provider permission principal, reads an explicit stable Drive metadata field set, reads
the structural Docs tabs, then reads the same metadata again. Logical metadata must be identical;
raw JSON formatting/order may differ. The process-local result preserves and digest-checks all
three exact responses and rechecks the complete installation authority after the fence. This is not
a descendant crawl, revision-token claim, effective ACL, durable custody or provider qualification.
The bounded crawl must later issue trusted descendant identities into this same fence rather than
letting callers select arbitrary file IDs.

C17A2b-local adds that trusted discovery step without admitting descendant content. It reads the
selected root, traverses only direct `parents` edges with bounded Drive pagination, uses explicit
Shared Drive corpus parameters when applicable, rejects duplicate/escaped identities and emits one
sorted authority-bound hierarchy. Page, file and depth ceilings fail closed. The inventory is still
process-local metadata: it is not a complete change feed, durable raw custody, permission proof,
deletion inference or authorization for arbitrary callers to read a descendant.

C17A2c-local connects those two cores without turning a serializable inventory into authority. A
Google Doc descendant may enter the existing metadata/content fence only when its exact inventory
digest is the current value issued for that root by the same bounded client instance, its inventory
authority still matches, its
selected root remains selected and its recorded MIME type is Google Docs. The read receipt records
selected root, actual file and inventory digest separately. This process-local capability is
deliberate: restartable handoff waits for durable raw inventory custody and verification.

C17A2d-local makes that process-local inventory usable only when the complete crawl observed no
concurrent provider change. After verifying the configured provider principal, it obtains a Drive
start page token, performs the bounded hierarchy crawl, and drains bounded `changes.list` pages
from that token. Any returned change rejects the inventory; only a terminal `newStartPageToken`
issues the stable inventory capability. My Drive uses the authenticated user's My Drive change
scope and a Shared Drive uses its exact `driveId`. This conservative fence can reject an unrelated
change within that scope, but it cannot turn a racing crawl into apparent completeness. It is still
process-local: durable raw custody and restart verification remain the next boundary, and absence
still never proves deletion.

C17A2e-local preserves every validated principal, start-token, root, child-list and closing-change
response as exact bytes through the shared conditional raw-object port. A serializable receipt
retains only authority, page kind/scope, hashed request cursor and object integrity metadata. A new
client can reconstruct the exact stable hierarchy after restart only when an injected trusted
control-plane lookup returns that exact current receipt; contract shape alone is not authority.
Replay revalidates provider principal, parent/cursor chains, zero-change closure, raw identities and
the final stable-inventory digest before issuing descendant-read authority. This component gate
does not yet persist the current receipt in PostgreSQL, publish raw Kafka deliveries, custody Docs
content, normalize structure or compose a worker.

C17A2f1-local replaces the object-only page receipt with the existing V2 raw-custody receipt. Every
page now requires both conditional object persistence and broker-confirmed publication to the newly
declared `fyralis.v1.raw.google_drive` topic; replay verifies the complete nested receipt before
reading bytes. Google Drive is added to the closed four-stage topic catalog, producing 20 explicit
topics with auto-create still forbidden. Partial page publication still does not select a complete
root capture: PostgreSQL must atomically choose the exact terminal bundle in C17A2f2 before any
worker or normalizer can consume it as current.

C17A2f2-local adds that single trusted transition. An additive PostgreSQL ledger retains immutable
complete root receipts and a separately locked current pointer. Selection first semantically replays
every exact raw object, then locks the current installation, verifies source/generation/authority and
performs an expected-predecessor CAS. Substituted bytes, truncated bundles, stale generations and
competing initial selections cannot become current. This is control-state composition only: no
acquisition worker or normalizer consumes the pointer yet.

C17A2g1-local composes the existing bounded pieces under one shared acquisition lease. The worker
captures one zero-change root, confirms every raw page, rechecks provider and lease authority,
selects the complete bundle, and only then durably defers that root until its next poll. A failure
before selection leaves no current bundle; a failure after selection leaves the resource immediately
eligible for an idempotent recovery run. It does not inject a synthetic bundle marker into the raw
provider topic. No normalizer, Docs-content custody or deployed process is added.

C17A2g2-local gives each already-fenced Google Doc a complete raw custody receipt. The exact
metadata-before, structural document and metadata-after bytes each receive shared object-plus-broker
custody. Their receipt is bound to the exact selected root receipt, replayed inventory digest and
file identity; replay verifies the root chain before reading document objects and reconstructs the
same typed consistency result. Structural normalization and canonical projection remain absent.

C17A2g3-local interprets only that verified complete content receipt into one deterministic Google
Docs structural result. It preserves ordered tabs, child tabs, headings, paragraphs, list items and
tables as existing provider-neutral `DocumentBlock` values, retains source ranges and exact custody
lineage, and separates semantic structural content identity from raw JSON/custody identity. Any
unsupported semantic element fails closed instead of disappearing. The result names the selected
root access only as an access ceiling: it is deliberately not a `DocumentOccurrence`, entitlement,
canonical Evidence or route-release input until effective file permission is proved.

C17A2g4-local obtains the complete file permission list immediately before and after the exact
document read under the same current selected-root custody. Pagination and total pages are bounded,
opaque cursors are hashed in the process-local page record, and the provider principal and
installation authority are rechecked without requesting domain-administrator elevation. Only
semantic equality of the two strictly parsed permission sets issues the process-local fence; raw
JSON ordering and formatting do not create a false change. User, group, domain and anyone entries,
inherited details and deleted markers remain typed source facts, not Fyralis entitlements. Durable
permission custody/replay and an explicit company authorization-policy adapter remain mandatory
before canonical projection or route release.

C17A2g5-local preserves both permission-page chains through the shared raw object-plus-confirmed-
broker custody path and binds their receipt to the exact document-custody receipt, selected root,
file and installation generation. Restart replay first revalidates root and document custody, then
reconstructs each opaque cursor chain, strict permission set and the same before/after equality.
Substituted bytes, truncated chains, changed authority or unrelated document lineage fail closed.
This gate makes the permission observation durable; it still does not interpret provider groups or
domains as company entitlements and does not authorize canonical projection or route release.

C17A2g6-local converts only explicitly trusted provider permission-ID bindings into the existing
fine-grained document entitlement. The binding catalog is authority/generation/version bound;
deleted and unbound grants contribute no access, a user/group type mismatch fails closed, and the
resulting ACL version commits to both the exact permission digest and policy digest. Domain and
`anyone` grants cannot be bound by this V1 contract, so they never imply tenant-wide visibility.
An empty resolved allow list produces `UNAVAILABLE`, not public access. This remains a pure
provider-free conversion: policy persistence/directory synchronization, canonical document
projection, route release and live Google remain later gates.

C17A2g7-local combines exact structural normalization with access derived inside the adapter from
the current permission custody and trusted policy. It emits one deterministic complete
`DocumentOccurrence` with the selected-root compartment ceiling, fine-grained or unavailable
entitlement, structural content digest, custody attributes and a source-grounded Drive file Object
claim. The adapter cannot accept a caller-fabricated entitlement. This is canonical contract
projection only: no Evidence write, grounding claim, route release or runtime activation occurs.

C17A2g8-local sends that exact occurrence through the existing structural document normalizer and
transactional document Evidence writer only after a supplied projector principal satisfies both
the root compartment ceiling and derived file entitlement. The Drive primary claim and custody
digests remain durable revision attributes. The writer creates only a pending document route; this
gate deliberately creates no generic route, grounding work, readiness decision or Object. A later
bridge must enter the shared C7 grounding and C8 current-authorization path before any document
route may become claimable. No deployed worker or live Google behavior is implied.

C17A2g9-local converts only added/changed members of that pending document route into per-section
generic routes guarded by `source_ingestion_v1`, deny-by-default authorization heads, empty
readiness decisions and shared C7 grounding work. It registers the exact Drive file source
reference as a document Object, then the existing grounder resolves every section against that
reference. Grounding may use one subject already authorized by the derived document entitlement to
read arrival content, but it grants no readiness. Removed-section lifecycle and C8 authority-head
projection remain separate gates; route claims stay empty.

C17A2g10-local projects the exact current installation, file and section facts from the same
authority-bound adaptation/bridge lineage into the existing C8 authorization heads. The shared
coordinator additionally requires current document-entitlement visibility for the proposed
principal before READY, preventing a root-compartment holder outside the file ACL from becoming an
authorized route principal. An entitled principal can reach READY; a later primary-scope revocation
immediately parks all section work, clears readiness and hides already-stored Evidence. This is
provider-free current-state composition, not Drive change-feed lifecycle qualification.

C17A2g11-local makes the content/access lineage itself a trusted current control-plane fact. One
forward-only PostgreSQL history plus compare-and-swap head atomically selects the exact document
custody receipt, permission custody receipt and permission-ID mapping policy for a file, but only
while their exact selected-root receipt and installation generation are current. Reads revalidate
the stored payload digest and all raw custody before producing the canonical adaptation; the
projection service has an explicit current-state entry point. Immutable historical receipts and the
pure adapter remain available for replay/tests, but neither independently claims currentness. This
still adds no provider polling, lifecycle inference, deployed worker or Think activation.

C17A2g12-local resumes the provider change feed from the terminal token retained by the exact
current root receipt. The bootstrap worker registers a distinct per-root change resource; each
bounded page preserves strict source-reported file/drive/removal facts, receives shared V2
object-plus-broker custody and advances the shared durable cursor only after that custody is
confirmed. A post-custody restart replays the retained bytes without another provider call or
publication.
This boundary deliberately does not interpret a `removed` fact as deletion, move-out or access
revocation and does not refetch, project, release, ground or route any changed file.

C17A2g13-local defines the source-fact lifecycle decision core before any state mutation. It binds
one change page to the exact authority and stable root inventory. A changed tracked file requires a
full refresh, an untracked changed file requires membership inspection, and an explicitly removed
tracked file requires restriction without claiming deletion. Untracked removals create
no work because the selected-root inventory proves no existing tracked state for that file. Exact
Shared Drive changes refresh or restrict the selected root. The plan is deterministic and digest-
bound but remains process-local: refetch, persistence and lifecycle execution are later gates.

C17A2g14-local executes only the restrictive half of that exact plan. A tracked-file restriction
revokes its Drive-file primary scope; a selected-root restriction revokes every file identity in
the bound prior inventory in one database transaction. Shared C8 invalidation immediately parks
affected work, clears route authorization and denies already-stored Evidence without deleting it
or claiming why provider access disappeared. Replaying the same authority version is idempotent,
while stale or conflicting versions roll back the whole root operation. Refresh and membership-
inspection actions are reported as deferred and perform no provider read, content selection,
restoration, projection or Think work in this boundary.

C17A2g15-local executes one already-tracked file refresh through the existing complete provider
fence. It replays the exact current root custody, validates the inventory-bound action and trusted
permission policy before I/O, brackets the Docs read with complete permission reads, gives the
document and permission pages confirmed raw custody, and compare-and-swap selects the resulting
immutable document lineage against the prior current selection. Concurrent selection changes fail
without overwrite, and exact retry returns the same receipt and adds no raw object or publication.
This boundary does not project the refreshed selection to Evidence, restore a restricted route,
inspect untracked membership, refresh an entire root, deploy a worker or invoke Think.

C17A2g16-local reconciles that exact current selection into canonical section Evidence and guarded
pending-grounding work while holding the installation, selected-root and current-document heads
stable. Only added/changed members enter the shared grounding boundary. Every resulting Evidence
authorization head remains deny-by-default and every route readiness decision remains empty; no
Drive scope is restored and no Think work is claimable. Removed-member lifecycle, grounding
execution, current authorization/restoration, untracked membership, durable orchestration and live
provider behavior remain separate gates.

C17A2g17-local completes the section-removal half of that reconciliation. A section absent from a
complete successor document revision is projected as an item-level `retracted` lifecycle—not as
provider file deletion—and every removed member in the revision advances atomically under one
source-authority version. Existing READY work for those exact section source items is parked and
made unclaimable while immutable Evidence/history remains retained; added/changed members may still
enter guarded pending grounding. This does not execute grounding, restore any scope, interpret file
removal, admit lifecycle plans durably or activate Think.

C17A2g18-local makes the already-specified lifecycle plan restartable without composing its effects.
Admission requires the exact enabled installation generation and exact current selected-root
inventory, stores the immutable plan and actions, and leases only one action per plan. Restrictive
actions are ordered before refresh or membership inspection regardless of source sequence; source
sequence remains deterministic within each class. Every lease attempt is retained, an expired lease
is marked before the same action is reclaimed, and completion is digest-bound and collision checked.
Claim and first completion recheck installation generation and current root inventory; completed
receipt replay remains immutable. The journal neither calls Drive nor interprets a result digest as
provider truth. No runtime role or worker is granted access in this boundary.

C17A2g19-local resolves file visibility only from a second complete, change-fenced selected-root
inventory. For an untracked change it can prove that the file became visible; for a tracked refresh
it can prove that the file remains visible or is no longer visible and therefore requires
restriction. The result binds the plan, action, prior inventory and complete successor capability.
It intentionally does not infer whether non-visibility means a move, permission loss, trash or
deletion, and it does not select the successor as current, execute refresh/restriction, or complete
the durable action.

C17A2g20-local replaces opaque lifecycle completion with exact typed result persistence. A leased
restriction accepts only the matching plan-level restriction receipt, a tracked refresh accepts
only its matching refresh receipt, and an untracked membership inspection accepts only its exact
membership result. The canonical payload and digest are stored on both action and attempt, so
restart can recover and collision-check the actual result rather than a hash without meaning.
Tracked visibility loss deliberately cannot complete through a membership receipt alone: the later
restrictive effect must first produce its own typed proof. Digest-only completions written between
the two local journal migrations remain readable legacy history but cannot be replayed as a typed
result; no deployed producer existed.

C17A2g21-local composes only untracked membership inspection with confirmed root custody. The
already-leased action must match the immutable plan, the prior root receipt must be the exact current
selection, and both prior and distinct successor receipts must replay from verified raw objects
under the same enabled authority. The resulting visibility decision plus both receipt digests is
persisted as the action's typed result; exact retry is stable and byte substitution or a changed
successor collides without completing the lease. Journal completion rechecks current installation
and root state under lock, closing the replay-to-commit race. This boundary neither captures the
successor, promotes it as current, reads a newly visible document, applies restriction/restoration,
writes Evidence, executes grounding, releases readiness nor invokes Think.

C17A2g22-local handles only the restrictive result of a tracked refresh. It reuses the custody-
backed prior/successor resolution from C17A2g21; when the complete successor no longer shows the
previously tracked file, it records one monotonic revoked file-scope head before completing the
original refresh lease. The durable completion retains both custody identities, the no-longer-
visible fact and the exact restriction receipt. A still-visible file must use the normal tracked
content/permission refresh, while a stale authority version leaves the lifecycle action leased and
unchanged. Retry after restriction is idempotent. This does not infer move, trash or deletion,
promote the successor root, restore access, acquire new content, write Evidence, execute grounding,
release readiness or invoke Think.

C17A2g23-local advances the selected-root inventory only after every lifecycle action in the plan is
durably complete. It replays the exact plan-bound prior receipt and candidate successor, requires
every custody-backed membership result to name that same successor receipt, and then uses the
existing expected-predecessor root compare-and-swap. Exact retry reconstructs the same deterministic
promotion receipt from the durable current pointer; a pending action, substituted successor or
competing root advance prevents overwrite. This establishes one plan-wide successor instead of
letting individual file actions select incompatible inventories. It does not acquire descendant
content, restore access, project Evidence, execute grounding, release readiness or invoke Think.

C17A2g24-local takes one completed `became_visible_in_selected_root` result only after its exact
plan-wide successor is current. It verifies the discovered file is a Google Doc issued by that
inventory, brackets the content read with complete permission reads, gives every response confirmed
raw custody, and compare-and-swap selects the resulting document/permission/policy lineage. Retry
with the same observation time is content-idempotent; changed promotion lineage or a later root
advance fails before provider I/O. This creates no scope allow, performs no Evidence projection or
grounding, releases no route and invokes no Think work.

C17A2g25-local reconciles that exact newly visible current-document selection through the same
locked canonical projection and guarded grounding bridge used by tracked refreshes. It persists
deterministic sections and added-member grounding work while installation, root and document heads
remain locked. Evidence authorization stays false, route readiness stays empty and no file-scope
allow is written; stale selection fails before Evidence mutation. This does not execute grounding,
restore access, release READY work or invoke Think.

C17A2g26-local makes every normal tracked-file refresh restriction-first. After validating the
exact plan, current root, authority, policy and existing document head—but before provider content
or permission reads—the refresh writes one monotonic revoked file-scope head. The new V2 refresh
receipt retains that restriction identity while V1 remains historical pre-fence data, and lifecycle
completion locks and verifies the exact revoked head in the same transaction as lease completion.
This conservative fence covers permission
narrowing without trying to infer it from a before/after delta: content-only and widening refreshes
are also unavailable until a later explicit current-authorization transition restores them. A
failed provider read or selection race deliberately leaves access revoked. This adds no positive
authorization, grounding execution, READY release, Think work, provider cause claim or deployed
composition.

C17A2g27-local restores one fenced tracked refresh only from the exact current selected document,
its matching reconciliation receipt and a complete grounding result for every guarded member. It
holds installation/root/document lineage stable, rejects cross-tenant principals and stale
selections before authorization mutation, projects the current installation/file/item heads through
the existing C8 authority path, and asks that sole evaluator to release every route. The stable
receipt is emitted only when all members are `READY_FOR_THINK`; unavailable entitlements, missing
Objects or changed authority remain parked and produce no success receipt. This is the positive
counterpart to g26, not an automatic rollback: failed refreshes never restore old access. Newly
visible-document authorization, lifecycle-worker composition, provider access and Think execution
remain separate.

C17A2g28-local applies that same current-document authorization core to a newly visible Google Doc.
The membership/promotion-bound selection and matching new-document reconciliation must still be the
exact current lineage, every guarded member must be grounding-complete, and the shared C8 evaluator
must release the full route set. Refresh and new-document wrappers retain their distinct upstream
receipts while sharing one current-selection/projection/grounding/authorization implementation; no
parallel permission or readiness architecture exists. Ungrounded and superseded new documents gain
no file scope. This completes the provider-free positive authorization paths, but does not compose a
worker, call Google, execute Think or qualify production operation.

C17A2g29-local corrects the tracked-refresh/root-promotion ordering before worker composition. A
still-visible tracked action now completes durably with custody-backed prior/successor membership,
an already-applied file-scope revocation and the exact prior document-head digest—without reading or
selecting successor content. Journal completion locks and rechecks both the restrictive access head
and prior document head. The terminal plan may then promote its shared successor; the old-root
document selection intentionally ceases to be current, leaving a durable post-promotion refresh
obligation. This avoids the prior invalid sequence where content selected under the old root became
stale immediately after promotion. The old V2 content-refresh contract remains historical/local
until g30 replaces its downstream test consumers with a successor-bound receipt; it is not an
active composition path.

C17A2g30-local consumes that durable continuation only after the exact shared successor is current.
It replays successor custody, verifies the still-visible issued file and promotion lineage, performs
the complete content/permission fence, and compare-and-swaps the new selection against g29's exact
predecessor digest. Exact retry recognizes the already-current identical successor selection;
competing state still fails. The file remains revoked, and this V3 receipt performs no Evidence,
grounding, authorization, readiness or Think effect.

C17A2g31-local makes that V3 receipt the sole active tracked-refresh input to canonical
reconciliation and positive authorization. The guarded projection still creates only
pending-grounding work while the V3 selection is exact current state; restoration still requires
complete grounding and the sole C8 evaluator. The executable pre-promotion V2 producer and its
journal completion method are removed. V1/V2 receipt classes remain only as immutable historical
contracts for retained evidence; no current worker may produce or consume them. This cleanup adds
no worker composition, provider access, schema, migration, readiness writer or Think behavior.

C17A2g32a-local adds the smallest restartable lifecycle execution core: one invocation claims and
completes at most one ordered journal action through the existing restriction, custody-backed
membership, tracked-continuation or visibility-loss service. The journal remains the sole lease,
attempt and completion authority, so restart uses durable action state rather than worker memory.
Selected-root refresh is rejected before any claim because its exact acquisition semantics are not
yet implemented; successor promotion and all post-promotion document effects remain separate next
boundaries. This worker is local composition only, not a deployed process.

C17A2g32b-local adds the missing durable plan-level successor prerequisite. Every plan may stage
exactly one distinct, fully replayable root-custody receipt while its admitted prior root remains
current under the same transaction lock. Exact retry returns the stored typed receipt; a different
successor, changed current root, generation mismatch or custody-integrity failure cannot overwrite
it. This is deliberately plan-level because file membership actions require the same successor even
when the provider emitted no explicit root-refresh event. The action worker and provider capture
remain unchanged until the next boundary consumes this state.

C17A2g32c-local composes that prerequisite through the provider-free path. The capture service
checks for an exact existing stage before provider I/O, otherwise performs one bounded root capture,
raw custody and immutable stage. The lifecycle action worker no longer accepts a successor from its
caller: it validates the exact prior and feeds the stored stage to membership and tracked-file work.
Fail-closed restriction actions remain claimable before capture; the journal atomically refuses to
lease successor-dependent actions while the stage is absent, and the worker loads it immediately
after a successful claim. A `refresh_selected_root` action now records one typed prior/successor
custody-lineage completion without selecting the successor current. Promotion and all post-
promotion document work remain separate boundaries.

C17A2g32d-local closes the remaining successor-selection escape hatch in terminal promotion. The
promotion service no longer accepts a successor receipt from its caller. It loads the immutable
plan stage after proving every action complete, binds membership and selected-root-refresh results
to that digest, replays custody and selects it only while the exact prior remains current. Exact
promotion replay stays stable and a concurrent current-root change remains a hard failure. Worker-
driven terminal invocation and post-promotion document effects remain separate next boundaries.

C17A2g32e-local composes terminal promotion into the one-action worker without pretending it is
atomic with action completion. A final successor-dependent completion immediately invokes staged
promotion. If the process stops after committing that completion, the next invocation observes the
complete journal and idempotently finishes promotion before returning idle. Restriction-only plans
remain complete without successor capture or promotion. An empty-claim path rechecks completion to
cover a concurrent final completion between its initial check and claim. Post-promotion document
effects are still uncomposed.

C17A2g32f-local removes the same caller-selected successor escape hatch from both post-promotion
document acquisition paths. Tracked refresh and newly visible Google Doc acquisition load the
immutable stage by tenant and plan digest, require its prior/successor digests to match the durable
action and promotion lineage, and then recheck that staged root as current before provider I/O.
Missing or contradictory stage state fails before a document read. This migrates the active
consumers but does not yet persist, schedule or automatically recover the post-promotion document
effects.

C17A2g32g-local persists only the missing post-promotion obligation. After exact promotion, the
preparer derives tracked-refresh and newly-visible-Google-Doc work from completed journal payloads,
binds each row to the action input and promotion digest, and verifies the staged successor is still
current. Restriction, visibility-loss, non-Doc membership and root-only results create no document
work. Ordered leases, expiry recovery, exact completion and collision rejection make the queue
restartable. The deterministic promotion receipt remains replayed rather than duplicated. No worker
yet invokes provider acquisition from these claims.

C17A2g32h-local makes the obligation's document-selection observation time immutable. The first
successful preparation writes one timezone-aware `observed_at`; exact replay preserves it and every
recovered claim carries it. Rows predating the field remain readable at the schema level but fail
closed at claim instead of inventing a timestamp. This is a worker prerequisite only; provider
execution remains uncomposed.

C17A2g32i-local freezes the trusted permission policy on the same obligation. Preparation validates
its tenant/source/installation/generation authority, stores its canonical digest and payload once,
and exact replay rejects a different policy. Every claim verifies and carries those bytes. Nullable
upgrade columns fail closed for legacy rows; the future worker no longer needs a caller-selected
policy.

C17A2g32j-local executes one durable post-promotion obligation per invocation. The worker validates
the trusted installation against the exact plan, leases only the persisted typed claim, dispatches
tracked refresh or newly visible Google Doc acquisition with the claim-frozen promotion,
observation time and permission policy, and stores the exact typed result. A completed queue replays
idle. Provider failure deliberately leaves the lease recoverable; no reconciliation, grounding,
authorization restoration, route release or Think effect is composed.

C17A2g32k-local closes the remaining promotion-to-preparation crash window. One coordinator runs at
most one existing lifecycle action, and only when the journal is fully complete for a successor-
dependent plan does it replay exact stage-backed promotion and prepare the durable obligations with
the trusted policy. Restart after promotion but before preparation therefore converges without a
provider document read. Restriction-only and incomplete plans create no post-promotion work.

C17A2g32l-local freezes the positive source-authority revision required by guarded grounding and
later access restoration. Preparation stores that version as part of every obligation's immutable
identity; changed replay collides, recovered claims carry it and completed acquisition results
retain it for the downstream worker. Nullable upgrade state fails active claim/completion rather
than inventing a version. This prerequisite writes no canonical Evidence and releases no route.

C17A2g32m-local replays the bounded completed acquisition set into the existing canonical
reconciliation services. A command ID derived from installation identity, action sequence and exact
result digest makes both tracked-refresh and newly-visible-document projection idempotent. Each
result uses its frozen source-authority revision and produces only unauthorized
`PENDING_GROUNDING` work. Grounding execution, positive authorization and Think remain separate.

C17A2g32n-local exposes a typed read-only grounding-completeness check through both existing
authorization services. Tenant scope comes from the validated reconciliation receipt. It returns
true only when every exact guarded work ID is present and is either complete-pending-authorization
or already ready; the mutating authorizer reuses the same check and retains every current-lineage
fence. This enables normal pending outcomes without catching authorization exceptions.

C17A2g32o-local composes the bounded completed-result set through that readiness boundary. Each
invocation first replays deterministic reconciliation, verifies that its ordered identities still
match the durable completions, returns a typed `pending_grounding` item without positive-access
mutation for incomplete work, and invokes the existing path-specific authorizer only for a complete
exact set. The source-authority revision comes only from the frozen completion. This worker neither
runs grounding nor claims Think work; the shared exact-grounding worker and C8 evaluator remain the
sole owners of those effects.

C17A2g32p-local proves the concrete order with one bounded local runner: advance at most one
lifecycle action, execute at most one prepared provider effect, reconcile completed results, run one
existing shared grounding batch only when this plan has pending work, and re-evaluate authorization.
The runner has no drain loop and no deployment wiring. Lifecycle restriction and post-promotion
restoration now require distinct explicit trusted authority revisions, with restoration strictly
later; reusing one revision fails before lifecycle mutation instead of colliding after grounding.

C17A2g32q-local closes the provider-free composition proof with one mixed plan. Restriction executes
first; the test stops after the tracked action, reconstructs every runner/service over the same
durable PostgreSQL state, completes membership/promotion, and advances the tracked refresh and newly
visible document in separate bounded calls through grounding and authorization. A second fresh
reconstruction replays fully idle with both results authorized and no grounding batch. This is
restart/order evidence against sanitized custody, not live Google behavior or deployment evidence.

### P7F: Object-resolution hardening after the functional V1 path

Once the backbone and selected source rows can complete end to end with exact source-reference
grounding, harden cross-source actor/entity behavior before final qualification. This boundary owns
governed alias policy, ambiguity review, merge/split consequences, correction propagation, quality
evaluation, and measured bulk performance. It must preserve deterministic primary Object claims
and cannot use an LLM as identity authority.

The sequencing is deliberate: early source and transport tests use the smallest safe grounding
core, while the final release still requires the stronger resolution matrix. P8 cannot claim the
finished product until P7F passes.

## 14. Phase P8 — Full-system production qualification

### Reliability and scale

- concurrent live + multi-year backfill across all selected V1 sources;
- large Notion documents, high-volume Slack, large Jira issue/comment corpus, and multi-Repository
  GitHub indexing at the same time;
- broker/object/database/model outages, rolling restarts, rebalances, credential rotation, lease
  loss, corrupt objects, poison messages, DLQ/redrive, and index cancellation;
- prove per-tenant fairness and revocation priority under saturation;
- benchmark actual hardware and revise capacity envelopes.

### Operations

- content-free dashboards, alerts, on-call ownership, runbooks, queue-age/lag SLOs, cost/token
  budgets, retention/purge, source disconnect, and scoped offboarding;
- PostgreSQL backup/PITR/restore, S3 recovery, Kafka replay-window recovery, index rebuild, and exact
  canonical parity;
- N/N-1 rollout, expand/contract migrations, compatibility drain, rollback, and kill switches.

### Release and deployment

- runnable role health/readiness, connection/resource ceilings, autoscaling, disruption budgets,
  service accounts, network policies, Kafka/S3/database least privilege;
- exact signed image, SBOM, vulnerability policy, migration/chart binding, target-cluster admission,
  IAM/CNI/DNS, and recovery proof;
- every source, route, index, Think, Learning, and serving switch off by default.

### Exit gate

Sustained peak-plus-headroom load, dependency recovery, restore, rollout/rollback, and security gates
pass on the exact release candidate. A local pass is not a production-environment approval.

## 15. Phase P9 — Shadow, canary, and scoped activation

1. Select a consenting company, exact source installations/resources, retention, egress policy,
   model, cost cap, SLO/RPO/RTO, rollback owner, and observation window.
2. Run source truth versus S3/Kafka/Evidence parity with Think off.
3. Enable grounding/readiness but keep routes unclaimable; inspect parked/ambiguous/access outcomes.
4. Enable one bounded Think scope and compare State/citations/model quality.
5. Exercise revocation, provider outage, model outage, pause/resume, rollback, and recovery.
6. Expand by capability row only after the previous row's observation window closes cleanly.

Production qualification remains deployment- and company-specific. Repository completion cannot
silently grant it.

## 16. Post-V1 connector expansion

P7E moves multiple additional source families into V1 before final testing. The release still does
not attempt to certify every donor manifest. After the selected V1 set is complete, further sources
continue through the same certification factory: meeting/transcript systems, finance/operations,
HR/recruiting, observability, design, and social sources only when a concrete product use case
selects their resource and lifecycle semantics.

Every donor connector is an audit input, not a porting queue. Before implementation, confirm current
provider APIs, authentication, resource inventory, revision behavior, deletions, permissions,
history limits, rate limits, primary Object semantics, and exact model-layer value. Generic REST
fetchers or manifests alone do not meet this gate.

## 17. PR boundary table

| Boundary | Smallest deliverable | Required gate |
| --- | --- | --- |
| C0 | Approve/rebaseline plan, topology, donor lifecycle inventory | Documentation and named decisions only |
| C1 | Kafka/MinIO local stack and dependency/config contracts | Immutable images, secrets rejected, all switches off |
| C2 | Real S3 adapter | Conditional-write/integrity/restart integration |
| C3 | Real Kafka producer/consumer adapters and topic provisioner | Broker delivery receipts, manual offsets, outage/rebalance/shutdown |
| C4 — locally complete | Persistent installations, leases, cursors, and raw-custody composition | PostgreSQL + real disposable S3/Kafka prove receipt-before-cursor, replay, authority isolation and fencing; provider workers remain later boundaries |
| C5 | Runnable raw normalizer, control/DLQ, and redrive | All outputs confirmed before offset; deterministic replay |
| C6 — locally complete | Static capability registry and normalized Evidence consumer | Disposable Kafka/PostgreSQL prove durable pending/no-route/control/quarantine receipt before normalized offset; deployed/provider authority remains later |
| C7 — locally complete | Test-sufficient exact grounding work/repair and throughput | Exact/ambiguous/missing/correction plus 128-item bounded local load target; no inferred identity and no READY writer |
| C8 — locally complete | Current authorization, lifecycle heads, and sole READY writer | Shared operation/race/revocation matrix; provider-specific transition loaders remain C12–C16 |
| C9 — locally complete | PostgreSQL RLS and process-role tenant-session contract | Every current tenant table is fail-closed locally; external identities/transport/object-store isolation remain C19/C20 |
| C10 — locally complete | Signal-index worker lifecycle | Immutable cutoffs, resumable checkpoints, monotonic complete-only activation and lexical fallback; provider/deployment remain C19/C20 |
| C11 — locally complete | GitHub code-index worker lifecycle | Durable exact-snapshot jobs, access/recovery and monotonic publication pass; governed custody/provider wiring remains C13 and deployment remains C19/C20 |
| C12A — locally complete | Jira current-authority projection and durable transition custody | Mock snapshots plus revocation/move/delete/Project-removal matrix; no provider poller |
| C12B — locally complete | Jira durable poll/custody and issue/comment normalization | Mock Jira plus disposable Kafka/MinIO/PostgreSQL restart, ambiguity, bounds and deterministic normalization |
| C12C — locally complete | Jira reconciliation and representative load | Strict custodied reconciliation manifests prove delete ambiguity/confirmation, access narrowing, move/removal, generation fencing and deterministic 11,301-record replay; live provider facts remain C12-live |
| C12-live | Jira approved live shadow | Exact consenting site/Projects/auth/history scope, Think off |
| C13A — locally complete | GitHub work through governed path | Timestamped V3 multi-Repository custody, retry-stable acquisition, immutable typed authority, per-Repository access and composed-role restart after failed raw/normalized acknowledgement pass through durable pending; historical V2 reads remain, with no live provider, grounding or code snapshot |
| C13B1 — locally complete | GitHub exact code custody | Upstream receipt-bound deterministic archives cross immutable S3 custody into the C11 worker; source/cache tamper and generation mismatch fail closed |
| C13B2 — locally complete | GitHub code lifecycle through governed path | Default/PR refresh, complete open-PR inventory, access removal/restore, overlay retirement and multi-Repository recovery |
| C13-live | GitHub approved live shadow | Exact consenting installation/Repositories/scopes/history, Think off |
| C14A — locally complete | Slack public history and thread snapshots | Bounded backfill, raw custody V2, restart, authority and normalized-envelope gate |
| C14B1 — locally complete | Slack public incremental windows plus edit/delete callbacks | Window identity/range binding, signed exact-byte callback custody, explicit deletion and edit snapshots |
| C14B2a — locally complete | Slack public Evidence and exact grounding | Trusted adapter, pending custody and exact channel/actor resolution; no READY writer |
| C14B2b1 — locally complete | Slack public current authority and readiness | Snapshot access plus explicit delete/narrow/remove/disconnect/generation transitions fence routes and stored Evidence through the sole READY writer |
| C14B2b2a — locally complete | Slack public poll/event overlap | One governed normalizer version, one canonical effect for the same revision, and explicit deletion dominates stale polling |
| C14B2b2b — locally complete | Slack public-message files | Restartable metadata lookup, authenticated bounded byte custody, safe text normalization and full channel-grounded readiness |
| C14B2b2c1 — measured, non-green | Slack public load qualification | 11,301 deterministic normalized messages pass; 512 durable-to-READY messages expose sequential transaction bottleneck |
| C14B2b2c2a — locally complete | Slack public durable-throughput correction | Shared authority is reconciled once; item access/lifecycle is atomic; the exact local 512-message gate passes under 120 seconds / 128 MiB |
| C14B2b2c2b — locally complete | Slack public complete inventories | Exact channel/thread/file chains produce one digest-bound window inventory; partial reads cannot infer deletion or access changes |
| C14-live | Slack approved public-channel shadow | Exact consenting workspace/scopes/channels/retention/rate limits, Think off |
| C15-local — locally complete | Slack private/DM governed polling | Human-user and provider-kind checks, distinct private/DM/group-DM resources, trusted kind/access adaptation and fail-closed READY/narrowing proof |
| C15-live | Slack private/DM provider qualification | Approved user OAuth scopes, membership changes, event/recovery behavior, files, rate limits and any multi-user aggregation policy |
| C16A-local — locally complete | Notion selected-page raw acquisition | Exact workspace/authority, restart-safe page metadata, complete block pagination and nested-child registration through raw-custody V2; no Evidence or lifecycle inference |
| C16B-local — locally complete | Notion revision-consistent inventory | Verified same-partition delivery order, equal opening/closing revision and metadata, terminal descendant chains, exact topology and digest-bound inventory |
| C16C-local — locally complete | Notion canonical document projection | Accepted-inventory revalidation, deterministic native-ID sections, section Evidence, exact page-Object binding, trusted arrival/current access and pending route; no automatic route release or Think |
| C16D1-local — locally complete | Notion large-document revision stability | 5,000 blocks/50 raw pages, 463k characters, bounded stable sections, full durable projection/replay and one-paragraph revision changing exactly one section |
| C16D2a-local — locally complete | Notion provider-hosted file custody | Stable block child resources, fresh metadata, bounded same-origin authenticated bytes, exact attachment inventory, safe UTF-8 promotion, binary preservation and signed-URL volatility isolation |
| C16D2b1-local — locally complete | Notion explicit archive/trash lifecycle | Delivery-bound selected-page tombstone, exact predecessor removal, unavailable entitlement and immediate stored-section hiding; no absence inference |
| C16D2b2-local — locally complete | Notion trusted-authority restriction reconciliation | Installation/generation/page removal and restrictive compartment changes hide stored Evidence through entitlements without claiming source deletion |
| C16D2b3-local — locally complete | Notion complete-revision restoration | Exact tombstone predecessor plus newer active entitlement reactivates through the ordinary complete document path and reuses the page Object |
| C16D2c1-local — locally complete | Notion selected-data-source raw acquisition | Additive authority, exact `2025-09-03` API pin, bounded query pagination, row discovery and recursive block custody; no row Evidence |
| C16D2c2a-local — locally complete | Notion complete query/row inventories | Terminal ordered query chain plus query-before-blocks-before-byte-equivalent-closing-metadata row fence; absence is not deletion |
| C16D2c2b-local — locally complete | Notion canonical database-row projection | Stable supported-property JSON plus recursive blocks, semantic digest, trusted data-source access, section Evidence and exact page-Object binding; route remains pending |
| C16D2c3a-local — locally complete | Notion explicit row archive/trash lifecycle | Selected-parent metadata tombstone, exact predecessor and unavailable entitlement hide stored row Evidence; absence remains ambiguous |
| C16D2d1-local — locally complete | Notion bounded database-row scale correction | One immutable process-local verified query context amortizes complete query custody across 1,000 independently fenced/adapted rows; row revision/block/closing checks remain per item |
| C16D2d2-local — locally complete | Notion representative database-row scale | Exact prepared-inventory handoff streams 11,301 independently fenced/adapted rows in 11.66 seconds / 145 MiB peak RSS on the local reference host |
| C16D2e1-local — rejected and removed | Notion row-only formula rendering | Strict value-shape validation cannot prove dependency completeness when related-resource access is missing; all formula results remain fail-closed pending schema/dependency/access custody |
| C16D2f1-local — locally complete | Durable current-revision document attributes | Stable source lineage is written atomically with each immutable document revision; exact tenant/source/key/value lookup follows only the current head, with fresh-install and upgrade RLS proof. No provider restriction is applied yet |
| C16D2f2-local — locally complete | Notion data-source authority restriction | Digest-bound deselect/disable/generation/narrowing deltas restrict every matching current row through locked conditional entitlements; moved rows, replay, empty lineage and stored-Evidence hiding pass without deletion inference |
| C16D2g1-local — locally complete | Notion selected data-source schema custody | Separate strict non-paginated schema resources preserve exact provider bytes through restart-safe raw custody; permission-filtered schema is not treated as dependency completeness or canonical semantics |
| C16D2g2-local — locally complete | Notion paginated property-item custody | Encoded property IDs, five documented paginated families, opaque-cursor terminal chains and exact raw receipts pass; values remain semantically inert and concurrent closing-read order is unproven |
| C16D2g3-local — locally complete | Notion revision-fenced property inventory | Every declared paginated property requires a terminal same-partition chain strictly inside the query/closing-metadata fence; partial, racing and extra custody fails closed without semantic use |
| C16D2g4-local — locally complete | Notion safe property-value materialization | Exact receipt replay yields complete process-local title/rich-text/people values; byte substitution and relation/rollup semantics fail closed, with no canonical Evidence consumer |
| C16D2g5-local — locally complete | Notion complete-property canonical replacement | The sole row adapter requires matching property custody, replaces truncated title/rich-text/people arrays, rejects offset overlap and retains the receipt; complete-value canonical bytes and the 11,301-row gate pass |
| C16D2c3b…live | Remaining Notion database/lifecycle and provider qualification | Pre-009 recapture/fencing, dependency/access-qualified formula/relation/rollup/file semantics, provider-derived moves and inherited ACLs, retained-child reconciliation, external/file-upload/media attachments, approved live shadow and deployed load/SLO qualification |
| C17A1-local — locally complete | Google Drive authority and selected-root contract | Exact provider principal, sorted unique My Drive/Shared Drive roots, tenant-bound access ceilings, disabled default and deterministic generation-bound root resources pass without provider or transport behavior |
| C17A2a-local — locally complete | Google Drive selected-root Docs read fence | Loopback-only principal verification, explicit metadata/content fields, logical metadata-before/after equality, exact raw response digests, root selection and generation fencing pass without crawl, custody or provider claims |
| C17A2b-local — locally complete | Google Drive bounded selected-root inventory | Deterministic parent-edge traversal, pagination, duplicate/escape rejection, explicit Shared Drive corpus scope and page/file/depth bounds produce one authority-bound process-local hierarchy; no descendant content or completeness claim |
| C17A2c-local — locally complete | Inventory-bound descendant Docs reads | Only a same-client-issued inventory digest can authorize a recorded Google Doc descendant into the existing read fence; selected root/file/inventory lineage remains distinct and arbitrary or forged inventory reads fail before HTTP |
| C17A2d-local — locally complete | Change-fenced complete root crawl | An authenticated My Drive or exact Shared Drive start token surrounds the bounded hierarchy crawl; any intervening scoped change or incomplete/bounded change pagination rejects the inventory, while a terminal token issues only a process-local stable capability |
| C17A2e-local — locally complete | Restart-verifiable raw root custody | Exact validated crawl/change bytes use deterministic conditional raw-object identities; a serialized receipt plus injected trusted current-receipt lookup reconstructs the stable hierarchy on a fresh client and rejects forged authority or substituted bytes before provider HTTP |
| C17A2f1-local — locally complete | Confirmed Google Drive raw delivery | Every exact root-capture page receives the shared V2 object-plus-broker custody receipt on the closed Google Drive raw topic; duplicate and partial-write retry are idempotent, while no partial bundle becomes current |
| C17A2f2-local — locally complete | Atomic complete-root selection | Immutable PostgreSQL bundle history plus a locked expected-predecessor current pointer selects only a semantically replayed exact raw bundle under current installation authority; partial/tampered/stale bundles remain unselected |
| C17A2g1-local — locally complete | Bounded governed root acquisition | One shared acquisition lease composes zero-change capture, confirmed page custody, complete-bundle selection and post-selection durable poll deferral; interruption before/after selection retries safely without a synthetic raw marker |
| C17A2g2-local — locally complete | Complete Google Docs content custody | Exact metadata-before/document/metadata-after bytes receive shared V2 custody under the selected root receipt and replayed inventory identity; tampered bytes and unrelated roots fail closed before semantic use |
| C17A2g3-local — locally complete | Receipt-bound Google Docs structural normalization | Exact selected-root/content replay produces deterministic tab/heading/paragraph/list/table blocks with source ranges and separate semantic-versus-custody digests; unsupported semantic content fails closed and no effective ACL, Evidence or route is claimed |
| C17A2g4-local — locally complete | Process-local Google Drive permission fence | Complete bounded permission lists before and after the exact document read must be semantically equal under current authority; typed permission facts are preserved without domain-admin elevation and are not treated as entitlements |
| C17A2g5-local — locally complete | Restart-verifiable Google Drive permission custody | Both exact permission page chains use shared object-plus-broker custody and replay only with matching root/document/generation lineage; cursor, byte, semantic-set and before/after equality are reverified without producing entitlement |
| C17A2g6-local — locally complete | Fail-closed Google Drive permission-policy conversion | Only authority-bound exact permission-ID mappings for users/groups produce a fine-grained allow list; deleted/unbound/domain/anyone grants never widen access, and empty resolution is unavailable rather than public |
| C17A2g7-local — locally complete | Canonical Google Docs occurrence projection | Exact normalized structure and internally rederived permission policy produce one deterministic complete document occurrence with root compartment ceiling and source-grounded Drive file claim; no caller-built entitlement, Evidence write or route release |
| C17A2g8-local — locally complete | Fail-closed Google Docs Evidence projection | An authorized projector sends the exact occurrence through the shared normalizer and transactional document writer; sections, receipt and primary-claim attributes are durable while only a pending document route exists, with no generic route, grounding, readiness, Object or Think claim |
| C17A2g9-local — locally complete | Guarded Google Docs grounding bridge | Added/changed section members become collision-checked guarded routes and shared exact grounding work against one source-referenced Drive file Object; grounding completes pending authorization while readiness and Think claims remain empty |
| C17A2g10-local — locally complete | Current Google Docs route authorization | Exact installation/file/section heads enter the sole C8 evaluator; document entitlement is checked before READY, and file-scope revocation parks every section, clears route authorization and denies stored Evidence |
| C17A2g11-local — locally complete | Trusted current Google Docs content/access selection | Immutable PostgreSQL history plus a generation/root-bound compare-and-swap head selects the exact content custody, permission custody and mapping policy; current projection replays that selection and corrupted, stale or unselected lineage fails closed |
| C17A2g12-local — locally complete | Durable incremental Google Drive change recovery | A distinct per-root change resource starts from the exact current root receipt's terminal token, custodies each bounded page before durable cursor advancement and resumes post-custody interruption without refetch or republish; change facts remain semantically inert |
| C17A2g13-local — locally complete | Inventory-bound Drive lifecycle decision core | Exact authority, root inventory and change-page digests produce only refresh, membership-inspection or fail-closed restriction actions; untracked removals create no state mutation and `removed` is never promoted to deletion |
| C17A2g14-local — locally complete | Atomic Drive restriction execution | Inventory-proven tracked-file/root restrictions atomically revoke current file scopes through the sole C8 authority path, parking routes and hiding stored Evidence without deletion claims; refresh, membership inspection, restoration and provider reads remain inert |
| C17A2g15-local — locally complete | Custodied tracked-file refresh selection | One exact tracked-file refresh reuses the complete content/permission fence, confirmed raw custody and current-document compare-and-swap; retry is content-idempotent and concurrent selection changes cannot be overwritten, while Evidence projection and restoration remain absent |
| C17A2g16-local — locally complete | Locked refreshed-Evidence reconciliation | The exact current document selection is held stable through canonical section projection and guarded added/changed-member grounding admission; authorization stays deny-by-default, readiness stays empty and neither scope restoration nor Think work occurs |
| C17A2g17-local — locally complete | Atomic removed-section retraction | Members absent from a complete successor revision atomically become item-level retractions, parking their prior ready work without claiming provider deletion; remaining eligible members still use guarded grounding and no access restoration or Think execution occurs |
| C17A2g18-local — locally complete | Durable Drive lifecycle plan journal | Exact current authority/inventory-bound plans and ordered actions persist with restriction-first single-action leases, immutable completion digests, attempt history and expired-lease restart; provider execution, restoration, grounding and deployed worker access remain absent |
| C17A2g19-local — locally complete | Successor-inventory Drive membership decision | An exact plan action plus distinct complete stable successor inventory yields only became-visible, remains-visible or not-visible facts; tracked non-visibility requires restriction without claiming move/deletion cause, and no action effect or journal completion occurs |
| C17A2g20-local — locally complete | Typed durable Drive lifecycle results | Restriction, tracked-refresh and untracked-membership leases complete only with identity-matching typed receipts whose canonical payload/digest persist on the action and attempt; opaque completion is removed and tracked visibility loss remains incomplete until restriction proof exists |
| C17A2g21-local — locally complete | Custody-backed Drive membership completion | Exact current prior and distinct successor root receipts replay from confirmed raw custody before an untracked inspection can complete; both receipt digests and the typed visibility result persist, while successor promotion and every downstream effect remain absent |
| C17A2g22-local — locally complete | Restriction-first tracked visibility loss | A custodied previously tracked file that is absent from the complete successor receives an idempotent monotonic scope revocation before its refresh lease can complete; still-visible and stale-authority cases remain incomplete, and no provider cause or restoration is inferred |
| C17A2g23-local — locally complete | Terminal plan-wide successor promotion | Only a fully completed lifecycle plan may compare-and-swap its exact shared successor root into current state; membership results must bind that receipt, retries are deterministic and competing root changes cannot be overwritten |
| C17A2g24-local — locally complete | Newly visible Google Doc selection | A membership-proven Google Doc under the exact promoted successor enters the existing content/permission custody and current-document CAS path; retries are idempotent and authorization remains deny-by-default |
| C17A2g25-local — locally complete | Guarded newly visible document projection | The exact current new-document selection projects canonical sections and guarded pending-grounding work under locked current heads; authorization/readiness remain closed and stale lineage writes nothing |
| C17A2g26-local — locally complete | Restriction-first tracked refresh | Every validated tracked refresh revokes its file scope before provider I/O; its typed receipt binds that fence and journal completion transactionally rechecks the exact revoked head, so stale stored Evidence cannot remain readable while current permissions are unresolved |
| C17A2g27-local — locally complete | Exact grounded refresh restoration | Only the exact current refreshed selection plus matching complete grounding may project current authority and release every route through C8; ungrounded or superseded refreshes leave the file revoked |
| C17A2g28-local — locally complete | Exact grounded new-document authorization | The membership-bound new-document selection and reconciliation use the same locked current authorization core; only fully grounded current members gain file scope and READY routes |
| C17A2g29-local — locally complete | Pre-promotion tracked continuation | A still-visible tracked action completes with exact custody, revocation and prior document-head proof before shared successor promotion; content selection is deliberately deferred until that successor is current |
| C17A2g30-local — locally complete | Successor-bound tracked refresh V3 | The durable continuation refreshes content and permissions only against the exact promoted current successor and predecessor document head; replay is stable and access remains revoked |
| C17A2g31-local — locally complete | V3 tracked-refresh consumer migration | Reconciliation and authorization accept only the promoted-successor V3 receipt; the executable V2 producer and journal completion path are removed while historical V1/V2 receipt schemas remain readable |
| C17A2g32a-local — locally complete | Restartable single-action Drive worker core | One call leases and completes one supported ordered lifecycle action through existing typed services; selected-root refresh fails before claim, while promotion and post-promotion effects remain uncomposed |
| C17A2g32b-local — locally complete | Durable plan-wide successor stage | One exact custodied successor root is immutably staged per admitted plan only while its prior root remains current; every later membership/root-refresh action can converge on that same receipt |
| C17A2g32c-local — locally complete | Provider-free successor capture and stage-backed actions | Restrictions remain fail-closed before capture; exact retry resumes before provider I/O; successor-dependent actions require the stage and root refresh completes without promotion |
| C17A2g32d-local — locally complete | Stage-backed terminal promotion | Promotion accepts no caller successor, requires complete matching action lineage and selects only the immutable staged receipt while the exact prior is current |
| C17A2g32e-local — locally complete | Restart-safe terminal promotion composition | Final successor-dependent completion promotes immediately; a completed-before-promotion restart converges from durable state, while restriction-only plans need no successor |
| C17A2g32f-local — locally complete | Stage-bound post-promotion acquisition | Tracked and newly visible document acquisition accept no caller successor; they load the immutable stage and require exact action/promotion/current-root lineage before provider I/O |
| C17A2g32g-local — locally complete | Durable post-promotion obligations | Exact promoted journal results derive only tracked-refresh/new-Google-Doc work; ordered leases, expiry recovery and typed completion persist restart state without duplicating promotion authority |
| C17A2g32h-local — locally complete | Retry-stable observation time | First preparation persists one immutable observation time carried by every recovered claim; missing legacy time fails closed rather than changing selection identity across retries |
| C17A2g32i-local — locally complete | Retry-stable permission policy | First preparation freezes one authority-bound permission policy; recovered claims verify and carry it, while a changed or missing policy cannot silently alter selection identity |
| C17A2g32j-local — locally complete | Restartable post-promotion effect worker | One invocation leases one typed obligation, dispatches the existing tracked/new-document acquisition with only frozen claim inputs, persists the exact result and replays idle without composing downstream readiness |
| C17A2g32k-local — locally complete | Restart-safe promotion-to-preparation composition | A completed successor-dependent plan replays exact promotion and idempotently prepares durable effects; restart after promotion cannot lose the obligations, while incomplete/restriction-only plans prepare none |
| C17A2g32l-local — locally complete | Retry-stable source authority revision | Preparation freezes the positive authority revision used by downstream grounding/access; claims and completions retain it, while changed or missing state fails closed |
| C17A2g32m-local — locally complete | Guarded completed-result reconciliation | Completed tracked/new-document results replay in action order under deterministic trusted command IDs into canonical Evidence plus unauthorized pending grounding; no route becomes Think-ready |
| C17A2g32n-local — locally complete | Typed post-grounding readiness inspection | Both authorization paths derive tenant scope from validated reconciliation and report complete only for the exact full guarded work set; the check itself mutates nothing |
| C17A2g32o-local — locally complete | Typed post-grounding authorization worker | Ordered durable completions replay through reconciliation; incomplete exact grounding returns `pending_grounding`, while complete current work delegates to the existing fail-closed authorizer with its frozen source-authority revision. The worker does not run grounding or claim Think |
| C17A2g32p-local — locally complete | Bounded local lifecycle ordering | One provider-free runner orders one lifecycle action, one effect, reconciliation, one shared grounding batch and authorization without a drain loop. Restriction and later restoration use explicit increasing authority revisions, and replay is idle/idempotent |
| C17A2g32q-local — locally complete | Mixed-plan restart and replay | One sanitized plan proves restriction-first ordering, process reconstruction before terminal promotion, separate tracked/new-document effects, both guarded authorization paths and final idle/no-grounding replay |
| C17A3a-local — locally complete | Explicit Drive content coverage | Every exact inventory member receives one deterministic Docs/Sheets/PDF/text/folder/shortcut/unsupported manifest; complete family and unsupported-MIME counts prevent a successful crawl from implying semantic coverage. Content acquisition remains Docs-only |
| C17A3b-local — locally complete | Bounded Google Sheets semantic core | One sanitized structured response yields deterministic workbook/sheet/table blocks with A1 coordinates, displayed values, formulas, locale/timezone and fail-closed identity/overlap/resource bounds. HTTP, custody and Evidence remain absent |
| C17A3c-local — locally complete | Bounded PDF semantic core | Pinned page extraction yields page-addressed text or explicit encrypted/malformed/OCR/limit outcomes; provider download, custody, Evidence and lifecycle remain absent |
| C17A3d-local — locally complete | Exact Sheet/blob acquisition and raw custody | Inventory-issued Sheets use structured API bytes while PDFs/text use exact media bytes; equal metadata fences, principal/current-root checks and deterministic object/broker custody replay bind exact MIME lineage. Permission fencing, canonical projection and lifecycle composition remain absent |
| C17A3e-local — locally complete | Exact Sheet/blob permission custody | Complete permission pages surround the exact file read; changes fail closed and stable pages are custodied against the generic file receipt. Entitlement mapping, canonical projection and lifecycle composition remain absent |
| C17A3f-local — locally complete | Exact mixed-content structural normalization | Custodied Sheets, PDFs and UTF-8 text dispatch through bounded deterministic interpreters into shared document blocks; OCR/encrypted/malformed/empty/limit outcomes remain typed and block-free. Entitlement, canonical projection and lifecycle composition remain absent |
| C17A3g-local — locally complete | Authorized mixed-content occurrence adaptation | Only successful mixed normalization plus exact permission custody and trusted bindings becomes a standard document occurrence and Drive-file Object claim; parked outcomes cannot adapt. Evidence persistence, grounding and lifecycle composition remain absent |
| C17A3h-local — locally complete | Shared canonical mixed-content projection | Exact mixed adaptations enter the existing document normalizer and Evidence ledger; no second writer or schema exists. Routes remain pending and no readiness is claimed; grounding and lifecycle composition remain absent |
| C17A3i-local — locally complete | Guarded mixed-content grounding admission | Projected mixed sections reuse the Drive file Object claim and shared exact-grounding work; disposable PostgreSQL proves pending grounding with no readiness. Positive authorization and lifecycle composition remain absent |
| C17A3j-local — locally complete | Durable mixed-content current selection | Docs and mixed content share one per-file compare-and-swap current head; an exact versioned selection binds root/content/permission/policy lineage and typed readers cannot cross-interpret payloads. Positive authorization and lifecycle composition remain absent |
| C17A3k-local — locally complete | Grounded current mixed-content authorization | The shared Drive authorizer locks and replays the exact mixed selection, requires complete guarded grounding and matching frozen authority revision, then releases routes through the existing coordinator. Lifecycle composition remains absent |
| C17A3l-local — locally complete | Content-family-aware current facade | One discriminated locked current read drives canonical `project_current`, authorization and tracked continuation for Docs or mixed files. Durable post-promotion acquisition/result contracts remain Docs-only |
| C17A3m-local — locally complete | Shared current-file acquisition dispatch | Exact current-root inventory dispatches to Docs or Sheet/PDF/text custody and selection; unusable mixed content becomes a typed parked result retaining exact content/permission receipts. Durable worker-result integration remains absent |
| C17A3n-local — locally complete | Durable promotion-bound file outcomes | The existing post-promotion work table validates, stores and exactly replays one selected/parked acquisition bound to plan/action/file/input/promotion identity. Historical Docs results remain readable; the staged consumer/producer migration must ultimately remove new legacy writes |
| C17A3o-local — locally complete | Unified current-file reconciliation | Selected unified outcomes reuse the locked current adaptation, canonical projector and grounding bridge; parked outcomes terminalize without Evidence, grounding or authorization. C17A3p adds selected authorization; the active legacy producer remains open |
| C17A3p-local — locally complete | Grounded unified current-file authorization | A selected unified result remains pending until its complete generic grounding set finishes, then the existing locked current-selection authorizer releases its routes with the frozen authority revision. Parked remains terminal; active producer migration is still open |
| C17A3q-local — locally complete | Unified post-promotion production and legacy-write retirement | The sole active effect worker acquires Docs/Sheets/PDF/text through the shared current-file service, persists only the unified selected/parked result and replays an identical already-current selection after a crash. Newly visible supported content families are scheduled; folders, shortcuts and unsupported MIME types are not. New legacy completions are rejected while exact historical rows remain readable through their retained consumers |
| C17A3r-local — locally complete | Composed mixed-format lifecycle qualification | Provider-free newly visible Sheet, text-bearing PDF and Markdown fixtures traverse the active worker, unified result, canonical Evidence, guarded grounding and current-selection authorization. An image-only PDF persists an OCR-required parked terminal with no current selection, Evidence, grounding or route. Representative load and live Google remain open |
| C17A3s-local — locally complete | Representative mixed-content load qualification | The real bounded Sheet/PDF/text interpreters replay deterministically over a 120,000-cell Sheet, 250-page text PDF and 5,000,000-character Markdown file while an image-only PDF remains explicitly parked. A content-free local receipt records 2.502 seconds and 148,656,128-byte peak RSS under conservative test ceilings. This is parser/custody evidence only; live Google, concurrency, deployed capacity, OCR and production readiness remain open |
| C17A-live-runner — locally complete | Protected selected-root user-OAuth snapshot, exact local custody and provider-off replay | Injected-provider root/Docs/permission capture, official service-origin contract and byte-identical replay without token/client; no Kafka/S3/deployed claim |
| C17A2…live | Google Drive source certification | Live change-feed/revision behavior, effective-access limits, lifecycle, canonical projection, load and an approved live shadow remain required |
| FF0 — accepted | Fireflies source architecture and certification sequence | Versioned meeting dossier, transcript sections, attributed provider analysis, honest coverage modes, access/lifecycle matrix and provider-free/live proof gates are specified in `fyralis-v1-fireflies-ingestion-plan.md` |
| FF1-local — locally complete | Disabled Fireflies installation/coverage and strict read-only GraphQL boundary | Exact API principal verification, principal-accessible/team coverage types, modern date/list filters, 50-item bounded pagination, GraphQL partial/error rejection, rate-limit retry, sanitized fixtures and scoped architecture rules pass against a loopback mock. No transcript hydration, custody, Evidence, webhook or live-provider claim |
| FF2-local — locally complete | Exact transcript hydration and shared raw custody | Individual transcript responses retain exact query, variable, authority and response lineage and pass restart/duplicate/partial-write/generation proof through disposable S3/Kafka. Only the Fireflies raw topic is active |
| FF3-local — locally complete | Deterministic meeting dossier and bounded transcript sections | Human transcript and provider analysis have independent revisions; Unicode, edited spans, recurring meetings, missing speakers, duration/character limits and exact-custody replay pass without Evidence projection |
| FF4-local — locally complete | Fail-closed canonical meeting document and exact Meeting Object grounding | Human transcript sections persist as pending Evidence, bind by exact transcript ID and remain invisible to ordinary principals. Stable actor IDs/emails are guarded references; no access/readiness/Think claim exists |
| FF5-local — locally complete | Installation-bound current Fireflies authorization | Exact mapped privacy values produce principal-scoped entitlements; narrowing, disconnect and generation change immediately hide immutable stored Evidence. Unknown/incomplete values fail closed, public-link never becomes tenant-wide and no Think route is released. Live raw privacy/share values remain FF-live qualification |
| FF6-local — locally complete | Signed Webhooks V2 and poll/backfill convergence core | Exact bytes are HMAC-verified before parsing; retry-varying delivery time never orders revisions; monotonic `reprocessed_at` controls resend wake-ups; poll/webhook overlap coalesces; hydrated dossier semantics classify duplicate/change/stale/conflict. No public endpoint, durable webhook scheduler, live provider or Think claim |
| FF7-local — locally complete | Separately attributed provider-analysis Evidence | Nonempty processed summaries/action items form an independent document revision bound to the exact transcript and Meeting Object. Every retrievable section says Fireflies-generated/not human speech; current access and revocation apply; human transcript bytes, routing and Think remain unchanged |
| FF8-local — locally complete | Restartable Fireflies lifecycle and representative scale | Shared fenced acquisition retains exact transcript-index request/response lineage before cursor advancement, resumes after custody without page refetch, prioritizes live overlap then services due backfill after the live cycle defers, and never treats absence as deletion. Verified webhooks acknowledge only after exact raw custody. A provider-free poll reaches authorized transcript plus attributed-analysis Evidence with zero Think routes; a content-free 2,000-meeting load receipt records 85,600 sentences, 8,165 section Evidence revisions, 6.701 seconds and 530,432,000-byte peak RSS. No live/provider/deployed-capacity claim |
| GM0 — accepted | Gmail source architecture and certification sequence | Mailbox-local message occurrences, thread binding, attachment children, exact history recovery, owner-only default access, duplicate-copy retrieval fusion and provider-free/live gates are specified in `fyralis-v1-gmail-ingestion-plan.md`; no runtime is added |
| GM1-local — locally complete | Disabled Gmail installation/mailbox authority and strict read-only boundary | Exact `gmail.readonly` scope, OAuth/DWD mode, per-credential mailbox-subject binding, profile verification, repeated-label encoding, bounded message/history pages, increasing history and typed expired-cursor behavior pass against loopback fixtures. No custody, MIME, Evidence, access release or live provider claim |
| GM2-local — locally complete | Exact Gmail message/attachment raw custody | One selected mailbox message and all attachment responses issued by its bounded full-message tree form one generation/history-bound atomic raw bundle. Exact bytes/digests, duplicate replay, partial broker recovery, topic isolation and generation fencing pass through shared custody; no MIME semantics or Evidence |
| GM3-local — locally complete | Bounded deterministic Gmail MIME normalization | Exact sealed bundles replay into stable headers, authored/quoted/signature body regions and attachment descriptors with separate content, mailbox-state, semantic and raw-custody digests; no network I/O or Evidence |
| GM4-local — locally complete | Canonical Gmail message projection and exact grounding | One mailbox-local message document reaches the sole Evidence ledger and binds every section to exact message and thread Objects; guarded header actors do not create Person Objects and routes remain pending |
| GM5-local — locally complete | Mailbox-owner access and retrieval-only duplicate fusion | Current installation authority grants only the selected mailbox owner; restrictive changes hide stored Evidence. Canonical copies stay separate and only visible equivalent copies may fuse in retrieval |
| GM6-local — locally complete for unfiltered coverage | Exact history/full-sync lifecycle | Shared per-mailbox resources custody discovery before mutation work and cursor advancement; label successors, exact deletion, same-history conflicts, expired-marker full resync, ambiguous absence and post-custody restart pass against disposable PostgreSQL. Filtered `q`/`labelIds` lifecycle remains fail-closed pending an exact coverage design; no deployed worker or Think route |
| GM7-local — locally complete | Gmail attachment documents and context | Exact sealed-bundle replay feeds bounded text/PDF child interpretation; unsupported/unsafe children park, selected children retain parent/thread lineage, untrusted-content authority and mailbox-owner visibility with zero Think routes |
| GM8-local — locally complete | Gmail governed lifecycle and representative scale | Each worker leases only its credential-bound mailbox; authenticated-boundary push payloads coalesce into cursor-preserving durable wake-ups while polling remains authoritative. One provider-free cycle reaches owner-visible message/attachment Evidence with zero Think routes, and a content-free 5,000-message/eight-mailbox local load receipt passes without claiming production capacity |
| CAL0 — accepted | Google Calendar source architecture and certification sequence | Subject-and-calendar-local event copies, recurring masters/exceptions, independent CalendarList/Events/ACL sync, subject-first access, visible-only retrieval fusion and provider-free/live gates are specified in `fyralis-v1-google-calendar-ingestion-plan.md`; no runtime is added |
| CAL1-local — locally complete | Disabled Calendar installation/authority and strict read-only boundary | Exact three-scope read authority, OAuth/DWD mode, credential-subject binding, selected calendars/event types, bounded CalendarList/Events/ACL pages, independent `410` and safe ambiguity pass against immutable loopback fixtures. No custody, normalization, Evidence, cursor worker or live provider claim |
| CAL2-local — locally complete | Exact CalendarList, Events and readable-ACL custody | Authority-bound raw bundles preserve exact bytes and independent request/continuation lineage through shared V2 custody; duplicate/partial replay, content collision and generation fencing pass. Only the raw Calendar topic is active; no cursor worker or downstream semantics |
| CAL3-local — locally complete | Deterministic Calendar event/series normalization | Exact custodied Events pages produce stable copy-scoped dossiers with UTC-equivalent timed revisions, exclusive all-day dates, strict recurrence/master/exception classification, sorted guarded people/Drive references, omitted join secrets, closed event types and bounded fail-closed parsing. No Evidence, access, cursor or route behavior |
| CAL4-local — locally complete | Canonical Calendar coordination documents and exact source grounding | Event copies persist as internal-only pending Evidence, exact event/series identities bind through existing `other` Objects, and people/Drive coordinates remain guarded assertions. No schema, broad access, readiness release, model or Think behavior |
| CAL5-local — locally complete | Current Calendar-copy owner authorization and visible-only fusion | Exact credential-subject owner access replaces grounding-only visibility; disablement, replacement, generation/subject/calendar/authority changes revoke already-stored Evidence and stale grants cannot restore it. Strict iCalUID plus semantic-equivalence fusion occurs only after current visibility filtering; no route or Think release |
| CAL6-local — locally complete | Independent Calendar collection lifecycle | Stable CalendarList/Events/ACL resources persist exact immutable/current lifecycle heads by local custodied-page version; typed `410` resets only its fenced collection, exact cancellations/removals/ACL narrowing restrict access, and absence/ambiguous errors never imply deletion. No ACL group/domain expansion, deployed worker, route or Think release |
| CAL7-local — locally complete | Bounded derived recurrence and authorized context selection | A 366-day/result-capped RFC recurrence view overlays exact changed/cancelled exceptions without persistence. Already visibility-filtered Calendar-series and Drive links expand exactly; Fireflies time/participant matches remain labelled hypotheses and address-only matching is rejected. No cross-source fetch, route, model or Think change |
| CAL8-local — locally complete | Governed Calendar lifecycle and representative local scale | Subject-bound workers custody exact typed/raw pages before lifecycle and cursor advancement, replay post-custody crashes without provider refetch, isolate typed sync expiry and treat authenticated watch deliveries only as cursor-preserving wake-ups. A content-free 32-subject/96-resource local receipt records zero model calls and zero ready routes; no public webhook, Google quota or deployed-capacity claim |
| TG0 — accepted | Telegram source/onboarding architecture and certification sequence | One consented user-account session, automatic bulk dialog discovery, rich message/relationship/media semantics, current account/dialog access, operation matrix and Telegram-terms gate are specified in `fyralis-v1-telegram-ingestion-plan.md`; no provider or model access is approved |
| TG1-local — locally complete | Telegram installation/onboarding contracts | Disabled authority, QR/code/2FA state contracts, strict library-neutral process protocol, exact human-account binding, generation fencing and bulk regular-dialog selection pass against immutable sanitized fixtures. DMs require explicit consent and secret chats remain unsupported; no TDLib/session/provider/custody/Evidence runtime exists |
| TG2-local — locally complete | Telegram exact raw custody | Dialog inventory, selected-dialog history and selected-dialog-only update batches preserve exact closed process bytes through shared raw S3/Kafka contracts. Pagination, overlap, duplicate/partial-publish replay, collision and generation fencing pass; only the disposable raw topic is active and no normalization/Evidence/runtime process exists |
| TG3-local — locally complete | Telegram deterministic message/relationship normalization | Exact custodied pages replay into bounded stable dossiers preserving user/chat authorship, edits, formatted-text ranges, replies/topics/forwards/albums/media descriptors, reactions, polls and typed service events. Independent raw/content/relationship/interaction revisions make history/live overlap semantic duplicates without discarding either raw fact; no Evidence, access, runtime process or model route exists |
| TG4-local — locally complete | Telegram canonical documents and exact grounding | Internal-only message occurrences persist through the sole Evidence ledger and bind every inserted section to exact dialog/topic `other` Objects. User/chat/bot/forward/reaction actors remain guarded source assertions; idempotent replay creates no route/readiness work and no end-user access |
| TG5-local — locally complete | Telegram current authorization and visible-only fusion | Explicit DM consent grants only the connected account owner; groups/channels require explicit per-dialog principal audiences. Disablement, session loss, audience narrowing, installation/generation/account mismatch revoke stored visibility, stale grants stay ineffective, and equivalent multi-account copies fuse only after current visibility filtering. Routes remain absent |
| TG6-local — locally complete | Telegram exact lifecycle convergence | Exact custodied message/control facts persist immutable revisions and monotonic per-dimension heads for message edits/deletes, topic state, dialog access/migration/aliases, interactions and media. Same-version conflicts quarantine, exact restrictive facts hide stored Evidence, unavailable media retains its parent, and absence/ambiguous errors remain inert. Lifecycle is mandatory at access; routes remain absent |
| TG7-local — locally complete | Telegram safe media children and bounded conversation retrieval | Exact available text/PDF bytes become separate internal-only child documents with immutable parent/file lineage; protected, unavailable, encrypted, unsupported, empty, OCR-only and over-limit outcomes park without Evidence. Child access copies an exact current parent decision, restrictive updates hide retained children, and reply/topic/album/chronological expansion occurs only after independent current visibility checks. Provider download, routes and models remain absent |
| TG8a-local — locally complete | Telegram governed provider-free owner runtime | A digest-pinned network-isolated mock process proves one long-lived process per account, timeout/crash failure, bounded 100-dialog restart/load telemetry and update-first shared custody/cursor recovery. Post-custody restart performs no provider refetch; official TDLib, sessions, provider behavior, routes and models remain absent |
| TG8b1-native — locally complete | Official TDLib supply chain and bounded JSON ABI | Exact official commit/archive, Debian image, Linux AMD64 target and locally built library are pinned; cold build, ELF/dependency, version and correlated bounded send/receive probes pass without provider access |
| TG8b2a-adapter — locally complete | Official TDLib exact-response adapter/session core | Preserve official native reply/update bytes before translation; prove private encrypted-session bootstrap/reuse, strict bounded process translation, selected-dialog filtering and rich message/edit/delete parity locally without provider access |
| TG8b2b-owner — locally complete | Official TDLib executable owner and interactive authorization | One strict line-framed owner resolves referenced secrets only inside the process, loads the pinned library, reuses the private encrypted session root and drives QR/phone/code/password actions without secret logging. Provider-free loop restart and logical session-root reuse pass; real native session restart is reserved for the separately approved provider test |
| GF1–GF9c-local plus live runner — locally complete | Grafana operational signals, bounded context and governed provider-free runtime | Exact alert/annotation/configuration custody reaches canonical Evidence and current authorization; saved-query-only Prometheus/Mimir context is disabled and access-first; durable replay/restart, least-privilege runtime policy, representative local load and protected capture/replay runner pass with zero model/Think work. Real provider, production capacity and Think remain separate gates |
| C17B…N | Remaining owner-selected additional V1 source rows | Same complete source certification factory; expanded set fixed before P8 |
| C17-backbone-local — locally complete | Closed full-path source capability composition | Every activated full-path source binds one exact source identity to both the raw normalizer and Evidence capability registries; empty, duplicate and stage-drifted compositions fail before I/O. Runtime roles remain disabled and provider/deployment facts remain C19–C21 gates |
| C17-backbone-runtime-local — locally complete | Injected raw-normalizer/Evidence role loop | Only the two non-Think ingestion roles may bind a worker callback; disabled and dependency-unready processes perform no work, idle polls wait, worker failure escapes, and clean shutdown returns. The CLI remains unbound and unavailable pending concrete deployment composition |
| C17-backbone-workers-local — locally complete | Full-path capability-to-worker composition | The admitted source inventory now constructs both existing workers from injected raw object, broker, consumer and PostgreSQL factory ports. Provider-free Jira/Grafana raw dispatch and Jira durable Evidence completion pass without credentials or external services; concrete adapter/environment construction remains unbound |
| C17-backbone-lifecycle-local — locally complete | Ingestion process resource cleanup | The polling role invokes one injected cleanup path after clean shutdown or an escaping worker failure, and both full-path worker factories forward it without changing acknowledgement/retry semantics. Concrete adapter/environment construction remains unbound |
| C17-backbone-adapters-local — locally complete | Strict concrete Kafka/S3/PostgreSQL composition | Role settings validate before secret access or client construction; admitted sources determine exact raw and normalized/control topics; partial and complete resource stacks close safely; database URLs remain callback-resolved. CLI/Helm binding and production infrastructure remain absent |
| C17-backbone-stack-repair-local — locally complete | Pullable immutable Kafka/MinIO qualification stack | The one-shot bucket initializer reuses the pinned MinIO server image's bundled client, removing the unavailable helper-image dependency. Exact compose contracts plus 28 live disposable S3/Kafka/raw-normalizer checks pass and teardown removes all resources |
| C17-backbone-capture-time-local — locally complete | Deterministic timestamped raw-capture contract | Additive V3 raw command/message/receipt custody carries one canonical UTC acquisition timestamp through object storage, Kafka bytes and PostgreSQL attempt replay. Same-identity/different-time conflicts, S3 V3 reads and historical V1/V2 behavior pass. No active source is migrated; each V3 producer/normalizer pair remains a separate source-row gate |
| C17-backbone-jira-authority-local — locally complete | Durable typed Jira installation authority | Immutable credential-free authority generations retain exact project allowlists and accepted access labels; current generic installation generation/digest/enablement fences every reload, while stale, corrupt and cross-authority reads fail closed. No provider or runtime path is activated |
| C17-backbone-jira-v3-local — locally complete | First timestamped full-path source row | Governed Jira capture persists V3 acquisition time and retry intent; the admitted raw stage reloads typed authority and derives deterministic normalization time from custody, while the Evidence stage reloads authority and reaches exact durable pending-grounding replay. Historical V2 remains read-only compatibility; no provider/deployment/Think activation |
| C17-backbone-readiness-local — locally complete | Concrete ingestion dependency readiness | The two concrete factories remain unbound from CLI/Helm but now fail readiness until bounded checks prove their exact owned Kafka topics, configured raw bucket and PostgreSQL connection. Failed startup checks retry; one successful dependency set latches for that process lifetime so delivery throughput does not pay a probe round trip. Worker I/O failures still escape to supervision and a fresh process repeats startup checks |
| C17-backbone-slack-authority-local — locally complete | Durable typed Slack installation authority | Immutable credential-free authority generations retain the workspace, approved history boundary, selected public/restricted conversations, display metadata, consenting user identity and exact access labels required to reproduce normalization. Current generic installation generation/digest/enablement fences every reload; the smaller Evidence authority is derived from this single stored value. No provider or runtime path is activated |
| C17-backbone-slack-v3-local — locally complete | Timestamped Slack full-path source row | Governed poll/file capture persists V3 acquisition time and retry intent, verified signed events bind V3 time to their authenticated request, and current normalization accepts only V3 through one authority-backed capability. Exact raw replay reaches durable pending-grounding Evidence; historical V2 normalization remains readable. No provider/deployment/Think activation |
| C17-backbone-notion-authority-local — locally complete | Discriminated durable Notion authority | Each logical Notion acquisition installation persists exactly one immutable credential-free authority kind: selected pages or selected data sources. Kind, scope and access labels share one canonical digest fenced by the current generic installation; same-generation reinterpretation and cross-tenant reads fail closed. No producer/runtime path is activated |
| C17-backbone-notion-adapter-local — locally complete | Byte-compatible Notion section envelope adapter | Pure page/data-source section adaptation reloads exact typed scope, rejects forged access/identity and reproduces existing document Evidence candidate bytes. The adapter is not registered with the singleton coordinator; aggregate document commit/routing, V3 production and deployment remain absent |
| C17-backbone-notion-custody-v3-local — locally complete | Timestamped Notion governed custody | Current page, data-source and attachment acquisition writes V3 with the first prepared capture time and retry schedule preserved across restart. Page and data-source delivery binders accept V3 while historical V2 remains readable. Complete section emission, aggregate commit, source-row admission and deployment remain absent |
| C17-backbone-notion-affinity-local — locally complete | Aggregate-safe Notion raw partition affinity | Raw custody keeps a unique capture message key for idempotency and accepts a separate trusted partition key. Notion hashes exact tenant/installation/generation plus page or selected data-source family so all resources needed for one aggregate are ordered on one of the configured partitions without collapsing the entire topic to one partition. Reconstruction, aggregate commit and deployment remain absent |
| C17-backbone-notion-page-replay-local — locally complete | Complete V3 page-family reconstruction | A pure verifier accepts only canonical V3 deliveries from one ordered page-family partition, verifies raw bytes and authority, reconstructs per-resource cursor chains from exact provider responses and earns the existing same-revision/topology-complete document plus hosted-attachment inventories. It is process-local: durable assembly, data-source families, aggregate commit, source-row admission and deployment remain absent |
| C17-backbone-notion-data-source-replay-local — locally complete | Complete V3 query/row reconstruction | A pure verifier accepts one ordered selected-data-source V3 family, earns the existing complete query inventory and then requires every returned row's recursive block, declared property-item and byte-equivalent closing-metadata inventories. Extra, omitted, partial or unsupported rows fail before canonical adaptation. Durable assembly, aggregate commit, source-row admission and deployment remain absent |
| C17-backbone-notion-receipt-replay-local — locally complete | Restart from existing V3 custody truth | Serialized V3 custody receipts plus immutable raw objects rehydrate exact one-partition ordered captures after a fresh process, with existing receipt invariants and object digest/length reverified. No duplicate aggregate payload schema or migration is added. Cross-resource family selection, aggregate commit, source-row admission and deployment remain absent |
| C17-backbone-notion-page-fence-local — locally complete | Fail-closed latest page-family selection | For an exact supplied page-family history, only the interval between the two newest metadata observations may become a candidate snapshot. It must earn the existing full inventory; a newer incomplete interval never falls back to older complete custody. Acquisition-state retrieval, data-source fencing, aggregate commit and deployment remain absent |
| C17-backbone-notion-family-read-local — locally complete | Bounded authoritative acquisition-history read | The existing acquisition ledger returns only completed V3 attempts under the current installation/lane and literal family prefix whose confirmed same-partition offsets lie between the two newest completed fence receipts. No unbounded scan, update-time ordering, schema or copied receipt authority is added. Page composition, data-source fencing, aggregate commit and deployment remain absent |
| C17-backbone-notion-page-projection-local — locally complete | Existing aggregate page transaction composition | A narrow application service binds current typed authority and the bounded V3 page family to exact raw replay, existing document/attachment adaptation and the sole Evidence/Object aggregate transaction. Canonical adaptation bytes derive the idempotent command. Initial revision/replay pass; automatic update predecessor, data-source rows, source admission and deployment remain absent |
| C17-backbone-notion-page-lineage-local — locally complete | Automatic first/update/replay page lineage | A content-free tenant-scoped Evidence lookup returns the current revision and its stored predecessor. Page composition uses no predecessor for first insert, the stored original predecessor for exact replay and the current head for a different successor; the locked aggregate commit remains the race check. Data-source rows, source admission and deployment remain absent |
| C17-backbone-notion-data-source-window-local — locally complete | Bounded closed data-source query window | The acquisition ledger selects the prior query cycle plus its descendants from its first query page up to, but excluding, the newest query-cycle start. It requires a terminal prior query and leaves complete row verification to the existing pure verifier. Raw replay/projection, source admission and deployment remain absent |
| C17-backbone-notion-data-source-projection-local — locally complete | Closed-cycle row aggregate composition | A narrow service rehydrates the bounded V3 cycle, requires exact current entitlement coverage for every returned row and projects verified rows in stable order through the existing document/Object transaction with automatic first/update/replay lineage. Absence is not deletion; source admission and deployment remain absent |
| C17-backbone-notion-admission-local — locally complete | Closed aggregate Notion capability | One application capability verifies installation/assertion identity, reloads the exact page or data-source authority kind, checks current allowlisting before authorization lookup and delegates only to the existing aggregate page/row services. Entitlements and projection principals remain injected trusted inputs; no tenant-wide policy is invented. It is deliberately outside the singleton Evidence coordinator and has no deployed worker |
| C17-backbone-notion-operator-authorization-local — locally complete | Persisted single trusted-operator authorization | Each selected page or data source may receive one immutable local operator assignment fenced by tenant, installation generation, authority kind and resource. The governed path requires the exact deterministic resource compartment; data-source rows inherit the selected data source's one audience. Pause, generation drift, missing assignment and changed bytes fail closed. This is a provider-free BYOC bootstrap policy only: no login/session, OIDC, live Notion ACL sync, deployed composition, route release or Think activation exists |
| C17-backbone-notion-aggregate-runtime-local — locally complete | Provider-free aggregate trigger and acknowledgement restart | A dedicated raw-Notion consumer recognizes only exact page metadata and data-source query boundaries, reloads the current generic installation, typed authority and resource-scoped operator assignment, then invokes the sole aggregate projector. A first opening boundary is durably acknowledged as not ready; any other conflict fails without acknowledgement. Aggregate Evidence commits precede offset acknowledgement, and replay after a synthetic acknowledgement failure changes no Evidence or receipt counts. The process composes under the existing Evidence-coordinator lifecycle but remains unbound from CLI, Helm and concrete Kafka deployment |
| C17-backbone-notion-aggregate-adapters-local — locally complete | Strict deployment-unbound concrete trigger transport | A closed runtime contract constructs one manual Kafka consumer for only the raw Notion topic and an explicitly configured aggregate consumer group, reloads the exact installation through a bounded PostgreSQL factory and gates readiness on both dependencies. Disabled settings validate before secrets or resources; missing SASL material and partial construction fail closed; cleanup is deterministic. The aggregate capability remains injected, and no CLI/Helm command, provider client or deployment is activated |
| C17-backbone-notion-aggregate-composition-local — locally complete | One persisted aggregate capability graph | The concrete adapter now owns one raw-object reader and one bounded PostgreSQL factory, from which it constructs the existing acquisition, authority, operator-authorization, Evidence, Object and document-projection services. A stable workspace-level Notion source descriptor is registered only after current authority and resource authorization succeed and before projection; page and data-source logical installations for that workspace cannot drift into different source semantics. Readiness covers Kafka, S3 and PostgreSQL, and partial construction closes resources in reverse order. CLI/Helm activation, live provider access, ACL sync, route release, models and Think remain absent |
| C17-backbone-notion-process-selection-local — locally complete | Explicit independently supervised aggregate workload | Evidence-coordinator process selection defaults to the existing normalized-delivery workload and accepts `notion-aggregate` only as an explicit strict contract value. It constructs exactly one process factory, never multiplexes both consumers in one polling loop and never falls back after selected-workload construction failure. This prevents aggregate traffic from starving singleton delivery while retaining independent restart and scaling. Concrete environment/config loading plus CLI/Helm activation remain absent |
| C17-backbone-notion-process-config-local — locally complete | Secret-free exact workload environment selection | An absent `FYRALIS_EVIDENCE_COORDINATOR_WORKLOAD` preserves normalized delivery. Only exact `normalized-delivery` or `notion-aggregate` values are accepted; empty, abbreviated, case-changed, whitespace-padded and unknown values fail before either concrete factory is constructed. Selection reads no database or transport credential and forwards the unchanged environment only to the selected independently supervised process. CLI/Helm do not yet consume this contract |
| C17-backbone-notion-runtime-env-local — locally complete | Strict selected aggregate dependency configuration | The enabled Notion aggregate workload loads only exact credential-free Kafka, raw S3, consumer-group and database-timeout values, with TLS/HTTPS defaults and explicit loopback-only insecure opt-ins. Raw Kafka and database secrets remain lazy callbacks and are never part of typed configuration. A disabled role requires no dependency configuration or secrets. The resulting environment composition invokes the already-qualified concrete aggregate factory, but no CLI/Helm path calls it yet |
| C17-backbone-notion-cli-local — locally complete | Graceful local command lifecycle | The existing `fyralis role run evidence-coordinator` command binds the aggregate runtime only when the exact workload setting selects `notion-aggregate`; normalized delivery and every other unbound role remain fail-closed. SIGINT/SIGTERM handlers are installed before resource construction, bounded idle waits wake on shutdown, process cleanup runs on exit and readiness probes close constructed resources. Live probes remain configuration-only. Helm/Kubernetes still does not render or activate the aggregate workload |
| C17-backbone-notion-helm-local — locally complete | Separately disabled aggregate deployment authority | The chart renders one independent `notion-aggregate` Deployment/ServiceAccount/default-deny policy using the existing coordinator command plus exact workload selector. Its source-intake, route and Think gates remain false; zero replicas and no secret refs remain the defaults. An explicit enabled render receives strict secure Kafka/S3 coordinates, workload-scoped secret refs, bounded resources/probes and a dedicated database principal limited to current Notion acquisition/authority reads plus aggregate document/Object writes. Pinned Helm and disposable PostgreSQL pass. Target-cluster egress, DNS/CNI, IAM/Secret delivery, live Notion and production activation remain separate gates |
| C18 | Object-resolution semantic hardening | Governed aliases, ambiguity, merge/split/correction, quality and load matrix |
| C19 | Observability, load, backup/PITR, recovery, N/N-1 | Exact expanded-source release-candidate operational gate |
| C20 | Signed target-cluster release | Publication, IAM/network/admission/recovery |
| C21 | Bounded company canary | Exact scope, rollback, observation, explicit Think approval |

Do not merge adjacent boundaries merely because their code is nearby. In particular, do not combine
a new provider, transport, persistence model, identity semantics, and Think activation in one PR.

## 18. Validation ladder for every boundary

```text
contract/unit tests
  -> component tests with fault injection
  -> disposable PostgreSQL/Kafka/MinIO integration
  -> provider-free complete path
  -> representative scale/resource test
  -> approved live-provider shadow with Think off
  -> bounded model-quality canary
  -> target-environment production qualification
```

Report each level separately. A failure or unavailable dependency keeps that level explicitly
non-green even if narrower tests pass.

Every implementation boundary must review:

- correctness and crash consistency;
- secret and customer-content handling;
- tenant/source/install authority;
- current authorization and revocation;
- architecture/import boundaries and donor-import guard;
- canonical compatibility and migration behavior;
- resource ceilings, fairness, cancellation, and shutdown;
- active producer/consumer inventory and obsolete-path cleanup;
- docs, runbooks, journey, decisions, learnings, and TODO status as applicable.

## 19. Replacement and cleanup lifecycle

### Added

- real Kafka/S3 infrastructure adapters and local reference environment;
- persistent capture/control/readiness/access/index job state;
- runnable process composition and operational telemetry;
- governed source capability rows and qualification evidence.

### Modified

- current trial source clients/normalizers are wired through shared custody;
- GitHub code indexing gains deployed job ownership;
- release/chart/database access policies gain only the grants required by each completed boundary.

### Superseded after parity gates

- sealed local trial files as production custody;
- direct trial importers and source-specific composition scripts;
- local encrypted trial vault as the production secret mechanism;
- positive-work assumptions in source/code qualification where code-only refresh is valid.

### Deleted only after proof

- obsolete runtime paths after a repository-wide producer/consumer scan and parity canary;
- temporary flags/dual paths after queues drain and rollback windows close.

### Preserved

- all historical migrations, receipts, failed-run artifacts, qualification reports, fixtures, and
  audit history;
- current Evidence/Object/State semantics and existing downstream batching;
- trial tools that remain explicitly useful as qualification harnesses, clearly separated from
  production runtime.

## 20. Recorded owner direction for implementation

On 2026-09-27, the requesting project/change owner confirmed:

1. Jira Cloud, GitHub Cloud, Slack, and Notion are the initial reference-source wave; multiple
   additional selected source families are also required before final V1 testing;
2. Apache Kafka KRaft plus MinIO is the disposable local reference stack;
3. production contracts remain Kafka- and S3-compatible rather than cloud-vendor-specific;
4. donor code is reference/selective-provenance input only, with no donor runtime imports;
5. the donor client combination is a candidate that C1 must qualify, not an assumption allowed to
   bypass broker/S3 integration proof;
6. Jira remains the first complete governed reference row, followed by GitHub, Slack, and Notion;
7. additional sources begin after the shared backbone and reference wave are functional, but before
   final V1 qualification; each remains separately selected and gated;
8. all new roles and sources remain disabled until their exact gate and external activation are
   separately approved; and
9. initial integration uses exact test-sufficient Object grounding, while stronger actor/entity
   resolution is deliberately postponed until the functional backbone and source paths are complete
   and is still required before final qualification.

Implementation therefore starts at C1. This approval does not select an external company/source,
provide credentials, authorize production infrastructure or data, permit model egress, activate
Think, or approve production deployment.
