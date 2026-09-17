# GitHub effective structural retrieval — 2026-09-17

## Result

GH-K13B completes the inactive effective PR-view retrieval core with one-hop structural neighbors.
A selected changed-file chunk expands only inside the registered head generation and changed-path
set. An unchanged-file chunk expands only inside the still-current base generation with all changed
paths excluded. Returned edges must touch the exact seed, and hydrated source must correspond to a
returned related chunk ID.

Provider-free substitution tests and a disposable pinned PostgreSQL 16/pgvector 0.8.6 proof cover
head and base neighbors, forged seeds, unrelated edges/hydration, stale base authority and exact
path/generation provenance. The database schema and existing default-only queries are unchanged.

## Boundary

This adds no active MCP route, provider access, model call, Think behavior or production runtime.
The next gate is a separate review of whether and how to compose the V2 effective-view request into
MCP while preserving issued-Evidence selection and current authority checks.
