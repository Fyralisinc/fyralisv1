# MCP history and near-live runtime: investigation-first guide

- **Date:** 2026-11-04
- **Status:** Implementation in progress; provider-free core and source contracts exist, but live
  provider qualification, operational activation and final closeout are not complete.
- **Change branch:** `codex/mcp-history-near-live-runtimes`
- **Base:** `origin/integration/v1-mcp-v3` at `63cdaf42`
- **Scope:** Jira, Notion, GitHub, Slack, AWS, Figma and Miro MCP acquisition.

## Read this before judging the change

This is the first-read document for investigating the associated commit. Its central constraint is:

> This change implements a durable, provider-free historical and near-live MCP ingestion runtime
> with honest source-specific boundaries. It does not prove universally complete source history,
> active production ingestion or live provider behavior.

Do not shorten that claim to “historical and live MCP ingestion is complete.” A completed cycle is
complete only within its declared, admitted MCP boundary. It terminally accounts for every expected
resource as observed, excluded, inaccessible, unsupported or capped. That accounting makes gaps
visible; it does not turn a provider limitation into captured data.

Current code, migrations, tests and proof output remain stronger evidence than this guide. If they
disagree, stop and reconcile the documentation rather than choosing the more favorable claim.

## What the change establishes

The provider-free implementation establishes:

- durable source cycles, leases and fencing;
- cursor checkpoints that advance only after exact raw-custody V3 confirmation;
- bounded retry and rate-deferral behavior;
- deterministic restart and replay behavior;
- adaptive source-owned refresh lanes plus periodic reconciliation or rediscovery lanes;
- exact terminal coverage receipts for every resource admitted to a cycle;
- fail-closed handling for partial or gapped reconciliation;
- source-specific treatment of provider caps, inaccessible resources and unsupported history;
- absence-as-non-deletion across all seven sources; and
- disabled-by-default application composition that does not construct secrets, clients or database
  dependencies while disabled; and
- capability-scoped ownership admission: an enabled MCP runtime requires selected live proof for
  discovery, history, incremental scanning, hydration and reconciliation, bound to the exact
  selected tool-profile digest.

The shared runtime is under `src/fyralis/connectors/mcp/runtime.py`, source scheduling and boundary
statements are under `src/fyralis/connectors/mcp/source_policies.py`, and application composition is
under `src/fyralis/app/mcp_near_live_runtime.py`.

## What the change does not establish

The associated commit must not be used as evidence of:

- a successful live call to any of the seven providers;
- production deployment, supervision, alerting or sustained operation;
- provider-certified organization, workspace, account, team or repository inventory completeness;
- history older than a configured, retained, visible or provider-supported boundary;
- deletion, revocation or permission-loss truth inferred from polling absence;
- parity with every native API, webhook, event stream, audit log or historical export;
- unrestricted binary, attachment, log, metric, cost, version or update-history custody; or
- permission, quota, pagination, load and restart behavior against real provider installations.

No live Jira, Notion, GitHub, Slack, AWS, Figma or Miro provider call is authorized or performed by
this provider-free implementation work.

## Exact source boundaries

| Source | Admitted historical/current boundary | Explicit gaps that remain | Live status |
| --- | --- | --- | --- |
| Jira | Selected accessible Projects, issue inventory, comments and changelogs | Filtered, inaccessible, capped or outside-Project content; polling absence is not deletion | Not live-qualified |
| Notion | Known/configured and searchable roots plus accessible retained history | Search cannot prove workspace inventory; version history is plan-, retention- and access-bounded | Not live-qualified |
| GitHub | Selected repositories, all open work, configured closed-history window and admitted current code snapshots | Older closed work, unavailable historical repository contents and exact deletion lifecycle | Not live-qualified |
| Slack | Admitted channels, accessible retained channel history and disclosed threads | Workspace retention, permissions and qualified MCP pagination bound history; absence is not deletion | Not live-qualified |
| AWS | Fixed audited collectors over configured accounts, profiles and enabled regions | IAM denial, unsupported services, provider caps and incomplete configuration, event, metric, log, cost and deletion history | Not live-qualified |
| Figma | Complete traversal of configured known Design and FigJam roots within admitted tools | No workspace inventory proof; version history, binary/temporary assets, libraries and shaders remain gaps | Not live-qualified |
| Miro | Visible/discoverable boards and admitted current board reads | Inaccessible or unsearchable boards, provider-certified team inventory and Latest Update history | Not live-qualified |

“Historical complete” therefore means only that every page and child inside the declared historical
window was terminally accounted for. It never means all data the provider has ever held.

## Near-live scheduling meaning

Near-live means that the code contains source-specific refresh cadences and successor-cycle plans.
It does not mean the worker is deployed or running. Changed, stable, incomplete and retry outcomes
select different bounded intervals; slower reconciliation or rediscovery lanes periodically check
the broader admitted scope.

AWS asynchronous task polling is deliberately separate from source refresh. Completing an AWS MCP
task only retrieves the result of an already-started collector operation; it must not reset or
claim completion of the source-refresh cadence.

