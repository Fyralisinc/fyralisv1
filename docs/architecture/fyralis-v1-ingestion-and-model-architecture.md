# Fyralis V1 ingestion and model-layer architecture

- **Audience:** newly hired engineering leads, senior engineers, security reviewers, and operators
- **Last reviewed against repository code:** 2026-09-27
- **Status:** consolidated target architecture and product-completion roadmap; proposed items still
  require their named implementation and external gates
- **Governing ingestion plan:**
  [`../plans/fyralis-v1-ingestion-production-readiness-plan.md`](../plans/fyralis-v1-ingestion-production-readiness-plan.md)
- **Detailed Phase 0 contracts:**
  [`../plans/fyralis-v1-ingestion-phase0-implementation-map.md`](../plans/fyralis-v1-ingestion-phase0-implementation-map.md)
- **Temporary Slack/Notion trial:**
  [`../plans/fyralis-v1-slack-notion-expedited-live-trial-plan.md`](../plans/fyralis-v1-slack-notion-expedited-live-trial-plan.md)
- **Proposed expedited Jira trial:**
  [`../plans/fyralis-v1-jira-expedited-trial-integration-plan.md`](../plans/fyralis-v1-jira-expedited-trial-integration-plan.md)
- **GitHub work and code architecture:**
  [`../plans/fyralis-v1-github-ingestion-and-code-graph-plan.md`](../plans/fyralis-v1-github-ingestion-and-code-graph-plan.md)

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

For a first reading, sections 2 and 29 give the whole-system flow; sections 30 and 31 explain
source-specific behavior and Retrieval; sections 32 and 33 cover parallelism and capacity; and
sections 34 through 37 give the current gap, implementation order, decisions, and definition of
done. Sections 3 through 28 are the detailed contract and security reference behind that summary.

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

The complete product has five cooperating planes. They share contracts and PostgreSQL identities,
but they do not share one synchronous request:

```text
CONTROL PLANE
  installations, resource allowlists, generations, secret references, activation epochs
       |                         |                         |
       v                         v                         v
INGESTION PLANE             DERIVED-INDEX PLANE        SEMANTIC PLANE
  provider -> S3 -> Kafka     Evidence vectors           ready routes
  -> Evidence -> grounding    code chunks/graph/vectors  -> batching -> Think
       |                         |                         |
       +-------------------------+-------------------------+
                                 v
                           SERVING PLANE
                    authorized Retrieval and answers
```

The planes progress independently. In particular:

- live capture may continue while a historical backfill is throttled;
- Evidence may become durable while grounding waits;
- lexical Retrieval may operate while vectors build;
- GitHub work Evidence may flow while a Repository graph refresh runs;
- Think may be paused while ingestion, grounding, and derived indexing continue;
- question answering reads only a frozen, authorized, internally consistent snapshot.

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
| Jira | **Implemented trial lane:** mock/provider-free qualification plus an owner-sandbox live canary and 11,301-observation local import | Move the reviewed client/normalizer onto governed custody; qualify move/delete/access/revision behavior for a consenting pilot |
| Slack | **Implemented trial lane:** public/private/DM-aware read-only capture, normalization, sealed import and Think rehearsal | Governed OAuth/secret flow, S3/Kafka path, capability-row access/revocation, edits/deletes/files, live shadow and canary |
| Notion | **Implemented trial lane:** page discovery, read-only capture, large-document normalization and sealed import | Governed OAuth/secret flow, mutable block/page lifecycle, inherited sharing, removal, S3/Kafka path, live shadow and canary |
| GitHub work | **Implemented V1 company-test lane:** GitHub App authority, issues/PRs/comments/reviews, incremental refresh, Evidence/grounding and live disposable lifecycle | Put work capture through governed S3/Kafka, add deployed scheduling/webhooks, production access overlays and live-company shadow |
| GitHub code | **Implemented V1 local/live qualification:** exact commits, CocoIndex chunks, minimal graph, PR overlays, lexical/V2 model retrieval, optional vectors, code-only refresh | Durable source-snapshot custody, deployed index ownership, resource isolation, access reconciliation and company-scale qualification |
| Raw custody | **Implemented locally:** ports and deterministic memory fakes | Durable S3-compatible store, Kafka-compatible broker, persistent leases/checkpoints |
| Normalization delivery | **Implemented locally:** raw verification, Jira normalization, memory broker/offset proof | Durable raw/normalized/control/DLQ topics and operated redrive |
| Evidence coordinator | **Implemented locally:** PostgreSQL Evidence/pending-grounding handoff | Source-neutral adapter dispatch, Kafka offset composition, production isolation/RLS |
| Route fence | **Implemented:** `source_ingestion_v1` routes require current `READY_FOR_THINK` | Preserve and recheck at claim, pre-model, and final admission |
| Object grounding | Existing exact Object primitives; temporary trial grounding exists | Durable governed source claims, exact resolution, correction/redrive |
| Mutable authorization | Document entitlements exist; ordinary Evidence lacks the full proposed overlay | Append-only installation/project/item authorization and lifecycle heads |
| Evidence/Memory embeddings | **Implemented optional core:** immutable 512-dimensional generations over Evidence and Propositions | Select/qualify a model and transport, add an asynchronous deployed owner, freshness/retention/resource gates |
| Code embeddings | **Implemented optional core:** pinned 768-dimensional local Jina path, resumable cache and complete-only promotion | Faster qualified execution or another model, dedicated resource pool, company-scale SLO; lexical remains the readiness baseline |
| Think | **Implemented:** assimilation, reconciliation, Retrieval, Semantic Loop, trusted admission | Compose roles only after Phase 5 security gate and explicit activation |
| Deployment | Wheel/image/chart, roles, migration/recovery contracts implemented locally and fail-closed | Signed exact image, target-cluster, IAM/CNI/DNS, RLS, rollout, PITR and recovery qualification |

