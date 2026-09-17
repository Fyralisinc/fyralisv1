# GH-J22 provider-free OIDC HTTPS transport

Date: 2026-09-17

## Outcome

GH-J22-local adds the concrete credential-free network adapter for GH-J21 discovery and signing-key
reads. It is disabled by default, has no provider endpoint or secret, and is not wired into any
listener, worker, CLI or deployed composition.

The adapter performs only GET requests to strict HTTPS URLs supplied by GH-J21. Internally created
TLS contexts use the operating-system trust store, certificate and hostname verification, and an
explicit TLS 1.2 minimum. Injected test contexts must already retain those verification properties.
Ambient proxy variables are ignored, redirects are rejected, and requests carry only a fixed JSON
accept header, identity content encoding and content-free user agent. Mandatory time and response
bounds apply to both declared content lengths and streamed bodies. All failures become one
content-free exception without a retained cause.

A disposable local TLS server uses a temporary generated CA/certificate and synthetic signing key
to prove the real adapter through GH-J21 discovery and JWKS normalization. It also proves untrusted
certificate and wrong-host rejection, proxy isolation, no redirect follow, timeout behavior,
ambiguous-URL rejection and both early and streamed body-bound enforcement.

## Lifecycle accounting

- Added: one strict disabled HTTPS configuration/adapter, one local-TLS regression module and this
  report.
- Modified: the GitHub plan, accepted decisions, current journey position, deferred gate and
  reusable learnings.
- Superseded: only the missing concrete implementation of GH-J21's injected transport protocol.
- Retired/deleted: nothing; no active or deployed caller existed.
- Preserved: OIDC identity/discovery semantics, governed admission and database schema; release
  roles and Helm; GitHub acquisition/custody; Evidence, graph/search, access, model and Think.
- Deferred: live IdP/provider and claim/media-type facts, deployment DNS/private-address/egress
  controls, ingress/session/service-account design, workload credentials and exact release roles,
  immutable audit, production custody, resource qualification and activation.

## Review findings and corrections

- Tests were written first and collection failed because the HTTPS module did not exist.
- The first post-implementation run correctly failed because Python's default context reports its
  minimum as `MINIMUM_SUPPORTED`, which is not an explicit TLS 1.2 contract even when current
  OpenSSL policy is stronger. The adapter now explicitly sets TLS 1.2 on contexts it creates and
  rejects, rather than mutates, weaker injected contexts.
- Review kept the adapter separate from the shared source client so OIDC metadata cannot inherit a
  source credential, retry policy or broader body authority.
- Review found no schema, migration, public export, release input, connector, model or Think
  consumer requiring modification or cleanup.

## Validation

- Focused OIDC HTTPS/discovery/identity: 55 passed.
- Complete GitHub application/connector/code-index regression against disposable pinned
  `pgvector/pgvector:0.8.6-pg16-bookworm` PostgreSQL: 355 passed. The uniquely named container,
  synthetic role, databases and socket directory were removed after the run.
- Architecture/deployment: 99 passed and 31 explicit environment/historical skips.
- Full Ruff lint: passed.
- Strict mypy: passed over 221 source files.
- Architecture dependency check: passed.
- Public-contract snapshot test and checker: passed; the app-private configuration is deliberately
  not a public component export.
- Changed-file Ruff formatting and `git diff --check`: passed.
- An attempted contract-check command used a nonexistent `--check` CLI flag and exited 2 after the
  preceding Ruff, mypy, snapshot-test and architecture steps had passed. The documented checker
  invocation without that flag then passed. This was a validation-command error, not a repository
  regression.
- The repository-wide 2,147-test suite remains explicitly non-green from the preceding GH-J20 run:
  148 active evaluation/assay failures were dominated by absent external
  `artifacts/evaluation/...` inputs and exact-current-byte preflights. GH-J22 changes only one
  app-private transport module, its tests and records; the expensive known-failing full suite was
  not rerun or called green. Repository-wide Ruff formatting also retains 77 pre-existing
  unformatted files.

No live identity provider, GitHub endpoint, customer data, model, external write or production
system was used.

## Remaining gate

The adapter uses the system resolver for the exact administrator-configured issuer origin. It does
not pin addresses or claim application-level private-address/DNS-rebinding defense. Before any
private or deployed use, select and qualify the identity provider's exact issuer, audience,
organization/subject claims, response media types, rotation and outage behavior, and qualify the
deployment's DNS and outbound-network policy. Then define the ingress/session or service-account
boundary, one disabled workload, separate reader/writer credential lifecycles and exact release
roles, external immutable audit and production custody. No activation follows from this local
proof.
