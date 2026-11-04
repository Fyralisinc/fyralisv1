# Fyralis V1 Notion MCP ingestion plan

- Date: 2026-11-03
- Status: provider-free implementation forward-ported onto V3 custody. The donor branch reported a
  personal-workspace OAuth Free/base qualification, but that historical run is not inherited as
  current-branch or production evidence. All live, paid-capability and workspace-token
  qualification remains open.
- Scope: read-only ingestion through Notion's hosted MCP server, using either user OAuth or a
  workspace-owned MCP token.
- Recommended production principal: a company-controlled dedicated Alpen member; any email shown
  in this document is illustrative, not a provisioned account.

## Decision summary

Fyralis can implement Notion ingestion through the existing generic MCP capture pipeline. The
recommended production and full-discovery path is user OAuth performed by a dedicated Alpen
workspace account. That connection acts with exactly the pages, databases,
comments, users and other Notion features that this account can see in the selected Alpen
workspace.

The workspace-owned MCP-token path will also be supported, but it is a reduced-coverage profile.
Notion currently limits workspace-owned connections to an admin-selected subset of tools. In
particular, the token profile cannot currently list private/shared/favorite/recent sidebar pages,
teamspaces, groups, backlinks, meeting notes, version history, enabled Skills or Custom Agents.
It therefore cannot honestly satisfy the complete 15-category requirement by itself.

The operative coverage claim is:

> Ingest every resource discoverable through the live tool catalog to the connected Notion
> principal in the selected workspace, and report an explicit complete, incomplete, unavailable,
> restricted or failed disposition for every requested category.

This is not a claim to ingest every object that exists in the workspace. Notion MCP never bypasses
Notion permissions, search is not a complete workspace enumerator, some list tools have documented
caps, and several capabilities depend on the workspace plan.

## Goals

1. Support both installation methods:
   - OAuth 2.0 Authorization Code with PKCE; and
   - a workspace-owned Notion MCP bearer token.
2. Bind every installation to an expected tenant, Notion workspace, principal and selected MCP
   read-tool profile while retaining the complete catalog digest for audit.
3. Discover and ingest every reachable Notion object without requiring a user to select individual
   page or database roots when the OAuth tool surface supports broad discovery.
4. Capture the exact credential-free MCP catalog, arguments and logical results through raw custody
   before normalization.
5. Reuse existing canonical Notion document and database-row identities where MCP supplies exact
   stable IDs and equivalent source semantics.
6. Preserve MCP-only information as typed source records or raw observations without inventing
   native block IDs or unsupported completeness claims.
7. Make missing coverage visible per category and per ingestion cycle.
8. Keep the existing native Notion connector intact until explicit parity gates are proven.

## Non-goals

- Writing, editing, deleting, moving or restoring Notion content.
- Starting, messaging or stopping Custom Agent sessions.
- Enabling, disabling, converting, uploading or otherwise changing Skills.
- Treating Notion search results as proof of workspace completeness.
- Treating content from Notion AI Connectors as if it were native Notion content.
- Inferring deletion from one missing search, sidebar, backlink or query result.
- Reproducing Notion's native block tree when MCP returns rendered Notion-flavored Markdown without
  stable IDs for every block.
- Retiring the existing native API path as part of the first MCP implementation.

## Current repository boundary

The repository already has the two required foundations:

1. The generic MCP pipeline under `src/fyralis/connectors/mcp` performs Streamable HTTP
   initialization, exhaustive `tools/list`, catalog hashing, bounded `tools/call`, exact
   credential-free exchange capture and raw custody V3.
2. The native Notion connector under `src/fyralis/connectors/notion` already owns canonical page
   and database-row identity, page metadata, native block and property inventories, attachments,
   lifecycle restrictions, normalization and document projection.

MCP remains an acquisition protocol, not a canonical source. Notion MCP exchanges continue through
`fyralis.v1.raw.notion`. Source-specific code decides whether an exchange can become an existing
Notion document, a typed MCP-only observation, or an explicitly incomplete parked result.

## Official server and plan facts

- Hosted Streamable HTTP endpoint: `https://mcp.notion.com/mcp`.
- OAuth is available on every Notion plan.
- OAuth connections act with the connected member's full Notion permissions in the selected
  workspace.
- Workspace-owned MCP tokens require Business or Enterprise and can be created only by a workspace
  owner.
- Connected-source search requires Business or Enterprise with Notion AI.
- Meeting-note queries require Business or Enterprise with Notion AI.
- Some search filters, suggested edits, reactions, version retention and Custom Agent features are
  plan- or capability-dependent.
- Every MCP tool call counts against Notion's API request limits.

The live tool catalog and `notion-get-tool-access` response are authoritative at installation and
run time. Documentation is not a substitute for catalog qualification because Notion can add,
remove or reshape tools.

## Installation profiles

### Profile A: OAuth full discovery — recommended

Use a dedicated company-controlled Alpen member to complete the production browser flow.

The account should:

- be a member, not a guest, of the intended Alpen workspace;
- have a company-controlled mailbox and recovery process;
- have access only to Alpen content that Alpen authorizes for Fyralis;
- avoid membership in unrelated personal or customer workspaces where practical;
- have connected-source access only when Alpen explicitly wants those results ingested; and
- not be used for ordinary personal note-taking.

