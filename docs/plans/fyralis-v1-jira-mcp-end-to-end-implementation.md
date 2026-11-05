# Fyralis v1 Jira MCP end-to-end implementation specification

- **Date:** 2026-11-04
- **Status:** guarded real-source qualification boundary ready provider-free; full JM0–JM5 pending
- **Decision:** Jira Cloud acquisition uses Atlassian MCP only
- **Tenant experience:** one OAuth connection, one site, many Projects, automatic ingestion
- **MCP endpoint:** `https://mcp.atlassian.com/v2/mcp?tools=all`
- **Repository baseline:** `feature/mcp-jira-ingestion` from `integration/v1-mcp-v3`
- **Supersedes:** the onboarding, audience and credential recommendations in
  `fyralis-v1-jira-mcp-full-ingestion-plan.md`; that document remains research history

## 1. Product outcome

A Fyralis tenant administrator opens **Settings → Data sources → Jira**, selects **Connect Jira**,
authenticates on Atlassian, selects one Jira Cloud site, selects one or many Projects and the data
categories Fyralis may ingest, confirms the tenant audience and selects **Connect and start
ingestion**. Fyralis immediately queues the initial sync. The same page changes into a live status
view where the tenant sees raw observations being captured, normalized and promoted into canonical
Evidence.

This is one site-level OAuth connection, not one connection per Project. If a Jira site contains ten
Projects, the tenant can select any subset or all ten in one screen and one submission. A second
connection is needed only for another Atlassian `cloudId` or a deliberately different authority
principal.

The tenant does **not** provide an API token, service-account credential, Jira URL, `cloudId`,
Project ID, JQL query, MCP URL, webhook secret, OAuth client secret or configuration file. Fyralis
discovers the allowed sites and Projects after OAuth and stores credentials only by server-side
secret reference.

The implementation is complete only when a real tenant can perform this flow against a Jira Cloud
Free site, start ingestion without operator intervention and watch selected-Project observations
land in Fyralis.

## 2. Scope and non-goals

### 2.1 In scope

- Jira Cloud through Atlassian's official remote MCP server;
- tenant-admin OAuth 2.1 connection and renewal;
- one accessible Atlassian site per Fyralis source connection;
- multi-Project selection in one connection;
- configurable read-side data modules;
- initial backfill and scheduled eventual convergence using MCP tools;
- raw custody before cursor advancement;
- strict normalization into the existing Jira identities and Evidence ledger;
- tenant-visible observation and ingestion progress;
- reconnect, scope editing, pause and disconnect states;
- provider-free, PostgreSQL, browser and live Jira Cloud Free qualification.

### 2.2 Explicitly out of scope

- Jira Data Center;
- native Jira REST acquisition, REST polling or Jira webhooks;
- API-token or service-account onboarding in V1;
- Jira writes, transitions, comments, deletes or administrative changes;
- natural-language MCP `search` as an ingestion enumerator;
- model extraction of source identity or pagination state;
- claiming that an item is deleted when MCP can only prove it is no longer observable;
- copying Confluence content reached through a Jira link;
- arbitrary entity-property enumeration;
- a new generic source semantic model or a second checkpoint framework.

## 3. Acceptance criteria

Every criterion below is release-blocking unless it is explicitly marked optional.

### SC-1 — Real tenant authority

- The tenant and actor come only from the authenticated Fyralis session.
- A route parameter, header, form field or callback query cannot choose another tenant.
- Only a tenant administrator can create, change, reconnect, pause or disconnect Jira.
- Every connection, OAuth state, secret reference, installation generation, run, raw capture,
  observation and Evidence write is tenant-fenced and covered by PostgreSQL RLS where applicable.

### SC-2 — One safe OAuth flow

- **Connect Jira** redirects to Atlassian OAuth 2.1 using path-aware protected-resource and
  authorization-server metadata, PKCE S256 and a one-time, expiring, tenant/user/session-bound
  state value.
- Client registration follows live Atlassian metadata. Dynamic client registration is used when
  advertised; deployment-managed registration is used only if Atlassian requires it.
- Fyralis requests only identity plus Jira read/search scopes and `offline_access` when background
  synchronization requires refresh.
- The browser never receives an access token or refresh token after the callback.
- Tokens are encrypted in the managed secret store, refresh rotation is atomic, and revocation or
  invalid grant changes the connection to `reconnect_required` without destroying prior Evidence.

### SC-3 — Site and multi-Project selection

- Fyralis calls `getAccessibleAtlassianResources` and lets the tenant select one returned site if
  more than one is visible.
- Fyralis exhausts `listJiraProjects` and shows only Projects visible to the OAuth principal.
- The tenant chooses either **All visible Projects** or **Selected Projects**.
- **Selected Projects** supports search, select all, clear all and selecting multiple Projects in
  one submission. At least one Project is required.
- **All visible Projects** includes newly visible Projects automatically after a successful
  inventory reconciliation. **Selected Projects** remains a fixed immutable-ID allowlist until the
  tenant edits it.
- Project IDs are the authority boundary; Project keys and names are presentation values.

### SC-4 — Explicit data categories

The setup screen exposes these modules:

| Module | Default | Data acquired |
| --- | --- | --- |
| Issues and fields | on, required | issue snapshots, descriptions, types, statuses, custom fields, parents and links |
| Comments | on | issue comments as individual Message Evidence |
| Change history | on | changelog entries as Event Evidence |
| Project structure | on | Projects, components, versions, issue/link/status/type metadata |
| Agile | on when tools are visible | boards, configurations, sprints and issue membership |
| Worklogs | off | attributed time entries and returned descriptions |
| Attachment content | off | metadata plus bytes fetched only from the MCP-returned short-lived URL |
| Filters and dashboards | off | metadata and JQL, never an authority expansion |
| Jira Service Management | off | requests, customers, organizations, incidents and on-call data exposed by MCP |
| Jira Align | off | Align schema and work items exposed by MCP |
| Teamwork Graph context | off | explicitly lower-authority contextual relationships |

Enabling a module that needs a new Atlassian OAuth scope sends the tenant through incremental
re-consent before activating the new installation generation. Tool presence never grants Fyralis
call authority. Write, delete and manage tools are never added to an ingestion allowlist.

### SC-5 — Ingestion starts on submission

- **Connect and start ingestion** validates that the selected site, Projects and modules came from
  the current discovery session.
- One database transaction creates the active installation generation and its initial run/outbox
  job. The UI receives a connection ID and `queued` state only after both are durable.
- No operator command, copied configuration or second activation step is required.
- A worker claim changes the state to `syncing`; safe retry may claim the same job without creating
  duplicate Evidence.

### SC-6 — The tenant sees observations landing

The connected-source page displays, for the active generation:

- **Raw captured** — MCP tool results durably custodied;
- **Normalized observations** — source records accepted by strict adapters;
- **Canonical Evidence** — new or revised canonical heads appended;
- **Rejected / skipped** — schema failures, out-of-scope records and unchanged revisions;
- per-Project stage, last successful observation time and current resource;
- recent safe activity containing resource kind, Jira key/ID, status and timestamp, but no body or
  token material;
- actionable connection health and reconnect information.

Counts update through server-sent events where the host supports them, with short polling as the
simple fallback. During the live acceptance run the page must visibly progress from zero to nonzero
raw, normalized and canonical counts.

### SC-7 — Canonical mapping and lineage

- Issue revisions become Ticket Evidence.
- Comments become Message Evidence.
- Changelog entries and worklogs become Event Evidence.
- Attachment bytes, when enabled, become Document Evidence.
- Projects, people, components, versions, boards and sprints become or update exact Objects and
  relationship projections where existing contracts permit.
- Every canonical row retains the installation generation, source entity identity, raw-object key,
  MCP server/catalog/tool identity and capture identity needed to reproduce the write.
- Existing Jira source identities and `src/fyralis/ingestion/jira.py` remain authoritative; MCP is a
  transport specialization, not a second Jira model.

### SC-8 — Scope cannot leak

- Every Jira MCP call includes the selected `cloudId` where the live schema requires it.
- Issue enumeration is independently Project-qualified.
- Returned issue Project ID is checked against the immutable selected-Project allowlist before raw
  content is admitted to tenant processing.
- Filters, boards, remote links or search results cannot broaden selected Project scope.
- A result from another site, tenant, Project or installation generation fails closed and produces
  a safe rejection observation.

### SC-9 — Restart and idempotence

- MCP results reach durable raw custody before a resource cursor advances.
- A crash after custody but before normalization replays the same capture.
- A crash after Evidence append but before completion reuses source revision identity and does not
  duplicate Evidence.
- Pagination state advances only after a page has a durable capture and terminal-page semantics are
  proven.

### SC-10 — Eventual convergence without native APIs

- Initial backfill enumerates every selected Project to a proven terminal page.
- A fast overlapping issue lane revisits recently updated issues.
- Independent child-resource lanes revisit comments, changelogs, worklogs and attachments.
- A complete daily Project reconciliation detects items no longer returned.
- Absence changes current visibility to `no_longer_observable_by_principal`; it never asserts a
  source deletion unless MCP later exposes a direct deletion fact.
- Jira REST and webhooks are absent from the active acquisition path.

### SC-11 — Free live test

A developer can create a Jira Cloud Free site and qualify the entire flow at no Jira license cost,
subject to Atlassian's current Free-plan and MCP availability/usage terms. The proof tenant contains
at least two Projects, while only one is selected initially, and includes issues, comments and a
field change. The run proves that selected content lands and unselected-Project content does not.

### SC-12 — Browser quality

- Desktop and narrow-width layouts are browser-tested.
- OAuth failure, no accessible site, no visible Project, rate limit, partial sync, reconnect and
  catalog-drift states have actionable copy.
- Tokens, comment bodies, descriptions and attachment bytes never appear in browser diagnostics,
  logs or error pages.

### SC-13 — Operational health

- The connection exposes granted scopes, selected site/Projects/modules, last success, next run,
  refresh health, catalog health and safe last error.
- `429` and transient failures honor retry guidance and bounded backoff.
- Allowed-tool schema drift stops only affected calls and marks the connection degraded; unrelated
  Atlassian catalog additions do not break the connection.
