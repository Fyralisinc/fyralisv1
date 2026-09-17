# GH-J21 provider-free OIDC discovery and signing-key lifecycle

Date: 2026-09-17

## Outcome

GH-J21-local adds a disabled provider-neutral discovery and JWKS cache immediately outside the
GH-J20 token verifier. It uses an injected bounded transport and makes no real network request.

The discovery contract requires an exact final URL, HTTP 200, JSON content type, bounded body,
duplicate-free JSON and exact issuer equality. The JWKS URI must remain on the issuer's exact HTTPS
origin and contain no credentials, query or fragment. Only bounded RSA keys explicitly marked for
RS256 signatures enter the immutable normalized key set. Extra provider metadata and certificate
decoration are ignored; malformed eligible keys, duplicate IDs and an empty usable set fail closed.

The process-local cache serializes refreshes. A known key is usable only before fixed expiry. One
unknown token key ID can trigger one immediate refresh for legitimate provider rotation, followed
by one global suppression interval that prevents attacker-selected key IDs from creating outbound
request amplification. Failed refreshes use the same backoff, expired keys are never served during
outage, and clock rollback invalidates the cache. The key ID is only untrusted routing input: GH-J20
still reparses and verifies the complete signature, issuer, audience, time and tenant identity.
Composition also requires the key reader's declared issuer to equal the verifier issuer exactly.

## Lifecycle accounting

- Added: strict discovery configuration and HTTP-response contracts, injected transport protocol,
  synchronized bounded JWKS provider, deterministic tests and this report.
- Modified: the GH-J20 decision wrapper's injected key reader now receives the strictly parsed
  requested key ID before unchanged complete-token verification.
- Superseded: the zero-argument static JWKS reader as the proposed outer key source. A key-ID-aware
  static reader remains only as a provider-free test seam.
- Retired/deleted: nothing.
- Preserved: database schemas/migrations, admission history, release roles, Helm, GitHub
  acquisition/custody, Evidence, graph/search, access, model and Think behavior.
- Deferred: a concrete HTTPS adapter and its TLS/DNS/proxy/redirect/streaming behavior, live IdP and
  claim qualification, ingress/session/service-account boundary, workload credentials/roles,
  immutable audit, production custody and activation.

## Validation

- Tests were written first; collection failed because no discovery module existed.
- An initial unknown-key test exposed an incomplete mock rotation response and was corrected to
  prove one complete refresh followed by suppression.
- Review found and fixed clock-rollback invalidation failing to clear the prior refresh timestamp;
  the regression proves outage backoff remains effective after rollback.
- Final GitHub application/connector/code-index regression: 341 passed against disposable pinned
  `pgvector/pgvector:0.8.6-pg16-bookworm` PostgreSQL.
- The focused OIDC/discovery/composition collection contains 51 tests and is included in that green
  run, including the real governed database append.
- Full Ruff lint passed. Strict mypy passed over 220 source files. Architecture and public-contract
  checks passed. Architecture/deployment produced 99 passes and 31 explicit environment/historical
  skips. Changed-file formatting and diff checks passed.
- The repository-wide 2,147-test suite is not called green. The immediately preceding GH-J20 run
  had 148 active evaluation/assay failures caused predominantly by absent external
  `artifacts/evaluation/...` inputs and exact-current-byte preflights. GH-J21 does not alter those
  packages or artifacts; the full expensive failing suite was not rerun to manufacture a different
  claim. Repository-wide formatting likewise retains 77 pre-existing unformatted files.

No live identity token, identity-provider request, GitHub request, model call, external write or
production system was used. Disposable PostgreSQL resources were removed after proof.

## Remaining gate

The injected transport proves response handling, not actual network enforcement. Before live IdP
qualification, add one disabled provider-free HTTPS adapter and prove certificate/hostname
validation, DNS and proxy policy, redirect rejection, exact timeout/body streaming bounds and
sanitized failures against a controlled local TLS server. The selected live provider must then
qualify its exact issuer, audience, organization/subject claims, key rotation and outage behavior.
