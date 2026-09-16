# GitHub GH-J11 local PR custody and file-link query report

Date: 2026-09-16

## Result

GH-J10 raw pull detail/files can now be durably sealed and deterministically replayed with the
existing local custody primitive. One disabled application query combines that verified relationship
with a GH-J9 composition receipt only after current GitHub Repository, code-index and principal access
checks. It returns base/head-correct changed-file locators and no code content.

## Proved behavior

- Exact retry is idempotent and interrupted multi-page custody resumes from its durable prefix.
- Raw tamper, installation-generation substitution and wrong PR resource identity fail closed.
- The same provider revision with different canonical relationship content conflicts.
- Base queries omit added/copied destinations and use pre-rename paths.
- Authorized same-Repository head queries omit removed files and use current paths.
- Fork heads, unmatched commits, principal denial and authority revocation/narrowing fail closed.
- The output authority is only `github_pr_changed_file_exact`; no graph node or semantic edge is
  claimed.

## Boundary

No GitHub request, database/schema/migration, Evidence write, graph mutation, deployed composition,
code-content disclosure, model call or Think route was added. Trial file custody is locally durable
and tamper-evident but is not a production immutable/versioned store.

## Validation

- Focused custody/query tests: 10 passed.
- Relevant GitHub connector, Repository-composition and code-index suite: 220 passed, 27 skipped
  because PostgreSQL was unavailable (247 collected).
- Ruff lint and changed-file formatting: passed.
- Strict mypy: passed across 216 source files.
- Architecture, public-contract snapshot and release-input checks: passed. The initial architecture
  run correctly rejected nested connector imports; routing through `fyralis.connectors` fixed it.
- Repository-wide Ruff formatting remains non-green at 77 pre-existing files. The broader pytest
  baseline was not relabeled green by this boundary.
