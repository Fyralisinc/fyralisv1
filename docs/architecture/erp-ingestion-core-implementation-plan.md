# ERP ingestion core implementation plan and success criteria

- **Status:** proposed, implementation not started
- **Date:** 2026-11-25
- **Implementation base:** `origin/codex/fyralisv1-consolidated@e668d7cd`
- **Architecture:**
  [ERP ingestion core system architecture](erp-ingestion-core-system-architecture.md)

## 1. Outcome

Deliver a provider-free ERP ingestion backbone that proves the same bounded capture can run in a
cloud executor or an outbound-only edge agent and then complete through Fyralis's actual raw,
normalization and canonical boundaries. Models remain disabled. No provider-specific work may begin
until the core gate in section 6 passes and its evidence is reviewed.

The completion claim is deliberately narrow: **provider-free ERP-core qualified**. It does not mean
live-provider, target-deployment or production-qualified.

## 2. Requirement and affected-path inventory

### Requirement

For one approved installation and resource, Fyralis must acquire bounded data from either deployment
profile, preserve exact bytes before cursor advancement, deterministically normalize them, and obtain
a durable downstream outcome without data loss, silent drop or a second canonical writer.

### Existing producers, consumers and active wiring to inventory before code

| Boundary | Producers | Consumers / active wiring | Required treatment |
|---|---|---|---|
| Installation and authority | source onboarding/configuration writers | `PostgresAcquisitionState`, poll workers and secret resolvers | Reuse; do not create a second installation registry. |
| Acquisition work | current native poll/backfill connectors | acquisition leases, prepared attempts and cursor CAS | Extract only the smallest provider-neutral execution seam. |
| Raw capture | current pollers and webhook handlers | immutable object storage and raw broker | Route cloud and edge completion through `RawCaptureCommandV3` and current custody. |
| Raw stream | custody publishers | `raw-normalizer` and raw offset store | Preserve confirmed-outcome-before-offset ordering. |
| Normalized stream | `RawNormalizer` implementations | `evidence-coordinator`, document/control owners and DLQ/redrive | Add one synthetic ERP normalizer; no new canonical store. |
| Durable delivery | canonical consumers | broker offset stores and recovery | Require `DurableDeliveryReceiptV1` before normalized offset commit. |
| Deployment | `poll-backfill`, `webhook-api`, `raw-normalizer`, `evidence-coordinator` | Helm/release policies, access manifests, probes and tests | Reuse roles; add a distinct edge artifact only for the different trust boundary. |

Phase 0 must replace this architectural inventory with exact file, symbol, migration, configuration,
test and proof-artifact lists. Any active producer or consumer using a superseded shape must be
updated or explicitly retired; two accidental architectures are not allowed.

## 3. Synthetic qualification fixture

Implement one strict, deterministic synthetic ERP service. It is a test provider, not a product
connector. It should expose only what the core gates need:

- two isolated synthetic companies;
- explicit resources for parties, products, invoices and inventory movements;
- opaque multi-page cursors and bounded page sizes;
- create, update, cancellation/deletion and access-revocation cases;
- deterministic timestamps and payloads;
- configurable rate limit, credential expiry, malformed page and temporary outage;
- duplicate responses and a cursor/response mismatch fault; and
- a mode reachable directly by the cloud executor and a mode reachable only by the edge network.

The fixture's normalizer emits existing `NormalizedEnvelopeV1` variants with exact raw lineage. It
must not introduce a permanent ERP canonical schema. Fixture data must be fabricated and contain no
real tenant, employee, customer or financial information.

## 4. Implementation phases

### Phase 0 — freeze contracts and executable proof map

Deliverables:

1. record the exact branch base, lockfile identity and relevant baseline checks;
2. inventory every affected producer, consumer, migration, role, secret and release policy;
3. write the crash-injection matrix for all custody and offset boundaries;
4. define the strict synthetic corpus and exact expected counts/digests;
5. agree a versioned capacity profile with numeric page, payload, resource, concurrency and outage
   targets; and
6. decide whether existing acquisition calls can carry both execution profiles or one versioned
   assignment/completion contract is necessary.

Exit gate: the proof map names every requirement in section 6, the exact test or receipt that will
prove it, and every planned addition/modification/retirement. No new schema or service is added in
this phase.

### Phase 1 — smallest cloud executable core

Deliverables:

1. strict synthetic service and provider adapter;
2. one enabled installation, one resource and one live lane using the existing acquisition ledger;
3. a cloud executor that performs one bounded page read;
4. exact `RawCaptureCommandV3` custody and confirmed raw publication;
5. cursor advancement only after the matching custody receipt; and
6. focused component and PostgreSQL/object-store/broker integration tests.

