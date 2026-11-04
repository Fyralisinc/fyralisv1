# Fyralis v1 Jira full-MCP ingestion plan

> **Superseded for implementation:** preserve this document as the detailed research/tool inventory.
> The authoritative end-to-end product, tenant onboarding, OAuth, UI, success criteria and delivery
> gates are now in `fyralis-v1-jira-mcp-end-to-end-implementation.md`. In particular, the earlier
> personal-versus-service-account split is not the V1 onboarding design.

- **Date:** 2026-11-04
- **Status:** superseded for implementation; preserved as research/tool inventory
- **Owner decision:** Jira Cloud ingestion will use Atlassian MCP only. Fyralis will not call Jira
  REST APIs or register Jira webhooks for acquisition or lifecycle convergence.
- **MCP endpoint:** `https://mcp.atlassian.com/v2/mcp?tools=all`
- **Repository baseline:** `feature/slack-mcp-ingestion`

## 1. Outcome

Build one Jira-specific ingestion path on the existing generic MCP transport and raw-custody core.
The path must collect every useful, authorized read-side Jira result exposed by Atlassian MCP,
while preserving the existing Jira identities, canonical Evidence ledger, Object grounding,
authorization projection and fail-closed lifecycle rules.

“Full MCP” means:

- MCP is the only authenticated Jira acquisition interface;
- no Jira REST client, native webhook, REST change feed or REST permission endpoint participates in
  the new runtime;
- an attachment byte fetch is allowed only from the short-lived URL returned by a custodied MCP
  attachment tool result, without sending Jira credentials to a native API endpoint;
- direct named read tools are used; natural-language discovery or model extraction is never part
  of canonical ingestion;
- native Jira code and historical evidence remain until the MCP path passes the parity and consumer
  audit gates in this plan, then active native producers are retired.

This choice trades exact event-driven convergence for a simpler, uniform MCP-only source boundary.
Fyralis must make the resulting refresh delay and deletion/access ambiguity visible rather than
inventing stronger source facts.

## 2. Source authority and identity

Use immutable provider identifiers as authority:

| Entity | Stable source identity | Mutable presentation values |
| --- | --- | --- |
| Atlassian site | `cloudId` | site name and URL |
| Jira Project | Project ID | key, name and type |
| Jira issue | issue ID | issue key, summary and Project location |
| Jira comment | comment ID under issue ID | body and author label |
| Jira worklog | worklog ID under issue ID | body, time and author label |
| Jira changelog item | issue ID + history ID + item position/field ID | rendered field names and values |
| Attachment | attachment ID under issue ID | filename and media metadata |
| Component/version/board/sprint/filter/dashboard | provider ID under `cloudId` | names, keys and state |
| Person | Atlassian account ID | display name and avatar |
| Jira Align/JSM/TWG entity | provider ARI or documented immutable ID | names and rendered context |

Resource keys must remain compatible with the existing Jira core where possible:

```text
site/<cloud-id>
project/<project-id>
project/<project-id>/issue/<issue-id>
project/<project-id>/issue/<issue-id>/comments
project/<project-id>/issue/<issue-id>/worklogs
project/<project-id>/issue/<issue-id>/changelogs
project/<project-id>/issue/<issue-id>/attachments
```

Keys, names, display labels, emails, URLs and JQL text are not identities. Never infer an account ID
from a display name. `lookupJiraAccountId` may resolve an explicit operator-entered identity during
configuration, but it must not crawl or guess users.

## 3. Complete useful-data map

The word “ingest” has four meanings below:

1. **Evidence** — user-authored or source-authored content that should be searchable and reasoned
   over.
2. **Object/projection** — structured entities and relationships that ground Evidence without
   duplicating text.
3. **Schema/authority** — configuration needed to interpret fields, bound calls or explain access.
4. **Custody only/excluded** — retained only when needed to prove a call, or deliberately not
   collected because it is unsafe, redundant or non-authoritative.

### 3.1 Core Jira read and search tools