No source currently has an end-to-end production-approved path. Slack, Notion, Jira, and GitHub have
valuable trial or local/live qualification evidence, but they intentionally bypass some combination
of S3/Kafka, durable scheduling, current authorization, production isolation, or production
operations. “Functionally complete for a company test” and “production activated” are separate
claims.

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

The accepted Phase 1 role catalog is:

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

That seven-role catalog covers source ingestion and Think, but current code now exposes two costly
derived-index lifecycles that were not present when the catalog was accepted:

| Proposed role | Work | Why it must not be hidden in another role |
| --- | --- | --- |
| `retrieval-indexer` | Build immutable Evidence/Proposition embedding generations and activate only complete cutoffs | Embedding is optional, slow, replayable work; it must not delay Evidence custody or consume Think leases |
| `code-indexer` | Materialize exact GitHub snapshots, run CocoIndex, publish lexical graphs, then optionally build/promote vectors | Repository parsing and code embeddings have different CPU/RAM/GPU and scheduling behavior from source polling or model calls |

These names are proposed and require an explicit role/chart/database-access decision before source
implementation resumes. The architectural requirement is firm even if the names change: derived
indexing needs independently queued ownership, resource ceilings, receipts, cancellation and
recovery. It must not run inline in `evidence-coordinator`, `assimilation`, or `reconciliation`.
Small installations may schedule both job kinds on one physical worker pool, but their queues,
identities, limits and readiness products remain separate.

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

The tiny Helm CPU/memory values currently checked into `values.yaml` are fail-closed manifest
defaults for disabled roles. They are not measured production recommendations and must not be used
as capacity guidance.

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

## 22. Production implementation boundary pointer

The earlier pre-GitHub production boundary sketch has been rebaselined against the current code and
proof state. Section 35 is the sole current proposed PR sequence. The governing production-
readiness plan remains authoritative until PROD-R0 amends it; this explanatory document does not by
itself authorize implementation or activation.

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

## 25. Review-decision pointer

DEC-245 through DEC-250 already govern the Phase 0 contracts. The remaining production choices are
collected once in section 36 and enter the proposed sequence through PROD-R0 in section 35. Existing
downstream batching, State-first Think semantics, fail-closed authorization, static source registry,
package boundaries and trial-lane cleanup gates remain as stated elsewhere in this document and in
the governing plan.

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

## 29. Complete product flow, end to end

This section joins the component descriptions above into one operational sequence. A record does not
travel through one long synchronous function. Each arrow below is a durable boundary, independently
retryable job, or frozen read snapshot.

```text
OPERATOR                         SOURCE                     FYRALIS
   |                               |                           |
   | install + secret reference    |                           |
   |------------------------------>| installation registry     |
   | select native resource IDs    |                           |
   |------------------------------>| disabled authority        |
   |                               |                           |
   | enable intake                 |                           |
   |------------------------------>| lease/cursor owner         |
   |                               |<---- poll/webhook ---------|
   |                               |----- exact response ------>|
   |                               |       S3 raw object         |
   |                               |       raw Kafka receipt     |
   |                               |       cursor commit         |
   |                               |                           |
   |                               |       normalizer            |
   |                               |       normalized Kafka      |
   |                               |                           |
   |                               |       coordinator           |
   |                               |       Evidence + route      |
   |                               |       pending work/receipt  |
   |                               |       normalized ACK        |
   |                               |                           |
   |                               |       grounding/access      |
   |                               |       READY or parked       |
   |                               |                           |
   | enable Think after gate       |                           |
   |------------------------------>| batch -> Retrieval snapshot|
   |                               |       model/Search          |
   |                               |       trusted admission     |
   |                               |       State/reconciliation  |
   |                               |                           |
   | ask a question                |                           |
   |------------------------------>| frozen authorized Retrieval|
   |<------------------------------| cited answer + coverage     |
```

