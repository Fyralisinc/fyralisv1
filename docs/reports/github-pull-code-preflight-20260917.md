# GitHub pull-code local preflight report — 2026-09-17

## Outcome

GH-J15-local adds an artifact-only operator command over the disabled GH-J14 composition. It
validates private canonical runtime and acquisition-authority files plus the existing custody,
composition and admission chain. It emits only bounded runtime health and can require admitted
state for automation. It cannot read current provider authority, credentials, code, models or
Think, and it creates no artifacts or activation path.

## Security and scope review

- Inputs must be absolute, direct, caller-owned mode-0600 regular files no larger than 1 MB.
- Strict closed contracts and byte-for-byte canonical JSON reject unknown fields, duplicate or
  noncanonical representations and malformed values.
- Runtime dependencies are deliberately unavailable, proving startup and health remain static.
- Errors are reduced to one constant message; health contains no paths, source identities,
  Repository/pull/commit values, digests, secret references, source text or access compartments.
- Ordinary inspection distinguishes disabled, admitted and revoked. `--require-admitted` returns
  status 2 for any validated non-admitted state; invalid artifact chains return status 1.
- No database, migration, provider request, credential resolution, code retrieval, listener,
  deployment wiring, model context or Think route was added.

## Validation

The relevant GitHub connector/application, code-index, evaluation and script suite completed with
268 passes and 28 explicit PostgreSQL skips because no local test database is configured. Those
skipped database cases are not claimed green. Architecture, public-contract snapshot,
release-input, changed-file Ruff lint/format, strict mypy over 218 source files and diff checks all
pass. Repository-wide Ruff formatting remains explicitly non-green at 77 pre-existing files; both
new files pass the formatter.

## Remaining boundary

This local diagnostic is not production health or authorization. Production still requires
immutable/versioned custody, rollback-resistant transactional admission/revocation, an
authenticated caller, deployed composition and release qualification. Current GitHub and code
authority checks remain query-time responsibilities and are intentionally not claimed here.