| MCP tool/data | Fyralis treatment | Why useful |
| --- | --- | --- |
| `atlassianUserInfo`, `getJiraCurrentUser` | connection identity and authority | Binds the installation to the exact user/service principal |
| `getAccessibleAtlassianResources` | site inventory and selected `cloudId` | Prevents hand-entered or cross-site scope |
| `listJiraProjects` | Project Objects plus selectable authority | Defines the tenant's collection ceiling |
| `searchJiraIssuesUsingJql` | complete issue inventory and issue snapshot candidates | Only deterministic bulk enumeration tool; use stable ordering and all pages |
| `getJiraIssue` | Ticket Evidence and rich issue relationships | Hydrates fields search omitted; captures summary, description, custom-field values, parent/child, issue links, attachment metadata and other returned fields |
| `listJiraIssueComments` | Message Evidence | Preserves each comment as its own revisioned, attributed item |
| `listJiraIssueChangelogs` | Event Evidence | Preserves source-authored field-change history oldest-first |
| `listJiraIssueWorklogs` | Event Evidence, with optional note text | Captures attributed time, duration, start/update time and work description |
| `listJiraIssueRemoteIssueLinks` | relationship projection | Connects an issue to Confluence or external URLs without copying remote content |
| `listJiraIssueLinkTypes` | relationship schema | Interprets inward/outward issue-link meaning |
| `downloadJiraIssueAttachment` | Document Evidence when supported, otherwise attachment Object/metadata | Custody the tool result, fetch bounded bytes from its short-lived URL, then reuse document extraction |
| `getJiraUser` | Person Object hydration | Adds display metadata to exact account IDs already observed |
| `listJiraIssueAssignableUsers` | authority/configuration cache, not Evidence | Explains assignability; do not treat it as an organization directory |
| `lookupJiraAccountId` | onboarding/configuration utility only | Resolve a specifically requested person; no broad harvesting |

Issue Evidence should include all values the qualified tool output actually supplies, not only the
current native normalizer's minimal fields. At minimum preserve:

- issue ID/key, Project ID/key/name, summary and rich description;
- issue type, status and status category, priority, labels and resolution;
- created, updated, resolved and due dates when present;
- reporter, assignee, creator and other account-ID-bearing user fields;
- parent, subtasks and linked issues;
- components, fix versions, affected versions, sprint and team associations;
- original estimate, remaining estimate, time spent and aggregate time values;
- environment and every supported custom field as typed structured attributes;
- attachment metadata, votes/watch counts and security level when returned.

Unknown custom fields are retained with their stable field ID and typed raw value plus the field
metadata observed for that Project/issue type. Do not flatten them into unqualified prose.

### 3.2 Jira structure, agile and release context

| MCP tool/data | Fyralis treatment | Notes |
| --- | --- | --- |
| `listJiraProjectIssueTypesMetadata` | schema | Issue-type IDs and names per Project |
| `getJiraIssueTypeMetaWithFields` | schema | Custom/system field IDs, types, required state and allowed values |
| `listJiraStatuses` | schema/Object vocabulary | Status IDs and categories |
| `listJiraIssueTransitions` | current issue workflow projection | Available transitions are principal- and state-dependent; never global workflow truth |
| `listJiraProjectComponents` | component Objects and Project membership | Preserve owner account ID and issue counts when returned |
| `getJiraProjectVersions` | release/version Objects | Preserve description, dates, released/archived state and Project membership |
| `getJiraProjectVersionRelatedWork` | relationship projection | Links releases to related source work |
| `listJiraBoards` | board Objects | Visible board inventory only |
| `getJiraBoardConfig` | board projection | Filter, columns and status mappings |
| `getJiraBoardIssueData` | issue-to-board projection | Do not duplicate issue content already held canonically |
| `getJiraBoardSprintData` | board/sprint projection | Active/default sprint context |
| `listJiraBoardSprints` | sprint Objects and board membership | Goal text is Document/Event Evidence; state/dates are structured attributes |
| `listJiraFilters` | filter Objects/schema | Store owner, visibility metadata and JQL; do not execute filters outside selected Projects |
| `listJiraDashboards` | dashboard Objects | Metadata only unless a later MCP tool exposes gadget content deterministically |
| `getJiraEntityProperty` | allowlisted structured attribute | Read only configured property keys with a named product need; MCP exposes no safe enumerate-all contract |

Board/filter results must be intersected with selected immutable Project IDs. A visible board or
saved filter cannot silently broaden the tenant's collection scope.

### 3.3 Optional Jira-family modules

These are separate onboarding switches because they add scopes, products, sensitive data or cost.
They are still MCP-only.

#### Jira Service Management

When enabled, request `read:jsm:agent-interface` and ingest:

- `searchJsmRequests` and `getJsmRequest` as Ticket Evidence;
- request resolver plans and runbook links as Document/projection data;
- JSM Operations alerts as Ticket/Event Evidence;
- schedules, on-call responders, teams and escalation policies as Objects/projections;
- request-type fields, customer-visible transitions and creation options as schema only;
- agent availability as short-lived operational state, not durable semantic Evidence.