- Revoked OAuth authority stops new calls promptly and preserves historical custody/Evidence.

### SC-14 — End-to-end balance proof

For the live acceptance run, the proof bundle accounts for:

`custodied source records = normalized + rejected`

and

`normalized revisions = new canonical heads + unchanged/replayed revisions`.

It includes the tenant/connection/generation IDs, selected Project IDs, tool catalog and per-tool
schema digests, run counts, observation counts and redacted browser screenshots. It contains no
credential or source body content.

## 4. Tenant onboarding experience

### 4.1 Screen 1 — Data sources

Route: `/settings/data-sources`

The Jira card shows one of `Not connected`, `Authorizing`, `Needs setup`, `Syncing`, `Connected`,
`Degraded` or `Reconnect required`. In `Not connected`, the primary action is **Connect Jira**.

The action is available only to a tenant administrator. A non-admin sees who can connect sources
and no mutation control.

### 4.2 Screen 2 — Atlassian consent

Fyralis creates the OAuth transaction and redirects to Atlassian. Atlassian handles login, account
selection and consent. Fyralis does not reproduce Atlassian credentials or consent UI.

On success, the callback binds the Atlassian principal to the original Fyralis tenant, actor and
browser session. On denial or validation failure, the tenant returns to the Jira card with a safe,
retryable explanation.

### 4.3 Screen 3 — Choose Jira scope

Route: `/settings/data-sources/jira/setup/<connection_id>`

The page contains:

1. **Connected account** — Atlassian display identity, with a change-account action that restarts
   OAuth.
2. **Jira site** — a selector only when more than one accessible site exists; otherwise the single
   site is preselected.
3. **Projects** — radio choice between **All visible Projects** and **Selected Projects**. The
   selected mode shows a searchable multi-select list with key, name and type.
4. **Data categories** — the modules in SC-4, grouped into Core, Additional Jira data and Additional
   Atlassian products. Disabled modules explain a missing tool or scope.
5. **History** — `All available history` by default or `From a date` for a deliberately bounded
   initial backfill. The choice does not weaken future convergence.
6. **Tenant audience confirmation** — explicit text: “Content visible to this Atlassian account
   from the selected Projects will be ingested into this Fyralis tenant and governed by Fyralis
   tenant access.” The admin must confirm it.
7. **Connect and start ingestion** — the only completion action.

There is no service-account choice, token field, MCP configuration field, cadence configuration or
JQL editor in V1.

### 4.4 Screen 4 — Connected source and live ingestion

Route: `/settings/data-sources/jira/<connection_id>`

The header shows site, account, Project count, module count, connection health and actions to edit
scope, pause, reconnect or disconnect. The primary content shows the four counters in SC-6, an
overall progress bar, a Project progress table and safe recent activity.

State transitions are:

```text
disconnected
  -> authorizing
  -> selecting_scope
  -> queued
  -> syncing
  -> connected
       -> degraded
       -> reconnect_required
       -> paused
       -> disconnected
```

The UI does not expose a separate “preflight” ceremony. Fyralis performs inventory, tool and scope
checks behind setup and submission, then reports a precise inline problem when it cannot proceed.

### 4.5 Editing scope

Every accepted scope change creates a new installation authority generation.

- Adding Projects schedules their backfill and leaves unchanged Projects converging.
- Removing Projects stops future acquisition immediately. Historical Evidence is retained and its
  current visibility is recomputed under the new authority; it is not silently deleted.
- Switching to **All visible** schedules newly admitted Projects.
- Switching to **Selected** freezes the chosen immutable Project IDs.
- Enabling a module that requires new OAuth scope completes re-consent before generation activation.
- Disabling a module stops new acquisition while preserving historical evidence and custody.

## 5. What the tenant must do and provide

The tenant must:

1. be signed into Fyralis as a tenant administrator;
2. select **Connect Jira**;
3. sign in to Atlassian and approve the requested read access;
4. choose a Jira site when more than one is available;
5. choose all visible Projects or select one or many Projects;
6. choose data categories;
7. confirm that selected content is being ingested for the Fyralis tenant; and
8. select **Connect and start ingestion**.

That is the complete normal path. An Atlassian organization administrator is involved only when
the organization blocks third-party OAuth/MCP access, restricts the connecting account's Project
permissions or applies network controls that prevent Atlassian MCP access.

The connecting account defines the source visibility ceiling. Fyralis cannot ingest a Project,
issue, secured field or comment that Atlassian MCP does not expose to that account. Once the tenant
admin confirms the audience, admitted data is tenant data governed by Fyralis access controls; it
is not silently treated as private to the connecting user.

## 6. OAuth and connection contract

### 6.1 Metadata and endpoint validation

The OAuth implementation must:

- fetch the path-aware protected-resource metadata at
  `https://mcp.atlassian.com/.well-known/oauth-protected-resource/v2/mcp`;
- follow only HTTPS authorization-server metadata advertised by that protected resource;
- preserve path-scoped issuers and endpoints rather than reducing them to an origin;
- validate redirect URIs, issuer/resource identity and metadata-supported PKCE;
- accept the exact MCP resource `https://mcp.atlassian.com/v2/mcp`;
- allow only the exact endpoint query `tools=all` for this connector;
- reject redirects, endpoints or metadata that escape the trusted Atlassian hosts and identities.

