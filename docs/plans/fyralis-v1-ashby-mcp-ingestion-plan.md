# Fyralis V1 Ashby MCP ingestion plan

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
