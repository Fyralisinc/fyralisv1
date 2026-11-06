# Native Notion restoration — source-local closeout

- Date: 2026-11-06
- Branch: `codex/lane-b-notion`
- Frozen source-local base: `b1640ab9ea5b696a45d1ccf0bf0fa1cd510a28f7`
- Scope: Lane B Notion source package, runner, source tests and source documentation.
- Qualification: provider-free component proof only; PostgreSQL-backed proof remains open.

## Requirement and affected paths

The restoration plan requires native provider acquisition with no source-MCP fallback or second
canonical writer. Notion already retained its native implementation; the violated requirement was
the additive runnable MCP implementation and its example configuration.

The pre-change producer/consumer inventory is:

| Boundary | Retained native producers and consumers |
| --- | --- |
| Authority, credential and selection | `notion/types.py` disabled authorities, secret references and runtime `SecretStr`; `client.py` workspace preflight; `discovery.py` bounded shared-page search; `governed.py` exact installation/generation and selected resource admission |
| Acquisition | `client.py` selected pages and recursive paginated blocks; `governed.py` page/data-source schema, queries, rows, property items, nested blocks and attachments |
| Custody and recovery | Trial file custody through `client.py`; `NotionGovernedAcquisitionWorker` prepares, captures exact V3 bytes, confirms broker delivery and advances durable state; `replay.py` reconstructs authorized ordered captures and refuses incomplete or altered custody |
| Normalization | `normalizer.py` trial observations; `inventory.py` and `data_source_inventory.py` revision-fenced complete inventories; `connectors/notion_documents.py` deterministic document/row adapters |
| Publication and authorized reads | Existing `app/notion_ingestion.py`, `notion_documents.py`, aggregate capability/composition/worker, persisted installation authority and resource-scoped single-operator authorization remain untouched; these delegate to the existing canonical document writer |
| Lifecycle and narrowing | `reconciliation.py` selected-resource/generation/access restrictions; existing app lifecycle projection handles explicit tombstones and authorized complete restoration; unknown absence remains non-deletion |
| Superseded MCP | Eight `notion/mcp_*.py` modules, `scripts/run_notion_mcp_ingestion.py`, four source connector test modules, one script test and active live-config example |
| Shared residual consumers | `tests/connectors/test_mcp_collaboration_google_adoption.py` directly imports the retired Notion ownership helper; shared `connectors/mcp/runtime.py` and `source_policies.py` still enumerate Notion. These are integration-owned, not source-local compatibility paths |

Native package exports in `notion/__init__.py` already contain only native contracts and need no
change. No existing native acquisition, parser, normalization, replay or projection code changed.

## Replacement and cleanup lifecycle

- Added: a source-local AST import/filename gate forbidding MCP acquisition modules/imports and a
  public-export gate retaining native acquisition, replay and restriction entry points; this report.
- Modified: the existing MCP runbook is prominently marked historical/superseded and links here.
- Superseded and deleted now: all eight source MCP modules, runner, five source-local MCP test files
  and active example configuration. They remain recoverable in Git history and the preserved
  reference branch. No native/MCP feature flag or fallback was added.
- Preserved: every native source contract and its later fixes; historical MCP plans, reports,
  receipts and migrations; raw/canonical history; model-side private Search MCP.
- No changes: shared exports/composition, app wiring, registries, migrations, database schemas,
  configuration policy, dependency/lock files, cross-source tests, Evidence/Think, UI or activation.
- Integration owner cleanup gate: after both source lanes merge, remove shared source-MCP policies,
  runtime and ownership-test references, then pass the global import/ownership scan and shared
  architecture gates. The known direct-import test cannot collect against this isolated source
  deletion until that integration cleanup lands; no compatibility stub conceals it.

## Executed proof and limits

The focused initial native run completed with **91 passed and 23 setup errors**. Every error was the
same external PostgreSQL prerequisite: `role "prajwal-adhikari" does not exist` on the local default
server. The test fixture requires `FYRALIS_TEST_ADMIN_DSN`. No credentials were guessed, roles
created, infrastructure repaired or missing-database skip option enabled.

