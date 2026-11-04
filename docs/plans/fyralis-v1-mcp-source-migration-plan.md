# Fyralis V1 MCP source migration plan

- **Date:** 2026-11-04
- **Status:** Proposed for project/change-owner review; no runtime migration is authorized by this
  document.
- **Goal:** Make MCP the familiar, low-friction connection surface for Fyralis sources without
  weakening the existing source fidelity, durable custody, access, lifecycle, Evidence or retrieval
  guarantees.

## 1. Executive decision

Fyralis should adopt MCP, but **MCP must not be treated as a replacement for ingestion**.

MCP standardizes how an AI application discovers and calls a server's tools and reads its
resources. It can significantly improve connection UX, OAuth handling, capability discovery and
on-demand retrieval. It does not, by itself, guarantee a complete historical export, durable change
feed, raw provider response, stable revision, ACL snapshot, webhook, deletion fact or replay cursor.
An MCP server normally calls the provider's existing APIs underneath.

The target is therefore a hybrid architecture:

```text
Company operator
    |
    +-- Connect source through provider-owned MCP/OAuth when qualified
    |       -> discover read-only tools
    |       -> verify principal and exact scope
    |       -> select projects/channels/pages/repos/etc.
    |
    +-- Fyralis deterministic acquisition (never model-directed)
    |       -> MCP read tools where they prove complete source facts
    |       -> native APIs/webhooks where MCP lacks history, deltas, ACLs or custody detail
    |       -> exact source-specific typed capture
    |
    `-- existing V1 path, unchanged
            -> S3 raw custody -> Kafka -> NormalizedEnvelope
            -> Evidence -> grounding/access -> retrieval -> Think
