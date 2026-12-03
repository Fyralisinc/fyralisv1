# Full product frontend

Authorized 2026-09-18 and superseded on 2026-09-19 at the Home presentation boundary. The product
now uses an independent, zoomable Goal space instead of the Structured Goal Map. Relationships remain
available backend truth but appear only in contextual Goal or query views. The original prototype
remains a visual reference only; its data and browser-side semantic behavior are not authoritative.

## Boundary

2026-10-14: repair the actual Alpen preview's Ask host/provider/journal wiring under a fresh
six-call allowance. The normal grounded Question pipeline and original sources work in one real
browser question; final structured answer presentation is verified by exact recorded release
replay without further calls. See [plan](company-preview-ask-20261014.md) and
[proof/remaining limits](../reports/company-preview-ask-20261014.md).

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

## Goal-space revamp — 2026-09-19

Home now presents every authorized Goal independently on a pannable spatial field. Deterministic
slots preserve placement across response ordering; zoom changes information density; search and an
Attention-only lens change visibility without changing company truth. The default Home renders no
relationship edges. Scenarios and Delegations moved from permanent navigation into selected-Goal
actions, while Waiting continues to surface blocked user input.

The selected Goal now occupies the center as an outcome cockpit using authoritative data: the
latest authorized Object State at or before the first Goal version, current State and Gap, desired
state, current Next, history, Outcomes, capabilities and Evidence. Missing or partial baselines are
labeled rather than reconstructed from prose. Grounded Ask answers become visible query state in
the center with Goal context, citations and follow-up entry. Separately requested navigate and
visual-query modes reauthorize their source projections and return typed Goal-focus, Attention or
material-change instructions without a model call. A bounded pin action is proposed first and uses
the existing preference command only after user confirmation.

Per-principal pins are a product preference in additive migration 060. Pinning only changes Goal-
space emphasis; it reauthorizes the Goal and never mutates Goal standing, condition or history.
Mechanical Gap freshness supplies the remaining current Attention reasons. Goal Gap v3 emits up to
eight cited assessment-scoped conditions. Goal Next v9 targets those condition IDs. Product Focus
projects evidenced existing work or accepted child Goals and computes coverage without React string
matching. Workstreams expose multi-event evolution from authorized State-entry lineage or accepted
child-Goal history. Ask automatically selects a typed mode only for a bounded grammar of unambiguous
phrases; ambiguous prose remains grounded answering. Pin/unpin and Goal Next refresh are confirmable
typed proposals backed by existing commands. Open-ended intent interpretation and new action families
need their own demonstrated product requirement and authoritative command before extending this
boundary.

The current Goal cockpit semantic slice is live-qualified on one isolated Rook Goal. Gap v3 and
Next v9 completed with Search and citations, and the direct Product Focus returned the exact current
conditions and Next without another model call. This is a bounded quality result, not broad-corpus,
deployment or production qualification. See the
[receipt review](../reports/goal-gap-v3-next-v9-live-qualification-20260919.md).

Lifecycle: the default hierarchical layout, edge renderer, level labels, narrow inspector and
permanent Scenario/Delegation header controls are retired. Goal graph APIs, Scenario/Delegation
services, old receipts, all historical migrations, `/company/projection` compatibility and the
existing `/ask` route are preserved. Remove `/company/projection` only after a repository-wide
consumer search and production-home qualification show no remaining caller.


## Goal Next acceptance lifecycle — 2026-09-20

The Goal cockpit now turns a current Next into an explicit user commitment through the existing
backend acceptance command. Each commitment type has distinct confirmation language. A child Goal
becomes a separate selectable Goal and parent workstream. An Action freezes its expected outcome but
is labeled recommendation-only until external execution evidence arrives. Inquiry acceptance uses
the same exact-pinned command boundary.

Actual browser mutations on isolated PostgreSQL clones passed for child Goal and Action. The child
case produced one child origin and waiting workstream; the Action case produced no Goal or workstream.
Both produced an open outcome expectation, retained the authoritative Gap, and emitted no browser
warning or error. Component tests cover confirmation before mutation and accepted-state copy. See
the [qualification report](../reports/goal-next-v9-lifecycle-browser-qualification-20260920.md).

Lifecycle: acceptance wiring and tests are added; the prior read-only Next card is superseded in the
React product. Core acceptance semantics, schemas, migrations and routes are preserved. Nothing is
deleted, and no temporary compatibility path or frontend semantic inference is introduced.


## Company exploration simplification — 2026-10-14

The company spatial canvas is retired in favor of the existing compact card browser. Personal
saved priority remains distinct from company record order. Goal focus preserves browsing context;
source and utility dialogs manage keyboard focus; loading and missing assessments have distinct
presentations. Next moves precede completion detail, and generation controls are secondary.
See the [current plan](founder-frontend-flow-20261014.md) and
[executed evidence and unresolved requirements](../reports/founder-frontend-flow-20261014.md).
Earlier spatial reports remain historical evidence, not current interaction guidance.


## Whole-product founder continuity — 2026-10-17

Refine the existing Home, recorded-decision filter, saved-overview loading, completion checks,
condition-specific follow-up and independent update reads. Preserve source/standing/version
semantics and failed-read hiding through retry. The actual audit read exceeded the 15 seconds client
deadline; a bounded 45 seconds client window now permits its measured 21.44 seconds native success. This leaves
backend latency and incomplete semantic priorities/assessments explicit. No backend/provider
changes or paid calls. See [qualification and cleanup](../reports/founder-ux-20261017.md).

## Goal Ask execution — 2026-11-17

One fresh synthetic Goal now passes actual-model Ask → native Work → exact browser approval →
measured outcome → canonical Goal closure and reload. Existing native contracts are retained;
receipt consumption, title fallback and approval navigation are repaired. This is scoped
functional qualification with recorded transient child-read404s, not a full UX/production pass.
[Executed proof](../reports/goal-ask-browser-20261117.md).

## Work publication consumption — 2026-11-17

The pursuit reader honors native launch phase before consuming a reserved Work ID. A held
pre-admission window, reload, native recovery, exact approval and Goal closure pass in focused
provider-free native/browser checks with zero failed API reads. No model or production rerun.
[Root cause and proof](../reports/work-detail-publication-20261117.md).