Notion still calls pages in this account's **Private** sidebar section private. Their corporate or
personal meaning comes from Alpen's account policy, not from a distinct Notion security type.
Fyralis therefore binds the installation to the exact Alpen workspace ID and dedicated principal
ID/email; it does not infer that all private pages belonging to an arbitrary employee are company
data.

#### OAuth flow

1. Fyralis performs RFC 9470 protected-resource discovery from the MCP endpoint.
2. Fyralis performs RFC 8414 authorization-server discovery.
3. Fyralis dynamically registers its callback URI when the advertised registration endpoint is
   present.
4. Fyralis creates a one-time `state`, PKCE verifier and S256 challenge.
5. The operator signs into Notion as the configured dedicated member and chooses the Alpen workspace.
6. Fyralis validates `state`, exchanges the code, encrypts the access and refresh tokens at rest,
   and deletes the one-time verifier.
7. Fyralis verifies the token response workspace ID, calls `notion-get-self`, and rejects any
   workspace, user ID or email that does not match the installation expectation.
8. Fyralis discovers the complete tool catalog, calls `notion-get-tool-access`, computes the
   selected-tool profile digest and presents the coverage preview before activation. The full
   catalog digest remains audit evidence but unrelated server tools do not block ingestion.
9. The operator activates the installation only after the preview identifies the expected Alpen
   workspace and company principal.

Token refresh is serialized per installation. Each refresh atomically replaces both access and
rotated refresh tokens. `invalid_grant` moves the connection to `reauthorization_required`; it must
not be retried as an ingestion failure.

### Profile B: workspace-owned MCP token — governed, reduced coverage

On Business or Enterprise, an Alpen workspace owner creates a new MCP token in Notion's Developer
portal, selects the tools that Fyralis may call, and supplies the token once to Fyralis. Fyralis
sends it as `Authorization: Bearer ...` to the same hosted MCP endpoint; no browser flow occurs.

The owner should select only read tools needed by the planned profile:

- `notion-search` or `notion-ai-search`;
- `notion-fetch`;
- `notion-query-data-sources` and, only if required, `notion-query-multiple-data-sources`;
- `notion-get-file-download-urls`;
- `notion-get-comments`;
- `notion-get-self`;
- `notion-get-tool-access`; and
- `notion-get-users`.

The token is placed directly in a secret manager. Configuration stores only its credential
reference. It must never appear in PostgreSQL, Kafka, object keys, custody payloads, logs, CLI
history or proof bundles.

Notion's current workspace-owned tool allowlist excludes the broad discovery and collaboration
tools needed for full coverage. This profile therefore needs an approved seed manifest of known
page, folder, database or data-source URLs in addition to search. Search can find more content and
recursive fetch can expand it, but absence from search cannot prove absence from the workspace.

### Enterprise-managed authorization

Notion also documents enterprise-managed authorization for Enterprise workspaces using SAML SSO.
It is not part of this implementation. It may later become a third credential issuer while reusing
the same installation authority, MCP catalog and Notion ingestion logic.

## Proposed installation authority

Add `NotionMcpInstallationAuthorityV1` as the Notion-specific policy layered over the existing
`McpInstallationAuthorityV1`:

```text
schema_version: notion-mcp-installation-authority-v1
tenant_id
source_id
installation_id
generation
enabled
auth_profile: oauth_full_discovery | workspace_token_governed
expected_workspace_id
expected_workspace_name (display only)
expected_principal_id
expected_principal_email
credential_reference
server_url: https://mcp.notion.com/mcp
allowed_tool_names
expected_catalog_digest (required after qualification)
discovery_policy:
  ingest_private_sidebar
  ingest_shared_sidebar
  ingest_favorites
  ingest_recent
  ingest_comments
  ingest_files
  ingest_version_history
  ingest_meeting_notes
  ingest_connected_sources
  ingest_skills_and_agents
approved_connected_source_types
approved_seed_urls
max_result_bytes
max_file_bytes
```

Rules:

- `expected_workspace_id` is mandatory for both profiles.
- OAuth activation also requires the expected principal ID and the company account email.
- A workspace token may report `user.type=bot`; the stable workspace identity is still mandatory.
- `approved_seed_urls` is optional for OAuth and required for token installations that claim
  anything beyond search-only discovery.
- Connected-source types are empty by default, even if Notion exposes the tool.
- The authority contains no bearer, authorization code, PKCE verifier, access token or refresh
  token.
- A catalog change stops canonical promotion until the new schema and result shapes are qualified.

## Coverage dispositions

Every requested category receives one of these values in installation previews and cycle manifests:

| Disposition | Meaning |
|---|---|
| `complete` | Every item reachable through the documented enumerator was consumed through its terminal cursor or other exact terminal condition. |
| `bounded_complete` | The documented source itself has a fixed bound, and every item inside that bound was consumed; the bound is recorded. |
| `incomplete` | The source indicated truncation, an unpageable cap, an unresolved subtree, a failed source, or a strategy that cannot prove exhaustion. |
| `unavailable` | The required tool is absent from the live catalog or connection profile. |
| `plan_required` | Notion reports that the plan or Notion AI entitlement is insufficient. |
| `permission_restricted` | The principal cannot read an object or category. |
| `failed` | A retryable or terminal acquisition error prevented a valid result. |
| `not_requested` | The installation policy intentionally excludes the category. |