### 29.1 Installation and onboarding

The company operator deploys Fyralis in its own environment, creates one provider installation, and
supplies a reference to a credential held in its approved secret manager. Fyralis discovers native
resources read-only. The operator selects immutable resource IDs—not display names—and enables an
explicit capability row. Installation, source intake, route release, and Think remain separate
switches.

For production, browser token copy/paste and the temporary encrypted local vault disappear. OAuth,
GitHub App installation, or provider-native service credentials terminate into the customer's
managed secret store. Only acquisition processes receive source credentials.

### 29.2 Live capture and historical backfill

Live events and backfill run concurrently but under different budgets:

- live webhook/poll work has latency priority;
- backfill owns a bounded time/range cursor and is rate-limited;
- only one lease owner advances a given installation/resource cursor;
- provider 429 responses slow that provider scope rather than the entire tenant;
- every page crosses raw custody before its cursor advances;
- overlapping live/backfill delivery is expected and absorbed by canonical idempotency.

Backfill should prefer current mutable snapshots plus a bounded history window. It should not create
model work for every obsolete intermediate revision unless product semantics explicitly require it.

### 29.3 Custody, normalization, and canonical Evidence

The raw object store keeps exact provider bytes. Kafka carries compact references and trusted
capture metadata, not customer bodies. The raw normalizer rehydrates and verifies the object,
produces deterministic `NormalizedEnvelopeV1` bytes, and publishes either normalized work, a typed
control record, or a recoverable metadata-only DLQ outcome.

The Evidence coordinator reloads current trusted authority, adapts the envelope, derives the command
locally, and performs one PostgreSQL transaction. Once Evidence, route, delivery lineage, pending
grounding work and custody receipt agree, Kafka may acknowledge even though semantic work has not
started.

### 29.4 Grounding, authorization, and readiness

The grounding worker resolves the source-grounded primary Object first, then exact actor references
and literal mentions. Missing required identity parks the route; incidental unresolved mentions do
not force a guess. The authorization evaluator combines immutable arrival access with current
installation, resource, item-lifecycle and group/entitlement heads. Only it may promote the route to
`READY_FOR_THINK`.

Revocation immediately removes the record from normal reads, Retrieval, prompts, route claims and
answer release. Reconciliation of old derived State follows asynchronously; security never waits for
that cleanup.

### 29.5 Derived indexes

Evidence and State truth are already usable without embeddings. Indexing consumes canonical
cutoffs asynchronously:

```text
Evidence/Proposition cutoff -> building vector generation -> complete verification -> active head
Git commit snapshot          -> CocoIndex lexical graph    -> active lexical head
active lexical generation    -> optional code vectors      -> complete hybrid head
```

A failed generation remains invisible. Previous active generations stay readable until a complete
replacement is atomically promoted. Derived indexes can always be rebuilt from canonical Evidence,
Memory or exact code custody.

### 29.6 Batch formation and Think

Ready routes are claimed under tenant leases. Fixed-count batching persists the exact ordered member
set before Retrieval or a model call. A partial final batch exists only during an explicit drain.
Each batch freezes a Retrieval snapshot, loads mandatory trigger Evidence for every member, and then
allows bounded Search for additional context.

The model proposes State or Memory operations using only issued handles. Trusted admission reloads
current authority, Evidence, Objects and State versions immediately before the atomic write. A
revocation, stale head, invalid citation, invented handle or incomplete batch causes the draft to be
discarded or enter only the explicitly bounded repair path.

### 29.7 After Think

An initial route normally creates or updates Object-local State. A later source revision, identity
correction or Object merge schedules reconciliation over affected State/Memory lineage. Scientific
Learning is an independently scheduled higher-order process over settled State histories; it is not
an automatic side effect of every batch.

Question answering is read-only. It freezes authorized State/Evidence context, may Search within the
same scope, checks reconciliation coverage, rechecks access and citations immediately before
release, and returns an answer plus coverage limits. It never treats a model answer as a canonical
write.

## 30. Source-specific production behavior

The shared path stays unchanged; each source implements only its provider edge and capability-row
semantics.

### 30.1 Jira

The first recommended governed reference row remains issue descriptions/comments in selected
Projects. Jira supplies strong Project and issue identifiers and exercises moves, edits, comments,
pagination and access narrowing. Production completion requires authoritative treatment of issue
moves, deletes, Project removal, history limits and ambiguous 403/404 responses. The 11,301-record
owner-sandbox run proved the trial path but also exposed sequential grounding as the current large-
import bottleneck; it is not a production throughput result.

### 30.2 Slack

Slack must be certified as separate capability rows:

```text
public channels
private channels for approved installation authority
direct/group messages for approved user/workspace authority
files and file revisions
message edit/delete lifecycle
```

