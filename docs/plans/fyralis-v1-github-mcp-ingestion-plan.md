# Fyralis V1 GitHub MCP ingestion implementation plan

- Date: 2026-11-03
- Status: provider-free implementation and disposable PostgreSQL proof complete on
  `feature/mcp-github-ingestion`; official live catalog qualification, shadow comparison, cutover,
  soak and native-producer cleanup require the selected-repository credentials and owner gates.
- Target: replace native GitHub REST data acquisition with the stock official GitHub MCP server
  while preserving the existing GitHub Evidence, custody, code-index, PR-overlay, access and
  retrieval product.
- Governing MCP plan: [fyralis-v1-mcp-ingestion-pipeline.md](fyralis-v1-mcp-ingestion-pipeline.md)
- Existing GitHub product contract:
  [fyralis-v1-github-ingestion-and-code-graph-plan.md](fyralis-v1-github-ingestion-and-code-graph-plan.md)
- Official server references:
  [GitHub MCP Server](https://github.com/github/github-mcp-server),
  [server configuration](https://github.com/github/github-mcp-server/blob/main/docs/server-configuration.md),
  and [remote server](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md).

## 1. Objective

Implement GitHub ingestion through the reusable Fyralis MCP transport and raw-custody core without
removing a substantive GitHub product capability.

The change is a producer replacement. It may version GitHub source identity, normalization and
PR-context contracts where stock MCP does not expose native REST database IDs, but it must preserve
the downstream product:

- authorized repository-scoped issues, pull requests, comments and reviews become canonical
  Evidence;
- initial history and incremental polling converge without inferring deletion from absence;
- raw MCP calls are durably custodied before cursor progress;
- exact default-commit source trees become immutable code snapshots;
- code remains stored as versioned files, chunks, symbols, edges, optional references and
  embeddings;
- open same-repository pull requests receive exact base/head overlays;
- access narrowing, source disablement and installation-generation changes fail closed; and
- existing code selection, retrieval, grounding, readiness and Think behavior remains unchanged.

MCP is the transport, not the source model. The raw topic remains fyralis.v1.raw.github, the source
type remains github, and GitHub-specific code continues to own identity, completeness,
normalization and lifecycle meaning.

## 2. Definition of full MCP

After cutover, Fyralis must make no GitHub content/data REST calls itself. All repository metadata,
work items, conversations, reviews, trees, files and pull-request context are read through stock
GitHub MCP tools.

Two narrowly scoped native boundaries remain because they are not content ingestion:

1. the existing GitHub App JWT and selected-repository installation-token exchange may mint the
   credential used by the stock MCP server; and
2. the existing webhook verifier may remain as an optional authenticated wake-up input, but its
   payload never becomes canonical source truth.

The official GitHub MCP server may internally call GitHub APIs. Fyralis must not fork or patch that
server. Server deficiencies are handled through source-specific orchestration, multiple MCP calls,
versioned Fyralis contracts or explicit parity exceptions, not a private MCP-server implementation.

## 3. Non-goals

This implementation does not add:

- GitHub write operations;
- organization-wide or all-future-repository ingestion;
- deletion inferred from polling absence;
- arbitrary branch indexing;
- fork-head PR overlays;
- timeline, Actions, checks, deployments, releases, members or teams as canonical Evidence;
- a graph database;
- a second Evidence writer, code store or retrieval path;
- code as independent canonical Evidence or State authority;
- universal SCIP or language-server coverage; or
- production activation before provider, recovery, scale and operator gates pass.

Those are not features of the current implemented GitHub path and are not prerequisites for this
replacement.

## 4. Current implementation baseline

The implementation starts from these proven components:

| Component | Current role | Treatment |
| --- | --- | --- |
| connectors/mcp | Streamable HTTP initialization, exhaustive tool discovery, allowlisted call, catalog pinning and raw custody V2 | Reuse unchanged unless a proved GitHub requirement needs a minimal generic extension |
| GitHub App auth | Mint selected-repository, read-only installation tokens | Preserve as MCP-server credential bootstrap |
| native GitHub acquisition client | REST repository discovery, paging, work hydration, branch/tree inspection and PR detail/files | Supersede for runtime data acquisition after parity cutover |
| governed acquisition state | Installation/resource leases, cursor-last custody, restart and fair scheduling | Reuse |
| GitHub normalizer and trusted adapter | GitHub semantics to normalized envelopes and Evidence | Version at the source boundary; preserve canonical output behavior |
| raw S3/Kafka custody V2 | Immutable transport lineage | Reuse |
| Evidence/Object/grounding/readiness | Canonical work history and authorization | Preserve |
| code snapshot custody | Immutable generation-bound archive and private verified materialization | Reuse |
| code-index service and tables | Files, analyses, chunks, symbols, edges, references, embeddings and repository heads | Preserve |
| PR overlay registry and effective view | Exact open-PR base/head selection and retrieval | Preserve; version only the upstream PR-context contract |
| webhook verifier | HMAC/authority validation and bounded process-local qualification guard | Preserve as optional wake-up boundary; do not claim durable delivery |

Current code, migrations and tests are the authoritative baseline. The older GitHub plan contains
historical aspirations that were not implemented; only executable current behavior is a parity
requirement.

## 5. Architecture decision

### 5.1 Server deployment

The first implementation uses an unmodified, pinned official github/github-mcp-server release as a
per-installation sidecar in the same trust boundary as the Fyralis acquisition worker.

The sidecar must:

- run in HTTP/Streamable HTTP mode so it uses the existing MCP core;
- bind only to loopback or a private same-pod address;
- run with the official read-only mode enabled;
- expose only an explicit minimal tool allowlist;
- run without insiders/experimental features;
- receive one short-lived selected-repository GitHub App installation token;
- have no database, Kafka, object-store or model credential;
- have its release image/binary digest pinned; and
- be restarted on token rotation rather than retaining an expired or broadened token.

The remote GitHub MCP service is not the first target because Fyralis must preserve the existing
selected-repository installation-token ceiling and pin the executable server version. A later
remote-server option requires separate credential, catalog, authority and operational parity.

### 5.2 Credential flow

~~~text
GitHub App private-key reference
        |
        v
existing bounded installation-token mint
        |
        +-- verifies selected repository IDs and exact read permissions
        |
        v
pinned stock GitHub MCP sidecar (read-only, minimal tools)
        |
        v
Fyralis Streamable HTTP MCP client
~~~

The installation token is passed only to the sidecar process environment or secret mount. It is
not placed in McpCapturedExchangeV1, configuration JSON, PostgreSQL, Kafka, S3 receipts, logs or
public errors. The Fyralis-to-sidecar endpoint is private; if a bearer is used for that hop, it is a
distinct MCP transport credential, not the GitHub installation token.

### 5.3 End-to-end flow

~~~text
GitHub authority + selected repositories + pinned MCP server/catalog
        |
        v
governed resource scheduler and source-specific call planner
        |
        v
generic MCP initialize -> complete tools/list -> approved tools/call
        |
        v
mcp-captured-exchange-v1 -> raw S3/Kafka custody V2
        |
        +---------------- Work lane ----------------+
        |                                            |
        v                                            |
strict GitHub MCP DTO qualification                  |
        v                                            |
GitHub MCP normalized resource page                  |
        v                                            |
versioned GitHub normalizer -> trusted adapter       |
        v                                            |
existing Evidence/Object/access/readiness ----------+
        |
        +---------------- Code lane ----------------+
                                                     |
repository + commit + tree + exact file MCP calls    |
        v                                            |
complete commit-pinned workspace                     |
        v                                            |
existing immutable code custody                      |
        v                                            |
existing structured code graph and PR overlays -----+
        |
        v
existing exact-snapshot retrieval and Think context
~~~

## 6. Authority model

Add a GitHub-specific MCP authority that correlates, rather than replaces, the existing GitHub and
generic MCP authorities.

The contract must include:

~~~text
tenant_id
source_instance_id
connector_installation_id
installation_generation
provider_installation_id
provider_account_id and account type
selected repositories: provider ID + expected owner + expected name
enabled GitHub capabilities
approved closed-history days
MCP server URL
MCP server artifact/release digest
MCP credential reference
exact allowed tool names
expected complete tool-catalog digest
tool-binding contract version/digest
normalizer and identity-policy versions
enabled flag
~~~

Rules:

- selected repositories are explicit and sorted;
- no tool result may add a repository to authority;
- owner/name are mutable routing coordinates and must be verified against the configured stable
  repository ID whenever the qualified repository DTO exposes it;
- every call plan is built from trusted authority, never model output or a preceding untrusted
  response;
- every cursor advance, normalization and code build rechecks the current authority; and
- any authority, catalog, server, tool-binding or generation change fences current work.

Stock MCP has no equivalent of native /installation/repositories. Therefore the configured
selected-repository set becomes the ingestion inventory. Each selected repository must pass an
individual metadata read before its resources are enabled. Fyralis will no longer claim that it
proved the installation's complete provider-selected set; it will prove that every configured
member is currently readable and matches its expected identity. This is an explicit transport
parity exception, not a hidden equivalence claim.

## 7. Tool qualification and binding

### 7.1 Stable logical operations

Official tool names and shapes may change. Implementation must introduce GitHubMcpToolBindingsV1,
analogous to Slack's bindings, which maps stable Fyralis logical operations to the exact discovered
tool, method and argument names qualified for one catalog.

Logical operations required by V1:

~~~text
repository_metadata
repository_commit
repository_tree
repository_file
issue_list
issue_get
issue_comments
pull_list
pull_get
pull_comments
pull_reviews
pull_review_comments
pull_files
~~~

One official MCP tool may implement several operations through a method argument. Bindings include
the fixed method and static arguments. Dynamic arguments are restricted to trusted repository
coordinates, state, parent number, exact ref/SHA, page/cursor, page size and approved time boundary.

### 7.2 Qualification procedure

Before a catalog can normalize data:

1. start the pinned official server in read-only/minimal-tool mode;
2. initialize using the pinned supported MCP protocol;
3. exhaust every tools/list page;
4. verify only expected tools are present and all are read-only;
5. retain every input/output schema and annotation in the catalog digest;
6. exercise each logical operation against a synthetic repository containing pagination, edits,
   comments, reviews, renames, deletions and code fixtures;
7. capture exact structured and rendered result variants;
8. prove the parser accepts only the qualified shape and rejects drift;
9. freeze the catalog digest, binding digest, server identity/version and sanitized fixtures; and
10. require a new qualification when any of those values changes.

Structured content is preferred. Catalog-bound JSON text may be parsed only when it is deterministic
machine-readable output with an exact shape. LLM extraction and generic prose scraping are
forbidden.

### 7.3 Minimum field gates

| Logical result | Required fields or proved replacement |
| --- | --- |
| repository | stable repository ID, owner/name, default branch, private/archive state |
| issue | repository coordinate, number, title/body, state, labels, created/updated, author locator |
| issue comment | stable comment identity, parent number, body, created/updated, author locator |
| pull request | repository coordinate, number, title/body, state, created/updated, author, base/head refs and SHAs for overlay use |
| review | stable review identity, parent PR, state, commit SHA, body, submitted/updated, reviewer locator |
| review comment | stable identity, parent PR, path/line where present, body, created/updated, author locator |
| changed file | path, status, additions/deletions/changes, previous path for rename |
| commit/tree | exact 40-character commit/tree/blob SHA and entry path/type |
| file | exact bytes or unambiguous base64/embedded resource bytes bound to path and ref |

If a result lacks a field required for a product, the observation is retained as unsupported_shape;
it must not create Evidence, advance a complete snapshot, or publish a code generation.

## 8. Source identities and migration

### 8.1 New identity policy

Stock MCP compact issue and PR DTOs do not reliably expose the REST database IDs used by the native
path. Introduce github-mcp-identity-v2:

~~~text
repository:       repository/{provider_repository_id}
issue:            issue-v2/{provider_repository_id}/{number}
pull request:     pull-request-v2/{provider_repository_id}/{number}
issue comment:    issue-comment/{stable_provider_comment_id}
review:           pull-review/{stable_provider_review_id}
review comment:   pull-review-comment/{stable_provider_comment_id}
~~~

For comment/review types, a provider-stable ID or node ID is mandatory. Content hashes, array
positions, timestamps and URLs are not acceptable mutable identity substitutes.

Actor identity uses this precedence:

1. immutable numeric or node identity exposed by the qualified result;
2. a catalog-qualified immutable actor locator exposed by the server; or
3. a source-scoped normalized login locator, explicitly marked login-based.

Login-based actors never merge automatically across logins or sources. If the stock result does not
expose immutable actor identity, rename continuity is a documented parity exception. Existing
name/email-based merging remains forbidden.

### 8.2 Permanent aliasing, no Evidence rewrite

Add connector_runtime.github_source_identity_aliases with an immutable unique mapping from:

~~~text
(tenant, source instance, old source item key)
    -> (identity version, new logical identity, canonical source item key, proof digest)
~~~

Populate aliases before cutover:

- issues and PRs map from stored repository claim plus github_number;
- comments and reviews map through the stable provider ID when retained by MCP;
- actor aliases may be derived only from exact historical raw custody or an exact MCP immutable
  identifier; display-name matching is prohibited.

The resolver returns the historical canonical source item key for an aliased item so a native item
observed through MCP advances the existing Evidence biography instead of creating a duplicate. New
items without a historical alias use their V2 key. Historical Evidence, migrations, receipts,
source locators and raw bytes are never rewritten.

The migration reports:

- mapped native current heads;
- items intentionally unmapped because MCP cannot prove the identity;
- collisions and conflicts, which fail cutover;
- actor aliases by proof class; and
- the exact source and alias-table digests used by the cutover.

## 9. Governed acquisition resources

Reuse connector_runtime.ingestion_installations, ingestion_resources and raw_capture_attempts. Add
source-specific planning and parsing rather than a second scheduler.

Per selected repository, register deterministic resources such as:

~~~text
repository/{id}/metadata/none
repository/{id}/issues/open
repository/{id}/issues/closed/{range}
repository/{id}/pulls/open
repository/{id}/pulls/closed/{range}
repository/{id}/issue-comments/{issue-number}
repository/{id}/pull-comments/{pull-number}
repository/{id}/pull-reviews/{pull-number}
repository/{id}/pull-review-comments/{pull-number}
repository/{id}/default-code/{commit-sha}
repository/{id}/pull-code/{pull-number}/{head-sha}
~~~

Do not use GitHub code or issue search as an authoritative inventory. Search may be used only as an
optional discovery accelerator whose candidates are hydrated and whose absence has no lifecycle
meaning.

### 9.1 Initial work acquisition

For each repository:

1. verify repository metadata;
2. list every open issue and every open PR without a time cutoff;
3. list closed issues and PRs within the authority-approved history window;
4. register parent-scoped conversation/review resources before the parent cursor advances;
5. exhaust comments, submitted reviews and inline review comments for every selected parent; and
6. seal a cycle only after all required resources reach a proved terminal page.

Because MCP splits issues and PRs, the normalizer restores the same downstream distinction and
repository relationship currently derived from native /issues.

### 9.2 Incremental work acquisition

Every refresh must:

- record one capture_started_at boundary;
- reread every open issue and PR;
- acquire closed items updated since the prior capture-start boundary when the qualified tool
  supports that filter;
- otherwise scan a deterministic updated-descending closed sequence until the boundary is crossed;
- if neither behavior can be proven, perform a bounded complete approved-history scan;
- hydrate newly discovered or changed parent threads;
- preserve an overlap window and deduplicate exact revisions; and
- advance the next boundary only after complete raw custody and normalization.

Search-index output alone cannot establish the closed-item delta. A tool/catalog without a
provable incremental or bounded full-scan strategy is not qualified for cutover.

### 9.3 Cursor form

Store a canonical JSON cursor containing only trusted scheduling state:

~~~json
{
  "schema_version": "github-mcp-cursor-v1",
  "page": 2,
  "opaque_after": null,
  "capture_started_at": "...",
  "range_start": "...",
  "catalog_digest": "...",
  "binding_digest": "..."
}
~~~

An exact retry reuses the same call arguments, observation time and capture ID. A changed catalog,
binding, authority or range starts a new fenced cycle rather than reinterpreting an old cursor.

## 10. Multi-call completeness

The generic MCP core proves one logical tool call. GitHub adds source-level snapshot manifests.

Add operational tables/contracts for:

- github_mcp_observations: one row per custodied call, with catalog/exchange/raw-object digests,
  resource/cursor identity and normalization status;
- github_mcp_cycles: one initial/incremental/default-code/open-PR cycle bound to authority, catalog,
  bindings, capture start and selected repository set; and
- github_mcp_cycle_resources: required resource membership, terminal status, page count, item count
  and result digest.

A cycle is complete only when:

- every configured repository passed metadata verification;
- every required resource has a terminal result;
- every page/result is present in raw custody;
- every child resource discovered by a parent is registered and complete;
- there are no unsupported shapes, conflicts, bound failures or unnormalized observations;
- the authority/catalog/binding digests still match; and
- the cycle manifest digest recomputes exactly.

Only a complete all-repository open-PR cycle may retire an overlay. Incomplete cycles are retained
for diagnosis but have no restrictive lifecycle effect.

## 11. Raw custody and normalization boundary

Every call uses capture_mcp_tool_call_v1 and enters fyralis.v1.raw.github with
ingress_kind=mcp_tool_call.

Custody retains:

- negotiated protocol version and server identity;
- complete discovered tool-catalog digest and invoked tool definition;
- exact source resource identity;
- exact arguments;
- complete bounded logical MCP result;
- observation time; and
- installation authority coordinates.

The GitHub MCP parser runs only after raw custody. It converts a qualified MCP exchange into a
strict provider-neutral GitHub page contract consumed by the versioned GitHub normalizer. It must
not perform network or database reads.

The parser rejects:

- wrong server/catalog/tool/method;
- missing or multiple ambiguous result collections;
- unknown DTO variants;
- repository/parent/ref escape;
- malformed IDs, numbers, timestamps, paths or SHAs;
- duplicate identities with different content;
- nonterminal/truncated pages represented as complete;
- tool error/status content; and
- result content outside configured byte/item bounds.

Raw REST bytes and response headers are unavailable through stock MCP. The replacement custody
claim is therefore the exact logical MCP exchange, not the hidden REST response. ETags, REST Link
headers and exact rate-limit headers are retired as ingestion inputs. Server/tool errors and
backoff remain bounded operational facts but do not become source semantics.

## 12. Normalized work and Evidence

Introduce a new governed normalizer input version for MCP pages while keeping the normalized
envelope and trusted adapter boundary.

The resulting Evidence preserves:

- issue and PR title, body, state, labels, number, repository and authorship;
- issue/PR conversation comments;
- submitted review body, disposition and commit SHA;
- inline review comment body and available path/line context;
- normalized UTC timestamps and total-order revision behavior;
- primary Repository claims and accepted access assertions;
- exact raw lineage to the MCP exchange;
- deterministic Unicode, label and attribute normalization;
- authored content separated from provider lifecycle/disposition facts;
- idempotent same-revision replay and conflict on different semantics; and
- no deletion or tombstone from absence.

Existing native signal types remain unless identity versioning requires a specifically named new
producer version. Downstream Evidence kind, access, grounding, route and Think contracts must not
fork by transport.

## 13. Lifecycle semantics

MCP polling is authoritative for current snapshots but cannot establish every deletion cause.

| Observation | Required behavior |
| --- | --- |
| item returned with newer updated_at | append the new snapshot revision |
| item returned closed/reopened | append provider lifecycle revision |
| item absent from a complete poll | retain Evidence; do not infer deletion |
| tool reports not found/forbidden | ambiguous access-or-existence failure; stop affected progress |
| repository removed from configured authority | immediately hide current work/code through authority; preserve history |
| source disabled/generation changed | stop calls, normalization, cursor progress and retrieval |
| complete open-PR cycle excludes a prior PR | retire its optional code overlay only; do not create deletion Evidence |
| exact provider deletion fact becomes available later | require a separate versioned lifecycle contract and acceptance gate |

## 14. Repository code acquisition through MCP

Code parity is mandatory. Search snippets are never a source snapshot.

### 14.1 Default snapshot algorithm

For each selected repository:

1. read repository metadata and resolve the exact default branch;
2. resolve its exact 40-character commit SHA;
3. derive the commit's root tree SHA from the complete Git tree object encoding because stock
   v2.0.2 echoes the requested commit SHA in the root tree result;
4. enumerate the tree by exact tree SHA;
5. prefer nonrecursive subtree walking when required to avoid recursive-tree truncation;
6. record every path, type and object SHA in deterministic byte order;
7. reject duplicate, unsafe, unsupported or ambiguous entries;
8. materialize every regular file needed by the existing complete-inventory code policy;
9. read files below one MiB with `get_file_contents` and files at or above one MiB with the
   official exact-commit repository resource, never a moving branch name or arbitrary URL;
10. decode only an exact structured/base64/embedded tool result or exact MCP resource result;
11. compute the Git blob object SHA from returned bytes and compare it to the tree entry where
    available;
12. compute the existing SHA-256 blob and workspace digests;
13. stage one private workspace containing no .git directory or symlink;
14. recheck authority and tree/file digests; and
15. pass the workspace into the existing GitHubCodeSnapshotCustodyV1.

Every selected file must be present. If MCP returns only a download link, a truncated preview or an
unqualified text rendering, the snapshot is incomplete. The implementation must not follow an
arbitrary download URL outside the MCP custody boundary. The official repository resource is an
MCP `resources/read` operation, is retained as its own raw exchange and is not such a URL fallback.

Excluded files remain in code_generation_files with their current reason. A selected file that
cannot be read is a failed snapshot, not an exclusion invented after acquisition.

### 14.2 Source receipt

Add an MCP code-source receipt bound to:

~~~text
installation generation
repository ID
commit SHA and root tree SHA
catalog and binding digests
complete tree-manifest digest
selected/excluded file counts
selected-file bytes/digest manifest
all contributing MCP exchange digests/raw object keys
workspace tree digest
cycle manifest digest
~~~

The existing custody archive, object key, digest verification, private read-only materialization
and CodeIndexGenerationIdentityV1 remain unchanged.

## 15. Structured code storage and graph construction

The MCP path feeds the existing code product, not a simplified MCP code table.

| Structure | Required invariant |
| --- | --- |
| code_index_generations | exact authority/commit/policy identity, graph digest, receipt and immutable status lifecycle |
| code_repository_heads | one current visible default generation per tenant/source/repository |
| code_generation_files | complete selected/excluded file inventory with digest, language, bytes and reason |
| code_blob_analyses | reusable analysis only for exact blob/path/analyzer-policy identity |
| code_chunks | generation/path/structural path/line span/digest/source text |
| code_symbols | generation/language/qualified name/kind/path/span |
| code_edges | typed source/relationship/target or unresolved locator with authority and producer |
| code_references | exact qualified SCIP occurrence when that optional capability is selected |
| code_embedding_cache | model-and-input-digest-bound reusable vectors |
| code_chunk_embeddings | exact-generation chunk vectors |
| code_pull_overlays | immutable active/retired binding from PR to exact base/head generations |

Generation identity continues to include tenant, source, installation generation, repository ID,
commit SHA, branch role, selection/parser/chunk/dependency policies, optional SCIP and embedding
identity, and graph schema version.

MCP transport/server/catalog identity belongs in the upstream source receipt, not code generation
identity, unless it changes selected source bytes or graph semantics. Rebuilding identical source
bytes under the same graph policies must converge on the same generation and graph digest.

The existing build receipt still accounts for total/selected/excluded/parsed/failed files,
reused/new analyses, chunks, symbols, edges, optional references/dependencies/embeddings and error
digests. Incomplete required coverage cannot become current.

## 16. Pull-request code overlays

### 16.1 Version the upstream context

Stock MCP does not reliably expose the native PR database ID, numeric base/head repository IDs,
merged commit SHA or changed-file blob SHA. Introduce GitHubMcpPullCodeContextV2 keyed by the stable
ingestion identity (target_repository_id, pull_number).

For the currently supported open same-repository overlay, it contains:

- installation generation and target repository ID;
- pull number and provider update/revision coordinate;
- base and head refs and exact SHAs;
- exact same-target-repository proof;
- changed-file count and complete page coverage;
- path, previous path, status and additions/deletions/change counts; and
- base/head blob SHAs derived from exact commit trees when the compact changed-file DTO omits them.

The open-overlay product does not depend on merged_commit_sha; merged/closed PRs are ineligible for
new overlay activation. Historical V1 native receipts remain valid and retained.

### 16.2 Overlay algorithm

1. acquire and custody PR detail and every changed-file page;
2. verify PR Evidence is current and provider lifecycle is open;
3. verify base commit equals the current default code generation;
4. verify the head repository is the same selected repository;
5. enumerate exact base and head trees through MCP;
6. derive omitted blob identities from those trees;
7. materialize separate exact base/head workspaces through MCP file reads;
8. stage only changed, nonremoved head paths for graph construction;
9. retain previous rename paths and removed paths in the overlay manifest;
10. build a READY head generation without promoting it as default;
11. register it through the existing overlay registry; and
12. recheck authority, lifecycle, base/head identity and source digests before activation.

Existing effective-view behavior remains: changed head paths win, unchanged paths fall back to the
base generation, removed/renamed-away paths disappear, and structural expansion stays on the
selected side.

## 17. Webhook treatment

Keep the current verifier during migration because it is an existing security-tested boundary.
Verified events may mark exact repository resources immediately eligible, but they must not:

- bypass MCP hydration;
- supply canonical resource identity/content;
- advance a cursor;
- establish deletion; or
- activate/retire an overlay by themselves.

Polling remains authoritative. The current process-local delivery guard is not upgraded or claimed
as durable production replay by this implementation. Retiring webhooks later requires a separate
explicit decision and consumer audit.

## 18. Failure and retry behavior

| Failure | Required behavior |
| --- | --- |
| disabled/stale authority | fail before MCP call or next cursor transition |
| selected repository mismatch | reject resource and cycle |
| server binary/catalog/binding drift | fail before normalization; require requalification |
| write tool visible/callable | qualification failure; do not start ingestion |
| tool error or ambiguous shape | retain rejected observation; no cursor advance |
| oversized result/call/page/resource bound | incomplete cycle; no silent truncation |
| crash before raw custody | retry same call plan |
| crash after custody | replay raw object without provider refetch, then advance once |
| same capture ID/different exchange | integrity conflict and quarantine |
| duplicate item/same revision/same semantics | idempotent convergence |
| duplicate item/same revision/different semantics | conflict and quarantine |
| token expiry | restart sidecar with newly verified token; reuse unfinished cursor/call identity |
| rate/backoff condition hidden by MCP | bounded retry at worker level; never infer provider state |
| code tree/file mismatch | fail snapshot; keep current graph |
| graph build failure | keep previous current generation; retain failed/staged receipt as appropriate |
| incomplete all-open cycle | do not retire overlays |

## 19. Persistence changes

Expected forward migrations:

1. connector_runtime.github_mcp_observations for one immutable call/custody/normalization record;
2. connector_runtime.github_mcp_cycles and cycle-resource membership for multi-call completeness;
3. connector_runtime.github_source_identity_aliases for permanent native-to-MCP identity
   compatibility; and
4. only if required by the V2 PR context, an additive overlay-context receipt table or columns.

No migration should rewrite or delete:

- evidence.items or evidence.source_items history;
- existing GitHub raw custody;
- native pull-context receipts;
- code generations, files, chunks, symbols, edges, references or embeddings;
- overlay history; or
- historical migrations and qualification artifacts.

The migration manifest and database-access policy digests are updated only in the boundary that
introduces each table.

## 20. Package changes

Expected additions under src/fyralis/connectors/github/:

~~~text
mcp_types.py          authority, bindings, cursors, cycles, DTO and receipts
mcp_planning.py       deterministic logical-operation call plans
mcp_qualification.py strict catalog-bound result parsing
mcp_acquisition.py    governed source client/worker adapter and child registration
mcp_identity.py       V2 identities and permanent alias resolution
mcp_code.py           exact tree/file workspace and source-receipt composition
~~~

Expected modifications:

- connectors/github/governed.py: accept a source client that returns MCP-custodied pages without
  duplicating the generic scheduler;
- connectors/github/normalizer.py: accept qualified MCP input and identity aliases;
- ingestion/github.py: accept the versioned identity policy while preserving trusted Evidence;
- GitHub application composition: launch/monitor the sidecar and select native, shadow or MCP
  producer mode during migration;
- PR-context composition: consume V1 native or V2 MCP receipts during the compatibility window;
- migration manifest/access policy, deployment configuration, CLI and operator documentation; and
- tests/fixtures/proof commands.

Forbidden changes:

- GitHub DTO parsing in the generic MCP core;
- a direct GitHub REST fallback hidden inside MCP planning;
- a second raw topic, Evidence writer, graph store or repository-head table;
- LLM-based parsing of MCP output;
- provider data choosing tenant/authority/tool names; and
- indefinite native/MCP dual production.

## 21. Replacement and cleanup lifecycle

### Added

- GitHub MCP authority, catalog binding and strict parsers;
- source-specific call planning, cursors and completeness manifests;
- MCP observation/cycle storage;
- V2 source identity plus alias resolver;
- MCP exact-code workspace/source receipt;
- V2 PR code context;
- provider-free and live qualification fixtures, tests, receipts and runbooks.

### Modified

- governed GitHub acquisition composition;
- GitHub normalization/identity boundary;
- code snapshot producer and PR-context producer;
- deployment/process composition for the stock sidecar;
- migrations/access-policy digests and operator commands;
- active GitHub tests and documentation.

### Superseded after cutover

- native GitHub REST work-resource acquisition;
- native repository discovery as the runtime selected-repository inventory;
- native default-branch/tree/file acquisition;
- native PR detail/file acquisition;
- REST response headers/rate/ETag/Link data as ingestion inputs.

### Retired and deleted at the cleanup gate

- native runtime composition and configuration flags;
- dead native acquisition clients used by no qualification or replay tool;
- temporary dual-read comparison and alias backfill commands;
- compatibility consumers that read both current producer contracts after all active callers move
  to the final version.

### Deliberately preserved

- GitHub App token mint and selected-repository validation;
- webhook verification unless separately retired;
- all historical native raw custody, receipts, migrations and failed artifacts;
- normalized envelopes, Evidence history and trusted access behavior;
- Repository Objects and actor source references;
- code custody, structured graph schema, generations and historical overlays;
- existing retrieval and Think contracts;
- provider-free fixture replay helpers where they remain useful.

### Compatibility owner and cleanup gate

The GitHub connector workstream owns the temporary native/MCP shadow mode and V1/V2
identity/context readers. They are removed after:

1. every current native item is mapped or explicitly reported unmappable;
2. native and MCP shadow runs pass semantic and coverage comparison on the approved corpus;
3. MCP code snapshot and PR-overlay graph digests pass exact parity where source bytes are equal;
4. all active application, script, test, deployment and documentation consumers use MCP;
5. rollback has remained unused for the approved soak period; and
6. the project owner approves native producer retirement.

Temporary dual read never means dual canonical write. During shadow, MCP normalizes into a
comparison sink/receipt and must not append canonical Evidence or promote code heads until its
specific cutover gate passes.

## 22. Implementation boundaries

### GHM-0 — Freeze parity corpus and contracts

Add no runtime behavior. Freeze:

- current native output fixtures and acceptance inventory;
- representative repositories with more than 100 items/comments/files;
- issue/PR edits, reopen/close, null/bot/same-login actors;
- comments, submitted reviews and inline review comments;
- code add/edit/delete/rename, Unicode paths and excluded files;
- one open same-repository PR overlay; and
- current Evidence, code graph and retrieval digests.

Exit: immutable corpus and a machine-readable acceptance manifest cover every required feature.

### GHM-1 — Stock server and catalog qualification

Pin the official server artifact, read-only/minimal tool configuration, protocol, catalog and
bindings. Capture sanitized responses for every logical operation and negative shape.

Exit: no write tool, complete schemas/catalog, stable structured parsing, bounds and credential
redaction pass. No Evidence or code publication.

### GHM-2 — Authority, planning, custody and observations

Implement correlated GitHub/MCP authority, deterministic call plans, observation records and
generic raw custody use. Reuse governed acquisition state.

Exit: disabled/stale/wrong-repository/catalog drift, retry, crash-after-custody and fair
multi-repository tests pass. No normalization.

### GHM-3 — Work normalization and identity compatibility

Implement strict DTO-to-page qualification, V2 identities, alias backfill/resolution and existing
Evidence output. Run provider-free shadow comparison.

Exit: issues, PRs, comments, reviews and review comments reach semantically equivalent normalized
outputs; no duplicate current biography; every unmapped item is reported; no code work.

### GHM-4 — Initial, incremental and lifecycle completeness

Implement parent fan-out, cycle manifests, initial history, incremental capture-start boundaries
and complete all-open inventory.

Exit: pagination, overlap, edits, closure/reopen, no-op refresh, ambiguous absence, restart and
incomplete-cycle overlay safety pass.

### GHM-5 — Default code snapshot through MCP

Implement commit/tree/file acquisition, exact workspace materialization and source receipt, then
reuse existing custody and code index.

Exit: identical source produces the expected inventory/graph digest; add/edit/delete/rename and
exclusions are correct; incomplete/mismatched trees cannot promote; code-only refresh passes.

### GHM-6 — PR code context and overlays

Implement V2 context, tree-derived blob identities, base/head workspaces and existing overlay
composition.

Exit: changed-head-only graph, rename/delete behavior, stale/fork/closed rejection, exact selection
and open-cycle retirement pass.

### GHM-7 — Integrated downstream parity

Run MCP through raw custody, normalization, Evidence, grounding, readiness, code composition,
retrieval and scripted Think on disposable infrastructure.

Exit: current native acceptance suite plus MCP-specific tests pass; no provider/model call occurs in
provider-free gates.

### GHM-8 — Authorized live shadow and cutover

Run bounded native and MCP reads against explicitly selected test repositories. Compare coverage,
identity, semantic output, code bytes/graphs, performance and failure behavior. Then enable MCP as
the sole canonical producer with native available only for bounded rollback.

Exit: approved live parity report, zero unresolved identity collisions, rollback rehearsal and soak
period pass.

### GHM-9 — Native producer cleanup

Search every producer/consumer, remove runtime native acquisition and temporary compatibility, keep
historical evidence, and update journey/decisions/TODO/learnings only where evidence requires.

Exit: no active runtime path can acquire GitHub data outside MCP; clean migration replay, package,
architecture, focused/full tests and operator documentation pass.

## 23. Test and proof matrix

### 23.1 MCP/server security

- pinned official artifact and server identity;
- read-only mode and exact tool allowlist;
- catalog pagination and digest drift;
- token expiry/rotation and no secret leakage;
- loopback/private binding and no unauthenticated external reachability;
- tool error, timeout, cancellation, oversized result and retry bounds.

### 23.2 Authority and identity

- disabled, generation change and repository narrowing before/during calls;
- repository owner/name rename with stable repository ID;
- issue/PR composite identity stability;
- exact native alias continuation and replay;
- collision/unmapped reports;
- immutable actor identity and explicit login-based limitation;
- no display-name/email cross-source merge.

### 23.3 Acquisition and completeness

- open and closed issue/PR pagination beyond 100;
- parent comments/reviews/review comments beyond one page;
- overlap, repeated page and same-identity conflict;
- initial history cutoff and all-open exemption;
- capture-start incremental cursor;
- refresh with zero changes;
- child registration before parent progress;
- fair two-repository scheduling;
- crash before/after custody and no-refetch resume;
- incomplete cycle cannot claim completeness or retire overlays;
- not-found/forbidden remains ambiguous.

### 23.4 Normalization/Evidence

- all five implemented resource kinds;
- authored content versus provider facts;
- Unicode/timezone/labels deterministic rendering;
- raw transport volatility does not change Evidence;
- same revision/different semantics conflicts;
- repository relationship/access assertion integrity;
- source locator/alias stability;
- access narrowing and generation change park work;
- absence does not delete Evidence.

### 23.5 Exact code and graph

- default branch to exact commit/root tree;
- complete nonrecursive subtree walking and bound failures;
- exact file bytes and Git blob SHA comparison;
- unsafe paths, symlinks, Git metadata, binary/large/unsupported exclusions;
- deterministic archive/workspace/source receipt;
- file inventory partitions selected and excluded files;
- chunks, symbols, edges and optional embedding coverage;
- same generation/different graph conflict;
- atomic promotion, crash/retry and stale builder fencing;
- source disablement/repository narrowing hides head;
- code-only/no-work refresh;
- lexical, exact-symbol, optional semantic and structural reads stay on exact generation.

### 23.6 PR overlays

- complete PR detail/files and V2 context replay;
- base/current generation match;
- exact same-repository head proof;
- changed-only head build;
- deleted and renamed path behavior;
- unchanged base fallback;
- closed/fork/stale/unauthorized rejection;
- one active overlay and retained retirement history;
- complete all-open inventory required for retirement;
- selection/authority recheck after retrieval.

### 23.7 Scale and operations

- representative monorepo and 50,000-file provider-free tree;
- provider call/result/file/byte/page budgets;
- many selected repositories with fair progress;
- token rotation during long code acquisition;
- sidecar crash/restart;
- bounded CPU/RAM/disk and object-store growth;
- observation/cycle diagnostic queries;
- migration upgrade and clean replay;
- rollback and cleanup audit.

## 24. Acceptance criteria

The implementation is successful only when every mandatory criterion below has executable proof.

### A. Transport and authority

- **AC-GHM-001:** every GitHub content read is an allowlisted call through the pinned stock MCP
  server; no Fyralis REST fallback is active.
- **AC-GHM-002:** the stock server exposes no write tool and runs under the selected-repository
  installation token.
- **AC-GHM-003:** every call, cursor, raw object, normalized output and code receipt is bound to the
  current tenant/source/installation/generation/repository authority.
- **AC-GHM-004:** server/catalog/binding drift fails closed before semantic promotion.
- **AC-GHM-005:** credentials do not appear in configuration artifacts, custody, logs, errors or
  PostgreSQL.

### B. Work coverage and convergence

- **AC-GHM-006:** all open issues and PRs plus approved recent closed work are captured.
- **AC-GHM-007:** issue/PR conversation comments, submitted reviews and inline review comments are
  completely paginated and parent-bound.
- **AC-GHM-008:** edits, close/reopen and new child activity converge through incremental polling.
- **AC-GHM-009:** initial/incremental/open-inventory cycles have explicit complete manifests; one
  successful MCP call is never treated as snapshot completeness by itself.
- **AC-GHM-010:** missing items, ambiguous provider errors and incomplete scans never create
  deletion Evidence.
- **AC-GHM-011:** post-custody restart advances without provider refetch or duplicate publication.
- **AC-GHM-012:** page/resource/request/result/time bounds fail visibly without silent truncation.

### C. Identity and canonical behavior

- **AC-GHM-013:** every current native issue/PR biography either continues through an exact alias or
  is listed in an approved unmapped report before cutover.
- **AC-GHM-014:** no native/MCP duplicate current source item exists for an aliased resource.
- **AC-GHM-015:** comment/review identities are provider-stable; mutable content is never identity.
- **AC-GHM-016:** actor identity never uses display name/email and any login-based limitation is
  explicit.
- **AC-GHM-017:** existing Evidence kinds, repository grounding, access, authored/provider-fact
  separation, revision conflict and downstream route behavior remain intact.
- **AC-GHM-018:** historical Evidence, raw bytes, receipts, migrations and source locators remain
  immutable and queryable.

### D. Raw custody and replay

- **AC-GHM-019:** exact complete logical MCP exchanges are in raw custody before cursor progress.
- **AC-GHM-020:** raw digest, catalog, tool definition, arguments, result, observation and authority
  lineage are verifiable on replay.
- **AC-GHM-021:** exact retry is idempotent; same capture identity with different bytes conflicts.
- **AC-GHM-022:** parser/normalizer replay requires no provider or database access and yields
  deterministic output.

### E. Default code snapshots

- **AC-GHM-023:** repository code is enumerated from a complete exact tree at one commit, not search
  output or a moving branch.
- **AC-GHM-024:** every selected file has exact bytes verified against tree/blob identity and the
  file manifest; unreadable selected files fail the snapshot.
- **AC-GHM-025:** the exact workspace enters existing immutable code custody and reproduces the
  expected archive/workspace digest.
- **AC-GHM-026:** the existing structured storage contains the complete file inventory, analyses,
  chunks, symbols, edges and enabled references/embeddings with coherent coverage.
- **AC-GHM-027:** generation identity, graph digest and build receipt are deterministic; changed
  code or graph policy creates a new generation.
- **AC-GHM-028:** only a complete READY generation is atomically promoted; failures keep the prior
  head current.
- **AC-GHM-029:** excluded files remain explicitly accounted for and cannot expose chunks.
- **AC-GHM-030:** code-only/no-work refresh can promote an exact graph but cannot authorize Think.

### F. PR overlays

- **AC-GHM-031:** open same-repository PR context has exact base/head SHAs and complete changed-file
  coverage.
- **AC-GHM-032:** omitted compact DTO blob identities are derived and verified from exact base/head
  trees, not guessed.
- **AC-GHM-033:** overlays index only changed nonremoved head files and preserve delete/rename
  semantics.
- **AC-GHM-034:** PR Evidence selects only its exact active overlay; non-PR Evidence selects the
  exact default generation.
- **AC-GHM-035:** stale base, fork head, closed PR, mixed/unknown PR and authority narrowing fail
  closed.
- **AC-GHM-036:** only a complete current all-repository open-PR cycle can retire overlays, without
  deleting historical Evidence or graph artifacts.

### G. Retrieval and access

- **AC-GHM-037:** lexical, exact-symbol, optional semantic and structural retrieval remain bounded
  to the selected repository/commit/generation/overlay side.
- **AC-GHM-038:** deleted and renamed-away base paths do not leak into effective overlay results.
- **AC-GHM-039:** every excerpt retains repository, commit, generation, path and line provenance.
- **AC-GHM-040:** authority and selection are rechecked after retrieval; disablement, generation
  change, repository narrowing or principal denial immediately blocks results.
- **AC-GHM-041:** code remains rebuildable retrieval context and cannot independently create
  Evidence, Objects, routes, Think work or State.

### H. Replacement completion

- **AC-GHM-042:** provider-free acceptance, disposable PostgreSQL integration and authorized live
  shadow reports pass with no unresolved identity or semantic conflicts.
- **AC-GHM-043:** all active producers/consumers, scripts, deployment roots, tests and documentation
  use the MCP path after cutover.
- **AC-GHM-044:** temporary dual-read and compatibility paths have an owner, removal evidence and
  exact cleanup gate; none remain indefinitely.
- **AC-GHM-045:** native data acquisition is removed from active runtime only after rollback and
  soak gates, while historical evidence and auth/webhook boundaries are deliberately preserved.

## 25. Required operator artifacts

Before live cutover, provide:

- pinned official server image/binary digest and license/supply-chain receipt;
- example disabled configuration with selected repository IDs and expected owner/name;
- exact read-only/minimal-tool server command;
- catalog discovery and qualification command;
- identity alias dry-run and conflict report command;
- initial/backfill/incremental/code/overlay worker commands;
- observation/cycle/cursor/code-head/overlay inspection SQL;
- token rotation and sidecar restart procedure;
- pause/resume/cursor-reset procedure using existing governed operator events;
- rollback procedure that cannot dual-write canonical state;
- catalog/server upgrade procedure requiring requalification;
- access narrowing/uninstall response; and
- cleanup audit checklist.

## 26. Evidence claims

Proof language remains narrow:

- parser unit tests prove only shape qualification;
- provider-free fixtures prove deterministic orchestration and semantics;
- disposable PostgreSQL proves integration and recovery in that environment;
- a bounded live sandbox proves only the observed official server/provider behavior;
- shadow comparison proves only its selected repositories and window;
- load tests prove only their declared hardware/corpus;
- none of those alone proves deployed production operation; and
- no path is called production-ready until the governing ingestion readiness gates pass.

## 27. Start condition for implementation

Implementation may begin at GHM-0 after this plan is approved. Boundaries proceed in order and do
not automatically authorize live GitHub access, credentials, model calls, deployment or native
cleanup. Each boundary closes with its tests, lifecycle accounting and required repository records
before the next begins.

## 28. Implementation record — 2026-11-03

Provider-free GHM-0 through GHM-7 implementation is present on
`feature/mcp-github-ingestion`, with these evidence limits:

- the stock v2.0.2 OCI artifact, source commit, modern protocol and minimal read-tool set are pinned;
- work acquisition, child fan-out, history/open/live planning, exact raw replay, V2 identity and
  permanent alias resolution are executable;
- exact commit/tree/file materialization, selected/excluded manifests and existing code-custody
  adaptation are executable;
- exact base/head-derived PR file context feeds the existing overlay contract;
- observation, complete-cycle and identity-alias persistence has forward migrations and tenant RLS;
- focused GitHub/static/release tests and clean disposable PostgreSQL migration/code/overlay proofs
  pass; and
- the disabled example, bounded live discover/observe command and operator runbook are present.

GHM-8 and GHM-9 are deliberately not marked complete. The official token-visible catalog and one
selected-repository work/default-code preflight now pass, but live PR-overlay composition, the
native/MCP alias and semantic comparison, rollback rehearsal and soak remain. Native acquisition
therefore remains preserved for shadow and bounded rollback; it is not called as an MCP fallback.
TODO-20261103-102 owns that final gate and the exact cleanup audit.
