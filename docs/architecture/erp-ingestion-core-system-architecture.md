# ERP ingestion core system architecture

- **Status:** proposed, provider-free
- **Date:** 2026-11-25
- **Implementation base:** `origin/codex/fyralisv1-consolidated@e668d7cd`
- **Companion plan:**
  [ERP ingestion core implementation plan](erp-ingestion-core-implementation-plan.md)

## 1. Decision

Build the ERP ingestion core as a small extension of Fyralis's existing native ingestion runtime,
not as a second ingestion stack. The core starts after an installation and resource scope have been
approved. It executes bounded capture work in either Fyralis infrastructure or a customer-network
edge agent, then joins the existing path at exact raw custody:

```text
approved installation and resource
        -> bounded capture assignment
        -> cloud executor or outbound-only edge agent
        -> exact raw object + confirmed raw publication
        -> deterministic normalization
        -> NormalizedEnvelopeV1 / control / DLQ
        -> existing durable canonical owner
```

The first implementation is provider-free. It uses a strict synthetic ERP fixture to prove the
backbone before any provider-specific connector is authorized.

## 2. Scope

### Goals

- provide one execution model for remotely reachable and private-network ERP deployments;
- preserve exact source bytes before checkpoint advancement;
- support independent live and bounded backfill lanes;
- make restart, duplicate delivery and partial failure safe and observable;
- isolate future provider logic behind a narrow adapter boundary;
- reuse Fyralis's current raw custody, normalization, Evidence and deployment roles; and
- establish executable success gates before a real provider is added.

### Non-goals

- no provider-specific integration, authentication flow, endpoint or payload mapping;
- no write-back from Fyralis into an ERP;
- no universal contacts, invoices, inventory or accounting database schema;
- no direct model or Think call from acquisition or normalization;
- no production qualification, live-provider claim or customer rollout; and
- no new projection merely to make hypothetical future reporting easier.

## 3. Current Fyralis foundation

The core must extend these current owners rather than replace them:

| Existing boundary | Current evidence | ERP-core use |
|---|---|---|
| Installation and resource state | `AcquisitionInstallationV1` and `AcquisitionResourceV1` in `src/fyralis/connectors/runtime/acquisition.py` | Keep tenant, installation generation, authority digest, secret reference, resource, lane and concurrency ownership. |
| Durable cursor-last state machine | `connector_runtime.ingestion_installations`, `ingestion_resources` and `raw_capture_attempts` in migration `connector_runtime/002_ingestion_acquisition.sql` | Reuse leases, fencing, prepared attempts, receipts and cursor compare-and-swap. |
| Exact raw capture | `RawCaptureCommandV3`, `capture_raw_page_v3` and immutable S3 custody | Use one central custody path for cloud and edge bytes. |
| Raw delivery | confirmed raw broker receipt before acquisition completion | Preserve publication-before-cursor ordering. |
| Normalization | `RawNormalizer`, raw integrity verification, normalized/control/DLQ publication and raw-offset commit | Add only a provider-neutral ERP normalizer fixture initially. |
| Canonical handoff | `NormalizedEnvelopeV1` and `DurableDeliveryReceiptV1` | Route through the existing Evidence, document, control or quarantine owner; do not add another canonical writer. |
| Deployable roles | `webhook-api`, `poll-backfill`, `raw-normalizer`, `evidence-coordinator` and existing downstream roles | Extend composition only where a proved ERP responsibility cannot fit an existing role. |

Existing source connectors, historical migrations, receipts and provider-specific behavior remain
unchanged.

## 4. System context

```mermaid
flowchart LR
    Operator[Company operator]
    ERP[ERP deployment]
    Core[Fyralis ERP ingestion core]
    Platform[Existing Fyralis evidence platform]
    Ops[Operations and security]

    Operator -->|approves source and scope| Core
    Core -->|bounded read-only requests| ERP
    ERP -->|records, events or files| Core
    Core -->|verified normalized deliveries| Platform
    Ops -->|secrets, policy, health and audit| Core
```