After removal, the explicit non-PostgreSQL selection completed with **96 passed, 23 deselected**.
The selection includes:

- Native boundary tests; trial acquisition/discovery/normalizer; governed acquisition/inventory;
  data-source acquisition/inventory/adapter; document adapter; V3 document/data-source replay.
- Notion app lifecycle, capability admission and single-operator authorization tests that can run
  without PostgreSQL. Their inclusion follows the concrete native authority/replay-to-projection
  dependency, not general app proximity.
- Exactly three shared HTTP dependency tests: bounded 429/5xx retry with secret safety;
  authentication/malformed JSON/Retry-After safe failure; retry attempts bounded by request budget.
  Native Notion clients directly use this transport.

These checks prove retained bounded recursion/pagination, identity/selection guards, malformed and
incomplete inventory rejection, exact digest binding, credential-free ordered replay, deterministic
normalization, explicit tombstone contracts and restrictive authority deltas at component level.
They do not prove the database-backed checkpoint, broker/restart, actual canonical publication or
persisted access-narrowing scenarios: those 23 cases remain unexecuted after setup failure.
Duplicate/restart reliability is therefore qualified only within the passing replay/component
checks, not durable deployed delivery.

`uv run --frozen ruff check src/fyralis/connectors/notion
tests/connectors/test_notion_native_boundary.py` passes. Strict configured mypy with
`--follow-imports=silent src/fyralis/connectors/notion` passes for all 10 retained source files.
The first new-test collection exposed an unmatched parenthesis in the test itself; it was corrected
and the full scoped selection rerun successfully. `git diff --check` passes.

The final scan across `src`, `scripts`, `tests`, `deploy` and `pyproject.toml` for
`notion.mcp_`, `NotionMcp`, `notion_mcp` and `run_notion_mcp` finds only the three known direct-import
and invocation lines in the integration-owned cross-source adoption test. No active Notion source
module imports `fyralis.connectors.mcp`; the new executable source gate enforces this boundary.

## Official provider contract review

Reviewed official Notion documentation on 2026-11-06:

- [API introduction](https://developers.notion.com/reference/intro): HTTPS API root, Bearer token,
  explicit `Notion-Version`, JSON conventions, UUID dash equivalence and cursor handoff.
- [Search](https://developers.notion.com/reference/post-search): the native discovery endpoint.
  Discovery is a bounded selection aid, not workspace-completeness or deletion authority.
- [Retrieve page](https://developers.notion.com/reference/retrieve-a-page) and
  [block children](https://developers.notion.com/reference/get-block-children): retained native
  page metadata and child-block endpoint paths; page metadata does not substitute for block capture.
- [Retrieve data source](https://developers.notion.com/reference/retrieve-a-data-source) and
  [query data source](https://developers.notion.com/reference/query-a-data-source): retained schema
  and query endpoints; data-source acquisition remains version-pinned by existing configuration.
- [Request limits](https://developers.notion.com/reference/request-limits): bounded 429 handling
  must honor `Retry-After`; no fixed-rate or tenant quota claim was added.

No response schemas were invented from MCP output and no live provider credentials were used.

## Remaining gates and records

Native snapshot/reconciliation code is retained and component-tested. Complete source qualification
still requires the configured PostgreSQL proof, real broker/object-store delivery/recovery,
integrated source-MCP cleanup, and separately authorized native live-provider/deployment proof.
The governed Notion acquisition configurations explicitly support provider-free loopback only;
retaining that boundary is not production native-client qualification.

There is no source-local onboarding/canary/explicit-activation orchestration in this package;
disabled authorities are retained, while the existing shared onboarding and aggregate deployment
paths remain integration-owned. No end-to-end onboarding, webhook/event capture, historical version
coverage, workspace-complete inventory, live ACL sync or production operation is claimed here.

Shared `journey.md`, `decisions.md`, `todo.md` and `learnings.md` are deliberately untouched under
the parallel ownership contract. The integration owner must fold this dated source closeout and
its exact outstanding gates into those shared records. No new architecture choice or independent
deferral was introduced beyond the restoration plan and its pre-existing qualification gates.
