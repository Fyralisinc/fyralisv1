# Full product frontend

Authorized 2026-09-18. The production frontend follows the Structured Goal Map specification and
uses `/Users/rachinkalakheti/Downloads/index (1).html` as a visual and interaction reference only.
The prototype's embedded data and browser-side semantic behavior are not authoritative.

## Boundary

`web/` owns rendering, responsive layout, animation and ephemeral interaction state. TanStack Query
owns cached server projections. `fyralis.product` owns browser transport and product projections.
Evidence, State, Goals, Gap, graph, authority, Decisions, Scenarios and Delegations remain core
authority; React must not infer importance, blockers, permissions or company truth.

## Delivery order

1. Establish the React/TypeScript build, design tokens, typed API boundary and current-contract
   fixture.
2. Deliver the shell, truthful current Goal map, Goal Focus, Waiting-on-You, Decision, Route
   Scenario and Delegation surfaces against existing APIs.
3. Add a browser-safe same-origin session boundary; never ship the operator bearer in production.
4. Add the semantic `/company/home` and enriched Goal Focus projections, then replace mechanical
   map inclusion with backend Attention and presentation assessments.
5. Add material changes, notifications and SSE invalidation.
6. Add Ask with runtime-validated UI actions and separately confirmed typed mutations.
7. Add Evidence, temporal projection, capabilities, Outcome Contracts and contextual intelligence.
8. Qualify the exact Atlas browser flow, accessibility, responsive layouts and performance.

## Lifecycle

Add `web/`, product projection/browser contracts, focused migrations only when a proved persistent
product receipt is necessary, and frontend checks to the repository gate. Modify product transport
and composition without adding frontend dependencies to core packages. Preserve the operator API,
all historical migrations/receipts and `demo/rook/web` until production visual parity. Retire the
prototype only after equivalent visual regression coverage; retire the shallow company projection
only after the production home contract has no legacy consumers. Record deferred advanced surfaces
in `docs/learnings/todo.md` rather than mounting empty routes or feature flags.

## Proof gates

Each slice requires strict TypeScript, formatting, focused unit/component checks, a production build,
backend contract checks and one provider-free browser flow using real product-host responses. Model
quality, deployed operation and browser mechanics remain separate proof claims.

## Implemented position — 2026-09-18

The React shell, Goal Map, Focus, Waiting-on-You, Decision, Scenario, Delegation, grounded Ask,
Evidence citation, Goal history and Outcome Contract reads are implemented. `/company/home` supplies
company identity, graph, conservative presentation conditions and explicit mechanical attention
reasons. `ProductGoalBrowserHttpApp` composes the product API with an HttpOnly session, exact-Origin
CSRF enforcement and server-owned bearer forwarding.

The remaining product contracts are now implemented: Goal-version material changes, durable
per-principal notification acknowledgements, an authenticated SSE invalidation stream, and
authorized localized capability projections. Notifications are derived views over authoritative
Goal versions; acknowledgement never mutates Goal history. Capability cards are emitted only from
visible active State entries with admitted capability assessments.

## Full state qualification — 2026-09-18

The browser product has now been exercised across every state represented by its current contracts:
session and recovery, populated/empty/error/paginated company projections, Goal conditions and
Focus, Waiting and Decisions, Scenarios, Delegations, Ask, notifications, capabilities, outcomes,
SSE invalidation, mutation conflicts, and desktop/tablet/mobile layouts. The qualification repaired
session logout CSRF, frozen cursor replay, cross-page loading and notification authorization,
missing responsive Waiting access, narrow-screen overlap, inert Waiting collapse, and misleading
partial-failure states. No core authority moved into React and the established page size remains 20.
See [the qualification report](../reports/full-product-state-qualification-20260918.md).

The remaining local boundary checks also pass: actual loopback HTTP through Uvicorn, isolated
concurrent sessions, clean restart expiry, EventSource-driven client invalidation, configurable
Vite proxying, and a real browser/Vite/product-host/fresh-PostgreSQL flow. See the
[continuation report](../reports/full-product-remaining-qualification-20260918.md).

The bounded live-model gate now also passes from source ingestion through identity, State, Goal,
forced Search, cited answer release and the real React Ask surface. Its first browser submission
found and repaired JSON mutations dropping CSRF. See the
[live-model report](../reports/frontend-live-model-qualification-20260918.md).

## Expanded live trajectory qualification — 2026-09-19

A later Engineering and Sales update now proves State revision and history through the same React
surface. Three questions cover current status, dated change and launch authority. They correctly
preserve the unchanged Goal, the revised Engineering forecast and Sales promise, the passed
rollback drill, and the absence of launch or exception approval. Receipt review found that appended
Goal-reading guidance was incorrectly forcing Search for ordinary questions; Search classification
now uses only the user-authored question. The final matrix uses direct answers when visible State and
Evidence are complete and a relevant Search for an explicit original-source comparison. Exact
update replay uses zero calls and the preserved database dump restores successfully. See the
[matrix qualification report](../reports/frontend-live-model-matrix-qualification-20260919.md).