The operator approves authority and scope. The core reads only that scope. Fyralis's existing
canonical owners decide what normalized data becomes durable Evidence or another supported
projection.

## 5. High-level containers

```mermaid
flowchart LR
    subgraph Control[Central control plane]
        Lifecycle[Installation lifecycle]
        Scheduler[Scheduler and acquisition ledger]
        Dispatch[Capture dispatch gateway]
    end

    subgraph Execution[Execution plane]
        Cloud[Cloud executor]
        Edge[Outbound-only edge agent]
        Adapter[Provider adapter]
    end

    subgraph Data[Existing Fyralis data plane]
        Custody[Raw custody service]
        Raw[(Immutable raw objects)]
        Broker[(Raw and normalized streams)]
        Normalizer[Raw normalizer]
        Canonical[Canonical delivery owner]
    end

    Lifecycle --> Scheduler
    Scheduler --> Dispatch
    Dispatch --> Cloud
    Dispatch --> Edge
    Cloud --> Adapter
    Edge --> Adapter
    Adapter -->|exact bytes + cursor proposal| Custody
    Custody --> Raw
    Custody --> Broker
    Broker --> Normalizer
    Raw --> Normalizer
    Normalizer --> Broker
    Broker --> Canonical
    Custody -->|durable receipt| Scheduler
```

The edge agent does not receive database, broker or object-store credentials. It maintains an
encrypted local spool and communicates outbound to the dispatch/custody gateway. Central custody
validates the assignment and generation, stores the exact bytes, confirms publication and only
then permits the scheduler to advance the cursor.

## 6. Component responsibilities

### 6.1 Installation lifecycle

- owns tenant, source instance, installation ID and generation;
- retains only a secret reference, never a raw credential;
- verifies and records approved authority and resource scope before activation; and
- permanently fences stale generations from new work.

The existing source onboarding lifecycle remains the authority owner. ERP work may later mount a
provider-owned onboarding adapter, but onboarding is not part of this core implementation.

### 6.2 Scheduler and acquisition ledger

- selects one eligible live or backfill resource;
- obtains a generation-bound, fenced lease;
- derives a deterministic assignment and capture identity before provider I/O;
- prepares the durable capture attempt after the exact bytes, digest and cursor proposal are known
  but before raw custody;
- dispatches one bounded assignment;
- records the exact raw custody receipt; and
- advances the cursor by compare-and-swap only after durable custody and publication.

Live and backfill are separate resources and cursors. Backfill cannot overwrite or implicitly
advance live state.

### 6.3 Capture dispatch gateway

This is the only new deployment-neutral seam expected by the design. Its minimal assignment carries:

- tenant, source instance, installation and generation identity;
- resource ID, resource kind and live/backfill lane;
- opaque cursor-before value and bounded page/record limits;
- capture ID, attempt identity, expiry and fencing proof; and
- an opaque provider configuration reference, not a credential value.

Its completion accepts exact bytes, their digest, a cursor-after proposal, cycle state and a typed
provider outcome. It must validate the assignment before the credential is resolved or the cursor is
changed. The implementation should name and version this contract only when Phase 1 proves the
existing acquisition call shape cannot carry it directly.

### 6.4 Cloud executor

- runs inside Fyralis infrastructure when the ERP is reachable from that network;
- resolves the secret through the existing deployment-managed boundary;
- invokes one provider adapter operation; and
- sends the result to the same custody completion path used by the edge agent.

It is an execution profile, not a different ingestion architecture.

### 6.5 Edge agent

- runs in the customer network for private or on-premise deployments;
- opens outbound-only authenticated HTTPS connections;
- stores pending assignments and exact responses in an encrypted, bounded spool;
- retries upload without repeating provider I/O when bytes are already spooled; and
- deletes a spool item only after a matching central durable receipt.

It cannot advance a central cursor, write canonical data or accept inbound Internet connections.
Loss of central connectivity delays ingestion but does not lose an already captured page.

### 6.6 Provider adapter boundary

A future adapter owns only provider-specific behavior:

- build and authenticate a bounded read request;
- translate an opaque provider cursor without interpreting it in the core;
- return exact response bytes and a typed next-page/cycle result;
- classify retryable, rate-limited, authorization and terminal failures; and
- deterministically normalize a supported raw resource.

The adapter does not own leases, durable cursors, raw storage, broker offsets, canonical writes,
access authorization or model execution. The provider-free prototype supplies a strict synthetic
adapter through this same boundary.

### 6.7 Raw custody and normalization

Both execution profiles converge on `RawCaptureCommandV3` and `capture_raw_page_v3`. The raw object
digest and message digest are verified before a `RawCustodyReceiptV3` is accepted. The normalizer
then reloads those bytes, verifies length and digest, and produces at least one confirmed outcome:
normalized envelope, control or DLQ. Only then may the raw offset be committed.

### 6.8 Canonical delivery

The first core uses existing `NormalizedEnvelopeV1` variants and the existing canonical owners.
Synthetic fixtures may exercise Evidence snapshot, access transition and lifecycle transition
variants. They do not establish a universal ERP business model. A normalized broker offset is
committed only after `DurableDeliveryReceiptV1` proves a durable Evidence, control, projection or
quarantine outcome.

## 7. Primary data flows

### Cloud-reachable pull

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant C as Cloud executor
    participant A as Synthetic adapter
    participant R as Raw custody
    participant N as Normalizer
    participant E as Canonical owner

    S->>S: lease and derive assignment
    S->>C: bounded capture assignment
    C->>A: read page at cursor-before
    A-->>C: exact bytes and cursor proposal
    C->>S: prepare attempt with digest and cursor proposal
    C->>R: complete assignment with exact bytes
    R->>R: store object and confirm raw publication
    R-->>S: durable custody receipt
    S->>S: compare-and-swap cursor
    R->>N: raw delivery
    N->>E: normalized delivery
    E-->>N: durable delivery receipt
```

### Private-network pull

```mermaid
sequenceDiagram
    participant S as Scheduler
    participant G as Dispatch gateway
    participant E as Edge agent
    participant P as Synthetic private ERP
    participant R as Raw custody

    S->>S: lease and derive assignment
    S->>G: publish assignment
    E->>G: outbound authenticated poll
    G-->>E: bounded assignment
    E->>P: read one page
    P-->>E: exact response bytes
    E->>E: encrypt and fsync spool item
    E->>G: upload assignment result
    G->>S: prepare attempt with digest and cursor proposal
    G->>R: central custody and raw publication
    R-->>G: durable custody receipt
    G-->>E: matching acknowledgement
    E->>E: remove acknowledged spool item
    G-->>S: completion receipt
    S->>S: compare-and-swap cursor
