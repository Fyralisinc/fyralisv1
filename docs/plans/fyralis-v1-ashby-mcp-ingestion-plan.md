# Fyralis V1 Ashby native ingestion boundary (historical MCP plan preserved below)

## Current position — 2026-11-06

### 2026-11-14 production integration update

The bounded jobs core is now production-composed through durable polling, raw normalization and
canonical job snapshots. Signed `jobCreate`/`jobUpdate` webhooks are separately custodied and only
wake that API reconciliation owner. Onboarding now persists the distinct customer-generated signing
token, and exact local disconnect fences polling and webhook ingress before retiring both local
credentials. The product guides deletion of the two UI-managed Ashby webhooks and API-key revocation.
Successor reconnect, deployed recovery and a real Ashby tenant remain open; the broader recruiting
entities listed below are still not claimed.

The source-local MCP implementation is retired. The official native V1 core qualifies a bounded
`job.list` inventory and deterministic typed metadata controls against provider-free fixtures.
It does **not** qualify full Ashby recruiting ingestion, canonical Evidence, a live organization,
deployment or production operation. Native candidates, applications, interviews, offers, notes,
feedback, activities and expanded job entities remain open native scope. Documented custom fields
and optional job author records are retained as strictly validated provider metadata.
The retired MCP boundary had no qualified semantic mapping, so this is not a claim of recruiting
surface parity or a native/MCP fallback arrangement.

### Native contract and official evidence

- `AshbyAuthorityV1` creates a disabled tenant/source/installation generation, an administrator-
  attested organization reference, an opaque API credential reference and exactly `jobs:read`.
  Confidential-job and private-field permissions are not inferred from that selected scope. Scope
  is a read-client bound, not proof of the actual API key's grants or organization completeness.
- The client permits only `POST https://api.ashbyhq.com/job.list`, HTTP Basic API-key username with
  empty password, `Accept: application/json` and fixed `Ashby-Version: 2026-01-01`, no proxy or redirect, no
  on-behalf-of user and no write endpoint. Credential loading occurs only for an explicitly enabled
  read or explicit onboarding canary. Responses must echo the selected `Ashby-Version` or fail
  closed. API version `2026-01-01` is the published active version.
- `apiKey.info` returns title, creation time, scopes and version, **not organization identity**.
  Its published schema also carries a future-version removal marker. This core does not call it or
  invent an organization-verification endpoint. Operator attestation of the key/organization binding
  is explicit; canary receipts always say `provider_organization_identity_verified=false`.
- The supported unexpanded job shape includes required ID/title/confidential/status/employment type,
  brand, hiring-team and timestamps, plus documented optional identifiers, requisition and lifecycle
  timestamps, optional author and custom fields. Custom fields have a closed ID/private/title/value/
  reference/label descriptor and strictly validate the documented scalar, string-array, currency,
  range/compensation and location JSON union. Provider-permitted object extras are retained exactly.
  No custom values/private flags or author content are promoted into metadata controls. Related
  openings/location/compensation expansions remain unsupported and unrequested. Unknown top-level/job/nested hiring-team fields,
  warnings/partial responses, ambiguous booleans, malformed timestamps, duplicate JSON keys, duplicate
  job IDs, oversized bytes and missing pagination metadata fail closed.
- Each page is at most 100 jobs; each cycle is at most 20 pages; opaque tokens are locally bounded to
  512 characters so the saved position fits the existing shared 4096-character cursor contract. A
  client instance has at most 60 HTTP attempts, retries only 429/selected 5xx up to three times and
  respects numeric Retry-After within its 60-second local bound. Longer or nonnumeric Retry-After
  defers to the scheduler. No undocumented provider rate quota is claimed.
- Empty intermediate pages continue. Continuations carry the exact cursor and original sync token;
  terminal pages must carry the new sync token. Repeated cursors, changed intermediate sync tokens
  and page ceilings cannot establish complete inventory. Expired/invalid cursor/token and
  `incremental_sync_too_large` return a full-sync-required control error. The operator/scheduler must
  clear **both** cursor and sync token; this core does not silently reset or infer deletion.