Exit gate: one synthetic page crosses fenced lease/assignment -> provider response -> prepared
attempt -> exact raw custody -> raw publication -> cursor CAS. Injected failures before and after
each boundary recover to one receipt and the expected cursor without an unaccounted provider reread.

Do not build the edge agent, general plugin registry, canonical business projections or push/file
profiles before this gate passes.

### Phase 2 — normalization and durable canonical completion

Deliverables:

1. one deterministic synthetic raw normalizer;
2. normalized, control and malformed/DLQ cases;
3. Evidence snapshot, access transition and lifecycle transition examples using current contracts;
4. durable canonical receipt and normalized-offset recovery proof; and
5. credential-free replay from immutable raw objects.

Exit gate: the exact corpus reaches the existing canonical owner with expected counts and digests.
Raw replay produces byte-identical normalized messages. Every raw input has a normalized, control or
DLQ outcome, and every normalized delivery has a durable completion or quarantine receipt.

### Phase 3 — outbound-only edge execution

Deliverables:

1. an edge artifact with minimal runtime and no central database/broker/object-store credential;
2. outbound authenticated assignment polling and completion upload;
3. encrypted, bounded, fsynced spool with restart recovery;
4. generation/fence/expiry validation before local credential use;
5. duplicate upload and lost-ack idempotency; and
6. operator-visible spool health without raw content.

Exit gate: the private-network synthetic corpus produces the same raw and canonical digests as the
cloud path. Disconnect, process kill and lost acknowledgement preserve every accepted page. A stale
or foreign assignment cannot trigger a provider read or central cursor change.

### Phase 4 — live/backfill, recovery and operational qualification

Deliverables:

1. independent live and bounded backfill resources and cursors;
2. rate-limit and retry scheduling, concurrency caps and backpressure;
3. updates, cancellations/deletions, revocation and reconciliation cases;
4. end-to-end trace correlation and bounded-label metrics;
5. the agreed capacity profile in cloud and edge modes; and
6. versioned, content-free qualification receipts.

Exit gate: the mixed workload passes exact-count restart proof, live work remains schedulable during
backfill, and every acceptance criterion below has a recorded pass or an explicit open result. An
open mandatory criterion keeps the core gate open.

### Phase 5 — closeout and provider-integration handoff

Deliverables:

1. repeat the producer/consumer search and remove any proved temporary bridge;
2. update architecture, operator and deployment documentation from observed behavior;
3. update journey, decision, TODO and learning records as required;
4. record component, provider-free integration and deployment claims separately; and
5. prepare a new provider-integration plan based only on the proved extension seam.

Exit gate: the core review accepts section 6, no obsolete active path remains, and the provider work
is a separate change with its own scope and live qualification gates.

## 5. Verification strategy

### Smallest meaningful checks

- pure contract tests for assignment identity, expiry, generation and digest validation;
- acquisition-state tests for lease fencing, prepared attempts, cursor CAS and rate windows;
- custody tests for object-first, confirmed-publication ordering and conflict handling;
- normalization tests for deterministic bytes, lineage, control and DLQ;
- canonical consumer tests for durable receipt before offset commit;
- edge tests for encryption, spool limits, fsync/restart, duplicate upload and lost acknowledgement;
- provider-free integration against PostgreSQL, S3-compatible storage and broker; and
- deployment checks only for roles, manifests and network paths actually changed.

Do not run frontend or unrelated application suites unless an observed contract dependency requires
them. Do not use passing test count as evidence; map each check to a criterion.

### Mandatory crash points

1. after lease/assignment creation, before provider I/O;
2. after provider response, before capture-attempt preparation;
3. after attempt preparation, before object custody;
4. after object custody, before raw publication;
5. after raw publication, before acquisition receipt/cursor CAS;
6. after normalized publication, before raw offset commit;
7. after canonical commit, before normalized offset commit;
8. after edge spool fsync, before upload;
9. after central custody, before edge acknowledgement; and
10. after authority revocation or generation replacement while old work is outstanding.

For each point, the receipt must name whether provider I/O may repeat, what durable state already
exists, which identity makes replay safe, and the exact final count/digest.

## 6. Core success criteria

The provider-free core is successful only when every mandatory row passes through the actual
production-shaped boundary named below.

