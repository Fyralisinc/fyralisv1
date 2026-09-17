# GitHub effective exact-symbol retrieval — 2026-09-17

## Result

GH-K13A extends the inactive registered-overlay path with exact-symbol discovery and immediate
same-snapshot hydration to source chunks. It uses the same transactional snapshot authorization,
changed-path constraints, current-base requirement and post-read authority check as lexical reads.
Symbols never cross generation or path-side boundaries.

A disposable pinned PostgreSQL 16/pgvector 0.8.6 proof showed that a symbol added by the PR is
returned only from the head, an unchanged symbol remains available from the base, and a base symbol
removed by replacement of its file does not leak into the effective result. Advancing the default
base, retiring the registration, narrowing access or substituting generation/installation identity
continues to fail closed.

## Boundary

This completes exact-symbol-to-chunk retrieval only. Structural edge expansion across the effective
view remains unimplemented. The reader and V2 request remain uncomposed into MCP or Think; no
provider call, model call or production activation occurred.