Atlassian's newer supported-tools table marks `read_jsm` for both OAuth 2.1 and API-token auth,
while its older authentication overview still says some JSM tool sets are API-token-only. Treat the
live authenticated catalog as the deciding contract and show an admin-action-required state when
the selected connection method does not expose the required tools.

Customer requests and comments may carry materially different audience rules from ordinary Jira
issues. JSM must use separate compartments derived from exact returned visibility, or remain
owner-only when MCP does not return a sufficient audience fact.

#### Jira Align

When the tenant has Jira Align Cloud and explicitly enables it, request
`read:jira-align:agent-interface`. Ingest terminology and item schemas as metadata, items and their
descriptions as Ticket/Document Evidence, and related-item expansion as projections. Do not bundle
Jira Align into ordinary Jira consent because Atlassian requires extra product/admin prerequisites.

#### Teamwork Graph connected context

When explicitly enabled, request `read:all:twg` and use `getTeamworkGraphContext` and
`getTeamworkGraphObject` for linked pull requests, builds, deployments, services, designs and other
connected objects. Store the returned relationships as a lower-authority projection, tagged
`atlassian_teamwork_graph`. Do not use TWG output to prove completeness, deletion, access or a
canonical revision: Atlassian describes it as enriched, pre-joined context that may include
machine-inferred connections and may consume Rovo credits.

### 3.4 Deliberate exclusions

- All `write_jira`, `delete_jira`, `manage_jira`, `write_jsm`, `write_jira_align` and
  `write_teamwork_graph` tools. Ingestion connections must not possess these scopes or call rights.
- `getJiraWorkflows` and `getJiraScreen`, despite their read-like names, because Atlassian places
  them in the broad `manage_jira` group alongside mutation tools. Do not request manage authority
  solely for ingestion metadata.
- Rovo semantic `search` as a completeness or ingestion mechanism. It is relevance-ranked,
  credit-bearing and cannot provide a complete deterministic inventory.
- Natural-language `discover` output and model interpretation as canonical data. Use it only to
  locate a deferred tool during qualification when the flat deterministic catalog is unavailable.
- Arbitrary entity-property keys. A key must be explicitly configured and justified before capture.
- Duplicated content from boards, filters, TWG or JSM when an exact canonical Jira issue/comment
  already exists.

## 4. MCP-only acquisition and convergence

Atlassian MCP exposes reads and searches, but no Jira webhook subscription or durable change cursor.
Use three scheduled lanes against the same authority-bound resources.

### 4.1 Fast overlap lane

Every 5-15 minutes by default:

```text
for each selected Project:
    JQL: project = <project-id>
         AND updated >= <last-success-minus-overlap>
         ORDER BY updated ASC, id ASC
    exhaust every page
    custody every page before advancing progress
    hydrate changed issues as required
    refresh comments, changelogs, worklogs, links and attachment metadata for each changed issue
```

Use a bounded overlap so equal timestamps, clock skew and failed pages replay safely. Stable IDs and
revision digests make re-observation idempotent. This lane improves freshness; it never proves that
an absent item was deleted.

### 4.2 Rolling child-resource lane

Issue `updated` is not accepted as proof that every child resource changed. Independently sweep all
known issue comments, changelogs, worklogs, links and attachments in bounded shards. Prioritize
recent/active issues, but guarantee a maximum revisit interval for every selected issue.

Default targets:

- active/recent issues: daily child sweep;
- older closed issues: weekly child sweep;
- attachment byte acquisition: asynchronous, size/type bounded and retryable from a fresh MCP URL;
- boards/sprints/releases/components/schema: daily or weekly based on change rate.

### 4.3 Complete reconciliation lane

At least daily for ordinary tenants, with a tenant-configurable slower cadence for very large sites:

1. exhaust `listJiraProjects` and verify selected Projects remain visible;
2. exhaust stable ordered JQL for every selected Project;
3. build a complete issue ID inventory only from a contiguous terminal page chain;
4. complete child inventories according to their own pagination contracts;
5. compare the complete current observation with the previous complete observation.

If a previously visible item is absent from a proven-complete MCP observation, Fyralis may
immediately hide its current route for that connection. Record the source fact as
`no_longer_observable_by_principal`, not `deleted`, because MCP cannot distinguish deletion,
permission loss, issue security, move outside the selected Project or source inconsistency.
Historical custody and revisions remain immutable.

