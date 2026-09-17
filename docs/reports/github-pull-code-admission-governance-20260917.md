# GitHub pull-code admission governance report — 2026-09-17

## Outcome

GH-J18-local adds a separate, uncomposed PostgreSQL writer for governed pull-code admission and
revocation. Each deterministic command binds the exact admission, trusted actor, complete authority
snapshot and generation, expected decision generation, action and bounded reason. The canonical
governance record stores that command and authority beside the resulting append-only decision.

## Security and integrity proof

- Active tenant, source instance, installation, installation generation, Repository scope and
  action permission must all match the exact admission identity.
- The identical authority snapshot is required before the transaction and again under the exact
  tenant/admission advisory lock.
- Exact retries of the current command return the original record; superseded commands, new
  same-state commands, stale generations and a revocation without a prior admission are rejected.
- Complete history validation rejects missing governance, noncanonical bytes, digest mismatch,
  identity substitution, sequence gaps and command-ID substitution.
- The existing append-only trigger covers the new governance columns. A tenant-scoped unique
  partial index prevents one command ID from naming two stored decisions.

## Lifecycle and scope

The forward migration retains pre-governance rows with all governance columns null so historical
evidence is not rewritten. The governed reader deliberately rejects any such history. The GH-J13
file store, GH-J14 runtime, GH-J15 preflight and GH-J16 ungoverned repository remain unchanged; no
runtime has two active backends.

No caller authentication, deployed role, provider/credential read, custody change, code read,
Evidence or graph mutation, model call, Think route, Helm wiring or production activation was
added. The trusted authority reader is injected input, not proof of network identity. Privileged
database mutation and rollback remain outside this local guarantee.

## Validation

Focused tests were written first and failed at import. Real pgvector/PostgreSQL tests cover
deterministic separation, exact retry, admit/revoke history, five authority rejection modes,
authority drift, competing commands, command substitution, legacy history rejection and append-only
enforcement. The first broad regression run was non-green because three preserved migration-count
snapshots still expected the prior migration set; those expectations were corrected rather than
misreported. The corrected 560-test GitHub/code-index/deployment run has 529 passes and 31 explicit
environment skips. With the exact pinned pgvector 0.8.6/PostgreSQL 16 image, focused governance,
legacy admission and migration tests have 26 passes; database-role and fresh recovery qualification
have six passes and one preserved unpublished-PR-1B skip. Architecture, contract snapshots, release
inputs, Ruff lint, strict mypy over 218 source files and diff checks pass. Repository-wide formatting
remains explicitly non-green at 77 pre-existing files; changed Python files are formatted.