The primary Object is normally the conversation. Sender identity is provenance, not the primary
subject. Membership and enterprise retention can change after capture, so current conversation
authorization must govern Evidence, embeddings, prompts, State and answers. Public channels should
be promoted first; private channels and DMs require a separate security gate even though the trial
client can read them.

### 30.3 Notion

Notion is a mutable document source, not merely a stream of messages. Raw capture must preserve page,
block, parent and pagination topology. Normalization creates deterministic section/chunk Evidence
while retaining page revision identity and exact citations. Current inherited sharing applies to
every section. Block deletion, page moves, page removal, workspace disconnect and changed section
boundaries require explicit lifecycle behavior and document-affine reconciliation.

Large pages are split for physical storage and Retrieval, but semantic batching remains the existing
Think batching. An ingest-time summary must never replace exact raw custody or canonical Evidence.

### 30.4 GitHub work lane

Issues, pull requests, comments, reviews and narrow provider lifecycle projections enter the same
governed Evidence path as other sources. Repository ID is the source-grounded primary Object.
Commits/code changes alone do not automatically run Think; human-authored work records normally
provide the Evidence trigger. Incremental polling rereads all open work and changed closed work from
an overlapping prior capture-start cursor. Absence never silently means deletion.

### 30.5 GitHub code lane

The code lane is a derived context product, not canonical Evidence:

```text
selected Repository + exact default commit
  -> exact snapshot custody/checkout
  -> file/blob inventory
  -> CocoIndex logical chunks across its qualified language profile
  -> file containment + previous/next chunk edges
  -> optional Python/Rust/Go symbol enrichment
  -> ready lexical graph
  -> optional 768-dimensional code embeddings
  -> complete hybrid graph promotion
```

For an open pull request, Fyralis keeps the complete default graph and a small exact head overlay for
changed files. Retrieval constructs the effective view as default files minus changed paths plus the
head versions of those paths. It does not index every branch. Closing the PR retires overlay access;
default-branch promotion follows a later exact commit.

A code-only default commit may produce zero work Evidence. The zero-work receipt still refreshes the
graph, but Think remains unavailable without independent Evidence. This prevents stale code context
without fabricating company activity.

### 30.6 Adding later sources

Email, CRM, calendars, drives and future providers should not add new canonical stores or model
loops. Each adds installation facts, a read-only client, raw normalizer, pure adapter, primary Object
relationship, lifecycle/access policy and fixtures. “Source supported” means every enabled matrix
row passed its own provider, revision, access, recovery and canary gate.

## 31. Retrieval and embedding architecture

### 31.1 Non-code Retrieval

Every Think or answer run starts with mandatory context: trigger Evidence, grounded Objects, current
State and relevant reconciliation coverage. Trusted Retrieval then expands under fixed budgets using
several complementary routes:

1. exact issued handles and source references;
2. Object, actor and source postings;
3. lexical matches over canonical text;
4. optional 512-dimensional Evidence/Proposition vector candidates;
5. temporal/currentness filters and deterministic fusion;
6. canonical PostgreSQL rehydration under the frozen cutoff and principal.

Vector search never replaces lexical or exact lookup. It helps with paraphrases that share meaning
but not words; lexical search remains better for IDs, names, error strings and exact terminology.
The active vector generation pins model ID, model digest, dimensions, Evidence sequence and semantic
version, so replay cannot silently use a newer index.

### 31.2 How the model asks for more context

The model emits a bounded natural-language Search need and references handles already issued in that
turn. Trusted code—not the model—selects tenant, Objects, repositories, commits, access policy,
generation and result budgets. Search is executed within the original frozen snapshot, results are
journaled, and only returned handles/excerpts become usable in the next turn.

```text
model need
  -> validate issued trigger/Object handles
  -> compile trusted scope and query plan
  -> exact/Object/lexical/vector candidate discovery
  -> access/currentness filtering
  -> deterministic fusion and bounded hydration
  -> journal results
  -> resume the same semantic run
```

Search does not spawn an unrelated reasoning session. A provider transport may make another physical
model call, but the journal keeps one semantic run, one frozen authority boundary and one final
atomic admission.

### 31.3 Code Retrieval

Code Search is available only when trusted GitHub Evidence in the current turn identifies an
authorized Repository or exact open-PR overlay. The model provides the question, not an arbitrary
Repository or branch selector. The V2 executor performs:

```text
need text + issued GitHub Evidence
  -> resolve Repository/default-or-PR snapshot from trusted bindings
  -> lexical search
  -> exact-symbol search where qualified symbols exist
  -> optional semantic vector search
  -> reject contradictory same-node candidates
  -> fuse ranks
  -> add bounded containment/adjacent structural context
  -> return exact path, commit, lines, digest and route provenance
```

