# GH-J24 provider-free multi-company OIDC federation

Date: 2026-09-17

## Outcome

GH-J24-local replaces the proposed single-issuer outer shape with a disabled exact-issuer federation
registry suitable for a multi-company product. It does not select or contact an identity provider.

Each configured entry is an existing enabled GH-J20 contract with its own exact HTTPS issuer,
audience and verified organization-to-internal-tenant bindings. Configured issuers are unique and
the injected service set must match them exactly. Different issuers may deliberately map verified
organizations to different tenants—or to one tenant during an explicitly configured migration—
without accepting a tenant or provider header from the request.

The router reads a bounded duplicate-free token's `iss` only as untrusted routing input. It performs
an exact lookup in the preconstructed registry and calls only that service. It never constructs a
URL, discovery client, tenant mapping or fallback from token content. GH-J20 still verifies the
complete signature, exact issuer/audience, times, subject and organization. A token that declares
issuer A but uses issuer B's key is rejected by A; it is never retried against B.

## Lifecycle accounting

- Added: one disabled federation configuration/router, one bounded untrusted-issuer extraction
  helper, multi-issuer/security tests and this report.
- Modified: GH-J20 reuses one issuer URL validator for both configuration and routing extraction;
  its verification and principal derivation are unchanged. The GitHub plan, decisions, current
  journey position, TODO and learnings record the multi-company boundary.
- Superseded: a single GH-J20 service only as the proposed outer deployment shape. Each service
  remains the exact verifier behind federation, and existing direct callers remain compatible.
- Retired/deleted: nothing; there was no active or deployed identity route.
- Preserved: GH-J23 HTTP behavior, GH-J21/J22 discovery/HTTPS, governed commands/database, schemas,
  release roles and Helm, GitHub acquisition/custody, Evidence, graph/search, model and Think.
- Deferred: broker/direct-provider choice and claim qualification, issuer-registry persistence and
  revocation, interactive login/session flow, listener/ingress/network controls, workload
  credentials/roles, immutable audit, production custody, resource qualification and activation.

## Review findings

- Tests were written first and collection failed because the federation module and untrusted issuer
  extractor did not exist.
- The federation service deliberately does not catch failures from the selected verifier. This
  preserves GH-J23's distinction between authentication, current-authority denial, command conflict
  and infrastructure unavailability; only routing failures become authentication failures.
- Review tightened the shared issuer validator against surrounding/control whitespace, backslashes
  and invalid ports, and made disabled federation reject latent issuer configuration. The default
  therefore has no service inventory to construct.
- Review rejected configurable organization-claim names. GH-J20 still requires verified `org_id`.
  Different upstream IdPs must later be normalized by a selected identity broker or receive a
  separately qualified provider profile with a stable organization identifier. Email domains,
  names and arbitrary claims are not tenant authority.
- Review found no schema, migration, public component export, connector, release input, model or
  Think consumer requiring modification or cleanup.

## Validation

- Focused federation plus OIDC HTTP/identity/discovery/HTTPS collection: all runnable tests passed;
  one governed PostgreSQL test was skipped when no host-local database was present and is included
  in the pinned disposable-database broad run below.
- Complete GitHub application/connector/code-index regression against disposable pinned
  `pgvector/pgvector:0.8.6-pg16-bookworm` PostgreSQL: 391 passed. The uniquely named container,
  synthetic role and databases were removed after proof.
- Architecture/deployment: 99 passed and 31 explicit environment/historical skips.
- Full Ruff lint: passed. Strict mypy: passed over 223 source files.
- Architecture dependency checker and public-contract snapshot test/checker: passed; federation
  remains app-private and adds no public component export.
- Changed-file Ruff formatting and `git diff --check`: passed.
- The repository-wide 2,147-test suite remains explicitly non-green from the GH-J20 baseline: 148
  active evaluation/assay failures were dominated by absent external `artifacts/evaluation/...`
  inputs and exact-current-byte preflights. GH-J24 changes only app-private identity routing, tests
  and records; the expensive known-failing suite was not rerun or called green. Repository-wide
  Ruff formatting likewise retains 77 pre-existing unformatted files.

No live identity provider, GitHub endpoint, customer data, model, external write or production
system was used.

## Remaining gate

The recommended product direction is an identity-federation layer that gives Fyralis one stable
issuer/audience/`org_id` contract while each customer connects Google Workspace, Entra ID, Okta or
another qualified upstream system. No vendor is selected by this boundary. Before deployment,
choose and qualify that broker or explicit direct-provider profiles; define tenant onboarding,
issuer/audience/organization registration, rotation and revocation; then qualify interactive login,
session/CSRF behavior, listener TLS and network controls, workload credentials and release roles,
external immutable audit and production custody.