The current `src/fyralis/connectors/mcp/oauth.py` is tuned for Slack's origin/fixed-client flow and
must be extended without breaking Slack.

### 6.2 State, PKCE and registration

Persist an OAuth transaction with tenant ID, actor ID, browser-session digest, source kind,
connection attempt ID, state digest, PKCE verifier secret reference, redirect URI and expiry. State
is single-use whether the callback succeeds or fails.

Use `S256`. Follow the live client-registration metadata: public-client dynamic registration when
advertised, otherwise deployment-managed registration. Persist registration metadata separately
from access tokens so it can be rotated without changing tenant source authority.

### 6.3 Scopes

The core expects Atlassian's current equivalents of:

- Jira read tools: `read:jira:agent-interface`;
- Jira deterministic search: `search:jira:agent-interface`;
- the minimum advertised identity/account scope required by `atlassianUserInfo`; and
- `offline_access` for scheduled background work.

Exact scope strings are frozen from live authorization metadata at the contract gate rather than
invented in code. Optional JSM, Jira Align and Teamwork Graph scopes are requested only when their
modules are enabled. No write, delete or manage scope is requested.

### 6.4 Secret lifecycle

Only opaque secret references enter database connection records, job payloads and runtime
configuration. A token provider resolves the current token immediately before a call and performs
single-writer refresh rotation. Refresh failure moves the connection to `reconnect_required`.

Disconnect revokes credentials when Atlassian exposes a supported revocation path, destroys the
Fyralis secret material, deactivates the generation and cancels unclaimed work. Historical raw
custody, Evidence and audit records remain according to retention policy.

## 7. MCP catalog and data contract

### 7.1 Catalog qualification

`tools/list` is paginated. Fyralis must read every page, retain the whole-catalog digest for audit
and pin a schema digest for every allowed tool. Unrelated catalog additions are recorded but do not
block Jira. An allowed tool's removal or schema change makes only its module degraded until a new
contract fixture is reviewed and versioned.

The public tool list is discovery evidence, not the exact runtime schema. The JM0 contract gate
must capture sanitized request/result fixtures and exact pagination semantics from live MCP before
implementing an adapter. Conceptual argument names in this document are not permission to guess a
tool schema.

### 7.2 Core data map

| MCP tool family | Fyralis use | Canonical result |
| --- | --- | --- |
| `atlassianUserInfo`, `getJiraCurrentUser` | bind authority identity | principal metadata, not Evidence |
| `getAccessibleAtlassianResources` | discover sites and `cloudId` | source connection authority |
| `listJiraProjects` | visible Project inventory and selection | Project Objects and authority |
| `searchJiraIssuesUsingJql` | complete, stable, Project-scoped issue enumeration | candidate issue snapshots |
| `getJiraIssue` | hydrate fields omitted from search | Ticket Evidence revision |
| `listJiraIssueComments` | paginate all visible comments | Message Evidence revisions |
| `listJiraIssueChangelogs` | paginate source field history | Event Evidence |
| `listJiraIssueRemoteIssueLinks` | external/Confluence relationships | relationship projection only |
| `listJiraIssueLinkTypes` | interpret inward/outward links | relationship schema |
| `getJiraUser` | hydrate already-observed account IDs | Person Object presentation |
| issue type/field/status tools | interpret system/custom fields | schema vocabulary |
| component/version tools | Project structure and release data | Objects and relationships |
| board/config/issue/sprint tools | agile context | board/sprint Objects and relationships |

### 7.3 Optional data map

| MCP tool family | Module | Treatment |
| --- | --- | --- |
| `listJiraIssueWorklogs` | Worklogs | Event Evidence; returned description is content |
| attachment download tool | Attachment content | fetch only the MCP-returned short-lived URL after metadata custody; validate host, size and type |
| `listJiraFilters` | Filters and dashboards | metadata/JQL only; never execute outside selected Projects |
| `listJiraDashboards` | Filters and dashboards | metadata only unless a deterministic gadget tool is qualified |
| `getJiraEntityProperty` | named internal allowlist only | structured attribute; no enumerate-all behavior |
| JSM read tools | Jira Service Management | request/customer/org/incident/on-call records exposed by MCP |
| Jira Align read tools | Jira Align | schema and item records exposed by MCP |
| Teamwork Graph read tools | TWG context | lower-authority context with explicit provenance |

### 7.4 Tools that are never callable

- any create, update, transition, comment, delete, archive or restore tool;
- user/group/project/workflow/screen administration tools;
- write Teamwork Graph tools;
- natural-language `search` for canonical enumeration;
- a saved filter whose JQL has not been intersected with selected Project authority;
- a newly appearing tool until its name, schema and module authority are explicitly versioned.

## 8. Ingestion algorithm

### 8.1 Activation transaction

The `activate` command:

