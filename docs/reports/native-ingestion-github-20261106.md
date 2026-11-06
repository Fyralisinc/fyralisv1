# GitHub native-ingestion restoration — source-local closeout

- Date: 2026-11-06
- Branch: `codex/native-ingestion-lane-b`
- Frozen base: `b1640ab9ea5b696a45d1ccf0bf0fa1cd510a28f7`
- Qualification: provider-free component proof only

## Requirement and affected paths

GitHub must have one provider-native acquisition owner. The retained native path is the GitHub App
installation authority, bounded REST discovery/history clients, signed webhooks, V3 raw custody,
deterministic source normalizer, pull-code custody, code graph/CocoIndex/embeddings and PR overlays.
The violated requirement was the additional stock-MCP work, pull-context and code-materialization
route plus MCP-aware collection and normalization branches.

The affected producer/consumer inventory covered:

- authority and credentials: installation-scoped GitHub App permissions, private-key token minting,
  selected repository IDs and disabled generations;
- acquisition: installation repository discovery, issue/PR/comment/review pagination, incremental
  polls, default-branch and exact pull-file reads;
- custody/recovery: governed prepare → exact object/broker custody → child-resource registration →
  cursor advance, including prepared/custodied restart attempts;
- lifecycle: signed webhook delivery identity plus native polling/reconciliation, with ambiguous
  absence explicitly ineligible as deletion;
- normalization/publication: native REST pages only, one normalized stream and the shared canonical
  writer; no connector-side Evidence or Think path;
- code context: exact commit/tree custody, code index/graph, hybrid retrieval and pull overlays;
- superseded source MCP: adoption, work ingestion, pull-context and code-materialization workers,
  runner, source exports and focused source tests.

## Lifecycle accounting

- Added: an executable native-only source-boundary gate and this report.
- Modified: only MCP-coupled hunks in GitHub collection planning, governed capture, normalizer,
  identity contracts and package exports; the historical runbook is marked superseded.
- Removed now: MCP adoption/work/pull-context modules, code acquisition/materialization behavior,
  runner and four source-MCP test modules.
- Preserved: all native GitHub App/API/webhook behavior; later V3 custody; code graph, CocoIndex,
  embeddings and PR overlays; historical MCP fixture, migrations, reports and receipts; canonical
  history; model-side private MCP Search.
- No change: shared connector exports/composition, app/runtime wiring, capability registries,
  schemas/migrations, dependencies/lockfile, Evidence/Think semantics or production activation.

`github/mcp_code.py` now retains only content-free historical receipt contracts because the shared
connector export and shared replay adapter still import `GitHubMcpCodeSourceReceiptV1`. It has no
MCP transport, provider client, acquisition worker, raw writer or canonical writer. The integration
owner removes that compatibility seam only after the global historical-receipt consumer scan.

## Executed proof

The focused native connector, authority, normalization, pull-context, repository-composition,
code-retrieval and overlay selection completed with exit status zero under the explicit
non-PostgreSQL selection. The selection exercised 175 cases; seven PostgreSQL-dependent cases were
not executable because the local server has no `prajwal-adhikari` role and no authorized
`FYRALIS_TEST_ADMIN_DSN` was supplied. A separate `ingestion-runtime` selection passed all six code
snapshot/lifecycle cases after loading the already-locked optional AWS dependency set.

The proof covers authority/secret safety, bounded repository and work pagination, exact raw bytes,
deterministic credential-free normalization and pull replay, App token generation fencing, webhook
signature/delivery identity, pull-file custody, code graph/index/retrieval and native-only imports.
Existing PostgreSQL restart tests remain preserved but are not reported as passing. Deployed
object-store/broker recovery, persisted access narrowing and sustained live-provider behavior remain
open.

Source-scoped Ruff and configured strict mypy pass for all ten retained GitHub source files, and
`git diff --check` passes. No live credential, provider request, canonical write, model call or
production activation occurred.

## Official provider contract review

Reviewed official GitHub documentation on 2026-11-06:

- [App installation repositories](https://docs.github.com/en/rest/apps/installations): installation
  access tokens and bounded `per_page`/`page` discovery.
- [REST pagination](https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api):
  paginated responses and `Link` navigation; source fixtures do not imply complete tenant coverage.
- [Issues endpoints](https://docs.github.com/en/rest/issues/issues): pull requests may appear in
  issue results and `since` is an updated-time lower bound.
- [Choosing GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app):
  Apps start with no permissions and should request the minimum read permissions required.
- [Webhook events and payloads](https://docs.github.com/en/webhooks/webhook-events-and-payloads):
  delivery GUID, event and SHA-256 signature headers; payloads are bounded and event availability
  depends on App permissions.

No provider schema was inferred from MCP output.

## Integration seams and remaining gates

Shared database access still lists historical GitHub MCP tables, and the shared app replay adapter
still names the retained historical receipt contract. Historical migrations remain immutable.
After both lanes merge, the integration owner must scan all consumers, remove the shared source-MCP
export/policy/runtime references, and decide whether a forward cleanup migration is safe.

The source-local package has no active `fyralis.connectors.mcp` import and no native/MCP fallback,
dual acquisition owner or dual canonical writer. Full disabled-generation → verify → select →
bounded canary → explicit activation, PostgreSQL/broker/object-store restart, live tenant and
deployment/production qualification remain separate open gates.
