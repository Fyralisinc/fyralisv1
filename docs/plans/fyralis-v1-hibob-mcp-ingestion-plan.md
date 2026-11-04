# Fyralis V1 HiBob MCP qualification plan

- **Date:** 2026-11-04
- **Status:** Provider-free custody core implemented; authenticated catalog qualification,
  semantic mapping and activation remain open
- **Relationship:** Additive qualification boundary only. It is not yet a HiBob semantic ingestion
  path and does not replace a future native/webhook lifecycle connector.

## Officially evidenced boundary

Current HiBob documentation states that Bob MCP is provider hosted, uses employee-level OAuth and
applies the signed-in user's Bob permissions. HiBob publicly describes people/org context, time and
attendance, tasks and further licensed modules, including read and write operations. The current
exact tool documentation is maintained in an access-controlled Help Center rather than the public
developer page.

Those accessible pages do not establish the MCP server hostname or path. The configured HTTPS
origin is therefore only a reviewed, immutable authority value in this provider-free boundary;
authenticated live qualification must establish that it is operated by HiBob before activation.

References:

- <https://apidocs.hibob.com/changelog/developer-docs-update-bob-mcp-server-now-uses-oauth>
- <https://www.hibob.com/platform/core/ai/mcp/>
- <https://apidocs.hibob.com/docs/hibob-mcp-server>

The repository therefore does not invent tool names, argument schemas or result DTOs. Provider-free
fixtures use deliberately synthetic tool identities and opaque results. They prove only the
Fyralis-owned authority, custody and replay behavior.

## Executable flow

```text
trusted OAuth onboarding (outside this boundary)
    -> expected company + independently verified Bob principal
    -> reviewed exact HTTPS endpoint (provider identity/origin still unqualified)
    -> externally approved read-only tool names + pinned profile digest
    -> explicit preapproved tool calls and exact arguments
    -> bounded deterministic execution
    -> exact MCP exchange in raw custody V3
    -> opaque qualification manifest
       disposition = captured_pending_live_schema_qualification
       lifecycle_complete = false
       semantic_mapping_qualified = false
```

Authority binds tenant, source instance, connector installation, generation, company, OAuth
principal, endpoint, exact selected read profile, call order, arguments and custody coordinates.
Discovery must reproduce the pinned selected-profile digest before any source call. Calls outside
the approved read profile and credential-shaped argument fields fail before provider I/O.
Unselected catalog additions or removals do
not alter that profile. Every successful call is placed in V3 custody before it is returned, and
all call exchanges in one capture must share protocol, server, full-catalog, selected-profile and
observation-time identity. Provider-off replay first verifies every exchange against its trusted
custody digest, then derives and validates the same manifest from those custodied exchanges.

This boundary intentionally does **not** inspect opaque HiBob content. People, employment, org,
team, time-off and task facts will be typed only after an authenticated live catalog/result capture
establishes the real names, schemas, permissions and identity behavior.

## Completeness and lifecycle

Bob's per-user OAuth permissions are useful access enforcement but do not prove company-wide
inventory, historical completeness, deletions, revocations or lifecycle transitions. Absence from
any MCP result is never deletion or permission-revocation evidence. Current public documentation
also exposes native APIs and webhooks for employee, time-off and task events; those remain the
candidate lifecycle authority until separate live comparison proves otherwise.

No MCP result reaches `NormalizedEnvelope`, canonical Evidence, Objects, retrieval or Think in this
boundary.

## Lifecycle accounting

| Category | This boundary |
| --- | --- |
| Added | HiBob MCP authority, approved-call plan, opaque qualification/custody/replay core, immutable sanitized fixture, provider-free tests and this plan |
| Modified | Architecture boundary checks and repository implementation records |
| Superseded, retired or deleted | Nothing |
| Preserved | Shared MCP transport/custody, every existing source path, schemas, migrations, Evidence, retrieval, models and Think |
| Deferred | Authenticated endpoint/catalog capture, exact OAuth setup, tool/result schema qualification, people/org/time-off/task mapping, native/webhook parity, permission/lifecycle behavior, restart/load, deployment and activation |

There is no compatibility flag, deployed worker, dual writer or temporary canonical path to clean
up. The synthetic provider-free profile is test evidence only and must never be activated.

## Gates

| Gate | Required evidence | State |
| --- | --- | --- |
| Provider-free custody | Exact authority/profile/call binding, credential-field rejection, request/byte bounds, V3 custody, custody-digest-verified deterministic replay, incomplete disposition | Implemented |
| Authenticated catalog | Authorized test company/user, verified provider identity/origin and exact endpoint, exact catalog/tool schemas and read/write classification | Open |
| Semantic mapping | Strict typed people/employment/org/team/time-off/task fixtures from exact live results | Open |
| Lifecycle parity | Native API/webhook comparison for history, revocation, deletion, permission narrowing, rates and restart/load | Open |
| Activation | Secret management, supervised runtime, health/recovery and explicit owner approval | Open |