1. resolves the tenant and actor from the session and verifies tenant-admin role;
2. consumes the one-time discovery session;
3. verifies the chosen `cloudId` and every selected Project ID came from that session;
4. computes required modules, tools and OAuth scopes;
5. redirects through incremental consent if scope is missing;
6. creates the source connection or next installation generation;
7. stores immutable site, Project mode, Project IDs, module allowlist, tool pins and secret refs;
8. creates the initial sync run and transactional outbox item; and
9. commits before returning the connected-source route.

No MCP content is acquired inside the HTTP transaction.

### 8.2 Initial synchronization

For each selected Project, the worker:

1. refreshes identity/site/Project visibility and verifies the authority generation;
2. discovers the catalog and validates allowed tool schema pins;
3. creates or claims the existing connector-runtime resource lease;
4. executes stable Project-qualified JQL, conceptually
   `project = <selected project> ORDER BY updated ASC, id ASC`;
5. captures each MCP exchange through the generic MCP pipeline into existing raw object/Kafka
   custody before cursor advancement;
6. strictly parses the qualified Jira MCP result and checks the returned Project ID;
7. calls `getJiraIssue` only when the enumeration result omits required baseline fields;
8. normalizes the issue through the existing Jira contracts and appends Ticket Evidence;
9. exhausts enabled comments, changelog, worklog and attachment resources with their own cursors;
10. updates Objects and Jira authority projection;
11. emits safe observation-stage counters; and
12. marks the Project terminal only after every required page is proven complete.

Every call retains MCP endpoint/server version, catalog digest, tool name/schema digest, redacted
arguments digest, result digest, capture ID and raw-object key.

### 8.3 Pagination and revision rules

- Follow the exact cursor/page contract captured in JM0; a short page is not terminal unless the
  qualified tool contract says so.
- Store cursors in the existing `connector_runtime.ingestion_resources` and capture-attempt model.
- Use immutable Project ID as authority even if the live JQL schema accepts only Project key; always
  cross-check returned Project ID.
- Issue revision is provider `updated` plus a stable content digest.
- Comment revision is comment ID plus provider `updated` and digest.
- Changelog history ID is immutable; individual items use history ID plus stable item position or
  field ID.
- Worklog revision uses worklog ID plus provider `updated` and digest.
- Attachment metadata uses attachment ID; enabled byte content adds a content digest.
- Atlassian Document Format is parsed by a strict, versioned ADF adapter; unsupported nodes are
  preserved as a safe rejection/opaque fragment, never silently flattened into invented text.

### 8.4 Continuous lanes

| Lane | Default cadence | Purpose |
| --- | --- | --- |
| Fast issue overlap | every 5–15 minutes | enumerate recently updated issues with an overlap window |
| Child sweep | rolling, at least daily | revisit comments, changelogs, worklogs and attachment metadata independently |
| Full Project reconciliation | daily | exhaust complete Project issue inventory and classify absence |
| Structure/schema | daily and after catalog/scope change | Projects, fields, types, statuses, components, versions and agile structure |

Cadence is operational configuration, not tenant-facing V1 complexity. The worker respects
Atlassian limits and reduces concurrency/backoffs without weakening terminal-page proof.

### 8.5 Observation pipeline

Observation state is monotonic per capture:

```text
MCP call
  -> RAW_CUSTODIED
  -> NORMALIZED | REJECTED
  -> CANONICAL_APPENDED | UNCHANGED | REJECTED
```

The progress API aggregates durable database state; it does not trust in-memory worker counters.
The safe recent-activity projection is rebuilt from observations and source identity metadata,
never from issue/comment body text.

## 9. Persistence and migrations

Use the smallest Jira-specific records needed around the existing generic ingestion core.

### 9.1 `jira_mcp_connections`

One row per source connection:

- `tenant_id`, `connection_id`, `source_instance_id`;
- active `installation_generation`;
- OAuth registration reference and token secret reference;
- Atlassian account ID/display label;
- `cloud_id`, site name and display URL;
- Project mode (`all_visible` or `selected`);
- granted scope set and enabled module set;
- connection phase/health, last safe error;
- catalog audit digest and allowed-tool pin-set version;
- last success, next scheduled run and timestamps.

### 9.2 `jira_mcp_connection_projects`

Stores connection/generation, immutable Project ID, last key/name/type, selection/admission state,
first/last observed time and inventory status. It is the database authority used by workers, not a
client-supplied key list.

### 9.3 `jira_mcp_sync_runs`

Stores tenant, connection, generation, run ID, lane, state, queued/started/completed times, Project
totals, durable stage counts and safe error category. An outbox-backed initial run prevents a
connected record with no scheduled ingestion.

### 9.4 `jira_mcp_observations`

Stores tenant, connection, generation, run/capture IDs, resource kind and immutable source ID,
tool/catalog/schema identity, raw-object key, stage, normalized/canonical counts, control/rejection
classification and timestamps. It contains no OAuth token or body content.

### 9.5 Existing tables reused

- `connector_runtime.ingestion_resources`, leases, capture attempts and cursor-last advancement;
- raw object/Kafka custody and receipt contracts;
- canonical Evidence/revision/head tables;
- Object/relationship and Jira authority projection tables;
- audit events and managed secret references where already available.

Do not add a second generic checkpoint, raw store, Evidence ledger or source model.