Only `complete` and `bounded_complete` can contribute to a success claim. `unavailable`,
`plan_required` and `permission_restricted` are acceptable installation outcomes only when they
are displayed before activation and excluded from the advertised coverage profile.

## Required data and capability matrix

`OAuth` below means the full user-authorized hosted MCP session. `Token` means a workspace-owned
MCP token using Notion's current selectable-tool set.

| # | Required data | MCP acquisition | OAuth | Token | Exact acceptance boundary |
|---:|---|---|---|---|---|
| 1 | Workspace and connected-user identity | OAuth token response, `notion-get-self` | Full | Workspace and bot/user identity | Workspace ID and principal ID match authority; mismatch blocks activation. |
| 2 | Pages, subpages, folders and page content | Sidebar lists, `notion-search`, `notion-fetch`, recursive page/folder/database links | Broad discovery | Seed/search/fetch only | Every seed is fetched; every disclosed child is recursively fetched; all `unknown_block_ids` are resolved or the page is incomplete. |
| 3 | Titles, URLs, icons, covers, last-edited timestamps | `notion-fetch` | Full when fields are present | Full for fetched objects | Preserve exact fields; omitted is `unknown`, not `none`; exclude expiring signed URLs from semantic digests. |
| 4 | Databases, data-source schemas and saved views | `notion-fetch` on database, `collection://` and `view://` references | Full for discovered objects | Full for seeded/discovered objects | Fetch every disclosed data source and view; schema/view identity must be stable and catalog-qualified. |
| 5 | Database rows and properties | `notion-query-data-sources` rows/view modes, row `notion-fetch` | Conditional | Conditional | Maximum 100 rows per rows call and no cursor. Use the qualified exhaustive strategy below; otherwise mark incomplete. |
| 6 | Users, guests, teams and visible permission groups | `notion-get-users`, `notion-get-teams`, `notion-get-groups` | Users/guests/teams; groups capped | Users/guests only | Exhaust user cursors. Groups are incomplete when Notion reports more than 25. Token profile reports teams/groups unavailable. |
| 7 | Comments, discussions, reactions and suggested edits | `notion-get-comments`, `notion-get-suggested-edit` where exposed | Conditional by plan/tool | Comments and pending-suggestion summaries only | Capture all returned discussions and resolution state. Qualify reaction fields from live result. Suggested-edit status must be `included`; otherwise record exact limitation. |
| 8 | Page backlinks and mentions | `notion-list-page-backlinks`; mentions in page Markdown/properties/comments | Partial by design | Tool unavailable; outbound mentions only | Exhaust cursors, but Notion can silently omit inaccessible backlinks; never claim workspace-global backlink completeness. |
| 9 | Version history and change summaries | `notion-view-version`, `notion-get-version-changes` | Plan retention and edit-access dependent | Unavailable | Capture requested retention windows; report earliest provable time and every edit-access failure. It is not a global change cursor. |
| 10 | Meeting notes | `notion-query-meeting-notes`, then `notion-fetch` | Business/Enterprise + Notion AI | Unavailable | Consume every documented query page/result; bind returned notes to ordinary page IDs; preserve transcript/summary availability separately. |
| 11 | File references and temporary download URLs | Stable `notion-file-block://` references, `notion-get-file-download-urls`, optional `include_file_urls` | Full for readable files | Full for readable files | Resolve in batches of at most the live schema limit, download before expiry with bounded safe HTTP, and custody bytes independently. |
| 12 | Favorites, private/shared sidebar pages and recent pages | Four `notion-list-*-pages` tools | Paginated; recent is bounded | Unavailable | Exhaust every `nextCursor`, including empty pages with a cursor. Recent is `bounded_complete` at Notion's top 1,000 and reflects views, not edits. |
| 13 | Notion search results | `notion-search` | Up to 50 per call | Selected search tool | Store result set plus notices. Dropped filters or lack of a cursor makes a search observation complete only for that call, never a workspace inventory. |
| 14 | Connected-source search results | `notion-connector-search`, then `notion-fetch` for supported sources | Business/Enterprise + Notion AI | Dedicated tool unavailable; older selected AI search may mix results | Record searched sources, failures and warnings. Store as `notion_connector_result`, never as a Notion page or native Slack/GitHub item. |
| 15 | Notion Skills and Custom Agent information | `notion-get-enabled-skills`, `notion-download-skill`, `notion-search-agents`, read-only session query/status/event tools | Conditional | Unavailable except convert-page write tool, which Fyralis will not use | Enabled Skills are bounded to 30 with no cursor; label incomplete when the cap may apply. Agent/session lists exhaust cursors. Never spawn, message, stop or mutate. |

The matrix is an implementation target, not an assertion that a Free workspace exposes paid
features. A Free OAuth installation is valid for base connectivity and page-ingestion testing. A
Business or Enterprise test workspace with Notion AI and the relevant capabilities is required to
qualify all plan-dependent categories.