If pagination, catalog, auth, rate limit or parser shape prevents completion, keep the prior route
under an explicit stale/uncertain health state and retry; never manufacture a deletion from a
partial scan. Project removal from the tenant selection is an explicit restrictive authority fact
and can hide current routes immediately without waiting for a provider scan.

## 5. Tenant onboarding flow

### 5.1 Primary experience

```text
Data sources
-> Add source
-> Jira Cloud
-> Choose connection mode
-> Atlassian authorization
-> Choose one site
-> Choose Projects
-> Choose data modules
-> Safe metadata preflight
-> Review scope, audience, cadence and estimated volume
-> Activate
-> Initial sync progress
-> Connection health page
```

The default path should take an ordinary user through OAuth without asking for a site URL,
`cloudId`, Project ID, account email, API token, MCP URL, client ID or client secret.

### 5.2 Connection modes

Offer two explicit modes:

1. **Personal connection — OAuth 2.1**
   - recommended for self-service onboarding;
   - access is exactly the consenting user's Jira visibility;
   - resulting Evidence is owner-only unless Fyralis has an independent exact audience fact;
   - request refresh/offline access only for scheduled ingestion.

2. **Team connection — admin service account through MCP**
   - recommended for a shared tenant-wide Jira source;
   - an admin creates a least-privilege Atlassian service account and pastes its API key once into a
     secret-only form, or completes the organization-supported managed-auth flow;
   - Fyralis sends the key only as a Bearer credential to Atlassian MCP and stores a secret
     reference, never the value, in connection configuration;
   - activation requires an explicit Fyralis tenant admin and a review of the service account's
     visible Projects;
   - personal Basic `email:token` is supported only as an advanced fallback when the Atlassian org
     admin has enabled API-token MCP authentication.

The UI must explain that MCP respects the principal's existing Jira permissions. Selecting a
Project limits collection; it does not grant access to anything the principal cannot already see.

### 5.3 Progressive consent and module choices

Recommended default selection:

- issues and all returned fields;
- comments and changelog history;
- issue links, Projects, people, components, versions, boards and sprints;
- schema metadata required to interpret the above.

Separate switches, all off until reviewed:

- **Worklogs** — can expose individual time tracking;
- **Attachment content** — potentially large or sensitive; metadata remains in core;
- **Saved filters and dashboards** — user-curated operational metadata;
- **Jira Service Management** — customer/incident/on-call data and a new scope;
- **Jira Align** — enterprise portfolio data and a new scope;
- **Connected development context** — Teamwork Graph, lower authority and potentially
  credit-bearing.

Changing modules or Projects creates a new installation authority generation. Adding a scope
requires re-consent. Removing a Project/module restricts current routes immediately and does not
erase immutable history.

### 5.4 Preflight before content

Run only content-free or metadata-only calls before activation:

- verify current account/service identity and authentication mode;
- list accessible sites and bind exactly one `cloudId`;
- exhaust visible Projects and let the user select immutable IDs;
- verify that the exact required read/search tool definitions exist;
- pin allowed tool names and per-tool schema digests;
- report missing admin-enabled permission groups, domain/IP restrictions or product access;
- estimate issue counts from bounded JQL/count metadata when available;
- estimate calls for child-resource sweeps and flag attachment byte limits;
- disclose expected freshness, complete-reconciliation cadence and Rovo-credit-bearing modules.

The preflight must not render issue/comment bodies in UI, logs or analytics. Activation is blocked
if stable IDs, terminal pagination or exact Project binding cannot be proven.

### 5.5 Initial sync and health UX

Show content-free progress by category:

- Projects, issue pages and issues;
- comments, changelogs, worklogs and attachments;
- boards, sprints, components and versions;
- bytes, retries, skips, unsupported fields and parser failures.

The connected-source page should show:

- account/service principal, site and selected Projects;
- enabled modules and exact granted permission groups;
- last successful fast refresh, rolling child sweep and complete reconciliation;
- oldest unswept issue and estimated maximum staleness;
- catalog/schema drift, token expiry, admin-policy block or reconnect requirement;
- Rovo-credit warning/usage link when TWG or semantic services are enabled;
- change scope, reconnect, pause and disconnect controls.

Do not show a green “fully synced” state merely because the fast lane succeeded. Health is green
only when all enabled category watermarks and the complete-reconciliation service level are met.

## 6. Repository changes

### 6.1 Generic MCP core

Modify the smallest reusable seams:

- `src/fyralis/connectors/mcp/oauth.py`
  - discover path-aware protected-resource and authorization-server metadata;
  - preserve path-scoped issuers/endpoints;
  - support PKCE S256, metadata-advertised client registration, refresh and expiry;
  - preserve Slack's fixed confidential-client behavior.
- `src/fyralis/connectors/mcp/types.py`
  - allow only the exact Atlassian `?tools=all` endpoint mode rather than arbitrary queries;
  - represent Bearer OAuth/service keys and Basic personal-token credentials by secret reference;
  - add per-allowed-tool schema pins so unrelated catalog additions do not stop ingestion.
- `src/fyralis/connectors/mcp/client.py`
  - resolve a current credential per call/connection;
  - retain exhaustive `tools/list` pagination and direct named calls;
  - preserve bounded, credential-free logical exchange capture.
- reuse the existing raw custody V2, leases, capture attempts and cursor-last progress. Do not add a
  second generic checkpoint system.

### 6.2 Jira MCP specialization

Add:

- `src/fyralis/connectors/jira/mcp_ingestion.py` for exact tool bindings, result parsing,
  pagination, Project/site escape checks and category-specific resource planning;
- `src/fyralis/connectors/jira/mcp_types.py` for closed qualified result contracts;
- `src/fyralis/app/jira_mcp_runtime.py` for token-free connection configuration and scheduled lanes;
- a Jira MCP onboarding service/UI following the shared hosted OAuth/secret boundary;
- category-specific normalized contracts for changelogs, worklogs, attachments, agile/release
  projections and optional JSM/Align/TWG data;
- sanitized catalog/result fixtures, provider-free tests and a capped disposable-site live probe.

Modify:

- `src/fyralis/connectors/jira/normalizer.py` to accept the qualified richer MCP issue/comment shape
  without weakening strict parsing;
- `src/fyralis/connectors/jira/reconciliation.py` to express complete MCP observations as
  `no_longer_observable` restrictive facts, never false confirmed deletions;
- `src/fyralis/app/jira_authority.py` for principal-scoped personal connections, service-account
  tenant connections and module/Project authority generations;
- Jira composition, scheduling, package exports, deployment configuration and documentation.

Preserve:

- `src/fyralis/ingestion/jira.py` and the canonical `jira.project.id`, `jira.issue.id` and
  `jira.user.id` reference namespaces;
- one issue Ticket Evidence and separate comment Message Evidence identities;
- the Evidence ledger, Object store, raw lineage and sole current-authorization writer;
- historical migrations, trial/native fixtures, receipts and failed-run evidence.

### 6.3 Minimal canonical extensions

Do not create a parallel Jira semantic system. Use existing `EvidenceKind` values:

- issue/request/alert -> `ticket`;
- comment -> `message`;
- changelog/worklog/operational transition -> `event`;
- attachment/sprint goal/resolver plan -> `document` when it contains searchable content.

Ground Projects as `ObjectKind.PROJECT`, people as `PERSON`, attachments as `DOCUMENT`, and issues,
boards, sprints, versions, components, filters and dashboards as `OTHER` unless an existing exact
kind applies. Add relationship/projection tables only where repeated membership cannot be expressed
by current source references. A tool's existence alone does not justify a schema.

## 7. Implementation gates

### JM0 — live contract qualification, no canonical writes

- complete one capped OAuth connection against a disposable Jira Cloud tenant;
- custody the full paginated catalog and sanitized results for every enabled core tool;
- prove structured stable IDs, rich ADF/custom fields, null/restricted actors, empty/multi-page
  results and terminal pagination;
- measure rate limits, result sizes and any Rovo credit use;
- freeze per-tool schema pins and deterministic parser outcomes.

Gate: every core field, identity, revision and pagination boundary has a strict non-model parser.
Unsupported categories stay raw-custody-only and visible as incomplete.

### JM1 — production connection and Project authority

- durable tenant/user OAuth state, PKCE, refresh rotation and secret references;
- optional service-account MCP credential path;
- exact account/site/Project proof and module selection;
- owner-only personal mode and admin-only team activation;
- reconnect, revoke, expiry and scope/catalog drift behavior.

Gate: credentials never reach browser status/config/logs; no Project outside the selected discovered
inventory can enter custody.

### JM2 — core issue, comment and history ingestion

- Project-scoped stable JQL inventory;
- issue hydration, comments, changelogs, links and schema metadata;
- raw custody before progress;
- existing Jira canonical Evidence/Object/authority path;
- immutable replay and exact count balancing.

Gate: disposable live and provider-free tests prove stable revisions, actor/source identities,
Project isolation and zero model extraction.