All new tables require tenant RLS, uniqueness including tenant/source/generation where appropriate,
and foreign keys that prevent a run or observation from crossing connection generations.

## 10. Backend and UI interfaces

Tenant identity is always session-derived. The route surface is:

| Method and route | Purpose |
| --- | --- |
| `GET /api/v1/data-sources/jira` | list the current tenant's Jira connections |
| `POST /api/v1/data-sources/jira/oauth/start` | create state/PKCE and return Atlassian redirect |
| `GET /oauth/atlassian/callback` | consume callback and create discovery session |
| `GET /api/v1/data-sources/jira/<id>/discovery` | return safe sites, Projects, modules and granted scopes |
| `POST /api/v1/data-sources/jira/<id>/activate` | persist scope and queue initial sync |
| `GET /api/v1/data-sources/jira/<id>` | connection health and current generation summary |
| `GET /api/v1/data-sources/jira/<id>/observations` | stage/project counters and safe recent activity |
| `GET /api/v1/data-sources/jira/<id>/events` | optional SSE progress stream |
| `PATCH /api/v1/data-sources/jira/<id>/scope` | create a new authority generation |
| `POST /api/v1/data-sources/jira/<id>/pause` | stop new claims without deleting state |
| `POST /api/v1/data-sources/jira/<id>/reconnect` | begin OAuth replacement |
| `DELETE /api/v1/data-sources/jira/<id>` | revoke/deactivate connection, preserving evidence |

All mutations require CSRF protection, session authentication, tenant-admin authorization and an
idempotency key. APIs return safe categorical errors rather than raw MCP/OAuth payloads.

## 11. Repository implementation inventory

### 11.1 Add

- `src/fyralis/connectors/jira/mcp_ingestion.py` — qualified tool bindings, pagination, Project
  escape checks and strict result adapters;
- `src/fyralis/connectors/jira/mcp_types.py` — versioned MCP transport shapes only;
- `src/fyralis/app/jira_mcp_onboarding.py` — tenant/session-aware OAuth, discovery and activation;
- `src/fyralis/app/jira_mcp_onboarding_http.py` — hosted routes and rendered setup/status views;
- `src/fyralis/app/jira_mcp_runtime.py` — secret-resolved connection/runtime composition;
- Jira MCP worker/scheduler composition using the existing connector runtime;
- migrations for connections, Projects, runs and observations;
- provider-free fixtures/tests, PostgreSQL integration tests, browser tests and a live proof runner.

### 11.2 Modify

- `src/fyralis/connectors/mcp/oauth.py` — path-aware resource metadata, PKCE/DCR/refresh while
  preserving Slack fixed-client behavior;
- `src/fyralis/connectors/mcp/types.py` — token-provider and allowed endpoint-query contract;
- `src/fyralis/connectors/mcp/client.py` — paginated catalog exhaustion and current-token resolution;
- `src/fyralis/connectors/mcp/pipeline.py` — per-tool schema pins and Jira observation hooks without
  bypassing custody;
- `src/fyralis/connectors/jira/normalizer.py` — one explicit, qualified MCP transport input when the
  live shape requires it;
- `src/fyralis/connectors/jira/reconciliation.py` — MCP absence semantics and complete-inventory
  proof;
- `src/fyralis/app/jira_authority.py` — active generation/Project authority consumption;
- deployment/composition roots, package exports and operator documentation.

### 11.3 Preserve

- `src/fyralis/ingestion/jira.py` and current canonical Jira identity;
- Evidence, raw custody, Object grounding and authorization ownership;
- historical migrations, trial captures, failed receipts and native fixtures;
- Slack, GitHub and Notion MCP behavior;
- existing native Jira path until the retirement gate passes.

### 11.4 Supersede and retire

- Supersede the old recommendation for personal-owner-only OAuth plus a service-account onboarding
  branch. V1 has one tenant-admin OAuth flow and explicit tenant-audience confirmation.
- Supersede manual token/API-key entry for normal Jira onboarding.
- After final MCP parity and global consumer audit, retire active native Jira acquisition, REST
  polling, webhook/reconciliation wiring and credential configuration. Preserve their historical
  migrations and proof artifacts.

No compatibility mode may dual-write indefinitely. TODO-20261104-133 owns native-path retirement;
its cleanup gate is the final phase below.

## 12. Implementation phases and gates

Phases are implementation order, not partial product promises. The V1 described here is not done
until JM0–JM5 pass for every enabled module.

### JM0 — Live contract freeze

- OAuth metadata, registration, scopes and PKCE verified;
- full tool catalog exhausted;
- exact allowed schemas and sanitized result/pagination fixtures captured;
- Jira Cloud Free availability and usage constraints recorded;
- no write/manage tool authority.

### JM1 — Tenant OAuth and scope UI

- durable tenant-bound OAuth state and managed secret references;
- real source card, OAuth callback, site/Project/module selection;
- multi-select proves one connection can admit multiple Projects;
- tenant isolation, CSRF and browser tests pass.

### JM2 — Immediate initial sync and observation UI

- activation/outbox transaction;
- selected-Project issue, comment and changelog capture;
- raw custody, strict normalization and canonical Evidence;
- connected page visibly advances raw/normalized/canonical counters;
- restart/idempotence and unselected-Project rejection proven.