## Discovery algorithm

### OAuth full-discovery cycle

One cycle uses a fixed observation time and performs:

1. **Preflight**
   - refresh OAuth if needed;
   - verify workspace/principal identity;
   - discover all `tools/list` pages;
   - verify the pinned selected-tool profile digest;
   - call `notion-get-tool-access` and initialize all category dispositions.
2. **Enumerated seeds**
   - fully paginate private, shared, favorite and recent page lists;
   - list teamspaces and visible groups;
   - fully paginate users and guests;
   - add configured seed URLs;
   - run bounded, documented search probes per visible teamspace as discovery assistance, not as
     the completeness source.
3. **Fixed-point traversal**
   - deduplicate by canonical Notion object ID;
   - fetch every page, folder, database, data source and saved view;
   - parse Notion-flavored Markdown for `<page>`, `<folder>`, `<database>`, page mentions, database
     mentions, synced-block references and file references;
   - add every newly disclosed Notion object to the queue;
  - retain each disclosed `unknown_block_id` as an unresolved source reference; the qualified
    `notion-fetch` contract accepts pages, databases, data sources and views, not block IDs;
   - stop only when the queue is empty or a recorded terminal limitation prevents expansion.
4. **Per-object expansion**
   - query database rows through the qualified exhaustive strategy;
   - fetch each row page;
   - read comments, backlinks and requested version data;
   - resolve and custody eligible file bytes.
5. **Special surfaces**
   - query meeting notes;
   - run separately authorized connected-source searches;
   - list enabled Skills and Custom Agents/sessions without invoking them.
6. **Closing fence**
   - re-fetch page/database metadata after content acquisition;
   - accept a canonical snapshot only if identity and revision fields are compatible with the
     opening observation;
   - otherwise retry the same object under a new observation identity.
7. **Manifest**
   - emit counts, bounds, unresolved items, tool/catalog digests and category dispositions;
   - advance no checkpoint for an incomplete category.

### Workspace-token discovery cycle

The token cycle starts from `approved_seed_urls`, search results and links found while recursively
fetching those objects. It uses the same fixed-point traversal and per-object expansion for tools
present in the catalog. It explicitly reports sidebar lists, teamspaces, groups, backlinks,
versions, meeting notes, Skills and Agents as `unavailable` under the current vendor tool set.

This is the least-missing token strategy, but it is not equivalent to OAuth discovery. An operator
may expand the seed manifest without changing code or may switch the installation to OAuth.

## Page and folder snapshot rules

- The provider page ID is the canonical page identity after strict canonicalization.
- Store exact title, URL, path, icon, cover, last-edited time, verification and rendered Markdown
  when returned.
- `null` means Notion explicitly says absent; omitted means unknown or not applicable.
- Follow `<page>` and `<folder>` references recursively. A folder is a navigational source record;
  its child pages remain the canonical document objects.
- A truncated response is never complete merely because `unknown_block_ids` is empty. Compare
  `unknown_block_count` with the number of disclosed IDs; any unresolved remainder parks canonical
  promotion.
- MCP Markdown is parsed into a typed Markdown tree with content-derived section anchors. It does
  not populate the existing native block inventory with fabricated block IDs.
- When MCP returns stable block IDs for disclosed subtree roots, keep them as source references,
  not proof that every rendered block has native identity. The 2026-11-03 live catalog has no
  read-only block-fetch tool, so any nonzero unknown-block count makes the page incomplete.
- Opening and closing metadata observations form the snapshot fence. A changed last-edited value
  causes retry rather than combining two revisions.

## Database, view and row completeness

Fetching a database must discover each data source, schema, template and `view://` reference that
Notion returns. Fetch each data source and saved view separately.

`notion-query-data-sources` rows mode currently returns at most 100 rows and a `has_more` flag but
no cursor. Fyralis must not loop the same unchanging call or silently accept the first 100 rows.

The only acceptable exhaustive row strategy is:

1. inspect the live tool schema for supported filters and sorts;
2. select a stable, unique, total-order key exposed by the data source, preferably a Notion
   `unique_id` property;
3. query ascending with `limit: 100`;
4. continue with a strict `key > last_key` filter;
5. reject the strategy if the key is nullable, non-unique, mutable during capture, unsupported by
   the tool schema, or produces an unpageable tie bucket;
6. fetch each returned row page and its properties;
7. repeat the ordered ID inventory and accept it only when the second pass has the same IDs and
   digest; and
8. record `has_more=false`, the ordered row count, both inventory digests and the schema revision in
   the cycle manifest.

If no qualifying key exists, if a filter/sort is dropped, if the second inventory differs, or if
Notion reports `has_more=true` without a safe continuation, the data source is `incomplete`. SQL
`LIMIT/OFFSET`, undocumented cursors and time-window partitioning are not assumed to be exhaustive.
Saved-view mode may be captured as a view result, but it does not replace an all-row inventory.

## Comments, discussions, reactions and suggestions

For each accepted page:

- call `notion-get-comments` and retain page-, block- and inline-discussion location, resolution
  state, authorship, content and any reaction data present in the qualified live shape;
