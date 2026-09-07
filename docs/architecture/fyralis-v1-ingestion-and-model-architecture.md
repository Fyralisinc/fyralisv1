# Fyralis V1 ingestion and model-layer architecture

- **Audience:** newly hired engineering leads, senior engineers, security reviewers, and operators
- **Last reviewed against repository code:** 2026-09-07
- **Status:** engineering-lead review draft; no implementation authorization follows from this file
- **Governing ingestion plan:**
  [`../plans/fyralis-v1-ingestion-production-readiness-plan.md`](../plans/fyralis-v1-ingestion-production-readiness-plan.md)
- **Detailed Phase 0 contracts:**
  [`../plans/fyralis-v1-ingestion-phase0-implementation-map.md`](../plans/fyralis-v1-ingestion-phase0-implementation-map.md)
- **Temporary Slack/Notion trial:**
  [`../plans/fyralis-v1-slack-notion-expedited-live-trial-plan.md`](../plans/fyralis-v1-slack-notion-expedited-live-trial-plan.md)
- **Proposed expedited Jira trial:**
  [`../plans/fyralis-v1-jira-expedited-trial-integration-plan.md`](../plans/fyralis-v1-jira-expedited-trial-integration-plan.md)

## 1. Purpose and authority

This document explains the intended complete Fyralis V1 path from an external source to durable
Evidence, grounded Objects, Think, Object-local State, and cited answers. It also explains what is
already executable, what remains proposed, and where security or external qualification is still
required.

It is a system map, not a replacement for contracts, migrations, ADRs, tests, or the governing
production-readiness plan. When they disagree, use this order of authority:

1. current code, migrations, and executable tests;
2. accepted decisions in `docs/learnings/decisions.md`;
3. the governing production-readiness plan and Phase 0 implementation map;
4. this explanatory architecture document.

The document uses three labels:

- **Implemented** means code and focused proof exist in this repository. It does not automatically
  mean deployed, live-provider qualified, or production approved.
- **Proposed** means the design is recommended for the next production boundaries but has not yet
  been implemented or accepted merely by appearing here.
- **External gate** means repository work alone cannot prove the requirement. Real infrastructure,
  credentials, company scope, security authority, or production operation is needed.

## 2. The system in one page

Fyralis turns source records into a continuously updated, evidence-grounded company model.

```text
External source
  Slack | Notion | Jira | future source
        |
        v
Trusted installation and scope
  tenant + source instance + generation + allowed resources + credential reference
        |
        v
Read-only acquisition
  webhooks and/or bounded poll/backfill
        |
        v
Immutable raw custody                         [S3-compatible object store]
  exact provider bytes + digest
        |
        v
Raw delivery                                 [Kafka-compatible transport]
  authority + object reference, no raw body
        |
        v
Deterministic source normalizer
  strict NormalizedEnvelopeV1 or control/DLQ outcome
        |
        v
Normalized delivery                          [Kafka-compatible transport]
        |
        v
Trusted Evidence coordinator                 [PostgreSQL transaction]
  reload authority -> pure adapter -> derive command -> append Evidence
  -> create guarded route -> persist pending-grounding work and custody receipt
        |
        | normalized delivery may now be acknowledged
        v
Exact Object grounding
  source-grounded primary claim + literal mentions + actor provenance
        |
        v
Current authorization and lifecycle gate
  deny by default -> READY_FOR_THINK only when current authority permits it
        |
        v
Existing Evidence route outbox
  ASSIMILATE for an initial head | RECONCILE for a newer head/correction
        |
        v
Existing Think-bearing workers
  authorized Retrieval -> Semantic Loop -> trusted admission -> atomic State/Memory effects
        |
        +------------------------------+
        |                              |
        v                              v
Object-local State and Investigations  Canonical Memory where explicitly enabled
        |                              |
        +---------------+--------------+
                        v
             State-backed, Evidence-cited answers
```

The most important separation is this:

```text
ingestion custody complete != semantically ready != Think complete
```

The normalized transport can be acknowledged after durable
`EVIDENCE_STORED_PENDING_GROUNDING`. Object resolution, access readiness, route claim, model calls,
and State changes happen later. A model outage therefore does not hold source acquisition or Kafka
custody open.

## 3. Product concepts and ownership

### 3.1 Signal

A signal is the source-side fact or record Fyralis observes: a Jira issue description, Slack
message, Notion page revision, document entitlement change, or lifecycle event. “Signal” is useful
product language but is not one canonical storage type.

### 3.2 Raw record

The exact provider response bytes captured before Fyralis interprets them. Raw records are retained
for replay, audit, parser upgrades, and incident diagnosis. Raw content belongs in object storage,
not in Kafka message bodies or log fields.

### 3.3 Normalized envelope

`NormalizedEnvelopeV1` is the strict internal transport contract between provider-specific
normalization and source-neutral ingestion. It carries normalized source semantics plus raw lineage
and producer versions. Its tenant, source, and command values are assertions until the consumer
checks them against trusted installation authority.

### 3.4 EvidenceCandidate and Evidence

An `EvidenceCandidate` is the stable, source-neutral input to the Evidence Ledger. Its canonical
bytes deliberately exclude volatile transport and processing metadata. The Evidence Ledger is the
only canonical writer and independently validates identity, revision behavior, payload digest,
head movement, and semantic route creation.

Evidence is immutable. A new source revision appends another Evidence record; it does not update
the old row. Access and lifecycle changes are overlays, not edits to Evidence history.

### 3.5 Object

An Object is a canonical company entity such as a Company, Project, System, Repository, Person, or
Vendor. The Object Registry owns identity, exact source references, aliases, merge history, and
Evidence bindings.

### 3.6 State

Object-local State is compact, versioned semantic understanding about an Object. State is not a
copy of Evidence and is not itself the raw source of truth. Each State version has immutable
formation lineage that identifies the authorized Evidence, prior State, Objects, semantic run, and
other issued context that informed it.

### 3.7 Think

“Think” is product language for the existing Semantic Loop invoked by assimilation and
reconciliation workers. There is no separate Think queue, service, or deployment in the accepted
runtime model.

## 4. Repository and dependency architecture

Fyralis V1 is a modular monolith: one repository, dependency lock, version, release image, Helm
chart, and PostgreSQL database, with independently scalable process roles.

The core dependency order is implemented and enforced:

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop
  -> workflows -> answering -> app