The minimal graph answers “where is this chunk and what surrounds it?” File nodes contain chunks;
chunks have deterministic previous/next relations; qualified symbols map to their chunks. It avoids
returning one isolated fragment when the definition begins immediately above or the guard continues
below. V1 does not claim exhaustive cross-file references, call graphs or impact analysis. SCIP and
live language servers remain outside the V1 completion boundary unless measured failures justify
them later.

Code can help interpret Evidence—for example, verifying which retry default a pull request changes—
but code alone cannot justify Object State. Final writes still cite canonical Evidence and pass
trusted admission.

### 31.4 Embedding lifecycle and cost controls

Embedding work is content-addressed and resumable. Identical canonical inputs under the same tenant
and model digest reuse cached vectors. Builders checkpoint validated batches, but graph/vector heads
become query-visible only when the complete generation passes integrity checks.

Production policy should be lexical-first:

- make exact/lexical Retrieval available immediately;
- enqueue vectors at lower priority;
- promote hybrid search only after complete coverage;
- retain the lexical generation if embedding fails or exceeds its budget;
- rebuild a new generation for a model change rather than mutating active vectors;
- purge retired derived vectors according to policy without deleting canonical Evidence or code
  custody.

The code path currently pins a local 768-dimensional Jina ONNX artifact and CPU execution. The
general Evidence path fixes 512 dimensions but deliberately leaves the embedding transport/model
caller-selected. Neither is yet a production-selected embedding service.

## 32. Parallel execution and scheduling

### 32.1 Dependency graph

```text
per-source live capture ─┐
per-source backfill ─────┴─> raw custody/topic ─> normalization ─> Evidence coordinator
                                                              |
                                                              v
                                                   grounding/authorization
                                                              |
                         ┌────────────────────────────────────┴─────────────┐
                         v                                                  v
              Evidence vector jobs                                  ready-route queue
                                                                            |
GitHub snapshot jobs -> lexical graph -> optional vectors                    v
                         |                                      assimilation/reconciliation
                         +---------------- Retrieval ------------------------+
                                                                            |
                                                                            v
                                                                   State/answers/Learning
```

### 32.2 Concurrency keys

| Work | Safe parallelism | Required serialization/fence |
| --- | --- | --- |
| Provider acquisition | Across tenants/installations/resources | One cursor/lease owner per installation-resource-generation |
| Raw upload/publish | Across pages/objects | Cursor advances only after every page receipt |
| Normalization | Across raw partitions and objects | Deterministic output identity; one offset commit after all outputs |
| Evidence append | Across different source items | Transactional revision/head compare per tenant/source/item |
| Grounding | Across Evidence/work items | Object/source-reference uniqueness and work-generation lease |
| Authorization controls | Across scopes | Ordered compare-and-set head per installation/resource/item |
| Signal embeddings | Across tenants and batches | One building/active generation transition per tenant/model |
| Code extraction | Across repositories and unchanged blobs | One exact generation identity; atomic head promotion per Repository role |
| Code embeddings | Across repositories/batches | Bounded model worker; complete-only generation promotion |
| Assimilation | Across tenants and persisted batches | Tenant formation lease and exact stored member set |
| Reconciliation | Across independent scopes | Exact target generation and admission fence |
| Questions | Across requests | Frozen snapshot and final access/coverage recheck |

### 32.3 Priority and fairness

A recommended priority order is:

1. access revocation and lifecycle-deny controls;
2. live provider capture;
3. Evidence custody and pending-grounding recovery;
4. grounding/readiness for live work;
5. reconciliation triggered by corrections or revocation cleanup;
6. bounded Think for ready live routes;
7. historical backfill;
8. signal/code embeddings and other rebuildable enrichment;
9. Scientific Learning and offline evaluation.

Use per-tenant quotas at every shared queue so one large backfill or monorepo cannot starve another
tenant. Autoscaling should use queue lag/oldest age and service latency, not CPU alone. Backpressure
first pauses lower-priority producers; it never drops accepted data or widens access.

### 32.4 What can be paused safely

| Paused component | Expected result |
| --- | --- |
| One connector | Only that source's provider backlog grows; other sources continue |
| Kafka/S3 | Cursor/offset stops before custody; provider retry/backoff applies |
| Normalizer | Raw topic lag grows; captured bytes remain recoverable |
| Grounding | Pending-grounding age grows; normalized offsets may already be acknowledged |
| Embeddings | Lexical Retrieval remains available; vector freshness stops advancing |
| GitHub code indexing | Work Evidence continues; old authorized graph remains active |
| Think/model provider | Ready-route backlog grows; ingestion continues |
| Answering | Canonical State/Evidence continues evolving; no stale answer is released |

## 33. Hardware, storage, and capacity planning