- retain `suggested_edits_status` even when no pending suggestions are returned;
- when the catalog exposes `notion-get-suggested-edit`, read each pending suggestion's diff and
  allowed actions without resolving it;
- never call reaction setters, comment writers/deleters or suggestion create/resolve tools; and
- do not interpret a missing reaction field as zero reactions until the live schema proves that
  field is authoritative.

Workspace-token connections can read comments and pending-suggestion summaries through
`notion-get-comments` when the admin selected it. They cannot select the dedicated read-suggestion
tool under Notion's current workspace-owned allowlist.

## Backlinks and mentions

Backlinks are paginated until `next_cursor` is absent. Each result records backlink type, source
page and the returned block/comment/property location. However, Notion documents that inaccessible
backlinks can be omitted and a list can end early with no cursor. Backlink coverage is therefore
`complete` only relative to readable returned backlinks, never relative to every workspace page.

Outbound page/database mentions found in fetched content, properties and comments remain exact
edges from the captured source. Mentioned targets enter the traversal queue only when they belong
to the bound workspace and the principal can fetch them.

## Version history

For OAuth connections that expose the tools:

- record the requested history interval and the workspace plan's effective retention;
- use `notion-get-version-changes` for actors and change summaries;
- use `notion-view-version` only for times required by the product or to validate a change edge;
- record edit-access failures per object; and
- never use version history as an all-workspace change feed.

Workspace-token connections currently report this category unavailable. The ordinary polling path
still creates Fyralis revisions when the fetched page's semantic content changes.

## Meeting notes

`notion-query-meeting-notes` returns notes associated with the connected user, normally where the
user is an attendee or creator. Each result is fetched as an ordinary Notion page and may also be
tagged as a meeting-note occurrence. Summary, transcript, attendees and recording/file references
are recorded only when the returned content exposes them.

The dedicated service account will see only meeting notes associated with that account. If Alpen
wants organization-wide meeting notes, it must intentionally grant or share them with the service
account; Fyralis will not impersonate other users.

## Files and temporary URLs

Page Markdown uses stable `notion-file-block://` references for uploaded file blocks. Covers,
icons, database file properties and download tools can return signed URLs that expire quickly.

For each stable file reference:

1. retain the stable reference in the page observation;
2. request a fresh URL only when bytes are about to be downloaded;
3. accept only HTTPS;
4. enforce host/redirect policy, response timeout and `max_file_bytes` before and during streaming;
5. hash and custody the bytes independently from the MCP result;
6. bind the digest, media type, file name and source reference to the page snapshot; and
7. exclude the volatile signed URL and expiry from semantic revision digests.

An expired URL is refreshed and retried under the same file observation identity. An external URL
that is not safe or authorized to fetch remains a reference-only item with an explicit disposition.

## Search and connected sources

Notion search results are retained with the exact query, filters, sort, result IDs and `notices`.
A notice that Notion dropped a filter makes the result unsuitable for completeness or exact
filtering claims.

Connected-source results are a separate source kind:

```text
resource_kind: notion_connector_result
resource_id: <connected-source type + stable result ID or canonical URL>
attributes: searched source, title, source URL, warning/status, Notion connection context
```

They are never normalized as `notion:page:*`. Slack or GitHub material reached through Notion is
also not promoted into the native Slack/GitHub canonical ledger by this connector. It is a Notion
connector-search observation and may duplicate information ingested by the dedicated source
connectors. Default policy excludes connected sources until Alpen opts in to named source types.

For supported search results, `notion-fetch` may return the full item. The cycle manifest records
`searchedSources`, per-source timeout/failure status and warnings. Unsupported fetch sources keep
only the search result metadata and highlight.

## Skills and Custom Agents

This ingestion is read-only:

- list enabled Skills with `notion-get-enabled-skills`;
- fetch Skill pages and optionally download Skill archives with `notion-download-skill`;
- list/search visible Custom Agents with `notion-search-agents`;
- list/search existing sessions and read status/events with query, search, status and event tools;
- never convert, upload, enable or disable a Skill; and
- never spawn, message, wait on as a workflow action, or stop an Agent session.

The enabled-Skills list has a documented maximum of 30 and no cursor. It is `bounded_complete` only
when the result proves it is below the cap; at the cap it is `incomplete`. Agent browse/session
operations follow every cursor, including empty pages that still return one. Tool advertisement,
Notion AI entitlement and the “View sessions and interact with agents” capability are separate
gates and are all recorded.

## Raw custody, normalization and replay

Every tool call uses the existing `McpCapturedExchangeV1` and raw custody V3 path. Add only the
smallest Notion-specific contracts needed to interpret the exchange:

- `NotionMcpCallIntentV1`: category, object identity, deterministic arguments and expected result
  shape;
- `NotionMcpCycleManifestV1`: installation generation, observation time, catalog digest, category
  dispositions, counts, bounds and unresolved work;
- `NotionMcpPageSnapshotV1`: opening/closing metadata, Markdown tree, disclosed edges and
  truncation status;
- `NotionMcpDatabaseSnapshotV1`: database/data-source/view schema and row inventory proof; and
- typed records for identity, directory, comments, backlinks, history, meeting notes, search,
  connector results, Skills and Agent information.

