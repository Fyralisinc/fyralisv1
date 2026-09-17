# GH-J23 provider-free authenticated decision request boundary

Date: 2026-09-17

## Outcome

GH-J23-local adds one disabled app-private HTTP request handler around the existing OIDC-authenticated
governed admission service. It is an in-process function, not a listener or deployed endpoint.

The handler recognizes one exact POST path. It accepts one bounded Bearer authorization header, an
exact JSON content type, an optional matching decimal content length and no transfer/content
encoding. Header count and bytes, token bytes and body bytes are bounded before parsing. Duplicate
headers, duplicate JSON members, unknown fields and malformed versioned admission identity/command
contracts fail before the decision service is invoked.

The request cannot assert an internal principal, tenant mapping, current authority or signing key.
Its bearer token passes unchanged to GH-J20, which derives identity only from verified claims;
GH-J19/GH-J18 then require exact current decision authority and append the governed record. Success
returns an empty 204 response. Authentication, authorization, conflict and availability responses
are fixed, content-free, non-cacheable and do not retain exception causes.

## Lifecycle accounting

- Added: one disabled request configuration/contract/handler, focused request and failure tests, one
  disposable-PostgreSQL vertical test and this report.
- Modified: the GitHub plan, accepted decisions, current journey position, deferred gate and
  reusable learnings.
- Superseded: only the absence of a proposed outer request seam for GH-J20; no active route existed.
- Retired/deleted: nothing.
- Preserved: OIDC token/discovery/HTTPS semantics, governed command and database schemas, release
  roles and Helm, GitHub acquisition/custody, Evidence, graph/search, model and Think.
- Deferred: provider selection and claims, interactive session versus service identity, listener
  and TLS/ingress/network controls, deployed credentials and release roles, immutable audit,
  production custody, resource qualification and activation.

## Review findings and corrections

- Tests were written first and collection failed because the HTTP-boundary module did not exist.
- The first implementation run returned 400 for valid commands. Duplicate-free `json.loads`
  produced Python strings, while strict Python-mode Pydantic validation correctly refused to coerce
  them into enums. The corrected path re-encodes the already duplicate-checked value and performs
  strict JSON-mode validation; no model strictness was weakened.
- Review retained the bearer token as the only caller assertion. The handler does not accept or
  manufacture `PrincipalContext`, current authority, tenant mappings or JWKS data.
- Review retained no listener or framework selection. A network adapter must preserve duplicate
  headers rather than collapse them before this handler.
- No schema, migration, public component export, source connector, release input, model or Think
  consumer required modification or cleanup.

## Validation

- Focused handler including real governed PostgreSQL append: 22 passed against disposable pinned
  `pgvector/pgvector:0.8.6-pg16-bookworm` PostgreSQL.
- The uniquely named container, synthetic role and databases were removed after proof.
- Complete GitHub application/connector/code-index regression against the same pinned disposable
  database product: 377 passed.
- Architecture/deployment: 99 passed and 31 explicit environment/historical skips.
- Full Ruff lint: passed. Strict mypy: passed over 222 source files.
- Architecture dependency checker and public-contract snapshot test/checker: passed; the boundary
  remains app-private and adds no public component export.
- Changed-file Ruff formatting and `git diff --check`: passed.
- The repository-wide 2,147-test suite remains explicitly non-green from the GH-J20 baseline: 148
  active evaluation/assay failures were dominated by absent external `artifacts/evaluation/...`
  inputs and exact-current-byte preflights. GH-J23 changes only an app-private boundary, tests and
  records; the expensive known-failing suite was not rerun or called green. Repository-wide Ruff
  formatting likewise retains 77 pre-existing unformatted files.

No live identity provider, GitHub endpoint, customer data, model, external write or production
system was used.

## Remaining gate

Select the real identity provider and decide whether this action is performed by an interactive
operator session or a service identity. Qualify the exact issuer, audience, organization/subject,
token acquisition, media types, rotation and outage behavior. Then implement and qualify the
network adapter and TLS/ingress boundary, including trusted client-address handling, rate limits,
CORS/CSRF behavior where applicable, deployment DNS/egress policy, workload credentials, exact
release roles and external immutable audit. Until those facts exist, this is a provider-free
request contract, not a production endpoint.