There is no honest single machine specification for every company. Volume, raw attachment size,
Repository count, code language mix, model latency, retention and backfill deadline dominate the
answer. The numbers below are deployment starting envelopes to benchmark, not production SLOs.

### 33.1 Measured repository evidence

Current local measurements establish useful lower bounds:

- CocoIndex lexical construction over a 926-file retained tree, with 885 files selected and 5,555
  chunks emitted, completed in about 28 seconds and observed roughly 764 MB process peak RSS on the
  recorded host.
- The same 5,555 chunks took about 56 minutes to embed on a four-core CPU and used about 2.12 GB RSS;
  a larger Go run exceeded 60 minutes near 3.81 GB RSS without publication.
- The retained private V1 snapshot produced 33,667 chunks, 7,632 symbols and 121,223 edges from
  2,324 selected files.
- The Jira owner-sandbox imported 11,301 observations, but sequential trial grounding took roughly
  49 minutes. Grounding writes—not provider acquisition—were the observed bottleneck.

These results support lexical-first publication, separate index resources and concurrent/bulk
grounding work. They do not prove a production throughput target or a GPU implementation.

### 33.2 Required production services

| Service | Primary resource | Production requirement |
| --- | --- | --- |
| PostgreSQL 16 + qualified pgvector | Fast durable IOPS, RAM for hot indexes, connection control | HA/PITR, encrypted storage, tested restore, pgBouncer or equivalent pool, tenant/RLS proof |
| Kafka-compatible transport | Disk throughput, partitions, network | At least three failure-domain replicas or managed equivalent, ACLs, quotas, monitored lag |
| S3-compatible custody | Durable capacity and request throughput | Versioning/immutability policy, encryption, lifecycle/retention, tenant prefix isolation |
| General workers | CPU/network | At least two replicas for stateless roles after singleton leases are proven |
| Grounding/readiness workers | PostgreSQL write capacity | Bounded parallelism, batched reads/writes, per-tenant fairness |
| Code-index workers | CPU/RAM/local scratch | Separate queue/node pool, exact snapshot storage, hard time/RAM/disk limits |
| Embedding workers | Accelerator or substantial CPU | Separate queue; digest-pinned model; no effect on canonical custody when unavailable |
| Think workers | Network/model concurrency and modest CPU/RAM | Per-tenant/model call quotas, durable journals, cost ceilings and kill switch |
| Observability | Metrics/log/trace storage | Content-free labels, alert ownership and retention |

If models are accessed through an external API, Fyralis itself needs no inference GPU for Think. If
the customer self-hosts the LLM, that inference cluster is a separate capacity plan and must not
share guarantees with ingestion or indexing. A local GPU for embeddings is recommended only after
the exact runtime/model passes quality, determinism and resource qualification; the current pinned
code embedder is CPU-only.

### 33.3 Starting deployment envelopes

| Envelope | General application workers | PostgreSQL | Kafka/object custody | Derived indexing | Intended use |
| --- | --- | --- | --- | --- | --- |
| Qualification/pilot | Three nodes totaling 12–24 vCPU and 48–96 GB RAM | 8 vCPU, 32 GB RAM, 500 GB fast SSD | Managed/dev HA-equivalent; size from retained raw bytes | 16 vCPU/64 GB isolated worker; vectors optional | One company, bounded sources/backfill, low Think concurrency |
| Medium-company starting point | Three nodes each 8–16 vCPU/32–64 GB RAM | 16–32 vCPU, 64–128 GB RAM, 1–4 TB fast SSD plus PITR | Three managed/HA brokers; object storage sized for raw retention | 32 vCPU/128 GB scratch-capable pool and, after qualification, one 16–48 GB VRAM embedding worker | Multi-year Slack/Notion/Jira plus tens of repositories |
| Larger/monorepo | Benchmark-derived only | Separate primary/read capacity or partitioning decision | Partition count and retention from measured peak | Multiple repository workers and qualified accelerator pool | Requires a company-specific load/soak and recovery design |

These envelopes assume managed or separately operated Kafka/S3 and an external model provider. They
must be reduced or enlarged from measured queue lag, p95/p99 latency, DB IOPS, index size, model call
concurrency and recovery time. The current Helm defaults of 100–250 millicores and 128–256 MiB are
disabled-contract fixtures, not these envelopes.

### 33.4 Capacity formulas

Use measurements from representative data rather than record count alone:

```text
raw object capacity
  = daily captured bytes * raw retention days * version/replication overhead

Kafka capacity
  = peak accepted bytes/second * topic retention seconds * replication factor

canonical database capacity
  = Evidence payload/indexes + Object/binding history + workflow journals
    + State/Memory history + derived vectors/graph indexes + safety headroom

Think throughput
  = admitted batches/hour * expected physical calls/batch * p95 provider latency

backfill completion time
  = max(provider rate-limit time,
        raw/normalization throughput,
        PostgreSQL append+grounding throughput,
        optional indexing throughput)
```