Do not add an operational database table in the first executable core. First prove deterministic
capture, replay and completeness manifests from raw custody using provider-free fixtures. Add a
small `connector_runtime.notion_mcp_observations` table only if live replay or operations show that
raw manifests cannot support required scheduling and inspection. That later migration must have a
separate authorization-policy and migration-digest update.

Canonical promotion rules:

- exact page IDs reuse `notion:page:<id>`;
- exact database-row page IDs reuse the existing row document identity;
- MCP Markdown gets MCP-specific section anchors, never fabricated native block IDs;
- comments, history, directory, search and Agent information stay typed source observations until
  a named canonical projection is justified;
- any unsupported result shape, catalog drift, unresolved truncation or incomplete row inventory
  remains in raw custody and does not create misleading Evidence.

Replay must reproduce the same normalized records and digests without calling Notion again.

## Lifecycle and access behavior

- A successful fetch with a newer last-edited time may produce a new canonical revision.
- Absence from search, recent pages, favorites, sidebar lists, backlinks or a partial row query is
  inert; it never creates a deletion.
- `object_not_found` can mean deletion or loss of permission. Without a distinct authoritative
  signal, restrict access and retain the last evidence rather than tombstoning it.
- Workspace or principal mismatch disables the installation before content calls.
- OAuth revocation or token invalidation stops future capture and marks the connection for
  reauthorization; it does not erase historical evidence.
- Removing the dedicated account's access narrows future discoverability. A successful restrictive
  inventory may feed the existing authority-restriction path only after its exact completeness is
  proven.

## Rate limits and retries

Use one installation-wide limiter because Notion shares limits across calls. Start conservatively
below the documented plan rate and adapt only from successful live proof.

- Bound concurrency separately for search, page fetch, database query and file download.
- Respect `structuredContent.error.code == "rate_limited"` and
  `retry_after_seconds`/`rate_limit_reason`.
- Retry the same tool call with the same observation identity and arguments.
- Exponential backoff applies to transient transport and server errors; validation, permission,
  plan and catalog errors are terminal for that call.
- The existing generic MCP client currently presents only a public tool error. Add a narrow error
  classifier that exposes safe codes and retry delay without logging response content or secrets.
- A cycle cannot be complete while a required rate-limited call remains unexecuted.

## Installation experience

### OAuth

1. Admin chooses **Connect Notion with OAuth**.
2. Fyralis shows the required dedicated account and expected Alpen workspace.
3. Browser opens Notion consent; admin signs in as the configured dedicated member and selects Alpen.
4. Fyralis verifies workspace and account identity.
5. Fyralis runs catalog/tool-access discovery and a dry-run inventory preview.
6. Preview shows each of the 15 categories as available, limited, plan-required or unavailable,
   including projected counts and explicit documented caps.
7. Admin chooses whether connected-source search is disabled or enabled for named sources.
8. Admin activates ingestion.

Any wrong account or workspace is rejected before activation; the UI offers **Reconnect as the
dedicated Alpen account**.

### MCP token

1. Admin chooses **Connect with workspace MCP token**.
2. Fyralis explains that this requires Business/Enterprise and cannot currently provide the full
   OAuth discovery surface.
3. A Notion workspace owner creates a token and selects the recommended read tools.
4. The token is pasted into a secret field or supplied as a secret-manager reference.
5. Fyralis calls identity, tool discovery and tool access; it rejects the wrong workspace.
6. Admin supplies approved root/seed URLs.
7. Preview shows reachable content and the categories that will remain unavailable.
8. Admin activates the governed reduced-coverage installation.

The installation screen must never label this profile “full workspace ingestion.”

## Implementation sequence and gates

### NMC-0 — Live catalog qualification

- Connect the dedicated account to a synthetic/approved Alpen test workspace.
- Capture OAuth and workspace-token `tools/list`, `notion-get-self` and
  `notion-get-tool-access` results.
- Record exact tool input schemas, result shapes, error envelopes and catalog digests.
- Produce credential-free fixtures for every available read tool.

Gate: every invoked tool is present in the live catalog or is an explicitly documented callable
legacy tool; all fixtures contain stable identity or are classified observation-only.

### NMC-1 — Authentication and installation authority

- Add OAuth discovery, DCR, PKCE, callback, encrypted token storage and serialized refresh.
- Add workspace-token secret-reference installation.
- Add workspace/principal/catalog preflight and coverage preview.

Gate: wrong workspace and wrong principal fail before content calls; no credential appears in logs,
raw custody, PostgreSQL, Kafka or test snapshots.

### NMC-2 — Identity and broad discovery

- Implement identity, tool-access, sidebar, user/team/group and seed discovery.
- Implement fixed-point traversal and cycle dispositions.

Gate: provider-free fixtures prove cursor exhaustion, empty-page-with-cursor handling,
deduplication, deterministic queue order and honest cap reporting.

### NMC-3 — Pages, folders and metadata

- Implement fetch parsing, Notion Markdown tree, disclosed-edge traversal, opening/closing fence
  and truncation repair.
- Reuse canonical page identity with MCP-specific content anchors.