```

An arrow means that a component on the right may import the public package on the left. Cross-
component imports use `fyralis.<component>` public exports rather than internal modules.

The adapter boundaries are:

```text
ingestion  -> foundation, evidence
connectors -> foundation, evidence, ingestion
providers  -> foundation, semantic_loop
evaluation -> public contracts and explicitly exported test/composition surfaces
app        -> composition root; may assemble all public components
```

Additional scoped rules are implemented:

- `connectors.jira` cannot import `evidence`; production Jira output must cross the normalized
  ingestion boundary.
- `connectors.slack` and `connectors.notion` cannot import Evidence, Objects, Workflows, or App.
- runtime imports rooted at `fyraliscore`, `services`, `lib.shared`, or `lib.observability` are
  rejected.
- no core component imports `connectors` or `ingestion`.
- the application layer is the only place allowed to assemble provider acquisition, transport,
  canonical storage, and Think.

The machine-readable authority is `architecture/dependencies.json`; the executable guard is
`scripts/check_architecture.py`.

### 4.1 Why this shape matters

A source package must not be able to write Evidence directly, choose a model, create an Object, or
release a semantic route. Conversely, the model layer does not know about provider credentials,
HTTP APIs, Kafka, or raw object storage. This keeps source integration replaceable and prevents an
untrusted provider payload from gaining canonical or semantic authority.

## 5. Current implementation versus the production target

| Area | Current repository state | Production target |
| --- | --- | --- |
| Normalized contract | **Implemented:** strict V1 codec, canonical bytes, fixtures, command separation | Retain V1; add N/N-1 reader/writer policy before V2 |
| Jira acquisition | **Implemented locally:** loopback mock, sanitized fixtures, bounded read-only poll/backfill | Live-qualify one approved Jira site and scope |
| Raw custody | **Implemented locally:** ports and deterministic memory fakes | Durable S3-compatible store, Kafka-compatible broker, persistent leases/checkpoints |
| Normalization delivery | **Implemented locally:** raw verification, Jira normalization, memory broker/offset proof | Durable raw/normalized/control/DLQ topics and operated redrive |
| Evidence coordinator | **Implemented locally:** PostgreSQL Evidence/pending-grounding handoff | Source-neutral adapter dispatch, Kafka offset composition, production isolation/RLS |
| Route fence | **Implemented:** `source_ingestion_v1` routes require current `READY_FOR_THINK` | Preserve and recheck at claim, pre-model, and final admission |
| Object grounding | Existing exact Object primitives; temporary trial grounding exists | Durable governed source claims, exact resolution, correction/redrive |
| Mutable authorization | Document entitlements exist; ordinary Evidence lacks the full proposed overlay | Append-only installation/project/item authorization and lifecycle heads |
| Think | **Implemented:** assimilation, reconciliation, Retrieval, Semantic Loop, trusted admission | Compose roles only after Phase 5 security gate and explicit activation |
| Slack/Notion | **Implemented as a temporary sealed local/company-trial lane** | Move source clients/normalizers onto the governed production path, then retire trial custody/vault/composition |
| Deployment | Wheel/image/chart, roles, migration/recovery contracts implemented locally and fail-closed | Signed exact image, target-cluster, IAM/CNI/DNS, RLS, rollout, PITR and recovery qualification |

No source currently has an end-to-end production-approved path. The temporary Slack/Notion lane is
valuable trial evidence, but it intentionally bypasses the still-unimplemented S3/Kafka/current-
authorization production stages and must not be mistaken for the final architecture.

## 6. Proposed source-extension model

The production architecture should use a small static registry assembled by `fyralis.app`, not a
runtime plugin loader or provider-selected class name.

Each supported source/resource row consists of four independently owned pieces:

| Piece | Owner | Responsibility |
| --- | --- | --- |
| Installation policy | `app` plus deployment configuration | Trusted tenant/source identity, generation, enabled resource rows, allowlist, credential reference, capability versions |
| Acquisition client | `connectors.<source>` | Read-only provider API/webhook behavior and provider-specific error classification |
| Raw normalizer | `connectors.<source>` | Exact raw bytes to strict normalized envelope/control records |
| Evidence adapter | `ingestion.<source>` | Pure normalized envelope to candidate, typed primary claim, and trusted command assertion check |

The application registry binds these pieces to an audited source/resource capability row. The
incoming event may select only a registered source instance; it cannot name an import path,
normalizer, adapter, descriptor, access policy, or model behavior.

### 6.1 Proposed package layout

```text
src/fyralis/
  connectors/
    api.py                         # source acquisition contracts
    runtime/
      custody.py                   # source-neutral raw custody orchestration
      normalization.py             # source-neutral raw delivery orchestration
      checkpoints.py               # proposed persistent leases/cursors
      authority.py                 # proposed installed-source lookup contracts
    transports/
      object_store.py              # proposed S3-compatible implementation
      kafka.py                     # proposed Kafka-compatible implementation
    jira/
      client.py
      poller.py
      normalizer.py
      types.py
    slack/                         # promoted one resource class at a time
    notion/                        # promoted after document/access qualification

  ingestion/
    types.py                       # normalized envelope and typed source claims
    wire.py                        # version dispatch and deterministic wire bytes
    commands.py                    # trusted command derivation/verification
    api.py                         # source-neutral adapter protocol/results
    jira.py                        # pure Jira adapter; source I/O prohibited
    coordinator.py                 # source-neutral normalized delivery coordinator
    outcomes.py                    # custody and quarantine outcomes
    readiness.py                   # proposed readiness state machine
    authorization.py               # proposed current authority evaluator

  app/
    ingestion.py                   # proposed static registry and role composition
    worker.py                      # existing role process boundary
    settings.py                    # existing strict role settings