### JM3 — Full core Jira coverage

- issue fields, schema, links, components, versions, users, boards and sprints;
- exact terminal pagination and stable identity for every enabled core tool;
- per-Project progress and actionable partial failure.

### JM4 — Scheduled convergence and lifecycle

- fast overlap, child sweep, daily reconciliation and structure lanes;
- rate limiting, token refresh/reconnect, catalog drift and generation changes;
- `no_longer_observable_by_principal` semantics and authority recomputation;
- operational dashboards/alerts and balance proof.

### JM5 — Optional modules and native retirement

- each enabled optional module passes the same custody/identity/pagination gates;
- live Jira Cloud Free end-to-end proof and visual proof bundle accepted;
- every producer and consumer of native Jira acquisition is inventoried;
- active native API/webhook code, config and deployment wiring are removed;
- obsolete tests are replaced by MCP equivalents while historical evidence is preserved;
- TODO-20261104-133 is closed with exact removal evidence.

## 13. Test and proof matrix

| Layer | Required proof |
| --- | --- |
| OAuth unit | path metadata, issuer/resource checks, DCR/fixed registration, PKCE, state reuse/expiry, refresh rotation, token redaction |
| MCP provider-free | all catalog pages, allowed schema pins, unrelated catalog change, pagination terminal proof, malformed/rendered rejection |
| Jira adapter | stable IDs, Project escape, ADF, revisions, comments/changelogs/worklogs/attachments and optional modules |
| Custody/restart | crash before/after custody, normalization and Evidence append; no duplicate canonical head |
| PostgreSQL | RLS, tenant/connection/generation fencing, activation/outbox atomicity, cursor and observation balances |
| Authority | removed Project, changed principal/site, all-visible admission, no-longer-observable semantics |
| HTTP/security | session-derived tenant, tenant-admin checks, CSRF, idempotency, safe errors and no token/body leakage |
| Browser | disconnected → OAuth return → multi-Project setup → syncing → connected; desktop and narrow layouts |
| Live Jira Free | two Projects, one selected, issues/comments/change; selected observations land and unselected data does not |
| Global regression | Slack/GitHub/Notion MCP, existing Jira canonical consumers and architecture checks remain green |

The live test requires a human to complete Atlassian consent; automation begins again at the
callback. It may use a Jira Cloud Free workspace, but current Atlassian MCP availability, quotas and
organization controls must be confirmed at JM0.

## 14. Failure behavior

| Failure | Product behavior |
| --- | --- |
| OAuth denied/state invalid | return to Jira card; no connection or token retained |
| no accessible site | explain account lacks an accessible Jira Cloud site; offer change account |
| no visible Project | explain Jira permission requirement; do not allow activation |
| additional scope denied | keep the prior generation active; do not partially enable module |
| token revoked/refresh invalid | stop claims; show `reconnect_required`; preserve observations/Evidence |
| allowed tool missing/schema changed | mark affected module degraded; retain raw failure receipt; no guessed parse |
| `429`/transient outage | bounded retry/backoff; keep last success visible; no cursor advancement |
| malformed result | custody then reject safely; do not append canonical Evidence |
| returned Project outside scope | custody control metadata only as permitted, reject content and alert |
| worker crash | lease expires and the same durable capture/job replays idempotently |
| Project disappears | mark no longer observable after complete inventory; never claim deletion |
| partial Project failure | continue independent Projects/resources; show exact degraded Project/module |

## 15. Why this onboarding shape

One OAuth connection followed by site, Project and data selection is the shortest safe tenant path.
It keeps Atlassian authentication in Atlassian, allows ten Projects to be selected at once, and
makes Fyralis's narrower collection authority explicit. It follows the familiar connector pattern
used by managed ingestion products—authorize once, choose resources, start sync—while adding the
MCP-specific guarantees those products often hide: tool/schema pinning, raw result custody and
fail-closed handling of permission ambiguity.

A service-account route is not required for V1. The tenant admin chooses an Atlassian account whose
visibility is appropriate for shared ingestion and explicitly confirms the tenant audience. If a
future customer requires a non-human Atlassian principal, that must be a separately authorized
product change with Atlassian-supported identity semantics, not a hidden token field added to this
flow.

## 16. Definition of done

Jira MCP ingestion is delivered only when all of the following are true:

1. a real Fyralis tenant admin can click **Connect Jira** and complete Atlassian OAuth;
2. the admin can select one site, multiple Projects at once and explicit data categories;
3. selecting **Connect and start ingestion** durably queues work without operator intervention;
4. the connected page visibly shows raw observations, normalized observations and canonical
   Evidence increasing;
5. only selected Project data is admitted, across restart and scope change;
6. issues, comments, changelogs and all enabled core/optional data have strict qualified contracts;
7. all canonical records retain raw MCP lineage and stable source identity;
8. refresh, rate limit, drift, revocation and incomplete visibility fail safely;
9. Jira Cloud Free live proof, browser proof, tenant-isolation proof and balance proof pass;
10. all active acquisition uses Atlassian MCP and the native path is retired at JM5; and
11. journey, decisions, TODOs and reusable learnings are updated with narrow evidence at closeout.

