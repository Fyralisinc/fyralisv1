# GitHub PR-overlay registration schema — 2026-09-17

GH-K12B1 adds the append-only PostgreSQL authority-binding table required before a ready graph may
be selected. Each row binds tenant/source/installation generation, Repository and PR identities,
exact retained base and ready head generations/commits, issued Evidence handles, sorted changed
paths, and custody/relationship digests. Foreign keys preserve both graphs; one partial unique index
allows only one active registration per PR while retired rows remain evidence.

The migration applied and replayed cleanly on disposable pinned PostgreSQL 16/pgvector 0.8.6, and
the immutable release hash lock now covers all 60 migrations. This boundary adds no writer, reader,
runtime activation, provider call, model call or production claim.
