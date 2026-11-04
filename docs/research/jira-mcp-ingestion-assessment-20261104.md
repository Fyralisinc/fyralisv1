# Jira MCP ingestion assessment

- **Date:** 2026-11-04
- **Status:** superseded on 2026-11-04 by the owner's full-MCP decision; retained as the original
  comparative assessment
- **Target:** official Atlassian MCP v2 at `https://mcp.atlassian.com/v2/mcp`
- **Repository baseline:** `feature/slack-mcp-ingestion`
- **Superseding plan:**
  `docs/plans/fyralis-v1-jira-mcp-full-ingestion-plan.md`
- **Original conclusion:** use Atlassian MCP for tenant connection and current Jira snapshot
  acquisition, but retain the native Jira lifecycle/reconciliation path. This hybrid recommendation
  is no longer the target architecture. The new plan accepts MCP-only scheduled reconciliation and
  its deletion/access ambiguity explicitly.

## 1. Executive answer

The official Atlassian MCP v2 has enough read tools to acquire the current Fyralis Jira baseline:

- authenticated user and accessible Atlassian sites (`cloudId`);
- visible Jira Projects;
- JQL issue search and individual issue hydration;
- paginated issue comments;
- Jira users needed for exact account-ID actor identity; and
- additional issue context including changelogs, worklogs, remote links, attachments, components,
  versions, boards, sprints, filters and dashboards.

The correct Fyralis architecture is not a second Jira ingestion model. Add a Jira-specific MCP
transport specialization that converts qualified Atlassian tool results into the existing Jira
provider shapes, then reuse raw custody V2, deterministic Jira normalization, canonical Evidence,
Project grounding, current authorization and reconciliation.

MCP is sufficient for a bounded current snapshot. It is not sufficient as the sole production sync
authority because Atlassian MCP documents no webhook subscription, durable change cursor, deleted
item feed, access-revocation feed, or completeness proof. Keep the current native REST/webhook and
inventory reconciliation contracts until a named parity gate proves otherwise.

## 2. Evidence and source limits

Official sources checked on 2026-11-04:

- [Atlassian MCP v2 overview](https://developer.atlassian.com/cloud/rovo-mcp/)
- [supported MCP tools](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/)
- [authentication and authorization](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/)
- [OAuth 2.1 configuration](https://support.atlassian.com/atlassian-ai-gateway/docs/configure-oauth-2-1/)
- [API-token authentication](https://support.atlassian.com/atlassian-ai-gateway/docs/configure-authentication-via-api-token/)
- [Atlassian MCP changelog](https://developer.atlassian.com/cloud/rovo-mcp/changelog/)
- [Jira REST API v3](https://developer.atlassian.com/cloud/jira/platform/rest/v3/)
- [Jira webhooks](https://developer.atlassian.com/cloud/jira/software/webhooks/)
- [Jira Cloud rate limits](https://developer.atlassian.com/cloud/jira/platform/rate-limiting/)

The public MCP documentation lists tools and permission groups but does not freeze each tool's
complete input/output JSON schema. Therefore tool presence is proven, while exact normalization
compatibility remains a live-catalog and sanitized-result qualification gate. No Jira MCP output
should become canonical Evidence until that gate passes. Human-readable MCP output must not be
interpreted by a model to invent issue, comment, actor, revision or access identity.

## 3. Current Fyralis data requirement

The accepted Jira baseline is already defined by the trial and governed Jira paths. The minimum
useful corpus is:

| Fyralis fact | Stable identity | Required values |
| --- | --- | --- |
| Site/source instance | Atlassian `cloudId` | site URL/name, authenticated account ID |
| Project | immutable Project ID | key, name, type, selected access policy |
| Issue snapshot | immutable issue ID | mutable key, summary, description, type, status/category, priority, labels, created/updated, reporter, assignee, Project ID |
| Comment snapshot | immutable comment ID | issue and Project ID, body, created/updated, author, visibility |
| Actor | Atlassian account ID | display label when visible; never infer email |
| Lineage | MCP call plus raw digest | tool, arguments, catalog/tool schema identity, cloud/site, fetch time, object key |
| Current authority | installation, Project and item | enabled generation, selected Projects, current user/service identity, visibility restrictions |

Issue and comment records remain separate Evidence. Every record binds to the exact Project and
issue Objects. Project keys, issue keys, names and display labels are presentation, not identity.

## 4. MCP coverage map

### 4.1 Required baseline

| Requirement | Atlassian MCP v2 tool | Assessment |
| --- | --- | --- |
| Authenticated identity | `atlassianUserInfo`, `getJiraCurrentUser` | Available; bind exact account identity |
| Accessible sites | `getAccessibleAtlassianResources` | Available; first call and source of `cloudId` |
| Visible Projects | `listJiraProjects` | Available; use for explicit Project selection |
| Complete selected-Project issue enumeration | `searchJiraIssuesUsingJql` | Available; page deterministic per-Project JQL and require a terminal page |
| Single issue hydration | `getJiraIssue` | Available; use only if JQL results omit required fields |
| All visible comments | `listJiraIssueComments` | Available and paginated; promoted to a primary tool on 2026-10-28 |
| User profile by account ID | `getJiraUser` | Available; optional hydration, never required for stable identity |

Tool availability alone does not prove that search results contain raw ADF, every requested field,
comment visibility, stable numeric IDs, or an output schema. The first implementation boundary must
capture and freeze sanitized live shapes for all required fields and pagination cases.

### 4.2 Additional Jira information available through MCP

The v2 catalog also documents:

- `listJiraIssueChangelogs` for paginated field history;
- `listJiraIssueWorklogs` for time entries;
- `listJiraIssueRemoteIssueLinks` and `listJiraIssueLinkTypes`;
- `downloadJiraIssueAttachment` for a short-lived download URL and local download command;
- `listJiraProjectComponents`, `getJiraProjectVersions` and version-related work;
- `listJiraBoards`, `getJiraBoardConfig`, `getJiraBoardIssueData`,
  `getJiraBoardSprintData` and `listJiraBoardSprints`;
- `listJiraStatuses`, issue-type metadata and issue-type field metadata;
- `listJiraFilters`, `listJiraDashboards` and `getJiraEntityProperty`; and
- Teamwork Graph context for connected pull requests, builds, deployments and other Atlassian or
  third-party relationships.

These are not all part of the smallest executable core. Add them only after the issue/comment
snapshot passes the end-to-end gate. Teamwork Graph and semantic Rovo search are enriched,
credit-bearing and non-authoritative; they should be optional context, not canonical ingestion or
completeness evidence.

## 5. Proposed MCP acquisition sequence

Use the flat v2 gateway endpoint mode so ingestion calls deterministic named tools directly rather
than natural-language `discover` plus `executeRead` indirection. Atlassian documents
`https://mcp.atlassian.com/v2/mcp?tools=all`; `tools/list` is paginated at 50 tools per page.

Connection and scope discovery:

```text
OAuth 2.1 consent
-> atlassianUserInfo
-> getAccessibleAtlassianResources
-> tenant selects one cloudId/site
-> listJiraProjects until terminal page
-> tenant selects exact immutable Project IDs
-> validate required read/search tool definitions
-> activate one disabled-reviewed installation generation
```

Initial selected-Project snapshot:

```text
for each selected Project ID:
    searchJiraIssuesUsingJql(
        cloudId,
        JQL = project = <ID> ORDER BY updated ASC, id ASC,
        required fields when the discovered schema supports field selection,
        page cursor
    ) until terminal page

    for each issue:
        call getJiraIssue only when search omitted required baseline fields
        listJiraIssueComments(issue ID/key, page cursor) until terminal page
```

Every page is one authority-bound MCP exchange. Persist the raw exchange before advancing its
cursor. Resource identity stays compatible with the governed Jira path:

```text
project/<project-id>
project/<project-id>/issue/<issue-id>
```

The MCP adapter should emit the same closed issue/comment provider shape already consumed by
`normalize_jira_resource_page_v1`. If Atlassian's structured output cannot supply that shape, add a
strict catalog-bound Jira MCP parser like the Slack specialization. Do not fork canonical Jira
Evidence semantics.

## 6. Repository changes required

### 6.1 Generic MCP core

Modify the smallest reusable seams:

1. **OAuth metadata discovery**
   - implement path-aware protected-resource metadata lookup for `/v2/mcp`;
   - preserve the authorization-server issuer path instead of collapsing it to an origin;
   - accept public-client `none` authentication where advertised;
   - support PKCE S256, dynamic client registration, refresh tokens, expiry and revocation;
   - keep Slack's fixed confidential-client flow working unchanged.

   The current discovery code asks only for origin-level metadata and requires one origin-matching
   issuer plus `client_secret_post`. Public Atlassian metadata instead lives at
   `/.well-known/oauth-protected-resource/v2/mcp` and advertises a path-scoped authorization
   server, so the current implementation cannot onboard Atlassian correctly.

2. **Endpoint/catalog mode**
   - allow the exact Atlassian flat-tool mode without accepting arbitrary query strings;
   - exhaust all 50-tool pages;
   - retain the full catalog digest for custody/audit.

3. **Narrow schema pinning**
   - retain the installation tool-name allowlist;
   - add expected digests for each allowed tool definition;
   - do not make an unrelated new Atlassian tool invalidate Jira ingestion merely because the full
     platform catalog changed;
   - still fail closed when an allowed tool's input/output definition changes.

4. **Credential resolution**
   - replace the bearer-string-only assumption with a token provider that returns a current OAuth
     access token and can rotate a refresh token atomically;
   - optionally support Basic personal API tokens and Bearer service-account keys later;
   - keep secret values out of installation configuration, receipts, logs and browser responses.

5. **Pagination/restart composition**
   - compose MCP calls with the existing PostgreSQL acquisition resources, leases, capture
     attempts and cursor-last advancement;
   - do not add another generic MCP checkpoint architecture.

Likely files:

- `src/fyralis/connectors/mcp/oauth.py`
- `src/fyralis/connectors/mcp/types.py`
- `src/fyralis/connectors/mcp/client.py`
- `src/fyralis/connectors/mcp/pipeline.py`
- their focused connector tests

### 6.2 Jira MCP specialization

Add:

- `src/fyralis/connectors/jira/mcp_ingestion.py`
  - exact tool bindings from discovered schemas;
  - site/Project inventory parsing;
  - issue/comment page planning and cursor extraction;
  - strict structured or catalog-qualified rendered output adaptation;
  - Project/issue escape checks and terminal-page proof;
- `src/fyralis/app/jira_mcp_runtime.py`
  - token-free installation configuration;
  - `cloudId`, site, account, selected Project IDs, access policy and tool-definition pins;
- a bounded Jira MCP runner/worker entry point;
- sanitized catalog/result fixtures and provider-free tests.

Modify rather than duplicate:

- `src/fyralis/connectors/jira/normalizer.py` only if the qualified MCP shape requires one explicit
  transport variant; preserve existing source identity and output contracts;
- `src/fyralis/connectors/jira/governed.py` so native and MCP acquisition feed the same resource and
  cursor semantics;
- the composition root and deployment manifest to select the MCP transport for an installation;
- package exports, architecture tests and operator documentation.

Preserve unchanged:

- `src/fyralis/ingestion/jira.py` and canonical Jira source identity;
- Jira Project/Object reference namespaces;
- Evidence ledger and normalized Jira topics;
- current authorization's sole `READY_FOR_THINK` ownership;
- historical migrations, trial receipts and native Jira fixtures;
- native REST/webhook/reconciliation behavior.

### 6.3 Hosted onboarding service

The current Slack browser onboarding is a one-process local demo. A real Jira tenant connection
needs the deferred shared production boundary already identified for Slack:

- durable tenant/user-bound OAuth state and PKCE verifier storage;
- registered-client metadata where DCR is used;
- managed secret references for access/refresh tokens;
- durable connection status, granted scopes, subject, `cloudId`, selected Projects, expiry,
  reconnect/revocation state and installation generation;
- RLS, database-access policy, audit events and safe status APIs;
- a scheduler that uses credential refresh without exposing tokens.

One new durable MCP OAuth connection record may be shared by Slack and Jira, but source authority
and selected resources remain source-specific. Do not build a generic source semantic model.

## 7. Tenant onboarding experience

### 7.1 Recommended user flow

```text
Data sources -> Jira -> Connect Jira
-> Atlassian consent
-> choose one accessible site
-> choose Projects (search + select all visible option)
-> review access and ingestion coverage
-> connect and run metadata preflight
-> initial sync progress
-> connected health page
```

The user should never paste a site URL, account email, API token, `cloudId`, Project ID, client ID
or client secret in the default flow.

### 7.2 Consent and least privilege

Request only the scopes required for the first core:

- `read:jira:agent-interface`;
- `search:jira:agent-interface`;
- the minimum identity/account scopes advertised by Atlassian; and
- `offline_access` only when scheduled refresh requires it.

Do not request write, delete, manage, Teamwork Graph, Rovo semantic search, Confluence, JSM or
Bitbucket scopes for Jira ingestion. Tool presence never grants Fyralis call authority: the
installation allowlist should contain only the required read/search tools.

### 7.3 Safe access default

OAuth MCP visibility is the connecting user's visibility, including issue security and restricted
comments. Project-wide tenant access cannot safely be inferred from one user's successful read.

The first production-safe mode should therefore be **personal Jira connection**:

- ingested records are visible only to the authorizing Fyralis principal;
- Project selection bounds collection, not audience;
- hidden or restricted resources are not inferred from absence;
- reconnect or permission uncertainty immediately fails closed.

A later **team Jira connection** should require an admin-approved service account or an exact
native permission mapping and should show the service identity and affected Projects before
activation. Do not silently turn a user's private visibility into tenant-wide Evidence.

### 7.4 Preflight and progress UX

Before content capture, show:

- connected Atlassian account and site;
- selected/visible Project count;
- exact read/search permission groups;
- whether the organization blocks MCP, API tokens or the current outbound IP;
- estimated issue/comment calls when the discovered tools can provide safe counts;
- an explicit note that MCP usage may consume the organization's shared Rovo credits;
- initial-sync limits and the difference between snapshot coverage and continuous lifecycle
  coverage.

During sync, report content-free counts: Projects completed, issue pages, issues, comment pages,
comments, retries, bytes, skips and unsupported shapes. Never render issue/comment bodies in the
connection UI or logs.

After sync, show:

- last successful complete snapshot and last attempted refresh;
- selected Projects and authorizing identity;
- token/scope/catalog drift or reconnect required;
- unsupported-field/ADF/restricted-record counts;
- whether native lifecycle monitoring is active;
- disconnect, reconnect and change-Project controls.

Project-scope changes must create a new installation authority generation. Removing a Project must
restrict current access immediately; it must not delete historical custody.

## 8. What native Jira APIs provide that MCP does not prove

| Capability | MCP v2 | Native API/webhook advantage |
| --- | --- | --- |
| Issue/comment current reads | Documented | REST offers explicit field selection, expansion and stable endpoint response contracts |
| Complete lifecycle notifications | Not exposed | Webhooks cover issue/comment create, update and delete plus Project, attachment, link, version and sprint events |
| Durable incremental cursor/change feed | Not exposed | Native worklog updated/deleted feeds and source-specific cursors/events support bounded convergence |
| Authoritative deletion/access loss | Search absence is not proof | Explicit delete events plus complete inventory reconciliation can justify restrictive state |
| Arbitrary system/custom field inventory | Not documented as exhaustive | REST field APIs enumerate system/custom fields, contexts and schemas; issue APIs support fields/expand |
| Permission and security configuration | No complete MCP tool family | REST/admin APIs expose permissions, Project roles, issue-security levels/schemes and related configuration, subject to admin scope |
| Raw attachment bytes | MCP returns a short-lived URL/command | Native attachment content endpoints provide a direct authenticated byte stream and metadata; MCP still requires a second HTTP download |
| Exact raw provider payload | MCP may reshape/render | REST response bytes can be custodied and normalized against a pinned endpoint contract |
| Webhook registration/renewal | Not exposed | OAuth apps can register supported Jira webhooks and renew/reconcile them |
| Jira Data Center | Official MCP is Cloud-only | Native/self-hosted Jira APIs remain the supported integration surface for Data Center |

Some ordinary fields may be returned by `getJiraIssue` or JQL search, but public MCP documentation
does not promise exhaustive custom-field, visibility, permission or expansion parity. Classify
those as **unproven through MCP**, not as absent, until a live tool schema/result proves them.

The native path also has limitations: permissions still restrict every response, webhooks are not
alone a completeness proof, and some event edge cases require inventory reconciliation. The
recommended production design is therefore hybrid:

```text
MCP OAuth + current snapshot reads
           +
native lifecycle wake-ups/change endpoints where required
           +
periodic complete selected-Project reconciliation
           -> one existing Jira normalization/Evidence/authorization path
```

## 9. Security, cost and operational constraints

- Atlassian MCP respects the authenticated user's permissions and organization controls; it does
  not grant broader Jira access.
- Organization domain settings, IP allowlists and enabled authentication methods can block calls
  even after a consent screen succeeds.
- Atlassian MCP calls may consume the organization's shared Rovo credits. Enriched Teamwork Graph
  and Rovo search are explicitly credit-bearing; exact direct Jira-tool charging must be measured
  in the tenant plan before large backfills.
- Jira and MCP calls are rate-limited. Honor `Retry-After`, use bounded exponential backoff with
  jitter, preserve raw custody before cursor advancement and cap total calls/bytes.
- Official Atlassian MCP is Jira Cloud only. Do not route Jira Data Center credentials to it.
- The v2 catalog is actively changing. On 2026-10-28, for example, the comment-list tool became
  primary without changing its schema. Pin allowed tool definitions, not an unrelated whole-
  platform catalog as the sole runtime compatibility check.

## 10. Proposed implementation gates

### JIRA-MCP-0 — live contract probe, no canonical writes

- complete OAuth against a disposable consenting Jira Cloud site;
- capture the complete paginated tool catalog;
- freeze input/output schemas for required tools;
- capture sanitized examples for rich ADF, null/visible actors, restricted comments, custom fields,
  empty pages and multi-page issues/comments;
- prove which tools return structured content versus rendered text;
- record exact Rovo credit and rate-limit behavior.

Gate: every baseline field, stable ID, revision, pagination boundary and visibility fact has a
deterministic parser outcome. Otherwise keep MCP results in raw custody only.

### JIRA-MCP-1 — connection and Project authority

- path-aware OAuth discovery, DCR/PKCE/refresh support;
- site and account identity proof;
- visible Project inventory and explicit selection;
- owner-only access by default;
- durable token-free installation handoff and reconnect/revoke behavior.

Gate: no credential reaches browser status/configuration/logs; no Project outside discovery can be
selected; changed scope/site/user increments or disables authority.

### JIRA-MCP-2 — bounded issue/comment snapshot

- deterministic per-Project JQL and all-page capture;
- conditional issue hydration only when required;
- all-page comment capture;
- raw custody before cursor progress;
- exact adaptation into the existing governed Jira normalizer and canonical path.

Gate: provider-free and disposable live counts balance from MCP pages through current Evidence,
Project/issue/actor grounding and authorization, with immutable replay and zero model calls.

### JIRA-MCP-3 — lifecycle and reconciliation parity

- overlap refresh without treating absence as deletion;
- native webhook/change wake-ups where MCP has no equivalent;
- complete selected-Project inventories through existing Jira reconciliation;
- permission loss, Project removal, issue move/delete and comment delete tests;
- restart/load/rate-limit qualification.

Gate: only explicit restrictive facts or verified complete inventories change lifecycle/access.
Native producers remain active until this gate passes and every consumer is audited.

### JIRA-MCP-4 — optional richer Jira context

Add changelogs, worklogs, attachments, links, components, versions, boards and sprints one category
at a time. Each category needs its own identity, revision, access, pagination, custody, Evidence
meaning and retrieval-value gate. Tool availability is not authorization to persist everything.

## 11. Change lifecycle accounting

### Added

- Jira MCP catalog bindings, site/Project inventory, page planners and strict result adapter;
- Atlassian OAuth 2.1/DCR/PKCE/refresh support;
- tenant-facing Connect Jira flow and durable connection status;
- provider-free fixtures/tests and a disposable live qualification artifact.

### Modified

- generic MCP endpoint/auth/schema-pin seams;
- Jira governed acquisition composition to select native or MCP transport;
- deployment, secret resolution, database access/RLS only when hosted onboarding is implemented;
- operator and tenant-facing runbooks.

### Superseded

- manual email/API-token entry for the default tenant onboarding path;
- one-shot local Jira snapshot as the primary user experience.

### Retired or deleted

- nothing in the first implementation. Retirement requires JIRA-MCP-3 parity plus a global
  producer/consumer audit.

### Deliberately preserved

- native Jira REST client, webhooks/reconciliation contracts and provider-free fixtures;
- Jira trial lane and historical evidence;
- canonical Jira identity, normalization, adapter, Evidence and authorization paths;
- Slack MCP behavior and fixed confidential OAuth flow.

### No change in the first core

- canonical database schemas for Evidence/Object/State;
- Retrieval and Think semantics;
- model calls or content egress;
- Jira write operations;
- Jira Data Center support.

### Deferred with explicit gate

- service-account/API-token onboarding: after OAuth personal mode is qualified and an admin-owned
  team-ingestion policy is accepted;
- extended Jira data categories: JIRA-MCP-4;
- retirement of any native acquisition/lifecycle path: JIRA-MCP-3 plus consumer audit;
- tenant-wide sharing of user-visible MCP data: exact permission/service-account proof.

## 12. Final recommendation

Implement Jira MCP next, but define the first deliverable as **OAuth-connected, Project-scoped,
owner-visible issue/comment snapshot ingestion through the existing Jira canonical path**. Begin
with JIRA-MCP-0 because Atlassian documents tool availability but not the complete stable output
contract needed by Fyralis.

Do not claim that Jira is fully ingested through MCP alone. The honest production claim after the
first core is:

> Jira MCP supplies current selected-Project snapshots under one authenticated principal; native
> lifecycle and complete reconciliation remain authoritative for deletion, access and convergence.