```

If the upload response is lost, the edge agent repeats the same assignment result. The central path
must return the same receipt for the same identity and bytes, and quarantine an identity reused with
different bytes.

### Later ingress profiles

Push events, scheduled file imports and database/CDC readers may later produce the same raw capture
command. They are extension profiles, not part of the first executable core. Each must first prove
its own authority, completeness and checkpoint semantics; all still converge before normalization.

## 8. Required invariants

1. One installation generation is the authority boundary for every assignment, credential read,
   raw capture and cursor update.
2. A provider cursor advances only after exact object custody and confirmed raw publication.
3. A raw offset commits only after confirmed normalized, control or DLQ publication.
4. A normalized offset commits only after a matching durable canonical or quarantine receipt.
5. Replaying the same capture identity and bytes is idempotent; the same identity with different
   bytes is a conflict and cannot silently replace custody.
6. Every accepted raw delivery produces an outcome. There is no silent-drop path.
7. The normalized access assertion is not current authorization. Canonical release reloads trusted
   authority and access state.
8. No acquisition, edge or normalization process can call Think or become a canonical writer.
9. Provider error bodies and raw business payloads do not enter ordinary logs or metrics.
10. An edge spool item is removed only after a matching central durable receipt.

## 9. Failure and recovery model

| Failure | Required behavior |
|---|---|
| Process stops before provider response | Lease expires; attempt resumes or is safely retried. Cursor is unchanged. |
| Response obtained but not custodied | Cloud retries the bounded call if no exact bytes survive; edge retries from its encrypted spool when bytes survive. Cursor is unchanged. |
| Object stored, raw publication fails | Reuse the immutable object and repeat confirmed publication without another provider read. |
| Raw publication succeeds, cursor update fails | Replay the prepared attempt, validate the same receipt and advance by fenced compare-and-swap. |
| Normalizer stops after publish | Re-delivery produces the same message keys and canonical bytes; raw offset advances after confirmation. |
| Canonical consumer stops after commit | Re-delivery returns the matching durable receipt and then commits the broker offset. |
| Credential expires or authority changes | Fail closed, emit a typed operator condition and require a successor generation or approved recovery. |
| Provider rate-limits | Record a bounded retry time and release work; do not busy-loop or let backfill starve live work. |
| Edge disconnects | Keep encrypted bounded spool, report age/capacity and resume outbound upload later. |

## 10. Deployment profiles

| Profile | Executor location | Network rule | Local durable state | Central downstream path |
|---|---|---|---|---|
| Cloud-reachable ERP | Fyralis workload | outbound to approved ERP endpoints | no provider data beyond bounded process/retry needs | existing custody, broker, normalizer and canonical roles |
| Private-network ERP | customer edge host | outbound-only to Fyralis gateway and local ERP | encrypted bounded spool | same central custody, broker, normalizer and canonical roles |
| Synthetic qualification | test containers or processes | isolated/mock endpoints | temporary fixtures and optional edge spool | production-shaped adapters with models disabled |

The first deployment proof should reuse `poll-backfill` and `raw-normalizer`. A dedicated edge image
is justified because it crosses a different trust and network boundary. A new central service is not
justified unless the dispatch gateway cannot be mounted safely into an existing non-Think role.

## 11. Security model

- least-privilege, read-only provider authority;
- secret references in control-plane state and deployment-managed secret resolution;
- mutual authentication and assignment expiry for edge traffic;
- tenant, source, installation, generation and resource binding on every message;
- encrypted transport, raw objects and edge spool;
- content-free operational receipts and redacted errors;
- bounded resource allowlists, page limits and payload limits; and
- explicit pause, generation fencing and credential-rotation behavior.

## 12. Operability and scaling

Partition work and ordered broker traffic by tenant/source/installation/resource so one resource is
serial while unrelated resources can scale independently. Respect installation concurrency limits,
provider rate windows and bounded pages. Keep live and backfill queues independently observable.

Every capture should be traceable through:

```text
installation generation -> resource/lane -> lease/fence -> capture attempt
-> raw object/message -> normalization output -> durable delivery receipt
```

Minimum metrics are eligible-work age, cursor age, capture rate/failures, rate-limit delay, raw and
normalized lag, DLQ/redrive count, edge spool bytes/age, stale-generation rejection and reconciliation
drift. Metrics must use bounded labels and contain no business payload.

## 13. Lifecycle accounting

This documentation change adds no runtime behavior.

| Category | Architecture decision |
|---|---|
| Add later | A deployment-neutral capture assignment/completion seam only if the current acquisition API cannot serve both profiles; a strict synthetic ERP fixture; an edge agent and its encrypted spool; focused proof artifacts. |
| Modify later | Existing acquisition composition, role configuration and provider-neutral tests only where the implemented seam requires it. |
| Supersede | No current contract in the documentation slice. A provider-local cursor or direct canonical write would be superseded if discovered during implementation. |
| Retire/delete | Nothing now. Temporary bridges must name an owner and be removed in the same change that proves their replacement. |
| Preserve | Current source connectors, raw/canonical contracts, historical migrations and receipts, source onboarding, provider-specific behavior and model-side boundaries. |
| No change now | Runtime, schemas, migrations, configuration, tests, deployment, proof receipts and production state. |

The implementation plan must repeat this accounting with exact files once Phase 0 inventories the
actual change surface.
