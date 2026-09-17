# GitHub GH-J12 local exact code retrieval report

GH-J12-local closes the narrow gap between a provider-grounded pull-request file locator and the
code index. It adds an uncomposed query that carries GH-J11's exact Repository commit into the
existing current-generation store and returns code only after every requested path is present in
that generation's inventory.

The read surface is deliberately small. Excluded files retain their inventory metadata and reason
without source chunks. Selected files return deterministic source chunks under fixed per-file and
global limits, with independently computed available counts and explicit truncation. Returned
chunks are capped at 20,000 characters by the database query.

Security and integrity behavior is fail-closed: current GitHub and code authority plus principal
Repository access are checked around the storage read; an inactive or mismatched current head,
missing path, substituted Repository/commit/generation/path, excluded file with stored chunks or
mid-query authority change prevents disclosure.

Lifecycle accounting:

- Added: one public code-file retrieval contract, one exact-generation store read, one uncomposed
  application join, provider-free contract/rejection tests and a PostgreSQL integration test.
- Modified: the code-index public snapshot and GitHub plan/decision/TODO/learning/journey records.
- Superseded: GH-J11 locators as the last executable step before code retrieval; the locators remain
  the provider-grounded input to this join.
- Retired or deleted: nothing; no schema, migration, runtime role or historical artifact changed.
- Preserved: canonical GitHub work Evidence, existing graph generations/search, analyzers,
  Slack/Notion/Jira, State/Think and every provider/deployment gate.
- Deferred: immutable production custody, governed/deployed composition, model/Think use,
  issue-to-commit, review-to-symbol, fork code, Rust/Go cross-file semantic coverage, precise calls
  and production operation remain TODO-20260916-087.

The 260-test relevant GitHub connector/application and code-index suite has 232 passes and 28
explicit PostgreSQL skips because no test database is configured; this is not claimed as a database-
backed pass. Changed-file Ruff lint/format, strict mypy over 216 source files, architecture, public-
contract and release-input checks pass. The repository-wide Ruff-format baseline remains explicitly
non-green at 77 pre-existing files.