```

These filenames are a proposed implementation map, not permission to create all of them at once.
Each production PR should add only the file and dependency surface required by its executable gate.

### 6.2 Capability rows, not source-wide claims

A connector is enabled as a matrix row:

```text
source + resource type + acquisition mode + revision mode + access class + content shape
```

For example, “Slack is supported” is too broad. These are distinct rows:

- Slack public-channel messages through history pagination;
- Slack private-channel messages through a consenting user installation;
- Slack direct messages;
- Slack file content;
- Slack edits/deletes;
- Slack enterprise exports.

Each row has its own provider facts, permissions, lifecycle behavior, recovery tests, security
review, and activation switch.

### 6.3 Proposed implementation order

The recommended production reference row is Jira issue descriptions first because it is structured,
has an immutable native issue ID, has a natural Project primary Object, and already has the deepest
provider-free contract coverage. This remains pending confirmation of a real pilot company, Jira
site, projects, authentication, permissions, and history behavior.

After the architecture works end to end for one row:

1. add Slack public-channel messages;
2. qualify Slack private channels and DMs as separate access rows;
3. add Notion only after mutable document sections, page removal, sharing/entitlement changes, and
   large-document policy pass their own gates.

The likely source-specific primary-subject seams are below. Only the Jira contract is already
specified; the Slack and Notion rows are design candidates requiring their own contracts.

| Source record | Candidate primary subject | Exact authority input | Main unresolved risk |
| --- | --- | --- | --- |
| Jira issue description | Owning Project | Immutable Jira project ID | Live revision, move, delete, and inventory behavior |
| Slack public message | Conversation/channel Object | Immutable Slack conversation ID | Edit/delete history and membership changes |
| Slack private/DM message | Selected private conversation Object | Conversation ID plus consenting installation/user authority | Per-user visibility, membership revocation, and participant privacy |
| Notion page/block | Page/document Object | Immutable Notion page ID and parent topology | Mutable section removal, inherited sharing, moves, and large-document revision policy |

## 7. Trusted installation and authority

Every source instance is installed out of band under trusted control. The durable installation
record must own:

- `tenant_id`;
- stable `source_instance_id`;
- provider type and resource capability rows;
- connector installation ID;
- monotonic installation generation;
- active/inactive state;
- exact allowed native resource IDs;
- authentication mode and an external secret reference, never a secret value;
- provider/source authorization version;
- selected source descriptor and revision capability;
- selected normalizer, grounding, and access-policy versions.

The installation generation fences stale workers after credential or configuration rotation. A
generation-only rotation does not change Evidence identity. A true provider-site move, tenant
change, or revision-capability change requires a new source instance so old identity cannot be
silently reinterpreted.

### 7.1 Secret flow

```text
managed secret store
       |
       v
webhook-api or poll-backfill role only
       |
       +-- provider request
       `-- redacted health/diagnostic result
```

Connector credentials never enter raw Kafka records, normalized envelopes, PostgreSQL Evidence,
Think prompts, receipts, logs, command lines, or model-provider configuration. Model credentials are
available only to Think-bearing roles. Migration credentials are available only to the migration
job.

## 8. Stage-by-stage ingestion flow

### 8.1 Installation and activation

1. An operator creates a disabled source installation using an external secret reference.
2. Fyralis validates configuration and discovers only resources visible to the approved authority.
3. The operator reviews immutable native resource IDs and selects exact scope.
4. A provider-free or live qualification gate proves the selected matrix row.
5. Source intake is enabled independently from route release and Think.

Activation is deliberately three-part:

```text
source intake switch | route release switch | Think worker switch
```

Turning on acquisition cannot implicitly turn on model calls.

### 8.2 Acquisition

The acquisition role receives a lease for one installation/resource scope and performs bounded,
read-only work:

- webhook verification and capture, where supported; or
- poll/backfill with explicit page size, history boundary, request timeout, retry budget, and rate-
  limit handling.

The provider cursor is not committed merely because an HTTP request succeeded. Every returned raw
page must first cross raw custody.

Acquisition errors are typed. Authentication failure, rate limiting, timeout, malformed response,
and access-or-existence-unknown have different retry/operator behavior. In particular, `403`, `404`,
or an absent polling result is not deletion proof.

### 8.3 Raw custody

For each provider page or webhook body:

1. calculate the exact byte digest;
2. conditionally write immutable bytes to the object store;
3. verify the object-store receipt matches key, digest, and length;
4. publish a compact raw message containing trusted capture authority and the object reference;
5. wait for broker confirmation and verify its receipt;
6. only then compare-and-set the provider cursor/checkpoint under the same generation and lease.

```text
object persisted -> raw message broker-confirmed -> provider cursor committed
```

If the process crashes after object storage, replay reuses the identical object. If it crashes after
broker confirmation but before cursor commit, a duplicate raw message is acceptable; later stages
are idempotent.

### 8.4 Raw normalization

The raw-normalizer role consumes one raw message and:

1. strictly decodes the versioned message;
2. loads the referenced object;
3. verifies content digest and length;
4. invokes the statically selected source normalizer;
5. emits one or more deterministic normalized envelopes or typed control outcomes;
6. publishes every output with broker confirmation;
7. commits the raw offset only after all required outputs are confirmed.

Malformed messages, missing/corrupt objects, and rejected normalization produce a metadata-only DLQ
record. Raw or normalized content must not leak into ordinary logs or DLQ payloads.

```text
normalized/control/DLQ broker-confirmed -> raw offset committed
```

The normalizer performs structural interpretation, not semantic inference. It may reconstruct
Notion block text or Jira ADF deterministically, but it does not summarize with an LLM, infer
entities, decide business importance, or create State.

### 8.5 Normalized envelope contract

The envelope has a strict common header:

```text
schema_version
record_kind
authority_assertion
raw_lineage
producer_versions
command_domain
command_id_assertion
normalized_at
payload
```

The payload is a discriminated union:

| Record kind | Meaning | EvidenceCandidate? |
| --- | --- | --- |
| `evidence_snapshot` | Source item content at a revision | Yes, through a pure adapter |
| `access_transition` | Installation/project/item permission change | No |
| `item_lifecycle_transition` | Delete, retract, move, restore | No fabricated tombstone |
| `project_lifecycle_transition` | Project removal or restoration | No per-item security fan-out |

Unknown fields and unsupported versions are rejected. V1 uses deterministic UTF-8 JSON, NFC string
normalization, UTC microsecond timestamps, sorted keys, and schema-defined list ordering.

### 8.6 Three canonical byte domains

The architecture intentionally keeps three identities separate:

| Domain | Includes | Excludes | Used for |
| --- | --- | --- | --- |
| Normalized wire bytes/digest | Payload plus raw lineage, producer and delivery metadata | Nothing present on the wire | Exact transport custody and codec compatibility |
| EvidenceCandidate bytes/digest | Stable source identity, revision, content, timestamps, locators, arrival access, stable attributes | Kafka/raw lineage, normalized time, build telemetry, command, installation generation | Canonical Evidence payload integrity |
| Command basis/ID | Trusted tenant, source instance, source item key, revision key, command domain | Content, access, primary claim, raw lineage, telemetry | Idempotent intent and conflict detection |

Volatile raw lineage may change the wire digest while producing identical Evidence and command.
Same source revision with different stable content keeps the command ID but changes the candidate
digest, producing an explicit conflict rather than a silent duplicate.

### 8.7 Trusted adapter and command derivation

The normalized consumer reloads the installation and active Source Descriptor. It verifies:

- installation is active;
- installation ID/generation and source type match;
- tenant and source assertions match trusted values;
- the resource is currently allowlisted;
- descriptor and revision capability are current;
- normalized and adapter versions are accepted.

Only then does it invoke a pure source adapter. The adapter returns an `EvidenceCandidate`, candidate
digest, typed primary Object claim, locally derived append command, and command-basis digest. It
does no I/O and has no Object, workflow, or model dependency.

The append command is derived from:

```text
fyralis.evidence.append.v1
+ trusted tenant ID
+ trusted source instance ID
+ source item key
+ revision key
```

The producer's command assertion is diagnostic. It must match, but it can never select the local
command or authority.

### 8.8 Evidence append and durable custody handoff

The Evidence Ledger atomically decides whether the candidate is:

- the initial head: append and route `ASSIMILATE`;
- a valid newer head: append and route `RECONCILE`;
- historical: append without a current semantic route;
- a revision gap/conflict: preserve the anomaly without ordinary Think work;
- an exact duplicate: reuse canonical state;
- the same identity with different stable payload: reject as conflict.

For a routed initial/head-advance record, the coordinator durably establishes:

- canonical Evidence and append result;
- exactly one guarded Evidence route;
- command receipt with exact basis and candidate digest;
- normalized delivery/raw lineage receipt;
- one uniquely keyed grounding/readiness work item;
- initial readiness `PENDING_GROUNDING`;
- immutable `EVIDENCE_STORED_PENDING_GROUNDING` custody outcome.

Only after all of those agree may the normalized Kafka offset commit.

```text
durable Evidence handoff receipt -> normalized offset committed
```

The route is created with permanent policy `source_ingestion_v1`. Every current claim path checks
that policy and returns no work until a current `READY_FOR_THINK` decision exists.

### 8.9 Duplicate delivery and recovery

A duplicate does not trust the previous “duplicate” label. It revalidates current installation
authority, rebuilds the candidate and typed claim, and re-derives all digests and the command. It
then reloads the original Evidence, route, command receipt, and readiness work.

A matching duplicate may:

- fill a missing matching work item after a crash;
- fill a missing matching delivery receipt;
- add lineage for a different Kafka delivery;
- acknowledge while grounding remains pending.

It may not create another Evidence, route, or grounding work item. A mismatch in exact command
basis, candidate digest, Evidence ID, route, primary claim, or authority pins is quarantined.

## 9. Grounding actors and entities

Grounding has three distinct relationship classes. They must not be collapsed.

### 9.1 Source-grounded primary Object claim

This is an authoritative source relationship independent of literal text. For Jira, the approved
contract shape is:

```text
issue --issue_belongs_to_project--> Project identified by jira.project.id
```

The claim contains no V1 Object ID. The grounding worker resolves the exact native reference through
the Object Registry. The source-provided stable fields are also committed into the reserved
`source_primary_*` EvidenceCandidate attribute namespace so a same-revision project rewrite becomes
a payload conflict. Source attributes cannot override that namespace.

The future durable claim decision stores the Evidence, relationship, source reference, resolution
status, optional Object ID, policy/resolver/Object Registry versions, installation generation,
authority version, and supersession history.

### 9.2 Literal mention binding

A literal mention is a real text span in Evidence. The existing Object Registry resolves exact
source references or exact unique names/aliases, preserves character offsets, and records resolved,
ambiguous, or unresolved outcomes. It never fabricates a span for metadata and never asks an LLM to
choose between ambiguous Objects.

### 9.3 Actor provenance

The author/sender is source provenance and can be resolved by an exact source-scoped actor ID. It
does not automatically mean the actor is the primary subject, assignee, owner, approver, or an
Object mentioned in content. Cross-source identity merging requires separately trusted directory
authority and correction/rollback behavior.

### 9.4 Proposed grounding workflow

```text
PENDING_GROUNDING
  -> lease under tenant/source/work generation
  -> resolve required source claim exactly
  -> extract and resolve literal mentions deterministically
  -> resolve source actor reference where policy allows
  -> persist every decision, including no-candidate and unresolved
  -> GROUNDING_COMPLETE_PENDING_AUTHORIZATION
```

A required primary miss becomes `IDENTITY_PARKED`; incidental mention misses remain visible for
review but need not block a correctly grounded primary subject. Phase 3 and Phase 4 remain fail-
closed: neither may write `READY_FOR_THINK`.

## 10. Current authorization and lifecycle

Arrival-time `AccessLabel` is immutable and insufficient for mutable SaaS permissions. The proposed
production overlay is append-only and ordered independently from content revisions:

```text
installation authority
AND project/resource authority
AND item lifecycle
AND Evidence revision's captured resource authority
AND immutable arrival AccessLabel
= effective current visibility
```

Unknown, missing, equal-order-conflicting, or stale authority fails closed.

The overlay must apply uniformly to:

- Evidence reads and document hydration;
- Object binding and source-grounded claim exposure;
- Retrieval/Search candidates and indexes;
- route claim and batch formation;
- pre-model prompt construction;
- State/Memory exposure and writes;
- cited answer release;
- final trusted admission after a model call.

Stored Evidence and historical lineage remain immutable. Revocation hides them from normal serving
and semantic processing immediately; asynchronous State cleanup is consistency repair, not the
security barrier.

### 10.1 Readiness state machine

```text
PENDING_GROUNDING
  -> GROUNDING_IN_PROGRESS
  -> GROUNDING_PASS_COMPLETE
  -> GROUNDING_COMPLETE_PENDING_AUTHORIZATION
       -> READY_FOR_THINK             Phase 5 only
       -> ACCESS_PARKED
       -> QUARANTINED

PENDING/IN_PROGRESS
  -> RETRYABLE_FAILURE -> PENDING_GROUNDING
  -> IDENTITY_PARKED | QUARANTINED
```

The immutable pending-grounding custody receipt is never rewritten when readiness advances. Parked
and quarantined are terminal for that work generation but retain explicit correction/redrive paths.

### 10.2 Important operation outcomes

| Source operation | Required behavior |
| --- | --- |
| Create | Append initial Evidence, create one guarded ASSIMILATE route and pending work |
| Edit/newer revision | Append head, create one guarded RECONCILE route and pending work |
| Exact duplicate | Reuse Evidence/route/work; add only delivery lineage as needed |
| Historical/out of order | Preserve Evidence without moving head or creating ordinary Think work |
| Same revision/different content | Quarantine conflict; do not alter head |
| Access narrowing/revocation | Commit deny overlay and suppress routes/reads before control acknowledgement |
| Authoritative item deletion | Mark lifecycle inactive; hide item; no fabricated blank/tombstone Evidence |
| Ambiguous 403/404/absence | Access-or-existence unknown; deny and investigate, never guess deletion |
| Issue move A to authorized B | Newer revision with new typed claim; preserve A history; ground and reauthorize B |
| Move to unapproved B | Mark moved out of scope, hide item, require authorization and resync |
| Project removal | One scope-level deny/removal head; no security dependency on per-item fan-out |
| Installation generation change | Reject old-generation work; revalidate current scopes |
| Full resync | Apply normal revision rules; absence means deletion only for a provider-certified complete inventory |

