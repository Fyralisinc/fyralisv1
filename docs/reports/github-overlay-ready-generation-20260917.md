# GitHub overlay-ready generation role — 2026-09-17

GH-K12A adds the smallest durable storage role needed by PR overlays. A code-index generation now
has either `default` or `pull_request_head_overlay` identity. Default builds preserve the existing
atomic promotion behavior and `current` receipt. Overlay builds persist the same exact file/chunk/
symbol/edge graph but finish as `ready`, have no promotion timestamp, never update the Repository
head, and never retire a default generation.

A disposable pinned PostgreSQL 16 + pgvector 0.8.6 test proved a current default and ready overlay
coexist, overlay replay is deterministic, the head pointer remains on the default generation,
ordinary search sees default code only, and unmerged overlay code is not accidentally queryable.

GitHub default composition now explicitly rejects overlay identities and non-current receipts. No
migration was needed: the historical schema already defined the unused `ready` generation state,
and generation identity is stored as strict JSON. No overlay is yet registered to a PR or readable
through an explicit-snapshot query. Provider access, MCP V2, model use and production activation
remain disabled.
