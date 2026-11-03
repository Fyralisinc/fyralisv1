# Recommended multi-source ingestion architecture

- **Date:** 2026-11-03
- **Selected option:** C — shared Fyralis ingestion framework with source-native acquisition;
  official MCP only as an optional non-authoritative edge
- **Architectural effect:** no replacement of the accepted V1 ingestion architecture
- **Scope:** recommendation only; no runtime, schema, migration, or deployment change is authorized

## Decision

Use the current Fyralis connector and ingestion boundaries as the production architecture. Connect
to each source with its native API, webhook, change feed, or official client library; archive the
exact acquisition payload before advancing the provider checkpoint; normalize deterministically;
then enter the existing canonical Evidence and current-access paths.

MCP may be added later in either of two narrow roles:

1. an **assistant edge** that invokes official vendor tools for interactive, non-completeness-critical
   work; or
2. a **Fyralis MCP facade** over already-authorized canonical data, so assistants consume Fyralis
   semantics without receiving provider credentials.

MCP must not become a second canonical writer or a source cursor authority.

## Options considered

### Option A — one generic MCP ingestion plane

```text
vendor/community MCP servers -> generic MCP poller -> normalization -> Evidence
```

**Advantages:** one transport/client shape; quick demonstrations; vendor-hosted OAuth in several
products.

**Disqualifying gaps:** no standard provider checkpoint, event replay, deletion/access-loss
contract, raw-object guarantee, or corpus completeness. Telegram and Signal lack official servers;
Google's servers are preview; community servers add supply-chain and credential risk. Source-specific
logic returns as custom polling and reconciliation, negating the supposed simplicity.

**Decision:** reject for canonical ingestion.

### Option B — fully bespoke source services

```text
one independently deployed service per source -> each owns custody, normalization, and delivery
```

**Advantages:** maximum provider specificity and isolated scaling.

**Costs:** repeats checkpoint, secret, retry, custody, observability, and delivery machinery; creates
many releases and architectural paths. This conflicts with the accepted modular-monolith/one-release
direction and the implemented shared connector runtime.

**Decision:** reject as unnecessary operational fragmentation.

### Option C — shared framework, native acquisition adapters, optional MCP edge

```text
source-native API/webhook/client
  -> shared installation, scheduling, custody, retry, and reconciliation framework
  -> source-specific deterministic normalizer
  -> existing normalized/Evidence/current-access path

official MCP -> optional interactive tools only
```

**Advantages:** preserves provider semantics and the current Fyralis contracts while sharing the
mechanics that are actually common. It reuses nine connector packages and avoids two accidental
architectures.

**Decision:** select.

### Comparative architecture assessment

| Dimension | A — MCP-centric | B — native services per source | C — shared framework + native adapters + optional MCP |
| --- | --- | --- | --- |
| Architectural complexity | Superficially low, but source cursor/recovery logic leaks into generic poller | High: common mechanics repeated across services | Medium and bounded: common mechanics shared; semantics stay in adapters |
| Reliability | Low/Medium; depends on tool surfaces not designed as change feeds | High if every service is fully engineered | High; native recovery semantics plus shared custody |
| Scalability | Unclear server concurrency and transformed payload overhead | High but operationally expensive | High where needed: partition by installation/resource, isolate heavy bytes |
| Maintainability | Tool/schema changes across remote servers; community risk | Many releases, dependencies, and runbooks | One release/runtime family; source adapters version independently in code |
| Security | Remote/user-delegated credentials, prompt/tool injection, opaque data handling | Strong isolation possible but large secret/attack surface | Least-privilege native principals; optional MCP credentials isolated from ingestion |
| Observability | Tool success visible; corpus convergence usually opaque | Can be excellent but implemented repeatedly | Shared lag/custody/drift metrics plus provider-specific checkpoints |
| Data completeness | Low/unknown without custom native reconciliation | High | High; native backfill/events/reconciliation are authoritative |
| Operational cost | Low for demos, unpredictable for large backfills and failures | Highest deployment/on-call cost | Moderate; shared workers and queues, source-specific quota policies |
| Vendor dependency | MCP server plus provider API behavior; community servers add another owner | Direct provider dependency | Direct provider for ingestion; MCP dependency only for optional features |
| Fit with Fyralis | Poor: creates a second acquisition model | Poor/partial: fragments accepted one-release design | Strong: matches current packages, contracts, roles, and proof strategy |

## Target flow