Every restrictive access transition wins even when a simultaneous content update conflicts.

## 11. The boundary from ingestion to Think

Ingestion never calls the Semantic Loop. It creates a route that remains unclaimable until current
readiness is `READY_FOR_THINK`.

For a route to become ready, the Phase 5 evaluator must atomically verify at least:

1. Evidence, command, delivery receipt, route, and grounding work agree;
2. the required primary claim exact-resolved and is current;
3. the Evidence remains the expected current head for this readiness generation;
4. installation generation, allowlist, item lifecycle, and authorization heads are current;
5. the worker principal is allowed by the current overlay;
6. this exact connector/resource/access matrix row passed its security gate.

Eligibility is rechecked at four race points:

```text
READY promotion -> route claim/batch formation -> immediately before model -> final admission
```

If authority narrows during a model call, the provider result is discarded. The historical model
request may remain in restricted audit storage according to policy, but it produces no admitted
State, Memory, or answer.

## 12. Existing Think and model layer

### 12.1 Composition

`fyralis.app.compose_runtime` is the current non-test composition root. It constructs one shared
instance of each canonical component:

```text
EvidenceLedger
  -> ObjectRegistry
  -> MemoryLedger
  -> PostgresRetrieval
  -> SemanticLoop
       -> provider/model port
       -> TrustedAdmission
       -> run journal
       -> Investigation store
       -> Object-local State store
  -> AssimilationWorker
  -> ReconciliationWorker
  -> QuestionAnsweringService
```

The provider is caller-selected. Composition itself does not make a model call.

### 12.2 Assimilation

An initial Evidence head produces an `ASSIMILATE` route. The worker:

1. claims only a currently eligible route under a lease;
2. creates or reloads its durable assimilation job/batch;
3. freezes or reloads a Retrieval snapshot;
4. bootstraps mandatory trigger Evidence and bounded relevant context;
5. constructs a semantic run with explicit capabilities;
6. invokes the Semantic Loop;
7. persists the terminal or retryable workflow outcome;
8. acknowledges the Evidence route only after durable outcome accounting.

Canonical Evidence is visible before the semantic route is acknowledged. Workflow replay uses the
same semantic run identity and journal rather than paying for an untracked second effect.

### 12.3 Existing batching

The existing V1 fixed-count assimilation batching remains unchanged by ingestion work. The default
composition target is one, but callers may provide a proven `AssimilationBatchPolicy`; plural
batches require a durable batch store and tenant lease.

For plural batching:

- readiness filtering happens before batch formation;
- one tenant owns one formation lease;
- all batch members and their exact order are persisted;
- mandatory trigger Evidence for every member is loaded;
- one semantic result accounts for every member before route acknowledgement;
- partial crash recovery reclaims the exact stored event set;
- a retry does not silently form a different batch.

Only donor ingestion batching is excluded from the production plan. This downstream V1 batching,
its recovery, and its semantic behavior are deliberately preserved.

### 12.4 Retrieval and Search

`PostgresRetrieval` creates a frozen, authorized context from Evidence, Objects, current/historical
Memory, source and actor lexicons, and optional vector candidates. The Semantic Loop separately
loads current Object-local State and Investigations under the same snapshot/principal boundary.
Deterministic Retrieval compiler and ranking logic execute exact, Object, source, actor, lexical,
and optional vector pathways under explicit result/character budgets.

The Semantic model may request natural-language Search needs. Trusted code compiles and executes
them against the original authorized snapshot; the model cannot issue SQL, select a tenant, widen
access, or manufacture canonical handles. Search results are journaled and model-visible handles
are later checked by trusted admission.

The integrated Codex CLI path also has an opt-in MCP-native, in-session Search mode for a selected
State-only assimilation contract. It is a separately gated provider adapter capability, not an
ingestion dependency or blanket production activation.

### 12.5 Semantic Loop

The Semantic Loop is restart-safe orchestration around a stateless model:

1. validate requested capabilities and prompt/protocol versions;
2. begin or reload the durable run journal;
3. claim a run lease;
4. expose only authorized issued handles;
5. load current Object-local State and relevant Investigations;
6. call the provider under configured bounds;
7. optionally perform bounded trusted Search;
8. repair only through the versioned protocol where allowed;
9. buffer one complete semantic draft;
10. pass the draft through trusted admission;
11. atomically persist admitted effects and a terminal journal result.

If the journal says a provider call was in flight when the process died, the runtime treats the
call as indeterminate and does not assume its side effect or freely repeat it.

### 12.6 Trusted admission

Model output is a proposal, never authority. `TrustedAdmission`:

- accepts only handles issued to the run;
- reloads cited Evidence under the current tenant/principal;
- checks current Object and target versions;
- exact-grounds referenced language within issued Objects;
- requires Evidence support where the operation contract demands it;
- validates lifecycle, replacement, State ownership, formation lineage, and capability bounds;
- rejects the whole invalid atomic draft or invokes only the explicitly bounded repair path.

The model cannot invent an Evidence ID, Object ID, tenant, current State version, or write scope.

### 12.7 Object-local State and canonical Memory

The default current runtime is State-first and typically grants `{SEARCH, OBJECT_STATE}`. State
supports versioned add/revise/support/close behavior with optimistic concurrency and formation
lineage. It is compact semantic working knowledge, not a sentence-level Evidence transcript.

Legacy canonical Proposition/Memory behavior remains available only through explicit
`{SEARCH, MEMORY_EDIT}` capabilities for retained compatibility and qualified paths. Ingestion does
not choose either capability set; the application/workflow/model owners do.

### 12.8 Reconciliation

A valid newer source revision, binding correction, or Object merge can schedule reconciliation.
The Reconciliation worker:

- claims the guarded `RECONCILE` Evidence route or Object correction event;
- computes the affected current State/Memory roots from lineage;
- persists a durable scope and exact target generations;
- bootstraps old/new Evidence, affected targets, Objects, and coverage;
- runs the same Semantic Loop and trusted admission;
- keeps incomplete or stale targets visible to answering as unsettled coverage;
- acknowledges input routes only after the durable reconciliation scope exists.

Reconciliation corrects semantic consequences; it is not the immediate security enforcement path.

### 12.9 Scientific Learning

Scientific Learning is a separate, explicitly activated higher-order loop over observed Object-State
histories. It discovers bounded candidate patterns, challenges existing beliefs first, can Search,
and may open an Investigation or write synthesized State through trusted code. It is not triggered
inside the ingestion transaction and must retain separate scheduling, cost, recovery, and model-
quality gates.

### 12.10 Grounded answering

Question answering is read-only orchestration:

1. read reconciliation coverage;
2. bootstrap a frozen authorized question context;
3. run the Semantic Loop with `{SEARCH, ANSWER}`;
4. confirm coverage did not change;
5. re-bootstrap at the same snapshot to recheck current access immediately before release;
6. revalidate every citation against canonical Evidence;
7. release only cited, accessible answer segments and coverage metadata.

An answer is not released if coverage or access changes during the run.

## 13. Persistence and transport ownership

| Store/stream | Owner | Contains | Must not contain |
| --- | --- | --- | --- |
| Raw object store | Connector runtime | Exact provider bytes, digest metadata, retention/legal tags | Model output or canonical State |
| Raw Kafka-compatible topics | Connector runtime | Trusted capture metadata and immutable object reference | Provider secrets or raw body |
| Normalized topics | Ingestion contract | Strict normalized envelope/control bytes | Secrets or model instructions |
| Normalization DLQ | Connector runtime | Metadata-only reason and recovery reference | Raw customer content in ordinary payload/logging |
| `evidence` schema | Evidence | Immutable Evidence, source heads/anomalies, route outbox, readiness decision projection, documents | Provider credentials |
| `objects` schema | Objects | Object identity, exact references, aliases, bindings, merges; proposed source claims | Provider client state |
| `ingestion` schema | Ingestion | Command receipts, normalized delivery lineage, grounding/readiness work | Semantic State or model credentials |
| `memory` schema | Memory | Canonical Proposition history when explicitly enabled | Raw provider records |
| `semantic_runs` schema | Semantic Loop | Run journal, Object-local State, Investigations, Learning state | Connector credentials |
| workflow schemas | Workflows | Assimilation batches/jobs and reconciliation scopes | Raw provider payloads |
| connector checkpoint schema | Connector runtime | Installation leases and provider cursors | Canonical Evidence meaning |

PostgreSQL remains the transactional authority for canonical records and workflow state. Kafka is a
custody and decoupling boundary, not the canonical Evidence database. S3-compatible storage is raw
replay custody, not the source of current authorization.

## 14. Concurrency, ordering, and idempotency

### 14.1 Partitioning

The proposed normalized partition key is trusted tenant/source/item identity so revisions of one
item normally stay ordered. Project/installation control records use their own trusted scope key.
Correctness must not depend solely on Kafka order: the Evidence Ledger and authorization heads still
compare revision/authority versions transactionally.

### 14.2 Leases and fences

Every long-running owner uses:

- a tenant/source/resource lease;
- installation generation;
- compare-and-set cursor or work generation;
- bounded lease expiry and takeover;
- exact receipt comparison on replay.

A lease authorizes work, not canonical identity. Every commit rechecks the generation and expected
predecessor.

### 14.3 At-least-once delivery

The target assumes at-least-once acquisition and transport. Exactly-once effects are achieved at
canonical boundaries through deterministic identity, unique constraints, compare-and-set heads,
receipts, and idempotent resume. No stage relies on an unprovable global exactly-once broker claim.

### 14.4 Backpressure

Each boundary has a separate lag signal and scaling unit:

```text
provider backlog
raw topic lag
normalized topic lag
pending grounding age
pending authorization age
ready route age
assimilation/reconciliation age
```

Pausing Think should grow only ready-route/workflow backlog, not break source custody. Pausing
grounding should grow pending-grounding work after normalized offsets continue to acknowledge the
durable handoff.

## 15. Failure handling and operator recovery

The architecture has no silent drop state. Each accepted delivery is either:

- durably completed for its stage;
- visibly retrying with its offset/cursor uncommitted; or
- in a durable, recoverable quarantine/DLQ/parked state.

| Failure | Expected response |
| --- | --- |
| Provider timeout/rate limit | Bounded retry with provider guidance; cursor unchanged |
| Raw object write failure | Retry; no raw publish or cursor movement |
| Raw publish indeterminate | Verify receipt/idempotent key or republish safely; cursor unchanged until confirmed |
| Missing/corrupt raw object | Metadata-only DLQ; raw offset after confirmed DLQ |
| Unsupported normalized version | Quarantine with recovery pointer; no Evidence append |
| Authority mismatch/stale generation | Quarantine or stale outcome; never trust envelope authority |
| Candidate/command collision | Durable conflict; preserve first canonical result |
| Crash after Evidence before handoff receipt | Redelivery completes the one matching work/receipt |
| Grounding outage | Normalized custody remains complete; work stays retryable/pending |
| Authorization unknown | Park/deny; route unclaimable |
| Model/provider outage | Workflow retry/terminal policy; ingestion and normalized offsets unaffected |
| Access revoked during model | Discard proposed effects at final admission |

Redrive is bounded, operator-audited, and version-pinned. Changing a parser/normalizer during redrive
requires an explicit new version and differential proof; it cannot silently rewrite a V1 result.

## 16. Security and tenant isolation

The security model is defense in depth:

1. trusted installation authority overrides source assertions;
2. distinct process roles receive only their credential class;
3. topic and object-store ACLs restrict each role to its stage;
4. PostgreSQL role grants and RLS constrain schemas, tenant rows, and operations;
5. every application request carries a tenant-bound `PrincipalContext`;
6. current source authorization overlays narrow historical access;
7. Retrieval and prompt exposure apply the same policy;
8. trusted admission rechecks after model execution;
9. answer release rechecks citations and access;
10. logs, metrics, receipts, and DLQs avoid customer content and credentials by default.

Current local process-role grants are not production tenant isolation. Production activation needs
real database pools, RLS, cross-tenant denial tests, least-privilege topic/object policies, and the
target deployment's IAM/CNI/DNS enforcement.

## 17. Runtime processes and deployment

The accepted role catalog is:

| Role | Responsibility | Think-bearing? |
| --- | --- | --- |
| `webhook-api` | Verify and capture provider callbacks | No |
| `poll-backfill` | Bounded polling, history, cursor ownership | No |
| `raw-normalizer` | Raw object verification and deterministic normalization | No |
| `evidence-coordinator` | Trusted adapter, Evidence append, custody/readiness receipts, authorization coordination | No |
| `identity-repair-redrive` | Grounding, correction, parked/DLQ redrive | No |
| `assimilation` | Existing initial-Evidence Think workflow | Yes |
| `reconciliation` | Existing revision/identity consequence workflow | Yes |

Route release is a claim predicate, not an eighth role. Think is implemented by assimilation and
reconciliation, not a standalone deployment.

All roles currently remain disabled and runtime-unavailable in the production Helm contract. The
target enables each only after its owning phase proves:

- runnable composition;
- health and readiness semantics;
- crash and lease recovery;
- resource and database connection ceilings;
- least-privilege identity and network policy;
- tenant isolation;
- exact release-manifest/image binding;
- independent rollback and kill switch.

