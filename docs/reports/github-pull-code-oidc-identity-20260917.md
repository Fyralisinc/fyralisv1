# GH-J20 provider-free OIDC decision identity

Date: 2026-09-17

## Outcome

GH-J20-local adds the smallest authenticated outer boundary for the disabled GH-J19 governed
decision service. It is provider-free and disabled by default. It neither selects nor contacts an
identity provider and does not expose a listener or route.

One strict configuration fixes an HTTPS issuer, audience and one-to-one external-organization to
internal-tenant allowlist. The verifier accepts only bounded RS256 JWTs and bounded injected RSA
signing keys. It verifies signature, issuer, audience, issued-at, expiration and optional
not-before time against a trusted injected clock. The internal principal is a domain-separated
digest of the verified issuer and stable subject; mutable profile claims are ignored. GH-J19 then
independently requires that principal and tenant to match current GH-J18 decision authority before
the governed PostgreSQL append.

Negative proof covers disabled configuration, unknown fields, insecure issuer, ambiguous tenant
bindings, malformed tokens, missing required claims, wrong issuer/audience/signature/algorithm,
unknown or duplicate keys, embedded key-location/critical headers, stale/future/overlong tokens,
unmapped organizations, duplicate JSON claims, key rotation and sanitized token/JWKS failures.
Valid benign nested claims, absent optional `nbf`, absent optional `typ`, profile changes and
current-key rotation preserve the same identity.

## Lifecycle accounting

- Added: strict OIDC configuration, tenant-binding and normalized JWKS contracts; one pure verifier;
  one authenticated wrapper around the existing governed service; synthetic tests and this report.
- Modified: GH-J19's application module only to add the outer wrapper. The governed service and
  storage behavior are unchanged.
- Superseded: a raw trusted `PrincipalContext` as the proposed outer decision entry point.
- Retired/deleted: nothing.
- Preserved: all schemas/migrations, local compatibility paths, GitHub acquisition/custody,
  Evidence, graph/search, access behavior, release roles, Helm, model and Think behavior.
- Deferred: live IdP/provider selection, exact claim qualification, discovery/JWKS transport and
  caching, rotation/outage qualification, ingress/session/service-account boundaries, deployed
  workload and credential lifecycle, external immutable audit, production custody and activation.

## Validation

- Tests were written first; collection initially failed because the identity module did not exist.
- A later security test failed until JWKS-reader diagnostics were sanitized.
- Final focused OIDC plus real governed-PostgreSQL composition: 29 passed against pinned
  `pgvector/pgvector:0.8.6-pg16-bookworm`.
- Broader GitHub connector/application/code-index regression: 318 passed against the same disposable
  PostgreSQL service.
- Architecture/deployment: 99 passed and 31 explicit environment/historical skips.
- Full Ruff lint: passed. Strict mypy: passed over 219 source files.
- Architecture dependency check: passed. Public-contract snapshot check: passed.
- Changed-file formatting and `git diff --check`: passed.
- Repository-wide Ruff formatting remains non-green on 77 pre-existing files.
- The complete 2,147-test collection was run and is explicitly non-green with 148 active failures.
  The failures are concentrated in evaluation/live-assay and dependent script tests whose required
  `artifacts/evaluation/...` inputs are absent, plus exact-current-byte preflight expectations.
  Representative failures are `FileNotFoundError` for the missing long-horizon, company-demo,
  retention-forensics and delta-first artifacts. No failing test imports or exercises the new OIDC
  module or wrapper. The failure-only subset reproduces all 148 failures and is not called green.

No live identity token, provider request, GitHub request, model call, external write or production
system was used. The disposable PostgreSQL container and socket directory were removed after proof.

## Remaining gate

Before any deployed/private use, choose the actual identity provider and qualify its exact issuer,
audience, organization and subject behavior. Then implement and test discovery/JWKS fetching,
bounded caching and rotation/outage behavior at the network edge; define the listener/session or
service-account boundary; add the single workload and exact reader/writer credential lifecycle;
and close immutable-audit and production-custody gates. Until then this code is a local
provider-free authentication core, not a production login or deployed authorization service.
