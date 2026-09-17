# GitHub PR-overlay registration writer — 2026-09-17

GH-K12B2A adds an inactive PostgreSQL writer that revalidates current code authority, the exact
current default base, exact ready overlay role/head, installation and Repository identity, and that
every stored head file belongs to the trusted changed-path manifest. Registration is serialized per
PR, identical replay is idempotent, and replacement retires rather than deletes prior authority.

A real disposable PostgreSQL 16/pgvector 0.8.6 test passed build, registration and replay. No reader,
MCP route, provider call, model call or production activation is added.