```mermaid
flowchart LR
    subgraph Sources[Authorized source systems]
      N[Notion]
      S[Slack]
      F[Fireflies]
      G[Google Workspace]
      T[Telegram TDLib]
      GH[GitHub]
      J[Jira]
      SG["Signal experiment<br/>closed by default"]
    end

    subgraph Acquisition[Source-native acquisition]
      WH[Signed webhooks / Pub/Sub / Workspace Events]
      API[REST / GraphQL / change feeds]
      CL["Official client state<br/>TDLib"]
      RECON[Scheduled backfill and reconciliation]
    end

    Sources --> WH
    Sources --> API
    T --> CL
    WH --> WAKE[Verify, dedupe, enqueue wakeup]
    WAKE --> API
    CL --> RAW
    API --> RAW[Immutable raw S3 custody]
    RECON --> API
    RAW --> RK[Raw Kafka]
    RK --> NORM[Deterministic source normalizer]
    NORM --> NK[NormalizedEnvelopeV1 / normalized Kafka]
    NK --> EV[Canonical immutable Evidence]
    EV --> ACCESS[Current access and lifecycle overlay]
    ACCESS --> READY[Grounding and READY_FOR_THINK gate]

    subgraph OptionalMCP[Optional non-authoritative MCP edge]
      VMCP[Official vendor MCP servers]
      FMCP[Future Fyralis MCP facade]
    end
    VMCP -. interactive read or operator task .-> UI[Assistant / operator]
    READY -. authorized canonical retrieval .-> FMCP
    FMCP -.-> UI

    SG -. legal and security gated local experiment .-> RAW
```

Notifications are wakeups. They are not acknowledged as a provider checkpoint until their hydrated
payload is under immutable custody and the source-specific checkpoint transaction is durable. This
preserves the accepted custody rule in the
[production-readiness plan](../plans/fyralis-v1-ingestion-production-readiness-plan.md).

## Connector contract

Each production source adapter owns only the source-specific parts:

- installation authority and selected resource scope;
- credential reference and required scopes;
- initial inventory/backfill plan;
- event verification and dedupe identity;
- provider cursor/checkpoint and reset behavior;
- provider request pacing, retry classification, and reconciliation;
- stable source object/revision identity;
- exact normalization into the existing source-neutral envelope variants;
- access/lifecycle signals and their confidence.

The shared runtime owns:

- secret-reference resolution at the owning process only;
- per-provider and per-tenant scheduling/fairness;
- raw byte custody, digest, lineage, and broker acknowledgement;
- retry/backoff, quarantine, redrive, and operator status;
- common metrics, audit receipts, and activation fencing;
- normalized Kafka delivery and canonical Evidence handoff.

The canonical layer continues to own Object grounding, immutable Evidence, present authorization,
route readiness, and Think admission. A connector or MCP server never becomes Object authority.

## Acquisition decision by source

| Source | Authoritative acquisition | Notification role | Reconciliation boundary | MCP role |
| --- | --- | --- | --- | --- |
| Notion | Data API, recursive blocks/data sources/comments/files | Signed webhook wakeup | Selected-root inventory plus content/access digest | Optional interactive search/read |
| Slack | Web API history/replies/files/users | Signed Events API | Channel/thread overlap and membership/file inventory | Optional search/read; never message cursor |
| Fireflies | GraphQL | Signed transcription webhook | Date-window transcript inventory | Optional per-user retrieval |
| Gmail | Gmail API messages/threads/attachments/history | Pub/Sub wakeup | Mailbox full resync on invalid history plus periodic drift checks | None in canonical path |
| Calendar | Calendar API | Watch channel wakeup | Per-calendar sync token; full resync on 410 | None in canonical path |
| Drive/Docs/Sheets | Drive changes + Drive/Docs/Sheets APIs | Drive watch/Workspace events where applicable | Selected roots/shared drives plus permission digest | None in canonical path |
| Meet/Gemini | Meet API + Drive artifact hydration | Workspace Events | Recent conference/artifact inventory | None; no dedicated official Meet MCP |
| Telegram | Official TDLib and its persisted state | TDLib updates | Per-chat history plus update-gap recovery | No community MCP |
| Signal | No production path selected | Unofficial client receive only in experiment | Device-local inventory only | No community MCP |
| GitHub | GitHub App REST/GraphQL | Signed webhooks | Repository/resource inventory and updated overlap | Optional ad hoc repository/work-item access |
| Jira | REST API/JQL | Webhooks | Ordered updated-window overlap and project inventory | Optional interactive Rovo tools |

See the [comparison](source-integration-comparison.md) for exact content, IDs, and provider sources.

## Identity and revision model

The common canonical key should remain conceptually:

```text
(tenant_id, installation_id, source_kind, resource_kind, source_resource_id, source_revision_id)
```

`source_resource_id` is provider-native and never a title, URL, email address, Jira key, filename,
or display name when a stable opaque ID exists. `source_revision_id` is the narrowest provider
revision that can be proved; otherwise it is a canonical digest over the exact normalized source
snapshot plus lifecycle state.

Examples:

- Slack message: `team_id/channel_id/message_ts`; revision is edit timestamp + digest.
- Gmail: authorized mailbox + `message.id`; mailbox projection tracks `historyId` and labels.
- Calendar occurrence: calendar ID + event ID + original start for an exception; `etag`/sequence.
- Drive: corpus/drive ID + file ID; content version/checksum and a separate permission digest.
- Telegram: connected account + chat ID + message ID; edit date/content digest.
- GitHub: app installation + repository/node/resource IDs; commit SHA for code.
- Jira: cloud/site + issue/resource ID; issue key remains a mutable display identifier.