One image does not mean one process. It ensures contract/version consistency while preserving
independent replicas, service accounts, resources, failure domains, and activation controls.

## 18. Compatibility and rollout

### 18.1 Contract compatibility

V1 is currently the first normalized wire version, so there is no honest N-1 envelope yet. Before
V2 emission:

1. deploy consumers that can read V1 and V2;
2. retain V1 writer mode during the rolling window;
3. drain or prove compatibility for queued V1 records;
4. switch producers only after every consumer is dual-read capable;
5. remove V1 writing/reading only in a later cleanup PR with queue evidence.

Strict models continue to reject unknown fields. Compatibility is explicit version dispatch, not
permissive parsing.

### 18.2 Database and release order

```text
expand-compatible migration
-> backward-compatible consumers
-> producers
-> new behavior activation
-> observe/canary
-> later contract cleanup
```

The target release must be an exact signed image with matching migration set, chart, SBOM, scan,
and deployment manifest. Current local artifact proof does not substitute for external OIDC,
registry, target-cluster, or production recovery evidence.

## 19. Observability and service objectives

Every stage should emit content-free structured telemetry keyed by safe opaque identifiers:

- tenant/source installation hash or controlled ID;
- connector/resource capability row;
- installation generation and selected contract versions;
- capture/command/delivery/work/route/run IDs;
- stage disposition and typed reason;
- retry count, lease age, queue lag, processing latency, and payload size buckets;
- never secret values or raw/normalized customer content.

Required operational views include:

- provider cursor and oldest unacquired time;
- raw object/publish/cursor parity;
- raw and normalized partition lag;
- DLQ/quarantine counts by typed reason;
- pending-grounding and pending-authorization age;
- parked identity/access work;
- ready-route and workflow backlog;
- model calls, tokens, latency, retry/repair, and admitted/no-change/rejected outcomes;
- reconciliation coverage and stale derived-State cleanup;
- backup, restore, and recovery-point evidence.

Company-specific latency, throughput, backlog, revocation, retention, purge, RPO/RTO, and on-call
targets remain external decisions. Synthetic defaults can qualify mechanisms but cannot become a
production SLO by accident.

## 20. Large data and large documents

Large source volume is handled by bounded acquisition pages, immutable raw storage, independent
transport partitions, concurrent source scopes, and horizontally scaled stage roles. It should not
be handled by loading an entire company export into one process or one model prompt.

Large documents require another level of policy:

- preserve provider-native block/section topology and revision identity;
- reconstruct text deterministically;
- make section removal and page deletion explicit lifecycle behavior;
- apply current page/workspace entitlements to every chunk and citation;
- avoid ingest-time LLM summaries as a custody gate;
- separate physical Evidence chunking from downstream semantic batching;
- prove that every document revision can be replayed without changing canonical meaning;
- bound mandatory Think context before any paid call.

The repository has extensive trial and evaluation evidence for large Notion-like documents, but the
production mutable-document authorization/removal path is not complete. That is why Notion should
follow the first structured-source reference path rather than define it.

## 21. How a new source is added

A new source should require implementation of a narrow checklist, not changes throughout the model
layer.

1. Define one capability matrix row and its exact provider facts.
2. Define installation, credential-reference, generation, and allowlist contracts.
3. Implement read-only acquisition behind the shared ports.
4. Prove raw custody and cursor ordering.
5. Implement deterministic raw normalization to existing envelope variants.
6. Implement one pure normalized-envelope adapter.
7. Select an existing Source Descriptor/revision capability or add a governed one.
8. Define the typed required primary Object relationship and exact reference namespace.
9. Define access and lifecycle controls, including delete/move/removal semantics.
10. Add immutable sanitized raw, normalized, candidate, and operation fixtures.
11. Pass architecture, canonicalization, replay, collision, concurrency, and tenant tests.
12. Run provider-free end-to-end custody through pending grounding.
13. Live-qualify provider behavior with a consenting company and bounded scope.
14. Pass grounding and Phase 5 authorization for that exact matrix row.
15. Shadow with Think off, compare parity, then run a bounded canary.
16. Enable scope gradually with rollback and kill switches.

The new source does not add a new Evidence writer, Object store, Retrieval engine, Semantic Loop,
Think service, or answer path.

## 22. Proposed production implementation boundaries

These boundaries refine the governing plan for review. Names are provisional until the plan is
amended and owner-approved.

| Boundary | Smallest deliverable | Gate |
| --- | --- | --- |
| PROD-0 | Rebaseline plans/current state; approve reference source, infrastructure choices, lifecycle inventory | Documentation and named owner decisions only |
| PROD-1 | Source-neutral adapter registry/coordinator contracts and static application composition | No provider/storage/model I/O; all current Jira and trial regressions pass |
| PROD-2 | Durable S3/Kafka-compatible raw custody plus persistent lease/cursor | Object + broker receipts before cursor; crash/replay and least privilege |
| PROD-3 | Durable raw normalization, normalized/control/DLQ topics and redrive | Confirmed publish before raw offset; corrupt/malformed recovery |
| PROD-4 | Durable normalized consumer and source-neutral Evidence coordinator | Receipt before offset; exact duplicate/concurrency recovery; no route claim |
| PROD-5 | Source claims, exact grounding, correction/redrive | Required miss parks; no LLM identity choice; no READY writer |
| PROD-6 | Current authorization/lifecycle overlay, RLS, READY promotion and race fences | Revocation matrix and cross-tenant denial; first claimable canary route |
| PROD-7 | Operability, load, backup/restore, N/N-1 rollout and disaster recovery | Approved SLO/RPO/RTO and sustained capacity evidence |
| PROD-8 | Live bounded reference-source shadow/canary | Consenting company, exact scope, rollback, no unresolved high-severity findings |
| PROD-9 | Promote one Slack public-channel capability row | Same governed path and its own provider/security gate |
| Later | Slack private/DM rows, then Notion document rows | Separate authority and lifecycle certification per row |

No boundary should combine a new provider, new transport, new persistence model, new identity
semantics, and Think activation in one PR.

## 23. Temporary Slack/Notion trial lifecycle

The current trial lane deliberately added a fast, sealed flow for company testing:

```text
read-only provider capture
-> content-addressed local files
-> sealed normalized observation spool
-> direct canonical importer
-> trial actor/container/entity grounding
-> frozen Think preflight and explicit drain
```

It should be treated as migration input and test evidence, not a second permanent architecture.

Preserve and promote where suitable:

- reviewed read-only Slack/Notion clients;
- deterministic normalizers and sanitized fixtures;
- discovery and scope-review behavior;
- bounded concurrency/pacing lessons;
- actor/container grounding fixtures;
- Think preflight and large-corpus assays.