A 512-float Evidence vector is roughly 2 KiB before tuple and HNSW overhead; a 768-float code vector
is roughly 3 KiB before overhead. Vector indexes can therefore exceed the raw vector payload by a
material factor and must be measured on the exact pgvector settings and corpus. Raw attachments and
large Notion pages often dominate object storage rather than row count.

### 33.5 “Runs smoothly” operational criteria

Hardware is sufficient only when a peak-plus-headroom soak proves:

- live capture latency remains within the approved target during backfill;
- no tenant starves another;
- PostgreSQL connection, IOPS and lock budgets remain below saturation;
- all durable queues stay within oldest-age limits and drain after dependency recovery;
- lexical code/search stays available during embedding builds;
- Think concurrency respects cost/token ceilings without delaying ingestion;
- revocation controls beat ordinary work and propagate within the approved security SLO;
- backup/PITR restore and backlog recovery meet approved RPO/RTO;
- a node/process loss does not produce duplicate canonical effects.

## 34. What is complete and what remains

### 34.1 Complete or substantially implemented

- strict `NormalizedEnvelopeV1`, stable Evidence canonicalization and trusted command derivation;
- immutable PostgreSQL Evidence Ledger, revision/head/anomaly behavior and guarded routes;
- Object Registry, exact source identities, aliases, bindings and correction/merge lineage;
- State-first Semantic Loop, trusted admission, durable journals, assimilation batching,
  reconciliation, Investigations, Scientific Learning contracts and cited answering;
- deterministic lexical Retrieval plus optional generation-pinned Evidence/Proposition vectors;
- local release image, migrations, chart structure, role commands and backup/restore contracts;
- provider-free S3/Kafka custody semantics using memory fakes;
- trial-quality Slack, Notion and Jira acquisition-to-Think paths;
- functionally complete GitHub V1 company-test path, including work Evidence, exact code snapshots,
  CocoIndex graphs, PR overlays, V2 code Search, optional vectors and code-only refresh;
- substantial fixture, fault, replay, scale and live-sandbox evidence.

### 34.2 Not production complete

- actual Kafka/S3 implementations and persistent connector leases/cursors;
- runnable role composition behind the existing deployment commands;
- managed OAuth/secret lifecycle and production onboarding;
- source-neutral adapter/normalizer registry wired to durable transport;
- governed production grounding, source-claim persistence, redrive and throughput improvements;
- current authorization/lifecycle overlays for ordinary Evidence plus complete RLS/tenant isolation;
- deployed owners for signal embeddings and GitHub code indexing;
- production-selected embedding model/transport and representative resource qualification;
- Slack edit/delete/file and private/DM capability certification;
- Notion block/page removal, moves, inherited entitlement and document reconciliation certification;
- Jira live move/delete/Project-removal/rate/history/access qualification for a consenting pilot;
- GitHub production custody/scheduling/webhook, company-scale access and index operations;
- observability, SLOs, retention/purge, PITR, disaster recovery and on-call ownership;
- external image signing/publication and target-cluster IAM/CNI/DNS/admission proof;
- shadow runs, bounded company canaries and explicit Think activation.

The product is therefore model-core complete and source-trial capable, with GitHub V1 functionally
complete for testing. It is not yet a production ingestion product.

## 35. Recommended implementation roadmap

The fastest reliable path is to finish the shared backbone once, prove one complete capability row,
then promote the existing source implementations. Building four separate production lanes first
would duplicate custody, recovery, access and operational defects.

### 35.1 Workstreams and dependency order

```text
TRACK A — shared durable backbone
  decisions -> S3/Kafka/checkpoints -> normalizer runtime -> Evidence consumer
       -> grounding -> authorization/readiness -> operability

TRACK B — source promotion
  Jira reference row ─┐
  Slack public row ───┼─> shared backbone fixtures/shadow/canary
  Slack private/DM ───┤
  Notion documents ───┤
  GitHub work ─────────┘

TRACK C — derived context
  signal embedding owner
  GitHub snapshot/code-index owner -> lexical -> optional vectors/PR overlays

TRACK D — production foundation
  signed image + target cluster + RLS + secrets + telemetry + backup/PITR
```

Tracks can develop provider-specific fixtures and isolated components in parallel. Integration gates
remain ordered: no source gets route release until the common grounding/access gate passes, and no
Think worker activates until security and external authorization pass.

### 35.2 Proposed PR boundaries

