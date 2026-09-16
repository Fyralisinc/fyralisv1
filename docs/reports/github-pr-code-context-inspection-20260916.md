# GitHub GH-J10 local PR code-context inspection report

Date: 2026-09-16

## Result

The provider-free boundary adds one bounded read-only inspection for an allowlisted Repository and
pull number. It returns a strict deterministic contract for exact base/head commits and the complete
changed-file manifest, plus separate raw response bytes and SHA-256 digests. It creates no Evidence,
graph edge, database write, model context or Think route and was not used against GitHub.

The sanitized fixture covers a fork head, Unicode path, modified file, rename and deletion across two
pages. Tests cover immutable fixture hashes, deterministic ordering/canonicalization, raw URL/patch
volatility, unsafe paths, pull/Repository/count conflicts, duplicate paths, the 3,000-file provider
ceiling and installation-generation drift.

## Security and semantic boundary

- The target Repository must be allowlisted; the base Repository must be that exact target.
- A fork head is recorded with `head_is_target_repository=false` and grants no read/index authority.
- Current installation authority is checked before acquisition, between pages and before disclosure.
- Raw bytes are not yet durable custody. The result is an in-memory handoff only.
- A PR/file fact is not a symbol, call, causal, ownership, model or Think relationship.

## Validation

- Focused PR context: 11 passed.
- Relevant GitHub connector, Repository-composition and code-index suite: 210 passed, 27 skipped
  because PostgreSQL was unavailable (237 collected).
- Ruff lint and changed-file formatting: passed.
- Strict mypy: passed across 214 source files.
- Architecture, public-contract snapshot and release-input checks: passed.
- Repository-wide Ruff formatting remains non-green at 77 pre-existing files. The broader pytest
  baseline was not relabeled green by this boundary.