### JM3 — MCP-only convergence

- fast overlap, rolling child and complete reconciliation lanes;
- worklog/attachment child lifecycle;
- crash/restart, pagination, rate-limit and credential-refresh tests;
- issue move, Project deselection, permission loss and missing comment cases;
- explicit `no_longer_observable` semantics.

Gate: partial observations never restrict; proven complete absence restricts current visibility
without claiming deletion; declared freshness and complete-scan service levels pass at target load.

### JM4 — agile/release and optional modules

Add boards/sprints/components/versions, worklogs, attachment bytes, filters/dashboards, JSM, Jira
Align and TWG one bounded module at a time. Each must prove identity, revision, audience,
pagination, replay, retrieval value and operational cost.

### JM5 — native retirement

After JM0-JM4 for the enabled production scope:

- stop every active native Jira producer and scheduler;
- audit composition roots, persistence readers/writers, workflow classifiers, scripts, evaluation
  adapters, tests, artifacts, snapshots and docs for the superseded contract;
- retain historical migrations, fixtures, custody and receipts;
- remove live REST credentials/webhook configuration and user-facing native onboarding;
- update TODO-20261104-126 with exact retirement evidence.

Gate: one active Jira acquisition architecture remains: Atlassian MCP.

## 8. Accepted limitations of full MCP mode

The product must disclose these as properties of the connection, not hidden implementation detail:

- no webhook or durable change cursor: freshness is scheduled and eventually consistent;
- MCP cannot distinguish deletion from permission loss or movement outside selected scope;
- exact output schemas are discovered runtime contracts and Atlassian's catalog changes over time;
- arbitrary entity properties cannot be enumerated safely;
- full workflow/screen configuration would require the overbroad `manage_jira` permission group and
  is excluded;
- dashboards expose inventory metadata, not necessarily gadget contents;
- attachment content depends on a short-lived MCP-returned URL and bounded follow-up fetch;
- TWG relationships may be enriched/inferred and are not canonical source truth;
- Jira Cloud only; Jira Data Center is not supported by this connection;
- all data remains limited by the authenticated principal, Atlassian org controls, enabled tool
  groups and product access.

These limitations do not require a native fallback under the accepted decision. They require honest
health, freshness and authority semantics.

## 9. Change lifecycle accounting

### Added

- Atlassian OAuth/service-account MCP connection support;
- Jira MCP catalog bindings, strict category parsers and three scheduled scan lanes;
- richer Jira Evidence and structured projections;
- tenant onboarding, module selection, preflight, progress and health views;
- provider-free and capped live qualification artifacts.

### Modified

- generic MCP path-aware auth, exact endpoint mode, credential resolution and per-tool pins;
- Jira normalizer, reconciliation, authorization and composition;
- hosted connection/secrets/scheduling boundary, deployment and documentation.

### Superseded

- native Jira REST/webhook acquisition as the target production architecture;
- manual URL/email/token onboarding as the normal tenant experience;
- the hybrid recommendation in
  `docs/research/jira-mcp-ingestion-assessment-20261104.md`.

### Retired/deleted

- none during research or JM0-JM4;
- active native runtime/configuration only at JM5 after parity and global consumer audit.

### Deliberately preserved

- historical migrations, native/trial fixtures, raw custody, receipts and evidence;
- canonical Jira source identities and all shared Evidence/Object/authorization contracts;
- Slack, GitHub and Notion source behavior.

### No change

- Retrieval/Think semantics and model-call authority;
- Jira write behavior: this is a read-only ingestion connection;
- Jira Data Center remains unsupported.

### Deferred cleanup

- native Jira active-path retirement is owned by TODO-20261104-126 and occurs only at JM5.

## 10. Sources used for this plan

- Atlassian, [Supported MCP tools](https://developer.atlassian.com/cloud/rovo-mcp/guides/supported-tools/)
- Atlassian, [Authentication and authorization](https://developer.atlassian.com/cloud/rovo-mcp/guides/authentication-and-authorization/)
- Atlassian, [Configure OAuth 2.1](https://support.atlassian.com/atlassian-ai-gateway/docs/configure-oauth-2-1/)
- Atlassian, [Configure authentication via API token](https://support.atlassian.com/atlassian-ai-gateway/docs/configure-authentication-via-api-token/)
- Atlassian, [MCP changelog](https://developer.atlassian.com/cloud/rovo-mcp/changelog/)
- Atlassian, [Rovo usage limits](https://support.atlassian.com/rovo/docs/rovo-usage-limits)