Supersede and eventually remove:

- local file custody as the production durability boundary;
- the local encrypted handoff vault in favor of approved hosted OAuth/managed secrets;
- trial-only normalized observation/spool contracts where `NormalizedEnvelopeV1` replaces them;
- direct canonical import and direct route release;
- separate trial composition/controller paths.

Cleanup occurs only after Slack and Notion canaries pass through the governed production path and a
repository-wide producer/consumer scan proves no active dependency remains. Historical receipts,
fixtures, migrations, failed runs, and reports remain evidence.

## 24. Validation strategy

### 24.1 Contract tests

- strict versions and unknown-field rejection;
- canonical Unicode, timestamp, key ordering, and immutable fixtures;
- wire/candidate/command domain separation;
- authority assertion forgery and installation-generation fences;
- command collision and same-revision/different-content conflict;
- N/N and, when V2 exists, N/N-1 producer/consumer compatibility.

### 24.2 Component and persistence tests

- source HTTP error/rate/pagination behavior;
- object-before-broker-before-cursor custody;
- normalized/control/DLQ-before-raw-offset delivery;
- Evidence transaction and duplicate crash recovery;
- exact grounding hit/miss/ambiguity/correction;
- access/delete/move/project-removal state machines;
- singular, exact, and batch claim denial in every non-ready state;
- RLS and cross-tenant denial with production-shaped roles.

### 24.3 End-to-end gates

The proof ladder should progress without skipping claims:

```text
sanitized component
-> provider-free infrastructure integration
-> disposable full source-to-pending-grounding
-> grounding/access gate with scripted Think
-> load and failure rehearsal
-> live provider shadow with Think off
-> bounded live Think canary
-> staged production activation
```

A provider-free pass is not live-provider proof. A live connector pass is not authorization proof.
A complete ingestion pass is not model-quality proof. A bounded model canary is not production
capacity or disaster-recovery proof.

## 25. Review decisions required before implementation resumes

The following recommendations should be explicitly accepted, changed, or deferred before PROD-1:

1. Use Jira issue descriptions as the first governed production reference row, pending a real pilot
   selection; otherwise name the replacement row and its primary Object/lifecycle semantics.
2. Keep a static application-owned source registry rather than dynamic runtime plugins.
3. Use PostgreSQL for canonical/workflow state, an S3-compatible object store for raw custody, and a
   Kafka-compatible broker for transport; select concrete local and production products separately.
4. Keep adapters in `fyralis.ingestion`, acquisition/normalizers in `fyralis.connectors`, and all
   multi-package composition in `fyralis.app`.
5. Generalize the current Jira-specific coordinator through a source adapter protocol without
   weakening trusted source-specific authority checks.
6. Implement current authorization and lifecycle overlays before any production-ingested route can
   become claimable.
7. Promote Slack public channels only after the reference row passes; treat private channels/DMs as
   separate capability rows and Notion as a later document row.
8. Preserve existing downstream assimilation batching and the current State-first Semantic Loop;
   ingestion may filter readiness but may not redesign model semantics.
9. Retire the temporary trial lane only after governed Slack/Notion parity canaries and an explicit
   cleanup gate.

External decisions are additionally required for the selected company/source, real credentials,
provider scope and permissions, cloud/cluster topology, secret manager, signing/publication, RLS
authority, retention/purge, SLO/RPO/RTO, model egress, and Think activation.

## 26. Non-goals and prohibited shortcuts

- No donor repository import, submodule, runtime service, or Observation compatibility writer.
- No provider payload may choose tenant, source authority, adapter, descriptor, access policy, or
  command identity.
- No direct connector-to-Evidence path for a production source.
- No cursor/offset commit before the next stage has durable custody.
- No raw body, secret, or customer content in normal Kafka metadata, logs, metrics, or DLQ.
- No LLM normalization, entity resolution, access decision, route readiness, or canonical identity.
- No automatic Object creation from an ambiguous name.
- No “403/404/absence means deleted” behavior.
- No rewriting or deleting immutable Evidence to implement revocation.
- No route release based only on a feature flag or worker replica count.
- No Think activation before the Phase 5 authorization/security gate.
- No replacement of the existing downstream batching or Semantic Loop inside ingestion work.
- No broad “source supported” claim when only one capability row passed.

## 27. Glossary

| Term | Meaning |
| --- | --- |
| Acquisition | Reading provider data through webhook, polling, backfill, or approved export |
| Authority assertion | Source-produced tenant/install fields that must be checked against trusted storage |
| Candidate digest | SHA-256 of stable canonical `EvidenceCandidate` bytes |
| Command ID | Deterministic trusted intent identity for one source item revision |
| Custody | Proof that the next durable stage can recover the input without the previous stage |
| Delivery lineage | Exact raw/normalized broker location and wire digest pointing to a canonical command |
| Evidence head | Current accepted source revision for one tenant/source/item |
| Formation lineage | Immutable inputs that informed a State version |
| Grounding | Resolving source references or literal mentions to canonical Objects |
| Installation generation | Monotonic fence for stale connector work after configuration/credential rotation |
| Matrix row | One explicitly qualified source/resource/revision/access/content combination |
| Pending grounding | Evidence custody is complete but required Object/readiness work remains |
| Primary Object | Trusted source-native relationship identifying the main Object for Think |
| Principal | Tenant-bound runtime/user authority used for reads, prompts, writes, and answer release |
| Readiness | Current decision controlling whether a guarded semantic route may be claimed |
| Reconciliation | Review and correction of semantic consequences after source or identity change |
| Source Descriptor | Versioned Evidence revision capability and source behavior selected out of band |
| Think | Existing assimilation/reconciliation use of Retrieval, Semantic Loop, and trusted admission |
| Wire digest | SHA-256 of exact deterministic normalized-envelope bytes |

## 28. Engineering-lead mental model

When reviewing any ingestion change, ask five questions in order:

1. **Who supplied the authority?** If the answer is “the event,” stop.
2. **Which durable system owns custody now?** If a cursor/offset moved without a recoverable next
   stage, stop.
3. **Which identity domain is this?** Wire, candidate, command, Object, route, and semantic run IDs
   are intentionally different.
4. **Can current access revoke this at every exposure point?** Hiding only the route or UI is
   insufficient.
5. **Is the model proposing or deciding?** Canonical identity, access, grounding, readiness, and
   final admission must remain trusted-code decisions.

If those answers are clear, adding a source is mainly a provider client, deterministic normalizer,
pure adapter, fixtures, and a capability-specific qualification. The rest of Fyralis—Evidence,
Objects, Retrieval, Think, State, reconciliation, and answers—remains one shared governed system.
