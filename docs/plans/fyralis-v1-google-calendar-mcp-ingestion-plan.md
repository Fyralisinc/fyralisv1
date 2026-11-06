# Fyralis V1 Google Calendar MCP ingestion plan

> Retired on 2026-11-06 by the native ingestion restoration plan. The design below is historical
> evidence; its executable modules, fixtures, tests and runner are removed. Native CalendarList,
> Events, ACL, user OAuth and shared Workspace DWD remain authoritative. Do not run the superseded
> MCP qualification or activation gates. See the native Calendar plan for lifecycle accounting
> and current proof limits.

- **Date:** 2026-11-04
- **Status:** Provider-free bounded snapshot/lookup core implemented; live provider and deployment
  remain open
- **Relationship:** Additive read transport for the existing Google Calendar connector, not a
  replacement for native sync-token, ACL or event-lifecycle acquisition

## Boundary

The V1 MCP path uses Google's hosted Calendar MCP endpoint and admits exactly four read tools:

1. `list_calendars` to prove that every explicitly selected calendar is visible;
2. `list_events` for a bounded snapshot of each selected calendar;
3. `get_event` for an exact event lookup in a selected calendar; and
4. `search_events` for a bounded semantic lookup on the verified principal's primary calendar.

The selected tool schemas, calendars, event types and installation generation are immutable
authority. Snapshot acquisition does not expand a selected group calendar to the authenticated
user's primary calendar. Primary-calendar semantic search is available only when that calendar is
itself explicitly selected. Every exact MCP exchange enters raw custody V3 before source-specific
parsing. Authority binds the generic MCP
installation to the existing Calendar installation, requires user OAuth, an externally verified
principal equal to the sole selected subject, the official hosted endpoint and the exact four-tool
profile. Write tools are never admitted.

The snapshot manifest deliberately declares `complete=false`. The hosted MCP responses do not
provide the native connector's sync-token progression, ACL pages, ETags or sufficient deletion and
recurrence lifecycle proof. Native Calendar acquisition therefore remains the sole canonical
authority for lifecycle, permission narrowing, cancellations, recurrence exceptions and Evidence.
The MCP result is a provider-free qualification and bounded lookup result only.

## Lifecycle accounting

| Category | This boundary |
| --- | --- |
| Added | Calendar MCP authority, strict result mapping, bounded snapshot/exact/search operations, immutable fixtures/tests and this plan |
| Modified | Calendar public exports and repository learning records |
| Superseded/retired/deleted | Nothing |
| Preserved | Native Calendar client, list/event/ACL custody, sync-token state, lifecycle reconciliation, normalization, Evidence/Think behavior, schemas, migrations and historical artifacts |
| Deferred | Live hosted-schema qualification, OAuth onboarding/runtime composition, permission and lifecycle parity, crash/load proof and any native cleanup |

There is no compatibility flag, dual canonical writer or deployed worker. No MCP-derived event is
promoted to canonical Evidence by this boundary.

## Provider-free gate

The local gate requires identity, installation generation, selected-calendar/event-type and exact
endpoint/tool authority; schema pinning and write-tool rejection; bounded cursors and result sizes;
exact exchange custody before parsing; deterministic replay and same-capture conflict rejection;
strict malformed/unknown shape rejection; transport-failure propagation without custody; and
unchanged native Calendar and shared MCP regressions.

Passing this gate proves local behavior against sanitized current documentation shapes. It does not
claim live-provider compatibility, completeness, canonical ingestion or production readiness.

## Live gate

An explicitly authorized live qualification must use a consenting user and selected calendars,
record the discovered schemas and exact result shapes, verify the authenticated principal outside
the Calendar tool set, and compare MCP output with native list/event/ACL capture. It must exercise
pagination, recurrence, cancellation, deletion, permission narrowing, schema drift, rate behavior,
restart and representative load. Only individually passing capabilities may be activated. Native
sync-token and ACL acquisition remains authoritative unless a separate owner-approved retirement
gate proves equivalent lifecycle coverage.

Official references used for this contract:

- <https://developers.google.com/workspace/calendar/api/guides/configure-mcp-server>
- <https://developers.google.com/workspace/calendar/api/v3/reference/mcp>
