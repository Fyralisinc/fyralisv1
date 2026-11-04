# Goal application integration — 2026-09-16

User authorized main integration, application policy/worker wiring, and a limited real-company pilot;
UI remains excluded. The reviewed Goal candidate was committed as 9772500f and fast-forwarded into
clean local main from 17783168. All 124 source/test/migration/documentation files were included;
1,426 raw proof files remain preserved in /Users/rachinkalakheti/Documents/ChatGPT/fyralis-goal-layer/artifacts.
No historical migration, failed receipt, existing database or original data was rewritten.

Added GoalHostPolicy and GoalApiHttpApp: exact server-owned PrincipalContext, independent owner
allowlists for intent/factual/refresh authority, canonical Person validation on human writes, strong
bearer authentication with constant-time comparison, duplicate-header rejection and ASGI routing.
The serve-goals operator command uses existing Uvicorn on loopback, existing provider budgeting and
private receipts. The host credential is not recorded or forwarded to model child environments.
refresh-gaps now shares the exact-principal policy and remains independently, explicitly operated.
No scheduler/daemon, UI, remote deployment, identity provider, dependency or migration was added.

Proof: 30 host tests pass, including real PostgreSQL declaration/read/queue/idempotent replay with
zero model calls and denied authentication/identity spoofing. Another 51 CLI/existing HTTP adapter
checks pass. The actual Uvicorn loopback smoke returned 401 without authentication and 404 for an
authenticated unknown route, without a database connection or provider call. Its first shutdown
revealed missing idle usage after SIGTERM; startup accounting and shutdown-finally handling repair
that receipt boundary, with three focused checks and a fresh transport smoke. These test groups
overlap; they are not a new full-suite or live-company qualification claim. Lint, formatting, types,
architecture, updated public contracts and installed-wheel checks pass.

Real-company pilot: not run. Read-only discovery verified that the configured private company DB
is reachable but contains zero Evidence/Objects/State and no Goal tables. No source credentials or
standard trial capture directories were available. Older Alpen databases use an incompatible legacy
schema and unverified provenance. The user was asked which workspace and one or two goals to use.
That missing input blocks data-plane activation; no tenant, human identity, company intent, source
permission or pilot result was fabricated. No model call was made during this integration.

The selected pilot will use a fresh scoped database and an eight-call total allowance with first-answer
review, without disturbing original databases. No worker or company API is left running against an
unverified target. Operational instructions: ../runbooks/goal-api-local-v1.md. Integration receipts:
artifacts/goal-application-integration-20260916-01.

Lifecycle: added host/policy/CLI action/tests/runbook; modified composition use, public exports and
contract snapshot; preserved all existing services, independent Learning and source pipelines. No
old authenticated host existed to retire. No temporary dual path, feature flag or cleanup debt was
introduced. A trailing SQL-string whitespace issue in a newly tracked file was removed with no SQL
behavior change. Current/journey/decisions record this integration; todo.md is unchanged because the
pilot is waiting for required input, not an agreed implementation deferral.