- `capture_and_advance_ashby_page_v1` uses the existing V3 object/broker/receipt/checkpoint helper and
  existing Postgres lease/generation fencing. The saved cursor carries the next page position or the
  next cycle's initial sync token. Complete-cycle scheduling remains a shared owner responsibility.
  Pending recovery must retain the prepared command (including captured time and next eligibility)
  and exact page bytes; it must replay them rather than re-fetch a mutable page under the same ID.
- Credential-free `decode_jobs_page` checks the exact bytes and authority again; `capture_command`
  rejects mutations of the parsed page, digest or authority. Deterministic typed controls report job
  identity, provider revision/status and raw digest. They always say `canonical_eligible=false` and
  `absence_proves_deletion=false`. Closed/Archived is source metadata, not a deletion instruction.
- Official jobCreate/jobUpdate signed envelopes can enter exact V3 custody as reconciliation wakeups.
  Authentication is HMAC-SHA256 over the exact raw body with constant-time comparison. OverlayJob is
  deliberately opaque and is not coerced into the API Job schema or applied as lifecycle. Signed
  duplicates can only request another bounded API reconciliation; the provider signature documents
  no timestamp/replay guarantee. Receiver rate limits, ping handling and durable wake scheduling
  remain integration work. Poll reconciliation is mandatory even with webhooks.
- The native onboarding contract is disabled generation -> administrator organization/key attestation
  and selected jobs scope -> explicit one-page read/custody canary -> explicit operator activation.
  A canary neither activates the persisted authority nor claims inventory completeness. No UI, secret
  store integration, deployment scheduler or production activation was added.

Official primary sources consulted on 2026-11-06:

- [Authentication](https://developers.ashbyhq.com/reference/authentication)
- [API versions](https://developers.ashbyhq.com/docs/api-versions)
- [job.list (including its published OpenAPI Job schema)](https://developers.ashbyhq.com/reference/joblist)
- [apiKey.info](https://developers.ashbyhq.com/reference/apikeyinfo)
- [Pagination and incremental synchronization](https://developers.ashbyhq.com/docs/pagination-and-incremental-sync)
- [Responses and errors](https://developers.ashbyhq.com/reference/responses)
- [Setting up webhooks](https://developers.ashbyhq.com/docs/setting-up-webhooks)
- [Authenticating webhooks](https://developers.ashbyhq.com/docs/authenticating-webhooks)
- [jobUpdate](https://developers.ashbyhq.com/reference/jobupdatewebhook)

### Lifecycle inventory and source replacement gate

| Category | Change / disposition |
| --- | --- |
| Added | Native jobs authority/client/parser, shared-custody handoff, checkpoint position, typed controls, onboarding/canary/activation contract, signed job wakeup custody, native fixture and focused tests |
| Modified | Ashby package exports and this source-local plan |
| Superseded | Source acquisition through the Open Beta's opaque four-tool MCP read plans |
| Retired/deleted | Ashby `mcp_ingestion.py`, `mcp_types.py`, their exports and active MCP-only tests after native core gates passed |
| Preserved | Historical MCP plan below, synthetic MCP fixtures as historical proof input, all historical migrations/receipts, shared MCP package until global retirement, other sources, canonical writer and model-side MCP Search |
| Runtime/contract | One native bounded jobs path; no source MCP import remains; no canonical Ashby envelope/authority invented |
| Schemas/migrations/configuration/dependencies | No database schema, migration, release manifest, configuration example, dependency or lockfile change |
| Proof artifacts | One versioned official-shape native fixture; no historical receipt overwritten; provider-free proof only |
| Open integration | Shared application/CLI/registry composition, durable wake scheduling, actual Postgres/object-store/Kafka restart qualification and trusted canonical normalizer admission |
| Open native scope | Candidates/applications/interviews/offers/activities and Job expansions; live tenant permissions/organization attestation/revocation/rate/pagination/load qualification |

No temporary compatibility flag, dual writer or fallback remains. Producer/consumer scan found no
Ashby MCP runtime imports outside its package/test. No Ashby application composition or canonical
adapter was present to restore; native activation/scheduling/control-consumer wiring and eventual
trusted Ashby canonical admission remain integration-owner work (`SHARED-SEAM`). Shared learning records are owned by
the integration lane and intentionally untouched here; it must record current position, the narrower
native decision, open native scopes and deferred integration/live gates in the shared records.

### Executed proof and limits

The focused native tests exercise fixed HTTP auth/origin/version, disabled no-secret construction,
one-page canary and explicit activation, exact custody and duplicate replay, broker failure before
checkpoint advancement, saved cursor restart, incremental continuation, empty pages, source status
updates without tombstones, denial/absence, malformed/partial/schema drift/oversize, token-reset
errors, bounded retries and signed wakeup custody. The shared V3 custody component tests are run
because this core directly uses that boundary. The first run exposed Pydantic `Literal[True]`
accepting JSON integer 1 even with strict mode; an explicit boolean gate now has an executable
regression. Unknown/unsupported schemas remain errors, never partial success.

No provider/model call or live credential was used. Native tests and V3 component tests are
provider-free; the shared Postgres case is explicitly excluded without configured services. A mocked
shared-state ordering check is not Postgres durability qualification. Ruff, affected strict mypy and
changed-file architecture checks are part of the local gate. Global runtime assembly, real broker/
object-store/Postgres restart, live key grants, webhook delivery and production operation remain
unqualified.

Final local result: **66 passed, 1 Postgres case deselected** using
`pytest tests/connectors/test_ashby_native.py tests/connectors/test_timestamped_raw_custody.py -m 'not postgres'`.
Ruff passes for the Ashby package and native test; strict mypy passes for both Ashby source files
with `--follow-imports=silent`; changed-file architecture reports zero violations; `git diff --check`
passes. Consumer scan has zero `AshbyMcp`/`ASHBY_MCP`/`ashby.mcp` references in active source,
scripts, deployment, tests or project configuration.

The pre-integration official-document review corrected the original version selector: the historical
authentication example's Accept media-type parameter is not the current request version contract.
The explicit Versioning guide names `Ashby-Version`; native tests now assert that header and reject
a missing/mismatched response version. The review also removed the original empty-custom-fields
restriction, which would reject ordinary job.list responses. Regression cases now preserve every
documented custom value family and private descriptor through exact custody/replay, reject malformed
or unknown descriptor fields, and retain the optional documented author. No request parameter for
omitting custom fields was invented. No related-object `expand` setting is sent. The supported
pagination boundary remains intentionally stricter than optional OpenAPI properties: the official
sync guide requires explicit `moreDataAvailable` and terminal `syncToken` to prove completion.

- [Version selection and response headers](https://developers.ashbyhq.com/reference/versioning)

## Historical MCP plan — superseded 2026-11-06

- **Date:** 2026-11-04
- **Status:** Provider-free custody core implemented; live OAuth, schema qualification, semantic
  mapping and deployment remain open
- **Relationship:** Additive user-scoped read transport for recruiting context, not an organization
  inventory, lifecycle feed or canonical Evidence source

## Boundary

Ashby's provider-operated MCP server is an Open Beta at
`https://mcp.ashbyhq.com/mcp/v1`. An organization admin must enable it and each eligible user
connects with user-level OAuth. The connection sees only data that user may see in Ashby. Ashby
documents useful reads across jobs, job postings, candidates, applications and stages, interviews,
feedback, notes, offers and hiring teams, but explicitly warns that tool inputs and outputs may
change without notice and recommends its public API when a stable contract is required.

The provider-free boundary therefore does not invent an Ashby result schema. It admits exactly four
documented read tools:

- `get_record_details` for preapproved job, posting, application and offer references;
- `get_candidate` for preapproved candidate profile, feedback and note context;
- `get_interview_details` for a preapproved interview, panel and hiring-team context; and
- `get_interview_plan` for preapproved application-stage context.

Every call is an externally approved opaque argument plan made against a live-discovered and pinned
tool profile. Expected organization and principal must be verified independently during OAuth
onboarding; recruiting content cannot establish either authority. Each exact exchange enters raw
custody V3 before Fyralis records an opaque `custodied_unmapped` disposition.
The exact tool-name allowlist is authority; MCP `readOnlyHint` is checked only as defense in depth
and can never authorize a call. Canonical argument bytes are bounded in installation authority
before discovery or provider I/O.

```text
independently verified user + organization
                  |
       pinned four-tool read profile
                  |
       preapproved bounded call plans
                  |
          exact MCP exchanges
                  |
             V3 custody
                  |
 typed incomplete dispositions (no semantic mapping)
```

The manifest permanently records user-scoped coverage and
`organization_complete=false`, `inventory_complete=false` and `lifecycle_complete=false`.
Search/filter absence is never deletion, revocation or a complete organization inventory. Write
tools such as candidate creation, note creation, stage changes and adding a candidate to a job are
outside authority.

## Lifecycle accounting

| Category | This boundary |
| --- | --- |
| Added | Ashby MCP authority, approved-read plans, opaque incomplete snapshot/dispositions, V3 custody, synthetic fixtures/tests and this plan |
| Modified | Shared MCP source matrix, connector architecture boundary and repository learning records |
| Superseded/retired/deleted | Nothing |
| Preserved | Shared MCP transport/custody, existing source pipelines, canonical Evidence, retrieval, Think, schemas, migrations and historical artifacts |
| Deferred | Live OAuth/catalog capture, exact input/output schemas, native API/webhook backfill and lifecycle, semantic adapters, restart/load/rate/permission qualification, deployment and activation |

There is no compatibility flag, canonical writer, generic MCP-to-Evidence mapper, worker, migration,
OAuth UI or secret-store change. The public API and webhooks remain the proposed owner of complete
organization history, stable identities, incremental synchronization, permission narrowing and
lifecycle once that separate native path is implemented and qualified.

## Provider-free gate

The local gate requires:

- exact tenant/source/installation-generation and independently verified OAuth authority;
- official endpoint plus exact documented read-tool profile pinning;
- rejection of write/unapproved tools and selected-schema drift;
- unique preapproved call plans and deterministic request ceilings;
- a source-local canonical argument-byte ceiling enforced before provider I/O;
- exact V3 custody before any source interpretation;
- provider-off replay from exact custodied exchange bytes with complete authority, order, argument,
  profile and catalog validation plus receipt-digest verification; and
- one protocol/server/version/full-catalog/profile/observation identity across every captured call,
  with the live manifest derived from that first captured identity so provider-off replay reconstructs
  it exactly even when initial discovery contained unrelated tools; and
- explicit user-scoped, inventory-incomplete and lifecycle-incomplete dispositions.

Passing this gate proves only local custody and authority behavior against a synthetic catalog. It
does not prove Ashby's current Open Beta schemas, live access, complete recruiting coverage or
canonical suitability.

## Live and native gates

An explicitly authorized qualification must enable MCP in a synthetic Ashby organization, complete
user OAuth, independently verify the organization and subject, record the complete catalog and
exact selected schemas/results, and test permission narrowing, sensitive feedback/note/offer
visibility, rate limits, schema drift, restart and representative load. Only then may a source-local
semantic adapter be proposed.

Complete organization ingestion requires a separately reviewed native public-API/webhook path with
admin-approved credentials, pagination/incremental synchronization, stable identities, lifecycle
and access reconciliation. No native or MCP output may enter canonical Evidence until that source
contract and access policy are approved.

Official references:

- <https://docs.ashbyhq.com/ashby-mcp-server-beta>
- <https://www.ashbyhq.com/product-updates/mcp>
- <https://developers.ashbyhq.com/reference/authentication>
