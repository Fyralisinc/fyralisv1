# GitHub pull-code PostgreSQL admission report — 2026-09-17

## Outcome

GH-J16-local adds an uncomposed PostgreSQL repository for the existing exact pull-code admission
contract. It persists every state change as canonical append-only history, serializes concurrent
writers, fences stale generations and validates the complete history before returning current
state. The existing local file store and disabled runtime composition are unchanged.

## Proven behavior

- Tenant plus deterministic admission identity scopes every lock and query.
- Admit/revoke changes append generations; a same-state current-generation retry is idempotent.
- Two concurrent updates from the same expected generation yield one commit and one conflict.
- Update and delete are rejected by an append-only database trigger.
- Reads verify the stored digest, strict decision contract, canonical bytes, identity, redundant
  columns and contiguous generations across the full history.
- Missing, stale, substituted, malformed, discontinuous or cross-identity state fails closed.
- Migration inventory, hash lock, release fixtures and expected migration-set digest advance
  together from 59 to 60 migrations.
- The table and its no-argument trigger function are included in the fail-closed database object
  inventory. No deployed runtime role receives write access in this uncomposed boundary.

## Scope and limitations

The tests use only synthetic identities and a disposable local PostgreSQL 16/pgvector container.
There is no provider or external write, credential resolution, source/code disclosure, model call
or Think activation. This repository is not composed into the application and is not a production
authorization claim. It lacks an authenticated decision actor and reason, production database-role
qualification, backup/recovery proof and an external immutable audit sink. A privileged database
administrator can still bypass application controls.

## Validation

The six focused admission cases pass against a disposable PostgreSQL 16/pgvector container. The
broader GitHub connector/application, code-index, evaluation, script and deployment run has 386
passes and 31 explicit skips for unavailable pinned Helm, dedicated database-role/recovery
environment and the unpublished historical PR 1B candidate. Architecture, public-contract,
release-input, changed-file Ruff lint/format, strict mypy over 218 source files and diff checks
pass.

The separately enabled database-role/recovery suite is explicitly non-green: 4 pass, 6 fail and 1
historical-candidate case skips. All six failures precede this migration and report the same ten
previously added `retrieval.code_*` tables missing from the release database-access inventory;
none names the new admission table or trigger function. GH-J16 does not silently absorb that older
release-policy cleanup or claim database-role/recovery qualification. The repository-wide
Ruff-format baseline also remains non-green at the previously recorded 77 files.