Gate: nested pages/folders/databases reach a fixed point; unresolved truncation cannot promote a
canonical page; replay is byte- and identity-stable.

### NMC-4 — Databases, data sources, views and rows

- Implement schema/view fetching and the safe ordered row strategy.
- Fetch row pages and properties and reuse existing row identity when equivalent.

Gate: a data source larger than 100 rows proves two identical exhaustive inventories; unsafe or
unpageable data sources are visibly incomplete and create no all-rows claim.

### NMC-5 — Collaboration and history

- Implement comments/discussions/reactions/suggestions, backlinks/mentions and version history.

Gate: plan/capability variants are fixture-covered; inaccessible backlinks and edit-only history
are not counted as complete workspace coverage; no write tool is invoked.

### NMC-6 — Meeting notes and files

- Implement meeting-note discovery and page binding.
- Implement stable file reference extraction, fresh URL acquisition and bounded byte custody.

Gate: expiring URLs never affect semantic revisions; file replay uses custodied bytes; an expired
URL can be refreshed without creating a duplicate file identity.

### NMC-7 — Search, connectors, Skills and Agents

- Implement Notion search observations and notices.
- Add opt-in connected-source result separation.
- Add read-only Skill and Agent information ingestion.

Gate: connected Slack/GitHub data never becomes a Notion page or native Slack/GitHub item; Skills
and Agent sessions are never executed or mutated; all documented caps/cursors are represented.

### NMC-8 — Live qualification and activation

- Run provider-free integration, OAuth Free-plan smoke, paid-feature sandbox and workspace-token
  trials.
- Replay all live credential-free captures offline.
- Compare MCP page/row output with the existing native path on an approved overlap corpus.

Gate: the success criteria below are met and a reviewer approves the coverage manifest before the
worker is enabled for Alpen.

## Explicit success criteria

### Connection and security

- [ ] OAuth completes with PKCE and dynamic discovery; refresh survives access-token expiry and
  rotated refresh tokens.
- [ ] Workspace-token installation works without a browser and uses only a secret reference after
  initial entry.
- [ ] Both profiles reject a workspace ID different from Alpen's configured ID.
- [ ] OAuth rejects any principal other than the configured dedicated account.
- [ ] No access token, refresh token, MCP token, authorization code, verifier or authorization
  header appears in custody, logs, database rows, broker messages or proof output.
- [ ] Catalog drift stops canonical promotion and produces a reviewable failure.

### Discovery and completeness

- [ ] Every category in the 15-item matrix has an explicit cycle disposition.
- [ ] OAuth exhausts all sidebar and directory cursors, including an empty result page that carries
  a continuation cursor.
- [ ] Recursive discovery reaches a fixed point over all disclosed page, folder, database,
  data-source, view and mention targets.
- [ ] Search is never used as the sole proof of workspace completeness.
- [ ] Workspace-token runs clearly report reduced coverage and require approved seeds.
- [ ] Caps for recent pages, groups, enabled Skills and search are retained in the manifest.

### Content and identity

- [ ] Workspace, user, page, database, data-source, view, row, discussion and file identities come
  from exact provider fields or stable Notion references, never titles or display names.
- [ ] Page content, title, URL, icon, cover and last-edited time survive raw capture and replay.
- [ ] A page with changed opening/closing revision metadata is retried and never promoted as one
  mixed snapshot.
- [x] Every disclosed `unknown_block_id` is retained without calling `notion-fetch` on an
  unsupported block target; any unknown-block count marks the page incomplete.
- [ ] MCP Markdown does not fabricate native block IDs.

### Databases

- [ ] Database/data-source schemas and every disclosed saved view are captured.
- [ ] A fixture and live data source with more than 100 rows are exhaustively inventoried twice
  with the same ordered ID digest before acceptance.
- [ ] `has_more=true` without a qualified continuation strategy yields `incomplete`, not success.
- [ ] Every accepted row retains all returned properties and its exact row page ID.

### Collaboration, history and special surfaces

- [ ] Comments and discussions retain location, resolution, author and full returned content.
- [ ] Reaction and suggested-edit coverage reflects the actual live response and status; unavailable
  fields are never reported as empty.
- [ ] Backlink pagination is exhausted while the manifest states that inaccessible backlinks can be
  omitted by Notion.
- [ ] Version capture reports plan retention and per-page edit-access requirements.
- [ ] Meeting notes are linked to their ordinary Notion page identities and plan limitations.
- [ ] Files use stable references and custodied digests; temporary URLs are absent from semantic
  hashes.
- [ ] Connected-source results are source-separated and opt-in.
- [ ] Skills/Agents ingestion invokes read-only tools only and reports list caps/cursors.

### Replay, lifecycle and operation

- [ ] Replaying credential-free raw captures produces identical normalized IDs and digests without
  contacting Notion.
- [ ] Exact retries reuse the same raw custody identity; different bytes under one identity fail.
- [ ] Absence from a partial enumerator does not create a tombstone.
- [ ] Rate-limit retries honor Notion's delay and reuse the original observation identity.
- [ ] Provider-free unit and integration suites pass, followed by live OAuth and token proof bundles.
- [ ] Native Notion ingestion remains available until separately approved parity and retirement
  gates are met.

