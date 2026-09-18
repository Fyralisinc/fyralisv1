# GitHub V1 code-search retirement — 2026-09-18

## Result

GH-K18 removes the inactive V1 `search_code` compatibility surface after V2 passed provider-free
composition, one bounded live provider gate and source-free provenance parity. The company-trial
path was already V2-only before this boundary; this cleanup removes the unused alternate
architecture rather than changing active behavior.

Removed runtime surface:

- the model-facing `search_code` MCP registration and strict-input route;
- fixed V1 executor injection from `CodexCliProvider` and `CodexSearchMcpServer`;
- V1 semantic request/result/executor contracts and their public API snapshot entry;
- the default-only V1 GitHub coordinator, reader protocol, result and receipt producers; and
- V1-only component, provider and MCP tests.

Preserved deliberately:

- model-facing `search_code_v2` and its per-turn trusted executor factory;
- V2 default/PR-overlay retrieval and V3 source-free use receipts;
- shared `GitHubCodeExcerptV1` and `GitHubCodeRelationshipV1` data contracts actively consumed by
  V2;
- historical V1 receipts, reports, fixtures and accepted decisions as evidence; and
- every Evidence, State, Think batching, access, provider and production boundary.

No schema, migration or dependency changed. No GitHub request, model call, Think execution or
production activation occurred.

## Proof

- A new architecture regression rejects reintroduction of the V1 semantic export, coordinator,
  constructor parameters, MCP tool registration or receipt producer.
- Repository search finds no V1 code-search producer or consumer under `src`, `tests`, `scripts` or
  the public contract snapshot beyond the regression's forbidden-name assertions.
- The full selected GitHub/provider/architecture suite passes against disposable PostgreSQL.
- Architecture, public-contract snapshot, focused formatting, semantic lint and focused typing
  checks pass.

This completes TODO-20260917-088. It does not close the separate exact-PR live-quality, richer
Rust/Go semantics, provider lifecycle, production transport or activation work.
