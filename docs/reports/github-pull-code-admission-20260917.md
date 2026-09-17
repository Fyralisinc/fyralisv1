# GitHub GH-J13 local pull-code admission report

GH-J13-local adds an explicit revocable gate around GH-J12 exact pull-file code retrieval. Its
content-free identity binds the exact custody facts to the exact Repository composition and code
generation. Approval cannot transfer to a different pull capture, installation generation,
Repository, commit, graph generation or composition receipt.

A private single-host store persists the latest active/revoked decision with canonical records,
atomic fsync publication, file locking and optimistic generation fencing. The query reads the
decision before and after code retrieval; inactive, replaced, malformed or substituted decisions
fail closed. Current GitHub/code authority and principal access remain independently enforced by
GH-J12.

Lifecycle accounting:

- Added: admission identity/decision contracts, deterministic ID derivation, private local decision
  storage, one admitted query wrapper, eight provider-free tests and this report.
- Modified: GitHub plan, decision, TODO and journey records.
- Superseded: direct GH-J12 invocation as the proposed governed local entry point. GH-J12 remains the
  retrieval implementation and an uncomposed lower-level test boundary.
- Retired or deleted: nothing; no schema, migration, runtime role or historical evidence changed.
- Preserved: custody replay, current source/principal checks, exact-generation retrieval, canonical
  Evidence, code graph semantics, Slack/Notion/Jira, State/Think and every external gate.
- Deferred: rollback-resistant immutable audit history, transactional multi-host authorization,
  deployed composition, model/Think use and broader semantic links remain TODO-20260916-087.

The local store proves crash-durable single-host behavior only. A same-user or privileged actor can
roll files back, so this report makes no production authorization claim.

The 268-test relevant GitHub connector/application and code-index suite has 240 passes and 28
explicit PostgreSQL skips because no test database is configured; the skipped cases are not claimed
green. Changed-file Ruff lint/format, strict mypy over 217 source files, architecture, public-
contract and release-input checks pass. The known repository-wide formatting baseline remains
explicitly non-green.
