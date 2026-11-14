# Fyralis V1 HiBob MCP qualification plan

## 2026-11-06 native replacement — bounded provider-free core

### 2026-11-08 production integration update

The selected-current-profile core is now owned by production polling and raw-normalizer roles, with
durable PostgreSQL leases/checkpoints and custody-first restart. Bob v2 created/updated webhooks are
also deployed as signed wakeups over that same polling owner: the exact Ping test is side-effect-free,
every event requires `Bob-Signature`, custody precedes the resource wake, and webhook raw data emits
only an audit control. The onboarding page guides the administrator through the callback, validation,
event selection and generated-secret copy using the official webhook guide; API and webhook secrets
have distinct Kubernetes targets.

This update supersedes the older statements below that deployment listeners, scheduling, Ping-test
handling, canonical mapping and production activation were wholly outside the executable core.
Provider-derived company inventory and minimum-input selection are now implemented: onboarding asks
only for company ID, service-user ID and token, discovers the exact bounded active/inactive workforce
and supported scalar fields, and requires explicit administrator review of the provider-side audience.
Still open are ongoing new-hire discovery, full employee lifecycle and removal semantics, live tenant
proof, successor reconnect and target-deployment recovery. The
historical 2026-11-06 boundary remains intact below as evidence of what was known at that time.

The MCP qualification described below is historical and superseded by native acquisition.
The replacement is deliberately a selected-current-profile canary, not company-wide HR ingestion.
No provider or model call, credential, canonical Evidence or production activation is used here.

### Provider contracts and exact limits

Reviewed official documentation on 2026-11-06:

- [Service-user authentication](https://apidocs.hibob.com/reference/authorization): customer-built
  integrations use service-user ID/token Basic authentication.
- [People contract](https://apidocs.hibob.com/docs/people-read-api-contract) and
  [People rates](https://apidocs.hibob.com/reference/people): selected-ID search is read-only POST,
  has no server pagination, returns only the service user's audience, silently omits inaccessible
  fields, and allows 50 searches/minute. Current values do not constitute employment history.
- [Fields metadata](https://apidocs.hibob.com/reference/get_company-people-fields): field IDs,
  category IDs and types must be checked before reading. A field prefix is not its permission category.
  This metadata endpoint does not require employee-data permissions; matching metadata never
  proves that the credential may read selected employee values.
- [Webhooks v2](https://apidocs.hibob.com/reference/getting-started-webhooks) and official
  [created](https://apidocs.hibob.com/reference/post_webhook_employee-created)/
  [updated](https://apidocs.hibob.com/reference/post_webhook_employee-updated) schemas establish
  HMAC-SHA512/Base64 over exact bytes and selected employee re-read wake-ups.
- [Open tasks](https://apidocs.hibob.com/reference/get_tasks) have an unpageable 5,000-record cap.
  [Time off](https://apidocs.hibob.com/reference/get_timeoff-whosout) has multiple duration shapes.
  Neither is admitted by this first profile; no invented completeness or DTO is substituted.

Company identity is an explicitly referenced owner attestation. No service-user whoami/company
verification endpoint was established by the reviewed official service-user documentation. A
matching signed webhook companyId verifies that event's routing, not the API credential's company.
`company_identity_verified=false` remains visible on every profile control.

### Executable boundary and lifecycle inventory

| Category | Native replacement |
| --- | --- |
| Added | Disabled native installation authority; opaque secret/attestation references; selected employee IDs and metadata-bound scalar fields; fixed-origin Basic HTTP client; bounded client-side batches; V3 custody/restart/replay; typed profile controls; signed created/updated wake-ups; fixtures/tests |
| Modified | Source package exports and this source-local plan |
| Superseded | Opaque synthetic MCP qualification as the source's acquisition core |
| Retired/deleted after local gate | HiBob `mcp_ingestion.py`, `mcp_types.py`, MCP exports and active MCP test module |
| Preserved | Historical MCP fixture/plan narrative, receipts, migrations, shared custody/HTTP/control delivery, all other sources, model-side Search MCP |
| Runtime paths/contracts | Native metadata -> exact raw custody -> schema verification -> selected search -> exact custody -> typed control/DLQ; no canonical writer or Think call |
| Schemas/migrations/configuration | No database/schema/migration/deployment/CLI changes; source authority defaults disabled |
| Proof artifacts/docs | Synthetic native immutable fixtures and focused executable tests; this dated source-local record |

There is no fallback, dual writer, compatibility flag, background worker or newly deployed path.
The canary explicitly permits bounded reads on a disabled authority; ordinary reads and webhook
handling require enabled authority. Configuration and current-authority digest fence every step.
The installation's nonempty compartments accompany all typed controls. The opaque credential
reference is resolved by deployment code outside this module; runtime tokens are memory-only.

The client fixes `https://api.hibob.com` and exposes metadata GET and the exact read-only People
search POST only. Shared HTTP enforces no redirects/proxies, byte/time/attempt/request bounds,
1250ms minimum request interval, bounded Retry-After/5xx retry, safe 401 and ambiguous 403/404/410.
It never turns an access failure into deletion. No renewable provider cursor exists for this API.

`capture_next` reuses sealed bytes before network on restart, confirms the raw broker receipt,
validates schema, rechecks current authority, then calls the caller's checkpoint CAS port. A broker
failure or crash after custody cannot skip a batch. Unsupported/partial responses are retained raw
and do not advance the checkpoint. The same run ID, authority and observation timestamp must be
retained across retries. A new reconciliation run takes a new run ID; it observes selected current
values only and makes no total-order, company inventory, history, deletion or revocation claim.

Only the documented slash-key machine scalar profile is semantically admitted. Metadata binds
`text`, `text-area`, `list`, `date` and `number`; complex types, unknown keys, dual/nested shapes,
duplicate IDs, missing fields and missing employees fail closed. List IDs remain IDs. The fixture
is synthetic and does not prove a real tenant's exact field IDs/categories or response shape.

Signed v2 created/updated events return only a selected reconciliation wake-up after exact event
custody. Event digest is the stable wake-up identity; delivery receipt timestamps remain distinct.
They cannot widen selected IDs/fields and never authorize deletion, access revocation or a direct
canonical mutation. Deployment listeners, scheduling, Ping-test handling and webhook activation
are outside this source-local executable core.

The official [employee webhook catalog](https://apidocs.hibob.com/reference/employee-data-webhooks)
also includes deletion, joined/left/activated/inactivated/temporary-leave lifecycle changes and
immediate access revocation. This first core intentionally rejects these supported provider events
before custody or wake-up publication. Only `employee.created` and `employee.updated` are admitted;
the latter's `fieldUpdates` array is optional in the official schema. The connector consequently
has no complete employee lifecycle, deletion or access-revocation claim. Deployment must subscribe
only to the two admitted types until those separate lifecycle gates are implemented and proved.

### Shared seams and remaining gates

SHARED-SEAM: `SourceGroundedPrimaryObjectClaimV1` has a closed namespace/relationship set with no
HiBob profile relationship, and shared ingestion has no trusted HiBob authority/adapter. The source
therefore emits typed `NormalizationOutputV1.CONTROL` via the existing shared delivery path; it does
not fabricate a NormalizedEnvelope or promote a profile to canonical Evidence. Integration must
review that semantic mapping and access policy before adding an envelope route.

SHARED-SEAM: global source registries, public snapshots, architecture allowlists, composition,
credential-reference resolution, durable checkpoint store, supervision and CLI onboarding are
integration-owner files. No source-local code changes these shared contracts or installs workers.

The executable onboarding contract is disabled generation -> owner company/service-user binding ->
explicit selected IDs and metadata-backed fields -> explicit bounded canary -> custody/replay
review. Production activation is not qualified. Live metadata/profile schemas, employment-history
tables, independent team resources, tasks/time-off acquisition, additional webhook lifecycle
events, canonical mapping, deployed S3/Kafka/Postgres delivery and activation remain open. Their
owner is the source/integration owner, and their removal gate is official schema + exact custody +
focused lifecycle/replay proof followed by a separately recorded live tenant canary. No synthetic
test result closes those gates. Shared TODO/current-position records are left for integration.

The historical synthetic MCP fixture is retained as evidence only; the native core imports no
source MCP package. No historical migration, report, receipt or model-side Search was removed.

### Provider-free proof and closeout

- 42 focused HiBob native tests pass: disabled canary, metadata/category binding, selected-ID
  batching, object/broker/checkpoint crashes and restart, provider-off replay, authority changes,
  malformed/partial/duplicate/unknown schemas, bounded retry/auth/rate/oversize failures, shared
  control/DLQ/offset ordering, finite numeric values, signed wake-ups and duplicate delivery.
- Final official-contract audit confirms machine slash-key wrappers (with documented alternative
  nested/dual shapes still deliberately parked), exact metadata path, service-user Basic auth,
  HMAC-SHA512/Base64 signatures and v2 payloads. It corrected one mismatch: `fieldUpdates` on
  `employee.updated` is optional, so employeeId-only updates now wake the same selected read.
  Tests explicitly reject all seven unimplemented official deletion/lifecycle/revocation types.
- Source-scoped architecture: three files, zero violations. Public contract snapshot and boundary
  fixtures pass (21 checks; full-tree dependency test was not claimed).
- Source/test Ruff and affected strict mypy pass (four Python source/test files).
- Broader shared-custody run: 43 passed, one skipped, two PostgreSQL setup errors because
  `FYRALIS_TEST_ADMIN_DSN`/local database socket is unavailable. No deployed durability proof.
- First test run exposed an invalid new capture-ID format: the shared contract requires exactly
  32 lowercase hex characters. The native IDs now derive a 32-hex digest without relaxing that
  shared contract. Restart tests preserve this constraint. Numeric exponent overflow is rejected
  explicitly in addition to JSON NaN/Infinity constants, and set-valued access scopes serialize
  canonically for process-independent authority/control digests.
- Superseded-contract scan found no remaining HiBob MCP imports, names, active producers,
  consumers, runners or configuration outside preserved historical evidence. The shared
  architecture allowlist remains an integration-owner cleanup seam; it imports no source MCP.

Removed now: both HiBob MCP runtime modules, their exports and their active test module.
Remaining: historical synthetic MCP fixture/record, plus the named native live/schema/canonical/
deployment gates above. Shared journey/decision/TODO/learnings files are deliberately unchanged
under lane ownership; the integration owner must incorporate this source's status and deferrals.

---

## Historical MCP qualification record (superseded)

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
