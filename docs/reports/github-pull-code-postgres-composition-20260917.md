# GitHub pull-code PostgreSQL composition report — 2026-09-17

## Outcome

GH-J19-local composes the governed GH-J18 PostgreSQL history behind a new strict disabled-by-default
configuration. The only accepted backend is `postgres_governed_v1`; enabled composition injects a
connection factory and reuses the exact existing custody, composition and admitted-query chain.
There is no fallback to the local file store.

## Decision and query boundary

- A trusted caller principal must match the current authority tenant and actor before a decision.
- GH-J18 still derives/verifies the command and rechecks identical authority under the database
  lock; the new boundary does not duplicate or weaken it.
- The query side reads only governed records and exposes only their existing decision contract to
  GH-J13. Legacy ungoverned history fails startup.
- Admission health remains content-free. Revocation is read from PostgreSQL on every health/query
  gate and blocks code-reader use immediately.
- PostgreSQL connection failures become the bounded unavailable state or one constant query error;
  connection details are not returned.
- Disabled configuration opens no database, custody, current-authority or code dependency.

`PrincipalContext` is a trusted assertion supplied by an outer caller; this boundary does not
authenticate it. No HTTP/gRPC listener, session, token, OIDC validation or authorization service is
created.

## Local least-privilege proof

Disposable synthetic roles demonstrate the required operations without changing release policy:

- query: schema usage plus `SELECT` on the admission table;
- decision: schema usage plus `SELECT, INSERT` on that table;
- neither role can read code tables or create temporary tables;
- the query role cannot insert and the decision role cannot update.

The roles and database are deleted after the test. No production role, password, secret reference,
Helm workload or deployment setting is added.

## Lifecycle and limits

The new PostgreSQL composition supersedes manual GH-J18 assembly as the proposed local governed
entry point. GH-J14/GH-J15 and the local file store remain unchanged for historical/provider-free
compatibility and are not fallback backends. No schema or migration changes in this boundary.

Production still requires real caller authentication, separately managed query/writer credentials,
a disabled deployed workload, immutable audit, production custody, resource qualification and
explicit activation. GitHub/provider calls, code indexing, model context and Think are unchanged.

## Validation

Tests were written first and failed at import because no PostgreSQL composition existed. The
55-test focused admission/runtime/query suite passes against pinned pgvector 0.8.6/PostgreSQL 16.
The complete 567-test relevant GitHub/code-index/deployment run has 536 passes and 31 explicit
environment skips. Architecture, public-contract snapshots, release inputs, Ruff lint, changed-file
format, strict mypy over 218 source files and diff checks pass. Repository-wide formatting remains
explicitly non-green at the 77 pre-existing files; neither changed Python file is among them.