| Boundary | Deliverable | Exit gate |
| --- | --- | --- |
| PROD-R0 | Rebaseline the governing plan after GitHub V1; decide concrete local/production Kafka, S3, secret manager, index-role names and first pilot row | Named decisions, lifecycle inventory and no code |
| PROD-R1 | Real S3-compatible immutable raw store, Kafka producer/consumer receipts, persistent installation/resource lease and cursor | Object + broker confirmation before cursor; crash/replay/ACL tests |
| PROD-R2 | Runnable raw-normalizer over durable raw messages with normalized/control/DLQ topics | Confirmed output before raw offset; malformed/partial publish/redrive tests |
| PROD-R3 | Source-neutral normalized consumer and Evidence coordinator using current Jira/GitHub adapters | Durable pending-grounding receipt before offset; duplicate/conflict/concurrency tests |
| PROD-R4 | Durable primary-claim/actor/mention grounding and repair/redrive | Exact hit/miss/ambiguity/correction; no readiness promotion |
| PROD-R5 | Current installation/resource/item authorization heads, revocation propagation, RLS and sole READY writer | Complete operation/race/cross-tenant matrix; first claimable scripted route |
| PROD-R6 | Retrieval-index and code-index job ownership, lexical-first promotion, resource/cancellation/retry telemetry | Failure leaves canonical data and previous indexes usable; exact replay |
| PROD-R7 | Jira reference row through the complete governed path | Provider-free load/failure gate, then consenting-company shadow with Think off |
| PROD-R8 | Promote GitHub work and code lanes to governed custody/index roles | Multi-Repository incremental/code-only/PR/access/recovery and company-scale gate |
| PROD-R9 | Promote Slack public channels, then private/DM rows separately | Membership/edit/delete/revocation/shadow gates per row |
| PROD-R10 | Promote Notion pages/blocks | Large-document revision/removal/move/entitlement/reconciliation gates |
| PROD-R11 | Operability and release qualification | Sustained load, backlog recovery, signed image, target cluster, PITR/RPO/RTO |
| PROD-R12 | Bounded company canary and activation | Exact scope, cost cap, rollback, observation window and explicit Think approval |

No PR should introduce a provider, transport, persistence design, identity semantics and Think
activation simultaneously. Each boundary starts with tests, keeps new roles disabled, and leaves a
recoverable previous state.

### 35.3 Immediate next move

Before source code resumes, amend the production-readiness plan with the post-GitHub state and obtain
the concrete PROD-R0 decisions. Then implement PROD-R1 with one local/provider-free S3/Kafka stack
and abstract protocols that also support the selected BYOC services. Jira remains the best reference
row because it is structured and already exposed the grounding throughput bottleneck. Slack, Notion
and GitHub teams can concurrently prepare raw/normalized parity fixtures, but they should not create
parallel production coordinators.

## 36. Decisions and external facts still required

Repository work can recommend but cannot invent:

1. the supported BYOC Kafka-compatible and S3-compatible products, plus the local reference stack;
2. the customer secret manager and OAuth/App credential handoff model;
3. whether `retrieval-indexer` and `code-indexer` become two deployed roles or two isolated job
   classes under one role, including their database grants and node pools;
4. the production Evidence embedding model/transport and whether code embedding uses a qualified
   accelerator, different model, or remains optional lexical-first;
5. the first consenting pilot company/source/resource scope and exact permissions;
6. retention, deletion/legal purge, latency, backlog, throughput, cost, RPO/RTO and on-call targets;
7. target Kubernetes/cloud topology, IAM, CNI, DNS, registry and OIDC signing authority;
8. model provider, data-egress policy, per-tenant token/call budgets and activation authority;
9. the precise certification order after Jira: GitHub, Slack public, Slack private/DM, and Notion;
10. explicit Think activation for each serving scope.

Until those facts are approved, local/provider-free work may prove mechanisms and failure recovery,
but it must remain disabled and must not claim production readiness.

## 37. Final product definition of done

Fyralis V1 ingestion is complete only when every enabled capability row satisfies all of the
following at the same released revision:

- trusted installation and managed secrets;
- bounded live/backfill acquisition with one cursor owner;
- immutable raw custody and broker-confirmed handoffs;
- deterministic normalized envelopes and redrive;
- canonical Evidence with exact revision/idempotency behavior;
- required Object grounding and correction;
- current mutable access/lifecycle enforcement at every exposure point;
- asynchronous, rebuildable Retrieval/code indexes with proven resource bounds;
- durable batching, Retrieval, Semantic Loop, admission and reconciliation;
- cited answer release under current access;
- tenant isolation and least privilege across database, Kafka, S3 and runtime identities;
- privacy-safe telemetry, on-call recovery, backup/PITR and approved SLO/RPO/RTO;
- deterministic replay, sustained load, provider shadow, bounded canary and rollback;
- exact signed release and target-cluster qualification;
- explicit scope-by-scope source intake, route release and Think activation.

At that point, adding another source is mostly a new certified provider edge. Until then, the right
strategy is not to add more direct trial paths; it is to finish the shared custody, authorization,
indexing and operating system that lets every source use the same trustworthy company brain.