Until those gates pass, documentation must say “implementation pending” or name the precise passed
component gate; it must not describe the full tenant workflow as shipped.

## 17. Lifecycle accounting for this specification

| Category | Effect |
| --- | --- |
| Added now | specification, Jira MCP strict adapter/runner, OAuth onboarding service, tenant UI, CLI, guarded live-qualification runner, disabled example, source runbook and focused tests |
| Runtime modified now | shared OAuth discovery accepts path-scoped issuers/DCR; MCP URL authority admits only exact `tools=all` query mode; Jira identity/site/Project discovery now enters the same V3 custody boundary as content reads |
| Schema/migrations now | none |
| Tests/proof now | provider-free OAuth/inventory/selection/custody/observation tests; guarded-runner acknowledgement, catalog-drift, restart and provider-off replay tests; retained historical live metadata/DCR proof and browser inspection |
| Superseded now | personal-owner-only/service-account split and manual credential variants for V1 onboarding |
| Retired now | no runtime path; documentation recommendation only |
| Preserved now | prior research/plan history, all code, migrations, fixtures, receipts and user-owned reports |
| Deferred | authorized current live rerun, durable production connection records, refresh/scheduling, canonical Evidence promotion, optional modules and native Jira cleanup under TODO-20261104-133 |

This slice deliberately preserves every native Jira path. It proves the tenant-facing executable
core but does not claim full JM0–JM5 completion or production operation.

## 18. Current implementation evidence

Implemented on `feature/mcp-jira-ingestion`:

- path-aware protected-resource and path-scoped authorization-server discovery against the live
  Atlassian endpoint;
- DCR, PKCE S256, one-time state, exact core read scopes and server-side encrypted token handoff;
- exact `tools=all` endpoint mode and selected read-tool profile enforcement;
- authenticated identity/site discovery and searchable multi-Project selection contracts;
- automatic background issue/comment/changelog acquisition after activation;
- exact MCP exchange custody through raw-custody V3 before strict observation parsing;
- Project escape rejection and safe raw/normalized/Evidence-ready/rejected counters;
- a loopback tenant UI and `fyralis jira-mcp-onboarding` command;
- responsive browser inspection at desktop and 390-pixel width.

The current qualification branch also adds a disabled, source-local tester boundary that requires
an external mode-`0600` configuration, the exact scope acknowledgement and the onboarding-managed
GPG vault reference before constructing a provider client. It pins the official endpoint, complete
catalog, selected read profile, principal, site and Project IDs; custodies discovery and content
exchanges under a protected external mode-`0700` root; emits a content-free receipt; replays without
the vault or provider client; and continues an interrupted captured prefix by requesting only its
missing suffix. This is provider-free runner readiness, not a new live qualification result.

Proof completed:

- 53 focused MCP/Jira/Slack/Notion/GitHub checks pass;
- 77 existing Jira checks pass with 17 explicit external-PostgreSQL skips;
- strict mypy passes for all 407 source files;
- Ruff and `git diff --check` pass;
- live Atlassian protected-resource metadata, issuer metadata and DCR return successfully;
- a real tenant completed Atlassian consent and token exchange;
- the first Jira tool attempt exposed a closed-session HTTP 400, corrected by keeping tool calls
  inside the negotiated Streamable HTTP session;
- the corrected tenant flow discovered two Projects and completed live issue/comment/changelog
  ingestion with 18 raw captures, 18 normalized observations, 18 Evidence-ready candidates and zero
  rejections;
- live response qualification added optional-label fallbacks, split encrypted credential storage,
  restart recovery, idempotent callbacks and the advertised changelog page maximum of 50.

Still required before the specification can be called fully delivered:

- execute the guarded runner with current written authorization and externally supplied credentials,
  then compare the same approved scope with the retained native trial baseline;
- versioned live tool-schema/result fixture freeze from the qualified tenant run;
- durable production connection/run/observation persistence and refresh rotation;
- promotion of qualified MCP observations through the existing Jira normalizer/Evidence
  coordinator rather than the current explicitly labelled Evidence-ready local candidates;
- independent pagination/restart/scheduled convergence proof and optional modules;
- native-path consumer audit and retirement at JM5.

## 19. Source references

- Atlassian, [Rovo MCP overview](https://developer.atlassian.com/cloud/rovo-mcp/)
- Atlassian, [Supported MCP tools](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/)
- Atlassian, [Authentication and authorization](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/)
- Atlassian, [Configure OAuth 2.1](https://support.atlassian.com/atlassian-ai-gateway/docs/configure-oauth-2-1/)
- Atlassian, [MCP changelog](https://developer.atlassian.com/cloud/rovo-mcp/changelog/)
- Atlassian, [Rovo usage limits](https://support.atlassian.com/rovo/docs/rovo-usage-limits)

The source assessment and tool inventory that led to this specification remain in
`docs/research/jira-mcp-ingestion-assessment-20261104.md` and
`docs/plans/fyralis-v1-jira-mcp-full-ingestion-plan.md`. Where they disagree on V1 onboarding,
audience or credentials, this specification and DEC-20261104-555 control.