### What “all 15” means at acceptance

There are two distinct acceptance levels:

1. **Base OAuth acceptance on Free:** proves connection, identity, pages/content/metadata,
   discoverable databases/views, users, files, sidebar lists and Notion search to the limits of the
   live Free-plan catalog. Paid categories may correctly report `plan_required`.
2. **Full capability acceptance:** uses an approved Business or Enterprise workspace with Notion AI,
   relevant content and tool capabilities. Each requested category must be exercised and must
   produce `complete`, `bounded_complete`, or the documented intrinsic limitation stated in this
   plan. A missing paid test environment cannot be relabeled as success.

The workspace-token profile has its own success condition: every selected tool works, seeded
content is traversed completely, and unsupported categories are reported accurately. It does not
pass the full-capability all-15 gate under Notion's current tool restrictions.

## Test and proof inventory

Provider-free tests must cover:

- OAuth discovery/callback/refresh/rotation/reauthorization;
- workspace token and identity mismatch;
- paginated `tools/list` and catalog drift;
- all sidebar/user/backlink/Agent cursor shapes, including empty pages with cursors;
- search notices and dropped filters;
- page nesting, folders, mentions, truncation and snapshot fences;
- database/view schemas and safe/unsafe row continuation;
- comments, suggestions, reactions and plan variants;
- version retention/edit-access errors;
- meeting-note plan variants;
- file URL expiry, redirects, size bounds and byte replay;
- connector-source separation;
- Skill caps and Agent capability gates;
- rate-limit structured errors and exact retries; and
- offline replay to existing Notion canonical identities.

Live proof bundles must contain no credential and should include:

- workspace/principal IDs and redacted email confirmation;
- server/protocol/catalog digest;
- selected tool names and `notion-get-tool-access` dispositions;
- cycle manifest with per-category counts and limits;
- raw object/broker receipts;
- replay digests; and
- native-versus-MCP comparison for the approved overlap corpus.

## Significant-change lifecycle accounting

### Added by the planned implementation

- Notion MCP installation authority, OAuth issuer and workspace-token setup;
- source-specific call planning, discovery, parsing, completeness manifests and replay;
- MCP-specific page/database snapshots and typed auxiliary records;
- provider-free fixtures/tests, live proof runner and installation documentation.

### Modified

- the generic MCP client only as needed to expose safe structured error codes and retry delays;
- Notion composition/onboarding to offer the two MCP profiles;
- the existing Notion adapter only where exact MCP identities can reuse canonical page/row
  contracts without weakening native invariants;
- configuration examples and operational documentation.

### Superseded

- For an activated OAuth MCP installation, mandatory manual page/data-source selection is
  superseded by full-discovery policy. It remains available to native and governed token profiles.

### Retired or deleted

- Nothing in the first implementation.

### Deliberately preserved

- Existing native Notion OAuth/API acquisition and discovery;
- native block, property and attachment inventories;
- raw custody V3 and `fyralis.v1.raw.notion`;
- canonical Notion page/row identity and Evidence revision history;
- access restrictions, historical migrations, failed-run bundles and receipts;
- Slack and GitHub native/MCP connectors as the authoritative paths for those source types.

### Schemas and migrations

- No migration is authorized for the smallest executable MCP core.
- If an operational observation table proves necessary after live replay, add a new append-only
  migration; never edit historical migrations.
- No canonical Evidence schema change is planned for page/row reuse.
- New canonical projections for comments, directory, backlinks, meetings, Skills or Agents require
  a separate named value gate; until then they remain raw/typed source observations.

### Cleanup and retirement gates

- Remove no native Notion path until MCP proves exact parity for stable identities, full content,
  database rows/properties, file bytes, lifecycle/access changes and every currently consumed native
  field on an approved corpus.
- MCP Markdown alone cannot satisfy the native block-topology parity gate.
- Any temporary catalog-specific result parser is owned by the Notion connector and may be removed
  only after a newly captured catalog/result shape passes fixtures, live qualification and offline
  replay.
- Enterprise-managed authorization remains unimplemented until Alpen adopts the required
  Enterprise/SAML setup and explicitly requests it.

## Official references

- [Connect to Notion MCP](https://developers.notion.com/guides/mcp/get-started-with-mcp)
- [Build an MCP client for Notion](https://developers.notion.com/guides/mcp/build-mcp-client)
- [Supported tools and workspace-owned allowlist](https://developers.notion.com/guides/mcp/tools-faqs)
- [Search, fetch, sidebar, backlinks and meeting notes](https://developers.notion.com/guides/mcp/tools-search-reference)
- [Databases, data sources, views and row-query limits](https://developers.notion.com/guides/mcp/tools-databases-reference)
- [Comments, suggested edits and version history](https://developers.notion.com/guides/mcp/tools-comments-reference)
- [Skills and Custom Agent tools](https://developers.notion.com/guides/mcp/tools-skills-agents-reference)
- [Notion MCP rate limits](https://developers.notion.com/guides/mcp/rate-limits)
- [Notion MCP permissions and connected-source behavior](https://www.notion.com/help/notion-mcp)
