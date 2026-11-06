# Fyralis V1 Grafana MCP ingestion plan

> Superseded 2026-11-06 by native source restoration. This document records the historical MCP
> qualification boundary; its runtime modules and runner have been retired. Use the native Grafana
> ingestion plan and native qualification runbook for current operation. Historical evidence remains.

- **Date:** 2026-11-04
- **Status:** Provider-free executable core implemented; live provider and deployment remain open
- **Relationship:** Additive read transport for the existing Grafana architecture, not a replacement
  for native webhooks, inventories, lifecycle or bounded telemetry.

## Boundary

The V1 MCP path admits exactly four read tools from the provider-maintained `mcp-grafana` server:

1. `user_info` to bind the principal and organization;
2. `get_dashboard_by_uid` for each already-selected dashboard;
3. `alerting_rules_read` with operation `get` for each already-selected alert rule; and
4. `get_annotations` for each already-selected bounded annotation scope.

The tool profile and installation generation are immutable authority. Each exact MCP exchange enters
raw custody V3 before any result is parsed. Strict source mapping then produces the same typed
dashboard, alert-rule and annotation revisions used by the native Grafana normalizers. Saturated
annotation windows split until complete or fail at the existing minimum slice.

This path does not admit folder search because the current MCP search tool does not prove a complete
selected-folder inventory. It also admits no datasource-query, panel-query, write, admin, incident or
assistant tool. Native signed alert webhooks remain the occurrence feed. Native configuration
inventory remains the completeness/lifecycle authority. Existing saved-query templates and telemetry
ceilings remain the only path that may execute bounded operational queries.

## Lifecycle accounting

| Category | This boundary |
| --- | --- |
| Added | Grafana MCP authority, strict mapper, selected-resource cycle, immutable fixtures/tests |
| Modified | Grafana public exports and repository learning records |
| Superseded/retired/deleted | Nothing |
| Preserved | Native Grafana client, signed webhook path, raw custody/history, lifecycle state, context map, saved-query execution, Evidence/Think behavior, schemas and migrations |
| Deferred | Live catalog/result qualification, service deployment, credentials, crash/load proof, permission narrowing, capability parity and any native cleanup |

There is no compatibility flag or dual canonical writer. MCP-derived pages exist only inside this
qualification result; exact MCP exchanges are the durable raw record.

## Provider-free gate

The local gate requires:

- principal and exact organization verification before any source read;
- selected tool-schema pinning and rejection of query/write tool expansion;
- exact exchange custody before strict parsing;
- selected dashboard/rule identity checks;
- reuse of existing Grafana configuration and annotation normalizers;
- saturated annotation window splitting;
- deterministic provider-off replay; and
- unchanged native Grafana regressions and architecture boundaries.

Passing this gate proves only local contract behavior against sanitized shapes. It does not claim that
a current live Grafana MCP deployment returns those exact shapes or that MCP has native lifecycle
parity.

## Live gate

An explicitly authorized live qualification must pin the `mcp-grafana` release and transport, run it
with writes and datasource queries disabled, record the discovered catalog and exact structured
results, and compare the same selected dashboards, rules and annotation windows with native capture.
It must also test permission narrowing, missing resources, schema change, saturation, rate behavior,
restart and representative load. Only capabilities that pass may be activated. Native webhooks,
inventory/lifecycle and saved-query telemetry remain until a separate owner-approved retirement gate.