| ID | Criterion | Executed proof required |
|---|---|---|
| ERP-C01 | Installation isolation | Two synthetic companies cannot read, dispatch, custody, normalize or deliver each other's resource. Cross-tenant and cross-installation attempts fail closed. |
| ERP-C02 | Generation fencing | A stale generation is rejected before credential resolution/provider I/O and cannot store bytes or advance a cursor. An outstanding old assignment remains rejected after restart. |
| ERP-C03 | Bounded acquisition | Every assignment has explicit resource, page/record/payload bounds, expiry and one live/backfill lane. Oversized or out-of-scope results are contained with a typed outcome. |
| ERP-C04 | Exact raw custody | Stored bytes equal the provider/edge bytes by SHA-256 and length. Raw message identity and object receipt match `RawCaptureCommandV3`. |
| ERP-C05 | Cursor-last ordering | At every acquisition crash point, cursor state remains unchanged until object custody and raw publication are confirmed. Final recovery reaches the exact expected cursor once. |
| ERP-C06 | Idempotency and conflict | Repeating one capture identity with identical bytes returns the same durable result. Reusing it with different bytes is quarantined/conflicted and never overwrites custody. |
| ERP-C07 | Deterministic normalization | Credential-free replay of each raw object produces byte-identical normalized/control/DLQ output with exact raw lineage and producer versions. |
| ERP-C08 | No silent drop | Every accepted raw message has at least one confirmed normalized, control or DLQ publication; every normalized message obtains a durable delivery or quarantine receipt. |
| ERP-C09 | Canonical ownership | The existing canonical owner is the only durable Evidence/projection writer. Acquisition, edge and normalizer processes cannot write canonical state or call Think. |
| ERP-C10 | Offset recovery | Stops after normalized publish and after canonical commit recover without lost or additional semantic records; offsets advance only after matching receipts. |
| ERP-C11 | Cloud equivalence | The complete synthetic corpus passes through the cloud executor with exact expected raw and canonical counts/digests. |
| ERP-C12 | Edge equivalence | The same corpus through the edge agent yields the same raw and canonical counts/digests as cloud execution. The edge holds no central store or broker credential. |
| ERP-C13 | Edge outage safety | Disconnect, edge restart and lost acknowledgement retain encrypted spooled bytes and later drain exactly once. Capacity exhaustion stops new capture before data loss and raises an operator condition. |
| ERP-C14 | Live/backfill independence | Live and bounded backfill cursors cannot overwrite each other. Under the agreed mixed workload, live work continues within its agreed scheduling bound while backfill progresses. |
| ERP-C15 | Provider failure behavior | Rate limit, credential expiry, malformed response, timeout and terminal denial each produce the agreed bounded retry or action-required result without busy-loop or cursor movement. |
| ERP-C16 | Lifecycle and access | Update, cancellation/deletion and access-revocation fixtures reach the supported existing transition contracts; current trusted authority is reloaded before release. |
| ERP-C17 | Security and privacy | Secret values and raw business payloads are absent from ordinary logs, metrics and content-free receipts. Transport, raw objects and edge spool use the approved encryption boundaries. |
| ERP-C18 | Operability | A capture can be traced from installation generation through resource, lease, attempt, raw object/message, normalized output and durable receipt. Lag, age, failures, DLQ and spool health are measurable with bounded labels. |
| ERP-C19 | Capacity profile | The versioned numeric workload agreed in Phase 0 passes in both profiles without unbounded memory/spool growth, starvation or correctness drift. Results report throughput and lag; they do not claim a production SLO beyond the tested profile. |
| ERP-C20 | Clean replacement lifecycle | Global search finds one active acquisition/custody/normalization/canonical route for the core. Every temporary bridge is removed or has an owner, removal evidence and exact cleanup gate. Historical migrations and receipts remain intact. |

### Claim ladder

| Claim | Evidence | Status at plan creation |
|---|---|---|
| Component-correct | focused contract/state/custody/normalization/edge checks | not run |
| Provider-free integrated | synthetic corpus through database, object store, broker and canonical owner | not run |
| Deployment-qualified | target container/network/secret/storage topology and restart proof | not run |
| Live-provider qualified | a separately authorized provider-specific run | outside this plan |
| Production-qualified | real operating window, monitoring, runbooks, capacity and incident evidence | outside this plan |

Passing the provider-free gate must not be relabelled as either of the last two claims.

## 7. Planned lifecycle accounting

Exact paths are fixed in Phase 0; this is the high-level change budget.

### Add

- strict synthetic ERP service, corpus, adapter and normalizer;
- the minimum assignment/completion contract only if current calls cannot serve both profiles;
- outbound-only edge artifact and encrypted spool;
- focused component/integration/deployment checks; and
- versioned content-free qualification receipts.

### Modify

- the existing acquisition composition and `poll-backfill` wiring for the provider-free executor;
- current raw-normalizer dispatch for the synthetic source;
- role/deployment configuration only where the proved runtime requires it; and
- architecture, runbook and engineering records at closeout.

### Supersede

- no current runtime is known to require supersession;
- if implementation discovers provider-local checkpoint advancement before custody or a direct
  canonical shortcut, replace it in the same change and inventory every caller.

### Retire or delete

- no historical migration, raw object, receipt, failed-run bundle or provider connector;
- remove temporary dispatch bridges when both execution profiles use the final seam and the global
  producer/consumer search finds no caller.