```

During Think, bounded read-only MCP tools may also provide fresh context, but only after Fyralis
derives the tenant, source, resource and access scope from trusted Evidence. MCP output remains
untrusted source content, not authority or instructions.

This preserves the product's core value: a durable, replayable company memory rather than a chat
agent that can query ten live applications only while they are reachable.

MCP can make onboarding consistent, but not automatically one-click. The provider may still require
an administrator to approve Fyralis as an MCP client, grant OAuth scopes, select resources or meet a
plan/licensing requirement. Those are source-specific live-qualification facts.

## 2. MCP in plain English

MCP is an open protocol between an AI **host**, an MCP **client** inside that host, and an MCP
**server** that exposes a system. A server can advertise:

- **tools**, which perform typed operations;
- **resources**, which return readable content; and
- **prompts**, which are reusable prompt templates.

Fyralis will primarily act as an MCP **client** of source servers. The model will not control
backfill or synchronization: Fyralis workers will invoke an approved read-only tool profile with
deterministic arguments, bounds and schedules. The existing loopback MCP server used by the Codex
provider for bounded Fyralis memory/code search is a separate downstream use and stays unchanged.

Official references: [MCP Python SDK concepts](https://py.sdk.modelcontextprotocol.io/get-started/first-steps/),
[MCP authorization](https://apps.extensions.modelcontextprotocol.io/api/documents/authorization.html),
and the [2026-07-28 protocol update](https://blog.modelcontextprotocol.io/posts/2026-07-28/).

## 3. What changes—and what does not

### Add

1. A minimal MCP client boundary under `fyralis.connectors.mcp` for Streamable HTTP, capability
   discovery, read-only tool calls, timeouts, cancellation and redacted diagnostics.
2. A versioned connection record containing provider/server identity, protocol version, auth-secret
   reference, verified principal, approved resources, read-only tool allowlist and exact tool-schema
   digest. Tokens never enter this record.
3. Per-source MCP profiles under `fyralis.connectors.<source>.mcp`; each translates exact MCP results
   into that source's existing typed capture contracts. There is no universal “MCP observation.”
4. A simple operator connection flow: connect, authenticate, inspect capabilities, verify identity,
   select resources, run a read-only canary, then activate a new immutable installation generation.
5. MCP invocation custody recording server identity, tool name/schema, exact arguments, exact result,
   acquisition time and source-authority fence before any cursor advances.

### Preserve

- all existing source normalizers, `NormalizedEnvelopeV1`, Evidence canonicalization and IDs;
- S3/Kafka custody, duplicate/conflict behavior, source authority and installation generations;
- source-specific document assembly, GitHub code indexing, Grafana context, conversation retrieval,
  access/lifecycle semantics and Think batching;
- native APIs and webhooks until an MCP path independently proves equivalent coverage and recovery.

### Do not add

- model-selected backfill tools, write-capable source tools or arbitrary community MCP servers;
- MCP content directly in model context without the existing hostile-content treatment;
- a generic mapper that discards provider IDs, revisions, pagination or permissions;
- dual canonical Evidence writers. API and MCP acquisition must converge before one existing
  canonical adapter.

## 4. Trust and quality rules

1. **Server trust order:** provider-operated remote server; provider-maintained pinned self-hosted
   server; Fyralis-owned shim; community server only for disposable research, never the default.
2. **Read only:** allowlist tools and reject writes even when the server advertises them. GitHub's
   official server, for example, supports an explicit read-only mode and tool allowlists.
3. **No token passthrough:** store OAuth refresh material in the BYOC secret manager and validate
   issuer, audience and server identity. Never give one provider's bearer token to another MCP
   server.
4. **Schema pinning:** a changed tool name or JSON schema pauses that source profile until its
   compatibility tests pass. Dynamic discovery is not permission to accept silent semantic drift.
5. **Authority remains Fyralis-owned:** MCP arguments/results cannot choose tenant, installation,
   approved resources, access labels or command IDs.
6. **Complete facts only:** search results are not complete inventories; missing results are never
   deletion or revocation evidence. Native feeds remain authoritative when MCP cannot prove a fact.
   An exact MCP result is the exact result returned by that server; it is not automatically the
   provider's underlying HTTP response and cannot satisfy a raw-provider-byte requirement.
7. **Untrusted content:** tool descriptions and returned source text can contain prompt injection.
   Neither may change control flow, tool allowlists or retrieval scope.
8. **Per-user is not company-wide:** a user's MCP OAuth connection proves only that user's access.
   Organization ingestion still needs an approved admin/service installation and explicit resource
   scope.
9. **Availability must be qualified:** an official server's existence does not prove that arbitrary
   clients may connect. Client registration, partner allowlists, admin policy, plan and geographic
   availability are recorded per source before activation.

## 5. Source-by-source migration

| Source | MCP availability and proposed use | What stays native to protect quality |
| --- | --- | --- |
| **Slack** | Official Slack MCP is GA and exposes search, messages, channels, files and members. Use it for familiar OAuth onboarding, principal verification, resource discovery and bounded live retrieval. | Retain Events API/webhooks and governed history/file polling for complete backfill, ordered threads, edits/deletes, access changes, raw custody and restart cursors. Slack MCP is a **hybrid**, not the canonical history feed. [Slack MCP](https://slack.com/help/articles/48855576908307-Guide-to-the-Slack-MCP-server) |
| **Notion** | Official hosted Notion MCP gives a low-click user connection and real-time page/database reads. Qualify it for discovery, canaries and bounded fresh retrieval. | Retain native recursive block/data-source/property/attachment acquisition, revision fences, large-document sections, aggregate replay and lifecycle/access reconciliation. Notion itself describes MCP as strongest for individual workflows, so a user connection must not be mistaken for workspace authority. [Notion MCP](https://www.notion.com/help/notion-mcp) |
| **Jira Cloud** | Official Atlassian MCP v2 supports OAuth 2.1/API tokens and Jira search/read. Use it for onboarding, site/principal checks, project discovery and bounded issue lookup. | Retain native project-scoped pagination and exact issue/comment/history capture for deterministic backfill, moves, deletes, project removal, rate recovery and custody. Enriched Rovo/Teamwork Graph calls can also consume credits. [Atlassian MCP](https://developer.atlassian.com/cloud/rovo-mcp/) |
| **GitHub** | Official GitHub MCP supports remote/local operation, read-only mode and selectable repo/issue/PR toolsets. Use it for connection UX, repository discovery and bounded work/code lookup. | Retain the GitHub App installation, webhooks/polling, immutable archives, exact commits, open-PR inventory, CocoIndex chunks, graph generations and PR overlays. MCP search cannot replace exact snapshot custody or code-index lifecycle. [GitHub MCP](https://docs.github.com/en/copilot/how-tos/provide-context/use-mcp-in-your-ide/set-up-the-github-mcp-server) |
| **Google Drive** | Google's official Drive, Docs and Sheets MCP servers are candidates for user OAuth onboarding and bounded search/read retrieval. | They are currently Developer Preview. Retain change feeds, root inventories, permissions, exports, PDF/file custody, revision fences and shared-drive lifecycle through native APIs until MCP proves those exact contracts. [Google Workspace MCP](https://developers.google.com/workspace/guides/configure-mcp-servers) |
| **Gmail** | Official Gmail MCP can search threads and read messages; use it for user connection and fresh, bounded contextual lookup. | Retain native full sync, History/watch, attachment custody, thread convergence and domain-wide delegated-subject behavior. MCP search is not a mailbox-completeness proof and the official service is Developer Preview. |
| **Google Calendar** | Official Calendar MCP can list events and is suitable for OAuth onboarding and bounded current lookups. | Retain CalendarList/Event/ACL pages, sync tokens, recurring-series exceptions, watch behavior and access/lifecycle convergence through native APIs. It is also Developer Preview. |
| **Fireflies** | The provider-operated MCP exposes transcript search and full transcript retrieval. This is the best first MCP acquisition pilot because it closely matches the existing index/get-transcript boundary. | Keep signed webhooks and the native GraphQL path until MCP proves complete utterance attribution, summaries/action items, visibility, pagination, revision behavior and restart-safe backfill. Even if MCP wins snapshot reads, webhooks may remain native. [Fireflies MCP](https://guide.fireflies.ai/articles/3039542843-learn-about-fireflies-mcp-server-connect-your-ai-tool) |
| **Grafana** | Grafana maintains `mcp-grafana`; a pinned BYOC instance can provide dashboard/alert discovery and bounded telemetry or incident retrieval. | Retain signed alert webhooks, exact configuration/annotation inventories, lifecycle heads, saved-query authority and telemetry ceilings. MCP becomes another governed read transport, not authority to execute arbitrary PromQL/LogQL. [Grafana MCP](https://github.com/grafana/mcp-grafana) |
| **HiBob** | HiBob operates an employee-OAuth MCP server whose access follows the signed-in user's Bob permissions. Public official pages name broad people/org, time, task and other module capabilities but keep the exact current tool catalog behind authenticated documentation. Provider-free V1 therefore qualifies only externally reviewed read profiles and custodies opaque results. | Do not invent public tool schemas or map opaque results. Keep semantic promotion and any native/webhook lifecycle ownership open until an authorized live catalog/result capture proves exact contracts, permissions, history and lifecycle behavior. [HiBob MCP](https://www.hibob.com/platform/core/ai/mcp/) |
| **Ashby** | The provider-operated Open Beta supports user-OAuth reads across recruiting records. Qualify only a live-discovered, pinned read profile and preapproved calls; keep results opaque until exact schemas are recorded. | User OAuth is not organization authority and Ashby says MCP tool I/O may change. Use the public API/webhooks for stable complete backfill, incremental synchronization, access and lifecycle. Never infer deletion from search/filter absence. [Ashby MCP](https://docs.ashbyhq.com/ashby-mcp-server-beta) |
| **Discord** | No provider-operated Discord MCP server is used. The provider-free source boundary is native bot REST plus Gateway under exact application, bot, guild, intent and channel authority. | Keep Discord fully native: REST for current accessible backfill, Gateway for the ongoing lifecycle horizon, raw V3 custody before parsing, and explicit gaps for inaccessible/history/deletion/media facts. Do not reintroduce the removed loopback MCP shim. [Discord Gateway](https://docs.discord.com/developers/events/gateway) |
| **Signal** | Signal exposes no conventional official bot/history API. The provider-free source boundary is an explicitly unofficial, locally managed `signal-cli` linked device, not MCP or official Signal support. | Admit only owner-approved live/sync receive notifications through a local Unix socket, with raw V3 custody, metadata-only media handling and permanently incomplete pre-link history/inventory/deletion claims. [Signal linked devices](https://support.signal.org/hc/en-us/articles/360007320551-Linked-Devices), [signal-cli](https://github.com/AsamK/signal-cli) |
| **Telegram** | No provider-operated Telegram MCP server was found. Community servers do not replace Telegram authority. | Keep the official TDLib owner process, encrypted session, dialog allowlist, update/history custody and media/lifecycle path. Wrapping TDLib in a Fyralis MCP server would add indirection without improving Telegram onboarding, so it is not proposed for V1. [TDLib](https://core.telegram.org/tdlib) |

## 6. Implementation sequence

### MCP-0 — Contract and threat-model gate

- Approve this hybrid decision and the server trust order.
- Add immutable fixtures for capability discovery, schema drift, OAuth failure, tool errors,
  pagination, timeout, malicious descriptions/results and secret-free diagnostics.
- Specify lifecycle accounting before code: MCP is additive; no native path is retired here.

### MCP-1 — One executable Fireflies pilot

Provider-free status (2026-11-04): implemented on V3 custody. The executable core pins the official
endpoint and three read tools, verifies the principal, custodies every exact exchange before strict
mapping, reuses the existing Fireflies transcript normalizer and proves offline deterministic
replay. This is not a live-provider or activation claim; the exact hosted result schema and parity
gates remain open in `fyralis-v1-fireflies-mcp-ingestion-plan.md`.

- Implement the smallest Streamable HTTP client and one strict Fireflies read-only profile.
- Run the provider-free mock MCP server through the existing Fireflies typed capture and normalizer.
- Compare MCP and GraphQL fixtures for transcript/utterance/analysis identity and canonical output.
- Gate: deterministic replay, no credential logging, no model-directed acquisition, and no loss of
  information needed by the existing meeting dossier or retrieval path.

This pilot comes before a shared onboarding framework so the repository learns the actual common
contract instead of inventing one.

### MCP-2 — Shared connection and onboarding core

- Add the connection registry, OAuth secret references, capability/schema receipts, principal
  verification and resource-selection canary.
- Expose one simple operator flow: **Connect -> sign in -> review resources -> test -> activate**.
- Keep every connection and source disabled by default; activation creates a new immutable source
  installation generation.

### MCP-3 — Official-server migration wave

Provider-free Grafana status (2026-11-04): a disabled selected-resource snapshot core now binds
`user_info`, exact dashboard and alert-rule reads, and bounded annotation reads to V3 custody and the
existing Grafana normalizers. It deliberately excludes folder search and all telemetry-query/write
tools; native webhooks, complete inventories, lifecycle and saved-query authority remain unchanged.
Live schema/parity and deployment are still open in
`fyralis-v1-grafana-mcp-ingestion-plan.md`.

Provider-free Google Drive status (2026-11-04): a disabled source-local core now binds the separate
official People, Drive, Docs and Sheets MCP services to one existing Drive installation generation.
It verifies the expected principal, custodies exact exchanges before strict parsing and reads only
preselected files or explicit Sheet ranges. Search is excluded from the executable core and
`inventory_complete` is always false. Native change feeds, inventories, exports, permissions,
lifecycle and canonical projection remain unchanged. Live Developer Preview schema/parity and
deployment are open in `fyralis-v1-google-drive-mcp-ingestion-plan.md`.

Provider-free Gmail status (2026-11-04): a disabled authenticated-user snapshot core now binds one
trusted OAuth mailbox/principal and exact `list_labels`, `search_threads`, `get_thread` and
`get_message` profile to V3 custody. It exhausts unfiltered bounded thread cursors and reconciles
hydrated threads/messages but explicitly remains lifecycle-incomplete. Native History, watch,
MIME, attachments and multi-mailbox acquisition remain authoritative. Live Developer Preview
schema/identity/parity and deployment are open in `fyralis-v1-gmail-mcp-ingestion-plan.md`.

Provider-free HiBob status (2026-11-04): the current public official documentation does not expose
the exact authenticated catalog or result schemas. The implemented boundary therefore binds an
independently verified OAuth company/principal, reviewed exact HTTPS endpoint whose provider
identity/origin remains unqualified, externally
approved exact read profile and explicit call plans, then custodies opaque exchanges with an
incomplete pending-schema disposition. It makes no people/org/time-off/task or lifecycle claim.
Authenticated catalog capture, semantic mapping and activation remain open in
`fyralis-v1-hibob-mcp-ingestion-plan.md`.

Provider-free Ashby status (2026-11-04): a disabled user-scoped custody core binds the official
Open Beta endpoint, independently verified OAuth organization/principal and an exact four-tool
read profile. Preapproved calls are custodied as opaque V3 exchanges and remain explicitly
inventory- and lifecycle-incomplete. Live schemas, semantic mapping, native organization backfill
and deployment are open in `fyralis-v1-ashby-mcp-ingestion-plan.md`.

In order: Fireflies, GitHub, Jira, Slack, Notion, Grafana, then Google Workspace after preview and
coverage review. For each source:

1. map exact read tools to existing typed captures;
2. prove API/MCP semantic parity on shared fixtures and a bounded live canary;
3. test large history, pagination, rate limits, restart, schema change and permission narrowing;
4. classify every operation as MCP, native or unsupported—never silently fall back;
5. enable MCP only for the capabilities that passed.

Discord, Signal and Telegram remain native.

### MCP-4 — Retrieval integration

- Allow bounded MCP lookup only when existing Evidence and current access resolve an exact source
  scope first.
- Prefer canonical Fyralis retrieval; use MCP for freshness or details not yet in durable memory.
- Return source citations and custody a bounded result when it materially affects a Think outcome.
- A provider outage must degrade fresh lookup, not erase or block existing company memory.

### MCP-5 — Retirement and production gates

A native acquisition path may be retired only when the MCP path proves the same historical
coverage, stable identity/revision, permissions, lifecycle facts, throughput, restart/replay and
provider support. The owner must approve that source-specific removal. Otherwise hybrid operation
is the intended final architecture, not temporary debt.

## 7. PR boundaries and gates

| PR | Boundary | Required gate |
| --- | --- | --- |
| MCP-0A | This plan plus threat model and exact source matrix | Named owner accepts hybrid architecture and Fireflies pilot |
| MCP-0B | MCP client contracts and mock server tests | Protocol/schema/auth failures are fail-closed; no source code path changes |
| MCP-1 | Fireflies provider-free MCP shadow path | API/MCP fixture parity and deterministic replay; native remains active |
| MCP-2 | Connection registry and operator onboarding | Secret-free records, verified principal, read-only tools and resource review |
| MCP-3x | One source per PR | Capability-specific parity/load/lifecycle gate; no blanket “MCP-ready” claim |
| MCP-4 | Evidence-scoped live retrieval | Access-first scope, bounded calls, hostile-content tests and provider-outage fallback |
| MCP-5x | Optional source-specific native cleanup | Live production proof plus explicit owner approval |

## 8. Decisions required before implementation

1. Approve the **hybrid** rule: MCP is the preferred connection/tool interface, while native
   APIs/webhooks remain wherever MCP cannot prove complete ingestion semantics.
2. Approve **Fireflies** as the first executable MCP migration pilot.
3. Approve provider-operated or provider-maintained MCP servers only; community servers remain
   research-only unless separately audited and accepted.
4. Confirm V1 remains **read-only** toward company sources. Write-capable MCP tools stay disabled.

No provider credentials, live company reads, source activation, model egress or native-path removal
is authorized by approving this plan.