Cross-source entity resolution stays downstream. An email address or person name can propose a
Person link but cannot collapse source identities. A Calendar event, Meet conference, Fireflies
transcript, and Drive transcript file should remain separate source records related by trusted
provider links, meeting codes, temporal/participant evidence, and exact business rules.

## Permissions and lifecycle

Immutable source history and current permission are different axes:

```mermaid
stateDiagram-v2
    [*] --> Captured: raw payload under custody
    Captured --> Current: source still visible and in selected scope
    Current --> Revised: later provider revision
    Revised --> Current: current projection advanced
    Current --> Revoked: access lost or resource leaves scope
    Current --> Deleted: explicit source deletion
    Revoked --> Current: access restored and reconciled
    Deleted --> [*]: Evidence retained; current use denied
```

When a provider reports only “removed” and cannot distinguish deletion from lost access, Fyralis
must preserve Evidence but deny current use until reconciliation. This is especially important for
Drive change logs and user-authorized MCP access. No absence from search results should be converted
directly into a deletion.

## Authentication and secret isolation

- Prefer machine principals designed for integrations: GitHub App installations, Slack apps,
  Notion integrations, Jira OAuth/service credentials, and Google service accounts only where
  domain-wide delegation is explicitly approved.
- Where user authority is unavoidable, record the exact subject/principal and selected scope.
  Token visibility must never be interpreted as tenant-global access.
- Store only secret references in configuration and state. Resolve credentials inside the
  acquisition process that owns the source; never place provider tokens in normalized envelopes,
  Kafka, proof bundles, logs, or MCP prompts.
- Verify webhook signatures before body parsing where the provider supports them. Queue quickly,
  archive exact bytes, and hydrate asynchronously.
- Pin and attest local native dependencies such as TDLib. Signal experiments require a separate
  hardened device/key boundary and remain disabled.
- Do not allow vendor MCP tools to execute arbitrary writes from ingested content. Official Google
  MCP documentation explicitly calls out indirect prompt injection; the same control is prudent for
  every assistant tool surface.

## Rate limiting and backpressure

Use one shared scheduler interface with provider-specific policy, not one universal numeric limit.
Limits vary by method, workspace, app class, plan, installation, and response headers.

Required controls:

- token buckets keyed at the provider's documented quota boundary;
- `Retry-After` and provider-specific reset headers as authority;
- exponential backoff with jitter for transient errors; no blind retry for authorization failures;
- tenant fairness and bounded independent-resource concurrency;
- sequential pagination inside one cursor chain;
- separate priority for webhook hydration, steady incremental sync, initial backfill, and
  reconciliation;
- raw Kafka backpressure propagated to acquisition by pausing cursor advancement, not dropping;
- large media/document fetches in a byte-budgeted queue separate from metadata.

For Telegram, one session owner serializes TDLib state while downstream chat/media normalization can
scale independently. For Google, cursors remain per authorized mailbox/calendar/corpus. For Slack,
rate policy must distinguish internal/Marketplace apps from restricted commercial distribution.

## Observability and correctness gates

Per installation and resource scope, expose:

- provider checkpoint age and last successful advance;
- oldest unhydrated event age and webhook verification failures;
- backfill pages/items/bytes remaining and completion receipt;
- reconciliation inventory size, drift count, and unresolved access changes;
- rate-limit wait, retry class, auth failures, and provider latency;
- raw custody → normalized → Evidence latency and DLQ/quarantine count;
- duplicate/revision-conflict counts;
- current-access denials and stale authority version;
- artifact extraction status for files, PDFs, Docs, Sheets, and media.

A green tool-call health check is insufficient. Production readiness requires a bounded corpus
inventory, restart/replay proof, missed-event recovery, explicit lifecycle behavior, and evidence
that no cursor advanced ahead of custody.

## Significant-change lifecycle accounting

This recommendation deliberately avoids a replacement migration:

| Category | Treatment |
| --- | --- |
| Added | Research documents only; later implementation may add Meet resource handling and an optional MCP edge behind a separate authorization |
| Modified | No runtime path, contract, schema, migration, configuration, test, or proof artifact in this research change |
| Superseded | The hypothesis that MCP could replace source-native continuous sync |
| Retired/deleted | Nothing in the repository |
| Preserved | All nine connector packages, raw custody, Kafka boundaries, `NormalizedEnvelopeV1`, canonical Evidence, access/lifecycle overlays, and current proof history |
| Compatibility path | None proposed; MCP is not a dual-write or fallback canonical writer |
| Deferred | Live provider qualification, dedicated Meet lifecycle implementation, upstream DocuSign/Carta/Deel decisions, and any Signal experiment require their own authorized work packages |

If a future MCP proof is run, its cleanup gate is exact: remove the MCP acquisition experiment when
it cannot demonstrate field parity, stable revision identity, restart-safe checkpointing, access/
deletion convergence, and raw-custody ordering against the native connector. The native path remains
the sole semantic authority throughout; there is no temporary dual-write to clean up.