### Preserve deliberately

- existing native source connectors and source-owned onboarding;
- acquisition ledger, raw-custody and normalized-envelope compatibility where sufficient;
- one canonical writer per existing record kind;
- current access/authority checks, DLQ/redrive and release controls; and
- all historical evidence.

### No change in the planning slice

- runtime code, contracts, schemas, migrations, configuration, tests, proof artifacts and deployed
  services. This branch documents the intended change only.

## 8. Stop conditions

### 2026-11-25 implementation review amendment

Actual provider-free implementation exposed two necessary native-boundary changes beyond the
initial no-migration expectation. Existing fresh resource-scope reads require only `SELECT` on
`connector_runtime.ingestion_resources` for the existing `identity-repair-redrive` role. The existing
canonical and authority roles remain separate; unrelated release-inventory debt is not admitted.

Durable C15 attempt bounds cannot use process-local counters: restart would reset the same capture's
budget, while existing raw attempts require response bytes and therefore start too late. Add one
forward-only idempotent native-resource column `provider_attempts_for_cursor` bounded 0–3, fenced
reservation before provider I/O, reset in the successful cursor CAS, and an explicit synthetic
operator-correction reset. Reserve outside held SHARE guards, then validate fresh authority before
I/O; unused reservations count conservatively. No table/schema/registry or second acquisition owner
is added. New concurrent/fresh-process/exhaustion/correction gates must pass with the final native
cloud/edge qualification. Preserve all earlier migrations and receipts. Exact lifecycle and affected
call sites are in `docs/reports/erp-ingestion-core-20261125.md`.

An independent implementation audit also found Python-only synthetic release checks left the
existing SQL current-authority guard bypassing the new source. Add forward migration058 with a
synthetic branch in that same invoker-rights guard, retaining every existing provider branch. Fresh
direct Evidence reads and outbox claim/ACK must reject native authority/resource withdrawal before
reevaluation, with unaffected-positive proof. Existing current-authority reader roles receive only
the required resource-scope metadata SELECT; no security-definer, writer, table or service is added.
Exact consumers/lifecycle and the named finding's gates are recorded in the implementation tracker.

Stop and amend the design before coding if the work proposes:

- a second raw store, canonical writer or ERP-specific PostgreSQL landing schema;
- a provider registry before the synthetic adapter proves more than one implementation is needed;
- cursor advancement before central custody receipt;
- direct edge access to central PostgreSQL, broker or object storage;
- a generic business schema invented from one fixture;
- an ingestion-time model call;
- unbounded payloads, retries, spool growth or historical ranges; or
- a live or production claim based only on the provider-free fixture.

Any justified deviation must identify the violated assumption, affected producers/consumers,
replacement lifecycle and new executable gate before it lands.

### 2026-11-25 observed usable-leader provisioning amendment

The fixed mixed workload exposed broker6 NOT_LEADER_FOR_PARTITION retries after successful topic
metadata/leader/ISR checks. Actual read-only ListOffsets predicted usable leadership and removed
those first-publication retries without publishing warmup data. Extend the existing native topic
provisioner to await usable offsets for its declared partitions within the existing admin timeout;
preserve catalog/partition/replica/security/return contracts and reject unauthorized errors. No
new broker, role, grant, schema, service or source budget is authorized. Retain cold setup time in
the complete-operation result and require controlled and actual-native readiness witnesses before
repeating the unchanged full capacity gate. This is a Phase4 observed dependency correction.

### 2026-11-25 observed ordered-transport composition amendment

Native three-partition semantic execution exposed snapshotv1 after same-item cancelv3. Existing
authority rejection is correct. Pass stable ERP resource/lane affinity at the existing raw
custody publisher, and use a per-delivery broker binding at the existing RawNormalizerWorker
boundary so normalized authority variants, empty controls, DLQ and explicit redrive preserve
the validated raw partition. Keep message identities/payload schemas and unrelated providers
unchanged. This authorizes only the smallest optional native transport-composition seam needed
for that existing ordered-traffic requirement, not a new registry/worker/model or stale bypass.
Require actual multi-partition and both complete matched profiles under unchanged numeric bounds.


### 2026-11-25 observed fenced-position read amendment

The unchanged complete edge workload still exceeded2s after transport/share corrections. Its
issuance/completion path rereads the same leased resource/cursor through two native connections.
Reuse existing assert_lease where only the cursor is needed; add one existing-ledger combined
resource/cursor read where both are required, preserving current-installation SHARE, lease expiry,
proof/fence and later fresh provider/custody/write guards. Require actual SQL/connection counts,
equal state and fresh denial/correction plus the same complete profile. No cache, new state owner,
DTO field, schema, migration, role, secret, provider allowance or target change is authorized.