The application runtime remains disabled by default. Disabled configuration must return before
secret lookup, client construction or database connection. Operational role wiring, activation and
live proof are separate gates.

## Completeness and deletion semantics

A cycle may seal only after every expected resource has a terminal disposition and every observed
page has confirmed exact raw custody. Reconciliation is allowed only when the source-specific
receipt supports it. Inaccessible, unsupported, capped or otherwise gapped outcomes remain in the
receipt and prevent a stronger reconciliation claim where required.

Across all seven sources:

- an absent object is not deletion evidence;
- a provider search result is not a provider-certified full inventory;
- a current snapshot is not historical retention proof;
- an exhausted visible pagination chain says nothing about invisible resources; and
- a successful tool call does not by itself make a source cycle complete.

Existing source-specific explicit deletion facts, restrictive-access facts or governed lifecycle
contracts may still act where separately proven. The generic runtime does not invent them.

## Change lifecycle accounting

### Added

- shared durable MCP cycle, resource, page, checkpoint and coverage contracts;
- source-specific near-live and reconciliation policies for the seven sources;
- disabled application runtime composition;
- additive connector-runtime and RLS migrations; and
- provider-free tests for restart, fencing, custody ordering, terminal accounting and source gaps.
- one exhaustive source capability-ownership contract plus provider-free shadow manifests for the
  currently qualified MCP source surfaces.

### Modified

- Jira and Notion pagination, identity and custody ordering;
- GitHub and Slack source-level cycle completeness;
- AWS, Figma and Miro coverage receipts;
- local GitHub and Notion ingestion scripts for the strengthened contracts; and
- migration and database-access manifests.
- disabled runtime composition now admits an enabled installation only through an exact live
  capability-ownership manifest and selected tool-profile digest.

### Superseded

One-shot source acquisition is superseded as the only proposed execution model. Existing source
utilities remain inputs to the new bounded runtime rather than being silently treated as durable
schedulers.

The separate scheduled-MCP worker prototyped on `codex/mcp-capability-ownership-v1` is deliberately
not forward-ported. This runtime's cycle/checkpoint/coverage store remains the sole MCP scheduling
and recovery authority.

### Retired or deleted

Nothing is retired or deleted by this change. No native source path is removed as part of this
provider-free implementation.

### Deliberately preserved

- native acquisition paths and their current authority boundaries;
- historical migrations, receipts, failed-run bundles and raw custody;
- existing source normalizers and canonical Evidence adapters; and
- source-specific live-qualification and retirement gates.

Any future native-path retirement requires its own producer/consumer audit, live parity proof,
rollback gate and explicit decision. This commit does not satisfy that gate.

## Investigation order

Investigate the commit in this order:

1. Read this guide and the current entries in `docs/learnings/journey.md`, `decisions.md`,
   `todo.md` and `learnings.md`.
2. Inspect `src/fyralis/connectors/mcp/runtime.py` and its additive migrations. Verify custody-before-
   checkpoint, lease fencing, restart behavior and terminal resource accounting.
3. Inspect `src/fyralis/connectors/mcp/source_policies.py`. Compare every source claim and gap with
   its source-local receipt.
4. Inspect `src/fyralis/app/mcp_near_live_runtime.py`. Confirm disabled-first composition and that
   the runtime does not imply deployment.
5. Inspect each source-local connector change and its focused tests.
6. Verify migration manifests, RLS, database-access inventory and any operational configuration.
7. Treat provider-free tests, disposable PostgreSQL proof and live provider qualification as three
   different evidence classes.

## Proof required before stronger claims

The following gates remain before the system may be described as operational near-live ingestion:

1. finish deployment-role and configuration wiring without enabling the runtime by default;
2. pass the complete repository validation suite and clean migration replay;
3. obtain explicit read-only authorization for each provider qualification;
4. capture live catalog/schema, permission, pagination, rate, restart and load receipts per source;
5. demonstrate sustained cycles and recovery against representative installations;
6. compare MCP coverage with existing native paths where a native path exists; and
7. record a separate activation or retirement decision only for sources that pass their gates.
8. issue a complete live capability manifest whose source and selected profile exactly match the
   enabled installation; provider-free shadow proof cannot activate the runtime.

Even after those gates, a source with provider or retention limitations must be described as
bounded rather than universally historically complete.

## Reviewer stop conditions

Stop the investigation and report a defect if the change:

- advances a checkpoint before raw-custody confirmation;
- seals a resource without a terminal disposition;
- hides an inaccessible, unsupported or capped resource from coverage;
- treats absence as deletion;
- treats AWS task polling as a new source refresh;
- constructs credentials, clients or database connections while disabled;
- enables an MCP installation from provider-free proof or a mismatched tool profile;
- claims provider, workspace or team completeness beyond the source policy; or
- presents provider-free test success as live or production proof.

The intended outcome is an executable, durable and honest core. The remaining live and operational
work is explicit by design, not evidence that the provider limitations have been solved.
